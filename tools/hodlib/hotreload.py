r"""Hot reload from the command line (spec v0.70; T-api-hot-reload): `hodtools reload <mod id>`.

Asks the running Mod Loader for a Reload of one Debug script mod (the same request as the Mod log dialog's Reload:
POST /api/hodmods/reload, which writes the mod's scripts and data again from its .hodmod and a request line for the
HoD proxy) and prints the engine's answer from the live log (GET /api/proxylog).

  hodtools reload <mod id> [--port 8780] [--wait S]
  hodtools reload <mod id> --watch PATH [PATH ...] [--port 8780]

--watch looks at the files under each PATH every 0.5 s (.lua, .wasm, .json, .bin, .hodmod; size and write time) and
asks for a Reload 0.5 s after the last change, at most once a second, printing every reload answer of the mod until
Ctrl+C. Point it at the mod's .hodmod (or the folder the Mod Loader reads it from).

A mod with the default `"reload": "stage"` changes at the next stage start only; `"now"` mods change at the next
frame (the engine falls back to the stage start for a mod with base-module motions or host state hooks, and says so).
The engine takes a request only for a mod with its Debug option on, and never while playing online.
"""
import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

WATCH_EXTS = (".lua", ".wasm", ".json", ".bin", ".hodmod")
POLL_S = 0.5      # file and log look
SETTLE_S = 0.5    # quiet time after the last change before a Reload
MIN_GAP_S = 1.0   # at most one Reload a second
MAX_FILES = 5000  # files looked at under the watched paths


class ReloadError(Exception):
    pass


def _url(port, path):
    return "http://127.0.0.1:%d%s" % (port, path)


