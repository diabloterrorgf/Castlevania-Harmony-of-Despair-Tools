"""Fork phase F3, the Mod Loader side (RECOMP_FORK_PLAN.md): an OpenHoD build whose hodfork.json says "mod_host_api": 2 runs
mods in its own mod host. Checked here with fake game folders (api 2 against api 1 and a stock install; the game is never
started):
  (a) the sound-heap game mod writes no exe bytes there: its sizes (and what the installed packs need, even with the mod
      off) go into the copy's hodmods/copy.txt, only the two heap lines changing; no "needs the sound-heap mod" refusal;
      Game-sense reads the fork's log line instead of guest memory
  (b) pad-message-box reads "built into this build", asks for no proxy feature
  (c) any other mod that writes the game's code is refused with a fork reason (not "not a build these patches know")
  (d) the proxy marks (clone slot field, 64-slot shot pool, player modules) come from hodfork.json's "marks"
  .venv/Scripts/python.exe -I tools/hodlib/test_fork_f3.py"""
import ctypes
import json
import os
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
YOKO_V2 = os.path.join(HERE, "tests", "yoko-dive-kick-v2.hodmod")   # (the shipped copy before version 3: code writes)
sys.path.insert(0, TOOLS)
sys.path.insert(0, os.path.join(TOOLS, "editor"))
from hodlib import cotmkit, enemyproxy as ep, hodmod, modstores, playerhost  # noqa: E402
from hodlib import gamefiles  # noqa: E402

FAILS = []
MARKS = ["hodplayermodule dlltest12", "hodplayermodule dlltest12-15", "hodshotmodules 2", "hodshotmodules 3",
         "hodshotpool 64"]


def check(cond, what):
    print("%s %s" % ("ok  " if cond else "FAIL", what))
    if not cond:
        FAILS.append(what)


