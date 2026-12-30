"""Headless Edge suite for "game mods must match" on the Mod Loader's pages (docs/research/F7_ONLINE.md 5.1): the Online
window names the mods everyone needs, offers Match after a host refused this PC, and says what Match changed or can't.
Own PID on a spare port, data in a temp folder, the online answers faked. --shots DIR also saves pictures.
  .venv/Scripts/python.exe -I tools/modloader/test_modmatch_page.py"""
import base64
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
ROOT = os.path.dirname(TOOLS)
sys.path.insert(0, os.path.join(ROOT, "tools"))
sys.path.insert(0, TOOLS)
from cdpshot import WS, EDGE  # noqa: E402
from modloader.test_charviewer_page import free_port, wait_for  # noqa: E402
from modloader.test_gamesettings_page import LAUNCHER  # noqa: E402

FAKE = r"""(() => { const real = window.fetch; window.MM = { game: null, matched: null, asked: 0 };
  window.fetch = async (u, o) => { const p = String(u).split('?')[0];
    if (!p.startsWith('/api/forkonline/')) return real(u, o);
    if (p === '/api/forkonline/match') { MM.asked++; MM.matched = MM.next; }
    return new Response(JSON.stringify({ fork: true, settings: { name: 'Me', port: 47661 }, games: MM.game ? { 1: MM.game } : {}, matched: MM.matched }),
      { status: 200, headers: { 'Content-Type': 'application/json' } }); }; })()"""
OPEN = r"""(async () => { for (let i = 0; i < 100 && !(typeof L !== 'undefined' && L.state); i++) await new Promise((r) => setTimeout(r, 100));
  const T = (id) => { const e = document.getElementById(id); return e.classList.contains('hidden') ? '' : e.innerText; };
  window.T = T; MM.mods = (list) => { L.state.hodmods = list; };
  MM.mods([{ title: 'Harder <b>Bats</b>', enabled: true, match: { must: true } }, { title: 'Off One', enabled: false, match: { must: true } }, { title: 'Richter', enabled: true, match: { must: false } }]);
  await document.getElementById('btn-online').onclick(); return [T('fo-rules'), T('fo-differ')]; })()"""
REFUSED = r"""(async () => { MM.game = { connected: true, choice: { mode: 'ip-join' }, mods_differ: true, refused: '', notices: [],
    online: { mode: 'ip-join', state: 'failed', error: 'Your game mods are not the same as the host\'s.', members: [] } };   // (as startup.cpp StateLine says it)
  await new Promise((r) => setTimeout(r, 2500)); return [T('fo-differ'), T('fo-msg')]; })()"""
MATCH = r"""(async () => { MM.next = %s; MM.matched = null; document.getElementById('fo-match-mods').click();
  await new Promise((r) => setTimeout(r, 1500)); return [T('fo-differ'), MM.asked]; })()"""
MARKS = r"""(() => { document.getElementById('dlg-forkonline').close();
  return [matchText({ must: true, why: ['enemies'] }), matchText({ must: false, why: [] })].map(String); })()"""


def main():
    shots = sys.argv[sys.argv.index("--shots") + 1] if "--shots" in sys.argv else ""
    fails, proc, edge = [], None, None
    lp, dbg = free_port(), free_port()
    profile, data = tempfile.mkdtemp(prefix="modmatch-edge-"), tempfile.mkdtemp(prefix="modmatch-data-")
    launcher = os.path.join(data, "launch_loader.py")
    with open(launcher, "w", encoding="utf-8") as f:
        f.write(LAUNCHER % {"tools": TOOLS, "data": os.path.join(data, "loader_data"), "port": str(lp)})

    def check(c, w):
        print(("ok   " if c else "FAIL ") + w)
        if not c:
            fails.append(w)
    try:
        proc = subprocess.Popen([sys.executable, launcher], cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        base = "http://127.0.0.1:%d" % lp
        if wait_for(base + "/") is None:
            check(False, "the Mod Loader starts")
            return 1
        edge = subprocess.Popen([next(b for b in EDGE if os.path.isfile(b)), "--headless=new", "--disable-gpu",
                                 "--remote-debugging-port=%d" % dbg, "--user-data-dir=" + profile, "--window-size=1400,1000", "about:blank"],
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        tabs = json.loads(wait_for("http://127.0.0.1:%d/json/list" % dbg) or b"[]")
        ws = WS(next(t for t in tabs if t.get("type") == "page")["webSocketDebuggerUrl"])
        ws.call("Page.enable")
        ws.call("Page.addScriptToEvaluateOnNewDocument", source=FAKE)
        ws.call("Page.navigate", url=base + "/")
        time.sleep(2)

        def run(js, shot=""):
            r = ws.call("Runtime.evaluate", expression=js, awaitPromise=True, returnByValue=True)
            if shots and shot:
                png = ws.call("Page.captureScreenshot", format="png")["data"]
                with open(os.path.join(shots, shot + ".png"), "wb") as f:
                    f.write(base64.b64decode(png))
            v = (r.get("result") or {}).get("value")
            return v if isinstance(v, list) else [str(r)[:600]] * 2
        rules, differ = run(OPEN, "1_open")
        check("Harder <b>Bats</b>" in rules and "Off One" not in rules and "Richter" not in rules, "the mods everyone needs are named, as plain text: " + rules)
        check(not differ, "nothing about a difference before one: " + differ)
        differ, msg = run(REFUSED, "2_refused")
        check("not the host's" in differ and "Set my game mods" in differ, "a refused player gets the Match button: " + differ)
        check("not the same as the host" in msg, "and the host's reason: " + msg)
        differ, n = run(MATCH % json.dumps({"on": ["Survival"], "off": ["Harder Bats"], "set": ["Shapes"], "cant": []}), "3_matched")
        check(n == 1 and all(x in differ for x in ("Turned on: Survival", "Settings changed: Shapes", "Turned off: Harder Bats", "match the host's now")), "Match says what it changed: " + differ)
        run("(async () => { MM.matched = null; await document.getElementById('fo-close').onclick(); return []; })()")
        run("(async () => { location.reload(); return []; })()")
        time.sleep(3)
        run(OPEN)
        run(REFUSED)
        differ, n = run(MATCH % json.dumps({"on": [], "off": [], "set": [], "cant": [{"title": "Big Mod", "why": "you don't have it"}]}), "4_cant")
        check("Big Mod: you don't have it" in differ and "can't join this host" in differ, "a mod that is not here is named: " + differ)
        must, free = run(MARKS, "5_marks")
        check(must != free and must, "the mod list marks both kinds: %s | %s" % (must, free))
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
