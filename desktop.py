"""Talk to the Pi's desktop (Wayland) to bring the Claude window forward and
click in it. Uses only what comes with Python, so nothing is installed."""
import glob
import os
import socket
import struct
import time

CLAUDE_APP_ID = "com.anthropic.Claude"
LEFT_BUTTON = 0x110
ACTIVATED = 2  # the "this window has the keyboard" state


def _string(text):
    raw = text.encode() + b"\0"
    return struct.pack("=I", len(raw)) + raw + b"\0" * (-len(raw) % 4)


def _read_string(data, at):
    size = struct.unpack_from("=I", data, at)[0]
    return data[at + 4:at + 4 + max(size - 1, 0)].decode("utf-8", "replace")


class Desktop:
    def __init__(self):
        self.sock = socket.socket(socket.AF_UNIX)
        self.sock.settimeout(3)
        self.sock.connect(self._socket_path())
        self.buffer, self.next_id = b"", 2
        self.globals, self.windows, self.done = {}, {}, set()
        self.manager = None
        self.registry = self._new_id()
        self._send(1, 1, struct.pack("=I", self.registry))
        self.roundtrip()
        self.seat = self._bind("wl_seat", 1)
        self.manager = self._bind("zwlr_foreign_toplevel_manager_v1", 1)
        self.roundtrip()
        self.roundtrip()

    @staticmethod
    def _socket_path():
        folder = os.environ.get("XDG_RUNTIME_DIR", f"/run/user/{os.getuid()}")
        name = os.environ.get("WAYLAND_DISPLAY")
        if name:
            return os.path.join(folder, name)
        found = sorted(p for p in glob.glob(folder + "/wayland-*")
                       if not p.endswith(".lock"))
        if not found:
            raise OSError("the desktop is not running")
        return found[0]

    def _new_id(self):
        self.next_id += 1
        return self.next_id - 1

    def _send(self, obj, opcode, body=b""):
        message = struct.pack("=II", obj, (8 + len(body)) << 16 | opcode) + body
        self.sock.sendall(message)

    def _bind(self, interface, version):
        if interface not in self.globals:
            raise OSError(f"the desktop does not offer {interface}")
        new = self._new_id()
        self._send(self.registry, 0,
                   struct.pack("=I", self.globals[interface])
                   + _string(interface) + struct.pack("=II", version, new))
        return new

    def _handle(self, obj, opcode, data):
        if obj == 1 and opcode == 0:
            raise OSError("desktop error: " + _read_string(data, 8))
        if obj == self.registry and opcode == 0:
            self.globals[_read_string(data, 4)] = struct.unpack_from("=I", data)[0]
        elif obj == self.manager and opcode == 0:
            self.windows[struct.unpack("=I", data)[0]] = {
                "title": "", "app": "", "states": ()}
        elif obj in self.windows:
            window = self.windows[obj]
            if opcode == 0:
                window["title"] = _read_string(data, 0)
            elif opcode == 1:
                window["app"] = _read_string(data, 0)
            elif opcode == 4:
                count = struct.unpack_from("=I", data)[0] // 4
                window["states"] = struct.unpack_from(f"={count}I", data, 4)
            elif opcode == 6:
                del self.windows[obj]
        elif obj in self.callbacks:
            self.done.add(obj)

    callbacks = frozenset()

    def roundtrip(self):
        """Send everything and wait until the desktop has answered."""
        callback = self._new_id()
        self.callbacks = self.callbacks | {callback}
        self._send(1, 0, struct.pack("=I", callback))
        while callback not in self.done:
            chunk = self.sock.recv(65536)
            if not chunk:
                raise OSError("the desktop closed the connection")
            self.buffer += chunk
            while len(self.buffer) >= 8:
                obj, head = struct.unpack_from("=II", self.buffer)
                size = head >> 16
                if len(self.buffer) < size:
                    break
                data, self.buffer = self.buffer[8:size], self.buffer[size:]
                self._handle(obj, head & 0xFFFF, data)

    def claude_windows(self):
        return [i for i, w in self.windows.items() if w["app"] == CLAUDE_APP_ID]

    def _has_keyboard(self, window):
        return ACTIVATED in self.windows.get(window, {}).get("states", ())

    def bring_claude_forward(self):
        found = self.claude_windows()
        if not found:
            raise OSError("the Claude app window is not open")
        window = next((w for w in found if self._has_keyboard(w)), found[0])
        if self._has_keyboard(window):
            return
        self._send(window, 4, struct.pack("=I", self.seat))  # activate
        for _ in range(20):
            time.sleep(0.1)
            self.roundtrip()
            if self._has_keyboard(window):
                time.sleep(0.5)  # let it finish drawing
                return
        raise OSError("could not bring Claude to the front")

    def click(self, x, y, width, height):
        """Move the mouse to a point on the screen and click once."""
        maker = self._bind("zwlr_virtual_pointer_manager_v1", 1)
        pointer = self._new_id()
        self._send(maker, 0, struct.pack("=II", self.seat, pointer))

        def now():
            return int(time.monotonic() * 1000) & 0xFFFFFFFF

        self._send(pointer, 1, struct.pack("=IIIII", now(), x, y, width, height))
        self._send(pointer, 4)
        self.roundtrip()
        time.sleep(0.1)
        for down in (1, 0):
            self._send(pointer, 2, struct.pack("=III", now(), LEFT_BUTTON, down))
            self._send(pointer, 4)
            self.roundtrip()
            time.sleep(0.05)
        self._send(pointer, 8)
        self.roundtrip()

    def close(self):
        self.sock.close()
