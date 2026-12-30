"""Offline test of what the Level Editor's server keeps when it writes (tools/editor/server.py, the real Handler on
127.0.0.1): a level saved from two tabs, a file in projects/ that is no level, a saved area whose write fails, two share
packs imported at once, and Play's look at music another package already has. Every folder is a temporary one, the Mod
Loader is faked, no game files are needed and nothing is started.

  .venv/Scripts/python.exe -I tools/modloader/test_editor_saves.py
"""
import base64
import contextlib
import io
import json
import os
import shutil
import sys
import tempfile
import threading
import traceback
import types
import urllib.error
import urllib.parse
import urllib.request
import uuid

sys.dont_write_bytecode = True
TOOLS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, TOOLS)
sys.path.insert(0, os.path.join(TOOLS, "editor"))
from hodlib import (build_package, chapterpack, drafts, enemyproxy, identity, levelrefs, library, music, saveio, savemusic,  # noqa: E402
                    sharepack, tilesets)
import server  # noqa: E402

RESULTS = []
TOP = tempfile.mkdtemp(prefix="editor_saves_")
OPEN = urllib.request.build_opener(urllib.request.ProxyHandler({})).open
BASE = ""


def check(cond, what, detail=""):
    RESULTS.append(bool(cond))
    print("%s %s%s" % ("ok  " if cond else "FAIL", what, "" if cond or detail == "" else "  -> %r" % (detail,)))


def world():
    """Every folder the server uses, under the temporary one."""
    def j(*a):
        return os.path.join(TOP, *a)
    for d in ("projects/assets", "projects/music", "prefabs", "work", "content", "game/data/stage"):
        os.makedirs(j(*d.split("/")))
    library.ROOT = server.ROOT = TOP
    library.PATHS = {"exe": None, "layout": "player", "content_root": j("content"), "game_data": j("game")}
    library.GAME_DATA, library.CONTENT_ROOT = j("game"), j("content")
    library.CONTENT = j("content", "0000000000000000", "58410A7A", "00000002")
    server.PROJECTS = sharepack.PROJECTS = j("projects")
    sharepack.ASSETS = j("projects", "assets")
    sharepack.MUSIC = music.ROOT = j("projects", "music")
    server.EXPORTS = sharepack.EXPORTS = j("work", "exports")
    server.CHAPTERS, server.PREFABS, server.LIB = j("work", "chapters"), j("prefabs"), j("library")
    tilesets.ROOT, drafts.DIR = j("tilesets"), j("work", "drafts")
    build_package.SAVE_BACKUPS = j("work", "save_backups")
    enemyproxy.sync = lambda *a, **k: {"problems": []}
    enemyproxy.approve_package = lambda *a, **k: None
    savemusic.refresh_note = lambda *a, **k: None
    levelrefs.NUMBERS = lambda: {"at": {}, "items": {}}
    ml = types.SimpleNamespace(LOCK=threading.RLock(), note_editor_change=lambda *a: None,
                               HODMODS=types.SimpleNamespace(list=lambda cfg: []), config=lambda: {})
    server.mod_loader = lambda: ml
    server.game_mod_need_problem = lambda *a, **k: ""
    server.collision_build_problem = lambda exe: ""
    os.makedirs(library.CONTENT)
    hdr = j("content", "0000000000000000", "58410A7A", "Headers", "00000002")
    os.makedirs(hdr)
    with open(os.path.join(hdr, build_package.HEADER_TEMPLATE + ".header"), "wb") as f:
        f.write(b"\0" * 332)
    for n in ("stage00_00_far.dds", "map00_00.dds"):
        with open(j("game", "data", "stage", n), "wb") as f:
            f.write(b"DDS " + b"\0" * 400)
    return hdr


def level(name, **extra):
    w, h = 32, 16
    hit = b"".join(bytes((3 if y >= h - 2 else 0, 1)) for y in range(h) for _x in range(w))

    def mode():
        return {"players": [[200, 0xC000 | 180]], "enemies": [], "spawners": [], "gimmicks": []}
    p = {"name": name, "id": uuid.uuid4().hex, "uuid": identity.mint(), "format": 4, "width": w, "height": h, "tilesets": [],
         "hit": base64.b64encode(hit).decode(), "fg": "", "bg": "", "normal": mode(), "hard": mode(),
         "far": "stage00_00", "bgm": "BGM_1_1", "bgm_boss": "", "custom_enemies": []}
    p.update(extra)
    return p


