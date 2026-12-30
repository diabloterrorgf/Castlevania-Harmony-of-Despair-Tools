"""The guide's pictures of New mod..., Mod log..., the music pages and OpenHoD's install, made with headless Edge from the
tools' own pages. Everything lives in a temporary folder, no game is started or changed, and the folders shown are examples
(D:\\...), so no name or path of this PC gets into a picture.
  .venv/Scripts/python.exe -I docs/guide/make_shots.py [OUT FOLDER]      (default: docs/guide/shots)"""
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
TOOLS = os.path.join(ROOT, "tools")
sys.path.insert(0, os.path.join(ROOT, "tools"))
sys.path.insert(0, TOOLS)
from cdpshot import EDGE, WS, tie_children_to_me  # noqa: E402
from modloader import proxylog  # noqa: E402
from modloader.test_charviewer_page import free_port, wait_for  # noqa: E402

LOADER = """import os, sys
os.environ["HOD_LOADER_DATA"] = %(tmp)r + "/loader_data"   # (before the import: its folders are made from it)
sys.path.insert(0, %(tools)r)
from hodlib import dialogs
dialogs.show_folder = lambda *a, **k: None   # (Make would open the new folder)
from modloader import modloader as ml
ml.DATA = %(tmp)r + "/loader_data"
os.makedirs(ml.DATA, exist_ok=True)
ml.config = lambda: {}
ml.openhodplace.find = lambda *a, **k: []   # (never an OpenHoD of this PC in a picture)
state = ml.state
ml.state = lambda *a, **k: dict(state(*a, **k), music_packs=ml.music_state({}, []))   # (without a game the list stays empty)
ml.WAIT_NOTE = os.path.join(ml.DATA, "start_wait.json")
ml.ONLINE.data_dir = ml.DATA
sys.argv = ["modloader.py", "--no-browser", "--port", %(port)r]
ml.main()
"""
EDITOR = """import os, sys
sys.path.insert(0, %(tools)r)
tmp = %(tmp)r
from hodlib import music, musicpack
music.ROOT = os.path.join(tmp, "music")
musicpack.DRAFTS = os.path.join(tmp, "packs")
musicpack.EXPORTS = os.path.join(tmp, "packs", "exports")
musicpack.ROMS_FILE = os.path.join(tmp, "packs", "roms.json")
from editor import musicmaker, server
musicmaker.REF_CACHE = os.path.join(tmp, "packs", "reference")
server.LIB, server.PROJECTS = os.path.join(tmp, "lib"), os.path.join(tmp, "projects")
server.add_example_levels = lambda: []
server.play_save_recover_at_start = lambda: None
sys.argv = ["server.py", "--port", %(port)r]
server.main()
"""
READY = """for (let i = 0; i < 100 && !(typeof L !== 'undefined' && L.state); i++) await new Promise((r) => setTimeout(r, 100));
  openOpenHoD = () => {};   // (without a game the first window comes back at every look)
  for (const d of document.querySelectorAll('dialog[open]')) d.close();
  const $ = (id) => document.getElementById(id), nap = (ms) => new Promise((r) => setTimeout(r, ms));
  const box = (e, pad = 0) => { const b = e.getBoundingClientRect(); return [b.x - pad, b.y - pad, b.width + 2 * pad, b.height + 2 * pad]; };
  const example = (e) => { e.textContent = e.textContent.split(TMP.split('/').join('\\\\')).join('D:\\\\Mods'); };
"""
NEWMOD = """await $('btn-newmod').onclick(); await nap(300);
  $('nm-kind').value = 'script'; $('nm-name').value = 'my-first-mod'; $('nm-title').value = 'My first mod'; $('nm-folder').value = TMP;
  await $('nm-make').onclick();
  $('nm-name').value = 'my-first-mod'; $('nm-title').value = 'My first mod'; $('nm-folder').value = 'D:\\\\Mods'; $('nm-mod').value = 'D:\\\\Mods\\\\my-first-mod';
  example($('nm-msg')); example($('status')); document.activeElement.blur(); return box($('dlg-newmod'));"""