def write(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(data)


def elef_format1(root):
    """Enhanced Level Editor Features' last format 1 build (version 12: engine kinds, a stage_time block, the boots as
    item_slots around a stand-in icon overlay) as a .hodmod path: the shipped one is format 2 since version 13."""
    import make_hodmods
    icon = {"id": "jump-boots-icon", "target": "data/gimmick/icon/icon00_item.dds",
            "build": {"kind": "item-icon-art", "params": make_hodmods.JUMP_BOOTS_ICON_PARAMS, "output": "icon00_item.dds"},
            "expect_sha256": "0" * 64, "sha256": "1" * 64}
    path = os.path.join(root, "elef_format1", "collision-shapes.hodmod")
    if not os.path.exists(path):
        try:   # (with the older game here: its real icon overlay, as the shipped version 12 had)
            m, files = make_hodmods.collision_shapes_format1(gamefiles.EXE)
        except SystemExit:
            m, files = make_hodmods.collision_shapes_manifest_format1(icon), dict(make_hodmods.jump_boots_files(),
                                                                                  **make_hodmods.music_zones_files())
        write(path, hodmod.build_patch(make_hodmods.stamp_uuids(m), files))
    return path


def game(root, name, stamp):
    gdir = os.path.join(root, name)
    exe = os.path.join(gdir, "harmonyrecomp.exe")
    write(exe, b"MZ fake exe importing rexruntime.dll")
    if stamp is not None:
        write(os.path.join(gdir, ep.FORK_STAMP), stamp if isinstance(stamp, bytes) else json.dumps(stamp).encode())
    return exe


def L(key, n, nl="\n"):
    """A heap line as the tools write it (tagged: only tagged lines are theirs)."""
    return "%s %d%s%s" % (key, n, ep.HEAP_TAG, nl)


def copy_txt(exe):
    p = os.path.join(os.path.dirname(exe), ep.FOLDER, "copy.txt")
    return open(p, "rb").read().decode("utf-8") if os.path.exists(p) else None


def pack(market, folder, **info):
    write(os.path.join(market, folder, "mod.json"), json.dumps(dict(info, installed_package=1)).encode())


def stamp_helpers(root, exes):
    a2, a1, stock, bad, keep = exes
    check(ep.fork_api(a2) == 2 and ep.fork_api(a1) == 1 and ep.fork_api(stock) == 0 and ep.fork_api(None) == 0,
          "fork_api: 2, 1, 0 for a stock install and for no game")
    check(ep.fork_api(bad) == 0 and ep.fork_marks(bad) == set(), "fork_api / fork_marks: a damaged hodfork.json reads as none")
    check(ep.fork_marks(a2) == set(MARKS) and ep.fork_marks(a1) == set() and ep.fork_marks(stock) == set(),
          "fork_marks: the stamp's marks (api 2), none otherwise")
    check(ep.fork_host(a2) and not ep.fork_host(a1) and not ep.fork_host(stock) and not ep.fork_host(bad),
          "fork_host: only an api 2 fork")
    check(not ep.fork_host(keep) and ep.fork_api(keep) == 2,
          "fork_host: hodmods/proxy-on-fork.keep asks for the HoD proxy on the fork, so the proxy's rules stay")
    check(ep.fork_has_mark(a2, "hodshotmodules 3") and not ep.fork_has_mark(a1, "hodshotmodules 3"),
          "fork_has_mark")


def marks(root, exes, tools_proxy):
    a2, a1, stock, _bad, keep = exes
    saved = ep.PROXY
    try:
        ep.PROXY = tools_proxy   # (a proxy file with no marks)
        check(ep.pool_size(exe=a2) == 64 and ep.pool_size(exe=a1) == 0 and ep.pool_size(exe=stock) == 0
              and ep.pool_size(exe=keep) == 0 and ep.pool_size() == 0, "pool_size: 64 from the api 2 stamp; the others read the proxy file")
        check(ep.slot_field_ok(0x8BE00000, exe=a2) and not ep.slot_field_ok(0x8BE00000, exe=a1)
              and not ep.slot_field_ok(0x8BE00000, exe=stock), "slot_field_ok: slots up to 63 on an api 2 fork only")
        check(playerhost.proxy_ready(exe=a2) and playerhost.proxy_ready(seat=13, exe=a2) and playerhost.proxy_ready(seat=15, exe=a2),
              "playerhost.proxy_ready: all four seats on an api 2 fork")
        check(not playerhost.proxy_ready(exe=a1) and not playerhost.proxy_ready(seat=13, exe=stock),
              "playerhost.proxy_ready: an api 1 fork and a stock install read the (markless) proxy file")
        check(cotmkit.proxy_ready(exe=a2) and not cotmkit.proxy_ready(exe=a1) and cotmkit._pool(a2) == 64 and not cotmkit._pool(a1),
              "cotmkit: the shot modules' marks from the stamp on an api 2 fork")
        # only seat 12's mark: seats 13-15 stay off
        other = game(root, "seat12", {"hodfork": 1, "mod_host_api": 2, "marks": ["hodplayermodule dlltest12"]})
        check(playerhost.proxy_ready(exe=other) and not playerhost.proxy_ready(seat=13, exe=other),
              "playerhost.proxy_ready: seat 12's mark alone does not open seats 13-15")
        # a stamp with the pool's size mark of 32 only
        small = game(root, "pool32", {"hodfork": 1, "mod_host_api": 2, "marks": ["hodshotmodules 3", "hodshotpool 32"]})
        check(ep.pool_size(exe=small) == 32 and ep.slot_field_ok(0x86000000, exe=small) and not ep.slot_field_ok(0x89F00000, exe=small),
              "pool_size: a 32 mark takes slots 0-31 only")
        nopool = game(root, "nopool", {"hodfork": 1, "mod_host_api": 2, "marks": ["hodshotpool 64"]})
        check(ep.pool_size(exe=nopool) == 0, "pool_size: the size mark without hodshotmodules 3 is no pool")
    finally:
        ep.PROXY = saved


def heaps(root, exes):
    a2, a1, stock, _bad, _keep = exes
    market = os.path.join(root, "market_h")
    os.makedirs(market)
    old = ep._game_running
    ep._game_running = lambda e: False
    try:
        check(ep.sync_fork_heap(a2, market) is False and copy_txt(a2) is None,
              "heaps: nothing asked, no copy.txt made")
        check(ep.sync_fork_heap(a2, market, (64, 48)) is True and copy_txt(a2) == L("sound_heap_mib", 64) + L("object_heap_mib", 48),
              "heaps: the mod's sizes make copy.txt with both lines: %r" % copy_txt(a2))
        check(ep.sync_fork_heap(a2, market, (64, 48)) is False, "heaps: the same sizes again write nothing")
        # our tagged lines are replaced or removed; everything else stays as the user wrote it (comments, BOM, CRLF, keys)
        write(os.path.join(os.path.dirname(a2), ep.FOLDER, "copy.txt"),
              ("\ufeff# mine\r\nfoo 1\r\n" + L("sound_heap_mib", 32, "\r\n") + "bar 2\r\n" + L("object_heap_mib", 30, "\r\n")).encode("utf-8"))
        ep.sync_fork_heap(a2, market, (96, 0))
        check(copy_txt(a2) == "\ufeff# mine\r\nfoo 1\r\nbar 2\r\n" + L("sound_heap_mib", 96, "\r\n"),
              "heaps: only our tagged lines replaced or removed, BOM and CRLF kept: %r" % copy_txt(a2))
        write(os.path.join(os.path.dirname(a2), ep.FOLDER, "copy.txt"), b"# sound_heap_mib 20\nfoo 1\n")
        ep.sync_fork_heap(a2, market, (0, 0))
        check(copy_txt(a2) == "# sound_heap_mib 20\nfoo 1\n", "heaps: a commented line is not a key; nothing needed: file as it was")
        # the user's own (untagged) line is theirs: kept with the mod off and when the mod wants more; no line of ours
        mine = "foo 1\nsound_heap_mib 40\nobject_heap_mib 30 # mine\n"
        write(os.path.join(os.path.dirname(a2), ep.FOLDER, "copy.txt"), mine.encode())
        notes = []
        ep.sync_fork_heap(a2, market, (0, 0), notes)
        check(copy_txt(a2) == mine and not notes, "heaps: user lines kept with the mod off and nothing needed")
        ep.sync_fork_heap(a2, market, (128, 64), notes)
        check(copy_txt(a2) == mine and len(notes) == 2 and any("sound_heap_mib" in n for n in notes),
              "heaps: user lines kept when the mod wants more, and said: %r" % notes)
        write(os.path.join(os.path.dirname(a2), ep.FOLDER, "copy.txt"), b"sound_heap_mib 40\n")
        ep.sync_fork_heap(a2, market, (128, 64))
        check(copy_txt(a2) == "sound_heap_mib 40\n" + L("object_heap_mib", 64),
              "heaps: the key the user owns is skipped, the other gets our tagged line: %r" % copy_txt(a2))
        ep.sync_fork_heap(a2, market, (0, 0))
        check(copy_txt(a2) == "sound_heap_mib 40\n", "heaps: our tagged line goes when not needed, the user's stays")
        # an empty, blank or user-only copy.txt is never deleted; one holding only our tagged lines goes
        cp = os.path.join(os.path.dirname(a2), ep.FOLDER, "copy.txt")
        for body in (b"", b"\n  \n", b"# only a comment\n"):
            write(cp, body)
            ep.sync_fork_heap(a2, market, (0, 0))
            check(os.path.exists(cp) and open(cp, "rb").read() == body, "heaps: a copy.txt of %r with nothing to do is kept" % body)
        write(cp, L("sound_heap_mib", 64).encode())
        ep.sync_fork_heap(a2, market, (0, 0))
        check(not os.path.exists(cp), "heaps: a copy.txt holding only our tagged line goes when it is not needed")
        # the game running: said in the notes
        ep._game_running = lambda e: True
        notes = []
        check(ep.sync_fork_heap(a2, market, (64, 0), notes) is False and any("game is running" in n for n in notes),
              "heaps: the game running is said in the notes: %r" % notes)
        ep._game_running = lambda e: False
        # a non-numeric option value is no choice
        sh = hodmod.Patch(os.path.join(TOOLS, "modloader", "mods", "sound-heap.hodmod"))
        hodmod.identify = lambda p: {"path": p, "sha256": "0" * 64, "family": None, "build": None, "known": False}
        sh.option_values = lambda chosen=None: {"size": "abc", "objects": ""}
        r = hodmod.check(sh, a2)
        check(r["status"] == "compatible" and r["plan"]["fork_heap"] == {"sound": None, "objects": None},
              "hodmod.check: a non-numeric size is no choice, no error")
        # a copy.txt that is not UTF-8 is left alone, and said
        write(os.path.join(os.path.dirname(a2), ep.FOLDER, "copy.txt"), b"foo \xff\xfe 1\n")
        notes = []
        ep.sync_fork_heap(a2, market, (64, 0), notes)
        with open(os.path.join(os.path.dirname(a2), ep.FOLDER, "copy.txt"), "rb") as f:
            check(f.read() == b"foo \xff\xfe 1\n" and notes and "not UTF-8" in notes[0],
                  "heaps: a copy.txt that is not UTF-8 stays as it is and is said: %r" % notes)
        # a failed write has its own error (sync keeps it out of the base-game clone message)
        check(issubclass(ep.HeapSyncError, ep.SyncError), "heaps: HeapSyncError is a SyncError of its own")
        # a sync that fails says nothing of the HoD proxy on a fork, which runs base-game copies itself
        kept = ep._sync_outer, ep.base_clones, ep.runtime_of

        def fails(*_):
            raise ep.SyncError("no room")
        ep._sync_outer, ep.base_clones, ep.runtime_of = fails, lambda m: [("HoDMod_40", "zombi", "Zed")], lambda e: ("rt", "harmonyrecomp")
        try:
            said = []
            for exe in (a2, os.path.join(root, "no_fork", "harmonyrecomp.exe")):
                try:
                    ep.sync(exe, market)
                except ep.SyncError as e:
                    said.append(str(e))
            check(len(said) == 2 and said[0] == "no room" and "without the HoD proxy" in said[1],
                  "sync: a failure names the proxy only for another game than OpenHoD: %r" % said)
        finally:
            ep._sync_outer, ep.base_clones, ep.runtime_of = kept
        os.remove(os.path.join(os.path.dirname(a2), ep.FOLDER, "copy.txt"))
        # packs: the largest need wins, the mod's size when it is larger; the mod off still sizes the heap
        pack(market, "HoDMod_40", needs_sound_heap_mib=64, needs_object_heap_mib=48)
        pack(market, "HoDMusic_01", needs_sound_heap_mib=96)
        pack(market, "HoDMod_41", needs_sound_heap_mib=-1, needs_object_heap_mib=0)
        check(ep.pack_heap_needs(market) == (96, 48), "heaps: pack needs are the largest of the installed ones: %r" % (ep.pack_heap_needs(market),))
        ep.sync_fork_heap(a2, market, (0, 0))
        check(copy_txt(a2) == L("sound_heap_mib", 96) + L("object_heap_mib", 48), "heaps: mod off, packs size both heaps: %r" % copy_txt(a2))
        ep.sync_fork_heap(a2, market, (128, 32))
        check(copy_txt(a2) == L("sound_heap_mib", 128) + L("object_heap_mib", 48), "heaps: max(mod, packs): %r" % copy_txt(a2))
        ep.sync_fork_heap(a2, market, (9999, 0))
        check(copy_txt(a2).startswith(L("sound_heap_mib", 512)), "heaps: cut to the fork's top, 512")
        # the choice is kept for the syncs that follow (nothing passes it: Install, Play)
        ep.sync_fork_heap(a2, market, (128, 0))
        check(ep.fork_heap_lines(a2, market) == {"sound_heap_mib": 128, "object_heap_mib": 48},
              "heaps: the last start's choice is kept in hodmods/heap-choice.json")
        shutil.rmtree(os.path.join(market, "HoDMusic_01"))
        shutil.rmtree(os.path.join(market, "HoDMod_40"))
        ep.sync(a2, market)
        check(copy_txt(a2) == L("sound_heap_mib", 128), "heaps: sync() keeps the heaps current: %r" % copy_txt(a2))
        ep.sync_fork_heap(a2, market, (0, 0))
        check(copy_txt(a2) is None and not os.path.exists(os.path.join(os.path.dirname(a2), ep.FOLDER, "heap-choice.json")),
              "heaps: nothing needed any more: copy.txt (made by us) and the choice file go")
        # while the game runs nothing is written
        ep._game_running = lambda e: True
        check(ep.sync_fork_heap(a2, market, (64, 0)) is False and copy_txt(a2) is None, "heaps: the game running: no write")
        ep._game_running = lambda e: False
        # api 1 forks and stock installs are left alone
        pack(market, "HoDMusic_02", needs_sound_heap_mib=96)
        for exe in (a1, stock):
            ep.sync_fork_heap(exe, market, (64, 48))
            ep.sync(exe, market)
            check(copy_txt(exe) is None and not os.path.exists(os.path.join(os.path.dirname(exe), ep.FOLDER, "heap-choice.json")),
                  "heaps: %s writes no copy.txt" % os.path.basename(os.path.dirname(exe)))
    finally:
        ep._game_running = old


def check_mods(root, exes):
    a2, a1, stock, _bad, keep = exes
    mods = os.path.join(TOOLS, "modloader", "mods")
    saved = hodmod.identify
    # (the fork's exe hash is not one of the known builds: identify finds no family)
    hodmod.identify = lambda p: {"path": p, "sha256": "0" * 64, "family": None, "build": None, "known": False}
    try:
        sh = hodmod.Patch(os.path.join(mods, "sound-heap.hodmod"))
        pad = hodmod.Patch(os.path.join(mods, "pad-message-box.hodmod"))
        r = hodmod.check(sh, a2, chosen={"size": "64", "objects": "48"})
        check(r["status"] == "compatible" and "built into" in r["reason"], "sound-heap on api 2: compatible, built in: %r" % (r["status"], ))
        p = r["plan"] or {}
        check(p.get("early") == [] and p.get("early_lib") == [] and not p.get("modules") and p.get("fork_heap") == {"sound": 64, "objects": 48},
              "sound-heap on api 2: no exe write in the plan, the sizes in plan['fork_heap']: %r" % (p.get("fork_heap"),))
        r = hodmod.check(sh, a2)
        check(r["status"] == "compatible" and r["plan"]["fork_heap"] == {"sound": 32, "objects": 24},
              "sound-heap on api 2, defaults: the mod's own defaults (32, 24; the stock 24 is dropped by copy.txt): %r" % (r["plan"]["fork_heap"],))
        for exe, name in ((stock, "stock install"), (keep, "fork with proxy-on-fork.keep")):
            r = hodmod.check(sh, exe, chosen={"size": "64"})
            check(r["status"] == "incompatible" and "not a game build" in r["reason"],
                  "sound-heap on a %s: as before (not a build these patches know)" % name)
        r = hodmod.check(sh, a1, chosen={"size": "64"})
        check(r["status"] == "incompatible" and "older than its mod host" in r["reason"] and hodmod.NO_WRITES in r["reason"],
              "sound-heap on an api 1 fork: refused, no memory patching on OpenHoD: %r" % r["reason"])
        r = hodmod.check(pad, a2)
        check(r["status"] == "compatible" and "built into" in r["reason"] and r["plan"]["features"] == [] and not r["plan"]["early"],
              "pad-message-box on api 2: compatible, built in, no proxy feature: %r" % r["reason"])
        r = hodmod.check(pad, a1)
        check(r["status"] == "incompatible", "pad-message-box on an api 1 fork: as before (needs the proxy's build)")
        # any other mod that writes the game's code: a shipped one if any is left, else the fixture copy of
        # yoko-dive-kick version 2 (its dllYoko code writes; version 3, 2026-12-14, is a behaviour mod with none)
        other = next((os.path.join(mods, n) for n in sorted(os.listdir(mods)) if n.endswith(".hodmod")
                      and n not in ("sound-heap.hodmod", "pad-message-box.hodmod")
                      and hodmod.Patch(os.path.join(mods, n)).m["groups"]), None) or YOKO_V2
        check(os.path.exists(other) and hodmod.Patch(other).m["groups"], "(a mod with code writes to test with: %s)" % other)
        if other:
            q = hodmod.Patch(other)
            other = os.path.basename(other)
            r = hodmod.check(q, a2)
            check(r["status"] == "incompatible" and "OpenHoD build" in r["reason"] and "code patches" in r["reason"]
                  and "not a HarmonyRecomp" not in r["reason"] and r["plan"] is None,
                  "%s on api 2: refused with the fork reason: %r" % (other, r["reason"]))
            check(hodmod.NO_WRITES in r["reason"] and "fork row: " in r["reason"],
                  "%s on api 2: the reason names the fork row: %r" % (other, r["reason"]))
            r = hodmod.check(q, a1)
            check(r["status"] == "incompatible" and "older than its mod host" in r["reason"],
                  "%s on an api 1 fork: refused, no memory patching on OpenHoD: %r" % (other, r["reason"]))
            r = hodmod.check(q, keep)
            check(r["status"] == "incompatible" and "not a game build" in r["reason"],
                  "%s on a fork with proxy-on-fork.keep: the proxy route's reason, unchanged" % other)
    finally:
        hodmod.identify = saved


def fork_files(root, exes, tools_proxy):
    """(e) A mod that changes a game file needs the HoD proxy's redirects on a stock install; an api 2 fork's file layer
    serves them itself (C-fork-f3-redirects: the scan refused it with the proxy reason)."""
    import hashlib
    from modloader import hodmods
    a2, a1, stock, _bad, keep = exes
    M = hodmods.Mods
    check(M.fork_serves_files({"exe": a2}) and not any(M.fork_serves_files({"exe": e}) for e in (a1, stock, keep))
          and not M.fork_serves_files({}) and not M.fork_serves_files(None),
          "fork_serves_files: an api 2 fork only (not api 1, stock, proxy-on-fork.keep, no game)")
    gd = os.path.join(root, "gd_files")
    old = b"stock player table"
    write(os.path.join(gd, "data", "player", "player_default.def"), old)
    new = b"the mod's player table"
    sha = lambda b: hashlib.sha256(b).hexdigest()
    m = {"format": "hodmod", "format_version": 1, "id": "zz-files", "uuid": "0d6c4b1e-7f2a-4c55-9b0e-3a1d2e4f5a60",
         "version": 1, "title": "ZZ files", "summary": "test", "author": "test", "online": "safe", "needs": ["file-overlay"],
         "builds": [{"name": "harmonyrecomp-v0.6.0", "family": "harmonyrecomp", "tested": False}],
         "overlays": [{"id": "def", "file": "files/player_default.def", "target": "data/player/player_default.def",
                       "expect_sha256": sha(old), "sha256": sha(new)}]}
    mods_dir = os.path.join(root, "mods_files")
    write(os.path.join(mods_dir, "zz-files.hodmod"), hodmod.build_patch(m, {"files/player_default.def": new}))
    store = {"hodmods.json": {"zz-files": {"enabled": True, "order": 0}}}
    ml = M(mods_dir, os.path.join(root, "data_files"), lambda n, d: store.get(n, d), lambda n, v: store.__setitem__(n, v),
           lambda c: gd, lambda c: None, lambda c: [])
    saved, saved_id = ep.PROXY, hodmod.identify
    hodmod.identify = lambda p: {"path": p, "sha256": "0" * 64, "family": None, "build": None, "known": False}
    try:
        ep.PROXY = tools_proxy   # (the tools' proxy has no redirect marks)
        for exe, name, want in ((a2, "api 2 fork", True), (stock, "stock install", False), (a1, "api 1 fork", False)):
            mods, stack = ml.scan({"exe": exe})
            r = next((x for x in mods if x.get("id") == "zz-files"), {})
            ok = r.get("status") != "incompatible"
            check(ok == want and (want or "redirects" in (r.get("reason") or "")),
                  "scan: a mod changing a game file on a %s: %s (%s: %s)" % (name, "on" if want else "refused for the proxy's redirects",
                                                                        r.get("status"), r.get("reason")))
            if want:
                check(stack.data.get("data/player/player_default.def") == new,
                      "scan: on the api 2 fork the mod's file is in the start's files (the redirect table the fork serves)")
        # the tools' proxy with its redirect marks (the usual state): a DLC file still can't be on the fork
        marked = os.path.join(root, "dxgi_marked.dll")
        write(marked, ep.PROXY_MARK + b"\0" + M.REDIRECT_MARK + b"\0" + M.NEW_FOLDERS_MARK)
        ep.PROXY = marked
        M._ready_key = None
        other = os.path.join(gd, "data", "player", "zz_dlc_marker.def")   # (stands in for a DLC package's file)
        write(other, old)
        dm = dict(m, id="zz-dlc", uuid="0d6c4b1e-7f2a-4c55-9b0e-3a1d2e4f5a61", title="ZZ dlc",
                  overlays=[dict(m["overlays"][0], target="data/player/zz_dlc_marker.def", file="files/x.def")])
        write(os.path.join(mods_dir, "zz-dlc.hodmod"), hodmod.build_patch(dm, {"files/x.def": new}))
        store["hodmods.json"]["zz-dlc"] = {"enabled": True, "order": 1}
        class AsDlc:   # (the loader's view of hodmod: the scan's DLC rule counts this target as a DLC file; the
            def __getattr__(self, n):   # parser keeps the real split_dlc)
                return getattr(hodmod, n)

            @staticmethod
            def split_dlc(t):
                return (1, "data/player/player_default.def") if t and t.endswith("zz_dlc_marker.def") else hodmod.split_dlc(t)
        hodmods.hodmod = AsDlc()
        try:
            scans = [(exe, name, ml.scan({"exe": exe})[0]) for exe, name in ((a2, "api 2 fork"), (stock, "stock install"))]
        finally:
            hodmods.hodmod = hodmod
        for exe, name, mods in scans:
            by = {x.get("id"): x for x in mods}
            r, d = by.get("zz-files", {}), by.get("zz-dlc", {})
            check(r.get("status") != "incompatible", "scan, marked proxy, %s: the game-file mod is on (%s)" % (name, r.get("reason")))
            if exe == a2:
                check(d.get("status") == "incompatible" and "OpenHoD" in (d.get("reason") or ""),
                      "scan, marked proxy, api 2 fork: a DLC-file mod is refused, the fork doesn't serve DLC files (%s)" % d.get("reason"))
            else:
                check("OpenHoD" not in (d.get("reason") or ""),
                      "scan, marked proxy, stock: no fork reason on the DLC-file mod (%s: %s)" % (d.get("status"), d.get("reason")))
        M._ready_key = None
    finally:
        ep.PROXY, hodmod.identify = saved, saved_id


def fork_content(root, exes, tools_proxy):
    """(f) T-modloader-fork-dlc-rows: an api 2 fork whose stamp lists "content-rows" (fork 980fc11 and later) serves
    official DLC packages' files (content: rows), new ones (item tables) too: the scan, the item tables and the start
    guard take such mods there; an api 2 fork without the feature (older builds) and the stock install keep the old
    rules."""
    import hashlib
    import types
    from modloader import hodmods
    a2, a1, stock, _bad, keep = exes
    M = hodmods.Mods
    a2c = game(root, "api2c", {"openhod": 1, "mod_host_api": 2, "marks": MARKS, "features": ["content-rows"]})
    keepc = game(root, "keepc", {"openhod": 1, "mod_host_api": 2, "marks": MARKS, "features": ["content-rows"]})
    write(os.path.join(os.path.dirname(keepc), ep.FOLDER, ep.FORK_PROXY_KEEP), b"x")
    a1c = game(root, "api1c", {"openhod": 1, "mod_host_api": 1, "features": ["content-rows"]})
    oddc = game(root, "oddc", {"openhod": 1, "mod_host_api": 2, "features": "content-rows"})
    api = {v: game(root, "gameapi%d" % i, {"openhod": 1, "mod_host_api": 2, "game_api": v})
           for i, v in enumerate(((1, 24), (1, 25), (25,), "x", (1, 26)))}
    check([ep.fork_game_api(api[v]) for v in api] == [24, 25, 0, 0, 26] and ep.fork_game_api(a2) == ep.fork_game_api(stock) == 0,
          "the game API the stamp names; 0 without one")
    check([ep.enemies_by_room(api[v]) for v in api] == [False, True, False, False, True] and not ep.enemies_by_room(stock),
          "enemies by free memory: from game API 25 on")
    check([ep.enemies_agreed(api[v]) for v in api] == [False, False, False, False, True] and not ep.enemies_agreed(stock),
          "one enemy count for an online game's PCs: from game API 26 on")
    check(ep.fork_features(a2c) == {"content-rows"} and ep.fork_features(a2) == set() and ep.fork_features(stock) == set()
          and ep.fork_features(oddc) == set() and ep.fork_features(None) == set(),
          "fork_features: the stamp's list; none for an older stamp, stock, a non-list, no game")
    check(M.fork_serves_content({"exe": a2c})
          and not any(M.fork_serves_content({"exe": e}) for e in (a2, a1, stock, keep, keepc, a1c, oddc))
          and not M.fork_serves_content({}) and not M.fork_serves_content(None),
          "fork_serves_content: an api 2 fork listing content-rows only (not an older api 2 stamp, api 1, stock, "
          "proxy-on-fork.keep, no game)")
    gd = os.path.join(root, "gd_content")
    old, new = b"stock package file", b"the mod's package file"
    write(os.path.join(gd, "data", "player", "zz_dlc_marker.def"), old)   # (stands in for a DLC package's file)
    sha = lambda b: hashlib.sha256(b).hexdigest()
    m = {"format": "hodmod", "format_version": 1, "id": "zz-dlc", "uuid": "0d6c4b1e-7f2a-4c55-9b0e-3a1d2e4f5a71",
         "version": 1, "title": "ZZ dlc", "summary": "test", "author": "test", "online": "safe", "needs": ["file-overlay"],
         "builds": [{"name": "harmonyrecomp-v0.6.0", "family": "harmonyrecomp", "tested": False}],
         "overlays": [{"id": "def", "file": "files/x.def", "target": "data/player/zz_dlc_marker.def",
                       "expect_sha256": sha(old), "sha256": sha(new)}]}
    mods_dir = os.path.join(root, "mods_content")
    write(os.path.join(mods_dir, "zz-dlc.hodmod"), hodmod.build_patch(m, {"files/x.def": new}))
    store = {"hodmods.json": {"zz-dlc": {"enabled": True, "order": 0}}}
    ml = M(mods_dir, os.path.join(root, "data_content"), lambda n, d: store.get(n, d),
           lambda n, v: store.__setitem__(n, v), lambda c: gd, lambda c: None, lambda c: [])

    class AsDlc:   # (as in fork_files: the loader's DLC rule counts this target as a DLC package's file)
        def __getattr__(self, n):
            return getattr(hodmod, n)

        @staticmethod
        def split_dlc(t):
            return (1, "data/player/player_default.def") if t and t.endswith("zz_dlc_marker.def") else hodmod.split_dlc(t)
    saved, saved_id = ep.PROXY, hodmod.identify
    hodmod.identify = lambda p: {"path": p, "sha256": "0" * 64, "family": None, "build": None, "known": False}
    hodmods.hodmod = AsDlc()
    try:
        for proxy, pname in ((tools_proxy, "unmarked proxy"), (None, "marked proxy")):
            if proxy is None:
                proxy = os.path.join(root, "dxgi_marked_c.dll")
                write(proxy, ep.PROXY_MARK + b"\0" + M.REDIRECT_MARK + b"\0" + M.NEW_FOLDERS_MARK)
            ep.PROXY = proxy
            M._ready_key = None
            for exe, name, want in ((a2c, "content-rows fork", True), (a2, "older api 2 fork", False),
                                    (stock, "stock install", pname == "marked proxy")):
                mods, stack = ml.scan({"exe": exe})
                d = next((x for x in mods if x.get("id") == "zz-dlc"), {})
                on = d.get("status") != "incompatible"
                why = d.get("reason") or ""
                check(on == want and (on or ("OpenHoD" in why) == (exe == a2)),
                      "scan, %s, %s: the DLC-file mod %s (%s: %s)" % (pname, name, "is on" if want else "is refused",
                                                                    d.get("status"), why))
                if exe == a2c:
                    check(stack.data.get("data/player/zz_dlc_marker.def") == new,
                          "scan, %s, content-rows fork: the DLC file is in the start's files" % pname)
        # the item tables (new files in official DLC packages): item_slots refuses them on an older fork only
        items = types.SimpleNamespace(id="zz-items", uuid="0d6c4b1e-7f2a-4c55-9b0e-3a1d2e4f5a72", m={
            "overlays": [], "item_slots": [{"id": "g", "uuid": "0d6c4b1e-7f2a-4c55-9b0e-3a1d2e4f5a73", "kind": "glyph",
                                       "tested_index": 150}]})
        st = {items.id: {"enabled": True}}
        for exe, name, refused in ((a2c, "content-rows fork", False), (a2, "older api 2 fork", True)):
            stack = ml.scan({"exe": exe})[1]
            ff, fc = M.fork_serves_files({"exe": exe}), M.fork_serves_content({"exe": exe})
            slots = ml.item_slots([(0, None, (items, "x", False))], st, stack, frozenset(), ff, fc)
            why = slots.errors.get(items.uuid) or ""
            check(("a newer OpenHoD build does" in why) == refused,
                  "item_slots, %s: %s (%s)" % (name, "refused for DLC files" if refused else "no DLC-file refusal", why))
        # the start guard (before_start): on the content-rows fork the DLC row goes into the redirect table as a
        # content: row in the installed package's folder; an older fork refuses the start (reached here by letting the
        # scan see the feature and the guard not, as if the stamp changed between them: the scan keeps such mods off)
        dlc = os.path.join(root, "content_c", "00000002")
        write(os.path.join(dlc, "PkgOne", "000info", "package01.dat"), b"x")
        ml._packages = lambda c: dlc
        M._ready_key = None
        for exe, name, refused in ((a2c, "content-rows fork", False), (a2, "older api 2 fork", True)):
            cfg = {"exe": exe, "content_root": os.path.join(root, "content_c")}
            if refused:
                calls = []
                ml.fork_serves_content = lambda c: (calls.append(1), len(calls) == 1)[1]
            try:
                ml.before_start(cfg, False)
                got = None
            except hodmod.PatchError as e:
                got = str(e)
            finally:
                ml.__dict__.pop("fork_serves_content", None)
            check((got is not None and "a newer OpenHoD build does" in got) if refused else got is None,
                  "before_start, %s: %s (%s)" % (name, "refused" if refused else "starts", got))
            if not refused and got is None:
                table = open(ml.start_redirects, encoding="utf-8").read() if ml.start_redirects else ""
                check(("root content " + dlc) in table and "content:PkgOne/" in table,
                      "before_start, content-rows fork: the table has root content and a content:PkgOne/ row (%r)" % table)
    finally:
        ep.PROXY, hodmod.identify = saved, saved_id
        hodmods.hodmod = hodmod
        M._ready_key = None


BH_FEATURES = ["content-rows", "behaviour", "boss-rules", "enemy-paths", "gimmick-tags", "menu-icons", "fields", "motions"]


def fork_behaviour(root, exes, tools_proxy):
    """(g) T-modloader-fork-behaviour: an api 2 fork whose stamp lists "behaviour" (fork sdk-newest 29bcdb8 and later,
    src/hod/host.h kFeatures) runs behaviour mods and the hub features it lists in its own source: check() takes a
    behaviour mod there (no "not a game build", no "made for HarmonyRecomp v0.6.0 only"), refuses what the stamp
    doesn't list (kinds, stage_time); hub_ready answers from the stamp, never this tools' dxgi.dll; _proxy_features
    places no proxy and writes no keep file. An older fork build and an older install keep the old answers."""
    from modloader import hodmods
    from modloader import modloader as ml
    a2, _a1, stock, _bad, keep = exes
    M = hodmods.Mods
    bh = game(root, "api2bh", {"openhod": 1, "mod_host_api": 2, "marks": MARKS, "features": BH_FEATURES})
    keepbh = game(root, "keepbh", {"openhod": 1, "mod_host_api": 2, "marks": MARKS, "features": BH_FEATURES})
    write(os.path.join(os.path.dirname(keepbh), ep.FOLDER, ep.FORK_PROXY_KEEP), b"x")
    rows = game(root, "api2rows", {"openhod": 1, "mod_host_api": 2, "marks": MARKS, "features": ["content-rows"]})
    check(M.fork_runs_behaviour({"exe": bh}) and not any(M.fork_runs_behaviour({"exe": e}) for e in
                                                          (a2, rows, stock, keep, keepbh)) and not M.fork_runs_behaviour(None),
          "fork_runs_behaviour: an api 2 fork listing behaviour only (not content-rows only, an older stamp, stock, "
          "proxy-on-fork.keep, no game)")

    def manifest(mid, n, **extra):
        return dict({"format": "hodmod", "format_version": 1, "id": mid, "uuid": "6f1a2b3c-4d5e-4f60-8a71-b2c3d4e5f6%02d" % n,
                     "version": 1, "title": mid, "summary": "test", "author": "test", "online": "safe",
                     "needs": ["behaviour"],
                     "builds": [{"name": "harmonyrecomp-v0.6.0", "family": "harmonyrecomp", "tested": False}],
                     "behaviour": {"api": 1, "families": ["harmonyrecomp"], "reload": "stage",
                                   "scripts": [{"id": "main", "lua": "files/behaviour/main.lua"}]}}, **extra)
    lua = {"files/behaviour/main.lua": b'hod.log("info", "T", "loaded")\n'}
    pdir = os.path.join(root, "bh_mods")
    os.makedirs(pdir, exist_ok=True)

    def patch(m):
        path = os.path.join(pdir, m["id"] + ".hodmod")
        write(path, hodmod.build_patch(m, lua))
        return hodmod.Patch(path)
    plain = patch(manifest("bh-plain", 1))
    shipped = os.path.join(TOOLS, "modloader", "mods")
    timed = hodmod.Patch(elef_format1(root))   # (Enhanced Level Editor Features' format 1 build:
    # behaviour, engine kinds and a stage_time block)
    kinds_only = hodmod.Patch(elef_format1(root))
    kinds_only.m = dict(kinds_only.m, stage_time=None)   # (as if it had no stage_time block: kinds alone)
    saved_id, saved_proxy = hodmod.identify, ep.PROXY
    fork_id = lambda p: {"path": p, "sha256": "0" * 64, "family": None, "build": None, "known": False}
    hodmod.identify = fork_id
    try:
        r = hodmod.check(plain, bh)
        check(r["status"] == "compatible" and r["build"] == "hodfork" and r["family"] == "harmonyrecomp"
              and (r["plan"] or {}).get("features") == ["behaviour"],
              "check, behaviour fork: the Lua mod is compatible, build hodfork, plan features [behaviour] (%s: %s)" % (
                  r["status"], r["reason"]))
        for exe, name in ((a2, "older api 2 fork"), (rows, "content-rows-only fork"), (keepbh, "proxy-on-fork.keep")):
            r = hodmod.check(plain, exe)
            check(r["status"] == "incompatible" and "not a game build" in r["reason"],
                  "check, %s: as before (%s)" % (name, r["reason"]))
        try:
            r = hodmod.check(timed, bh)
            ok = r["status"] == "incompatible" and "stage_time" in r["reason"] and "OpenHoD" in r["reason"]
        except Exception as e:   # (a manifest this test got wrong: reported, not a crash)
            r, ok = {"reason": "error %r" % e}, False
        check(ok, "check, behaviour fork: a stage_time block is refused there (%s)" % r["reason"])
        try:
            r = hodmod.check(kinds_only, bh)
            ok = r["status"] == "incompatible" and "kinds" in r["reason"] and "OpenHoD" in r["reason"]
        except Exception as e:
            r, ok = {"reason": "error %r" % e}, False
        check(ok, "check, behaviour fork: a mod with engine kinds is refused (kinds is not in the stamp) (%s)"
              % r["reason"])
        # a fork whose stamp lists the engine kinds and "stage-time" (fork stagetime.h, kinds read in source): the same
        # mod is compatible; its stage_time block needs no watcher (plan stage_time off, fork_stage_time on)
        kst = game(root, "api2kst", {"openhod": 1, "mod_host_api": 2, "marks": MARKS, "features": BH_FEATURES + [
            "kinds", "kinds2", "kinds3", "kinds4", "gates", "boss", "labels", "stage-time"]})
        # (the mod's item slots and sprite edits read the game's files: an older install's, else only the refusals)
        gd = os.environ.get("HOD_GAME_DATA") or gamefiles.ASSETS
        gd = gd if os.path.isdir(os.path.join(gd, "data", "gimmick", "icon")) else None
        try:
            r = hodmod.check(timed, kst, game_data=gd)
            pl = r["plan"] or {}
            ok = (r["status"] == "compatible" and r["build"] == "hodfork" and "kinds" in (pl.get("features") or [])
                  and pl.get("stage_time") is False and pl.get("fork_stage_time") is True) if gd else (
                "stage_time" not in r["reason"] and "kinds" not in r["reason"] and hodmod.NO_WRITES not in r["reason"])
        except Exception as e:
            r, ok = {"reason": "error %r" % e}, False
        check(ok, "check, kinds + stage-time fork: Enhanced Level Editor Features is compatible, no watcher (%s)"
              % r["reason"])
        # survival-arena: a fork whose stamp lists it (fork survivalarena.h: the stage start plays the arena) takes the
        # built-in Survival arena mod with no watcher (plan survival_arena off, fork_survival_arena on)
        sva_exe = game(root, "api2sva", {"openhod": 1, "mod_host_api": 2, "marks": MARKS,
                                         "features": BH_FEATURES + ["survival-arena"]})
        sva_mod = hodmod.Patch(os.path.join(shipped, "survival-arena.hodmod"))
        r = hodmod.check(sva_mod, sva_exe)
        pl = r["plan"] or {}
        check(r["status"] == "compatible" and r["build"] == "hodfork" and pl.get("survival_arena") is False
              and pl.get("fork_survival_arena") is True,
              "check, survival-arena fork: Survival arena is compatible, no watcher (%s)" % r["reason"])
        r = hodmod.check(sva_mod, bh)
        check(r["status"] == "incompatible" and "survival_arena" in r["reason"] and hodmod.NO_WRITES in r["reason"],
              "check, survival-arena: a fork without it in its stamp still refuses (%s)" % r["reason"])
        # survival-chapters: Survival's chapter is chosen in the game: the block loads and does nothing
        svc = game(root, "api2svc", {"openhod": 1, "mod_host_api": 2, "marks": MARKS,
                                     "features": BH_FEATURES + ["survival-arena", "survival-chapters"]})
        r = hodmod.check(sva_mod, svc)
        pl = r["plan"] or {}
        check(r["status"] == "compatible" and pl.get("survival_chapters") is True and pl.get("survival_arena") is False
              and "fork_survival_arena" not in pl and "choose the chapter in the game" in r["reason"],
              "check, survival-chapters fork: a survival_arena block loads and says it does nothing (%s)" % r["reason"])
        kno = game(root, "api2kno", {"openhod": 1, "mod_host_api": 2, "marks": MARKS, "features": BH_FEATURES + ["kinds"]})
        r = hodmod.check(timed, kno)
        check(r["status"] == "incompatible" and "stage_time" in r["reason"],
              "check, kinds fork without stage-time: the stage_time block is still refused (%s)" % r["reason"])
        r = hodmod.check(kinds_only, kno, game_data=gd)
        check(r["status"] == "compatible" and "kinds" in (r["plan"] or {}).get("features", []) if gd else
              "kinds" not in r["reason"] and hodmod.NO_WRITES not in r["reason"],
              "check, kinds fork: a mod with engine kinds and no stage_time block is compatible (%s)" % r["reason"])
        # HarmonyRecomp v0.6.0 unchanged: the build the mod names, through the tools' proxy
        hodmod.identify = lambda p: {"path": p, "sha256": "1" * 64, "family": "harmonyrecomp", "build": "harmonyrecomp-v0.6.0",
                                     "known": True}
        r = hodmod.check(plain, stock)
        check(r["status"] == "compatible" and r["build"] == "harmonyrecomp-v0.6.0" and r["plan"]["features"] == ["behaviour"]
              and "OpenHoD" not in r["reason"], "check, HarmonyRecomp v0.6.0: as before (%s: %s)" % (r["status"], r["reason"]))
        hodmod.identify = fork_id
        # hub_ready: the stamp on a behaviour fork; this tools' dxgi.dll elsewhere
        proxy = os.path.join(root, "dxgi_bh.dll")
        write(proxy, hodmod.BEHAVIOUR_VAR.encode() + b"\0" + hodmod.HUB_VAR.encode() + b"\0boss-rules\0kinds\0")
        ep.PROXY = proxy
        M._hub_key = None
        got = {f: M.runs_feature(f, {"exe": bh}) for f in ("behaviour", "boss-rules", "enemy-paths", "fields", "motions",
                                                        "kinds", "card-icon", "wide-maps")}
        check(got == {"behaviour": True, "boss-rules": True, "enemy-paths": True, "fields": True, "motions": True,
                      "kinds": False, "card-icon": False, "wide-maps": False},
              "runs_feature, behaviour fork: what the stamp lists, never the proxy (%r)" % got)
        check(not M.runs_feature("behaviour", {"exe": a2}) and not M.runs_feature("boss-rules", {"exe": rows}),
              "runs_feature, older fork builds: off (they don't run the engine; the tools' proxy is never placed there)")
        check(M.runs_feature("behaviour", {"exe": stock}) and M.runs_feature("boss-rules", {"exe": stock})
              and M.hub_ready("behaviour") and not M.runs_feature("enemy-paths", {"exe": stock}),
              "runs_feature, stock install or no game: this tools' dxgi.dll, as before")
        check(M.runs_feature("behaviour", {"exe": keepbh}) == M.hub_ready("behaviour"),
              "runs_feature, proxy-on-fork.keep: the proxy's answer (the fork's host is off)")
        # mod stores and an optional feature: the stamp, never the tools' dxgi.dll (T-modloader-fork-dxgi-leftovers)
        write(proxy, hodmod.BEHAVIOUR_VAR.encode() + b"\0" + b"\0" + modstores.PROXY_MARK + b"\0" + modstores.PROXY_MARK2 + b"\0" + modstores.PROXY_MARK3)
        M._ready_key = None
        stg = game(root, "api2stores", {"openhod": 1, "mod_host_api": 2, "marks": MARKS,
                                        "features": BH_FEATURES + ["stores", "stores-guard", "stores-big"]})
        got = [(M.stores_ready(c), M.stores_guard(c), M.stores_big(c)) for c in ({"exe": bh}, {"exe": stg}, {"exe": rows})]
        check(got == [(False, False, False), (True, True, True), (False, False, False)],
              "stores_*, an OpenHoD build: its stamp's stores marks, never the proxy's (%r)" % (got,))
        hw = patch(manifest("bh-hidden-warp", 2, needs=["behaviour", "hidden-warp"], features=[{"id": "hidden-warp", "families": ["harmonyrecomp"]}]))
        r = hodmod.check(hw, bh)
        check(r["status"] == "compatible" and "hidden-warp" not in r["reason"],
              "check, behaviour fork without hidden-warp: the optional feature never makes the mod incompatible (%s: %s)"
              % (r["status"], r["reason"]))
        # _proxy_features: no proxy, no keep file on a behaviour fork; what it doesn't list stays off
        hm = os.path.join(os.path.dirname(bh), ep.FOLDER)
        write(os.path.join(hm, "behaviour.keep"), b"an earlier start's")
        real_sync, calls = ep.sync, []
        ep.sync = lambda *a, **k: calls.append(a)
        try:
            why = {}
            feats = {"behaviour": hodmod.BEHAVIOUR_VAR, "boss-rules": hodmod.HUB_VAR, "card-icon": hodmod.HUB_VAR}
            out = ml._proxy_features({"exe": bh}, feats, (), why)
            check(out == {"behaviour": hodmod.BEHAVIOUR_VAR, "boss-rules": hodmod.HUB_VAR} and "card-icon" in why
                  and "OpenHoD" in why["card-icon"] and not calls
                  and not [n for n in os.listdir(hm) if n.endswith(".keep")],
                  "_proxy_features, behaviour fork: served features kept, card-icon off with the fork reason, no sync, "
                  "no keep file (%r %r %r)" % (out, why, os.listdir(hm)))
            try:
                ml._proxy_features({"exe": bh}, {"card-icon": hodmod.HUB_VAR}, ("card-icon",), {})
                got = None
            except ml.chapterpack.PackError as e:
                got = str(e)
            check(got is not None and "OpenHoD" in got, "_proxy_features, behaviour fork: a chapter needing an "
                  "unlisted feature refuses the start (%s)" % got)
        finally:
            ep.sync = real_sync
        # the scan: the Lua mod is on for the behaviour fork, refused on an older one
        mods_dir = os.path.join(root, "mods_bh")
        os.makedirs(mods_dir, exist_ok=True)
        shutil.copy(os.path.join(pdir, "bh-plain.hodmod"), mods_dir)
        store = {"hodmods.json": {"bh-plain": {"enabled": True, "order": 0}}}
        gd = os.path.join(root, "gd_bh")
        os.makedirs(gd, exist_ok=True)
        ldr = M(mods_dir, os.path.join(root, "data_bh"), lambda n, d: store.get(n, d),
                lambda n, v: store.__setitem__(n, v), lambda c: gd, lambda c: None, lambda c: [])
        for exe, name, want in ((bh, "behaviour fork", True), (a2, "older api 2 fork", False)):
            d = next((x for x in ldr.scan({"exe": exe})[0] if x.get("id") == "bh-plain"), {})
            check((d.get("status") not in (None, "incompatible")) == want,
                  "scan, %s: the Lua mod %s (%s: %s)" % (name, "is on" if want else "is refused", d.get("status"),
                                                         d.get("reason")))
    finally:
        hodmod.identify, ep.PROXY = saved_id, saved_proxy
        M._hub_key = None


def start_setup_refusal(root, exes):
    """start_setup on an api 2 fork: no "needs the sound-heap mod" refusal, copy.txt written; an api 1 fork refuses as before."""
    import types
    from modloader import modloader as ml
    a2, a1, stock, _bad, _keep = exes
    market = os.path.join(root, "market_s")
    os.makedirs(market)
    pack(market, "HoDMusic_03", needs_sound_heap_mib=96)
    saved = {k: getattr(ml, k) for k in ("chapter_needs", "_proxy_features", "packages", "marketplace", "modpackage", "HODMODS")}
    real_sync, real_running = ep.sync, ep._game_running
    act = []
    fake = types.SimpleNamespace(
        before_start=lambda cfg, running, saved=None: list(act), features=lambda a: {}, list=lambda cfg: [],
        start_redirects=None, hub_ready=lambda fid: False, feature_root=lambda: os.path.join(root, "featdata"),
        write_feature_data=lambda *a, **k: os.path.join(root, "featdata"),
        slots_path=os.path.join(root, "slots.json"), fork_has=lambda cfg, fid: False)   # (write_fork_identity: no
        # registry file = no slots; start_setup asks fork_has for the fork-only folders)
    try:
        ml.HODMODS = fake
        ml.chapter_needs = lambda pk, feats, on, builtin, kind_mods=(), on_uuids=None: ({"sound-heap": ["a music pack"]}, {"sound-heap"})
        ml._proxy_features = lambda cfg, feats, wanted, why: dict(feats)
        ml.packages = lambda cfg: []
        ml.marketplace = lambda cfg: market
        ml.modpackage = types.SimpleNamespace(installed=lambda d: {})
        ep.sync = lambda exe, mk: {}
        ep._game_running = lambda e: False
        for exe, name, refuses in ((a2, "api 2 fork", False), (a1, "api 1 fork", True), (stock, "stock install", True)):
            cfg = {"exe": exe, "content_root": market}
            try:
                st = ml.start_setup(cfg)
                got = False
            except ml.chapterpack.PackError as e:
                got = "sound-heap" in str(e) or "Mod Loader" in str(e) or "game mod" in str(e)
                st = None
            check(got == refuses and (st is None) == refuses, "start_setup on a %s: the unmet sound-heap need %s" % (
                name, "refuses, as before" if refuses else "does not refuse (the fork sizes the heap)"))
        check(copy_txt(a2) == L("sound_heap_mib", 96), "start_setup on api 2, mod off: copy.txt holds the pack's need: %r" % copy_txt(a2))
        act.append({"id": "sound-heap", "title": "Bigger sound and object memory", "patch": None,
                    "check": {"plan": {"features": [], "files": {}, "fork_heap": {"sound": 128, "objects": 48}}}})
        ml.chapter_needs = lambda pk, feats, on, builtin, kind_mods=(), on_uuids=None: ({}, set())
        ml.start_setup({"exe": a2, "content_root": market})
        check(copy_txt(a2) == L("sound_heap_mib", 128) + L("object_heap_mib", 48), "start_setup on api 2, mod on: its sizes (above the pack's): %r" % copy_txt(a2))
        check(copy_txt(a1) is None and copy_txt(stock) is None, "start_setup: api 1 fork and stock get no copy.txt")
        # what a start leaves out of the level scripts is told with the start's notes, not only on stderr
        real_levels = ml.start_level_scripts
        try:
            ml.start_level_scripts = lambda cfg, pkgs, value, log=None, log_full=None: (log("level script of X left out: why"), value)[1]
            st = ml.start_setup({"exe": a2, "content_root": market})
            check("level script of X left out: why" in st["save_notes"] and st["level_notes"] == ["level script of X left out: why"],
                  "start_setup: a level script left out is in the start's notes (%s)" % st["save_notes"])
        finally:
            ml.start_level_scripts = real_levels
        # a stage_time mod on an OpenHoD build with "stage-time" (plan fork_stage_time): the installed chapters' limits
        # go into kinds\stage_time.txt for its stage start in source (no watcher); none asked: no file, none left over
        st_file = os.path.join(root, "featdata", "kinds", "stage_time.txt")
        real_limits = ml.stagetime.limits_from_content
        act.append({"id": "collision-shapes", "title": "Enhanced Level Editor Features", "patch": None,
                    "check": {"plan": {"features": [], "files": {}, "stage_time": False, "fork_stage_time": True}}})
        try:
            ml.stagetime.limits_from_content = lambda d: {"stage31_99": 300} if d == market else {}
            st = ml.start_setup({"exe": a2, "content_root": market})
            got = open(st_file, encoding="ascii").read() if os.path.exists(st_file) else None
            check(got == "stagetime 1\nstage31_99 300\n" and any("stage_time.txt" in x for x in st["kinds"])
                  and st["env"].get(hodmod.HUB_DATA_VAR) == os.path.join(root, "featdata"),
                  "start_setup, fork_stage_time: kinds\\stage_time.txt written, HOD_FEATURE_DATA set (%r)" % got)
            ml.stagetime.limits_from_content = lambda d: {}
            ml.start_setup({"exe": a2, "content_root": market})
            check(not os.path.exists(st_file), "start_setup, fork_stage_time: no chapter asks: the old file goes")
            ml.stagetime.limits_from_content = lambda d: {"stage31_99": 301}
            try:
                ml.start_setup({"exe": a2, "content_root": market})
                got = False
            except ml.chapterpack.PackError as e:
                got = "stage31_99" in str(e)
            check(got, "start_setup, fork_stage_time: a limit the fork would refuse stops the start")
        finally:
            ml.stagetime.limits_from_content = real_limits
            act.pop()
        # a survival_arena mod on an OpenHoD build with "survival-arena" (plan fork_survival_arena): the picked arena
        # goes into kinds\survival_arena.txt for its stage start in source (no watcher); none: no file
        sa_file = os.path.join(root, "featdata", "kinds", "survival_arena.txt")
        real_arenas = ml.survivalarena.arenas_from_content
        act.append({"id": "survival-arena", "title": "Survival arena", "patch": None,
                    "check": {"plan": {"features": [], "files": {}, "survival_arena": False,
                                       "fork_survival_arena": True}}})
        try:
            ml.survivalarena.arenas_from_content = lambda d: [{"stage": "stage31_99", "folder": "HoDEditor_31",
                                                               "problem": None}] if d == market else []
            st = ml.start_setup({"exe": a2, "content_root": market})
            got = open(sa_file, encoding="ascii").read() if os.path.exists(sa_file) else None
            check(got == "survivalarena 1\nstage31_99\n" and any("survival_arena.txt" in x for x in st["kinds"]),
                  "start_setup, fork_survival_arena: kinds\\survival_arena.txt written (%r)" % got)
            ml.survivalarena.arenas_from_content = lambda d: []
            ml.start_setup({"exe": a2, "content_root": market})
            check(not os.path.exists(sa_file), "start_setup, fork_survival_arena: no arena installed: the old file goes")
        finally:
            ml.survivalarena.arenas_from_content = real_arenas
            act.pop()
        # an OpenHoD build with "survival-chapters": what the mod played goes there once; the game deletes the file when it takes it
        svc = game(root, "fork_svc", {"hodfork": 1, "mod_host_api": 2, "marks": MARKS, "features": ["survival-arena", "survival-chapters"]})
        real_data, ml.DATA = ml.DATA, os.path.join(root, "sa_data")
        on = {"survival-arena": {"enabled": True}}
        fake.saved = lambda: on

        def start(exe):
            st = ml.start_setup({"exe": exe, "content_root": market})
            return (open(sa_file, encoding="ascii").read() if os.path.exists(sa_file) else None), st
        try:
            os.makedirs(ml.DATA)
            two = [{"stage": s, "folder": "HoDEditor_31", "problem": None} for s in ("stage30_99", "stage31_99")]
            ml.survivalarena.arenas_from_content = lambda d: two
            check(start(svc)[0] is None, "survival-chapters: two levels and no pick: no file")
            ml.survivalarena.save_choice(ml.DATA, "stage30_99")
            on["survival-arena"]["enabled"] = False
            check(start(svc)[0] is None, "survival-chapters: a pick, but the mod was off: no file")
            on["survival-arena"]["enabled"] = True
            got, st = start(svc)
            check(got == "survivalarena 1\nstage30_99\n" and any("first choice" in x for x in st["kinds"]) and
                  st["env"].get(hodmod.HUB_DATA_VAR) == os.path.join(root, "featdata"), "survival-chapters: the pick is handed over (%r)" % got)
            check(start(svc)[0] == got, "... again while the game has not taken it")
            check(start(a2)[0] is None and start(svc)[0] == got, "... also after a start of another game took the file away")
            os.remove(sa_file)
            check(start(svc)[0] is None and start(svc)[0] is None, "... taken: never again")
            os.remove(os.path.join(ml.DATA, ml.survivalarena.CHOICE_FILE))
            del two[0]
            check(start(svc)[0] == "survivalarena 1\nstage31_99\n", "survival-chapters: no pick and one level: that one")
            os.remove(sa_file)
            check(start(svc)[0] is None and start(svc)[0] is None, "... once, too")
            check(ml.survivalarena.FORK_FILE not in ml.level_start_data({"exe": svc, "content_root": market}, []), "... and Play doesn't compare it")
        finally:
            ml.survivalarena.arenas_from_content, ml.DATA = real_arenas, real_data
            del fake.saved
        # an OpenHoD build whose stamp lists "music-zones": the installed chapters' zones go into kinds\music_zones.txt
        # (no game mod on needed) and the Lua script's data file gets none; another fork: no file, the script gets them
        mz = game(root, "fork_mz", {"hodfork": 1, "mod_host_api": 2, "marks": MARKS, "features": ["music-zones"]})
        from hodlib import musiczones
        zone = {"x": 256, "y": 192, "w": 512, "h": 384, "cue": "BGM_DLC01_05"}
        mz_file = os.path.join(root, "featdata", "kinds", "music_zones.txt")
        real_zones, real_feats = musiczones.zones_from_content, fake.features
        lua = []   # (what each start with the behaviour feature gave the Lua script)
        fake.write_behaviour = lambda *a, **k: lua.append(ml.hodmods.Mods.music_zones) or ""
        try:
            musiczones.zones_from_content = lambda d, exe=None: {"stage31_99": [zone, dict(zone, x=0)]} if d == market else {}
            check(ml._fork_music_zones(mz) and not ml._fork_music_zones(a2) and not ml._fork_music_zones(stock)
                  and not ml._fork_music_zones(None), "_fork_music_zones: only a fork whose stamp lists music-zones")
            for feats, what in (({}, "no mods"), ({"behaviour": hodmod.BEHAVIOUR_VAR}, "behaviour on")):
                fake.features = lambda a, f=feats: dict(f)
                st = ml.start_setup({"exe": mz, "content_root": market})
                got = open(mz_file, encoding="ascii").read() if os.path.exists(mz_file) else None
                check(got == "musiczones 1\nstage31_99 256 192 512 384 BGM_DLC01_05\nstage31_99 0 192 512 384 BGM_DLC01_05\n"
                      and any("music_zones.txt: 2 music zones" in x for x in st["kinds"])
                      and st["env"].get(hodmod.HUB_DATA_VAR) == os.path.join(root, "featdata"),
                      "start_setup, music-zones fork, %s: kinds\\music_zones.txt written, HOD_FEATURE_DATA set (%r)" % (what, got))
            check(lua == [{"stages": {}}], "start_setup, music-zones fork: the Lua script gets no zones (%r)" % lua)
            st = ml.start_setup({"exe": a2, "content_root": market})
            check(not os.path.exists(mz_file) and not any("music_zones.txt" in x for x in st["kinds"])
                  and lua[1:] == [{"stages": {"stage31_99": [zone, dict(zone, x=0)]}}],
                  "start_setup, a fork without music-zones: no file, the Lua script gets the zones (%r)" % lua[1:])
            ml.start_setup({"exe": mz, "content_root": market})
            musiczones.zones_from_content = lambda d, exe=None: {}
            ml.start_setup({"exe": mz, "content_root": market})
            check(not os.path.exists(mz_file), "start_setup, music-zones fork: no chapter has zones: the old file goes")
            musiczones.zones_from_content = lambda d, exe=None: {"stage31_99": [dict(zone, w=0)]}
            try:
                ml.start_setup({"exe": mz, "content_root": market})
                got = False
            except ml.chapterpack.PackError as e:
                got = "stage31_99" in str(e)
            check(got, "start_setup, music-zones fork: a zone the fork would refuse stops the start")
        finally:
            musiczones.zones_from_content, fake.features = real_zones, real_feats
            ml.hodmods.Mods.music_zones = None
            del fake.write_behaviour
        # a pack no heap size holds (-1, or over 512) keeps the refusal on the fork
        ml.chapter_needs = lambda pk, feats, on, builtin, kind_mods=(), on_uuids=None: ({"sound-heap": ["a music pack"]}, {"sound-heap"})
        for big in (-1, 600):
            pack(market, "HoDMusic_09", needs_sound_heap_mib=big)
            try:
                ml.start_setup({"exe": a2, "content_root": market})
                got = False
            except ml.chapterpack.PackError:
                got = True
            check(ep.pack_heap_too_big(market) and got, "start_setup on api 2: a pack needing %d MiB is still refused" % big)
        shutil.rmtree(os.path.join(market, "HoDMusic_09"))
    finally:
        for k, v in saved.items():
            setattr(ml, k, v)
        ep.sync, ep._game_running = real_sync, real_running


def _hs_setup():
    """hodsense.hs_setup, which imports its siblings (hs_slots, softpad, ...) by bare name (as hodsense.py runs it): each put
    under its bare name too (the hodsense folder itself is not put on sys.path: its hodsense.py would hide the package)."""
    import importlib

    def get(name):
        while name not in sys.modules:
            try:
                sys.modules[name] = importlib.import_module("hodsense." + name)
            except ModuleNotFoundError as e:
                sibling = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "hodsense", "%s.py" % e.name)
                if e.name == name or not os.path.isfile(sibling):
                    raise
                get(e.name)   # (a sibling it needs: that one first)
        return sys.modules[name]
    return get("hs_setup")


