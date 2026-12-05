"""Headless Edge suite for the Art & Sounds page (/artbrowser, hodlib/artbrowse.py): starts the Mod Loader on a spare
port (its own PID, stopped at the end), adds a synthetic DxLib game folder as a source (made in a temp folder: no game
needed), opens a "bare" draft on the HoD Mods side, checks the page, its button and API, and runs
editor/static/tests/artbrowser.js on /artbrowser. The loader's art_browser.json is put back as it was.

  .venv/Scripts/python.exe -I tools/modloader/test_artbrowser_page.py
"""
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
ROOT = os.path.dirname(TOOLS)
sys.path.insert(0, os.path.join(ROOT, "docs", "start_here", "enemy_maker_scripts"))
sys.path.insert(0, TOOLS)
from cdpshot import WS, EDGE  # noqa: E402
from hodlib import test_artbrowse as tab  # noqa: E402  (the synthetic game folders)

PY = os.path.join(ROOT, ".venv", "Scripts", "python.exe")
PY = PY if os.path.isfile(PY) else sys.executable
STORE = os.path.join(HERE, "loader_data", "art_browser.json")


def free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


def wait_for(url, tries=240):
    for _ in range(tries):
        try:
            return urllib.request.urlopen(url, timeout=5).read()
        except urllib.error.HTTPError:
            raise
        except Exception:  # noqa: BLE001
            time.sleep(0.5)
    return None


def post(base, path, obj):
    req = urllib.request.Request(base + path, json.dumps(obj).encode(), {"Content-Type": "application/json",
                                                                         "Origin": base, "X-HoD-Loader": "1"})
    try:
        return json.loads(urllib.request.urlopen(req, timeout=60).read())
    except urllib.error.HTTPError as e:
        return json.loads(e.read() or b"{}")


def main():
    lp, dbg = free_port(), free_port()
    fails = []
    proc = edge = None
    profile = tempfile.mkdtemp(prefix="hodab-suite-")
    tmp = tempfile.mkdtemp(prefix="hodab-games-")
    try:
        with open(STORE, "rb") as f:
            kept = f.read()
    except OSError:
        kept = None

    def check(c, w):
        print(("ok   " if c else "FAIL ") + w)
        if not c:
            fails.append(w)
    try:
        if os.path.exists(STORE):
            os.remove(STORE)   # (the suite's own list; the player's comes back at the end)
        dx, _pg = tab.make_games(tmp)
        proc = subprocess.Popen([PY, os.path.join(TOOLS, "modloader", "modloader.py"), "--no-browser", "--port", str(lp)],
                                cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        base = "http://127.0.0.1:%d" % lp
        page = wait_for(base + "/artbrowser")
        check(page is not None and b"artbrowser.js" in page, "the Mod Loader serves /artbrowser")
        if page is None:
            return 1
        home = urllib.request.urlopen(base + "/").read()
        check(b'id="btn-artbrowser"' in home and b'href="/artbrowser"' in home, "the loader's header has the Art & Sounds link")
        for f in ("/artbrowser.js", "/artbrowser.css"):
            check(len(urllib.request.urlopen(base + f).read()) > 500, "serves " + f)
        kinds = json.loads(urllib.request.urlopen(base + "/api/artbrowse/kinds").read())["kinds"]
        check({"nds-rom", "gba-rom", "dxlib-game", "png-game"} <= {k["kind"] for k in kinds}, "the kinds API")
        r = post(base, "/api/artbrowse/add", {"kind": "dxlib-game", "path": dx})
        check("source" in r, "a source added through the API (%s)" % r.get("error", ""))
        r = post(base, "/api/artbrowse/add", {"kind": "nds-rom", "path": os.path.join(tmp, "nothing.nds")})
        check("no file" in r.get("error", ""), "a missing file refused (%s)" % r)
        r = post(base, "/api/modview/edit/new", {"template": "bare"})
        check(str(r.get("src", "")).startswith("d:"), "a HoD Mods draft opened (%s)" % r)
        did = str(r.get("src", ""))[2:]

        browser = next(b for b in EDGE if os.path.isfile(b))
        edge = subprocess.Popen([browser, "--headless=new", "--disable-gpu", "--remote-debugging-port=%d" % dbg,
                                 "--user-data-dir=" + profile, "--autoplay-policy=no-user-gesture-required", "--mute-audio",
                                 "--window-size=1400,900", "about:blank"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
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
        ws.call("Runtime.enable")
        ws.call("Page.navigate", url=base + "/artbrowser")
        for _ in range(150):
            r = ws.call("Runtime.evaluate", expression="!!(window.AB && AB.ready)", returnByValue=True)
            if r.get("result", {}).get("value"):
                break
            time.sleep(0.2)
        src = open(os.path.join(TOOLS, "editor", "static", "tests", "artbrowser.js"), encoding="utf-8").read()
        r = ws.call("Runtime.evaluate", expression=src, awaitPromise=True, returnByValue=True, timeout=180000)
        val = r.get("result", {}).get("value")
        if not isinstance(val, list):
            check(False, "the in-page suite gave no result: %s" % str(r)[:400])
        else:
            bad = [v for v in val if not v[1]]
            print("page: %d/%d passed" % (len(val) - len(bad), len(val)))
            for b in bad:
                check(False, "%s (%s)" % (b[0], str(b[2])[:300]))
        st = json.loads(urllib.request.urlopen(base + "/api/modview/draft?id=" + did).read())
        check(st.get("dirty") is True, "the draft holds the change (Save as is the player's)")
        files = json.loads(urllib.request.urlopen(base + "/api/modview/mod?src=d:" + did).read())
        check(any(f.get("name") == "hodmod.json" for f in files.get("files", [])), "the draft is readable")
        post(base, "/api/modview/edit/discard", {"id": did})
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
        try:
            if kept is None:
                if os.path.exists(STORE):
                    os.remove(STORE)
            else:
                with open(STORE, "wb") as f:
                    f.write(kept)
        except OSError as e:
            print("FAIL the loader's art_browser.json could not be put back: %s" % e)
            fails.append("restore")
        shutil.rmtree(profile, ignore_errors=True)
        shutil.rmtree(tmp, ignore_errors=True)
    print("failures:", len(fails))
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
