"""A behaviour mod's own textures (hodlib/texture_art.py, spec v0.52 "assets.textures"): the sprite made from
the mod's PNGs read back with the from-scratch readers (opdfile, csrcol), its pixels, palette rows, frames and names,
the refusals, and the Mod Loader's check adding the files (hodmod._texture_files).
Run: py -3 tools/hodlib/test_texture_art.py"""
import io
import os
import sys

import numpy as np
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from hodlib import behaviourmod as bt, hodmod, texture_art as ta  # noqa: E402
from hodlib.scratch import csrcol, opdfile, stems  # noqa: E402

FAILS = []


def check(cond, what):
    print(("ok   " if cond else "FAIL ") + what)
    if not cond:
        FAILS.append(what)


def png(a, mode="RGBA"):
    b = io.BytesIO()
    Image.fromarray(np.asarray(a, np.uint8), mode).save(b, "PNG")
    return b.getvalue()


def refused(fn, *a):
    try:
        fn(*a)
    except ta.TextureError as e:
        return str(e)
    return ""


def main():
    stripe = np.zeros((32, 64, 4), np.uint8)
    stripe[:, :32] = (255, 0, 0, 255)
    stripe[:, 32:] = (255, 255, 255, 255)
    dot = np.zeros((16, 16, 4), np.uint8)
    dot[...] = (0, 200, 0, 255)
    dot[0, 0] = dot[0, 15] = dot[15, 0] = dot[15, 15] = (9, 9, 9, 100)   # (alpha below 128: transparent)
    noisy = np.random.RandomState(7).randint(0, 256, (8, 8, 4)).astype(np.uint8)
    noisy[..., 3] = 255
    files = {"files/behaviour/stripe.png": png(stripe), "files/behaviour/dot.png": png(dot),
             "files/behaviour/noisy.png": png(noisy)}
    tx = [{"id": "stripe", "png": "files/behaviour/stripe.png"}, {"id": "dot", "png": "files/behaviour/dot.png"},
          {"id": "noisy", "png": "files/behaviour/noisy.png"}]
    out, info, notes = ta.files("my-mod", tx, files.get)
    s = ta.stem("my-mod")
    check(len(s) == 8 and s.startswith("tx") and s == ta.stem("my-mod") and s != ta.stem("my-mod2"),
          "stem: tx + 6 hex digits of the mod id, the same each time")
    want = {"data/opd/skill/p_%s.opd" % s, "data/opd/skill/c_%s.col" % s, "data/opd/skill/f_%s.csr" % s,
            "data/opd/skill/f_%s1.csr" % s, "data/opd/skill/f_%s2.csr" % s}
    check(set(out) == want, "files: one opd, one col, a page per texture in data/opd/skill/: %s" % sorted(out))
    check(all(stems.STEM_RE.match(os.path.splitext(os.path.basename(p))[0]) for p in out),
          "files: stems the game takes (p_/f_/c_, 1-12 characters)")
    names16 = ta.names("my-mod", 16)
    check(all(len(n) <= 15 for n in names16[1]) and names16[1][15].endswith("f.csr"),
          "names: 16 page names fit the opd's 15-byte field (one hex digit)")
    path = "data/opd/skill/p_%s.opd" % s
    check(info == {"stripe": {"path": path, "frame": 0, "w": 64, "h": 32},
                   "dot": {"path": path, "frame": 1, "w": 16, "h": 16},
                   "noisy": {"path": path, "frame": 2, "w": 8, "h": 8}}, "info: path, frame, size per texture")
    check(notes == ["texture noisy: 64 colours reduced to 15"], "notes: the reduced texture: %r" % notes)
    o = opdfile.read(out[path])
    check(o.col == "c_%s.col" % s and [p for p, _t in o.pages] == ["f_%s.csr" % s, "f_%s1.csr" % s, "f_%s2.csr" % s],
          "opd: its palette and pages by name")
    keys = [[p.key() for p in f.parts] for f in o.frames]
    check(keys == [[(0, 0, 0, 0, 0, 64, 32, 0, 0)], [(0, 0, 1, 0, 0, 16, 16, 1, 0)], [(0, 0, 2, 0, 0, 8, 8, 2, 0)]] and
          all((f.ox, f.oy, f.hitboxes) == (0, 0, []) for f in o.frames) and o.anims == [],
          "opd: frame k one part, the whole picture at page k (0, 0), row k, pivot top-left, no boxes or animations")
    px0, _h = csrcol.read_csr(out["data/opd/skill/f_%s.csr" % s])
    rows = csrcol.rows_rgb(out["data/opd/skill/c_%s.col" % s])
    red, white = px0[0, 0], px0[0, 63]
    check(px0[:32, :32].min() == px0[:32, :32].max() == red and px0[:32, 32:64].min() == px0[:32, 32:64].max() == white
          and red and white and red != white and not px0[32:, :].any() and not px0[:, 64:].any(),
          "page 0: the stripe's two halves, nothing outside the picture")
    r0 = rows[0] if isinstance(rows, (list, tuple)) else rows.get(0)
    check(tuple(r0[red])[:3] == (255, 0, 0) and tuple(r0[white])[:3] == (255, 255, 255),
          "palette row 0: the stripe's colours (5-bit channels read back): %r %r" % (r0[red], r0[white]))
    px1, _h = csrcol.read_csr(out["data/opd/skill/f_%s1.csr" % s])
    check(px1[0, 0] == 0 and px1[15, 15] == 0 and px1[0, 1] != 0 and px1[8, 8] == px1[0, 1],
          "page 1: the dot's corners transparent (index 0), the rest one colour")
    px2, _h = csrcol.read_csr(out["data/opd/skill/f_%s2.csr" % s])
    check(1 <= px2[:8, :8].min() and px2[:8, :8].max() <= 15, "page 2: a reduced texture uses indices 1-15")
    again = ta.files("my-mod", tx, files.get)[0]
    check(again == out, "files: the same bytes each time (every machine makes the same sprite)")
    # refusals
    odd = png(np.zeros((3, 4, 4), np.uint8))
    big = png(np.zeros((2, 130, 4), np.uint8))
    for what, t, f, word in [
            ("odd size", [{"id": "a", "png": "x"}], {"x": odd}, "even sizes"),
            ("too wide", [{"id": "a", "png": "x"}], {"x": big}, "2-128"),
            ("not a PNG", [{"id": "a", "png": "x"}], {"x": b"GIF89a...."}, "not a PNG"),
            ("a broken PNG", [{"id": "a", "png": "x"}], {"x": ta.PNG_MAGIC + b"junk"}, "can't be read"),
            ("missing", [{"id": "a", "png": "x"}], {}, "not in the mod"),
            ("none", [], {}, "no textures")]:
        e = refused(ta.files, "m", t, f.get)
        check(word in e, "refused: %s (%s)" % (what, e))
    many, minfo, _n = ta.files("m", [{"id": "t%d" % i, "png": "x"} for i in range(40)], {"x": png(dot)}.get)
    one = ta.files("m", [{"id": "t%d" % i, "png": "x"} for i in range(16)], {"x": png(dot)}.get)
    check(len({v["path"] for v in minfo.values()}) == 3 and [minfo["t%d" % i]["frame"] for i in (0, 15, 16, 39)] == [0, 15, 0, 7] and
          len(many) == 40 + 2 * 3 and all(many[k] == v for k, v in one[0].items()) and all(minfo[k] == v for k, v in one[1].items()),
          "40 textures: three sprites, the first as with 16 alone")
    check(ta.files("m", [{"id": "g", "png": "x"}], {"x": png(np.zeros((2, 2), np.uint8), "L")}.get)[1]["g"]["w"] == 2,
          "a grey PNG is taken (converted to RGBA)")
    clear = ta.files("m", [{"id": "c", "png": "x"}], {"x": png(np.zeros((4, 4, 4), np.uint8))}.get)[0]
    check(not csrcol.read_csr(clear["data/opd/skill/f_%s.csr" % ta.stem("m")])[0].any(),
          "a fully transparent picture is an empty page")
    # the Mod Loader's check: the files join the plan as new files, the data file gets the frames
    patch = type("P", (), {})()
    patch.id = "my-mod"
    patch.files = files
    patch.m = {"behaviour": {"assets": {"sprites": [], "sounds": [], "textures": tx}}}
    stack = hodmod.Stack(None)
    try:
        hodmod._texture_files(patch, {"files": {}, "names": {}}, stack, [])
        check(False, "check: no game data folder is refused")
    except hodmod.PatchError as e:
        check("data folder" in str(e), "check: no game data folder is refused (%s)" % e)
    stack.game_data = "unused"
    stack._orig = {t: None for t in out}
    plan = {"files": {}, "names": {}}
    notes = []
    got = hodmod._texture_files(patch, plan, stack, notes)
    check(got == info and plan["files"] == out and plan["names"][path] == path and notes,
          "check: the files are the plan's new files, the info the data file's textures, the notes the check's")
    stack._orig[path] = b"x"
    try:
        hodmod._texture_files(patch, {"files": {}, "names": {}}, stack, [])
        check(False, "check: a file the game already has is refused")
    except hodmod.PatchError as e:
        check("taken" in str(e), "check: a file the game already has is refused (%s)" % e)
    stack._orig[path] = None
    stack.by[path] = ["other"]
    try:
        hodmod._texture_files(patch, {"files": {}, "names": {}}, stack, [])
        check(False, "check: a file a mod above adds is refused")
    except hodmod.PatchError as e:
        check("only one mod may add" in str(e), "check: a file a mod above adds is refused (%s)" % e)
    patch.m = {"behaviour": {"assets": {"sprites": [], "sounds": [], "textures": []}}}
    check(hodmod._texture_files(patch, {"files": {}, "names": {}}, stack, []) is None, "check: no textures, no files")
    # check_files converts each picture once at import (a bad one is refused there)
    blk = {"scripts": [], "assets": {"textures": [{"id": "a", "png": "x"}]}}
    try:
        bt.check_files(blk, {"x": odd})
        check(False, "check_files: a bad picture is refused")
    except bt.BehaviourError as e:
        check("behaviour.assets.texture a" in str(e), "check_files: a bad picture is refused (%s)" % e)
    print("%d failed" % len(FAILS))
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
