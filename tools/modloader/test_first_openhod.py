"""HoD Tools without an OpenHoD (user, 2026-12-26): the first window offers two things, install OpenHoD or say where it is; one
found on this PC is offered with one click; another build is refused and not touched; a place that is gone or was another
build's leads there too, with a line why. Offline part, then headless Edge on the Mod Loader's page.
  .venv/Scripts/python.exe -I tools/modloader/test_first_openhod.py [--shots FOLDER]"""
import base64
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from test_newmod_page import EDGE, ROOT, TOOLS, WS, free_port, wait_for  # noqa: E402
sys.path.insert(0, TOOLS)
from hodlib import chapterpack, gamepaths, openhodplace as place  # noqa: E402
from modloader import modloader as ml  # noqa: E402

EXE = gamepaths.EXE_NAMES[0]
FAILS = []


def check(c, what, detail=""):
    print(("ok   " if c else "FAIL ") + what + ("" if c else " (%s)" % str(detail)[:400]))
    if not c:
        FAILS.append(what)


def copy(folder, stamp=True, data=True, **more):
    """A stand-in installation: its program."""
    os.makedirs(os.path.join(folder, "assets", "data", "stage") if data else folder)
    exe = os.path.join(folder, EXE)
    with open(exe, "wb") as f:
        f.write(b"MZ")
    if stamp:
        with open(os.path.join(folder, "openhod.json"), "w", encoding="utf-8") as f:
            json.dump(dict({"hodfork": 1, "version": "v0.6.0-hod.22"}, **more), f)
    return exe


def tree(folder):
    return sorted((os.path.join(b, n), os.stat(os.path.join(b, n)).st_mtime_ns) for b, ds, fs in os.walk(folder) for n in ds + fs)


def refused(p):
    try:
        place.chosen(p)
    except place.PlaceError as e:
        return str(e)
    return ""


