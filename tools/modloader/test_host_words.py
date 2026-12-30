"""Headless Edge suite: with an OpenHoD build as the game, no text of the Level Editor's custom enemies, its level check
or the Enemy Maker asks for the HoD proxy (editor/static/hostwords.js; T-le-openhod-play-words); with another game the
texts stay. The editor's server runs on a spare port (own PID, stopped at the end); the pages get the game from a changed
answer, so this PC's settings don't matter. Nothing is installed or written.
Run: .venv/Scripts/python.exe -I tools/modloader/test_host_words.py"""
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
sys.path.insert(0, os.path.join(TOOLS, "hodlib"))
sys.path.insert(0, os.path.join(ROOT, "tools"))
from cdpshot import WS, EDGE  # noqa: E402
from test_modview_page import free_port, wait_for  # noqa: E402

FAILS = []
GAME = """(() => { const real = window.fetch;
  window.fetch = async (u, o) => { const r = await real(u, o), p = String(u).split('?')[0];
    if (p !== '/api/index' && p !== '/api/enemylib') return r;
    const j = await r.json();
    if (p === '/api/index') { j.target = Object.assign({}, j.target, { openhod: %(v)s }); j.hod_proxy = { built: false, game: false }; } else j.openhod = %(v)s;
    return new Response(JSON.stringify(j), { status: r.status, headers: { 'Content-Type': 'application/json' } }); }; })()"""
EDITOR = """(async () => { for (let i = 0; i < 100 && !(S.index && S.index.custom_enemy_bases); i++) await new Promise((k) => setTimeout(k, 100));
  const name = S.index.custom_enemy_bases.find((b) => b.basegame).name;
  const c = { id: 'hw1', name: 'Words', base: name, ai: {} };
  S.project = S.project || {}; const was = S.project; const out = [];
  S.project = { custom_enemies: [c], width: 80, height: 45, tilesets: [], normal: { enemies: [{ name: '@hw1', x: 0, y: 0 }], gimmicks: [], players: [] }, hard: { enemies: [], gimmicks: [], players: [] } };
  for (const m of ceCheck(S.project)) out.push(m.msg);
  try { ceOpen('hw1'); } catch (e) { out.push('ceOpen: ' + e.message); }
  out.push($('dlg-enemies').textContent, bossNote('fafni'));
  out.push(...[...$('ce-base').querySelectorAll('optgroup')].map((g) => g.label));
  hostWordsPage(); out.push(document.querySelector('li[data-hostwords]').title);
  S.project = was; return out.join('\\n'); })()"""
MAKER = """(async () => { for (let i = 0; i < 100 && !S.lib; i++) await new Promise((k) => setTimeout(k, 100));
  const bg = S.lib.basegame[0].name; $('em-base').value = bg; baseKind();
  const out = [$('em-kind').title, document.body.textContent, ...[...document.querySelectorAll('optgroup')].map((g) => g.label)];
  V.base = bg; V.kind = 'basegame'; varKindNote(); out.push($('var-kind-note').textContent);
  S.cur = { id: 'x', kind: 'basegame', base: bg, art: {} }; renderModules(); out.push($('em-modules').textContent);
  return out.join('\\n'); })()"""


def check(cond, what):
    print(("ok   " if cond else "FAIL ") + what)
    if not cond:
        FAILS.append(what)


def main():
    port, dbg = free_port(), free_port()
    profile, edge = tempfile.mkdtemp(prefix="hostwords-"), None
    srv = subprocess.Popen([sys.executable, os.path.join(TOOLS, "editor", "server.py"), "--port", str(port)], cwd=ROOT,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    base = "http://127.0.0.1:%d" % port
    try:
        if not wait_for(base + "/static/hostwords.js"):
            check(False, "the editor's server starts")
            return 1
        edge = subprocess.Popen([next(b for b in EDGE if os.path.isfile(b)), "--headless=new", "--disable-gpu",
                                 "--remote-debugging-port=%d" % dbg, "--user-data-dir=" + profile, "about:blank"],
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        tabs = json.loads(wait_for("http://127.0.0.1:%d/json/list" % dbg) or b"[]")
        ws = WS(next(t for t in tabs if t.get("type") == "page")["webSocketDebuggerUrl"])
        ws.call("Page.enable")
        for fork in (True, False):
            sid = ws.call("Page.addScriptToEvaluateOnNewDocument", source=GAME % {"v": str(fork).lower()})
            for page, js in (("/", EDITOR), ("/enemies", MAKER)):
                ws.call("Page.navigate", url=base + page)
                for _ in range(30):   # (until the page's scripts are in)
                    time.sleep(1)
                    got = ws.call("Runtime.evaluate", expression=js, awaitPromise=True, returnByValue=True)
                    if "exceptionDetails" not in got:
                        break
                text = str((got.get("result") or {}).get("value") or got)
                left = [x.strip()[:200] for x in text.splitlines() if "roxy" in x or "dxgi" in x]
                if fork:
                    check(not left and "OpenHoD" in text, "OpenHoD, %s: no text names the proxy %s" % (page, left[:4] or ("" if "OpenHoD" in text else text[:300])))
                else:
                    check("HoD proxy" in text and "dxgi.dll" in text, "another game, %s: the texts stay %s" % (page, text[:200] if not left else ""))
            ws.call("Page.removeScriptToEvaluateOnNewDocument", identifier=sid.get("identifier"))
    finally:
        for p in (edge, srv):
            if p:
                p.terminate()
        time.sleep(0.5)
        shutil.rmtree(profile, ignore_errors=True)
    print("%d failed" % len(FAILS))
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