def request_reload(port, mod_id, timeout=30):
    """POST the Reload -> {"seq", "when", "changed"}. Raises ReloadError with the Mod Loader's answer."""
    req = urllib.request.Request(_url(port, "/api/hodmods/reload"), data=json.dumps({"id": mod_id}).encode(),
                                 method="POST", headers={"Content-Type": "application/json", "X-HoD-Loader": "1"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            got = json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        try:
            got = json.loads(e.read() or b"{}")
        except ValueError:
            got = {}
        raise ReloadError(got.get("error") or "the Mod Loader answered %d" % e.code) from None
    except (urllib.error.URLError, OSError) as e:
        raise ReloadError("no Mod Loader on port %d (start it, then start the game from it): %s" % (
            port, getattr(e, "reason", e))) from None
    if not got.get("ok"):
        raise ReloadError(got.get("error") or "the Mod Loader did not reload it")
    return got


class LogFollower:
    """The live log's new lines about one mod (the newest start's log), from where it ends now."""

    def __init__(self, port, mod_id):
        self.port, self.mod_id, self.offset, self.file = port, mod_id, 0, ""
        self.skip_to_end()

    def _read(self):
        q = urllib.parse.urlencode({"start": 0, "offset": self.offset, "file": self.file,
                                    "mods": self.mod_id})
        try:
            with urllib.request.urlopen(_url(self.port, "/api/proxylog?" + q), timeout=10) as r:
                got = json.loads(r.read() or b"{}")
        except (urllib.error.URLError, OSError, ValueError):
            return []
        if got.get("reset"):
            self.offset = 0
        self.offset = int(got.get("offset", self.offset))
        self.file = str(got.get("file") or "")   # (OpenHoD: each start has its own log file)
        return got.get("lines") or []

    def skip_to_end(self):
        for _ in range(1000):   # (a long log comes in pieces)
            if not self._read():
                return

    def reload_lines(self):
        """The new engine lines `<mod>: reload <n>: ...` (texts)."""
        out = []
        for _ in range(100):
            lines = self._read()
            if not lines:
                break
            out += [ln["text"] for ln in lines
                    if ln.get("mod") == self.mod_id and str(ln.get("msg", "")).startswith("reload ")]
        return out


def _answers_seq(text, mod_id, seq):
    return text.startswith("%s: reload %d: " % (mod_id, seq))


def _final(text):
    """A line that ends a request (not the "on_unload: ..." note before it or the "busy" retry)."""
    return any(w in text for w in (": done", ": refused:", ": failed:", "it reloads at the next stage start"))


def reload_once(port, mod_id, wait=None, out=print, follower=None):
    """One Reload; prints what was asked and, waiting up to `wait` seconds (None: 5 for "now", 0 for "stage"), the
    engine's answer. -> the answer line or None."""
    follower = follower or LogFollower(port, mod_id)
    got = request_reload(port, mod_id)
    seq, when = int(got.get("seq", 0)), got.get("when", "stage")
    changed = got.get("changed") or []
    out("%s: reload %d asked (%s); files changed: %s" % (mod_id, seq, "next frame" if when == "now" else
                                                         "at the next stage start", ", ".join(changed) or "none"))
    if wait is None:
        wait = 5.0 if when == "now" else 0.0
    end = time.monotonic() + wait
    while True:
        for t in follower.reload_lines():
            if _answers_seq(t, mod_id, seq):
                out(t)
                if _final(t):
                    return t
        if time.monotonic() >= end:
            break
        time.sleep(0.25)
    if when != "now":
        out("(a \"stage\" mod: the engine answers at the next stage start; --watch prints it then)")
    else:
        out("(no answer yet: is the game in a stage, and the mod's Debug option on?)")
    return None


def scan(paths):
    """{file: (size, mtime_ns)} of the watched files under paths."""
    seen = {}
    for p in paths:
        if os.path.isfile(p):
            try:
                st = os.stat(p)
                seen[os.path.abspath(p)] = (st.st_size, st.st_mtime_ns)
            except OSError:
                pass
            continue
        for root, dirs, files in os.walk(p):
            dirs[:] = [d for d in dirs if not d.startswith(".") and d != "__pycache__"]
            for f in files:
                if not f.lower().endswith(WATCH_EXTS):
                    continue
                fp = os.path.join(root, f)
                try:
                    st = os.stat(fp)
                except OSError:
                    continue
                seen[fp] = (st.st_size, st.st_mtime_ns)
                if len(seen) >= MAX_FILES:
                    return seen
    return seen


def watch(port, mod_id, paths, out=print, clock=time.monotonic, sleep=time.sleep, rounds=None):
    """Reloads mod_id after each settled change under paths, printing every reload answer, until Ctrl+C (or `rounds`
    looks: the self-test). -> the number of Reloads asked."""
    for p in paths:
        if not os.path.exists(p):
            raise ReloadError("%s: no such file or folder" % p)
    follower = LogFollower(port, mod_id)
    last = scan(paths)
    out("%s: watching %d file(s) under %s (Ctrl+C stops)" % (mod_id, len(last), ", ".join(paths)))
    changed_at, sent_at, asked, n = None, -1e9, 0, 0
    while rounds is None or n < rounds:
        n += 1
        sleep(POLL_S)
        now = clock()
        cur = scan(paths)
        if cur != last:
            names = sorted(os.path.basename(f) for f in set(cur) ^ set(last) | {f for f in cur if cur[f] != last.get(f)})
            out("changed: %s" % ", ".join(names[:8]) + (" ..." if len(names) > 8 else ""))
            last, changed_at = cur, now
        if changed_at is not None and now - changed_at >= SETTLE_S and now - sent_at >= MIN_GAP_S:
            changed_at, sent_at = None, now
            try:
                got = request_reload(port, mod_id)
                asked += 1
                out("%s: reload %s asked (%s)" % (mod_id, got.get("seq"), "next frame" if got.get("when") == "now"
                                                  else "at the next stage start"))
            except ReloadError as e:
                out("not reloaded: %s" % e)
        for t in follower.reload_lines():
            out(t)
    return asked


def main(argv=None):
    ap = argparse.ArgumentParser(prog="hodtools reload", description=__doc__.split("\n\n")[1],
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("mod", nargs="?", help="the mod's id (its .hodmod's id)")
    ap.add_argument("--port", type=int, default=8780, help="the Mod Loader's port (8780)")
    ap.add_argument("--wait", type=float, default=None, help="seconds to wait for the engine's answer")
    ap.add_argument("--watch", nargs="+", metavar="PATH", help="reload after each change under these files/folders")
    ap.add_argument("--selftest", action="store_true", help="test against a fake Mod Loader (no game)")
    a = ap.parse_args(argv)
    if a.selftest:
        return selftest()
    if not a.mod:
        ap.error("the mod's id is needed")
    try:
        if a.watch:
            try:
                watch(a.port, a.mod, a.watch)
            except KeyboardInterrupt:
                print("\nStopped watching.")
            return 0
        ans = reload_once(a.port, a.mod, a.wait)
        return 1 if ans and (": refused:" in ans or ": failed:" in ans) else 0
    except ReloadError as e:
        print("not reloaded: %s" % e, file=sys.stderr)
        return 1


# --- self-test: a fake Mod Loader on a free port ------------------------------------------------------------------

def selftest():
    import http.server
    import shutil
    import tempfile
    import threading

    state = {"seq": 0, "log": [], "asks": [], "bad": 0}

    class Fake(http.server.BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def _json(self, obj, code=200):
            b = json.dumps(obj).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(b)))
            self.end_headers()
            self.wfile.write(b)

        def do_POST(self):
            if self.headers.get("X-HoD-Loader") != "1":
                state["bad"] += 1
                return self.send_error(403)
            req = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
            if req.get("id") != "hm":
                return self._json({"error": "Reload is for this start's script mods with Debug on"}, 400)
            state["seq"] += 1
            state["asks"].append(state["seq"])
            when = "now"
            state["log"].append("hm: reload %d: done now (Lua yes, 0 WebAssembly, 0 data; reload %d of this start)" % (
                state["seq"], state["seq"]))
            self._json({"seq": state["seq"], "when": when, "changed": ["main.lua"], "ok": True})

        def do_GET(self):
            u = urllib.parse.urlparse(self.path)
            q = urllib.parse.parse_qs(u.query)
            off = int(q.get("offset", ["0"])[0])
            if q.get("file", [""])[0] not in ("", "a.log"):
                state["bad"] += 1
            lines = state["log"][off:off + 2]   # (two a read: the follower must read on)
            self._json({"file": "a.log", "offset": off + len(lines), "reset": False,
                        "lines": [{"text": t, "mod": t.split(":")[0], "msg": t.split(": ", 1)[1]} for t in lines]})

    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Fake)
    port = srv.server_address[1]
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    ok = fail = 0

    def check(c, what):
        nonlocal ok, fail
        if c:
            ok += 1
        else:
            fail += 1
            print("FAIL", what)

    tmp = tempfile.mkdtemp(prefix="hotreload_")
    try:
        state["log"] += ["hm: old line 1", "other: x", "hm: reload 99: done now (old)"]
        said = []
        ans = reload_once(port, "hm", out=said.append)
        check(ans and ans.startswith("hm: reload 1: done now"), "once: the engine's answer for this request only")
        check(any("reload 1 asked (next frame)" in s for s in said), "once: the request printed with its mode")
        check(state["bad"] == 0, "once: the loader's header sent")
        try:
            request_reload(port, "nope")
            check(False, "a refused mod raises")
        except ReloadError as e:
            check("Debug on" in str(e), "a refused mod: the Mod Loader's reason")
        try:
            request_reload(1, "hm", timeout=2)
            check(False, "no loader raises")
        except ReloadError as e:
            check("no Mod Loader" in str(e), "no Mod Loader: said")

        # watch: two quick writes are one Reload after they settle; a later write another
        src = os.path.join(tmp, "main.lua")
        with open(src, "w") as f:
            f.write("v = 1")
        with open(os.path.join(tmp, "notes.txt"), "w") as f:
            f.write("not watched")
        t = [0.0]
        events = []

        def fake_sleep(s):
            t[0] += s
            step = round(t[0] / POLL_S)
            if step in (2, 3):   # two saves 0.5 s apart
                with open(src, "w") as f:
                    f.write("v = %d" % (step + 10) * step)
            if step == 12:
                with open(os.path.join(tmp, "notes.txt"), "w") as f:
                    f.write("still not watched, longer now")
            if step == 16:
                with open(src, "w") as f:
                    f.write("v = 99 -- the last one")

        before = len(state["asks"])
        asked = watch(port, "hm", [tmp], out=events.append, clock=lambda: t[0], sleep=fake_sleep, rounds=24)
        check(asked == 2 and len(state["asks"]) - before == 2, "watch: two Reloads (one per settled change), got %d" % asked)
        check(sum(1 for e in events if e.startswith("hm: reload ") and ": done now" in e) == 2,
              "watch: the engine's answers printed")
        check(not any("notes.txt" in e for e in events), "watch: other files are not watched")
        try:
            watch(port, "hm", [os.path.join(tmp, "missing")], out=events.append, rounds=1)
            check(False, "watch: a missing path raises")
        except ReloadError:
            check(True, "")
    finally:
        srv.shutdown()
        shutil.rmtree(tmp, ignore_errors=True)
    print("hotreload selftest: %d ok, %d failed" % (ok, fail))
    return 1 if fail else 0


if __name__ == "__main__":
    sys.exit(main())
