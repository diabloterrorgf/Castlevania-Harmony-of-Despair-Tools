"""Headless Edge suite for Play's split button and Settings > Instances (instances.js): starts the Mod Loader on a
spare port (its own PID, stopped at the end) and checks, in the page: Play still there, the arrow opens a menu of
Start Instance 2-6 and closes again (click outside, Escape), a Start Instance press without a running Play gives the
"Play first" message (nothing is started), and Settings lists this PC's output devices for instances 1-6 and saves a
choice (loader_data/instances.json is put back as it was at the end).
  .venv/Scripts/python.exe -I tools/modloader/test_instances_page.py"""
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

SETTINGS = os.path.join(HERE, "loader_data", "instances.json")
REAL_INSTANCES = os.path.join(HERE, "loader_data", "instances")

# The suite's loader never touches this PC's data: it runs through this launcher, with its data folder in a temp
# folder and no game chosen (config() empty), so "Copy my saves" is refused whatever paths.json says here.
LAUNCHER = '''import os, sys
sys.path.insert(0, %(tools)r)
from modloader import modloader as ml
ml.DATA = %(data)r
ml.config = lambda: {}
ml.WAIT_NOTE = os.path.join(ml.DATA, "start_wait.json")   # (computed at import from the real DATA: wait_left_over)
ml.ONLINE.data_dir = ml.DATA                              # (restore_when_closed's backup and settings)
sys.argv = ["modloader.py", "--no-browser", "--port", %(port)r]
ml.main()
'''


def snapshot(folder):
    """Every file and folder under `folder` with its size and mtime (None when it isn't there)."""
    if not os.path.isdir(folder):
        return None
    out = []
    for d, ds, fs in os.walk(folder):
        for n in sorted(ds + fs):
            p = os.path.join(d, n)
            st = os.stat(p)
            out.append((os.path.relpath(p, folder), st.st_size, st.st_mtime_ns))
    return sorted(out)

SUITE = r"""
(async () => {
  const out = [], ok = (n, c, d) => out.push([n, !!c, d === undefined ? '' : String(d)]);
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
  const $ = (id) => document.getElementById(id);
  for (let i = 0; i < 100 && !(window.L && L.state); i++) await sleep(100);
  ok('Play is there, in the split box', $('btn-play') && $('btn-play').parentElement.id === 'play-split');
  const more = $('btn-play-more'), menu = $('play-menu');
  ok('the arrow is next to Play', more && more.previousElementSibling === $('btn-play'));
  const items = [...menu.querySelectorAll('button')].map((b) => b.textContent);
  ok('the menu: Start Instance 2-6', JSON.stringify(items) === JSON.stringify(['Start Instance 2', 'Start Instance 3', 'Start Instance 4', 'Start Instance 5', 'Start Instance 6']), items);
  ok('closed at first', menu.classList.contains('hidden') && more.getAttribute('aria-expanded') === 'false');
  more.click();
  ok('the arrow opens it', !menu.classList.contains('hidden') && more.getAttribute('aria-expanded') === 'true');
  const r1 = menu.getBoundingClientRect(), r2 = more.getBoundingClientRect();
  ok('under the arrow, on screen', r1.top >= r2.bottom - 1 && r1.right <= window.innerWidth + 1 && r1.width > 50, JSON.stringify([r1, r2]));
  document.body.click();
  ok('a click outside closes it', menu.classList.contains('hidden'));
  more.click();
  document.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape' }));
  ok('Escape closes it', menu.classList.contains('hidden'));
  // a Start Instance press with no Play from this loader: refused with the message, nothing started
  more.click();
  menu.querySelector('button[data-n="3"]').click();
  for (let i = 0; i < 50 && !/Play first|instance 3/i.test($('status').textContent); i++) await sleep(100);
  ok('Start Instance 3 without Play: "Play first"', /start the game with Play first/i.test($('status').textContent), $('status').textContent);
  ok('the menu closed after the choice', menu.classList.contains('hidden'));
  // Settings > Instances
  $('btn-settings').click();
  for (let i = 0; i < 50 && !$('su-dev-6'); i++) await sleep(100);
  const sels = [1, 2, 3, 4, 5, 6].map((n) => $('su-dev-' + n));
  ok('a device choice for each of 1-6', sels.every(Boolean));
  const opts = sels[0] ? [...sels[0].options] : [];
  ok('"Default" first, then this PC\'s devices', opts.length >= 1 && opts[0].value === '' && /Default/.test(opts[0].textContent), opts.map((o) => o.textContent).join(' | '));
  window.__devs = opts.length - 1;
  if (opts.length > 1 && sels[1]) {
    sels[1].value = opts[1].value;
    sels[1].dispatchEvent(new Event('change', { bubbles: true }));
    $('su-own-pads').checked = true;
    $('su-own-pads').dispatchEvent(new Event('change'));
    for (let i = 0; i < 50 && !/Saved/.test($('su-inst-msg').textContent); i++) await sleep(100);
    ok('a choice is saved at once', /Saved/.test($('su-inst-msg').textContent), $('su-inst-msg').textContent);
    let r = await api('/api/instances', {});   // (two choices, two saves: "Saved" can be the first one's)
    for (let i = 0; i < 30 && !r.settings.own_pads; i++) { await sleep(100); r = await api('/api/instances', {}); }
    ok('read back: instance 2 on that device, own pads', r.settings.devices['2'] === opts[1].value && r.settings.own_pads === true, JSON.stringify(r.settings));
  }
  // Copy my saves and mod saves to an instance
  const cn = $('su-copy-n'), cb = $('btn-copy-saves'), cm = $('su-copy-msg');
  ok('the Copy tool: instances 2-6 and a button', cn && cb && cm &&
     JSON.stringify([...cn.options].map((o) => o.value)) === JSON.stringify(['2', '3', '4', '5', '6']));
  if (cn && cb && cm) {
    const conf = window.confirm;
    let asked = '';
    window.confirm = (t) => { asked = t; return false; };
    cn.value = '4';
    cb.click();
    await sleep(300);
    ok('it asks first, naming the instance; No does nothing', /instance 4/.test(asked) && cm.textContent === '', asked + ' / ' + cm.textContent);
    window.confirm = () => true;
    cb.click();
    for (let i = 0; i < 50 && !cm.textContent; i++) await sleep(100);
    ok('Yes asks the loader and shows its answer (no game set here: refused)', /choose the game in Settings first/i.test(cm.textContent), cm.textContent);
    window.confirm = conf;
  }
  $('dlg-setup').close();
  return out;
})()
"""


def main():
    lp, dbg = free_port(), free_port()
    fails = []
    proc = edge = None
    profile = tempfile.mkdtemp(prefix="hodinst-suite-")
    before = open(SETTINGS, "rb").read() if os.path.isfile(SETTINGS) else None
    real_before = snapshot(REAL_INSTANCES)
    data = tempfile.mkdtemp(prefix="hodinst-data-")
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
        check(page is not None and b'id="btn-play-more"' in page and b"/instances.js" in page, "the page has the arrow and instances.js")
        if page is None:
            return 1
        check(len(urllib.request.urlopen(base + "/instances.js").read()) > 500, "serves /instances.js")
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
        check(snapshot(REAL_INSTANCES) == real_before, "this PC's loader_data/instances is left unchanged")
        if before is None:
            if os.path.isfile(SETTINGS):
                os.remove(SETTINGS)
        else:
            open(SETTINGS, "wb").write(before)
    print("failures:", len(fails))
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
