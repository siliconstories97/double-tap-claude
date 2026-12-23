"""Find a button on the Pi's screen by its picture. Nothing is saved."""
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


def grey(image):
    return np.asarray(image.convert("L"), dtype=np.float64)


def take_picture():
    shot = subprocess.run(["grim", "-t", "ppm", "-"], capture_output=True,
                          timeout=10, check=True)
    return Image.open(io.BytesIO(shot.stdout))


def find(screen, button):
    """Return (score, x, y): the best match and the middle of the button."""
    s, b = grey(screen), grey(button)
    h, w = b.shape
    b = b - b.mean()
    shape = (s.shape[0] + h, s.shape[1] + w)
    match = np.fft.irfft2(np.fft.rfft2(s, shape)
                          * np.fft.rfft2(b[::-1, ::-1], shape), shape)
    match = match[h - 1:s.shape[0], w - 1:s.shape[1]]

    def window_sums(values):
        total = np.pad(values.cumsum(0).cumsum(1), ((1, 0), (1, 0)))
        return total[h:, w:] - total[:-h, w:] - total[h:, :-w] + total[:-h, :-w]

    spread = window_sums(s * s) - window_sums(s) ** 2 / (h * w)
    score = np.where(spread > 1000, match / np.sqrt(np.maximum(spread, 1)
                                                    * (b * b).sum()), 0)
    y, x = np.unravel_index(score.argmax(), score.shape)
    return float(score[y, x]), int(x + w // 2), int(y + h // 2)


def find_on_screen(name):
    """Return (x, y, screen width, screen height) of a button."""
    screen = take_picture()
    button = Image.open(os.path.join(HERE, "buttons", name + ".png"))
    score, x, y = find(screen, button)
    if score < SURE:
        raise OSError(f"could not see the '{name}' button (best match {score:.2f})")
    return (x + CLICK_OFFSET[name], y) + screen.size