def sense_verdict():
    hs_setup = _hs_setup()
    act = [{"id": "sound-heap", "check": {"plan": {"early": [], "fork_heap": {"sound": 64, "objects": None}}}}]
    log = "x\nopenhod: sound heap: 64 MiB at 0x82000000\ny\n"
    copy = "foo 1\nsound_heap_mib 64\n"
    lines, bad, pend = hs_setup.fork_heap_verdict(act, log, copy)
    check(not bad and not pend and lines and "in effect" in lines[0], "Game-sense: the log line with the asked size is in effect: %r" % lines)
    lines, bad, pend = hs_setup.fork_heap_verdict(act, "boot\n", copy)
    check(pend and not bad, "Game-sense: no log line yet is pending")
    old = "hodfork: sound heap: 16 MiB at 0x82000000\n"
    lines, bad, pend = hs_setup.fork_heap_verdict(act, old, copy)
    check(pend and not bad, "Game-sense: another size in the log is pending until the deadline (it may be an old log)")
    lines, bad, pend = hs_setup.fork_heap_verdict(act, old, copy, final=True)
    check(bad and not pend, "Game-sense: another size at the deadline is bad")
    lines, bad, pend = hs_setup.fork_heap_verdict(act, log, "sound_heap_mib 96\n", final=True)
    check(bad, "Game-sense: copy.txt asked for 96, the log says 64: bad")
    # the log read is the newest one written since the launch: an earlier run's log is not read
    su = hs_setup.Setup.__new__(hs_setup.Setup) if hasattr(hs_setup, "Setup") else None
    if su is not None:
        import time
        su.copy = tempfile.mkdtemp(prefix="fork_f3_log_")
        try:
            d = os.path.join(su.copy, "logs")
            os.makedirs(d)
            oldp, newp = os.path.join(d, "old.txt"), os.path.join(d, "new.txt")
            write(oldp, old.encode())
            os.utime(oldp, (time.time() - 3600,) * 2)
            t0 = time.time()
            check(su._game_log_since(t0) == "", "Game-sense: an earlier run's log (older than the launch) is not read")
            write(newp, log.encode())
            check(su._game_log_since(t0) == newp, "Game-sense: the log written since the launch is the one read")
        finally:
            shutil.rmtree(su.copy, ignore_errors=True)
    lines, bad, pend = hs_setup.fork_heap_verdict(act, "", "")
    check(pend and "64" in pend[0], "Game-sense: no copy.txt line: the plan's own size is expected")
    stock = [{"id": "sound-heap", "check": {"plan": {"fork_heap": {"sound": None, "objects": None}}}}]
    check(hs_setup.fork_heap_verdict(stock, "", "") == ([], [], []), "Game-sense: a stock size has nothing to check")
    check(hs_setup.fork_heap_verdict([{"id": "x", "check": {"plan": {"early": [("a", 1, "00", "01", "g")]}}}], "", "") == ([], [], []),
          "Game-sense: a mod with early exe writes is early_verdict's, not this one's")


