"""Check actual encoded bytes, including transparent pixels after quantization."""

import hashlib
import io
import json
import sys
from pathlib import Path

ASSETS = Path(__file__).resolve().parents[1] / "assets" / "20261130"
sys.path.insert(0, str(ASSETS.parents[1] / ".runtime"))
import numpy as np
from PIL import Image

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
    "气泡挂件": boxsize(S["patch"]),
    "红包详情图": boxsize(S["cover"]),
}
PROFILE = (ASSETS / "sRGB.icc").read_bytes()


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
