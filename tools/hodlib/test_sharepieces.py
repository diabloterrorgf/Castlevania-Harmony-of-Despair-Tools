"""Rooms copied from the game's stages in a level for other people (gamepieces.strip, sharepack.py): the share pack and the editor's
copy in a .hodchapter name them, an import gives the same level, cell for cell. On made-up stages; with the editor's library here
also on the game's own rooms.
  .venv/Scripts/python.exe -I tools/hodlib/test_sharepieces.py"""
import base64
import copy
import hashlib
import io
import json
import os
import re
import sys
import tempfile
import time
import zipfile

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path[:0] = [os.path.dirname(HERE)]
from hodlib import gamepieces, sharepack, version  # noqa: E402


def own_tileset():
    """The made-up levels' own tileset "mine", in a folder of its own: a level isn't shared without its tilesets (tilesets.rom_troubles)."""
    import atexit
    import shutil
    from PIL import Image
    from hodlib import tilesets
    tilesets.ROOT = tempfile.mkdtemp(prefix="own_tileset_")
    atexit.register(shutil.rmtree, tilesets.ROOT, True)
    im = Image.new("RGBA", (64, 64))
    im.putdata([(x * 3, y * 3, (x // 16 + y // 16 * 4) * 9, 255) for y in range(64) for x in range(64)])
    b = io.BytesIO()
    im.save(b, "PNG")
    tilesets.import_image("mine", b.getvalue(), None, "empty", "both")


own_tileset()


FAILS = []
REAL = gamepieces.LIB


def check(ok, what, detail=""):
    print(("ok   " if ok else "FAIL ") + what + ("" if ok else "  %r" % (detail,)))
    if not ok:
        FAILS.append(what)


def b64(a, t):
    return base64.b64encode(a.astype(t).tobytes()).decode()


def cells(level, n, t="<u4"):
    return np.frombuffer(base64.b64decode(level[n]), t).reshape(level["height"], level["width"])


def library(d, names=("stage00_05", "stage00_11"), w=60, h=40):
    rng = np.random.default_rng(11)
    for k, name in enumerate(names):
        os.makedirs(os.path.join(d, name))
        fg, bg = rng.integers(0, 900, (h, w)), rng.integers(1, 900, (h, w))
        fg[rng.random((h, w)) < 0.4] = 0
        hit = np.where(fg > 450, 3, 0) | (k + 1) << 8
        with open(os.path.join(d, name, "cells.bin"), "wb") as f:
            f.write(fg.astype("<u4").tobytes() + bg.astype("<u4").tobytes() + hit.astype("<u2").tobytes())
        with open(os.path.join(d, name, "stage.json"), "w", encoding="utf-8") as f:
            json.dump({"width": w, "height": h, "normal": {"enemies": [], "gimmicks": []}}, f)


def level(lib, rooms, w=150, h=90, wide=False, seed=3):
    """A level as the editor makes it: its own cells, and copied rooms [(stage, x, y, w, h, to x, to y, layers' way)], each with a room number of its own."""
    st, rng = gamepieces.Stages(lib), np.random.default_rng(seed)
    sets = ["custom:mine"] + list(dict.fromkeys(r[0] for r in rooms))
    fg, bg, hit = np.zeros((h, w), np.uint32), np.zeros((h, w), np.uint32), np.zeros((h, w), np.uint32)
    fg[-6:] = 1 << 24 | rng.integers(1, 40, (6, w)).astype(np.uint32)
    hit[-6:] = 3
    for n, (key, x, y, rw, rh, tx, ty, way) in enumerate(rooms):
        part, at, slot = (slice(y, y + rh), slice(x, x + rw)), (slice(ty, ty + rh), slice(tx, tx + rw)), sets.index(key)
        f, b = st.cells(key, "fg", slot, part), st.cells(key, "bg", slot, part)
        if way == "into fg":
            fg[at] = np.where(f > 0, f, b)
        else:
            fg[at], bg[at] = f, b
        hit[at] = st.cells(key, "hit", 0, part).astype(np.uint32) & 0xFF | (300 + n if wide else 1 + n) << 8
    fg[3, 5:9] = 1 << 24 | 7                    # a change of the maker's in the first room
    place = {"players": [[33, 40]] * 6, "player_floats": "", "spawners": [], "enemies": [], "gimmicks": []}
    p = {"name": "Rooms", "title": "Rooms", "width": w, "height": h, "tilesets": sets, "fg": b64(fg, "<u4"), "bg": b64(bg, "<u4"),
         "far": "stage00_05", "bgm": "BGM_1_1", "bgm_boss": "", "normal": place, "hard": copy.deepcopy(place), "uuid": "0b5c1c0e-55d5-4f0e-9d0e-0f6d5f1b9a11"}
    return dict(p, **({"hit32": b64(hit, "<u4")} if wide else {"hit": b64(hit, "<u2")}))


OTHERS = ("id", "name", "tilesets", "format", "made_with", "far_image")   # (what an import gives anew)


class Here:
    """Another PC: its own folders and library."""

    def __init__(self, d, lib):
        self.new = {"PROJECTS": os.path.join(d, "projects"), "ASSETS": os.path.join(d, "projects", "assets"), "MUSIC": os.path.join(d, "projects", "music"), "EXPORTS": os.path.join(d, "exports")}
        self.lib = lib

    def __enter__(self):
        self.old = {k: getattr(sharepack, k) for k in self.new}, gamepieces.LIB
        for k, v in self.new.items():
            setattr(sharepack, k, v)
            os.makedirs(v, exist_ok=True)
        gamepieces.LIB = self.lib
        return self.new["PROJECTS"]

    def __exit__(self, *a):
        for k, v in self.old[0].items():
            setattr(sharepack, k, v)
        gamepieces.LIB = self.old[1]


def through(d, lib, p, there=None):
    """The level saved, exported and imported on another PC with the library `there`: (what was sent, manifest, import's answer, level there)."""
    with Here(tempfile.mkdtemp(dir=d), lib) as projects:
        with open(os.path.join(projects, "Rooms.json"), "w", encoding="utf-8") as f:
            json.dump(p, f)
        out = sharepack.export("Rooms", private=True)
        with open(out, "rb") as f:
            data = f.read()
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        sent, man = json.loads(z.read("project.json")), json.loads(z.read("manifest.json"))
    with Here(tempfile.mkdtemp(dir=d), lib if there is None else there) as projects:
        r = sharepack.import_any(data)
        with open(os.path.join(projects, r["project"] + ".json"), encoding="utf-8") as f:
            return sent, man, r, json.load(f), data


def same(a, b):
    return all(a.get(k) == b.get(k) for k in set(a) | set(b) if k not in OTHERS) and len(a["tilesets"]) == len(b["tilesets"]) and not gamepieces.has_pieces(b) 


ROOMS = [("stage00_05", 2, 1, 30, 20, 0, 0, ""), ("stage00_11", 20, 10, 25, 14, 60, 30, ""), ("stage00_05", 2, 1, 30, 20, 100, 50, "into fg")]


def made_up():
    with tempfile.TemporaryDirectory(prefix="sharepieces_") as d:
        lib = os.path.join(d, "lib")
        library(lib)
        for wide in (False, True):
            p = level(lib, ROOMS, wide=wide)
            sent, man, r, back, data = through(d, lib, p)
            say = " (room numbers above 255)" if wide else ""
            check(same(p, back) and not r["notes"] and not [s for s in r["skipped"] if "parts" in s], "copied rooms: the imported level is the same, cell for cell" + say, (r["notes"], r["skipped"]))
            check(man["version"] == 19 <= version.SHARE_PACK_VERSION, "... its pack is version 19: older tools say it is from newer ones" + say, man["version"])
            f, b, hit = cells(sent, "fg"), cells(sent, "bg"), cells(sent, "hit32" if wide else "hit", "<u4" if wide else "<u2")
            check(not (b > 0).any() and ((f >> 24) > 1).sum() <= 5, "... no copied tile is in the file (but single ones at the maker's changes)" + say, (int((b > 0).sum()), int((f >> 24 > 1).sum())))
            check(not (hit[:20, :30] & 0xFF).any() and (wide or 0 in hit[:20, :30] or (hit[:20, :30] >> 8 == cells(p, "hit", "<u2")[0, 0] >> 8).all()) and (hit[-6:] & 0xFF == 3).all(),
                  "... nor a copied room's collision; the maker's own is" + say)
        ways = {n for q in sent["game_pieces"] for n in q["layers"]}
        check(ways == {"fg", "bg", "both>fg", "collision"}, "... tiles painted into the other layer are found too", ways)
        # rooms anywhere: over each other, at the edges, changed, tiny
        rng, bad, t = np.random.default_rng(7), [], time.monotonic()
        for k in range(150):
            w, h = int(rng.integers(12, 90)), int(rng.integers(10, 60))
            rooms = []
            for _ in range(int(rng.integers(0, 6))):
                rw, rh = int(rng.integers(1, min(w, 40) + 1)), int(rng.integers(1, min(h, 30) + 1))
                rooms.append((("stage00_05", "stage00_11")[int(rng.integers(2))], int(rng.integers(0, 61 - rw)), int(rng.integers(0, 41 - rh)), rw, rh,
                              int(rng.integers(0, w - rw + 1)), int(rng.integers(0, h - rh + 1)), ("", "into fg")[int(rng.integers(2))]))
            q = level(lib, rooms, w=w, h=h, wide=bool(k % 2), seed=k)
            f = cells(q, "fg").copy()
            f[rng.random((h, w)) < (k % 5) / 40] = 1 << 24 | 9
            q["fg"] = b64(f, "<u4")
            keep = copy.deepcopy(q)
            sent = gamepieces.strip(q, lib)
            if q != keep or gamepieces.fill(sent, lib) != q or bool(rooms and max(r[3] * r[4] for r in rooms) > 300) > gamepieces.has_pieces(sent):
                bad.append((k, rooms))
        check(not bad, "150 levels with rooms anywhere: each the same again (%.1f s)" % (time.monotonic() - t), bad[:2])
        # an older editor's answer, as sharepack's own check gives it
        keep, version.SHARE_PACK_VERSION = version.SHARE_PACK_VERSION, 18
        try:
            with Here(tempfile.mkdtemp(dir=d), lib):
                sharepack.import_any(data)
            check(False, "older tools refuse it")
        except ValueError as e:
            check("newer version of the tools" in str(e), "older tools refuse it: " + str(e), str(e))
        finally:
            version.SHARE_PACK_VERSION = keep
        # the receiver lacks the DLC
        part = os.path.join(d, "part")
        library(part)
        import shutil
        shutil.rmtree(os.path.join(part, "stage00_11"))
        p = level(lib, ROOMS)
        _, _, r, back, _ = through(d, lib, p, part)
        said = [s for s in r["skipped"] if "Legend of Fuma" in s]
        a, c = cells(p, "fg").copy(), cells(back, "fg")
        a[30:44, 60:85] = 0
        check(len(said) == 1 and (a == c).all() and not (cells(back, "bg")[30:44, 60:85]).any() and (cells(back, "bg")[:20, :30] == cells(p, "bg")[:20, :30]).all(),
              "without the DLC: one sentence, its room is empty, everything else is there", r["skipped"])
        # ... which is kept in the level, goes along when it is shared from there, and is filled in when the DLC is there
        note = back.get("missing_pieces")
        check(note and gamepieces.lacking(back) == ["stage00_11"] and gamepieces.lacks(back) == "the DLC Legend of Fuma", "the level notes what it lacks", note)
        mine = cells(back, "fg").copy()
        mine[31, 61:64] = 1 << 24 | 8             # (something of the player's own in the empty place)
        kept = dict(back, fg=b64(mine, "<u4"))
        check(gamepieces.refill(kept, part) == kept, "... opened again without it, it stays noted")
        check(gamepieces.built_over(kept) == ["stage00_11"] and gamepieces.refill(kept, lib) == kept, "... nothing is mixed into what was built there since without a word")
        filled = []
        check(gamepieces.refill(back, lib, filled=filled)["fg"] == p["fg"] and filled == ["stage00_11"], "... with the DLC, and nothing built there, it is whole by itself")
        again = gamepieces.refill(kept, lib, force=True)
        want = cells(p, "fg").copy()
        want[31, 61:64] = 1 << 24 | 8
        check("missing_pieces" not in again and (cells(again, "fg") == want).all() and again["bg"] == p["bg"] and again["hit"] == p["hit"], "... on the player's word the rest is filled in around what stands there")
        sent, man, r2, third, _ = through(d, part, back, lib)
        check(man["version"] == 19 and third["fg"] == p["fg"] and third["bg"] == p["bg"] and third["hit"] == p["hit"], "shared on by somebody without the DLC: whole again where the DLC is", r2["skipped"])
        # ... also when the maker's own copied rooms would take every place in the file
        gone, keep = len(note["pieces"]), gamepieces.MAX_PIECES
        own = len(gamepieces.strip({k: v for k, v in back.items() if k != "missing_pieces"}, part)["game_pieces"])
        try:
            for n in range(gone, gone + own + 1):
                gamepieces.MAX_PIECES = n
                sent, man, r2, third, _ = through(d, part, back, lib)
                if not same(p, third) or sum(q["stage"] == "stage00_11" for q in sent["game_pieces"]) != gone or len(sent["game_pieces"]) > n:
                    break
            else:
                n = 0
            check(own > gone and not n, "... with no room for all parts, what is missing goes first; the rest is carried", (n, gone, own))
            said, gamepieces.MAX_PIECES = [], 1 + gone
            few = gamepieces.with_missing(dict(back, game_pieces=[{}, {}]), back, said)
            check(len(few["game_pieces"]) == 1 + gone and len(said) == 1 and "Legend of Fuma" in said[0], "... and what has no room after all is said", said)
        finally:
            gamepieces.MAX_PIECES = keep
        sent, man, r2, third, _ = through(d, part, kept, lib)
        check(third["fg"] == kept["fg"] and third["bg"] == kept["bg"] and third["hit"] == kept["hit"] and "missing_pieces" not in third, "... but with something built there, it arrives as its maker sees it")
        check(sharepack._level_format(back) == 23 <= version.LEVEL_FORMAT and sharepack._level_format(p) < 23, "a level that lacks parts is format 23: an older editor says so")
        # a level file that names its parts and changes some cells of them, empty ones too (as Example Castle): the changes stay
        whole = level(lib, [("stage00_11", 5, 5, 30, 20, 10, 10, "")])
        f = cells(whole, "fg").copy()
        f[12:15, 14:20] = 0
        whole["fg"] = b64(f, "<u4")
        named = gamepieces.link(whole, lib, [{"stage": "stage00_11", "rect": [5, 5, 30, 20], "at": [10, 10], "layers": ["fg", "bg"]}])
        gone = gamepieces.fill(named, part, missing=[])
        check(not cells(gone, "bg").any() and gamepieces.built_over(gone) == [] and gamepieces.refill(gone, lib)["fg"] == whole["fg"], "cells the maker has emptied in a part stay empty when it comes back")
        roomy = cells(back, "hit", "<u2").copy()
        roomy[30:44, 60:85] |= 77 << 8            # (rooms painted over the gap meanwhile)
        for layer in ("collision", "hit"):
            q = dict(back, hit=b64(roomy, "<u2"), missing_pieces=dict(note, pieces=[dict(v, layers=[layer if n == "collision" else n for n in v["layers"]]) for v in note["pieces"]]))
            got = cells(gamepieces.refill(q, lib), "hit", "<u2")[30:44, 60:85]
            check((got & 0xFF == cells(p, "hit", "<u2")[30:44, 60:85] & 0xFF).all() and (got >> 8 == 77 | cells(back, "hit", "<u2")[30:44, 60:85] >> 8).all(), "... with rooms painted there meanwhile its walls come back (%s)" % layer)
        two = dict(note, pieces=note["pieces"] + [{"stage": "stage00_05", "rect": [50, 30, 40, 40], "at": [100, 45], "layers": ["bg"]}, {"stage": "stage00_09", "rect": [0, 0, 9, 9], "at": [0, 50], "layers": ["fg"]}])
        got = gamepieces.refill(dict(back, missing_pieces=two), lib)
        check(got["fg"] == p["fg"] and [v["stage"] for v in got["missing_pieces"]["pieces"]] == ["stage00_05", "stage00_09"], "one part that doesn't fit takes no other along; what still lacks stays noted")
        q = dict(kept, missing_pieces=dict(note, pieces=note["pieces"] + [{"stage": "stage00_05", "rect": [2, 1, 20, 10], "at": [100, 5], "layers": ["bg"]}]))
        b = cells(q, "bg").copy()
        b[6, 101] = 1 << 24 | 3
        q["bg"] = b64(b, "<u4")
        got, filled = None, []
        got = gamepieces.refill(q, lib, force=["stage00_11"], filled=filled)
        check(filled == ["stage00_11"] and gamepieces.lacking(got) == ["stage00_05"] and set(gamepieces.built_over(q)) == {"stage00_11", "stage00_05"}, "two that are built over: only the one the player names is filled in", filled)
        for what, bad in (("damaged", {"size": 5, "pieces": [1]}), ("no list", 7), ("of another size", dict(note, size=[1, 1])), ("a stranger's", dict(note, pieces=[{"stage": "../x"}, {"stage": "stage00_11", "rect": [0, 0, 5], "at": 7}]))):
            q = gamepieces.refill(dict(back, missing_pieces=bad), lib)
            check(q["fg"] == back["fg"], "a note that is %s fills nothing" % what)
        # tiles of the DLC painted one by one, and its far background: no part names them
        p3 = level(lib, ROOMS)
        a = cells(p3, "fg").copy()
        a[2, 70:73] = 3 << 24 | np.array([5, 77, 6], dtype=np.uint32)
        p3.update(fg=b64(a, "<u4"), far="stage00_11")
        _, _, r, back3, _ = through(d, lib, p3, part)
        said = [s for s in r["skipped"] if "Legend of Fuma" in s]
        check(len(said) == 3 and any(s.startswith("the parts of ") for s in said) and any("3 single tiles" in s for s in said) and any("far background" in s for s in said) and
              (cells(back3, "fg")[2, 70:73] == a[2, 70:73]).all() and back3["far"] == "stage00_11", "single tiles and a far background of a DLC that isn't here: each is said, and both stay", said)
        check(gamepieces.absent_tiles(back3, part) == {"stage00_11": 3} and gamepieces.absent_far(back3, part) == "stage00_11" and not gamepieces.absent_tiles(back3, lib) and not gamepieces.absent_far(back3, lib) and
              not gamepieces.absent_far(dict(back3, far_image="x.png"), part), "... known where the DLC is missing only")
        with open(os.path.join(lib, "index.json"), "w", encoding="utf-8") as f:     # (the DLC was taken out of the game: the library lists it no more, but still has it)
            json.dump({"stages": [{"key": "stage00_05"}]}, f)
        check(not gamepieces.absent_tiles(back3, lib) and gamepieces.absent_far(back3, lib) == "stage00_11" and gamepieces.stages_here(lib) == ["stage00_05", "stage00_11"],
              "... a DLC that was taken out: its tiles are still here, its far background isn't")
        os.remove(os.path.join(lib, "index.json"))
        notes = []
        made = gamepieces.without_absent(back3, notes, part)
        b, c = cells(made, "fg"), cells(back3, "fg")
        check(not b[2, 70:73].any() and (np.delete(b, 2, 0) == np.delete(c, 2, 0)).all() and made["bg"] == back3["bg"] and notes == ["3 tiles from the DLC Legend of Fuma are missing here: their cells are empty in the game"], "... a build leaves those cells empty and says so", notes)
        check(gamepieces.without_absent(back3, notes, lib) is back3 and gamepieces.without_absent(dict(back3, fg="AAAA"), notes, part)["fg"] == "AAAA" and len(notes) == 1, "... nothing is changed where all is here, or where a layer is damaged")
        check(same(p3, through(d, part, back3, lib)[3]), "... shared on by somebody without the DLC: all of it is there again where the DLC is")
        # another game's data
        other = os.path.join(d, "other")
        library(other)
        blob = np.fromfile(os.path.join(other, "stage00_05", "cells.bin"), "<u4")
        blob[blob > 0] ^= 1
        blob.tofile(os.path.join(other, "stage00_05", "cells.bin"))
        _, _, r, _, _ = through(d, lib, p, other)
        check(any("may look wrong" in n and "stage00_05" in n for n in r["notes"]), "another copy of the game: said", r["notes"])
        back = through(d, lib, p, other)[3]
        check(gamepieces.lacks(back) == "the game's own stage00_05" and not (cells(back, "bg")[:20, :30]).any() and gamepieces.refill(back, other) == back, "... and nothing is filled in from it", gamepieces.lacks(back))
        check(gamepieces.changed({"stage00_05": "0" * 64, "stage00_00": gamepieces.ORIGINAL["stage00_00"]}) == ["stage00_05"], "a stage that isn't the original one is told apart")
        got = gamepieces.refill(back, lib)
        check("missing_pieces" not in got and got["fg"] == p["fg"] and got["hit"] == p["hit"], "... until the same one is there")
        paint = level(lib, [])                      # (only painted with its tiles, a different one in each cell: no copy)
        a = cells(paint, "fg").copy()
        a[50, 10:40] = 2 << 24 | 700 - np.arange(30, dtype=np.uint32) * 3
        paint.update(fg=b64(a, "<u4"), tilesets=["custom:mine", "stage00_05"])
        sent, man, r, _, _ = through(d, lib, paint, other)
        check(man["version"] == 1 and set(man["stages"]) == {"stage00_05"} and any("may look wrong" in n for n in r["notes"]), "... also for a level that is only painted with its tiles", (man, r["notes"]))
        check(not through(d, lib, paint)[2]["notes"], "... and nothing is said where it is the same")
        # three PCs, one with another copy of the stage: each part goes by its own maker's
        two = [("stage00_05", 2, 1, 30, 20, 0, 0, ""), ("stage00_05", 25, 15, 25, 20, 60, 5, "")]
        def add(q, here):                         # (the second maker's own room, from their copy, beside what came)
            st, slot, out = gamepieces.Stages(here), q["tilesets"].index("stage00_05"), dict(q)
            for n in ("fg", "bg"):
                a = cells(q, n).copy()
                a[5:25, 60:85] = st.cells("stage00_05", n, slot, (slice(15, 35), slice(25, 50)))
                out[n] = b64(a, "<u4")
            return out
        for who, (one_, mid, last) in {"the first": (other, lib, lib), "the second": (lib, other, lib)}.items():
            first = level(one_, two[:1])
            b_ = add(through(d, one_, first, mid)[3], mid)
            sent, man, r, c, _ = through(d, mid, b_, last)
            mine, theirs = add(first, mid), {k: gamepieces.stage_sha("stage00_05", k) for k in (one_, mid)}
            check(man["stages"].get("stage00_05") == theirs[mid] and {q.get("value") for q in sent["game_pieces"]} == {None, theirs[one_]}, "%s maker's copy is another: the file says whose each part is" % who, man["stages"])
            whole = gamepieces.refill(c, other)
            room, came = (slice(5, 25), slice(60, 85)), (slice(6, 20), slice(0, 30))
            right = (came if one_ is last else room), (room if one_ is last else came)
            check((cells(c, "bg")[right[0]] == cells(mine, "bg")[right[0]]).all() and not cells(c, "bg")[right[1]].any() and (cells(whole, "bg")[right[1]] == cells(mine, "bg")[right[1]]).all(),
                  "... the third PC gets the part whose stage it has; the other comes with the right copy", r["skipped"])
            check(any("isn't the one they are from" in s for s in r["skipped"]) and not any("doesn't have" in s for s in r["skipped"]), "... whose stage is here, but another copy: said so", r["skipped"])
            check(bool([n for n in r["notes"] if "may look wrong" in n]) == (theirs[mid] != gamepieces.stage_sha("stage00_05", last)), "... and is told of a different one only if the last maker's is", r["notes"])
        one = gamepieces.stage_sha("stage00_05", lib)
        twin = os.path.join(d, "twin")
        library(twin)
        check(re.fullmatch("[0-9a-f]{64}", one) and gamepieces.stage_sha("stage00_05", twin) == one != gamepieces.stage_sha("stage00_05", other) and gamepieces.stage_sha("stage00_99", lib) == "",
              "a stage made twice has one value, another cell gives another")
        good = {"stage00_05": one}
        check([gamepieces.clean_shas(v) for v in (dict(good, stage00_00="x", x=one, stage00_01=5), 5, None, [one], {"stage00_%02d" % k: one for k in range(65)})] == [good, {}, {}, {}, {}], "damaged values are ignored")
        st = gamepieces.Stages(lib)
        whole = dict(level(lib, [("stage00_05", 0, 0, 60, 40, 0, 0, "")], w=60, h=40), hit=b64(st.cells("stage00_05", "hit", 0), "<u2"))
        whole["fg"] = b64(st.cells("stage00_05", "fg", 1), "<u4")
        sent = gamepieces.strip(whole, lib)
        check(any("hit" in q["layers"] for q in sent["game_pieces"]) and not cells(sent, "hit", "<u2").any() and gamepieces.fill(sent, lib) == whole, "a copied stage: its room numbers are named too")
        keep, gamepieces.SECONDS, said = gamepieces.SECONDS, 0, []
        sent = gamepieces.strip(p, lib, said)
        gamepieces.SECONDS = keep
        check(gamepieces.fill(sent, lib) == p and len(said) == 1, "an export that takes too long goes on with the rest carried, and says so", said)
        # what has no copy, what can't be told, and a pack from before
        own = level(lib, [])
        sent, man, r, back, _ = through(d, lib, own)
        check(sent["fg"] == own["fg"] and not gamepieces.has_pieces(sent) and man["version"] == 1 and same(own, back), "a level without copies goes as before, version 1")
        sent, man, r, back, old = through(d, os.path.join(d, "none"), p, lib)
        check(sent["fg"] == p["fg"] and man["version"] == 1 and same(p, back), "a pack that carries its cells (from older tools) opens as before")
        with zipfile.ZipFile(io.BytesIO(old)) as z:
            files = {n: z.read(n) for n in z.namelist()}
        for what, bad in (("pieces", {"game_pieces": 5}), ("a layer's name", {"game_pieces": [{"stage": "stage00_05", "rect": [0, 0, 5, 5], "at": [0, 0], "layers": [[1]]}]}), ("own cells", {"game_pieces": [], "own_cells": {"fg": [[0, 0, 1, 1]]}}), ("a layer", {"game_pieces": [{"stage": "stage00_05", "rect": [0, 0, 5, 5], "at": [0, 0], "layers": ["fg"]}], "fg": "%%"})):
            buf = io.BytesIO()
            with zipfile.ZipFile(buf, "w") as z:
                for n, v in files.items():
                    z.writestr(n, json.dumps(dict(json.loads(v), **bad)) if n == "project.json" else v)
            try:
                with Here(tempfile.mkdtemp(dir=d), lib) as projects:
                    sharepack.import_any(buf.getvalue())
                check(False, "damaged %s: refused" % what)
            except ValueError as e:
                check(str(e).startswith("This level can't be opened") and not [f for f in os.listdir(projects) if f.endswith(".json")], "damaged %s: refused, nothing written" % what, str(e))


def walls():
    """A wall painted with the game's tiles: its picture isn't in the pack, the importer draws the same one."""
    from PIL import Image
    from hodlib import ownwalls
    st = gamepieces.Stages(REAL)
    key = "stage00_05"
    bg, fg = (st.cells(key, n, 1, (slice(60, 72), slice(130, 146))) for n in ("bg", "fg"))
    painting = {"w": 16, "h": 12, "bg": b64(bg, "<u4"), "fg": b64(fg, "<u4"), "ts": ["custom:mine", key]}
    picture = ownwalls.paint(painting)
    p = level(REAL, [])
    p.update(tilesets=["custom:mine", key], far="stage00_02", own_walls={"ewall": [{"image": "a.png", "cells": painting}, {"image": "b.png", "cells": painting}, {"image": "c.png"}], "bwall": []})
    with tempfile.TemporaryDirectory(prefix="sharepieces_") as d:
        with Here(os.path.join(d, "one"), REAL) as projects:
            assets = sharepack.ASSETS
            Image.fromarray(picture, "RGBA").save(os.path.join(assets, "a.png"))
            changed = picture.copy()
            changed[20:40, 20:40] = 255, 0, 0, 255
            Image.fromarray(changed, "RGBA").save(os.path.join(assets, "b.png"))
            Image.fromarray(changed[:16, :16], "RGBA").save(os.path.join(assets, "c.png"))
            with open(os.path.join(projects, "Rooms.json"), "w", encoding="utf-8") as f:
                json.dump(p, f)
            with open(sharepack.export("Rooms", private=True), "rb") as f:
                data = f.read()
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            names, version_ = set(z.namelist()), json.loads(z.read("manifest.json"))["version"]
        check("assets/a.png" not in names and {"assets/b.png", "assets/c.png"} <= names and version_ == 19, "a wall painted with the game's tiles isn't in the file; one changed by hand and one of the maker's are", names)
        with Here(os.path.join(d, "two"), REAL) as projects:
            os.makedirs(sharepack.ASSETS, exist_ok=True)
            Image.new("RGBA", (16, 16)).save(os.path.join(sharepack.ASSETS, "a.png"))      # (another picture of that name)
            r = sharepack.import_any(data)
            with open(os.path.join(projects, r["project"] + ".json"), encoding="utf-8") as f:
                walls_ = json.load(f)["own_walls"]["ewall"]
            got = [np.asarray(Image.open(os.path.join(sharepack.ASSETS, e["image"])).convert("RGBA")) for e in walls_]
            check(walls_[0]["image"] != "a.png" and "drawn" not in walls_[0] and walls_[0]["cells"]["fg"] == painting["fg"] and (got[0] == picture).all() and (got[1] == changed).all(),
                  "... the other editor draws it, the same picture, never over another file", (walls_[0]["image"], r["skipped"]))
        with Here(os.path.join(d, "three"), REAL) as projects:
            from hodlib import tilesets
            keep, tilesets.atlas_path = tilesets.atlas_path, lambda *a: os.path.join(d, "none.png")
            try:
                r = sharepack.import_any(data)
                with open(os.path.join(projects, r["project"] + ".json"), encoding="utf-8") as f:
                    back = json.load(f)
                e = back["own_walls"]["ewall"][0]
                e_was = dict(e["stages"])
                check(set(e["stages"]) == {key}, "... an entry holds the values of its own painting's stages", e["stages"])
                check(any("wall picture" in s for s in r["skipped"]) and e.get("cells") and not os.path.exists(os.path.join(sharepack.ASSETS, e["image"])), "without the tiles: said, and its painting is kept", r["skipped"])
                with open(sharepack.export(r["project"], private=True), "rb") as f:
                    on = f.read()
            finally:
                tilesets.atlas_path = keep
            e["stages"] = {key: "0" * 64}
            check(ownwalls.draw_missing(back, sharepack.ASSETS) == [e["image"]], "... never from another stage than its maker's")
            e["stages"] = {key: gamepieces.stage_sha(key)}
            check(ownwalls.draw_missing(back, sharepack.ASSETS, seconds=-1) == [e["image"]], "... nor for minutes")
            check(ownwalls.draw_missing(back, sharepack.ASSETS) == [] and (np.asarray(Image.open(os.path.join(sharepack.ASSETS, e["image"]))) == picture).all(), "... and it is drawn once they are there")
        with Here(os.path.join(d, "four"), REAL) as projects:
            r = sharepack.import_any(on)
            with open(os.path.join(projects, r["project"] + ".json"), encoding="utf-8") as f:
                e4 = json.load(f)["own_walls"]["ewall"][0]
            check(json.loads(zipfile.ZipFile(io.BytesIO(on)).read("project.json"))["own_walls"]["ewall"][0]["stages"] == e_was, "a wall passed on undrawn carries its maker's values")
            check(e4["image"] == e["image"] and (np.asarray(Image.open(os.path.join(sharepack.ASSETS, e4["image"]))) == picture).all(), "a wall shared on by somebody who couldn't draw it is drawn where the tiles are", r["skipped"])
        check(ownwalls.drawn_name("a.png", painting) != ownwalls.drawn_name("a.png", dict(painting, w=15)) and len(ownwalls.drawn_name("x" * 64 + ".png", painting)) <= 64, "two paintings never share a file")
        for bad in ({"w": 1 << 30}, {"ts": ["custom:../..", "stage00_05/.."]}, {"fg": "%%"}, {"ts": 5}, {"w": 3}, {"fg": b64(np.full((12, 16), 2 << 24 | 6500), "<u4")}):
            check(ownwalls.draw_missing({"own_walls": {"ewall": [{"image": "x.png", "cells": dict(painting, **bad)}]}}, d) == ["x.png"], "a damaged painting draws nothing: %s" % list(bad))


def more_walls():
    """What a wall's painting needs comes along, a wall that can't be drawn stops no build, a list for cells is no crash."""
    from PIL import Image
    from hodlib import dds, ownwalls, tilesets
    st, key = gamepieces.Stages(REAL), "stage00_05"
    fg = st.cells(key, "fg", 0, (slice(60, 66), slice(130, 138))).copy()
    fg[0, :3] = 2 << 24 | 1
    painting = {"w": 8, "h": 6, "bg": b64(np.zeros((6, 8)), "<u4"), "fg": b64(fg, "<u4"), "ts": [key, "custom:zzmine"]}
    p = level(REAL, [])
    p.update(tilesets=["stage00_00"], fg=b64(np.zeros((90, 150)), "<u4"), own_walls={"ewall": [{"image": "a.png", "cells": painting}], "bwall": [{"image": "l.png", "cells": [1]}]})
    with tempfile.TemporaryDirectory(prefix="sharepieces_") as d:
        sheet = np.zeros((16, 1024, 4), np.uint8)
        sheet[:, 16:32] = 9, 99, 199, 255
        os.makedirs(os.path.join(d, "sets"))
        Image.fromarray(sheet, "RGBA").save(os.path.join(d, "sets", "tiles.png"))
        keep, tilesets.path = tilesets.path, lambda n, f: os.path.join(d, "sets", f)
        try:
            Image.fromarray(ownwalls.paint(painting), "RGBA").save(os.path.join(d, "a.png"))
            sent, out = ownwalls.without_drawn(p, d)
            check(out == {"a.png"} and sent["tilesets"] == ["stage00_00", "custom:zzmine"] and p["tilesets"] == ["stage00_00"], "a custom tileset of a sent painting stands in the sent level's tilesets", (out, sent["tilesets"]))
            open(os.path.join(d, "sets", tilesets.ROM_PLACEHOLDER), "w").close()
            check(ownwalls.draw_missing({"own_walls": {"ewall": [{"image": "b.png", "cells": painting}]}}, d) == ["b.png"], "a ROM's tiles that aren't drawn yet are not painted with")
        finally:
            tilesets.path = keep
        wall = {"name": "eraseWall", "x": 0, "y": 0, "params": "ffffffff00000000"}
        placed, notes = {"normal": {"gimmicks": [wall]}}, []
        n = ownwalls.build(os.path.join(d, "pkg"), 31, placed, {"own_walls": {"ewall": [{"image": "gone.png", "cells": dict(painting, ts=["stage00_99", "stage00_99"])}]}}, d, notes)
        with open(os.path.join(d, "pkg", "data", "gimmick", "ewall", "ewall31_00.dds"), "rb") as f:
            made = dds.decode(f.read())
        check(n == 1 and made.shape == (96, 128, 4) and not made.any() and len(notes) == 1 and "own 0 of the hidden walls" in notes[0], "a wall that can't be drawn here is see-through in a build, and said", notes)
        try:
            ownwalls.build(os.path.join(d, "pkg"), 31, {"normal": {"gimmicks": [wall]}}, {"own_walls": {"ewall": [{"image": "gone.png"}]}}, d)
            check(False, "a picture without a painting that is gone still stops a build")
        except ownwalls.OwnWallError:
            check(True, "a picture without a painting that is gone still stops a build")


def fixed():
    """A share pack of version 19 as it was on 27 Dec 2026 (tests/share_pack_v19.zip, no cell of the game in it but a small painting's):
    it must open the same for good."""
    with open(os.path.join(HERE, "tests", "share_pack_v19.zip"), "rb") as f:
        data = f.read()
    with tempfile.TemporaryDirectory(prefix="sharepieces_") as d, Here(d, REAL) as projects:
        r = sharepack.import_any(data)
        with open(os.path.join(projects, r["project"] + ".json"), encoding="utf-8") as f:
            back = json.load(f)
        with open(os.path.join(sharepack.ASSETS, back["own_walls"]["ewall"][0]["image"]), "rb") as f:
            from PIL import Image
            wall = np.asarray(Image.open(f).convert("RGBA")).tobytes()
    value = hashlib.sha256("|".join([back["fg"], back["bg"], back["hit"]]).encode() + wall).hexdigest()
    check(value == V19 and not r["notes"] and not r["skipped"], "a version 19 pack from the day the format was settled opens as it did", (value, r["notes"], r["skipped"]))


V19 = "5e270e2e79eca676bd2cd1b4e8bf0cbaf3613c45cc7f56f57a3263b9e72aa424"


def real():
    if not os.path.isfile(os.path.join(REAL, "stage00_05", "cells.bin")):
        print("skip: the game's own rooms (this checkout has no library)")
        return False
    walls()
    more_walls()
    fixed()
    have = [s for s in ("stage00_05", "stage00_00", "stage00_02", "stage00_11") if os.path.isfile(os.path.join(REAL, s, "cells.bin"))]
    rooms, x = [], 0
    for k, key in enumerate(have):              # (two whole pieces of each stage: 80 x 50 cells, not on its edge)
        rooms += [(key, 40 + 7 * k, 30 + 5 * k, 80, 50, x, 0, ""), (key, 120, 60, 80, 50, x, 55, "into fg" if k == 1 else "")]
        x += 85
    with tempfile.TemporaryDirectory(prefix="sharepieces_") as d:
        p = level(REAL, rooms, w=max(150, x), h=120)
        t = time.monotonic()
        sent, man, r, back, data = through(d, REAL, p)
        t = time.monotonic() - t
        n = lambda q, k: int(((cells(q, k) >> 24) > 1).sum())
        check(same(p, back) and man["version"] == 19, "the game's rooms: the imported level is the same, cell for cell", (r["skipped"], r["notes"]))
        left, all_ = n(sent, "fg") + n(sent, "bg"), n(p, "fg") + n(p, "bg")
        check(left <= all_ // 50, "... of %d copied tiles %d are still in the file (single ones)" % (all_, left))
        hit = lambda q: int((cells(q, "hit", "<u2")[:-6] & 0xFF > 0).sum())
        check(hit(sent) <= hit(p) // 20, "... of %d solid cells %d" % (hit(p), hit(sent)))
        check(t < 60, "... export and import took %.1f s, %d pieces" % (t, len(sent["game_pieces"])))
        # hundreds of rooms: what is named must not run out
        st, k = [s for s in have if s != "stage00_05"] or have, 0
        rooms = [(st[(i + j) % len(st)], 30 + 3 * i % 100, 25 + 7 * j % 60, 40, 24, 42 * i, 26 * j, "") for i in range(20) for j in range(20)]
        p, t = level(REAL, rooms, w=850, h=540), time.monotonic()
        sent = gamepieces.strip(p, REAL)
        t = time.monotonic() - t
        left, all_ = n(sent, "fg") + n(sent, "bg"), n(p, "fg") + n(p, "bg")
        check(gamepieces.fill(sent, REAL) == p and left <= all_ // 50 and hit(sent) <= hit(p) // 20 and len(sent["game_pieces"]) < gamepieces.MAX_PIECES // 2,
              "400 rooms: %d of %d copied tiles and %d of %d solid cells left, %d pieces, %.1f s" % (left, all_, hit(sent), hit(p), len(sent["game_pieces"]), t))
        # a whole stage with one cell in twenty changed, on both layers
        rng, st = np.random.default_rng(1), gamepieces.Stages(REAL)
        p, k = level(REAL, [("stage00_05", 60, 0, 200, 152, 0, 0, "")], w=200, h=152), 0
        p["fg"], p["bg"] = (b64(np.where(rng.random((152, 200)) < 0.05, 1 << 24 | 5, cells(p, q)), "<u4") for q in ("fg", "bg"))
        t = time.monotonic()
        sent = gamepieces.strip(p, REAL)
        t = time.monotonic() - t
        left, all_ = n(sent, "fg") + n(sent, "bg"), n(p, "fg") + n(p, "bg")
        check(gamepieces.fill(sent, REAL) == p and left <= all_ // 20, "a copy with changes everywhere: %d of %d copied tiles left, %d pieces, %.1f s" % (left, all_, len(sent["game_pieces"]), t))
        # a foreground of few tiles, whose place only the background tells
        f = st.cells("stage00_05", "fg", 1)
        spots = [(x, y) for y in range(20, 130, 3) for x in range(20, 240, 3) if 12 < (f[y:y + 14, x:x + 14] > 0).sum() and not gamepieces._varied(f[y:y + 14, x:x + 14], 4, 3).any() and not gamepieces._varied(f[y:y + 14, x:x + 14], 12, 1).any()
                 and gamepieces._varied(st.cells("stage00_05", "bg", 1)[y:y + 14, x:x + 14], 4, 3).sum() > 40]
        if spots:
            x, y = spots[len(spots) // 2]
            sent = gamepieces.strip(level(REAL, [("stage00_05", x, y, 14, 14, 20, 20, "")]), REAL)
            check(n(sent, "fg") <= 5, "a plain foreground is named with its background", (x, y, n(sent, "fg")))
    return True


if __name__ == "__main__":
    made_up()
    done = real()
    print("%d failed" % len(FAILS) if FAILS else "all ok" if done else "all ok, but NOT tried on the game's own rooms: this checkout has no library")
    sys.exit(bool(FAILS))
