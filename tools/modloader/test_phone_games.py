"""Mods and levels made from the player's own copies of other games, in the phone's Mod Loader (phone_games.py, phone_content.py, hodlib/scratch/
ownrom.py): the archive the app carries in a made-up app folder, beside the PC's own way with the same files. What both make has to be the same, byte
for byte. Nothing of the player's is written, and no picture or sound of a game is kept.

  .venv/Scripts/python.exe -I tools/modloader/test_phone_games.py [--only unit|levels|care|foes|MOD[,MOD...]] [--files DIR] [--pc GAME-FOLDER] [--tree TREE --kit KIT]

--files: the folder with the player's games (the main checkout). A mod whose game isn't there is skipped. --tree, --kit: as test_phone_characters.py;
without them the mods with a character of their own (Nathan, Rusty) get their files, but aren't started. Without --only the parts run two at a time."""
import argparse
import concurrent.futures
import difflib
import glob
import hashlib
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import time
import types
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.dirname(HERE), HERE]   # tools first: "modloader" is the package
import test_phone as T  # noqa: E402
import test_phone_content as C  # noqa: E402
import phone_tools  # noqa: E402

check = T.check
SOTN, COTM = "*Symphony of the Night (USA)*.chd", "*Circle of the Moon (USA)*.zip"
MODS = {"cotm-enemies": COTM, "nathan": COTM, "glyphs": "*Order of Ecclesia (USA)*.zip", "rusty": "work/pc98_rusty/*/*/*.hdi",
        "familiars": SOTN}   # (Dana's five, and the player's file)
OWN_CHARACTER = ("nathan", "rusty")
GROUPS = (("unit", "levels"), ("care", "foes"), ("glyphs", "cotm-enemies"), ("nathan",), ("rusty",), ("familiars",))
TABLES = {"familiars", "nathan"}   # (these change files of the game itself: their start has a table of them)
LACKS = ("_hashlib", "_ssl", "_bz2", "_zstd", "_sqlite3")   # (what the app's Python doesn't have: android_app.py PYTHON_LEAVE)
LOOP = "import sys\nfor _m in %r:\n    sys.modules[_m] = None\n" % (LACKS,)
# ("FULL": the device says it has this much space left; "BREAK": the next file's record can't be written, as on a full one)
PHONE = """import json, os, sys
sys.path[:0] = [os.path.dirname(sys.argv[1]), sys.argv[1]]
from hodlib import buildtarget
_host = buildtarget.host
buildtarget.host = lambda *a: _host("android", "x86_64")
import phone
def patch(what, value):
    import collections, errno, shutil
    from hodlib import resources
    if what == "FULL":
        real = getattr(shutil, "real_usage", shutil.disk_usage)
        shutil.real_usage = real
        shutil.disk_usage = (lambda p: collections.namedtuple("u", "total used free")(1 << 40, 0, int(value))) if int(value) else real
    else:
        real = resources._write_json
        def broken(*a):
            resources._write_json = real
            raise OSError(errno.ENOSPC, "No space left on device")
        resources._write_json = broken
    return json.dumps({"ok": True, "text": ""})
for line in sys.stdin:
    line = json.loads(line)
    print("ANSWER " + (patch(*line[1:]) if line[1] in ("FULL", "BREAK") else phone.run(*line)), flush=True)
"""
PC = """import json, os, sys, time
tools, exe, mid, dump = sys.argv[1:5]
sys.path[:0] = [tools, os.path.join(tools, "modloader")]
from modloader import modloader as ml
p = ml.HODMODS.patch_of(mid)
sid = p.m["resources"]["sources"][0]["id"]
r = ml.resources_api("extract", {"id": mid, "source": sid, "path": dump})
while True:
    s = ml.resources_api("status", {"id": mid})
    if not s["job"] or s["job"]["state"] != "running":
        break
    time.sleep(0.2)
print("JOB", json.dumps(s["job"]))
with open(os.path.join(ml.DATA, "hodmods.json"), "w") as f:
    json.dump({mid: {"enabled": True}}, f)
bad, cfg = [], ml.config()
until = time.time() + 400
while time.time() < until:
    bad = []
    ml.hodmod_packages_sync(cfg, bad)
    if not [b for b in bad if b in ml._PKG_BUILDING]:
        break
    time.sleep(1)
print("BAD", json.dumps([str(b) for b in bad]))
if not bad:
    ml.start_setup(cfg)   # (what Start does before the game itself, which is never started here)
print("STATE", json.dumps([m["reason"] for m in ml.HODMODS.list(cfg) if m["id"] == mid]))
"""