def no_memory_patching(root, exes):
    """No memory patching on OpenHoD (OPENHOD_LAUNCHER_SPEC.md §1, T-recomp-fork-no-memory-patching): stage_time and
    survival_arena mods are refused on every OpenHoD build naming their fork row; code patches name theirs; an OpenHoD
    game is opened for reading only; the proxy route (stock, proxy-on-fork.keep) keeps its answers."""
    a2, a1, stock, bad, keep = exes
    mods = os.path.join(TOOLS, "modloader", "mods")
    saved = hodmod.identify
    hodmod.identify = lambda p: {"path": p, "sha256": "0" * 64, "family": None, "build": None, "known": False}
    try:
        for name in ("survival-arena.hodmod", "collision-shapes.hodmod"):   # (the latter's last format 1 build: format 2
            q = hodmod.Patch(elef_format1(root) if name == "collision-shapes.hodmod" else os.path.join(mods, name))   # has no writes)
            for exe, what in ((a2, "api 2 fork"), (a1, "api 1 fork"), (bad, "fork with a damaged stamp")):
                r = hodmod.check(q, exe)
                check(r["status"] == "incompatible" and hodmod.NO_WRITES in r["reason"] and hodmod.FORK_ROW_STAGE in r["reason"],
                      "%s on a %s: refused, names %s: %r" % (name, what, hodmod.FORK_ROW_STAGE, r["reason"]))
            for exe, what in ((stock, "stock install"), (keep, "fork with proxy-on-fork.keep")):
                r = hodmod.check(q, exe)
                check(hodmod.NO_WRITES not in (r["reason"] or ""), "%s on a %s: no OpenHoD refusal: %r" % (name, what, r["reason"]))
        yoko = hodmod.Patch(os.path.join(mods, "yoko-dive-kick.hodmod"))
        # (version 3 is a behaviour mod: no code writes, never refused for memory patching; version 2's copy is, and
        # its reason says version 3 runs on OpenHoD)
        check(not yoko.m["groups"] and yoko.m.get("version") == 4, "yoko-dive-kick shipped: version 4, no code writes")
        r = hodmod.check(yoko, a2)
        check(hodmod.NO_WRITES not in (r["reason"] or "") and "T-recomp-fork-yoko-dive-kick" not in (r["reason"] or ""),
              "yoko-dive-kick v3 on api 2: no memory-patching refusal: %r" % r["reason"])
        old = hodmod.Patch(YOKO_V2)
        check(hodmod.fork_row(old).startswith("T-recomp-fork-yoko-dive-kick, done: version 3"),
              "fork_row: yoko-dive-kick v2 -> its row, says version 3 runs: %r" % hodmod.fork_row(old))
        r = hodmod.check(old, a2)
        check(r["status"] == "incompatible" and hodmod.NO_WRITES in r["reason"] and "version 3" in r["reason"],
              "yoko-dive-kick v2 on api 2: refused, names version 3: %r" % r["reason"])
        glyphs = os.path.join(TOOLS, "dana_mods", "glyphs.hodmod")
        if os.path.exists(glyphs):
            check(hodmod.fork_row(hodmod.Patch(glyphs)) == "T-recomp-fork-f5-late-hooks",
                  "fork_row: host-module-func writes -> T-recomp-fork-f5-late-hooks")
        sh = hodmod.Patch(os.path.join(mods, "sound-heap.hodmod"))
        check(hodmod.fork_row(sh) == hodmod.FORK_ROW_NONE, "fork_row: host-func writes with no row -> FORK_ROW_NONE")
    finally:
        hodmod.identify = saved
    if os.name == "nt":   # (our own process: opened for reading only, write() refuses before touching it)
        buf = ctypes.create_string_buffer(b"no-memory-patching", 18)
        addr = ctypes.addressof(buf)
        p = hodmod.Proc(os.getpid(), write=False)
        try:
            ok = p.read(addr, 18) == b"no-memory-patching"
            try:
                p.write(addr, b"X")
                refused = False
            except OSError as e:
                refused = hodmod.NO_WRITES in str(e)
            check(ok and refused and buf.raw[:1] == b"n", "Proc(write=False): reads, write() refuses with the OpenHoD reason")
        finally:
            p.close()


