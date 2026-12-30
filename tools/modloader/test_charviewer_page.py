"""Headless Edge suite for the Character Viewer (/characters): starts the Mod Loader on a spare port (its own PID,
stopped at the end), checks the page, its button and API, and runs editor/static/tests/charviewer.js on
/characters?key=soma. Needs the game's files (paths.json); nothing is installed or written.

  .venv/Scripts/python.exe -I tools/modloader/test_charviewer_page.py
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
sys.path.insert(0, os.path.join(ROOT, "tools"))
from cdpshot import WS, EDGE  # noqa: E402

PY = os.path.join(ROOT, ".venv", "Scripts", "python.exe")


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


def main():
    lp, dbg = free_port(), free_port()
    fails = []
    proc = edge = None
    profile = tempfile.mkdtemp(prefix="hodcv-suite-")

    def check(c, w):
        print(("ok   " if c else "FAIL ") + w)
        if not c:
            fails.append(w)
    try:
        proc = subprocess.Popen([PY, os.path.join(TOOLS, "modloader", "modloader.py"), "--no-browser", "--port", str(lp)],
                                cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        base = "http://127.0.0.1:%d" % lp
        page = wait_for(base + "/characters")
        check(page is not None and b"charviewer.js" in page and b"spriteanim.js" in page, "the Mod Loader serves /characters")
        if page is None:
            return 1
        home = urllib.request.urlopen(base + "/").read()
        check(b'id="btn-characters"' in home and b'href="/characters"' in home, "the loader's header has the Characters button")
        for f in ("/charviewer.js", "/charviewer.css", "/spriteanim.js"):
            check(len(urllib.request.urlopen(base + f).read()) > 500, "serves " + f)
        lst = json.loads(urllib.request.urlopen(base + "/api/charview/list").read())
        ok_chars = [c["key"] for c in lst["characters"] if c["ok"]]
        if "soma" not in ok_chars:
            print("skip: the game's files are not set up (the page suite needs them)")
            return 0 if not fails else 1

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
        ws.call("Page.navigate", url=base + "/characters?key=soma")
        for _ in range(150):
            r = ws.call("Runtime.evaluate", expression="!!(window.CV && CV.D && CV.img && CV.img.complete)", returnByValue=True)
            if r.get("result", {}).get("value"):
                break
            time.sleep(0.2)
        src = open(os.path.join(TOOLS, "editor", "static", "tests", "charviewer.js"), encoding="utf-8").read()
        r = ws.call("Runtime.evaluate", expression=src, awaitPromise=True, returnByValue=True, timeout=120000)
        val = r.get("result", {}).get("value")
        if not isinstance(val, list):
            check(False, "the in-page suite gave no result: %s" % str(r)[:400])
        else:
            bad = [v for v in val if not v[1]]
            print("page: %d/%d passed" % (len(val) - len(bad), len(val)))
            for b in bad:
                check(False, "%s (%s)" % (b[0], str(b[2])[:300]))
        r = ws.call("Runtime.evaluate", expression="JSON.stringify(window.__errs || [])", returnByValue=True)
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
