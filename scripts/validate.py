"""Check actual encoded bytes, including transparent pixels after quantization."""

import hashlib
import io
import json
import sys
from pathlib import Path

ASSETS = Path(__file__).resolve().parents[1] / "assets" / "20261130"
sys.path.insert(0, str(ASSETS.parents[1] / ".runtime"))
import numpy as np
from PIL import Image, ImageDraw

S = json.loads((ASSETS / "layout.json").read_text())


def digest(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def boxsize(box):
    return box[2] - box[0], box[3] - box[1]


def check_assets():
    for name, sha in S["layers"].items():
        if digest(ASSETS / name) != sha:
            raise ValueError("预览图层版本不匹配 " + name)


SIZES = {
    "封面图": boxsize(S["cover"]),
    "封面挂件": tuple(S["frame"]),
    "气泡封面": boxsize(S["background"]),
    "气泡挂件": boxsize(S["patch"]),
    "红包详情图": boxsize(S["cover"]),
}
PROFILE = (ASSETS / "sRGB.icc").read_bytes()


# The cover artwork moves to the base layer below the rounded top corners.
COVER_SPLIT_Y = 155


def exposed_corners(overlay):
    left, top, right, _ = S["cover"]
    alpha = overlay.getchannel("A")
    gaps = []
    for side, x in (("左上角", left), ("右上角", right - 80)):
        region = alpha.crop((x, top, x + 80, COVER_SPLIT_Y))
        if region.getextrema()[0] < 255:
            gaps.append(side)
    return "、".join(gaps)


SIDE_END_Y = 1650
WAIST_CLEAR = (*S["waist"][:3], SIDE_END_Y)
COVER_BOTTOM_Y = 1698
BOTTOM_INSET = 12
left, top, right, _ = S["cover"]
width, height = SIZES["封面挂件"]
bw, bh = SIZES["气泡挂件"]
EDGE_REGIONS = {
    "封面挂件": {
        "上": (0, 0, width, top),
        "下": (0, COVER_BOTTOM_Y, width, height),
        "左": (0, COVER_SPLIT_Y, left, SIDE_END_Y),
        "右": (right, COVER_SPLIT_Y, width, SIDE_END_Y),
    },
    "气泡挂件": {
        "上": (0, 0, bw, S["forbidden"][1]),
        "下": (0, S["forbidden"][3], bw, bh),
    },
}


def bottom_strip():
    """Follow the rounded lower edge of the template, including antialiasing."""
    box = (left, SIDE_END_Y, right, COVER_BOTTOM_Y)
    with Image.open(ASSETS / "belt.png") as belt:
        plate = np.asarray(belt.getchannel("A").crop(box)) > 0
    # Count from the last visible pixel in each column, not from the canvas edge.
    depth = plate[::-1].cumsum(axis=0)[::-1]
    return box, plate & (depth <= BOTTOM_INSET)


def frame_guide():
    """Template coordinates only. Never composited into artwork."""
    guide = Image.new("RGB", (width, height), "#fafafa")
    for side in ("左", "右"):
        guide.paste("#a4d6ff", EDGE_REGIONS["封面挂件"][side])
    guide.paste("#ffb5bf", WAIST_CLEAR)
    for x in (left, right - 80):
        guide.paste("#008564", (x, top, x + 80, COVER_SPLIT_Y))
    box, strip = bottom_strip()
    guide.paste("#008564", box, Image.fromarray(strip))
    return guide


def waist_notes(overlay):
    """Look from the clear area outward, independent of the outer silhouette."""
    x, y, r, b = WAIST_CLEAR
    a = np.asarray(overlay.getchannel("A")) > 48
    notes = []
    for side, band, axis, origin, span in (
        ("左", a[y:b, :x][:, ::-1], "y", y, 160),
        ("右", a[y:b, r:], "y", y, 160),
        ("底", a[b:, x:r].T, "x", x, 320),
    ):
        offsets = band.argmax(axis=1)
        # An empty scanline is a gap, never a straight edge.
        offsets[~band.any(axis=1)] = -1
        for start in range(len(offsets) - span + 1):
            section = offsets[start:start + span]
            if section.min() >= 0 and section.max() - section.min() <= 2:
                notes.append(
                    f"构图提醒：腰封{side}边内轮廓 {axis}={origin + start}–{origin + start + span - 1} "
                    "接近直线，请对照母稿排查矩形硬裁，重画被切平的转折"
                )
                break
    return notes


def bottom_coverage_issues(alpha):
    box, strip = bottom_strip()
    gaps = strip & (np.asarray(alpha.crop(box)) < 255)
    ys, xs = np.nonzero(gaps)
    if not xs.size:
        return []
    return [
        f"封面挂件底边露底风险：下缘向内 {BOTTOM_INSET} px 内有 {xs.size} 个像素未完全覆盖"
        f"（首处 x={left + xs[0]}，y={SIDE_END_Y + ys[0]}），请用不透明底饰包住两下角及中部接缝"
    ]


def flat_stretch(offsets, span):
    """Locate the first long, nearly level section, ignoring sparse outliers."""
    last = len(offsets) - span
    if last < 0:
        return None
    for start in [*range(0, last, span // 8), last]:
        low, high = np.percentile(offsets[start:start + span], [5, 95])
        if high - low <= 6:
            return start
    return None


def cover_bottom_notes(overlay):
    """Prompt visual review of thin trim. Alpha alone cannot prove distortion."""
    # Measure the central span only, excluding the thicker corner turns.
    x0, _, x1, _ = S["waist"]
    band = overlay.getchannel("A").crop((x0, SIDE_END_Y, x1, height))
    thickness = np.median((np.asarray(band) > 48).sum(axis=0))
    if thickness < (height - SIDE_END_Y) * 0.4:
        return [
            f"构图提醒：封面底饰每列可见高度中位数为 {thickness:g} px，"
            "请对照原稿检查是否压扁。保留花朵和吊坠比例，用飘带或藤蔓补足宽度"
        ]
    return []


def bubble_shape_notes(overlay):
    band = np.asarray(overlay.getchannel("A").crop(EDGE_REGIONS["气泡挂件"]["下"])) > 48
    # Scan upward from the bottom. Never join ornaments across transparent gaps.
    boundaries = np.flatnonzero(np.diff(np.pad(band.any(axis=0), 1)))
    for left_x, right_x in boundaries.reshape(-1, 2):
        offsets = band[::-1, left_x:right_x].argmax(axis=0)
        start = flat_stretch(offsets, 120)
        if start is not None:
            x = left_x + start
            return [f"构图提醒：气泡挂件底部 x={x}–{x + 119} 外轮廓接近直线，建议增加下垂、回卷和翻面明暗"]
    return []


def side_shape_notes(overlay):
    """Flag flat stretches of the decoded silhouette, independently of validity."""
    notes = []
    alpha = overlay.getchannel("A")
    for side in ("左", "右"):
        box = EDGE_REGIONS["封面挂件"][side]
        band = np.asarray(alpha.crop(box)) > 48
        if side == "右":
            band = band[:, ::-1]
        # Look from the outside in. Ignore occasional isolated specks or notches.
        offsets = band.argmax(axis=1)
        span = 480
        start = flat_stretch(offsets, span)
        if start is not None:
            y = box[1] + start
            notes.append(
                f"构图提醒：封面挂件{side}侧 y={y}–{y + span - 1} 外轮廓接近直线，"
                "建议用错落的凸起和收腰改变剪影，用叠压和明暗表现厚度"
            )
    return notes


def frame_gaps(overlay):
    """Locate sustained voids between strokes, including open-ended slits."""
    alpha = np.asarray(overlay.getchannel("A"))
    mask = np.zeros(alpha.shape, dtype=bool)
    notes = []
    for side, box in (
        ("左", (0, 0, WAIST_CLEAR[0], height)),
        ("右", (WAIST_CLEAR[2], 0, width, height)),
        ("上", (0, 0, width, COVER_SPLIT_Y)),
        ("下", (0, SIDE_END_Y, width, height)),
    ):
        x, y, r, b = box
        band = alpha[y:b, x:r]
        marks = mask[y:b, x:r]
        # Scan across each rail, from the exterior toward the artwork.
        if side in ("上", "下"):
            band, marks = band.T, marks.T
        if side in ("右", "下"):
            band, marks = band[:, ::-1], marks[:, ::-1]
        solid = band >= 192
        before = np.maximum.accumulate(solid, axis=1)
        after = np.maximum.accumulate(solid[:, ::-1], axis=1)[:, ::-1]
        if side in ("左", "右"):
            # The base itself can be the inner bank of a seam.
            inset = left if side == "左" else width - right
            after[COVER_SPLIT_Y:SIDE_END_Y, :inset] = True
        void = (band <= 48) & before & after
        # Follow sloping gaps by grouping adjacent scan lines, not fixed columns.
        rows, edges = np.nonzero(np.diff(np.pad(void, ((0, 0), (1, 1))), axis=1))
        rows = rows[::2]
        starts, ends = edges[::2], edges[1::2]
        wide = ends - starts >= 4
        lines = np.zeros(len(band), dtype=bool)
        lines[rows[wide]] = True
        sustained = np.zeros_like(lines)
        spans = []
        for first, stop in np.flatnonzero(np.diff(np.pad(lines, 1))).reshape(-1, 2):
            if stop - first < 12:
                continue
            sustained[first:stop] = True
            spans.append(f"{first}–{stop - 1}")
        selected = wide & sustained[rows]
        for i, start, end in zip(rows[selected], starts[selected], ends[selected]):
            marks[i, start:end] = True
        if spans:
            axis = "y" if side in ("左", "右") else "x"
            notes.append(f"构图提醒：封面挂件{side}边疑似孔隙 {axis}=" + "、".join(spans))
    return mask, notes


def frame_issues(alpha):
    """Follow each corner through its own side, without a detour via the other."""
    mid = width // 2
    visible = np.asarray(alpha) > 48
    # Only the outer rails count between the top and bottom ornaments.
    visible[COVER_SPLIT_Y:SIDE_END_Y, left:right] = False
    issues = []
    joins = []
    for side, start, end, anchor in (
        ("左", 0, mid + 1, left),
        ("右", mid, width, right - 1),
    ):
        half = Image.fromarray(visible[:, start:end].astype("uint8")).copy()
        seed = (anchor - start, top)
        if not half.getpixel(seed):
            # The separate corner check already reports this gap.
            return issues
        ImageDraw.floodfill(half, seed, 2)
        reached = np.asarray(half) == 2
        joins.append(reached[:, mid - start])
        if not reached[:top].any():
            issues.append(f"封面挂件{side}侧未接入顶部造型")
        if not reached[COVER_BOTTOM_Y:].any():
            stop = int(np.flatnonzero(reached.any(axis=1))[-1])
            issues.append(f"封面挂件{side}侧在 y={stop} 后断开，未贯通到底部")
    if not issues:
        # Both paths must meet on the same pixels, not merely reach the centre.
        common = joins[0] & joins[1]
        if not common[:COVER_SPLIT_Y].any():
            issues.append("封面挂件顶部未连通左右两侧")
        if not common[SIDE_END_Y:].any():
            issues.append("封面挂件底部未连通左右两侧")
    return issues


def ornament_issues(key, overlay):
    issues = []
    alpha = overlay.getchannel("A")
    if key == "封面挂件":
        gaps = exposed_corners(overlay)
        if gaps:
            issues.append(f"封面挂件{gaps}未完全覆盖")
    missing = []
    for side, box in EDGE_REGIONS[key].items():
        # Ignore faint resampling halos and isolated specks.
        if np.count_nonzero(np.asarray(alpha.crop(box)) > 48) < 64:
            missing.append(side)
    if missing:
        issues.append(key + "缺少可见装饰（" + "、".join(missing) + "）")
    if key == "封面挂件":
        if not issues:
            issues.extend(frame_issues(alpha))
        issues.extend(bottom_coverage_issues(alpha))
    return issues


def check(key, data):
    tag = key.endswith("挂件")
    limit = 300000 if tag else 500000
    if len(data) > limit:
        raise ValueError(key + " 超出字节上限")
    with Image.open(io.BytesIO(data)) as im:
        if (
            im.size != SIZES[key]
            or im.format not in (["PNG"] if tag else ["PNG", "JPEG"])
            or getattr(im, "is_animated", False)
        ):
            raise ValueError(key + " 尺寸、格式或帧数错误")
        im.load()
        a = im.convert("RGBA").getchannel("A")
        if tag and (not a.getbbox() or a.getextrema()[0] != 0):
            raise ValueError(key + " 为空或无透明背景")
        if key == "气泡挂件" and a.crop(S["forbidden"]).getbbox():
            raise ValueError("气泡禁区含非透明像素")
        if key == "封面挂件" and a.crop(S["waist"]).getbbox():
            return "腰封遮挡风险"
    return "通过"


def encode(folder, key, im):
    tag = key.endswith("挂件")
    if im.size != SIZES[key]:
        raise ValueError(key + " 尺寸不符")
    if tag:
        im = im.convert("RGBA")
        if key == "气泡挂件" and im.getchannel("A").crop(S["forbidden"]).getbbox():
            raise ValueError("气泡越界，需先适配")
    else:
        im = im.convert("RGB")

    def options():
        yield im, "PNG", {}
        if tag:
            for n in [256, 192, 128, 96, 64, 48, 32, 16]:
                q = im.quantize(
                    n, method=Image.Quantize.FASTOCTREE, dither=Image.Dither.NONE
                )
                # Preserve exact transparency even for near-transparent palette entries.
                z = np.asarray(im.getchannel("A")) == 0
                idx = np.asarray(q)[z][0]
                q.putpalette(q.getpalette("RGBA"), "RGBA")
                palette = q.getpalette("RGBA")
                palette[4 * int(idx) + 3] = 0
                q.putpalette(palette, "RGBA")
                yield q, "PNG", {"colors": n}
        else:
            for n in range(96, 55, -4):
                yield im, "JPEG", {"quality": n}

    for img, fmt, kw in options():
        buf = io.BytesIO()
        img.save(buf, fmt, optimize=True, icc_profile=PROFILE, **kw)
        data = buf.getvalue()
        if len(data) > (300000 if tag else 500000):
            continue
        state = check(key, data)
        path = folder / (key + (".png" if fmt == "PNG" else ".jpg"))
        path.write_bytes(data)
        return {
            "file": path.name,
            "size": im.size,
            "bytes": len(data),
            "state": state,
            "encoding": kw,
        }
    raise ValueError(key + " 压缩后仍超限，请简化纹理或减少挂件面积后重新预览")
