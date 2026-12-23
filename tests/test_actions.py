"""Tests for actions.py. Nothing is clicked and no call is started."""
import json
import os
import subprocess
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import actions  # noqa: E402


def stream(name, state="running", kind="Stream/Input/Audio"):
    return {"info": {"state": state, "props": {
        "media.class": kind, "application.name": name}}}


class NoticingACall(unittest.TestCase):
    def on_a_call(self, items):
        done = subprocess.CompletedProcess([], 0, stdout=json.dumps(items).encode())
        with mock.patch.object(actions.subprocess, "run", return_value=done):
            return actions.on_a_call()

    def test_only_claude_using_the_microphone_counts(self):
        self.assertTrue(self.on_a_call([{}, {"info": None}, stream("Claude")]))
        self.assertFalse(self.on_a_call([stream("Firefox")]))
        self.assertFalse(self.on_a_call([stream("Claude", state="suspended")]))
        self.assertFalse(self.on_a_call([stream("Claude", kind="Stream/Output/Audio")]))


class ChangingACall(unittest.TestCase):
    def setUp(self):
        self.desktop = mock.Mock()
        self.find = mock.Mock(return_value=(5, 6, 100, 80))
        self.log = mock.Mock()
        for name, fake in (("Desktop", lambda: self.desktop), ("find_on_screen", self.find),
                           ("log", self.log)):
            patch = mock.patch.object(actions, name, fake)
            patch.start()
            self.addCleanup(patch.stop)
        patch = mock.patch.object(actions.time, "sleep")
        patch.start()
        self.addCleanup(patch.stop)

    def run_action(self, name, calls):
        """`calls` is what on_a_call() answers, one after another."""
        with mock.patch.object(actions, "on_a_call", side_effect=calls):
            actions.ACTIONS[name]()

    def test_starts_and_ends(self):
        self.run_action("start-call", [False, False, True])
        self.run_action("end-call", [True, False])
        self.assertEqual([c.args[0] for c in self.find.call_args_list], ["start", "end"])
        self.desktop.click.assert_called_with(5, 6, 100, 80)
        self.assertEqual(self.desktop.close.call_count, 2)

    def test_never_clicks_when_there_is_nothing_to_do(self):
        self.run_action("start-call", [True])
        self.run_action("end-call", [False])
        self.run_action("none", [])
        self.desktop.click.assert_not_called()

    def test_lets_go_of_the_desktop_after_a_problem(self):
        self.desktop.bring_claude_forward.side_effect = OSError("no window")
        with self.assertRaisesRegex(OSError, "no window"):
            self.run_action("start-call", [False])
        self.desktop.click.assert_not_called()
        self.desktop.close.assert_called_once()

    def test_says_so_when_the_call_does_not_change(self):
        with self.assertRaisesRegex(OSError, "did not change"):
            self.run_action("start-call", [False] * (actions.CHECKS + 1))


if __name__ == "__main__":
    unittest.main()
