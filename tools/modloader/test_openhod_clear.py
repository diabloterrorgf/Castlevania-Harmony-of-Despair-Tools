"""Offline test of the Mod Loader changing a save itself: Clear Save Data on an OpenHoD save (the stock block plus an area
that keeps a mod chapter's records by UUID; modloader.clear_options, clear_selected, hodlib/saveclear.py), and Import a
save / Clear with a level editor Play's save still to be put back (modloader.put_play_save_back). Made-up saves in
temporary folders; nothing is started.

  .venv/Scripts/python.exe -I tools/modloader/test_openhod_clear.py
"""
import json
import os
import shutil
import struct
import sys
import tempfile
import traceback
import types
import uuid
import zipfile

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from hodlib import chapterpack, charsave, identity, modstores, savebackups, saveconvert as sc, saveparts, saveremap as sr, test_saveparts as T  # noqa: E402
from modloader import hodmods, modloader as ml  # noqa: E402

RESULTS = []
TOP = tempfile.mkdtemp(prefix="openhod_clear_")
XUID = "B13EBABEBABEBABE"
U12, U40, U41, GONE = (str(uuid.uuid4()) for _ in range(4))   # chapters 12, 40, 41 (nothing saved), one no longer installed
CLEAN = {"high_score": [-1, -1], "best_time": [600000, 600000], "bgm": [0, 0, 0], "bgm_flags": [0, 0, 0], "music": None}


def check(cond, what, detail=""):
    RESULTS.append(bool(cond))
    print("%s %s%s" % ("ok  " if cond else "FAIL", what, "" if cond or detail == "" else "  -> %r" % (detail,)))


def run(test):
    """One test; an exception is a failure, and the others still run."""
    print("-- " + (test.__doc__ or test.__name__))
    try:
        test()
    except Exception:  # noqa: BLE001
        check(False, test.__name__, traceback.format_exc()[-700:])


def refused(fn):
    try:
        fn()
    except chapterpack.PackError as e:
        return str(e)
    return None


