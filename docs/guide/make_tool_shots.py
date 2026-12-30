"""The guide's pictures of the Level Editor, the Mod Loader and the Enemy Maker with a game in them (make_shots.py makes the ones that
need none), with headless Edge from the tools' own pages. Everything runs in a copy in a temporary folder: these tools, the
editor's library and the OpenHoD install it is given (both only read). No game is started.
  .venv/Scripts/python.exe -I docs/guide/make_tool_shots.py OPENHOD_FOLDER LIBRARY_FOLDER [OUT FOLDER]
Without OUT FOLDER they go where the guide takes them from."""
import base64
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(ROOT, "tools"))
sys.path.insert(0, os.path.join(ROOT, "tools"))
from cdpshot import EDGE, WS, tie_children_to_me  # noqa: E402
from modloader.test_charviewer_page import free_port, wait_for  # noqa: E402

WICK = os.path.join(ROOT, "docs", "research", "new_enemy_walkthrough")
PROGRAMS = {
    "loader": """import os, sys
sys.path.insert(0, %(root)r + "/tools")
from modloader import modloader as ml
ml.WAIT_NOTE = os.path.join(ml.DATA, "start_wait.json")
sys.argv = ["modloader.py", "--no-browser", "--port", %(port)r]
ml.main()
""",
    "editor": """import os, sys
sys.path.insert(0, %(root)r + "/tools")
from editor import server
server.play_save_recover_at_start = lambda: None
sys.argv = ["server.py", "--port", %(port)r]
server.main()
"""}
HEAD = """const $ = (id) => document.getElementById(id), nap = (ms) => new Promise((r) => setTimeout(r, ms));
  const box = (e, p = 0) => { const b = e.getBoundingClientRect(); return [b.x - p, b.y - p, b.width + 2 * p, b.height + 2 * p]; };
  const type = (e, v) => { e.value = v; for (const n of ['input', 'change']) e.dispatchEvent(new Event(n, { bubbles: true })); };
  const file = (e, name, b64) => { const d = new DataTransfer(), s = atob(b64); d.items.add(new File([Uint8Array.from(s, (c) => c.charCodeAt(0))], name, { type: 'image/png' }));
    e.files = d.files; e.dispatchEvent(new Event('change', { bubbles: true })); };
"""
OPEN = """for (let i = 0; i < 200 && !(S.index && S.index.enemies !== undefined || S.ready); i++) await nap(100);
  await nap(1500); type($('sel-project'), [...$('sel-project').options].find((o) => o.textContent.includes('Example Castle')).value); await nap(4000);
  for (const d of document.querySelectorAll('dialog[open]')) d.close();
  $('btn-fit').click(); await nap(1500); status('');"""
MAIN = OPEN + """setLayer('fg'); await nap(1500); document.activeElement.blur(); return [0, 0, innerWidth, innerHeight];"""
ENEMY = """setLayer('enemies'); S.sel = { kind: 'enemy', i: S.project.normal.enemies.findIndex((e) => e.name === 'axe_am') }; showProps();
  document.body.dispatchEvent(new KeyboardEvent('keydown', { key: 'F', code: 'KeyF', shiftKey: true, bubbles: true })); await nap(1500);
  status(''); document.activeElement.blur(); const b = $('props-kind').closest('aside, .inspector, #right') || $('p-name').closest('aside'), q = b.getBoundingClientRect();
  return [q.x - 640, q.y, q.width + 640, Math.min(q.height, 860)];"""
SETTINGS = """S.sel = null; $('btn-level').click(); await nap(1500); document.activeElement.blur(); const d = box($('l-name').closest('dialog')), e = $('l-surv-note').getBoundingClientRect();
  return [d[0], d[1], d[2], e.bottom + 10 - d[1]];   // (its upper part: the whole is longer than a page)"""
LOADER = """for (let i = 0; i < 100 && !(typeof L !== 'undefined' && L.state); i++) await nap(100);
  for (let i = 0; i < 200 && $('set-code').classList.contains('hidden'); i++) await nap(100);   // (worked out after the page is there)
  await nap(1500); for (const d of document.querySelectorAll('dialog[open]')) d.close();
  document.activeElement.blur(); return [0, 0, innerWidth, innerHeight];"""
MADE = """for (let i = 0; i < 200 && !(S.lib && $('em-base').options.length); i++) await nap(100);
  await nap(1000); type($('em-kind'), 'clone'); await nap(300);
  type($('em-base'), [...$('em-base').options].find((o) => o.textContent.startsWith('R. Fish Man')).value); await nap(300);
  $('em-new').click(); await nap(3500); document.activeElement.blur(); return [0, 0, innerWidth, innerHeight];"""
