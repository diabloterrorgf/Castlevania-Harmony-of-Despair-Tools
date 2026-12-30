"""Headless Edge suite for the OpenHoD fork's Game settings page graphics keys (T-recomp-fork-gfx-loader;
OPENHOD_GRAPHICS_MENU.md 7): frame rate 30/60/120/Unlimited (not tied to vsync), present scaling, filter, FSR
sharpness, art filter, and read-only while the game runs. Own PID on a spare port, data in a temp folder, `api` faked.
  .venv/Scripts/python.exe -I tools/modloader/test_gamesettings_page.py"""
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
  const VIEW = __VIEW__;
  let running = false, saved = null;
  api = async (path, body) => {
    if (path === '/api/gamesettings') return Object.assign({}, VIEW, { fork: true, running });
    if (path === '/api/gamesettings/save') { saved = body.values; return Object.assign({}, VIEW, { fork: true, running }); }
    return {};
  };
  const open = async () => { $('btn-game-settings').onclick(); await sleep(400); };
  const el = (k) => document.getElementById('gs-' + k);
  await open();
  const vb = el('gpu.vblank_rate');
  ok('frame rate offers 30 60 120 Unlimited', vb && [...vb.options].map((o) => o.text).join() === 'Default,30,60,120,Unlimited', vb && [...vb.options].map((o) => o.text).join());
  ok('frame rate is not greyed with vsync on', vb && !vb.disabled);
  el('gpu.vsync').value = 'false'; el('gpu.vsync').dispatchEvent(new Event('change', { bubbles: true }));
  ok('frame rate is not greyed with vsync off either', !vb.disabled);
  ok('scaling choices', [...el('gpu.xenos.present_scaling').options].map((o) => o.value).join() === ',fit,integer,stretch');
  ok('filter choices', [...el('gpu.xenos.present_filter').options].map((o) => o.value).join() === ',bilinear,nearest,sharp_bilinear,fsr1');
  ok('texture filter choices', [...el('gpu.texture_filter').options].map((o) => o.value).join() === ',game,nearest,bilinear');
  const sh = el('gpu.xenos.present_sharpness');
  ok('sharpness greyed unless FSR 1', sh.disabled);
  el('gpu.xenos.present_filter').value = 'fsr1'; el('gpu.xenos.present_filter').dispatchEvent(new Event('change', { bubbles: true }));
  ok('sharpness open with FSR 1', !sh.disabled);
  vb.value = '1000'; el('gpu.texture_filter').value = 'nearest';
  $('gs-save').click(); await sleep(300);
  ok('Save sends the new keys', saved && saved['gpu.vblank_rate'] === 1000 && saved['gpu.texture_filter'] === 'nearest' && saved['gpu.xenos.present_filter'] === 'fsr1', JSON.stringify(saved));
  running = true; await open();
  const all = [...document.querySelectorAll('#gs-groups [data-key]')];
  ok('while the game runs every control is read-only', all.length > 20 && all.every((e) => e.disabled), all.filter((e) => !e.disabled).map((e) => e.dataset.key).join());
  ok('Save is off while running', $('gs-save').disabled);
  ok('the running note says to change them in the game', /in the game/.test($('gs-run').textContent) && !$('gs-run').classList.contains('hidden'), $('gs-run').textContent);
  // An OpenHoD game started here on the API route (view.live): the non-restart settings stay open, Save too.
  VIEW.live = true; await open();
  const items = VIEW.groups.flatMap((g) => g.items);
  const live = all.length && [...document.querySelectorAll('#gs-groups [data-key]')];
  const restartOpen = live.filter((e) => items.find((x) => x.key === e.dataset.key).restart && !e.disabled).map((e) => e.dataset.key);
  const liveShut = live.filter((e) => { const it = items.find((x) => x.key === e.dataset.key); return !it.restart && e.disabled && e.dataset.key !== 'gpu.xenos.present_sharpness'; }).map((e) => e.dataset.key);
  ok('live: "next start" settings stay locked', restartOpen.length === 0, restartOpen.join());
  ok('live: the other settings are open', liveShut.length === 0 && live.some((e) => !e.disabled), liveShut.join());
  ok('live: Save is on, Back up saves stays off', !$('gs-save').disabled && $('gs-backup').disabled);
  ok('live: the live note shows, not the read-only one', !$('gs-live').classList.contains('hidden') && $('gs-run').classList.contains('hidden'));
  return out;
})()
"""


def main():
    from modloader import gamesettings as G
    ftmp = tempfile.mkdtemp(prefix="hodgs-fork-")
    open(os.path.join(ftmp, "harmonyrecomp.exe"), "wb").write(b"MZ")
    view = G.read(os.path.join(ftmp, "harmonyrecomp.exe"))
    shutil.rmtree(ftmp, ignore_errors=True)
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
        r = ws.call("Runtime.evaluate", expression=SUITE.replace("__VIEW__", json.dumps(view)), awaitPromise=True, returnByValue=True, timeout=60000)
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
