"""Headless Edge suite for two things of the Mod Loader's page (static/loader.js): a plan of game mods while another tab
installs changes of its own (syncHm), and the banner with what the Mod Loader has to tell once (renderLoaderNotes: a
damaged file of its own that was kept, a Play's save put back). Starts the Mod Loader on a spare port with its data in a
temp folder and no game chosen (its own PID, stopped at the end); nothing is installed and no game is started.
  .venv/Scripts/python.exe -I tools/modloader/test_two_tabs_page.py"""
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
from modloader.test_charviewer_page import free_port, wait_for  # noqa: E402

LAUNCHER = '''import os, sys
sys.path.insert(0, %(tools)r)
from modloader import modloader as ml
ml.DATA = %(data)r
os.makedirs(ml.DATA, exist_ok=True)
ml.config = lambda: {}
ml.WAIT_NOTE = os.path.join(ml.DATA, "start_wait.json")   # (computed at import from the real DATA: wait_left_over)
ml.ONLINE.data_dir = ml.DATA                              # (restore_when_closed's backup and settings)
with open(os.path.join(ml.DATA, "mods.json"), "wb") as f:   # (damaged: the first note)
    f.write(b"{")
ml._load("mods.json", [])
sys.argv = ["modloader.py", "--no-browser", "--port", %(port)r]
ml.main()
'''

SUITE = r"""
(async () => {
  const out = [], ok = (n, c, d) => out.push([n, !!c, d === undefined ? '' : JSON.stringify(d)]);
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
  for (let i = 0; i < 100 && !(typeof L !== 'undefined' && L.state); i++) await sleep(100);
  ok('the page loaded its state', typeof L !== 'undefined' && L.state);
  if (typeof L === 'undefined' || !L.state) return out;
  const realApi = api;
  try {
    // ---- the notes' banner
    const b = $('ln-banner'), shown = () => !b.classList.contains('hidden') && b.getBoundingClientRect().height > 0;
    const items = () => [...b.querySelectorAll('li')].map((e) => e.textContent);
    ok('a damaged file: the banner says so, with no game chosen too', !L.state.configured && shown() && items().length === 1 && /mods\.json was damaged/.test(items()[0]), items());
    await refresh(true);
    ok('it stays while the page looks again', shown() && items().length === 1, items());
    $('ln-ok').click();
    ok('OK hides it', !shown());
    await refresh(true);
    ok('and it stays hidden', !shown(), items());
    const NEW = 'the save was put back <b>as before</b>';
    api = async (path, ...a) => { const r = await realApi(path, ...a); if (String(path).startsWith('/api/state')) r.loader_notes = r.loader_notes.concat([NEW]); return r; };
    await refresh(true);
    ok('a new note: it shows again, with that one only, as plain text', shown() && items().length === 1 && items()[0] === NEW, items());
    $('ln-ok').click();
    await refresh(true);
    ok('OK again: hidden', !shown(), items());
  } catch (e) { ok('the banner: no exception', false, String(e && e.stack || e)); } finally { api = realApi; }
  try {
    // ---- a plan while another tab installs (all in one go: the page's own look every few seconds can't come between)
    const M = (id, enabled, chosen) => ({ id, title: id, enabled, chosen: chosen || {} });
    const stored = (...ms) => { L.state.hodmods = ms; syncHm(); };
    const fresh = (...ms) => { L.hm = L.hmBase = L.hmView = null; stored(...ms); };
    const kinds = () => hmChanges().map((c) => c.kind + (c.id ? ':' + c.id : '')).join();
    fresh(M('a', false), M('b', true, { size: '32' }), M('c', true));
    ok('no plan: no change', kinds() === '', kinds());
    stored(M('c', true), M('b', false), M('a', true));
    ok('no plan, another tab changed all: taken as it is', kinds() === '' && same(L.hm.order, ['c', 'b', 'a']) && L.hm.on.a && !L.hm.on.b, L.hm);

    fresh(M('a', false), M('b', true, { size: '32' }), M('c', true));
    L.hm.on.a = true;
    stored(M('a', false), M('b', false, { size: '32' }), M('c', true));
    ok('A planned on, B turned off elsewhere: only A is a change', kinds() === 'hm-on:a' && same(hmPayload().changes, { a: { enabled: true } }), hmPayload());
    stored(M('c', true), M('a', false), M('b', false, { size: '32' }));
    ok('… then another order made elsewhere: it is taken, not a change', kinds() === 'hm-on:a' && same(hmPayload().order, ['c', 'a', 'b']), [kinds(), hmPayload()]);
    stored(M('c', true), M('new', true), M('a', false), M('b', false, { size: '32' }));
    ok('… then a mod added elsewhere: where it is there', kinds() === 'hm-on:a' && same(hmPayload().order, ['c', 'new', 'a', 'b']) && L.hm.on.new, [kinds(), hmPayload()]);
    stored(M('new', true), M('a', false), M('b', false, { size: '32' }));
    ok('… then one deleted elsewhere: gone from the plan', kinds() === 'hm-on:a' && same(hmPayload().order, ['new', 'a', 'b']), [kinds(), hmPayload()]);
    stored(M('new', true), M('a', true), M('b', false, { size: '32' }));
    ok('… then A turned on elsewhere too: nothing is left to install', kinds() === '', kinds());

    fresh(M('a', true), M('b', true, { size: '32' }), M('c', true));
    L.hm.order = ['c', 'a', 'b'];
    stored(M('b', true, { size: '64' }), M('a', true), M('c', false));
    ok('an order planned here, another made elsewhere: this one stays, the rest is taken', same(hmPayload().order, ['c', 'a', 'b']) && kinds() === 'hm-order' && same(hmPayload().changes, {}) && L.hm.opts.b.size === '64' && !L.hm.on.c, [kinds(), hmPayload()]);

    fresh(M('a', true, { x: '1' }), M('b', true, { size: '32' }));
    L.hm.opts.a = { x: '2' };
    stored(M('a', true, { x: '1' }), M('b', true, { size: '64' }));
    ok('an option planned here, another mod\'s changed elsewhere: only this one is a change', kinds() === 'hm-opts:a' && same(hmPayload().changes, { a: { options: { x: '2' } } }) && L.hm.opts.b.size === '64', [kinds(), hmPayload()]);

    // ---- a mod turned on brings the mods it needs, and those they need (T-tools-small-gaps-1225)
    const N = (id, enabled, ...requires) => ({ ...M(id, enabled), status: 'compatible', requires });
    const on = () => hmOnIds().join(), realChanged = hmChanged;
    hmChanged = () => {};   // (made-up mods: not drawn)
    fresh(N('x', true), N('d', false), N('b', false, 'c'), N('c', false, 'd'), N('a', false, 'b'));
    hmSet('a', true);
    ok('A needs B needs C needs D: all are planned on, each under the one that needs it', on() === 'x,a,b,c,d', on());
    ok('… and the line names them all', ['a', 'b', 'c', 'd'].every((t) => $('status').textContent.split(/ and | will/).includes(t)), $('status').textContent);
    fresh(N('a', false, 'b', 'c'), N('b', false), N('c', false, 'b'));
    hmSet('a', true);
    ok('B is needed by A and by C: under both', on() === 'a,c,b', on());
    fresh(N('a', false, 'b'), N('b', false, 'a'));
    hmSet('a', true);
    ok('two that need each other: no endless loop', on() === 'a,b', on());
    fresh(N('a', false, 'b'), { ...N('b', false, 'c'), status: 'incompatible' }, N('c', false));
    hmSet('a', true);
    ok('one that can\'t be on is not planned, nor what it needs', on() === 'a', on());
    hmChanged = realChanged;
  } catch (e) { ok('the plan: no exception', false, String(e && e.stack || e)); }
  return out;
})()
"""


