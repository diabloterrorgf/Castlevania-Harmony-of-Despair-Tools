"""A chapter with a Circle of the Moon and an Order of Ecclesia enemy goes in with nothing but the player's linked ROMs: the Mod Loader's page
in headless Edge on a throwaway folder (its list, its store and the game's content folder are new; no game is started).

  .venv/Scripts/python.exe -I tools/modloader/test_linked_roms_page.py [--shot FOLDER]
Needs both ROMs (USA; HOD_COTM_ROM or work/cotm_rom, HOD_OOE_ROM or the .zip in the main checkout), the game's files and an OpenHoD build's
openhod.json (HOD_TEST_STAMP): all only read. Skipped without them."""
import base64
import glob
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
import zipfile

sys.dont_write_bytecode = True
TOOLS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [TOOLS, os.path.join(TOOLS, "modloader")]
import test_phone as T  # noqa: E402
import test_phone_content as C  # noqa: E402
import test_phone_roms as R  # noqa: E402
from cdpshot import WS, EDGE  # noqa: E402
from modloader.test_charviewer_page import free_port, wait_for  # noqa: E402


def check(ok, what, detail=""):
    T.check(ok, what if ok or detail == "" else "%s  -> %r" % (what, detail))


UUIDS = ["0c1f0000-0000-4000-8000-%012d" % n for n in range(9)]
LAUNCHER = '''import json, os, shutil, sys
sys.dont_write_bytecode = True
top, tools, stamp, game, port = %(args)r
os.environ["HOD_LOADER_DATA"] = os.path.join(top, "pc", "loader_data")
os.environ.pop("HOD_TEST_GAME_LIBRARY", None)   # (the list is in that new folder)
sys.path.insert(0, tools)
from modloader import test_openhod_clear as C, modloader as ml
from hodlib.scratch import ownrom
C.TOP = top
cfg, _save = C.loader("pc", False)
exe = os.path.join(os.path.dirname(cfg["exe"]), "OpenHoD.exe")
os.rename(cfg["exe"], exe)
shutil.copy(stamp, os.path.join(os.path.dirname(exe), "openhod.json"))
ml._store("config.json", dict(cfg, exe=exe))
ml.game_data_dir = lambda cfg: game
ownrom.DATA_DIR = ml.DATA
ml.WAIT_NOTE = os.path.join(ml.DATA, "start_wait.json")
ml.ONLINE.data_dir = ml.DATA
def browse(kind, initial=""):
    with open(os.path.join(top, "asked.txt"), "a") as f:
        f.write(kind + "\\n")
    p = os.path.join(top, "pick.txt")
    return open(p, encoding="utf-8").read() if os.path.exists(p) else ""
ml.browse = browse
sys.argv = ["modloader.py", "--no-browser", "--port", port]
ml.main()
'''
WAIT = """
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const until = async (f, n = 300) => { for (let i = 0; i < n; i++) { if (f()) return true; await sleep(100); } return false; };
const card = (t) => { const m = (L.state.mods || []).find((x) => x.title === t), e = m && document.querySelector(`#mods li[data-id="${m.id}"]`); return e ? e.innerText.replace(/\\s+/g, ' ') : ''; };
const fresh = async (f) => { for (let i = 0; i < 40; i++) { await refresh(); if (f()) return true; await sleep(250); } return false; };   // (what is linked is told anew within 4 s)
const link = (p) => api('/api/games/link', {path: p});
const put = async (t) => { const m = L.state.mods.find((x) => x.title === t), used = new Set(L.plan.map((x) => x.package));
  window.told = []; const real = status; window.status = (x, e) => { told.push(x); real(x, e); };
  const pkg = L.state.free_packages.find((n) => !used.has(n)), at = 12 + L.plan.length;
  if (!L.plan.some((x) => x.id === m.id)) L.plan.push({id: m.id, package: pkg, chapter: at});
  const r = await installNow(); window.status = real; return {r, told}; };
"""