# A level's author on a PC with the five games: a level drawn as pictures, one as tile maps and one more, each with tiles of two games and a far background.
AUTHOR = """import base64, json, os, sys
tools, out, *files = sys.argv[1:]
sys.path[:0] = [tools, os.path.join(tools, "modloader")]
import numpy as np
from hodlib import build_package, chapterpack, romtiles, tilemap, tilesets, version
romtiles.SOURCES, tilesets.ROOT = os.path.join(out, "library", "rom_sources.json"), os.path.join(out, "tilesets")
os.makedirs(os.path.join(out, "library"))
def recipe(code, part, at):
    rooms = [(r, l["layer"] if isinstance(l, dict) and "layer" in l else n) for r in romtiles.rooms(code) for n, l in enumerate(r["layers"])]
    for r, layer in rooms[at:] if isinstance(at, int) else [x for x in rooms if (x[0]["sector"], x[0]["room"], x[1]) == at]:
        rec = {"game": code, "sector": r["sector"], "room": r["room"], "layer": layer, "part": part, "scale": 1}
        try:
            pic = romtiles.render(rec, check=False)
        except romtiles.RomTilesError:
            continue
        if pic[:, :, :3].any() and pic.shape[0] >= 64:
            return dict(rec, sha256=romtiles.picture_sha(pic))
with open(os.path.join(os.path.dirname(tools), "projects", "test_level.json"), encoding="utf-8") as f:
    base = json.load(f)
w, h = int(base["width"]), int(base["height"])
have = set()
for f in files:
    have.add(romtiles.add_source(f))
def level(name, uuid, games, far, wide, old=False, at=3):   # (at: which room, or how many layers to pass over)
    if not have.issuperset(games + [far]):
        return
    romtiles._Game.before = old   # (old: Aria's tiles as the tools drew them before 29 Dec 2026, jumbled)
    p = dict(base, package=31, chapter=31, stage="stage31_9%d" % len(name), name=name, id=name.replace(" ", ""), tilesets=list(base["tilesets"]))
    fg, cells = np.frombuffer(base64.b64decode(p["fg"]), "<u4").copy(), []
    for n, code in enumerate(games):
        tilesets.import_rom(p["id"] + code[:3], {k: v for k, v in recipe(code, "tiles", at).items() if k != "sha256"}, "solid")
        p["tilesets"].append("custom:" + p["id"] + code[:3])
        for k in range(12):
            fg[(5 + n) * w + 3 + k] = len(p["tilesets"]) << 24 | (1 + k)
    p["fg"], p["far_rom"], p["far_fit"] = base64.b64encode(fg.tobytes()).decode(), recipe(far, "layer", 2 if at == 3 else at), "tile"
    if wide:
        for key, dt in (("fg", "<u4"), ("bg", "<u4"), ("hit", "<u2")):
            big = np.zeros((352, 352), dt)
            big[:h, :w] = np.frombuffer(base64.b64decode(p[key]), dt).reshape(h, w)
            p[key] = base64.b64encode(big.tobytes()).decode()
        p["width"] = p["height"] = 352
        tilemap.openhod_target = lambda: True
    r = build_package.build(p, install=False, out_dir=os.path.join(out, p["id"]))
    pack = os.path.join(out, p["id"] + ".hodchapter")
    chapterpack.export_package(r["path"], os.path.join(r["path"], r["content_id"] + ".header"), pack, {"title": name, "titles": {"en": name}, "author": "me", "uuid": uuid,
        "preferred_chapter": 0, "package": 31, "stage": r["stage"], "map": r["stage"].replace("stage", "map", 1), "music": [], "editor_id": p["id"], "music_packs": [],
        "needs_hodmods": [], "made_with": version.made_with(version.EDITOR, level_format=8)})
    man = chapterpack.read_manifest(pack)
    print("LEVEL", json.dumps({"title": name, "pack": pack, "games": [g["game"] for g in man["needs_roms"]]}), flush=True)
level("Pictures", "0c0f0000-0000-4000-8000-000000000101", ["A2CE", "ACVE"], "OOS-J2ME", False)
level("Tile maps", "0c0f0000-0000-4000-8000-000000000102", ["ACVE", "A2CE"], "A2CE", True)
level("Two more games", "0c0f0000-0000-4000-8000-000000000103", ["YR9E", "AAME"], "AAME", False)
level("Old pictures", "0c0f0000-0000-4000-8000-000000000104", ["A2CE"], "A2CE", False, True)
level("Old tile maps", "0c0f0000-0000-4000-8000-000000000105", ["A2CE"], "A2CE", True, True)
level("Old Dawn room", "0c0f0000-0000-4000-8000-000000000106", ["ACVE"], "ACVE", False, True, (9, 26, 1))   # (the room with four holes)
"""
# An author's two mods with an enemy imported from the ROM (the second takes a file of the ROM for itself, too), and three levels: one with the first
# mod's, one with the second's, one that has the enemy itself.
FOES = """import json, os, sys, zipfile
tools, out, rom, key = sys.argv[1:]
sys.path[:0] = [tools, os.path.join(tools, "modloader")]
from hodlib import build_package, chapterpack, cotmkit, customenemies as ce, enemyimport, enemylib, hodmod2, mod2check, version
from hodlib.scratch import ownrom
at = lambda *p: os.path.join(out, *p)
ownrom.DATA_DIR, ce.ADDED_MODS_DIR, ce.MOD_ENEMY_STORE, ce.BUILTIN_MODS_DIR = at("store"), at("added"), at("kits"), at("builtin")
ce.mod_turned_on = lambda mod: True
for d in ("store", "added", "kits", "builtin"):
    os.makedirs(at(d))
(_key, eid, _path, _left), = enemyimport.import_to(rom, [key], at("enemies"))
enemylib.LIB = at("enemies", "library")
ownrom.take_table(ownrom.table(key.split(":")[0]), rom)
e = enemylib.load(eid)
with open(enemylib.export_pack(eid, at("exp")), "rb") as f:
    files = {"files/bones.hodenemy": f.read()}
man = {"format": "hodmod", "format_version": 2, "uuid": "0c0f0000-0000-4000-8000-000000000200", "id": "rom-foes", "version": 1, "title": "Rom foes",
       "enemies": [{"id": "bones", "uuid": "0c0f0000-0000-4000-8000-000000000201", "body": "own", "file": "files/bones.hodenemy", "name": "Bones"}]}
with open(os.path.join(tools, "modloader", "dana", "glyphs", "hodmod.json"), encoding="utf-8") as f:
    res = json.load(f)["resources"]
one = res["files"][0]
(src,), (acc,) = res["sources"], res["sources"][0]["accept"]
more = dict(man, uuid="0c0f0000-0000-4000-8000-000000000210", id="rom-more", title="Rom more", enemies=[dict(man["enemies"][0], uuid="0c0f0000-0000-4000-8000-000000000211")],
            resources={"sources": [dict(src, accept=[dict(acc, files={one["get"]["path"]: one["sha256"]})])], "files": [one]})
for m in (man, more):
    for path in (at(m["id"] + ".hodmod"), at("added", m["id"] + ".hodmod")):
        with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr("hodmod.json", json.dumps(m))
            for n, b in files.items():
                z.writestr(n, b)
    p = mod2check.shim(hodmod2.parse(m, set(files)))
    cotmkit.build_kit(None, lambda n: None, 1, ce.MOD_ENEMY_STORE, cotmkit.spec_of(p, names=cotmkit.pick_names(p)), files)
with open(os.path.join(os.path.dirname(tools), "projects", "test_level.json"), encoding="utf-8") as f:
    base = json.load(f)
own = dict(enemylib.to_level(e)[0], id="foe", name="Bones")
for name, uuid, foe in (("From the mod", "0c0f0000-0000-4000-8000-000000000202", {"id": "foe", "base": "mod:rom-foes/bones", "name": "Bones", "desc": "", "bestiary": True}),
                        ("From the second", "0c0f0000-0000-4000-8000-000000000204", {"id": "foe", "base": "mod:rom-more/bones", "name": "Bones", "desc": "", "bestiary": True}),
                        ("Its own", "0c0f0000-0000-4000-8000-000000000203", own)):
    one = [dict(base["normal"]["enemies"][0], name="@foe")]
    lv = dict(base, package=31, chapter=31, stage="stage31_9%d" % len(name), name=name, id=name.replace(" ", ""), custom_enemies=[foe], normal=dict(base["normal"], enemies=one), hard=dict(base["hard"], enemies=one))
    r = build_package.build(lv, install=False, out_dir=at(lv["id"]))
    pack = at(lv["id"] + ".hodchapter")
    chapterpack.export_package(r["path"], os.path.join(r["path"], r["content_id"] + ".header"), pack, {"title": name, "titles": {"en": name}, "author": "me", "uuid": uuid,
        "preferred_chapter": 0, "package": 31, "stage": r["stage"], "map": r["stage"].replace("stage", "map", 1), "music": [], "editor_id": lv["id"], "music_packs": [],
        "needs_hodmods": [], "made_with": version.made_with(version.EDITOR, level_format=8)})
    m = chapterpack.read_manifest(pack)
    print("LEVEL", json.dumps({"title": name, "pack": pack, "rom": len(m["needs_rom"]), "bases": m["custom_enemy_bases"]}), flush=True)
"""
# And as a PC with these games linked installs one, under the numbers the phone gave it. old: with the tools from before Aria's tiles were mended.
INSTALL = """import os, sys
tools, out, pack, package, chapter, old = sys.argv[1:7]
sys.path[:0] = [tools, os.path.join(tools, "modloader")]
from hodlib import chapterpack, romtiles
romtiles.SOURCES = os.path.join(out, "library", "rom_sources.json")
if old:
    romtiles._Game.before = True
print("FOLDER", chapterpack.install(pack, os.path.join(out, "content" + old), os.path.join(out, "headers" + old), int(package), int(chapter))["folder"])
"""


