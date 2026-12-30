"""Headless Edge suite for Start with game-mod changes not installed yet (T-modloader-options-need-install; mod
author's notes 2026-12-12: "Mod options need Install, silently"). Starts the Mod Loader on a spare port with its data in
a temp folder (its own PID, stopped at the end) and checks, in the page, with the page's `api` and `runInstall` replaced
by fakes (nothing is installed and no game is started):
  - no pending change: Start asks nothing and starts (/api/launch)
  - a changed gear option: Start asks, naming the mod and that the option takes effect only after Install;
    Cancel starts as last installed; OK installs first and then starts; an Install that stops means no start
  - a mod turned off: asked too
  - an installed package whose header is missing or damaged: Start asks, OK puts it right and then starts; Cancel, or one that can't be
    put right, means no start
And Import a save with the Android app's zip: what is in it is said and asked first, of two players one is picked; Cancel changes nothing.
  .venv/Scripts/python.exe -I tools/modloader/test_start_pending_page.py"""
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
ml.config = lambda: {}
ml.game_running = lambda: False   # (another game on this PC, a test's, is none of this page's)
ml.setup_view = lambda: {"found": [], "looking": False, "why": ""}   # (no search for OpenHoD on this PC: while it looks, the page asks again and again)
ml.WAIT_NOTE = os.path.join(ml.DATA, "start_wait.json")   # (computed at import from the real DATA: wait_left_over)
ml.ONLINE.data_dir = ml.DATA                              # (restore_when_closed's backup and settings)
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
  L.state.game_running = false;
  const calls = [];
  let asked = null, answer = false, installOk = true;
  window.confirm = (t) => { asked = t; return answer; };
  api = async (path) => { calls.push(path); if (path === '/api/launch') return { launch: { time: 1, state: 'started', msg: 'fake start' } }; return {}; };
  runInstall = async () => { calls.push('install'); if (installOk) { L.hmBase = JSON.parse(JSON.stringify(L.hm)); } return { ok: installOk }; };
  refresh = async () => {};
  await sleep(1500);   // (the first window's search asks for the state again: an answer still on its way would replace the made-up mods)
  soundAsk = async () => null; timeAsk = async () => null;
  const press = async () => { calls.length = 0; asked = null; $('btn-play').click(); for (let i = 0; i < 30; i++) { await sleep(100); if (!$('btn-play').disabled) break; } await sleep(200); };
  const base = { order: ['supermode'], on: { supermode: true }, opts: { supermode: { level: 'hard' } } };
  L.hm = JSON.parse(JSON.stringify(base)); L.hmBase = JSON.parse(JSON.stringify(base));
  await press();
  ok('no pending change: Start asks nothing and starts', asked === null && calls.join() === '/api/launch', calls.join() + ' / ' + asked);
  L.hm.opts.supermode = { level: 'off' };
  answer = false;
  await press();
  ok('a changed option: Start asks, naming the mod and the option rule', asked && /supermode/.test(asked) && /not installed yet/.test(asked) && /option takes effect only after Install/.test(asked), asked);
  ok('Cancel: starts as last installed, no Install', calls.join() === '/api/launch', calls.join());
  answer = true; installOk = false;
  await press();
  ok('OK with an Install that stops: no start', calls.join() === 'install', calls.join());
  installOk = true;
  await press();
  ok('OK: installs first, then starts', calls.join() === 'install,/api/launch', calls.join());
  await press();
  ok('after the Install nothing is pending: no question', asked === null && calls.join() === '/api/launch', calls.join() + ' / ' + asked);
  L.hm.on.supermode = false; answer = false;
  await press();
  ok('a mod turned off and not installed: asked too (no option wording)', asked && /supermode/.test(asked) && !/option takes effect/.test(asked), asked);
  L.hm = JSON.parse(JSON.stringify(base)); L.hmBase = JSON.parse(JSON.stringify(base));
  L.state.bad_headers = [{ name: 'HoDMod_24', title: 'Cave' }];
  answer = false;
  await press();
  ok('a damaged header: Start asks, naming the chapter', asked && /Cave/.test(asked) && /missing or damaged/.test(asked), asked);
  ok('Cancel: nothing is changed and the game is not started', calls.join() === '', calls.join());
  const plain = api;
  api = async (path) => (path === '/api/headers/fix' ? (calls.push(path), { result: { fixed: [], problems: ['Cave: the disk is full'] } }) : plain(path));
  answer = true;
  await press();
  ok('one that can not be put right: no start, and why', calls.join() === '/api/headers/fix' && /the disk is full/.test($('status').textContent), calls.join() + ' / ' + $('status').textContent);
  api = async (path) => (path === '/api/headers/fix' ? (calls.push(path), L.state.bad_headers = [], { result: { fixed: ['Cave'], problems: [] } }) : plain(path));
  await press();
  ok('OK: put right, then started', calls.join() === '/api/headers/fix,/api/launch', calls.join());
  await press();
  ok('and nothing is asked any more', asked === null && calls.join() === '/api/launch', calls.join() + ' / ' + asked);
  // Import a save: the zip of the Android app
  const bodies = [];
  const zip = { phone: true, saves: [{ xuid: 'B13EBABEBABEBABE', text: 'last saved 2026-12-28 12:00', lines: ['it keeps 3 things of mods or levels this PC does not know'] }],
    stores: [{ xuid: 'B13EBABEBABEBABE', name: 'Shield Rod' }], about: ['Not brought in: 1 level (My Cave): add it here.'] };
  let shown = zip;
  api = async (path, body) => {
    calls.push(path); bodies.push(body);
    if (path === '/api/browse') return { path: 'C:/from phone.zip' };
    if (path === '/api/saves/look') return shown;
    if (path === '/api/saves/import_phone') return { result: { backup: 'C:/b.dat', notes: ['Mods\' own save data brought in: Shield Rod.'], stores: 1 } };
    if (path === '/api/saves/import') return { result: { backup: 'C:/b.dat', notes: [], openhod: true } };
    return { groups: [], notes: [], old: [] };
  };
  $('sv-file').innerHTML = '<option value="C:/save.dat">x</option>';
  const imp = async () => { calls.length = 0; bodies.length = 0; asked = null; $('sv-import').click(); await sleep(400); };
  answer = false;
  await imp();
  ok('the phone\'s zip: whose, how new, which items, mods\' saves and what stays out are said', asked && ['Android app', '12:00', '3 things', 'Shield Rod', 'My Cave', 'Replace your save here', 'copy'].every((w) => asked.includes(w)), asked);
  ok('Cancel: nothing is imported', !calls.some((c) => c.includes('import')), calls.join());
  answer = true;
  await imp();
  ok('OK: imported, with the notes and the backup shown', calls.includes('/api/saves/import_phone') && bodies[calls.indexOf('/api/saves/import_phone')].player === 'B13EBABEBABEBABE' &&
    /C:\/b\.dat/.test($('sv-msg').textContent) && /Shield Rod/.test($('sv-msg').textContent), calls.join() + ' / ' + $('sv-msg').textContent);
  shown = Object.assign({}, zip, { saves: [zip.saves[0], { xuid: 'E0300000ABCDEF01', text: 'last saved 2026-12-01 12:00', lines: [] }] });
  window.prompt = () => '2';
  await imp();
  ok('two players: the one picked, without the other\'s mods', bodies[calls.indexOf('/api/saves/import_phone')].player === 'E0300000ABCDEF01' && !asked.includes('Shield Rod'), asked);
  window.prompt = () => null;
  await imp();
  ok('none picked: nothing is imported', !calls.some((c) => c.includes('import')), calls.join());
  shown = { phone: false };
  await imp();
  ok('a .hodsave goes the usual way', calls.includes('/api/saves/import') && !calls.includes('/api/saves/import_phone'), calls.join());
  await imp();
  calls.length = 0; $('sv-phone').click(); await sleep(300);
  ok('Export for a phone: asks where, then writes', calls.join() === '/api/browse,/api/saves/export_phone' || calls.includes('/api/saves/export_phone'), calls.join() + ' / ' + $('sv-msg').textContent);
  return out;
})()
"""


def main():
    lp, dbg = free_port(), free_port()
    fails = []
    proc = edge = None
    profile = tempfile.mkdtemp(prefix="hodstart-suite-")
    data = tempfile.mkdtemp(prefix="hodstart-data-")
    launcher = os.path.join(data, "launch_loader.py")
    with open(launcher, "w", encoding="utf-8") as f:
        f.write(LAUNCHER % {"tools": TOOLS, "data": os.path.join(data, "loader_data"), "port": str(lp)})

    def check(c, w):
        print(("ok   " if c else "FAIL ") + w)
        if not c:
            fails.append(w)
    try:
        proc = subprocess.Popen([PY, launcher], cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        base = "http://127.0.0.1:%d" % lp
        page = wait_for(base + "/")
        check(page is not None and b'id="btn-play"' in page, "the page has Start")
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
        shutil.rmtree(data, ignore_errors=True)
    print("%s: %d failed" % ("FAIL" if fails else "PASS", len(fails)))
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
