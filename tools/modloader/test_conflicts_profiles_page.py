"""The page's Overlaps… (conflict view) and Profiles… dialogs: the button's count, the pairs with who wins and the
refused ones, the profile list with missing / can't-be-on mods shown, and what Switch, Save, Rename, Duplicate, Delete
and Export send. Also that /api/state carries "overlaps" and "profiles". Headless Edge on the loader's own page with
the server calls stubbed in the page: nothing is saved, switched or installed.
  .venv/Scripts/python.exe -I tools/modloader/test_conflicts_profiles_page.py"""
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
  const calls = [];
  const st = JSON.parse(JSON.stringify(L.state));
  st.configured = true;
  st.hodmods = [{id: 'pubmod', title: 'Pub mod', version: 2, enabled: false, status: 'compatible', summary: '', file: 'C:\\m\\pub.hodmod',
    published: {github: 'ann/pub', asset: null}, options: [], changes: []},
    {id: 'plain', title: 'Plain mod', version: 1, enabled: false, status: 'compatible', summary: '', file: 'C:\\m\\plain.hodmod',
    published: null, options: [], changes: []}];
  st.overlaps = {count: 2, refused: 1, notes: ['memory could not be compared (x)'], pairs: [
    {a: 'alpha', b: 'beta', titles: ['Alpha mod', 'Beta mod'], refused: false, items: [
      {kind: 'files', label: 'game file', what: 'data/x.dat', winner: 'made in load order, top first: the game reads the version Beta mod leaves', refused: false}]},
    {a: 'alpha', b: 'gamma', titles: ['Alpha mod', 'Gamma <b>'], refused: true, items: [
      {kind: 'rows', label: 'skill row', what: 'glyph 8', winner: null, refused: true}]}]};
  st.profiles = {current: 'Co-op', ext: '.hodprofile', profiles: [
    {name: 'Co-op', made: '', changed: '', matches: true, missing: 1, cant: 1, mods: [
      {id: 'alpha', title: 'Alpha mod', options: {frames: 'new'}, state: 'here', why: '', now: 'alpha'},
      {id: 'zeta', title: 'Zeta mod', options: {}, state: 'missing', why: 'not in the Mod Loader: add it again', now: null},
      {id: 'eta', title: 'Eta mod', options: {}, state: 'cant', why: 'needs the DLC', now: 'eta'}]},
    {name: 'Solo', made: '', changed: '', matches: false, missing: 0, cant: 0, mods: []}]};
  window.api = async (u, body) => { calls.push([u, body]); if (u === '/api/state') return st;
    if (u === '/api/browse') return {path: 'C:\\x\\Co-op.hodprofile'};
    if (u === '/api/profiles/export') return {result: {name: body.name, mods: 3, path: body.path}};
    if (u === '/api/profiles/switch') return {ok: true, notes: ['not in the Mod Loader, so left out (the profile keeps them): Zeta mod']};
    if (u === '/api/modupdates/check') return {ok: true, checked: 1, results: {pubmod: {state: 'update', latest: 'v3',
      message: 'update available: v3', url: 'https://github.com/ann/pub/releases/tag/v3',
      asset: {name: 'pub.hodmod', api: 'https://api.github.com/repos/ann/pub/releases/assets/1'}, rollback: {backups: 1, shipped: false}}}};
    if (u === '/api/modupdates/install') return {ok: true, version: 3, backup: 'x', hodmod: {name_warnings: []}};
    return {ok: true}; };
  window.confirm = () => true; window.prompt = () => 'Renamed';
  window.hmChanges = () => [];
  L.stateText = '';
  await refresh();
  const out = {};
  out.button = document.getElementById('btn-overlaps').textContent;
  out.has = document.getElementById('btn-overlaps').classList.contains('has');
  document.getElementById('btn-overlaps').click();
  out.ovOpen = document.getElementById('dlg-overlaps').open;
  out.ov = document.getElementById('dlg-overlaps').textContent;
  out.ovHtml = document.getElementById('ov-items').innerHTML;
  out.refusedRows = document.querySelectorAll('#ov-items > li.refused').length;
  document.getElementById('ov-close').click();
  document.getElementById('btn-profiles').click();
  out.pfOpen = document.getElementById('dlg-profiles').open;
  out.pf = document.getElementById('dlg-profiles').textContent;
  out.missingRows = document.querySelectorAll('#pf-detail li.missing').length;
  out.cantRows = document.querySelectorAll('#pf-detail li.cant').length;
  const act = async (a) => { document.querySelector(`#pf-list li.sel button[data-act="${a}"]`).click(); await new Promise((r) => setTimeout(r, 200)); };
  await act('switch'); out.switchMsg = document.getElementById('pf-msg').textContent;
  await act('rename'); await act('duplicate'); await act('export'); await act('delete');
  document.getElementById('pf-name').value = 'New set';
  document.getElementById('pf-save').click(); await new Promise((r) => setTimeout(r, 200));
  document.querySelector('#pf-list li[data-name="Solo"]').click();
  out.solo = document.getElementById('pf-detail').textContent;
  document.getElementById('pf-close').click();
  document.getElementById('btn-updates').click(); await new Promise((r) => setTimeout(r, 300));
  const row = (id) => document.querySelector(`#mods li[data-hm="${id}"]`);
  out.updRow = row('pubmod') ? row('pubmod').textContent : '';
  out.plainRow = row('plain') ? row('plain').textContent : '';
  out.updLink = row('pubmod') ? (row('pubmod').querySelector('a[href^="https://github.com/"]') || {}).href : '';
  document.querySelector('button[data-upd-install="pubmod"]').click(); await new Promise((r) => setTimeout(r, 300));
  out.updStatus = document.getElementById('status').textContent;
  out.calls = calls.filter((c) => c[0] !== '/api/state');
  document.getElementById('pf-close').click();
  return JSON.stringify(out);
})()
"""


def main():
    lp, dbg = free_port(), free_port()
    proc = edge = None
    profile = tempfile.mkdtemp(prefix="hodprof-suite-")
    try:
        proc = subprocess.Popen([sys.executable, "-I", os.path.join(HERE, "modloader.py"), "--no-browser", "--port",
                                 str(lp)], cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        base = "http://127.0.0.1:%d" % lp
        check(wait_for(base + "/") is not None, "the Mod Loader serves /")
        st = json.loads(urllib.request.urlopen(urllib.request.Request(base + "/api/state", headers={"X-HoD-Loader": "1"}),
                                               timeout=120).read())
        check(isinstance(st.get("overlaps"), dict) and "pairs" in st["overlaps"] and
              isinstance(st.get("profiles"), dict) and "profiles" in st["profiles"],
              "/api/state carries overlaps and profiles (%s pairs, %s profiles)" % (
                  len((st.get("overlaps") or {}).get("pairs") or []), len((st.get("profiles") or {}).get("profiles") or [])))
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
        for _ in range(200):
            r = ws.call("Runtime.evaluate", expression="typeof renderProfiles === 'function' && !!L.state",
                        returnByValue=True)
            if r.get("result", {}).get("value") is True:
                break
            time.sleep(0.3)
        time.sleep(1)   # (the page's own first refresh done before the calls are stubbed)
        ws.call("Runtime.evaluate", expression="for (const d of document.querySelectorAll('dialog[open]')) d.close()")
        r = ws.call("Runtime.evaluate", expression=JS, awaitPromise=True, returnByValue=True, timeout=30000)
        val = r.get("result", {}).get("value")
        if not isinstance(val, str):
            check(False, "no result: %s" % str(r)[:600])
            return 1
        o = json.loads(val)
        check(o["button"] == "Overlaps (2)…" and o["has"], "the button shows the count (%s)" % o["button"])
        check(o["ovOpen"] and "2 pairs of mods change the same things (1 of them refused" in o["ov"],
              "the dialog says how many pairs and how many refused")
        check("Who wins: made in load order" in o["ov"] and "Who wins: not decided by the Mod Loader" in o["ov"],
              "who wins, or that the loader doesn't decide")
        check("Gamma &lt;b&gt;" in o["ovHtml"] and o["refusedRows"] == 1, "titles escaped; the refused pair marked")
        check("never stops a start" in o["ov"] and "memory could not be compared" in o["ov"], "informational note and notes")
        check(o["pfOpen"] and "matches now" in o["pf"] and "1 missing" in o["pf"] and "can't be on" in o["pf"],
              "profiles list with badges")
        check(o["missingRows"] == 1 and o["cantRows"] == 1 and "needs the DLC" in o["pf"] and "frames=new" in o["pf"],
              "missing and can't-be-on mods shown, with why and options")
        check("Switched to \"Co-op\"" in o["switchMsg"] and "Zeta mod" in o["switchMsg"], "switch says what was left out")
        sent = [c[0] for c in o["calls"]]
        check(["/api/profiles/switch", {"name": "Co-op"}] in o["calls"], "switch sends the name")
        check(["/api/profiles/rename", {"name": "Co-op", "new": "Renamed"}] in o["calls"], "rename sends the new name")
        check(["/api/profiles/duplicate", {"name": "Co-op"}] in o["calls"], "duplicate")
        check(["/api/profiles/export", {"name": "Co-op", "path": "C:\\x\\Co-op.hodprofile"}] in o["calls"]
              and ["/api/browse", {"kind": "save-profile", "initial": "Co-op.hodprofile"}] in o["calls"],
              "export asks where, then sends the path")
        check(["/api/profiles/delete", {"name": "Co-op"}] in o["calls"], "delete")
        check(["/api/profiles/save", {"name": "New set", "replace": False}] in o["calls"], "save current (%s)" % sent)
        check("no game mods" in o["solo"], "an empty profile says switching turns them all off")
        check("update available: v3" in o["updRow"] and "Update to v3" in o["updRow"] and "Roll back" in o["updRow"]
              and o["updLink"].startswith("https://github.com/ann/pub/"), "the published mod shows the update and link")
        check(o["plainRow"] and "update" not in o["plainRow"].lower(), "a mod without the field shows nothing")
        check(["/api/modupdates/check", {}] in o["calls"] and ["/api/modupdates/install", {"id": "pubmod"}] in o["calls"],
              "Check and Update send their requests")
        check("Pub mod updated to version 3" in o["updStatus"], "the status says it was updated (%s)" % o["updStatus"])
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
