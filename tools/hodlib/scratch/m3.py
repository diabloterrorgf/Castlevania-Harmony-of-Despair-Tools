"""Milestone M3 (FROM_SCRATCH_ENEMY_DESIGN.md "M3 results"): a from-scratch enemy run by an Enemy Maker AI compiled to
PowerPC, end to end.

  python -m hodlib.scratch.m3 [--no-modules] [--profiles dojutsu,harmonyrecomp]     (from tools/)

"Snort": an original little boar (brown bristles, a pale tusk, a pink snout), drawn here with PIL (no game art): idle,
walk, alert, run and bite animations, each frame with hitbox 0 (the bite's reaches forward: the attack box). Its
behaviour is an ordinary HoD Script (SCRIPT below), the same language the Enemy Maker writes for clones, compiled by
aicomp into the enemy's XEX: it paces its spot, notices a player on its floor, squeals, chases, bites up close, stops
for a breath when the player gets away (or at a wall or a drop), and walks back home. Every action goes through our
library (ailib) and the exe's services; no projectiles.

The test level projects/zz_test_scratch_m3.json: a Snort penned in by two small blocks next to the player start (the
kill check: stand at the block and attack), one on an open floor (notice, chase, bite, pause, home) and one on a
platform (it stops at the platform's edges and goes home).
"""
import argparse
import base64
import io
import json
import os
import time

import numpy as np

from .. import library
from . import aicomp, artpack, csrcol, guestlib, harness, opdfile, ownkind, records, stems, walker

NAME = "DLL_Snort"
STEM = "snort"
IMAGE_BASE = 0x87C00000      # a free guest slot here (enemylib.used_slots: 0x86000000, 0x87D00000-0x87F00000)
FOLDER = NAME
RESOURCE = "data/enemy/%s/p_%s.opd" % (FOLDER, STEM)
LEVEL = os.path.join(library.ROOT, "projects", "zz_test_scratch_m3.json")
STATS = {"hp": 40, "attack": 14, "defense": 0, "defense2": 0, "points": 200, "common": 0xD0001, "common_chance": 1000,
         "rare": 0, "rare_chance": 0, "soul": 0, "soul_chance": 0, "resist": [0, 0, 0, 0, 0, 50, -50, 0, 0, 0, 0]}
DESC = ("A short-tempered boar. It paces its patch, squeals at intruders, charges and bites, and trots home when they "
        "get away. Made from scratch: its own art, frames, code, AI and records.")

ANIM_IDLE, ANIM_WALK, ANIM_ALERT, ANIM_RUN, ANIM_BITE = range(5)
SCRIPT = """\
# Snort: paces its spot, notices a player on its floor, squeals, chases, bites, pauses, goes home.
state patrol:
    anim 1
    goto pace
state pace:
    move patrol 0.6
    if dx(home) > 96:
        face right
    if dx(home) < -96:
        face left
    if distance(player) < 160 and abs(dy(player)) < 48:
        goto notice
state notice:
    move stop
    face player
    anim 2
    say "!"
    wait 0.5
    goto chase
state chase:
    anim 3
    goto run
state run:
    move toward player 1.6
    if distance(player) < 30:
        goto bite
    if distance(player) > 260 or abs(dx(home)) > 320 or abs(dy(player)) > 64:
        goto rest
    if wall_ahead or ledge_ahead:
        goto rest
state bite:
    move stop
    face player
    attack 4
    wait 0.6
    goto rest
state rest:
    move stop
    anim 0
    wait 1
    goto decide
state decide:
    if distance(player) < 160 and abs(dy(player)) < 48 and not wall_ahead and not ledge_ahead:
        goto chase
    if distance(player) < 160 and abs(dy(player)) < 48:
        face player
        wait 0.5
        goto decide
    goto home
state home:
    anim 1
    goto trot
state trot:
    move home 0.8
    if distance(player) < 120 and abs(dy(player)) < 48:
        goto notice
    if abs(dx(home)) < 4:
        goto patrol
"""
AI = {"mode": "replace", "level": "script", "script": SCRIPT}

# palette (index: colour); 0 transparent
(OUTLINE, FUR_D, FUR, FUR_L, SNOUT, SNOUT_D, TUSK, EYE, EYE_W, HOOF, MOUTH, MARK, MARK_D) = range(1, 14)
COLOURS = {OUTLINE: (36, 22, 18), FUR_D: (92, 56, 36), FUR: (140, 92, 56), FUR_L: (184, 136, 92),
           SNOUT: (232, 156, 160), SNOUT_D: (176, 96, 104), TUSK: (248, 240, 216), EYE: (24, 16, 16),
           EYE_W: (255, 255, 255), HOOF: (60, 40, 32), MOUTH: (120, 28, 36), MARK: (255, 220, 64), MARK_D: (200, 120, 24)}