def offline(tmp):
    games = os.path.join(tmp, "Games")
    exe = copy(os.path.join(games, "OpenHoD"))
    old = copy(os.path.join(games, "Old game"), stamp=False)
    bare = copy(os.path.join(games, "Unzipped"), data=False)
    arm = copy(os.path.join(games, "Phone"), platform="android-arm64")
    home = os.path.join(tmp, "Tools", "HoD Tools")
    os.makedirs(home)
    before = tree(games)
    for p in (exe, os.path.dirname(exe), '"%s"' % exe, os.path.dirname(exe) + os.sep):
        check(place.chosen(p) == exe, "taken: %s" % p.replace(tmp, ""))
    check(refused(old) == refused(os.path.dirname(old)) == place.NOT_OPENHOD, "another build: refused in one sentence", refused(old))
    check(refused(tmp) == place.NOT_OPENHOD, "a folder without a game too", refused(tmp))
    check(refused(bare) == place.NO_GAME, "an OpenHoD without game files: Install", refused(bare))
    check(refused(arm) and refused(arm) != place.NOT_OPENHOD, "an OpenHoD for another system: why", refused(arm))
    check("first" in refused(" ") and "nothing at" in refused(exe + "x") and "network" in refused("\\\\server\\share\\OpenHoD"),
          "nothing chosen, nothing there, a network path: told apart")
    for text in (place.NOT_OPENHOD, place.NO_GAME):
        check(text.count(".") == 1 and "Install OpenHoD" in text, "one sentence, with the way out")

    # what is found
    def found(*a, **k):
        return [f["exe"] for f in place.find(*a, **dict({"roots": []}, **k))]
    check(found(home) == [], "nothing beside the tools: nothing found", found(home))
    check(found(os.path.join(games, "HoD Tools")) == [exe], "beside HoD Tools: OpenHoD only, with game files", found(os.path.join(games, "HoD Tools")))
    inner = copy(os.path.join(home, "OpenHoD"))
    check(found(home) == [inner], "in HoD Tools' folder")
    gone = os.path.join(tmp, "Old place", "Sub", "OpenHoD", EXE)
    f = place.find(os.path.join(games, "x"), gone, os.path.join(tmp, "Old place", "Sub", "x"), roots=[])
    check(f and f[0]["exe"] == exe and f[0]["version"] == "v0.6.0-hod.22", "both moved together: found at the same place beside the tools", f)
    check(found(os.path.join(tmp, "none"), os.path.join(games, "Was here", EXE)) == [exe], "its folder was renamed: found")
    if os.name == "nt":
        tail = os.path.splitdrive(exe)[1]
        check(found(os.path.join(tmp, "none"), "Q:" + tail, roots=[os.path.splitdrive(exe)[0] + "\\"]) == [exe], "another drive letter: found")

    drive = os.path.join(tmp, "Drive")
    spots = [copy(os.path.join(drive, *p)) for p in (("OpenHoD",), ("Games", "Any name"), ("Program Files", "OpenHoD"))]
    deep = copy(os.path.join(drive, "Games", "Shelf", "OpenHoD"))
    aside = copy(os.path.join(drive, "Music", "OpenHoD"))
    copy(os.path.join(drive, "Games", "Another build"), stamp=False)
    got = found(os.path.join(tmp, "none"), roots=[drive])
    check(sorted(got) == sorted(spots) and got[0] == spots[0], "a drive's usual places: found, one level deep", got)
    check(deep not in got and aside not in got, "... and nowhere else on it")

    # the Mod Loader: its saved game
    saved = (ml.DATA, gamepaths.detect, ml.tools_folder, ml.gamesettings.effective_save_folder)
    ml.DATA = os.path.join(tmp, "data")
    os.makedirs(ml.DATA)
    root = os.path.join(tmp, "saves")
    gamepaths.detect = lambda: {"exe": None, "content_root": None, "game_data": None, "layout": "defaults"}
    ml.tools_folder = lambda: os.path.join(games, "HoD Tools")
    ml.gamesettings.effective_save_folder = lambda e, data=None: root
    conf = os.path.join(ml.DATA, "config.json")
    wait, ml.FOUND_WAIT = ml.FOUND_WAIT, 30   # (a busy PC: what is checked here is what is found, not how fast)
    try:
        check(not ml.config().get("exe") and ml.setup_view()["why"] == "" and [f["exe"] for f in ml.setup_view()["found"]] == [exe],
              "fresh: no game, no line, the installation found", ml.setup_view())
        gamepaths.detect = lambda: {"exe": old, "content_root": root, "game_data": None, "layout": "package"}
        check(not ml.config().get("exe"), "another build beside the tools is not taken by itself")
        gamepaths.detect = lambda: {"exe": exe, "content_root": root, "game_data": None, "layout": "package"}
        check(ml.config().get("exe") == exe, "the tools in OpenHoD's folder: taken by itself, as before")
        ml._store("config.json", {"exe": old, "content_root": root, "overlay_style": {"a": 1}})
        text = open(conf, encoding="utf-8").read()
        c = ml.config()
        check("exe" not in c and "content_root" not in c and c["overlay_style"] == {"a": 1}, "a saved game of another build counts as none", c)
        check("is not OpenHoD" in ml.setup_view()["why"] and os.path.dirname(old) in ml.setup_view()["why"], "... and the window says so", ml.setup_view())
        check(open(conf, encoding="utf-8").read() == text, "... config.json stays until something is chosen")
        view = ml.fork_install_view()
        check(view["game_data"] and view["old_exe"] == old and not view["fork"], "... its game files are offered to the installer", view)
        ml._store("config.json", {"exe": gone, "content_root": root})
        check("not at" in ml.setup_view()["why"] and not ml.config().get("exe"), "a saved OpenHoD that is gone: a line why", ml.setup_view())
        # a slow drive: the page gets its answer at once and asks again
        real_find, held = place.find, threading.Event()
        ml.FOUND_WAIT = wait
        place.find = lambda *a, **k: held.wait(20) and [{"exe": exe, "folder": os.path.dirname(exe), "version": "1"}]
        ml._FOUND.update(key=None)
        t0 = time.time()
        v = ml.setup_view()
        check(v["looking"] and not v["found"] and time.time() - t0 < 2, "a slow search: the page doesn't wait for it", v)
        held.set()
        for _ in range(100):
            v = ml.setup_view()
            if not v["looking"]:
                break
        check(not v["looking"] and len(v["found"]) == 1, "... and gets what it found", v)
        place.find = real_find
        ml._FOUND.update(key=None)
        ml.FOUND_WAIT = 30
        try:
            ml.setup_save({"exe": old})
            check(False, "another build is refused by the server")
        except chapterpack.PackError as e:
            check(str(e) == place.NOT_OPENHOD, "another build is refused by the server", e)
        ml._store("config.json", {"exe": gone, "content_root": root, "overlay_style": {"a": 1}})
        r = ml.setup_save({"exe": os.path.dirname(exe)})
        c = json.load(open(conf, encoding="utf-8"))
        check(r["ok"] and c["exe"] == exe and c["content_root"] == root and c["overlay_style"] == {"a": 1} and c["tools_home"] == ml.tools_folder(),
              "chosen: its saves folder comes from its settings, not there yet or not", c)
        check(ml.config()["exe"] == exe, "... and it is in use")
        check(tree(games) == before, "nothing in any of these folders was changed")
        # tools in the other build's folder: it was only ever found by itself
        ml._store("config.json", {})
        gamepaths.detect = lambda: {"exe": old, "content_root": root, "game_data": None, "layout": "package"}
        view = ml.fork_install_view()
        check("is not OpenHoD" in ml.setup_view()["why"] and view["old_exe"] == old and view["game_data"], "another build that was only found: the same line, its files offered", view)
        ml._store("config.json", c)
        # an update that was cut off, its program gone: Roll back is still there
        cut, real_list = copy(os.path.join(tmp, "Cut")), ml.forkinstall.list_backups
        os.remove(cut)
        ml._store("config.json", dict(c, exe=cut))
        check(not ml.config().get("exe"), "an OpenHoD without its program and without a backup: gone")
        ml.forkinstall.list_backups = lambda e: [{"stamp": "1"}]
        check(ml.config().get("exe") == cut, "... with a backup it stays, for Roll back")
        ml.forkinstall.list_backups = real_list
        ml._store("config.json", c)
        ml.gamesettings.effective_save_folder = saved[3]
        if os.name == "nt" and not os.path.exists("Q:\\"):
            ml.gamesettings.write(exe, {"harmony.save_location": "Q:\\saves"})
            check(ml.setup_save({"exe": exe}).get("need_root"), "its saves are on a drive that isn't there: the folder is asked for")
            check(json.load(open(conf, encoding="utf-8")) == c, "... and nothing is saved yet")
            os.makedirs(root)
            check(ml.setup_save({"exe": exe, "content_root": root}).get("content_root") == root and
                  ml.gamesettings.effective_save_folder(exe) == root, "... the folder given is taken, empty too, and OpenHoD looks there as well")
        # the editor's own look (gamepaths.detect): a paths.json that names the other build steps back for the choice
        real = gamepaths._override, gamepaths._loader_choice, gamepaths.valid_game_data
        gamepaths._override = lambda: {"exe": old, "content_root": "X"}
        gamepaths._loader_choice = lambda: {"exe": exe, "content_root": root}
        check(saved[1]()["exe"] == exe and saved[1]()["content_root"] == root, "a paths.json of the other build steps back for the OpenHoD chosen", saved[1]())
        gamepaths._override = lambda: {"exe": gone, "content_root": "X", "game_data": "X"}
        check(saved[1]()["exe"] == exe, "... one whose game was deleted too", saved[1]())
        gamepaths._override = lambda: {"exe": old, "content_root": "X"}
        gamepaths._loader_choice = lambda: {}
        check(saved[1]()["exe"] == old, "... without a choice it counts as before (the editor's start says it is not OpenHoD)")
        gamepaths._override, gamepaths._loader_choice, gamepaths.valid_game_data = real
    finally:
        ml.FOUND_WAIT = wait
        ml.DATA, gamepaths.detect, ml.tools_folder, ml.gamesettings.effective_save_folder = saved


