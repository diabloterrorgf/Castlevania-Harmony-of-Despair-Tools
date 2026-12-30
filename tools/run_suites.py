"""Runs the in-page browser suites (tools/editor/static/tests/*.js) headlessly, one command.

  .venv/Scripts/python.exe -I tools/run_suites.py                 every suite
  .venv/Scripts/python.exe -I tools/run_suites.py shapes cereopen  only suites whose name contains one of the words
  options: --timeout SECONDS (per suite, default 180)   --list   --no-py (skip the Python suites)
           --only a,b,c   exactly these suites (tools/run_all_tests.py gives each of its parts a list)
           --slow MS      as on a slow PC: a quarter of the processor, and each POST waits MS (which suites wait by the clock?)
           --make-level   only make or refresh projects/suite_ch1.json, the level the suites and some Python tests read

It starts the Level Editor server on a free port and headless Edge (CDP), loads a fresh page for each suite
("/" for most, "/music", "/hodmods?mod=collision-shapes" for those), evaluates the suite file and reads its own result (a list of
[name, ok, detail], the "name: n/m passed" text, or {passed, failed, failures}). Two Python suites run too:
tests/musicpacks_api.py (against the editor server) and hodlib/test_modview_page.py (starts the Mod Loader itself;
that one also checks the HoD Mods page on the Mod Loader's server). Suites that need the player's game files
(paths.json) are skipped with a note when there are none. Every process it starts is stopped by its own PID.
Exit code 1 on any failure or timeout; the report goes to work/suite_report.txt. Suites share projects/ on disk,
so they run one after the other; don't run two runners at once, and don't use the editor server on the same checkout
for something else meanwhile (the suites write and remove throwaway projects).
"""
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
TESTS = os.path.join(HERE, "editor", "static", "tests")
sys.path.insert(0, os.path.join(ROOT, "tools"))
from cdpshot import WS, EDGE  # noqa: E402

PY = os.path.join(ROOT, ".venv", "Scripts", "python.exe")
if not os.path.isfile(PY):
    PY = sys.executable

SERVER_LOG = os.path.join(ROOT, "work", "suite_server.log")   # the editor server's output during the last run
PAGES = {"musictab": "/music", "hodmods": "/hodmods?mod=collision-shapes"}
# suites that don't open suite_ch1 but still read the player's game files
NEEDS_GAME = {"enemylib", "customenemies", "catacombs", "previewgame", "quickvariants"}
SKIP_ALWAYS = {"testlevel": "helper: makes projects/suite_ch1.json; every level suite runs it first",
               "charviewer": "a Mod Loader page: py:test_charviewer_page runs it",
               "artbrowser": "a Mod Loader page: py:test_artbrowser_page runs it",
               "charbuild": "a Mod Loader page: py:test_charbuild_page runs it",
               "charmoves": "a Mod Loader page: py:test_charbuild_page runs it"}


# Runs first in every page the runner opens: notes script errors, unhandled rejections, console errors and warnings,
# fetches still waiting and slow ones, so a page that never gets ready can say why (Browser.diagnose).
PROBE = r"""(() => {
  if (window.__suiteDiag) return;
  const d = window.__suiteDiag = { t0: Date.now(), notes: [], pending: {}, n: 0 };
  const note = (s) => {
    try { if (d.notes.length < 40) d.notes.push(((Date.now() - d.t0) / 1000).toFixed(1) + 's ' + String(s).slice(0, 300)); } catch (e) { /* unprintable */ }
  };
  addEventListener('error', (e) => note('error: ' + (e.message || (e.target && (e.target.src || e.target.href)) || e.type)), true);
  addEventListener('unhandledrejection', (e) => note('rejection: ' + ((e.reason && (e.reason.stack || e.reason.message)) || e.reason)));
  for (const k of ['error', 'warn']) {
    const o = console[k];
    console[k] = function (...a) {
      try { note(k + ': ' + a.map((x) => (x && x.stack) || String(x)).join(' ')); } catch (e) { /* unprintable */ }
      return o.apply(this, a);
    };
  }
  const of = window.fetch;
  window.fetch = function (u) {
    const id = ++d.n, url = String((u && u.url) || u).slice(0, 200), t = Date.now();
    d.pending[id] = url;
    const done = () => { delete d.pending[id]; if (Date.now() - t > 3000) note('slow fetch ' + (Date.now() - t) + 'ms ' + url); };
    const p = of.apply(this, arguments);
    p.then(done, (e) => { done(); note('fetch failed ' + url + ': ' + e); });
    return p;
  };
})();"""
# CDP events kept for that: the renderer crashing, the debugger losing the page, a native alert/confirm blocking it
WATCH = {"Inspector.targetCrashed", "Inspector.detached", "Page.javascriptDialogOpening", "Network.loadingFailed"}
DIAG = r"""(() => {
  const d = window.__suiteDiag || {}, st = document.getElementById('status');
  let last = null; try { last = localStorage.getItem('hod-last-project'); } catch (e) { /* */ }
  return JSON.stringify({
    url: location.href, readyState: document.readyState, since_start_s: d.t0 ? (Date.now() - d.t0) / 1000 : null,
    S: typeof S === 'undefined' ? 'undefined' : { ready: !!S.ready, index: !!S.index, project: S.project ? S.project.name : null },
    status: st ? st.textContent : null, last_project: last,
    open_dialogs: [...document.querySelectorAll('dialog[open]')].map((x) => x.id),
    pending_fetches: Object.values(d.pending || {}), notes: d.notes || 'no probe',
  });
})()"""