NAMED = """const up = (e, k) => file(e, k + '.png', FILES[k]);
  up($('a-pages').querySelector('input[type=file]'), 'page'); await nap(2500);
  for (const [n, c] of COLOURS) { const e = [...document.querySelectorAll('#a-swatches input.sw')].find((x) => x.dataset.k.endsWith(':' + n)); e.value = c; e.dispatchEvent(new Event('change', { bubbles: true })); }
  type($('f-name'), 'Wickwalker (example)'); type($('f-desc'), 'A castle candle that burned so long its wax learned to walk. It spits embers at intruders.');
  for (const [k, v] of Object.entries({ hp: 60, attack: 18, defense: 4, defense2: 4, points: 450 })) type(document.querySelector(`#f-stats [data-k="${k}"]`), v);
  for (const [k, t, c] of [['common', 'Potion', 10], ['rare', 'Holy Water', 4], ['soul', 'Fire Demon', 2]]) {
    const s = document.querySelector(`.em-drops select[data-k="${k}"]`); type(s, [...s.options].find((o) => o.textContent.startsWith(t)).value);
    type(document.querySelector(`.em-drops input[data-c="${k}_chance"]`), c); }
  const want = { Fire: 100, Poison: 100, Ice: -50, Strike: -25 };
  for (const l of document.querySelectorAll('#f-resist label')) type(l.querySelector('input'), want[l.firstChild.textContent.trim()] || 0);
  up($('f-portrait-file'), 'portrait'); await nap(1500);
  type($('pv-anim'), [...$('pv-anim').options].find((o) => o.textContent.startsWith('walk')).value); await nap(1200);
  $('em-save').click(); await nap(2500); document.activeElement.blur(); return [0, 0, innerWidth, innerHeight];"""
PLACED = OPEN + """setLayer('enemies'); $('btn-custom-enemies').click(); await nap(1500);
  type($('ce-lib'), [...$('ce-lib').options].find((o) => o.textContent.includes('Wickwalker')).value); $('ce-lib-add').click(); await nap(2500);
  for (const d of document.querySelectorAll('dialog[open]')) d.close();
  const c = S.project.custom_enemies[S.project.custom_enemies.length - 1], a = S.project.normal.enemies.find((e) => e.name === 'axe_am');
  S.project.normal.enemies.push(Object.assign({}, a, { x: a.x + 2 * 96, y: a.y + 23, name: '@' + c.id, flags: 0, params: '0000000000000000' }));
  S.sel = { kind: 'enemy', i: S.project.normal.enemies.length - 1 }; touch(); showProps(); await nap(2500);
  document.body.dispatchEvent(new KeyboardEvent('keydown', { key: 'F', code: 'KeyF', shiftKey: true, bubbles: true })); await nap(2000);
  status(''); document.activeElement.blur(); return [0, 0, innerWidth, innerHeight];"""