LAUNCHER = '''import os, sys
os.environ["USERPROFILE"] = os.environ["HOME"] = %(home)r
sys.path.insert(0, %(tools)r)
from modloader import modloader as ml
ml.DATA = %(data)r
os.makedirs(ml.DATA, exist_ok=True)
ml.gamepaths.detect = lambda: {"exe": None, "content_root": None, "game_data": None, "layout": "defaults"}
ml.gamepaths.user_folder = lambda: %(home)r
ml.openhodplace.drives = lambda: []
ml.tools_folder = lambda: %(tools_home)r
ml.WAIT_NOTE = os.path.join(ml.DATA, "start_wait.json")
ml.ONLINE.data_dir = ml.DATA
ml.game_running = lambda: False
ml.forkinstall.find_builds = lambda *a, **k: []
ml.browse = lambda kind, initial="": %(picked)r
sys.argv = ["modloader.py", "--no-browser", "--port", %(port)r]
ml.main()
'''
HEAD = r"""
(async () => {
  const out = [], ok = (n, c, d) => out.push([n, !!c, d === undefined ? '' : String(d)]);
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
  const until = async (f) => { for (let i = 0; i < 300 && !f(); i++) await sleep(100); return !!f(); };
  const vis = (id) => !!$(id).offsetParent;
  await until(() => typeof L !== 'undefined' && L.state && $('dlg-openhod').open);
"""
FRESH = HEAD + r"""
  ok('fresh: the window opens by itself', $('dlg-openhod').open && !$('dlg-setup').open);
  const seen = [...$('dlg-openhod').querySelectorAll('button, input')].filter((e) => e.offsetParent).map((e) => e.id);
  ok('it offers exactly two things', seen.join() === 'oh-install,oh-have', seen.join());
  ok('Install OpenHoD is the main one', $('oh-have').textContent === 'I already have OpenHoD' && $('oh-install').classList.contains('primary') && !$('oh-have').classList.contains('primary'));
  ok('no other build is named', !/dojutsu|harmonyrecomp|older PC build|Harmony of Despair\.exe/i.test($('dlg-openhod').innerText + $('oh-path').placeholder), $('dlg-openhod').innerText);
  ok('no line above it', !vis('oh-why') && !vis('oh-found'));
  $('oh-install').click();
  ok('Install opens the installer', await until(() => $('dlg-forkinstall').open)); $('dlg-forkinstall').close();
  $('btn-settings').click(); await sleep(200);
  ok('Settings without OpenHoD is this window too', $('dlg-openhod').open && !$('dlg-setup').open);
  $('oh-have').click();
  ok('I already have OpenHoD: one box, no saves folder', vis('oh-path') && vis('oh-folder') && vis('oh-program') && !vis('oh-root'));
  $('oh-path').value = __OLD__; $('oh-use').click();
  ok('another build: one sentence and the way out', await until(() => /not OpenHoD.*Install OpenHoD/.test($('oh-msg').textContent)) && !L.state.configured, $('oh-msg').textContent);
  $('oh-folder').click();
  ok('its folder picked: in use, the window goes', await until(() => L.state.configured && !$('dlg-openhod').open), $('oh-msg').textContent);
  ok('said in the status line', /now works with the OpenHoD in/.test($('status').textContent), $('status').textContent);
  $('btn-settings').click(); await sleep(300);
  ok('Settings: its place in one line', vis('su-place') && $('su-place').textContent === __NEW__ && vis('su-window'), $('su-place').textContent);
  $('su-change').click(); await sleep(200);
  ok('Change: the same window, with Cancel', $('dlg-openhod').open && vis('oh-cancel') && vis('oh-install') && vis('oh-have'));
  await refresh(); await sleep(200);
  ok('... it stays open while the page looks again', $('dlg-openhod').open);
  $('oh-cancel').click();
  ok('... Cancel changes nothing', !$('dlg-openhod').open && $('dlg-setup').open && L.state.configured);
  return out;
})()
"""
SLOW = HEAD + r"""
  ok('slow search: said, and both choices are there meanwhile', vis('oh-looking') && vis('oh-install') && vis('oh-have') && !vis('oh-found'), $('dlg-openhod').innerText);
  ok('... then what was found is offered by itself', await until(() => vis('oh-found') && !vis('oh-looking')) && $('oh-found').innerText.includes(__NEW__), $('dlg-openhod').innerText);
  return out;
})()
"""
FOUND = HEAD + r"""
  await until(() => vis('oh-found') && !vis('oh-looking'));   // (a busy PC: the search is shown as going on first)
  ok('__NAME__: a line why', __WHY__.test($('oh-why').textContent) && vis('oh-why') === (__WHY__.source !== '^$'), $('oh-why').textContent);
  const b = [...$('oh-found').querySelectorAll('button')];
  ok('__NAME__: the installation found is offered', b.length === 1 && $('oh-found').innerText.includes(__NEW__), $('oh-found').innerText);
  ok('__NAME__: and it is the main button', b[0].classList.contains('primary') && !$('oh-install').classList.contains('primary') && vis('oh-install') && vis('oh-have') && $('oh-have').textContent === 'Choose another folder');
  b[0].click();
  ok('__NAME__: one click and it is in use', await until(() => L.state.configured && !$('dlg-openhod').open), $('oh-msg').textContent);
  return out;
})()
"""


