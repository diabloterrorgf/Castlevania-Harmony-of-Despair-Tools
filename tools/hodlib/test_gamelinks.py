"""Links to the game's data in a .hodchapter (hodlib/gamelinks.py): what a level has from the game or an official DLC isn't in the
pack, and an install makes it again, byte for byte.

Made up: a small game with one stage and one DLC, so that it runs anywhere. Real: the example levels, and levels painted with the
tiles of every stage here, when the editor's library and the tests' game (hodlib/gamefiles.py) are there.
  .venv/Scripts/python.exe -I tools/hodlib/test_gamelinks.py
It runs the real levels in PARTS processes of its own (--part N) beside the made-up game."""
import atexit
import base64
import glob
import io
import json
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
ROOT = os.path.dirname(TOOLS)
sys.path.insert(0, TOOLS)
scratch = tempfile.mkdtemp(prefix="gamelinks_")
atexit.register(shutil.rmtree, scratch, ignore_errors=True)
PARTS, PART = 3, int(sys.argv[2]) if sys.argv[1:2] == ["--part"] else None
if PART is None:   # (the parts get the parent's: the cells of the game are looked up once)
    os.environ["HOD_LOADER_DATA"] = os.path.join(scratch, "loader_data")

import numpy as np  # noqa: E402

from hodlib import build_package, chapterpack, dds, gamefiles, gamelinks, library, officialdlc, tilemap, toolcaps  # noqa: E402
from hodlib.arc import read_arc, write_arc  # noqa: E402
from hodlib.stage import Hit2, StageDef  # noqa: E402
from modloader import modlist  # noqa: E402

gamefiles.use_test_game()
out, rng = [], np.random.default_rng(12)
LAYER = "data/arc/stage31_00_%s.arc"
FAR, WALL = "data/stage/stage31_00_far.dds", "data/gimmick/ewall/ewall31_00.dds"


def ok(what, cond, detail=""):
    out.append((what, bool(cond)))
    if not cond:
        print("FAIL", what, detail, flush=True)


def refused(what, words, fn):
    try:
        fn()
        ok(what, False, "accepted")
    except chapterpack.PackError as e:
        ok(what, words in str(e), str(e))


def put(root, rel, data):
    p = os.path.join(root, *rel.split("/"))
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "wb") as f:
        f.write(data)


def noise(n):
    c = rng.integers(0, 256, (n, 16, 16, 4), np.uint8)
    c[..., 3] = np.where(c[..., 3] > 60, 255, 0)   # (see-through pixels with a colour, as the game's pictures have)
    return c


def sheet(cells, cols):
    rows = len(cells) // cols
    return cells[:rows * cols].reshape(rows, cols, 16, 16, 4).transpose(0, 2, 1, 3, 4).reshape(rows * 16, cols * 16, 4)


def layer(cells, cols, name):
    return write_arc([("data/stage/%s.dds" % name, dds.encode_argb(sheet(cells, cols)))])


# ---------------------------------------------------------------- a made-up game
data, content, headers = (os.path.join(scratch, n) for n in ("assets", "content", "headers"))
art, dlc_art, own = noise(96), noise(64), noise(40)
art[0], art[1] = 0, [10, 20, 30, 255]
far = dds.encode_dxt1(sheet(noise(48), 8))
put(data, "data/arc/stage00_00_bg.arc", layer(art, 8, "stage00_00_bg"))
put(data, "data/stage/stage00_00_far.dds", far)
dlc = os.path.join(content, officialdlc.BY_NUMBER[1].name)
put(dlc, "000info/package01.dat", b"PackageInfo\r\n")
dxt = dds.encode_dxt1(sheet(dlc_art, 8))
put(dlc, "data/arc/stage00_04_bg.arc", write_arc([("data/stage/stage00_04_bg.dds", dxt)]))
dlc_art = gamelinks.Picture(dxt).cells(np.arange(64))


def package(name, files):
    """A built package folder with these files and the least a chapter holds beside them."""
    top = os.path.join(scratch, name)
    put(top, "000info/package31.dat", b"PackageInfo\r\n")
    put(top, "data/stage/stage31_def.dat", StageDef("stage31_00", "map31_00", 31, chapterpack.text_bank(31), 0, 0, 0, 0, "BGM_1_1", "").serialize())
    for rel in ("data/stage/map31_00.dds", "data/stage/stage31_00_hit.hit2"):
        put(top, rel, b"\0" * 80 + name.encode())
    put(top, "data/stage/stage31_00_set.dat", build_package.make_set({"players": [], "spawners": [], "enemies": [], "gimmicks": []}))
    for rel, d in files.items():
        put(top, rel, d)
    return top


put(scratch, "h", b"\0" * 332)


def export(folder, game=(content, data), **kw):
    p = folder + ".hodchapter"
    chapterpack.export_package(folder, os.path.join(scratch, "h"), p, {"title": os.path.basename(folder), "package": 31, "stage": "stage31_00",
                                                                       "map": "map31_00", "uuid": "8f1c2f0e-31d5-4c50-9f3c-0a3b8c1d2e3f"}, *([None] + list(game)), **kw)
    return p


def carried(folder, game=(content, data)):
    """The same pack as the tools before links made it."""
    gamelinks.carry_all()
    try:
        p = export(folder, game)
        os.replace(p, folder + "_old.hodchapter")
    finally:
        gamelinks._CARRY.clear()
    return folder + "_old.hodchapter"


def tree(folder):
    return {os.path.relpath(os.path.join(at, f), folder).replace("\\", "/"): open(os.path.join(at, f), "rb").read()
            for at, _, fs in os.walk(folder) for f in fs if f != "mod.json"}


