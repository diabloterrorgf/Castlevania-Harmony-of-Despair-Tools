"""Offline test: each character in the Level Editor's Play list starts that character (B-editor-play-character-off-by-one).
/api/play/characters and /api/play answer over HTTP, down to the game's launch options (directplay.start) and the API's
stage.play; the level, the Mod Loader's list and the game itself are faked, nothing is started.

  py -3 -I tools/modloader/test_play_character.py
"""
import json
import os
import shutil
import sys
import tempfile
import threading
import types
import urllib.error
import urllib.parse
import urllib.request

TOOLS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, TOOLS)
sys.path.insert(0, os.path.join(TOOLS, "editor"))
from hodlib import aiscenarios, build_package, chapterpack, directplay, enemyproxy, gamepaths, identity, library, openhodapi  # noqa: E402
from modloader import modloader as ml  # noqa: E402
import dev_unlock_lib  # noqa: E402
import server  # noqa: E402

FAILS = []
MOD = "6f1c2f3e-0d56-4c1b-9a35-7f7f3b1f2a10"
OFF = "0a0b0c0d-0d56-4c1b-9a35-7f7f3b1f2a11"
# The game's ids (OpenHoD's official.inc; Axe Armor, 16, isn't a character to play as)
IDS = {"Soma": 1, "Alucard": 2, "Jonathan": 3, "Julius": 4, "Richter": 5, "Shanoa": 6, "Charlotte": 7, "Yoko": 8, "Maria": 9,
       "Simon": 10, "Getsu Fuma": 11}


def check(cond, what):
    print("%s %s" % ("ok  " if cond else "FAIL", what))
    if not cond:
        FAILS.append(what)


tmp = tempfile.mkdtemp(prefix="play_char_")
real = {(o, k): getattr(o, k) for o, k in (
    (library, "PATHS"), (library, "CONTENT"), (library, "package_drive_folders"), (gamepaths, "keep_listed"),
    (gamepaths, "launch_command"), (gamepaths, "check_listable"), (chapterpack, "installed_mods"), (directplay, "supported"),
    (enemyproxy, "base_clones"), (enemyproxy, "dlc_plain_copies"), (openhodapi, "start_with_tokens"),
    (server, "mod_loader"), (server, "_play_cfg"), (server, "play_shape_mods"), (server, "play_mod_start"),
    (server, "play_save_begin"), (server, "play_save_end"), (server, "stop_play_run"), (server, "_play_start_record"),
    (ml, "config"), (ml, "HODMODS"), (ml, "_load"))}
