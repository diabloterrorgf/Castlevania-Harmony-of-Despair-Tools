"""The Music box of an installed chapter above 32 on the Mod Loader's page (hodlib/chaptermusic.py; DLC_99_AND_HODPATCH.md
section 11.7): three drop-downs (Stage, Boss, Extra) with "Level's own music" first, a change saves through the endpoint
and shows its warning, the box is off while the game runs, and it is not there for chapters 1-32. Headless Edge on the
loader's own page with the server calls stubbed in the page: nothing is installed or written.
  .venv/Scripts/python.exe -I tools/modloader/test_chapter_music_page.py"""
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
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, "docs", "start_here", "enemy_maker_scripts"))
from cdpshot import WS, EDGE  # noqa: E402
from test_charviewer_page import free_port, wait_for  # noqa: E402

fails = []


def check(c, w):
    print(("ok   " if c else "FAIL ") + w)
    if not c:
        fails.append(w)


JS = r"""
(async () => {
  const out = {}, calls = [];
  L.state = {mods: [], packages: [], game_running: false, max_stages: 99};
  L.stateText = 's1'; L.selMod = 'm1'; L.cm = null; L.cmFor = null; L.cmBusy = false;
  window.render = () => {};
  window.api = async (u, body) => {
    calls.push([u, body || null]);
    if (u === '/api/chaptermusic') return {running: false, problem: '', chapters: [{chapter: 33, package: 40, title: 'T', picks: {stage: 'BGM_3_1', boss: '', extra: ''}}],
      tracks: [{cue: 'BGM_3_1', title: 'BGM_3_1', group: 'Game'}, {cue: 'BGM_P_ONE', title: 'Pack One (BGM_P_ONE)', group: 'My pack'}]};
    if (u === '/api/chaptermusic/set') return {ok: true, chapter: body.chapter, picks: {stage: 'BGM_3_1', boss: body.boss || '', extra: ''},
      warnings: body.boss === 'BGM_P_ONE' ? ["boss music: no installed track is named BGM_P_ONE, so the level's own music plays instead"] : []};
    return {};
  };
  const m33 = {id: 'm1', installed: {package: 40, chapter: 33}}, m20 = {id: 'm1', installed: {package: 5, chapter: 20}};
  out.loading = cmBox(m33);
  await new Promise((r) => setTimeout(r, 100));
  const box = () => { const ul = document.getElementById('mods'); ul.innerHTML = `<li data-id="m1">${cmBox(m33)}</li>`; return ul; };
  let ul = box();
  const sels = [...ul.querySelectorAll('select[data-cm]')];
  out.slots = sels.map((s) => s.dataset.cm);
  out.first = sels.map((s) => s.options[0].text);
  out.options = [...sels[0].options].map((o) => o.text);
  out.groups = [...sels[0].querySelectorAll('optgroup')].map((g) => g.label);
  out.value = sels.map((s) => s.value);
  out.disabled = sels.map((s) => s.disabled);
  out.under32 = (L.selMod = 'm1', cmBox(m20));
  out.notSelected = (L.selMod = 'other', cmBox(m33));
  L.selMod = 'm1';
  sels[1].dispatchEvent(new MouseEvent('click', {bubbles: true}));   // (a click in the box: the row stays selected)
  out.stillSelected = L.selMod;
  sels[1].value = 'BGM_P_ONE';
  sels[1].dispatchEvent(new Event('change', {bubbles: true}));
  await new Promise((r) => setTimeout(r, 100));
  out.setCall = calls.filter((c) => c[0] === '/api/chaptermusic/set').map((c) => c[1]);
  out.status = document.getElementById('status').textContent;
  out.statusErr = document.getElementById('status').classList.contains('err');
  L.state.game_running = true;
  ul = box();
  out.runDisabled = [...ul.querySelectorAll('select[data-cm]')].map((s) => s.disabled);
  out.runNote = ul.textContent;
  return JSON.stringify(out);
})()
"""


def main():
    lp, dbg = free_port(), free_port()
    proc = edge = None
    profile = tempfile.mkdtemp(prefix="hodcm-suite-")
    try:
        proc = subprocess.Popen([sys.executable, "-I", os.path.join(HERE, "modloader.py"), "--no-browser", "--port",
                                 str(lp)], cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        base = "http://127.0.0.1:%d" % lp
        check(wait_for(base + "/") is not None, "the Mod Loader serves /")
        browser = next(b for b in EDGE if os.path.isfile(b))
        edge = subprocess.Popen([browser, "--headless=new", "--disable-gpu", "--remote-debugging-port=%d" % dbg,
                                 "--user-data-dir=" + profile, "--window-size=1400,900", "about:blank"],
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        target = None
        for _ in range(100):
            try:
                target = next(t for t in json.load(urllib.request.urlopen("http://127.0.0.1:%d/json/list" % dbg,
                                                                          timeout=2)) if t.get("type") == "page")
                break
            except Exception:  # noqa: BLE001
                time.sleep(0.2)
        ws = WS(target["webSocketDebuggerUrl"])
        ws.call("Page.enable")
        ws.call("Page.navigate", url=base + "/")
        for _ in range(100):
            r = ws.call("Runtime.evaluate", expression="typeof cmBox === 'function' && !!L.state", returnByValue=True)
            if r.get("result", {}).get("value") is True:
                break
            time.sleep(0.3)
        time.sleep(1)   # (the page's own first refresh done before the calls are stubbed)
        r = ws.call("Runtime.evaluate", expression=JS, awaitPromise=True, returnByValue=True, timeout=30000)
        val = r.get("result", {}).get("value")
        if not isinstance(val, str):
            check(False, "no result: %s" % str(r)[:600])
            return 1
        o = json.loads(val)
        check("loading" in o["loading"], "before the list arrives: a loading note (%s)" % o["loading"])
        check(o["slots"] == ["stage", "boss", "extra"], "three drop-downs: Stage, Boss, Extra")
        check(o["first"] == ["Level's own music"] * 3, "each lists Level's own music first")
        check(o["options"] == ["Level's own music", "BGM_3_1", "Pack One (BGM_P_ONE)"] and o["groups"] == ["Game", "My pack"],
              "then the tracks, grouped: %s" % o["options"])
        check(o["value"] == ["BGM_3_1", "", ""], "the saved picks are selected")
        check(o["disabled"] == [False] * 3, "enabled while the game is closed")
        check(o["under32"] == "" and o["notSelected"] == "", "no box for a chapter 1-32, nor for a row that is not selected")
        check(o["stillSelected"] == "m1", "a click in the box does not toggle the row")
        check(o["setCall"] == [{"chapter": 33, "boss": "BGM_P_ONE"}], "a change saves that slot through the endpoint: %s" % o["setCall"])
        check("Chapter 33 music saved" in o["status"] and "no installed track is named BGM_P_ONE" in o["status"] and o["statusErr"],
              "the status shows the reply's warning: %s" % o["status"])
        check(o["runDisabled"] == [True] * 3 and "Close the game to change it" in o["runNote"], "off, with a note, while the game runs")
    finally:
        for p in (edge, proc):
            if p:
                p.terminate()
                try:
                    p.wait(10)
                except Exception:  # noqa: BLE001
                    p.kill()
        shutil.rmtree(profile, ignore_errors=True)
    print("failures:", len(fails))
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
