"""Tests for find_button.py, using made-up screens instead of real pictures."""
import os
import sys
import tempfile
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
    def setUp(self):
        fb.last_seen.clear()

    def test_looks_in_the_same_place_first(self):
        shown = screen((button("end"), (300, 200)))
        with mock.patch.object(fb, "take_picture", return_value=shown):
            first = fb.find_on_screen("end")
            with mock.patch.object(fb, "find", wraps=fb.find) as find:
                self.assertEqual(fb.find_on_screen("end"), first)
        self.assertEqual(find.call_count, 1)
        self.assertLess(find.call_args.args[0].width, 100)

    def test_finds_a_button_that_moved_even_to_the_edge(self):
        item = button("end")
        for where in ((300, 200), (10, 20), (0, 0), (640 - item.width, 480 - item.height)):
            with self.subTest(where), \
                    mock.patch.object(fb, "take_picture", return_value=screen((item, where))):
                x, y = fb.find_on_screen("end")[:2]
                self.assertEqual((x, y), (where[0] + item.width // 2, where[1] + item.height // 2))

    def test_tries_every_picture_of_a_button(self):
        shown = screen((button("end"), (300, 200)))
        middle = 300 + button("end").width // 2
        with tempfile.TemporaryDirectory() as folder:
            os.mkdir(os.path.join(folder, "buttons"))
            button("start").save(os.path.join(folder, "buttons", "talk.png"))
            button("end").save(os.path.join(folder, "buttons", "talk-light.png"))
            with mock.patch.object(fb, "HERE", folder), \
                    mock.patch.object(fb, "take_picture", return_value=shown):
                self.assertEqual(fb.find_on_screen("talk")[0], middle)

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
