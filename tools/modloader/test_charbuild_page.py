"""Headless Edge suite for Build a Character (/charbuild): starts the Mod Loader on a spare port (its own PID, stopped
at the end), checks the page, its link on the Characters page and its API, and runs editor/static/tests/charbuild.js
and tests/charmoves.js (the move editor), each on a fresh page (the build call is caught in the page: nothing is added
to the Mod Loader). Needs the game's files (paths.json).

  .venv/Scripts/python.exe -I tools/modloader/test_charbuild_page.py
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
ROOT = os.path.dirname(TOOLS)
sys.path.insert(0, os.path.join(ROOT, "tools"))
sys.path.insert(0, HERE)
from cdpshot import WS, EDGE  # noqa: E402
from test_charviewer_page import PY, free_port, wait_for  # noqa: E402


def post(base, path, body):
    req = urllib.request.Request(base + path, json.dumps(body).encode(), {"Content-Type": "application/json",
                                                                         "X-HoD-Loader": "1"})
    try:
        return json.loads(urllib.request.urlopen(req, timeout=120).read())
    except urllib.error.HTTPError as e:
        return json.loads(e.read())


def main():
    folder = os.environ.get("HOD_ROM_DIR") or ROOT   # (the player's own dumps: the ROM body part is skipped without them)
    roms = {"dos": os.path.join(folder, "Castlevania - Dawn of Sorrow (USA).zip"),
            "por": os.path.join(folder, "Castlevania - Portrait of Ruin (USA).zip")}
    lp, dbg = free_port(), free_port()
    fails = []
    proc = edge = None
    profile = tempfile.mkdtemp(prefix="hodcb-suite-")

    def check(c, w):
        print(("ok   " if c else "FAIL ") + w)
        if not c:
            fails.append(w)
    try:
        proc = subprocess.Popen([PY, os.path.join(TOOLS, "modloader", "modloader.py"), "--no-browser", "--port", str(lp)],
                                cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                env=dict(os.environ, HOD_TEST_GAME_LIBRARY=os.path.join(profile, "your_games")))   # (never the player's list)
        base = "http://127.0.0.1:%d" % lp
        page = wait_for(base + "/charbuild")
        check(page is not None and b"charbuild.js" in page and b"/charviewer.css" in page, "the Mod Loader serves /charbuild")
        if page is None:
            return 1
        cv = urllib.request.urlopen(base + "/characters").read()
        check(b'href="/charbuild"' in cv, "the Characters page links to it")
        check(len(urllib.request.urlopen(base + "/charbuild.js").read()) > 2000, "serves /charbuild.js")
        fr = json.loads(urllib.request.urlopen(base + "/api/charbuild/frames").read())
        check(len(fr["frames"]) == 12 and fr["schema"] == "hod-charparts/1", "the frames list")
        cues = json.loads(urllib.request.urlopen(base + "/api/charbuild/cues").read())["names"]
        check(len(cues) > 5000 and {"SE_PL_ATK_SWORD", "SE_SYS_OK1"} <= set(cues) and "SE_SWING" not in cues, "the names of the game's sounds")
        check(b"CharFields" in urllib.request.urlopen(base + "/charbuild_fields.js").read(), "serves /charbuild_fields.js")
        check(b"CharCostumes" in urllib.request.urlopen(base + "/charbuild_costumes.js").read(), "serves /charbuild_costumes.js")
        check(b"CharVoice" in urllib.request.urlopen(base + "/charbuild_voice.js").read(), "serves /charbuild_voice.js")
        check(b"CharMech" in urllib.request.urlopen(base + "/charbuild_mechanics.js").read(), "serves /charbuild_mechanics.js")
        try:
            its = json.loads(urllib.request.urlopen(base + "/api/charbuild/items").read())
        except urllib.error.HTTPError as e:
            its = json.loads(e.read())
        if "items" in its:
            ids = {x["id"]: x for x in its["items"]}
            check(len(its["items"]) > 400 and ids.get(1551, {}).get("kind") == "subweapon" and
                  all(51 <= x["id"] < 7321 + 12 for x in its["items"]), "the item list: global ids, kinds, names")
            mi = its.get("mod_items")
            check(isinstance(mi, list) and mi and all(len(x["uuid"]) == 36 and x["kind"] and x["name"] and x["mod"]["uuid"]
                                                      for x in mi), "... and the Mod Loader's mods' items, by UUID (%d)" % len(mi or []))
        pl = post(base, "/api/charbuild/plan", {"frame": "jonathan", "donor": "alucard"})
        if pl.get("error"):
            print("skip: the game's files are not set up (%s)" % pl["error"])
            return 0 if not fails else 1
        check(len(pl["remaps"]) == 79 and len(pl["anims"]) > 50, "a plan from the game's files")
        bad = post(base, "/api/charbuild/plan", {"frame": "jonathan", "donor": "alucard", "pick": {"187": 999}})
        check("has no animation" in bad.get("error", ""), "a pick past the art is refused")
        bad = post(base, "/api/charbuild/plan", {"frame": "jonathan", "donor": "alucard", "pick": [1, 2]})
        check("JSON objects" in bad.get("error", ""), "a pick that is not an object is refused cleanly")
        home = urllib.request.urlopen(base + "/").read()
        check(b"btn-characters" in home and b"romchar" not in home and b"Character from a ROM" not in home,
              "the old Character from a ROM button is gone")
        check(len(fr.get("rom_bodies", [])) == 8, "the bodies a DS ROM gives are listed")
        bad = post(base, "/api/charbuild/rom", {"path": EDGE[0]})
        check(bad.get("error") and "ROM" in bad["error"], "a file that is no DS ROM is refused (%s)" % bad.get("error"))
        bad = post(base, "/api/charbuild/rom_view", {"path": "", "character": "soma-dos"})
        check("Dawn of Sorrow" in bad.get("error", ""), "no ROM chosen: says which is needed")
        bad = post(base, "/api/charbuild/make", {"parts": {"frame": "nobody", "name": "x"}})
        check("frame" in bad.get("error", ""), "make refuses bad parts before anything is added")
        req = urllib.request.Request(base + "/api/charbuild/check", b"{}", {"Content-Type": "application/json"})
        try:
            urllib.request.urlopen(req)
            check(False, "a POST without the loader's header is refused")
        except urllib.error.HTTPError as e:
            check(e.code == 403, "a POST without the loader's header is refused")

        browser = next(b for b in EDGE if os.path.isfile(b))
        edge = subprocess.Popen([browser, "--headless=new", "--disable-gpu", "--remote-debugging-port=%d" % dbg,
                                 "--user-data-dir=" + profile, "--window-size=1400,900", "about:blank"],
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        target = None
        for _ in range(100):
            try:
                target = next(t for t in json.load(urllib.request.urlopen("http://127.0.0.1:%d/json/list" % dbg, timeout=2))
                              if t.get("type") == "page")
                break
            except Exception:  # noqa: BLE001
                time.sleep(0.2)
        ws = WS(target["webSocketDebuggerUrl"])
        ws.call("Page.enable")
        ws.call("Page.addScriptToEvaluateOnNewDocument", source="window.__errs = []; addEventListener('error', e => "
                "window.__errs.push(e.message)); addEventListener('unhandledrejection', e => window.__errs.push("
                "String(e.reason)));")
        for suite in ("charbuild.js", "charmoves.js"):   # (each on a fresh page: charmoves.js is the move editor's)
            ws.call("Page.navigate", url=base + "/charbuild")
            time.sleep(0.5)
            for _ in range(200):
                r = ws.call("Runtime.evaluate", expression="!!(window.CB !== undefined || (typeof CB !== 'undefined' && "
                            "CB.plan))", returnByValue=True)
                if r.get("result", {}).get("value"):
                    break
                time.sleep(0.2)
            src = open(os.path.join(TOOLS, "editor", "static", "tests", suite), encoding="utf-8").read()
            src = "window.__roms = %s;\n" % json.dumps({k: p for k, p in roms.items() if os.path.isfile(p)}) + src
            r = ws.call("Runtime.evaluate", expression=src, awaitPromise=True, returnByValue=True, timeout=120000)
            val = r.get("result", {}).get("value")
            if not isinstance(val, list):
                check(False, "the in-page suite %s gave no result: %s" % (suite, str(r)[:400]))
            else:
                bad = [v for v in val if not v[1]]
                print("page %s: %d/%d passed" % (suite, len(val) - len(bad), len(val)))
                for b in val:
                    print("  %s %s %s" % ("ok  " if b[1] else "FAIL", b[0], ("(" + b[2][:200] + ")") if not b[1] else ""))
                for b in bad:
                    fails.append(suite + ": " + b[0])
    finally:
        if edge:
            edge.terminate()
            try:
                edge.wait(10)
            except Exception:  # noqa: BLE001
                edge.kill()
        if proc:
            proc.terminate()
            try:
                proc.wait(10)
            except Exception:  # noqa: BLE001
                proc.kill()
        shutil.rmtree(profile, ignore_errors=True)
    print("failures:", len(fails))
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
