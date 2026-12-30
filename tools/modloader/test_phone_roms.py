"""Chapters with enemies from the player's own ROM in the phone's Mod Loader (phone_content.py take_rom, drop_rom; hodlib/scratch/ownrom.py KEPT),
on the PC as test_phone_content.py does it: the archive the app carries, a made-up app folder, one Python that takes the commands.

  py -3 -I tools/modloader/test_phone_roms.py [--rom COTM.gba] [--nds ECCLESIA.zip or .nds] [--game GAME-DATA] [--dlc FOLDER] [--stamp openhod.json] [--part gba|nds]
Needs numpy and Pillow, the game's files, a Circle of the Moon (USA) ROM (HOD_COTM_ROM, or work/cotm_rom in the main checkout) and an Order of
Ecclesia (USA) one (HOD_OOE_ROM, or the .zip in the main checkout); a part without its ROM is left out, the kept copy itself is tested with a made-up one. The chapters made here hold no picture and no sound of the ROM."""
import argparse
import glob
import hashlib
import json
import os
import shutil
import sys
import tempfile
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.dirname(HERE), HERE]   # tools first: "modloader" is the package
import test_phone as T  # noqa: E402
import test_phone_content as C  # noqa: E402
import phone_tools  # noqa: E402

check = T.check
NAME = "Castlevania: Circle of the Moon (USA)"
UUIDS = ["0c0f0000-0000-4000-8000-%012d" % n for n in range(20)]


def gba(code, body=b""):
    """A made-up GBA ROM of 1 MB."""
    b = bytearray(1 << 20)
    b[0xA0:0xAC], b[0xAC:0xB0], b[0xB2] = b"DRACULA AGB1", code.encode(), 0x96
    b[0x400:0x400 + len(body)] = body
    return bytes(b)


def own(name, rom, at=0x400, size=64):
    """An enemy's own section that takes these bytes of the ROM (no more of it is looked at here)."""
    return {"name": name, "rom": {"game": "AAME", "sources": {}, "resources": {
        "sources": [{"id": "rom", "label": NAME + " ROM", "kind": "gba-rom", "accept": [{"id": "usa", "label": NAME, "game_code": "AAME", "sha256": hashlib.sha256(rom).hexdigest()}]}],
        "files": [{"name": "raw/rom/rom.bin", "from": "rom", "get": {"offset": at, "size": size}, "sha256": hashlib.sha256(rom[at:at + size]).hexdigest()}]}}}


def refusal(fn):
    try:
        fn()
        return ""
    except ValueError as e:
        return str(e)


