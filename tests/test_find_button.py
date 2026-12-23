"""Tests for find_button.py, using made-up screens instead of real pictures."""
import os
import sys
import unittest
from unittest import mock

import numpy as np
from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import find_button as fb  # noqa: E402


def button(name):
    with Image.open(os.path.join(fb.HERE, "buttons", name + ".png")) as picture:
        return picture.convert("RGB")


def screen(*placed):
    """A dark, slightly noisy screen with pictures placed on it."""
    noise = np.random.default_rng(1).integers(20, 40, (480, 640, 3), dtype=np.uint8)
    picture = Image.fromarray(noise)
    for item, where in placed:
        picture.paste(item, where)
    return picture


class Finding(unittest.TestCase):
    def test_finds_each_button_and_clicks_inside_it(self):
        for name in ("start", "end"):
            with self.subTest(name):
                item = button(name)
                with mock.patch.object(fb, "take_picture", return_value=screen((item, (300, 200)))):
                    x, y, width, height = fb.find_on_screen(name)
                self.assertEqual((width, height), (640, 480))
                self.assertEqual(x, 300 + item.width // 2 + fb.CLICK_OFFSET[name])
                self.assertEqual(y, 200 + item.height // 2)
                self.assertTrue(300 <= x < 300 + item.width)

    def test_refuses_when_the_button_is_not_there(self):
        for name, other in (("start", "end"), ("end", "start")):
            for shown in (screen(), screen((button(other), (300, 200)))):
                with self.subTest(name), \
                        mock.patch.object(fb, "take_picture", return_value=shown), \
                        self.assertRaises(OSError):
                    fb.find_on_screen(name)

    def test_a_blank_screen_is_not_a_match(self):
        blank = Image.new("RGB", (640, 480))
        self.assertLess(fb.find(blank, button("end"))[0], fb.SURE)


if __name__ == "__main__":
    unittest.main()
