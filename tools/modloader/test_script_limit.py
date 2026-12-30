"""Offline suite for the Mod Loader's warning when more script mods are on than the game runs (OPENHOD_SCRIPT_VALUES_PLAN.md
section 7, T-recomp-fork-behaviour-mod-caps step 0): 70 small script mods on a made-up game with a faked OpenHoD stamp. The
start's list holds the first 64, the warning names the last 6, level scripts count after the mods, and a stamp with
"script-mods-grow" runs them all, however many and however long their ids. Then the page itself in headless Edge, on a spare port with its own PID. No game is started;
everything is in a temp folder.

  py -3 -I tools/modloader/test_script_limit.py        (or the .venv python, as the other page suites)
"""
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
TOOLS = os.path.dirname(HERE)
ROOT = os.path.dirname(TOOLS)
sys.path.insert(0, os.path.join(ROOT, "tools"))
sys.path.insert(0, TOOLS)
from cdpshot import WS, EDGE  # noqa: E402
from hodlib import behaviourmod, hodmod, levelscript, test_mod2check as T, testmods2  # noqa: E402
from modloader import modloader as ml  # noqa: E402
from modloader.test_charviewer_page import free_port, wait_for  # noqa: E402

FAILS = []
IDS = ["script-%02d" % n for n in range(1, 71)]
FEATS = T.FORK | {"fields", ml.LEVEL_SCRIPTS_FEATURE}
NOTE = "its scripts won't run: too many script mods are on"


def check(c, what):
    print(("ok   " if c else "FAIL ") + what)
    if not c:
        FAILS.append(what)


def stamp(ld, feats):
    """The made-up game's openhod.json with these features."""
    type(ld.m).stamp = set(feats)
    with open(os.path.join(os.path.dirname(ld.exe), "openhod.json"), "w") as f:
        json.dump({"openhod": 1, "hodfork": 1, "version": "test", "mod_host_api": 2, "marks": [], "features": sorted(feats)}, f)


def script_mod(mid):
    return ({"format": "hodmod", "format_version": 1, "id": mid, "uuid": testmods2.uid(mid), "title": mid.title(),
             "version": 1, "needs": ["behaviour"],
             "behaviour": {"api": 1, "families": ["harmonyrecomp"], "scripts": [{"id": "main", "lua": "files/behaviour/main.lua"}]}},
            {"files/behaviour/main.lua": b"-- small\n"})


def chapter(tmp, n):
    d = os.path.join(tmp, "level%d" % n)
    os.makedirs(d, exist_ok=True)
    with open(os.path.join(d, "script.lua"), "w") as f:
        f.write("-- level\n")
    return {"kind": "mod", "package": n, "folder": d, "stages": [{"chapter": n}],
            "mod": {"uuid": testmods2.uid("level", str(n)), "title": "Level %d" % n, "installed_chapter": n}}


def text_test():
    print("-- the limit and the text")
    check(behaviourmod.script_mods_max() == 64 and behaviourmod.script_mods_max({"behaviour"}) == 64 and
          behaviourmod.script_mods_max({"script-mods-grow"}) is None, "64 without the stamp's script-mods-grow, no limit with it")
    mods = [{"id": "m%d" % n, "title": "M%d" % n, "characters": n == 4} for n in range(1, 6)]
    check(behaviourmod.over_limit(mods, 5) is None, "as many as the limit: nothing to say")
    one = behaviourmod.over_limit(mods, 4)
    check(one["text"] == "5 script mods are on, but this OpenHoD build runs 4. This one will not run: M5.", one["text"])
    three = behaviourmod.over_limit(mods, 2, "this game")
    check(three["text"] == "5 script mods are on, but this game runs 2. These will not run: M3, M4, M5.", three["text"])
    check([x["note"] for x in three["left"]] == [NOTE, NOTE + "; its character plays without its own moves", NOTE],
          "a left-out mod with a character says so")
    long = [{"id": "%02d" % n + "x" * 38, "title": "L%d" % n} for n in range(50)] + [{"id": "s", "title": "S"}]
    lim = behaviourmod.over_limit(long, 64)
    ids = [m["id"] for n, m in enumerate(long) if n in behaviourmod.fitting([m["id"] for m in long], 64)]
    check([x["title"] for x in lim["left"]] == ["L49"] and len(",".join(ids)) <= behaviourmod.MAX_IDS and ids[-1] == "s",
          "ids too long for the engine's list: the one that doesn't fit is left out and named: %s" % lim["text"])


    check(behaviourmod.over_limit(long * 20, None) is None, "no limit: 1020 mods, nothing to say")


