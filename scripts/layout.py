"""Place transparent artwork once in template coordinates, then split by visibility."""

import io
from pathlib import Path

from validate import WAIST_CLEAR, COVER_BOTTOM_Y, COVER_SPLIT_Y, PROFILE, SIZES, S  # isort: skip
import numpy as np  # isort: skip
from PIL import Image, ImageCms, ImageColor, ImageDraw, ImageFont, ImageOps


WAIST_CUT = "腰封硬裁原稿"


def read(path):
    with Image.open(path) as src:
        img = ImageOps.exif_transpose(src).convert("RGBA")
        profile = src.info.get("icc_profile")
        if profile:
            img = ImageCms.profileToProfile(
                img,
                ImageCms.ImageCmsProfile(io.BytesIO(profile)),
                ImageCms.ImageCmsProfile(io.BytesIO(PROFILE)),
                outputMode="RGBA",
            )
        img.info.clear()
        return img


def trim(im):
    alpha = im.getchannel("A")
    if alpha.getextrema()[0] > 10:
        raise ValueError("主体需要透明背景，请重新生成透明 PNG")
    bounds = alpha.point(lambda v: 255 if v > 10 else 0).getbbox()
    if not bounds:
        raise ValueError("主体没有可见内容")
    return im.crop(bounds)


def supports_text(face, text):
    # FreeType renders missing characters with the same .notdef glyph.
    def glyph(char):
        mask = face.getmask(char, mode="L")
        return mask.size, bytes(mask)

    missing = glyph("\U0010ffff")
    return all(glyph(c) != missing for c in set(text) if not c.isspace())


def font(n, path=None, text=""):
    for f in [
        path,
        "/System/Library/Fonts/Hiragino Sans GB.ttc",
        "/System/Library/Fonts/STHeiti Medium.ttc",
        "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
        "C:/Windows/Fonts/msyh.ttc",
    ]:
        if f and Path(f).is_file():
            try:
                face = ImageFont.truetype(str(f), n)
                if supports_text(face, text):
                    return face
            except OSError:
                continue
    raise ValueError(f"请通过 font 指定支持以下文字的中文字体文件：{text}")


def fit(img, w, h):
    return ImageOps.contain(img, (w, h), Image.Resampling.LANCZOS)


