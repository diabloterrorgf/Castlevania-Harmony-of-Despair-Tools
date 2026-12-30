"""Offline test of what the Mod Loader does with files that are damaged, held by another program or put there by hand: its
own settings files (modloader._load, _set_aside), added .hodmod files (hodmods.py: list, add, remove), a profile that
names another mod of the same id (profiles.py), and the overlay style when the game was found by itself. Every folder is a
temporary one, the game is made up (test_mod2check.Loader), nothing is started.

  .venv/Scripts/python.exe -I tools/modloader/test_damaged_files.py
"""
import ctypes
import hashlib
import io
import json
import os
import shutil
import sys
import tempfile
import threading
import time
import traceback
import uuid
import zipfile
from ctypes import wintypes

sys.dont_write_bytecode = True
TOOLS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, TOOLS)
from hodlib import chapterpack, hodmod, test_mod2check, testmods2, txrc  # noqa: E402
from modloader import hodmods, modloader as ml, profiles  # noqa: E402

RESULTS = []
TOP = tempfile.mkdtemp(prefix="damaged_files_")
TXT, ARTS = "data/text/textres_en.txrc", "data/player/martialartsset.dat"

K32 = ctypes.WinDLL("kernel32", use_last_error=True)
K32.CreateFileW.restype = wintypes.HANDLE
K32.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD, wintypes.DWORD,
                            wintypes.HANDLE]
K32.CloseHandle.argtypes = [wintypes.HANDLE]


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


def refused(fn, kind):
    """The message fn() is refused with, or None; any other exception is said as such."""
    try:
        fn()
    except kind as e:
        return str(e) or "(no text)"
    except Exception as e:  # noqa: BLE001
        print("     (%s: %s)" % (type(e).__name__, str(e)[:200]))
    return None


def hold(path):
    """Another program has the file open and shares nothing. -> its handle"""
    h = K32.CreateFileW(path, 0x80000000, 0, None, 3, 0, None)
    assert h != wintypes.HANDLE(-1).value, "the file could not be held"
    return h


