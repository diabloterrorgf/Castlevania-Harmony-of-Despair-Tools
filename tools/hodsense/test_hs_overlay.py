"""Offline test of hodsense.overlay at far zooms (the whole-stage view of large levels): py -3.12 -I tools/hodsense/test_hs_overlay.py"""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import hodsense as hs  # noqa: E402

F = []
half = next(c for c in range(256) if hs.code_class(c) == "half_bottom")
wall = 3   # (a full block)
fr = {"records": [], "entities": []}


def check(c, w):
    print(("ok   " if c else "FAIL ") + w)
    if not c:
        F.append(w)


def shot(n, zoom, scale=1.0):
    """An n x n level of half blocks and walls, all in view"""
    g = hs.Grid(n, n, bytearray([half, wall]) * (n * n // 2), bytearray(n * n), "test")
    im = hs.overlay(fr, g, hs.Camera(zoom, 0.0, 0.0, 1920, 1080, "test"), scale=scale)
    return im.size, sum(1 for p in im.crop((0, 30, im.size[0], im.size[1])).getdata() if p != (0, 0, 0))


size, drawn = shot(40, 1.0)
check(size == (1920, 1080) and drawn > 290000, "a player's view draws its cells (%d px)" % drawn)
for zoom in (0.2, 0.13, 0.066, 0.063):   # (cells of 3.2, 2.1, 1.06 and 1.01 px)
    check(shot(400, zoom)[1] > 1000, "zoom %s: cells of %.2f px are drawn" % (zoom, 16 * zoom))
check(shot(400, 0.13, 0.5)[1] > 1000, "a half-size shot of cells of 2.1 px")
t = time.time()
check(shot(4094, 1080 / 65520)[1] == 0 and time.time() - t < 5, "a 4094 x 4094 level seen whole: no cells, no crash, quick (%.1f s)" % (time.time() - t))
sys.exit(1 if F else 0)
