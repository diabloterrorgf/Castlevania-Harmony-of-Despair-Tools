"""Headless Edge suite for "Make OpenHoD from your Xbox 360 files" (pc_make.py, static/makegame.js): made-up packages, a made-up compiler
(test_pc_make.py), everything in a temp folder, own PID on a spare port. The game itself is never started.

  py -3 -I tools/modloader/test_makegame_page.py        (or the .venv python, as the other page suites)
"""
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
sys.path[:0] = [TOOLS, os.path.join(ROOT, "docs", "start_here", "enemy_maker_scripts")]
from cdpshot import WS, EDGE  # noqa: E402
from modloader.test_charviewer_page import free_port, wait_for, PY  # noqa: E402

LAUNCHER = '''import hashlib, os, sys, time
sys.path.insert(0, %(tools)r)
from modloader import modloader as ml, pc_make, test_pc_make as T
from hodlib import gamepackages as G
program, patch = b"XEX2" * 900, b"XEXP" * 90
G.PROGRAM = {G.GAME: ("default.xex", hashlib.sha256(program).hexdigest()), G.UPDATE: ("default.xexp", hashlib.sha256(patch).hexdigest())}
T.write(os.path.join(%(files)r, "game"), T.package({"default.xex": program, "data/stage/s.bin": b"s" * 9000, "data/player_dll/soma.dll": b"soma"}, 0xD0000))
T.write(os.path.join(%(files)r, "tu"), T.package({"default.xexp": patch}, 0xB0000))
class Slow(T.Code):
    def _compile(self, folders, update):
        for n in range(50):
            self.progress(100 + n, 1000, "Compiling the game")
            if self.stop():
                raise pc_make.phone_code.Stopped()
            time.sleep(0.1)
        return super()._compile(folders, update)
pc_make.pc_code.Code = Slow
ml.DATA = %(data)r
os.makedirs(ml.DATA, exist_ok=True)
KIT = T.kit(os.path.join(ml.DATA, "openhod_kit"), "1.0", 100)
pc_make.find_kit = lambda: KIT
# No game but those made here: with HOD_PATHS_JSON (run_all_tests.py) the tests' shared one was found, and updated with the made-up build
ml.gamepaths.detect = lambda: {"exe": None, "content_root": None, "game_data": None, "layout": "defaults"}
real_update = pc_make.Maker._update
def update(self, exe):
    if not os.path.realpath(exe).startswith(os.path.realpath(os.path.dirname(ml.DATA)) + os.sep):
        raise pc_make.MakeError("the test would change a game that isn't its own: " + exe)
    return real_update(self, exe)
pc_make.Maker._update = update
ml.forkinstall.gamepaths.documents_folder = lambda: %(docs)r   # (never the player's own)
taken = ml.use_fork_copy
def play(exe):   # (the copy is used, and played at once)
    taken(exe)
    save = os.path.join(os.path.dirname(exe), "user", %(save)r)
    if os.path.isfile(save):
        open(save, "ab").write(b"+played")
ml.use_fork_copy = play
ml.WAIT_NOTE = os.path.join(ml.DATA, "start_wait.json")
ml.ONLINE.data_dir = ml.DATA
ml.game_running = lambda: False
ml.HODMODS.list = lambda cfg: []
ml.forkinstall.find_builds = lambda extra=None, default_places=True: []
ml.forkinstall.ship_steam = lambda folder, dll=None: ""
sys.argv = ["modloader.py", "--no-browser", "--port", %(port)r]
ml.main()
'''

