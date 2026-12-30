"""Headless Edge suite for the HoD Mods tab: starts the level editor's server and the Mod Loader's on spare ports (own
PIDs, stopped at the end), runs editor/static/tests/hodmods.js on /hodmods?mod=collision-shapes, and checks the Mod Loader
serves the same page and API and wires its view button. Nothing is installed or written.

  .venv/Scripts/python.exe -I tools/hodlib/test_modview_page.py
"""
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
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
        except Exception:  # noqa: BLE001
            time.sleep(0.5)
    return None


def game_art():
    import base64
    import io
    import zipfile
    sys.path.insert(0, TOOLS)
    from hodlib import library
    zom = os.path.join(library.GAME_DATA, "data", "opd", "enemy", "zombi")
    if not os.path.isdir(zom):
        return None
    bgm = os.path.join(library.GAME_DATA, "data", "sound", "BGM_001.xwb")
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("hodmod.json", "{}")
        for f in os.listdir(zom):
            z.write(os.path.join(zom, f), "files/z/" + f)
        if os.path.isfile(bgm):
            z.write(bgm, "files/sound/BGM_001.xwb")
    return {"b64": base64.b64encode(buf.getvalue()).decode(), "bank": os.path.isfile(bgm)}


def main():
    ep, lp, dbg = free_port(), free_port(), free_port()
    fails = 0
    procs = []
    edge = None
    profile = tempfile.mkdtemp(prefix="hodview-suite-")
    try:
        procs.append(subprocess.Popen([PY, os.path.join(TOOLS, "editor", "server.py"), "--port", str(ep)], cwd=ROOT,
                                      stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL))
        procs.append(subprocess.Popen([PY, os.path.join(TOOLS, "modloader", "modloader.py"), "--no-browser", "--port", str(lp)],
                                      cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL))
        if not wait_for("http://127.0.0.1:%d/hodmods" % ep):
            print("FAIL: the editor server did not start")
            return 1
        # the Mod Loader serves the page, the list, and its page wires the view button
        page = wait_for("http://127.0.0.1:%d/hodmods" % lp)
        check = lambda c, w: print(("ok   " if c else "FAIL ") + w)   # noqa: E731
        check(page is not None and b"hodmods.js" in page, "Mod Loader serves /hodmods")
        fails += page is None
        lst = json.loads(urllib.request.urlopen("http://127.0.0.1:%d/api/modview/list" % lp).read())["mods"]
        check(len(lst) > 5, "Mod Loader lists %d mods" % len(lst))
        fails += len(lst) <= 5
        js = urllib.request.urlopen("http://127.0.0.1:%d/loader.js" % lp).read()
        check(b"data-view" in js and b"/hodmods?ro=1&mod=" in js, "the loader's rows have the view button")
        fails += not (b"data-view" in js and b"/hodmods?ro=1&mod=" in js)
        try:   # (an upload from another site's page is refused by the Mod Loader: no header)
            urllib.request.urlopen(urllib.request.Request("http://127.0.0.1:%d/api/modview/upload" % lp, b"{}", {"Content-Type": "application/json"}))
            check(False, "Mod Loader refuses an upload without its header")
            fails += 1
        except urllib.error.HTTPError as e:
            check(e.code == 403, "Mod Loader refuses an upload without its header")
            fails += e.code != 403

        upl = game_art()   # (the game's own sprite and music bank in a mod, when this PC has them: read only)
        browser = next(b for b in EDGE if os.path.isfile(b))
        edge = subprocess.Popen([browser, "--headless=new", "--disable-gpu", "--remote-debugging-port=%d" % dbg, "--user-data-dir=" + profile,
                                 "--window-size=1400,900", "about:blank"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        page_t = None
        for _ in range(100):
            try:
                page_t = next(t for t in json.load(urllib.request.urlopen("http://127.0.0.1:%d/json/list" % dbg, timeout=2)) if t.get("type") == "page")
                break
            except Exception:  # noqa: BLE001
                time.sleep(0.2)
        ws = WS(page_t["webSocketDebuggerUrl"])
        ws.call("Page.enable")
        runs = [(b, n + (" (read-only)" if ro else " (editing)"), "/hodmods?%smod=collision-shapes" % ("ro=1&" if ro else ""))
                for b, n in (("http://127.0.0.1:%d" % ep, "editor"), ("http://127.0.0.1:%d" % lp, "loader")) for ro in (False, True)]
        for base, name, path in runs:
            ws.call("Page.navigate", url=base + path)
            time.sleep(1.5)
            for _ in range(100):
                r = ws.call("Runtime.evaluate", expression="typeof openMod === 'function' && document.querySelectorAll('#hv-tree .row').length > 0", returnByValue=True)
                if r.get("result", {}).get("value"):
                    break
                time.sleep(0.2)
            if upl:
                body = json.dumps({"name": "game-art.hodmod", "data": upl["b64"]}).encode()
                got = json.loads(urllib.request.urlopen(urllib.request.Request(base + "/api/modview/upload", body, {"Content-Type": "application/json", "X-HoD-Loader": "1"}), timeout=60).read())
                ws.call("Runtime.evaluate", expression="window.__upl = %s" % json.dumps({"src": got["src"], "bank": upl["bank"]}))
            src = open(os.path.join(TOOLS, "editor", "static", "tests", "hodmods.js"), encoding="utf-8").read()
            r = ws.call("Runtime.evaluate", expression=src, awaitPromise=True, returnByValue=True, timeout=60000)
            val = r.get("result", {}).get("value")
            if not isinstance(val, list):
                print("FAIL (%s) no result: %s" % (name, str(r)[:400]))
                fails += 1
                continue
            bad = [v for v in val if not v[1]]
            print("%s page: %d/%d passed" % (name, len(val) - len(bad), len(val)))
            for b in bad:
                print("   FAIL", b[0], str(b[2])[:300])
            fails += len(bad)
    finally:
        if edge:
            edge.terminate()
            try:
                edge.wait(10)
            except Exception:  # noqa: BLE001
                edge.kill()
        for p in procs:
            p.terminate()
            try:
                p.wait(10)
            except Exception:  # noqa: BLE001
                p.kill()
        shutil.rmtree(profile, ignore_errors=True)
        out = os.path.join(ROOT, "work", "my_hodmods")   # (what the editing run saved)
        if os.path.isdir(out):
            for f in os.listdir(out):
                if f.startswith("hv-page-test.hodmod"):
                    os.remove(os.path.join(out, f))
            if not os.listdir(out):
                os.rmdir(out)
    print("failures:", fails)
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
