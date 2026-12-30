"""The pictures a new "Object to throw or break" starts with (things.py): a barrel and its explosion, our own art, drawn here.

  python -m hodlib.things_art FOLDER   writes them there to look at
"""
import math
import os
import random
import sys

BARREL, BLAST = "thing_barrel.png", "thing_blast%d.png"
SIZE, BOOM, STEPS = (30, 38), 128, 8   # (pixels: the barrel, a picture of the explosion, how many of those)
PIVOT, BOX = [15, 38], [2, 1, 28, 38]
WOOD = ((66, 32, 16), (104, 54, 26), (140, 78, 38), (168, 102, 54), (124, 66, 32), (86, 42, 20))
IRON = ((70, 72, 84), (150, 154, 168), (98, 100, 114))


def barrel():
    from PIL import Image, ImageDraw
    w, h = SIZE
    img = Image.new("RGBA", SIZE, (0, 0, 0, 0))
    px = img.load()
    for y in range(h):
        bulge = round(3 * math.sin(math.pi * (y + 0.5) / h))          # wider in the middle
        left, right = 4 - bulge, w - 5 + bulge
        for x in range(left, right + 1):
            t = (x - left) / max(1, right - left)
            c = WOOD[min(5, int(t * 6))]
            if (x - left) % 6 == 5:                                    # the staves' gaps
                c = tuple(v * 2 // 3 for v in c)
            if y in (4, 5, 6, 18, 19, 31, 32, 33):                     # the hoops
                c = IRON[1] if 0.25 < t < 0.45 else IRON[2] if t < 0.75 else IRON[0]
            if x in (left, right) or y in (0, h - 1):
                c = (34, 16, 8)
            px[x, y] = c + (255,)
    d = ImageDraw.Draw(img)                                            # a flame on it: mind this one
    d.polygon([(15, 8), (20, 14), (19, 17), (11, 17), (10, 14)], fill=(214, 66, 24, 255))
    d.polygon([(15, 11), (17, 15), (16, 17), (14, 17), (13, 15)], fill=(255, 208, 72, 255))
    return img


def blast(k):
    """Picture k of the explosion: a flash, a ball of fire made of puffs, their smoke that shrinks away, staves that fly."""
    from PIL import Image
    n, t, mid = BOOM, k / (STEPS - 1), BOOM / 2
    img = Image.new("RGBA", (n, n), (0, 0, 0, 0))
    px, rng = img.load(), random.Random(11)
    puffs = [(0.0, 0.0, 0.62, 0.0)]                                    # where, how big, how long it burns
    for ring, count in ((0.42, 6), (0.68, 9)):
        for i in range(count):
            a = 2 * math.pi * (i + rng.uniform(-0.25, 0.25)) / count
            puffs.append((ring * math.cos(a), ring * math.sin(a), rng.uniform(0.26, 0.36), rng.uniform(-0.12, 0.12)))
    grown = min(1, 0.42 + 1.7 * t)
    big = n * 0.47 * grown
    for x0, y0, size, late in puffs:
        far = math.hypot(x0, y0)
        r = big * size * (1 if t < 0.45 else max(0, 1 - (t - 0.45) * (1.5 + far)))
        if r < 1.5:
            continue
        cx, cy = mid + x0 * big, mid + y0 * big - 12 * t * t
        for y in range(max(0, int(cy - r)), min(n, int(cy + r) + 2)):
            for x in range(max(0, int(cx - r)), min(n, int(cx + r) + 2)):
                d = math.hypot(x + 0.5 - cx, y + 0.5 - cy) / r
                if d > 1:
                    continue
                heat = 1.35 - 0.55 * d - 0.5 * far - 1.45 * (t + late)
                shade = (x + 0.5 - cx + y + 0.5 - cy) / r              # (the smoke is lit from the upper left)
                c = (255, 250, 214) if heat > 0.85 else (255, 214, 88) if heat > 0.62 else (250, 142, 36) if heat > 0.36 else \
                    (206, 66, 22) if heat > 0.12 else (108, 52, 42) if heat > -0.06 else \
                    (104, 98, 104) if shade < -0.5 else (78, 72, 78) if shade < 0.45 else (56, 51, 58)
                px[x, y] = c + (255,)
    for i in range(9):                                                 # the staves
        a, far = i * 0.7 + 0.3, 10 + (44 + 6 * (i % 3)) * min(1, t * 1.5)
        cx, cy, turn = mid + far * math.cos(a), mid + far * math.sin(a) + 20 * t * t, a + 5 * t
        for s in range(-3, 4):
            for o in (0, 1):
                x, y = round(cx + s * math.cos(turn) - o * math.sin(turn)), round(cy + s * math.sin(turn) + o * math.cos(turn))
                if t < 0.95 and 0 <= x < n and 0 <= y < n:
                    px[x, y] = WOOD[1 + i % 3] + (255,)
    return img


def write(folder):
    """The pictures into `folder`, those that aren't there. -> their names, the barrel first."""
    os.makedirs(folder, exist_ok=True)
    names = []
    for i, n in enumerate([BARREL] + [BLAST % k for k in range(STEPS)]):
        img, stem, k = blast(i - 1) if i else barrel(), n[:-4], 1
        while os.path.isfile(os.path.join(folder, n)) and not _same(os.path.join(folder, n), img):   # (someone's own picture of that name)
            k += 1
            n = "%s_%d.png" % (stem, k)
        if not os.path.isfile(os.path.join(folder, n)):
            img.save(os.path.join(folder, n))
        names.append(n)
    return names


def _same(path, img):
    from PIL import Image
    try:
        with Image.open(path) as f:
            return f.size == img.size and f.convert("RGBA").tobytes() == img.tobytes()
    except (OSError, ValueError):
        return False


def own(folder):
    """What a new object's `own` section has: the barrel stands, and breaks with an explosion."""
    from . import gamesounds, things
    names = write(folder)
    frames = [{"src": 0, "pivot": PIVOT, "boxes": [BOX], "name": "barrel"}] + \
        [{"src": i, "pivot": [BOOM // 2, BOOM // 2 + SIZE[1] // 2], "name": "blast %d" % i} for i in range(1, len(names))]
    return {"images": names, "frames": frames,
            "anims": [{"name": "stand", "keys": [[0, 60]], "loop": True},
                      {"name": "break", "keys": [[i, 3 if i < 4 else 5] for i in range(1, len(names))], "loop": False}],
            "move": {"think": "idle", "gravity": True, "box": "auto"}, "touch": False,
            "sound_on": {"death": gamesounds.names().index("SE_UNI_BOMB_M")},   # (the game's own explosion)
            "object": dict(things.NEW, blast={"size": 60, "enemies": 80, "players": 40, "deadly": False}, **{"break": 1})}


if __name__ == "__main__":
    print("\n".join(write(sys.argv[1])))
