"""Regression checks for the decoded cover ornament."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from validate import SIZES, ornament_issues
from PIL import Image


class FrameTests(unittest.TestCase):
    def setUp(self):
        self.frame = Image.new("RGBA", SIZES["封面挂件"])
        for box in (
            (20, 60, 1030, 155),
            (20, 155, 45, 1680),
            (1006, 155, 1030, 1680),
            (20, 1680, 1030, 1720),
        ):
            self.frame.paste("gold", box)

    def test_outer_margin_is_allowed(self):
        self.assertEqual(ornament_issues("封面挂件", self.frame), [])

    def test_each_path_is_required(self):
        for box, message in (
            ((0, 902, 48, 903), "左侧在 y=901"),
            ((1005, 1668, 1053, 1669), "右侧在 y=1667"),
            ((526, 0, 527, 155), "顶部未连通"),
            ((526, 1650, 527, 1746), "底部未连通"),
        ):
            with self.subTest(box=box):
                broken = self.frame.copy()
                broken.paste((255, 255, 255, 48), box)
                self.assertIn(message, "".join(ornament_issues("封面挂件", broken)))

    def test_occupied_rows_can_still_be_disconnected(self):
        self.frame.paste((0, 0, 0, 0), (20, 800, 45, 810))
        self.frame.paste("gold", (1, 800, 15, 810))
        self.assertIn("左侧", "".join(ornament_issues("封面挂件", self.frame)))


if __name__ == "__main__":
    unittest.main()
