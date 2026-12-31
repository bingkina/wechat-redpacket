"""Render only decoded candidates, with local PSD UI layers confined to preview."""

from layout import WAIST_CUT, fit, font
from PIL import Image, ImageChops, ImageDraw
from validate import ASSETS, S, check_assets


def asset(name):
    return Image.open(ASSETS / (name + ".png")).convert("RGBA")


def scenes(images):
    check_assets()
    base = Image.new("RGBA", S["frame"])
    base.alpha_composite(images["封面图"], S["cover"][:2])
    base.putalpha(
        ImageChops.multiply(base.getchannel("A"), asset("shape").getchannel("A"))
    )
    base.alpha_composite(asset("belt"))
    base.alpha_composite(images["封面挂件"])
    views = {"整体造型": base.copy()}
    base.alpha_composite(asset("controls"))
    views["拆红包"] = base
    for i, k in enumerate(["发送", "接收"]):
        chat = Image.new("RGBA", S["bubble"])
        chat.alpha_composite(images["气泡封面"], S["background"][:2])
        chat.putalpha(
            ImageChops.multiply(
                chat.getchannel("A"), asset("clip" + str(i)).convert("L")
            )
        )
        chat.alpha_composite(asset("chat" + str(i)))
        chat.alpha_composite(images["气泡挂件"], S["patch"][:2])
        views[k] = chat
    for i, k in enumerate(["详情展开前", "详情展开后"]):
        d = Image.new("RGBA", S["detail"], "white")
        d.alpha_composite(images["红包详情图"], (0, S["offsets"][i]))
        d.alpha_composite(asset("ui" + str(i)))
        views[k] = d
    return views


def board(items, title, cols, path, ft=None):
    w, h = 420, 660
    rows = (len(items) + cols - 1) // cols
    out = Image.new("RGB", (cols * w + 48, rows * h + 134), "#F8F4EC")
    draw = ImageDraw.Draw(out)
    subtitle = "本地模拟   /   请核对轮廓、文字与裁切，实际效果以微信预览为准"
    heading = font(36, ft, title + subtitle + "".join(items))
    draw.text((40, 28), title, font=heading, fill="#522719")
    draw.text(
        (41, 82),
        subtitle,
        font=heading.font_variant(size=19),
        fill="#855D4B",
    )
    caption = heading.font_variant(size=23)
    for j, (k, v) in enumerate(items.items()):
        x = 24 + j % cols * w
        y = 128 + j // cols * h
        draw.rounded_rectangle(
            (x + 9, y, x + w - 9, y + h - 20),
            22,
            fill="#EDE7DD" if j % 2 == 0 else "#DFD9D0",
        )
        draw.text(
            (x + w // 2, y + 38), k, font=caption, anchor="mm", fill="#522719"
        )
        piece = fit(v, w - 52, h - 116)
        out.paste(
            piece,
            (x + (w - piece.width) // 2, y + 64 + (h - 96 - piece.height) // 2),
            piece.getchannel("A"),
        )
    out.save(path)


def corner_detail(view):
    """Show both side-to-bottom joins at 2× without changing their proportions."""
    w, h = 216, view.height - 1263
    pair = Image.new("RGB", (2 * w + 12, h), "#EDE7DD")
    for x, offset in ((0, 0), (view.width - w, w + 12)):
        crop = view.crop((x, 1263, x + w, view.height))
        pair.paste(crop, (offset, 0), crop.getchannel("A"))
    return pair.resize((pair.width * 2, h * 2), Image.Resampling.NEAREST)


def gap_detail(view, gaps):
    """Keep the unmarked composite alongside a pixel-aligned inspection copy."""
    w, h = view.size
    pair = Image.new("RGB", (2 * w + 12, h), "#EDE7DD")
    for x in (0, w + 12):
        pair.paste(view, (x, 0), view.getchannel("A"))
    pair.paste("#00FFE5", (w + 12, 0, pair.width, h), Image.fromarray(gaps))
    return pair


def preview(folder, images, cfg, original, gaps):
    folder.mkdir()
    combined = Image.new("RGBA", S["bubble"])
    combined.alpha_composite(images["气泡封面"], S["background"][:2])
    combined.alpha_composite(images["气泡挂件"], S["patch"][:2])
    combined.save(folder / "气泡合成.png")
    views = scenes(images)
    gap_detail(views["整体造型"], gaps).save(folder / "孔隙检查.png")
    corner_detail(views["整体造型"]).save(folder / "下角检查.png")
    for k, v in views.items():
        v.save(folder / (k + ".png"))
    board(views, "微信红包   /   静态封面预览", 3, folder / "总览.png", cfg.get("font"))
    if original:
        pairs = {}
        for name, raw in original.items():
            if name == "气泡原稿":
                base, patch = raw
                old = scenes(dict(images, 气泡封面=base, 气泡挂件=patch))["接收"]
                new = views["接收"]
            elif name in ("腰封原稿", WAIST_CUT):
                old = scenes(dict(images, 封面挂件=raw))["拆红包"]
                new = views["拆红包"]
            else:
                old, new = raw, views["拆红包"]
            pairs[name + " · 仅参考"] = old
            label = "硬裁演示 · 禁止导出" if name == WAIST_CUT else name[:-2] + "适配 · 见检查报告"
            pairs[label] = new
        board(
            pairs,
            "越界对照   /   原稿与适配版",
            2,
            folder / "越界对比.png",
            cfg.get("font"),
        )
    mats = {}
    for key in ["封面挂件", "气泡挂件"]:
        for col, l in [("#191919", "深底"), ("#FFFFFF", "浅底")]:
            mat = Image.new("RGBA", images[key].size, col)
            mat.alpha_composite(images[key])
            mats[key + " · " + l] = mat
    board(mats, "透明边缘检查", 2, folder / "边缘检查.png", cfg.get("font"))
