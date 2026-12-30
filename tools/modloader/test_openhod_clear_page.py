"""Headless Edge test of Clear Save Data Options on an OpenHoD save: the real page and the real Mod Loader on a made-up save in a
temp folder (test_openhod_clear.py's loader, test_saveparts.py's save). Nothing of this PC's saves is read; own PIDs, spare ports.

  .venv/Scripts/python.exe -I tools/modloader/test_openhod_clear_page.py [--shot FOLDER]     (--shot: PNGs of the dialog at 100 %)
"""
import base64
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
ROOT = os.path.dirname(TOOLS)
sys.path[:0] = [TOOLS, os.path.join(ROOT, "tools")]
from cdpshot import WS, EDGE  # noqa: E402
from hodlib import test_saveparts as T  # noqa: E402
from modloader import test_openhod_clear as C  # noqa: E402
from modloader.test_charviewer_page import free_port, wait_for  # noqa: E402

LAUNCHER = '''import json, os, sys
sys.dont_write_bytecode = True
sys.path.insert(0, %(tools)r)
from modloader import test_openhod_clear as C, modloader as ml
from hodlib import test_saveparts as T
C.TOP = %(top)r
cfg, save = C.loader("page", True)
C.write(save, T.save())
C.know(T.NAMES, T.OWN)
C.with_characters()
ml.game_running = lambda: os.path.exists(os.path.join(C.TOP, "running"))
ml.WAIT_NOTE = os.path.join(ml.DATA, "start_wait.json")
ml.ONLINE.data_dir = ml.DATA
with open(os.path.join(C.TOP, "save.json"), "w") as f:
    json.dump(save, f)
sys.argv = ["modloader.py", "--no-browser", "--port", %(port)r]
ml.main()
'''

START = r"""
(async () => {
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
  for (let i = 0; i < 150 && !(typeof L !== 'undefined' && L.state); i++) await sleep(100);
  for (const d of document.querySelectorAll('dialog[open]')) d.close();
  $('btn-saves').onclick();
  for (let i = 0; i < 100 && !$('sv-groups').children.length; i++) await sleep(100);
  await sleep(200);
  const heads = [...$('sv-groups').querySelectorAll('.sv-group')].map((g) => g.querySelector('b').textContent);
  const items = [...$('sv-groups').querySelectorAll('.sv-item')].map((i) => [i.querySelector('input').dataset.key, i.innerText.trim()]);
  return { heads, items, notes: $('sv-notes').textContent, clear: $('sv-clear').disabled, preview: $('sv-preview').innerText };
})()"""

TICK = r"""
(async () => {
  for (const k of __KEYS__) { const i = $('sv-groups').querySelector(`input[data-key="${k}"]`); i.checked = true; i.dispatchEvent(new Event('change', { bubbles: true })); }
  $('sv-groups').scrollTop = 0;
  const g = $('sv-groups').querySelectorAll('.sv-group')[1]; g.scrollIntoView({ block: 'start' });
  return { preview: [...$('sv-preview').querySelectorAll('li')].map((l) => l.textContent), clear: $('sv-clear').disabled,
           wide: $('dlg-saves').scrollWidth > $('dlg-saves').clientWidth };
})()"""

CLEAR = r"""
(async () => {
  let asked = '';
  window.confirm = (t) => { asked = t; return __YES__; };
  await $('sv-clear').onclick();
  await new Promise((r) => setTimeout(r, 300));
  return { asked, msg: $('sv-msg').innerText, lines: [...$('sv-msg').querySelectorAll('li')].map((l) => l.textContent),
           keys: [...$('sv-groups').querySelectorAll('input[data-key]')].map((i) => i.dataset.key) };
})()"""


OLD = r"""
(async () => {
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
  let asked = '';
  const row = $('sv-old').querySelector('[data-seat="__SEAT__"]');
  if (row) {
    window.confirm = (t) => { asked = t; return true; };
    const s = row.querySelector('select');
    s.value = [...s.options].find((o) => o.textContent === __WHO__).value;
    s.dispatchEvent(new Event('change', { bubbles: true }));
    row.querySelector('button').click();
    for (let i = 0; i < 100 && row.isConnected; i++) await sleep(100);
    await sleep(500);
  }
  const rows = [...$('sv-old').querySelectorAll('.sv-oldchar')], one = rows[0];
  return { asked, msg: $('sv-msg').innerText, rows: rows.map((r) => [...r.querySelectorAll('span')].map((x) => x.textContent).join(' ')),
           off: one ? one.querySelector('button').disabled : null, picks: one ? [...one.querySelectorAll('option')].map((x) => x.textContent) : [],
           wide: $('dlg-saves').scrollWidth > $('dlg-saves').clientWidth };
})()"""