SUITE = r"""
(async () => {
  const out = [], ok = (n, c, d) => out.push([n, !!c, d === undefined ? '' : String(d)]);
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
  const until = async (f) => { for (let i = 0; i < 150 && !f(); i++) await sleep(100); return f(); };
  await until(() => typeof L !== 'undefined' && L.state);
  const asked = [];
  window.confirm = (t) => { asked.push(t); return true; };
  openSetup();
  await until(() => $('dlg-openhod').open);
  await $('btn-fork-install').onclick();
  ok('the part is there', await until(() => !$('mg').classList.contains('hidden')));
  ok('without an OpenHoD a new copy is chosen', $('mg-what').value === 'new');
  if ($('mg-what').value !== 'new' || L.state.configured) return out;   // (another game was found: nothing is done to it)
  ok('nothing to make before a check, no update without a copy', $('mg-go').disabled && $('mg-what').options[1].disabled);
  $('mg-files').value = __FILES__;
  await $('mg-look').onclick();
  ok('a missing new folder is said', $('mg-msg').textContent.includes('new folder'), $('mg-msg').textContent);
  $('mg-dest').value = __DEST__; $('mg-save-loc').value = 'install';
  await $('mg-look').onclick();
  ok('checked: ready, with the space', !$('mg-go').disabled && $('mg-lines').textContent.includes('MB needed'), $('mg-msg').textContent + $('mg-lines').textContent);
  $('mg-files').onchange();
  ok('another folder has to be checked again', $('mg-go').disabled);
  await $('mg-look').onclick();
  $('mg-go').onclick();
  ok('it says how far it is', await until(() => $('mg-step').textContent.includes('Compiling')) && !$('mg-run').classList.contains('hidden'), $('mg-step').textContent);
  $('mg-stop').onclick();
  ok('the saves in Documents are asked about at the press, not at the end', asked.length === 1 && asked[0].includes(__DOCS__), asked.join(' | '));
  ok('it stops and can go on', await until(() => $('mg-msg').textContent.startsWith('Stopped')) && !$('mg-go').disabled, $('mg-msg').textContent);
  $('mg-go').onclick();
  await until(() => !$('mg-run').classList.contains('hidden') && $('mg-step').textContent.includes('Compiling'));
  $('fi-close').onclick();
  await sleep(500);
  await $('btn-fork-install').onclick();
  ok('closed and opened: still running', await until(() => !$('mg-run').classList.contains('hidden')));
  $('fi-close').onclick();   // (it ends while this window is closed; the first window is open under it)
  ok('the first window closes, the new game is in use', await until(() => !$('dlg-openhod').open && L.state.config.exe.startsWith(__DEST__)), L.state.config.exe);
  openSetup();
  await $('btn-fork-install').onclick();
  ok('made', await until(() => $('mg-msg').textContent.includes('OpenHoD is ready')), $('mg-msg').textContent);
  $('fi-close').onclick();
  await $('btn-fork-install').onclick();
  ok('asked again when it went on, never after it', asked.length === 2, asked.join(' | '));
  ok('the Mod Loader uses the copy: updating it is chosen beforehand', await until(() => $('mg-what').value === 'update' && !$('mg-what').options[1].disabled) && $('mg-dest-row').classList.contains('hidden'));
  $('mg-what').value = 'new'; $('mg-what').onchange();
  $('fi-close').onclick();
  await $('btn-fork-install').onclick();
  await sleep(500);
  ok('the player\'s own choice stays when the window is opened again', $('mg-what').value === 'new');
  asked.length = 0;
  $('mg-dest').value = __DEST__ + '2'; $('mg-save-loc').value = 'install';
  await $('mg-look').onclick();
  $('mg-save-loc').value = 'documents'; window.confirm = (t) => { asked.push(t); return false; };
  await $('mg-go').onclick();
  ok('Documents chosen, files in it: it says what is not copied, and Cancel begins nothing', asked.length === 1 && asked[0].includes(__DEST__ + '\\user') && asked[0].includes('not copied') && $('mg-msg').textContent.includes('Nothing was begun') && !$('mg-go').disabled, asked.join(' | '));
  $('mg-save-loc').value = 'install'; window.confirm = (t) => { asked.push(t); return true; }; asked.length = 0;
  $('mg-go').onclick();
  ok('another new copy is made', await until(() => $('mg-msg').textContent.includes('OpenHoD is ready') && $('mg-msg').textContent.includes(__DEST__ + '2')), $('mg-msg').textContent);
  ok('the saves of the OpenHoD in use are asked about first', asked.length === 1 && asked[0].includes(__DEST__ + '\\user'), asked.join(' | '));
  ok('its note names the folder where they are now', $('mg-lines').textContent.includes(__DEST__ + '2\\user') && !$('mg-lines').textContent.includes('making'), $('mg-lines').textContent);
  await until(() => L.state.config.exe.startsWith(__DEST__ + '2'));
  $('fi-close').onclick();
  await $('btn-fork-install').onclick();
  ok('Settings, open under it, holds the new game', await until(() => $('su-place').textContent === __DEST__ + '2'), $('su-place').textContent);
  ok('and updating that one is chosen next', await until(() => $('mg-what').value === 'update'));
  $('mg-what').onchange();
  await $('mg-look').onclick();
  ok('up to date', $('mg-msg').textContent.includes('up to date') && $('mg-go').disabled, $('mg-msg').textContent);
  ok('the size of the parts', await until(() => $('mg-size').textContent.includes('MB')), $('mg-size').textContent);
  await $('mg-remove').onclick();
  ok('deleted; the compiler stays', await until(() => $('mg-kept').classList.contains('hidden')) && !$('mg').classList.contains('hidden') && $('mg-msg').textContent.includes('deleted'), $('mg-msg').textContent);
  return out;
})()
"""


