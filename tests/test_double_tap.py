"""Tests for double_tap_claude.py and settings.py. No action is really run."""
import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import double_tap_claude as app  # noqa: E402
import settings  # noqa: E402

LOG = b"spa.bluez5.native: RFCOMM receive command but modem not available: AT+"
NOW = {"settle": 0, "cooldown": 0}


def default(section):
    return settings.load("/no/such/file")[section]


class ReadingTheLog(unittest.TestCase):
    def actions(self, data, piece=4096):
        seen = []
        gestures = app.Gestures(default("gestures"), NOW)
        gestures.run = seen.append
        read, write = os.pipe()
        try:
            for at in range(0, len(data), piece):
                os.write(write, data[at:at + piece])
                self.assertTrue(gestures.read_log(read, None))
        finally:
            os.close(read)
            os.close(write)
        return seen

    def test_start_and_hang_up(self):
        both = LOG + b"BVRA=1\n" + LOG + b"CHUP\n"
        self.assertEqual(self.actions(both), ["start-call", "end-call"])
        self.assertEqual(self.actions(both, piece=7), ["start-call", "end-call"])

    def test_other_lines_do_nothing(self):
        other = (b"spa.bluez5.source.sco: decode failed: -3\n" + LOG + b"VDBTY=1,1,7\n"
                 + LOG + b"BVRA=0\n" + b"someone wrote AT+CHUP\n" + b"\xff\xfe\n")
        self.assertEqual(self.actions(other), [])

    def test_says_so_when_the_log_closes(self):
        closed = mock.Mock()
        read, write = os.pipe()
        os.close(write)
        gestures = app.Gestures(default("gestures"), NOW, on_close=closed)
        self.assertFalse(gestures.read_log(read, None))
        os.close(read)
        closed.assert_called_once()


class RunningActions(unittest.TestCase):
    def setUp(self):
        self.action = mock.Mock()
        for patch in (mock.patch.dict(app.ACTIONS, {"test": self.action}),
                      mock.patch.object(app, "log")):
            patch.start()
            self.addCleanup(patch.stop)

    def test_runs_the_chosen_action(self):
        app.Gestures({"X": "test"}, NOW).run("test")
        self.action.assert_called_once_with()

    def test_waits_after_connecting_and_after_a_tap(self):
        app.Gestures({}, {"settle": 60, "cooldown": 0}).run("test")
        self.action.assert_not_called()
        gestures = app.Gestures({}, {"settle": 0, "cooldown": 60})
        gestures.run("test")
        gestures.run("test")
        self.action.assert_called_once()

    def test_dry_run_does_nothing(self):
        app.Gestures({}, NOW, dry_run=True).run("test")
        self.action.assert_not_called()

    def test_a_problem_is_not_fatal(self):
        self.action.side_effect = OSError("no window")
        app.Gestures({}, NOW).run("test")
        self.assertIn("no window", str(app.log.call_args))

    def test_refuses_an_unknown_action(self):
        with self.assertRaisesRegex(ValueError, "make-tea"):
            app.Gestures({"X": "make-tea"}, NOW)


class Settings(unittest.TestCase):
    def load(self, text):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "own.toml")
            with open(path, "w") as f:
                f.write(text)
            return settings.load(path)

    def test_the_defaults_are_usable(self):
        app.Gestures(default("gestures"), default("timing"))
        self.assertTrue(default("earbuds")["names"])

    def test_own_copy_changes_only_what_it_names(self):
        own = self.load('[gestures]\n"CHUP" = "none"\n')
        self.assertEqual(own["gestures"], {"BVRA=1": "start-call", "CHUP": "none"})
        self.assertEqual(own["timing"], default("timing"))

    def test_mistakes_are_reported(self):
        for text in ("[gesture]\na = 1\n", "names = 3\n", "[broken"):
            with self.subTest(text), self.assertRaises(ValueError):
                self.load(text)


if __name__ == "__main__":
    unittest.main()
