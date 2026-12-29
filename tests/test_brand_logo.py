import unittest
from unittest import mock

from engine import brand_logo


class BrandLogoTest(unittest.TestCase):
    def test_logo_file_is_in_the_repo(self):
        self.assertTrue(brand_logo.LOGO.is_file())

    def test_short_parts_overlay_top_left(self):
        inputs, video = brand_logo.ffmpeg_parts(logo_input=2, kind="short")
        self.assertEqual(inputs, ["-i", str(brand_logo.LOGO)])
        self.assertIn("[2:v]scale=104:104", video[1])
        self.assertIn("overlay=28:28", video[1])
        self.assertEqual(video[-2:], ["-map", "[v]"])

    def test_long_parts_overlay_top_right(self):
        _, video = brand_logo.ffmpeg_parts(logo_input=2, kind="long")
        self.assertIn("overlay=W-w-40:26", video[1])

    def test_off_gives_nothing(self):
        with mock.patch.object(brand_logo, "enabled", return_value=False):
            self.assertEqual(brand_logo.ffmpeg_parts(logo_input=2), ([], []))


if __name__ == "__main__":
    unittest.main()
