"""Offline tests of the equipment page's slot pictures (hodlib/sloticons.py, kinds.drop_numbered_icons), on the player's own menu
sprite (read only). Nothing is started or installed.

  py -3 -I tools/hodlib/test_sloticons.py [GAME_DATA]   (GAME_DATA: the folder with data/; default: an install of this checkout)
"""
import glob
import io
import os
import random
import sys

TOOLS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, TOOLS)
from hodlib import kinds, sloticons as si, sotn_sprites as ss  # noqa: E402
from PIL import Image  # noqa: E402

FAILS = []


def check(ok, what):
    print("%s  %s" % ("ok  " if ok else "FAIL", what))
    if not ok:
        FAILS.append(what)


def png(w, h, px):
    b = io.BytesIO()
    img = Image.new("RGBA", (w, h))
    img.putdata(px)
    img.save(b, "PNG")
    return b.getvalue()


def rgba(b):
    raw = Image.open(io.BytesIO(b)).convert("RGBA").tobytes()
    return [tuple(raw[k:k + 4]) for k in range(0, len(raw), 4)]


def refused(fn, part, what):
    try:
        fn()
        check(False, what)
    except si.SlotIconError as e:
        check(part in str(e), "%s: %s" % (what, e))


def draw(read, files, frame):
    """A frame as the game draws it: [(r, g, b) or None] of 64x48, in the palette's depth."""
    get = lambda rel: files.get(rel) or read(rel)   # noqa: E731
    doc = ss.OpdDoc(get(si.OPD_REL))
    (x, y, page, u, v, w, h, fl), = doc.frame_parts(frame)
    pw, _ph, px = ss.csr_pixels(get(si.MENU + doc.texture_names()[page]))
    col = ss.col_entries(get(si.MENU + doc.palette))[1]
    return [None if not (p := px[(v + j) * pw + u + i]) else tuple(col[16 * (fl >> 8) + p][2::-1]) for j in range(h) for i in range(w)]


def pictures():
    small = si.picture(png(16, 16, [(255, 0, 0, 255)] * 256))
    px = rgba(small)
    check(len(px) == 64 * 48 and px[16 * 64 + 24] == (255, 0, 0, 255) and px[0][3] == 0 and sum(p[3] > 0 for p in px) == 256,
          "a 16x16 picture stands in the middle")
    rnd = random.Random(1)
    many = si.picture(png(64, 48, [(rnd.randrange(256), rnd.randrange(256), rnd.randrange(256), 255) for _ in range(64 * 48)]))
    check(len(set(rgba(many))) <= 15 and si.picture(many) == many, "more colours than 15 are brought down to 15, once")
    refused(lambda: si.picture(png(65, 48, [(1, 1, 1, 255)] * 65 * 48)), "65x48", "a bigger picture")
    refused(lambda: si.picture(png(8, 8, [(1, 1, 1, 100)] * 64)), "empty", "an empty picture")
    refused(lambda: si.picture(b"x"), "can read", "no picture")


def composed(read):
    stock = ss.OpdDoc(read(si.OPD_REL))
    n0 = len(stock.frames)

    def flat(k):
        return si.picture(png(64, 48, [((k * 37) % 256, (k * 91) % 256, 255 - k % 256, 255) if (i + k) % 5 else (0, 0, 0, 0)
                                       for i in range(64 * 48)]))
    two = [flat(1), flat(2), flat(1)]
    files, frames = si.compose(read, two)
    check(frames == [(n0, n0 + 1), (n0 + 2, n0 + 3), (n0, n0 + 1)], "two frames for each picture, one pair for the same picture: %s" % frames)
    doc = ss.OpdDoc(files[si.OPD_REL])
    check(doc.frames[:n0] == stock.frames and doc.textures[:len(stock.textures)] == stock.textures, "the game's own frames and pages stay")
    old, new = (ss.col_entries(b)[1] for b in (read(si.MENU + stock.palette), files[si.MENU + stock.palette]))
    used = {p[7] >> 8 for i in range(n0) for p in stock.frame_parts(i)}
    check(all(old[16 * r:16 * r + 16] == new[16 * r:16 * r + 16] for r in used | set(range(16))), "the rows the game uses stay")
    want = [None if not p[3] else tuple((c * 63 + 127) // 255 for c in p[:3]) for p in rgba(two[1])]
    check(draw(read, files, n0 + 2) == want, "a picture is drawn with its own colours")
    dim = draw(read, files, n0 + 3)
    check([p is None for p in dim] == [p is None for p in want] and dim != want, "the dimmed frame: the same shape, other colours")
    files, frames = si.compose(read, [flat(k) for k in range(300)])
    check(len(set(frames)) == 300 and all(draw(read, files, f) for f in (frames[0][0], frames[299][0])), "300 pictures at once")
    refused(lambda: si.compose(lambda rel: None, two), "can't be read", "no game files")
    icon = [(r * 255 // 63, g * 255 // 63, b * 255 // 63, 255) for b, g, r, _p in (old[16 * 6 + 3], old[16 * 6 + 9])]
    files, frames = si.compose(read, [si.picture(png(64, 48, (icon * 1536)))])
    check({p[7] >> 8 for p in ss.OpdDoc(files[si.OPD_REL]).frame_parts(frames[0][0])} == {6} and
          ss.col_entries(files[si.MENU + stock.palette])[1] == old, "a picture in the game's own icon colours takes no row")


def lists():
    a, b, c = ("%08d-0000-4000-8000-000000000000" % n for n in (1, 2, 3))
    info = {"mods": [[b, "b", 1], [a, "a", 1]], "files": {si.path(a, c, "enchanted"): [1, "x"], si.path(b, c, "enchanted"): [1, "x"],
                                                        si.path(b, a, "enchanted"): [1, "x"], "openhod_items.json": [1, "x"]}}
    got = si.installed("D", info)
    check([e[:3] for e in got] == [(b, a, "enchanted"), (b, c, "enchanted"), (a, c, "enchanted")], "the package's pictures, in load order")
    check([e[:2] for e in si.shown(got)] == [(b, a), (a, c)], "one character's slot from two mods: the lower one's")
    from hodlib import gamenames
    alu = gamenames.names()["character"]["alucard"]
    row = {"slot": "enchanted", "frame": 1, "dim_frame": 2}
    mods = [("f", a, "Familiars", {"menu_icons": [dict(row, characters=[2, 12])]}), ("n", b, "New", {"menu_icons": [dict(row, characters=[alu.uuid])]})]
    gone = kinds.drop_numbered_icons(mods)
    check(gone == [("Familiars", 2, "enchanted")] and mods[0][3]["menu_icons"][0]["characters"] == [12] and
          "icon enchanted %s 1 2 n" % alu.uuid in kinds.files_text(kinds.merge(mods), {})["menu_icons.txt"], "a numbered row gives way to the uuid's")


def main():
    lists()
    pictures()
    root = os.path.dirname(TOOLS)
    top = sys.argv[1:2] or glob.glob(os.path.join(root, "recomps", "hodfork", "game_*", "assets")) + \
        glob.glob(os.path.join(os.path.dirname(root), "game_*", "assets"))   # (a worktree beside the installs)
    top = [t for t in top if os.path.isfile(os.path.join(t, "data", *si.OPD_REL.split("/")))]
    if not top:
        print("skip: no game files here")
    else:
        def read(rel):
            with open(os.path.join(top[0], "data", *rel.split("/")), "rb") as f:
                return f.read()
        composed(read)
    print("%d FAILED" % len(FAILS) if FAILS else "all passed")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