def kept_copy(tmp):
    """ownrom.keep and what reads it, with made-up ROMs."""
    from hodlib import romart
    from hodlib.scratch import ownrom as O
    O.KEPT, folder = os.path.join(tmp, "roms"), os.path.join(tmp, "given")
    os.makedirs(folder)
    rom = gba("AAME", b"the body of a skeleton" * 3)
    a, b = own("DLL_AAAAA", rom), own("DLL_BBBBB", rom, 0x410, 32)

    def give(data, name="chosen-0.gba"):
        with open(os.path.join(folder, name), "wb") as f:
            f.write(data)
        return os.path.join(folder, name)
    check(not O.ready(a) and O.kept_roms() == {}, "nothing kept: not ready")
    for data, name, what, words in ((b"no rom at all", "chosen-0.gba", "no ROM", "not your copy of"), (gba("AAMP"), "chosen-0.gba", "another edition", "another game or edition"),
                                    (gba("AAME", b"changed"), "chosen-0.gba", "a changed one", "changed, translated or damaged"), (b"7z\xbc\xaf\x27\x1c" + bytes(99), "chosen-0.7z", "a 7z archive", "unzip it"),
                                    (b"PK\x03\x04 broken", "chosen-0.zip", "a broken zip", "not your copy of"), (b"", "chosen-0.gba", "an empty file", "not your copy of")):
        said = refusal(lambda: O.keep([a, b], give(data, name)))
        check(words in said and NAME in said and "chosen" not in said and "Mod Loader" not in said and not os.listdir(O.KEPT), "%s: refused, nothing stays: %s" % (what, said))
    O.keep([a, b], give(rom))
    check(O.ready(a) and O.ready(b) and O.kept_roms() == {"AAME": len(rom)} and not os.path.exists(os.path.join(folder, "chosen-0.gba")), "the right one is kept once, whole, for both enemies")
    r = O.reader(b)
    check(r.read_file(romart.range_key(0x410, 32)) == rom[0x410:0x430] and refusal(lambda: r.read_file(romart.range_key(0, 4))), "each enemy reads what it names, and no more")
    check(not os.path.exists(O.root()) or not os.listdir(O.root()), "no folder of an enemy's own")
    refusal(lambda: O.keep([a], give(gba("AAME", b"changed"))))
    check(O.ready(a), "a wrong file later: the copy that was there stays")
    check(not O.ready(own("DLL_CCCCC", gba("AAME", b"something else"))), "an enemy that needs another one is not ready")
    with zipfile.ZipFile(os.path.join(folder, "chosen-0.zip"), "w") as z:
        z.writestr("My ROM.gba", rom)
    check(O.drop_kept("AAME") and not O.ready(a) and not O.drop_kept("AAME"), "removed: gone, and only once")
    O.keep([a], os.path.join(folder, "chosen-0.zip"))
    check(O.ready(a) and os.listdir(O.KEPT) == ["AAME.rom"], "out of a zip: unpacked, nothing else stays")
    said = refusal(lambda: O.keep([a], os.path.join(folder, "chosen-0.zip"), cancel=lambda: True))
    check(said == "stopped" and O.ready(a) and os.listdir(O.KEPT) == ["AAME.rom"], "stopped while it is unpacked: as before")
    for n in ("AAME.rom.new", "hod-dump-x1.rom"):
        with open(os.path.join(O.KEPT, n), "wb") as f:
            f.write(b"half")
    O.sweep_kept()
    check(os.listdir(O.KEPT) == ["AAME.rom"], "what was cut off is swept, the copy stays")
    with open(os.path.join(O.KEPT, "AAME.rom"), "r+b") as f:
        f.seek(0x410)
        f.write(b"spoiled")
    check(not O.ready(a), "a copy that was damaged since is seen")
    check(refusal(lambda: O.kept_path("../x")) and refusal(lambda: O.kept_path("aame")), "only a game's code names a file")
    O.drop_kept("AAME")
    O.KEPT = None


def packed(made, rom, keys):
    """[a chapter's recipe with these imported enemies]: as the Level Editor packs them for others."""
    from hodlib import customenemies, enemyimport, enemylib, toolcaps
    from hodlib.scratch import ownrom, scriptkind  # noqa: F401
    real, toolcaps.has_feature = toolcaps.has_feature, lambda *_a, **_k: True
    top = tempfile.mkdtemp(dir=made)
    ownrom.KEPT, lib = os.path.join(top, "roms"), enemylib.LIB
    try:
        entries = []
        for _key, eid, _path, _left in enemyimport.import_to(rom, keys, top):
            enemylib.LIB = os.path.join(top, "library")
            e = enemylib.load(eid)
            entries.append(dict(enemylib.to_level(e)[0], id=eid))
            enemylib.LIB = lib
        from hodlib import scriptenemies
        enemylib.LIB = os.path.join(top, "library")
        entries = scriptenemies.complete({"custom_enemies": entries})["custom_enemies"]
        ownrom.keep([scriptenemies.def_of(e)["own"] for e in entries], shutil.copy(rom, os.path.join(top, "copy.gba")))
        customenemies.write_recipe(os.path.join(top, "package"), {"version": 1, "enemies": entries}, shared=True)
        with open(os.path.join(top, "package", *customenemies.RECIPE.split("/")), encoding="utf-8") as f:
            return json.load(f)
    finally:
        enemylib.LIB, toolcaps.has_feature = lib, real
        for g in ownrom.kept_roms():
            ownrom.drop_kept(g)
        ownrom.KEPT = None


