"""Offline tests of looks (hodlib/looks.py, the "looks" of format 2, sharedpack's half): on the player's own game files, read
only; nothing is installed. The parts on the game's files skip without them.

  py -3 -I tools/hodlib/test_looks.py
"""
import io
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import numpy as np  # noqa: E402
from PIL import Image  # noqa: E402

from hodlib import bodyrows, charmodules, gamepaths, hodmod, hodmod2, hostparts, looks, mod2check, sharedpack  # noqa: E402
from hodlib.scratch import csrcol, opdfile  # noqa: E402

FAILS = []
MOD = "11111111-2222-4333-8444-555555555555"


def check(ok, what):
    print("%s  %s" % ("ok  " if ok else "FAIL", what))
    if not ok:
        FAILS.append(what)


def uid(n):
    return "aaaaaaaa-0000-4000-8000-%012d" % n


def mod(entries, files=(), mid="looks-test", uuid=MOD, **more):
    return hodmod2.parse(dict({"format": "hodmod", "format_version": 2, "uuid": uuid, "id": mid, "looks": entries}, **more), files)


def look(n=1, who="game:character/soma", **k):
    return dict({"uuid": uid(n), "character": who, "name": "Look %d" % n}, **k)


def png(a):
    f = io.BytesIO()
    Image.fromarray(a, "RGBA").save(f, "PNG")
    return f.getvalue()


def refused(entry, part, files=()):
    try:
        mod([entry] if isinstance(entry, dict) else entry, files)
    except hodmod2.Mod2Error as e:
        return check(part in str(e), "refused: %s" % e)
    check(False, "refused (%s)" % part)


def reader():
    m = mod([look(recolor={"hue": 40, "keep": [9]}, base=3), look(2, colors={"1": "FF0000"}), look(3, uid(77), filter={"mosaic": 2})])
    a, b, c = m.looks
    check(a.base == 3 and a.recolor["hue"] == 40 and a.recolor["keep"] == (9,) and b.colors == {1: "ff0000"} and
          c.character.source == "mod" and sharedpack.needs_package(m), "a manifest's looks are read")
    refused(look(), "needs what is different")
    refused(look(color=1, colors={}), "no such key")
    refused(look(base=8, colors={"1": "000000"}), "0 to 7")
    refused(look(colors={"0": "000000"}), '"1" to "15"')
    refused(look(colors={"1": "red"}), "rrggbb")
    refused(look(recolor={"hue": float("nan")}), "a number from")
    refused(look(recolor={}, palette="files/p.png"), "one of", ["files/p.png"])
    refused(look(filter={"mosaic": 1}), "2 to 8")
    refused(look(frames="files/f"), "named by its frame", ["files/f/stand.png"])
    refused(look(frames="files/f"), "same frame", ["files/f/1.png", "files/f/0001.png"])
    refused([look(colors={"1": "000000"}), look(colors={"2": "000000"})], "uuid already")
    refused(look(who="soma", colors={"1": "000000"}), "this mod has no character")


def game():
    g = gamepaths.detect()
    root = next((d for d, s, _f in os.walk(g["content_root"] or "") if os.path.basename(d) == "00000002"), None)
    return hodmod.Stack(g["game_data"], None, root) if g["game_data"] and root else None


def body_of(read, name):
    return looks.Body(hostparts.body_path(name).rpartition("/")[2], hostparts.body_files(
        name, lambda p: read(p if p.startswith("dlc:") else "data/" + p)))


def picture(files, opd, f, costume):
    """A frame as the game draws it in a color, from a look's files."""
    o, by = opdfile.read(files[opd]), {n.lower(): n for n in files}
    px = [csrcol.read_csr(files[by[(n if n.lower().endswith(".csr") else n + ".csr").lower()]])[0] for n, _t in o.pages]
    idx, pal = looks._drawn(o.frames[f], px)
    rows = csrcol.rows_rgb(files[by[o.col.lower()]], range(256))
    cols = np.asarray([[c[:3] for c in rows[r]] for r in range(256)], np.uint8)
    a = np.zeros(idx.shape + (4,), np.uint8)
    a[..., :3], a[..., 3] = cols[np.minimum(pal.astype(int) + costume, 255), idx], np.where(idx > 0, 255, 0)
    a[idx == 0] = 0
    return a


