#!/usr/bin/env python3
"""Double-tap your earbuds to start or end a Claude voice call.

The earbuds send a double tap over their headset link: "wake the assistant"
when no call is on, "hang up" during a call. The Pi's sound service
(wireplumber) writes both in the log. This script follows that log and runs
the action that settings.toml gives for each one.

Runs only while the earbuds are connected, then stops by itself.
  python3 double_tap_claude.py             normal use
  python3 double_tap_claude.py --dry-run   report gestures, but do nothing
"""
import os
import re
import subprocess
import sys
import time

import dbus
import dbus.mainloop.glib
from gi.repository import GLib

import settings
from actions import ACTIONS, log

COMMAND = re.compile(r"RFCOMM receive command .*: AT\+(\S+)\s*$")


def find_buds(system_bus, names):
    """Return the Bluetooth path of the earbuds if they are connected."""
    manager = dbus.Interface(system_bus.get_object("org.bluez", "/"),
                             "org.freedesktop.DBus.ObjectManager")
    for path, parts in manager.GetManagedObjects().items():
        device = parts.get("org.bluez.Device1", {})
        if device.get("Name") in names and device.get("Connected"):
            return path
    return None


class Gestures:
    """Turns lines from the sound service's log into actions."""

    def __init__(self, chosen, timing, dry_run=False, on_close=None):
        unknown = sorted(set(chosen.values()) - set(ACTIONS))
        if unknown:
            raise ValueError(f"the settings use an unknown action: {', '.join(unknown)}")
        self.chosen, self.cooldown = chosen, timing["cooldown"]
        self.dry_run, self.on_close = dry_run, on_close
        self.ready_at = time.monotonic() + timing["settle"]
        self.unfinished = b""

    def read_log(self, fd, _condition):
        """Called by the main loop whenever the sound service logs something."""
        data = os.read(fd, 65536)
        if not data:
            if self.on_close:
                self.on_close()
            return False
        *lines, self.unfinished = (self.unfinished + data).split(b"\n")
        for line in lines:
            found = COMMAND.search(line.decode("utf-8", "replace"))
            if found and found.group(1) in self.chosen:
                self.run(self.chosen[found.group(1)])
        return True

    def run(self, action):
        if time.monotonic() < self.ready_at:
            log("Ignored, too soon after the last one:", action)
            return
        log("Gesture:", action)
        if self.dry_run:
            return
        try:
            ACTIONS[action]()
        except (OSError, ValueError, subprocess.SubprocessError) as problem:
            log("Could not do it:", problem)
        self.ready_at = time.monotonic() + self.cooldown


def main():
    chosen = settings.load()
    dbus.mainloop.glib.DBusGMainLoop(set_as_default=True)
    system_bus = dbus.SystemBus()
    try:
        buds = find_buds(system_bus, chosen["earbuds"]["names"])
    except dbus.DBusException as problem:
        log("Bluetooth is not ready:", problem.get_dbus_name())
        return 0
    if buds is None:
        log("The earbuds are not connected, so there is nothing to do.")
        return 0
    loop = GLib.MainLoop()
    result = 0

    def changed(_interface, values, _gone):
        if values.get("Connected") == 0:
            log("The earbuds disconnected. Stopping.")
            loop.quit()

    def log_closed():
        nonlocal result
        result = 1  # systemd then starts the script again
        log("The system log closed. Stopping, to start again.")
        loop.quit()

    system_bus.add_signal_receiver(changed, "PropertiesChanged",
                                   dbus.PROPERTIES_IFACE, "org.bluez", buds)
    gestures = Gestures(chosen["gestures"], chosen["timing"],
                        "--dry-run" in sys.argv[1:], log_closed)
    follower = subprocess.Popen(
        ["journalctl", "-f", "-n", "0", "-o", "cat",
         "_SYSTEMD_USER_UNIT=wireplumber.service"],
        stdout=subprocess.PIPE)
    GLib.io_add_watch(follower.stdout.fileno(), GLib.IO_IN | GLib.IO_HUP, gestures.read_log)
    log("Earbuds connected. Waiting for a double tap.")
    try:
        loop.run()
    finally:
        follower.terminate()
    return result


if __name__ == "__main__":
    try:
        sys.exit(main())
    except ValueError as problem:
        log("There is a mistake in the settings:", problem)
        sys.exit(2)  # systemd does not try again until the earbuds reconnect
