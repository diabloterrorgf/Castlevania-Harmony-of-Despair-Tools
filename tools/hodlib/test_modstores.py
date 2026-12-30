"""Offline test of mod save data, the Mod Loader's side (hodlib/modstores.py; MOD_SAVE_DATA_DESIGN.md): the file and
its CRC, load fallbacks, store.lock, stores.txt and the start, listing, Clear / Restore / Delete, the remove dialog's
delete, Export / Import, the behaviour.txt store lines, and that sweeps never reach -SAVES.

  .venv/Scripts/python.exe -I tools/hodlib/test_modstores.py
"""
import json
import os
import shutil
import sys
import tempfile
import zipfile
import zlib

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from hodlib import behaviourmod as bm  # noqa: E402
from hodlib import modstores as ms  # noqa: E402
from hodlib import resources  # noqa: E402

ok = fails = 0
U1 = "3f2a8b1c4d5e4f60a1b2c3d4e5f60718"
U2 = "11111111222243338444555555555555"
X = "B13EBABEBABEBABE"
X2 = "0123456789ABCDEF"
NO = lambda: False  # noqa: E731  (no game running)
YES = lambda: True  # noqa: E731


def check(cond, what):
    global ok, fails
    if cond:
        ok += 1
    else:
        fails += 1
        print("FAIL:", what)


def raises(exc, fn, *a, **k):
    try:
        fn(*a, **k)
    except exc as e:
        return str(e) or True
    return False


def put(path, b):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(b)


def game_save(root, xuid=X):
    put(ms.game_save(root, xuid), b"\0" * ms.SAVE_SIZE)


def store(root, u, xuid, data, **k):
    put(os.path.join(ms.store_dir(root, u, xuid), ms.STORE), ms.encode(data, **k))


def test_file():
    raw = ms.encode({"rod_level": 4, "seen": True}, mod="shield-rod", mod_version=3, data_version=2, tools="t")
    head, data = raw.split(b"\n")[:2]
    h = json.loads(head)
    check(h["data_bytes"] == len(data) and h["crc32"] == "%08x" % (zlib.crc32(b"1:2:" + data) & 0xFFFFFFFF),
          "crc covers format:data_version: + the data bytes")
    got = ms.decode(raw)
    check(got["value"] == {"rod_level": 4, "seen": True} and got["data"] == data and not got["newer"], "decode")
    check(ms.decode(raw[:-1])["value"]["rod_level"] == 4, "no final LF is fine")
    bad = raw.replace(b'"rod_level":4', b'"rod_level":5')
    check("CRC" in str(raises(ms.StoreError, ms.decode, bad)), "a changed byte is caught")
    check(raises(ms.StoreError, ms.decode, raw + b"x"), "bytes after the data")
    check(raises(ms.StoreError, ms.decode, b"{}\n{}"), "no format")
    check(raises(ms.StoreError, ms.decode, b"nope"), "no header line")
    newer = json.dumps({"format": 2}).encode() + b"\n???"
    check(ms.decode(newer)["newer"], "a newer format is not read further")
    whole = json.dumps({"format": 1, "data_version": 2, "data_bytes": 7, "crc32": ms.crc(1, 2, b'{"a":1}')}).encode() + b'\n{"a":1}\n'
    for digit in (b"3", b"5", b"9"):
        flip = whole.replace(b'"format": 1', b'"format": ' + digit)
        got = ms.decode(flip)
        check(got["value"] == {"a": 1} and not got["newer"] and got["header"]["format"] == 1, "a damaged format digit")
        check(ms.decode(flip.replace(b'{"a":1}', b'{"a":2}'))["newer"], "not good as format 1: newer")
    arr = b"[1]"
    hd = json.dumps({"format": 1, "data_version": 0, "data_bytes": 3, "crc32": ms.crc(1, 0, arr)}).encode()
    check(raises(ms.StoreError, ms.decode, hd + b"\n" + arr), "the data must be an object")
    check(raises(ms.StoreError, ms.encode, {"k": "x" * (ms.DATA_MAX + 1)}), "1 MB cap")
    # (a vector for the proxy brief: the same bytes must give the same check there)
    v = b'{"rod_level":4,"seen_intro":true,"kills":{"bone_pillar":12}}'
    check(ms.crc(1, 2, v) == "%08x" % (zlib.crc32(b"1:2:" + v) & 0xFFFFFFFF), "vector")


