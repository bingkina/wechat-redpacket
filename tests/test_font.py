"""Check real glyph coverage and preview fallback with a Latin font."""
import sys
import tempfile
import unittest
from pathlib import Path

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from layout import font
from preview import board

LATIN = next((p for p in (
    "/System/Library/Fonts/Supplemental/Arial.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "C:/Windows/Fonts/arial.ttf",
) if Path(p).is_file()), None)


class FontTests(unittest.TestCase):
    @unittest.skipUnless(LATIN, "需要英文字体")
    def test_select_by_actual_label(self):
        self.assertEqual(font(36, LATIN, "ROMAN").path, LATIN)
        self.assertNotEqual(font(36, LATIN, "ROMAN 花庭").path, LATIN)

    @unittest.skipUnless(LATIN, "需要英文字体")
    def test_chinese_board_matches_system_font(self):
        items = {"整体造型": Image.new("RGBA", (16, 16), "gold")}
        with tempfile.TemporaryDirectory() as tmp:
            a, b = Path(tmp) / "a.png", Path(tmp) / "b.png"
            board(items, "微信红包", 2, a, LATIN)
            board(items, "微信红包", 2, b)
            self.assertEqual(a.read_bytes(), b.read_bytes())

    def test_unsupported_text_fails_clearly(self):
        with self.assertRaisesRegex(ValueError, "中文字体"):
            font(36, text="\U0010ffff")