def list_test(tmp):
    print("-- HOD_BEHAVIOUR: the ids, or their file when they don't fit a variable")
    root = os.path.join(tmp, "lists")
    path = os.path.join(root, "behaviour", "mods.txt")
    few, many = ["m%d" % n for n in range(300)], ["%04d" % n + "x" * 36 for n in range(1000)]
    check(behaviourmod.list_value(root, few) == ",".join(few) and behaviourmod.listed(root, ",".join(few)) == few and
          not os.path.exists(path), "300 ids: with commas, no file")
    value = behaviourmod.list_value(root, many)
    with open(path, "rb") as f:
        raw = f.read()
    check(value == "@mods.txt" and raw == "".join(x + "\n" for x in many).encode() and
          behaviourmod.listed(root, value) == many, "1000 ids of 40 letters: the file, an id a line")
    check(behaviourmod.list_value(root, few) == ",".join(few) and not os.path.exists(path), "the next start's file goes")
    check(behaviourmod.listed(root, "") == [], "no list, no ids")


def start_test(tmp, ld, cfg):
    print("-- 70 script mods on")
    mods = ld.m.list(cfg)
    act = ld.m.active(mods)
    check([m["id"] for m in act] == IDS, "all 70 can be on %s" % [(m["id"], m["reason"]) for m in mods if m not in act][:2])
    lim = ml.script_limit(cfg, act, [])
    want = "70 script mods are on, but this OpenHoD build runs 64. These will not run: Script-65, Script-66, Script-67, and 3 more."
    check(lim and lim["text"] == want and [x["id"] for x in lim["left"]] == IDS[64:], "the warning names the last 6: %s" % (
        lim and lim["text"]))
    value = ld.m.write_behaviour(act, cfg["content_root"], tmp, {}, cfg=cfg)
    base = os.path.join(ld.m.feature_root(), "behaviour")
    dirs = sorted(d for d in os.listdir(base) if os.path.isdir(os.path.join(base, d)))
    check(value.split(",") == IDS[:64] and dirs == IDS[:64], "the start lists and writes the first 64 (%d, %d)" % (
        len(value.split(",")), len(dirs)))
    check([m["id"] for m in ld.m.bh_start["act"]] == IDS[:64], "Reload knows only those")
    check(ml.script_limit(cfg, act[:64], []) is None, "64 on: no warning")

    print("-- another load order")
    ld.m.apply(cfg, {}, list(reversed(IDS)))
    act2 = ld.m.active(ld.m.list(cfg))
    check([x["id"] for x in ml.script_limit(cfg, act2, [])["left"]] == list(reversed(IDS))[64:], "the last 6 of that order")
    ld.m.apply(cfg, {}, IDS)

    print("-- level scripts load after the mods")
    pkgs = [chapter(tmp, 40), chapter(tmp, 41)]
    lim = ml.script_limit(cfg, act[:63], pkgs)
    check(lim and lim["text"] == "65 script mods are on, but this OpenHoD build runs 64. This one will not run: "
          "Level 41 (level script)." and lim["left"][0]["level"], "63 mods and 2 levels: %s" % (lim and lim["text"]))
    value = ml.start_level_scripts(cfg, pkgs, ",".join(IDS[:63]), lambda line: None)
    check(value.split(",")[63:] == [levelscript.mod_id(testmods2.uid("level", "40"))], "the start leaves the same one out")
    check(ml.script_limit(cfg, act[:62], pkgs) is None, "62 mods and 2 levels: no warning")

    print("-- a build without the limit, and one that runs no scripts")
    stamp(ld, FEATS | {behaviourmod.MODS_FEATURE})
    check(ml.script_limit(cfg, act, pkgs) is None, "no warning with script-mods-grow")
    value = ld.m.write_behaviour(act, cfg["content_root"], tmp, {}, cfg=cfg)
    value = ml.start_level_scripts(cfg, pkgs, value, lambda line: None)
    check(len(value.split(",")) == 72, "all 70 and both levels are in the start's list")
    stamp(ld, FEATS - {"behaviour"})
    check(ml.script_limit(cfg, act, pkgs) is None, "no script engine: no warning")
    stamp(ld, FEATS)