W, H = 48, 44
BASE = 40                    # the hooves' lowest row: the pivot's row


def draw_frame(legs=(0, 0, 0, 0), lift=(0, 0, 0, 0), bob=0, blink=False, lunge=0, mouth=False, alert=False, low=0):
    """One frame facing left (flip 2 mirrors it). legs: x offsets of the 4 legs (front 2, back 2); lift: px raised;
    bob: px lower; lunge: px the head reaches forward (left); low: px the body crouches (running). -> (RGBA, pivot,
    hitbox 0)."""
    from PIL import Image, ImageDraw
    img = Image.new("P", (W, H), 0)
    d = ImageDraw.Draw(img)
    cx = W // 2 + 2
    by = BASE - 8 + bob + low                     # the body's lower edge
    # legs (behind the body)
    for i, (lx, dx, ly) in enumerate(zip((cx - 11, cx - 6, cx + 6, cx + 11), legs, lift)):
        x = lx + dx
        y1 = BASE - ly
        d.rectangle((x - 2, by - 3, x + 2, y1), fill=OUTLINE)
        d.rectangle((x - 1, by - 3, x + 1, y1 - 2), fill=FUR_D if i % 2 else FUR)
        d.rectangle((x - 1, y1 - 1, x + 1, y1), fill=HOOF)
    # body
    top = by - 19
    d.ellipse((cx - 16, top, cx + 15, by + 1), fill=OUTLINE)
    d.ellipse((cx - 15, top + 1, cx + 14, by), fill=FUR)
    d.ellipse((cx - 10, top + 2, cx + 10, top + 9), fill=FUR_L)
    for k in range(5):                            # bristles along the back
        bx = cx - 6 + 4 * k
        d.line((bx, top + 1, bx + 2, top - 3), fill=FUR_D)
    d.line((cx + 14, top + 8, cx + 19, top + 4), fill=OUTLINE, width=2)   # tail
    # head (left), reaching forward when it lunges
    hx = cx - 17 - lunge
    hy = top + 4
    d.ellipse((hx - 3, hy, hx + 13, hy + 14), fill=OUTLINE)
    d.ellipse((hx - 2, hy + 1, hx + 12, hy + 13), fill=FUR)
    d.polygon([(hx + 8, hy + 1), (hx + 12, hy - 5), (hx + 13, hy + 3)], fill=OUTLINE)  # ear
    d.polygon([(hx + 9, hy + 1), (hx + 12, hy - 3), (hx + 12, hy + 2)], fill=FUR_D)
    d.ellipse((hx - 7, hy + 6, hx + 1, hy + 13), fill=OUTLINE)                          # snout
    d.ellipse((hx - 6, hy + 7, hx, hy + 12), fill=SNOUT)
    d.point((hx - 4, hy + 9), fill=SNOUT_D)
    d.point((hx - 2, hy + 9), fill=SNOUT_D)
    if mouth:
        d.polygon([(hx - 5, hy + 12), (hx + 3, hy + 12), (hx - 1, hy + 16)], fill=MOUTH, outline=OUTLINE)
    d.line((hx + 1, hy + 11, hx - 2, hy + 7), fill=TUSK, width=2)                       # tusk
    ey = hy + 4
    if blink:
        d.line((hx + 2, ey + 1, hx + 5, ey + 1), fill=EYE)
    else:
        d.ellipse((hx + 1, ey - 1, hx + 5, ey + 3 + (1 if alert else 0)), fill=EYE_W, outline=EYE)
        d.rectangle((hx + 2, ey, hx + 3, ey + 1), fill=EYE)
    if alert:                                     # "!" over its head
        d.rectangle((hx + 8, hy - 14, hx + 11, hy - 7), fill=MARK, outline=MARK_D)
        d.rectangle((hx + 8, hy - 5, hx + 11, hy - 3), fill=MARK, outline=MARK_D)
    pal = [0, 0, 0] * 256
    for i, c in COLOURS.items():
        pal[3 * i:3 * i + 3] = c
    img.putpalette(pal)
    rgba = np.asarray(img.convert("RGBA")).copy()
    rgba[..., 3] = np.where(np.asarray(img) == 0, 0, 255)
    box = (hx - 6 if lunge else cx - 18, top + 2, cx + 14, BASE)   # hitbox 0: the body (and the head when it bites)
    return rgba, (cx, BASE), box