def call(path, body=None):
    """-> (status, answer, headers)"""
    req = urllib.request.Request(BASE + path, None if body is None else json.dumps(body).encode(), {"Content-Type": "application/json"})
    with contextlib.redirect_stderr(io.StringIO()):
        try:
            with OPEN(req, timeout=60) as r:
                return r.status, json.loads(r.read()), r.headers
        except urllib.error.HTTPError as e:
            b = e.read()
            try:
                return e.code, json.loads(b), e.headers
            except ValueError:
                return e.code, {"error": b[:80]}, e.headers


def save(p, name=None, **q):
    return call("/api/project?" + urllib.parse.urlencode(dict({"name": name or p["name"]}, **q)), p)[:2]


def tab(name):
    """A tab that opened a level: (the level, what its saves send along)."""
    s, p, h = call("/api/project?" + urllib.parse.urlencode({"name": name}))
    assert s == 200, (s, p)
    return p, {"from": name, "from_id": p["id"], "stamp": h.get("X-Level-Stamp") or ""}


def path(name):
    return os.path.join(server.PROJECTS, name + ".json")


def disk(name):
    with open(path(name)) as f:
        return json.load(f)


def test_full_disk(hdr):
    print("-- a full disk")
    from hodlib.test_safe_writes import FullDisk, tree
    p = level("Full", package=31, chapter=99)
    r = build_package.build(p)
    head = os.path.join(hdr, r["content_id"] + ".header")
    before = tree(library.CONTENT), tree(hdr)
    check(chapterpack.header_whole(hdr, r["content_id"]) and before[0], "a level of the editor's is installed, its header is whole")
    for small in (False, True):
        with FullDisk(lambda q: ".header" in q, small) as d:
            try:
                build_package.build(dict(p, title="newer"))
                said = ""
            except OSError as e:
                said = str(e)
        check("No space left" in said and d.met and (tree(library.CONTENT), tree(hdr)) == before, "its header can't be written: said, and all is as it was", (said, d.met))
    build_package.build(dict(p, title="newer"))
    with open(head, "rb") as f:
        check("newer" in f.read()[8:264].decode("utf-16-be"), "with room: the new one")
    build_package.remove_editor_folder(r["path"])


def test_two_tabs():
    print("-- one level in two tabs")
    save(level("Castle", title="first"))
    (p1, q1), (p2, q2) = tab("Castle"), tab("Castle")
    check(q1["stamp"] and q1["stamp"] == q2["stamp"], "opening a level says which version it is (X-Level-Stamp)", q1)
    p1["title"], p2["author"] = "tab 1", "tab 2"
    s, r = save(p1, **q1)
    check(s == 200 and r.get("stamp") and r["stamp"] != q1["stamp"], "the first tab saves; the reply has the new version", (s, r))
    s2, r2 = save(p2, **q2)
    check(s2 == 409 and r2.get("error") == "changed" and "Castle" in r2.get("message", ""), "the second tab's save is asked about (409 changed)", (s2, r2))
    check(disk("Castle")["title"] == "tab 1" and not disk("Castle").get("author"), "and the first tab's version is still the file")
    p1["title"] = "tab 1 again"
    s, r = save(p1, **dict(q1, stamp=r["stamp"]))
    check(s == 200 and disk("Castle")["title"] == "tab 1 again", "the first tab saves on with the reply's version, not asked", (s, r))
    s, r = save(p2, **dict(q2, overwrite="1"))
    check(s == 200 and disk("Castle").get("author") == "tab 2", "\"Replace\" (overwrite=1) goes through", (s, r))
    s, r = save(p2, **dict(q2, stamp=r.get("stamp", "")))
    check(s == 200, "and that tab saves on", (s, r))
    s, r = save(p2, **{"from": "Castle", "from_id": p2["id"]})
    check(s == 200, "a page that sends no version (an older one) saves as before", (s, r))

    print("-- renamed in one tab, saved in the other")
    p = level("Old", title="v1")
    save(p)
    (p1, q1), (p2, q2) = tab("Old"), tab("Old")
    p2["title"] = "the other tab's work"
    save(p2, **q2)
    s, r = save(dict(p1, name="New"), "New", **q1)
    check(s == 200 and disk("New")["title"] == "v1", "the rename is saved", (s, r))
    check(os.path.isfile(path("Old")) and disk("Old")["title"] == "the other tab's work", "the old file, saved elsewhere meanwhile, stays")
    p = level("Old2")
    save(p)
    p1, q1 = tab("Old2")
    s, r = save(dict(p1, name="New2"), "New2", **q1)
    check(s == 200 and os.path.isfile(path("New2")) and not os.path.exists(path("Old2")), "a rename with nothing in between moves the file", (s, r))
    s, r = save(dict(p1, name="NEW2"), "NEW2", **{"from": "New2", "from_id": p1["id"], "stamp": r["stamp"]})
    check(s == 200 and [f for f in os.listdir(server.PROJECTS) if f.lower() == "new2.json"] == ["NEW2.json"], "a rename of the letters' case alone too", (s, r))