def cut(a):
    """A picture without its empty edges."""
    ys, xs = np.nonzero(a[..., 3])
    return a[ys.min():ys.max() + 1, xs.min():xs.max() + 1]


def rows_apart(a, b):
    """The palette rows from 8 up in which two palette files differ."""
    return {r for r in range(8, 256) if a[0x20 + r * 64:0x60 + r * 64] != b[0x20 + r * 64:0x60 + r * 64]}


def follow(read):
    """The body's other palette rows take the look's colors (bodyrows.py): a palette whose colors are the costume's own, and the
    rows a body glows through, as Nathan's while a DSS card works."""
    at = lambda r, c: 0x20 + (r * 16 + c) * 4
    b = body_of(read, "charlotte")
    m = looks.make(mod([look(colors={"5": "ff0000"}, base=2)]).looks[0], b, {})
    pal = m.files["c" + m.opd[1:-4] + ".col"]
    check(pal[at(14, 5):at(14, 5) + 3] == pal[at(2, 5):at(2, 5) + 3] == bytes((0, 0, 31)), "Charlotte's palette 12 takes the look's color 5")
    b = body_of(read, "soma")
    name = next(n for n in b.files if n.lower() == opdfile.read(b.files[b.opd]).col.lower())
    col = bytearray(b.files[name])
    for start in (0, 96):   # (a fade of 16 steps to white from row 0, and the same from a second costume row)
        for i in range(1, 17):
            for c in range(1, 16):
                for k in range(3):
                    col[at(start + 100 + i, c) + k] = (col[at(start, c) + k] * (16 - i) + 31 * i) // 16
    b = looks.Body(b.opd, dict(b.files, **{name: bytes(col)}))
    m = looks.make(mod([look(colors={str(i): "00ff00" for i in range(1, 16)}, base=7)]).looks[0], b, {})
    pal = m.files["c" + m.opd[1:-4] + ".col"]
    check(all(pal[at(r, c):at(r, c) + 3] == bytes((0, 31, 0)) for r in (7, 96) for c in range(1, 16)), "a second costume row takes the look's colors")
    check(all(pal[at(s + 108, c):at(s + 108, c) + 3] == bytes((16, 31, 16)) and pal[at(s + 116, c):at(s + 116, c) + 3] == bytes((31, 31, 31))
              for s in (0, 96) for c in range(1, 16)), "a glow starts from the look's colors and ends where the character's does")


def bodies(read):
    for name in charmodules.TEMPLATES:
        try:
            b = body_of(read, name)
        except hostparts.HostPartsError as e:
            print("skip  %s: %s" % (name, e))
            continue
        ks = mod([look(colors={"1": "ff0000"}, base=2), look(2, recolor={"hue": 120, "all": True}), look(3, filter={"mosaic": 3})]).looks
        a, again, c, m = looks.make(ks[0], b, {}), looks.make(ks[0], b, {}), looks.make(ks[1], b, {}), looks.make(ks[2], b, {})
        o = opdfile.read(b.files[b.opd])
        pal = a.files["c" + a.opd[1:-4] + ".col"]
        low = any(0 < p.pal < 8 for f in o.frames for p in f.parts)
        old = next(x for n, x in b.files.items() if n.lower() == o.col.lower())
        row = csrcol.rows_rgb(pal, range(8))
        check(a == again and a.opd != c.opd and a.kind == "color" and m.kind == "sprite" and row[2][1][:3] == (255, 0, 0) and
              rows_apart(pal, old) <= {p.pal + 2 for f in o.frames for p in f.parts if bodyrows.linked(old, p.pal)} and
              (pal[0x20:0x20 + 128] == old[0x20:0x20 + 128] if low else all(row[r] == row[2] for r in range(8))),
              "%s: same files twice, its color in, the other rows kept%s" % (name, " (only row base: parts on rows 1-7)" if low else ""))
        fr = o.anims[0].keys[0].frame
        was, now = picture(b.files, b.opd, fr, 2), picture(a.files, a.opd, fr, 2)
        check(was.shape == now.shape and (was[..., 3] == now[..., 3]).all(), "%s: the same picture in other colors" % name)
        check(all(len(n.replace(".csr", "")) <= 15 for x in (a, m) for n in x.files if n not in b.files) and all(
            m.files[n] == b.files[n] for n in m.files if n in b.files), "%s: names fit, the character's pages unchanged" % name)
        big = picture(m.files, m.opd, fr, 0)
        print("      %s: mosaic %s of %s, %d of %d pixels" % (name, big.shape[:2], was.shape[:2], (big[..., 3] > 0).sum(), (was[..., 3] > 0).sum()))
        check(all(abs(x - y) <= 6 for x, y in zip(cut(big).shape[:2], cut(was).shape[:2])) and abs(int((big[..., 3] > 0).sum()) - int((was[..., 3] > 0).sum())) <
              0.35 * (was[..., 3] > 0).sum(), "%s: the mosaic keeps its size (%d new pages)" % (name, sum(n.startswith("f" + m.opd[1:-4]) for n in m.files)))


