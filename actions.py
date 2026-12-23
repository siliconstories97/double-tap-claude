"""What a gesture can do.

To add a feature, write a function here that takes no arguments, add it to
ACTIONS at the bottom, and use its name under [gestures] in the settings. If
it can't do its job, it should raise OSError with a short reason.
"""
import json
import subprocess
import time

from desktop import Desktop
from find_button import find_on_screen

CHECKS = 32          # how many times to look whether the call changed
CHECK_EVERY = 0.25   # seconds between those looks


def log(*words):
    print(*words, flush=True)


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


def click_button(name):
    """Bring Claude to the front and click one of the buttons in buttons/."""
    desktop = Desktop()
    try:
        desktop.bring_claude_forward()
        desktop.click(*find_on_screen(name))
    finally:
        desktop.close()


def wait_for_call(wanted):
    for _ in range(CHECKS):
        time.sleep(CHECK_EVERY)
        if on_a_call() == wanted:
            return
    raise OSError("the button was clicked, but the call did not change")


def start_call():
    if on_a_call():
        log("Already on a call, so there is nothing to start.")
        return
    click_button("start")
    wait_for_call(True)
    log("Done: the call has started.")


def end_call():
    if not on_a_call():
        log("There is no call to end.")
        return
    click_button("end")
    wait_for_call(False)
    log("Done: the call has ended.")


ACTIONS = {
    "start-call": start_call,
    "end-call": end_call,
    "none": lambda: None,
}
