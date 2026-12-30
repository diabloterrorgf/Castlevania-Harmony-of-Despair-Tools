"""The portrait cut-out (nathan_menu_art._cutout, worked out with numpy since 2026-12-22) against the cell-by-cell steps it
replaced, kept here as they were: every pixel the same on random pictures of blobs, noise and thin shapes.
  py -3 -I tools/hodlib/test_menu_cutout.py"""
import os
import random
import sys
import time

import numpy as np
from PIL import Image, ImageDraw

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from hodlib import nathan_menu_art as N  # noqa: E402


def whiteness(c):
    return min(c[:3])


def cutout(im):
    """Remove white background touching the border, plus enclosed pure-white areas (make_menu_art.cutout)."""
    from collections import deque
    from PIL import Image
    im = im.convert("RGB")
    w, h = im.size
    px = im.load()
    white = [[whiteness(px[x, y]) for x in range(w)] for y in range(h)]
    bg = [[False] * w for _ in range(h)]
    q = deque((x, y) for x in range(w) for y in (0, h - 1))
    q.extend((x, y) for y in range(h) for x in (0, w - 1))
    while q:
        x, y = q.popleft()
        if bg[y][x] or white[y][x] < 228:
            continue
        bg[y][x] = True
        for nx, ny in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
            if 0 <= nx < w and 0 <= ny < h and not bg[ny][nx]:
                q.append((nx, ny))
    seen = [[False] * w for _ in range(h)]
    for sy in range(h):
        for sx in range(w):
            if bg[sy][sx] or seen[sy][sx] or white[sy][sx] < 235:
                continue
            comp, q = [], deque([(sx, sy)])
            seen[sy][sx] = True
            while q:
                x, y = q.popleft()
                comp.append((x, y))
                for nx, ny in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
                    if 0 <= nx < w and 0 <= ny < h and not seen[ny][nx] and not bg[ny][nx] and white[ny][nx] >= 235:
                        seen[ny][nx] = True
                        q.append((nx, ny))
            if len(comp) >= 150 and sum(white[y][x] >= 250 for x, y in comp) >= 0.9 * len(comp):
                for x, y in comp:
                    bg[y][x] = True
    out = Image.new("RGBA", (w, h))
    op = out.load()
    for y in range(h):
        for x in range(w):
            r, g, b = px[x, y]
            if bg[y][x]:
                op[x, y] = (r, g, b, 0)
                continue
            a = 255
            if any(0 <= x + dx < w and 0 <= y + dy < h and bg[y + dy][x + dx]
                   for dx in (-1, 0, 1) for dy in (-1, 0, 1)):
                wv = white[y][x]
                if wv > 170:
                    a = max(0, min(255, int((255 - wv) * 255 / 85)))
            op[x, y] = (r, g, b, a)
    return out


def picture(r, k):
    w, h = (r.randint(1, 90), r.randint(1, 90)) if k % 4 else (r.choice((1, 2, 160)), r.randint(1, 160))
    ground = r.choice((255, 250, 235, 229, 227, 120))
    im = Image.new("RGB", (w, h), (ground,) * 3)
    d = ImageDraw.Draw(im)
    for _ in range(r.randint(0, 14)):
        x, y, s = r.randint(-9, w), r.randint(-9, h), r.randint(1, 60)
        v = r.choice((0, 90, 165, 170, 171, 200, 227, 228, 234, 235, 249, 250, 255))
        c = tuple(min(255, v + r.choice((0, 0, 30))) for _i in range(3))
        r.choice((d.ellipse, d.rectangle))([x, y, x + s, y + r.randint(1, 60)], outline=c, fill=c if r.random() < 0.6 else None)
    if k % 3 == 0:   # (noise around the limits)
        a = np.array(im).astype(int) + np.random.RandomState(k).randint(-12, 13, (h, w, 1))
        im = Image.fromarray(np.clip(a, 0, 255).astype(np.uint8), "RGB")
    return im


def main():
    r, bad, holes, soft = random.Random(5), [], 0, 0
    for k in range(400):
        im = picture(r, k)
        a, b = np.array(cutout(im)), np.array(N._cutout(im))
        if a.shape != b.shape or (a != b).any():
            bad.append((k, im.size, int((a != b).sum()) if a.shape == b.shape else "shape"))
        holes += bool((a[..., 3] == 0).any())
        soft += bool(((a[..., 3] > 0) & (a[..., 3] < 255)).any())
    print("%s 400 pictures, every pixel the same (%d with background, %d with soft edges) %s" % (
        "FAIL" if bad else "ok  ", holes, soft, bad[:5]))
    seen = holes > 150 and soft > 100
    print("%s the pictures reach both" % ("ok  " if seen else "FAIL"))
    big = Image.new("RGB", (400, 600), (255, 255, 255))
    ImageDraw.Draw(big).ellipse([40, 40, 360, 560], fill=(200, 60, 60))
    t = time.process_time()
    old = cutout(big)
    m = time.process_time()
    same = (np.array(old) == np.array(N._cutout(big))).all()
    print("%s a 400 x 600 portrait: %.2f s before, %.2f s now" % ("ok  " if same else "FAIL", m - t, time.process_time() - m))
    return 1 if bad or not seen or not same else 0


if __name__ == "__main__":
    sys.exit(main())
