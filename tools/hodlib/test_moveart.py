"""Offline tests for hodlib/moveart.py (custom moves' own art merged into a host body: CUSTOM_MOVE_ART_DESIGN.md,
T-charmods-move-art) and its recipe step (resrecipes host-body-art with "files").

  .venv/Scripts/python.exe -I tools/hodlib/test_moveart.py
Always: a made-up donor body (opd, page, palette): the art checks and refusals, the merge (new frames render as the
PNG at the palette's 5-bit depth, the donor's frames / animations / pages / used rows unchanged, only free rows
written, the hurt box copied, new stems), the same bytes twice, the one-row fallback. With the development
checkout's game (recomps/gamefiles): the same on Simon's real body, through resrecipes.run.
"""
import base64
import io
import json
import os
import sys
import tempfile

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
REPO = os.path.dirname(TOOLS)
sys.path.insert(0, TOOLS)
from hodlib import moveart as MA  # noqa: E402
from hodlib import gamefiles  # noqa: E402
from hodlib import sprites  # noqa: E402
from hodlib.scratch import csrcol, opdfile  # noqa: E402

FAILS = []
EXE = gamefiles.EXE


def check(cond, what):
    print(("ok   " if cond else "FAIL ") + what)
    if not cond:
        FAILS.append(what)


def refused(fn, part):
    try:
        fn()
    except MA.ArtError as e:
        return part in str(e) or str(e)
    return False