def main():
    lp, dbg, fails, proc, edge = free_port(), free_port(), [], None, None
    profile, data = tempfile.mkdtemp(prefix="hodmg-suite-"), tempfile.mkdtemp(prefix="hodmg-data-")
    dest, files, docs = os.path.join(data, "OpenHoD"), os.path.join(data, "files"), os.path.join(data, "docs")
    save = os.path.join("B13EBABEBABEBABE", "58410A7A", "00000001", "dchd_savedata", "savedata.dat")
    old = os.path.join(docs, "harmonyrecomp", save)
    os.makedirs(os.path.dirname(old))
    with open(old, "wb") as f:
        f.write(b"old")

    def read(path):
        return open(path, "rb").read() if os.path.isfile(path) else None

    def check(c, w):
        print(("ok   " if c else "FAIL ") + w)
        if not c:
            fails.append(w)

    launcher = os.path.join(data, "launch_loader.py")
    with open(launcher, "w", encoding="utf-8") as f:
        f.write(LAUNCHER % {"tools": TOOLS, "data": os.path.join(data, "loader_data"), "files": files, "docs": docs, "save": save, "port": str(lp)})
    try:
        proc = subprocess.Popen([PY, launcher], cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        base = "http://127.0.0.1:%d" % lp
        page = wait_for(base + "/")
        check(page is not None and b'id="mg-files"' in page, "the page has the part")
        if page is None:
            return 1
        browser = next(b for b in EDGE if os.path.isfile(b))
        edge = subprocess.Popen([browser, "--headless=new", "--disable-gpu", "--remote-debugging-port=%d" % dbg, "--user-data-dir=" + profile,
                                 "--window-size=1400,900", "about:blank"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        target = None
        for _ in range(100):
            try:
                target = next(t for t in json.load(urllib.request.urlopen("http://127.0.0.1:%d/json/list" % dbg, timeout=2)) if t.get("type") == "page")
                break
            except Exception:  # noqa: BLE001
                time.sleep(0.2)
        ws = WS(target["webSocketDebuggerUrl"])
        ws.call("Page.enable")
        ws.call("Page.navigate", url=base + "/")
        time.sleep(2)
        r = ws.call("Runtime.evaluate", expression=SUITE.replace("__FILES__", json.dumps(files)).replace("__DEST__", json.dumps(dest)).replace("__DOCS__", json.dumps(docs)),
                    awaitPromise=True, returnByValue=True, timeout=120000)
        val = r.get("result", {}).get("value")
        for name, good, detail in val if isinstance(val, list) else [("the in-page suite gave a result", False, str(r)[:400])]:
            check(good, name + ("" if good else " (%s)" % detail[:300]))
        check(os.path.isfile(os.path.join(dest, "openhod_game.dll")), "the copy is there, also after the removal")
        first, second = [read(os.path.join(d, "user", save)) for d in (dest, dest + "2")]
        check(first == b"old+played", "the saves came along though the window was closed at the end (%s)" % first)
        check(second == b"old+played+played", "the second copy has the first one's saves, not the older ones in Documents (%s)" % second)
        check(read(old) == b"old", "those in Documents are as they were")
    finally:
        for p in (edge, proc):
            if p:
                p.terminate()
                try:
                    p.wait(10)
                except Exception:  # noqa: BLE001
                    p.kill()
        shutil.rmtree(profile, ignore_errors=True)
        shutil.rmtree(data, ignore_errors=True)
    print("%s: %d failed" % ("FAIL" if fails else "PASS", len(fails)))
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
