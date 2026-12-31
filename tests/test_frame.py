"""Regression checks for the decoded cover ornament."""

import io
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from validate import frame_gaps, SIZES, ornament_issues, side_shape_notes, cover_bottom_notes, bubble_shape_notes, check
from PIL import Image


class FrameTests(unittest.TestCase):
    def setUp(self):
        self.frame = Image.new("RGBA", SIZES["封面挂件"])
        for box in (
            (20, 60, 1030, 155),
            (20, 155, 45, 1680),
            (1006, 155, 1030, 1680),
            (20, 1680, 1030, 1720),
            (20, 1660, 100, 1680),
            (950, 1660, 1030, 1680),
        ):
            self.frame.paste("gold", box)

    def test_connected_gaps_on_all_four_sides(self):
        for box, label in (
            ((28, 1400, 32, 1412), "左边疑似孔隙 y=1400–1411"),
            ((1014, 930, 1018, 942), "右边疑似孔隙 y=930–941"),
            ((310, 93, 322, 97), "上边疑似孔隙 x=310–321"),
            ((600, 1702, 612, 1706), "下边疑似孔隙 x=600–611"),
        ):
            with self.subTest(box=box):
                broken = self.frame.copy()
                broken.paste((0, 0, 0, 48), box)
                self.assertEqual(ornament_issues("封面挂件", broken), [])
                mask, notes = frame_gaps(broken)
                self.assertIn(label, "".join(notes))
                self.assertEqual(Image.fromarray(mask).getbbox(), box)
                self.assertEqual(mask.sum(), 48)

    def test_open_branch_and_plate_seam(self):
        self.frame.paste("gold", (65, 1400, 75, 1470))
        self.frame.paste("gold", (40, 1400, 75, 1410))
        self.frame.paste((0, 0, 0, 0), (1006, 800, 1014, 860))
        mask, notes = frame_gaps(self.frame)
        self.assertEqual(len(notes), 2)
        self.assertTrue(mask[1430, 59])
        self.assertTrue(mask[830, 1005])
        self.assertFalse(mask[830, 1004])
        self.assertFalse(mask[1430, 80])

    def test_clear_center_margins_and_minor_notches(self):
        self.frame.paste((0, 0, 0, 0), (30, 500, 33, 800))
        self.frame.paste((0, 0, 0, 0), (30, 810, 37, 821))
        mask, notes = frame_gaps(self.frame)
        self.assertFalse(mask.any())
        self.assertEqual(notes, [])

    def test_gap_highlight_is_preview_only(self):
        from preview import gap_detail
        self.frame.paste((0, 0, 0, 0), (28, 400, 34, 440))
        mask, _ = frame_gaps(self.frame)
        view = self.frame.copy()
        result = gap_detail(view, mask)
        self.assertEqual(result.getpixel((30, 410)), (237, 231, 221))
        self.assertEqual(result.getpixel((result.width - view.width + 30, 410)), (0, 255, 229))
        self.assertEqual(view.getpixel((30, 410))[3], 0)

    def test_thin_bottom_warns_even_with_large_corners_and_pendant(self):
        self.assertEqual(cover_bottom_notes(self.frame), [])
        self.frame.paste((0, 0, 0, 0), (144, 1710, 909, 1720))
        self.frame.paste("gold", (490, 1650, 562, 1746))
        self.assertEqual(ornament_issues("封面挂件", self.frame), [])
        self.assertIn("30 px", cover_bottom_notes(self.frame)[0])


    def test_connected_trim_must_cover_decoded_lower_edge(self):
        for x, y, opacity in ((48, 1683, 0), (526, 1697, 254), (1004, 1680, 0),
                              (300, 1686, 254)):
            with self.subTest(x=x, y=y):
                broken = self.frame.copy()
                broken.putpixel((x, y), (255, 215, 0, opacity))
                data = io.BytesIO()
                broken.save(data, "PNG")
                with Image.open(data) as decoded:
                    issues = ornament_issues("封面挂件", decoded.convert("RGBA"))
                self.assertIn(f"x={x}，y={y}", "".join(issues))

    def test_plate_interior_and_outside_curve_can_remain_clear(self):
        for xy in ((526, 1685), (48, 1697), (526, 1698)):
            self.frame.putpixel(xy, (0, 0, 0, 0))
        self.assertEqual(ornament_issues("封面挂件", self.frame), [])

    def test_translucent_top_corner(self):
        self.frame.putpixel((48, 114), (255, 215, 0, 254))
        self.assertIn("左上角", "".join(ornament_issues("封面挂件", self.frame)))

    def test_outer_margin_is_allowed(self):
        self.assertEqual(ornament_issues("封面挂件", self.frame), [])

    def test_straight_sides_only_warn(self):
        self.assertEqual(len(side_shape_notes(self.frame)), 2)
        self.frame.paste("gold", (2, 870, 22, 871))
        self.assertEqual(len(side_shape_notes(self.frame)), 2)

    def test_independent_silhouettes(self):
        for y in range(155, 1650, 240):
            self.frame.paste("gold", (2, y, 22, y + 90))
        notes = side_shape_notes(self.frame)
        self.assertEqual(len(notes), 1)
        self.assertIn("右侧", notes[0])
        for y in range(220, 1650, 240):
            self.frame.paste("gold", (1028, y, 1050, y + 90))
        self.assertEqual(side_shape_notes(self.frame), [])
        self.assertEqual(ornament_issues("封面挂件", self.frame), [])

    def test_bubble_bottom_shape(self):
        bubble = Image.new("RGBA", SIZES["气泡挂件"])
        bubble.paste("gold", (80, 312, 320, 360))
        self.assertTrue(bubble_shape_notes(bubble))
        bubble.paste((0, 0, 0, 0), (180, 312, 220, 360))
        self.assertEqual(bubble_shape_notes(bubble), [])
        for x in range(80, 320):
            bubble.paste("gold", (x, 312, x + 1, 380 - abs(x - 200) // 3))
        self.assertEqual(bubble_shape_notes(bubble), [])

    def test_bubble_forbidden_rows(self):
        for y in (96, 311):
            bubble = Image.new("RGBA", SIZES["气泡挂件"])
            bubble.putpixel((20, y), (255, 255, 255, 1))
            data = io.BytesIO()
            bubble.save(data, "PNG")
            with self.assertRaisesRegex(ValueError, "禁区"):
                check("气泡挂件", data.getvalue())

    def test_each_path_is_required(self):
        for box, message in (
            ((0, 902, 48, 903), "左侧在 y=901"),
            ((950, 1668, 1053, 1669), "右侧在 y=1667"),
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