FRAMES = [dict(), dict(blink=True),                                          # 0-1 idle
          dict(legs=(-2, 1, -2, 1), lift=(1, 0, 0, 1)), dict(bob=1),          # 2-5 walk
          dict(legs=(1, -2, 1, -2), lift=(0, 1, 1, 0)), dict(bob=1),
          dict(alert=True, bob=-2),                                          # 6 alert
          dict(legs=(-4, 3, -4, 3), lift=(2, 0, 0, 2), low=1),               # 7-8 run
          dict(legs=(3, -4, 3, -4), lift=(0, 2, 2, 0), low=1),
          dict(lunge=6, mouth=True, legs=(-3, -3, 2, 2))]                    # 9 bite
ANIMS = [("idle", [(0, 40), (1, 8)]), ("walk", [(2, 8), (3, 8), (4, 8), (5, 8)]), ("alert", [(6, 30)]),
         ("run", [(7, 5), (8, 5)]), ("bite", [(9, 36)])]


def make_art():
    frames = []
    for i, kw in enumerate(FRAMES):
        rgba, pivot, box = draw_frame(**kw)
        frames.append({"image": rgba, "pivot": pivot, "hitboxes": [box], "name": "f%d" % i})
    packed = artpack.pack(frames)
    col_name = "c_%s.col" % STEM
    page_names = ["f_%s%s.csr" % (STEM, "" if i == 0 else "%d" % i) for i in range(len(packed.pages))]
    opd = opdfile.OpdFile(col_name, page_names, packed.frames, [opdfile.Anim(n, k) for n, k in ANIMS])
    blob = opd.write()
    files = {"p_%s.opd" % STEM: blob, col_name: csrcol.write_col(packed.rows)}
    for n, page in zip(page_names, packed.pages):
        files[n] = csrcol.write_csr(page)
    from PIL import Image
    big = Image.fromarray(draw_frame()[0]).resize((W * 5, H * 5), Image.NEAREST)
    buf = io.BytesIO()
    big.save(buf, "PNG")
    return packed, blob, files, buf.getvalue()


BOX_HALF = 9


def collision_box(packed=None):
    packed = packed or make_art()[0]
    x, y, w, h = packed.frames[0].hitboxes[0]
    return walker.box_from_hitbox((x, y, x + w, y + h), half=BOX_HALF)


def program(script=SCRIPT):
    return aicomp.compile(dict(AI, script=script))


def spec(box=None, prog=None):
    return guestlib.EnemySpec(NAME, [RESOURCE], [(1, ANIM_IDLE, 1, 0)], body=(1, 0), attack_flags=0, gravity=True,
                              think="ai", on_died="hide", box=box or collision_box(), ai=prog or program())


def expect(box=None):
    s = spec(box)
    return {"name": NAME, "resources": s.resources, "parts": s.parts, "body": s.body, "hide_on_death": True,
            "attack_flags": 0, "gravity": True, "box": s.box}


def build_xex(sp=None):
    return ownkind.build_xex(sp or spec(), IMAGE_BASE)


# ---------------------------------------------------------------------- the test level
COLS, ROWS = 200, 68
F = ROWS - 5
PEN = (16, 24)               # the pen's two blocks (cols), 2 cells high
PLAT = (110, 140)            # the platform's cols, 4 cells up
PLAYER_X = 160
# placed: (x, facing); y from the floor under x
SNORTS = [(328, -1), (900, -1), (2000, 1)]


def level_cells():
    """The M3 room (collision codes, rows top first):
      cols 0-199 a floor (top row F) with a closing wall at cols 198-199;
      the pen: 2-cell blocks at cols 16 and 24 around Snort P (x 328), next to the player start (x 160);
      Snort A on the open floor at x 900 (its home): notice, chase, bite, rest, home;
      a platform cols 110-139, 4 cells up, with Snort B (x 2000): it rests at the edges and goes home."""
    g = [[0] * COLS for _ in range(ROWS)]
    for c in range(COLS):
        for r in range(F, ROWS):
            g[r][c] = 3
    for c in PEN:
        for r in (F - 2, F - 1):
            g[r][c] = 3
    for c in range(*PLAT):
        for r in range(F - 4, F):
            g[r][c] = 3
    for c in (198, 199):
        for r in range(F - 8, F):
            g[r][c] = 3
    return g


