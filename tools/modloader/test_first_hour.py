"""The first hour's faults (2026-12-22, a walk through HoD Tools as a new player): the OpenHoD
install's messages and lists (the first window: test_first_openhod.py), Settings after an install, the needed mod planned
with Practice mode, and the editor's and paths.json's messages. Offline part, then headless Edge on the Mod Loader's page with a stand-in game.
  .venv/Scripts/python.exe -I tools/modloader/test_first_hour.py"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from test_newmod_page import EDGE, LAUNCHER, ROOT, TOOLS, WS, free_port, wait_for  # noqa: E402
sys.path.insert(0, TOOLS)
from hodlib import chapterpack, gamepaths  # noqa: E402
from modloader import forkinstall  # noqa: E402
from modloader import modloader as ml  # noqa: E402

FAILS = []


def check(c, what, detail=""):
    print(("ok   " if c else "FAIL ") + what + ("" if c else " (%s)" % str(detail)[:300]))
    if not c:
        FAILS.append(what)


def refused(fn, *a, **k):
    try:
        fn(*a, **k)
    except (chapterpack.PackError, forkinstall.InstallError) as e:
        return str(e)
    return ""


def offline(tmp):
    gd = os.path.join(tmp, "gd")
    os.makedirs(os.path.join(gd, "data", "stage"))
    build = os.path.join(tmp, "build")
    os.makedirs(build)
    open(os.path.join(build, "harmonyrecomp.exe"), "wb").write(b"MZ")
    json.dump({"hodfork": 1, "version": "1"}, open(os.path.join(build, "openhod.json"), "w"))
    dest = os.path.join(tmp, "new")
    check("build first" in refused(forkinstall.install, "", dest, gd), "install: no build chosen is said")
    check("game data first" in refused(forkinstall.install, build, dest, ""), "install: no game data chosen is said")
    for d in ("", "OpenHoD"):
        check("new folder" in refused(forkinstall.install, build, d, gd), "install: destination %r is refused as no full path" % d)
    check(not os.path.exists(dest), "a refused install makes no folder")
    # New mod... > Pack and add
    from hodlib import dialogs, modnew
    mod = modnew.create("script", "a-mod", os.path.join(tmp, "a-mod"))
    r = ml.new_mod_pack({"folder": '"%s"' % mod})
    check(r.get("path") == os.path.join(mod, "a-mod.hodmod") and os.path.isfile(r["path"]), "pack: the .hodmod is in the mod's folder", r)
    before = open(r["path"], "rb").read()
    open(os.path.join(mod, "files", "behaviour", "main.lua"), "a").write("\nif then")
    bad = ml.new_mod_pack({"folder": mod})
    check("Lua" in bad.get("error", "") and open(r["path"], "rb").read() == before, "pack: a script with a mistake is named, the file before stays", bad)
    open(os.path.join(mod, "hodmod.json"), "a").write("}")
    check("JSON" in ml.new_mod_pack({"folder": mod}).get("error", ""), "pack: a broken hodmod.json is named")
    check("no hodmod.json" in ml.new_mod_pack({"folder": tmp}).get("error", ""), "pack: another folder is refused")
    check("first" in ml.new_mod_pack({"folder": ""}).get("error", ""), "pack: no folder")
    # Browse... in the OpenHoD install
    pick, asked = dialogs.pick_folder, []
    try:
        empty = os.path.join(tmp, "empty")
        os.makedirs(empty)
        dialogs.pick_folder = lambda title, initial="": asked.append(title) or empty
        check(ml.browse("fork-dest") == empty, "browse: an empty folder is taken as it is")
        for k in ml.FORK_BROWSE:
            ml.browse(k)
        check(len(set(asked)) == len(ml.FORK_BROWSE), "browse: each box has its own question")
        dialogs.pick_folder = lambda title, initial="": tmp
        check(ml.browse("fork-dest") == os.path.join(tmp, "OpenHoD"), "browse: a folder with files gets an OpenHoD folder in it")
        dialogs.pick_folder = lambda title, initial="": ""
        check(ml.browse("fork-dest") == "", "browse: cancelled")
    finally:
        dialogs.pick_folder = pick
    root, gamepaths.ROOT = gamepaths.ROOT, tmp
    try:
        check(gamepaths.override_problem() == "", "no paths.json: nothing to say")
        p = os.path.join(tmp, "paths.json")
        open(p, "w").write('{"game_data": "D:\\Games\\HoD"}')   # (single backslashes, as a player types them)
        check("can't be read" in gamepaths.override_problem(), "a paths.json that is not JSON is named")
        json.dump({"game_data": tmp}, open(p, "w"))
        check("no data\\stage" in gamepaths.override_problem(), "a game_data folder without the game is named")
        json.dump({"game_data": gd}, open(p, "w"))
        check(gamepaths.override_problem() == "", "a good paths.json: nothing to say")
    finally:
        gamepaths.ROOT = root


SUITE = r"""
(async () => {
  const out = [], ok = (n, c, d) => out.push([n, !!c, d === undefined ? '' : String(d)]);
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
  for (let i = 0; i < 100 && !(typeof L !== 'undefined' && L.state); i++) await sleep(100);
  await sleep(300);
  document.querySelectorAll('dialog[open]').forEach((d) => d.close());
  ok('the first status line is gone once the page is filled', !/^Reading your game/.test($('status').textContent), $('status').textContent);
  ok('the header links have the page\'s link colour', getComputedStyle($('btn-hodmods')).color === 'rgb(76, 201, 176)', getComputedStyle($('btn-hodmods')).color);

  // a game mod that needs another one: both are planned
  const mk = (id, title, more) => Object.assign({ id, title, status: 'compatible', on: false, options: [], requires: [], conflicts: [], touches: [], values: {} }, more);
  const real = L.state.hodmods, hm = L.hm, view = L.hmView; L.hmView = null;
  L.state.hodmods = [mk('a', 'Mod A', { requires: ['b'] }), mk('b', 'Mod B'), mk('c', 'Mod C', { status: 'incompatible', reason: 'which only OpenHoD runs: the game in use is another build' }), mk('d', 'Mod D', { requires: ['c'] })];
  L.hm = { order: ['b', 'c', 'a', 'd'], on: { a: false, b: false, c: false, d: false }, opts: {} };
  const changed = hmChanged; hmChanged = () => {};
  hmSet('a', true);
  ok('the mod it needs is planned with it, right under it', L.hm.on.a && L.hm.on.b && L.hm.order.indexOf('b') === L.hm.order.indexOf('a') + 1, JSON.stringify(L.hm));
  ok('the status names both', /Mod A and Mod B will be turned on/.test($('status').textContent), $('status').textContent);
  hmSet('d', true);
  ok('a needed mod that can\'t be on stays off', L.hm.on.d && !L.hm.on.c);
  hmSet('c', true);
  ok('a mod that can\'t be on says so, and where OpenHoD comes from', /can't be on.*Install or update OpenHoD/.test($('status').textContent), $('status').textContent);
  hmChanged = changed; L.state.hodmods = real; L.hm = hm; L.hmView = view;

  // the OpenHoD install: what was found is in its box, "don't copy" is the saves' first choice
  const api0 = api; const calls = [];
  api = async (p, b) => { if (!p.startsWith('/api/forkinstall')) return api0(p, b); calls.push([p, b]);
    return p.endsWith('/install') ? { dest: 'D:\\new', notes: [] } : { targets: [{ id: 'this-pc', name: 'This PC', platform: 'windows-x64', ready: true }], builds: [], game_data: ['D:\\found\\assets'], old_saves: found, documents_used: used, old_exe: 'D:\\found\\harmonyrecomp.exe', saves: [] }; };
  let found = [{ path: 'D:\\saves', why: 'old', documents: false, saves: true }], used = false;
  const asked = [], confirm0 = window.confirm; let yes = false;
  window.confirm = (t) => { asked.push(t); return yes; };
  $('btn-settings').click(); await sleep(400);
  $('su-place').textContent = 'D:\\stale';
  await $('btn-fork-install').onclick(); await sleep(200);
  ok('the game data found is filled in', $('fi-gd').value === 'D:\\found\\assets', $('fi-gd').value);
  ok('old saves: nothing is copied until one is picked', $('fi-saves-list').value === '' && $('fi-saves').value === '' && $('fi-saves-list').options.length === 2);
  $('fi-saves-list').selectedIndex = 1; $('fi-saves-list').dispatchEvent(new Event('change'));
  ok('a single found save folder can be picked', $('fi-saves').value === 'D:\\saves', $('fi-saves').value);
  ok('the saves go beside the game unless another place is chosen', $('fi-save-loc').value === 'install', $('fi-save-loc').value);
  await $('fi-go').onclick();
  const sent = () => calls.filter(([p]) => p.endsWith('/install')).pop()[1];
  ok('picked: copied without a question', asked.length === 0 && sent().old_saves === 'D:\\saves' && sent().save_location === 'install', asked);
  $('fi-saves').value = ''; await $('fi-go').onclick();
  ok('saves were found and none picked: asked, and No copies nothing', asked.length === 1 && asked[0].includes('D:\\saves') && sent().old_saves === '', asked);
  yes = true; await $('fi-go').onclick();
  ok('Yes copies them', asked.length === 2 && sent().old_saves === 'D:\\saves', sent());
  ok('after an install the next one is asked anew', $('fi-saves').value === '', $('fi-saves').value);
  $('fi-save-loc').value = 'documents'; await $('fi-go').onclick();
  ok('Documents chosen, no saves there: asked about those of the game in use', asked.length === 3 && sent().old_saves === 'D:\\saves', asked);
  found = [...found, { path: 'D:\\docs', why: 'in Documents', documents: true, saves: true }]; used = true;
  const n = () => calls.filter(([p]) => p.endsWith('/install')).length, before = n(); yes = false; await $('fi-go').onclick();
  ok('Documents chosen with files in it: it says that the saves of the game in use are not copied; Cancel installs nothing', asked.length === 4 && asked[3].includes('D:\\saves') && asked[3].includes('not copied') && n() === before, asked);
  yes = true; await $('fi-go').onclick();
  ok('OK goes on without them', asked.length === 5 && n() === before + 1 && sent().old_saves === '', asked);
  found = [found[1]]; await $('fi-go').onclick();
  ok('the only saves are those in Documents: no question', asked.length === 5 && sent().old_saves === '', asked);
  $('fi-save-loc').value = 'install'; found = [{ path: 'D:\\one', documents: false, saves: true }, { path: 'D:\\two', documents: true, saves: false }]; yes = false; await $('fi-go').onclick();
  ok('each folder is asked about in turn, one with DLC only by its name', asked.length === 7 && asked[5].includes('D:\\one') && /DLC or levels of the game in D:.two/.test(asked[6]) && sent().old_saves === '', asked);
  yes = true;
  $('fi-save-loc').value = 'install'; window.confirm = confirm0; $('fi-close').click();
  for (let i = 0; i < 300 && !($('dlg-setup').open && $('su-place').textContent !== 'D:\\stale'); i++) await sleep(100);
  ok('after an install Settings shows the game now in use, not the one before', $('dlg-setup').open && $('su-place').textContent && L.state.config.exe.startsWith($('su-place').textContent), $('su-place').textContent);
  // Browse...: the pick goes in its box; a DLC folder is added to the ones there, once
  api = async (p, b) => { if (p === '/api/browse') return { path: b.kind === 'fork-dlc' ? 'D:\\more\\dlc' : 'D:\\picked\\' + b.kind };
    if (p.startsWith('/api/forkinstall')) return { targets: [{ id: 'this-pc', name: 'This PC', platform: 'windows-x64', ready: true }], builds: [], game_data: [], old_saves: [], dlc_dirs: ['D:\\found\\dlc'], saves: [] }; return api0(p, b); };
  for (const i of ['fi-dlc', 'fi-gd', 'fi-dest', 'fi-upd', 'fi-build-text']) $(i).value = '';
  await $('btn-fork-install').onclick(); await sleep(200);
  ok("the game's own dlc folder is offered", $('fi-dlc').value === 'D:\\found\\dlc', $('fi-dlc').value);
  const bs = [...document.querySelectorAll('#dlg-forkinstall [data-fi]')].filter((b) => b.dataset.fi !== 'fi-new');   // (the update's own, shown for an OpenHoD copy only)
  ok('the install fits its window, no sideways scrolling', $('dlg-forkinstall').scrollWidth <= $('dlg-forkinstall').clientWidth, $('dlg-forkinstall').scrollWidth);
  ok('five Browse buttons', bs.length === 5 && bs.every((b) => b.offsetParent && /Browse/.test(b.textContent)));
  for (const b of bs) await b.onclick();
  await bs.find((b) => b.dataset.fi === 'fi-dlc').onclick();
  ok('each pick is in its box', $('fi-build-text').value.endsWith('fork-build') && $('fi-dest').value.endsWith('fork-dest') && $('fi-gd').value.endsWith('fork-data') && $('fi-upd').value.endsWith('fork-update'));
  ok('a DLC folder is added, once', $('fi-dlc').value === 'D:\\found\\dlc; D:\\more\\dlc', $('fi-dlc').value);
  $('fi-dlc').value = ''; $('fi-gd').value = ''; $('fi-close').click(); await $('btn-fork-install').onclick(); await sleep(200);
  ok('a DLC box emptied on purpose stays empty when the install is opened again', $('fi-dlc').value === '', $('fi-dlc').value);
  api = api0; $('fi-close').click(); await sleep(200); $('dlg-setup').close();

  const vis = (id) => !!$(id).offsetParent;
  openSetup(); await sleep(100);
  ok('Settings: the game is one line with Change, and everything else', vis('su-place') && vis('su-change') && vis('su-window') && vis('btn-fork-install') && vis('su-android-zip') && vis('su-close'));
  $('su-close').click();
  ok('Close closes it', !$('dlg-setup').open);

  // New mod... > Make > Pack and add, then again after a change; a broken file is named and nothing is added
  localStorage.removeItem('hod-newmod-last');
  await $('btn-newmod').onclick();
  $('nm-pack').click(); await sleep(600);
  ok('Pack and add without a folder says so', /Not added: choose your mod's folder/.test($('nm-msg').textContent), $('nm-msg').textContent);
  $('nm-kind').value = 'script'; $('nm-name').value = 'pack-me';
  await $('nm-make').onclick();
  ok('Make fills in the folder', /pack-me$/.test($('nm-mod').value), $('nm-mod').value);
  await $('nm-pack').onclick();
  ok('Pack and add: it is in the Mods list, off, no command line', /^Added Pack Me/.test($('nm-msg').textContent) && hmOf('pack-me') && !hmOf('pack-me').on && !/hodtools/.test($('dlg-newmod').innerText), $('nm-msg').textContent);
  await $('nm-pack').onclick();
  ok('again: the same mod is replaced', /^Added Pack Me/.test($('nm-msg').textContent) && hmList().filter((m) => m.id === 'pack-me').length === 1, $('nm-msg').textContent);
  $('nm-close').click(); $('nm-mod').value = ''; await $('btn-newmod').onclick();
  ok('the folder is offered again next time', /pack-me$/.test($('nm-mod').value), $('nm-mod').value);
  $('nm-close').click();
  return out;
})()
"""


def page(tmp):
    lp, dbg = free_port(), free_port()
    game, home = os.path.join(tmp, "pagegame"), os.path.join(tmp, "home")
    os.makedirs(game)
    os.makedirs(os.path.join(home, "Documents"))
    open(os.path.join(game, "harmonyrecomp.exe"), "wb").write(b"MZ")
    launcher = os.path.join(tmp, "launch.py")
    with open(launcher, "w", encoding="utf-8") as f:
        root = os.path.join(tmp, "content")
        os.makedirs(os.path.join(root, "0000000000000000", gamepaths.TITLE_ID, "00000002"))
        # (a whole configuration, and the added mods' folder in the temp folder too: Pack and add really adds)
        own = LAUNCHER.replace('ml.config = lambda: {"exe": %(exe)r}', 'ml.config = lambda: {"exe": %(exe)r, "content_root": %(root)r}\n'
                               '_real = os.path.join(%(tools)r, "modloader", "loader_data")\n'
                               'for _k, _v in list(vars(ml.HODMODS).items()):\n'
                               '    if isinstance(_v, str) and _v.startswith(_real):\n'
                               '        setattr(ml.HODMODS, _k, ml.DATA + _v[len(_real):])')
        f.write(own % {"root": root, "tools": TOOLS, "data": os.path.join(tmp, "loader_data"), "port": str(lp), "home": home,
                            "exe": os.path.join(game, "harmonyrecomp.exe"), "opened": os.path.join(tmp, "opened.txt")})
    proc = edge = None
    try:
        proc = subprocess.Popen([sys.executable, launcher], cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        if wait_for("http://127.0.0.1:%d/" % lp) is None:
            return check(False, "the Mod Loader started")
        edge = subprocess.Popen([next(b for b in EDGE if os.path.isfile(b)), "--headless=new", "--disable-gpu",
                                 "--remote-debugging-port=%d" % dbg, "--user-data-dir=" + os.path.join(tmp, "edge"), "about:blank"],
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
        ws.call("Page.navigate", url="http://127.0.0.1:%d/" % lp)
        time.sleep(1.5)
        r = ws.call("Runtime.evaluate", expression=SUITE, awaitPromise=True, returnByValue=True)
        val = r.get("result", {}).get("value")
        if not isinstance(val, list):
            return check(False, "the in-page suite gave a result", r)
        for name, good, detail in val:
            check(good, name, detail)
    finally:
        for p in (edge, proc):
            if p:
                p.kill()
                p.wait()


def main():
    tmp = tempfile.mkdtemp(prefix="hodfirst-")
    try:
        offline(tmp)
        page(tmp)
    finally:
        for _ in range(20):
            shutil.rmtree(tmp, ignore_errors=True)
            if not os.path.exists(tmp):
                break
            time.sleep(0.3)
    print("FAILED: %d" % len(FAILS) if FAILS else "all passed")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