def place(dst, im, box):
    x, y, r, b = box
    tile = fit(im, r - x, b - y)
    dst.alpha_composite(
        tile, (x + (r - x - tile.width) // 2, y + (b - y - tile.height) // 2)
    )


def chat_cover(cfg, cover):
    size = SIZES["气泡封面"]
    if cfg.get("bubble_cover"):
        image = ImageOps.fit(read(cfg["bubble_cover"]), size, Image.Resampling.LANCZOS)
        if image.getchannel("A").getextrema()[0] != 255:
            raise ValueError("气泡封面须为不透明底图")
        return image

    box = cfg["crop"]
    x, y, right, bottom = box
    if not (0 <= x < right <= cover.width and 0 <= y < bottom <= cover.height):
        raise ValueError("气泡取景须在封面内")
    if abs((right - x) / (bottom - y) - size[0] / size[1]) > 0.01:
        raise ValueError("气泡取景宽高比须约为 720:264")
    return cover.crop(box).resize(size, Image.Resampling.LANCZOS)


def layer_chat(base, patch):
    """Transfer continuous motifs to the background where the patch must be clear."""
    band = S["forbidden"]
    middle = patch.crop(band)
    if not middle.getchannel("A").getbbox():
        return base, patch, None
    original = (base, patch)
    base, patch = base.copy(), patch.copy()
    offset = tuple(S["patch"][i] + band[i] - S["background"][i] for i in (0, 1))
    base.alpha_composite(middle, offset)
    patch.paste((0, 0, 0, 0), band)
    return base, patch, original


def backdrop(cfg):
    size = SIZES["封面图"]
    if cfg.get("background"):
        bg = ImageOps.fit(read(cfg["background"]), size)
        if bg.getchannel("A").getextrema()[0] != 255:
            raise ValueError("背景图须铺满画布")
        return bg
    dark = ImageColor.getrgb(cfg.get("dark", "#92142B"))
    light = ImageColor.getrgb(cfg.get("light", "#F74929"))
    bg = ImageOps.colorize(
        Image.linear_gradient("L").resize(size), dark, light
    ).convert("RGBA")
    draw = ImageDraw.Draw(bg)
    for x, y, r in [
        (87, 382, 9),
        (861, 542, 14),
        (133, 754, 18),
        (725, 123, 8),
        (775, 962, 13),
        (181, 194, 13),
        (850, 813, 7),
        (151, 553, 6),
    ]:
        draw.polygon(
            [
                (x, y - r),
                (x + 3, y - 3),
                (x + r, y),
                (x + 3, y + 3),
                (x, y + r),
                (x - 3, y + 3),
                (x - r, y),
                (x - 3, y - 3),
            ],
            fill="#FFCE77",
        )
    return bg


def constrain(layer, rect):
    # Fit an overflowing box without cutting off ears or other salient features.
    x, y, r, b = rect
    inner = layer.crop(layer.getbbox())
    out = Image.new("RGBA", layer.size)
    place(out, inner, (x, y, r, b))
    return out


def align_sides(art, end):
    """Adjust the two outer template columns, keeping the central artwork at 1:1."""
    left, top, right, _ = S["cover"]
    rail = 260
    end = min(end, 1263)
    if end <= top:
        raise ValueError("整体图没有覆盖封面")
    opacity = np.asarray(art.getchannel("A"))[:end]
    for mirror, margin in [(False, left), (True, art.width - right)]:
        col = opacity[:, ::-1] if mirror else opacity
        solid = col[:, :rail] >= 242
        if not solid[top:].any(axis=1).all():
            raise ValueError("两侧轮廓不连续，需补齐原稿或关闭 edge_fit")
        gaps = solid.argmax(axis=1)
        if gaps[top:].max() > margin + 100:
            raise ValueError("两侧缺口过宽，需重新安排主视觉")
        # Give the artwork bleed on both sides of the fixed WeChat plate.
        # Smoothly compress excess margin. Preserve the ear tips above the plate.
        shifts = np.logaddexp(0, (gaps.astype(float) - margin + 16) / 10) * 10
        shifts[:top] = shifts[top]
        cuts = np.rint(shifts * rail / (rail - np.minimum(gaps, rail // 2) + shifts))
        cuts[:top] = cuts[top]
        kernel = np.hanning(17)
        cuts = np.convolve(
            np.pad(cuts, 8, mode="edge"), kernel / kernel.sum(), mode="valid"
        )
        for y, cut in enumerate(cuts):
            cut = round(cut)
            if not cut:
                continue
            x = art.width - rail if mirror else 0
            row = art.crop((x, y, x + rail, y + 1))
            if mirror:
                row = row.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
            # Align the outer edge to the template, tapering to zero displacement at the inner anchor.
            tile = row.crop((cut, 0, rail, 1)).resize(
                (rail, 1), Image.Resampling.LANCZOS
            )
            if mirror:
                tile = tile.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
            art.paste(tile, (x, y))
    rim = np.asarray(art.getchannel("A"))[top:end, [left, right - 1]]
    if (rim < 220).any():
        raise ValueError("适配后仍有露底风险，请检查轮廓")


def lower_ornament(dst, path, box, start, seam):
    """Anchor a transparent ornament across the visible lower edge of the UI."""
    x, y, right, bottom = box
    if not (0 <= x < right <= dst.width and start <= y < seam < bottom <= dst.height):
        raise ValueError(f"底部装饰框必须在 y={start}..{dst.height} 内并跨过 y={seam}")
    layer = Image.new("RGBA", dst.size)
    place(layer, trim(read(path)), box)
    alpha = layer.getchannel("A")
    if (
        not alpha.crop((x, seam - 1, right, seam + 1))
        .point(lambda v: 255 if v > 48 else 0)
        .getbbox()
    ):
        raise ValueError("底部装饰与底边脱节，请调整装饰框高度或素材留白")
    dst.alpha_composite(layer)


def place_corners(art, cfg):
    """Keep corner motifs out of band warping and belt masking."""
    for key, left in (("corner_left", 0), ("corner_right", 909)):
        box_key = key + "_box"
        if not cfg.get(key):
            if box_key in cfg:
                raise ValueError(f"{box_key} 需要 {key} 素材")
            continue
        box = cfg.get(box_key, [left, 1450, left + 144, 1710])
        if not (isinstance(box, list) and len(box) == 4
                and all(type(v) is int for v in box)):
            raise ValueError(f"{box_key} 需要四个整数坐标")
        x, y, r, b = box
        if not (left <= x < r <= left + 144 and 1263 <= y < b <= art.height):
            raise ValueError(f"{box_key} 须在对应下角的 144 px 侧带内，且 y ≥ 1263")
        tile = fit(trim(read(cfg[key])), r - x, b - y)
        art.alpha_composite(tile, (x + (r - x - tile.width) // 2, b - tile.height))


def render(cfg):
    for field in ("peek", "bubble_peek"):
        if not 0 < cfg.get(field, 0.42) <= 1:
            raise ValueError("探头裁切比例应在 0 到 1 之间")
    if cfg.get("sheet"):
        sheet = read(cfg["sheet"])
        split = cfg.get("split", sheet.width // 2)
        if (
            not 0 < split < sheet.width
            or sheet.getchannel("A")
            .crop((split - 1, 0, split + 1, sheet.height))
            .getextrema()[1]
            > 10
        ):
            raise ValueError("分割线穿过主体，请指定透明间隙内的 split")
        hero = trim(sheet.crop((0, 0, split, sheet.height)))
        detail = trim(sheet.crop((split, 0, sheet.width, sheet.height)))
    else:
        hero, detail = [trim(read(cfg[k])) for k in ("hero", "detail")]
    if cfg.get("hero_override"):
        hero = trim(read(cfg["hero_override"]))
    if cfg.get("detail_override"):
        detail = trim(read(cfg["detail_override"]))
    bg = backdrop(cfg)
    art = Image.new("RGBA", S["frame"])
    original = {}
    risks = []

    def mount(obj, box, key):
        x, y, r, b = box
        tile = fit(obj, r - x, b - y)
        left = x + (r - x - tile.width) // 2
        top = y + (b - y - tile.height) // 2
        if (
            left < 0
            or top < 0
            or left + tile.width > art.width
            or top + tile.height > art.height
        ):
            original[key + "原稿"] = tile
            risks.append(key + "超出画布，已缩放至画布内")
            place(
                art, obj, (max(0, x), max(0, y), min(r, art.width), min(b, art.height))
            )
        else:
            art.alpha_composite(tile, (left, top))

    if cfg.get("full"):
        obj = trim(read(cfg["full"]))
        if "bands" in cfg:
            sy = dy = 0
            for ratio, by in cfg["bands"] + [[1, cfg.get("height", 1300)]]:
                ey = round(obj.height * ratio)
                if not sy < ey <= obj.height or not dy < by <= 1746:
                    raise ValueError("分段坐标必须递增")
                part = obj.crop((0, sy, obj.width, ey))
                art.alpha_composite(
                    part.resize((1053, by - dy), Image.Resampling.LANCZOS), (0, dy)
                )
                sy, dy = ey, by
            if cfg.get("edge_fit"):
                align_sides(art, dy)
            else:
                left, top, right, _ = S["cover"]
                sides = np.asarray(art.getchannel("A"))[
                    top : min(dy, 1263), [left, right - 1]
                ]
                if (sides < 220).any():
                    risks.append(
                        "主视觉侧边有露底风险，请核对耳根和两侧直边，连续轮廓可启用 edge_fit"
                    )
        else:
            mount(obj, cfg.get("full_box", [0, 0, 1053, 1300]), "整体")
    else:
        mount(hero, cfg.get("hero_box", [32, 613, 1021, 1232]), "主体")
        crest = (
            trim(read(cfg["crest"]))
            if cfg.get("crest")
            else hero.crop((0, 0, hero.width, int(hero.height * cfg.get("peek", 0.42))))
        )
        mount(crest, cfg.get("crest_box", [45, 4, 1008, 337]), "顶部")
    if cfg.get("decoration"):
        dec = read(cfg["decoration"])
        if dec.size != art.size or dec.getchannel("A").getextrema()[0] != 0:
            raise ValueError("装饰层须为 1053×1746 透明画布")
        art.alpha_composite(dec)
    if cfg.get("label"):
        draw = ImageDraw.Draw(art)
        x, y = cfg.get("text_xy", [526, 690])
        f = font(cfg.get("font_size", 54), cfg.get("font"), cfg["label"])
        if cfg.get("font") and str(f.path) != cfg["font"]:
            risks.append("自定义字体不可用或缺字，祝福语已改用 " + str(f.path))
        rect = draw.textbbox((x, y), cfg["label"], font=f, anchor="mm")
        if rect[0] < 0 or rect[1] < 0 or rect[2] > art.width or rect[3] > art.height:
            raise ValueError("祝福语超出画布，请调整字号或位置")
        draw.text(
            (x, y), cfg["label"], font=f, anchor="mm", fill=cfg.get("ink", "#FFE9A5")
        )
    overlap = art.getchannel("A").crop(WAIST_CLEAR).getbbox()
    if overlap:
        if cfg.get("full") or cfg.get("decoration"):
            original[WAIST_CUT] = art.copy()
            # A cutout illustrates the conflict only. Never release this rendering.
            art.paste((0, 0, 0, 0), WAIST_CLEAR)
            bounds = tuple(v + WAIST_CLEAR[i % 2] for i, v in enumerate(overlap))
            risks.append(
                f"仅供对比，禁止导出：腰封区原稿重叠范围 {bounds}，矩形清空仅演示影响。"
                "回到原图调整主体位置或重画两侧与底饰内弧，保留透明余量后重新预览"
            )
        else:
            original["腰封原稿"] = art.copy()
            art = constrain(art, (0, 0, 1053, WAIST_CLEAR[1]))
            risks.append("原稿进入腰封保守避让区，已将主体和顶饰等比缩放至腰封上方")
    if cfg.get("cover_bottom"):
        lower_ornament(
            art,
            cfg["cover_bottom"],
            cfg.get("cover_bottom_box", [288, 1652, 688, 1744]),
            1650,
            COVER_BOTTOM_Y,
        )
    place_corners(art, cfg)
    if art.getchannel("A").crop((189, 363, 863, 602)).getbbox():
        risks.append("图案与昵称或祝福语区域相交，请目检")
    # Assign each pixel to only one layer; curved corners and belt stay in overlay.
    front = art.copy()
    inside = Image.new("RGBA", art.size)
    region = (S["cover"][0], COVER_SPLIT_Y, S["cover"][2], 1263)
    inside.paste(art.crop(region), region)
    front.paste((0, 0, 0, 0), region)
    cover = Image.alpha_composite(bg, inside.crop(S["cover"]))
    if not front.getbbox():
        raise ValueError("没有可见的外延挂件，请提供顶部造型")
    bubble = Image.new("RGBA", SIZES["气泡挂件"])
    if cfg.get("bubble"):
        bubble = read(cfg["bubble"])
        if bubble.size != SIZES["气泡挂件"]:
            raise ValueError("自定气泡挂件应为 480 × 384")
        if bubble.getchannel("A").getextrema()[0] != 0:
            raise ValueError("气泡挂件需要透明背景")
    else:
        head = hero.crop(
            (0, 0, hero.width, int(hero.height * cfg.get("bubble_peek", 0.42)))
        )
        top = fit(head, 480, 96)
        bubble.alpha_composite(top, ((480 - top.width) // 2, 96 - top.height))
    if cfg.get("bottom"):
        if "bubble_bottom_box" in cfg:
            lower_ornament(bubble, cfg["bottom"], cfg["bubble_bottom_box"], 312, 324)
        elif not cfg.get("bubble"):
            place(bubble, trim(read(cfg["bottom"])), (0, 312, 480, 384))
    base = chat_cover(cfg, cover)
    chat, patch, before = layer_chat(base, bubble)
    if before:
        original["气泡原稿"] = before
        risks.append("已将挂件第 96–311 行移入气泡封面，位置和比例不变。请检查微信文字遮挡。")
    back = backdrop(cfg)
    db = cfg.get("detail_box", [30, 340, 927, 1240])
    if not 0 <= db[0] < db[2] <= 957 or not 0 <= db[1] < db[3] <= 1278:
        raise ValueError("详情框超出图像")
    place(back, detail, db)
    if cfg.get("detail_page"):
        back = ImageOps.fit(read(cfg["detail_page"]), back.size)
        if back.getchannel("A").getextrema()[0] != 255:
            raise ValueError("独立详情整图须为不透明画面")
    return (
        {
            "封面图": cover,
            "封面挂件": front,
            "气泡封面": chat,
            "气泡挂件": patch,
            "红包详情图": back,
        },
        risks,
        original,
    )