def test_load(root):
    d = ms.store_dir(root, U1, X)
    check(ms.load(d)[0] == "new", "no folder: new")
    store(root, U1, X, {"a": 1})
    check(ms.load(d)[0] == "ok" and ms.load(d)[1]["value"] == {"a": 1}, "ok")
    shutil.copy(os.path.join(d, ms.STORE), os.path.join(d, ms.BAK))
    put(os.path.join(d, ms.STORE), b"broken")
    st, got, notes = ms.load(d)
    check(st == "backup" and got["value"] == {"a": 1} and notes, "bad store.json: the .bak")
    put(os.path.join(d, ms.BAK), b"broken too")
    check(ms.load(d)[0] == "bad", "both bad")
    put(os.path.join(d, ms.STORE), json.dumps({"format": 9}).encode() + b"\n")
    check(ms.load(d)[0] == "newer", "newer")
    shutil.rmtree(ms.saves_dir(root, U1))


def test_lock(root):
    with ms.StoreLock(root, running=NO):
        check(ms.lock_held(root), "held while in the with")
        check("another HoD Tools install" in str(raises(ms.StoreBusy, ms.StoreLock(root, wait=0.2, running=NO).__enter__)),
              "a second taker is refused")
    check(not ms.lock_held(root), "released after")
    check("close the game" in str(raises(ms.StoreBusy, ms.StoreLock(root, running=YES).__enter__)),
          "any game process refuses")
    put(os.path.join(ms.base(root), ms.LOCK_INFO), "exe C:\\Games\\B\\harmonyrecomp.exe\npid 42\nbogus x\n".encode())
    check(ms.lock_info(root) == {"exe": "C:\\Games\\B\\harmonyrecomp.exe", "pid": "42"}, "lock info")
    with ms.StoreLock(root, running=NO):
        check("C:\\Games\\B\\harmonyrecomp.exe" in str(raises(ms.StoreBusy, ms.StoreLock(root, wait=0, running=NO).__enter__)),
              "the refusal names the last game's exe")
    check(os.path.getsize(os.path.join(ms.base(root), ms.LOCK)) == 0, "the lock file stays empty")


def test_lock_beside_a_test_copy(tmp, root):
    """Game-sense's two runs at once: the other run's copy doesn't count, everything else still does."""
    from hodlib import procs
    a, b = os.path.join(tmp, "copy", "game"), os.path.join(tmp, "copy_2", "game")
    save = os.path.join(b, "user")
    os.makedirs(save)
    os.makedirs(a)
    exe = lambda d: os.path.join(d, "harmonyrecomp.exe")  # noqa: E731
    real, was, up = (procs.processes, procs.image_path), os.environ.pop(ms.TEST_COPIES, None), []
    procs.processes = lambda: [(i, "harmonyrecomp.exe") for i in range(len(up))] + [(99, "other.exe")]
    procs.image_path = lambda pid: up[pid] if pid < 99 else None

    def may(where, *exes):
        up[:] = exes
        try:
            with ms.StoreLock(where, wait=0):
                return True
        except ms.StoreBusy:
            return False
    try:
        check(not may(save, exe(a)), "not a Game-sense run: any game refuses")
        os.environ[ms.TEST_COPIES] = os.pathsep.join([a, b])
        check(may(save, exe(a)) and may(save, exe(a), exe(a)), "the other run's games don't count")
        check(not may(save, exe(b)), "a game of the own copy refuses")
        check(not may(save, exe(a), exe(os.path.join(tmp, "mine"))), "a game that is no test copy refuses")
        check(not may(save, exe(os.path.join(tmp, "copy", "game2"))), "a folder that only starts like it refuses")
        check(not may(save, None), "a process that can't be read refuses")
        check(not may(root, exe(a)), "the player's own save folder: any game refuses")
        with ms.StoreLock(save, running=NO):
            check(not may(save, exe(a)), "the save folder's own lock still refuses")
    finally:
        procs.processes, procs.image_path = real
        os.environ.pop(ms.TEST_COPIES, None)
        if was is not None:
            os.environ[ms.TEST_COPIES] = was


def test_root(tmp, root):
    check(ms.check_root(root) == "", "a good root")
    check(ms.check_root("") and ms.check_root("relative\\x"), "empty or relative")
    check(ms.check_root(os.path.join(root, "..", os.path.basename(root))), "..")
    check(ms.check_root(os.path.join(tmp, "missing")), "missing")
    check("game's own folder" in ms.check_root(root, game_dir=root), "the game folder")


