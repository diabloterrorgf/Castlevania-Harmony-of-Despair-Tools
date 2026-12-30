"""Milestone M1 (FROM_SCRATCH_ENEMY_DESIGN.md): a static dummy enemy made from complete scratch, end to end.

  python -m hodlib.scratch.m1 [--no-modules] [--profiles dojutsu,harmonyrecomp]     (from tools/)

"Gloop": an original little slime with one eye and two horns, drawn here with PIL (no game art), an idle animation of
4 frames, its own .opd with hitbox 0 (its body box) on every frame, its own page and palette with stems unique
game-wide, its record (defaults + its stats, a Potion drop), name, compendium text and portrait, and its code: a real
XEX2 with real PowerPC from our generator (guestlib), checked (xexcheck) and played on the interpreter the way the
exe drives it (harness). Then both recomps' codegens and host builds (enemymodule.build), and a test level, projects/zz_test_scratch_m1.json, placing it.
"""
import argparse
import io
import json
import os
import time

import numpy as np

from .. import library
from . import artpack, csrcol, guestlib, harness, opdfile, ownkind, records, stems, xexcheck, xexwrite

NAME = "DLL_Gloop"
STEM = "gloop"
IMAGE_BASE = 0x87F00000      # the last guest slot (free here: hodlib/enemylib.used_slots)
FOLDER = NAME                # data/enemy/DLL_Gloop/ (the path inside its s92)
RESOURCE = "data/enemy/%s/p_%s.opd" % (FOLDER, STEM)
LEVEL = os.path.join(library.ROOT, "projects", "zz_test_scratch_m1.json")
LEVEL_FROM = os.path.join(library.ROOT, "projects", "zz_test_gt15_plain.json")
STATS = {"hp": 30, "attack": 12, "defense": 0, "defense2": 0, "points": 120, "common": 0xD0001, "common_chance": 1000,
         "rare": 0, "rare_chance": 0, "soul": 0, "soul_chance": 0, "resist": [0, 0, 0, -50, 50, 0, -50, 0, 0, 0, 0]}
DESC = "A one-eyed slime that wobbles in place. Made from scratch: its own art, frames, code and records."

# palette (index: colour); 0 transparent
OUTLINE, BODY_D, BODY, BODY_L, SHINE, HORN, HORN_D, WHITE, IRIS, PUPIL, MOUTH, TOOTH = range(1, 13)
COLOURS = {OUTLINE: (24, 40, 24), BODY_D: (40, 120, 56), BODY: (72, 176, 80), BODY_L: (128, 216, 112),
           SHINE: (224, 248, 200), HORN: (232, 200, 120), HORN_D: (160, 120, 64), WHITE: (248, 248, 240),
           IRIS: (200, 64, 48), PUPIL: (32, 16, 24), MOUTH: (96, 24, 40), TOOTH: (240, 240, 232)}


