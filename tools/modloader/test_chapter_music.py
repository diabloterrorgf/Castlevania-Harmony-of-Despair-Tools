"""Music picks for chapters 33-99 in the Mod Loader (DLC_99_AND_HODPATCH.md section 11.7; hodlib/chaptermusic.py):
GET /api/chaptermusic and POST /api/chaptermusic/set over HTTP (the server runs in this process with the game's folders
stood in for, temp folders under %TEMP%), and the prune after an install or an uninstall. Nothing real is written.
  .venv/Scripts/python.exe -I tools/modloader/test_chapter_music.py"""
import inspect
import json
import os
import shutil
import sys
import tempfile
import threading
import urllib.error
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
sys.path.insert(0, TOOLS)
from modloader import modloader as ml  # noqa: E402
from hodlib import chaptermusic, music, musicpack  # noqa: E402

fails = []


def check(c, w):
    print(("ok  " if c else "FAIL"), w)
    c or fails.append(w)


def pk(package, *chapters, kind="mod"):
    return {"package": package, "name": "p%d" % package, "kind": kind, "title": "Mod %d" % package, "folder": "",
            "stages": [{"stage": "s", "chapter": c} for c in chapters]}


tmp = tempfile.mkdtemp(prefix="hodcmtest-")
real = (ml.config, ml.packages, ml.game_running, ml.game_data_dir, musicpack.installed_tracks, music.list_tracks)
srv = None
try:
    root = os.path.join(tmp, "content")
    game = os.path.join(tmp, "game-data")
    os.makedirs(os.path.join(game, "data", "sound"))
    for n in ("BGM_3_1", "BGM_2_B1", "BGM_001", "BGM_012"):   # (the last two: the menus' music, no stage finds them)
        open(os.path.join(game, "data", "sound", n + ".xsb"), "wb").close()
    state = {"pk": [pk(21, 12), pk(40, 33), pk(41, 50), pk(5, 7, kind="official")], "running": False}
    ml.config = lambda: {"exe": "x", "content_root": root}
    ml.packages = lambda cfg: state["pk"]
    ml.game_running = lambda: state["running"]
    ml.game_data_dir = lambda cfg: game
    musicpack.installed_tracks = lambda d: [{"cue": "BGM_P_ONE", "title": "Pack One", "pack_id": "p", "pack_uuid": "", "pack_title": "My pack", "package": 3},
                                            {"cue": "bad cue", "title": "x", "pack_id": "p", "pack_uuid": "", "pack_title": "My pack", "package": 3}]
    music.list_tracks = lambda: [{"cue": "BGM_U_MINE_1", "title": "Mine"}]

    srv = ml.http.server.ThreadingHTTPServer(("127.0.0.1", 0), ml.Handler)
    base = "http://127.0.0.1:%d" % srv.server_address[1]
    threading.Thread(target=srv.serve_forever, daemon=True).start()

    def get(p):
        return json.load(urllib.request.urlopen(base + p, timeout=20))

    def post(p, body):
        req = urllib.request.Request(base + p, json.dumps(body).encode(), {"X-HoD-Loader": "1", "Content-Type": "application/json"})
        try:
            r = urllib.request.urlopen(req, timeout=20)
            return r.status, json.load(r)
        except urllib.error.HTTPError as e:
            return e.code, json.load(e)

    # ---- GET
    s = get("/api/chaptermusic")
    check([c["chapter"] for c in s["chapters"]] == [33, 50], "lists the installed chapters above 32 only: %s" % [c["chapter"] for c in s["chapters"]])
    check(s["chapters"][0]["picks"] == {"stage": "", "boss": "", "extra": ""} and s["running"] is False and s["problem"] == "", "no picks yet")
    cues = [t["cue"] for t in s["tracks"]]
    check(cues == ["BGM_2_B1", "BGM_3_1", "BGM_P_ONE", "BGM_U_MINE_1"], "tracks: game, packs (a bad cue name left out), the player's own: %s" % cues)
    check([t["group"] for t in s["tracks"]] == ["Game", "Game", "My pack", "Your own tracks"], "track groups")

    # ---- set
    code, r = post("/api/chaptermusic/set", {"chapter": 33, "stage": "BGM_3_1"})
    check(code == 200 and r["picks"] == {"stage": "BGM_3_1", "boss": "", "extra": ""} and r["warnings"] == [], "a pick of a game cue is saved: %s" % r)
    code, r = post("/api/chaptermusic/set", {"chapter": 33, "boss": "BGM_P_ONE", "extra": "BGM_U_MINE_1"})
    check(code == 200 and r["picks"] == {"stage": "BGM_3_1", "boss": "BGM_P_ONE", "extra": "BGM_U_MINE_1"}, "slots left out keep their pick")
    on_disk = chaptermusic.load(root)
    check(on_disk == {33: r["picks"]}, "written to hodmods/_chapters/music.json")
    check(get("/api/chaptermusic")["chapters"][0]["picks"] == r["picks"], "GET shows the picks")
    code, r = post("/api/chaptermusic/set", {"chapter": 50, "stage": "BGM_NOT_HERE"})
    check(code == 200 and len(r["warnings"]) == 1 and "BGM_NOT_HERE" in r["warnings"][0] and chaptermusic.load(root)[50]["stage"] == "BGM_NOT_HERE",
          "a cue no installed track has: saved, with a warning: %s" % r["warnings"])
    code, r = post("/api/chaptermusic/set", {"chapter": 33, "stage": ""})
    check(code == 200 and r["picks"]["stage"] == "", "\"\" puts the level's own music back")
    before = open(chaptermusic.path(root), "rb").read()
    for body, why in (({"chapter": 51, "stage": "BGM_3_1"}, "a chapter not installed"), ({"chapter": 12, "stage": "BGM_3_1"}, "chapter 12"),
                      ({"chapter": 100, "stage": "BGM_3_1"}, "chapter 100"), ({"chapter": "33", "stage": "BGM_3_1"}, "a chapter given as text"),
                      ({"chapter": 33, "stage": "bad name"}, "a bad cue name"), ({"chapter": 33, "boss": "A" * 32}, "a cue of 32 characters"),
                      ({"chapter": 33, "stage": 5}, "a cue that is not text")):
        code, r = post("/api/chaptermusic/set", body)
        check(code == 400 and "error" in r, "refused: %s (%s)" % (why, r.get("error")))
    check(open(chaptermusic.path(root), "rb").read() == before, "the refusals left the file as it was")
    state["running"] = True
    code, r = post("/api/chaptermusic/set", {"chapter": 33, "stage": "BGM_2_B1"})
    check(code == 400 and "close the game" in r["error"] and chaptermusic.load(root)[33]["boss"] == "BGM_P_ONE", "refused while the game runs: %s" % r.get("error"))
    check(get("/api/chaptermusic")["running"] is True, "GET says the game runs")
    state["running"] = False

    # ---- prune after an install and an uninstall
    state["pk"] = [pk(21, 12), pk(40, 33)]   # chapter 50 gone
    warnings = []
    ml.chapter_music_prune(ml.config(), warnings)
    check(list(chaptermusic.load(root)) == [33] and warnings == [], "prune drops chapter 50's picks, keeps 33's")
    check(".chapter_music_prune(" in inspect.getsource(ml.apply_plan).replace("\n", "") or "chapter_music_prune(cfg, warnings)" in inspect.getsource(ml.apply_plan),
          "apply_plan (install and uninstall of a plan) prunes")
    for fn in (ml.install, ml.uninstall_package, ml.uninstall_editor_level):
        check("chapter_music_prune(" in inspect.getsource(fn), "%s prunes" % fn.__name__)
    real_unin = ml.chapterpack.uninstall
    try:
        ml.chapterpack.uninstall = lambda *a, **k: True
        ml.drop_stale_test_copy = lambda cfg: None
        ml.stagelist_keep = lambda cfg: None
        ml.marketplace = lambda cfg: os.path.join(tmp, "market")
        ml.headers_dir = lambda cfg: os.path.join(tmp, "headers")
        state["pk"] = [pk(21, 12)]   # chapter 33 gone too
        ml.uninstall_package(40)
        check(chaptermusic.load(root) == {} and open(chaptermusic.path(root)).read() == '{"format":1,"chapters":{}}',
              "uninstall_package prunes the last pick (an empty chapters stays)")
    finally:
        ml.chapterpack.uninstall = real_unin
finally:
    if srv:
        srv.shutdown()
        srv.server_close()
    ml.config, ml.packages, ml.game_running, ml.game_data_dir, musicpack.installed_tracks, music.list_tracks = real
    shutil.rmtree(tmp, ignore_errors=True)

print("failures:", len(fails))
sys.exit(1 if fails else 0)