def on_the_phone(made, app, phone, rom):
    from hodlib.stage import SetFile
    at = C.App(app)
    cache = os.path.join(os.path.dirname(app), "cache")
    os.makedirs(cache, exist_ok=True)
    roms = os.path.join(at.data, "roms")

    def ask(title, data=None, name="chosen-0.gba"):
        p = os.path.join(cache, name)
        if data is None:
            shutil.copy(rom, p)
        else:
            with open(p, "wb") as f:
                f.write(data)
        return json.dumps({"id": at.row(title)["id"], "path": p})
    one = C.chapter(made, "bones.hodchapter", "Bones", UUIDS[1], set_data=SetFile().serialize(), recipe=packed(made, rom, ["cotm:skeleton_soldier", "cotm:forest_armor"]))
    two = C.chapter(made, "bears.hodchapter", "Bears", UUIDS[2], set_data=SetFile().serialize(), recipe=packed(made, rom, ["cotm:were_bear"]))
    plain = C.chapter(made, "plain.hodchapter", "Plain", UUIDS[3])
    r = phone("add_many", at.copies(one))
    row = at.row("Bones")
    check(r["ok"] and "your own copy of %s:" % NAME in r["text"] and "went wrong" not in r["text"], "it is added and says what it needs: %s" % r["text"])
    check(row and not row["on"] and row["rom"] == NAME and not row["problem"] and not at.folders() and not at.shown("roms"), "it waits on the list, out of the game")
    r = phone("put_in", row["id"])
    check(not r["ok"] and NAME in r["text"] and not at.folders(), "it can't be switched on before: %s" % r["text"])
    r = phone("add_many", at.copies(two, plain))
    check(r["ok"] and at.row("Plain")["on"] and not at.row("Bears")["on"] and at.row("Bears")["rom"], "another one waits too; an ordinary chapter goes in beside them")
    r = phone("prepare")
    check(r["ok"], "the game can start with chapters that wait: %s" % r["text"])
    with open(rom, "rb") as f:
        whole = f.read()
    for data, what, words in ((gba("AAMP"), "another edition", "another game or edition"), (whole[:-9] + b"translate", "a changed one", "changed, translated or damaged"), (b"x" * 999, "no ROM", "not your copy")):
        r = phone("take_rom", ask("Bones", data))
        check(not r["ok"] and words in r["text"] and NAME in r["text"] and "chosen" not in r["text"] and not at.cache() and not at.shown("roms") and at.row("Bones")["rom"],
              "%s: refused in words, no copy stays: %s" % (what, r["text"]))
    asked = ask("Bones", name="chosen-0.zip", data=b"")
    with zipfile.ZipFile(os.path.join(cache, "chosen-0.zip"), "w", zipfile.ZIP_DEFLATED) as z:
        z.write(rom, "secret name of mine.gba")
    with open(os.path.join(at.data, "stop"), "w"):
        pass
    r = phone("take_rom", asked)
    check(r["ok"] and "Stopped" in r["text"] and at.row("Bones")["rom"] and not at.cache() and not os.listdir(roms), "stopped: nothing is kept")
    if os.path.exists(os.path.join(at.data, "stop")):
        os.remove(os.path.join(at.data, "stop"))
    asked = ask("Bones", name="chosen-0.zip", data=b"")
    with zipfile.ZipFile(os.path.join(cache, "chosen-0.zip"), "w", zipfile.ZIP_DEFLATED) as z:
        z.write(rom, "secret name of mine.gba")
    r = phone("take_rom", asked)
    now = at.row("Bones"), at.row("Bears")
    check(r["ok"] and all(x["on"] and not x["rom"] and x["chapter"] for x in now) and "Bears" in r["text"], "the ROM, in a zip: both that waited are in the game: %s" % r["text"])
    check(at.shown("roms") == [{"game": "AAME", "name": NAME, "bytes": len(whole)}] and os.listdir(roms) == ["AAME.rom"] and not at.cache(), "one copy is kept for all, whole")
    store = os.path.join(at.data, "enemy-resources")
    check(not os.path.isdir(store) or not os.listdir(store), "no second copy for each enemy")
    pictures = [f for p in at.folders() for f in glob.glob(os.path.join(glob.escape(os.path.join(at.packages, p)), "data", "enemy", "DLL_*", "*.opd"))]
    check(len(pictures) == 3, "each enemy's pictures were made here (%d)" % len(pictures))
    r = phone("prepare")
    check(r["ok"], "ready to start: %s" % r["text"])
    phone("take_out", now[0]["id"])
    check(not at.row("Bones")["on"] and not at.row("Bones")["rom"], "out of the game: it needs no file again")
    made_ = os.path.join(at.data, "enemy-made")
    kept = {f: os.stat(os.path.join(made_, f)) for f in os.listdir(made_)}
    check(len(kept) == 3 and all(f.endswith(".made") for f in kept), "the finished pictures of all three are kept beside the ROM (%d)" % len(kept))
    check(phone("put_in", now[0]["id"])["ok"] and at.row("Bones")["on"], "and in again")
    again = {f: os.stat(os.path.join(made_, f)) for f in os.listdir(made_)}
    check(set(again) == set(kept) and sum(again[f].st_mtime_ns != kept[f].st_mtime_ns for f in kept) == 2 and all(again[f].st_ino == kept[f].st_ino for f in kept),
          "with its two kept ones, none made anew")
    check(not glob.glob(os.path.join(glob.escape(os.path.join(os.path.dirname(at.data), "OpenHoD")), "**", "*.made"), recursive=True), "none in the save folder")
    r = phone("add_many", at.copies(C.chapter(made, "more.hodchapter", "More", UUIDS[4], set_data=SetFile().serialize(), recipe=packed(made, rom, ["cotm:grizzly"]))))
    check(r["ok"] and at.row("More")["on"] and "copy" not in r["text"], "a third chapter goes in at once")
    r = phone("drop_rom", "AAME")
    check(r["ok"] and NAME in r["text"] and not at.shown("roms") and not os.listdir(roms) and at.row("Bones")["on"] and not at.row("Bones")["rom"], "the copy is removed: the chapters stay in the game: %s" % r["text"])
    check(not os.listdir(made_), "and what was made from it went with it")
    check(not phone("drop_rom", "AAME")["ok"] and not phone("drop_rom", "../../assets")["ok"], "nothing else can be removed that way")
    check(phone("prepare")["ok"] and at.row("Bones")["on"], "the game still starts with them")
    phone("take_out", at.row("Bones")["id"])
    check(at.row("Bones")["rom"] == NAME, "taken out: now it needs the file again")
    newer = C.chapter(made, "bears2.hodchapter", "Bears", UUIDS[2], set_data=SetFile().serialize(), recipe=packed(made, rom, ["cotm:were_bear", "cotm:were_wolf"]))
    r = phone("add_many", at.copies(newer))
    check(r["ok"] and at.row("Bears")["on"] and at.row("Bears")["rom"] == NAME, "a newer version of one in the game: that one stays in until the file is chosen: %s" % r["text"])
    shutil.copy(rom, os.path.join(roms, "AAME.rom"))      # (as after a process that Android ended: the copy is kept, the new version not yet put in)
    phone("list")
    check(at.row("Bears")["on"] and "older version" in at.row("Bears")["problem"] and not at.row("Bears")["rom"], "cut off between the copy and the game: the list says that the older version is still in")
    phone("take_out", at.row("Bears")["id"])
    r = phone("put_in", at.row("Bears")["id"])
    bears = [json.load(open(f, encoding="utf-8")) for p in at.folders() for f in glob.glob(os.path.join(glob.escape(os.path.join(at.packages, p)), "data", "enemy", "custom_enemies.json"))]
    check(r["ok"] and not at.row("Bears")["problem"] and any(len(b["enemies"]) == 2 and "Were-wolf" in str(b) for b in bears), "off and on again: the new version is in: %s" % r["text"])
    phone("drop_rom", "AAME")
    phone("take_out", at.row("Bears")["id"])
    r = phone("take_rom", ask("Bears"))
    check(r["ok"] and at.row("Bears")["on"] and not at.row("Bears")["rom"] and "Bones" not in r["text"] and not at.row("Bones")["on"], "then the new one is in; one the player took out stays out: %s" % r["text"])
    phone("drop", at.row("Bones")["id"])
    check(not at.row("Bones") and len(at.files("mods")) == 3, "removed from the list with its file (%s)" % at.files("mods"))
    # a friend's level, in the files a room's host sent, without the ROM here
    from modloader import modlist
    phone("drop_rom", "AAME")
    c = C.chapter(made, "friend.hodchapter", "Friend", UUIDS[5], set_data=SetFile().serialize(), recipe=packed(made, rom, ["cotm:skeleton_knight"]))
    h = modlist.pack_hash(c)
    entry = {"package": 24, "chapter": 24, "title": "Friend", "uuid": UUIDS[5], "game_sha256": "0" * 64, "pack_sha256": h, "file": "files/%s.hodchapter" % h}
    modlist.write(os.path.join(at.data, "host_files.hodlist"), {"format": "hodlist", "format_version": 1, "chapters": [entry], "game_mods": [], "official_dlc": []}, {entry["file"]: c})
    r = phone("add_host")
    check(r["ok"] and at.row("Friend") and not at.row("Friend")["on"] and at.row("Friend")["rom"] == NAME and "your own copy of %s:" % NAME in r["text"], "a friend's level waits on the list with the same words: %s" % r["text"])
    r = phone("take_rom", ask("Friend"))
    check(r["ok"] and at.row("Friend")["on"] and at.row("Friend")["chapter"] == 24, "with the file it goes in at the host's number: %s" % r["text"])
    r = phone("take_rom", json.dumps({"id": "nothing", "path": os.path.join(cache, "none")}))
    check(not r["ok"] and "went wrong" not in r["text"], "a chapter that is gone: %s" % r["text"])
    with open(phone.log, encoding="utf-8", errors="replace") as f:
        log = f.read()
    check("secret name" not in log and "chosen-0" not in log, "the log names no file of the player's")


