"""The Import dialog and its status line for a mod list that names game mods now part of another (B-loader-list-code-
folded): the list's set code can't be reached, and the page says why instead of "import the list again". Headless Edge
on the loader's own page with the server calls stubbed in the page: nothing is imported or installed.
  .venv/Scripts/python.exe -I tools/modloader/test_foldedlist_page.py"""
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
  const report = (o) => Object.assign({list: {made: '', tools: '0.8.1', set_code: 'OLD0-CODE', chapters: 0, game_mods: 1, files: 0},
    current_code: 'NEW0-CODE', same: false, chapters: [], game_mods: [], out: [], off: [], remove: [], added: [],
    notes: [], folded: ['Custom time limit'], complete: true, cant: [], plan: {mods: [], hm: {order: [], on: {}, opts: {}}}}, o);
  L.state = {mods: [], packages: [], game_running: false};
  window.refresh = async () => {}; window.imFiles = async (r) => r; window.render = () => {}; window.hmPreview = () => {};
  window.hmStored = () => ({order: []}); window.showCode = () => {}; window.runInstall = async () => ({ok: true, msg: 'Installed'});
  window.api = async (u) => u === '/api/list/current' ? {set_code: window.curCode} : {};
  const run = async (r, install, cur) => {
    L.imp = {src: {path: 'x'}, report: r, name: 'old.hodlist'}; L.hmBase = {opts: {}}; window.curCode = cur;
    await imApply(install);
    return document.getElementById('status').textContent;
  };
  const out = {};
  L.imp = {src: {path: 'x'}, report: report({}), name: 'old.hodlist'};
  renderImport();
  out.dialog = document.getElementById('dlg-import').textContent;
  out.installed = await run(report({}), true, 'NEW0-CODE');
  out.planned = await run(report({}), false, 'NEW0-CODE');
  out.lacking = await run(report({complete: false}), true, 'NEW0-CODE');
  out.plain = await run(report({folded: []}), true, 'NEW0-CODE');
  out.match = await run(report({folded: []}), true, 'OLD0-CODE');
  return JSON.stringify(out);
})()
"""


def main():
    lp, dbg = free_port(), free_port()
    proc = edge = None
    profile = tempfile.mkdtemp(prefix="hodfold-suite-")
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
            r = ws.call("Runtime.evaluate", expression="typeof imApply === 'function' && !!L.state", returnByValue=True)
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
        why = "Custom time limit is part of Enhanced Level Editor Features now"
        check(why in o["dialog"], "the Import dialog says why the codes differ")
        check(why in o["installed"] and "import the list again" not in o["installed"] and "NEW0-CODE" in o["installed"],
              "installed, nothing else lacking: no 'import the list again' (%s)" % o["installed"])
        check("Planned as in the list:" in o["planned"], "Only plan: no old set code promised (%s)" % o["planned"])
        check("import the list again" in o["lacking"] and why in o["lacking"],
              "something else lacking too: import again, and why the code can't match (%s)" % o["lacking"])
        check("import the list again" in o["plain"] and "Enhanced" not in o["plain"], "any other list: as before")
        check("matches the list: set code OLD0-CODE" in o["match"], "codes the same: matches")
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