def heap_grow(root):
    """An OpenHoD build whose stamp lists "heap-grow" (FORK_HEAP_AND_CHAPTERS_DESIGN.md 1.6): no heap lines, the tools'
    old ones removed, a user's own kept, no sound or object memory refusals except a bank over 256 MiB, the sound-heap
    mod built in, Game-sense reads the new log lines. A fork without it is unchanged (heaps(), start_setup_refusal())."""
    import types
    hs_setup = _hs_setup()
    from modloader import modloader as ml
    g = game(root, "grow", {"openhod": 1, "mod_host_api": 2, "marks": MARKS, "features": ["heap-grow"]})
    plain = game(root, "nogrow", {"openhod": 1, "mod_host_api": 2, "marks": MARKS, "features": ["content-rows"]})
    check(ep.heap_grows(g) and not ep.heap_grows(plain) and not ep.heap_grows(None), "heap_grows: only a fork whose stamp lists heap-grow")
    market = os.path.join(root, "market_g")
    os.makedirs(market)
    old, real_sync, real_running = ep._game_running, ep.sync, ep._game_running
    ep._game_running = lambda e: False
    try:
        pack(market, "HoDMod_40", needs_sound_heap_mib=64, needs_object_heap_mib=48)
        check(ep.fork_heap_lines(g, market, (128, 64)) == {} and ep.fork_heap_lines(plain, market, (128, 64)) != {},
              "heap-grow: fork_heap_lines is empty (a fork without it still has lines)")
        check(ep.sync_fork_heap(g, market, (128, 64)) is False and copy_txt(g) is None,
              "heap-grow: no heap lines written, no copy.txt made")
        cp = os.path.join(os.path.dirname(g), ep.FOLDER, "copy.txt")
        write(cp, ("foo 1\n" + L("sound_heap_mib", 96) + L("object_heap_mib", 48)).encode())
        check(ep.sync_fork_heap(g, market, (128, 64)) is True and copy_txt(g) == "foo 1\n",
              "heap-grow: the tools' tagged lines are removed, others stay: %r" % copy_txt(g))
        write(cp, b"sound_heap_mib 40\nfoo 1\n")
        notes = []
        check(ep.sync_fork_heap(g, market, (128, 64), notes) is False and copy_txt(g) == "sound_heap_mib 40\nfoo 1\n" and not notes,
              "heap-grow: the user's own line stays, no note")
        os.remove(cp)
        # a pack's needs: no size to ask for; only one bank over 256 MiB is too big
        for info, want in (({"needs_sound_heap_mib": 192}, False), ({"needs_sound_heap_mib": 600}, False),
                           ({"needs_sound_heap_mib": -1}, True),   # (no bank size known: -1 counts as too big)
                           ({"needs_sound_heap_mib": -1, "largest_bank_bytes": 200 << 20}, False),
                           ({"needs_sound_heap_mib": -1, "largest_bank_bytes": (256 << 20) + 1}, True),
                           ({"needs_sound_heap_mib": -1, "largest_bank_bytes": 256 << 20}, False),
                           ({"needs_sound_heap_mib": 96, "tracks": [{"bytes": 300 << 20}]}, True)):
            shutil.rmtree(os.path.join(market, "HoDMusic_08"), ignore_errors=True)
            pack(market, "HoDMusic_08", **info)
            check(ep.pack_heap_too_big(market, g) is want, "heap-grow: pack_heap_too_big %r -> %s" % (info, want))
        check(ep.pack_heap_too_big(market, plain) is False and ep.pack_heap_too_big(market) is False,
              "heap-grow: a fork without it keeps the old rule (a 300 MiB bank with a 96 MiB need is not too big there)")
        shutil.rmtree(os.path.join(market, "HoDMusic_08"))
        check(ep.pack_heap_too_big(market, g) is False and ep.pack_heap_too_big(market, plain) is False and ep.pack_heap_too_big(market) is False,
              "heap-grow: 64 MiB pack: not too big anywhere")
        pack(market, "HoDMusic_09", needs_sound_heap_mib=600)
        check(ep.pack_heap_too_big(market, g) is False and ep.pack_heap_too_big(market, plain) is True,
              "heap-grow: 600 MiB need: no size to hold on grow, still too big on a fork without it")
        shutil.rmtree(os.path.join(market, "HoDMusic_09"))
        # Start: the sound-heap need is met, the object memory refusal is skipped, a bank over 256 MiB refuses
        saved = {k: getattr(ml, k) for k in ("chapter_needs", "_proxy_features", "packages", "marketplace", "modpackage", "HODMODS")}
        act = []
        fake = types.SimpleNamespace(
            before_start=lambda cfg, running, saved=None: list(act), features=lambda a: {}, list=lambda cfg: [],
            start_redirects=None, hub_ready=lambda fid: False, feature_root=lambda: os.path.join(root, "featdata"),
            write_feature_data=lambda *a, **k: os.path.join(root, "featdata"),
            slots_path=os.path.join(root, "slots.json"), fork_has=lambda cfg, fid: False)   # (write_fork_identity: no
            # registry file = no slots; start_setup asks fork_has for the fork-only folders)
        try:
            ml.HODMODS = fake
            ml.chapter_needs = lambda pk, feats, on, builtin, kind_mods=(), on_uuids=None: ({"sound-heap": ["a pack"]}, {"sound-heap"})
            ml._proxy_features = lambda cfg, feats, wanted, why: dict(feats)
            ml.packages = lambda cfg: []
            ml.marketplace = lambda cfg: market
            ml.modpackage = types.SimpleNamespace(installed=lambda d: {})
            ep.sync = lambda exe, mk: {}
            pack(market, "HoDMusic_07", needs_sound_heap_mib=400, largest_bank_bytes=220 << 20)
            for exe, name in ((g, "heap-grow fork"), (plain, "fork without heap-grow")):
                try:
                    ml.start_setup({"exe": exe, "content_root": market})
                    got = False
                except ml.chapterpack.PackError:
                    got = True
                check(not got, "start_setup on a %s: a 400 MiB need is met (no refusal)" % name)
            # (the same on a fork without heap-grow, a pack asking -1: refused as before)
            pack(market, "HoDMusic_06", needs_sound_heap_mib=-1)
            try:
                ml.start_setup({"exe": plain, "content_root": market})
                got = False
            except ml.chapterpack.PackError:
                got = True
            check(got, "start_setup on a fork without heap-grow: a -1 need is refused as before")
            shutil.rmtree(os.path.join(market, "HoDMusic_06"))
            check(copy_txt(g) is None, "start_setup on heap-grow: no copy.txt")
            pack(market, "HoDMusic_07", needs_sound_heap_mib=-1, largest_bank_bytes=300 << 20)
            try:
                ml.start_setup({"exe": g, "content_root": market})
                got = False
            except ml.chapterpack.PackError as e:
                got = "256 MiB" in str(e)
            check(got, "start_setup on heap-grow: a bank over 256 MiB is refused")
        finally:
            for k, v in saved.items():
                setattr(ml, k, v)
    finally:
        ep.sync, ep._game_running = real_sync, old
    # the sound-heap game mod reads as built in, no size in its plan
    mods = os.path.join(TOOLS, "modloader", "mods")
    saved_id = hodmod.identify
    hodmod.identify = lambda p: {"path": p, "sha256": "0" * 64, "family": None, "build": None, "known": False}
    try:
        sh = hodmod.Patch(os.path.join(mods, "sound-heap.hodmod"))
        r = hodmod.check(sh, g, chosen={"size": "64", "objects": "48"})
        p = r["plan"] or {}
        check(r["status"] == "compatible" and "grow by themselves" in r["reason"] and p.get("heap_grow") is True
              and "fork_heap" not in p and not p.get("early"), "sound-heap on heap-grow: built in, no size in its plan: %r" % r["reason"])
        r = hodmod.check(sh, plain, chosen={"size": "64"})
        check(((r["plan"] or {}).get("fork_heap") or {}).get("sound") == 64 and not (r["plan"] or {}).get("heap_grow"),
              "sound-heap on a fork without heap-grow: its sizes as before")
        check(hodmod.heap_grows_for(g) and not hodmod.heap_grows_for(plain) and not hodmod.heap_grows_for(""), "hodmod.heap_grows_for")
    finally:
        hodmod.identify = saved_id
    # Game-sense: no copy.txt size; the new log lines
    act = [{"id": "sound-heap", "check": {"plan": {"early": [], "heap_grow": True}}}]
    lines, bad, pend = hs_setup.fork_heap_verdict(act, "boot\n", "")
    check(not bad and not pend and lines and "grows by itself" in lines[0], "Game-sense heap-grow: passes with no log line and no copy.txt: %r" % lines)
    lines, bad, pend = hs_setup.fork_heap_verdict(act, "openhod: sound heap: grew to 48 MiB (2 blocks)\n", "")
    check(not bad and "48 MiB" in lines[0], "Game-sense heap-grow: reports the grew line: %r" % lines)
    lines, bad, pend = hs_setup.fork_heap_verdict(act, "openhod: sound heap: no memory for 4096 bytes (heap 48 MiB)\n", "", final=True)
    check(bad and "no memory" in bad[0], "Game-sense heap-grow: a 'no memory for' line fails")
    lines, bad, pend = hs_setup.fork_heap_verdict(act, "openhod: object heap 82A00000: no memory for 64 bytes (heap 24 MiB)\n", "")
    check(bad, "Game-sense heap-grow: an object heap 'no memory for' line fails")
    lines, bad, pend = hs_setup.fork_heap_verdict(act, "openhod: sound heap: block of 16 MiB given back (x)\n", "")
    check(not bad, "Game-sense heap-grow: a given-back line is no failure")


