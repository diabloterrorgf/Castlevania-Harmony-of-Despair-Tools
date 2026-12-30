"""Offline test: OpenHoD starts with the mods of its last start, the Mod Loader's side (hodlib/laststart.py, modloader.py
last_start_*; docs/research/OPENHOD_LAUNCHER_SPEC.md 4b). Made-up folders in a temp folder; nothing is started.

  py -3 -I tools/modloader/test_laststart.py [test_laststart.exe]
With the game's own test program (the fork's src/hod/tests/test_laststart.cpp) the game's reader looks at the same records.
"""
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import types

TOOLS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, TOOLS)
from hodlib import laststart as L  # noqa: E402

READER = sys.argv[1] if len(sys.argv) > 1 else None
FAILS = []


def check(cond, what, got=""):
    print("%s %s%s" % ("ok  " if cond else "FAIL", what, "" if cond else "  got: %r" % (got,)))
    if not cond:
        FAILS.append(what)


def put(path, data=b"x"):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(data)
    return path


def sha(b):
    return hashlib.sha256(b).hexdigest()


class World:
    def __init__(self, top):
        self.game = os.path.join(top, "Spiel ö")
        self.exe = put(os.path.join(self.game, "harmonyrecomp.exe"), b"MZ")
        put(os.path.join(self.game, "openhod.json"), b"{}")
        put(os.path.join(self.game, "rexkernel.dll"), b"lib")
        put(os.path.join(self.game, "hodmods", "identity.txt"), b"one")
        put(os.path.join(self.game, "assets", "default.xex"))
        self.data = os.path.join(top, "loader_data")
        self.features = os.path.join(self.data, "features")
        put(os.path.join(self.features, "a.txt"), b"a")
        put(os.path.join(self.features, "b", "c.txt"), b"cc")
        self.table = put(os.path.join(self.data, "built", "0123", "redirects.txt"), b"hodredirects 1\n")
        put(os.path.join(self.data, "built", "0123", "game", "x.dds"), b"dds")
        self.root = os.path.join(top, "saves")
        self.content = os.path.join(self.root, "0000000000000000", "58410A7A", "00000002")
        put(os.path.join(self.content, "HoDMod_12", "000info", "package12.dat"), b"p")
        put(os.path.join(self.data, "hodmods.json"), b"{}")
        put(os.path.join(self.data, "hodmods", "m.hodmod"), b"mod")
        self.env = {"HOD_FEATURES": "x,y", "HOD_FEATURE_DATA": self.features, "HOD_REDIRECTS": self.table, "HOD_KINDS": "1"}

    def prepare(self, **kw):
        a = dict(exe=self.exe, env=self.env, save_root=self.root, content=self.content, feature_root=self.features,
                 absent=[os.path.join(self.data, "save_backups", "play_pending.json")],
                 texts=[os.path.join(self.data, "hodmods.json")], game_root=os.path.join(self.game, "assets"), files=[os.path.join(self.data, "hodmods", "m.hodmod")],
                 tools="1.0", mods=2)
        return L.prepare(**dict(a, **kw))

    def fits(self):
        """What the game's reader says of the record there ("" without a reader)."""
        if not READER:
            return ""
        p = subprocess.run([READER, L.path_for(self.exe), self.root, os.path.join(self.game, "assets")],
                           capture_output=True, encoding="utf-8", errors="replace")
        return p.stdout.strip()


def refused(what, f, words):
    try:
        f()
    except L.NotRecorded as e:
        check(words in str(e), what, str(e))
    else:
        check(False, what, "no NotRecorded")