def same_installs(what, folder, game=(content, data), n=40):
    """Linked and carried: the same hashes, the same installed files; returns (linked pack, its links, carried pack)."""
    old = carried(folder, game)
    new = export(folder, game)
    got = []
    for p in (old, new):
        i = chapterpack.install(p, game[0], headers, n, 40, game_data=game[1])
        got.append((tree(i["folder"]), modlist.game_hash(i["folder"]), modlist.content_hash(i["folder"]), json.load(open(os.path.join(i["folder"], "mod.json"), encoding="utf-8"))))
        chapterpack.uninstall(game[0], headers, n)
    ok(what + ": installed byte for byte", got[0][0] == got[1][0], sorted(k for k in got[0][0] if got[0][0][k] != got[1][0].get(k)))
    ok(what + ": the same hashes, so the same set code", got[0][1:3] == got[1][1:3])
    ok(what + ": the install notes the DLC it took art from", [d["package"] for d in got[1][3]["needs_game_dlc"]] == gamelinks.read(zipfile.ZipFile(new)).packages())
    ok(what + ": the same pack hash, with and without settings", modlist.pack_hash(old) == modlist.pack_hash(new) and
       modlist.pack_hash(old, False) == modlist.pack_hash(new, False))
    with zipfile.ZipFile(new) as z:
        return new, gamelinks.read(z), old


REAL = (gamefiles.PACKAGES, gamefiles.ASSETS)
have_real = os.path.isdir(REAL[1]) and os.path.isdir(os.path.join(ROOT, "library", "stage00_00"))


FIXED = os.path.join(HERE, "tests", "chapter_links_v1.zip")


def fixed():
    """A small game and a pack made with the first tools that had links (2026-12-27): it must come out the same for good, whatever
    dds.py, tilemap.py or numpy do one day. Never make this file again: a new version of the format gets one of its own."""
    top = os.path.join(scratch, "fixed")
    with zipfile.ZipFile(FIXED) as z:
        z.extractall(top)
    want = json.load(open(os.path.join(top, "want.json"), encoding="utf-8"))
    game = gamelinks.Game(os.path.join(top, "content"), os.path.join(top, "assets"))
    with zipfile.ZipFile(os.path.join(top, "level.hodchapter")) as z:
        links = gamelinks.read(z)
        got = {rel: gamelinks.arc_sha(d) if isinstance(d, list) else gamelinks._sha(d) for rel, d in links.make(z, game)}
        kinds = {gamelinks.picture_of(s["file"], open(game.path(s["package"], s["file"]), "rb").read()).kind for s in links.sources if s["file"].endswith(".arc") or "ewall" in s["file"]}
    ok("the first pack with links still makes the same files", got == want["files"] and len(got) == 7, got)
    ok("... out of 32-bit, 16-bit, DXT1 and DXT3 pictures", kinds == {"", "rgba", "DXT1", "DXT3"}, kinds)
    ok("... with the same pack hash", modlist.pack_hash(os.path.join(top, "level.hodchapter")) == want["pack_hash"])


def spoiled(change, name="spoiled", src=None):
    p = os.path.join(scratch, name + ".hodchapter")
    with zipfile.ZipFile(src or pack) as z, zipfile.ZipFile(p, "w", zipfile.ZIP_DEFLATED) as o:
        files = {n: z.read(n) for n in z.namelist()}
        d = json.loads(files["links.json"])
        change(d, files)
        files.setdefault("links.json", json.dumps(d).encode())
        for n, b in files.items():
            if b is not None:
                o.writestr(n, json.dumps(d).encode() if n == "links.json" else b)
    return p


def edit(rel, **kw):
    return lambda d, f: d["files"][rel].update(kw)


