"""Headless Edge suite for the "Install to" list of Install or update OpenHoD (T-recomp-fork-x1-loader-targets): this PC
first with its builds, the other systems' targets with theirs and Install off, and the server's plain refusal of a typed
Linux build folder. Own PID on a spare port; loader data, the "game" and the builds in a temp folder.

  py -3 -I tools/modloader/test_build_targets_page.py        (or the .venv python, as the other page suites)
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
sys.path.insert(0, TOOLS)
from cdpshot import WS, EDGE  # noqa: E402
from modloader.test_charviewer_page import free_port, wait_for, PY  # noqa: E402

LAUNCHER = '''import os, sys
sys.path.insert(0, %(tools)r)
from modloader import modloader as ml
ml.DATA = %(data)r
os.makedirs(ml.DATA, exist_ok=True)
ml.config = lambda: {"exe": %(exe)r}
ml.WAIT_NOTE = os.path.join(ml.DATA, "start_wait.json")
ml.ONLINE.data_dir = ml.DATA
ml.game_running = lambda: False
ml.HODMODS.list = lambda cfg: []
find = ml.forkinstall.find_builds
ml.forkinstall.find_builds = lambda extra=None, default_places=True: find(%(builds)r, False)
sys.argv = ["modloader.py", "--no-browser", "--port", %(port)r]
ml.main()
'''

SUITE = r"""
(async () => {
  const out = [], ok = (n, c, d) => out.push([n, !!c, d === undefined ? '' : String(d)]);
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
  for (let i = 0; i < 100 && !(typeof L !== 'undefined' && L.state); i++) await sleep(100);
  ok('the page loaded its state', typeof L !== 'undefined' && L.state);
  if (typeof L === 'undefined' || !L.state) return out;
  const texts = (id) => [...$(id).options].map((o) => o.textContent);
  const pick = async (v) => { $('fi-target').value = v; $('fi-target').onchange(); await sleep(50); };
  await $('btn-fork-install').onclick();
  ok('the dialog opens', $('dlg-forkinstall').open, $('su-msg').textContent);
  ok('this PC is first and picked', $('fi-target').value === 'this-pc' && texts('fi-target').length === 6 && texts('fi-target')[0].startsWith('This PC'), texts('fi-target').join());
  ok('this PC lists its own build only', texts('fi-build').length === 1 && texts('fi-build')[0].startsWith('1.0.1'), texts('fi-build').join());
  ok('Install is on for this PC', !$('fi-go').disabled);
  await pick('linux-x64');
  ok('the Linux copy lists the Linux build', texts('fi-build').length === 1 && texts('fi-build')[0].startsWith('1.0.2'), texts('fi-build').join());
  ok('Install is off there, with the reason', $('fi-go').disabled && $('fi-target-note').textContent.includes('Linux copy'), $('fi-target-note').textContent);
  await pick('this-pc');
  $('fi-build-text').value = __LINUX__; $('fi-dest').value = __DEST__; $('fi-gd').value = __DEST__;
  await $('fi-go').onclick();
  ok('a typed Linux build is refused in plain words', $('fi-msg').textContent.includes('is for Linux (x64)'), $('fi-msg').textContent);
  return out;
})()
"""


def main():
    lp, dbg = free_port(), free_port()
    fails = []
    proc = edge = None
    profile = tempfile.mkdtemp(prefix="hodbt-suite-")
    data = tempfile.mkdtemp(prefix="hodbt-data-")

    def folder(name, program, stamp):
        d = os.path.join(data, name)
        os.makedirs(d)
        with open(os.path.join(d, program), "wb") as f:
            f.write(b"MZ")
        with open(os.path.join(d, "openhod.json"), "w", encoding="utf-8") as f:
            json.dump(stamp, f)
        return d

    game = folder("game", "harmonyrecomp.exe", {"version": "1.0.0"})
    win = folder("win", "harmonyrecomp.exe", {"version": "1.0.1"})
    linux = folder("linux", "harmonyrecomp", {"version": "1.0.2", "platform": "linux-x64"})
    dest = os.path.join(data, "dest")
    launcher = os.path.join(data, "launch_loader.py")
    with open(launcher, "w", encoding="utf-8") as f:
        f.write(LAUNCHER % {"tools": TOOLS, "data": os.path.join(data, "loader_data"), "port": str(lp),
                            "exe": os.path.join(game, "harmonyrecomp.exe"), "builds": [win, linux]})

    def check(c, w):
        print(("ok   " if c else "FAIL ") + w)
        if not c:
            fails.append(w)

    try:
        proc = subprocess.Popen([PY, launcher], cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        base = "http://127.0.0.1:%d" % lp
        page = wait_for(base + "/")
        check(page is not None and b'id="fi-target"' in page, "the page has the Install to list")
        if page is None:
            return 1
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
        ws.call("Page.navigate", url=base + "/")
        time.sleep(2)
        r = ws.call("Runtime.evaluate", expression=SUITE.replace("__LINUX__", json.dumps(linux)).replace("__DEST__", json.dumps(dest)),
                    awaitPromise=True, returnByValue=True, timeout=60000)
        val = r.get("result", {}).get("value")
        if not isinstance(val, list):
            check(False, "the in-page suite gave no result: %s" % str(r)[:400])
        else:
            for name, good, detail in val:
                check(good, name + ("" if good else " (%s)" % detail[:300]))
        check(not os.path.exists(dest), "the refusal wrote nothing")
    finally:
        for p in (edge, proc):
            if p:
                p.terminate()
                try:
                    p.wait(10)
                except Exception:  # noqa: BLE001
                    p.kill()
        shutil.rmtree(profile, ignore_errors=True)
        shutil.rmtree(data, ignore_errors=True)
    print("%s: %d failed" % ("FAIL" if fails else "PASS", len(fails)))
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