def sha(path):
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def tree(top, where):
    """{path below where: sha256}, the path in small letters."""
    base = os.path.join(top, where)
    return {os.path.relpath(p, base).replace(os.sep, "/").lower(): sha(p) for p in glob.glob(os.path.join(glob.escape(base), "**"), recursive=True) if os.path.isfile(p)}


def made(data, content, mid):
    """{name: sha256} of everything the mod's making left: its recipes' files, and its package without what each system's own build puts there."""
    out = {}
    for d in glob.glob(os.path.join(glob.escape(os.path.join(data, "hodmods")), mid + "-RESOURCES-*")):
        for name, h in tree(d, "raw").items():
            out["raw/" + name] = h
        for name, h in tree(d, "out").items():
            if not name.endswith("index.json"):   # (when it was made)
                out["out/" + name] = h
    for name, h in tree(data, "built").items():
        if name.endswith("redirects.txt"):   # (which file stands for which: with the folder of each system)
            with open(os.path.join(data, "built", *name.split("/")), encoding="utf-8") as f:
                text = f.read()
            h = re.sub(r"(?m)^(root \w+) .*$|built/[0-9a-f]{16}/", lambda m: m[1] or "built/", text.replace("\\", "/").replace(os.path.realpath(data).replace("\\", "/"), "").replace(data.replace("\\", "/"), ""))
        out["built/" + name.split("/", 1)[1]] = h   # (its first folder is named by the mod and the game build)
    for d in glob.glob(os.path.join(glob.escape(os.path.join(content, T.DLC, "00000002")), "HoDGameMod_*")):
        for name, h in tree(d, "").items():
            if name != "mod.json":   # (its time)
                out["package/" + name] = h
    return out


