"""One chapter file, installed on two PCs whose zlib packs differently (a phone, Linux, another Python), is the same chapter:
one set code, no "different levels" in a room, a mod list that fits (modlist.content_hash, B-fork-room-phone-level-differs).
Real packs, installs and lists in a temp folder, no game.
  .venv/Scripts/python.exe -I tools/modloader/test_same_content.py"""
import json
import os
import shutil
import sys
import tempfile
import types
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from hodlib import arc, chapterpack, customenemies, stagefp  # noqa: E402
from hodlib.stage import StageDef  # noqa: E402
from modloader import modlist, modloader as ml, roomsetup  # noqa: E402

fails = []


def ok(what, cond, detail=""):
    print(("ok    " if cond else "FAIL  ") + what + ("" if cond or detail == "" else "  -- %s" % (detail,)))
    cond or fails.append(what)


def put(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(data)


def packs_as(level, strategy=zlib.Z_DEFAULT_STRATEGY):
    """The archives' zlib of another PC."""
    def compress(data, _level=9):
        c = zlib.compressobj(level, zlib.DEFLATED, 15, 8, strategy)
        return c.compress(data) + c.flush()
    arc.zlib = types.SimpleNamespace(compress=compress, decompressobj=zlib.decompressobj, error=zlib.error)


ZLIBS = {"pc": (9,), "phone": (1, zlib.Z_HUFFMAN_ONLY)}
UUIDS = ("6f9619ff-8b86-4d01-b42d-00cf4fc964ff", "0b5f3c1e-6b0e-4f43-9a53-1d1f6a3c7e21")
top = tempfile.mkdtemp(prefix="hod_samecontent_")
root = os.path.join(top, "a", "b", "c")   # (the loader looks for start scripts some folders above the game: never in the full %TEMP%)
os.makedirs(root)
try:
    ml.gamepaths.check_listable = lambda e: None
    PICTURE = b"DDS " + b"".join(b"%d of many cells, " % (i % 97) for i in range(20000))

    def chapter(name, picture, uuid=UUIDS[0], **more):
        """A .hodchapter with a layer archive."""
        packs_as(6)
        built = os.path.join(root, "built_" + name)
        sd = StageDef("stage31_99", "map31_99", 31, chapterpack.text_bank(31), 0, 0, 0, 0, "BGM_1_1", "")
        put(os.path.join(built, "000info", "package31.dat"), b"PackageInfo\r\n")
        for n, b in (("stage31_def.dat", sd.serialize()), ("map31_99.dds", b"dds"), ("stage31_99_hit.hit2", b"hit"), ("stage31_99_set.dat", b"set")):
            put(os.path.join(built, "data", "stage", n), b)
        put(os.path.join(built, "data", "arc", "stage31_99_bg.arc"), arc.write_arc([("data/stage/stage31_99_bg.dds", picture)]))
        put(os.path.join(root, "h.header"), b"\0" * chapterpack.HEADER_SIZE)
        out = os.path.join(root, name + chapterpack.EXT)
        chapterpack.export_package(built, os.path.join(root, "h.header"), out, dict({
            "title": name, "package": 31, "stage": "stage31_99", "map": "map31_99", "titles": {"en": name}, "author": "me", "uuid": uuid}, **more))
        return out

    def on(who, *packs, first=17):
        """The Mod Loader of that PC, with these chapters installed from package `first`, chapter 13 on (the first time)."""
        packs_as(*ZLIBS[who.split("_")[0]])
        d = os.path.join(root, "pc_" + who)
        ml.DATA, ml.IMPORTS = os.path.join(d, "data"), os.path.join(d, "data", "imports")
        if not os.path.isdir(d):
            for sub in ("", "Headers/"):
                os.makedirs(os.path.join(d, "game", "user", "0000000000000000", "58410A7A", sub + "00000002"))
            put(os.path.join(d, "game", "harmonyrecomp.exe"), b"MZ" + b"\0" * 64)
            put(os.path.join(d, "game", "openhod.json"), b"{}")   # (the Mod Loader works with OpenHoD only)
            put(os.path.join(ml.DATA, "config.json"), json.dumps({"exe": os.path.join(d, "game", "harmonyrecomp.exe"),
                                                                  "content_root": os.path.join(d, "game", "user")}).encode())
            for p in packs:
                ml.track(p, False)
            put_in([{"id": m["id"], "package": first + i, "chapter": 13 + i} for i, m in enumerate(ml.state()["mods"])])

    def put_in(want):
        return ml.apply_plan(want, {m["id"]: [m["installed"]["package"], m["installed"]["chapter"]] for m in ml.state()["mods"] if m.get("installed")})

    def setup():
        """(chapters, set code, what the room gets of it, the first chapter's folder) of the PC that is on."""
        chapters, mods = ml.current_setup(ml.config())[:2]
        return chapters, modlist.set_code(chapters, mods), roomsetup.read_summary(json.dumps(roomsetup.setup_summary(chapters, mods))), \
            next(p["folder"] for p in ml.packages(ml.config()) if p["stages"][0]["chapter"] == 13)

    plain, limit = chapter("plain", PICTURE), chapter("limit", PICTURE + b"2", UUIDS[1], time_limit=600)
    on("pc", plain, limit)
    pc = setup()
    lone, whole = (ml.export_list(os.path.join(root, n), f)["path"] for n, f in (("lone.hodlist", False), ("whole.hodlist", True)))
    on("phone", plain, limit)
    phone = setup()
    ok("the test's two zlibs pack the archives into other bytes", len(pc[0]) == 2 and all(
        a["game_sha256"] != b["game_sha256"] for a, b in zip(pc[0], phone[0])), pc[0])
    ok("the same file on both: one hash for each chapter, with settings and without",
       [modlist.chapter_hash(c) for c in pc[0]] == [modlist.chapter_hash(c) for c in phone[0]])
    ok("... one set code", pc[1] == phone[1], (pc[1], phone[1]))
    ok("... nothing differs in the room, on either side", roomsetup.setup_diff(pc[2], phone[2]) == roomsetup.setup_diff(phone[2], pc[2]) == [],
       roomsetup.setup_diff(pc[2], phone[2]))
    ok("... as the game's own check says", stagefp.fingerprint(pc[3]) == stagefp.fingerprint(phone[3]) is not None)
    for name, path in (("alone", lone), ("with its files", whole)):
        r = ml.check_list(path, add=True)
        ok("the PC's list %s on the phone: all of it is there, the same setup, nothing added" % name, r["same"] and r["complete"] and not r["added"] and
           {c["status"] for c in r["chapters"]} == {"installed"} and r["current_code"] == r["list"]["set_code"] == pc[1] and
           not r["older_note"] and r["list"]["way"] == "levels", r)
    on("phone_empty")
    r = ml.check_list(whole, add=True)
    put_in(r["plan"]["mods"])
    r = ml.check_list(whole, add=True)
    ok("... on a phone without them: they go in, and it is the same", r["same"] and r["complete"] and r["added"] == [] and setup()[1] == pc[1], r)

    # a list from before: compared as its tools did
    with open(lone, encoding="utf-8") as f:
        new = json.load(f)
    old = dict({k: v for k, v in new.items() if k not in ("contents_in_hashes", "content_code", "levels_in_hashes", "level_code")}, chapters=[
        {k: v for k, v in c.items() if k not in ("content_sha256", "level_sha256")} for c in new["chapters"]])
    middle = dict({k: v for k, v in new.items() if k not in ("levels_in_hashes", "level_code")}, chapters=[
        {k: v for k, v in c.items() if k != "level_sha256"} for c in new["chapters"]])   # (from between the two: B-fork-room-phone-level-differs)
    ok("older tools find their own set code in a new list", old["set_code"] == modlist.set_code(old["chapters"], old["game_mods"], "packed") != pc[1] and
       middle["content_code"] == modlist.set_code(middle["chapters"], middle["game_mods"], "contents") not in (old["set_code"], pc[1]))
    with open(os.path.join(root, "old.hodlist"), "w", encoding="utf-8") as f:
        json.dump(old, f)
    with open(os.path.join(root, "middle.hodlist"), "w", encoding="utf-8") as f:
        json.dump(middle, f)
    on("phone")
    r = ml.check_list(os.path.join(root, "middle.hodlist"))
    ok("a list of the tools before this still fits, on a phone too", r["same"] and r["complete"] and r["list"]["way"] == "contents" and
       r["current_code"] == r["list"]["set_code"] == ml.current_list(ml.config())["codes"]["contents"] == new["content_code"] and
       not any("edited" in n for n in r["notes"]), r)
    on("pc")
    r = ml.check_list(os.path.join(root, "old.hodlist"))
    now = ml.current_list(ml.config())
    ok("an old list still fits the setup it was made of, no word about edited codes", r["same"] and r["complete"] and r["list"]["way"] == "packed" and
       r["current_code"] == r["list"]["set_code"] == now["codes"]["packed"] and now["set_code"] == pc[1] and not any("edited" in n for n in r["notes"]), r)
    changed = json.loads(json.dumps(new))
    changed["chapters"][0]["level_sha256"] = "0" * 64
    ok("a new list whose chapters were changed: its code no longer fits", modlist.validate(new)["code_ok"] and not modlist.validate(changed)["code_ok"])
    try:
        modlist.validate(dict(new, chapters=[dict(new["chapters"][0], level_sha256="x")]))
        ok("a hash that is none is refused", False)
    except modlist.ListError:
        ok("a hash that is none is refused", True)

    # the same levels at the same chapters in other package folders, as where a player has more levels (B-tools-room-same-level-other-folder)
    for who, first in (("phone_21", 21), ("pc_23", 23), ("pc_40", 40), ("pc_98", 98), ("pc_18", 18)):
        on(who, plain, limit, first=first)
        far = setup()
        ok("package %d: installed there, and other files than at 17" % first, os.path.basename(far[3]) == "HoDMod_%02d" % first and
           not {modlist.content_hash(far[3])} & {modlist.content_hash(pc[3])})
        ok("... one hash for each chapter and one set code", [modlist.chapter_hash(c) for c in far[0]] == [modlist.chapter_hash(c) for c in pc[0]] and
           far[1] == pc[1], (far[1], pc[1]))
        ok("... nothing differs in the room, on either side", roomsetup.setup_diff(pc[2], far[2]) == roomsetup.setup_diff(far[2], pc[2]) == [],
           roomsetup.setup_diff(pc[2], far[2]))
        for name, path in (("alone", lone), ("with its files", whole)):
            r = ml.check_list(path, add=True)
            want = [(first, 13), (first + 1, 14)]   # (18 too: neither needs the other's place)
            ok("... the PC's list %s: the same setup, nothing is added and nothing moves" % name, r["same"] and
               r["complete"] and not r["added"] and not r["remove"] and [(x["package"], x["chapter"]) for x in r["plan"]["mods"]] == want and
               r["current_code"] == r["list"]["set_code"] == pc[1], r)
        r = ml.check_list(os.path.join(root, "middle.hodlist"))
        ok("... an older list counts the folder, as its tools did: both chapters move there", not r["same"] and r["complete"] and
           [(x["package"], x["chapter"]) for x in r["plan"]["mods"]] == [(17, 13), (18, 14)], r)
    on("pc_23")
    put_in(ml.check_list(os.path.join(root, "middle.hodlist"))["plan"]["mods"])
    ok("... and it then fits", ml.check_list(os.path.join(root, "middle.hodlist"))["same"] and setup()[1] == pc[1])
    on("pc_loose", plain, limit, first=21)   # (installed, but in no list of the Mod Loader: a level editor's, or its list was lost)
    ml._store("mods.json", [])
    r = ml.check_list(whole, add=True)
    ok("a level that only the game has, in another folder: found, not added a second time, not taken out", r["same"] and r["complete"] and
       not r["added"] and not r["remove"] and r["plan"]["mods"] == [] and {c["status"] for c in r["chapters"]} == {"installed"}, r)
    # the other's level isn't here and goes into the folder this one is in: it makes room
    on("pc_room", plain, first=18)
    r = ml.check_list(whole, add=True)
    ok("a level in the folder another one of the list goes into: it moves to the list's number, the other is added", not r["same"] and
       [(x["package"], x["chapter"]) for x in r["plan"]["mods"]] == [(17, 13), (18, 14)] and len(r["added"]) == 1, r)
    put_in(r["plan"]["mods"])
    ok("... and then it is the same", ml.check_list(whole)["same"] and setup()[1] == pc[1])

    def lose_files():
        """The installed levels' files are gone: only their folders in the game are left."""
        for m in ml._load("mods.json", []):
            ml._store("mods.json", [dict(x, path=x["path"] + ".gone") if x["id"] == m["id"] else x for x in ml._load("mods.json", [])])
    on("pc_crossed", plain, limit)
    put_in([{"id": m["id"], "package": 18 - i, "chapter": 13 + i} for i, m in enumerate(ml.state()["mods"])])
    lose_files()
    for path in (lone, whole):
        r = ml.check_list(path, add=True)
        ok("both levels in each other's folder, their files gone: both are here, nothing is added", r["same"] and r["complete"] and not r["added"] and
           {c["status"] for c in r["chapters"]} == {"installed"} and [c["package"] for c in r["chapters"]] == [18, 17], r)
    on("pc_other_chapter", plain, limit)
    ids = [m["id"] for m in ml.state()["mods"]]
    put_in([{"id": ids[0], "package": 17, "chapter": 15}, {"id": ids[1], "package": 18, "chapter": 14}])
    lose_files()
    r = ml.check_list(whole, add=True)
    ok("a level in the list's folder but at another chapter, its file gone: it is added from the list's files at once, never only taken out",
       len(r["added"]) == 1 and {(x["package"], x["chapter"]) for x in r["plan"]["mods"]} == {(17, 13), (18, 14)} and
       "in-file" not in {c["status"] for c in r["chapters"]}, r)

    on("pc_swap", plain, limit)
    put_in([{"id": m["id"], "package": 17 + i, "chapter": 14 - i} for i, m in enumerate(ml.state()["mods"])])
    said = roomsetup.setup_diff(pc[2], setup()[2])
    ok("the same two levels at each other's chapter: another set code, different levels at both", setup()[1] != pc[1] and
       "chapter 13" in said[0] and "chapter 14" in said[0], said)

    # a definition that can't be opened for a moment: that hash isn't kept
    on("pc")
    real = stagefp._Canon.read
    modlist._LEVELS.clear()

    def shut(self, rel):
        raise PermissionError(rel)
    stagefp._Canon.read = shut
    try:
        other = modlist.level_hash(pc[3])
    finally:
        stagefp._Canon.read = real
    ok("a file that couldn't be read once: the next look is right again", modlist.level_hash(pc[3]) == modlist.chapter_hash(pc[0][0]) != other)

    # what really differs is still said, whatever the folder
    on("pc_bit", chapter("bit", PICTURE[:-1] + b"!"), limit, first=23)
    said = roomsetup.setup_diff(pc[2], setup()[2])
    ok("one byte of a picture, in another folder: different levels at that chapter", len(said) == 1 and "different levels at chapter 13" in said[0] and
       "chapter 14" not in said[0] and setup()[1] != pc[1], said)
    on("pc_file", plain, limit, first=23)
    folder = setup()[3]
    was = modlist.level_hash(folder)
    seen, unseen = {was}, []
    files = modlist.folder_files(folder)
    for rel, full in files:   # (each file of the level counts, to its last byte)
        with open(full, "rb") as fh:
            data = fh.read()
        if rel == "data/stage/stage23_def.dat":
            data, kept = data[:0x37] + bytes([data[0x37] ^ 1]) + data[0x38:], data
        else:
            data, kept = data + b"!", data
        put(full, data)
        now = modlist.level_hash(folder)
        unseen += [rel] * (now in seen)
        seen.add(now)
        put(full, kept)
    ok("one byte more or changed in any file of an installed level counts (behind an archive's end it is no part of what it holds), and "
       "back again it is the same", len(files) > 5 and unseen == ["data/arc/stage23_00_bg.arc"] and modlist.level_hash(folder) == was, unseen)
    on("phone_other", chapter("plain2", PICTURE.replace(b"96 of", b"69 of")), limit)
    other = setup()
    said = roomsetup.setup_diff(pc[2], other[2])
    ok("another picture in the archive: different levels at that chapter alone", len(said) == 1 and "different levels at chapter 13" in said[0] and
       "chapter 14" not in said[0] and other[1] != pc[1], said)
    on("phone_limit", plain, chapter("limit2", PICTURE + b"2", UUIDS[1], time_limit=900))
    said = roomsetup.setup_diff(pc[2], setup()[2])
    ok("the same level with another time limit: said as that", len(said) == 1 and "other settings" in said[0] and "chapter 14" in said[0], said)

    # an installed chapter's file was made again and now needs a DLC that isn't here: it stays as it is, the others go in
    one, extra = chapter("one", PICTURE, UUIDS[0]), chapter("extra", PICTURE + b"3", "6f9619ff-8b86-4d01-b42d-00cf4fc964aa")
    on("pc_dlc", one)
    ml.track(extra, False)
    shutil.copyfile(chapter("one_new", PICTURE + b"4", UUIDS[0]), one)
    real = ml._need_game_files

    def lacks(cfg, path, title):
        if os.path.samefile(path, one):
            raise chapterpack.PackError("%s can't be installed: its art comes from your own Origins DLC, which is not installed: add it first" % title)
    ml._need_game_files = lacks
    try:
        ids = {m["title"]: m["id"] for m in ml.state()["mods"]}
        before = next(p["folder"] for p in ml.packages(ml.config()) if p["package"] == 17)
        was = modlist.game_hash(before)
        said = put_in([{"id": i, "package": 17 if t != "extra" else 18, "chapter": 13 if t != "extra" else 14} for t, i in ids.items()])
        ok("a new file that needs a DLC: another level goes in all the same, this one stays as it was, and that is said",
           {p["package"] for p in ml.packages(ml.config()) if p["kind"] == "mod"} == {17, 18} and modlist.game_hash(before) == was and
           "was not updated" in json.dumps(said, default=str) and "Origins DLC" in json.dumps(said, default=str), said)
    finally:
        ml._need_game_files = real
    ent = {"ok": True, "exists": True, "path": one, "needs_game_dlc": [{"package": 4, "have": False}]}
    rec = {"pack_sha256": "0" * 64}
    ok("... the list doesn't offer such an update either, and does once the DLC is here", not ml._update_ready(ent, rec, before) and
       ml._update_ready(dict(ent, needs_game_dlc=[{"package": 4, "have": True}]), rec, before))

    # the enemies' recipe: written by the install, with this PC's line ends and what it gave them
    recipe = {"format": 1, "enemies": [{"id": "wolf", "base": "warg", "hp": 50}]}

    def with_enemies(folder, recipe, eol, **installed):
        put(os.path.join(folder, *customenemies.RECIPE.split("/")), json.dumps(
            dict(recipe, installed=dict({"package": 17, "enemies": []}, **installed)), indent=1).replace("\n", eol).encode("utf-8"))
        return modlist.game_hash(folder), modlist.level_hash(folder)
    a, b = with_enemies(pc[3], recipe, "\r\n"), with_enemies(phone[3], recipe, "\n", enemies=[{"id": "wolf", "note": "here"}])
    ok("a level with enemies of its own: the same on Windows and a phone", a[1] == b[1] and
       len({with_enemies(pc[3], recipe, eol)[0] for eol in ("\r\n", "\n")}) == 2, (a, b))   # (the files' own hash tells the line ends apart)
    recipe["enemies"][0]["hp"] = 60
    ok("... another value of an enemy counts", with_enemies(phone[3], recipe, "\n")[1] != a[1])
    f = os.path.join(pc[3], "data", "arc", "stage17_00_bg.arc")
    put(f, b"no archive")
    h = modlist.level_hash(pc[3])
    put(f, b"no archive either")
    ok("a damaged archive counts by its bytes, nothing is raised", os.path.isfile(f) and h != modlist.level_hash(pc[3]) != a[1])
finally:
    arc.zlib = zlib
    shutil.rmtree(top, ignore_errors=True)
print("%d failed" % len(fails) if fails else "all passed")
sys.exit(1 if fails else 0)