def made_up():
    global pack
    tilemap.openhod_target = lambda: True     # (whatever game is here)
    fixed()
    # ---------------------------------------------------------------- what is linked
    turned = np.concatenate([art[2:3, :, ::-1], art[3:4, ::-1], art[4:5, ::-1, ::-1], gamelinks._clear(art[5:6]), gamelinks._clear(art[6:7, :, ::-1])])
    mixed = np.concatenate([art[:20], turned, own[:15], art[20:24], own[:4]])
    folder = package("mixed", {LAYER % "bg": layer(mixed, 8, "stage31_00_bg"), LAYER % "fg": layer(own[:32], 8, "stage31_00_fg"), FAR: far,
                               WALL: dds.encode_argb(sheet(np.concatenate([art[30:32], own[20:22]]), 2), mips=1),
                               "data/arc/stage31_00_bg.tmap": tilemap.build_tmap(np.arange(48, dtype=np.uint32) % 30, 8, 6, lambda v: np.concatenate([art[1:20], own])[v])})
    pack, links, old = same_installs("a level of the game's tiles, turned ones and its own", folder)
    ok("its layer, wall, tile map and far background are links, a layer of its own is not",
       sorted(links.files) == sorted([LAYER % "bg", FAR, WALL, "data/arc/stage31_00_bg.tmap"]) and "from" in links.files[FAR])
    with zipfile.ZipFile(pack) as z:
        names = z.namelist()
        ok("none of them is in the pack", not [r for r in links.files if "package/" + r in names] and "package/" + LAYER % "fg" in names)
        held = b"".join(z.read(n) for n in names)
        grid = gamelinks._read_cells(z.read(links.files[LAYER % "bg"]["cells"]))
        ok("only the maker's own 15 tiles are carried as pixels", (grid[3] == own[:15]).all() and not any(t.tobytes() in held for t in art[2:32]))
    m = chapterpack.read_manifest(pack)
    ok("format 19, no DLC needed", m["format"] == chapterpack.FORMAT_LINKS == 19 and m["needs_game_dlc"] == [])
    before, chapterpack.FORMATS = chapterpack.FORMATS, tuple(f for f in chapterpack.FORMATS if f < 19)
    refused("tools from before it say that they are too old", "newer version of the tools", lambda: chapterpack.read_manifest(pack))
    chapterpack.FORMATS = before
    folder = package("alone", {LAYER % "bg": layer(own[:32], 8, "stage31_00_bg"), FAR: dds.encode_dxt1(sheet(own[:32], 8))})
    ok("a level without anything of the game's keeps its format", chapterpack.read_manifest(export(folder))["format"] == chapterpack.FORMAT)
    again = export(package("again", tree(chapterpack.install(pack, content, headers, 31, 31, game_data=data)["folder"])))
    chapterpack.uninstall(content, headers, 31)
    ok("a pack made again from the install links the same files", gamelinks.read(zipfile.ZipFile(again)).files.keys() == links.files.keys())

    # ---------------------------------------------------------------- a copied stage's collision and placements
    rows = [[(1 + (x > 9)) << 8 | (x * y % 3 == 0) for x in range(20)] for y in range(12)]
    place = {"players": [], "spawners": [], "gimmicks": [], "enemies": [{"x": 30 * n, "y": 90, "name": "zombi", "params": "00" * 8} for n in range(12)]}
    placed = build_package.make_set(place)
    put(data, "data/stage/stage00_00_hit.hit2", Hit2(20, 12, rows, [[2], [1]], b"\0" * 8).serialize())
    put(data, "data/stage/stage00_00_set_hard.dat", placed + b"\0\0\0\1")
    walls = Hit2(20, 12, rows, []).serialize(recompute_rooms=True)
    copied = package("copied", {"data/stage/stage31_00_hit.hit2": walls, "data/stage/stage31_00_set.dat": placed})
    pack3, links3, _ = same_installs("a copied stage's collision and placements, written by the tools", copied)
    ok("... both are parts of the game's files", {k: "skip" in v for k, v in links3.files.items()} ==
       {"data/stage/stage31_00_hit.hit2": True, "data/stage/stage31_00_set.dat": True}, links3.files)
    rows[3][4] ^= 1
    place["enemies"][2]["x"] += 1
    changed3 = export(package("copied2", {"data/stage/stage31_00_hit.hit2": Hit2(20, 12, rows, []).serialize(recompute_rooms=True),
                                          "data/stage/stage31_00_set.dat": build_package.make_set(place)}))
    ok("... changed ones are the maker's own", not gamelinks.NAME in zipfile.ZipFile(changed3).namelist())
    for what, kw in {"a head that is no base64": {"head": "*"}, "a head longer than the file": {"head": "A" * 40000}, "a skip that is no number": {"skip": "1"},
                     "a skip without a head": {"head": None},
                     "a program as its head": {"head": base64.b64encode(b"MZ" + bytes(60)).decode()}, "a head of another length than its cells' place": {
                         "head": base64.b64encode(gamelinks.HIT.pack(b"*HT*", 20, 12, 40, 0) + bytes(16)).decode()}}.items():
        p = spoiled(edit("data/stage/stage31_00_hit.hit2", **kw), src=pack3)
        refused("refused when it is read: " + what, "damaged links", lambda: chapterpack.read_manifest(p))
    entry = json.loads(zipfile.ZipFile(pack3).read("links.json"))["files"]
    for what, rel in (("a program's name", "data/stage/x.scr"), ("another file of the stage", "data/stage/x.bin"), ("a file elsewhere", "data/arc/x_hit.hit2")):
        p = spoiled(lambda d, f: d["files"].update({rel: dict(entry["data/stage/stage31_00_hit.hit2"])}), src=pack3)
        refused("refused when it is read: a head for %s" % what, "damaged links", lambda: chapterpack.read_manifest(p))
    p = spoiled(lambda d, f: d["files"].update({"data/stage/stage31_0%d_set.dat" % n: dict(entry["data/stage/stage31_00_set.dat"]) for n in range(1, 9)}), src=pack3)
    refused("refused when it is read: more such parts than a package has", "damaged links", lambda: chapterpack.read_manifest(p))
    p = spoiled(edit("data/stage/stage31_00_hit.hit2", skip=1 << 28), src=pack3)
    refused("a part past the end of the game's file: nothing is installed", "damaged links", lambda: chapterpack.install(p, content, headers, 40, 40, game_data=data))
    painted = {"tilesets": ["stage00_00"], "far": "stage00_00", "fg": "", "bg": "", "normal": {"gimmicks": [{"name": "eraseWall", "params": "ffffffff00000001"}]},
               "own_walls": {"ewall": [{"image": "a.png", "cells": {"w": 1, "h": 1, "ts": ["stage00_09"], "fg": base64.b64encode(b"\1\0\0\1").decode(), "bg": ""}},
                                       {"image": "b.png", "cells": {"w": 1, "h": 1, "ts": ["", "stage00_04"], "fg": base64.b64encode(b"\1\0\0\2").decode(), "bg": ""}}]}}
    ok("a wall picture painted with a DLC's tiles counts, one no wall uses doesn't", gamelinks.stages_of(painted) == ["stage00_00", "stage00_04"], gamelinks.stages_of(painted))
    ok("... nor one whose picture isn't there, nor any when walls don't count", gamelinks.stages_of(painted, assets=scratch) ==
       gamelinks.stages_of(painted, walls=False) == ["stage00_00"])
    put(scratch, "b.png", b"x")
    ok("... it counts once the picture is there", gamelinks.stages_of(painted, assets=scratch) == ["stage00_00", "stage00_04"])
    painted["own_walls"]["ewall"][1]["cells"]["fg"] += "A"
    ok("... a painting that is cut short is no error", gamelinks.stages_of(painted) == ["stage00_00"])

    # ---------------------------------------------------------------- DLC
    many = package("many", {LAYER % "bg": layer(np.concatenate([dlc_art[:40], own[:8]]), 8, "stage31_00_bg")})
    dpack, links, _ = same_installs("a level with a DLC's tiles", many)
    ok("the pack names the DLC", chapterpack.read_manifest(dpack)["needs_game_dlc"] == [{"package": 1, "name": "Pyramid Map Pack"}])
    few = export(package("few", {LAYER % "bg": layer(np.concatenate([dlc_art[:15], art[2:19]]), 8, "stage31_00_bg")}))
    ok("a few tiles that a DLC has too don't make a level need it", chapterpack.read_manifest(few)["needs_game_dlc"] == [])
    split = export(package("split", {LAYER % "bg": layer(np.concatenate([dlc_art[:10], art[2:24]]), 8, "stage31_00_bg"),
                                     LAYER % "fg": layer(np.concatenate([dlc_art[8:18], art[2:24]]), 8, "stage31_00_fg")}))
    ok("they are counted over the whole level: 18 in two layers do", chapterpack.read_manifest(split)["needs_game_dlc"] != [])
    split = export(package("split2", {LAYER % "bg": layer(np.concatenate([dlc_art[:10], art[2:24]]), 8, "stage31_00_bg"),
                                      LAYER % "fg": layer(np.concatenate([dlc_art[2:10], art[2:26]]), 8, "stage31_00_fg")}))
    ok("... the same 10 in both don't", chapterpack.read_manifest(split)["needs_game_dlc"] == [])
    split = export(os.path.join(scratch, "split2"), stages=["stage00_04"])
    with zipfile.ZipFile(split) as z:
        ok("a level painted with the DLC's tiles links every one of them", gamelinks.read(z).packages() == [1] and
           not any(len(gamelinks._read_cells(z.read(n))[3]) for n in z.namelist() if n.endswith(".cells")))
    nodlc = os.path.join(scratch, "nodlc")
    os.makedirs(nodlc)
    refused("without the DLC here such a level isn't exported with copies", "Pyramid Map Pack DLC, which is not in your game now",
            lambda: export(os.path.join(scratch, "split2"), (nodlc, data), stages=["stage00_04"]))
    refused("nor any level without the game", "the game's own files were not found", lambda: export(os.path.join(scratch, "split2"), (content, nodlc)))
    cells = base64.b64encode(np.array([0, 1 << 24 | 5, 3 << 24 | 0x800001], "<u4").tobytes()).decode()
    ok("the stages a level is made of", gamelinks.stages_of({"tilesets": ["stage00_00", "stage00_04", "stage00_10", "custom:x"], "fg": cells, "bg": "", "far": "stage00_09"}) ==
       ["stage00_00", "stage00_09", "stage00_10"])
    notes = []
    export(os.path.join(scratch, "split2"), stages=["stage00_00"], notes=notes)
    ok("a file that is not the game's original is said", len(notes) == 2 and "stage00_00_bg.arc is not the original one" in notes[0], notes)
    bare = os.path.join(scratch, "bare")
    refused("without the DLC: named, nothing installed", "your own Pyramid Map Pack DLC, which is not installed",
            lambda: chapterpack.install(dpack, bare, os.path.join(scratch, "bare_headers"), 40, 40, game_data=data))
    ok("… no folder and no header are left", not os.path.exists(bare) and not os.path.exists(os.path.join(scratch, "bare_headers")))
    refused("without the game: said", "the game's own files, which were not found",
            lambda: chapterpack.install(pack, bare, headers, 40, 40, game_data=os.path.join(scratch, "nowhere")))
    changed = os.path.join(scratch, "changed")
    shutil.copytree(data, changed)
    put(changed, "data/arc/stage00_00_bg.arc", layer(noise(96), 8, "stage00_00_bg"))
    before = chapterpack.install(pack, content, headers, 40, 40, game_data=data)
    kept = tree(before["folder"])
    refused("another picture in the game: which file it is", "data/arc/stage00_00_bg.arc is not the one this chapter was made with",
            lambda: chapterpack.install(pack, content, headers, 40, 40, game_data=changed))
    ok("… and the chapter that was there stays, with nothing beside it", tree(before["folder"]) == kept and
       sorted(os.listdir(content)) == sorted([os.path.basename(dlc), "HoDMod_40"]))
    chapterpack.uninstall(content, headers, 40)

    # ---------------------------------------------------------------- somebody else's file

    def swap_cells(at, value):
        def go(d, f):
            n = d["files"][LAYER % "bg"]["cells"]
            b = bytearray(f[n])
            struct.pack_into("<I", b, at, value)
            f[n] = bytes(b)
        return go


    BG = LAYER % "bg"
    for what, change in {
            "a source outside the game's folder": lambda d, f: d["sources"][0].update(file="data/../../secret"),
            "a drive in a source": lambda d, f: d["sources"][0].update(file="C:/x"),
            "a package no official DLC has": lambda d, f: d["sources"][0].update(package=40),
            "a file name outside the package": lambda d, f: d["files"].update({"data/../../x.dds": d["files"][FAR]}),
            "a device's name": lambda d, f: d["files"].update({"data/stage/nul.dds": d["files"][FAR]}),
            "a linked library": lambda d, f: d["files"].update({"data/stage/x.dll": d["files"][FAR]}),
            "a linked stage definition": lambda d, f: d["files"].update({"data/stage/stage31_def.dat": d["files"][FAR]}),
            "a file both linked and carried": lambda d, f: f.update({"package/" + FAR: b"x"}),
            "a source that isn't there": edit(FAR, **{"from": 99}),
            "a source that is no number": edit(FAR, **{"from": True}),
            "a size that is no number": edit(FAR, size="1"),
            "a size past every limit": edit(FAR, size=1 << 40),
            "cells that aren't there": edit(BG, cells="links/77.cells"),
            "another kind": edit(BG, kind="tmap"),
            "one cells file for two pictures": lambda d, f: d["files"].update({"data/arc/stage31_00_x_bg.arc": d["files"][BG]}),
            "a tile map of another size than it says": edit("data/arc/stage31_00_bg.tmap", size=5000),
            "a picture past every limit": lambda d, f: (swap_cells(8, 4000)(d, f), swap_cells(12, 4000)(d, f)),
            "a source that is there twice": lambda d, f: d["sources"].append(dict(d["sources"][0])),
            "a source that is there twice, in other letters": lambda d, f: d["sources"].append(dict(d["sources"][0], file=d["sources"][0]["file"].replace("stage", "STAGE"))),
            "tiles that no cell uses": lambda d, f: f.update({d["files"][BG]["cells"]: gamelinks.HEAD.pack(gamelinks.MAGIC, 1, 1, 1, 2, 0) + bytes(8 * 2 + 4)}) or
                d["files"][BG].update(size=128 + 1024 * 5 // 4),
            "no sources": lambda d, f: d.pop("sources"),
            "no list at all": lambda d, f: f.update({"links.json": b"[1]"}) or d.clear(),
            "links.json gone": lambda d, f: f.update({"links.json": None})}.items():
        p = spoiled(change)
        refused("refused when it is read: " + what, "", lambda: chapterpack.read_manifest(p))
    for what, change in {"a tile number past its tiles": swap_cells(gamelinks.HEAD.size + 4 * 45, 1 << 30), "a width that doesn't fit": swap_cells(8, 9),
                         "another tile count": swap_cells(16, 7), "another picture's hash": edit(BG, content="0" * 64),
                         "another file's hash": edit(FAR, sha256="0" * 64), "a cut file": lambda d, f: f.update({d["files"][BG]["cells"]: b"OHCL"})}.items():
        p = spoiled(change)
        refused("refused when it is installed: " + what, "damaged links", lambda: chapterpack.install(p, content, headers, 40, 40, game_data=data))
    ok("… nothing of those installs is left", os.listdir(content) == [os.path.basename(dlc)])
    p = spoiled(swap_cells(4, 2))
    refused("cells of newer tools", "newer version of the tools", lambda: chapterpack.read_manifest(p))
    p = spoiled(lambda d, f: f.update({"manifest.json": json.dumps(dict(json.loads(f["manifest.json"]), format=18)).encode()}))
    if 18 not in chapterpack.FORMATS:
        refused("a format these tools never heard of is a newer one", "newer version of the tools", lambda: chapterpack.read_manifest(p))
    p = spoiled(lambda d, f: d.update(version=2))
    refused("links of newer tools", "newer version of the tools", lambda: chapterpack.read_manifest(p))
    take, gamelinks.Maker.take = gamelinks.Maker.take, lambda self, rel, d: False
    refused("a pack that would hold a file of the game isn't made", "the game's own data/stage/stage00_00_far.dds", lambda: export(folder.replace("alone", "mixed")))
    gamelinks.Maker.take = take

    # ---------------------------------------------------------------- a picture that can't be made again exactly
    odd = bytearray(dds.encode_argb(sheet(art[2:34], 8)))
    odd[-5] ^= 1   # (its smaller picture is another program's)
    top = package("odd", {LAYER % "bg": write_arc([("data/stage/stage31_00_bg.dds", bytes(odd))]), FAR: far})
    pack2, links2, _ = same_installs("a layer with a smaller picture of its own is carried, beside a linked file", top)
    ok("... only the far background is a link", list(links2.files) == [FAR] and len(links2.sources) == 1)
    index = gamelinks._index_file()
    blob = open(index, "rb").read()
    for at in range(200, len(blob), len(blob) // 40):
        put(scratch, "loader_data/game_cells.npz", blob[:at] + bytes([blob[at] ^ 0xFF]) + blob[at + 1:])
        gamelinks._INDEX.clear()
        gamelinks._index(gamelinks.Game(content, data).files())
    ok("a damaged list of the game's cells is made again", export(top) and gamelinks._INDEX)

    # ---------------------------------------------------------------- the Mod Loader: the row, Install, and a mod list on two PCs
    from modloader import modloader as ml
    from hodlib.scratch import ownrom as ml_ownrom
    ml.gamepaths.check_listable = lambda e: None

    def pc(name, with_dlc):
        # (deep: the Mod Loader looks for launch scripts up to five folders above the game, and TEMP can be very full)
        d = os.path.join(scratch, "two", "players", "PCs", name)
        ml.DATA, ml.IMPORTS = os.path.join(d, "data"), os.path.join(d, "data", "imports")
        user = os.path.join(d, "game", "user", "0000000000000000", "58410A7A")
        if not os.path.isdir(d):
            shutil.copytree(data, os.path.join(d, "game", "assets"))
            os.makedirs(os.path.join(d, "game", "assets", "data", "sound"))
            os.makedirs(os.path.join(user, "Headers", "00000002"))
            os.makedirs(os.path.join(user, "00000002"))
            if with_dlc:
                shutil.copytree(dlc, os.path.join(user, "00000002", os.path.basename(dlc)))
            put(d, "game/OpenHoD.exe", b"MZ" + b"\0" * 64)
            put(d, "game/openhod.json", b"{}")
            put(ml.DATA, "config.json", json.dumps({"exe": os.path.join(d, "game", "OpenHoD.exe"), "content_root": os.path.join(d, "game", "user")}).encode())

    def row():
        return ml.state()["mods"][0]
    pc("maker", True)
    ml.track(dpack, False)
    ok("the chapter's row names the DLC, and that it is here", row()["needs_game_dlc"] == [{"package": 1, "name": "Pyramid Map Pack", "have": True}])
    ml.install(row()["id"], 13)
    ok("installed through the Mod Loader", row()["installed"]["chapter"] == 13)
    lst = ml.export_list(os.path.join(scratch, "a"), True)["path"]
    os.remove(dpack)     # (its file is gone: the list makes one from the install)
    lst2 = ml.export_list(os.path.join(scratch, "b"), True)["path"]
    for what, p in (("the file itself", lst), ("one made from the install", lst2)):
        with zipfile.ZipFile(p) as z:
            v = json.loads(z.read(modlist.LIST_NAME))
            inner = gamelinks.read(zipfile.ZipFile(io.BytesIO(z.read(v["chapters"][0]["file"]))))
        ok("a list with %s: linked, and of a version that older tools say they are too old for" % what, v["format_version"] == modlist.FORMAT_LINKS == 4 and
           inner.packages() == [1])
    pc("friend", True)
    r = ml.check_list(lst2, True)
    plan = r["plan"]["mods"]
    ok("a friend with the DLC gets it from the list", r["complete"] and not r["cant"] and len(plan) == 1, r["chapters"])
    # (the same chapter, had it tiles or enemies from a ROM this player hasn't got: left out and said, never half way through a plan)
    real, need = ml.chapterpack.read_manifest, {"needs_roms": [{"game": "A2CE", "name": "Castlevania: Aria of Sorrow (USA)", "have": False}]}
    enemies = [{"enemy": "a", "title": "Skeleton", "label": "Castlevania: Circle of the Moon (USA) ROM", "kind": "gba-rom", "ready": False, "linked": "", "why": ""}]
    status = ml_ownrom.pack_status
    ml.chapterpack.read_manifest = lambda p: dict(real(p), **need)
    ml_ownrom.pack_status = lambda p, look=False: [dict(e) for e in enemies]
    try:
        r = ml.check_list(lst2, True)
        ok("a chapter with tiles from a ROM that isn't here stays out of a list's plan, and the list says why", not r["plan"]["mods"] and not r["complete"] and
           r["cant"] and "Aria of Sorrow (USA) ROM" in r["cant"][0]["text"] and "Pick ROM" in r["cant"][0]["text"], r["cant"])
        refused("... a plan with it is refused before anything changes", "needs your own Castlevania: Aria of Sorrow (USA) ROM for its tiles", lambda: ml.apply_plan(plan, {}))
        need["needs_roms"][0]["have"] = True
        ok("... with the ROM it is in the plan", ml.check_list(lst2, True)["plan"]["mods"] == plan)
        need.clear()
        need["needs_rom"] = True
        r = ml.check_list(lst2, True)
        ok("one with enemies from a ROM that isn't here too", not r["plan"]["mods"] and r["cant"] and "Circle of the Moon (USA) ROM for its enemies" in r["cant"][0]["text"], r["cant"])
        enemies[0]["linked"] = "circle.gba"
        ok("... with it linked in Your games it is in the plan: Install takes it from there", ml.check_list(lst2, True)["plan"]["mods"] == plan)
    finally:
        ml.chapterpack.read_manifest, ml_ownrom.pack_status = real, status
    ml.apply_plan(plan, {})
    ok("... the same set code on both PCs", ml.current_list(ml.config())["set_code"] == v["level_code"])
    ml.install(row()["id"], 13)
    shutil.rmtree(os.path.join(ml.marketplace(ml.config()), os.path.basename(dlc)))
    m = row()
    os.remove(m["path"])
    refused("a list made from an install whose DLC is gone doesn't carry copies", "Pyramid Map Pack DLC, which is not in your game now",
            lambda: ml.export_list(os.path.join(scratch, "c"), True))

    # (somebody else's chapter that would make very much, and a list of many)
    def heavy(d, f):
        b = gamelinks.HEAD.pack(gamelinks.MAGIC, 1, 512, 400, 0, 0) + bytes(4 * 512 * 400)
        d["files"] = {"data/arc/stage31_00_%d_bg.arc" % n: dict(d["files"][BG], cells="links/%d.cells" % (n + 10)) for n in range(5)}
        f.update({"links/%d.cells" % (n + 10): b for n in range(5)})
    p = spoiled(heavy, "heavy")
    refused("a chapter whose links make over 1 GB", "too large", lambda: chapterpack.read_manifest(p))
    ok("... isn't made to look at it either", ml._art_trouble(gamelinks.Game(content, changed), [4 << 30], p) == ([], ""))
    left = [100]
    ok("past its budget a list only looks at the files' hashes", ml._art_trouble(gamelinks.Game(content, changed), left, pack) == ([], "") and left == [100] and
       "is not the one" in ml._art_trouble(gamelinks.Game(content, changed), [1 << 30], pack)[1])

    # (the game's layers it opens are work, too: counted, limited, and taken from a list's budget)
    both = {LAYER % "bg": layer(np.concatenate([dlc_art[:20], art[2:22]]), 8, "stage31_00_bg"), LAYER % "fg": layer(np.concatenate([dlc_art[20:40], art[22:42]]), 8, "stage31_00_fg")}
    turns, same = export(package("turns", both)), os.path.join(scratch, "same")
    shutil.copytree(data, same)     # (another file, but with the same picture first)
    put(same, "data/arc/stage00_00_bg.arc", write_arc([("data/stage/stage00_00_bg.dds", dds.encode_argb(sheet(art, 8))), ("x", b"1")]))
    with zipfile.ZipFile(turns) as z:
        links, n = gamelinks.read(z), []
        list(links.make(z, gamelinks.Game(content, data), n))
        ok("two layers out of two of the game's: opened in turn", len(n) == 4, n)
        most, gamelinks.MAX_OPENS = gamelinks.MAX_OPENS, 3
        try:
            try:
                list(links.make(z, gamelinks.Game(content, data)))
                ok("a chapter that opens the game's layers too often is refused", False)
            except gamelinks.LinkError as e:
                ok("a chapter that opens the game's layers too often is refused", str(e) == "too large", str(e))
            ok("... said when it is looked at, too", links.trouble(z, gamelinks.Game(content, same)) == "too large")
            turns = export(package("turns2", both))
            fewer = turns
            ok("... and none is made here: what is past it is carried", len(gamelinks.read(zipfile.ZipFile(fewer)).files) == 1)
        finally:
            gamelinks.MAX_OPENS = most
        left = [links.makes() + gamelinks.OPEN * 3]
        ok("past a list's budget it isn't looked at to the end", links.trouble(z, gamelinks.Game(content, same), left) == "" and left == [0], left)
        left = [links.makes() + gamelinks.OPEN * 7]
        ok("... and within it each layer counts", links.trouble(z, gamelinks.Game(content, same), left) == "" and left == [3 * gamelinks.OPEN], left)

    # (a friend whose game has another picture: said before anything is taken out)
    pc("changed", True)
    lone = export(package("alone2", {LAYER % "bg": layer(own[:32], 8, "stage31_00_bg")}))
    ml.track(lone, False)
    ml.install(row()["id"], 13)
    p = os.path.join(ml.marketplace(ml.config()), os.path.basename(dlc), "data", "arc", "stage00_04_bg.arc")
    put(os.path.dirname(p), "stage00_04_bg.arc", write_arc([("data/stage/stage00_04_bg.dds", dds.encode_dxt1(sheet(noise(64), 8)))]))
    r = ml.check_list(lst2, True)
    ok("another picture in the player's game: the list says which file, and leaves the chapter out", r["cant"] and r["cant"][0]["kind"] == "art" and
       "stage00_04_bg.arc (Pyramid Map Pack DLC) is not the one" in r["cant"][0]["text"] and not r["complete"], r["cant"])
    ids = {m["title"]: m["id"] for m in ml.state()["mods"]}
    at = next(m["installed"] for m in ml.state()["mods"] if m["installed"])
    refused("... a plan with it is refused", "is not the one this chapter was made with",
            lambda: ml.apply_plan([{"id": ids["many"], "package": at["package"], "chapter": 13}], {ids["alone2"]: [at["package"], 13]}))
    ok("... before anything is taken out", [m["title"] for m in ml.state()["mods"] if m["installed"]] == ["alone2"])
    pc("other", False)
    r = ml.check_list(lst2)
    ok("one without it is told which DLC, before and after adding the file", r["cant"][0]["kind"] == "dlc" and "Pyramid Map Pack DLC" in r["cant"][0]["text"] and
       r["chapters"][0]["lacks_dlc"] == ["Pyramid Map Pack"], r["cant"])
    r = ml.check_list(lst2, True)
    ok("... it stays out of the plan", r["cant"] and r["plan"]["mods"] == [] and not r["complete"], r["chapters"])
    ok("... its row says so", row()["needs_game_dlc"][0]["have"] is False)
    refused("... and Install refuses it by name", "Pyramid Map Pack DLC", lambda: ml.install(row()["id"], 13))
    refused("... a plan with it too, before anything changes", "Pyramid Map Pack DLC",
            lambda: ml.apply_plan([{"id": row()["id"], "package": 17, "chapter": 13}], {}))
    # (another version of the level is in the game: a list whose version needs the DLC leaves it there)
    ml.forget(row()["id"], True)
    ml.track(export(package("first", {LAYER % "bg": layer(art[2:34], 8, "stage31_00_bg")})), False)
    ml.install(row()["id"], 14)
    there = row()
    for add in (False, True):
        r = ml.check_list(lst2, add)
        ok("another version that is in the game stays there, %s" % ("the file added" if add else "looked at only"), [(x["id"], x["chapter"]) for x in r["plan"]["mods"]] ==
           [(there["id"], 14)] and not r["out"] and r["chapters"][0]["lacks_dlc"], (r["plan"]["mods"], r["out"]))
    # (and the list has another chapter at its numbers: it makes room)
    with zipfile.ZipFile(lst2) as z:
        v = json.loads(z.read(modlist.LIST_NAME))
        lone = export(package("lone", {LAYER % "bg": layer(own[:32], 8, "stage31_00_bg")}))
        uuid2 = "7" + "8f1c2f0e-31d5-4c50-9f3c-0a3b8c1d2e3f"[1:]
        with zipfile.ZipFile(lone) as y:
            files = {n: y.read(n) for n in y.namelist()}
        files["manifest.json"] = json.dumps(dict(json.loads(files["manifest.json"]), uuid=uuid2)).encode()
        with zipfile.ZipFile(lone, "w") as y:
            for n, b in files.items():
                y.writestr(n, b)
        ml.track(lone, False)
        v["chapters"].append(dict(v["chapters"][0], title="lone", uuid=uuid2, pack_sha256=modlist.pack_hash(lone), file=None,
                                  package=there["installed"]["package"], chapter=14))
        with zipfile.ZipFile(os.path.join(scratch, "two.hodlist"), "w") as y:
            y.writestr(modlist.LIST_NAME, json.dumps(v))
            y.writestr(v["chapters"][0]["file"], z.read(v["chapters"][0]["file"]))
    r2 = ml.check_list(os.path.join(scratch, "two.hodlist"))
    at = {x["id"]: x for x in r2["plan"]["mods"]}
    ok("... where the list has another chapter at its numbers, it makes room", len(at) == 2 and there["id"] in at and
       len({x["package"] for x in at.values()}) == len({x["chapter"] for x in at.values()}) == 2, r2["plan"]["mods"])
    ml.apply_plan(r2["plan"]["mods"], {there["id"]: [there["installed"]["package"], 14]})
    now = {m["id"]: m["installed"] for m in ml.state()["mods"] if m["installed"]}
    ok("... and both are in the game", now.keys() == at.keys() and now[there["id"]]["chapter"] != 14)
    ml.apply_plan(r["plan"]["mods"], {i: [n["package"], n["chapter"]] for i, n in now.items()})
    ok("... also when the list is set up", [m["id"] for m in ml.state()["mods"] if m["installed"]] == [there["id"]])

    # ---------------------------------------------------------------- the layers' own writers, row by row
    for w, h in ((5, 3), (16, 9)):
        cells = np.concatenate([noise(w * h - 2), np.zeros((2, 16, 16, 4), np.uint8)])
        for mips in (1, 2):
            d = dds.encode_argb(sheet(cells, w), mips)
            got = gamelinks._open_picture("x.dds", d)
            ok("a %d x %d picture with %d level(s) is written as dds.encode_argb does" % (w, h, mips), gamelinks._picture_bytes(*got[:2], *got[3:]) == d)
    pic = noise(6)
    for d in (dds.encode_argb(sheet(pic, 3)[:29, :45], 1), dds.encode_dxt1(sheet(pic, 3)[:28, :44])):
        whole = dds.decode(d)
        want = np.zeros((32, 48, 4), np.uint8)
        want[:whole.shape[0], :whole.shape[1]] = whole
        ok("cells over the edge of a picture are see-through there", (gamelinks.Picture(d).cells(np.arange(6)) == want.reshape(2, 16, 3, 16, 4).transpose(0, 2, 1, 3, 4).reshape(-1, 16, 16, 4)).all())


# ---------------------------------------------------------------- real levels
parts = []
if PART is None:
    if have_real:
        gamelinks._index(gamelinks.Game(*REAL).files())
        parts = [subprocess.Popen([sys.executable, "-I", os.path.abspath(__file__), "--part", str(k)], stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                  text=True, encoding="utf-8", errors="replace") for k in range(PARTS)]
    else:
        print("skipped: the real levels (the editor's library and recomps/gamefiles are not here)")
    made_up()
real = REAL
examples = sorted(glob.glob(os.path.join(ROOT, "examples", "levels", "*.json")))
if PART is not None:
    library.CONTENT, library.GAME_DATA = real
    tilemap.openhod_target = lambda: True
    feature, toolcaps.has_feature = toolcaps.has_feature, lambda *a, **k: True
    market = os.path.join(scratch, "market")
    os.makedirs(market)

    def official(link):
        for d in sorted(os.listdir(real[0])):
            if officialdlc.of_folder(os.path.join(real[0], d)):
                if link and os.name == "nt":
                    import _winapi
                    _winapi.CreateJunction(os.path.join(real[0], d), os.path.join(market, d))
                elif link:
                    os.symlink(os.path.join(real[0], d), os.path.join(market, d))
                else:   # (only the link goes: never what it leads to)
                    (os.rmdir if os.name == "nt" else os.unlink)(os.path.join(market, d))

    def level(key, w=None, h=None):
        """A level that is a stage of the game or a DLC as it is, or a part of it, or it again and again."""
        at = os.path.join(ROOT, "library", key)
        meta = json.load(open(os.path.join(at, "stage.json"), encoding="utf-8"))
        raw = open(os.path.join(at, "cells.bin"), "rb").read()
        n, sw, sh = meta["width"] * meta["height"], meta["width"], meta["height"]
        w, h = w or sw, h or sh
        ys, xs = np.arange(h)[:, None] % sh, np.arange(w)[None] % sw
        fg, bg = (np.frombuffer(raw, "<u4", n, o).reshape(sh, sw)[ys, xs] for o in (0, 4 * n))
        fg, bg = (np.where(c > 0, c | 1 << 24 | b, 0).astype("<u4") for c, b in ((fg, 0), (bg, 0x800000)))
        hit = np.frombuffer(raw, "<u2", n, 8 * n).reshape(sh, sw)[ys, xs]
        p = json.load(open(examples[0], encoding="utf-8"))
        p = {k: v for k, v in p.items() if k in ("normal", "bgm", "title")}
        p["normal"] = dict(p["normal"], enemies=[], gimmicks=[], spawners=[])
        return dict(p, name=key, width=w, height=h, tilesets=[key], far=key if meta.get("has_far") else "stage00_00", fg=base64.b64encode(fg.tobytes()).decode(),
                    bg=base64.b64encode(bg.tobytes()).decode(), hit=base64.b64encode((hit & 0xFF | 1 << 8).astype("<u2").tobytes()).decode())

    jobs = [(os.path.basename(p)[:-5], json.load(open(p, encoding="utf-8"))) for p in examples]
    jobs += [("%s as a level" % k, level(k)) for k in ("stage00_02", "stage00_04", "stage00_09", "stage00_10")]
    jobs += [("stage00_01 as tile maps of 600 x 200 cells", level("stage00_01", 600, 200))]
    official(True)
    try:
        for n, (name, p) in list(enumerate(jobs))[PART::PARTS]:
            p.update(package=31, chapter=0, stage="stage31_00")
            if p.get("far_image") and not os.path.exists(os.path.join(ROOT, p["far_image"])):   # (the editor copies it into projects)
                p["far_image"] = None
            p["bgm"] = "BGM_1_1"     # (their music is their own, and imported by the editor)
            for k in ("custom_enemies", "bgm_boss"):
                p.pop(k, None)
            for mode in ("normal", "hard", "survival", "survival_hard"):
                if isinstance(p.get(mode), dict):
                    p[mode] = dict(p[mode], enemies=[e for e in p[mode].get("enemies") or [] if not e["name"].startswith("@")],
                                   spawners=[e for e in p[mode].get("spawners") or [] if not e["name"].startswith("@")])
            r = build_package.build(p, install=False, out_dir=os.path.join(scratch, "b%d" % n))
            top = os.path.join(scratch, "real%d" % n)
            shutil.move(r["path"], top)
            for f in glob.glob(os.path.join(top, "*.header")):
                os.remove(f)
            pack, links, old = same_installs(name, top, (market, real[1]))
            with zipfile.ZipFile(pack) as z:
                mine = sum(gamelinks._read_cells(z.read(f["cells"]))[3].reshape(-1, 1024).any(1).sum() for f in links.files.values() if "cells" in f)
            layers = {r for r in links.files if r.startswith("data/arc/")}
            ok(name + ": both layers and nothing of them in the pack", len(layers) >= 1 and not mine, (sorted(links.files), int(mine)))
            print("  %-44s %9d -> %7d bytes, DLC %s" % (name, os.path.getsize(old), os.path.getsize(pack), links.packages()), flush=True)
            shutil.rmtree(top)
    finally:
        official(False)
        toolcaps.has_feature = feature

for k, q in enumerate(parts):
    text = q.communicate()[0]
    print(text, end="")
    ok("the real levels, part %d" % k, q.returncode == 0)
print("%d/%d ok" % (sum(c for _, c in out), len(out)))
sys.exit(0 if all(c for _, c in out) else 1)
