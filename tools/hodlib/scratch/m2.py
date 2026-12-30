"""Milestone M2 (FROM_SCRATCH_ENEMY_DESIGN.md "M2 results"): a walking from-scratch enemy, end to end.

  python -m hodlib.scratch.m2 [--no-modules] [--profiles dojutsu,harmonyrecomp]     (from tools/)

"Fungo": an original little walking mushroom (red cap, white spots, two stubby feet), drawn here with PIL (no game
art): an idle animation (2 frames) and its own walk animation (4 frames), every frame with hitbox 0 (its body box:
it hurts on touch and is what players hit). Its code is a real XEX2 with real PowerPC from our generator (guestlib +
walker): gravity on and a collision box from its hitbox 0 the DLC way, so the exe stands it on floors, stops it at
walls and lets it fall; a patrol that walks, turns at walls and ledges through the exe's own map services, and stops
briefly now and then. M1's behaviours stay (hurts on touch, takes hits, dies, drops a Potion). Then both recomps'
codegens and host builds, and the test level projects/zz_test_scratch_m2.json (floors, a wall, a ledge, a pit, a
45 degree slope and a two-cell slope).

Kept apart from M1 (DLL_Gloop at 0x87F00000): its own name, stems and guest slot (0x87D00000), so the M1 level and
its build stay as tested.
"""
import argparse
import base64
import io
import json
import os
import time

import numpy as np

from .. import library
from . import artpack, csrcol, guestlib, harness, opdfile, ownkind, records, stems, walker, xexcheck, xexwrite

NAME = "DLL_Fungo"
STEM = "fungo"
IMAGE_BASE = 0x87D00000      # a free guest slot here (hodlib/enemylib.used_slots: 0x86000000, 0x87E00000, 0x87F00000)
FOLDER = NAME
RESOURCE = "data/enemy/%s/p_%s.opd" % (FOLDER, STEM)
LEVEL = os.path.join(library.ROOT, "projects", "zz_test_scratch_m2.json")
STATS = {"hp": 30, "attack": 12, "defense": 0, "defense2": 0, "points": 150, "common": 0xD0001, "common_chance": 1000,
         "rare": 0, "rare_chance": 0, "soul": 0, "soul_chance": 0, "resist": [0, 0, 0, 50, -50, 0, 0, 0, 0, 0, 0]}
DESC = ("A wandering toadstool. It walks its ledge, turns at walls and drops, and stops now and then to look around. "
        "Made from scratch: its own art, frames, code and records.")
PATROL = dict(speed=40.0, ledges="turn", pause_chance=3, pauses=(0.5, 0.8, 1.1, 1.4), idle=0, walk=1, cooldown=0.2)

# palette (index: colour); 0 transparent
(OUTLINE, CAP_D, CAP, CAP_L, SPOT, STEM_D, STEM_C, STEM_L, EYE, EYE_W, MOUTH, FOOT, FOOT_D) = range(1, 14)
COLOURS = {OUTLINE: (40, 20, 24), CAP_D: (136, 24, 32), CAP: (200, 48, 48), CAP_L: (240, 112, 96),
           SPOT: (248, 244, 232), STEM_D: (176, 148, 112), STEM_C: (232, 212, 172), STEM_L: (252, 240, 212),
           EYE: (32, 24, 40), EYE_W: (255, 255, 255), MOUTH: (120, 40, 48), FOOT: (120, 80, 48), FOOT_D: (80, 52, 32)}
W = H = 48
BASE = 44                    # the lowest row of the feet: the pivot's row (the frame is drawn from the pivot up)