def write(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(data)


def read(path):
    with open(path, "rb") as f:
        return f.read()


# ================================================================ the loader's own files
def loader(name):
    """The Mod Loader on empty temporary folders -> the game's folder."""
    root = os.path.join(TOP, name)
    ml.DATA = os.path.join(root, "loader_data")
    ml.IMPORTS, ml.MUSIC_DIR = os.path.join(ml.DATA, "imports"), os.path.join(ml.DATA, "music")
    ml.WAIT_NOTE, ml.EDITOR_CHANGED = os.path.join(ml.DATA, "start_wait.json"), os.path.join(ml.DATA, "editor_changed.json")
    game, content = os.path.join(root, "game"), os.path.join(root, "content")
    write(os.path.join(game, "harmonyrecomp.exe"), b"MZ")
    cfg = {"exe": os.path.join(game, "harmonyrecomp.exe"), "content_root": content}
    for d in (ml.DATA, ml.marketplace(cfg), ml.headers_dir(cfg), os.path.join(root, "nomods")):
        os.makedirs(d)
    ml.game_running = lambda: False
    ml.gamepaths.detect = lambda: {"exe": None, "content_root": None, "game_data": None, "layout": "defaults"}
    ml.game_data_dir = lambda cfg: None
    ml.HODMODS = hodmods.Mods(os.path.join(root, "nomods"), ml.DATA, ml._load, ml._store, ml.game_data_dir,
                              lambda c: ml.marketplace(c) if c.get("content_root") else None, lambda c: ml.save_folders(c))
    ml._store("config.json", cfg)
    del ml.LOADER_NOTES[:]
    return cfg


def three(path):
    ml._store("mods.json", [{"id": n, "path": path + n, "title": n} for n in ("one", "two", "three")])
    return os.path.join(ml.DATA, "mods.json")


def titles():
    return [e["title"] for e in ml._load("mods.json", [])]


def bad_files():
    return sorted(f for f in os.listdir(ml.DATA) if ".bad-" in f)


def test_held():
    """a settings file another program holds"""
    loader("held")
    p = three("x")
    h = hold(p)
    t = time.time()
    threading.Timer(0.4, lambda: K32.CloseHandle(h)).start()
    got = titles()
    check(got == ["one", "two", "three"] and time.time() - t >= 0.3, "held for 0.4 s: waited for, and read whole", got)
    before = read(p)
    h = hold(p)
    try:
        t = time.time()
        said = refused(lambda: ml._load("mods.json", []), chapterpack.PackError)
        took = time.time() - t
    finally:
        K32.CloseHandle(h)
    check(said and "mods.json" in said and "another program" in said, "held on: an error that says so, never \"nothing there\"", said)
    check(1 < took < 20, "after a few seconds", took)
    check(read(p) == before and not bad_files() and not ml.LOADER_NOTES, "the file is as it was, not called damaged", bad_files())
    check(ml._load("nothing.json", {"a": 1}) == {"a": 1}, "a file that isn't there is the default at once")


def test_damaged():
    """a damaged settings file"""
    loader("damaged")
    p = three("x")
    whole = read(p)
    for what, raw in (("cut short", whole[:-20]), ("of another kind", b'{"a": 1}'), ("no text at all", b"\xff\xfe\x00\x81"),
                      ("nested too deep", b"[" * 200000)):
        for f in bad_files():
            os.remove(os.path.join(ml.DATA, f))
        del ml.LOADER_NOTES[:]
        write(p, raw)
        got = ml._load("mods.json", [])
        kept = bad_files()
        check(got == [] and len(kept) == 1 and read(os.path.join(ml.DATA, kept[0])) == raw, "%s: starts empty, the damaged file is kept beside it" % what, kept)
        check(len(ml.LOADER_NOTES) == 1 and "mods.json was damaged" in ml.LOADER_NOTES[0] and kept[0] in ml.LOADER_NOTES[0], "  and it is said, with where", ml.LOADER_NOTES)
        ml._store("mods.json", [{"id": "four", "path": "x", "title": "four"}])
        check(titles() == ["four"] and bad_files() == kept, "  the next change writes a new one, the kept file stays")
    st = ml.state(False, sync=False)
    check(ml.LOADER_NOTES[0] in st["loader_notes"], "the page's state has the note", st.get("loader_notes"))
    ml.PROFILES.save("P1", [])
    q = os.path.join(ml.DATA, "profiles.json")
    if os.path.isfile(q):
        write(q, read(q)[:-5])
        ml.PROFILES.save("P2", [])
        check([x["name"] for x in ml.PROFILES.read()["profiles"]] == ["P2"] and any(f.startswith("profiles.json") for f in bad_files()),
              "profiles.json too", bad_files())


def test_unconfigured():
    """a damaged settings file, no game chosen yet"""
    loader("unconfigured")
    ml._store("config.json", {})
    write(three("x"), b"{")
    ml._load("mods.json", [])
    st = ml.state(False, sync=False)
    check(not st["configured"], "(no game is chosen)")
    check(len(st.get("loader_notes") or []) == 1 and "mods.json was damaged" in st["loader_notes"][0], "the page's state has the note there too", st.get("loader_notes"))
    ml.LOADER_NOTES.extend("note %d" % i for i in range(30))
    check(ml.state(False, sync=False)["loader_notes"][-1] == "note 29", "with many, the newest are the ones sent")


def test_overlay():
    """the overlay style, the game found by itself"""
    cfg = loader("overlay")
    write(os.path.join(os.path.dirname(cfg["exe"]), "hodfork.json"), json.dumps({"hodfork": 1, "version": "0.14.0-hod.1"}).encode())
    ml.gamepaths.detect = lambda: dict(cfg, game_data=None, layout="package")
    os.remove(os.path.join(ml.DATA, "config.json"))
    style = {"panel": {"font": "5x7", "pct": 120}}
    ml._store("config.json", {"overlay_style": style})
    check(ml.config().get("auto") is True, "(the game is found by itself)")
    r = ml.game_settings_save({"harmony.save_location": "install"})
    c = ml._load("config.json", {})
    check("saves are now read from" in r["note"] and c.get("exe") == cfg["exe"], "Game settings' save folder changed: config.json follows", r["note"][:80])
    check(c.get("overlay_style") == style, "and keeps the overlay style", c)
    ml._store("config.json", {"overlay_style": style})
    real = ml.forkinstall.install
    ml.forkinstall.install = lambda *a, **k: {"exe": cfg["exe"]}
    try:
        ml.fork_install_do({"build": "b", "dest": "d"})
    finally:
        ml.forkinstall.install = real
    c = ml._load("config.json", {})
    check(c.get("overlay_style") == style and c.get("exe") == cfg["exe"] and "auto" not in c, "a new OpenHoD copy chosen: kept too", c)


# ================================================================ mod files
GAME = []   # (the made-up game's folders: one for all these tests, nothing writes there)


def made_up(name, feats=test_mod2check.FORK):
    tmp = os.path.join(TOP, name)
    os.makedirs(tmp)
    ld = test_mod2check.Loader(tmp, feats=feats)
    ld.cfg = {"exe": ld.exe, "content_root": ld.root}
    ld.m.restore_files = lambda cfg: []
    return ld


def v1(mid, version=1, **more):
    return dict({"format": "hodmod", "format_version": 1, "id": mid, "uuid": testmods2.uid(mid), "version": version, "title": mid,
                 "author": "Test", "needs": ["memory-patch"],
                 "groups": [{"id": "g", "when": "module:dllCharlotte.dll", "families": ["harmonyrecomp"], "writes": [
                     {"id": "w", "target": {"kind": "guest-module", "module": "dllCharlotte.dll", "rva": "0x30F8"},
                      "expect": "00", "write": "01"}]}]}, **more)


def packed(m, files=None):
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        z.writestr("hodmod.json", m if isinstance(m, str) else json.dumps(m))
        for n, d in (files or {}).items():
            z.writestr(n, d)
    return b.getvalue()


def damaged_mods():
    """[(what, the file's bytes)]"""
    good = packed(v1("bad"))
    flipped = bytearray(good)
    flipped[good.find(b"PK\x01\x02") + 6] = 0xFF   # (the version needed to open it)
    fam = v1("bad")
    fam["groups"][0]["families"] = [["harmonyrecomp"]]
    m2, f2 = testmods2.rusty(2)
    return [("half an emoji in the title", packed(v1("bad", title="Cool mod \ud83d"))),
            ("half an emoji, format 2", packed(dict(m2, id="bad", title="Cool mod \ud83d"), f2)),
            ("a flipped version byte in the zip", bytes(flipped)),
            ("JSON nested 200,000 deep", packed("[" * 200000)),
            ("a list in a group's families", packed(fam)),
            ("groups that is a number", packed(v1("bad", groups=3))),
            ("a list as a feature's id", packed(v1("bad", needs=["memory-patch", "pad-message-box"], features=[{"id": ["x"], "families": ["harmonyrecomp"]}]))),
            ("features that is text", packed(v1("bad", features="x"))),
            ("no bytes", b""), ("half a file", good[:200]), ("null for a manifest", packed("null"))]


def test_damaged_mods():
    """damaged .hodmod files beside a good one"""
    ld = made_up("mods")
    good, files = testmods2.nathan(1)
    ld.put((good, files))
    os.makedirs(ld.m.user_dir)
    p = os.path.join(ld.m.user_dir, "bad.hodmod")
    for what, data in damaged_mods():
        write(p, data)
        try:
            mods = ld.m.list(ld.cfg)
            json.dumps(ld.m.public(mods)).encode("utf-8")
            by = {m["id"]: m for m in mods}
            fine = by.get(good["id"], {}).get("enabled") and by.get("file:bad.hodmod", {}).get("broken") is True and by["file:bad.hodmod"]["reason"]
            said = refused(lambda: ld.m.add(data), hodmod.PatchError)   # noqa: B023
            ld.m.remove(ld.cfg, "file:bad.hodmod")
            check(fine and said and not os.path.exists(p), what + ": listed as broken beside the good mod, refused by Add, removed", (list(by), said))
        except Exception as e:  # noqa: BLE001
            check(False, what, "%s: %s" % (type(e).__name__, str(e)[:300]))
        if os.path.exists(p):
            os.remove(p)
    check([m["id"] for m in ld.m.list(ld.cfg)] == [good["id"]] and os.listdir(ld.m.user_dir) == [], "the good mod is left alone", os.listdir(ld.m.user_dir))


def test_saved_state():
    """odd saved settings of a mod"""
    ld = made_up("state")
    ld.put(testmods2.rusty(1))
    for s in ({"enabled": True, "options": ["a"]}, {"enabled": True, "options": "x"}, {"enabled": True, "options": {"behaviour-debug": []}},
              {"enabled": True, "options": 3, "order": "1"}):
        ld.store["hodmods.json"] = {"rusty-01": s}
        try:
            m = ld.m.list(ld.cfg)[0]
            check(m["id"] == "rusty-01" and m["enabled"] and isinstance(m["chosen"], dict), "%s: listed, on, with its own defaults" % json.dumps(s), m.get("chosen"))
        except Exception as e:  # noqa: BLE001
            check(False, json.dumps(s), "%s: %s" % (type(e).__name__, e))


def test_text_bank():
    """a text bank with 5 groups under a mod that adds an item"""
    real = hodmod.identify
    hodmod.identify = lambda exe: {"path": exe, "sha256": "0" * 64, "family": "harmonyrecomp", "known": True, "build": None}
    try:
        ld = made_up("text", test_mod2check.FORK | {"script-values"})

        def sha(b):
            return hashlib.sha256(b).hexdigest()

        def game(t):
            return read(os.path.join(ld.gd, *t.split("/")))

        def bank(groups, version):
            new = txrc.write([[["Hello"] for _ in range(groups)]])
            return packed({"format": "hodmod", "format_version": 1, "id": "a-text", "uuid": testmods2.uid("a-text"), "version": version,
                           "title": "Texts", "author": "T", "needs": ["file-overlay"],
                           "overlays": [{"id": "o", "file": "files/x.bin", "target": TXT, "expect_sha256": sha(game(TXT)), "sha256": sha(new)}]},
                          {"files/x.bin": new})
        ld.m.add(packed({"format": "hodmod", "format_version": 1, "id": "c-art", "uuid": testmods2.uid("c-art"), "version": 1, "title": "Art",
                         "author": "T", "needs": ["item-slots"],
                         "item_slots": [{"id": "kick", "uuid": testmods2.uid("c-art", "kick"), "kind": "martial", "tested_index": 11,
                                         "from": ARTS, "from_sha256": sha(game(ARTS)), "row": 0, "text": {"en": ["Kick", "A kick."]}}]}))
        ld.m.add(bank(17, 1))
        ld.m.apply(ld.cfg, {"a-text": {"enabled": True}, "c-art": {"enabled": True}}, ["a-text", "c-art"])
        check([m["id"] for m in ld.m.list(ld.cfg) if m["enabled"]] == ["a-text", "c-art"], "(both on, 17 groups)")
        ld.m.add(bank(5, 2))
        mods = ld.m.list(ld.cfg)
        check([m["id"] for m in mods] == ["a-text", "c-art"], "updated to 5 groups: the list still works", [m["id"] for m in mods])
        said = refused(lambda: ld.m.before_start(ld.cfg, False), hodmod.PatchError)
        check(said and "added items' tables" in said, "a start says why it can't", said)
        ld.m.remove(ld.cfg, "a-text")
        check([m["id"] for m in ld.m.list(ld.cfg)] == ["c-art"], "and it can be removed")
    finally:
        hodmod.identify = real


def test_by_hand():
    """a mod file put in the folder by hand, under a name of its own"""
    ld = made_up("hand")
    os.makedirs(ld.m.user_dir)
    write(os.path.join(ld.m.user_dir, "Cool Mod v1.hodmod"), packed(v1("jump", 1)))
    write(os.path.join(ld.m.user_dir, "Other.hodmod"), packed(v1("other", 1)))
    ld.m.add(packed(v1("jump", 2)))
    got = {m["id"]: m["version"] for m in ld.m.list(ld.cfg)}
    check(got == {"jump": 2, "other": 1}, "version 2 added: it is the one in use", got)
    check(sorted(os.listdir(ld.m.user_dir)) == ["Other.hodmod", "jump.hodmod"], "in the old file's place; another mod's file stays", os.listdir(ld.m.user_dir))
    ld.m.add(packed(v1("jump", 3)))
    check(os.path.isfile(os.path.join(ld.m.user_dir, "jump.hodmod")) and {m["id"]: m["version"] for m in ld.m.list(ld.cfg)}["jump"] == 3, "added over its own file: not deleted")
    ld.m.remove(ld.cfg, "jump")
    check([m["id"] for m in ld.m.list(ld.cfg)] == ["other"], "removed: gone, no older one comes back")


class Asked:
    """The page's request, without a server: what the real Handler.route answers."""
    def __init__(self, req):
        self.req = req

    def body(self, *_a):
        return json.dumps(self.req).encode()

    def send_json(self, obj, code=200):
        self.got = (code, obj)


def test_add_own_file():
    """Add… of a file that is in the added mods' folder already, under another name"""
    loader("add_own")
    d = ml.HODMODS.user_dir

    def add(path):
        h = Asked({"path": path})
        said = refused(lambda: ml.Handler.route(h, "/api/mods/add", {}), (hodmod.PatchError, chapterpack.PackError, OSError))
        return said, getattr(h, "got", (0, {}))[1]
    data = packed(v1("mine"))
    p = os.path.join(d, "A copy (1).hodmod")
    write(p, data)
    said, got = add(p)
    check(said is None and got.get("ok") and got["hodmod"]["id"] == "mine", "it is added", said or got)
    check(sorted(os.listdir(d)) == ["mine.hodmod"] and read(os.path.join(d, "mine.hodmod")) == data, "one file is left, under the mod's own name, whole", sorted(os.listdir(d)))
    said, got = add(os.path.join(d, "mine.hodmod"))
    check(said is None and got.get("ok") and sorted(os.listdir(d)) == ["mine.hodmod"] and read(os.path.join(d, "mine.hodmod")) == data,
          "the file under its own name: added, it stays", said or sorted(os.listdir(d)))
    out = os.path.join(TOP, "download", "mine v2.hodmod")
    write(out, packed(v1("mine", 2)))
    said, got = add(out)
    check(said is None and read(os.path.join(d, "mine.hodmod")) == read(out) and sorted(os.listdir(d)) == ["mine.hodmod"], "a newer one from elsewhere replaces it, its own file stays", said)


def test_forgets_on():
    """a damaged file of a mod that was on"""
    ld = made_up("forget")
    m, files = testmods2.nathan(1)
    data = testmods2.pack(m, files)
    ld.m.add(data)
    ld.store["hodmods.json"] = {m["id"]: {"enabled": True, "order": 0}, "other": {"enabled": True}}
    p = os.path.join(ld.m.user_dir, m["id"] + ".hodmod")
    write(p, data[:300])
    ld.m.remove(ld.cfg, "file:" + os.path.basename(p))
    check(m["id"] not in ld.store["hodmods.json"] and ld.store["hodmods.json"].get("other") == {"enabled": True}, "removed: its on state goes, another's stays", ld.store["hodmods.json"])
    ld.m.add(data)
    check([x["enabled"] for x in ld.m.list(ld.cfg)] == [False], "added again: off, like any new mod")


def test_device_names():
    """ids Windows keeps for devices"""
    ld = made_up("devices")
    os.makedirs(ld.m.user_dir)
    for mid in ("nul", "con", "aux", "com1", "lpt9"):
        said = refused(lambda: ld.m.add(packed(v1(mid))), hodmod.PatchError)   # noqa: B023
        check(said and "Windows" in said, "id %s is refused" % mid, said)
    write(os.path.join(ld.m.user_dir, "x.hodmod"), packed(v1("nul")))
    m = ld.m.list(ld.cfg)
    check(len(m) == 1 and m[0].get("broken") and "Windows" in m[0]["reason"], "put there by hand: listed as broken, with why", m and m[0].get("reason"))
    ld.m.remove(ld.cfg, "file:x.hodmod")
    check(ld.m.add(packed(v1("null")))["id"] == "null" and ld.m.add(packed(v1("com10")))["id"] == "com10", "null and com10 are fine")


def test_profile():
    """a profile that names a mod by UUID"""
    a, b = str(uuid.uuid4()), str(uuid.uuid4())

    def mod(mid, u):
        return {"id": mid, "uuid": u, "title": mid, "version": 1, "enabled": False, "status": "compatible", "chosen": {}}

    def entry(mid, u):
        e = {"id": mid, "title": mid, "version": 3, "options": {}}
        return dict(e, uuid=u) if u else e
    check(profiles.match(entry("jump", a), [mod("jump", b)]) is None, "another mod of that id (another UUID) is not it")
    ch, _order, res = profiles.plan({"name": "P", "mods": [entry("jump", a)]}, [mod("jump", b)])
    check(not ch and res[0]["state"] != "here", "switching to the profile doesn't turn that one on", (ch, res))
    check(profiles.match(entry("jump", a.upper()), [mod("jump", b), mod("renamed", a)])["id"] == "renamed", "the same UUID under another id is it")
    check(profiles.match(entry("jump", None), [mod("jump", b)])["id"] == "jump", "an entry without a UUID goes by id")
    check(profiles.match(entry("jump", a), [mod("jump", None)])["id"] == "jump", "so does a mod without one")


def main():
    test_mod2check.fake_images()
    from hodlib import mod2check
    mod2check.TOOLS_READY = True
    game = test_mod2check.game
    test_mod2check.game = lambda tmp, dlc=(): GAME[0] if GAME else GAME.append(game(os.path.join(TOP, "game"), dlc)) or GAME[0]
    try:
        for t in (test_held, test_damaged, test_unconfigured, test_overlay, test_damaged_mods, test_saved_state, test_text_bank, test_by_hand,
                  test_add_own_file, test_forgets_on, test_device_names, test_profile):
            run(t)
    finally:
        shutil.rmtree(TOP, ignore_errors=True)
    bad = RESULTS.count(False)
    print("test_damaged_files: %d ok, %d failed" % (len(RESULTS) - bad, bad))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
