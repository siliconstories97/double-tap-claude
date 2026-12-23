#!/usr/bin/env python3
"""Double-tap the OnePlus Nord Buds 2 to start or end a Claude voice call.

The earbuds send a double tap over their headset link: "wake the assistant"
when no call is on, "hang up" during a call. The Pi's sound service
(wireplumber) writes both in the log, and this script follows that log.

Runs only while those earbuds are connected, then stops by itself.
  python3 double_tap_claude.py             normal use
  python3 double_tap_claude.py --dry-run   report taps, but press nothing
"""
import json
import os
import re
import subprocess
import sys
import time

import dbus
import dbus.mainloop.glib
from gi.repository import GLib

from desktop import Desktop
from find_button import find_on_screen

BUDS_NAME = "OnePlus Nord Buds 2"
DOUBLE_TAP = re.compile(r"RFCOMM receive command .*: AT\+(BVRA=1|CHUP)\s*$")
SETTLE = 5    # seconds to ignore taps just after connecting
COOLDOWN = 5  # seconds to ignore taps after one was used


def log(*words):
    print(*words, flush=True)


def find_buds(system_bus):
    """Return the Bluetooth path of the earbuds if they are connected."""
    manager = dbus.Interface(system_bus.get_object("org.bluez", "/"),
                             "org.freedesktop.DBus.ObjectManager")
    for path, parts in manager.GetManagedObjects().items():
        device = parts.get("org.bluez.Device1", {})
        if device.get("Name") == BUDS_NAME and device.get("Connected"):
            return path
    return None


def on_a_call():
    """Return True while Claude is using the microphone, which means a call."""
    result = subprocess.run(["pw-dump"], capture_output=True, timeout=10, check=True)
    for item in json.loads(result.stdout):
        info = item.get("info") or {}
        props = info.get("props") or {}
        if (info.get("state") == "running"
                and props.get("media.class") == "Stream/Input/Audio"
                and "Claude" in (props.get("application.name"), props.get("node.name"))):
            return True
    return False


class DoubleTap:
    def __init__(self, dry_run):
        self.dry_run = dry_run
        self.ready_at = time.monotonic() + SETTLE
        self.unfinished = b""

    def read_log(self, fd, _condition):
        """Called by the main loop whenever the sound service logs something."""
        data = os.read(fd, 65536)
        if not data:
            return False
        *lines, self.unfinished = (self.unfinished + data).split(b"\n")
        for line in lines:
            found = DOUBLE_TAP.search(line.decode("utf-8", "replace"))
            if found:
                self.on_tap(hang_up=found.group(1) == "CHUP")
        return True

    def on_tap(self, hang_up):
        if time.monotonic() < self.ready_at:
            log("Double tap ignored: too soon after the last one.")
            return
        try:
            self.change_call(hang_up)
        except (OSError, ValueError, subprocess.SubprocessError) as problem:
            log("Could not do it:", problem)
        self.ready_at = time.monotonic() + COOLDOWN

    def change_call(self, hang_up):
        on_call = on_a_call()
        if on_call != hang_up:
            log("Double tap ignored:", "already on a call." if on_call
                else "there is no call to end.")
            return
        log("Double tap:", "ending the call." if on_call else "starting a call.")
        if self.dry_run:
            return
        desktop = Desktop()
        try:
            desktop.bring_claude_forward()
            desktop.click(*find_on_screen("end" if on_call else "start"))
        finally:
            desktop.close()
        for _ in range(8):
            time.sleep(1)
            if on_a_call() != on_call:
                log("Done: the call has", "ended." if on_call else "started.")
                return
        log("The call did not change.")


def main():
    dbus.mainloop.glib.DBusGMainLoop(set_as_default=True)
    system_bus = dbus.SystemBus()
    try:
        buds = find_buds(system_bus)
    except dbus.DBusException as problem:
        log("Bluetooth is not ready:", problem.get_dbus_name())
        return
    if buds is None:
        log("The earbuds are not connected, so there is nothing to do.")
        return
    loop = GLib.MainLoop()

    def changed(_interface, values, _gone):
        if values.get("Connected") == 0:
            log("The earbuds disconnected. Stopping.")
            loop.quit()

    system_bus.add_signal_receiver(changed, "PropertiesChanged",
                                   dbus.PROPERTIES_IFACE, "org.bluez", buds)
    taps = DoubleTap("--dry-run" in sys.argv[1:])
    follower = subprocess.Popen(
        ["journalctl", "-f", "-n", "0", "-o", "cat",
         "_SYSTEMD_USER_UNIT=wireplumber.service"],
        stdout=subprocess.PIPE)
    GLib.io_add_watch(follower.stdout.fileno(), GLib.IO_IN | GLib.IO_HUP, taps.read_log)
    log("Earbuds connected. Waiting for a double tap.")
    try:
        loop.run()
    finally:
        follower.terminate()


if __name__ == "__main__":
    main()