srv = None
try:
    exe = os.path.join(tmp, "game", "openhod.exe")
    folder = os.path.join(tmp, "content", "HoDEditor_31")
    os.makedirs(os.path.dirname(exe))
    os.makedirs(folder)
    with open(exe, "wb") as f:
        f.write(b"MZ")
    with open(os.path.join(folder, "editor_project.json"), "w") as f:
        f.write("{}")
    packs = {11: "Julius", 12: "Maria", 13: "Richter", 14: "Yoko", 15: "Simon", 16: "Fuma"}
    st = {"direct": True, "folders": {31: folder, **packs}, "cfg": {"exe": exe, "content_root": tmp}}
    lines = []   # (each start's launch options)

    def mod(on, *chars):
        return {"enabled": on, "status": "compatible", "check": {"plan": {"x": 1}},
                "patch": types.SimpleNamespace(m={"characters": list(chars)})}
    mods = [mod(True, {"uuid": MOD, "name": "Trevor"}, {"uuid": "11111111-0d56-4c1b-9a35-7f7f3b1f2a12", "name": "H", "hidden": True}),
            mod(False, {"uuid": OFF, "name": "Off"})]
    ml.HODMODS = types.SimpleNamespace(active=ml.hodmods.Mods.active, list=lambda cfg: mods)
    ml.config = lambda: st["cfg"]
    ml._load = lambda name, default: default
    library.PATHS = {"exe": exe, "layout": "player", "content_root": tmp}
    library.CONTENT = os.path.dirname(folder)
    library.package_drive_folders = lambda: dict(st["folders"])
    gamepaths.keep_listed = gamepaths.check_listable = lambda *a: None
    gamepaths.launch_command = lambda *a, **k: [exe]
    chapterpack.installed_mods = lambda c: {}
    directplay.supported = lambda gx: st["direct"]
    enemyproxy.base_clones = enemyproxy.dlc_plain_copies = lambda m: []
    openhodapi.start_with_tokens = lambda cmd, **k: lines.append(list(cmd[1:])) or (types.SimpleNamespace(poll=lambda: 0), {})
    server.mod_loader = lambda: ml
    server._play_cfg = lambda m: st["cfg"]
    server.play_shape_mods = lambda stage: ([], [])
    server.play_mod_start = lambda also_on=(): None
    server.play_save_begin = lambda: ({"id": "r"}, [])
    server.play_save_end = lambda *a, **k: None
    server.stop_play_run = lambda: None
    server._play_start_record = lambda *a: {}
    srv = server.Server(("127.0.0.1", 0), server.Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    root = "http://127.0.0.1:%d" % srv.server_address[1]
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))

    def ask(path, body=None):
        try:
            with opener.open(urllib.request.Request(root + path, body, {"Content-Type": "application/json"}), timeout=60) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read())

    def play(character):
        """(status, answer, the start's --play.character or None) of one Play."""
        del lines[:]
        s, r = ask("/api/play?stage=stage31_99&difficulty=normal&character=" + urllib.parse.quote(str(character)), b"{}")
        got = [a.split("=", 1)[1] for ln in lines for a in ln if a.startswith("--play.character=")]
        return s, r, got[0] if len(got) == 1 else None

    def listed():
        return ask("/api/play/characters")[1]["characters"]

    cs = listed()
    check([c["name"] for c in cs] == [c[1] for c in aiscenarios.CHARACTERS] + ["Trevor"],
          "the list: all eleven, then the character of the mod that is on (none hidden, none of a mod that is off)")
    for c in cs:
        want = identity.official("character", IDS[c["name"]]) if c["name"] in IDS else MOD
        s, r, got = play(c["uuid"])
        check(s == 200 and r.get("direct") and got == want, "%s: --play.character=%s" % (c["name"], got))
    for c in cs[:-1]:
        check(dev_unlock_lib.CHARACTERS[c["lobby"]] == c["name"] and play(c["lobby"])[2] == c["uuid"],
              "%s by the lobby's number %d (the Enemy Maker's preview): the same character" % (c["name"], c["lobby"]))
    s, r, got = play("")
    check(s == 200 and got is None and lines, "as last played: no character in the start line")
    for bad in (OFF, "11", "99", "Soma", "-1", "6f1c"):
        s, r, got = play(bad)
        check(s == 400 and r.get("error") and not lines, "%s: refused before anything starts" % bad)

    # a game that runs: stage.play gets the same UUID
    sent = []

    class Client:
        closed = False

        def subscribe(self, names):
            return 1

        def unsubscribe(self, sub):
            pass

        def call(self, name, args):
            sent.append((name, args))
            return {"play": 1}

        def next_event(self, timeout=0):
            return {"event": "play_done", "data": {"play": 1, "ok": True}}
    directplay.replay_on(Client(), "stage31_99", server.play_character(MOD), "normal", same=False)
    check(sent == [("stage.play", {"chapter": "stage31_99", "character": MOD, "difficulty": "normal"})],
          "another character in the running game: stage.play with its UUID")

    st["folders"] = {31: folder, 11: "HoDMod_11", 13: "Richter"}
    check([c["name"] for c in listed()] == ["Soma", "Alucard", "Jonathan", "Charlotte", "Shanoa", "Richter", "Trevor"],
          "only installed official packs count, not another package with a pack's number")
    check(play(identity.official("character", 4))[0] == 400, "Julius without his pack: refused")
    st["cfg"] = None
    check("Trevor" not in [c["name"] for c in listed()], "the Mod Loader not set up for this game: no mod characters")
    st.update(cfg={"exe": exe, "content_root": tmp}, folders={31: folder, **packs}, direct=False)
    cs = listed()
    check("Trevor" not in [c["name"] for c in cs] and all(
        server.play_character(c["uuid"]) == str(c["lobby"]) == str(IDS[c["name"]] - 1) for c in cs),
        "a game started through its menus: the lobby's number for each, and no mod characters")
finally:
    if srv:
        srv.shutdown()
        srv.server_close()
    for (o, k), v in real.items():
        setattr(o, k, v)
    shutil.rmtree(tmp, ignore_errors=True)
print("test_play_character: %s" % ("FAIL %d" % len(FAILS) if FAILS else "all passed"))
sys.exit(1 if FAILS else 0)