def pictures(read):
    b = body_of(read, "soma")
    o = opdfile.read(b.files[b.opd])
    f = o.anims[0].keys[0].frame
    pic = picture(b.files, b.opd, f, 0)
    name = "files/f/%04d.png" % f
    made = looks.make(mod([look(frames="files/f")], [name]).looks[0], b, {name: png(pic)})
    check(np.array_equal(cut(picture(made.files, made.opd, f, 0)), cut(pic)), "a frame's own picture put back is the same picture")
    odd = pic.copy()
    odd[pic[..., 3] > 0, :3] = (8, 248, 8)
    made = looks.make(mod([look(frames="files/f")], [name]).looks[0], b, {name: png(odd)})
    other = next(i for i in range(len(o.frames)) if i != f and o.frames[i].parts)
    check((picture(made.files, made.opd, other, 0) == picture(b.files, b.opd, other, 0)).all() and
          {tuple(int(v) for v in c[:3]) for c in (lambda q: q[q[..., 3] > 0])(picture(made.files, made.opd, f, 5))} == {(8, 247, 8)},
          "a picture with colors of its own leaves the other frames' colors alone")
    moved = "files/f/%04d_-2_3.png" % f
    made = looks.make(mod([look(frames="files/f")], [moved]).looks[0], b, {moved: png(pic)})
    ob, nb = looks._box(o.frames[f]), looks._box(opdfile.read(made.files[made.opd]).frames[f])
    check(0 <= nb[0] - ob[0] + 2 <= 8 and 0 <= nb[1] - ob[1] - 3 <= 8, "a moved picture")
    for what, files, part in (("size", {name: png(pic[1:])}, "pixels"), ("empty", {name: png(pic * 0)}, "empty"),
                              ("no png", {name: b"x"}, "not a picture")):
        try:
            looks.make(mod([look(frames="files/f")], [name]).looks[0], b, files)
            check(False, what)
        except looks.LookError as e:
            check(part in str(e), "refused: %s" % e)
    many = pic.copy()
    many[..., :3] = np.arange(pic.shape[0] * pic.shape[1]).reshape(pic.shape[:2])[..., None] % 251
    for more, part in (({}, "a sprite has 15"), ({"palette": "files/p.png"}, 'not in "palette"')):
        p = np.zeros((1, 16, 4), np.uint8) + 255
        try:
            looks.make(mod([look(frames="files/f", **more)], [name, "files/p.png"]).looks[0], b, {name: png(many), "files/p.png": png(p)})
            check(False, part)
        except looks.LookError as e:
            check(part in str(e), "refused: %s" % e)


