#!/usr/bin/env python3
"""George look engine — the development pipeline, in one place.

Imported by both dmstream.py (the darkroom) and capture.py (the button). It
lives in its own module for one reason: if the pipeline were written twice, the
shutter button and the slider interface would drift, and the print you get in
the field would stop matching the one you dialled in at the desk. There is
exactly one tone_lut() and one develop().

The recipe is look-imx708.json beside this file, the V2 look for the Camera
Module 3. Reload it with load(); nothing here caches it across calls except the
vignette mask, which is keyed on its own parameters.
"""

import json
import os
from pathlib import Path

import numpy as np
from PIL import Image, ImageChops, ImageFilter

RECIPE = str(Path(__file__).with_name("look-imx708.json"))

LOOK = {
    "mono": 1,         # 0/1
    "contrast": 118,   # 50–260 (%)
    "black": 18,       # 0–90
    "white": 238,      # 160–255
    "gamma": 0.92,     # 0.4–2.0
    "scurve": 45,      # 0–100
    "grain": 26,       # 0–80
    "grainsize": 2,    # 1–6
    "vignette": 45,    # 0–100
    "vigsize": 62,     # 30–100
    "bloom": 30,       # 0–100
    "diffuse": 18,     # 0–100
    "sharpen": 30,     # 0–150
    # B&W mix: how much each colour channel counts toward grey, like a
    # colour filter on black-and-white film. 30/59/11 is the plain
    # conversion every print used before these existed.
    "mix_r": 30,       # 0–200
    "mix_g": 59,       # 0–200
    "mix_b": 11,       # 0–200
}


def load(path=RECIPE):
    try:
        with open(path) as fh:
            LOOK.update({k: v for k, v in json.load(fh).items() if k in LOOK})
    except Exception:
        pass
    return LOOK


def save(path=RECIPE):
    try:
        with open(path, "w") as fh:
            json.dump(LOOK, fh, indent=2)
    except OSError:
        pass


def tone_lut():
    """One 256-entry curve carrying black point, white point, gamma, contrast
    and the S. A table rather than per-pixel maths because PIL applies it in C
    across 12 million pixels in milliseconds — the Pi 3A+ has neither the
    cycles nor the RAM for the float-array version."""
    black, white = float(LOOK["black"]), float(LOOK["white"])
    gamma = max(0.05, float(LOOK["gamma"]))
    s = float(LOOK["scurve"]) / 100.0
    k = float(LOOK["contrast"]) / 100.0
    span = max(1.0, white - black)
    lut = []
    for i in range(256):
        v = min(1.0, max(0.0, (i - black) / span))
        v = v ** gamma
        v = min(1.0, max(0.0, (v - 0.5) * k + 0.5))
        if s > 0:
            v = v * (1 - s) + s * (v * v * (3 - 2 * v))
        lut.append(int(round(min(1.0, max(0.0, v)) * 255)))
    return lut


_vig_cache = {}


def vignette_mask(size):
    key = (size, LOOK["vignette"], LOOK["vigsize"])
    if key in _vig_cache:
        return _vig_cache[key]
    w, h = size
    # Computed small and scaled up: the falloff is smooth by definition, so
    # generating it at full resolution buys nothing.
    sw, sh = 160, max(2, int(160 * h / w))
    yy, xx = np.mgrid[0:sh, 0:sw].astype(np.float32)
    cx, cy = (sw - 1) / 2.0, (sh - 1) / 2.0
    r = np.sqrt(((xx - cx) / cx) ** 2 + ((yy - cy) / cy) ** 2) / 1.4142
    rad = max(0.05, LOOK["vigsize"] / 100.0)
    fall = np.clip((r - rad) / max(0.05, 1.0 - rad), 0, 1) ** 1.6
    m = (1.0 - fall * (LOOK["vignette"] / 100.0)) * 255.0
    mask = Image.fromarray(m.astype(np.uint8), "L").resize(size, Image.BICUBIC)
    _vig_cache.clear()
    _vig_cache[key] = mask
    return mask


