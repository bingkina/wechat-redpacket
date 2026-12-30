"""Inspect official smart objects and extract local preview-only layers."""

import hashlib
import io
import json
import sys
import zipfile
from pathlib import Path

from PIL import Image
from psd_tools import PSDImage

ROOT = Path(__file__).resolve().parents[1] / "assets" / "20261130"


def read_template(path, out):
    with zipfile.ZipFile(path) as z:

        def doc(name):
            [f] = [
                s
                for s in z.namelist()
                if s.endswith("/" + name + ".psd") and "__MACOSX" not in s
            ]
            return PSDImage.open(io.BytesIO(z.read(f)))

        c = doc("封面图（含封面挂件）")
        b = doc("红包气泡（含气泡挂件）")
        d = doc("红包详情页")

    def zone(layer):
        obj = PSDImage.open(io.BytesIO(layer.smart_object.data))
        mask = obj[0].mask
        if (
            mask.disabled
            or mask.topil().getextrema() != (0, 0)
            or mask.background_color != 255
        ):
            raise ValueError("蒙版结构已变更")
        return mask.bbox

    spec = {
        "version": "20261130",
        "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        "cover": c[1].bbox,
        "frame": c.size,
        "waist": zone(c[3]),
        "bubble": b.size,
        "background": b[0][0].bbox,
        "patch": b[0][2].bbox,
        "forbidden": zone(b[0][2]),
        "detail": d.size,
        "offsets": [g[0].top for g in d],
    }
    print(json.dumps(spec))
    if (
        spec["sha256"]
        != "d4380a7dfb94ce10ce391bcaa2477779cce4f24c2593c1429b1070f817eb0d21"
    ):
        raise ValueError("模板版本变化，需复核坐标及图层后单独建版")
    out.mkdir(parents=True, exist_ok=True)

    def overlay(name, size, layers):
        im = Image.new("RGBA", size)
        for l in layers:
            im.alpha_composite(l.topil().convert("RGBA"), l.offset)
        im.save(out / (name + ".png"), optimize=True)

    overlay("belt", c.size, [c[2]])
    overlay("controls", c.size, list(c[4])[1:])
    overlay("shape", c.size, [c[0]])
    for i, g in enumerate(b):
        overlay("chat" + str(i), b.size, [g[1]])
        m = g[0].mask
        mask = Image.new("L", b.size, m.background_color)
        mask.paste(m.topil(), m.bbox[:2])
        mask.save(out / f"clip{i}.png")
    for i, g in enumerate(d):
        overlay("ui" + str(i), d.size, [g[1]])
    spec["layers"] = {
        f.name: hashlib.sha256(f.read_bytes()).hexdigest()
        for f in sorted(out.glob("*.png"))
    }
    (out / "layout.json").write_text(json.dumps(spec, indent=2))


if __name__ == "__main__":
    read_template(Path(sys.argv[1]), Path(sys.argv[2]) if len(sys.argv) > 2 else ROOT)