SUITE = r"""
(async () => {
  const out = [], ok = (n, c, d) => out.push([n, !!c, d === undefined ? '' : String(d)]);
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
  const till = async (f) => { for (let i = 0; i < 150 && !f(); i++) await sleep(100); return f(); };
  await till(() => typeof L !== 'undefined' && L.state && L.hm);
  ok('the page loaded its state', typeof L !== 'undefined' && L.state && L.hm);
  if (typeof L === 'undefined' || !L.hm) return out;
  const b = $('sm-banner'), shown = () => !b.classList.contains('hidden');
  const items = () => [...b.querySelectorAll('li')].map((x) => x.textContent);
  ok('the banner shows', shown() && b.textContent.includes('70 script mods are on, but this OpenHoD build runs 64. These will not run: Script-65, Script-66, Script-67, and 3 more.'), b.textContent);
  ok('its details name the last 6', items().length === 6 && ['65', '66', '67', '68', '69', '70'].every((n, i) => items()[i].startsWith('Script-' + n + ':')), items().join());
  const noted = () => [...document.querySelectorAll('li[data-hm]')].filter((x) => x.textContent.includes("its scripts won't run")).map((x) => x.dataset.hm);
  ok('those six have the note in the list', noted().length === 6 && noted().includes('script-65') && noted().includes('script-70'), noted().join());
  hmSet('script-01', false);
  await till(() => items().length === 5);
  ok('one planned off: 69, five left out', b.textContent.includes('69 script mods are on') && items().length === 5 && items()[0].startsWith('Script-66'), b.textContent);
  for (const n of ['02', '03', '04', '05', '06']) hmSet('script-' + n, false);
  await till(() => !shown());
  ok('six planned off: no banner and no notes', !shown() && !noted().length, noted().join());
  hmSet('script-06', true);
  await till(shown);
  ok('one planned on again: the banner is back', b.textContent.includes('65 script mods are on') && items().length === 1, b.textContent);
  return out;
})()
"""


def page_test(ld, cfg, tmp):
    print("-- the page")
    real = ml.config, ml.game_running, sys.argv
    ml.config, ml.game_running = (lambda: dict(cfg)), (lambda: False)
    lp, dbg = free_port(), free_port()
    profile, edge = tempfile.mkdtemp(prefix="hodsl-suite-"), None
    sys.argv = ["modloader.py", "--no-browser", "--port", str(lp)]
    threading.Thread(target=ml.main, daemon=True).start()
    try:
        base = "http://127.0.0.1:%d" % lp
        page = wait_for(base + "/")
        check(page is not None and b'id="sm-banner"' in page, "the page has the banner")
        if page is None:
            return
        edge = subprocess.Popen([next(b for b in EDGE if os.path.isfile(b)), "--headless=new", "--disable-gpu",
                                 "--remote-debugging-port=%d" % dbg, "--user-data-dir=" + profile, "--window-size=1400,900",
                                 "about:blank"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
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
        ws.call("Page.navigate", url=base + "/")
        time.sleep(2)
        r = ws.call("Runtime.evaluate", expression=SUITE, awaitPromise=True, returnByValue=True, timeout=90000)
        val = r.get("result", {}).get("value")
        if not isinstance(val, list):
            check(False, "the in-page suite gave no result: %s" % str(r)[:400])
            return
        for name, good, detail in val:
            check(good, name + ("" if good else " (%s)" % detail[:300]))
    finally:
        ml.config, ml.game_running, sys.argv = real
        if edge:
            edge.terminate()
            try:
                edge.wait(10)
            except Exception:  # noqa: BLE001
                edge.kill()
        shutil.rmtree(profile, ignore_errors=True)


def main():
    text_test()
    with tempfile.TemporaryDirectory(prefix="scriptlist_") as t:
        list_test(t)
    tmp = tempfile.mkdtemp(prefix="hodsl-data-")
    identify = hodmod.identify
    try:
        hodmod.identify = lambda exe: {"path": exe, "sha256": "0" * 64, "family": "harmonyrecomp", "known": True, "build": None}
        ml.DATA = os.path.join(tmp, "loader_data")
        os.makedirs(ml.DATA)
        ml.WAIT_NOTE, ml.ONLINE.data_dir = os.path.join(ml.DATA, "start_wait.json"), ml.DATA
        ld = T.Loader(tmp, feats=FEATS, exe=os.path.join(tmp, "game", "harmonyrecomp.exe"))
        os.makedirs(os.path.dirname(ld.exe))
        with open(ld.exe, "wb") as f:
            f.write(b"MZ")
        stamp(ld, FEATS)
        ld.m.restore_files = lambda cfg: []
        ld.put(*[script_mod(mid) for mid in IDS])
        ml.HODMODS = ld.m
        cfg = {"exe": ld.exe, "content_root": ld.root}
        start_test(tmp, ld, cfg)
        page_test(ld, cfg, tmp)
    finally:
        hodmod.identify = identify
        shutil.rmtree(tmp, ignore_errors=True)
    print("%s: %d failed" % ("FAIL" if FAILS else "PASS", len(FAILS)))
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