def page(tmp, name, suite, config=None, found=False, shot=None, slow=False, more="", at="/"):
    base = os.path.join(tmp, name)
    games, home = os.path.join(base, "Games"), os.path.join(base, "home")
    exe = copy(os.path.join(games, "OpenHoD"))
    old = copy(os.path.join(games, "Old game"), stamp=False)
    data = os.path.join(base, "loader_data")
    for d in (home, data, os.path.join(base, "Empty", "HoD Tools")):
        os.makedirs(d)
    if config:
        with open(os.path.join(data, "config.json"), "w", encoding="utf-8") as f:
            json.dump({"exe": config(base, old), "content_root": home}, f)
    lp, dbg = free_port(), free_port()
    launcher = os.path.join(base, "launch.py")
    with open(launcher, "w", encoding="utf-8") as f:
        f.write(LAUNCHER % {"tools": TOOLS, "data": data, "home": home, "port": str(lp), "picked": os.path.dirname(exe),
                            "tools_home": os.path.join(games if found else os.path.join(base, "Empty"), "HoD Tools")})
    if more:   # (Python for the server, before it starts)
        with open(launcher, encoding="utf-8") as f:
            text = f.read()
        with open(launcher, "w", encoding="utf-8") as f:
            f.write(text.replace("sys.argv =", more + "\nsys.argv =", 1))
    if slow:
        with open(launcher, encoding="utf-8") as f:
            text = f.read()
        with open(launcher, "w", encoding="utf-8") as f:
            f.write(text.replace("sys.argv =", "import time\n_find = ml.openhodplace.find\n"
                                 "ml.openhodplace.find = lambda *a, **k: time.sleep(6) or _find(*a, **k)\nsys.argv =", 1))
    proc = edge = None
    try:
        proc = subprocess.Popen([sys.executable, launcher], cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        if wait_for("http://127.0.0.1:%d/" % lp) is None:
            return check(False, name + ": the Mod Loader started")
        edge = subprocess.Popen([next(b for b in EDGE if os.path.isfile(b)), "--headless=new", "--disable-gpu", "--mute-audio", "--window-size=1280,800",
                                 "--remote-debugging-port=%d" % dbg, "--user-data-dir=" + os.path.join(base, "edge"), "about:blank"],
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
        ws.call("Page.navigate", url="http://127.0.0.1:%d%s" % (lp, at))
        time.sleep(1.5)
        if shot:
            for _ in range(60):
                r = ws.call("Runtime.evaluate", expression="!!document.querySelector('#dlg-openhod[open]')", returnByValue=True)
                if r.get("result", {}).get("value"):
                    break
                time.sleep(0.3)
            time.sleep(0.5)
            with open(shot, "wb") as f:
                f.write(base64.b64decode(ws.call("Page.captureScreenshot", format="png")["data"]))
        js = suite.replace("__OLD__", json.dumps(os.path.dirname(old))).replace("__NEW__", json.dumps(os.path.dirname(exe))).replace("__NAME__", name)
        r = ws.call("Runtime.evaluate", expression=js, awaitPromise=True, returnByValue=True)
        val = r.get("result", {}).get("value")
        if not isinstance(val, list):
            return check(False, name + ": the in-page suite gave a result", r)
        for what, good, detail in val:
            check(good, what, detail)
    finally:
        for p in (edge, proc):
            if p:
                p.kill()
                p.wait()


def main():
    shots = os.path.abspath(sys.argv[sys.argv.index("--shots") + 1]) if "--shots" in sys.argv else None
    if shots:
        os.makedirs(shots, exist_ok=True)

    def shot(n):
        return os.path.join(shots, n + ".png") if shots else None
    tmp = tempfile.mkdtemp(prefix="hodfirst-")
    try:
        offline(tmp)
        page(tmp, "fresh", FRESH, shot=shot("1_fresh"))
        page(tmp, "found", FOUND.replace("__WHY__", "/^$/"), found=True, shot=shot("2_found"))
        page(tmp, "slow", SLOW, found=True, slow=True, shot=shot("5_looking"))
        page(tmp, "moved", FOUND.replace("__WHY__", "/not at .* any more/"), found=True, shot=shot("3_moved"),
             config=lambda base, old: os.path.join(base, "Before", "OpenHoD", EXE))
        page(tmp, "wrong build", FOUND.replace("__WHY__", "/is not OpenHoD/"), found=True, shot=shot("4_wrong_build"), config=lambda base, old: old)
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