def fork_clone_ai(root, exes):
    """T-modloader-fork-clone-ai: on an OpenHoD build whose stamp lacks "clone-ai", base clones with their own AI,
    sprites, gravity or sounds run as their base: sync's problems name them and the missing feature; a build with it,
    the HoD proxy (no stamp), an api 1 stamp, a .keep proxy and clones with only boss pokes get no note."""
    a2, a1, stock, bad, keep = exes
    cai = game(root, "api2cai", {"openhod": 1, "mod_host_api": 2, "marks": MARKS, "features": ["clone-ai"]})
    text = ("clone zombi.010 2 0 0A0B\nclone evil.012 0 1 -\nopd evil.012 x.opd\nclone x1dr00.020 0 0 -\n"
            "poke x1dr00.020 EC 01\nclone axe_am.021 0 0 -\ngravity axe_am.021 1.50\nclone harpy.022 0 0 -\n"
            "sound harpy.022 HARP 2\nclone fafni.023 0 0 -\npoke fafni.023 F3C1 01\ndlcopd x y a.opd b.opd\n")
    check(ep.clone_ai_names(text) == ["axe_am.021", "evil.012", "harpy.022", "zombi.010"] and ep.clone_ai_names(None) == [],
          "clone_ai_names: AI, sprites, gravity, sounds; not a Dracula line or boss pokes alone")
    note = ep.fork_clone_ai_note(a2, text)
    check('"clone-ai"' in note and "zombi.010" in note and "harpy.022" in note and "x1dr00" not in note,
          "fork_clone_ai_note: an OpenHoD build without clone-ai names the clones and the feature (%s)" % note)
    check(all(ep.fork_clone_ai_note(e, text) == "" for e in (cai, a1, stock, bad, keep)),
          "fork_clone_ai_note: none with clone-ai, api 1, stock, a bad stamp, the proxy kept")
    check(ep.fork_clone_ai_note(a2, "clone x1dr00.020 0 0 -\npoke x1dr00.020 EC 01\n") == "" and
          ep.fork_clone_ai_note(a2, None) == "", "fork_clone_ai_note: none without such clones")
    many = "".join("clone zombi.%03d 2 0 0A\n" % i for i in range(10))
    check("and 2 more" in ep.fork_clone_ai_note(a2, many), "fork_clone_ai_note: at most 8 names")


