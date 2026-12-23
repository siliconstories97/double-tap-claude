"""Tests for desktop.py, using a small stand-in for the Wayland desktop."""
import os
import socket
import struct
import sys
import tempfile
import threading
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import desktop  # noqa: E402

NAMES = {1: "wl_seat", 2: "zwlr_foreign_toplevel_manager_v1",
         3: "zwlr_virtual_pointer_manager_v1"}


def text(value):
    raw = value.encode() + b"\0"
    return struct.pack("=I", len(raw)) + raw + b"\0" * (-len(raw) % 4)


class FakeDesktop(threading.Thread):
    """Answers just enough of the Wayland protocol, and notes what was asked."""

    def __init__(self, path, windows, obeys=True):
        super().__init__(daemon=True)
        self.windows, self.obeys = windows, obeys
        self.bound, self.requests = {}, []
        self.server = socket.socket(socket.AF_UNIX)
        self.server.bind(path)
        self.server.listen(1)

    def event(self, obj, opcode, body=b""):
        self.link.sendall(struct.pack("=II", obj, (8 + len(body)) << 16 | opcode) + body)

    def state(self, window, active):
        states = struct.pack("=I", desktop.ACTIVATED) if active else b""
        self.event(window, 4, struct.pack("=I", len(states)) + states)

    def run(self):
        self.link, _ = self.server.accept()
        data = b""
        while chunk := self.link.recv(65536):
            data += chunk
            while len(data) >= 8:
                obj, head = struct.unpack_from("=II", data)
                size = head >> 16
                if len(data) < size:
                    break
                self.request(obj, head & 0xFFFF, data[8:size])
                data = data[size:]
        self.link.close()

    def request(self, obj, opcode, body):
        if obj == 1 and opcode == 1:
            self.registry = struct.unpack("=I", body)[0]
            for number, name in NAMES.items():
                self.event(self.registry, 0, struct.pack("=I", number) + text(name)
                           + struct.pack("=I", 1))
        elif obj == 1:
            self.event(struct.unpack("=I", body)[0], 0, struct.pack("=I", 0))
        elif obj == self.registry:
            name = NAMES[struct.unpack_from("=I", body)[0]]
            new = struct.unpack("=I", body[-4:])[0]
            self.bound[new] = name
            if name == NAMES[2]:
                for number, (app, active) in enumerate(self.windows):
                    window = 0xFF000000 + number
                    self.event(new, 0, struct.pack("=I", window))
                    self.event(window, 0, text("a title"))
                    self.event(window, 1, text(app))
                    self.state(window, active)
        else:
            self.requests.append((self.bound.get(obj, obj), opcode, body))
            if obj >= 0xFF000000 and opcode == 4 and self.obeys:
                self.state(obj, True)


class TalkingToTheDesktop(unittest.TestCase):
    def connect(self, windows, **options):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        fake = FakeDesktop(os.path.join(folder.name, "wayland-9"), windows, **options)
        fake.start()
        settings = {"XDG_RUNTIME_DIR": folder.name, "WAYLAND_DISPLAY": "wayland-9"}
        for patch in (mock.patch.dict(os.environ, settings),
                      mock.patch.object(desktop.time, "sleep")):
            patch.start()
            self.addCleanup(patch.stop)
        real = desktop.Desktop()

        def finish():
            real.close()
            fake.join(5)
            fake.server.close()
        self.addCleanup(finish)
        return real, fake

    def test_brings_claude_forward_only_when_needed(self):
        real, fake = self.connect([("firefox", True), (desktop.CLAUDE_APP_ID, False)])
        real.bring_claude_forward()
        self.assertEqual([r[:2] for r in fake.requests], [(0xFF000001, 4)])
        real.bring_claude_forward()
        self.assertEqual(len(fake.requests), 1)

    def test_says_so_when_claude_is_not_open_or_stays_behind(self):
        real, _ = self.connect([("firefox", True)])
        with self.assertRaisesRegex(OSError, "not open"):
            real.bring_claude_forward()
        real, _ = self.connect([(desktop.CLAUDE_APP_ID, False)], obeys=False)
        with self.assertRaisesRegex(OSError, "to the front"):
            real.bring_claude_forward()

    def test_clicks_once_at_the_right_place(self):
        real, fake = self.connect([])
        real.click(50, 60, 640, 480)
        sent = [(opcode, body) for _, opcode, body in fake.requests[1:]]
        self.assertEqual([opcode for opcode, _ in sent], [1, 4, 2, 4, 2, 4, 8])
        self.assertEqual(struct.unpack("=IIIII", sent[0][1])[1:], (50, 60, 640, 480))
        presses = [struct.unpack("=III", body)[1:] for opcode, body in sent if opcode == 2]
        self.assertEqual(presses, [(desktop.LEFT_BUTTON, 1), (desktop.LEFT_BUTTON, 0)])


if __name__ == "__main__":
    unittest.main()
