"""Independent corner layers must retain their proportions through rendering."""

import sys
import tempfile
import unittest
from pathlib import Path

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from layout import place_corners, render
from preview import corner_detail


class CornerTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.cfg = {}
        for key, w, h in (("corner_left", 60, 60), ("corner_right", 50, 100)):
            path = Path(temp.name) / (key + ".png")
            tile = Image.new("RGBA", (w + 20, h + 6))
            tile.paste("gold", (10, 3, w + 10, h + 3))
            tile.save(path)
            self.cfg[key] = str(path)

    def test_render_preserves_square_and_tall_motifs(self):
        hero = self.cfg["corner_left"]
        images, _, _ = render(dict(self.cfg, hero=hero, detail=hero, full=hero, crop=[0, 215, 957, 566],
                                   full_box=[200, 650, 800, 1200]))
        art = images["封面挂件"]
        self.assertEqual(art.crop((0, 0, 144, 1746)).getbbox(), (0, 1566, 144, 1710))
        self.assertEqual(art.crop((909, 0, 1053, 1746)).getbbox(), (7, 1450, 137, 1710))
        detail = corner_detail(art)
        self.assertEqual(detail.size, (888, 966))
        for x in (0, 887 - 14):
            self.assertEqual(detail.getpixel((x, 892)), (255, 215, 0))
            self.assertNotEqual(detail.getpixel((x, 894)), (255, 215, 0))

    def test_single_corner_custom_box(self):
        art = Image.new("RGBA", (1053, 1746))
        place_corners(art, dict(corner_left=self.cfg["corner_left"],
                                corner_left_box=[8, 1500, 128, 1600]))
        self.assertEqual(art.getbbox(), (18, 1500, 118, 1600))

    def test_reject_clipping_and_belt_overlap(self):
        art = Image.new("RGBA", (1053, 1746))
        for key, box in (("corner_left_box", [-1, 1500, 144, 1710]),
                         ("corner_left_box", [0, 1500, 145, 1710]),
                         ("corner_right_box", [908, 1450, 1053, 1710]),
                         ("corner_right_box", [909, 1450, 1053, 1747])):
            with self.subTest(box=box), self.assertRaisesRegex(ValueError, key):
                place_corners(art, {**self.cfg, key: box})