def strip(frames=3, fw=32, h=40, colours=6, seed=1):
    """A PNG strip: `frames` frames of fw x h, each a figure of `colours` colours on transparent ground."""
    from PIL import Image
    rng = np.random.default_rng(seed)
    pal = rng.integers(0, 256, (colours, 3))
    a = np.zeros((h, fw * frames, 4), np.uint8)
    for k in range(frames):
        for y in range(8 + k, h - 2):
            for x in range(6, fw - 6 - k):
                a[y, k * fw + x, :3] = pal[(x // 3 + y // 5 + k) % colours]
                a[y, k * fw + x, 3] = 255
    b = io.BytesIO()
    Image.fromarray(a, "RGBA").save(b, "PNG")
    return b.getvalue(), a


def donor():
    """A made-up body: one page, a palette with rows 0, 3 and 10 used, two frames (box 0 on the stand), two anims."""
    page = np.zeros((128, 128), np.uint8)
    page[0:32, 0:16] = 1 + (np.arange(16) % 7)
    col = csrcol.write_col({0: [(0, 0, 0)] + [(200, 10 * i, 5) for i in range(15)], 3: [(0, 0, 0), (1, 2, 3)],
                            10: [(0, 0, 0)] * 2 + [(250, 250, 250)]})
    f0 = opdfile.Frame("stand", 10, 20, [(2, 0, 16, 32)], [opdfile.Part(2, 0, 0, 0, 0, 16, 32, 0, 0)])
    f1 = opdfile.Frame("walk", 10, 20, [(2, 0, 16, 32), (14, 4, 8, 8)], [opdfile.Part(4, 0, 0, 0, 0, 16, 32, 10, 0)])
    o = opdfile.OpdFile("c_test.col", ["f_test00.csr"], [f0, f1], [opdfile.Anim("wait", [(0, 10)]),
                                                                    opdfile.Anim("walk", [(1, 6), (0, 6)])])
    return {"p_test.opd": o.write(), "c_test.col": col, "f_test00.csr": csrcol.write_csr(page)}


def art_entry(name="slash", png=None, **kw):
    png = png or strip()[0]
    e = {"name": name, "png": base64.b64encode(png).decode(), "fw": 32, "pivot": [16, 39], "ticks": [4, 5, 6]}
    e.update(kw)
    return e


def five(v):
    c = (int(v) * 31 + 127) // 255
    return (c << 3) | (c >> 2)


def render_all(files, opd_name):
    with tempfile.TemporaryDirectory() as d:
        for n, b in files.items():
            with open(os.path.join(d, n), "wb") as f:
                f.write(b)
        sp = sprites.Sprite(os.path.join(d, opd_name))
        return sp, [sp.render(i) for i in range(len(sp.opd.frames))]


def test_checks():
    print("-- body.art checks")
    a = MA.check([art_entry()])
    check(a[0]["fw"] == 32 and a[0]["pivot"] == [16, 39] and a[0]["ticks"] == [4, 5, 6], "a strip of 3 frames checks")
    check(MA.check([art_entry(ticks=5)])[0]["ticks"] == [5, 5, 5], "one ticks number for every frame")
    check(MA.check(None) == [], "no art: nothing")
    two, _ = strip(2)
    for what, art, part in (
            ("a bad name", [art_entry(name="a b")], "a name"),
            ("a name twice", [art_entry(), art_entry(name="SLASH")], "used twice"),
            ("not base64", [art_entry(png=None) | {"png": "%%%"}], "base64"),
            ("not a PNG", [art_entry(png=None) | {"png": base64.b64encode(b"GIF89a....").decode()}], "picture"),
            ("a width not a multiple of fw", [art_entry(fw=30)], "multiple"),
            ("ticks of the wrong count", [art_entry(png=two)], "ticks"),
            ("a pivot outside the frame", [art_entry(pivot=[40, 0])], "pivot x"),
            ("an unknown key", [art_entry(loop=True)], "\"name\""),
            ("17 animations", [art_entry(name="a%d" % i) for i in range(17)], "up to 16")):
        check(refused(lambda: MA.check(art), part) is True, "refused: %s" % what)
    from PIL import Image
    b = io.BytesIO()
    e = np.zeros((40, 64, 4), np.uint8)
    e[10:20, 5:20] = 255
    Image.fromarray(e, "RGBA").save(b, "PNG")
    check(refused(lambda: MA.check([art_entry(png=b.getvalue(), ticks=[3, 3])]), "frame 2 is empty") is True,
          "refused: an empty frame")


def test_merge():
    print("-- the merge on a made-up body")
    body = donor()
    png, rgba = strip()
    art = MA.check([art_entry(png=png)])
    files = MA.spec_files(art)
    check(set(files) == {"move_art.json", "slash.png"} and files["slash.png"] == png, "the mod's files: spec and PNG")
    out, notes = MA.merge(body, "p_test.opd", files, "ab" * 32)
    H = MA.stem_hash("ab" * 32, files)
    new = set(out) - set(body)
    check("c_mv%s.col" % H in new and "f_mv%s00.csr" % H in new and out["c_test.col"] == body["c_test.col"] and
          out["f_test00.csr"] == body["f_test00.csr"], "new stems: c_mv%s.col and its pages; the donor's files kept" % H)
    o0, o1 = opdfile.read(body["p_test.opd"]), opdfile.read(out["p_test.opd"])
    check(o1.col == "c_mv%s.col" % H, "the opd names the new palette")
    check([f.pack() for f in o1.frames[:2]] == [f.pack() for f in o0.frames] and
          [a.pack() for a in o1.anims[:2]] == [a.pack() for a in o0.anims] and o1.pages[0][0] == o0.pages[0][0],
          "the donor's frames, animations and page unchanged")
    check(len(o1.anims) == 3 and o1.anims[2].name == "slash" and [(k.frame, k.dur) for k in o1.anims[2].keys] ==
          [(2, 4), (3, 5), (4, 6)], "one animation added after the donor's: its keys and ticks")
    check(all(f.hitboxes == [(2 - 10, 0 - 20, 16, 32)] for f in o1.frames[2:]), "each new frame has the stand's hurt "
          "box (from its pivot) and no attack box")
    c0, c1 = body["c_test.col"], out["c_mv%s.col" % H]
    used = {p.pal for f in o1.frames[2:] for p in f.parts}
    changed = {r for r in range(256) if c0[0x20 + r * 64:0x20 + r * 64 + 64] != c1[0x20 + r * 64:0x20 + r * 64 + 64]}
    def row(c, r):
        return c[0x20 + r * 64:0x20 + r * 64 + 64]
    check(changed and changed <= {u + c for u in used for c in range(8)} and not changed & (set(range(8)) | {10}) and c0[:0x20] == c1[:0x20], "only free rows written (%s), rows 0-7 and 10 kept" % sorted(changed))
    check(all(row(c1, u + c) == row(c1, u) and any(row(c1, u)) for u in used for c in range(8)),
          "each palette 8 times in a row: the same colours in every costume")
    sp, imgs = render_all(out, "p_test.opd")
    ok = True
    for k in range(3):
        img, (x0, y0) = imgs[2 + k]
        want = rgba[:, k * 32:(k + 1) * 32]
        for y in range(want.shape[0]):
            for x in range(32):
                gx, gy = x - 16 - x0, y - 39 - y0
                inside = 0 <= gy < img.shape[0] and 0 <= gx < img.shape[1]
                got = img[gy, gx] if inside else np.zeros(4, np.uint8)
                if want[y, x, 3] >= 128:
                    if got[3] == 0 or tuple(got[:3]) != tuple(five(v) for v in want[y, x, :3]):
                        ok = False
                elif inside and got[3]:
                    ok = False
    check(ok, "the new frames render as the PNG at the pivot (5-bit colour), through hodlib/sprites")
    out2, _ = MA.merge(body, "p_test.opd", files, "ab" * 32)
    check(out2 == out, "the same art merged twice: the same bytes")
    out3, _ = MA.merge(body, "p_test.opd", files, "cd" * 32)
    check(MA.stem_hash("cd" * 32, files) != H and "c_mv%s.col" % H not in out3, "another body: other stems")
    check(MA.merge(body, "p_test.opd", MA.spec_files([]), "ab" * 32)[0] == body, "no animations: the body as it was")
    # "down": the pivots that many px below the position (the feet, on a frame whose position is in the body)
    low = MA.spec_files(art, 25)
    o5 = opdfile.read(MA.merge(body, "p_test.opd", low, "ab" * 32)[0]["p_test.opd"])
    check(b"down" not in files["move_art.json"] and MA.spec_files(art, 0) == files and
          json.loads(low["move_art.json"]) == dict(json.loads(files["move_art.json"]), down=25), "the spec says how far down, and nothing at 0")
    check([[(p.x, p.y - 25, p.w, p.h) for p in f.parts] for f in o5.frames[2:]] ==
          [[(p.x, p.y, p.w, p.h) for p in f.parts] for f in o1.frames[2:]] and
          [(f.ox, f.oy, f.hitboxes) for f in o5.frames[2:]] == [(f.ox, f.oy, f.hitboxes) for f in o1.frames[2:]] and
          [f.pack() for f in o5.frames[:2]] == [f.pack() for f in o0.frames], "25 down: the pictures alone, not the hurt box or the donor's frames")
    bad = dict(files, **{"move_art.json": json.dumps(dict(json.loads(files["move_art.json"]), down=-3)).encode()})
    check(refused(lambda: MA.merge(body, "p_test.opd", bad, "ab" * 32), "down") is True, "refused: down below 0")
    # names of the recipe's own (a body drawn from a ROM): the same merge under them, the palette in place
    named, _ = MA.merge(body, "p_test.opd", files, "", (MA.page_names("f_r1234"), "c_test.col"))
    o4 = opdfile.read(named["p_test.opd"])
    check(set(named) - set(body) == {"f_r1234m00.csr"} and o4.col == "c_test.col" and
          named["c_test.col"] == out["c_mv%s.col" % H] and named["f_r1234m00.csr"] == out["f_mv%s00.csr" % H] and
          [f.pack() for f in o4.frames] == [f.pack() for f in o1.frames], "names given: the same art under them")
    # a palette with no empty row: the rows past the ones the stock bodies draw with, from the end down
    full = csrcol.write_col({r: [(0, 0, 0), (9, 9, 9)] for r in range(256)})
    many, _ = strip(3, colours=15, seed=3)
    many2, _ = strip(3, colours=15, seed=4)
    small = dict(body, **{"c_test.col": full})
    art2 = MA.spec_files(MA.check([art_entry(png=many), art_entry(name="kick", png=many2)]))
    o2, _n = MA.merge(small, "p_test.opd", art2, "ab" * 32)
    rows2 = {p.pal for f in opdfile.read(o2["p_test.opd"]).frames[2:] for p in f.parts}
    check(len(rows2) > 1 and max(rows2) == 248 and min(rows2) >= MA.SPARE_FROM and not _n, "no empty row: spare rows from the "
          "end down (%s)" % sorted(rows2))
    ramp = bytearray(full)
    for r in range(100, 110):
        ramp[0x20 + r * 64:0x20 + r * 64 + 64] = b"".join(bytes(((r >> 4) * 2, (r & 15) * 2, i * 2, 0)) for i in range(16))
    check(MA.free_blocks(bytes(ramp), {0, 3, 10})[:2] == [100, 248] and 100 not in MA.free_blocks(bytes(ramp), {95})[:1],
          "the ramp that fills a stock palette's end counts as empty; a row a part draws with keeps its 8")
    spare, MA.SPARE_FROM = MA.SPARE_FROM, 249   # (only empty rows then)
    try:
        one = bytearray(full)
        one[0x20 + 64 * 64:0x20 + 72 * 64] = bytes(8 * 64)
        o3, notes3 = MA.merge(dict(body, **{"c_test.col": bytes(one)}), "p_test.opd", art2, "ab" * 32)
        rows3 = {p.pal for f in opdfile.read(o3["p_test.opd"]).frames[2:] for p in f.parts}
        check(rows3 == {64} and any("cut to 15" in n for n in notes3), "room for one palette: the art cut to 15 colours in it")
        check(refused(lambda: MA.merge(small, "p_test.opd", files, "ab" * 32), "no free rows") is True, "refused: no free rows")
    finally:
        MA.SPARE_FROM = spare
    check(refused(lambda: MA.merge(body, "p_test.opd", {"x": b""}, "ab" * 32), "move_art.json") is True,
          "refused: the spec missing")
    from hodlib import hostparts as hp
    check(all(hp.PAGE_RE.match(n) for n in new), "the new names fit the host package's page names")


def test_game():
    from charhost import charbuild as CB
    from hodlib import hostparts as hp, resrecipes as rr
    try:
        R = CB.game_reader(EXE)
    except CB.BuildError:
        print("-- no game here: Simon's half skipped")
        return
    print("-- Simon's real body, through the host-body-art recipe")
    read = lambda x: R(x if x.startswith("dlc:") else "data/" + x)  # noqa: E731  (resrecipes' read: under data/)
    opd = hp.body_path("simon").rpartition("/")[2]
    base = hp.body_files("simon", read)
    import hashlib
    sha = hashlib.sha256(base[opd]).hexdigest()
    art = MA.check([art_entry()])
    mine = MA.spec_files(art)
    p = rr.parse("host-body-art", {"from": "simon", "host": "jonathan", "sha256": sha,
                                   "files": {n: "files/me/move_art/" + n for n in mine}})
    check(rr.carried("host-body-art", p) == p["files"], "the recipe carries the spec and the PNG")
    out = rr.run("host-body-art", p, None, read, mine)
    o0, o1 = opdfile.read(base[opd]), opdfile.read(out[opd])
    check(len(o1.anims) == len(o0.anims) + 1 and [f.pack() for f in o1.frames[:len(o0.frames)]] ==
          [f.pack() for f in o0.frames], "Simon's body: one animation more, his own frames unchanged")
    check(all(rr.output("host-body-art", p, n)[1] == hp.BODY_FOLDER + n for n in out),
          "every output goes to the host package's body folder")
    _sp, imgs = render_all(out, opd)
    check(all(i[0][..., 3].any() for i in imgs[len(o0.frames):]), "the new frames draw")
    plain = rr.run("host-body-art", {"from": "simon", "host": "jonathan", "sha256": sha}, None, read, {})
    check(plain == base, "without files: the body byte for byte, as before")


def main():
    test_checks()
    test_merge()
    test_game()
    print("%d failed" % len(FAILS) if FAILS else "all passed")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