def test_start(tmp, root):
    feat = os.path.join(tmp, "features")
    txt = os.path.join(feat, "behaviour", ms.STORES_TXT)
    mods = [("shield-rod", "3f2a8b1c-4d5e-4f60-a1b2-c3d4e5f60718", "Shield Rod", [U2, U1.upper(), U2], True)]
    lines, note = ms.start_stores(feat, root, None, mods, "0.5.6-SUPERALPHA", proxy_ok=False)
    check(lines is None and note == "" and not os.path.exists(txt), "an older proxy: stores off, no note")
    lines, note = ms.start_stores(feat, root, None, mods, "0.5.6-SUPERALPHA", proxy_ok=True)
    check(lines == {"shield-rod": {"uuid": U1, "store_from": [U2], "debug_store": True}} and note == "",
          "lines (own uuid and repeats dropped): %r %r" % (lines, note))
    with open(txt, "rb") as f:
        t = f.read()
    check(t == ("format 1\nroot %s\ntools 0.5.6-SUPERALPHA\n" % os.path.abspath(root)).encode("utf-8"), "stores.txt")
    real, os.path.realpath = os.path.realpath, lambda p: p.replace("user", "data")   # (Android: the app's folder has two names, /data/user/0 is a link)
    try:
        said = [ms.stores_text(os.path.abspath("/x/user"), "v").split("\n")[1]]
        sys.getandroidapilevel = lambda: 36
        said.append(ms.stores_text(os.path.abspath("/x/user"), "v").split("\n")[1])
    finally:
        os.path.realpath = real
        if hasattr(sys, "getandroidapilevel"):
            del sys.getandroidapilevel
    check(said == ["root " + os.path.abspath("/x/" + n) for n in ("user", "data")], "stores.txt: as written on a PC, the real name on Android: %s" % said)
    check(not os.path.exists(ms.saves_dir(root, U1)), "no folder made at the start")
    os.makedirs(ms.saves_dir(root, U1))
    ms.start_stores(feat, root, None, mods, "v", proxy_ok=True)
    with open(os.path.join(ms.saves_dir(root, U1), ms.OWNER), encoding="utf-8") as f:
        check(json.load(f) == {"uuid": "3f2a8b1c-4d5e-4f60-a1b2-c3d4e5f60718", "name": "Shield Rod", "id": "shield-rod"},
              "owner.json of an existing folder")
    lines, note = ms.start_stores(feat, root, root, mods, "v", proxy_ok=True)
    check(lines is None and "game's own folder" in note and not os.path.exists(txt), "the game folder: off, file gone")
    check(ms.start_stores(feat, root, root, [], "v", proxy_ok=True) == (None, ""), "no behaviour mods: no note")
    # behaviour.txt lines
    block = bm.parse_block({"api": 1, "scripts": [{"id": "rod", "lua": "files/behaviour/rod.lua"}], "families": ["harmonyrecomp"],
                            "store_from": [U2]}, {"files/behaviour/rod.lua"}, ["harmonyrecomp"])
    check(block["store_from"] == [U2], "block store_from")
    out = os.path.join(tmp, "feat2")
    bm.write_mods(out, [("shield-rod", block, {"files/behaviour/rod.lua": b"-- x"}, True)],
                  {"shield-rod": {"uuid": U1, "store_from": [U2], "debug_store": True}})
    with open(os.path.join(out, "behaviour", "shield-rod", "behaviour.txt")) as f:
        man = f.read()
    check(man == "api 1\nlua rod\ndebug 1\nuuid %s\nstore_from %s\ndebug_store 1\n" % (U1, U2), "behaviour.txt: %r" % man)
    bm.write_mods(out, [("shield-rod", block, {"files/behaviour/rod.lua": b"-- x"}, False)])
    with open(os.path.join(out, "behaviour", "shield-rod", "behaviour.txt")) as f:
        check(f.read() == "api 1\nlua rod\n", "no store lines without stores (an older proxy)")
    check(raises(bm.BehaviourError, bm.parse_store_from, [U2] * 2), "store_from twice")
    check(raises(bm.BehaviourError, bm.parse_store_from, ["x"]), "store_from not a UUID")
    check(raises(bm.BehaviourError, bm.parse_store_from, [U2, U1, "%032x" % 5, "%032x" % 6, "%032x" % 7]), "5 store_from")
    check(raises(bm.BehaviourError, bm.manifest_text, 1, [("a", "lua")], store={"uuid": U1, "store_from": [U1]}),
          "store_from its own uuid")
    # the Mod Loader's start (hodmods.Mods.write_behaviour) with a stand-in for the mod list
    from modloader import hodmods

    class Patch:
        uuid = "3f2a8b1c-4d5e-4f60-a1b2-c3d4e5f60718"

    for ready in (True, False):
        class Stub:
            store_note = None

            def feature_root(self):
                return os.path.join(tmp, "feat4")

            @staticmethod
            def hub_ready(fid):   # (field lines, spec v0.30: off here)
                return False

            @staticmethod
            def behaviour_mods(act, installed=None, cfg=None):
                return [("shield-rod", block, {"files/behaviour/rod.lua": b"-- x"}, False)]

            @classmethod
            def stores_ready(cls, r=ready):
                return r

            @classmethod
            def stores_guard(cls):
                return False
        st = Stub()
        v = hodmods.Mods.write_behaviour(st, [{"id": "shield-rod", "title": "Shield Rod", "patch": Patch()}], root, None)
        with open(os.path.join(tmp, "feat4", "behaviour", "shield-rod", "behaviour.txt")) as f:
            man = f.read()
        want = "api 1\nlua rod\n" + ("uuid %s\nstore_from %s\n" % (U1, U2) if ready else "")
        check(v == "shield-rod" and man == want and st.store_note == "" and
              os.path.exists(os.path.join(tmp, "feat4", "behaviour", ms.STORES_TXT)) == ready,
              "the start's wiring (proxy %s): %r" % (ready, man))


