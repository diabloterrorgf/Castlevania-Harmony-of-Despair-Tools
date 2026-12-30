"""A level whose .hodchapter is gone never leaves the game without a copy: Install (a plan, an imported list), a single take-out and
the phone's switch save it to a file first or refuse (modloader.keep_only_copies, B-loader-list-import-small).
Real packs and installs in a temp folder, no game.
  .venv/Scripts/python.exe -I tools/modloader/test_only_copy.py"""
import json
import os
import shutil
import sys
import tempfile
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from hodlib import arc, chapterpack, itemslots, levelmodules, romtiles  # noqa: E402
from hodlib.stage import StageDef  # noqa: E402
from modloader import modlist, modloader as ml, phone_content  # noqa: E402

fails = []


def ok(what, cond, detail=""):
    print(("ok    " if cond else "FAIL  ") + what + ("" if cond or detail == "" else "  -- %s" % (detail,)))
    cond or fails.append(what)


def put(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(data)


UUID = "6f9619ff-8b86-4d01-b42d-00cf4fc964%02x"
top = tempfile.mkdtemp(prefix="hod_onlycopy_")
root = os.path.join(top, "a", "b", "c")   # (the loader looks for start scripts some folders above the game: never in the full %TEMP%)
os.makedirs(root)
try:
    ml.gamepaths.check_listable = lambda e: None

    def chapter(n, **more):
        name = "level%d" % n
        built = os.path.join(root, "built_" + name)
        sd = StageDef("stage31_99", "map31_99", 31, chapterpack.text_bank(31), 0, 0, 0, 0, "BGM_1_1", "")
        put(os.path.join(built, "000info", "package31.dat"), b"PackageInfo\r\n")
        for f, b in (("stage31_def.dat", sd.serialize()), ("map31_99.dds", b"dds"), ("stage31_99_hit.hit2", b"hit"), ("stage31_99_set.dat", b"set%d" % n)):
            put(os.path.join(built, "data", "stage", f), b)
        put(os.path.join(built, "data", "arc", "stage31_99_bg.arc"), arc.write_arc([("data/stage/stage31_99_bg.dds", b"DDS picture %d" % n)]))
        put(os.path.join(root, "h.header"), b"\0" * chapterpack.HEADER_SIZE)
        out = os.path.join(root, name + chapterpack.EXT)
        chapterpack.export_package(built, os.path.join(root, "h.header"), out, dict({
            "title": name, "package": 31, "stage": "stage31_99", "map": "map31_99", "titles": {"en": name}, "author": "me", "uuid": UUID % n}, **more))
        return out

    count = [0]

    def pc(*packs, chapters=None):
        """A Mod Loader of its own with these chapters in, from package 17 and chapter 13 on."""
        count[0] += 1
        d = os.path.join(root, "pc%d" % count[0])
        ml.DATA, ml.IMPORTS = os.path.join(d, "data"), os.path.join(d, "data", "imports")
        for sub in ("", "Headers/"):
            os.makedirs(os.path.join(d, "game", "user", "0000000000000000", "58410A7A", sub + "00000002"))
        put(os.path.join(d, "game", "harmonyrecomp.exe"), b"MZ" + b"\0" * 64)
        put(os.path.join(d, "game", "openhod.json"), b"{}")
        put(os.path.join(ml.DATA, "config.json"), json.dumps({"exe": os.path.join(d, "game", "harmonyrecomp.exe"),
                                                              "content_root": os.path.join(d, "game", "user")}).encode())
        for p in packs:
            own = os.path.join(d, os.path.basename(p))
            shutil.copyfile(p, own)
            ml.track(own, False)
        put_in([{"id": m["id"], "package": 17 + i, "chapter": (chapters or range(13, 40))[i]} for i, m in enumerate(ml.state()["mods"])])

    def put_in(want):
        return ml.apply_plan(want, {m["id"]: [m["installed"]["package"], m["installed"]["chapter"]] for m in ml.state()["mods"] if m.get("installed")})

    def row(title):
        return next(m for m in ml.state()["mods"] if m["title"] == title)

    def lose(title):
        os.remove(row(title)["path"])
        return row(title)

    def inside():
        return sorted(p["title"] for p in ml.packages(ml.config()) if p["kind"] in ("mod", "editor"))

    def level(title):
        return modlist.level_hash(next(p["folder"] for p in ml.packages(ml.config()) if p["title"] == title))

    def kept_files():
        d = os.path.join(ml.DATA, "mods")
        return sorted(os.listdir(d)) if os.path.isdir(d) else []

    def refused(f, *a):
        try:
            f(*a)
        except (ValueError, RuntimeError) as e:
            return str(e)
        return ""

    one, two, three = chapter(1, time_limit=600), chapter(2), chapter(3)
    pc(one, two)
    was, gone = level("level1"), lose("level1")
    r = put_in([{"id": row("level2")["id"], "package": 18, "chapter": 14}])
    m = row("level1")
    ok("Install takes a level out whose file is gone: it is out, and still in the list with a file that can be read",
       inside() == ["level2"] and m["id"] == gone["id"] and m["ok"] and m["exists"] and not m["installed"] and m["copied"] and len(ml.state()["mods"]) == 2, m)
    ok("... the player is told where it is", any(m["path"] in w for w in r["warnings"]), r)
    put_in([{"id": row("level2")["id"], "package": 18, "chapter": 14}, {"id": m["id"], "package": 21, "chapter": 13}])
    ok("... it goes in again and is the same level, its settings too", inside() == ["level1", "level2"] and level("level1") == was and row("level1")["uuid"] == UUID % 1)
    files = kept_files()
    r = put_in([])
    ok("levels whose files are there: taken out as before, no file more", inside() == [] and kept_files() == files and not any("saved to a new" in w for w in r["warnings"]), r)

    pc(one, two)
    lose("level1")
    put(row("level2")["path"], b"no chapter")
    put_in([])
    ok("a damaged file is no copy either; several at once", inside() == [] and row("level1")["ok"] and row("level2")["ok"] and len(kept_files()) == 2, ml.state()["mods"])

    pc(one)
    with open(row("level1")["path"], "r+b") as f:   # (one byte of a big member: its list and manifest still read)
        data = f.read()
        at = data.index(b"stage31_99_bg.arc") + 60
        f.seek(at)
        f.write(bytes([data[at] ^ 255]))
    said = refused(put_in, [{"id": row("level1")["id"], "package": 22, "chapter": 13}])
    ok("a file damaged inside: the level isn't moved with it, it stays as it is", "damaged" in said and inside() == ["level1"], said)
    put_in([])
    ok("... taken out, it is kept", inside() == [] and row("level1")["exists"] and modlist.pack_hash(row("level1")["path"]) and len(kept_files()) == 1)
    pc(one)
    shutil.copyfile(two, row("level1")["path"])
    put_in([])
    ok("another level saved under its file's name: both are in the list", sorted(m["title"] for m in ml.state()["mods"] if m["ok"]) == ["level1", "level2"])
    pc(one)
    shutil.copyfile(two, row("level1")["path"])
    i = ml.state()["mods"][0]["id"]
    put_in([{"id": i, "package": 17, "chapter": 13}])
    ok("... and when Install puts that one in at its place", inside() == ["level2"] and sorted(m["title"] for m in ml.state()["mods"] if m["ok"]) == ["level1", "level2"])

    # what the hash leaves out: which mods its items are from
    more = {"item_slots": {UUID % 201: {"kind": next(iter(itemslots.KINDS)), "index": 5, "name": "Jump Boots", "mod": {"uuid": UUID % 200, "name": "Extra Items"}}},
            "needs_mods": [{"uuid": UUID % 200, "name": "Extra Items"}]}
    pc(chapter(4, **more))
    was = next(p["mod"] for p in ml.packages(ml.config()) if p["title"] == "level4")
    lose("level4")
    note = os.path.join(next(p["folder"] for p in ml.packages(ml.config()) if p["title"] == "level4"), "mod.json")
    with open(note, encoding="utf-8") as f:
        kept = json.load(f)
    kept["needs_mods"][0]["name"] += " "   # (as older tools wrote it: read the same, no reason to refuse)
    put(note, json.dumps(kept).encode())
    put_in([])
    put_in([{"id": row("level4")["id"], "package": 23, "chapter": 13}])
    now = next(p["mod"] for p in ml.packages(ml.config()) if p["title"] == "level4")
    ok("a level with a mod's item: which item and which mod are kept", was["item_slots"] and was["needs_mods"] and
       all(was[k] == now[k] for k in ("item_slots", "needs_mods", "uuid", "titles")), (was, now))
    pc(chapter(4, **more))
    lose("level4")
    real = ml._repack
    ml._repack = lambda p, *a: real(dict(p, mod=dict(p["mod"], item_slots={})), *a)
    try:
        ok("... a copy without them is refused", "not be the same level" in refused(put_in, []) and inside() == ["level4"] and kept_files() == [])
    finally:
        ml._repack = real

    # art from the player's own ROMs: drawn in what is installed, left out of any file (the ROMs' part of it stood in for)
    pc(one)
    at = next(p for p in ml.packages(ml.config()) if p["title"] == "level1")["folder"]
    put(os.path.join(at, romtiles.PACKAGE_FILE), b"{}")
    lose("level1")
    real = romtiles.stripped_files, romtiles.read_info, romtiles.games_of
    romtiles.stripped_files, romtiles.read_info, romtiles.games_of = lambda d: {"data/stage/stage17_00_set.dat": b"without the art"}, lambda d: {}, lambda i: []
    try:
        said = refused(put_in, [])
        with zipfile.ZipFile(row("level1")["path"]) as z:
            held = [z.read(n) for n in z.namelist() if n.endswith("_set.dat")]
        ok("a level with ROM art: it is saved without that art, and goes out", not said and inside() == [] and held == [b"without the art"], (said, held))
    finally:
        romtiles.stripped_files, romtiles.read_info, romtiles.games_of = real

    # a take-out that fails after the copy was made: tried again, no second one
    pc(one)
    ml._store("mods.json", [])
    real = chapterpack.uninstall

    def busy(*a, **k):
        raise chapterpack.PackError("the game is using it")
    chapterpack.uninstall = busy
    try:
        said = [refused(ml.uninstall_package, 17, "must") for _ in range(3)]
    finally:
        chapterpack.uninstall = real
    ml.uninstall_package(17, "must")
    ok("a take-out that fails three times and then works: one file, one entry", all(said) and len(kept_files()) == len(ml.state()["mods"]) == 1 and inside() == [])

    # one that can't be copied: nothing is changed
    for why, of_folder, whole in (("made from scratch", lambda f: ["Golem"], None), ("header", None, lambda d, n: False)):
        pc(one, two)
        lose("level1")
        lose("level2")
        real = levelmodules.of_folder, chapterpack.header_whole
        two_at = next(p for p in ml.packages(ml.config()) if p["title"] == "level2")
        if of_folder:
            levelmodules.of_folder = lambda f: of_folder(f) if f == two_at["folder"] else []
        if whole:
            chapterpack.header_whole = lambda d, n: n != two_at["name"]
        try:
            before = ml._load("mods.json", [])
            said = refused(put_in, [])
            ok("can't be copied (%s): refused with the level and the reason, both stay, no file and no entry changes" % why, "level2 stays in the game" in said and
               why in said and inside() == ["level1", "level2"] and kept_files() == [] and ml._load("mods.json", []) == before, said)
            ok("... a single take-out as part of an import stays too", why in refused(ml.uninstall_package, 18, "must") and "level2" in inside())
            ml.uninstall_package(18, "try")
            ok("... the player asks for this very one: it goes", inside() == ["level1"])
        finally:
            levelmodules.of_folder, chapterpack.header_whole = real

    # the case of the bug: a list without files names a level that is missing here, at the number of the only copy
    pc(three, one, chapters=(13, 14))   # (the maker: level3 in 17, level1 in 18)
    lst = ml.export_list(os.path.join(root, "l.hodlist"), False)["path"]
    pc(one, chapters=(14,))   # (the player: level1 in 17)
    was, _ = level("level1"), lose("level1")
    r = ml.check_list(lst, add=True)
    put_in(r["plan"]["mods"])
    ok("a list that takes the only copy out: the level is kept", row("level1")["ok"] and (inside() == ["level1"] or not row("level1")["installed"]), r)
    r = ml.check_list(lst, add=True)
    put_in(r["plan"]["mods"])
    ok("... and the list finds it the next time: it goes in, the same level", inside() == ["level1"] and level("level1") == was, r)

    # a level the mod list doesn't know (the import's tick box), and the player's own delete
    pc(one)
    ml._store("mods.json", [])
    ml.uninstall_package(17, "must")
    ok("a level the mod list doesn't know: it is in the list with a file now", inside() == [] and row("level1")["ok"] and len(ml.state()["mods"]) == 1)
    pc(one)
    own = row("level1")
    ml._store("mods.json", [dict(e, id="another") for e in ml._load("mods.json", [])])
    ml.uninstall_package(17, "must")
    ok("... whose very file is in the list: no second one", inside() == [] and kept_files() == [] and len(ml.state()["mods"]) == 1)
    pc(one)
    ml.forget(lose("level1")["id"], False)
    ok("the player deletes it: gone, nothing is kept", inside() == [] and kept_files() == [] and ml.state()["mods"] == [])

    # Android: the same functions behind its switch
    pc(one)
    lose("level1")
    phone = phone_content.Content.__new__(phone_content.Content) if hasattr(phone_content, "Content") else None
    ok("the phone's part is there", phone is not None)
    if phone:
        phone.ml, phone.cfg = ml, ml.config()
        phone.take_out("chapter", phone.entries("chapter")[0])
        ok("a phone switches a level off whose file is gone: it is kept, and can go in again", inside() == [] and row("level1")["ok"] and row("level1")["exists"])
finally:
    shutil.rmtree(top, ignore_errors=True)
print("%d failed" % len(fails) if fails else "all passed")
sys.exit(1 if fails else 0)