# ---------------------------------------------------------------------- without anybody's game
def iso(files, volume="SLUS_00067"):
    """A made-up disc with these files in its root folder, 2048 bytes a sector."""
    root, at, body = bytearray(), 20, bytearray()

    def record(name, lba, size, folder=False):
        n = 33 + len(name) + (len(name) % 2 == 0)
        r = bytearray(n)
        r[0], r[25], r[32] = n, 2 if folder else 0, len(name)
        struct.pack_into("<I", r, 2, lba), struct.pack_into("<I", r, 10, size)
        r[33:33 + len(name)] = name
        return bytes(r)
    root += record(b"\0", 18, 2048, True) + record(b"\1", 18, 2048, True)
    for name, data in files.items():
        root += record(name.encode() + b";1", at, len(data))
        body += data.ljust((len(data) + 2047) // 2048 * 2048, b"\0")
        at += (len(data) + 2047) // 2048
    pvd = bytearray(2048)
    pvd[:7], pvd[40:72] = b"\x01CD001\x01", volume.encode().ljust(32)
    pvd[156:156 + 34] = record(b"\0", 18, 2048, True)
    return bytes(16 * 2048) + bytes(pvd) + bytes(2048) + bytes(root).ljust(2048, b"\0") + bytes(2048) + bytes(body)


def refusal(fn):
    try:
        fn()
        return ""
    except ValueError as e:
        return str(e)


def unit(tmp):
    import phone
    import phone_games
    from hodlib import resources
    from hodlib.scratch import ownrom as O

    def never(*sources):
        return phone._never({"patch": types.SimpleNamespace(m={"resources": {"sources": list(sources)}}), "builtin": False})
    for kind in O.KEPT_KINDS:
        check(never({"id": "a", "label": "a game", "kind": kind}) is None, "%s: this app can take it" % kind)
    for kind in ("dxlib-game", "png-game", "pc-game", "inti-game"):
        check(never({"id": "a", "label": "a game", "kind": kind}) == phone_games.FOLDER % "a game", "%s: said why not" % kind)
    check(never({"id": "a", "label": "x", "kind": "pc-game", "required": False}) is None and never("nonsense", {"id": "a", "kind": "gba-rom"}) is None, "only what a mod can't do without")
    for label, name in (("Castlevania: Circle of the Moon (USA) ROM", "Castlevania: Circle of the Moon (USA)"), ("Castlevania: Symphony of the Night (USA) disc", "Castlevania: Symphony of the Night (USA)"),
                        ("Rusty (PC-98) hard-disk image", "Rusty (PC-98)")):
        check(O.game_name(label) == name, "in a sentence: your own copy of %s" % O.game_name(label))
    O.KEPT, given = os.path.join(tmp, "roms"), os.path.join(tmp, "given")
    os.makedirs(given)
    disc = {"SLUS_000.67": b"the program" * 300, "DRA.BIN": b"sprites" * 900}

    def need(files, sid="sotn"):
        spec = resources.parse({"sources": [{"id": sid, "label": "Castlevania: Symphony of the Night (USA) disc", "kind": "ps1-disc", "accept": [
            {"id": "usa", "label": "USA", "volume_id": "SLUS_00067", "files": {"SLUS_000.67": hashlib.sha256(disc["SLUS_000.67"]).hexdigest()}}]}],
            "files": [{"name": "raw/sotn/" + n, "from": sid, "get": {"path": n}, "sha256": hashlib.sha256(b).hexdigest()} for n, b in files.items()], "make": []})
        return O.source_need(spec, spec["sources"][0])

    def give(data, name="chosen-0.bin"):
        with open(os.path.join(given, name), "wb") as f:
            f.write(data)
        return os.path.join(given, name)
    n = need(disc)
    check(O.kept_for(n) is None, "no disc kept yet")
    for data, name, words, what in ((b'FILE "Castlevania.bin" BINARY\r\n', "chosen-0.cue", ".bin file beside it", "a .cue alone"), (b"nothing" * 999, "chosen-0.bin", "not your copy of", "no disc"),
                                    (iso(disc, "SLPM_86023"), "chosen-0.bin", "another game or edition", "the Japanese disc"), (iso(dict(disc, **{"DRA.BIN": b"translated" * 600})), "chosen-0.bin", "changed, translated or damaged", "a changed disc")):
        said = refusal(lambda: O.keep([n], give(data, name)))
        check(words in said and "Symphony of the Night (USA)" in said and "chosen" not in said and not os.listdir(O.KEPT), "%s: refused, nothing stays: %s" % (what, said))
    check(O.keep([n], give(iso(disc))) == "SLUS_00067" and os.listdir(O.KEPT) == ["SLUS_00067.rom"], "the disc is kept under its own name")
    check(O.kept_for(n) == O.kept_path("SLUS_00067") and O.kept_for(need({"DRA.BIN": disc["DRA.BIN"]}, "other")), "one copy does for two mods")
    check(O.kept_for(need({"DRA.BIN": b"another"}, "third")) is None, "and not for one that takes something else")
    check("disc image" not in refusal(lambda: O.keep([n], give(iso(dict(disc, **{"DRA.BIN": b"x"}))))) and O.kept_for(n), "a wrong file later: the copy stays")
    O.drop_kept("SLUS_00067")
    # a mod that names its game by a hash alone, with no code (as a PC takes it too)
    rom = bytearray(b"NES\x1a\x01\x00" + bytes(10) + bytes(range(256)) * 64)
    spec = resources.parse({"sources": [{"id": "own", "label": "A home-made game ROM", "kind": "nes-rom", "accept": [{"id": "one", "sha256": hashlib.sha256(rom[16:]).hexdigest()}]}],
                            "files": [{"name": "raw/own/a.bin", "from": "own", "get": {"offset": 16, "size": 32}, "sha256": hashlib.sha256(rom[32:64]).hexdigest()}], "make": []})
    bare = O.source_need(spec, spec["sources"][0])
    check(not O.kept_for(bare) and O.keep([bare], give(bytes(rom), "chosen-0.nes")).startswith("GAME-") and O.kept_for(bare) and len(O.kept_roms()) == 1, "a game without a code is kept and found again: %s" % list(O.kept_roms()))
    O.drop_kept(list(O.kept_roms())[0])
    with zipfile.ZipFile(os.path.join(given, "chosen-0.zip"), "w") as z:
        z.writestr("Castlevania.cue", 'FILE "Castlevania.bin" BINARY\n')
        z.writestr("Castlevania.bin", iso(disc))
    O.keep([n], os.path.join(given, "chosen-0.zip"))
    check(O.kept_for(n) and os.listdir(O.KEPT) == ["SLUS_00067.rom"], "out of a zip with its .cue")
    said = refusal(lambda: O.keep([n], os.path.join(given, "chosen-0.zip"), cancel=lambda: True))
    check(said == "stopped" and O.kept_for(n) and len(os.listdir(O.KEPT)) == 1, "stopped while it is unpacked: as before")
    O.drop_kept("SLUS_00067")
    check(O.kept_for(n) is None and not os.listdir(O.KEPT), "removed")
    O.KEPT = None


# ---------------------------------------------------------------------- the app beside the PC
def all_dlc(app, dlc):
    shutil.rmtree(os.path.join(app, "OpenHoD", T.DLC), ignore_errors=True)
    shutil.copytree(os.path.join(dlc, T.DLC), os.path.join(app, "OpenHoD", T.DLC))


class Place:
    """The app's folder, its tools and what the PC's side needs, made once for a part of the test."""

    def __init__(self, tmp, a):
        self.tmp, self.a = tmp, a
        self.tools, self.app = os.path.join(tmp, "tools_unpacked"), os.path.join(tmp, "app")
        phone_tools.make(os.path.join(tmp, "tools.zip"))
        with zipfile.ZipFile(os.path.join(tmp, "tools.zip")) as z:
            z.extractall(self.tools)
        T.BIG = ()
        self.real, self.app = self.app, os.path.join(tmp, "user0")   # (Android has two names for the app's folder, too: the app gives us this one, the game takes the other)
        os.makedirs(self.real)
        if os.name == "nt":
            import _winapi
            _winapi.CreateJunction(self.real, self.app)
        else:
            os.symlink(self.real, self.app)
        T.app_folder(self.app, a.game, None, os.path.join(a.pc, "openhod.json"))
        all_dlc(self.app, a.dlc)
        if a.kit:
            self.kit()
        self.cache = os.path.join(tmp, "cache")
        os.makedirs(self.cache)
        T.LOOP = LOOP + (PHONE if a.kit else PHONE.replace("import phone\n", "import phone\nphone.KIT[0] = True\n"))   # (else no phone could have the two characters)

    def kit(self):
        a = self.a
        with open(os.path.join(a.tree, "out", "build", "android-arm64-release", "build.ninja"), encoding="utf-8") as f:
            sdk = re.search(r'"([^"]+)/android-arm64/lib/librexbase\.so"', f.read())[1]
        ndk = os.path.join(a.toolchain, "android-ndk-r30", "toolchains", "llvm", "prebuilt", "windows-x86_64")
        clang, lib = os.path.join(a.toolchain, "clang+llvm-22.1.8-x86_64-pc-windows-msvc", "bin"), os.path.join(self.tmp, "lib")
        os.makedirs(lib)
        for path in glob.glob(os.path.join(glob.escape(os.path.join(sdk, "android-arm64", "lib")), "*.so")) + [os.path.join(ndk, "sysroot", "usr", "lib", "aarch64-linux-android", "libc++_shared.so")]:
            shutil.copy2(path, lib)
        shutil.copytree(a.kit, os.path.join(self.tools, "kit"), ignore=shutil.ignore_patterns("programs"))
        with open(os.path.join(self.tools, "app.json"), "w", encoding="utf-8") as f:
            json.dump({"lib": lib, "programs": {"rexglue": [os.path.join(sdk, "win-amd64", "bin", "rexglue.exe")], "clang": [os.path.join(clang, "clang++.exe")],
                                                "ld": [os.path.join(clang, "ld.lld.exe")], "hodxex": [os.path.join(T.main_checkout(), "tools", "bin", "hodxex.exe")]}}, f)

    def pc(self, mid, dump):
        """The PC's own way, in folders of its own. -> (data folder, content folder, what it said)"""
        top = os.path.join(self.tmp, "pc_" + mid)
        game, content, data = (os.path.join(top, n) for n in ("game", "content", "data"))
        # (beside the content folder, where the PC's tools find it; more names of the app's own copies)
        shutil.copytree(os.path.join(self.app, "assets"), os.path.join(top, "game-data"), copy_function=os.link)
        shutil.copytree(self.a.pc, game, ignore=lambda d, names: [n for n in names if d == self.a.pc and n not in ("OpenHoD.exe", "openhod.json", "modules", "player_modules") and not n.startswith("rex")])
        os.makedirs(content), os.makedirs(data)
        shutil.copytree(os.path.join(self.a.dlc, T.DLC), os.path.join(content, T.DLC))
        with open(os.path.join(top, "paths.json"), "w", encoding="utf-8") as f:
            json.dump({"exe": os.path.join(game, "OpenHoD.exe"), "game_data": os.path.join(top, "game-data"), "content_root": content}, f)
        with open(os.path.join(data, "config.json"), "w", encoding="utf-8") as f:
            json.dump({"exe": os.path.join(game, "OpenHoD.exe"), "content_root": content}, f)
        r = subprocess.run([sys.executable, "-I", "-c", PC, os.path.dirname(HERE), os.path.join(game, "OpenHoD.exe"), mid, dump], capture_output=True, text=True, encoding="utf-8",
                           env=dict(os.environ, HOD_PATHS_JSON=os.path.join(top, "paths.json"), HOD_LOADER_DATA=data, HOD_TEST_GAME_LIBRARY=data))
        return data, content, r.stdout[-1500:] + r.stderr[-1500:]


def levels(tmp, a):
    """Levels with tiles and far backgrounds of other games."""
    games = {"A2CE": "*Aria of Sorrow (USA)*.zip", "ACVE": "*Dawn of Sorrow (USA)*.zip", "OOS-J2ME": "*Order-of-Shadows*.jar"}
    more = {"YR9E": "*Order of Ecclesia (USA)*.zip", "AAME": "*Circle of the Moon (USA)*.zip"}   # (the level "Two more games" only)
    found = {c: sorted(glob.glob(os.path.join(glob.escape(a.files), p))) for c, p in dict(games, **more).items()}
    two = all(found[c] for c in more)
    if not two:
        print("skip: tiles of Order of Ecclesia and Circle of the Moon, which are not both here")
    if not all(found[c] for c in games):
        print("skip: Aria of Sorrow, Dawn of Sorrow and Order of Shadows are not all here")
        return
    out = os.path.join(tmp, "author")
    os.makedirs(out)
    with open(os.path.join(out, "paths.json"), "w", encoding="utf-8") as f:
        json.dump({"exe": os.path.join(a.pc, "OpenHoD.exe"), "game_data": a.game, "content_root": a.dlc}, f)

    def pc(script, *args):
        return subprocess.run([sys.executable, "-I", "-c", script, os.path.dirname(HERE), out, *map(str, args)], capture_output=True, text=True, encoding="utf-8",
                              env=dict(os.environ, HOD_PATHS_JSON=os.path.join(out, "paths.json"), HOD_LOADER_DATA=os.path.join(out, "library"), HOD_TEST_GAME_LIBRARY=os.path.join(out, "library")))
    r = pc(AUTHOR, *[found[c][0] for c in found if found[c] and (two or c in games)])
    made_ = [json.loads(line[6:]) for line in r.stdout.splitlines() if line.startswith("LEVEL ")]
    check(len(made_) == 5 + two, "the author's %d levels" % (5 + two) + ("" if len(made_) == 5 + two else ": " + r.stderr[-1500:]))
    if len(made_) != 5 + two:
        return
    place = Place(tmp, a)
    at, phone = C.App(place.app), T.Phone(place.app, place.tools, python=("-I",))
    try:
        for lv in made_:
            r = phone("add_many", at.copies(lv["pack"]))
            row = at.row(lv["title"])
            check(r["ok"] and row and not row["on"] and row["rom"] and not row["problem"] and "your own copy of" in r["text"], "%s needs %s: it waits on the list: %s" % (lv["title"], lv["games"], r["text"]))

        def choose(title, path):
            copy = os.path.join(place.cache, "chosen-0" + os.path.splitext(path)[1])
            shutil.copy(path, copy)
            return phone("take_rom", json.dumps({"id": at.row(title)["id"], "path": copy}))
        r = choose("Pictures", found["ACVE"][0])
        check(not r["ok"] and "not your copy of Castlevania: Aria of Sorrow (USA)" in r["text"] and not at.shown("roms"), "another game than the one it asks for: %s" % r["text"])
        with zipfile.ZipFile(found["A2CE"][0]) as z:
            rom = bytearray(z.read(z.namelist()[0]))
        for n in range(0x100000, len(rom), 0x1000):
            rom[n] ^= 0xFF
        changed = os.path.join(tmp, "changed.gba")
        with open(changed, "wb") as f:
            f.write(rom)
        r = choose("Pictures", changed)
        check(not r["ok"] and "changed, translated or damaged" in r["text"] and not at.shown("roms"), "a changed ROM: %s" % r["text"])
        r = choose("Pictures", found["A2CE"][0])
        check(r["ok"] and not at.row("Pictures")["on"] and at.row("Pictures")["rom"] and at.row("Tile maps")["rom"], "one of its games: it asks for the next one: %s" % r["text"])
        r = choose("Pictures", found["ACVE"][0])
        check(r["ok"] and at.row("Tile maps")["on"] and not at.row("Pictures")["on"], "the other level has all it needs and goes in: %s" % r["text"])
        r = choose("Pictures", found["OOS-J2ME"][0])
        check(r["ok"] and at.row("Pictures")["on"] and [g["game"] for g in at.shown("roms")] == sorted(games) and all("(" in g["name"] for g in at.shown("roms")), "with the third one it is in the game too: %s" % r["text"])
        if two:
            choose("Two more games", found["AAME"][0])
            r = choose("Two more games", found["YR9E"][0])
            check(r["ok"] and at.row("Two more games")["on"], "tiles of Order of Ecclesia and Circle of the Moon: %s" % r["text"])
        for lv in made_:
            for package in at.folders():
                got = tree(os.path.join(at.packages, package), "")
                with open(os.path.join(at.packages, package, "mod.json"), encoding="utf-8") as f:
                    if json.load(f)["title"] != lv["title"]:
                        continue
                number = next(int(m[1]) for n in got for m in [re.fullmatch(r"000info/package(\d+)\.dat", n)] if m)
                got.pop("mod.json")   # (where the file lay, and when)
                for old in ("", "-old") if lv["title"].startswith("Old") else ("",):
                    r = pc(INSTALL, lv["pack"], number, at.row(lv["title"])["chapter"], old)
                    want = tree(r.stdout.split("FOLDER ", 1)[1].strip(), "") if "FOLDER " in r.stdout else {"mod.json": r.stderr[-900:]}
                    want.pop("mod.json")
                    differ = sorted(n for n in set(want) | set(got) if want.get(n) != got.get(n))
                    check(len(want) > 8 and not differ, "%s: %d files, the same to the byte as a PC installs it%s%s" % (lv["title"], len(want), " with the tools it was made with" if old else "",
                                                                                                                 ": %s %s" % (differ[:6], r.stderr[-900:]) if differ else ""))
        r = phone("prepare")
        check(r["ok"], "the game can start with all of them: %s" % r["text"])
        r = phone("drop_rom", "A2CE")
        check(r["ok"] and at.row("Pictures")["on"] and at.row("Tile maps")["on"] and not any(x["rom"] for x in at.shown()), "a copy is removed: the levels stay in the game")
        phone("take_out", at.row("Tile maps")["id"])
        check(at.row("Tile maps")["rom"] and "Aria" in at.row("Tile maps")["rom"], "taken out: it needs the copy again")
        r = phone("put_in", at.row("Tile maps")["id"])
        check(not r["ok"] and "Aria of Sorrow (USA): choose that file first" in r["text"], "and says so: %s" % r["text"])
    finally:
        phone.close()
    if T.FAILS:
        with open(phone.log, encoding="utf-8", errors="replace") as f:
            print(f.read()[-5000:])


def foes(tmp, a):
    """A level whose enemy comes from a mod and is drawn from the player's ROM: it asks for the copy as one that has the enemy itself does."""
    found = [sorted(glob.glob(os.path.join(glob.escape(a.files), p))) for p in ("*Order of Ecclesia (USA)*.zip", COTM)]
    if not all(found):
        print("skip: Order of Ecclesia and Circle of the Moon are not both here")
        return
    out, roms = os.path.join(tmp, "author"), []
    os.makedirs(out)
    for (path, *_), ext in zip(found, (".nds", ".gba")):
        with zipfile.ZipFile(path) as z, open(os.path.join(tmp, "game" + ext), "wb") as f:
            f.write(z.read(next(n for n in z.namelist() if n.lower().endswith(ext))))
        roms.append(f.name)
    with open(os.path.join(out, "paths.json"), "w", encoding="utf-8") as f:
        json.dump({"exe": os.path.join(a.pc, "OpenHoD.exe"), "game_data": a.game, "content_root": a.dlc}, f)
    r = subprocess.run([sys.executable, "-I", "-c", FOES, os.path.dirname(HERE), out, roms[0], "ooe:skeleton"], capture_output=True, text=True, encoding="utf-8",
                       env=dict(os.environ, HOD_PATHS_JSON=os.path.join(out, "paths.json"), HOD_LOADER_DATA=os.path.join(out, "store"), HOD_TEST_GAME_LIBRARY=os.path.join(out, "store")))
    lv = {x["title"]: x for x in (json.loads(line[6:]) for line in r.stdout.splitlines() if line.startswith("LEVEL "))}
    check(len(lv) == 3 and not lv["From the mod"]["rom"] and lv["Its own"]["rom"] == 1, "an author's mods and levels: one with a mod's enemy doesn't name the ROM itself%s" % ("" if len(lv) == 3 else ": " + r.stderr[-1500:]))
    if len(lv) != 3:
        return
    second = lv.pop("From the second")
    place, game = Place(tmp, a), "Castlevania: Order of Ecclesia (USA)"
    at, phone = C.App(place.app), T.Phone(place.app, place.tools, python=("-I",))

    def choose(path, **asked):
        copy = os.path.join(place.cache, "chosen-0" + os.path.splitext(path)[1])
        shutil.copy(path, copy)
        return phone("take_rom", json.dumps(dict(asked, path=copy)))

    def asks():
        with open(os.path.join(place.app, "modloader", "own_games.json"), encoding="utf-8") as f:
            return json.load(f).get("rom-foes")
    try:
        r = phone("add_many", at.copies(lv["From the mod"]["pack"]))
        check(not r["ok"] and "isn't here" in r["text"] and "Rom foes" in r["text"] and not at.row("From the mod"), "without the mod the level is refused, and the mod is named: %s" % r["text"])
        r, text = phone("add", os.path.join(out, "rom-foes.hodmod")), "Levels with its enemy Bones need your own copy of %s." % game
        need = asks()
        check(r["ok"] and text in r["text"] and need and need["text"] == text and need["name"] == game and need["required"] is False and need["here"] is False, "the mod says what its enemy needs when it is added, and asks for it: %s" % r["text"])
        phone.turn(**{"rom_foes": True})
        r = phone("prepare")
        check(r["ok"] and asks() == need, "it can be on without the copy, and asks on: %s" % r["text"])
        r = phone("add_many", at.copies(lv["From the mod"]["pack"], lv["Its own"]["pack"]))
        both = [at.row(t) for t in ("From the mod", "Its own")]
        check(r["ok"] and all(b and not b["on"] and b["rom"] == game and not b["problem"] for b in both) and "choose that file under Chapters" in r["text"], "both levels wait on the list and ask for the same copy: %s" % r["text"])
        r = phone("put_in", both[0]["id"])
        check(not r["ok"] and "choose that file first" in r["text"], "put in before: %s" % r["text"])
        r = choose(roms[1], id=both[0]["id"])
        check(not r["ok"] and not at.shown("roms") and at.row("From the mod")["rom"] == game, "another game at the level: %s" % r["text"])
        r = choose(roms[1], mod="rom-foes", source=need["source"])
        check(not r["ok"] and not at.shown("roms") and asks() == need, "another game at the mod: %s" % r["text"])
        r = choose(roms[0], id=both[0]["id"])
        check(r["ok"] and all(at.row(t)["on"] and not at.row(t)["rom"] and not at.row(t)["problem"] for t in lv) and [x["name"] for x in at.shown("roms")] == [game], "the copy chosen at the level with the mod's enemy: both go in: %s" % r["text"])
        r = phone("prepare")
        check(r["ok"] and asks() is None, "the mod asks for nothing any more: %s" % r["text"])
        # the levels out and the copy gone: they ask again, and the mod's button does for both
        for t in lv:
            phone("take_out", at.row(t)["id"])
        check(phone("drop_rom", at.shown("roms")[0]["game"])["ok"] and all(at.row(t)["rom"] == game for t in lv), "the copy removed: both ask again")
        phone("prepare")
        check(asks() == need, "... and the mod does")
        r = choose(roms[0], mod="rom-foes", source=need["source"])
        check(r["ok"] and "Rom foes has your copy of %s now." % game in r["text"] and at.shown("roms") and not any(at.row(t)["rom"] or at.row(t)["on"] for t in lv), "the copy chosen at the mod; levels the player took out stay out: %s" % r["text"])
        r = choose(roms[0], mod="rom-foes", source=need["source"])
        check(r["ok"] and "has that file now" in r["text"], "asked for again: %s" % r["text"])
        r = phone("put_in", at.row("From the mod")["id"])
        check(r["ok"] and at.row("From the mod")["on"], "and it goes in: %s" % r["text"])
        phone("drop_rom", at.shown("roms")[0]["game"])
        check(at.row("From the mod")["on"] and not at.row("From the mod")["rom"] and not at.row("From the mod")["problem"] and phone("prepare")["ok"], "in the game it needs the copy no more")
        # a mod that takes files of its own from the same game: they are made before the level goes in
        phone("add", os.path.join(out, "rom-more.hodmod"))
        r = phone("add_many", at.copies(second["pack"]))
        row = at.row("From the second")
        check(r["ok"] and row and not row["on"] and row["rom"] == game, "a level with an enemy of a mod that needs files itself waits: %s" % r["text"])
        r = choose(roms[0], id=row["id"])
        row = at.row("From the second")
        check(r["ok"] and row["on"] and not row["rom"] and "Rom more has its files now" in r["text"] and "Make its files" not in r["text"], "the copy chosen at the level: the mod gets its files, then the level goes in: %s" % r["text"])
        phone("take_out", row["id"]), phone("drop_rom", at.shown("roms")[0]["game"])
        check(at.row("From the second")["rom"] == game, "out, and the copy gone: it asks again")
        phone("remove", "rom-more")
        check(not at.row("From the second")["rom"], "its mod removed: it asks for no copy that would not do")
    finally:
        phone.close()
        if T.FAILS:
            with open(phone.log, encoding="utf-8") as f:
                print(f.read()[-4000:])


def rows(app):
    with open(os.path.join(app, "modloader", "own_games.json"), encoding="utf-8") as f:
        return json.load(f)


def mods(tmp, a, wanted):
    place = Place(tmp, a)
    app, data = place.app, os.path.join(place.app, "modloader")
    phone = T.Phone(app, place.tools, python=("-I",))
    try:
        phone("list")
        first = rows(app)
        check(set(first) == set(MODS) and all(r["required"] and not r["here"] for r in first.values()), "all six ask for their game: %s" % sorted({r["name"] for r in first.values()}))
        for mid in wanted:
            found = sorted(glob.glob(os.path.join(glob.escape(a.files), MODS[mid])))
            if not found:
                print("skip: no %s here" % MODS[mid])
                continue
            one(place, phone, mid, found[0], data)
    finally:
        phone.close()
    if T.FAILS:
        with open(phone.log, encoding="utf-8", errors="replace") as f:
            print(f.read()[-5000:])


def named_as_the_game(place, data, mid):
    """What the start gives to the game names the app's folder as the game does (fork src/hod/files.cpp PathWithin compares it as text)."""
    with open(os.path.join(data, "start.json"), encoding="utf-8") as f:
        env = json.load(f)["env"]
    real, alias = os.path.realpath(place.app), os.path.abspath(place.app)
    wrong = [k for k, v in env.items() if alias.lower() in str(v).lower()]
    roots, table = {}, env.get("HOD_REDIRECTS")
    if table:
        with open(table, encoding="utf-8") as f:
            text = f.read()
        roots = dict(re.findall(r"(?m)^root (\w+) (.*)$", text))
        wrong += ["redirects.txt"] * (alias.lower() in text.lower())
        wrong += [k for k, v in {"game": os.path.join(real, "assets"), "content": os.path.join(real, "OpenHoD")}.items() if k in roots and not roots[k].lower().startswith(v.lower())]
    check(mid not in TABLES or "game" in roots, "its start has a table of the game's files that it changes" if mid in TABLES else "no such table is asked of it")
    check(real.lower() != alias.lower() and not wrong, "the game's own name for the app's folder everywhere%s%s" % (" (its table of changed files: %s)" % sorted(roots) if roots else "", ": NOT in %s" % wrong if wrong else ""))


def one(place, phone, mid, dump, data):
    app, asked = place.app, rows(place.app).get(mid)
    print("---- %s, from %s" % (mid, os.path.basename(dump)), flush=True)
    was = {m["id"]: m for m in phone("list") and phone.ours}[mid]
    if asked and not asked["here"]:
        check(was["problem"] and "your own copy of " + asked["name"] in was["problem"], "it says what it needs: %s" % was["problem"])
        copy = os.path.join(place.cache, "chosen-0" + os.path.splitext(dump)[1])
        shutil.copy(dump, copy)
        r = phone("take_rom", json.dumps({"mod": mid, "source": asked["source"], "path": copy}))
        check(r["ok"] and "has its files now" in r["text"] and not os.listdir(place.cache), "the file is chosen, and the mod has its files: %s" % r["text"])
    check(mid not in rows(app), "it asks for nothing more")
    with open(os.path.join(data, "hodmods.json"), "w") as f:
        json.dump({mid: {"enabled": True}}, f)
    can = bool(place.a.kit) or mid not in OWN_CHARACTER
    if can:
        r = phone("prepare")
        check(r["ok"] and r["text"].startswith("Ready: 1 mod"), "it is on and the game can start: %s" % r["text"])
        named_as_the_game(place, data, mid)
    here = made(data, os.path.join(app, "OpenHoD"), mid)
    pc_data, pc_content, said = place.pc(mid, dump)
    there = made(pc_data, pc_content, mid)
    own = [n for n in set(here) | set(there) if n.endswith(".dll") or n.startswith("package/hodmods/hodfork/")]   # (a character's program part: built by each system for itself)
    keep = [n for n in sorted(set(here) & set(there)) if n not in own]
    other = [n for n in keep if here[n] != there[n]]
    # (without the kit the mod isn't started here, so what a start makes stands on the PC's side alone)
    only = sorted(n for n in set(here) ^ set(there) if n not in own and (can or n in here))
    check(len(keep) > 5 and not other and not only, "%d files, the same to the byte as on the PC%s%s" % (
        len(keep), "; other: %s" % other[:6] if other else "", "; only on one side: %s" % [(n, "phone" if n in here else "PC") for n in only[:6]] if only else ""))
    if other or only or not keep:
        print(said)
        for n in other:
            if n.endswith("redirects.txt"):
                print("\n".join(list(difflib.unified_diff(here[n].splitlines(), there[n].splitlines(), "phone", "PC", lineterm="", n=0))[:12]))


def stopped_between(tmp):
    """Both kinds of Stop go through fill_all: neither is told as a mod that failed."""
    import phone_content
    import phone_games
    from hodlib import resrecipes
    ml = types.SimpleNamespace(HODMODS=types.SimpleNamespace(list=lambda cfg: [{"id": "a", "title": "A"}, {"id": "b", "title": "B"}]))
    real = phone_games.fill
    try:
        for kind in (phone_content.Stopped, resrecipes.Stopped):
            asked = []

            def fill(_ml, _cfg, mod, *_a):
                asked.append(mod["id"])
                raise kind()
            phone_games.fill = fill
            try:
                got = phone_games.fill_all(ml, {}, None, None)
            except BaseException as e:  # noqa: BLE001
                got = type(e)
            check(got is kind and asked == ["a"], "%s.Stopped ends it at the first mod" % kind.__module__)
    finally:
        phone_games.fill = real


def care(tmp, a):
    """Stopped, no space, a copy that is kept already, a copy that goes: with the Circle of the Moon mods."""
    import threading
    found = sorted(glob.glob(os.path.join(glob.escape(a.files), COTM)))
    if not found:
        print("skip: no %s here" % COTM)
        return
    place = Place(tmp, a)
    app, data = place.app, os.path.join(place.app, "modloader")
    phone, at, stop = T.Phone(app, place.tools, python=("-I",)), C.App(app), os.path.join(data, "stop")

    def left():
        """What is there of the mods' files and of the copy."""
        return [os.path.relpath(p, data) for d in ("roms", "hodmods") for p in glob.glob(os.path.join(glob.escape(os.path.join(data, d)), "**"), recursive=True) if os.path.isfile(p)]

    def take(mid, path=None):
        asked = {"mod": mid, "source": "cotm"}
        if path:
            asked["path"] = shutil.copy(path, os.path.join(place.cache, "chosen-0.zip"))
        return phone("take_rom", json.dumps(asked))
    try:
        phone("list")
        r = take("cotm-enemies", os.path.join(place.tools, "tools", "modloader", "mods", "nathan.hodmod"))
        check(not r["ok"] and "not your copy of Castlevania: Circle of the Moon (USA)" in r["text"] and not left() and not os.listdir(place.cache), "another file: refused in words: %s" % r["text"])
        phone("FULL", str(1 << 20))
        r = take("cotm-enemies", found[0])
        check(not r["ok"] and "not enough space" in r["text"].lower() and not left() and not os.listdir(place.cache), "no space for the copy: %s" % r["text"])
        phone("FULL", str(70 << 20))   # (the copy has room, the files made from it don't)
        r = take("cotm-enemies", found[0])
        check(not r["ok"] and "not enough space" in r["text"].lower() and not left(), "space for the copy alone: it isn't left behind: %s" % r["text"])
        phone("FULL", "0")
        phone("BREAK", "0")
        r = take("cotm-enemies", found[0])
        check(not r["ok"] and "space on this device ran out" in r["text"].lower() and not left() and "cotm-enemies" in rows(app), "it runs out while the files are written: nothing stays: %s, %s" % (r["text"], left()))
        open(stop, "w").close()
        r = take("cotm-enemies", found[0])
        check(r["ok"] and r["text"].startswith("Stopped") and not left() and not os.path.exists(stop), "stopped before it began: %s" % r["text"])
        seen = []

        def press():
            until = time.time() + 60
            while time.time() < until:
                try:
                    with open(os.path.join(data, "progress.json"), encoding="utf-8") as f:
                        what = json.load(f)["what"]
                    seen.append(what) if what not in seen else None
                    if "making its pictures" in what:
                        time.sleep(0.3)
                        open(stop, "w").close()
                        return
                except (OSError, ValueError):
                    pass
                time.sleep(0.01)
        t = threading.Thread(target=press)
        t.start()
        began = time.time()
        r = take("nathan", found[0])
        t.join()
        check(r["ok"] and r["text"].startswith("Stopped") and not left() and time.time() - began < 9 and rows(app)["nathan"]["here"] is False,
              "stopped while its pictures are made: at once, and nothing stays: %s, %s" % (r["text"], left()))
        check(any("Nathan" in w and "taking its files" in w for w in seen) or any("making" in w for w in seen), "the page says what it does: %s" % seen)
        # chosen at one mod, the other one of the same game has its files too
        r = take("cotm-enemies", found[0])
        check(r["ok"] and not rows(app).get("cotm-enemies") and not rows(app).get("nathan") and os.listdir(os.path.join(data, "roms")) == ["AAME.rom"], "chosen once: both mods have their files, one copy is kept: %s" % r["text"])
        r = take("cotm-enemies", found[0])   # (Android ended the app after the files were made, and the page asked once more)
        check(r["ok"] and "has that file now" in r["text"] and not os.listdir(place.cache), "chosen once more: it is there, which is no mistake: %s" % r["text"])
        # a level with an enemy of such a mod, which was never on: it makes that mod's enemies itself
        bomber = C.chapter(tmp, "bomber.hodchapter", "Bomber", "0c0f0000-0000-4000-8000-000000000201", needs_hodmods=["cotm-enemies"], custom_enemy_bases=["mod:cotm-enemies/sbomb"])
        with zipfile.ZipFile(bomber) as z:
            check(json.loads(z.read("manifest.json")).get("custom_enemy_bases") == ["mod:cotm-enemies/sbomb"], "a level with the mod's Skeleton Bomber")
        r = phone("add_many", at.copies(bomber))
        check(r["ok"] and at.row("Bomber")["on"] and "this PC" not in r["text"] and "CotM enemies" in r["text"], "it goes in and says which mod to turn on: %s" % r["text"])
        phone("drop", at.row("Bomber")["id"])
        shutil.rmtree(glob.glob(os.path.join(glob.escape(os.path.join(data, "hodmods")), "nathan-RESOURCES-*"))[0])
        phone("list")
        check(rows(app)["nathan"]["here"] is True, "a mod that lost its files: the page offers to make them from the copy")
        r = take("nathan")
        check(r["ok"] and not rows(app).get("nathan") and "nathan" not in rows(app), "and they are made without choosing again: %s" % r["text"])
        r = phone("drop_rom", "AAME")
        check(r["ok"] and not at.shown("roms") and not set(rows(app)) & {"nathan", "cotm-enemies"}, "the copy is removed: the mods keep what they have: %s" % r["text"])
        with open(os.path.join(data, "hodmods.json"), "w") as f:
            json.dump({"cotm-enemies": {"enabled": True}}, f)
        r = phone("prepare")
        check(r["ok"] and r["text"].startswith("Ready: 1 mod"), "and the game starts with one without the copy: %s" % r["text"])
        with open(phone.log, encoding="utf-8", errors="replace") as f:
            log = f.read()
        check("chosen-0" not in log and "Circle of the Moon (USA).zip" not in log, "the log names no file of the player's")
    finally:
        phone.close()
    if T.FAILS:
        with open(phone.log, encoding="utf-8", errors="replace") as f:
            print(f.read()[-5000:])


def main():
    top = T.main_checkout()
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--only")
    ap.add_argument("--files", default=top)
    ap.add_argument("--game", default=os.path.join(top, "game", "game-data"))
    ap.add_argument("--dlc", default=os.path.join(top, "recomps", "gamefiles", "user"))
    ap.add_argument("--pc", default=os.path.join(top, "recomps", "hodfork", "game_train24m"))
    ap.add_argument("--toolchain", default=os.path.join(top, "toolchain"))
    ap.add_argument("--tree")
    ap.add_argument("--kit")
    a = ap.parse_args()
    if not a.only:   # (each part in a process of its own, two at a time)
        def part(g):
            return subprocess.run([sys.executable, "-I", os.path.abspath(__file__), "--only", ",".join(g)] + sys.argv[1:], capture_output=True, text=True, encoding="utf-8", errors="replace")
        with concurrent.futures.ThreadPoolExecutor(2) as pool:
            done = list(pool.map(part, GROUPS))
        for r in done:
            print(r.stdout + r.stderr)
        return 1 if any(r.returncode for r in done) else 0
    parts, began = a.only.split(","), time.time()
    with tempfile.TemporaryDirectory(prefix="phoneg_") as tmp:
        if "unit" in parts:
            unit(os.path.join(tmp, "unit"))
            stopped_between(tmp)
        if any(p != "unit" for p in parts):
            if not (os.path.isfile(os.path.join(a.game, "default.xex")) and os.path.isfile(os.path.join(a.pc, "OpenHoD.exe"))):
                print("skip the rest: the game's files or an OpenHoD build are not here")
            else:
                for name, do in (("levels", lambda at: levels(at, a)), ("care", lambda at: care(at, a)), ("foes", lambda at: foes(at, a)), ("mods", lambda at: mods(at, a, [p for p in parts if p in MODS]))):
                    if name in parts or name == "mods" and set(parts) & set(MODS):
                        os.makedirs(os.path.join(tmp, name))
                        do(os.path.join(tmp, name))
    print("\n%s (%s, %.0f s)" % ("%d FAILED: %s" % (len(T.FAILS), T.FAILS) if T.FAILS else "all passed", a.only, time.time() - began))
    return 1 if T.FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
