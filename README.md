# Double Tap Claude

Double-tap your earbuds to start a voice call in the Claude desktop app, and
double-tap again to end it.

This is an unofficial personal project. It is not made or supported by Anthropic. It has been tested
on one setup only: a Raspberry Pi 5 with Raspberry Pi OS (labwc desktop),
OnePlus Nord Buds 2, and the Claude app in its dark theme on a 1920x1080 screen.

## How it works

1. A double tap travels over the earbuds' headset link. Outside a call it says
   "wake the assistant" (`AT+BVRA=1`). During a call it says "hang up" (`AT+CHUP`).
2. The Pi's sound service, WirePlumber, writes both in the system log.
   `double_tap_claude.py` follows that log.
3. The script brings the Claude window to the front, takes a picture of the
   screen in memory, finds the call button in it, and clicks it.

Single taps are left alone, so they still play and pause music.

## Good to know

- **Starting a call turns on the microphone.** Anyone who double-taps your
  connected earbuds can start one.
- The call goes to whichever chat is open, and its message box must be empty.
- The screen pictures stay on the computer and are never saved.
- If the button looks different (an app update, another theme or zoom level),
  replace the pictures in `buttons/`, or add another one beside them, such as
  `buttons/start-light.png`. All pictures of a button are tried.

## Files

- `double_tap_claude.py`: turns what the earbuds send into actions. It stops when they disconnect.
- `actions.py`: what a gesture can do, such as starting or ending a call.
- `settings.toml`: your earbuds' names, and which gesture runs which action.
- `settings.py`: reads the settings.
- `find_button.py`: finds the call button by its picture in `buttons/`.
- `desktop.py`: brings Claude to the front and clicks the button.
- `live_check.py`: shows taps as they arrive, and does nothing else.
- `double-tap-claude.path` and `double-tap-claude.service`: start the script when the earbuds connect.
- `claude-at-startup.desktop`: optional, opens Claude when the desktop starts.

## Use it

It needs Python 3 with `dbus`, `gi`, `numpy` and `PIL`, plus `grim` and `pw-dump`.
Put this folder at `~/projects/double-tap-claude`. For other earbuds, see "Change it" below.

Turn it on:

    systemctl --user enable --now ~/projects/double-tap-claude/double-tap-claude.path ~/projects/double-tap-claude/double-tap-claude.service

Turn it off:

    systemctl --user disable --now double-tap-claude.path double-tap-claude.service

See what it did:

    systemctl --user status double-tap-claude.service -n 20

To open Claude when the desktop starts, copy `claude-at-startup.desktop` into
`~/.config/autostart/`. Delete that copy to turn it off.

## Change it

**Your own settings:** copy `settings.toml` to `~/.config/double-tap-claude.toml`
and edit the copy. You can name other earbuds there, or give a gesture another
action. `python3 live_check.py` shows what your earbuds send.

**A new action:** write a function in `actions.py`, add it to `ACTIONS` at the
bottom, and use its name in the settings. To click another button, save its
picture as `buttons/name.png` and call `click_button("name")`.

## Keep private information out

This repository is public, so `checks/check_public.py` looks for passwords, keys,
emails, IP and Bluetooth addresses, home folder paths, screenshots and more.
Turn it on once in each copy you work in:

    git config core.hooksPath .githooks

It then runs before every commit and every push, and stops them if it finds
something. GitHub runs it again on every pull request. No check finds
everything, so still read your changes before you publish them.

## Checks on every pull request

GitHub runs these before a change is merged:

- **Private info:** the check above, plus the gitleaks secrets scan.
- **Tests:** the script's tests in `tests/`. They use made-up taps, screens and
  calls, so they never click anything or start a call.
- **Code quality:** ruff for Python, shellcheck for the hooks, actionlint for the workflow.
- **Security:** bandit and CodeQL look for risky code.

Run the tests yourself:

    python3 -m unittest discover -s tests

## Licence

MIT, see `LICENSE`.