def test_no_level_file():
    print("-- a file in projects/ that is no level")
    p = level("Tower", title="v1")
    save(p)
    for bad in ("[]", "null", "3", '{"half": '):
        with open(path("notes"), "w") as f:
            f.write(bad)
        p["title"] = "with " + bad
        s, r = save(p, **{"from": "Tower", "from_id": p["id"]})
        n = "Fresh" + uuid.uuid4().hex[:6]
        s2, r2 = save(level(n))
        check(s == 200 and s2 == 200 and disk("Tower")["title"] == p["title"], "notes.json holds %s: a level and a new level are saved" % bad, (s, r, s2, r2))
        with open(path("notes")) as f:
            check(f.read() == bad, "  and notes.json is as it was")
        copy = dict(p, name="Tower")   # (a copy made in Explorer: opening it looks at every other file's id)
        with open(path("Tower - Copy"), "w") as f:
            json.dump({k: v for k, v in copy.items() if k != "uuid"}, f)
        s, r, _h = call("/api/project?name=Tower+-+Copy")
        check(s == 200 and r.get("_id_shared") is True, "  a copied level opens, and is known as a copy", (s, r.get("error"), r.get("_id_shared")))
        os.remove(path("Tower - Copy"))
    os.remove(path("notes"))


class Full:
    """A file on a full disk: a part is written, then no more."""
    def __init__(self, f):
        self.f = f

    def __enter__(self):
        return self

    def __exit__(self, *a):
        self.f.close()

    def write(self, b):
        self.f.write(b[:9])
        self.f.flush()
        raise OSError(28, "No space left on device")

    def __getattr__(self, k):
        return getattr(self.f, k)


def test_prefab():
    print("-- a saved area replaced while the disk is full")
    png = "data:image/png;base64," + base64.b64encode(b"\x89PNG\r\n\x1a\n old").decode()
    s, r, _h = call("/api/prefab", {"name": "Tower", "brush": {"w": 2, "h": 1, "fg": [1, 2]}, "thumb": png})
    check(s == 200, "a saved area", (s, r))
    files = {f: open(os.path.join(server.PREFABS, f), "rb").read() for f in os.listdir(server.PREFABS)}

    def full(name, mode="r", *a, **k):
        f = open(name, mode, *a, **k)
        return Full(f) if "w" in mode and str(name).startswith(server.PREFABS) else f
    saveio.open = full   # (the module that writes it)
    try:
        s, r, _h = call("/api/prefab", {"name": "Tower", "brush": {"w": 1, "h": 1, "fg": [9]}, "thumb": png[:-4] + "bmV3", "overwrite": True})
    finally:
        del saveio.open
    check(s >= 400 and "error" in r, "the replace fails and says so", (s, r))
    now = {f: open(os.path.join(server.PREFABS, f), "rb").read() for f in os.listdir(server.PREFABS)}
    check(now == files, "the old one is whole, with its picture, and nothing is left beside it", {k: v[:60] for k, v in now.items()})
    s, r, _h = call("/api/prefabs")
    check([x["name"] for x in r.get("prefabs", [])] == ["Tower"], "and is still listed", r)
    s, r, _h = call("/api/prefab", {"name": "Tower", "brush": {"w": 1, "h": 1, "fg": [9]}, "overwrite": True})
    check(s == 200 and json.load(open(os.path.join(server.PREFABS, "Tower.json")))["brush"]["fg"] == [9], "with room again the replace works", (s, r))