def level():
    from .. import aiscenarios, enemypreview
    cells = level_cells()
    room = {"cells": cells, "cols": COLS, "rows": ROWS}
    tiles, back = enemypreview.pick_tiles(os.path.join(library.ROOT, "library", enemypreview.TILE_STAGE))
    fg, bg, hit = enemypreview.layers(room, tiles, back)
    grid = aiscenarios.Grid(cells)
    pfloor = grid.surface(PLAYER_X)
    players = [[((PLAYER_X + dx) << 1) | 1, pfloor - 1] for dx in (0, -12, -24, 12, -36, 24)]
    placed = [{"x": (x << 1) | (1 if face > 0 else 0), "y": grid.surface(x) - 1, "name": "@snort", "flags": 0,
               "params": "0000000000000000"} for x, face in SNORTS]
    pl = {"players": players, "player_floats": "", "spawners": [], "gimmicks": [], "enemies": placed}
    entry = dict({"id": "snort", "base": ownkind.OWN_BASE, "name": "Snort", "desc": DESC, "bestiary": True,
                  "own": {"name": NAME, "image_base": "0x%08X" % IMAGE_BASE}, "ai": AI}, **STATS)
    p = {"name": "zz_test_scratch_m3", "title": "zz_test_scratch_m3", "id": "zz_test_scratch_m3", "package": 19,
         "chapter": 13, "stage": "stage19_00", "width": COLS, "height": ROWS, "tilesets": [enemypreview.TILE_STAGE],
         "fg": base64.b64encode(fg.tobytes()).decode(), "bg": base64.b64encode(bg.tobytes()).decode(),
         "hit": base64.b64encode(hit.tobytes()).decode(), "far": enemypreview.TILE_STAGE, "far_image": "",
         "bgm": "BGM_1_1", "bgm_boss": "BGM_1_B1", "area": 0, "flag34": 0, "boss_room": 0, "normal": pl,
         "hard": json.loads(json.dumps(pl)), "format": 3, "custom_enemies": [entry], "spawner_x": "px"}
    return p


def make_level():
    """level() saved as projects/zz_test_scratch_m3.json, for the editor and the game."""
    with open(LEVEL, "w", encoding="utf-8") as f:
        json.dump(level(), f)
    return LEVEL


# ---------------------------------------------------------------------- build
def build(modules=True, profiles=("dojutsu", "harmonyrecomp"), log=print):
    rep = {}
    stems.check(["p_" + STEM, "f_" + STEM, "c_" + STEM], skip=FOLDER)
    packed, opd_blob, files, png = make_art()
    box = collision_box(packed)
    rep["art"] = {"frames": len(packed.frames), "pages": len(packed.pages), "rows": len(packed.rows),
                  "parts": packed.parts_total, "files": {k: len(v) for k, v in files.items()}, "box": box}
    log("art: %(frames)d frames on %(pages)d page(s), %(rows)d palette row(s); box %(box)s" % rep["art"])
    pic = os.path.join(library.ROOT, "work", "snort_portrait.png")
    with open(pic, "wb") as f:
        f.write(png)
    portrait = records.portrait_dds(pic)
    os.remove(pic)
    d, xex, info = ownkind.build_enemy(NAME, IMAGE_BASE, spec(box), files, portrait, ai=AI,
                                       extra={"stems": ["p_" + STEM, "f_" + STEM, "c_" + STEM], "milestone": "M3"},
                                       modules=profiles if modules else (), log=log, build_profile=_build_profile)
    from . import m2world
    hr = harness.run(xex, expect(box), services=m2world.no_stage_services())
    rep["xex"] = {"bytes": len(xex), "functions": len(info["funcs"]), "code_bytes": len(info["text"]),
                  "harness": hr["steps"]}
    rep["store"] = d
    log("xex: %d bytes, %d functions, %d code bytes; stored in %s" % (len(xex), len(info["funcs"]), len(info["text"]), d))
    rep["level"] = make_level()
    return rep


def _build_profile(prof, log, name, image_base):
    from . import m1
    return m1._build_profile(prof, log, name=name, image_base=image_base)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-modules", action="store_true")
    ap.add_argument("--profiles", default="dojutsu,harmonyrecomp")
    a = ap.parse_args()
    t = time.time()
    rep = build(not a.no_modules, tuple(p for p in a.profiles.split(",") if p))
    rep["seconds"] = round(time.time() - t, 1)
    print(json.dumps(rep, indent=1, default=str))


if __name__ == "__main__":
    main()
