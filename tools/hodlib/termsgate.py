"""The question at the first start of HoD Tools: one page with links to the Terms of Service and the Privacy Policy, "I accept" and "Close".

Asked only when a launcher says so (start.py --ask-terms: HoD Tools.exe and the Linux package's start scripts); a start from a
command line, a kit, a test or the editor's Play never asks. The page is served on a free port of its own before the tool itself
starts, so without a yes nothing is read or written. HoD Tools.exe shows it in the tool's tab: it knows it by the lines "[terms] <address>"
and "[terms] answered". The answer is ANSWER in "HoD Editor Files": which version of the terms. It isn't sent anywhere. The version is the number in TERMS.md ("Version 1."), raised only when the terms change in substance: then the
page comes once more."""
import http.server
import json
import os
import re
import threading
import urllib.parse

from . import legaltexts, webguard

ANSWER = "terms_accepted.json"
LINE = "[terms] "   # (HoD Tools.exe reads these lines, tools/host/hodtools_host.cpp)
CLOSED = 77   # (the exit code of "Close": HoD Tools.exe closes its window then, tools/host/hodtools_host.cpp)
MARK = "X-HoD-Terms"   # (the page sends it with its answer; another site can't)

PAGE = """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><title>HoD Tools - Terms of Service</title>
<meta name="viewport" content="width=device-width, initial-scale=1"><link rel="stylesheet" href="/terms.css"></head>
<body><main>
<h1>Before you start</h1>
<p>%(why)s</p>
<p class="texts"><a href="/terms.txt" data-text="terms">Terms of Service</a> <a href="/privacy.txt" data-text="privacy">Privacy Policy</a></p>
<div id="text" hidden tabindex="0"></div>
<p class="muted">The licenses of the code come first: what they allow you doesn't depend on your answer.<br>
Your answer stays on this PC, nothing is sent. You are asked once, and again only if the terms change in substance.</p>
<p class="acts"><button id="yes" class="primary">I accept</button> <button id="no">Close</button></p>
<p id="say" role="status"></p>
</main><script src="/terms.js"></script></body></html>
"""
FIRST = "HoD Tools and OpenHoD have Terms of Service and a Privacy Policy. Please read them. To use the tools, you have to accept the terms."
AGAIN = "The Terms of Service have changed since you accepted them. Please read them again. To go on using the tools, you have to accept them."
CSS = """html{color-scheme:dark}body{background:#1b1d22;color:#d7dae0;font:15px/1.5 "Segoe UI",system-ui,sans-serif;margin:0}
main{max-width:720px;margin:0 auto;padding:40px 24px}h1{font-size:22px;font-weight:600;margin:0 0 12px}a{color:#4cc9b0}
.texts a{margin-right:20px;font-weight:600}.muted{color:#9aa1ac;font-size:13px}
#text{white-space:pre-wrap;max-height:46vh;overflow:auto;border:1px solid #353a42;background:#22252b;padding:12px 16px;font-size:13px}
button{font:inherit;color:#d7dae0;background:#2a2e35;border:1px solid #353a42;border-radius:4px;padding:8px 20px;cursor:pointer}
button.primary{background:#4cc9b0;color:#0e1a17;border-color:#4cc9b0;font-weight:600}button:disabled{opacity:.4;cursor:default}
"""
JS = """'use strict';
const $ = (id) => document.getElementById(id), box = $('text'), say = (t) => { $('say').textContent = t; };
let said = '';
document.querySelector('.texts').onclick = async (e) => {
  const a = e.target.closest('a[data-text]');
  if (!a) return;
  e.preventDefault();
  if (box.dataset.shown === a.dataset.text && !box.hidden) { box.hidden = true; return; }
  box.dataset.shown = a.dataset.text;
  try { box.textContent = await (await fetch(a.href)).text(); } catch (err) { box.textContent = 'It could not be loaded: ' + err.message; }
  box.hidden = false; box.scrollTop = 0;
};
async function answer(yes) {
  $('yes').disabled = $('no').disabled = true;
  try {
    const r = await (await fetch('/terms-answer', { method: 'POST', headers: { 'X-HoD-Terms': '1' }, body: JSON.stringify({ yes }) })).json();
    said = (r.note ? r.note + ' ' : '') + (yes ? 'HoD Tools is starting. You can close this page.' : 'HoD Tools is closed. Nothing was changed. You can close this page.');
    say(said);
  } catch (err) { if (yes) { $('yes').disabled = $('no').disabled = false; say('No answer from HoD Tools: ' + err.message); } }
}
$('yes').onclick = () => answer(true);
$('no').onclick = () => answer(false);
// Answered in another tab, or HoD Tools was closed: this page has nobody to answer to any more.
const watch = setInterval(async () => {
  if (said) return clearInterval(watch);
  try { await fetch('/terms.css', { cache: 'no-store' }); } catch (err) {
    if (said) return;
    clearInterval(watch);
    $('yes').disabled = $('no').disabled = true;
    say('This page is not needed any more. You can close it.');
  }
}, 2000);
"""