def test_version_guard(tmp, root):
    feat = os.path.join(tmp, "features_v2")
    mods = [("shield-rod", "3f2a8b1c-4d5e-4f60-a1b2-c3d4e5f60718", "Shield Rod", [], False, 3)]
    lines, _ = ms.start_stores(feat, root, None, mods, "v", proxy_ok=True)
    check("mod_version" not in lines["shield-rod"], "no mod_version for a proxy without hodstores 2")
    lines, _ = ms.start_stores(feat, root, None, mods, "v", proxy_ok=True, proxy_v2=True)
    check(lines["shield-rod"]["mod_version"] == 3, "mod_version with hodstores 2: %r" % lines)
    check(raises(ms.StoreError, ms.start_stores, feat, root, None, [mods[0][:5] + (0,)], "v", True, None, True),
          "mod version 0 refused")
    block = bm.parse_block({"api": 1, "scripts": [{"id": "rod", "lua": "files/behaviour/rod.lua"}], "families": ["harmonyrecomp"]},
                           {"files/behaviour/rod.lua"}, ["harmonyrecomp"])
    bm.write_mods(feat, [("shield-rod", block, {"files/behaviour/rod.lua": b"-- x"}, False)], lines)
    with open(os.path.join(feat, "behaviour", "shield-rod", "behaviour.txt")) as f:
        man = f.read()
    check(man == "api 1\nmod_version 3\nlua rod\nuuid %s\n" % U1, "behaviour.txt: %r" % man)
    check(raises(bm.BehaviourError, bm.manifest_text, 1, [("a", "lua")], store={"uuid": U1, "mod_version": 0}), "bad mod_version")
    # the table and Start's summary
    store(root, U1, X, {"a": 1}, mod_version=5)
    store(root, U1, X2, {"a": 1}, mod_version=2)
    put(os.path.join(ms.store_dir(root, U1, X, debug=True), ms.STORE), ms.encode({"t": 1}, mod_version=0))
    es = {(e["kind"], e["xuid"]): e for e in ms.list_stores(root, {U1: "Shield Rod"}, versions={U1: 3})}
    check(es[("store", X)]["newer_mod"] and es[("store", X)]["mod_version"] == 5 and es[("store", X)]["installed_version"] == 3
          and not es[("store", X2)]["newer_mod"] and not es[("debug", X)]["newer_mod"], "flags: %r" % es)
    check(not ms.list_stores(root, {U1: "Shield Rod"})[0]["newer_mod"], "no installed version: no flag")
    n = ms.newer_notes(root, [(U1, "Shield Rod", 3, False)])
    check(len(n) == 1 and "version 5" in n[0] and "version 3 only reads" in n[0], "summary line: %r" % n)
    check(ms.newer_notes(root, [(U1, "Shield Rod", 5, False)]) == [], "equal version: no line")
    check(ms.newer_notes(root, [(U1, "Shield Rod", 3, True)]) == [], "debug store not newer: no line")
    put(os.path.join(ms.store_dir(root, U1, X, debug=True), ms.STORE), ms.encode({"t": 1}, mod_version=9))
    check(len(ms.newer_notes(root, [(U1, "Shield Rod", 3, True)])) == 1, "debug store newer: a line")
    check(ms.newer_notes(root, [(U2, "Other", 1, False)]) == [], "no folder: no line")
    # Import's plan
    src = os.path.join(tmp, "newer.json")
    put(src, ms.encode({"a": 1}, mod_version=7))
    pl = ms.import_plan(root, src, U1, X2, versions={U1: 3})
    check(pl[0]["newer_mod"] and pl[0]["mod_version"] == 7, "import plan flags a newer store: %r" % pl)
    check(not ms.import_plan(root, src, U1, X2, versions={U1: 7})[0]["newer_mod"], "import plan: same version")