DS_NAME, DS_CODE = "Castlevania: Order of Ecclesia (USA)", "YR9E"
NEXT = ("enemy-lets-go", "enemy-ends-with-parent", "enemy-shot-brakes", "enemy-shot-struck", "enemy-shot-ends-with-enemy", "enemy-attack-element", "enemy-parts")   # (features the stamp may lack)
DS_MEMORY = 400     # (MB: what the app's Python may hold at most while it makes DS enemies; a phone ends a process that takes far more)


def peak(pid):
    """The most memory that process has held, in MB (0: this system doesn't say)."""
    if os.name != "nt":
        try:
            with open("/proc/%d/status" % pid, encoding="ascii") as f:
                return next(int(x.split()[1]) >> 10 for x in f if x.startswith("VmHWM"))
        except OSError:
            return 0
    import ctypes
    from ctypes import wintypes

    class Counters(ctypes.Structure):
        _fields_ = [("cb", wintypes.DWORD), ("faults", wintypes.DWORD)] + [(n, ctypes.c_size_t) for n in "peak now a b c d page page_peak".split()]
    k, c = ctypes.WinDLL("kernel32"), Counters()
    k.OpenProcess.restype = wintypes.HANDLE
    h, c.cb = k.OpenProcess(0x410, False, pid), ctypes.sizeof(Counters)
    ctypes.WinDLL("psapi").GetProcessMemoryInfo(wintypes.HANDLE(h), ctypes.byref(c), c.cb)
    k.CloseHandle(wintypes.HANDLE(h))
    return c.peak >> 20


