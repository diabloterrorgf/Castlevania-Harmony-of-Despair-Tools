"""Generate the editor's end-to-end test level: block letters spelling a message, built from stage tiles.

  python tools/make_test_level.py [--package 20] [--chapter 12]

Writes projects/test_level.json and builds/installs it as content package HoDEditor_<NN>.
"""
import argparse
import base64
import json
import os
import sys

import numpy as np
from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from hodlib import build_package, library  # noqa: E402

ROOT = library.ROOT
LIB = os.path.join(ROOT, "library")
LINES = ["ECKS GONNA", "GIVE IT TO YA"]
SCREEN_W, SCREEN_H = 16, 12
W, H = 11 * SCREEN_W, 4 * SCREEN_H
PIXEL = 2   # cells per font pixel
SOLID = 3

# (enemy, x in cells, flags). Players start at the left edge, so keep enemies right of cell ~16.
PRESETS = {
    # one enemy from the base game and from each of three DLCs
    "mixed": [("axe_am", 30, 0), ("DLL_FCaxe", 60, 0), ("DLL_FuHannya", 95, 2), ("ya_skl", 120, 0),
              ("DLL_PSgaibon", 150, 0)],
    # 3x Dracula (x1dr00, chapter 6 boss), 5x Astarte (asyu, chapter 7 boss), 3x Warg (DLL_PSanfauglir, Lord of Flies)
    "bosses": [("asyu", 24, 0), ("x1dr00", 40, 0), ("asyu", 56, 0), ("DLL_PSanfauglir", 66, 0), ("asyu", 76, 0),
               ("x1dr00", 92, 0), ("asyu", 108, 0), ("DLL_PSanfauglir", 120, 0), ("x1dr00", 136, 0),
               ("asyu", 152, 0), ("DLL_PSanfauglir", 164, 0)],
}

# Bosses that wait for a boss-room trigger, copied from the stage that ships them: the boss's offset from
# its foot switch, and the foot switch's children (boss door pieces) as (dx, dy, params) from the switch.
# Chapter 6 (stage00_08): Dracula at (320,400), footSwitch at (624,496), bossDoors at (560,432) and (576,496).
BOSS_RIGS = {
    "x1dr00": {"boss": (-304, -96), "switch_params": "0000000100000000",
               "doors": [(-64, -64, "000000013f4ccccd"), (-48, 0, "000000003f4ccccd")]},
}


def boss_rig(enemy, floor_y):
    """Place a boss the way its home stage does: lifted to its usual height, with a foot switch to its
    right that closes the boss doors and starts the fight. Returns the gimmicks to add."""
    rig = BOSS_RIGS[enemy["name"]]
    sx, sy = enemy["x"] // 2 - rig["boss"][0], floor_y
    enemy["x"], enemy["y"] = (sx + rig["boss"][0]) * 2, sy + rig["boss"][1]
    out = [{"x": sx, "y": sy, "name": "footSwitch", "params": rig["switch_params"], "mid": "00" * 10}]
    for dx, dy, params in rig["doors"]:
        out.append({"x": sx + dx, "y": sy + dy, "name": "+bossDoor", "params": params, "mid": "00" * 10})
    return out


FONT = {  # 5x7
    "A": ["01110", "10001", "10001", "11111", "10001", "10001", "10001"],
    "C": ["01111", "10000", "10000", "10000", "10000", "10000", "01111"],
    "E": ["11111", "10000", "10000", "11110", "10000", "10000", "11111"],
    "G": ["01111", "10000", "10000", "10111", "10001", "10001", "01111"],
    "I": ["11111", "00100", "00100", "00100", "00100", "00100", "11111"],
    "K": ["10001", "10010", "10100", "11000", "10100", "10010", "10001"],
    "N": ["10001", "11001", "10101", "10011", "10001", "10001", "10001"],
    "O": ["01110", "10001", "10001", "10001", "10001", "10001", "01110"],
    "S": ["01111", "10000", "10000", "01110", "00001", "00001", "11110"],
    "T": ["11111", "00100", "00100", "00100", "00100", "00100", "00100"],
    "V": ["10001", "10001", "10001", "10001", "10001", "01010", "00100"],
    "Y": ["10001", "10001", "01010", "00100", "00100", "00100", "00100"],
    " ": ["00000"] * 7,
}


def load_cells(key):
    meta = json.load(open(os.path.join(LIB, key, "stage.json")))
    raw = open(os.path.join(LIB, key, "cells.bin"), "rb").read()
    n = meta["width"] * meta["height"]
    fg = np.frombuffer(raw, "<u4", n, 0).reshape(meta["height"], meta["width"])
    bg = np.frombuffer(raw, "<u4", n, 4 * n).reshape(meta["height"], meta["width"])
    hit = np.frombuffer(raw, "<u2", n, 8 * n).reshape(meta["height"], meta["width"])
    return meta, fg, bg, hit


def pick_solid_tile(key, fg, hit):
    """A visible block for the letters: among common opaque tiles on solid collision, prefer bright,
    textured ones (not the black wall fill) whose opposite edges match, so repeats look seamless."""
    atlas = np.asarray(Image.open(os.path.join(LIB, key, "tiles_fg.png")).convert("RGBA")).astype(np.int32)
    vals, counts = np.unique(fg[(hit & 0xFF) == SOLID], return_counts=True)
    best = None
    for v, n in sorted(zip(vals.tolist(), counts.tolist()), key=lambda vc: -vc[1])[:300]:
        r, c = divmod(v, 64)
        t = atlas[r * 16:(r + 1) * 16, c * 16:(c + 1) * 16]
        if not v or t[..., 3].min() < 255 or t[..., :3].mean() < 70 or t[..., :3].std() < 20 or n < 20:
            continue
        seam = np.abs(t[0, :, :3] - t[15, :, :3]).mean() + np.abs(t[:, 0, :3] - t[:, 15, :3]).mean()
        if best is None or seam < best[0]:
            best = (seam, v)
    return best[1]