def main():
    root = tempfile.mkdtemp(prefix="fork_f3_")
    try:
        a2 = game(root, "api2", {"hodfork": 1, "mod_host_api": 2, "marks": MARKS})
        a1 = game(root, "api1", b'{"hodfork": 1, "mod_host_api": 1}\n')
        stock = game(root, "stock", None)
        bad = game(root, "bad", b"{not json")
        keep = game(root, "keep", {"hodfork": 1, "mod_host_api": 2, "marks": MARKS})
        write(os.path.join(os.path.dirname(keep), ep.FOLDER, ep.FORK_PROXY_KEEP), b"x")
        exes = (a2, a1, stock, bad, keep)
        tools_proxy = os.path.join(root, "dxgi.dll")
        write(tools_proxy, ep.PROXY_MARK + b"\0a proxy with no marks")
        stamp_helpers(root, exes)
        marks(root, exes, tools_proxy)
        heaps(root, exes)
        check_mods(root, exes)
        fork_files(root, exes, tools_proxy)
        fork_content(root, exes, tools_proxy)
        fork_behaviour(root, exes, tools_proxy)
        fork_clone_ai(root, exes)
        start_setup_refusal(root, exes)
        sense_verdict()
        heap_grow(root)
        no_memory_patching(root, exes)
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print("%s: %d failed" % ("FAIL" if FAILS else "PASS", len(FAILS)))
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