def draw_frame(squash, eye_open, w=48, h=48):
    """One frame of the slime: squash > 0 is wider and lower (pixels); eye_open False blinks. -> (RGBA array,
    pivot (x, y) = bottom centre, body box (x0, y0, x1, y1))."""
    from PIL import Image, ImageDraw
    img = Image.new("P", (w, h), 0)
    d = ImageDraw.Draw(img)
    cx, base = w // 2, h - 2
    bw, bh = 18 + squash, 26 - squash
    body = (cx - bw, base - bh, cx + bw, base + 2)
    d.ellipse(body, fill=OUTLINE)
    d.ellipse((body[0] + 1, body[1] + 1, body[2] - 1, body[3] - 1), fill=BODY_D)
    d.ellipse((body[0] + 2, body[1] + 1, body[2] - 3, body[3] - 3), fill=BODY)
    d.ellipse((body[0] + 5, body[1] + 3, cx + 2, body[1] + bh // 2), fill=BODY_L)
    d.ellipse((body[0] + 8, body[1] + 5, body[0] + 12, body[1] + 9), fill=SHINE)
    d.rectangle((0, base + 1, w, h), fill=0)            # flat bottom: it sits on the floor
    d.line((body[0] + 3, base, body[2] - 3, base), fill=OUTLINE)
    top = body[1]
    for side in (-1, 1):   # horns
        hx = cx + side * (bw // 2 + 2)
        d.polygon([(hx - 3, top + 4), (hx + 3, top + 4), (hx + side * 4, top - 7)], fill=OUTLINE)
        d.polygon([(hx - 2, top + 4), (hx + 2, top + 4), (hx + side * 3, top - 5)], fill=HORN)
        d.line((hx, top + 3, hx + side * 2, top - 3), fill=HORN_D)
    ey = top + bh // 2 - 2
    if eye_open:
        d.ellipse((cx - 7, ey - 7, cx + 7, ey + 7), fill=OUTLINE)
        d.ellipse((cx - 6, ey - 6, cx + 6, ey + 6), fill=WHITE)
        d.ellipse((cx - 3, ey - 3, cx + 4, ey + 4), fill=IRIS)
        d.ellipse((cx - 1, ey - 1, cx + 2, ey + 2), fill=PUPIL)
        d.point((cx - 3, ey - 4), fill=SHINE)
    else:
        d.line((cx - 6, ey, cx + 6, ey), fill=OUTLINE, width=2)
    my = base - 6
    d.chord((cx - 6, my - 4, cx + 6, my + 4), 0, 180, fill=MOUTH, outline=OUTLINE)
    d.point((cx - 3, my), fill=TOOTH)
    d.point((cx + 3, my), fill=TOOTH)
    pal = [0, 0, 0] * 256
    for i, c in COLOURS.items():
        pal[3 * i:3 * i + 3] = c
    img.putpalette(pal)
    rgba = np.asarray(img.convert("RGBA")).copy()
    rgba[..., 3] = np.where(np.asarray(img) == 0, 0, 255)
    box = (cx - bw + 3, top + 2, cx + bw - 3, base + 1)
    return rgba, (cx, base + 1), box


FRAMES = [(0, True), (2, True), (4, True), (0, False)]          # tall, mid, squashed, blink
IDLE = [(0, 14), (1, 8), (2, 12), (1, 8), (0, 20), (3, 6)]       # (frame, 1/60 s)


def make_art():
    """-> (packed art, opd bytes, {sprite file: bytes}, portrait PNG bytes)."""
    frames = []
    for i, (sq, eye) in enumerate(FRAMES):
        rgba, pivot, box = draw_frame(sq, eye)
        frames.append({"image": rgba, "pivot": pivot, "hitboxes": [box], "name": "idle%d" % i})
    packed = artpack.pack(frames)
    col_name, page_names = "c_%s.col" % STEM, ["f_%s%s.csr" % (STEM, "" if i == 0 else "%d" % i) for i in range(len(packed.pages))]
    opd = opdfile.OpdFile(col_name, page_names, packed.frames, [opdfile.Anim("idle", IDLE)])
    blob = opd.write()
    files = {"p_%s.opd" % STEM: blob, col_name: csrcol.write_col(packed.rows)}
    for n, page in zip(page_names, packed.pages):
        files[n] = csrcol.write_csr(page)
    from PIL import Image
    big = Image.fromarray(draw_frame(0, True)[0]).resize((48 * 5, 48 * 5), Image.NEAREST)
    buf = io.BytesIO()
    big.save(buf, "PNG")
    return packed, blob, files, buf.getvalue()


def spec():
    return guestlib.EnemySpec(NAME, [RESOURCE], [(1, 0, 1, 0)], body=(1, 0), attack_flags=0, gravity=False,
                              think="idle", on_died="hide")


def expect():
    s = spec()
    return {"name": NAME, "resources": s.resources, "parts": s.parts, "body": s.body, "hide_on_death": True,
            "attack_flags": 0, "gravity": False}


def make_level():
    """projects/zz_test_scratch_m1.json: the flat test level with three Gloops by the player starts."""
    with open(LEVEL_FROM, encoding="utf-8") as f:
        p = json.load(f)
    p.update(name="zz_test_scratch_m1", title="zz_test_scratch_m1", id="zz_test_scratch_m1", package=20)
    p["custom_enemies"] = [dict({"id": "gloop", "base": ownkind.OWN_BASE, "name": "Gloop", "desc": DESC, "bestiary": True,
                                 "own": {"name": NAME, "image_base": "0x%08X" % IMAGE_BASE}}, **STATS)]
    placed = [{"x": x, "y": 735, "name": "@gloop", "flags": 0, "params": "0000000000000000"} for x in (1650, 1760, 2250)]
    for mode in ("normal", "hard"):
        p[mode] = dict(p[mode], enemies=list(placed))
    with open(LEVEL, "w", encoding="utf-8") as f:
        json.dump(p, f)
    return LEVEL


def build(modules=True, profiles=("dojutsu", "harmonyrecomp"), log=print):
    rep = {}
    stems.check(["p_" + STEM, "f_" + STEM, "c_" + STEM], skip=FOLDER)
    packed, opd_blob, files, png = make_art()
    rep["art"] = {"frames": len(packed.frames), "pages": len(packed.pages), "rows": len(packed.rows),
                  "parts": packed.parts_total, "unique_parts": packed.parts_unique, "files": {k: len(v) for k, v in files.items()}}
    log("art: %(frames)d frames, %(parts)d parts (%(unique_parts)d unique) on %(pages)d page(s), %(rows)d palette row(s)" % rep["art"])
    m, how = guestlib.build(spec())
    xex, info = xexwrite.write(m, IMAGE_BASE, NAME + ".dll")
    probs = xexcheck.check(xex, [a for _, a, _ in info["funcs"]])
    if probs:
        raise RuntimeError("xex check: %s" % probs)
    hr = harness.run(xex, expect())
    rep["xex"] = {"bytes": len(xex), "functions": len(info["funcs"]), "code_bytes": len(info["text"]),
                  "slots": {k: sum(1 for v in how.values() if v == k) for k in ("generic", "hand", "hook")},
                  "harness": hr["steps"], "harness_instructions": hr["instructions"]}
    log("xex: %d bytes, %d functions, %d code bytes; harness: %s" % (len(xex), len(info["funcs"]), len(info["text"]), "; ".join(hr["steps"])))
    import tempfile
    tmp = tempfile.mkdtemp()
    pic = os.path.join(tmp, "gloop.png")
    with open(pic, "wb") as f:
        f.write(png)
    portrait = records.portrait_dds(pic)
    d = ownkind.write_store(NAME, IMAGE_BASE, xex, files, portrait, extra={"stems": ["p_" + STEM, "f_" + STEM, "c_" + STEM]})
    rep["store"] = d
    log("stored in %s" % d)
    if modules:
        rep["modules"] = {}
        for prof in profiles:
            t = time.time()
            try:
                out = _build_profile(prof, log)
                rep["modules"][prof] = {"seconds": round(time.time() - t, 1), "code_size": out["code_size"],
                                        "runtime_imports": out["runtime_imports"]}
            except Exception as e:  # noqa: BLE001  (reported, the other profile still builds)
                rep["modules"][prof] = {"error": str(e)[-800:], "seconds": round(time.time() - t, 1)}
            log("%s: %s" % (prof, rep["modules"][prof]))
    rep["level"] = make_level()
    return rep


def _build_profile(prof, log, name=NAME, image_base=IMAGE_BASE):
    """One host build."""
    return ownkind.build_modules(name, image_base, (prof,), log=log)[prof][0]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-modules", action="store_true")
    ap.add_argument("--profiles", default="dojutsu,harmonyrecomp")
    a = ap.parse_args()
    rep = build(not a.no_modules, tuple(p for p in a.profiles.split(",") if p))
    print(json.dumps({k: v for k, v in rep.items()}, indent=1, default=str))


if __name__ == "__main__":
    main()