def main():
    main_top = T.main_checkout()
    shots = sys.argv[sys.argv.index("--shot") + 1] if "--shot" in sys.argv else None
    circle = os.environ.get("HOD_COTM_ROM") or next(iter(glob.glob(os.path.join(glob.escape(main_top), "work", "cotm_rom", "*.gba"))), "")
    ecclesia = os.environ.get("HOD_OOE_ROM") or next(iter(glob.glob(os.path.join(glob.escape(main_top), "Castlevania - Order of Ecclesia (USA)*.zip"))), "")
    game = os.path.join(main_top, "game", "game-data")
    stamp = os.environ.get("HOD_TEST_STAMP") or next(iter(sorted(glob.glob(os.path.join(glob.escape(main_top), "recomps", "hodfork", "game_train24*", "openhod.json")), reverse=True)), "")
    edge_exe = next((b for b in EDGE if os.path.isfile(b)), None)
    if not (all(os.path.isfile(p) for p in (circle, ecclesia, stamp, os.path.join(game, "default.xex"))) and edge_exe):
        print("skip: the two ROMs, the game's files, an OpenHoD build or Edge are not here")
        return 0
    top = tempfile.mkdtemp(prefix="linkedpage_")
    procs = []
    try:
        os.environ["HOD_PATHS_JSON"] = os.path.join(top, "paths.json")   # (making a chapter reads the game's art: before hodlib is imported)
        os.makedirs(os.path.join(top, "content"))
        with open(os.environ["HOD_PATHS_JSON"], "w", encoding="utf-8") as f:
            json.dump({"exe": os.path.join(os.path.dirname(stamp), "OpenHoD.exe"), "game_data": game,
                       "content_root": os.path.join(main_top, "recomps", "gamefiles", "user")}, f)
        made, games = os.path.join(top, "made"), os.path.join(top, "games")
        os.makedirs(made), os.makedirs(games)
        with zipfile.ZipFile(ecclesia) as z:
            nds = z.extract(next(n for n in z.namelist() if n.lower().endswith(".nds")), top)
        from hodlib.stage import SetFile

        def level(title, uid, cotm, ooe):
            rec = [R.packed(made, rom, keys) for rom, keys in ((circle, cotm), (nds, ooe)) if keys]
            return C.chapter(made, title.lower() + ".hodchapter", title, uid, set_data=SetFile().serialize(),
                             recipe=dict(rec[0], enemies=[e for r in rec for e in r["enemies"]]))
        both = level("Both", UUIDS[1], ["cotm:skeleton_soldier"], ["ooe:winged_guard"])
        later = level("Later", UUIDS[2], ["cotm:were_bear"], [])
        for p in (both, later):
            with zipfile.ZipFile(p) as z:
                check(not [n for n in z.namelist() if n.lower().endswith((".opd", ".png", ".wav"))], "%s holds no picture and no sound" % os.path.basename(p))
        port, dbg = str(free_port()), free_port()
        with open(os.path.join(top, "serve.py"), "w", encoding="utf-8") as f:
            f.write(LAUNCHER % {"args": (top, TOOLS, stamp, game, port)})
        log = open(os.path.join(top, "log.txt"), "wb")
        env = {k: v for k, v in os.environ.items() if k != "HOD_PATHS_JSON"}
        procs.append(subprocess.Popen([sys.executable, "-I", os.path.join(top, "serve.py")], cwd=os.path.dirname(TOOLS), env=env, stdout=log, stderr=log))
        base = "http://127.0.0.1:" + port
        check(wait_for(base + "/") is not None, "the Mod Loader runs")
        for p in (both, later):
            with open(p, "rb") as f:
                urllib.request.urlopen(urllib.request.Request(base + "/api/mods/upload?name=" + os.path.basename(p), f.read(),
                                                              {"X-HoD-Loader": "1", "Content-Type": "application/octet-stream"}), timeout=60).read()
        procs.append(subprocess.Popen([edge_exe, "--headless=new", "--disable-gpu", "--remote-debugging-port=%d" % dbg, "--user-data-dir=" + os.path.join(top, "edge"),
                                       "--window-size=1400,1000", "about:blank"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL))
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
        ws.call("Page.navigate", url=base + "/")
        time.sleep(0.5)

        def js(body):
            r = ws.call("Runtime.evaluate", expression="(async () => {%s%s})()" % (WAIT, body), awaitPromise=True, returnByValue=True)
            if r.get("exceptionDetails"):
                raise RuntimeError(json.dumps(r["exceptionDetails"])[:900])
            return (r.get("result") or {}).get("value")

        def shot(name):
            if shots:
                os.makedirs(shots, exist_ok=True)
                with open(os.path.join(shots, name), "wb") as f:
                    f.write(base64.b64decode(ws.call("Page.captureScreenshot", format="png")["data"]))

        def asked():
            p = os.path.join(top, "asked.txt")
            return open(p).read().split() if os.path.exists(p) else []
        r = js("await until(() => L.state && card('Both')); for (const d of document.querySelectorAll('dialog[open]')) d.close(); return [card('Both'), document.querySelectorAll('[data-rom]').length];")
        check("Needs your" in r[0] and "Circle of the Moon" in r[0] and "Order of Ecclesia" in r[0] and r[1] == 2, "nothing linked: both cards ask", r)
        shot("1_nothing_linked.png")
        r = js("return (await put('Both')).told.pop();")
        check("Install failed" in r and "Choose your copy" in r, "and Install says why it can't", r)
        r = js("await link(%s); await fresh(() => /linked/.test(card('Both'))); return card('Both');" % json.dumps(ecclesia))
        check("Its enemies come from your linked Castlevania: Order of Ecclesia" in r and "Needs your Castlevania: Circle of the Moon" in r, "one of two linked: the card says both", r)
        with open(os.path.join(top, "pick.txt"), "w", encoding="utf-8") as f:
            f.write(circle)
        r = js("document.querySelector('[data-rom]').click(); await until(() => /Your copy/.test($('status').textContent)); await fresh(() => !document.querySelector('[data-rom]')); return [$('status').textContent, card('Both'), card('Later'), document.querySelectorAll('[data-rom]').length];")
        check("ready and linked" in r[0] and asked() == ["rom:gba-rom"] and r[3] == 0, "Choose your copy… asks for the missing one only, and no card has a button any more", (r, asked()))
        check("Its enemies come from your linked Castlevania: Circle of the Moon" in r[2], "the other chapter takes it from there too", r[2])
        shot("2_linked.png")
        r = js("const r = await put('Both'); await put('Later'); return {told: r.told, ok: r.r.ok, last: $('status').textContent, on: L.state.mods.filter((m) => m.installed).map((m) => m.title).sort()};")
        check(r["ok"] and r["on"] == ["Both", "Later"] and len(asked()) == 1, "both go in, nothing more is asked", (r, asked()))
        print("     said while it ran:", r["told"])
        r = js("return [card('Both'), card('Later')];")
        check(all("(here)" in x for x in r), "the cards: here", r)
        shot("3_installed.png")
        found = sorted(glob.glob(os.path.join(glob.escape(os.path.join(top, "pc", "content")), "**", "*.opd"), recursive=True))
        check(len({os.path.dirname(p) for p in found}) >= 3, "the pictures of all three enemies were made here", found)
        with open(os.path.join(top, "pc", "loader_data", "game_library.json"), encoding="utf-8") as f:
            linked = {os.path.basename(e["path"]) for e in json.load(f)["files"]}
        check(linked == {os.path.basename(circle), os.path.basename(ecclesia)}, "Your games has both", linked)
        if T.FAILS:
            log.flush()
            print(open(log.name, "rb").read()[-3000:].decode("utf-8", "replace"))
    finally:
        for p in reversed(procs):
            p.kill()
            p.wait()
        time.sleep(0.5)
        shutil.rmtree(top, ignore_errors=True)
    print("%d failed" % len(T.FAILS) if T.FAILS else "all passed")
    return 1 if T.FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