def draw_frame(bob=0, feet=(0, 0), lift=(0, 0), blink=False):
    """One frame, facing left (the art's own facing; flip 2 mirrors it): bob = px the body sits lower; feet = x offsets
    of the front (left) and back (right) foot; lift = px each foot is raised. -> (RGBA array, pivot, hitbox 0)."""
    from PIL import Image, ImageDraw
    img = Image.new("P", (W, H), 0)
    d = ImageDraw.Draw(img)
    cx = W // 2
    # feet (behind the stem's bottom)
    for (fx, ly, front) in ((cx - 7 + feet[0], lift[0], True), (cx + 5 + feet[1], lift[1], False)):
        y1 = BASE - ly
        d.rounded_rectangle((fx - 5, y1 - 4, fx + 4, y1), radius=2, fill=OUTLINE)
        d.rounded_rectangle((fx - 4, y1 - 3, fx + 3, y1 - 1), radius=1, fill=FOOT if front else FOOT_D)
    # stem (the body with the face)
    top = 13 + bob                               # (under the cap's rim, which overlaps it)
    d.rounded_rectangle((cx - 9, top, cx + 9, BASE - 3 + min(bob, 1)), radius=5, fill=OUTLINE)
    d.rounded_rectangle((cx - 8, top + 1, cx + 8, BASE - 4 + min(bob, 1)), radius=4, fill=STEM_C)
    d.rectangle((cx + 4, top + 3, cx + 7, BASE - 6), fill=STEM_D)
    d.rectangle((cx - 7, top + 3, cx - 5, BASE - 8), fill=STEM_L)
    # face, looking left
    ey = top + 6
    for ex in (cx - 6, cx + 1):
        if blink:
            d.line((ex, ey + 2, ex + 4, ey + 2), fill=EYE, width=1)
        else:
            d.ellipse((ex, ey, ex + 4, ey + 5), fill=EYE_W, outline=EYE)
            d.rectangle((ex + 1, ey + 2, ex + 2, ey + 4), fill=EYE)
    d.arc((cx - 6, ey + 6, cx, ey + 10), 20, 160, fill=MOUTH)
    # cap
    ct = 5 + bob
    cap = (cx - 18, ct, cx + 18, ct + 22)
    d.pieslice(cap, 180, 360, fill=OUTLINE)
    d.pieslice((cap[0] + 1, cap[1] + 1, cap[2] - 1, cap[3] - 1), 180, 360, fill=CAP_D)
    d.pieslice((cap[0] + 2, cap[1] + 1, cap[2] - 3, cap[3] - 4), 180, 360, fill=CAP)
    d.pieslice((cap[0] + 5, cap[1] + 3, cx + 2, cap[3] - 9), 180, 290, fill=CAP_L)
    d.line((cap[0], ct + 11, cap[2], ct + 11), fill=OUTLINE)
    for sx, sy, r in ((cx - 9, ct + 5, 3), (cx + 3, ct + 2, 2), (cx + 10, ct + 6, 3), (cx - 2, ct + 8, 2)):
        d.ellipse((sx - r, sy - r, sx + r, sy + r), fill=SPOT)
    pal = [0, 0, 0] * 256
    for i, c in COLOURS.items():
        pal[3 * i:3 * i + 3] = c
    img.putpalette(pal)
    rgba = np.asarray(img.convert("RGBA")).copy()
    rgba[..., 3] = np.where(np.asarray(img) == 0, 0, 255)
    box = (cx - 13, ct + 3, cx + 13, BASE)       # hitbox 0: cap and stem down to the pivot row
    return rgba, (cx, BASE), box


# frames: idle 0-1, walk 2-5 (feet stepping, the body bobbing)
FRAMES = [dict(), dict(bob=1, blink=True),
          dict(feet=(-3, 2), lift=(1, 0)), dict(bob=1, feet=(-1, 0)), dict(feet=(2, -3), lift=(0, 1)), dict(bob=1, feet=(0, -1))]
IDLE = [(0, 30), (1, 10), (0, 40), (1, 10)]          # (frame, 1/60 s)
WALK = [(2, 7), (3, 7), (4, 7), (5, 7)]


def make_art():
    """-> (packed art, opd bytes, {sprite file: bytes}, portrait PNG bytes)."""
    frames = []
    for i, kw in enumerate(FRAMES):
        rgba, pivot, box = draw_frame(**kw)
        frames.append({"image": rgba, "pivot": pivot, "hitboxes": [box], "name": ("idle%d" % i) if i < 2 else "walk%d" % (i - 2)})
    packed = artpack.pack(frames)
    col_name = "c_%s.col" % STEM
    page_names = ["f_%s%s.csr" % (STEM, "" if i == 0 else "%d" % i) for i in range(len(packed.pages))]
    opd = opdfile.OpdFile(col_name, page_names, packed.frames, [opdfile.Anim("idle", IDLE), opdfile.Anim("walk", WALK)])
    blob = opd.write()
    files = {"p_%s.opd" % STEM: blob, col_name: csrcol.write_col(packed.rows)}
    for n, page in zip(page_names, packed.pages):
        files[n] = csrcol.write_csr(page)
    from PIL import Image
    big = Image.fromarray(draw_frame()[0]).resize((W * 5, H * 5), Image.NEAREST)
    buf = io.BytesIO()
    big.save(buf, "PNG")
    return packed, blob, files, buf.getvalue()


BOX_HALF = 9                 # the author's half width: the stem and feet (the cap, wider, is only in hitbox 0)


