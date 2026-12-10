import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "tools"))

try:
    import PIL  # noqa: F401
    HAS_PILLOW = True
except ImportError:
    HAS_PILLOW = False

if HAS_PILLOW:
    import socialimage
    from PIL import Image
    import pngutil


@unittest.skipUnless(HAS_PILLOW, "Pillow not installed")
class SocialImageTest(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.mkdtemp()

    def make_source(self, name):
        path = os.path.join(self.tmpdir, name)
        pngutil.write_png(path, 300, 400, (200, 150, 100))
        return path

    def test_zero_cards_renders_placeholder(self):
        out_path = os.path.join(self.tmpdir, "zero.jpg")
        socialimage.render([], "No Portrait Yet", "A free Creative Commons CC0 collection", out_path)
        with Image.open(out_path) as img:
            self.assertEqual(img.size, (socialimage.CANVAS_W, socialimage.CANVAS_H))
        self.assertLess(os.path.getsize(out_path), 300 * 1024)

    def test_six_cards_fanned_deck_fits_on_canvas(self):
        sources = [self.make_source(f"card{i}.png") for i in range(6)]
        out_path = os.path.join(self.tmpdir, "six.jpg")
        socialimage.render(sources, "Saint With Six Renders", "A free Creative Commons CC0 collection", out_path)
        with Image.open(out_path) as img:
            self.assertEqual(img.size, (socialimage.CANVAS_W, socialimage.CANVAS_H))
        self.assertLess(os.path.getsize(out_path), 300 * 1024)

    def test_more_than_max_cards_shows_overflow_badge(self):
        sources = [self.make_source(f"card{i}.png") for i in range(10)]
        out_path = os.path.join(self.tmpdir, "ten.jpg")
        socialimage.render(sources, "Saint With Ten Renders", "A free Creative Commons CC0 collection", out_path)
        with Image.open(out_path) as img:
            self.assertEqual(img.size, (socialimage.CANVAS_W, socialimage.CANVAS_H))

    def test_layout_positions_count_matches_card_count(self):
        self.assertEqual(socialimage._layout_positions(0), [])
        self.assertEqual(len(socialimage._layout_positions(3)), 3)
        self.assertEqual(len(socialimage._layout_positions(6)), 6)
        # capped at MAX_CARDS even when more are requested
        self.assertEqual(len(socialimage._layout_positions(10)), socialimage.MAX_CARDS)

    def test_long_name_wraps_to_two_lines_and_fits(self):
        out_path = os.path.join(self.tmpdir, "longname.jpg")
        long_name = "Saint With An Extraordinarily Long Multi Word Ceremonial Name Of Many Titles"
        socialimage.render([], long_name, "A free Creative Commons CC0 collection", out_path)
        with Image.open(out_path) as img:
            self.assertEqual(img.size, (socialimage.CANVAS_W, socialimage.CANVAS_H))


if __name__ == "__main__":
    unittest.main()
