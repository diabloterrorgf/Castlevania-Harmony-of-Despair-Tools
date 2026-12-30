"""Headless Edge test of Settings > Your games and its notice (static/yourgames.js, modloader.py games_route): the real page and the real
Mod Loader on temporary folders, with made-up ROMs; once without an OpenHoD (the notice waits), once with one. Own PIDs, spare ports, no dialogs.

  .venv/Scripts/python.exe -I tools/modloader/test_yourgames_page.py [--shot FOLDER] [--games FOLDER]
  --shot: PNGs at 100 %   --games: search that folder (only read) for the pictures, in place of the made-up one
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
sys.path.insert(0, TOOLS)
from cdpshot import WS, EDGE  # noqa: E402
from hodlib import test_gamelibrary as T  # noqa: E402
from modloader.test_charviewer_page import free_port, wait_for  # noqa: E402

LAUNCHER = '''import json, os, sys
sys.dont_write_bytecode = True
os.environ["HOD_LOADER_DATA"] = os.path.join(%(top)r, %(name)r, "loader_data")
os.environ.pop("HOD_TEST_GAME_LIBRARY", None)   # (its list is beside its old lists)
sys.path.insert(0, %(tools)r)
from modloader import test_openhod_clear as C, modloader as ml
C.TOP = %(top)r
cfg, save = C.loader(%(name)r, True)
if not %(ready)r:
    os.remove(os.path.join(ml.DATA, "config.json"))
    from hodlib import openhodplace
    openhodplace.find = getattr(openhodplace, "find", None) and (lambda *a, **k: [])
ml.WAIT_NOTE = os.path.join(ml.DATA, "start_wait.json")
ml.ONLINE.data_dir = ml.DATA
ml.browse = lambda kind, initial="": open(os.path.join(C.TOP, "pick.txt"), encoding="utf-8").read()
if %(old)r:
    with open(os.path.join(ml.DATA, "rom_sources.json"), "w") as f:
        json.dump({"A2CE": os.path.join(C.TOP, "gone", "aria.gba")}, f)
sys.argv = ["modloader.py", "--no-browser", "--port", %(port)r]
ml.main()
'''

WAIT = """
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const until = async (f, n = 200) => { for (let i = 0; i < n; i++) { if (f()) return true; await sleep(100); } return false; };
const vis = (id) => { const e = document.getElementById(id); return !!e && e.getClientRects().length > 0; };
const row = (id) => { const e = document.querySelector(`[data-game="${id}"]`); return e ? e.innerText.replace(/\\s+/g, ' ') : ''; };
"""


def main():
    arg = lambda k: sys.argv[sys.argv.index(k) + 1] if k in sys.argv else None  # noqa: E731
    shots, games = arg("--shot"), arg("--games")
    top, profile, fails, procs = tempfile.mkdtemp(prefix="yourgames-"), tempfile.mkdtemp(prefix="yourgames-edge-"), [], []
    edge = None

    def check(c, w, detail=""):
        print(("ok   " if c else "FAIL ") + w + ("" if c or detail == "" else "  -> %r" % (detail,)))
        if not c:
            fails.append(w)

    def pick(p):
        with open(os.path.join(top, "pick.txt"), "w", encoding="utf-8") as f:
            f.write(p)

    def serve(name, ready, old):
        port = free_port()
        launcher = os.path.join(top, name + ".py")
        with open(launcher, "w", encoding="utf-8") as f:
            f.write(LAUNCHER % {"tools": TOOLS, "top": top, "port": str(port), "name": name, "ready": ready, "old": old})
        log = open(os.path.join(top, name + ".log"), "wb")
        procs.append(subprocess.Popen([sys.executable, "-I", launcher], cwd=ROOT, stdout=log, stderr=log))
        base = "http://127.0.0.1:%d" % port
        if wait_for(base + "/") is None:
            check(False, "the Mod Loader runs (%s)" % name, open(log.name, "rb").read()[-900:])
        return base
    try:
        roms = os.path.join(top, "roms")
        aos = T.put(roms + "/Aria of Sorrow (USA).gba", T.gba("A2CE"))
        T.put(roms + "/Dawn of Sorrow (Japan).nds", T.nds("ACVJ"))
        T.put(roms + "/Gekka no Yasoukyoku (Japan).iso", T.disc("DRACULA_X", "SLPM_860.23"))
        T.put(roms + "/Castlevania packed.7z", b"7z\xbc\xaf\x27\x1c")
        dbg = free_port()
        edge = subprocess.Popen([next(b for b in EDGE if os.path.isfile(b)), "--headless=new", "--disable-gpu", "--remote-debugging-port=%d" % dbg,
                                 "--user-data-dir=" + profile, "--window-size=1400,1000", "about:blank"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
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

        def go(url):
            ws.call("Page.navigate", url=url)
            time.sleep(1.5)
            js("await until(() => typeof YG !== 'undefined' && L.state);")

        def js(body):
            r = ws.call("Runtime.evaluate", expression="(async () => {%s%s})()" % (WAIT, body), awaitPromise=True, returnByValue=True)
            if r.get("exceptionDetails"):
                raise RuntimeError(json.dumps(r["exceptionDetails"])[:600])
            return (r.get("result") or {}).get("value")

        def shot(name):
            if shots:
                os.makedirs(shots, exist_ok=True)
                with open(os.path.join(shots, name), "wb") as f:
                    f.write(base64.b64decode(ws.call("Page.captureScreenshot", format="png")["data"]))

        # ---- no OpenHoD yet (R4)
        go(serve("none", False, False) + "/")
        r = js("await until(() => $('dlg-openhod').open); await sleep(2500); return {open: $('dlg-openhod').open, notice: vis('yg-banner'), due: (await api('/api/games/notice', {})).due};")
        check(r == {"open": True, "notice": False, "due": True}, "without an OpenHoD: only its set-up; the notice waits until that is done", r)

        # ---- with one, by somebody who updates (an old list, its file gone)
        base = serve("ready", True, True)
        go(base + "/")
        r = js("const on = await until(() => vis('yg-banner')); return {on, dialogs: document.querySelectorAll('dialog[open]').length, text: $('yg-banner').innerText};")
        check(r["on"] and r["dialogs"] == 0 and "Settings, Your games" in r["text"], "the notice comes, as a strip, also with an old list there", r)
        shot("1_notice.png")
        r = js("$('yg-open').click(); await until(() => document.querySelector('[data-game]')); return {banner: vis('yg-banner'), tab: $('su-tab-games').getAttribute('aria-selected'), aos: row('aos')};")
        check(not r["banner"] and r["tab"] == "true" and "Moved or deleted. It was at" in r["aos"], "its button opens the tab; the moved ROM is said, with where it was", r)
        pick(aos)
        r = js("document.querySelector('[data-game=\"aos\"] [data-yg=\"find\"]').click(); await until(() => /Linked/.test($('yg-msg').textContent)); return row('aos');")
        check("Moved" not in r and "Aria of Sorrow (USA).gba" in r, "Find it… puts the file in its place", r)
        pick(games or roms)
        r = js("""$('yg-search').click(); await until(() => /Found|Nothing new|No games|stopped/.test($('yg-result').innerText), 900);
                  return {text: $('yg-result').innerText, dos: row('dos'), sotn: row('sotn'), folders: $('yg-folders').innerText, busy: vis('yg-run')};""")
        shot("2_found.png")
        n = js("return [document.querySelectorAll('#yg-result input[data-path]').length, document.querySelectorAll('.yg-file [data-yg=\"remove\"]').length, $('yg-result').querySelector('[data-yg=\"link\"]').textContent];")
        check(n[0] >= 1 and n[1] == 1 and n[2].startswith("Link th"), "the search says what it found and links nothing yet", n)
        r2 = js("""$('yg-result').querySelector('[data-yg="link"]').click(); await until(() => /^Linked/.test($('yg-result').innerText));
                   return {text: $('yg-result').innerText, dos: row('dos'), sotn: row('sotn')};""")
        check(r2["text"].startswith("Linked: %d game file" % n[0]), "Link these links them", r2["text"])
        r.update(dos=r2["dos"], sotn=r2["sotn"])
        if not games:
            check("Castlevania packed.7z: packed as .7z" in r["text"] and "Gekka no Yasoukyoku" in r["text"], "a search says what is a wrong version and what can't be read", r["text"])
            check("LINKED" in r["dos"].upper() and "For level tiles it takes the USA version" in r["dos"], "a Japanese ROM: linked, and what needs another version", r["dos"])
            check("NOT LINKED" in r["sotn"].upper() and "Works with: USA" in r["sotn"], "a version nothing uses isn't offered", r["sotn"])
        check(not r["busy"] and "Searched:" in r["folders"], "the folder is remembered, the search is over", r)
        shot("2_your_games.png")
        js("$('yg-result').innerHTML = ''; $('dlg-setup').scrollTop = 0;")
        shot("3_your_games_list.png")
        r = js("const d = $('dlg-setup'); return {wide: d.scrollWidth > d.clientWidth, h: d.getBoundingClientRect().height <= innerHeight};")
        check(r == {"wide": False, "h": True}, "nothing runs out of the window", r)
        r = js("return (await api('/api/charbuild/frames')).linked_roms;")
        check(len(r) >= 1 and "Dawn of Sorrow" in r, "Build a character gets the linked DS ROMs", r)
        r = js("""const real = api, calls = []; L.resLinked = {id: 'm', linked: {rom: {path: 'D:/x <b>.gba', file: 'x <b>.gba'}}};
                  api = async (p, b) => { calls.push([p, b]); return {job: null, resources: {sources: []}}; };
                  const s = {id: 'rom', label: 'R', kind: 'gba-rom', state: 'missing', required: true, accepts: ['USA'], extensions: ['.gba'], hint: ''};
                  hmResRender('m', {sources: [s]}); const b = document.querySelectorAll('#ho-res [data-res-pick]');
                  const seen = [...b].map((x) => x.textContent); b[1].click(); await sleep(200); clearTimeout(L.resTimers.m); api = real;
                  return {seen, calls: calls.slice(0, 1), bold: document.querySelectorAll('#ho-res .ho-src span b').length};""")
        check(r["seen"] == ["Choose your copy…", "Use your linked copy"] and r["calls"] == [["/api/hodmods/resources/extract", {"id": "m", "source": "rom", "path": "D:/x <b>.gba"}]]
              and r["bold"] == 0, "a mod that needs a game: its own button, and the linked copy without a dialog", r)
        n = js("const n = document.querySelectorAll('.yg-file').length; document.querySelector('[data-game=\"aos\"] [data-yg=\"remove\"]').click(); await until(() => /removed/.test($('yg-msg').textContent)); return [n, document.querySelectorAll('.yg-file').length];")
        check(n[1] == n[0] - 1 and os.path.isfile(aos), "Remove forgets the link; the file stays", n)
        r = js("""const x = document.createElement('div'); x.innerHTML = '<button data-yg-open>a</button>'; document.body.append(x);
                  openSetup(); x.firstChild.click(); const at = vis('su-pane-games'); x.remove(); return at;""")
        check(r is True, "a mod's Your games… button opens the tab")
        r = js("$('su-tab-openhod').click(); await sleep(200); return {games: vis('su-pane-games'), old: vis('su-window'), open: $('dlg-setup').open};")
        check(r == {"games": False, "old": True, "open": True}, "the OpenHoD tab is what Settings was", r)
        js("$('su-close').click(); $('btn-settings').click();")
        check(js("return vis('su-window') && !vis('su-pane-games');"), "Settings opens on it")
        go(base + "/")
        check(js("await sleep(2500); return vis('yg-banner');") is False, "the notice doesn't come a second time")
        r = js("const x = await api('/api/state'); return !!x;")
        check(r, "the page's own look goes on")
    except Exception:  # noqa: BLE001
        import traceback
        check(False, "the test ends", traceback.format_exc()[-900:])
    finally:
        for p in ([edge] if edge else []) + procs:
            p.terminate()
            try:
                p.wait(10)
            except Exception:  # noqa: BLE001
                p.kill()
        time.sleep(0.5)
        shutil.rmtree(profile, ignore_errors=True)
        shutil.rmtree(top, ignore_errors=True)
    print("failures:", len(fails))
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
