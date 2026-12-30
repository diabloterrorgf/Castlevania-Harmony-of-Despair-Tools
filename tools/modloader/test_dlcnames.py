"""The official DLC known by content, not by file or folder names (hodlib/officialdlc.py, B-online-renamed-dlc-refused), and the
Mod Loader's offer to give such a folder its own name, with the way back. Everything in a temp folder with made-up files.

  .venv/Scripts/python.exe -I tools/modloader/test_dlcnames.py [--no-page]     (--no-page: without the page itself, which runs in headless Edge)
"""
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import time
import types

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
ROOT = os.path.dirname(TOOLS)
sys.path.insert(0, TOOLS)
from hodlib import buildtarget, chapterpack, customenemies, dlcdiag, enemyrun, gamepackages, gamepaths, library, moduleclone, officialdlc as O  # noqa: E402
from hodlib import hodmod  # noqa: E402
from modloader import forkinstall  # noqa: E402
from modloader import modloader as ml  # noqa: E402

fails = 0
SUB = os.path.join("0000000000000000", "58410A7A")


def check(ok, what):
    global fails
    if not ok:
        fails += 1
        print("FAIL:", what)


def put(path, data=b"x"):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(data)


def read(path):
    with open(path, "rb") as f:
        return f.read()


def package(root, content=2, title=0x58410A7A):
    h = bytearray(0x400)
    h[:4] = b"LIVE"
    h[0x344:0x348], h[0x360:0x364], h[0x381:0x395] = struct.pack(">I", content), struct.pack(">I", title), bytes.fromhex(root)
    return bytes(h)


def header(folder, title):
    h = gamepackages.header_file("x" * 42, title)
    return h[:0x108] + folder.encode("utf-8")[:42].ljust(42, b"\0") + h[0x132:]


def dlc(content, number, folder, headers=True, mark=True):
    """An installed DLC as the runtime leaves it."""
    d = O.BY_NUMBER[number]
    put(os.path.join(content, SUB, "00000002", folder, "000info", "package%02d.dat" % number))
    if mark:   # (the packages' own spelling has capitals)
        put(os.path.join(content, SUB, "00000002", folder, *d.mark.replace("dll_region", "DLL_Region").split("/")), folder.encode())
    if headers:
        put(os.path.join(content, SUB, "Headers", "00000002", folder + ".header"), header(folder, d.title))
        put(os.path.join(content, SUB, "Headers", "00000002", folder + ".package.toml"), b"title_id = 1\n")


def tree(top):
    return {os.path.relpath(os.path.join(d, n), top): read(os.path.join(d, n)) for d, _, names in os.walk(top) for n in names}


def raises(kind, f, *a):
    try:
        f(*a)
    except kind as e:
        return str(e) or "?"
    return ""


def tables(tmp):
    check(sorted(O.BY_NUMBER) == sorted(gamepaths.OFFICIAL_NAMES), "the same numbers as gamepaths")
    check({d.number: d.title for d in O.DLC} == gamepaths.OFFICIAL_NAMES, "the same titles as gamepaths")
    check(all(len(d.root) == 40 and re.fullmatch(r"[0-9A-F]{42}", d.name) and d.mark == d.mark.lower() for d in O.DLC), "the rows' shape")
    head = os.path.join(os.environ.get("HOD_FORK_TREE") or enemyrun.FORK_TREE, "src", "hod", "ids", "officialdlc.h")
    if os.path.isfile(head):
        with open(head, encoding="utf-8") as f:
            rows = re.findall(r'\{(\d+), "([^"]+)", "([0-9a-f]{40})", "([0-9A-F]{42})",\s*"([^"]+)"\}', f.read())
        check([O.Dlc(int(r[0]), *r[1:]) for r in rows] == list(O.DLC), "the game has the same table: %d rows" % len(rows))
    else:
        print("  (this fork checkout has no officialdlc.h yet: the two tables are not compared)")
    p = os.path.join(tmp, "files", "legion backup (1).bin")
    put(p, package(O.BY_NUMBER[2].root))
    check(O.of_file(p) == O.BY_NUMBER[2] and O.own_file_name(p) == O.BY_NUMBER[2].name, "a renamed file is known")
    for name, data in (("other", package("00" * 20)), ("update", package(O.BY_NUMBER[2].root, 0xB0000)),
                       ("game", package(O.BY_NUMBER[2].root, 2, 1)), ("text", b"LIVE")):
        q = os.path.join(tmp, "files", name)
        put(q, data)
        check(O.of_file(q) is None and O.own_file_name(q) == name, "%s is none" % name)


