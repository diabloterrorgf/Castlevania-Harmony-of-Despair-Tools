"""Offline test of /api/play on an OpenHoD build for levels that need what the HoD proxy does on any other game
(B-le-play-openhod-proxy-refusal): Enhanced Level Editor Features, enemies made from base-game ones, plain copies of
official DLC enemies. The build's stamp decides, never a dxgi.dll. The server answers over HTTP; the game start, the
installed level and the Mod Loader's list are faked, nothing is started.

  py -3 -I tools/modloader/test_play_openhod_needs.py
"""
import json
import os
import shutil
import sys
import tempfile
import threading
import types
import urllib.error
import urllib.request

TOOLS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, TOOLS)
sys.path.insert(0, os.path.join(TOOLS, "editor"))
from hodlib import build_package, chapterpack, directplay, enemyproxy, gamepaths, library  # noqa: E402
from modloader import modloader as ml  # noqa: E402
import server  # noqa: E402

FAILS = []
ALL = ["direct-play", "behaviour", "kinds", "dlc-module-reuse"]


def check(cond, what):
    print("%s %s" % ("ok  " if cond else "FAIL", what))
    if not cond:
        FAILS.append(what)


tmp = tempfile.mkdtemp(prefix="play_needs_")
real = {(o, k): getattr(o, k) for o, k in (
    (library, "PATHS"), (library, "CONTENT"), (library, "package_drive_folders"), (gamepaths, "keep_listed"),
    (gamepaths, "launch_command"), (chapterpack, "installed_mods"), (directplay, "supported"),
    (enemyproxy, "runtime_of"), (enemyproxy, "runtime_listed"), (enemyproxy, "base_clones"), (enemyproxy, "proxy_current"),
    (enemyproxy, "dlc_plain_copies"), (enemyproxy, "sync"), (build_package, "remove_editor_folder"),
    (server, "mod_loader"), (server, "_play_cfg"), (server, "play_shape_mods"), (server, "play_direct"),
    (server, "collision_build_problem"))}