def test_record(top):
    print("-- the record")
    w = World(top)
    check(L.tree(w.features, content=True, skip=[L.ID_FILE])["sha256"] ==
          sha(("a.txt|1|%s\nb/c.txt|2|%s\n" % (sha(b"a"), sha(b"cc"))).encode()), "a tree's hash (test_laststart.cpp has the same)")
    rec = w.prepare()
    check(set(rec["env"]) == {"HOD_FEATURES", "HOD_FEATURE_DATA", "HOD_REDIRECTS"}, "the mods' variables only", rec["env"])
    check(L.write(w.exe, rec) == "", "written")
    doc = json.load(open(L.path_for(w.exe), encoding="utf-8"))
    check(open(os.path.join(w.features, L.ID_FILE)).read() == doc["id"] + "\n", "its id beside the set")
    check([os.path.basename(f["path"]) for f in doc["files"]] == ["harmonyrecomp.exe", "rexkernel.dll", "m.hodmod"], "the exe and its libraries", doc["files"])
    if READER:
        check(w.fits() == "fits", "the game takes it", w.fits())
        put(os.path.join(os.path.dirname(w.table), "redirects-instance2.txt"))
        check(w.fits() == "fits", "an instance's own table doesn't count", w.fits())
        put(os.path.join(w.data, "hodmods.json"), b'{"m": {"enabled": true}}')
        check("hodmods.json" in w.fits(), "a mod turned on in HoD Tools since", w.fits())
        put(os.path.join(w.data, "hodmods.json"), b"{}")
        put(os.path.join(w.data, "hodmods", "m.hodmod"), b"mod 2")
        check("m.hodmod" in w.fits(), "a mod updated in HoD Tools since", w.fits())
        L.write(w.exe, w.prepare(since=0))
        put(os.path.join(os.path.dirname(w.table), "game", "x.dds"), b"dd2x")
        check("0123" in w.fits(), "a mod's file made again", w.fits())
        L.write(w.exe, w.prepare(since=0))
        check(w.fits() == "fits", "the next start's record", w.fits())
    L.begin(w.exe, w.features)
    check(json.load(open(L.path_for(w.exe))) == {"format": 1, "changed": True, "mods": 2}, "a start began: changed")
    L.begin(w.exe, w.features)
    check(json.load(open(L.path_for(w.exe)))["mods"] == 2, "a second one knows it too")
    check(not os.path.exists(os.path.join(w.features, L.ID_FILE)), "and the id is gone")
    check(L.forget(w.exe) and not os.path.exists(L.path_for(w.exe)), "forgotten")
    L.begin(w.exe, w.features)
    check(not os.path.exists(L.path_for(w.exe)), "no record before: none made by a start that begins")
    refused("a variable only a running HoD Tools can give", lambda: w.prepare(env=dict(w.env, HOD_X="1")), "HOD_X")
    if os.name == "nt":
        refused("a set on another PC", lambda: w.prepare(env={"HOD_REDIRECTS": "\\\\nas\\x\\redirects.txt"}), "another PC")
    made = L.writable(w.exe)
    check(made and os.listdir(os.path.dirname(L.path_for(w.exe))) == ["identity.txt"], "the look whether it can be written leaves nothing")
    before = L.listing(w.content)
    put(os.path.join(w.content, "HoDMod_12", "openhod_ids.json"))
    put(os.path.join(w.content, "HoDTitles_63", "data", "x.txrc"))
    check(L.only_setup_wrote(before, L.listing(w.content)), "what a start writes into the packages")
    put(os.path.join(w.content, "HoDMod_13", "x"))
    check(not L.only_setup_wrote(before, L.listing(w.content)), "a chapter installed meanwhile")


def test_loader(top):
    print("-- the Mod Loader")
    os.environ["HOD_LOADER_DATA"] = os.path.join(top, "loader_data")
    from modloader import modloader as ml
    w = World(top)
    check(ml.DATA == w.data, "its data folder is the test's", ml.DATA)
    cfg = {"exe": w.exe, "content_root": w.root}
    has = {"last": True}
    ml.HODMODS = types.SimpleNamespace(feature_root=lambda: w.features, fork_has=lambda c, f: has["last"])
    from hodlib import enemyproxy
    enemyproxy.fork_without_proxy = lambda exe: True
    ml.config = lambda: cfg
    act = [{"id": "m", "title": "Mod M", "file": os.path.join(w.data, "hodmods", "m.hodmod"), "check": {"plan": {}}}]
    cmd = [w.exe] + ["--title.%s_root=%s" % (k, os.path.join(w.game, "assets")) for k in ("game", "update")]

    def prepare(act=act, before=None, anyway=False):
        return ml.last_start_prepare(cfg, {"act": act, "env": w.env}, cmd, L.listing(w.content) if before is None else before, anyway)
    rec, note = prepare()
    check(rec and note == "" and rec["game_root"] == rec["update_root"] == os.path.join(w.game, "assets") and
          any(f["path"].endswith("m.hodmod") for f in rec["files"]), "a start is recorded", (rec, note))
    check(rec and L.write(w.exe, rec) == "" and w.fits() in ("", "fits"), "and the game takes it", w.fits())
    rec, note = prepare(before={})
    check(rec is None and "changed while" in note, "not when a chapter came in meanwhile", note)
    rec, note = prepare(anyway=True)
    check(rec is None and "that is off" in note, "not a start with an unmet need", note)
    check(json.load(open(L.path_for(w.exe))) == {"format": 1, "changed": True, "mods": 1}, "the game asks then: it had a mod")
    rec, note = prepare(act=[{"id": "n", "title": "Mod N", "check": {"plan": {"early": [1]}}}])
    check(rec is None and "Mod N needs the Mod Loader" in note, "not with a mod that needs the Mod Loader", note)
    ml.TEST_API_ACCESS[0] = top
    check(prepare() == (None, ""), "not a test, without a word")
    ml.TEST_API_ACCESS[0] = None
    has["last"] = False
    check(prepare() == (None, ""), "not for a build that reads none")
    has["last"] = True
    check(ml.last_mods_on(), "the setting is on at first")
    ml._store("config.json", dict(cfg, overlay_style={}))
    ml.last_mods_set(False)
    check(not os.path.exists(L.path_for(w.exe)) and not ml.last_mods_on(), "turned off: the record goes")
    check(ml._load("config.json", {})["overlay_style"] == {}, "the other settings stay")
    check(prepare() == (None, ""), "and none is made")
    ml.last_mods_set(True)
    check(prepare()[0] is not None, "turned on again")
    check(L.OPT_OUT not in ml.start_env({}, {L.OPT_OUT: "1", "A": "b"}), "a start hands on no word against the last start")