def readers(tmp):
    c = os.path.join(tmp, "readers")
    mk = os.path.join(c, SUB, "00000002")
    own = O.BY_NUMBER[2].name
    dlc(c, 2, "0 legion")
    dlc(c, 2, own)
    dlc(c, 2, own + " - Copy")   # (its name is too long for the runtime: never the DLC, and no second claim either)
    dlc(c, 4, "origins.pkg")
    dlc(c, 12, "HoDMod_12")
    dlc(c, 13, "fan", mark=False)
    dlc(c, 14, "with a mod.json")
    put(os.path.join(mk, "with a mod.json", "mod.json"), b"{}")
    check(O.folders(mk) == {2: [own, "0 legion"], 4: ["origins.pkg"]}, "by content, each once: %r" % O.folders(mk))
    check(O.spares(mk) == {"0 legion", own + " - Copy"} and O.folders(os.path.join(tmp, "nowhere")) == {}, "the second one")
    for n in ("x.old", "x.tmp", "x.installing", own + " - Copy", "é" * 22):
        dlc(os.path.join(tmp, "left"), 4, n)
    check(O.folders(os.path.join(tmp, "left", SUB, "00000002")) == {}, "leftovers and names over 42 bytes: %r" % O.folders(
        os.path.join(tmp, "left", SUB, "00000002")))
    check([w["folder"] for w in O.wrong_names(mk)] == ["origins.pkg"], "only the one without its name")
    check(customenemies.package_folders(mk)[2] == os.path.join(mk, own), "package_folders takes the game's")
    check(moduleclone.content_reader(mk)("dlc:02/dll/enemy/DLL_Region.dll") == own.encode(), "content_reader too, no refusal")
    s = hodmod.Stack(None, None, mk)
    check(s.dlc_folder(2) == own and s.dlc_claimed(2) == 1 and s.dlc_folder(4) == "origins.pkg", "a mod's files too")
    check(dlcdiag.installed_numbers(c)[2] == own, "the DLC codes too")
    was, library.CONTENT = library.CONTENT, mk
    try:
        got = [os.path.basename(f) for f in library.official_folders()]
    finally:
        library.CONTENT = was
    check(own in got and "origins.pkg" in got and "0 legion" not in got, "the editor's sources: %r" % got)


def renaming(tmp):
    c = os.path.join(tmp, "rename")
    mk, hd = (os.path.join(c, SUB, *p) for p in (("00000002",), ("Headers", "00000002")))
    new = O.BY_NUMBER[4].name
    dlc(c, 4, "Origins é.pkg")
    before = tree(c)
    O.rename(mk, hd, "Origins é.pkg", new)
    check(sorted(os.listdir(mk)) == [new] and sorted(os.listdir(hd)) == [new + ".header", new + ".package.toml"], "folder and its files moved")
    check(read(os.path.join(hd, new + ".header")) == header(new, "Origins"), "the header names the new folder")
    check(O.wrong_names(mk) == [], "nothing left to rename")
    O.rename(mk, hd, new, "Origins é.pkg")
    now = tree(c)
    check(set(now) == set(before), "back: the same files")
    head = os.path.join(SUB, "Headers", "00000002", "Origins é.pkg.header")
    check(now[head][0x108:0x132].rstrip(b"\0").decode("utf-8") == "Origins é.pkg", "the header names the old folder again")
    check(all(now[k] == before[k] for k in before if k != head), "nothing else changed")
    dlc(c, 2, new)   # (another DLC under this one's name)
    check("there already" in raises(ValueError, O.rename, mk, hd, "Origins é.pkg", new), "a taken name is refused")
    check([w["number"] for w in O.wrong_names(mk)] == [2], "only what can be renamed is offered: %r" % O.wrong_names(mk))
    for bad in ("..", "a/b", "a\\b", "c:x", ""):
        check(raises(ValueError, O.rename, mk, hd, "Origins é.pkg", bad), "no folder name: %r" % bad)
    if os.name == "nt":   # (a file in use: Windows moves no folder then)
        c2 = os.path.join(tmp, "busy")
        dlc(c2, 4, "o")
        mk2, hd2 = (os.path.join(c2, SUB, *p) for p in (("00000002",), ("Headers", "00000002")))
        before = tree(c2)
        with open(os.path.join(mk2, "o", "000info", "package04.dat"), "rb"):
            check(raises(OSError, O.rename, mk2, hd2, "o", new), "in use: refused")
        check(tree(c2) == before, "and everything is as it was")


