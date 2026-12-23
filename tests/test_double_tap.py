"""Tests for double_tap_claude.py. Nothing is clicked and no call is started."""
import json
import os
import subprocess
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import double_tap_claude as app  # noqa: E402

LOG = b"spa.bluez5.native: RFCOMM receive command but modem not available: AT+"


def stream(name, state="running", kind="Stream/Input/Audio"):
    return {"info": {"state": state, "props": {
        "media.class": kind, "application.name": name}}}


class ReadingTheLog(unittest.TestCase):
    def taps(self, data, piece=4096):
        seen = []
        tap = app.DoubleTap(dry_run=True)
        tap.on_tap = lambda hang_up: seen.append(hang_up)
        read, write = os.pipe()
        try:
            for at in range(0, len(data), piece):
                os.write(write, data[at:at + piece])
                self.assertTrue(tap.read_log(read, None))
        finally:
            os.close(read)
            os.close(write)
        return seen

    def test_start_and_hang_up(self):
        self.assertEqual(self.taps(LOG + b"BVRA=1\n" + LOG + b"CHUP\n"), [False, True])

    def test_lines_that_arrive_in_pieces(self):
        self.assertEqual(self.taps(LOG + b"BVRA=1\n" + LOG + b"CHUP\n", piece=7), [False, True])

    def test_other_lines_do_nothing(self):
        other = (b"spa.bluez5.source.sco: decode failed: -3\n" + LOG + b"VDBTY=1,1,7\n"
                 + LOG + b"BVRA=0\n" + b"someone wrote AT+CHUP\n" + b"\xff\xfe\n")
        self.assertEqual(self.taps(other), [])

    def test_stops_when_the_log_closes(self):
        read, write = os.pipe()
        os.close(write)
        self.assertFalse(app.DoubleTap(True).read_log(read, None))
        os.close(read)


class NoticingACall(unittest.TestCase):
    def on_a_call(self, items):
        done = subprocess.CompletedProcess([], 0, stdout=json.dumps(items).encode())
        with mock.patch.object(app.subprocess, "run", return_value=done):
            return app.on_a_call()

    def test_only_claude_using_the_microphone_counts(self):
        self.assertTrue(self.on_a_call([{}, {"info": None}, stream("Claude")]))
        self.assertFalse(self.on_a_call([stream("Firefox")]))
        self.assertFalse(self.on_a_call([stream("Claude", state="suspended")]))
        self.assertFalse(self.on_a_call([stream("Claude", kind="Stream/Output/Audio")]))


class ActingOnATap(unittest.TestCase):
    def tap(self, calls, hang_up, dry_run=False, ready=True, desktop=None):
        """Tap once. `calls` is what on_a_call() answers, one after another."""
        self.desktop = desktop or mock.Mock()
        self.lines = []
        with mock.patch.object(app, "on_a_call", side_effect=calls), \
                mock.patch.object(app, "Desktop", return_value=self.desktop), \
                mock.patch.object(app, "find_on_screen", return_value=(5, 6, 100, 80)) as find, \
                mock.patch.object(app.time, "sleep"), \
                mock.patch.object(app, "log", lambda *w: self.lines.append(" ".join(map(str, w)))):
            tap = app.DoubleTap(dry_run)
            if ready:
                tap.ready_at = 0
            tap.on_tap(hang_up)
        return [c.args[0] for c in find.call_args_list]

    def test_starts_a_call(self):
        self.assertEqual(self.tap([False, False, True], hang_up=False), ["start"])
        self.desktop.click.assert_called_once_with(5, 6, 100, 80)
        self.desktop.close.assert_called_once()
        self.assertIn("started", self.lines[-1])

    def test_ends_a_call(self):
        self.assertEqual(self.tap([True, False], hang_up=True), ["end"])
        self.assertIn("ended", self.lines[-1])

    def test_never_clicks_when_the_tap_does_not_fit(self):
        self.assertEqual(self.tap([True], hang_up=False), [])
        self.assertEqual(self.tap([False], hang_up=True), [])

    def test_dry_run_and_too_soon_never_click(self):
        self.assertEqual(self.tap([False], hang_up=False, dry_run=True), [])
        self.assertEqual(self.tap([], hang_up=False, ready=False), [])

    def test_a_problem_is_reported_and_not_fatal(self):
        desktop = mock.Mock()
        desktop.bring_claude_forward.side_effect = OSError("no window")
        self.tap([False], hang_up=False, desktop=desktop)
        desktop.click.assert_not_called()
        desktop.close.assert_called_once()
        self.assertIn("no window", self.lines[-1])

    def test_says_so_when_the_call_does_not_change(self):
        self.tap([False] * 9, hang_up=False)
        self.assertIn("did not change", self.lines[-1])


if __name__ == "__main__":
    unittest.main()