def filled_window(bg, h=24, w=32):
    """The most varied background block with no empty cells, to tile behind the level."""
    best = None
    for y in range(0, bg.shape[0] - h, 4):
        for x in range(0, bg.shape[1] - w, 4):
            win = bg[y:y + h, x:x + w]
            if not (win == 0).any():
                u = len(np.unique(win))
                if best is None or u > best[0]:
                    best = (u, y, x)
    return bg[best[1]:best[1] + h, best[2]:best[2] + w]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--package", type=int, default=20)
    ap.add_argument("--chapter", type=int, default=12)
    ap.add_argument("--name", default="test_level")
    ap.add_argument("--title", default="Ecks Gonna|Give It To Ya", help="chapter title; | starts a new line")
    ap.add_argument("--preset", choices=sorted(PRESETS), default="mixed", help="which enemies to place")
    ap.add_argument("--rooms", choices=["screens", "single", "arena"], default="screens",
                    help="screens: one room per 16x12 screen; single: the whole level is one room; "
                         "arena: a start room at the left edge and one big room for the rest (bosses such as "
                         "Dracula wake when a player enters their room, so players must not spawn inside it)")
    ap.add_argument("--boss-rigs", action="store_true",
                    help="add each boss's home-stage foot switch + boss doors (not needed for Dracula)")
    ap.add_argument("--background", help="picture to use as the far background instead of castle tiles "
                                         "(path relative to the project folder)")
    a = ap.parse_args()

    src = "stage00_00"
    meta, sfg, sbg, shapes = load_cells(src)
    brick = pick_solid_tile(src, sfg, shapes)
    ref = lambda tile, bg=False: (1 << 24) | (0x800000 if bg else 0) | tile  # noqa: E731

    fg = np.zeros((H, W), np.uint32)
    bg = np.zeros((H, W), np.uint32)
    hit = np.zeros((H, W), np.uint16)
    # Background: repeat a 32x24 block of the source castle's background layer, unless a picture
    # is given; then the tile layer stays empty so the far background shows through.
    if not a.background:
        block = filled_window(sbg)
        for y in range(H):
            for x in range(W):
                t = int(block[y % 24, x % 32])
                if t:
                    bg[y, x] = ref(t, bg=True)

    def solid(x0, y0, x1, y1):
        fg[y0:y1, x0:x1] = ref(brick)
        hit[y0:y1, x0:x1] = SOLID

    solid(0, 0, W, 1)            # ceiling
    solid(0, H - 2, W, H)        # floor
    solid(0, 0, 1, H)            # walls
    solid(W - 1, 0, W, H)

    def letters(text, top):
        width = len(text) * 6 * PIXEL - PIXEL
        x0 = (W - width) // 2
        for i, ch in enumerate(text):
            for fy, row in enumerate(FONT[ch]):
                for fx, bit in enumerate(row):
                    if bit == "1":
                        x = x0 + (i * 6 + fx) * PIXEL
                        y = top + fy * PIXEL
                        solid(x, y, x + PIXEL, y + PIXEL)

    letters(LINES[0], 5)
    letters(LINES[1], 26)

    # Rooms: one per 16x12 screen, numbered row-major from 1.
    for ry in range(H // SCREEN_H):
        for rx in range(W // SCREEN_W):
            if a.rooms == "single":
                rid = 1
            elif a.rooms == "arena":
                rid = 1 if rx == 0 else 2
            else:
                rid = ry * (W // SCREEN_W) + rx + 1
            hit[ry * SCREEN_H:(ry + 1) * SCREEN_H, rx * SCREEN_W:(rx + 1) * SCREEN_W] |= rid << 8

    floor_y = (H - 2) * 16
    players = [[(40 + 16 * i) * 2, floor_y - 1] for i in range(6)]
    enemy = lambda name, cell_x, flags=0: {"x": cell_x * 16 * 2, "y": floor_y - 1, "name": name,  # noqa: E731
                                            "flags": flags, "params": "00" * 8}
    enemies = [enemy(name, cell_x, flags) for name, cell_x, flags in PRESETS[a.preset]]
    gimmicks = []
    for e in enemies:
        if a.boss_rigs and e["name"] in BOSS_RIGS:
            gimmicks += boss_rig(e, floor_y)
    placements = {"players": players, "player_floats": "", "spawners": [], "enemies": enemies, "gimmicks": gimmicks}

    b64 = lambda arr, dt: base64.b64encode(arr.astype(dt).tobytes()).decode()  # noqa: E731
    project = {
        "name": a.name, "title": a.title.replace("|", "\n"), "package": a.package, "chapter": a.chapter,
        "stage": "stage%02d_00" % a.package, "width": W, "height": H, "tilesets": [src],
        "fg": b64(fg.reshape(-1), "<u4"), "bg": b64(bg.reshape(-1), "<u4"), "hit": b64(hit.reshape(-1), "<u2"),
        "far": "stage00_00", "bgm": "BGM_1_1", "bgm_boss": "BGM_1_B1", "area": 0, "flag34": 0, "boss_room": 0,
        "normal": placements, "hard": placements,
    }
    if a.background:
        project["far_image"] = a.background.replace("\\", "/")
    os.makedirs(os.path.join(ROOT, "projects"), exist_ok=True)
    json.dump(project, open(os.path.join(ROOT, "projects", a.name + ".json"), "w"))
    print(build_package.build(project))


if __name__ == "__main__":
    main()