def package(stack):
    read = stack.original
    with tempfile.TemporaryDirectory() as tmp:
        cache = sharedpack.Cache(os.path.join(tmp, "parts"))
        a = mod([look(colors={"1": "ff0000"}), look(2, "game:character/richter", recolor={"hue": 90}), look(3, uid(77), colors={"1": "00ff00"}),
                 look(4, frames="files/f")], ["files/f/9999.png"])
        c = mod([look(1, colors={"2": "ff0000"}), look(5, colors={"2": "ff0000"})], mid="second", uuid=uid(99))
        wants = [sharedpack.Want(a, {"files/f/9999.png": b""}, "a" * 64, looks=True), sharedpack.Want(c, {}, "b" * 64, looks=True)]
        p = sharedpack.plan(wants, {}, read, 20, cache, look_read=stack.get)
        doc = __import__("json").loads(p.made[sharedpack.LOOKS_FILE])
        check(not p.failed and [x["uuid"] for x in doc["looks"]] == [uid(1), uid(2), uid(5)] and doc["looks"][0]["owner"] == MOD and
              all(x["body"] in x["files"] and set(x["files"]) <= set(p.listing) and isinstance(x["name"], dict) for x in doc["looks"]), "two mods' looks in load order %s" % p.failed)
        check(len(p.notes) >= 3 and any("isn't on" in n for n in p.notes) and any("left out" in n for n in p.notes) and
              any("which is above it" in n for n in p.notes), "what is left out is said: %s" % p.notes)
        check(p.look_files and not sharedpack.looks_stale({"look_files": p.look_files}, stack), "the installed looks are up to date")
        path = next(iter(p.look_files))
        stack.data[path] = b"changed"
        check(sharedpack.looks_stale({"look_files": p.look_files}, stack), "a changed body file makes them due")
        del stack.data[path]
        gone = lambda q: None if q == path else stack.get(q)   # noqa: E731
        q = sharedpack.plan(wants, {}, read, 20, cache, look_read=gone)
        check(not q.failed and q.look_files.get(path, 0) is None and sharedpack.looks_stale({"look_files": q.look_files}, stack) and
              any("can't be made" in n for n in q.notes), "a missing body file is said, and makes the looks due when it turns up")
        check(sharedpack.plan(wants, {}, read, 20, cache, look_read=stack.get).set == p.set, "the same package from the cache")
        off = [sharedpack.Want(w.mod, w.files, w.sha256) for w in wants]
        q = sharedpack.plan(off, {}, read, 20, cache)
        check(sharedpack.LOOKS_FILE not in q.made and sharedpack.signature(off) != sharedpack.signature(wants), "a build without %s gets none" % mod2check.LOOKS)
        b = body_of(read, "soma")
        n = charmodules.names(uid(77))
        own = {n["body"]: b.files[b.opd], **{n["body_folder"] + x: d for x, d in b.files.items() if x != b.opd}}
        low = {k.lower(): v for k, v in own.items()}
        r = sharedpack.plan(wants[:1], {}, read, 20, cache, look_read=stack.get, installed=lambda rel: low.get(rel.lower()))
        check(uid(3) in r.made[sharedpack.LOOKS_FILE].decode(), "a look of a character in another package")
        r = sharedpack.plan(wants[:1], {}, read, 20, cache, look_read=stack.get, installed=lambda rel: b"def" if rel == n["def"] else None)
        check(any("has no body" in x for x in r.notes), "a character's package without its body is said")