def main():
    lp, dbg = free_port(), free_port()
    fails = []
    proc = edge = ws = None
    profile = tempfile.mkdtemp(prefix="hodtabs-suite-")
    data = tempfile.mkdtemp(prefix="hodtabs-data-")
    launcher = os.path.join(data, "launch_loader.py")
    with open(launcher, "w", encoding="utf-8") as f:
        f.write(LAUNCHER % {"tools": TOOLS, "data": os.path.join(data, "loader_data"), "port": str(lp)})

    def check(c, w):
        print(("ok   " if c else "FAIL ") + w)
        if not c:
            fails.append(w)
    try:
        proc = subprocess.Popen([sys.executable, "-I", launcher], cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        base = "http://127.0.0.1:%d" % lp
        page = wait_for(base + "/")
        check(page is not None and b'id="ln-banner"' in page, "the page has the notes' banner")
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
        r = ws.call("Runtime.evaluate", expression=SUITE, awaitPromise=True, returnByValue=True, timeout=60000)
        val = r.get("result", {}).get("value")
        if not isinstance(val, list):
            check(False, "the in-page suite gave no result: %s" % str(r)[:400])
        else:
            for name, good, detail in val:
                check(good, name + ("" if good else " (%s)" % detail[:300]))
    finally:
        try:   # (Edge may go on in another process than the one started here: asked to close itself first)
            if ws:
                ws.call("Browser.close")
                edge.wait(5)
        except Exception:  # noqa: BLE001
            pass
        for p in (edge, proc):
            if p:
                p.terminate()
                try:
                    p.wait(10)
                except Exception:  # noqa: BLE001
                    p.kill()
        for d in (profile, data):   # (Edge's helpers let go of their files a moment later)
            for _ in range(40):
                shutil.rmtree(d, ignore_errors=True)
                if not os.path.exists(d):
                    break
                time.sleep(0.25)
    print("%s: %d failed" % ("FAIL" if fails else "PASS", len(fails)))
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
