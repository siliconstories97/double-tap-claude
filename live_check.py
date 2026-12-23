#!/usr/bin/env python3
"""Show live what the earbuds send, and which action it would run. Only
watches: it never starts or ends a call.

Usage: python3 live_check.py [seconds]
"""
import glob
import os
import selectors
import struct
import subprocess
import sys
import time

import settings
from double_tap_claude import COMMAND

EVENT = struct.Struct("llHHi")


def say(*words):
    print(time.strftime("%H:%M:%S"), *words, flush=True)


def main():
    chosen = settings.load()
    button_names = {name + " (AVRCP)" for name in chosen["earbuds"]["names"]}
    end = time.monotonic() + (float(sys.argv[1]) if len(sys.argv) > 1 else 60)
    watch = selectors.DefaultSelector()
    log = subprocess.Popen(
        ["journalctl", "-f", "-n", "0", "-o", "cat",
         "_SYSTEMD_USER_UNIT=wireplumber.service"], stdout=subprocess.PIPE)
    bus = subprocess.Popen(
        ["dbus-monitor", "--session",
         "type='method_call',interface='org.mpris.MediaPlayer2.Player'"],
        stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    watch.register(log.stdout.fileno(), selectors.EVENT_READ, "log")
    watch.register(bus.stdout.fileno(), selectors.EVENT_READ, "bus")
    for path in glob.glob("/sys/class/input/event*/device/name"):
        with open(path) as f:
            if f.read().strip() in button_names:
                buttons = os.open("/dev/input/" + path.split("/")[4], os.O_RDONLY)
                watch.register(buttons, selectors.EVENT_READ, "buttons")
    say("Watching for taps.")
    try:
        while time.monotonic() < end:
            for key, _ in watch.select(timeout=1):
                data = os.read(key.fd, EVENT.size * 200)
                if not data:
                    watch.unregister(key.fd)
                elif key.data == "log":
                    for line in data.decode("utf-8", "replace").splitlines():
                        found = COMMAND.search(line)
                        if found:
                            action = chosen["gestures"].get(found.group(1), "not used")
                            say("HEADSET COMMAND", found.group(1), "->", action)
                elif key.data == "bus":
                    if any(b"member=" + n in data for n in (b"Play", b"Pause")):
                        say("SINGLE TAP (sent to the open media player)")
                elif any(kind == 1 and value == 1
                         for _, _, kind, _, value in EVENT.iter_unpack(data)):
                    say("SINGLE TAP (no media player open)")
    finally:
        log.terminate()
        bus.terminate()
    say("Finished.")


if __name__ == "__main__":
    main()