def test_two_imports():
    print("-- two share packs with levels of one name, imported at once")
    packs = []
    for t in ("level one", "level two"):
        save(level("Same", title=t), overwrite="1")
        with open(sharepack.export("Same"), "rb") as f:
            packs.append("data:application/zip;base64," + base64.b64encode(f.read()).decode())
    real, lost = sharepack.import_any, []
    gate = threading.Barrier(2)

    def together(*a, **k):   # (both would be inside at once, were the import not one at a time)
        try:
            gate.wait(0.3)
        except threading.BrokenBarrierError:
            pass
        return real(*a, **k)
    sharepack.import_any = together
    try:
        for _ in range(6):
            for f in os.listdir(server.PROJECTS):
                if f.startswith("Same"):
                    os.remove(os.path.join(server.PROJECTS, f))
            gate.reset()
            res = [None, None]

            def go(i):
                res[i] = call("/api/share/import", {"data": packs[i]})[:2]
            th = [threading.Thread(target=go, args=(i,)) for i in (0, 1)]
            for t in th:
                t.start()
            for t in th:
                t.join()
            titles = sorted(disk(f[:-5])["title"] for f in os.listdir(server.PROJECTS) if f.startswith("Same") and f.endswith(".json"))
            if titles != ["level one", "level two"] or len({r[1]["result"]["project"] for r in res if r[0] == 200}) != 2:
                lost.append((titles, res))
    finally:
        sharepack.import_any = real
    check(not lost, "both levels are there each time, under two names", lost[:1])


def track(cue, data):
    meta = {"cue": cue, "title": cue, "file": "a.wav", "preset": "standard", "rate": 32000, "channels": 2, "seconds": 3.0,
            "loop": True, "loop_start_s": 0, "loop_end_s": 3.0, "bytes": len(data), "fits": True, "source": "wav",
            "soundfont": None, "warning": ""}
    for ext, b in ((".xsb", b"xsb" + cue.encode()), (".xwb", data), (".json", json.dumps(meta).encode())):
        with open(os.path.join(music.ROOT, cue + ext), "wb") as f:
            f.write(b)


def test_play_zone_music(hdr):
    print("-- Play of an installed level with its own music zone track")
    music.banks_ok = lambda *_a: True   # (the tracks here are made-up bytes)
    track("BGM_U_ZONE", b"same")
    track("BGM_U_STAGE", b"stage")
    p = level("Z", bgm="BGM_U_STAGE", music_zones=[{"x": 64, "y": 64, "w": 64, "h": 64, "cue": "BGM_U_ZONE"}])
    s, r = save(p)
    check(s == 200, "saved", (s, r))
    chapterpack.install(server.export_chapter(disk("Z"), server.CHAPTERS), library.CONTENT, hdr, 20, 7)

    def banks():
        out = {}
        for d in sorted(os.listdir(library.CONTENT)):
            snd = os.path.join(library.CONTENT, d, "data", "sound")
            if os.path.isdir(snd):
                out[d] = sorted(f for f in os.listdir(snd) if f.endswith(".xwb"))
        return out
    installed = banks()
    check(list(installed.values()) == [["BGM_U_STAGE.xwb", "BGM_U_ZONE.xwb"]], "(installed with both tracks)", installed)

    def play():
        return call("/api/export", dict(disk("Z"), id=chapterpack.EDITOR_TEST_ID))[:2]
    s, r = play()
    check(s == 200, "Play makes its copy", (s, r.get("error")))
    every = [f for v in banks().values() for f in v]
    check(sorted(every) == ["BGM_U_STAGE.xwb", "BGM_U_ZONE.xwb"], "no track is in the game twice: the zone's stays in the installed level", banks())
    track("BGM_U_ZONE", b"imported again, another sound")
    s, r = play()
    check(s >= 400 and "BGM_U_ZONE" in r.get("error", "") and "Install that level again" in r["error"], "the zone's track changed since: Play says so", (s, r.get("error")))
    track("BGM_U_ZONE", b"same")
    track("BGM_U_STAGE", b"imported again")
    s, r = play()
    check(s >= 400 and "BGM_U_STAGE" in r.get("error", ""), "as for the stage's own", (s, r.get("error")))


def run(test, *a):
    """One test; an exception is a failure, and the others still run."""
    try:
        test(*a)
    except Exception:  # noqa: BLE001
        check(False, test.__name__, traceback.format_exc()[-700:])


def main():
    global BASE
    srv = None
    try:
        hdr = world()
        srv = server.Server(("127.0.0.1", 0), server.Handler)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        BASE = "http://127.0.0.1:%d" % srv.server_address[1]
        server.Handler.log_message = lambda *a: None
        for test, a in ((test_full_disk, (hdr,)), (test_two_tabs, ()), (test_no_level_file, ()), (test_prefab, ()), (test_two_imports, ()),
                        (test_play_zone_music, (hdr,))):
            run(test, *a)
    finally:
        if srv:
            srv.shutdown()
            srv.server_close()
        shutil.rmtree(TOP, ignore_errors=True)
    bad = RESULTS.count(False)
    print("test_editor_saves: %d ok, %d failed" % (len(RESULTS) - bad, bad))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
