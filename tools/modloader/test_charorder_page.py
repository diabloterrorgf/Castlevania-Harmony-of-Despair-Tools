"""Headless Edge suite for the OpenHoD character select order page (T-recomp-fork-uuid-char-order-ui;
OPENHOD_UUID_CONTENT.md 4a.7): Settings > Character order... lists the base game's characters then the mods' (a hidden
one left out), Up/Down store the order through /api/charorder, a reload shows it kept, Reset clears it; the entry sits
in the OpenHoD-only block of Settings. The start's write of hodmods\\characters.json is test_fork_identity_start.py.
Own PID on a spare port; loader data and the "game" in a temp folder (never the real ones).

  py -3 -I tools/modloader/test_charorder_page.py        (or the .venv python, as the other page suites)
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

MOD_A = "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa"
MOD_B = "bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb"
HIDDEN = "cccccccc-cccc-4ccc-8ccc-cccccccccccc"

LAUNCHER = '''import os, sys, types
sys.path.insert(0, %(tools)r)
from modloader import modloader as ml
ml.DATA = %(data)r
os.makedirs(ml.DATA, exist_ok=True)
ml.config = lambda: {"exe": %(exe)r}
ml.WAIT_NOTE = os.path.join(ml.DATA, "start_wait.json")   # (computed at import from the real DATA: wait_left_over)
ml.ONLINE.data_dir = ml.DATA                              # (restore_when_closed's backup and settings)
ml.game_running = lambda: False
chars = [{"uuid": %(a)r, "name": "Alpha"}, {"uuid": %(b)r, "name": "Beta"}, {"uuid": %(h)r, "name": "Hid", "hidden": True}]
ml.HODMODS.list = lambda cfg: [{"enabled": True, "status": "compatible", "check": {"plan": {"seats": {}}},
                                "patch": types.SimpleNamespace(m={"characters": chars})}]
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
  const names = () => [...document.querySelectorAll('#co-list li .co-name')].map((e) => e.textContent);
  const press = async (name, cls) => {
    const li = [...document.querySelectorAll('#co-list li')].find((x) => x.querySelector('.co-name').textContent === name);
    li.querySelector(cls).click(); await sleep(500);
  };
  const MODE = '__MODE__';
  if (MODE === 'first') {
    ok('the entry is inside the OpenHoD-only block', !!document.querySelector('#su-fork #btn-char-order'));
    $('btn-char-order').onclick(); await sleep(600);
    ok('the dialog opens', $('dlg-charorder').open);
    const n = names();
    ok('base game first, then the mods (hidden left out)', n.join() === 'Soma Cruz,Alucard,Jonathan Morris,Julius Belmont,Richter Belmont,Shanoa,Charlotte Aulin,Yoko Belnades,Maria Renard,Simon Belmont,Getsu Fuma,Alpha,Beta', n.join());
    ok('the first row cannot go up, the last cannot go down', document.querySelector('#co-list li .co-up').disabled && [...document.querySelectorAll('#co-list li')].pop().querySelector('.co-down').disabled);
    await press('Beta', '.co-up'); await press('Beta', '.co-up');
    await press('Soma Cruz', '.co-down');
    const m = names();
    ok('Up/Down reorder the list', m.slice(0, 3).join() === 'Alucard,Soma Cruz,Jonathan Morris' && m.indexOf('Beta') === 10 && m.length === 13, m.join());
    return out;
  }
  if (MODE === 'second') {
    $('btn-char-order').onclick(); await sleep(600);
    const m = names();
    ok('after a reload the order is kept', m.slice(0, 3).join() === 'Alucard,Soma Cruz,Jonathan Morris' && m.indexOf('Beta') === 10, m.join());
    $('co-reset').click(); await sleep(500);
    const n = names();
    ok('Reset puts the default order back', n[0] === 'Soma Cruz' && n[11] === 'Alpha' && n[12] === 'Beta', n.join());
    return out;
  }
  $('btn-char-order').onclick(); await sleep(600);
  const n = names();
  ok('after Reset and a reload the default order shows', n[0] === 'Soma Cruz' && n[12] === 'Beta', n.join());
  return out;
})()
"""


def main():
    lp, dbg = free_port(), free_port()
    fails = []
    proc = edge = None
    profile = tempfile.mkdtemp(prefix="hodco-suite-")
    data = tempfile.mkdtemp(prefix="hodco-data-")
    game = os.path.join(data, "game")
    os.makedirs(game)
    open(os.path.join(game, "harmonyrecomp.exe"), "wb").write(b"MZ")
    open(os.path.join(game, "openhod.json"), "w").write("{}")   # (the OpenHoD stamp: is_fork)
    store = os.path.join(data, "loader_data", "char_order.json")
    launcher = os.path.join(data, "launch_loader.py")
    with open(launcher, "w", encoding="utf-8") as f:
        f.write(LAUNCHER % {"tools": TOOLS, "data": os.path.join(data, "loader_data"), "port": str(lp),
                            "exe": os.path.join(game, "harmonyrecomp.exe"), "a": MOD_A, "b": MOD_B, "h": HIDDEN})

    def check(c, w):
        print(("ok   " if c else "FAIL ") + w)
        if not c:
            fails.append(w)

    def run(ws, mode):
        r = ws.call("Runtime.evaluate", expression=SUITE.replace("__MODE__", mode), awaitPromise=True,
                    returnByValue=True, timeout=60000)
        val = r.get("result", {}).get("value")
        if not isinstance(val, list):
            check(False, "the in-page suite gave no result: %s" % str(r)[:400])
            return
        for name, good, detail in val:
            check(good, name + ("" if good else " (%s)" % detail[:300]))

    try:
        proc = subprocess.Popen([PY, launcher], cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        base = "http://127.0.0.1:%d" % lp
        page = wait_for(base + "/")
        check(page is not None and b'id="btn-char-order"' in page, "the page has the Character order button")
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
        run(ws, "first")
        stored = json.load(open(store, encoding="utf-8")).get("order") if os.path.isfile(store) else None
        check(isinstance(stored, list) and len(stored) == 13 and stored[-1] == MOD_A, "the order is stored in loader_data/char_order.json")
        ws.call("Page.navigate", url=base + "/")   # (the reload)
        time.sleep(2)
        run(ws, "second")
        check(json.load(open(store, encoding="utf-8")).get("order") == [], "Reset stores an empty order")
        ws.call("Page.navigate", url=base + "/")
        time.sleep(2)
        run(ws, "third")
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
