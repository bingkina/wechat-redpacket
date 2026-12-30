"""Check chat artwork in template coordinates and after compression."""

import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from layout import chat_cover, layer_chat
from validate import check, encode


class ChatTests(unittest.TestCase):
    def test_continuous_art_survives_split_and_encoding(self):
        base = Image.new("RGBA", (720, 264), "navy")
        art = Image.new("RGBA", (480, 384))
        art.paste((255, 90, 0, 120), (100, 10, 150, 370))
        cover, patch, original = layer_chat(base, art)
        self.assertEqual(original, (base, art))
        self.assertIsNone(patch.getchannel("A").crop((0, 96, 480, 312)).getbbox())
        self.assertIsNone(layer_chat(cover, patch)[2])
        expected = Image.new("RGBA", (735, 384))
        expected.paste("navy", (15, 60, 735, 324))
        expected.alpha_composite(art, (243, 0))
        actual = Image.new("RGBA", expected.size)
        with tempfile.TemporaryDirectory() as tmp:
            for key, image, pos in (
                ("气泡封面", cover, (15, 60)),
                ("气泡挂件", patch, (243, 0)),
            ):
                meta = encode(Path(tmp), key, image)
                with Image.open(Path(tmp) / meta["file"]) as decoded:
                    actual.alpha_composite(decoded.convert("RGBA"), pos)
        self.assertEqual(actual.tobytes(), expected.tobytes())

    def test_independent_image_and_crop(self):
        main = Image.new("RGBA", (957, 1278))
        main.paste("red", (0, 215, 957, 566))
        cfg = {"crop": [0, 215, 957, 566]}
        self.assertEqual(chat_cover(cfg, main).getpixel((0, 0)), (255, 0, 0, 255))
        cfg["crop"] = [0, 0, 50, 50]
        with self.assertRaisesRegex(ValueError, "宽高比"):
            chat_cover(cfg, main)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "chat.png"
            cfg["bubble_cover"] = path
            Image.new("RGBA", (720, 264)).save(path)
            with self.assertRaisesRegex(ValueError, "不透明"):
                chat_cover(cfg, main)
            Image.new("RGB", (800, 264), "green").save(path)
            image = chat_cover(cfg, main)
            self.assertEqual(image.size, (720, 264))
            self.assertEqual(image.getpixel((0, 0)), (0, 128, 0, 255))

    def test_large_png_uses_jpeg(self):
        noise = np.random.default_rng(32).integers(256, size=(264, 720, 3), dtype=np.uint8)
        with tempfile.TemporaryDirectory() as tmp:
            info = encode(Path(tmp), "气泡封面", Image.fromarray(noise))
            self.assertEqual(info["file"], "气泡封面.jpg")
            self.assertLessEqual(info["bytes"], 500000)
            with self.assertRaisesRegex(ValueError, "超出"):
                check("气泡封面", bytes(500001))