def free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


def wait_for(url, tries=240):
    for _ in range(tries):
        try:
            return urllib.request.urlopen(url, timeout=5).read()
        except Exception:  # noqa: BLE001
            time.sleep(0.5)
    return None


def stop(p):
    if p and p.poll() is None:
        if os.name == "nt":   # (the whole tree: a Python suite starts servers and Edge of its own)
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(p.pid)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        p.terminate()
        try:
            p.wait(10)
        except Exception:  # noqa: BLE001
            p.kill()


def have_game():
    try:
        with open(os.environ.get("HOD_PATHS_JSON") or os.path.join(ROOT, "paths.json"), encoding="utf-8") as f:   # (as hodlib/gamepaths.py)
            gd = json.load(f).get("game_data")
    except Exception:  # noqa: BLE001
        gd = None
    return bool(gd) and os.path.isdir(os.path.join(gd, "data"))


def normalize(val):
    """-> (passed, failed, [failure lines]) from whatever the suite returned, or None if unreadable."""
    if isinstance(val, str):
        try:
            val = json.loads(val)
        except ValueError:
            m = re.search(r"(\d+)/(\d+)", val)
            if not m:
                return None
            lines = [l for l in val.splitlines() if l.startswith("FAIL")]
            p, t = int(m.group(1)), int(m.group(2))
            return p, t - p, lines
    if isinstance(val, list):
        bad = [v for v in val if not v[1]]
        return len(val) - len(bad), len(bad), ["FAIL %s: %s" % (v[0], str(v[2] if len(v) > 2 else "")[:300]) for v in bad]
    if isinstance(val, dict) and "passed" in val:
        fl = val.get("failures") or []
        return val["passed"], val.get("failed", len(fl)), ["FAIL %s" % (json.dumps(f)[:300]) for f in fl]
    return None


SLOW = 0   # (--slow: what a page sends to be saved or worked on arrives late, what it reads does not: a wait of a fixed time shows itself)
SLOWED = ("{ const real = window.fetch; window.fetch = async (u, o) => { if (o && o.method === 'POST') await new Promise((r) => setTimeout(r, %d)); "
          "return real(u, o); }; }")