def a_ds_game(made, app, phone, given, gba_rom):
    """The same with a DS game: 64 MB, hundreds of files in it, sounds out of its sound archive, enemies with parts of their own."""
    from hodlib import dumps
    from hodlib.stage import SetFile
    at, cache, stamp = C.App(app), os.path.join(os.path.dirname(app), "cache"), os.path.join(app, "openhod.json")
    os.makedirs(cache, exist_ok=True)
    rom = dumps.unpacked_rom(given, "nds-rom", made) or given

    def ask(title, name="chosen-0.nds", change=None):
        p = os.path.join(cache, name)
        if name.endswith(".zip"):
            with zipfile.ZipFile(p, "w", zipfile.ZIP_DEFLATED, compresslevel=1) as z:
                z.write(rom, "secret name of mine.nds")
        else:
            shutil.copy(rom, p)
        if change:
            with open(p, "r+b") as f:
                f.seek(change[0])
                f.write(change[1])
        return json.dumps({"id": at.row(title)["id"], "path": p})

    def features(more=(), less=()):
        with open(stamp, encoding="utf-8") as f:
            s = json.load(f)
        s["features"] = sorted((set(s["features"]) | set(more)) - set(less))
        with open(stamp, "w", encoding="utf-8") as f:
            json.dump(s, f)
    keys = ["ooe:ladycat", "ooe:bitterfly", "ooe:white_dragon", "ooe:spectral_sword"]
    recipe = packed(made, rom, keys)
    want = {e["name"]: e for e in recipe["enemies"]}
    big = C.chapter(made, "castle.hodchapter", "Castle", UUIDS[6], set_data=SetFile().serialize(), recipe=recipe)
    features(NEXT)
    r = phone("add_many", at.copies(big))
    check(r["ok"] and "your own copy of %s:" % DS_NAME in r["text"] and at.row("Castle")["rom"] == DS_NAME and not at.row("Castle")["on"], "it waits and says what it needs: %s" % r["text"])
    with open(rom, "rb") as f:
        f.seek(0x20)
        code_at = int.from_bytes(f.read(4), "little")
    for change, words in (((12, b"YR9P"), "another game or edition"), ((code_at + 0x4000, b"translated"), "changed, translated or damaged")):
        r = phone("take_rom", ask("Castle", change=change))
        check(not r["ok"] and words in r["text"] and DS_NAME in r["text"] and not at.cache() and not at.shown("roms"), "refused in words, nothing stays: %s" % r["text"])
    before = peak(phone.p.pid)
    r = phone("take_rom", ask("Castle", "chosen-0.zip"))
    check(r["ok"] and at.row("Castle")["on"] and at.shown("roms") == [{"game": DS_CODE, "name": DS_NAME, "bytes": os.path.getsize(rom)}] and not at.cache(), "out of a zip: in the game, one copy is kept: %s" % r["text"])
    held = peak(phone.p.pid)
    print("      memory at most: %d MB before, %d MB with the DS game" % (before, held), flush=True)
    check(held < DS_MEMORY, "the app's Python never held more than %d MB (%d)" % (DS_MEMORY, held))
    top = next(p for p in (os.path.join(at.packages, n) for n in at.folders()) if os.path.isfile(os.path.join(p, "data", "enemy", "custom_enemies.json")))
    with open(os.path.join(top, "data", "enemy", "custom_enemies.json"), encoding="utf-8") as f:
        got = {e["name"]: e for e in json.load(f)["enemies"]}
    check(set(got) == set(want) and all(got[n].get(k) == e.get(k) for n, e in want.items() for k in ("hp", "attack", "defense", "resist", "exp")), "each with its own numbers: %s" % {n: (e.get("hp"), e.get("attack")) for n, e in got.items()})
    for n, e in want.items():
        d, name = os.path.join(top, "data", "enemy", e["own"]["name"]), e["own"]["name"]
        kinds = {os.path.splitext(f)[1]: os.path.getsize(os.path.join(d, f)) for f in os.listdir(d)}
        with open(os.path.join(d, "ai.lua"), encoding="utf-8") as f:
            script = f.read()
        check(all(kinds.get(k, 0) > 100 for k in (".opd", ".col", ".csr")) and script.replace("\r\n", "\n").strip() == e["own"]["def"]["lua"].replace("\r\n", "\n").strip(), "%s: pictures and its script are there" % n)
    banks = glob.glob(os.path.join(glob.escape(top), "data", "sound", "VX_ENEMY_*.xwb"))
    check(len(banks) == sum(1 for e in want.values() if e.get("sounds")) > 0 and all(os.path.getsize(f) > 4000 for f in banks), "sounds of each that has some (%d)" % len(banks))
    check(phone("prepare")["ok"], "ready to start")
    phone("take_out", at.row("Castle")["id"])
    features(less=["enemy-parts"])
    r = phone("put_in", at.row("Castle")["id"])
    check(not r["ok"] and "went wrong" not in r["text"] and "newer OpenHoD" in r["text"] and not at.row("Castle")["on"], "an app whose game can't do that yet says so: %s" % r["text"])
    features(NEXT)
    check(phone("put_in", at.row("Castle")["id"])["ok"] and at.row("Castle")["on"], "with the newer one it goes in, and no file is asked for")
    if os.path.isfile(gba_rom):     # (enemies of two games in one level: one file after the other)
        two = {"version": 1, "enemies": packed(made, rom, ["ooe:winged_guard"])["enemies"] + packed(made, gba_rom, ["cotm:skeleton"])["enemies"]}
        phone("drop_rom", DS_CODE)
        r = phone("add_many", at.copies(C.chapter(made, "both.hodchapter", "Both", UUIDS[7], set_data=SetFile().serialize(), recipe=two)))
        check(r["ok"] and NAME in r["text"] and DS_NAME in r["text"], "two games: both are named: %s" % r["text"])
        first = at.row("Both")["rom"]
        for n in (first, DS_NAME if first == NAME else NAME):
            check(at.row("Both")["rom"] == n and not at.row("Both")["on"], "it asks for %s" % n)
            if n == NAME:
                shutil.copy(gba_rom, os.path.join(cache, "chosen-0.gba"))
                r = phone("take_rom", json.dumps({"id": at.row("Both")["id"], "path": os.path.join(cache, "chosen-0.gba")}))
            else:
                r = phone("take_rom", ask("Both"))
            check(r["ok"], "taken: %s" % r["text"])
        check(at.row("Both")["on"] and len(at.shown("roms")) == 2, "with both it is in the game")
    with open(phone.log, encoding="utf-8", errors="replace") as f:
        check("secret name" not in f.read(), "the log names no file of the player's")