LOG = """const real = window.fetch; window.fetch = async (u, o) => String(u).startsWith('/api/proxylog') ? new Response(JSON.stringify(
    { lines: LG.offset ? [] : LINES, offset: 1, file: 'game_logs/1/OpenHoD.log', openhod: true, exists: true, size: 4096, mtime: Date.now() / 1000 }),
    { status: 200, headers: { 'Content-Type': 'application/json' } }) : real(u, o);
  const was = api; api = async (p, b) => p === '/api/hodmods/reloadable' ? { mods: [{ id: 'my-first-mod', title: 'My first mod', when: 'stage' }] } : was(p, b);
  $('btn-log').onclick(); await nap(600); document.activeElement.blur(); return box($('dlg-log'));"""
OPENHOD = """const was = api; api = async (p, b) => p !== '/api/makegame' ? was(p, b) : b.action === 'look' ? { ok: true, ready: true, text: 'Ready.', lines: MAKE } :
    { ok: true, here: true, size: 0, running: false, done: 0, whole: 1, what: '', result: null, failed: '', stopped: false };   // (these tools have no kit: what pc_make.py answers with one)
  await $('btn-fork-install').onclick(); await nap(500);
  $('mg-what').value = 'new'; $('mg-files').value = 'D:\\\\Xbox 360 files'; $('mg-dest').value = 'D:\\\\Games\\\\OpenHoD'; $('mg-files').onchange();
  await $('mg-look').onclick(); await nap(300);
  document.activeElement.blur(); $('dlg-forkinstall').scrollTop = 0; const d = box($('dlg-forkinstall')), e = $('mg-lines').getBoundingClientRect();
  return [d[0], d[1], d[2], e.bottom + 12 - d[1]];   // (its upper part: making the game)"""
MAKE = ["Game: found", "Title update 2: found", "DLC: Pyramid stage, Origins stage, Julius, Maria, Richter",   # (pc_make.py _look and gamepackages.py sort_out)
        "The game's program is made on this PC from your files, once. That takes a few minutes on a fast PC and up to half an hour on a slow one. "
        "Shortly after it began, this page says how long is left. You can stop at any time and go on later.",
        "Space on drive D: 2156 MB needed, 184320 MB free."]
PANEL = """await api('/api/music/add', { path: TMP + '/pack.hodmusic' }); await refresh();
  L.state.configured = true; renderMusic(); if ($('dlg-setup').open) $('dlg-setup').close();
  const p = $('other-pane'), head = $('btn-music-add').closest('.pane-head'); head.scrollIntoView({ block: 'end' }); await nap(300);
  $('music').scrollIntoView({ block: 'end' }); await nap(200); const a = head.getBoundingClientRect(), b = p.getBoundingClientRect(), c = $('music').lastElementChild.getBoundingClientRect();
  return [b.x, a.y - 4, b.width, Math.min(c.bottom, b.bottom) - a.y + 12];"""
MUSIC = """const $ = (id) => document.getElementById(id), nap = (ms) => new Promise((r) => setTimeout(r, ms));
  const type = (id, v) => { $(id).value = v; $(id).dispatchEvent(new Event('input', { bubbles: true })); };
  for (let i = 0; i < 100 && !M.state; i++) await nap(100);
  await $('mp-new').onclick(); await nap(300);
  type('mp-author', 'Your name'); type('mp-summary', 'Two or three words about the music.'); await nap(1500);
  await $('mp-lib-add').onclick(); await nap(800);
  await $('mp-export').onclick(); await nap(800); document.activeElement.blur();
  return [0, 0, innerWidth, $('mp-export-msg').getBoundingClientRect().bottom + 14];"""
LINES = [   # (what New mod...'s script starter writes with Debug on: the form of the lines from `hodtools test -v`)
    "my-first-mod: debug mode on (log cap 1 MB, hod.debug calls on)",
    "my-first-mod: [info] 0.000 t=0 - - main:7: Hello from my-first-mod",
    "my-first-mod: [info] 1.004 t=60 - - main:19: my-first-mod: one second after the load",
    "my-first-mod: [info] 24.617 t=1477 - stage_start main:15: my-first-mod: stage started, 1 player(s)",
]


