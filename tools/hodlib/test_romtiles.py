"""ROM tiles (hodlib/romtiles.py) outside the game: recipes are checked; a level painted with ROM tiles and a ROM far
background builds, its .hodchapter carries the recipe and no ROM art (those cells see-through, the far background
black), and installing it draws the same pictures again; a share pack carries only the tileset's recipe and the
importer draws it (or keeps it see-through with a note when that PC has no ROM). Builds into a scratch folder.

Synthetic: a stand-in game (no ROM needed). With the player's ROMs (env ROMTILES_DOS=<Dawn of Sorrow USA .nds>,
ROMTILES_AOS=<Aria of Sorrow USA .gba>, or the tools' rom_sources.json): every room of both games draws, and the
round trip runs on real tiles.
  .venv/Scripts/python.exe tools/hodlib/test_romtiles.py"""
import base64
import hashlib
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
from hodlib import build_package, chapterpack, dds, gamelinks, romtiles, sharepack, stagefp, tilesets, version  # noqa: E402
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


class FakeGame(romtiles._Game):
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

    # a level over 512 cells a side, drawn as pictures all the same: its far background as large as the screen, stripped and drawn again
    from PIL import Image
    wide = os.path.join(scratch, "wide")
    os.makedirs(os.path.join(wide, "data", "stage"))
    winfo = romtiles.package_info({"far_rom": p["far_rom"], "far_fit": "tile"}, {"fg": np.zeros(600 * 40, "<u4")}, 600, 40, None)
    open(os.path.join(wide, romtiles.PACKAGE_FILE), "w", encoding="utf-8").write(json.dumps(winfo))
    wfar = os.path.join(wide, "data", "stage", "stage31_01_far.dds")
    open(wfar, "wb").write(dds.encode_dxt1(build_package.far_from_image(Image.fromarray(romtiles.render(p["far_rom"]), "RGBA"), *build_package.far_size(600, 40), pixel_art=True)))
    first = open(wfar, "rb").read()
    black = romtiles.stripped_files(wide)["data/stage/stage31_01_far.dds"]
    ok("600 x 40 cells: the export's far background is black, 1920 x 1080", not dds.decode(black)[:, :, :3].any() and dds.decode(black).shape[:2] == (1080, 1920))
    open(wfar, "wb").write(black)
    romtiles.finalize_package(wide)
    ok("… and drawn again from the ROM as it was built", open(wfar, "rb").read() == first)

    # its pixels are picked one by one: the same picture as the whole layer scaled by Pillow and then cut or set side by side
    rng, wrong = np.random.default_rng(5), []
    for sw, sh, lw, lh in ((1, 1, 64, 48), (48, 7, 352, 176), (7, 90, 333, 160), (128, 84, 352, 352), (300, 20, 160, 272), (5, 200, 97, 40)):
        im = Image.fromarray(rng.integers(0, 256, (sh, sw, 3), np.uint8), "RGB")
        s = max(lw / sw, lh / sh)
        big = im.resize((round(sw * s), round(sh * s)), Image.NEAREST)
        x, y = (big.width - lw) // 2, (big.height - lh) // 2
        tile = np.asarray(im.resize((max(1, round(sw * lh / sh)), lh), Image.NEAREST))
        for fit, want in (("cover", np.asarray(big)[y:y + lh, x:x + lw]), ("tile", np.tile(tile, (1, lw // tile.shape[1] + 1, 1))[:, :lw])):
            got = build_package.far_from_image(im, lw, lh, fit, pixel_art=True)
            if got.shape != (lh, lw, 4) or got.dtype != np.uint8 or not (got[:, :, :3] == want).all() or not (got[:, :, 3] == 255).all():
                wrong.append((sw, sh, lw, lh, fit))
    ok("a far background from a ROM is the layer scaled by the nearest pixel, in both ways to fill the level", not wrong, wrong)

    hdr = os.path.join(r["path"], r["content_id"] + ".header")
    pack = os.path.join(scratch, "rom.hodchapter")
    man = {"title": "zz", "titles": {}, "author": "", "preferred_chapter": 0, "package": 31, "stage": r["stage"],
           "map": r["stage"].replace("stage", "map", 1), "music": [], "editor_id": "zzromtiles", "music_packs": [],
           "needs_hodmods": r["needs_hodmods"], "made_with": version.made_with(version.EDITOR, level_format=8)}
    chapterpack.export_package(r["path"], hdr, pack, man)
    m = chapterpack.read_manifest(pack)
    ok("the .hodchapter is at least format 12 (19: its other tiles are links) and names the ROMs", m["format"] == chapterpack.FORMAT_LINKS and
       [g["game"] for g in m["needs_roms"]] == ["A2CE", "ACVE"], (m["format"], m.get("needs_roms")))
    with zipfile.ZipFile(pack) as z:
        rel = os.path.relpath(arc, r["path"]).replace("\\", "/")
        packed = np.array(dds.decode(read_arc(gamelinks.file_of(z, rel))[0][1]))
        packed_far = dds.decode(gamelinks.file_of(z, "data/stage/%s_far.dds" % r["stage"]))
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
    inst2 = chapterpack.install(pack, os.path.join(scratch, "content2"), headers, 45, 30)
    ok("the same chapter under another package number: one fingerprint (B-tools-stagefp-install-names)",
       stagefp.folder_fingerprint(inst["folder"]) == stagefp.folder_fingerprint(inst2["folder"]) is not None)
    fake["ACVE"] = FakeGame(9)   # (another release or a changed ROM: another picture)
    refused("a ROM that makes another picture: install refused", lambda: chapterpack.install(pack, content, headers, 41, 41),
            "another picture")
    fake["ACVE"] = FakeGame(1)
    romtiles.have = lambda code: code != "ACVE"
    refused("no ROM: install refused, naming the ROM", lambda: chapterpack.install(pack, content, headers, 41, 41),
            "Dawn of Sorrow")
    romtiles.have = lambda code: True

    # a level built as tile maps (OpenHoD, tilemap.py): the ROM tiles go into the .tmap files, not arc pictures
    from hodlib import tilemap
    W = H = 352
    tp = dict(p, name="zz_romtiles_tmap", id="zzromtilestmap", stage="stage31_96", width=W, height=H)
    for key, dt, old in (("fg", "<u4", fg), ("bg", "<u4", np.frombuffer(base64.b64decode(p["bg"]), "<u4")),
                         ("hit", "<u2", np.frombuffer(base64.b64decode(p["hit"]), "<u2"))):
        big = np.zeros((H, W), dt)
        big[:h, :w] = np.asarray(old, dt).reshape(h, w)
        tp[key] = base64.b64encode(big.tobytes()).decode()
    real_target = tilemap.openhod_target
    try:
        tilemap.openhod_target = lambda: True
        tr = build_package.build(dict(tp), install=False, out_dir=os.path.join(scratch, "t"))
        tinfo = romtiles.read_info(open(os.path.join(tr["path"], romtiles.PACKAGE_FILE), "rb").read())
        ok("a tiled level builds with ROM tiles: romtiles.json is version 2, tiled, the six cells",
           tinfo["tiled"] and int((tinfo["fg"] != 0).sum()) == 6 and (tinfo["w"], tinfo["h"]) == (W, H))
        tfile = os.path.join(tr["path"], "data", "arc", tr["stage"] + "_fg.tmap")
        built_tmap = open(tfile, "rb").read()
        built_img = tilemap.render(built_tmap)
        cy, cx = divmod(cells[0], w)
        ok("the built tile map shows the ROM tile", built_img[cy * 16:(cy + 1) * 16, cx * 16:(cx + 1) * 16, 3].all())
        thdr = os.path.join(tr["path"], tr["content_id"] + ".header")
        tpack = os.path.join(scratch, "tiled.hodchapter")
        chapterpack.export_package(tr["path"], thdr, tpack, dict(man, stage=tr["stage"], map=tr["stage"].replace("stage", "map", 1),
                                                                 needs_hodmods=tr["needs_hodmods"]))
        with zipfile.ZipFile(tpack) as z:
            packed_tmap = gamelinks.file_of(z, "data/arc/%s_fg.tmap" % tr["stage"])
        pimg = tilemap.render(packed_tmap)
        keep = np.ones((H, W), bool)
        keep.flat[[(c // w) * W + c % w for c in cells]] = False
        view = lambda a: a.reshape(H, 16, W, 16, 4).transpose(0, 2, 1, 3, 4)   # noqa: E731
        ok("the pack's tile map has no ROM art and every other cell as built",
           not view(pimg)[~keep].any() and (view(pimg)[keep] == view(built_img)[keep]).all())
        ok("… its tile list dropped the ROM tiles", tilemap.read_tmap(packed_tmap)[2].shape[0] < tilemap.read_tmap(built_tmap)[2].shape[0])
        tcontent = os.path.join(scratch, "tcontent")
        ti = chapterpack.install(tpack, tcontent, os.path.join(scratch, "theaders"), 42, 42)
        tpath = os.path.join(ti["folder"], "data", "arc", "stage42_00_fg.tmap")
        inst_tmap = open(tpath, "rb").read()
        ok("installing writes the ROM tiles into the .tmap: the same picture as built",
           (tilemap.render(inst_tmap) == built_img).all())
        ok("… each distinct tile once", len({t.tobytes() for t in tilemap.read_tmap(inst_tmap)[2]}) == tilemap.read_tmap(inst_tmap)[2].shape[0])
        romtiles.finalize_package(ti["folder"])   # (again over the installed folder: nothing changes)
        ok("a second finalize leaves the .tmap byte for byte the same", open(tpath, "rb").read() == inst_tmap)
        ti2 = chapterpack.install(tpack, tcontent, os.path.join(scratch, "theaders"), 43, 43)
        ok("a second install is identical", open(os.path.join(ti2["folder"], "data", "arc", "stage43_00_fg.tmap"), "rb").read() == inst_tmap)
        ok("… and has the same fingerprint", stagefp.folder_fingerprint(ti["folder"]) == stagefp.folder_fingerprint(ti2["folder"]) is not None)
        tfar = dds.decode(open(os.path.join(ti["folder"], "data", "stage", "stage42_00_far.dds"), "rb").read())
        ok("a tiled level's ROM far background is drawn on install as in a stock level",
           (tfar == dds.decode(open(os.path.join(tr["path"], "data", "stage", tr["stage"] + "_far.dds"), "rb").read())).all())
        ok("the layer arcs stay placeholders", os.path.getsize(os.path.join(ti["folder"], "data", "arc", "stage42_00_fg.arc")) < 8192)
        # (too many different tiles for the fork's reader: refused cleanly)
        saved_max = tilemap.MAX_TILES
        tilemap.MAX_TILES = 3
        refused("more tiles than the fork reads: install refused", lambda: chapterpack.install(tpack, tcontent, os.path.join(scratch, "theaders"), 44, 44),
                "at most 3")
        tilemap.MAX_TILES = saved_max
    finally:
        tilemap.openhod_target = real_target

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

    # a level whose tileset is gone, or is another picture under that name (folders deleted or moved by hand): the editor says so when it
    # opens the level, nothing wrong is exported or built, and the level stays. Through the editor's own server.
    sys.path.insert(0, os.path.join(ROOT, "tools", "editor"))
    import threading
    import urllib.error
    import urllib.request
    import server

    class Mended(FakeGame):
        """Its picture was drawn wrong before: other tiles, and more of them."""
        def picture(self, s, r, li, part):
            pic = self.pic.copy()
            if self.before:
                pic = pic[::-1].copy()
                pic[0:16, 0:8] = 77
            return pic if r == 0 else pic[:, ::-1].copy()
    fake["A2CE"] = Mended(3)
    server.PROJECTS = sharepack.PROJECTS
    web = server.Server(("127.0.0.1", 0), server.Handler)
    threading.Thread(target=web.serve_forever, daemon=True).start()

    def ask(url, body=None):
        q = urllib.request.Request("http://127.0.0.1:%d%s" % (web.server_address[1], url), None if body is None else json.dumps(body).encode(),
                                   {"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(q) as a:
                return json.loads(a.read())
        except urllib.error.HTTPError as e:
            return json.loads(e.read())
    again = {"game": "A2CE", "sector": 0, "room": 0, "layer": 0, "part": "tiles", "scale": 1}
    lvl = level()
    at = np.frombuffer(base64.b64decode(lvl["fg"]), "<u4").copy()
    lvl.update(name="zz_tiles", id="zztiles", tilesets=list(lvl["tilesets"]) + ["custom:romOld"])
    for k in range(6):
        at[5 * w + 3 + k] = len(lvl["tilesets"]) << 24 | (1 + k)
    lvl["fg"] = base64.b64encode(at.tobytes()).decode()
    home, there = os.path.join(sharepack.PROJECTS, "zz_tiles.json"), tilesets.path("romOld")

    def wrong(what, level_, *words):
        """The level says it when it opens, can't be exported or built, and keeps its tiles; saved again it still says it."""
        got = ask("/api/project?name=zz_tiles")
        said = " ".join(got.get("_rom_notes") or [])
        ok(what + ": said on opening, with what to do", all(x in said for x in words), said)
        ok(what + ": the level is as it was", got.get("fg") == level_["fg"] and got.get("tilesets") == level_["tilesets"])
        got.pop("_rom_notes", None)
        refused(what + ": not built", lambda: build_package.build(got, install=False, out_dir=os.path.join(scratch, "w")), words[0])
        ask("/api/project?name=zz_tiles&from=zz_tiles", got)
        r_ = ask("/api/share/export", {"name": "zz_tiles"})
        ok(what + ": not exported, the same words", words[0] in str(r_.get("error")), r_)
        ok(what + ": saved and opened again it still says so", words[0] in " ".join(ask("/api/project?name=zz_tiles").get("_rom_notes") or []))
        return got

    def right(what, exported=True):
        got = ask("/api/project?name=zz_tiles")
        ok(what + ": nothing is said", got.get("_rom_notes") == [], got.get("_rom_notes"))
        if exported:
            ask("/api/project?name=zz_tiles&from=zz_tiles", got)
            ok(what + ": it is exported", ask("/api/share/export", {"name": "zz_tiles"}).get("ok") is True)
    sharepack.EXPORTS = os.path.join(scratch, "exports")
    fake["A2CE"].before = True
    tilesets.import_rom("romOld", again)
    fake["A2CE"].before = False
    json.dump(lvl, open(home, "w"))   # (saved by older tools: it has no note of its pictures)
    shutil.copytree(there, os.path.join(scratch, "backup"))
    right("an old level", False)
    shutil.rmtree(there)
    wrong("its tileset deleted", lvl, "The tileset romOld is not on this PC", "bring the folder tilesets/romOld")
    json.dump(lvl, open(home, "w"))
    ok("the room is imported again under that name", ask("/api/tileset/import_rom", {"name": "romOld", "recipe": again}).get("ok") is True)
    wrong("deleted and imported again", lvl, "The tileset romOld is not the one this level was painted with", "bring the folder tilesets/romOld")
    shutil.rmtree(there)
    shutil.copytree(os.path.join(scratch, "backup"), there)
    right("the old folder brought back")
    # a level painted with today's tiles; then its folder is gone, and the message's own advice mends it
    shutil.rmtree(there)
    ask("/api/tileset/import_rom", {"name": "romOld", "recipe": again})
    json.dump(dict(lvl, rom_tilesets={"custom:romOld": tilesets.load_meta("romOld")["rom"]}), open(home, "w"))
    right("a level with today's tiles")
    ok("a saved level notes its pictures", json.load(open(home))["rom_tilesets"] == {"custom:romOld": tilesets.load_meta("romOld")["rom"]})
    shutil.rmtree(there)
    wrong("today's tileset deleted", lvl, "The tileset romOld is not on this PC", "again under that name")
    ask("/api/tileset/import_rom", {"name": "romOld", "recipe": again})
    right("the room imported again as told")
    # the level file brought to a PC where that name is another room
    shutil.rmtree(there)
    ask("/api/tileset/import_rom", {"name": "romOld", "recipe": dict(again, room=1)})
    got = wrong("a level file from another PC", lvl, "The tileset romOld is not the one", "bring the folder")
    json.dump(dict(got, fg=base64.b64encode(np.where(at >> 24 == len(lvl["tilesets"]), 0, at).astype("<u4").tobytes()).decode()), open(home, "w"))
    right("those tiles painted over")
    ask("/api/project?name=zz_tiles&from=zz_tiles", ask("/api/project?name=zz_tiles"))
    json.dump(dict(json.load(open(home)), fg=lvl["fg"]), open(home, "w"))
    right("then painted with the tileset that is there now")
    # another copy of the game is linked since: an old level's tileset is not taken for a mended one
    json.dump(lvl, open(home, "w"))
    keep, fake["A2CE"] = fake["A2CE"], Mended(9)
    right("another ROM linked", False)
    fake["A2CE"] = keep
    # someone else's file with nonsense in the note
    json.dump(dict(lvl, rom_tilesets={"custom:romOld": {"game": []}}), open(home, "w"))
    shutil.rmtree(there)
    ok("nonsense in the note: the level opens", ask("/api/project?name=zz_tiles").get("fg") == lvl["fg"])
    os.makedirs(there)
    open(os.path.join(there, "tileset.json"), "w").write("{")
    json.dump(got, open(home, "w"))
    said = " ".join(ask("/api/project?name=zz_tiles").get("_rom_notes") or [])
    ok("a damaged tileset: its folder is asked for", "bring the folder" in said and "again under that name" not in said, said)
    # a share pack brings its tileset along, under a free name
    shutil.rmtree(there)
    ask("/api/tileset/import_rom", {"name": "romOld", "recipe": again})
    json.dump(lvl, open(home, "w"))
    ask("/api/project?name=zz_tiles&from=zz_tiles", lvl)
    zp = sharepack.export("zz_tiles", os.path.join(scratch, "zz.hodlevel.zip"))
    shutil.rmtree(there)
    ask("/api/tileset/import_rom", {"name": "romOld", "recipe": dict(again, room=1)})
    name2 = sharepack.import_pack(open(zp, "rb").read())["project"]
    got = ask("/api/project?name=" + name2)
    ok("sent with Share it opens right beside a tileset of that name", got.get("_rom_notes") == [] and got["tilesets"][-1] == "custom:romOld_2"
       and got["rom_tilesets"]["custom:romOld_2"] == tilesets.load_meta("romOld_2")["rom"], (got.get("tilesets"), got.get("_rom_notes")))
    web.shutdown()
    web.server_close()

    # the player's own ROMs: every room draws
    roms = {"ACVE": os.environ.get("ROMTILES_DOS"), "A2CE": os.environ.get("ROMTILES_AOS"),
            "YR9E": os.environ.get("ROMTILES_OOE"), "AAME": os.environ.get("ROMTILES_COTM")}
    try:
        mine = json.load(open(real_sources, encoding="utf-8"))
    except (OSError, ValueError):
        mine = {}
    here = {"ACVE": "Castlevania - Dawn of Sorrow (USA).zip", "A2CE": "Castlevania - Aria of Sorrow (USA).zip",
            "YR9E": "Castlevania - Order of Ecclesia (USA) (En,Fr).zip", "AAME": "Castlevania - Circle of the Moon (USA).zip"}   # (beside the checkout)
    # each game: rooms listed, pictures (each layer both ways), and the sha256 over all pictures' sha256. A level keeps its pictures' sha256
    # and refuses another: a change here breaks levels people made already, so what is drawn never changes once released.
    settled = {"ACVE": (354, 1910, "d9737156478ea91d96f4db828368b35d5f7575fa9d3c7a2f6657eb6883213bc8"),
               "A2CE": (342, 1802, "66bedafa898f9fb1fb77856c667930c0821ca7f799ae34e1fc6eb87f54d86d40"),
               "YR9E": (479, 3014, "e7c74fd0fedd6d84465bacf9103d071d7763dd9bf79c83d8d6874cfc2aaacd7f"),
               "AAME": (257, 930, "ae0b616cc3ac850166b99474950690cc6b4d25667a80937cfb68e947282545ab")}
    # (what the versions 0.8.0 to 0.10.1 drew, which levels made with them keep)
    was = {"ACVE": "12328a1d7c7e8795f269f2ff9eca2fcf020ad237058f9d7b50d7e08df96b49cc",
           "A2CE": "a78e2ed6cd0f5a15c1a07b982d738f8cafef9f3547b6e29189ee6a629951a0a4"}
    for code in roms:
        roms[code] = roms[code] or mine.get(code) or os.path.join(ROOT, here[code])
    import importlib
    importlib.reload(romtiles)   # (a fresh module: the stand-ins above gone; tilesets imports it by name each time)
    romtiles.SOURCES = os.path.join(scratch, "rom_sources.json")
    for code, path in roms.items():
        if not path or not os.path.isfile(path):
            print("(no %s ROM: its real-ROM checks skipped)" % code)
            continue
        ok("%s: the ROM is remembered" % code, romtiles.add_source(path) == code)
        rooms = romtiles.rooms(code)
        bad, count, every, before = [], 0, hashlib.sha256(), hashlib.sha256()
        for rm in rooms:
            for ly in rm["layers"]:
                for part in romtiles.PARTS:
                    try:
                        pic = romtiles.render({"game": code, "sector": rm["sector"], "room": rm["room"],
                                               "layer": ly["layer"], "part": part}, check=False)
                        count += 1
                        every.update(romtiles.picture_sha(pic).encode())
                        if part == "layer" and pic.shape[:2] != (ly["h"], ly["w"]):
                            bad.append((rm["sector"], rm["room"], ly["layer"], "size"))
                    except romtiles.RomTilesError as e:
                        bad.append((rm["sector"], rm["room"], ly["layer"], str(e)))
        ok("%s: all %d listed rooms draw, every layer both ways" % (code, len(rooms)), len(rooms) > 250 and not bad, bad[:3])
        ok("%s: the pictures are the ones levels were made with" % code, (len(rooms), count, every.hexdigest()) == settled[code], (len(rooms), count, every.hexdigest()))
        if code in was:
            for rm in rooms:
                for ly in rm["layers"]:
                    for part in romtiles.PARTS:
                        before.update(romtiles.picture_sha(romtiles.game(code).picture_before(rm["sector"], rm["room"], ly["layer"], part)).encode())
            ok("%s: every picture of 0.8.0 to 0.10.1 is still known" % code, before.hexdigest() == was[code], before.hexdigest())
        if code in ("A2CE", "ACVE"):   # (levels made while these were drawn wrong still build, with the tiles they were made with)
            at = {"A2CE": (0, 0, 2), "ACVE": (9, 26, 1)}[code]
            for part, scale in (("tiles", 1), ("layer", 2)):
                rr = {"game": code, "sector": at[0], "room": at[1], "layer": at[2], "part": part, "scale": scale}
                old = romtiles.game(code).picture_before(*at, part).repeat(scale, 0).repeat(scale, 1)
                new = romtiles.render(rr, check=False)
                ok("%s: a level from before the mend gets its own picture (%s)" % (code, part), not np.array_equal(old, new)
                   and np.array_equal(old, romtiles.render(dict(rr, sha256=romtiles.picture_sha(old))))
                   and np.array_equal(new, romtiles.render(dict(rr, sha256=romtiles.picture_sha(new))))
                   and np.array_equal(old, romtiles.render(dict(rr, sha256=romtiles.picture_sha(old)), check=False)))
            refused("%s: any other picture is refused" % code, lambda: romtiles.render(dict(rr, sha256="0" * 64)), "another picture")
        if code == "AAME":
            for part in romtiles.PARTS:
                try:
                    romtiles.render({"game": code, "sector": 9, "room": 13, "layer": 1, "part": part}, check=False)
                    said = "drawn"
                except romtiles.RomTilesError as e:
                    said = str(e)
                ok("AAME: a layer that is left out is refused (%s)" % part, "not offered" in said, said)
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
