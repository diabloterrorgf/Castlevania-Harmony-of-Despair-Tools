"""ROM tiles (hodlib/romtiles.py) outside the game: recipes are checked; a level painted with ROM tiles and a ROM far
background builds, its .hodchapter carries the recipe and no ROM art (those cells see-through, the far background
black), and installing it draws the same pictures again; a share pack carries only the tileset's recipe and the
importer draws it (or keeps it see-through with a note when that PC has no ROM). Builds into a scratch folder.

Synthetic: a stand-in game (no ROM needed). With the player's ROMs (env ROMTILES_DOS=<Dawn of Sorrow USA .nds>,
ROMTILES_AOS=<Aria of Sorrow USA .gba>, or the tools' rom_sources.json): every room of both games draws, and the
round trip runs on real tiles.
  .venv/Scripts/python.exe tools/hodlib/test_romtiles.py"""
import base64
import json
import os
import shutil
import sys
import tempfile
import zipfile

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
ROOT = os.path.dirname(TOOLS)
sys.path.insert(0, TOOLS)
from hodlib import build_package, chapterpack, dds, romtiles, sharepack, tilesets, version  # noqa: E402
from hodlib.arc import read_arc  # noqa: E402

out = []


def ok(what, cond, detail=""):
    out.append((what, bool(cond), detail))


def refused(what, fn, words=""):
    try:
        fn()
        ok(what, False, "accepted")
    except (ValueError, chapterpack.PackError) as e:
        ok(what, words in str(e), str(e))


def level():
    p = json.load(open(os.path.join(ROOT, "projects", "suite_ch1.json"), encoding="utf-8"))
    p.update(package=31, chapter=31, stage="stage31_98", name="zz_romtiles_test", id="zzromtiles")
    return p


def layer_pic(arc_path):
    with open(arc_path, "rb") as f:
        return np.array(dds.decode(read_arc(f.read())[0][1]))


class FakeGame:
    """A stand-in for a ROM's game: a 64x48 picture of 12 different 16 px tiles."""
    def __init__(self, seed=1):
        rng = np.random.default_rng(seed)
        self.pic = np.zeros((48, 64, 4), np.uint8)
        for k in range(12):
            y, x = divmod(k, 4)
            self.pic[y * 16:(y + 1) * 16, x * 16:(x + 1) * 16] = list(rng.integers(1, 255, 3)) + [255]
        self.pic[0:16, 0:16] = 0   # (a see-through tile)

    def picture(self, s, r, li, part):
        return self.pic.copy()