def test_last_redirect_mod_off(top):
    """The first start after the last mod that changes game files is off: what it records still stands after the page's next look."""
    print("-- the last mod that changes game files is off")
    from hodlib import enemyproxy
    from modloader import modloader as ml
    w = World(top)
    put(os.path.join(w.game, "openhod.json"), json.dumps({"mod_host_api": 2, "features": []}).encode())
    dll = bytearray(0x400)   # (enough of a Windows library for the tools to read its build)
    dll[0:2], dll[0x3C:0x40], dll[0x80:0x84] = b"MZ", (0x80).to_bytes(4, "little"), b"PE\0\0"
    dll[0x88:0x8C], dll[0x98:0x9A], dll[0xD0:0xD4] = b"\x44\x33\x22\x11", b"\x0b\x02", (0x5000).to_bytes(4, "little")
    put(os.path.join(w.game, "rexkernel.dll"), bytes(dll))
    os.makedirs(w.content, exist_ok=True)
    hm = os.path.join(w.game, enemyproxy.FOLDER)
    cfg, market = {"exe": w.exe, "content_root": w.root}, w.content
    real_market, ml.marketplace = ml.marketplace, lambda c: market
    real_proxy, enemyproxy.fork_without_proxy = enemyproxy.fork_without_proxy, lambda exe: True
    here = lambda: sorted(n for n in os.listdir(hm) if n in ("modules.txt", enemyproxy.REDIRECTS_KEEP))
    try:
        shutil.rmtree(os.path.join(w.content, "HoDMod_12"))   # (no chapter: nothing else keeps the lists)
        ml.redirects_keep(cfg, w.table, True)
        check(here() == [enemyproxy.REDIRECTS_KEEP], "a mod that changes game files is on: said", here())
        put(os.path.join(hm, "modules.txt"), b"# HoD Tools\n")   # (as the start with it leaves it)
        enemyproxy.sync(w.exe, market)
        check(enemyproxy.REDIRECTS_KEEP in here(), "a look leaves that", here())
        put(os.path.join(hm, "modules.txt"), b"# HoD Tools\n")
        ml.redirects_keep(cfg, None, True)
        at_start = {n: open(os.path.join(hm, n), "rb").read() for n in sorted(os.listdir(hm)) if os.path.isfile(os.path.join(hm, n))}
        check(here() == [], "it is off: both files go at the start itself", here())
        enemyproxy.sync(w.exe, market)   # (/api/state, a few seconds later)
        after = {n: open(os.path.join(hm, n), "rb").read() for n in sorted(os.listdir(hm)) if os.path.isfile(os.path.join(hm, n))}
        check(after == at_start, "the next look changes nothing the record has", (sorted(at_start), sorted(after)))
        put(os.path.join(hm, enemyproxy.REDIRECTS_KEEP))
        real_sync = enemyproxy.sync

        def fails(*a):
            raise enemyproxy.SyncError("busy")
        enemyproxy.sync = fails
        try:
            ml.redirects_keep(cfg, None, True)
            check(here() == [], "a sync that can't work now stops no start", here())
        finally:
            enemyproxy.sync = real_sync
    finally:
        ml.marketplace, enemyproxy.fork_without_proxy = real_market, real_proxy


top = tempfile.mkdtemp(prefix="hod_laststart_")
try:
    test_record(os.path.join(top, "1"))
    test_loader(os.path.join(top, "2"))
    test_last_redirect_mod_off(os.path.join(top, "3"))
finally:
    shutil.rmtree(top, ignore_errors=True)
print("%d failed" % len(FAILS) if FAILS else "all ok")
sys.exit(1 if FAILS else 0)
