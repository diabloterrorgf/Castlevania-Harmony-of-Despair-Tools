"""Headless Edge suite for the Mods pane's New mod... button (T-loader-new-mod-button): the dialog lists modnew's kinds
and offers the Documents folder; a bad name shows the reason in the dialog; Make writes a skeleton at
<folder>/<name> (as `hodtools new`) and asks Explorer to open it; the same name again is refused (the folder exists);
the made skeleton packs and checks with hodtools (the row's done-when). Own PID on a spare port; loader data, the
"game" and the home folder in a temp folder (never the real ones); Explorer is never started (open_folder is recorded).

  py -3 -I tools/modloader/test_newmod_page.py        (or the .venv python, as the other page suites)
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
sys.path.insert(0, os.path.join(ROOT, "tools"))
sys.path.insert(0, TOOLS)
from cdpshot import WS, EDGE  # noqa: E402
from modloader.test_charviewer_page import free_port, wait_for, PY  # noqa: E402
from hodlib import modnew  # noqa: E402

LAUNCHER = '''import json, os, sys
os.environ["USERPROFILE"] = %(home)r   # (os.path.expanduser: new_mod_info's Documents)
os.environ["HOME"] = %(home)r
sys.path.insert(0, %(tools)r)
from modloader import modloader as ml
ml.DATA = %(data)r
os.makedirs(ml.DATA, exist_ok=True)
ml.config = lambda: {"exe": %(exe)r}
ml.WAIT_NOTE = os.path.join(ml.DATA, "start_wait.json")
ml.ONLINE.data_dir = ml.DATA
ml.game_running = lambda: False
def _opened(p):   # (never Explorer in a test: the folder it would open, one line each)
    with open(%(opened)r, "a", encoding="utf-8") as f:
        f.write(p + "\\n")
ml.open_folder = _opened
sys.argv = ["modloader.py", "--no-browser", "--port", %(port)r]
ml.main()
'''

SUITE = r"""
(async () => {
  const out = [], ok = (n, c, d) => out.push([n, !!c, d === undefined ? '' : String(d)]);
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
  for (let i = 0; i < 100 && !(typeof L !== 'undefined' && L.state); i++) await sleep(100);
  ok('the page loaded its state', typeof L !== 'undefined' && L.state);
  if (typeof L === 'undefined' || !L.state) return out;
  ok('the button sits in the Mods pane head beside Add...', !!document.querySelector('.pane-head #btn-newmod'));
  await $('btn-newmod').onclick(); await sleep(400);
  ok('the dialog opens', $('dlg-newmod').open);
  const kinds = [...$('nm-kind').options].map((o) => o.value);
  ok('it lists the skeleton kinds', kinds.join() === '__KINDS__', kinds.join());
  ok('it offers the Documents folder', $('nm-folder').value === String.raw`__DOCS__`, $('nm-folder').value);
  $('nm-name').value = 'Bad Name'; await $('nm-make').onclick(); await sleep(300);
  ok('a bad name: the reason in the dialog, as an error', /lower case/.test($('nm-msg').textContent) && $('nm-msg').classList.contains('err'), $('nm-msg').textContent);
  $('nm-kind').value = 'script'; $('nm-name').value = 'test-mod'; $('nm-title').value = 'My "Test" Mod';
  await $('nm-make').onclick(); await sleep(300);
  ok('Make: made, with the next steps', /^Made .*test-mod/.test($('nm-msg').textContent) && /Pack and add/.test($('nm-msg').textContent) && !$('nm-msg').classList.contains('err'), $('nm-msg').textContent);
  ok('the name and title are cleared for the next one', $('nm-name').value === '' && $('nm-title').value === '');
  $('nm-name').value = 'test-mod'; await $('nm-make').onclick(); await sleep(300);
  ok('the same name again: refused (the folder exists)', /exists/.test($('nm-msg').textContent) && $('nm-msg').classList.contains('err'), $('nm-msg').textContent);
  $('nm-kind').value = 'item'; $('nm-name').value = 'test-item'; await $('nm-make').onclick(); await sleep(300);
  ok('an item mod too', /^Made .*test-item/.test($('nm-msg').textContent), $('nm-msg').textContent);
  $('nm-close').click(); await sleep(200);
  ok('Close closes it', !$('dlg-newmod').open);
  ok('the page plan is untouched (no own change)', !L.ownChange);
  return out;
})()
"""


def main():
    lp, dbg = free_port(), free_port()
    fails = []
    proc = edge = None
    profile = tempfile.mkdtemp(prefix="hodnm-suite-")
    data = tempfile.mkdtemp(prefix="hodnm-data-")
    game = os.path.join(data, "game")
    home = os.path.join(data, "home")
    docs = os.path.join(home, "Documents")
    os.makedirs(game)
    os.makedirs(docs)
    open(os.path.join(game, "harmonyrecomp.exe"), "wb").write(b"MZ")
    opened = os.path.join(data, "opened.txt")
    launcher = os.path.join(data, "launch_loader.py")
    with open(launcher, "w", encoding="utf-8") as f:
        f.write(LAUNCHER % {"tools": TOOLS, "data": os.path.join(data, "loader_data"), "port": str(lp), "home": home,
                            "exe": os.path.join(game, "harmonyrecomp.exe"), "opened": opened})

    def check(c, w):
        print(("ok   " if c else "FAIL ") + w)
        if not c:
            fails.append(w)

    try:
        proc = subprocess.Popen([PY, launcher], cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        base = "http://127.0.0.1:%d" % lp
        page = wait_for(base + "/")
        check(page is not None and b'id="btn-newmod"' in page and b'id="dlg-newmod"' in page,
              "the page has the New mod button and dialog")
        if page is None:
            return 1
        browser = next(b for b in EDGE if os.path.isfile(b))
        edge = subprocess.Popen([browser, "--headless=new", "--disable-gpu", "--remote-debugging-port=%d" % dbg,
                                 "--user-data-dir=" + profile, "--window-size=1400,900", "about:blank"],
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
        ws.call("Page.navigate", url=base + "/")
        time.sleep(2)
        suite = SUITE.replace("__KINDS__", ",".join(modnew.KINDS)).replace("__DOCS__", docs)
        r = ws.call("Runtime.evaluate", expression=suite, awaitPromise=True, returnByValue=True, timeout=60000)
        val = r.get("result", {}).get("value")
        if not isinstance(val, list):
            check(False, "the in-page suite gave no result: %s" % str(r)[:400])
        else:
            for name, good, detail in val:
                check(good, name + ("" if good else " (%s)" % detail[:300]))
        made = os.path.join(docs, "test-mod")
        m = json.load(open(os.path.join(made, "hodmod.json"), encoding="utf-8")) if os.path.isfile(
            os.path.join(made, "hodmod.json")) else {}
        check(m.get("id") == "test-mod" and m.get("title") == 'My "Test" Mod', "the skeleton's hodmod.json has the id and title")
        lines = open(opened, encoding="utf-8").read().split() if os.path.isfile(opened) else []
        check(lines == [made, os.path.join(docs, "test-item")], "Explorer was asked to open each new folder once: %s" % lines)
        hodtools = os.path.join(TOOLS, "hodtools.py")
        for name in ("test-mod", "test-item"):
            folder = os.path.join(docs, name)
            pk = subprocess.run([sys.executable, "-I", hodtools, "pack", folder], capture_output=True, text=True)
            built = os.path.join(folder, name + ".hodmod")
            check(pk.returncode == 0 and os.path.isfile(built), "%s: hodtools pack accepts it (%s)" % (
                name, (pk.stdout + pk.stderr).strip()[-200:]))
            ck = subprocess.run([sys.executable, "-I", hodtools, "check", built], capture_output=True, text=True)
            said = (ck.stdout + ck.stderr).strip()   # (the skeletons are for OpenHoD: another game, or none, is no fault of theirs)
            check("every script loads" in said and (ck.returncode == 0 or "only OpenHoD runs" in said or "no game found" in said),
                  "%s: hodtools check passes the .hodmod (%s)" % (name, said[-200:]))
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