scratch = tempfile.mkdtemp(prefix="romtiles_")
real_sources, real_tiles, real_game = romtiles.SOURCES, tilesets.ROOT, romtiles.game
try:
    romtiles.SOURCES = os.path.join(scratch, "rom_sources.json")
    tilesets.ROOT = os.path.join(scratch, "tilesets")

    # recipes
    good = {"game": "ACVE", "sector": 1, "room": 2, "layer": 0, "part": "tiles", "scale": 1, "sha256": "0" * 64}
    ok("a recipe passes", romtiles.check_recipe(good) == good)
    for what, bad in (("an unknown game", dict(good, game="XXXX")), ("a sector past 63", dict(good, sector=64)),
                      ("a bool as a number", dict(good, layer=True)), ("another part", dict(good, part="all")),
                      ("scale 3", dict(good, scale=3)), ("no sha256", {k: v for k, v in good.items() if k != "sha256"}),
                      ("an unknown key", dict(good, path="C:/x"))):
        refused("recipe refused: " + what, lambda b=bad: romtiles.check_recipe(b))
    try:
        romtiles.game("ACVE")
        ok("no ROM picked: game() refuses", False)
    except romtiles.RomTilesError as e:
        ok("no ROM picked: game() refuses, naming the ROM", "Dawn of Sorrow" in str(e), str(e))

    # a stand-in game: the whole round trip
    fake = {"ACVE": FakeGame(1), "A2CE": FakeGame(2)}
    romtiles.game = lambda code: fake[code]
    romtiles.have = lambda code: True
    rec = {"game": "ACVE", "sector": 0, "room": 0, "layer": 0, "part": "layer", "scale": 1}
    meta = tilesets.import_rom("romA", rec, "solid")
    ok("import_rom keeps the recipe with the picture's sha256", meta["rom"]["sha256"] == romtiles.picture_sha(fake["ACVE"].pic)
       and meta["tiles"] == 12, meta["tiles"])   # (11 coloured + the empty tile 0)
    ok("list_all names it as a ROM tileset", [t.get("rom") for t in tilesets.list_all()] == [romtiles.label(meta["rom"])])
    scaled = tilesets.import_rom("romB", dict(rec, game="A2CE", scale=2))
    ok("scale 2 doubles the picture", scaled["source"]["width"] == 128)
    p = level()
    w, h = int(p["width"]), int(p["height"])
    fg = np.frombuffer(base64.b64decode(p["fg"]), "<u4").copy()
    p["tilesets"] = list(p["tilesets"]) + ["custom:romA", "custom:romB"]
    na, nb = len(p["tilesets"]) - 1, len(p["tilesets"])
    cells = [5 * w + 3 + k for k in range(6)]
    for k, c in enumerate(cells):
        fg[c] = (na if k % 2 else nb) << 24 | (1 + k)
    p["fg"] = base64.b64encode(fg.tobytes()).decode()
    p["far_rom"] = dict(rec, game="A2CE", sha256=romtiles.picture_sha(fake["A2CE"].pic))
    p["far_fit"] = "tile"
    r = build_package.build(p, install=False, out_dir=os.path.join(scratch, "b"))
    info_path = os.path.join(r["path"], romtiles.PACKAGE_FILE)
    ok("the package holds romtiles.json", os.path.exists(info_path))
    info = romtiles.read_info(open(info_path, "rb").read())
    ok("… naming both games and the six cells", romtiles.games_of(info) == ["A2CE", "ACVE"]
       and int((info["fg"] != 0).sum()) == 6 and info["bg"] is None)
    arc = [os.path.join(r["path"], "data", "arc", f) for f in os.listdir(os.path.join(r["path"], "data", "arc")) if f.endswith("_fg.arc")][0]
    built = layer_pic(arc)
    y, x = divmod(cells[0], w)
    ok("the built layer shows the ROM tile", built[y * 16:(y + 1) * 16, x * 16:(x + 1) * 16, 3].all())
    far = os.path.join(r["path"], "data", "stage", r["stage"] + "_far.dds")
    built_far = dds.decode(open(far, "rb").read())
    ok("the far background is drawn from the ROM", built_far[:, :, :3].any())

    hdr = os.path.join(r["path"], r["content_id"] + ".header")
    pack = os.path.join(scratch, "rom.hodchapter")
    man = {"title": "zz", "titles": {}, "author": "", "preferred_chapter": 0, "package": 31, "stage": r["stage"],
           "map": r["stage"].replace("stage", "map", 1), "music": [], "editor_id": "zzromtiles", "music_packs": [],
           "needs_hodmods": r["needs_hodmods"], "made_with": version.made_with(version.EDITOR, level_format=8)}
    chapterpack.export_package(r["path"], hdr, pack, man)
    m = chapterpack.read_manifest(pack)
    ok("the .hodchapter is format 12 and names the ROMs", m["format"] == chapterpack.FORMAT_ROM_TILES == 12 and
       [g["game"] for g in m["needs_roms"]] == ["A2CE", "ACVE"], (m["format"], m.get("needs_roms")))
    with zipfile.ZipFile(pack) as z:
        rel = os.path.relpath(arc, r["path"]).replace("\\", "/")
        packed = np.array(dds.decode(read_arc(z.read("package/" + rel))[0][1]))
        packed_far = dds.decode(z.read("package/data/stage/%s_far.dds" % r["stage"]))
    ok("the pack's layer has no ROM art (those cells see-through)",
       all(not packed[(c // w) * 16:(c // w + 1) * 16, (c % w) * 16:(c % w + 1) * 16].any() for c in cells))
    mask = np.ones((h, w), bool)
    mask.flat[cells] = False
    ok("… and every other cell as built", (packed.reshape(h, 16, w, 16, 4).transpose(0, 2, 1, 3, 4)[mask] ==
                                           built.reshape(h, 16, w, 16, 4).transpose(0, 2, 1, 3, 4)[mask]).all())
    ok("the pack's far background is black", not packed_far[:, :, :3].any())

    content, headers = os.path.join(scratch, "content"), os.path.join(scratch, "headers")
    inst = chapterpack.install(pack, content, headers, 40, 40)
    got = layer_pic(os.path.join(inst["folder"], "data", "arc", "stage40_00_fg.arc"))
    ok("installing draws the ROM tiles again: the same picture as built", (got == built).all())
    got_far = dds.decode(open(os.path.join(inst["folder"], "data", "stage", "stage40_00_far.dds"), "rb").read())
    ok("… and the same far background", (got_far == built_far).all())
    fake["ACVE"] = FakeGame(9)   # (another release or a changed ROM: another picture)
    refused("a ROM that makes another picture: install refused", lambda: chapterpack.install(pack, content, headers, 41, 41),
            "another picture")
    fake["ACVE"] = FakeGame(1)
    romtiles.have = lambda code: code != "ACVE"
    refused("no ROM: install refused, naming the ROM", lambda: chapterpack.install(pack, content, headers, 41, 41),
            "Dawn of Sorrow")
    romtiles.have = lambda code: True

    # share packs: the recipe only
    sharepack.PROJECTS = os.path.join(scratch, "projects")
    sharepack.ASSETS = os.path.join(sharepack.PROJECTS, "assets")
    sharepack.MUSIC = os.path.join(sharepack.PROJECTS, "music")
    os.makedirs(sharepack.ASSETS)
    json.dump(p, open(os.path.join(sharepack.PROJECTS, p["name"] + ".json"), "w"))
    zp = sharepack.export(p["name"], os.path.join(scratch, "lvl.hodlevel.zip"))
    if True:
        with zipfile.ZipFile(zp) as z:
            names = z.namelist()
        ok("the share pack carries the ROM tileset's recipe, not its picture",
           "tilesets/romA/tileset.json" in names and "tilesets/romA/tiles.png" not in names, names)
        shutil.rmtree(tilesets.ROOT)
        res = sharepack.import_pack(open(zp, "rb").read())
        ok("importing it draws the tiles from this PC's ROM",
           os.path.exists(tilesets.path("romA", "tiles.png")) and not os.path.exists(tilesets.path("romA", tilesets.ROM_PLACEHOLDER)),
           res)
        shutil.rmtree(tilesets.ROOT)
        romtiles.game = lambda code: (_ for _ in ()).throw(romtiles.RomTilesError("this needs your own Dawn of Sorrow ROM"))
        res = sharepack.import_pack(open(zp, "rb").read())
        ok("without the ROM: a see-through stand-in and a note", os.path.exists(tilesets.path("romA", tilesets.ROM_PLACEHOLDER))
           and any("romA" in s for s in json.dumps(res).split('"')), res)
        refused("… which a build refuses until it is rebuilt", lambda: build_package.build(p, install=False, out_dir=os.path.join(scratch, "c")),
                "Rebuild")
        romtiles.game = lambda code: fake[code]
        tilesets.rebuild_rom("romA")
        ok("Rebuild draws it once the ROM is there", not os.path.exists(tilesets.path("romA", tilesets.ROM_PLACEHOLDER)))

    # the player's own ROMs: every room draws
    roms = {"ACVE": os.environ.get("ROMTILES_DOS"), "A2CE": os.environ.get("ROMTILES_AOS")}
    try:
        mine = json.load(open(real_sources, encoding="utf-8"))
    except (OSError, ValueError):
        mine = {}
    for code in roms:
        roms[code] = roms[code] or mine.get(code)
    import importlib
    importlib.reload(romtiles)   # (a fresh module: the stand-ins above gone; tilesets imports it by name each time)
    romtiles.SOURCES = os.path.join(scratch, "rom_sources.json")
    for code, path in roms.items():
        if not path or not os.path.isfile(path):
            print("(no %s ROM: its real-ROM checks skipped)" % code)
            continue
        ok("%s: the ROM is remembered" % code, romtiles.add_source(path) == code)
        rooms = romtiles.rooms(code)
        bad = []
        for rm in rooms:
            for ly in rm["layers"]:
                for part in romtiles.PARTS:
                    try:
                        pic = romtiles.render({"game": code, "sector": rm["sector"], "room": rm["room"],
                                               "layer": ly["layer"], "part": part}, check=False)
                        if part == "layer" and pic.shape[:2] != (ly["h"], ly["w"]):
                            bad.append((rm["sector"], rm["room"], ly["layer"], "size"))
                    except romtiles.RomTilesError as e:
                        bad.append((rm["sector"], rm["room"], ly["layer"], str(e)))
        ok("%s: all %d listed rooms draw, every layer both ways" % (code, len(rooms)), len(rooms) > 300 and not bad, bad[:3])
        rm = rooms[len(rooms) // 2]
        rr = {"game": code, "sector": rm["sector"], "room": rm["room"], "layer": rm["layers"][0]["layer"], "part": "tiles"}
        a = romtiles.picture_sha(romtiles.render(rr, check=False))
        romtiles._OPEN.clear()
        ok("%s: the same picture every time" % code, a == romtiles.picture_sha(romtiles.render(rr, check=False)))
        # (the servers draw from many threads at once: a DS game reads through one file handle and caches pages)
        import threading
        romtiles._OPEN.clear()
        picks = [dict(rr, room=x["room"], sector=x["sector"], layer=x["layers"][0]["layer"])
                 for x in rooms[::max(1, len(rooms) // 12)][:12]]
        want = [romtiles.picture_sha(romtiles.render(x, check=False)) for x in picks]
        romtiles._OPEN.clear()
        got = {}

        def draw(i):
            got[i] = romtiles.picture_sha(romtiles.render(picks[i % len(picks)], check=False))
        ths = [threading.Thread(target=draw, args=(i,)) for i in range(len(picks) * 3)]
        [th.start() for th in ths]
        [th.join() for th in ths]
        ok("%s: drawing from many threads at once makes the same pictures" % code,
           all(got.get(i) == want[i % len(picks)] for i in range(len(ths))))
        t = tilesets.import_rom("real" + code, rr)
        tilesets.rebuild_rom("real" + code)
        ok("%s: a tileset imported and rebuilt" % code, t["tiles"] > 1)
    zz = os.path.join(scratch, "not_a_rom.gba")
    open(zz, "wb").write(b"\0" * 4096)
    refused("a file that isn't a ROM is refused", lambda: romtiles.add_source(zz))
finally:
    romtiles.SOURCES, tilesets.ROOT = real_sources, real_tiles
    shutil.rmtree(scratch, ignore_errors=True)

for what, good, detail in out:
    print(("PASS " if good else "FAIL ") + what + ("" if good or not detail else "  (%s)" % (detail,)))
failed = [o for o in out if not o[1]]
print("%d/%d passed" % (len(out) - len(failed), len(out)))
sys.exit(1 if failed else 0)