class Browser:
    def __init__(self):
        self.edge = None
        self.ws = None
        self.profile = None
        self.events, self.urls = [], {}
        self.t_load = time.time()
        self.base = ""

    def start(self):
        self.close()
        self.profile = tempfile.mkdtemp(prefix="hodsuites-")
        dbg = free_port()
        exe = next(b for b in EDGE if os.path.isfile(b))
        # (no click ever comes headless: without the autoplay switch an AudioContext stays suspended and audio.play()
        # is refused, so the music previews never run; muted, so a run makes no sound)
        self.edge = subprocess.Popen([exe, "--headless=new", "--disable-gpu", "--remote-debugging-port=%d" % dbg,
                                      "--autoplay-policy=no-user-gesture-required", "--mute-audio",
                                      "--user-data-dir=" + self.profile, "--window-size=1400,900", "about:blank"],
                                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        t = None
        for _ in range(150):
            try:
                t = next(x for x in json.load(urllib.request.urlopen("http://127.0.0.1:%d/json/list" % dbg, timeout=2))
                         if x.get("type") == "page")
                break
            except Exception:  # noqa: BLE001
                time.sleep(0.2)
        if not t:
            raise RuntimeError("Edge did not start")
        self.ws = WS(t["webSocketDebuggerUrl"])
        self.events = []
        recv = self.ws.recv

        def watch():   # (WS.call skips events: keep the ones that explain a page that never gets ready)
            m = recv()
            meth, par = m.get("method"), m.get("params") or {}
            if meth == "Network.requestWillBeSent" and len(self.urls) < 5000:
                self.urls[par.get("requestId")] = (par.get("request") or {}).get("url", "")[:200]
            elif meth in WATCH and len(self.events) < 20 and not par.get("canceled"):
                if meth == "Network.loadingFailed":
                    par = {"url": self.urls.get(par.get("requestId"), "?")[-120:], "error": par.get("errorText")}
                self.events.append("%.1fs %s %s" % (time.time() - self.t_load, meth, json.dumps(par)[:200]))
            return m
        self.ws.recv = watch
        self.ws.call("Page.enable")
        self.ws.call("Inspector.enable")
        self.ws.call("Network.enable")
        self.ws.call("Page.addScriptToEvaluateOnNewDocument", source=PROBE)
        if SLOW:
            self.ws.call("Page.addScriptToEvaluateOnNewDocument", source=SLOWED % SLOW)

    def close(self):
        if self.ws:
            try:
                self.ws.s.close()
            except Exception:  # noqa: BLE001
                pass
            self.ws = None
        stop(self.edge)
        self.edge = None
        if self.profile:
            shutil.rmtree(self.profile, ignore_errors=True)
            self.profile = None

    def ev(self, expr, timeout):
        self.ws.s.settimeout(timeout)
        return self.ws.call("Runtime.evaluate", expression=expr, awaitPromise=True, returnByValue=True)

    def load(self, url, editor, evals=False):
        self.base = "/".join(url.split("/", 3)[:3])
        self.events, self.urls, self.t_load = [], {}, time.time()
        self.ws.s.settimeout(60)
        # (the pages' policy, hodlib/webguard.py, allows no eval, which some suites use inside a framed Enemy Maker)
        self.ws.call("Page.setBypassCSP", enabled=evals)
        if SLOW:
            self.ws.call("Emulation.setCPUThrottlingRate", rate=4)
        self.ws.call("Page.navigate", url=url)
        ready = ("typeof S !== 'undefined' && !!S.ready" if editor else
                 "typeof openMod === 'function' && document.querySelectorAll('#hv-tree .row').length > 0" if "/hodmods" in url
                 else "document.readyState === 'complete'")
        last = ""
        for _ in range(300):
            time.sleep(0.2)
            try:
                if self.ev(ready, 30).get("result", {}).get("value"):
                    return
            except Exception as e:  # noqa: BLE001
                last = "%s: %s" % (type(e).__name__, str(e)[:200])
        raise PageNotReady("page did not load: " + url, self.diagnose(last))

    def diagnose(self, last):
        """What the page looked like when it didn't get ready in time (the next occurrence explains itself): lines."""
        out = ["DIAG last ready-check error: " + (last or "none (the check ran and said not ready)")]
        out += ["DIAG event " + e for e in self.events[:6]]
        try:
            r = json.loads(self.ev(DIAG, 10).get("result", {}).get("value") or "{}")
            notes = r.pop("notes", [])
            out.append("DIAG page: " + json.dumps({k: r[k] for k in ("url", "readyState", "since_start_s", "S", "last_project") if k in r}))
            out.append("DIAG status: %r  open dialogs: %s" % (r.get("status"), r.get("open_dialogs")))
            out.append("DIAG pending fetches: %s" % (r.get("pending_fetches"),))
            out += ["DIAG note " + str(x) for x in (notes if isinstance(notes, list) else [notes])][:12]
        except socket.timeout:
            out.append("page: no answer in 10 s (a native alert/confirm open, or the page hung)")
        except Exception as e:  # noqa: BLE001
            out.append("DIAG page: %s: %s" % (type(e).__name__, str(e)[:300]))
        try:   # (the server itself: does it still answer?)
            t = time.time()
            urllib.request.urlopen(self.base + "/api/projects", timeout=10).read()
            out.append("DIAG server: /api/projects answered in %.1fs" % (time.time() - t))
        except Exception as e:  # noqa: BLE001
            out.append("DIAG server: /api/projects failed: %s: %s" % (type(e).__name__, str(e)[:200]))
        try:   # (an exception in a request handler: socketserver prints it and drops the connection)
            with open(SERVER_LOG, encoding="utf-8", errors="replace") as f:
                errs = [l.rstrip() for l in f if re.search(r"Traceback|Error|Exception|^-{20}", l)]
            out += ["DIAG server log: " + l[:250] for l in errs[-6:]] or ["DIAG server log: no errors in " + SERVER_LOG]
        except OSError:
            pass
        return out


class PageNotReady(RuntimeError):
    def __init__(self, msg, lines):
        super().__init__(msg)
        self.lines = lines


def remove_created(val):
    """Deletes the throwaway files a suite lists in its "created files (delete after the test)" row (full.js: its level,
    tileset and background), so the next run doesn't refuse over them. Only paths inside projects/ or tilesets/."""
    keep_in = [os.path.realpath(os.path.join(ROOT, d)) for d in ("projects", "tilesets")]
    if isinstance(val, dict) and isinstance(val.get("created"), list):   # (a suite that returns {passed, failed, ...}
        # names the levels it saved: projects/<name>.json, only plain names)
        for name in val["created"]:
            if isinstance(name, str) and re.fullmatch(r"[A-Za-z0-9_\-]{1,60}", name):
                for ext in (".json", ".json.bak"):
                    p = os.path.realpath(os.path.join(ROOT, "projects", name + ext))
                    if p.startswith(keep_in[0] + os.sep) and os.path.isfile(p):
                        try:
                            os.remove(p)
                        except OSError:
                            pass
        return
    if not isinstance(val, list):
        return
    for row in val:
        if not (isinstance(row, list) and len(row) > 2 and str(row[0]).startswith("created files")):
            continue
        for rel in str(row[2] or "").split(","):
            rel = rel.strip().replace("\\", "/")
            if not rel:
                continue
            for cand in (os.path.join(ROOT, rel), os.path.join(ROOT, "projects", rel)):
                full = os.path.realpath(cand)
                if not any(full.startswith(k + os.sep) for k in keep_in) or not os.path.exists(full):
                    continue
                if os.path.isdir(full):
                    shutil.rmtree(full, ignore_errors=True)
                else:
                    try:
                        os.remove(full)
                    except OSError:
                        pass
                break


class BuiltClone:
    """For enemylib.js: a cloned enemy in the library whose module counts as built (the suite reads that it is there, never
    its code: an empty host library and a description of the layout the tools write now). Gone again afterwards."""
    def __init__(self, base):
        self.base, self.id, self.dir = base, None, None

    def post(self, path, body):
        q = urllib.request.Request(self.base + path, json.dumps(body).encode("utf-8"), {"Content-Type": "application/json"})
        return json.loads(urllib.request.urlopen(q, timeout=60).read())

    def __enter__(self):
        try:
            return self.make()
        except BaseException:
            self.__exit__()
            raise

    def make(self):
        sys.path.insert(0, HERE)
        from hodlib import enemyclone, library, relocmodule
        e = self.post("/api/enemylib/new", {"base": "DLL_FCbat", "kind": "clone"})["enemy"]
        e = self.post("/api/enemylib/save", {"enemy": dict(e, name="Suite Clone")})["enemy"]
        self.id, name = e["id"], e["clone"]["name"]
        self.dir = os.path.join(ROOT, "projects", "enemymods", name)
        info = {"name": name, "profile": "harmonyrecomp", "image_base": e["clone"].get("image_base"), "layout": enemyclone.LAYOUT, "built_here": True}
        if info["image_base"] is None:   # (for OpenHoD: a module that runs at any address, built for the SDK of the game in use)
            sdk = relocmodule.game_sdk_image(os.path.dirname(library.PATHS["exe"]))
            info.update(profile="hodfork", image_base="0x%08X" % relocmodule.BASE, layout=relocmodule.LAYOUT, relocatable=True)
            info.update({relocmodule.INFO_KEY: sdk} if sdk is not None else {})
        d = os.path.join(self.dir, info["profile"])
        os.makedirs(d)
        with open(os.path.join(d, "harmonyrecomp_%s.dll" % name), "wb"):
            pass
        with open(os.path.join(d, "%s.%s.json" % (name, info["profile"])), "w", encoding="utf-8") as f:
            json.dump(info, f)
        return self

    def __exit__(self, *_):
        if self.dir:
            shutil.rmtree(self.dir, ignore_errors=True)
        if self.id:
            self.post("/api/enemylib/delete", {"id": self.id})


def build_script_runner():
    """The script runner of the previews first: built while a suite waits 15 s for its first picture, that suite runs out of time (ownflow)."""
    subprocess.run([PY, "-c", "import sys; sys.path.insert(0, 'tools'); from hodlib import enemyrun; enemyrun.exe()"], cwd=ROOT, capture_output=True, timeout=900)


def run_js(br, base, name, timeout):
    if name == "enemylib":
        with BuiltClone(base):
            return run_page(br, base, name, timeout)
    return run_page(br, base, name, timeout)


def run_page(br, base, name, timeout):
    path = PAGES.get(name, "/")
    with open(os.path.join(TESTS, name + ".js"), encoding="utf-8") as f:
        src = f.read()
    br.load(base + path, path == "/", evals=bool(re.search(r"\beval\b", src)))
    r = br.ev(src, timeout)
    if "exceptionDetails" in r:
        d = r["exceptionDetails"]
        return "ERROR", "exception: " + str((d.get("exception") or {}).get("description") or d.get("text"))[:400], []
    remove_created(r.get("result", {}).get("value"))
    if name == "testlevel":   # (--make-level: it answers the level's name)
        made = r.get("result", {}).get("value")
        there = isinstance(made, str) and os.path.isfile(os.path.join(ROOT, "projects", made + ".json"))
        return ("PASS" if there else "FAIL"), "projects/%s.json" % made, []
    n = normalize(r.get("result", {}).get("value"))
    if n is None:
        return "ERROR", "unreadable result: " + str(r.get("result"))[:300], []
    p, f, lines = n
    return ("PASS" if f == 0 and p > 0 else "FAIL"), "%d/%d passed" % (p, p + f), lines


def run_py(args, timeout):
    p = subprocess.Popen([PY, "-I"] + args, cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                         encoding="utf-8", errors="replace")
    try:
        out, _ = p.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        return "TIMEOUT", "no result in %ds" % timeout, []
    finally:
        stop(p)   # (tree kill; a no-op when it already ended)
    tail = [l for l in out.splitlines() if l.strip()]
    lines = [l for l in tail if l.startswith("FAIL") or l.startswith("   FAIL")]
    summ = tail[-1][:120] if tail else "(no output)"
    return ("PASS" if p.returncode == 0 else "FAIL"), summ, lines


def main():
    if "HOD_TEST_GAME_LIBRARY" not in os.environ:   # (the suites link ROMs: in a list of their own, hodlib/gamelibrary.py)
        import atexit
        own = tempfile.mkdtemp(prefix="hod-your-games-")
        os.environ["HOD_TEST_GAME_LIBRARY"] = own
        atexit.register(shutil.rmtree, own, ignore_errors=True)
    argv = sys.argv[1:]
    timeout, words, no_py, listing, only, make_level = 180, [], False, False, None, False
    i = 0
    while i < len(argv):
        a = argv[i]
        if a == "--timeout":
            timeout = int(argv[i + 1])
            i += 1
        elif a == "--no-py":
            no_py = True
        elif a == "--list":
            listing = True
        elif a == "--only":
            only = argv[i + 1].split(",")
            i += 1
        elif a == "--slow":
            global SLOW
            SLOW = int(argv[i + 1])
            i += 1
        elif a == "--make-level":
            make_level = True
        else:
            words.append(a.lower())
        i += 1
    names = sorted(f[:-3] for f in os.listdir(TESTS) if f.endswith(".js"))
    pys = [] if no_py else [("py:musicpacks_api", None), ("py:test_modview_page", None), ("py:test_charviewer_page", None),
                            ("py:test_artbrowser_page", None), ("py:test_charbuild_page", None)]
    pick = lambda n: not words or any(w in n.lower() for w in words)  # noqa: E731
    names = [n for n in names if pick(n)]
    pys = [p for p in pys if pick(p[0])]
    if only is not None:
        missing = [n for n in only if n not in names and n not in [p[0] for p in pys]]
        if missing:
            print("no such suite: " + " ".join(missing))
            return 1
        names, pys = [n for n in names if n in only], [p for p in pys if p[0] in only]
    if make_level:
        names, pys = ["testlevel"], []
    if not names and not pys:
        print("no suite matches: " + " ".join(words))
        return 1
    if listing:
        print("\n".join([n for n in names if n not in SKIP_ALWAYS] + [p[0] for p in pys]))
        return 0
    game = have_game()
    results = []   # (name, status, summary, failure lines)
    ep = free_port()
    server = None
    br = Browser()
    t0 = time.time()
    try:
        todo = []
        for n in names:
            if n in SKIP_ALWAYS and not make_level:
                results.append((n, "SKIP", SKIP_ALWAYS[n], []))
                print("%-8s %-22s %s" % ("SKIP", n, SKIP_ALWAYS[n]), flush=True)
                continue
            with open(os.path.join(TESTS, n + ".js"), encoding="utf-8") as f:
                needs = "testlevel.js" in f.read() or n in NEEDS_GAME
            if needs and not game:
                results.append((n, "SKIP", "needs the player's game files (paths.json has none)", []))
                print("%-8s %-22s needs the player's game files" % ("SKIP", n), flush=True)
            else:
                todo.append(n)
        if todo and not make_level:
            build_script_runner()
        if todo or pys:
            os.makedirs(os.path.dirname(SERVER_LOG), exist_ok=True)
            with open(SERVER_LOG, "w", encoding="utf-8") as log:   # (its errors: Browser.diagnose quotes them)
                server = subprocess.Popen([PY, "-I", os.path.join(HERE, "editor", "server.py"), "--port", str(ep)], cwd=ROOT,
                                          stdout=log, stderr=subprocess.STDOUT)
            if not wait_for("http://127.0.0.1:%d/" % ep):
                print("the editor server did not start")
                return 1
        base = "http://127.0.0.1:%d" % ep
        if todo:
            br.start()
        for n in todo:
            t = time.time()
            try:
                st, summ, lines = run_js(br, base, n, timeout)
            except socket.timeout:
                st, summ, lines = "TIMEOUT", "no result in %ds" % timeout, []
                try:
                    br.start()   # (the page may be stuck: a fresh browser)
                except Exception:  # noqa: BLE001
                    pass
            except Exception as e:  # noqa: BLE001
                st, summ, lines = "ERROR", "%s: %s" % (type(e).__name__, str(e)[:300]), getattr(e, "lines", [])
                try:
                    br.start()
                except Exception:  # noqa: BLE001
                    pass
            results.append((n, st, summ, lines))
            print("%-8s %-22s %s  (%.0fs)" % (st, n, summ, time.time() - t), flush=True)
            for l in lines[:20 if st == "ERROR" else 8]:
                print("           " + l[:300], flush=True)
        for label, _ in pys:
            t = time.time()
            if label == "py:musicpacks_api":
                ex = os.path.join(ROOT, "examples", "CVHD Blue Custom Music Pack 1 V2.zip")
                if not os.path.isfile(ex):
                    results.append((label, "SKIP", "needs examples/CVHD Blue Custom Music Pack 1 V2.zip", []))
                    print("SKIP     %-22s needs the example music pack" % label)
                    continue
                res = run_py([os.path.join(TESTS, "musicpacks_api.py"), str(ep)], timeout)
            elif label == "py:test_charviewer_page":
                res = run_py([os.path.join(HERE, "modloader", "test_charviewer_page.py")], timeout)
            elif label == "py:test_artbrowser_page":
                res = run_py([os.path.join(HERE, "modloader", "test_artbrowser_page.py")], timeout)
            elif label == "py:test_charbuild_page":
                res = run_py([os.path.join(HERE, "modloader", "test_charbuild_page.py")], timeout)
            else:
                res = run_py([os.path.join(HERE, "hodlib", "test_modview_page.py")], timeout)
            results.append((label,) + res)
            print("%-8s %-22s %s  (%.0fs)" % (res[0], label, res[1], time.time() - t), flush=True)
            for l in res[2][:8]:
                print("           " + l[:300], flush=True)
    finally:
        br.close()
        stop(server)
    bad = [r for r in results if r[1] in ("FAIL", "ERROR", "TIMEOUT")]
    skipped = [r for r in results if r[1] == "SKIP"]
    ran = len(results) - len(skipped)
    head = "%d suites: %d passed, %d failed, %d skipped (%.0fs)" % (len(results), ran - len(bad), len(bad), len(skipped), time.time() - t0)
    print(head)
    os.makedirs(os.path.join(ROOT, "work"), exist_ok=True)
    with open(os.path.join(ROOT, "work", "suite_report.txt"), "w", encoding="utf-8") as f:
        f.write(time.strftime("%Y-%m-%d %H:%M") + "  " + head + "\n")
        for n, st, summ, lines in results:
            f.write("%-8s %-24s %s\n" % (st, n, summ))
            for l in lines[:20]:
                f.write("           " + l[:400] + "\n")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