def loader(tmp):
    exe = os.path.join(tmp, "game", "harmonyrecomp.exe")
    c = os.path.join(tmp, "loader")
    put(exe, b"MZ")
    cfg = {"exe": exe, "content_root": c}
    mk = os.path.join(c, SUB, "00000002")
    ml.DATA = os.path.join(tmp, "data")
    ml.config = ml._need_configured = lambda: cfg
    out = []
    running = [True]
    ml.game_running = lambda: running[0]

    def call(action, **req):
        h = types.SimpleNamespace(body=lambda n=0: json.dumps(req).encode(), send_json=lambda o, code=200: out.append(o), send_error=out.append)
        ml.Handler.route(h, "/api/dlc/names/" + action, {})
        return out[-1]["result"]
    dlc(c, 2, "legion.pkg")
    dlc(c, 4, "origins.pkg")
    dlc(c, 12, O.BY_NUMBER[12].name)
    has = [False]
    ml.forkstamp = types.SimpleNamespace(**{**vars(ml.forkstamp), "fork_has_feature": lambda e, f: has[0] and f == O.FEATURE})
    check(ml.dlc_names_view(cfg) == {"wrong": [], "done": []}, "an older build: nothing is offered")
    running[0] = False
    check("update it first" in raises(chapterpack.PackError, call, "rename"), "and nothing renamed")
    running[0] = True
    has[0] = True
    v = ml.dlc_names_view(cfg)
    check([w["title"] for w in v["wrong"]] == ["One Who is Many", "Origins"] and not v["done"], "two are offered: %r" % v)
    check("close the game" in raises(chapterpack.PackError, call, "rename"), "not while the game runs")
    running[0] = False
    check(raises(chapterpack.PackError, call, "delete"), "an unknown action")
    before = tree(c)
    r = call("rename", folders=["legion.pkg", "../x"])
    check(r == {"changed": ["One Who is Many"], "problems": []} and os.path.isdir(os.path.join(mk, O.BY_NUMBER[2].name)), "one renamed: %r" % r)
    v = ml.dlc_names_view(cfg)
    check([w["folder"] for w in v["wrong"]] == ["origins.pkg"] and [d["folder"] for d in v["done"]] == ["legion.pkg"], "the page's view: %r" % v)
    call("leave", folders=["origins.pkg"])
    check(ml.dlc_names_view(cfg)["wrong"] == [], "left as it is, not asked again")
    call("seen")
    check(ml.dlc_names_view(cfg) == {"wrong": [], "done": []}, "OK: the note is gone")
    r = call("back", folders=["legion.pkg"])
    check(r["changed"] == ["One Who is Many"] and tree(c) == before, "the way back, also later: %r" % r)
    check(ml._dlc_names()["done"] == [] and call("back") == {"changed": [], "problems": []}, "nothing to undo any more")
    was, O.rename = O.rename, lambda *a: (_ for _ in ()).throw(OSError("in use"))
    try:
        r = call("rename", folders=["legion.pkg"])
    finally:
        O.rename = was
    check(r["changed"] == [] and "in use" in r["problems"][0] and ml._dlc_names()["done"] == [], "a failed one is told: %r" % r)
    put(os.path.join(ml.DATA, ml.DLC_NAMES), b"[1]")
    check(ml._dlc_names() == {"done": [], "leave": []}, "a strange file")


def install(tmp):
    """A new copy's dlc folder: official packages under their own names, one of each."""
    b, gd, src, dest = (os.path.join(tmp, "inst", n) for n in ("build", "game", "dlc", "copy"))
    put(os.path.join(b, forkinstall.EXE), b"MZ")
    put(os.path.join(b, "openhod.json"), json.dumps({"fork": "openhod", "version": "1", "platform": buildtarget.host()}).encode())
    put(os.path.join(gd, "data", "stage", "s.bin"))
    put(os.path.join(src, "legion.pkg"), package(O.BY_NUMBER[2].root))
    put(os.path.join(src, "legion copy.pkg"), package(O.BY_NUMBER[2].root))
    put(os.path.join(src, "fan.pkg"), package("11" * 20))
    if not forkinstall.is_build(b):
        return check(False, "the made-up build is one")
    forkinstall.install(b, dest, gd, dlc_dirs=[src], save_location="install")
    check(sorted(os.listdir(os.path.join(dest, "dlc"))) == [O.BY_NUMBER[2].name, "fan.pkg"], "installed under their names: %r" % os.listdir(os.path.join(dest, "dlc")))
    check(sorted(os.listdir(src)) == ["fan.pkg", "legion copy.pkg", "legion.pkg"], "the player's own files stay")