def test_list_and_actions(tmp, root):
    game_save(root)
    store(root, U1, X, {"a": 1, "b": 2}, data_version=3, tools="0.5.6")
    store(root, U2, X, {"z": 1})
    put(os.path.join(ms.saves_dir(root, U2), ms.OWNER), json.dumps({"name": "Other Mod"}).encode())
    old = os.path.join(ms.saves_dir(root, U1), X + ".old-20261129-210400")
    put(os.path.join(old, ms.STORE), ms.encode({"old": True}))
    put(os.path.join(ms.store_dir(root, U1, X, debug=True), ms.STORE), ms.encode({"t": 1}))
    put(os.path.join(ms.store_dir(root, U1, X), "store.json.bad-20261130-010101"), b"junk")
    os.makedirs(os.path.join(ms.saves_dir(root, U1), ms.NO_OWNER))   # (never a profile)
    es = ms.list_stores(root, installed={U1: "Shield Rod"})
    kinds = sorted((e["name"], e["kind"]) for e in es)
    check(kinds == [("Other Mod", "store"), ("Shield Rod", "debug"), ("Shield Rod", "set_aside"), ("Shield Rod", "store")],
          "list: %r" % kinds)
    e = [x for x in es if x["kind"] == "store" and x["uuid32"] == U1][0]
    check(e["installed"] and e["keys"] == 2 and e["data_version"] == 3 and e["tools"] == "0.5.6" and e["status"] == "ok"
          and e["bad_files"] == ["store.json.bad-20261130-010101"] and e["save_note"] == "", "entry %r" % e)
    check(not [x for x in es if x["uuid32"] == U2][0]["installed"], "not installed here")
    check(json.loads(ms.view(root, U1, X)[1]) == {"a": 1, "b": 2}, "view")
    # save_id notes
    sid = os.path.join(ms.store_dir(root, U1, X), ms.SAVE_ID)
    put(sid, json.dumps({"format": 1, "xuid": X2}).encode())
    check("profile" in ms.save_note(root, X, ms.store_dir(root, U1, X)), "made for another profile")
    put(sid, json.dumps({"format": 1, "xuid": X, "save_mtime": os.path.getmtime(ms.game_save(root, X)) + 1000}).encode())
    check("older" in ms.save_note(root, X, ms.store_dir(root, U1, X)), "an older game save")
    os.remove(sid)
    check("no game save" in ms.save_note(root, X2, ms.store_dir(root, U1, X2)), "no game save for the profile")
    check(ms.remove_note(root).endswith("uses it, including the install in C:\\Games\\B."), ms.remove_note(root))
    check(ms.known_installs(root)["tools"] == ["0.5.6"], "known installs' versions")
    # nothing changes while a game runs
    check(raises(ms.StoreBusy, ms.clear, root, U1, X, running=YES) and os.path.isdir(ms.store_dir(root, U1, X)),
          "no Clear while a game runs")
    # Export / Import
    zp = os.path.join(tmp, "out.zip")
    r = ms.export(root, zp, xuid=X, running=NO)
    with zipfile.ZipFile(zp) as z:
        names = sorted(z.namelist())
        same = z.read("%s-SAVES/%s/store.json" % (U1, X)) == open(os.path.join(ms.store_dir(root, U1, X), ms.STORE), "rb").read()
    check(r["stores"] == 2 and same and ms.MANIFEST in names and "%s-SAVES/%s" % (U2, ms.OWNER) in names, "export %r" % names)
    root2 = os.path.join(tmp, "root2")
    os.makedirs(root2)
    plan = ms.import_plan(root2, zp, xuid=X2)
    check(sorted((p["uuid32"], p["xuid"], p["replaces"]) for p in plan) == [(U2, X2, False), (U1, X2, False)][::-1]
          or sorted((p["uuid32"], p["xuid"], p["replaces"]) for p in plan) == sorted([(U1, X2, False), (U2, X2, False)]),
          "import plan into another profile %r" % plan)
    check(ms.import_stores(root2, zp, xuid=X2, running=NO)["imported"] == 2, "imported")
    check(ms.load(ms.store_dir(root2, U1, X2))[1]["value"] == {"a": 1, "b": 2}, "imported store reads back")
    check(json.load(open(os.path.join(ms.saves_dir(root2, U2), ms.OWNER), encoding="utf-8"))["name"] == "Other Mod",
          "owner from the export")
    check("replace" in str(raises(ms.StoreError, ms.import_stores, root2, zp, xuid=X2, running=NO)), "asks before replacing")
    put(os.path.join(ms.store_dir(root2, U1, X2), ms.BAK), b"old bak")
    for n in os.listdir(ms.store_dir(root2, U1, X2)):   # (files from a CD or a backup)
        os.chmod(os.path.join(ms.store_dir(root2, U1, X2), n), 0o444)
    r = ms.import_stores(root2, zp, xuid=X2, replace=True, running=NO)
    check(r["backup"] and os.path.isfile(r["backup"]) and not os.path.exists(os.path.join(ms.store_dir(root2, U1, X2), ms.BAK)),
          "replace: a backup first, the old .bak gone")
    bare = os.path.join(tmp, "store.json")
    put(bare, ms.encode({"solo": 1}))
    check(raises(ms.StoreError, ms.import_stores, root2, bare, running=NO), "a bare store.json needs mod and profile")
    ms.import_stores(root2, bare, u=U2, xuid=X, running=NO)
    check(ms.load(ms.store_dir(root2, U2, X))[1]["value"] == {"solo": 1}, "bare import")
    put(bare, ms.encode({"k": "x" * (ms.OLD_DATA_MAX + 10)}))
    check(raises(ms.StoreError, ms.import_stores, root2, bare, u=U2, xuid=X, running=NO, big=False),
          "a store past 64 KB is refused for a proxy without hodstores 3")
    check(ms.import_stores(root2, bare, u=U2, xuid=X, replace=True, running=NO)["imported"] == 1,
          "... and taken by a proxy with it")
    put(bare, b"bad")
    check(raises(ms.StoreError, ms.import_stores, root2, bare, u=U2, xuid=X, running=NO), "a damaged import is refused")
    evil = os.path.join(tmp, "evil.zip")
    with zipfile.ZipFile(evil, "w") as z:
        z.writestr(ms.MANIFEST, json.dumps({"format": 1, "stores": []}))
        z.writestr("../../x/store.json", ms.encode({"x": 1}))
    check(raises(ms.StoreError, ms.import_stores, root2, evil, running=NO) and not os.path.exists(os.path.join(tmp, "x")),
          "odd zip names are never written")
    # Restore / Delete set-aside, bad files, Clear
    bk = ms.restore_set_aside(root, U1, X, "20261129-210400", running=NO)
    check(bk and ms.load(ms.store_dir(root, U1, X))[1]["value"] == {"old": True} and not os.path.isdir(old),
          "restore a set-aside store (the current one backed up)")
    with zipfile.ZipFile(bk) as z:
        check("%s-SAVES/%s/store.json" % (U1, X) in z.namelist(), "the backup holds the replaced store")
    put(os.path.join(ms.store_dir(root, U1, X), "store.json.bad-20261130-010101"), b"junk")
    ms.delete_bad(root, U1, X, "store.json.bad-20261130-010101", running=NO)
    check(not os.path.exists(os.path.join(ms.store_dir(root, U1, X), "store.json.bad-20261130-010101")), "delete a bad file")
    check(raises(ms.StoreError, ms.delete_bad, root, U1, X, "store.json", running=NO), "only bad files")
    n, bk = ms.clear(root, xuid=X, running=NO)
    check(n == 3 and bk and not os.path.isdir(ms.store_dir(root, U1, X)) and not os.path.isdir(ms.store_dir(root, U2, X)),
          "clear a profile (its stores and test store): %d" % n)
    check(raises(ms.StoreError, ms.clear, root, running=NO), "clear needs a mod or a profile")
    # Import takes such a copy back
    r = ms.import_stores(root, bk, xuid=X, running=NO)
    check(r["imported"] == 2 and ms.load(ms.store_dir(root, U1, X))[1]["value"] == {"old": True} and os.path.isdir(ms.store_dir(root, U2, X)), "a cleared profile: Import takes the backup back %r" % r)
    good, d1, d2 = ms.encode({"good": 1}), ms.store_dir(root, U1, X), ms.store_dir(root, U2, X)
    put(os.path.join(d1, ms.STORE), b"damaged")
    put(os.path.join(d1, ms.BAK), good)
    put(os.path.join(d2, ms.STORE), b"damaged")
    n, bk = ms.clear(root, xuid=X, running=NO)
    r = ms.import_stores(root, bk, xuid=X, running=NO)
    check(r["imported"] == 1 and ms.load(d1)[1]["value"] == {"good": 1} and not os.path.isdir(d2), "one of them damaged: its .bak, as the game takes it; one without is left out %r" % r)
    with zipfile.ZipFile(bk) as z:
        check({"%s-SAVES/%s/%s" % (u, X, ms.STORE) for u in (U1, U2)} <= set(z.namelist()) and z.read("%s-SAVES/%s/%s" % (U2, X, ms.STORE)) == b"damaged", "the backup has every file as it was")
    old_form = os.path.join(tmp, "old_backup.zip")
    with zipfile.ZipFile(old_form, "w") as z:
        z.writestr("%s-SAVES/%s/store.json" % (U1, X), good)
    check("not a mod save export" in str(raises(ms.StoreError, ms.import_stores, root, old_form, running=NO)), "a backup of older tools: refused as before")
    ms.clear(root, xuid=X, running=NO)
    # the remove dialog's delete, and that sweeps never reach -SAVES
    store(root, U1, X, {"keep": 1})
    loader_hodmods = os.path.join(tmp, "loader_data", "hodmods")
    os.makedirs(os.path.join(loader_hodmods, "shield-rod-RESOURCES-abc"))
    shutil.copytree(ms.saves_dir(root, U1), os.path.join(loader_hodmods, U1 + "-SAVES"))
    resources.delete_all(loader_hodmods, "shield-rod")
    resources.sweep(loader_hodmods, set())
    check(os.path.isdir(os.path.join(loader_hodmods, U1 + "-SAVES")), "resources sweeps leave -SAVES alone")
    bm.write_mods(os.path.join(tmp, "feat3"), [])
    check(os.path.isdir(ms.saves_dir(root, U1)), "the start's behaviour rewrite leaves the stores alone")
    bk = ms.delete_mod_saves(root, U1, running=NO)
    check(os.path.basename(bk).startswith(U1 + "-SAVES-") and not os.path.isdir(ms.saves_dir(root, U1)), "remove: delete")
    with zipfile.ZipFile(bk) as z:
        check("%s-SAVES/%s/store.json" % (U1, X) in z.namelist(), "remove: the backup holds it")
    check(ms.delete_mod_saves(root, U1, running=NO) == "", "remove: nothing there")
    # backups
    bs = ms.backups(root)
    check(len(bs) >= 4 and not any(b["old"] for b in bs), "backups listed: %r" % [b["name"] for b in bs])
    p = os.path.join(ms.base(root), ms.BACKUPS, bs[0]["name"])
    os.utime(p, (1, 1))
    check(ms.delete_old_backups(root, running=NO) == 1 and not os.path.exists(p), "old backups go on request")


def main():
    tmp = tempfile.mkdtemp(prefix="modstores_")
    try:
        root = os.path.join(tmp, "harmonyrecomp")
        os.makedirs(root)
        test_file()
        test_load(root)
        test_lock(root)
        test_lock_beside_a_test_copy(tmp, root)
        test_root(tmp, root)
        test_start(tmp, root)
        test_list_and_actions(tmp, root)
        test_version_guard(tmp, root)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print("%d ok, %d failed" % (ok, fails))
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
