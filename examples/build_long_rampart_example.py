"""Long Rampart Example: a very large level (640 x 80 cells) with a background picture of its own.

Writes "examples/levels/Long Rampart Example.json" and "examples/levels/assets/long_rampart_night.png" (see
example_level_kit.py). A walk over a snowy rampart from left to right, four broken places with a lower walk under them, and
an Axe Knight at the end that must be beaten: then the boss chest comes. The picture is drawn here, by this script: no game
art and nothing from elsewhere in it. OpenHoD only (a level over 512 cells a side), no DLC.
Run:  python examples/build_long_rampart_example.py"""
import os

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

import example_level_kit as kit

W, H, TOP, LOW = 640, 80, 50, 63          # TOP: the rampart's floor row, LOW: the lower walk's
PICTURE = "long_rampart_night.png"
BREAKS = ((96, 116), (212, 236), (338, 358), (452, 480))      # the broken places: columns [from, to)


def night(path):
    """A moonlit night, 1920 x 1080: the size the game shows a very large level's picture in."""
    w, h, rng = 1920, 1080, np.random.default_rng(22)
    y = np.linspace(0, 1, h)[:, None]
    sky = np.stack([np.interp(y, (0, .45, .8, 1), c) for c in ((8, 24, 74, 96), (12, 34, 78, 92), (34, 74, 112, 118))], 2)
    img = np.repeat(sky, w, 1)
    mx, my, r = 1360, 270, 105
    d = np.hypot(np.arange(w)[None, :] - mx, np.arange(h)[:, None] - my)
    img += np.exp(-np.maximum(d - r, 0) / 150)[..., None] * np.array([70, 74, 82])
    im = Image.fromarray(np.clip(img, 0, 255).astype(np.uint8), "RGB")
    draw = ImageDraw.Draw(im)
    for _ in range(420):                                                       # stars
        x, sy, v = int(rng.integers(w)), int(rng.integers(int(h * .55))), int(rng.integers(90, 230))
        if np.hypot(x - mx, sy - my) > r + 60:
            draw.ellipse([x, sy, x + int(v > 190), sy + int(v > 190)], fill=(v, v, min(255, v + 20)))
    draw.ellipse([mx - r, my - r, mx + r, my + r], fill=(228, 230, 214))
    for x, sy, s in ((-38, -30, 24), (22, 8, 32), (-14, 46, 17), (48, -46, 13), (-62, 20, 11)):
        draw.ellipse([mx + x - s, my + sy - s, mx + x + s, my + sy + s], fill=(208, 211, 200))
    clouds = Image.new("L", (w, h), 0)
    c = ImageDraw.Draw(clouds)
    for _ in range(46):
        x, sy, a = int(rng.integers(-200, w)), int(rng.integers(120, 560)), int(rng.integers(160, 520))
        c.ellipse([x, sy, x + a, sy + a // 12], fill=int(rng.integers(26, 70)))
    im.paste(Image.new("RGB", (w, h), (120, 134, 166)), mask=clouds.filter(ImageFilter.GaussianBlur(16)))

    def ridge(base, height, rough, colour, seed):                              # a mountain chain
        g, line, step, amp = np.random.default_rng(seed), np.zeros(w), 480, float(height)
        while step >= 6:
            p = g.uniform(-amp, amp, w // step + 3)
            line += np.interp(np.arange(w), np.arange(len(p)) * step, p)
            step, amp = step // 2, amp * rough
        pts = [(x, int(base - line[x])) for x in range(0, w, 3)]
        ImageDraw.Draw(im).polygon([(0, h)] + pts + [(w, pts[-1][1]), (w, h)], fill=colour)
        return line

    def mist(y0, colour, strength):
        m = np.zeros((h, w), np.uint8)
        m[y0:] = (np.linspace(0, strength, h - y0)[:, None]).astype(np.uint8)
        im.paste(Image.new("RGB", (w, h), colour), mask=Image.fromarray(m))
    ridge(690, 150, .48, (58, 74, 112), 3)
    mist(560, (112, 126, 156), 120)
    ridge(800, 110, .5, (36, 48, 80), 8)
    mist(700, (96, 110, 142), 110)
    draw = ImageDraw.Draw(im)                                                  # a far castle
    dark, lit = (17, 22, 42), (242, 190, 96)
    draw.polygon([(150, 1080), (240, 850), (330, 800), (640, 800), (740, 860), (860, 1080)], fill=dark)
    for x, top, bw, roof in ((270, 640, 58, 90), (352, 560, 74, 130), (446, 470, 84, 170), (552, 600, 66, 110), (634, 690, 48, 70)):
        draw.rectangle([x, top, x + bw, 860], fill=dark)
        draw.polygon([(x - 9, top), (x + bw // 2, top - roof), (x + bw + 9, top)], fill=dark)
        for k in range(3):
            wx, wy = x + int(rng.integers(12, bw - 14)), top + 24 + 44 * k
            draw.rectangle([wx, wy, wx + 5, wy + 11], fill=lit)
    draw.rectangle([300, 740, 660, 860], fill=dark)
    for x in range(300, 660, 24):
        draw.rectangle([x, 728, x + 12, 742], fill=dark)
    ridge(960, 60, .55, (15, 20, 38), 14)
    for _ in range(150):                                                       # firs
        x, s = int(rng.integers(w)), int(rng.integers(34, 96))
        b = int(rng.integers(985, 1075))
        for k in range(3):
            draw.polygon([(x - s // 4 - k * s // 12, b - s + (k + 1) * s // 3), (x, b - s + k * s // 4), (x + s // 4 + k * s // 12, b - s + (k + 1) * s // 3)], fill=(9, 13, 26))
        draw.rectangle([x - 2, b - 4, x + 2, h], fill=(9, 13, 26))
    im.save(path, optimize=True)


lv = kit.Level("Long Rampart Example", "The Long Rampart\nExample", "5b0c8f0e-7f0d-4e0b-9a52-3f1a6d1c9e27", W, H, bgm="BGM_1_3")
lv.open(4, 4, W - 4, TOP)
for a, b in BREAKS:
    lv.open(a, TOP, b, LOW)
# the rampart's front, 8 columns a bay: the walk's edge, a wall with loopholes, a frieze and arches; below it the same again
for y in range(TOP, H, 11):
    for layer in ("bg", "fg"):
        lv.fill((164, 115, 172, 126), (0, y, W, y + 11), layer)
for a, b in BREAKS:                                             # (nothing of it in the broken places)
    lv.fg[TOP:LOW, a:b] = lv.bg[TOP:LOW, a:b] = 0
    lv.fill((164, 115, 172, 117), (a - 4, LOW, b + 4, LOW + 2), "fg")
    for k, row in enumerate(range(LOW - 3, TOP - 1, -3)):       # planks back up, at both ends
        lv.plank(a + (0 if k % 2 == 0 else 2), row, 2)
        lv.plank(b - (2 if k % 2 == 0 else 4), row, 2, left=False)
    for x in (a - 2, b):                                        # a pier at each side
        lv.fg[TOP:LOW, x:x + 2] = lv.bg[TOP:LOW, x:x + 2] = 0
        lv.dress(kit.TAN, (x, TOP, x + 2, LOW))
for a, b in ((0, 4), (W - 4, W)):                               # a tower at each end
    lv.fg[:, a:b] = lv.bg[:, a:b] = 0
lv.dress(kit.TAN, (0, 0, 4, H))
lv.dress(kit.TAN, (W - 4, 0, W, H))
for x in range(0, W, 4):                                        # (the top edge of the level: a row of dark stone, out of sight)
    lv.fg[0:4, max(4, x):min(W - 4, x + 4)] = lv.art("fg", 174, 90)
for a, b in zip((4,) + tuple(b for _a, b in BREAKS), tuple(a for a, _b in BREAKS) + (W - 4,)):   # the snowy railing, behind the players
    for x in range(a, b):
        for r in range(3):
            v = lv.art("fg", 164 + x % 8, 112 + r)
            if v:
                lv.bg[TOP - 3 + r, x] = v
steps = ((60, 5), (150, 6), (190, 5), (270, 6), (310, 5), (390, 6), (425, 5), (520, 6), (560, 5))
for x, n in steps:                                              # ledges over the walk
    lv.ledge(x, TOP - 4, n)

lv.start(8 * 16, TOP)
for x in range(20, W - 60, 40):
    if not any(a - 1 <= x <= b for a, b in BREAKS):
        lv.candle(x, TOP)
for x in (50, 78, 140, 172, 262, 296, 376, 410, 500, 540):
    lv.enemy("zombi" if x % 4 == 0 else "ya_skl", 16 * x, 16 * TOP - 1)
for a, b in BREAKS:
    lv.enemy("ya_skl", 8 * (a + b), 16 * LOW - 1)
lv.enemy("axe_am", 16 * 604, 16 * TOP - 1, boss_need=True)      # Must be beaten: the boss chest comes when it falls
lv.boss_chest(16 * 622, TOP)

lv.extra.update(far_image="projects/assets/" + PICTURE, far_fit="cover", level_script="""-- The long rampart
-- This script only shows the signs. The level itself needs no script.
-- WHAT TO LOOK AT: the level is 640 cells wide, and the night behind it is a picture of the level's own:
-- Level settings, "...or picture". In a level this large the picture fills the screen and stands still behind the walk;
-- 1920 x 1080 is the best size for it. The Axe Knight at the end is set to "Must be beaten".
""" + kit.signs([
    (4, 0, 40, H, "This level is 640 cells wide.", "The night behind it is a picture of the level's own."),
    (84, 0, 116, H, "The rampart is broken here: take the lower walk", "and climb the planks at its other end."),
    (300, 0, 330, H, "Half way."),
    (570, 0, 596, H, "Beat the Axe Knight. Then the chest comes.")]))
if __name__ == "__main__":
    os.makedirs(os.path.join(kit.LEVELS, "assets"), exist_ok=True)
    night(os.path.join(kit.LEVELS, "assets", PICTURE))
    lv.write()
