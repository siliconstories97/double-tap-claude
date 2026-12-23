"""Find a button on the Pi's screen by its picture. Nothing is saved.

A button can have several pictures, for example buttons/start.png and
buttons/start-light.png for another theme. All of them are tried.
"""
import glob
import io
import os
import subprocess

import numpy as np
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
SURE = 0.92  # 1.0 is a perfect match
# Where to click, measured from the middle of each picture. "start" shows the
# microphone and the call button side by side, and the call button is on the right.
CLICK_OFFSET = {"start": 22, "end": 0}
last_seen = {}  # picture file -> the part of the screen where it was last found


def grey(image):
    return np.asarray(image.convert("L"), dtype=np.float32)


def take_picture():
    shot = subprocess.run(["grim", "-t", "ppm", "-"], capture_output=True,
                          timeout=10, check=True)
    return Image.open(io.BytesIO(shot.stdout))


def find(screen, button):
    """Return (score, x, y): the best match and the middle of the button."""
    s, b = grey(screen), grey(button)
    h, w = b.shape
    if s.shape[0] < h or s.shape[1] < w:
        return 0.0, 0, 0
    b = b - b.mean()
    # Matches that would wrap around the edges are cut off, so no padding is needed.
    match = np.fft.irfft2(np.fft.rfft2(s) * np.conj(np.fft.rfft2(b, s.shape)), s.shape)
    match = match[:s.shape[0] - h + 1, :s.shape[1] - w + 1]

    def window_sums(values):
        total = np.pad(values.cumsum(0, dtype=np.float64).cumsum(1), ((1, 0), (1, 0)))
        return total[h:, w:] - total[:-h, w:] - total[h:, :-w] + total[:-h, :-w]

    spread = window_sums(s * s) - window_sums(s) ** 2 / (h * w)
    score = np.where(spread > 1000, match / np.sqrt(np.maximum(spread, 1)
                                                    * (b * b).sum()), 0)
    y, x = np.unravel_index(score.argmax(), score.shape)
    return float(score[y, x]), int(x + w // 2), int(y + h // 2)


def find_picture(screen, path):
    """Look where this picture was last time, then on the whole screen."""
    with Image.open(path) as button:
        if path in last_seen:
            left, top = last_seen[path][:2]
            score, x, y = find(screen.crop(last_seen[path]), button)
            if score >= SURE:
                return score, left + x, top + y
        score, x, y = find(screen, button)
        if score >= SURE:
            half_w, half_h = button.width // 2 + 8, button.height // 2 + 8
            last_seen[path] = (max(x - half_w, 0), max(y - half_h, 0),
                               min(x + half_w, screen.width), min(y + half_h, screen.height))
        return score, x, y


def find_on_screen(name):
    """Return (x, y, screen width, screen height) of a button."""
    folder = os.path.join(HERE, "buttons")
    pictures = [os.path.join(folder, name + ".png"),
                *sorted(glob.glob(os.path.join(folder, name + "-*.png")))]
    screen = take_picture()
    best = 0.0
    for path in pictures:
        score, x, y = find_picture(screen, path)
        if score >= SURE:
            return (x + CLICK_OFFSET.get(name, 0), y) + screen.size
        best = max(best, score)
    raise OSError(f"could not see the '{name}' button (best match {best:.2f})")