def main():
    top = T.main_checkout()
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    found = glob.glob(os.path.join(glob.escape(top), "work", "cotm_rom", "*.gba"))
    ap.add_argument("--rom", default=os.environ.get("HOD_COTM_ROM") or (found[0] if found else ""))
    nds = glob.glob(os.path.join(glob.escape(top), "Castlevania - Order of Ecclesia (USA)*.zip"))
    ap.add_argument("--nds", default=os.environ.get("HOD_OOE_ROM") or (nds[0] if nds else ""))
    ap.add_argument("--part", choices=("gba", "nds"))
    ap.add_argument("--game", default=os.path.join(top, "game", "game-data"))
    ap.add_argument("--dlc", default=os.path.join(top, "recomps", "gamefiles", "user"))
    ap.add_argument("--stamp", default=os.path.join(top, "recomps", "hodfork", "game_train24m", "openhod.json"))
    a = ap.parse_args()
    with tempfile.TemporaryDirectory(prefix="phoner_") as tmp:
        if "HOD_PATHS_JSON" not in os.environ:      # (a chapter is only made beside the game its art comes from; the phone gets none of this)
            os.environ["HOD_PATHS_JSON"] = os.path.join(tmp, "paths.json")
            with open(os.environ["HOD_PATHS_JSON"], "w", encoding="utf-8") as f:
                json.dump({"exe": os.path.join(os.path.dirname(a.stamp), "OpenHoD.exe"), "game_data": a.game, "content_root": a.dlc}, f)
        if a.part != "nds":
            kept_copy(os.path.join(tmp, "unit"))
        parts = [p for p, f in (("gba", a.rom), ("nds", a.nds)) if a.part in (None, p) and os.path.isfile(f)]
        if not (parts and os.path.isfile(os.path.join(a.game, "default.xex")) and os.path.isfile(a.stamp)):
            print("skip the rest: the ROMs, the game's files or an OpenHoD build are not here")
            parts = []
        elif not a.part and len(parts) == 1:
            print("only the %s part: the other ROM is not here" % parts[0])
        if parts:
            T.LOOP = C.LOOP
            T.tell_letters_apart(tmp)
            tools = os.path.join(tmp, "tools_unpacked")
            phone_tools.make(os.path.join(tmp, "tools.zip"))
            with zipfile.ZipFile(os.path.join(tmp, "tools.zip")) as z:
                z.extractall(tools)
        for part in parts:      # (an app folder of its own for each)
            app, made = os.path.join(tmp, part, "app"), os.path.join(tmp, part, "made")
            os.makedirs(made)
            T.app_folder(app, a.game, a.dlc, a.stamp)
            phone, failed = T.Phone(app, tools, python=("-I",)), len(T.FAILS)
            try:
                if part == "gba":
                    on_the_phone(made, app, phone, a.rom)
                else:
                    a_ds_game(made, app, phone, a.nds, a.rom)
            finally:
                phone.close()
            if len(T.FAILS) > failed:
                with open(phone.log, encoding="utf-8") as f:
                    print(f.read()[-6000:])
    print("\n%s" % ("%d FAILED: %s" % (len(T.FAILS), T.FAILS) if T.FAILS else "all passed"))
    return 1 if T.FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