def main():
    shots = sys.argv[sys.argv.index("--shot") + 1] if "--shot" in sys.argv else None
    lp, dbg, fails = free_port(), free_port(), []
    top, profile = tempfile.mkdtemp(prefix="hodclear-"), tempfile.mkdtemp(prefix="hodclear-edge-")
    proc = edge = None

    def check(c, w, detail=""):
        print(("ok   " if c else "FAIL ") + w + ("" if c or detail == "" else "  -> %r" % (detail,)))
        if not c:
            fails.append(w)

    def read(p):
        with open(p, "rb") as f:
            return f.read()
    try:
        launcher = os.path.join(top, "launch_loader.py")
        with open(launcher, "w", encoding="utf-8") as f:
            f.write(LAUNCHER % {"tools": TOOLS, "top": top, "port": str(lp)})
        proc = subprocess.Popen([sys.executable, "-I", launcher], cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        base = "http://127.0.0.1:%d" % lp
        page = wait_for(base + "/")
        check(page is not None and b'id="btn-saves"' in page, "the Mod Loader runs on the made-up save")
        if page is None:
            return 1
        with open(os.path.join(top, "save.json")) as f:
            save = json.load(f)
        browser = next(b for b in EDGE if os.path.isfile(b))
        edge = subprocess.Popen([browser, "--headless=new", "--disable-gpu", "--remote-debugging-port=%d" % dbg, "--user-data-dir=" + profile, "--window-size=1400,1000", "about:blank"],
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        target = None
        for _ in range(100):
            try:
                target = next(t for t in json.load(urllib.request.urlopen("http://127.0.0.1:%d/json/list" % dbg, timeout=2)) if t.get("type") == "page")
                break
            except Exception:  # noqa: BLE001
                time.sleep(0.2)
        ws = WS(target["webSocketDebuggerUrl"])
        ws.call("Page.enable")
        ws.call("Emulation.setDeviceMetricsOverride", width=1400, height=1000, deviceScaleFactor=1, mobile=False)

        def run(js, **kw):
            for k, v in kw.items():
                js = js.replace("__%s__" % k, json.dumps(v))
            r = ws.call("Runtime.evaluate", expression=js, awaitPromise=True, returnByValue=True, timeout=60000)
            v = r.get("result", {}).get("value")
            if not isinstance(v, dict):
                raise RuntimeError("the page gave no answer: %s" % str(r)[:400])
            return v

        def shot(name):
            if shots:
                os.makedirs(shots, exist_ok=True)
                with open(os.path.join(shots, name + ".png"), "wb") as f:
                    f.write(base64.b64decode(ws.call("Page.captureScreenshot", format="png")["data"]))

        def load():
            ws.call("Page.navigate", url=base + "/")
            time.sleep(1.5)
            return run(START)
        whole = T.save()
        a = load()
        text = dict(a["items"])
        check(a["heads"] == ["Custom chapters", "Mod characters", "Mod items", "Enemy records", "Mod save data", "Base-game chapters (your own progress)"], "items, characters and enemy records each have their own list", a["heads"])
        check("Ring ×2" in text["items:" + T.MOD_A] and "Hero (from Mod A)" in text["char:" + T.C1] and "42 kills of 2 enemies: Imp, Ogre" in text["kills:" + T.MOD_A], "each line says what it is", text)
        check("items:unknown" in text and a["clear"] and not a["preview"], "a removed mod's items too; nothing ticked: Clear is off", a["preview"])
        keys = ["char:" + T.C1, "items:" + T.MOD_A, "kills:" + T.MOD_B]
        t = run(TICK, KEYS=keys)
        check(len(t["preview"]) == 3 and not t["clear"] and not t["wide"], "ticked: a line for each under the lists, Clear is on, the dialog fits", t)
        shot("clear_ticked")
        n = run(CLEAR, YES=False)
        check("Hero" in n["asked"] and "copy of the save" in n["asked"] and read(save) == whole, "the question names them and the copy; No: nothing changed", n["asked"])
        c = run(CLEAR, YES=True)
        check(read(save) == T.save([T.C1, T.A1, T.A2, T.E3]), "Yes: the save has exactly the rest")
        check(c["lines"] == t["preview"] or [x.split(": ", 1)[1] for x in t["preview"]] == c["lines"], "then a line for each thing that was cleared", c["lines"])
        check("The save as it was:" in c["msg"] and not set(keys) & set(c["keys"]) and "items:" + T.MOD_B in c["keys"], "where the copy is; the lists no longer have them", (c["msg"], c["keys"]))
        shot("clear_done")
        check(run(OLD, SEAT=0, WHO="")["rows"] == [], "no progress without a name: no such list")
        with open(save, "wb") as f:
            f.write(C.seat_save())
        load()
        o = run(OLD, SEAT=0, WHO="")
        check(o["rows"] == ["Seat 13 played 2 h 5 min; wears Ring", "Seat 14 played 1 minute"] and o["off"] and o["picks"] == ["choose the character…", "Newcomer (Mod B)", "Rival (Mod B)"] and not o["wide"],
              "characters from an old save: each with what tells whose it is, and the mods' characters to choose from", o)
        shot("old_characters")
        o = run(OLD, SEAT=13, WHO="Newcomer (Mod B)")
        check("Newcomer" in o["asked"] and "copy of the save" in o["asked"] and o["msg"].startswith("Newcomer has it now. The save as it was: ") and o["rows"] == ["Seat 14 played 1 minute"], "given after a question; the list has only the other one left", o)
        shot("old_character_given")
        with open(os.path.join(top, "running"), "w"):
            pass
        g = load()
        r = run(TICK, KEYS=["items:" + T.MOD_B])
        check("Close the game first" in g["notes"] and r["clear"] and len(r["preview"]) == 1, "while the game runs: said, and Clear stays off", (g["notes"], r))
        shot("clear_game_runs")
    finally:
        for p in (edge, proc):
            if p:
                p.terminate()
                try:
                    p.wait(10)
                except Exception:  # noqa: BLE001
                    p.kill()
        time.sleep(0.5)
        for d in (profile, top):
            shutil.rmtree(d, ignore_errors=True)
    print("%s: %d failed" % ("FAIL" if fails else "PASS", len(fails)))
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