def collision_box(packed=None):
    """The collision box from frame 0's hitbox 0 (walker.box_from_hitbox: the zombie's {l, t + 1, r, b + 1} rule), with
    the author's half width (BOX_HALF: at most walker.WALKER_HALF_MAX, so 45 degree down-slopes are walked)."""
    packed = packed or make_art()[0]
    x, y, w, h = packed.frames[0].hitboxes[0]
    return walker.box_from_hitbox((x, y, x + w, y + h), half=BOX_HALF)


def spec(box=None, **patrol):
    p = dict(PATROL, **patrol)
    return guestlib.EnemySpec(NAME, [RESOURCE], [(1, 0, 1, 0)], body=(1, 0), attack_flags=0, gravity=True,
                              think="patrol", on_died="hide", box=box or collision_box(), patrol=walker.Patrol(**p))


def expect(box=None):
    s = spec(box)
    return {"name": NAME, "resources": s.resources, "parts": s.parts, "body": s.body, "hide_on_death": True,
            "attack_flags": 0, "gravity": True, "box": s.box}


# ---------------------------------------------------------------------- the test level
COLS, ROWS = 200, 68
F = ROWS - 5                 # the floor's top row (as aiscenarios.FLOOR_ROW)


def level_cells():
    """The M2 test room (rows of collision codes, top first; outside the room counts as a full block):
      A  cols 0-47:   a flat floor with the player starts; a wall (4 cells) at col 46: walker A turns at it
      B  cols 48-75:  a platform 4 cells up (a ledge on both sides): walker B turns at both edges
      C  cols 76-111: a floor with a pit (cols 92-96, 3 cells deep): walker C turns at the pit
      D  cols 112-199: a 45 degree slope up (3 cells, 0x45), a plateau, a two-cell slope down (0xA1 / 0x81), a floor,
                       and a closing wall at col 196: walker D crosses both slopes without turning and turns at the wall."""
    g = [[0] * COLS for _ in range(ROWS)]

    def fill(c0, c1, row):
        for c in range(c0, c1):
            for r in range(row, ROWS):
                g[r][c] = 3
    fill(0, 48, F)
    for r in range(F - 4, F):
        g[r][46] = 3
        g[r][47] = 3
    fill(48, 76, F - 4)
    fill(76, 92, F)
    fill(92, 97, F + 3)
    fill(97, 112, F)
    # D: the 45 degree slope up to the right (0x45: floor rising to the right), 3 rows
    col = 116
    fill(112, col, F)
    row = F
    for _ in range(3):
        row -= 1
        g[row][col] = 0x45
        for r in range(row + 1, ROWS):
            g[r][col] = 3
        col += 1
    fill(col, 150, F - 3)
    # a two-cell slope down to the right (0x81, 0xA1 per row: aiscenarios' "slope2" codes), 2 rows
    col, row = 150, F - 3
    for _ in range(2):
        for code in (0x81, 0xA1):
            g[row][col] = code
            for r in range(row + 1, ROWS):
                g[r][col] = 3
            col += 1
        row += 1
    fill(col, COLS, F - 1)
    for r in range(F - 5, F - 1):
        g[r][196] = 3
        g[r][197] = 3
    return g


# placed walkers: (x px, facing +1 right / -1 left); y comes from the floor under x (pivot 1 px above it)
WALKERS = [(400, -1), (980, 1), (1400, 1), (1950, -1)]
PLAYER_X = 160


def level():
    """The M2 test level: the room above drawn with Chapter 1's tiles (enemypreview's way), four Fungos."""
    from .. import aiscenarios, enemypreview
    cells = level_cells()
    room = {"cells": cells, "cols": COLS, "rows": ROWS}
    tiles, back = enemypreview.pick_tiles(os.path.join(library.ROOT, "library", enemypreview.TILE_STAGE))
    fg, bg, hit = enemypreview.layers(room, tiles, back)
    grid = aiscenarios.Grid(cells)
    pfloor = grid.surface(PLAYER_X)
    players = [[((PLAYER_X + dx) << 1) | 1, pfloor - 1] for dx in (0, -12, -24, 12, -36, 24)]
    placed = []
    for x, face in WALKERS:
        placed.append({"x": (x << 1) | (1 if face > 0 else 0), "y": grid.surface(x) - 1, "name": "@fungo", "flags": 0,
                       "params": "0000000000000000"})
    pl = {"players": players, "player_floats": "", "spawners": [], "gimmicks": [], "enemies": placed}
    entry = dict({"id": "fungo", "base": ownkind.OWN_BASE, "name": "Fungo", "desc": DESC, "bestiary": True,
                  "own": {"name": NAME, "image_base": "0x%08X" % IMAGE_BASE}}, **STATS)
    p = {"name": "zz_test_scratch_m2", "title": "zz_test_scratch_m2", "id": "zz_test_scratch_m2", "package": 19,
         "chapter": 13, "stage": "stage19_00", "width": COLS, "height": ROWS, "tilesets": [enemypreview.TILE_STAGE],
         "fg": base64.b64encode(fg.tobytes()).decode(), "bg": base64.b64encode(bg.tobytes()).decode(),
         "hit": base64.b64encode(hit.tobytes()).decode(), "far": enemypreview.TILE_STAGE, "far_image": "",
         "bgm": "BGM_1_1", "bgm_boss": "BGM_1_B1", "area": 0, "flag34": 0, "boss_room": 0, "normal": pl,
         "hard": json.loads(json.dumps(pl)), "format": 3, "custom_enemies": [entry], "spawner_x": "px"}
    return p


