"""The Mod Loader's page for chapters whose enemies are built on this PC (hodlib/levelmodules.py): what the card says, Build
enemies, an enemy whose code was left out, and that nothing goes into the plan before. The server's
answers are stand-ins; no game, no build.

  .venv/Scripts/python.exe -I tools/modloader/test_build_enemies_page.py"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
sys.path.insert(0, TOOLS)
sys.path.insert(0, os.path.join(os.path.dirname(TOOLS), "tools"))
from cdpshot import WS, EDGE  # noqa: E402
from modloader import modloader as ml  # noqa: E402
from modloader.test_charviewer_page import free_port, wait_for  # noqa: E402

FAILS = []

SUITE = r"""
(async () => {
  const out = [], ok = (n, c, d) => out.push([n, !!c, d === undefined ? '' : String(d)]);
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
  for (let i = 0; i < 100 && !(typeof L !== 'undefined' && L.state); i++) await sleep(100);
  const asked = [], calls = [], opened = [];
  let yes = true, steps = [];
  window.confirm = (t) => { asked.push(t); return yes; };
  window.open = (u) => { opened.push(u); return {}; };
  const evil = '<img id="em-evil" src=x>';
  const base = (more) => Object.assign({ id: 'c1', title: 'Cave', ok: true, exists: true, enemy_modules: {}, path: 'x' }, more);
  let mods = [];
  window.refresh = async () => { L.state.mods = mods; };
  window.render = () => {};
  window.api = async (path, body) => {
    calls.push([path, JSON.stringify(body)]);
    if (path === '/api/chapter/build_enemies') { const s = steps.shift(); if (s.error) throw new Error(s.error); return s; }
    return {};
  };
  L.base = {}; L.plan = [];
  Object.assign(L.state, { configured: true, max_packages: 99, enemy_modules: { profile: 'hodfork', any_address: true } });
  const st = (o) => Object.assign({ id: 'c1', running: false, log: [], failed: '', built: [], seconds: 1 }, o);
  const put = async (m) => { mods = L.state.mods = [m]; L.plan = []; asked.length = calls.length = opened.length = 0; await putInPlan(m); return L.plan.length; };

  const box = document.createElement('div'); document.body.append(box);
  box.innerHTML = emNote(base({ to_build: { names: ['Bat', evil], cannot: '' }, ignored_dlls: 2 }));
  ok('the card: its enemies and the button', box.textContent.includes('Bat') && box.querySelector('[data-embuild="c1"]'));
  ok('names from the file are no markup', !document.getElementById('em-evil'));
  ok('the DLLs ignored are said', box.textContent.includes('2 enemy DLLs in the file were ignored: enemies are built on your own PC'), box.textContent);
  box.innerHTML = emNote(base({ to_build: { names: ['Bat'], cannot: 'Bat: ' + evil } }));
  ok('one that can\'t be made here: why, no button', box.textContent.startsWith("Can't be installed here: Bat:") && box.textContent.includes('Bat: <img') && !box.querySelector('button'), box.textContent);
  box.innerHTML = emNote(base({}));
  ok('nothing for a chapter without such enemies', !box.textContent.trim());
  box.remove();

  const need = base({ to_build: { names: ['Bat'], cannot: '' } });
  yes = false;
  ok('No to the build: not in the plan, nothing started', !await put(need) && !calls.length && asked.length === 1, JSON.stringify(calls));
  yes = true;
  steps = [st({ running: true, log: ['Bat: building'] }), st({ failed: 'the compiler stopped' })];
  ok('a build that fails: not in the plan, and why', !await put(need) && $('status').textContent.includes('the compiler stopped'), $('status').textContent);
  steps = [{ error: 'enemies are being built already: wait for them' }];
  ok('one running already: said', !await put(need) && $('status').textContent.includes('already'), $('status').textContent);
  steps = [st({ running: true }), st({ built: ['DLL_BatCV'] })];
  window.refresh = async () => { L.state.mods = mods = [base({ enemy_modules: { hodfork: [{ name: 'DLL_BatCV', image_base: '0x86000000', layout: 3, relocatable: true }] } })]; };
  L.state.enemy_modules.any_layout = 3;
  ok('built: planned in', await put(need) === 1, $('status').textContent);
  ok('started once for this chapter', calls.filter((c) => c[1] === '{"id":"c1"}').length === 1, JSON.stringify(calls));
  window.refresh = async () => { L.state.mods = mods; };
  const left = base({ to_build: { names: ['Spitter', 'Bat'], cannot: 'Spitter: its code was left out' } });
  ok('code left out of the file: said, never asked, not in the plan', !await put(left) && !asked.length && !calls.length && !opened.length &&
     $('status').textContent.includes('its code was left out'), $('status').textContent);
  ok('a list with it says the same', emRefusal(left) === 'Spitter: its code was left out', emRefusal(left));
  // ---- Start while a chapter's enemies aren't built
  const cave = (more) => Object.assign({ id: 'c1', title: 'Cave', chapter: 12, package: 5, folder: 'HoDMod_05', kind: 'mod', why: 'no module', build: { names: ['Bat'], cannot: '' } }, more);
  const mine = { id: '', title: 'Mine ' + evil, chapter: 13, package: 7, folder: 'HoDEditor_07', kind: 'editor', why: 'no module', build: null };
  const started = { launch: { time: 1, state: 'starting', msg: 'starting the game' } };
  const bodyOf = (p) => calls.filter((c) => c[0] === p).map((c) => c[1]).join();
  let answers = [], installFails = '';
  L.state.game_running = false; L.hmBase = L.hm = { order: [], on: {}, opts: {} };
  window.hmPendingAsk = () => false; window.soundAsk = window.timeAsk = async () => null; window.planKey = () => 'k';
  window.api = async (path, body) => {
    calls.push([path, JSON.stringify(body)]);
    if (path === '/api/launch') return answers.shift();
    if (path === '/api/chapter/build_enemies') return steps.shift();
    if (path === '/api/install' && installFails) throw new Error(installFails);
    return { result: {} };
  };
  const shown = () => ['ne-build', 'ne-without'].filter((id) => !$(id).classList.contains('hidden')).join();
  // press Start; at each dialog: look at it, then press a button (or close it)
  const start = async (a, ...presses) => {
    answers = a; calls.length = 0; opened.length = 0; const seen = [];
    const run = $('btn-play').onclick();
    for (const p of presses) {
      for (let i = 0; i < 100 && !$('dlg-needs').open; i++) await sleep(20);
      seen.push([shown(), $('dlg-needs').textContent.replace(/\s+/g, ' ')]);
      if (p) $(p).click(); else $('dlg-needs').close();
      await sleep(30);
    }
    await run; return seen;
  };
  mods = L.state.mods = [base({})];
  let seen = await start([started]);
  ok('Start with nothing unbuilt asks nothing', !$('dlg-needs').open && calls.map((c) => c[0]).join() === '/api/launch' && bodyOf('/api/launch') === '{"ask":true}', JSON.stringify(calls));
  steps = [st({ built: ['x'] })];
  seen = await start([{ needs_enemies: [cave()] }, started], 'ne-build');
  ok('one to build: both ways offered', seen[0][0] === 'ne-build,ne-without' && seen[0][1].includes('Cave (chapter 12): builds Bat'), seen[0]);
  ok('Build and start: built, put in again at its chapter, started', calls.map((c) => c[0]).join() === '/api/launch,/api/chapter/build_enemies,/api/install,/api/launch' &&
     bodyOf('/api/install') === '{"id":"c1","chapter":12}' && $('status').textContent.includes('starting the game'), JSON.stringify(calls));
  seen = await start([{ needs_enemies: [cave({ build: { names: [], cannot: '' } })] }, started], 'ne-build');
  ok('built already, the installed copy is old: only put in again', !bodyOf('/api/chapter/build_enemies') && bodyOf('/api/install') !== '', JSON.stringify(calls));
  seen = await start([{ needs_enemies: [cave()] }, started], 'ne-without');
  ok('Start without: taken out, started, and said', calls.map((c) => c[0]).join() === '/api/launch,/api/uninstall,/api/launch' && bodyOf('/api/uninstall').includes('"package":5') &&
     $('status').textContent.includes('Cave is out of the game (still in your list)') && seen[0][1].includes('stays in your list') && seen[0][1].includes('everyone needs the same chapters'), $('status').textContent);
  seen = await start([{ needs_enemies: [cave({ build: { names: ['Bat'], cannot: 'Bat: OpenHoD can\'t use it' } })] }], null);
  ok('one that can\'t be built is never offered the build, and why', seen[0][0] === 'ne-without' && seen[0][1].includes('OpenHoD can\'t use it'), seen[0]);
  ok('closing the question starts and changes nothing', calls.length === 1 && $('status').textContent === 'The game was not started', JSON.stringify(calls));
  steps = [st({ built: ['x'] })];
  seen = await start([{ needs_enemies: [cave(), mine] }, started], 'ne-build');
  ok('two, one of them not to be built: said before, taken out, the other built', seen[0][1].includes('leaves out Mine') && bodyOf('/api/uninstall_editor').includes('HoDEditor_07') && bodyOf('/api/install').includes('c1'), JSON.stringify(calls));
  ok('a chapter\'s name is no markup here', !document.getElementById('em-evil'));
  steps = [st({ failed: 'the compiler stopped' })];
  seen = await start([{ needs_enemies: [cave()] }, { needs_enemies: [cave()] }], 'ne-build', 'ne-cancel');
  ok('a build that fails: asked again, with the reason and without the build', seen[1][0] === 'ne-without' && seen[1][1].includes('the compiler stopped') && !bodyOf('/api/install'), seen[1]);
  installFails = 'its file is damaged';
  steps = [st({ built: ['x'] })];
  seen = await start([{ needs_enemies: [cave()] }, { needs_enemies: [cave()] }], 'ne-build', 'ne-cancel');
  ok('one that can\'t be put in again: the same', seen[1][0] === 'ne-without' && seen[1][1].includes('its file is damaged'), seen[1]);
  window.refresh = async () => { L.state.mods = mods; };
  ok('a plain chapter asks nothing', await put(base({})) === 1 && !asked.length, asked);
  return out;
})()
"""


def check(ok, what):
    print("%s %s" % ("ok  " if ok else "FAIL", what))
    if not ok:
        FAILS.append(what)


def main():
    tmp = tempfile.mkdtemp(prefix="hodbe-data-")
    ml.DATA = os.path.join(tmp, "loader_data")
    os.makedirs(ml.DATA)
    ml.WAIT_NOTE, ml.ONLINE.data_dir = os.path.join(ml.DATA, "start_wait.json"), ml.DATA
    ml.game_running = lambda *a: False
    lp, dbg = free_port(), free_port()
    profile, edge = tempfile.mkdtemp(prefix="hodbe-suite-"), None
    sys.argv = ["modloader.py", "--no-browser", "--port", str(lp)]
    threading.Thread(target=ml.main, daemon=True).start()
    try:
        base = "http://127.0.0.1:%d" % lp
        if wait_for(base + "/") is None:
            check(False, "the page is served")
            return 1
        edge = subprocess.Popen([next(b for b in EDGE if os.path.isfile(b)), "--headless=new", "--disable-gpu",
                                 "--remote-debugging-port=%d" % dbg, "--user-data-dir=" + profile, "about:blank"],
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        target = None
        for _ in range(150):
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
        r = ws.call("Runtime.evaluate", expression=SUITE, awaitPromise=True, returnByValue=True, timeout=90000)
        val = r.get("result", {}).get("value")
        if not isinstance(val, list):
            check(False, "the in-page suite gave no result: %s" % str(r)[:500])
        for name, good, detail in val if isinstance(val, list) else ():
            check(good, name + ("" if good else " (%s)" % detail[:300]))
    finally:
        if edge:
            edge.terminate()
            try:
                edge.wait(10)
            except Exception:  # noqa: BLE001
                edge.kill()
        shutil.rmtree(profile, ignore_errors=True)
        shutil.rmtree(tmp, ignore_errors=True)
    print("%s: %d failed" % ("FAIL" if FAILS else "PASS", len(FAILS)))
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