srv = None
try:
    exe = os.path.join(tmp, "game", "harmonyrecomp.exe")
    folder = os.path.join(tmp, "content", "HoDEditor_31")
    os.makedirs(os.path.dirname(exe))
    os.makedirs(folder)
    with open(exe, "wb") as f:
        f.write(b"MZ")
    stamp = os.path.join(os.path.dirname(exe), enemyproxy.FORK_STAMP)
    st = {"clones": [], "copies": [], "listed": True, "cfg": {"exe": exe}, "mod": {"status": "compatible"}, "installed": {}}
    calls = {"play": 0, "removed": 0, "sync": 0}

    def count(k, v=None):
        calls[k] += 1
        return v

    library.PATHS = {"exe": exe, "layout": "player", "content_root": tmp}
    library.CONTENT = os.path.dirname(folder)
    library.package_drive_folders = lambda: {31: folder}
    gamepaths.keep_listed = lambda *a: None
    gamepaths.launch_command = lambda *a, **k: [exe]
    chapterpack.installed_mods = lambda c: st["installed"]
    directplay.supported = lambda gx: True
    enemyproxy.runtime_of = lambda e: ("rexkernel.dll", {"x": 1})
    enemyproxy.runtime_listed = lambda e: st["listed"]
    enemyproxy.base_clones = lambda m: st["clones"]
    enemyproxy.dlc_plain_copies = lambda m: st["copies"]
    enemyproxy.proxy_current = lambda e: False
    enemyproxy.sync = lambda *a: count("sync")
    build_package.remove_editor_folder = lambda f: count("removed")
    hm = types.SimpleNamespace(runs_feature=ml.hodmods.Mods.runs_feature,
                               list=lambda cfg: [dict(st["mod"], id=build_package.COLLISION_SHAPES_MOD)])
    server.mod_loader = lambda: types.SimpleNamespace(HODMODS=hm)
    server._play_cfg = lambda m: st["cfg"]
    server.play_shape_mods = lambda stage: ([], [])
    server.play_direct = lambda *a: count("play", "start")
    server.collision_build_problem = lambda e: ""
    srv = server.Server(("127.0.0.1", 0), server.Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    url = "http://127.0.0.1:%d/api/play?stage=stage31_99" % srv.server_address[1]

    def play(needs=(), features=ALL, api=2, fork=True, **kw):
        """(status, answer, games started) of one Play of a level with these needs on a build with this stamp."""
        st.update({"clones": [], "copies": [], "listed": True, "cfg": {"exe": exe}, "mod": {"status": "compatible"},
                   "installed": {}}, **kw)
        calls.update(play=0, removed=0, sync=0)
        if fork:
            with open(stamp, "w") as fh:
                json.dump({"hodfork": 1, "mod_host_api": api, "features": list(features)}, fh)
        elif os.path.exists(stamp):
            os.remove(stamp)
        with open(os.path.join(folder, "editor_project.json"), "w") as fh:
            json.dump({"needs_hodmods": list(needs)}, fh)
        req = urllib.request.Request(url, b"{}", {"Content-Type": "application/json"})
        try:
            with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(req, timeout=60) as r:
                return r.status, json.loads(r.read()), calls["play"]
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read()), calls["play"]

    def refused(got, *words):
        return got[0] == 400 and got[2] == 0 and all(w in got[1].get("error", "") for w in words)

    own = [("HoDEditor_31", "fu_sg_x", "Copy")]
    coll = ["collision-shapes"]
    keep = os.path.join(os.path.dirname(exe), enemyproxy.FOLDER, "collision-shapes.keep")
    check(play()[::2] == (200, 1), "a plain level plays")
    got = play(coll)
    check(got[::2] == (200, 1) and got[1].get("direct") and not calls["removed"], "a level that needs Enhanced Level Editor Features plays")
    check(not os.path.exists(keep) and not calls["sync"], "... and nothing asks for the proxy")
    got = play(coll, features=["direct-play"])
    check(refused(got, "update OpenHoD") and "dxgi" not in got[1]["error"], "... on a build without kinds: refused, OpenHoD named, not the proxy")
    check(calls["removed"] == 1, "... and Play's copy goes")
    real_ready = ml.hodmods.Mods.hub_ready
    ml.hodmods.Mods.hub_ready = classmethod(lambda cls, fid: True)   # (the tools' own proxy runs kinds: it doesn't count here)
    try:
        check(refused(play(coll, api=1), "update OpenHoD"), "... on a build without the mod host: refused, whatever the tools' proxy runs")
    finally:
        ml.hodmods.Mods.hub_ready = real_ready
    check(refused(play(coll, cfg=None), "open it once"), "... the Mod Loader not set up for this game: refused")
    check(refused(play(coll, mod={"status": "incompatible", "reason": "no data folder"}), "no data folder"),
          "... the game mod doesn't fit in the Mod Loader: refused with its reason")
    check(refused(play(coll, mod={"status": "incompatible", "broken": True}), "missing or damaged"), "... the game mod is damaged: refused")
    other = {"x": {"needs_hodmods": coll}}
    got = play(installed=other, features=["direct-play"])
    check(got[::2] == (200, 1) and any("OpenHoD can't run them" in w for w in got[1]["warnings"]), "another chapter needs it: plays with a warning")
    check(play(clones=own)[::2] == (200, 1), "a level with an enemy made from a base-game one plays")
    check(refused(play(clones=own, listed=False), "open the Mod Loader once"), "... the list names another game version: refused")
    got = play(clones=own, api=1)
    check(refused(got, "update OpenHoD") and "dxgi" not in got[1]["error"], "... on a build without the mod host: refused, OpenHoD named")
    check(play(copies=own)[::2] == (200, 1), "a level with a plain copy of a DLC enemy plays")
    got = play(copies=own, features=["direct-play", "kinds"])
    check(refused(got, "update OpenHoD") and "dxgi" not in got[1]["error"], "... on a build without dlc-module-reuse: refused, OpenHoD named")
    for what, kw in (("blocks", {"needs": coll}), ("base clone", {"clones": own}), ("DLC copy", {"copies": own})):
        check(refused(play(fork=False, **kw), "HoD proxy (dxgi.dll)"), "not an OpenHoD build, no proxy there, %s: refused as before" % what)
    # (an import inside do_POST makes the name local to all of it: every branch before the import then fails)
    shadowed = sorted(n for n in server.Handler.do_POST.__code__.co_varnames + server.Handler.do_POST.__code__.co_cellvars
                      if isinstance(getattr(server, n, None), types.ModuleType))
    check(not shadowed, "do_POST hides no module of the server by a local import: %s" % shadowed)
finally:
    if srv:
        srv.shutdown()
        srv.server_close()
    for (o, k), v in real.items():
        setattr(o, k, v)
    shutil.rmtree(tmp, ignore_errors=True)
print("%d failed" % len(FAILS))
sys.exit(1 if FAILS else 0)