def version(root):
    """The number of the terms in TERMS.md or TERMS.txt. OSError when the text isn't there, ValueError without a number."""
    found = re.search(r"\bVersion (\d+)\.", legaltexts.read("terms", root)[:600])
    if not found:
        raise ValueError("the terms have no version number")
    return int(found[1])


def accepted(root):
    """The version of the terms accepted here, 0 when none."""
    try:
        with open(os.path.join(root, ANSWER), encoding="utf-8") as f:
            v = json.load(f)
        n = v.get("version") if isinstance(v, dict) else 0
        return n if isinstance(n, int) and not isinstance(n, bool) and n > 0 else 0
    except (OSError, ValueError):
        return 0


def accept(root, number):
    path = os.path.join(root, ANSWER)
    with open(path + ".new", "w", encoding="utf-8", newline="\n") as f:
        json.dump({"version": number}, f)
    os.replace(path + ".new", path)


def _handler(root, number, before, done):
    class Handler(webguard.Guard, http.server.BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def local(self):
            return (self.headers.get("Host") or "").rpartition(":")[0] in ("localhost", "127.0.0.1")

        def give(self, body, kind, code=200):
            body = body.encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", kind + "; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            path = urllib.parse.urlparse(self.path).path
            if not self.local() or webguard.foreign(self.headers, path):
                return self.give("", "text/plain", 403)
            if path in ("/terms.txt", "/privacy.txt"):
                try:
                    return self.give(legaltexts.plain(legaltexts.read(path[1:-4], root)), "text/plain")
                except OSError as e:
                    return self.give(str(e), "text/plain", 404)
            if path in ("/terms.css", "/terms.js"):
                return self.give(CSS if path.endswith("css") else JS, "text/css" if path.endswith("css") else "text/javascript")
            if path != "/":
                return self.give("", "text/plain", 404)
            return self.give(PAGE % {"why": AGAIN if before else FIRST}, "text/html")

        def do_POST(self):
            # (another site can't send this header without asking first, and that is never answered)
            sent = self.rfile.read(min(int(self.headers.get("Content-Length") or 0), 1000))
            origin = self.headers.get("Origin")
            if not self.local() or self.path != "/terms-answer" or self.headers.get(MARK) != "1" or (
                    origin and urllib.parse.urlparse(origin).netloc != self.headers.get("Host")):
                return self.give("{}", "application/json", 403)
            try:
                got = json.loads(sent)
                yes = got.get("yes")
            except (ValueError, AttributeError):
                yes = None
            if not isinstance(yes, bool):
                return self.give("{}", "application/json", 400)
            note = ""
            if yes:
                try:
                    accept(root, number)
                except OSError as e:
                    note = "Your answer could not be kept (%s), so you will be asked again." % (e.strerror or e)
                    print(note)
            self.give(json.dumps({"note": note}), "application/json")
            done["yes"] = yes
            done["event"].set()
    return Handler


def ask(root, opened=None):
    """Asks when it has to -> True to go on, False when the player closed it. opened(url): called once the page is there."""
    try:
        number = version(root)
    except (OSError, ValueError) as e:   # (nobody can accept what isn't there: a damaged download, said)
        print("The Terms of Service can't be shown: %s" % e)
        return True
    before = accepted(root)
    if before >= number:
        return True
    done = {"event": threading.Event(), "yes": None}
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _handler(root, number, before, done))
    srv.daemon_threads = True
    threading.Thread(target=srv.serve_forever, kwargs={"poll_interval": 0.1}, daemon=True).start()
    url = "http://localhost:%d/" % srv.server_address[1]
    print("Please read the Terms of Service and accept them first: %s" % url)
    print(LINE + url)
    try:
        if opened:
            opened(url)
        while not done["event"].wait(0.5):
            if accepted(root) >= number:   # (answered in another tab)
                done["yes"] = True
                break
        done["event"].wait(0.3)   # (the answer is on its way)
    finally:
        srv.shutdown()
        srv.server_close()
    print(LINE + "answered")
    return bool(done["yes"])