LAUNCHER = '''import os, sys
sys.path.insert(0, %(tools)r)
from modloader import modloader as ml
ml.DATA = %(data)r
os.makedirs(ml.DATA, exist_ok=True)
cfg = {"exe": %(exe)r, "content_root": %(content)r}
ml.config = lambda: cfg
ml._need_configured = lambda: cfg
ml.WAIT_NOTE = os.path.join(ml.DATA, "start_wait.json")
ml.ONLINE.data_dir = ml.DATA
ml.game_running = lambda: False
real = ml.state
view = lambda st: dict(st, dlc_names=ml.dlc_names_view(cfg))
ml.state = lambda *a, **k: view(real(*a, **k))
ml.forkstamp.fork_has_feature = lambda e, f: f == "dlc-by-content"
sys.argv = ["modloader.py", "--no-browser", "--port", %(port)r]
ml.main()
'''
SUITE = r"""
(async () => {
  const out = [], ok = (n, c, d) => out.push([n, !!c, d === undefined ? '' : String(d)]);
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
  const until = async (f) => { for (let i = 0; i < 150 && !f(); i++) await sleep(100); return f(); };
  window.confirm = (t) => { window.asked = t; return true; };
  await until(() => typeof L !== 'undefined' && L.state);
  ok('the offer shows', await until(() => $('dlc-names-fix')), document.body.innerText.slice(0, 200));
  if (!$('dlc-names-fix')) return out;
  ok('it names the DLC', $('dlc-names').innerText.includes('Origins'), $('dlc-names').innerText);
  $('dlc-names-fix').click();
  ok('renamed, with an Undo', await until(() => $('dlc-names-back') && !$('dlc-names-fix')), $('status').textContent);
  ok('asked first, with both names', (window.asked || '').includes('origins.pkg'), window.asked);
  $('dlc-names-back').click();
  ok('Undo brings the offer back', await until(() => $('dlc-names-fix') && !$('dlc-names-back')), $('status').textContent);
  $('dlc-names-leave').click();
  ok('Leave them: the line goes', await until(() => !$('dlc-names')), $('status').textContent);
  return out;
})()
"""


def page(tmp):
    sys.path.insert(0, os.path.join(ROOT, "tools"))
    from cdpshot import WS, EDGE
    from modloader.test_charviewer_page import free_port, wait_for
    c, exe = os.path.join(tmp, "page"), os.path.join(tmp, "game", "harmonyrecomp.exe")
    dlc(c, 4, "origins.pkg")
    lp, dbg = free_port(), free_port()
    run = os.path.join(tmp, "run.py")
    put(run, (LAUNCHER % {"tools": TOOLS, "data": os.path.join(tmp, "pagedata"), "exe": exe, "content": c, "port": str(lp)}).encode("utf-8"))
    procs = [subprocess.Popen([sys.executable, "-I", run], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)]
    try:
        wait_for("http://127.0.0.1:%d/" % lp)
        procs.append(subprocess.Popen([next(b for b in EDGE if os.path.isfile(b)), "--headless=new", "--remote-debugging-port=%d" % dbg, "--user-data-dir=" + os.path.join(tmp, "edge"),
                                       "--no-first-run", "--window-size=1400,900", "about:blank"],
                                      stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL))
        wait_for("http://127.0.0.1:%d/json" % dbg)
        import urllib.request
        tab = None
        for _ in range(60):
            tabs = json.load(urllib.request.urlopen("http://127.0.0.1:%d/json" % dbg))
            tab = next((t for t in tabs if t["type"] == "page"), None)
            if tab:
                break
            time.sleep(0.25)
        ws = WS(tab["webSocketDebuggerUrl"])
        ws.call("Page.enable")
        ws.call("Page.navigate", url="http://127.0.0.1:%d/" % lp)
        time.sleep(2)
        got = ws.call("Runtime.evaluate", expression=SUITE, awaitPromise=True, returnByValue=True)
        for name, good, detail in got["result"]["value"]:
            check(good, "page: %s: %s" % (name, detail))
        print("  page: %d checks" % len(got["result"]["value"]))
    finally:
        for p in reversed(procs):
            p.kill()
            p.wait()


def main():
    tmp = tempfile.mkdtemp(prefix="dlcnames_")
    try:
        tables(tmp)
        readers(tmp)
        renaming(tmp)
        loader(tmp)
        install(tmp)
        if "--no-page" not in sys.argv:
            page(tmp)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print("dlcnames: %s" % ("%d failed" % fails if fails else "all passed"))
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