def main():
    out = os.path.abspath(sys.argv[1]) if len(sys.argv) > 1 else os.path.join(HERE, "shots")
    tie_children_to_me()
    tmp, procs = tempfile.mkdtemp(prefix="guide-shots-").replace(os.sep, "/"), []
    try:
        for d in ("lib", "projects", "music", "packs/exports", "profile"):
            os.makedirs(os.path.join(tmp, d))
        with open(os.path.join(tmp, "lib", "index.json"), "w") as f:
            f.write("{}")
        ex = os.path.join(ROOT, "examples", "music")
        for n in os.listdir(ex):
            shutil.copy(os.path.join(ex, n), os.path.join(tmp, "music", n))
        ports = {}
        for name, text in (("loader", LOADER), ("editor", EDITOR)):
            ports[name] = free_port()
            p = os.path.join(tmp, name + "_start.py")
            with open(p, "w", encoding="utf-8") as f:
                f.write(text % {"tools": TOOLS, "tmp": tmp, "port": str(ports[name])})
            procs.append(subprocess.Popen([sys.executable, p], cwd=ROOT, stdout=subprocess.DEVNULL, stderr=open(os.path.join(tmp, name + ".err"), "wb")))
        for name in ports:
            if wait_for("http://127.0.0.1:%d/" % ports[name]) is None:
                raise SystemExit("%s doesn't start: %s" % (name, open(os.path.join(tmp, name + ".err"), encoding="utf-8", errors="replace").read()[-800:]))
        dbg = free_port()
        procs.append(subprocess.Popen([next(b for b in EDGE if os.path.isfile(b)), "--headless=new", "--disable-gpu", "--hide-scrollbars",
                                       "--remote-debugging-port=%d" % dbg, "--user-data-dir=" + tmp + "/profile", "about:blank"],
                                      stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL))
        tabs = json.loads(wait_for("http://127.0.0.1:%d/json/list" % dbg) or b"[]")
        ws = WS(next(t for t in tabs if t.get("type") == "page")["webSocketDebuggerUrl"])
        ws.call("Page.enable")

        def page(url, js, name=None, w=1280, h=900):
            ws.call("Emulation.setDeviceMetricsOverride", width=w, height=h, deviceScaleFactor=1.5, mobile=False)
            if url:
                ws.call("Page.navigate", url=url)
                time.sleep(2)
            head = "const TMP = %s, MAKE = %s, LINES = %s;\n" % (json.dumps(tmp), json.dumps(MAKE), json.dumps([proxylog.parse_line(x, {"my-first-mod"}) for x in LINES]))
            r = ws.call("Runtime.evaluate", expression="(async () => {%s%s\n})()" % (head, js), awaitPromise=True, returnByValue=True)
            v = r.get("result", {}).get("value")
            if v is None or "exceptionDetails" in r:
                raise SystemExit("%s: %s" % (name, str(r)[:900]))
            if name:
                left = ws.call("Runtime.evaluate", expression="document.body.innerText + [...document.querySelectorAll('input')].map((e) => e.value).join(' ')", returnByValue=True)["result"]["value"]
                for bad in (os.path.basename(os.path.expanduser("~")), "Users", os.path.basename(tmp), "Discord: "):   # (the last: a user name of somebody we thank)
                    if bad.lower() in left.lower():
                        raise SystemExit("%s: the page shows %r: %s" % (name, bad, left[max(left.lower().find(bad.lower()) - 80, 0):][:200]))
                x, y, cw, ch = v
                shot = ws.call("Page.captureScreenshot", format="jpeg", quality=88, clip={"x": max(x, 0), "y": max(y, 0), "width": cw, "height": ch, "scale": 1})
                with open(os.path.join(out, name + ".jpg"), "wb") as f:
                    f.write(base64.b64decode(shot["data"]))
                print(name, [round(a) for a in v])
            return v
        ed, lo = "http://127.0.0.1:%d" % ports["editor"], "http://127.0.0.1:%d/" % ports["loader"]
        page(ed + "/music", MUSIC, "musicpack", 1280, 1000)
        made = [n for n in os.listdir(os.path.join(tmp, "packs", "exports")) if n.endswith(".hodmusic")]
        shutil.copy(os.path.join(tmp, "packs", "exports", made[0]), os.path.join(tmp, "pack.hodmusic"))
        page(lo, READY + PANEL, "musicpanel", 1280, 1100)
        page(lo, READY + NEWMOD, "newmod")
        page(lo, READY + LOG, "modlog", 1100, 480)
        page(lo, READY + OPENHOD, "openhod")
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
