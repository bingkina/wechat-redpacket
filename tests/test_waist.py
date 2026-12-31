"""Check template planning, source conflicts and the decoded inner contour."""

import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from export import prepare, deliver
from validate import frame_guide, waist_notes, WAIST_CLEAR


def rim():
    art = Image.new("RGBA", (1053, 1746))
    art.paste("gold", (16, 60, 1037, 1718))
    ImageDraw.Draw(art).rounded_rectangle((94, 156, 958, 1679), 90, fill=(0, 0, 0, 0))
    return art


def curve_waist(art):
    for y in range(1326, 1650):
        inset = int(20 * ((y - 1488) / 162) ** 2)
        art.paste((0, 0, 0, 0), (144-inset, y, 909+inset, y+1))
    for x in range(144, 909):
        inset = int(30 * ((x - 526) / 383) ** 2)
        art.paste((0, 0, 0, 0), (x, 1650, x+1, 1650+inset))


class WaistTests(unittest.TestCase):
    def test_guide(self):
        guide = frame_guide()
        self.assertEqual(guide.size, (1053, 1746))
        self.assertEqual(guide.crop(WAIST_CLEAR).getcolors(), [(765 * 324, (255, 181, 191))])
        self.assertEqual(guide.getpixel((48, 114)), guide.getpixel((526, 1686)))
        self.assertNotEqual(guide.getpixel((526, 1685)), guide.getpixel((526, 1686)))

    def test_inner_edges_even_with_clear_waist(self):
        art = rim()
        art.paste("gold", (20, 1326, 1030, 1700))
        art.paste((0, 0, 0, 0), WAIST_CLEAR)
        self.assertEqual(len(waist_notes(art)), 3)
        self.assertEqual(waist_notes(Image.new("RGBA", art.size)), [])
        curve_waist(art)
        self.assertEqual(waist_notes(art), [])

    def setup_design(self, folder):
        cfg = folder / "design.json"
        hero = Image.new("RGBA", (102, 102))
        hero.paste("gold", (1, 1, 101, 101))
        hero.save(folder / "hero.png")
        bubble = Image.new("RGBA", (480, 384))
        for y in (40, 322):
            bubble.paste("gold", (100, y, 380, y+40))
        bubble.save(folder / "bubble.png")
        cfg.write_text(json.dumps(dict(hero="hero.png", detail="hero.png", full="hero.png",
                                       full_box=[166, 607, 887, 1212],
                                       decoration="rim.png", bubble="bubble.png")))
        return cfg

    def test_cut_is_comparison_only_even_when_frame_passes(self):
        with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stdout(io.StringIO()):
            folder = Path(tmp)
            cfg = self.setup_design(folder)
            art = rim()
            art.putpixel((144, 1326), (255, 200, 0, 1))
            art.save(folder / "rim.png")
            version = prepare(cfg)
            package = folder / ".wechat-redpacket" / version / "package"
            report = (package / "检查报告.txt").read_text()
            self.assertIn("四边连通", report)
            self.assertIn("仅供对比", report)
            self.assertTrue((package / "02-效果预览/越界对比.png").exists())
            with self.assertRaisesRegex(ValueError, "腰封硬裁"):
                deliver(cfg, version, folder / "blocked.zip", reviewed=version)
            self.assertFalse((folder / "blocked.zip").exists())

    def test_review_is_bound_to_current_preview(self):
        with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stdout(io.StringIO()):
            folder = Path(tmp)
            cfg = self.setup_design(folder)
            art = rim()
            art.save(folder / "rim.png")
            version = prepare(cfg)
            dest = folder / "test.zip"
            with self.assertRaisesRegex(ValueError, "腰封左边内轮廓"):
                deliver(cfg, version, dest)
            with self.assertRaisesRegex(ValueError, "复核版本"):
                deliver(cfg, version, dest, reviewed="0" * 20)
            self.assertFalse(dest.exists())
            deliver(cfg, version, dest, reviewed=version)
            self.assertTrue(dest.exists())

    def test_gap_alone_requires_review_and_clean_frame_does_not(self):
        with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stdout(io.StringIO()):
            folder = Path(tmp)
            cfg = self.setup_design(folder)
            art = rim()
            art.paste("gold", (20, 1326, 1030, 1700))
            curve_waist(art)
            art.save(folder / "rim.png")
            clean = prepare(cfg)
            deliver(cfg, clean, folder / "clean.zip")
            art.paste((0, 0, 0, 0), (24, 500, 34, 650))
            art.save(folder / "rim.png")
            version = prepare(cfg)
            dest = folder / "review.zip"
            with self.assertRaisesRegex(ValueError, "当前预览版本"):
                deliver(cfg, clean, dest, reviewed=clean)
            with self.assertRaisesRegex(ValueError, "疑似孔隙"):
                deliver(cfg, version, dest)
            deliver(cfg, version, dest, reviewed=version)
            report = folder / ".wechat-redpacket" / version / "package" / "检查报告.txt"
            original = report.read_bytes()
            report.write_text("changed")
            with self.assertRaisesRegex(ValueError, "已变更"):
                deliver(cfg, version, dest, reviewed=version)
            report.write_bytes(original)
            cfg.write_text("{}")
            with self.assertRaisesRegex(ValueError, "已变更"):
                deliver(cfg, version, dest, reviewed=version)