def grain_layer(size):
    """Noise generated small and scaled up, so grain has a size of its own.
    Per-pixel noise reads as sensor hiss; film grain clumps."""
    w, h = size
    gs = max(1, int(LOOK["grainsize"]))
    sw, sh = max(2, w // gs), max(2, h // gs)
    n = np.random.normal(128, max(1, LOOK["grain"]), (sh, sw))
    layer = Image.fromarray(np.clip(n, 0, 255).astype(np.uint8), "L")
    return layer.resize(size, Image.BILINEAR) if (sw, sh) != size else layer


def _add_grain(img, g):
    """img + (grain - 128), clamped, without leaving 8-bit space."""
    dark = g.point([max(0, 128 - v) for v in range(256)])
    light = g.point([max(0, v - 128) for v in range(256)])
    if img.mode != "L":
        dark, light = dark.convert(img.mode), light.convert(img.mode)
    return ImageChops.add(ImageChops.subtract(img, dark), light)


def to_mono(img):
    """Colour to grey with the B&W mix, weights normalised so the overall
    brightness stays put. The default mix is PIL's own conversion, exactly."""
    r, g, b = (max(0.0, float(LOOK[k])) for k in ("mix_r", "mix_g", "mix_b"))
    if (r, g, b) == (30, 59, 11) or img.mode == "L":
        return img.convert("L")
    s = (r + g + b) or 1.0
    return img.convert("RGB").convert("L", (r / s, g / s, b / s, 0))


def develop(img):
    """Tone first, so grain and vignette sit on the graded image rather than
    being crushed by the curve afterwards."""
    img = to_mono(img) if LOOK["mono"] else img.convert("RGB")
    img = img.point(tone_lut() * (1 if img.mode == "L" else 3))

    if LOOK["sharpen"] > 0:
        img = img.filter(ImageFilter.UnsharpMask(
            radius=max(1, img.width // 900), percent=int(LOOK["sharpen"]),
            threshold=3))

    if LOOK["bloom"] > 0:
        # Halation: isolate the highlights, blur them, screen them back. Blurred
        # at quarter size — a soft glow is identical scaled up, and the
        # full-size Gaussian is the most expensive step on this board.
        small = img.resize((max(1, img.width // 4), max(1, img.height // 4)),
                           Image.BILINEAR)
        hi = small.convert("L") if small.mode != "L" else small
        hi = hi.point([0 if i < 190 else min(255, (i - 190) * 4) for i in range(256)])
        hi = hi.filter(ImageFilter.GaussianBlur(radius=max(1, img.width // 500)))
        hi = hi.point([int(v * LOOK["bloom"] / 100.0) for v in range(256)])
        hi = hi.resize(img.size, Image.BILINEAR)
        img = ImageChops.screen(img, hi if img.mode == "L" else hi.convert(img.mode))

    if LOOK["diffuse"] > 0:
        small = img.resize((max(1, img.width // 3), max(1, img.height // 3)),
                           Image.BILINEAR)
        soft = small.filter(ImageFilter.GaussianBlur(
            radius=max(1, img.width // 600))).resize(img.size, Image.BILINEAR)
        img = Image.blend(img, soft, min(0.85, LOOK["diffuse"] / 200.0))

    if LOOK["vignette"] > 0:
        m = vignette_mask(img.size)
        img = ImageChops.multiply(img, m if img.mode == "L" else m.convert(img.mode))

    if LOOK["grain"] > 0:
        g = grain_layer(img.size)
        img = _add_grain(img, g.convert(img.mode) if img.mode != "L" else g)
    return img


def develop_file(src, dst, quality=92):
    """Develop a negative to a print and get it onto the card. The fsync is not
    optional here: FAT32 has no journal and this rig loses power at will."""
    img = Image.open(src)
    develop(img).save(dst, quality=quality, exif=img.info.get("exif", b""))
    fd = os.open(dst, os.O_RDONLY)
    os.fsync(fd)
    os.close(fd)
    return dst


if __name__ == "__main__":
    # capture.py runs each print as its own low-priority process:
    #   python3 dmlook.py NEGATIVE PRINT
    import sys
    load()          # the camera's recipe; without it the defaults above apply
    develop_file(sys.argv[1], sys.argv[2])