def effects(stack):
    """Soma's knuckles and Charlotte's book in a look's colors."""
    read = stack.original
    n = charmodules.names(uid(77))

    def installed(art):   # (a format 1 character on Soma's template, with Soma's or another's body)
        b = body_of(read, art)
        low = {k.lower(): v for k, v in {n["body"]: b.files[b.opd], **{n["body_folder"] + x: d for x, d in b.files.items() if x != b.opd},
                                         n["def"]: bytes(0x6C) + b"Hsoma".ljust(60, b"\0")}.items()}
        return lambda rel: low.get(rel.lower())
    red = {"1": "ff0000"}
    m = mod([look(1, colors=red, base=2), look(2, "game:character/charlotte", recolor={"color": 3}, colors=red, base=1), look(3, uid(77), colors=red),
             look(4, "game:character/julius", colors=red), look(5, filter={"mosaic": 2}, base=2),
             look(6, frames="files/f", palette="files/p.png"), look(7, recolor={"hue": 90})], ["files/f/0001.png", "files/p.png"])
    f = opdfile.read(body_of(read, "soma").files["p_soma.opd"]).frames[1]
    x0, y0, x1, y1 = looks._box(f)
    files = {"files/f/0001.png": png(np.zeros((y1 - y0, x1 - x0, 4), np.uint8) + 255), "files/p.png": png(np.zeros((1, 16, 4), np.uint8) + 255)}
    with tempfile.TemporaryDirectory() as tmp:
        for art in ("soma", "julius"):
            p = sharedpack.plan([sharedpack.Want(m, files, "a" * 64, looks=True)], {}, read, 20, sharedpack.Cache(os.path.join(tmp, art)),
                                installed=installed(art))
            check(not any("left out" in x for x in p.notes), "every look is made: %s" % p.notes)
            at = {x["uuid"]: x for x in __import__("json").loads(p.made[sharedpack.LOOKS_FILE])["looks"]}
            names = {k: [e["art"].rpartition("/")[2] for e in at.get(uid(k), {}).get("effects", ())] for k in range(1, 8)}
            soma = ["p_wp64.opd", "p_wp62.opd", "p_wp63.opd"]
            check(names == {1: soma, 2: ["p_wp79.opd", "p_wp76.opd", "p_wpa0.opd"], 3: soma if art == "soma" else [], 4: [], 5: [], 6: [], 7: soma},
                  "the weapons that follow the costume, a character on Soma with %s's pictures: %s" % (art, names))

        def made(rel):
            with open(p.parts[rel].path(rel), "rb") as fh:
                return fh.read()
        for k, start, per in ((1, 2, 1), (2, 3, 2)):
            for e in at[uid(k)]["effects"]:
                stock, new = read(e["art"]), made(e["body"])
                o, q = opdfile.read(stock), opdfile.read(new)
                here = looks.FOLDER
                old, col = read("data/opd/weapon/wp/" + o.col.lower()), made(here + q.col)
                want = [c[:3] for c in looks._rows(old, [start * per])[start * per]]
                want[1] = (255, 0, 0)
                same = [i for i in range(len(new)) if new[i] != stock[i]]
                check(all([c[:3] for c in r] == want for r in looks._rows(col, range(8 * per)).values()) and
                      col[0x20 + 8 * per * 64:] == old[0x20 + 8 * per * 64:] and col[:0x20] == old[:0x20] and len(new) == len(stock) and
                      max(same) - min(same) < 32 and [x for x, _t in o.pages] == [x for x, _t in q.pages] and
                      all(made(here + x) == read("data/opd/weapon/wp/" + x) for x, _t in o.pages) and
                      {e["body"], here + q.col, *(here + x for x, _t in o.pages)} <= set(at[uid(k)]["files"]),
                      "%s: the look's colors in rows 0-%d, the rest the game's, its files listed" % (e["art"], 8 * per - 1))
        b = sharedpack.look_body(m.looks[0].character, [], {}, read, None, [])
        for what in ("p_wp62.opd", "c_wp62.col"):
            hurt = [looks.Effect(e.opd, {x: d[:100] if x == what else d for x, d in e.files.items()}, e.rows) for e in b.effects]
            got = looks.make(m.looks[0], looks.Body(b.opd, b.files, tuple(hurt)), {})
            said = sharedpack.make_looks(sharedpack.Want(m, files, "a" * 64, looks=True), m.looks[0].character.uuid,
                                         looks.Body(b.opd, b.files, tuple(hurt)))[2]
            check(len(got.effects) == 2 and any("Look 1: " in x for x in said) and any("p_wp62" in x for x in got.notes), "a broken %s costs only that weapon: %s" % (what, got.notes))
        check("data/opd/weapon/wp/p_wp62.opd" in p.look_files, "the weapon's files make the looks due when they change")


if __name__ == "__main__":
    reader()
    st = game()
    if st is None:
        print("skip  the game's files are not here")
    else:
        bodies(st.original)
        follow(st.original)
        pictures(st.original)
        package(st)
        effects(st)
    print("%d FAILED" % len(FAILS) if FAILS else "ALL OK")
    sys.exit(bool(FAILS))