def make_level():
    """level() saved as projects/zz_test_scratch_m2.json, for the editor and the game."""
    with open(LEVEL, "w", encoding="utf-8") as f:
        json.dump(level(), f)
    return LEVEL


# ---------------------------------------------------------------------- build
def build_xex(sp=None):
    m, how = guestlib.build(sp or spec())
    xex, info = xexwrite.write(m, IMAGE_BASE, NAME + ".dll")
    probs = xexcheck.check(xex, [a for _, a, _ in info["funcs"]])
    if probs:
        raise RuntimeError("xex check: %s" % probs)
    return xex, info, how


def build(modules=True, profiles=("dojutsu", "harmonyrecomp"), log=print):
    rep = {}
    stems.check(["p_" + STEM, "f_" + STEM, "c_" + STEM], skip=FOLDER)
    packed, opd_blob, files, png = make_art()
    rep["art"] = {"frames": len(packed.frames), "pages": len(packed.pages), "rows": len(packed.rows),
                  "parts": packed.parts_total, "unique_parts": packed.parts_unique, "files": {k: len(v) for k, v in files.items()},
                  "box": collision_box(packed)}
    log("art: %(frames)d frames, %(parts)d parts (%(unique_parts)d unique) on %(pages)d page(s), %(rows)d palette row(s); box %(box)s" % rep["art"])
    xex, info, how = build_xex(spec(collision_box(packed)))
    from . import m2world
    hr = harness.run(xex, expect(collision_box(packed)), services=m2world.no_stage_services())
    rep["xex"] = {"bytes": len(xex), "functions": len(info["funcs"]), "code_bytes": len(info["text"]),
                  "slots": {k: sum(1 for v in how.values() if v == k) for k in ("generic", "hand", "hook")},
                  "harness": hr["steps"]}
    log("xex: %d bytes, %d functions, %d code bytes; harness: %s" % (len(xex), len(info["funcs"]), len(info["text"]), "; ".join(hr["steps"])))
    import tempfile
    tmp = tempfile.mkdtemp()
    pic = os.path.join(tmp, "fungo.png")
    with open(pic, "wb") as f:
        f.write(png)
    portrait = records.portrait_dds(pic)
    d = ownkind.write_store(NAME, IMAGE_BASE, xex, files, portrait,
                            extra={"stems": ["p_" + STEM, "f_" + STEM, "c_" + STEM], "milestone": "M2"})
    rep["store"] = d
    log("stored in %s" % d)
    if modules:
        from . import m1
        rep["modules"] = {}
        for prof in profiles:
            t = time.time()
            try:
                out = m1._build_profile(prof, log, name=NAME, image_base=IMAGE_BASE)
                rep["modules"][prof] = {"seconds": round(time.time() - t, 1), "code_size": out["code_size"],
                                        "runtime_imports": out["runtime_imports"]}
            except Exception as e:  # noqa: BLE001  (reported, the other profile still builds)
                rep["modules"][prof] = {"error": str(e)[-800:], "seconds": round(time.time() - t, 1)}
            log("%s: %s" % (prof, rep["modules"][prof]))
    rep["level"] = make_level()
    return rep


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-modules", action="store_true")
    ap.add_argument("--profiles", default="dojutsu,harmonyrecomp")
    a = ap.parse_args()
    rep = build(not a.no_modules, tuple(p for p in a.profiles.split(",") if p))
    print(json.dumps(rep, indent=1, default=str))


if __name__ == "__main__":
    main()
