#!/usr/bin/env python3
"""Draws the crystal spell example's two textures (the mod's own art, made here from numbers; no game art):
  crystal_spell/files/behaviour/crystal.png  64x64, a faceted ice-blue crystal surface: 15 opaque colours (the most a
                                             texture keeps), no transparency
  crystal_spell/files/behaviour/spark.png    16x16, a white disc with a soft-looking edge made of 3 grey rings (alpha is
                                             1-bit: below 128 transparent), for particles, the glow and the ring
Run: py -3 examples/draw_helpers/make_textures.py   (the same bytes every time)
"""
import math
import os
import sys

from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "crystal_spell", "files", "behaviour")

# 15 shades from deep blue to near white
PAL = [(int(20 + 225 * t ** 0.9), int(40 + 215 * t ** 0.8), int(110 + 145 * t ** 0.6)) for t in (i / 14 for i in range(15))]


def crystal():
    img = Image.new("RGBA", (64, 64))
    px = img.load()
    for y in range(64):
        for x in range(64):
            # facets: bands across the face, a bright vertical ridge in the middle, darker toward the edges
            u, v = x / 63.0, y / 63.0
            ridge = 1.0 - abs(u - 0.5) * 2.0
            band = 0.5 + 0.5 * math.sin((u * 3.0 + v * 5.0) * math.pi)
            shine = max(0.0, 1.0 - math.hypot(u - 0.35, v - 0.25) * 3.2)
            k = 0.15 + 0.45 * ridge + 0.2 * band + 0.45 * shine
            k = min(1.0, max(0.0, k))
            if (x + y) % 16 == 0 or (x - y) % 21 == 0:   # (thin cracks)
                k = min(1.0, k + 0.25)
            px[x, y] = PAL[min(14, int(k * 14.999))] + (255,)
    return img


def spark():
    img = Image.new("RGBA", (16, 16), (0, 0, 0, 0))
    px = img.load()
    for y in range(16):
        for x in range(16):
            d = math.hypot(x - 7.5, y - 7.5)
            if d <= 5.0:
                px[x, y] = (255, 255, 255, 255)
            elif d <= 6.2:
                px[x, y] = (200, 200, 200, 255)
            elif d <= 7.3:
                px[x, y] = (140, 140, 140, 255)
    return img


def main(out=OUT):
    """Writes crystal.png and spark.png into out (default the example's files/behaviour; a folder given on the command
    line for a check)."""
    os.makedirs(out, exist_ok=True)
    crystal().save(os.path.join(out, "crystal.png"), optimize=False)
    spark().save(os.path.join(out, "spark.png"), optimize=False)
    print("wrote", out)


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else OUT)