def write(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(data)


def read(path):
    with open(path, "rb") as f:
        return f.read()


def loader(name, fork):
    """The Mod Loader on empty temporary folders, with a game (fork: an OpenHoD copy) -> (cfg, the save's path)"""
    root = os.path.join(TOP, name)
    ml.DATA = os.path.join(root, "loader_data")
    ml.IMPORTS, ml.MUSIC_DIR = os.path.join(ml.DATA, "imports"), os.path.join(ml.DATA, "music")
    game = os.path.join(root, "game")
    cfg = {"exe": os.path.join(game, "harmonyrecomp.exe"), "content_root": os.path.join(root, "content")}
    write(cfg["exe"], b"MZ")
    if fork:
        write(os.path.join(game, "hodfork.json"), json.dumps({"hodfork": 1, "version": "0.14.0-hod.1"}).encode())
        write(os.path.join(game, "hodmods", "identity.txt"), ("# number uuid name\nchapter 12 %s Twelve\nchapter 40 %s Forty\nchapter 41 %s "
                                                              "Forty-one\n" % (U12, U40, U41)).encode())
    for d in (ml.DATA, ml.marketplace(cfg), ml.headers_dir(cfg), os.path.join(root, "nomods")):
        os.makedirs(d)
    ml.game_running = lambda: False
    modstores.game_running = lambda running=None: False
    ml.gamepaths.detect = lambda: {"exe": None, "content_root": None, "game_data": None, "layout": "defaults"}
    ml.game_data_dir = lambda cfg: None
    ml.HODMODS = hodmods.Mods(os.path.join(root, "nomods"), ml.DATA, ml._load, ml._store, ml.game_data_dir,
                              lambda c: ml.marketplace(c) if c.get("content_root") else None, lambda c: ml.save_folders(c))
    ml._store("config.json", cfg)
    return cfg, os.path.join(cfg["content_root"], XUID, ml.TITLE_ID, "00000001", "dchd_savedata", "savedata.dat")


def stock_reset(d, n, cleared=False):
    """Chapter n's records of a stock block as Clear leaves them (written out here, not with the code under test)."""
    for h in (0, 1):
        struct.pack_into(">i", d, sr.HIGH_SCORE + 8 * (n - 1) + 4 * h, -1)
        struct.pack_into(">i", d, sr.BEST_TIME + 8 * (n - 1) + 4 * h, 600000)
        if cleared:
            d[sr.CLEARED + 2 * (n - 1) + h] = 0
    d[sr.MUSIC + 12 * (n - 1):sr.MUSIC + 12 * n] = bytes(12)
    d[sr.MUSIC_SET + 3 * (n - 1):sr.MUSIC_SET + 3 * n] = bytes(3)


def stock():
    """A stock block where no byte that Clear must keep is 0, and every chapter has records."""
    d = bytearray((i * 7 + 3) % 251 + 1 for i in range(sr.SAVE_SIZE))
    for n in range(1, 33):
        for h in (0, 1):
            struct.pack_into(">i", d, sr.HIGH_SCORE + 8 * (n - 1) + 4 * h, 1000 * n + h)
            struct.pack_into(">i", d, sr.BEST_TIME + 8 * (n - 1) + 4 * h, 9000 + n)
            d[sr.CLEARED + 2 * (n - 1) + h] = 1
        for s in range(3):
            struct.pack_into(">I", d, sr.MUSIC + 12 * (n - 1) + 4 * s, 0xA0000000 + 16 * n + s)
            d[sr.MUSIC_SET + 3 * (n - 1) + s] = 1
    return d


def record(u, k):
    return {"uuid": u, "high_score": [100 + k, 200 + k], "best_time": [3000 + k, 4000 + k], "bgm": [11 + k, 0, 13 + k], "bgm_flags": [1, 0, 1],
            "cleared": [1, 1], "music": str(uuid.UUID(int=77 + k))}


def openhod(entries, block=None):
    other = bytes(range(1, 200))
    return bytes(block if block is not None else stock()) + sc.build_area(
        [(b"OHIT", 1, 1, other), (sc.CHUU, 1, 1, sc.encode_chuu(entries)), (b"ZZZZ", 9, 0, other[::-1])])


def entries(changed=None, cleared=False):
    """The area's chapter records; `changed`: that UUID's as Clear leaves it."""
    out = [record(u, k) for k, u in enumerate((GONE, U12, U40))]
    return [dict(e, **CLEAN, **({"cleared": [0, 0]} if cleared else {})) if e["uuid"] == changed else e for e in out]


def test_openhod():
    """Clear Save Data on an OpenHoD save"""
    _cfg, save = loader("openhod", True)
    whole = openhod(entries())
    write(save, whole)
    check(sc.is_openhod(whole), "(an OpenHoD save)")
    o = ml.clear_options(save)
    groups = {g["id"]: g for g in o["groups"]}
    check(set(groups) <= {"chapter", "official", "store"} and {"chapter", "official"} <= set(groups), "an area whose items can't be read: only chapters and the base game's are offered", sorted(groups))
    items = {i["key"]: i for i in groups["chapter"]["items"]}
    check({k for k, i in items.items() if not i["empty"]} == {"chapter:12", "chapter:40"}, "its chapters by the game's identity file, also above 32", {k: i["empty"] for k, i in items.items()})
    check(items.get("chapter:41", {}).get("empty") is True, "a chapter it has no record of has nothing to clear")
    text = json.dumps(items["chapter:40"])
    check("102" in text and "202" in text and "1000" not in text, "chapter 40's own scores are shown (from the area)", text[:200])
    text = json.dumps(items["chapter:12"])
    check("101" in text and "12000" not in text, "chapter 12's too, not the stock block's", text[:200])
    check(any("can't be cleared in this save: OHIT" in n for n in o["notes"]) and read(save) == whole, "it is said why the rest isn't; looking changes nothing", o["notes"])

    r = ml.clear_selected(save, ["chapter:40"])
    want = openhod(entries(U40))
    check(read(save) == want, "chapter 40 cleared: its record in the area is reset, every other byte is as it was")
    check(os.path.isfile(r["backup"]) and read(r["backup"]) == whole and r["lines"], "with a backup of the save before", r)
    left = {i["key"]: i for g in ml.clear_options(save)["groups"] for i in g["items"]}
    check(left["chapter:40"]["detail"] == "only its cleared marks" and not left["chapter:40"]["change"] and left["chapter:12"]["change"],
          "then only its cleared marks are left, and chapter 12 as before", left["chapter:40"])

    write(save, whole)
    ml.clear_selected(save, ["chapter:12"])
    b = stock()
    stock_reset(b, 12)
    check(read(save) == openhod(entries(U12), b), "chapter 12: the area's record and the stock block's; cleared marks and all else stay")
    write(save, whole)
    ml.clear_selected(save, ["chapter:12"], {"chapter": True})
    b = stock()
    stock_reset(b, 12, True)
    check(read(save) == openhod(entries(U12, True), b), "with \"mark as not cleared\": those marks too")
    write(save, whole)
    ml.clear_selected(save, ["chapter:40"], True)
    check(read(save) == openhod(entries(U40, True)), "chapter 40 with it: in the area alone")
    write(save, whole)
    ml.clear_selected(save, ["official:3"], {"chapter": True})
    b = stock()
    stock_reset(b, 3)
    check(read(save) == openhod(entries(), b), "official chapter 3: the stock block, the area untouched; the other group's option isn't used")

    write(save, whole)
    for k in ("chapter:20", "items:x", "kills:x", "seat:12"):
        check((refused(lambda: ml.clear_selected(save, [k])) or "").startswith("nothing was cleared") and read(save) == whole, "%s is not offered: refused, nothing changed" % k)   # noqa: B023
    write(save, whole[:-5])
    check(refused(lambda: ml.clear_options(save)) and refused(lambda: ml.clear_selected(save, ["official:3"])) and read(save) == whole[:-5], "a damaged area: refused, nothing changed")


def know(names, owners):
    """The Mod Loader's identity.json: what it has seen installed at some time (mods on, off and removed)."""
    def add(cat):
        for u, n in names.items():
            cat.see(u, KINDS.get(u, "mod"), n, owners.get(u))
    identity.Catalog.update(os.path.join(ml.DATA, "identity.json"), add)


KINDS = dict({u: "item" for u in (T.A1, T.A2, T.B1)}, **{u: "character" for u in (T.C1, T.C2)}, **{u: "enemy" for u in (T.E1, T.E2, T.E3)})


def test_parts():
    """mods' items, characters and enemy records of an OpenHoD save (hodlib/saveparts.py; its bytes: test_saveparts.py)"""
    _cfg, save = loader("parts", True)
    whole = T.save()
    write(save, whole)
    know(T.NAMES, T.OWN)
    o = ml.clear_options(save)
    by = {g["id"]: {i["key"]: i for i in g["items"]} for g in o["groups"]}
    check([g["id"] for g in o["groups"]] == ["chapter", "char", "items", "kills", "store", "official"] and not o["notes"], "items, characters and enemy records are offered apart, no note", (list(by), o["notes"]))
    check(set(by["items"]) == {"items:" + T.MOD_A, "items:" + T.MOD_B, "items:unknown"} and by["items"]["items:" + T.MOD_A]["label"] == "Mod A",
          "by mod, though none of them is installed; what nobody knows apart", by["items"])
    check(set(by["char"]) == {"char:" + T.C1, "char:" + T.C2} and set(by["kills"]) == {"kills:" + T.MOD_A, "kills:" + T.MOD_B}, "its characters and enemies", (by["char"], by["kills"]))
    check(read(save) == whole, "looking changes nothing")
    for keys, gone in ((["items:" + T.MOD_A], [T.A1, T.A2]), (["char:" + T.C2], [T.C2]), (["kills:" + T.MOD_B], [T.E3]), (["items:unknown", "kills:" + T.MOD_A], [T.LOST, T.E1, T.E2])):
        write(save, whole)
        r = ml.clear_selected(save, keys)
        check(read(save) == T.save(gone) and read(r["backup"]) == whole and len(r["lines"]) == len(keys), "%s: only that is gone, the save before is kept, a line for each" % ", ".join(k[:14] for k in keys), r)
    check({i["key"] for g in ml.clear_options(save)["groups"] if g["id"] in ("items", "kills") for i in g["items"]} == {"items:" + T.MOD_A, "items:" + T.MOD_B, "kills:" + T.MOD_B},
          "the dialog no longer lists what was cleared")
    write(save, whole)
    ml.game_running = lambda: True
    try:
        said = refused(lambda: ml.clear_selected(save, ["items:" + T.MOD_A]))
        check(said and "close the game" in said.lower() and read(save) == whole and ml.clear_options(save)["game_running"], "the game runs: refused, nothing changed", said)
    finally:
        ml.game_running = lambda: False
    before = sorted(os.listdir(os.path.join(ml.DATA, "save_backups")))
    replace, os.replace = os.replace, lambda *_a: (_ for _ in ()).throw(OSError(28, "No space left on device"))
    try:
        said = refused(lambda: ml.clear_selected(save, ["items:" + T.MOD_A]))
    finally:
        os.replace = replace
    check(said and read(save) == whole and [n for n in os.listdir(os.path.dirname(save))] == ["savedata.dat"], "the disk is full: said, the save as before, nothing half-made", (said, before))


def seat_save():
    """T.save() with the progress of two characters of an older game's save that nobody is named for, at the seats 13 and 14"""
    p = saveparts.Parts(T.save())
    for seat, seconds, worn in ((13, 7500, [(3, T.A1)]), (14, 60, [])):
        rows = bytes(60) + struct.pack(">I", seconds) + bytes(charsave.ROW_SIZE - 64)
        p.of(saveparts.OHCR).append({"char": saveparts.seat_uuid(seat), "version": 1, "rows": rows, "equips": worn, "mastery": [(T.A1, 33)] if worn else []})
    return p.build()


def with_characters():
    """The Mod Loader's list: one mod with the characters Rival and Newcomer"""
    man = {"characters": [{"uuid": T.C2, "name": "Rival", "package": "p"}, {"uuid": T.uid(0x2009), "name": "Newcomer", "package": "p"}], "packages": [{"id": "p"}]}
    ml.HODMODS.list = lambda cfg: [{"uuid": T.MOD_B, "title": "Mod B", "patch": types.SimpleNamespace(m=man)}, {"broken": True}]


def test_old_characters():
    """progress of an older game's save that nobody is named for"""
    _cfg, save = loader("oldchars", True)
    write(save, T.save())
    with_characters()
    know(T.NAMES, T.OWN)
    o = ml.clear_options(save)
    check(o["old_characters"] == [] and o["characters"] == [], "a save without any: nothing is offered")
    whole = seat_save()
    write(save, whole)
    o = ml.clear_options(save)
    check([(c["seat"], c["detail"]) for c in o["old_characters"]] == [(13, "played 2 h 5 min; wears Ring"), (14, "played 1 minute")], "each with its play time and what it wears", o["old_characters"])
    check([(c["name"], c["mod"]) for c in o["characters"]] == [("Newcomer", "Mod B"), ("Rival", "Mod B")] and read(save) == whole, "the characters of the mods in the list; looking changes nothing", o["characters"])
    new = T.uid(0x2009)
    r = ml.give_old_character(save, 13, new)
    by = {e["char"]: e for e in saveparts.Parts(read(save)).of(saveparts.OHCR)}
    check(r["name"] == "Newcomer" and read(r["backup"]) == whole, "given: a copy of the save before", r)
    check(by[new]["equips"] == [(3, T.A1)] and by[new]["mastery"] == [(T.A1, 33)] and by[new]["rows"][60:64] == struct.pack(">I", 7500) and saveparts.seat_uuid(13) not in by, "it has the play time, equipment and mastery")
    check([c["seat"] for c in ml.clear_options(save)["old_characters"]] == [14], "the other one is still offered")
    now = read(save)
    for what, fn in (("a character of no mod in the list", lambda: ml.give_old_character(save, 14, T.C1)), ("a seat with nothing", lambda: ml.give_old_character(save, 13, T.C2))):
        said = refused(fn)
        check(said and read(save) == now, "refused: " + what, said)
    ml.game_running = lambda: True
    try:
        check(refused(lambda: ml.give_old_character(save, 14, T.C2)) and read(save) == now, "the game runs: refused")
    finally:
        ml.game_running = lambda: False
    np = saveconvert_numbers(save)
    write(np, b"{}")
    said = refused(lambda: ml.give_old_character(save, 14, T.C2))
    check(said and "press Start once" in said and read(save) == now, "a save OpenHoD took over whose record is still beside it: Start first", said)
    os.remove(np)
    write(save, bytes(stock()))
    o = ml.clear_options(save)
    check(o["old_characters"] == [] and refused(lambda: ml.give_old_character(save, 13, T.C2)) and read(save) == bytes(stock()), "a save still in the older format: nothing offered, refused")


def saveconvert_numbers(save):
    return sc.numbers_path(os.path.abspath(os.path.join(os.path.dirname(save), *[".."] * 4)), XUID)


def test_stock():
    """a stock save as before"""
    for fork in (True,):
        _cfg, save = loader("stock%d" % fork, fork)
        write(save, bytes(stock()))
        groups = {g["id"]: g for g in ml.clear_options(save)["groups"]}
        check({"chapter", "music", "seat", "items", "kills", "store", "official"} <= set(groups), "every group is offered%s" % (" on an OpenHoD copy too" if fork else ""), sorted(groups))
        have = {i["key"] for i in groups["chapter"]["items"] if not i["empty"]}
        check(have == {"chapter:%d" % n for n in range(12, 33)}, "chapters 12-32", sorted(have))
        ml.clear_selected(save, ["chapter:12", "official:3"])
        b = stock()
        stock_reset(b, 12)
        stock_reset(b, 3)
        check(read(save) == bytes(b), "cleared as before, every other byte kept")


def test_swapped_then_cleared():
    """seats swapped in the old game, then a score cleared before the next start (B-tools-convert-seat-swap-after-clear)"""
    a, b, c, d = (str(uuid.UUID(int=0x3000 + n, version=4)) for n in range(4))
    for old in (False, True):   # (the page of today, and the older function)
        _cfg, save = loader("swapped%d" % old, True)
        data = stock()
        for s, n in ((12, 1), (13, 2)):
            charsave.write_rows(data, s, bytes([n]) * charsave.ROW_SIZE)
        write(save, bytes(data))
        np = saveconvert_numbers(save)
        # The record: a at 12, b at 13. In the game since: c came in for b, which waits, and a and c sit the other way round.
        sr.write_snapshot(np, {"character": {a: 12, b: 13}}, sr.sha256(b"before"))
        root = os.path.abspath(os.path.join(os.path.dirname(save), *[".."] * 4))
        charsave.write_file(charsave.rows_path(root, T.MOD_A, XUID), {d: {"rows": bytes([8]) * charsave.ROW_SIZE, "items": {}, "seat": None, "name": "D", "written": "2020-01-01 00:00:00"}})
        lst = charsave.characters_path(save, XUID)
        write(lst, json.dumps({"format": 1, "written": "", "save_sha256": sr.sha256(data), "seats": {"12": {"character": c, "mod": T.MOD_A}, "13": {"character": a, "mod": T.MOD_A}},
                               "bench": {u: {"mod": T.MOD_A, "rows": (bytes([n]) * charsave.ROW_SIZE).hex()} for u, n in ((b, 3), (d, 9))}}).encode())
        os.utime(lst, (1.7e9, 1.7e9))
        with open(os.path.join(os.path.dirname(lst), charsave.FILED_FILE), "w") as f:
            f.write(charsave._listed(lst, sr.sha256(data))["file_sha256"] + "\n")
        if old:
            ml.clear_chapters(save, [12])
        else:
            know({a: "Ann", c: "Cid", d: "Dan"}, {})
            by = {i["key"]: i["label"] for g in ml.clear_options(save)["groups"] if g["id"] == "seat" for i in g["items"]}
            check(by.get("seat:12") == "Id 12: Cid" and by.get("seat:13") == "Id 13: Ann", "the page names who sits there now", by)
            before = read(lst)
            r = ml.clear_selected(save, ["chapter:12", next(k for k in by if k.endswith(d))])
            with zipfile.ZipFile(r["mods_backup"]) as z:
                check(before in [z.read(n) for n in z.namelist() if n.endswith(charsave.CHARACTERS_FILE)], "the list as it was is in the backup of the mods' files", z.namelist())
        live = charsave.load_characters(save, XUID)
        check(live and {s: u for s, (u, _m) in live["seats"].items()} == {12: c, 13: a} and live["bench"][b][1] == bytes([3]) * charsave.ROW_SIZE, "the game's list of who sits where still counts", live)
        check(live and charsave._filed_in(os.path.dirname(lst), live) and os.path.getmtime(lst) == 1.7e9, "it counts as filed as before, with its time")
        check(live and live["bench"][d][1] == bytes([9 if old else 0]) * charsave.ROW_SIZE, "a character without a seat that was cleared stays cleared")
        nums, _filed, _notes = charsave.kept_rows(root, XUID, save, {"character": {a: 12, b: 13}})
        check(nums["character"] == {a: 13, c: 12}, "so each character has its own progress at the next start", nums)
    was, real = read(save), charsave.saveremap._write_atomic
    was_list = read(lst)

    def held(path, data):
        if path == lst:
            raise OSError("held by another program")
        return real(path, data)
    sr._write_atomic = held
    try:
        said = refused(lambda: ml.clear_selected(save, ["chapter:13"]))
    finally:
        sr._write_atomic = real
    check(said and read(save) == was and read(lst) == was_list, "the list can't be written: the save is as before", said)


def test_score_stays_cleared():
    """a level's score cleared in a save that "To stock" made, then back to OpenHoD (B-tools-cleared-score-comes-back)"""
    for old in (False, True):
        cfg, save = loader("scores%d" % old, True)
        root, ident = cfg["content_root"], os.path.join(os.path.dirname(cfg["exe"]), "hodmods", "identity.txt")
        ohmt = (sc.OHMT, 1, 1, sc.encode_ohmt({"numbers": [(sc.KIND_CHAPTER, 12, U12), (sc.KIND_CHAPTER, 13, GONE)]}))
        write(save, bytes(stock()) + sc.build_area([ohmt, (sc.CHUU, 1, 1, sc.encode_chuu([record(U12, 1), record(GONE, 2), record(U40, 3)]))]))
        sc.to_stock(save, root, XUID, ident)
        ext = sc.paths(root, XUID)[0]
        was, block = read(ext), read(save)
        os.utime(ext, (1.7e9, 1.7e9))
        if old:
            r = ml.clear_chapters(save, [12])
            check(read(r + ".kept-aside") == was, "what was kept aside is beside the backup")
        else:
            real, busy = sc.write_kept, []

            def held(path, data):
                if not busy:
                    busy.append(path)
                    raise OSError("held by another program")
                return real(path, data)
            sc.write_kept = held
            try:
                said = refused(lambda: ml.clear_selected(save, ["chapter:12"]))
            finally:
                sc.write_kept = real
            check(said and read(save) == block and read(ext) == was, "what is kept aside can't be written: all as before", said)
            r = ml.clear_selected(save, ["chapter:12"])
            with zipfile.ZipFile(r["mods_backup"]) as z:
                check(was in [z.read(n) for n in z.namelist()], "what was kept aside is in the backup of the mods' files", z.namelist())
        check(os.path.getmtime(ext) == 1.7e9, "its time stays")
        sc.to_openhod(save, root, XUID, ident)
        got = {e["uuid"]: e for t, _v, _f, d in sc.split_save(read(save))[1] if t == sc.CHUU for e in sc.decode_chuu(d)}
        check(got[U12] == dict(record(U12, 1), high_score=[-1, -1], best_time=[600000, 600000], bgm=[0] * 3, bgm_flags=[0] * 3, music=got[U12]["music"]),
              "the score stays cleared, the cleared marks stay", got[U12])
        check(all(got[u][f] == record(u, k)[f] for u, k in ((GONE, 2), (U40, 3)) for f in ("high_score", "best_time", "cleared")), "the other levels keep theirs", got)


def test_others_stay_cleared():
    """a character, a mod's items and an enemy's kills cleared in a save that "To stock" made, then back (B-tools-cleared-others-come-back)"""
    from hodlib import itemslots
    glyph = itemslots.KINDS["glyph"]
    first, shanoa, off = glyph.official, sc.official_uuid("character", 6), T.uid(0x3100)   # (off: an item whose mod was off)
    know(dict(T.NAMES), dict(T.OWN))
    for tick in ("char", "items", "kills", "rows"):
        cfg, save = loader("others_" + tick, True)
        root, ident = cfg["content_root"], os.path.join(os.path.dirname(cfg["exe"]), "hodmods", "identity.txt")
        know({**T.NAMES, off: "Off"}, {**T.OWN, off: T.MOD_A})
        b = bytearray(sc.STOCK_SIZE)
        rows = struct.pack(">15I", *[0] * 15) + struct.pack(">I", 900) + bytes([3]) * (charsave.ROW_SIZE - 64)
        rows = rows[:88] + bytes(200) + rows[288:]
        seated = tick != "rows"
        if seated:
            charsave.write_rows(b, 13, rows)
        b[sr.INVENTORY + glyph.base + first] = 0x23
        struct.pack_into(">I", b, sr.KILLS + 4 * 200, 7)
        nums = [(sc.KIND_ITEM, glyph.base + first, T.A1), (sc.KIND_ENEMY, 200, T.E1)] + ([(sc.KIND_CHARACTER, 13, T.C1)] if seated else [])
        ohcr = saveparts._enc_ohcr([{"char": c, "version": 1, "rows": rows, "equips": [(3, T.A1)] if c == T.C1 else [], "mastery": [(T.A1, 44)] if c == T.C1 else []} for c in sorted((T.C1, T.C2))], 1)
        look = saveparts._enc_ohlk([{"char": T.C1, "rest": bytes(range(17))}], 1)
        write(save, bytes(b) + sc.build_area([
            (sc.OHMT, 1, 1, sc.encode_ohmt({"numbers": nums})), (sc.OHIT, 1, 1, sc.encode_ohit_entry(T.A1, 0x23, [(shanoa, 500)]) + sc.encode_ohit_entry(off, 0x13, [(shanoa, 9)])),
            (sc.OHEN, 1, 1, b"".join(sc._ub(u) + struct.pack(">III", k, 1, 77) for u, k in ((T.E1, 7), (T.E3, 5)))), (sc.OHCR, 1, 0, ohcr), (saveparts.OHLK, 1, 0, look)]))
        sc.to_stock(save, root, XUID, ident)
        if not seated:
            charsave.write_file(charsave.rows_path(root, T.MOD_A, XUID), {T.C1: {"rows": rows, "items": {}, "seat": None, "name": "", "written": "2030-01-01 00:00:00"}})
        page = {i["key"]: i for g in ml.clear_options(save)["groups"] for i in g["items"]}
        key = {"char": "seat:13", "items": "items:" + T.OWN[T.A1], "kills": "kills:" + T.OWN[T.E1]}.get(tick) or next(k for k in page if k.startswith("rows:"))
        check(key in page, "the page offers %s" % key.split(":")[0], sorted(page))
        r = ml.clear_selected(save, [key])
        check(r["mods_backup"], "with a copy of what was kept aside")
        sc.to_openhod(save, root, XUID, ident)
        p = saveparts.Parts(read(save))
        chars, items, kills = {e["char"]: e for e in p.of(sc.OHCR)}, {e["item"]: e for e in p.of(sc.OHIT)}, {e["enemy"]: e["kills"] for e in p.of(sc.OHEN)}
        gone = tick in ("char", "rows")
        check((T.C1 in chars) != gone and T.C2 in chars, "%s: the character %s, the other one is there" % (tick, "stays cleared" if gone else "is there"), sorted(chars))
        check((T.A1 in items and items[T.A1]["byte"] == 0x23 and dict(items[T.A1]["mastery"]).get(shanoa) == 500) != (tick == "items") and items[off]["byte"] == 0x13, "%s: the item, and one the page didn't name" % tick, items)
        check(tick != "items" or not items.get(T.A1, {}).get("byte") and not items.get(T.A1, {}).get("mastery") and not chars[T.C1]["equips"] and not chars[T.C1]["mastery"], "%s: nothing of it is left" % tick)
        check(kills == {T.E1: 0 if tick == "kills" else 7, T.E3: 5}, "%s: the kills" % tick, kills)
        check([e["char"] for e in p.of(saveparts.OHLK)] == [T.C1], "%s: its look stays" % tick)


def test_kept_character_stays():
    """what "To stock" kept of a character stays when only an older copy of it is cleared"""
    from hodlib import saveclear
    rows = bytes(60) + bytes([3]) * 230
    for what, seats, ticked, gone in (("it has a seat, and the older file is ticked", {T.C1: 13}, ("a",), False), ("two files, one ticked", {}, ("a",), False),
                                      ("two files, both ticked", {}, ("a", "b"), True), ("its seat ticked, no file", {T.C1: 13}, ("seat:13",), True)):
        cfg, save = loader("keep%d" % len(RESULTS), True)
        root = cfg["content_root"]
        data = bytes(stock())
        write(save, data)
        sr.write_snapshot(saveconvert_numbers(save), {"character": seats}, sr.sha256(data))
        write(sc.paths(root, XUID)[0], sc.chunks_bytes([
            (sc.OHIT, 1, 1, sc.encode_ohit_entry(T.A1, 0x13, sorted([(T.C1, 5), (T.C2, 6)]))),
            (sc.OHCR, 1, 0, saveparts._enc_ohcr([{"char": c, "version": 1, "rows": rows, "equips": [], "mastery": []} for c in sorted((T.C1, T.C2))], 1))]))
        got = saveclear.kept_changes(save, XUID, ml.DATA, data, [k if ":" in k else "rows:%s:%s" % (k, T.C1) for k in ticked], False, lambda u: None,
                                     [(o, "", {T.C1: {}}) for o in ("a", "b")])
        there = {t: d for t, _v, _f, d in sc.parse_chunk_list(got[2])} if got else None
        check(there is None if not gone else {e["char"] for e in saveparts._dec_ohcr(there[sc.OHCR], 1)} == {T.C2} and sc.decode_ohit(there[sc.OHIT])[0]["mastery"] == [(T.C2, 6)],
              "%s: %s" % (what, "it goes, with its mastery, and nobody else's" if gone else "nothing is changed"), got)


def test_character_stays_cleared():
    """a mod character cleared in an OpenHoD save, then "To stock" and back (B-tools-cleared-character-comes-back)"""
    cfg, save = loader("staysaway", True)
    root = cfg["content_root"]
    write(save, T.save())
    know(T.NAMES, T.OWN)
    rows = charsave.rows_path(root, T.MOD_A, XUID)
    old = bytes(60) + bytes([5]) * 230
    charsave.write_file(rows, {u: {"rows": old, "items": {}, "seat": 13, "name": "", "written": "2020-01-01 00:00:00"} for u in (T.C1, T.C2)})
    r = ml.clear_selected(save, ["char:" + T.C2])
    check(set(charsave.load_file(rows)) == {T.C1} and r["mods_backup"], "its older progress from the old game goes too, into the backup", r)
    ident = os.path.join(os.path.dirname(cfg["exe"]), "hodmods", "identity.txt")
    sc.to_stock(save, root, XUID, ident)
    sc.to_openhod(save, root, XUID, ident)
    there = {e["char"] for e in saveparts.Parts(read(save)).of(saveparts.OHCR)}
    check(T.C2 not in there and T.C1 in there, "To stock and back: it stays cleared, the others are there", there)


def test_play_pending():
    """a level editor Play's save still to be put back"""
    cfg, save = loader("pending", True)
    before = bytes(stock())
    played = bytearray(before)
    for i in range(0x3E8, 0x3E8 + 40):
        played[i] = 0xEE   # (what the played game changed)

    def begin(pid=99999999):   # (its editor closed while the game ran: no process of that number)
        write(save, before)
        savebackups.play_begin(ml.HODMODS, cfg, ml.DATA, ml.save_folders(cfg), pid=pid)
        write(save, bytes(played))
        assert savebackups.play_pending(ml.DATA)

    def told(what, n=1):   # (the page's banner: modloader.LOADER_NOTES)
        got = ml.state(False, sync=False).get("loader_notes") or []
        check(len(got) == n and all("put back as it was before that Play" in t for t in got), what, got)
        del ml.LOADER_NOTES[:]

    begin()
    del ml.LOADER_NOTES[:]
    src = os.path.join(TOP, "friend.dat")
    friend = bytearray(before)
    friend[0x3E8] = 0x55
    write(src, bytes(friend))
    r = ml.import_save(save, src)
    check(read(save) == bytes(friend) and not savebackups.play_pending(ml.DATA), "Import a save: the imported one, and no put-back is left waiting")
    told("and the page is told that the Play's save was put back")
    check(read(r["backup"]) == before, "its backup is the save as before the Play (put back first)")
    ml.start_save_backup(cfg)
    check(read(save) == bytes(friend), "the next start leaves it")
    ml.import_save(save, src)
    told("Import a save with nothing to put back: nothing is told", 0)

    for what, clear in (("clear_chapters", lambda: ml.clear_chapters(save, [20])),
                        ("clear_selected", lambda: ml.clear_selected(save, ["chapter:20"]))):
        begin()
        clear()
        told(what + ": the page is told that the Play's save was put back")
        b = bytearray(before)
        stock_reset(b, 20)
        got = read(save)
        check(got[0x3E8:0x3E8 + 40] == before[0x3E8:0x3E8 + 40], what + ": the save of before the Play is what is cleared")
        check(got == bytes(b), what + ": chapter 20 is reset, all else as before the Play", [i for i in range(len(b)) if got[i] != b[i]][:6])
        ml.start_save_backup(cfg)
        check(read(save) == got, what + ": the next start doesn't bring the scores back")

    begin(os.getpid())   # (an editor that lives, its Play begun this moment)
    for what, fn in (("Import a save", lambda: ml.import_save(save, src)), ("clear_chapters", lambda: ml.clear_chapters(save, [20])),
                     ("clear_selected", lambda: ml.clear_selected(save, ["chapter:20"]))):
        said = refused(fn)
        check(said and "Play is starting the game" in said and read(save) == bytes(played), "%s while a Play is starting: refused, nothing changed" % what, said)
    told("and no put-back is told", 0)
    check(savebackups.play_pending(ml.DATA), "and that Play's put-back still waits")


def main():
    try:
        for t in (test_openhod, test_parts, test_old_characters, test_stock, test_swapped_then_cleared, test_score_stays_cleared, test_others_stay_cleared, test_kept_character_stays, test_character_stays_cleared, test_play_pending):
            run(t)
    finally:
        shutil.rmtree(TOP, ignore_errors=True)
    bad = RESULTS.count(False)
    print("test_openhod_clear: %d ok, %d failed" % (len(RESULTS) - bad, bad))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