def main():
    game, library = (os.path.abspath(a) for a in sys.argv[1:3])
    out = os.path.abspath(sys.argv[3]) if len(sys.argv) > 3 else None
    tie_children_to_me()
    tmp = tempfile.mkdtemp(prefix="guide-tools-")
    procs = []
    try:
        root, copy = os.path.join(tmp, "HoD Tools"), os.path.join(tmp, "OpenHoD")
        shutil.copytree(os.path.join(ROOT, "tools"), os.path.join(root, "tools"), ignore=shutil.ignore_patterns("__pycache__", "loader_data", "recompfork"))
        shutil.copytree(library, os.path.join(root, "library"))
        shutil.copytree(os.path.join(ROOT, "examples", "music"), os.path.join(root, "projects", "music"))
        shutil.copy2(os.path.join(ROOT, "examples", "Example Castle.json"), os.path.join(root, "projects"))   # (the editor fills in its parts of the game)
        shutil.copy2(os.path.join(ROOT, "CHANGELOG.md"), root)
        os.makedirs(copy)
        for n in ("OpenHoD.exe", "openhod.json", "openhod-files.json", "OpenHoD.toml"):
            shutil.copy2(os.path.join(game, n), copy)
        for n in ("assets", "user"):
            shutil.copytree(os.path.join(game, n), os.path.join(copy, n))
        with open(os.path.join(root, "paths.json"), "w", encoding="utf-8") as f:
            json.dump({"exe": os.path.join(copy, "OpenHoD.exe"), "game_data": os.path.join(copy, "assets"), "content_root": os.path.join(copy, "user")}, f)
        ports = {}
        for name, text in PROGRAMS.items():
            ports[name] = free_port()
            p = os.path.join(tmp, name + ".py")
            with open(p, "w", encoding="utf-8") as f:
                f.write(text % {"root": root.replace(os.sep, "/"), "port": str(ports[name])})
            env = {k: v for k, v in os.environ.items() if not k.startswith("HOD_")}
            procs.append(subprocess.Popen([sys.executable, p], cwd=root, env=env, stdout=subprocess.DEVNULL, stderr=open(os.path.join(tmp, name + ".err"), "wb")))
        for name in ports:
            if wait_for("http://127.0.0.1:%d/" % ports[name]) is None:
                raise SystemExit("%s doesn't start: %s" % (name, open(os.path.join(tmp, name + ".err"), encoding="utf-8", errors="replace").read()[-800:]))
        dbg = free_port()
        procs.append(subprocess.Popen([next(b for b in EDGE if os.path.isfile(b)), "--headless=new", "--disable-gpu", "--hide-scrollbars", "--force-dark-mode",
                                       "--remote-debugging-port=%d" % dbg, "--user-data-dir=" + os.path.join(tmp, "profile"), "about:blank"],
                                      stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL))
        tabs = json.loads(wait_for("http://127.0.0.1:%d/json/list" % dbg) or b"[]")
        ws = WS(next(t for t in tabs if t.get("type") == "page")["webSocketDebuggerUrl"])
        ws.call("Page.enable")
        files = {}
        for k, n in (("page", "f_FCfishman_wickwalker.png"), ("portrait", "wickwalker_portrait.png")):
            with open(os.path.join(WICK, n), "rb") as f:
                files[k] = base64.b64encode(f.read()).decode()
        with open(os.path.join(WICK, "wickwalker_palette.txt"), encoding="utf-8") as f:
            colours = [(int(w[0]), w[1]) for w in (ln.split() for ln in f if ln.strip() and not ln.startswith("#"))]
        head = HEAD + "const FILES = %s, COLOURS = %s;\n" % (json.dumps(files), json.dumps(colours))

        def page(url, js, to=None, w=1440, h=900, dsf=1.0):
            ws.call("Emulation.setDeviceMetricsOverride", width=w, height=h, deviceScaleFactor=dsf, mobile=False)
            if url:
                ws.call("Page.navigate", url=url)
                time.sleep(2)
            r = ws.call("Runtime.evaluate", expression="(async () => {%s%s\n})()" % (head, js), awaitPromise=True, returnByValue=True)
            v = r.get("result", {}).get("value")
            if v is None or "exceptionDetails" in r:
                raise SystemExit("%s: %s" % (to, str(r)[:900]))
            if to:
                left = ws.call("Runtime.evaluate", expression="document.body.innerText + [...document.querySelectorAll('input')].map((e) => e.value).join(' ')", returnByValue=True)["result"]["value"]
                for bad in (os.path.basename(os.path.expanduser("~")), "Users", os.path.basename(tmp), "Discord: "):   # (the last: a user name of somebody we thank)
                    if bad.lower() in left.lower():
                        raise SystemExit("%s: the page shows %r: %s" % (to, bad, left[max(left.lower().find(bad.lower()) - 80, 0):][:200]))
                x, y, cw, ch = v
                png = to.endswith(".png")
                shot = ws.call("Page.captureScreenshot", format="png" if png else "jpeg", **({} if png else {"quality": 88}), clip={"x": max(x, 0), "y": max(y, 0), "width": cw, "height": ch, "scale": 1})
                p = os.path.join(out, os.path.basename(to)) if out else os.path.join(ROOT, *to.split("/"))
                with open(p, "wb") as f:
                    f.write(base64.b64decode(shot["data"]))
                print(to, [round(a) for a in v], flush=True)
            return v
        ed, lo = "http://127.0.0.1:%d" % ports["editor"], "http://127.0.0.1:%d/" % ports["loader"]
        shots = "docs/guide/shots/"
        page(lo, LOADER, shots + "loader.jpg", 1600, 900)
        page(ed + "/", MAIN, shots + "main.jpg", 1640, 950)
        page(None, ENEMY, shots + "enemy.jpg", 1640, 950)
        page(None, SETTINGS, shots + "settings.jpg", 1640, 1900)
        walk = "docs/research/new_enemy_walkthrough/"
        page(ed + "/enemies", MADE, walk + "03_new_enemy_made.png", 1476, 908)
        page(None, NAMED, walk + "07_name_stats_drops.png", 1476, 908)
        page(ed + "/", PLACED, walk + "16_wickwalker_placed.png", 1640, 950)
    finally:
        for p in reversed(procs):
            p.terminate()
            try:
                p.wait(10)
            except subprocess.TimeoutExpired:
                p.kill()
        for _ in range(20):
            shutil.rmtree(tmp, ignore_errors=True)
            if not os.path.exists(tmp):
                break
            time.sleep(0.5)


if __name__ == "__main__":
    main()
