"""Offline test of the question at the first start (termsgate.py) and of who asks it. A made-up folder; no tool is started but
start.py with a stand-in for the Mod Loader.

  py -3 -I tools/hodlib/test_termsgate.py
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request

TOOLS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = os.path.dirname(TOOLS)
sys.path.insert(0, TOOLS)
from hodlib import termsgate as tg  # noqa: E402

FAILS = []


def check(cond, what):
    print("%s %s" % ("ok  " if cond else "FAIL", what))
    if not cond:
        FAILS.append(what)


opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def get(port, path="/", body=None, **headers):
    req = urllib.request.Request("http://localhost:%d%s" % (port, path), body, {k.replace("_", "-"): v for k, v in headers.items()})
    try:
        with opener.open(req, timeout=10) as r:
            return r.status, r.read().decode("utf-8"), r.headers
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8"), e.headers


def asked(root):
    """ask() in a thread, once its page is there -> (the thread, a list for its answer, the page's port)."""
    out, urls, there = [], [], threading.Event()
    t = threading.Thread(target=lambda: out.append(tg.ask(root, lambda url: (urls.append(url), there.set()))), daemon=True)
    t.start()
    there.wait(5) or t.join(1)
    return t, out, int(urls[0].rstrip("/").rpartition(":")[2]) if urls else 0


def ends(t, out):
    t.join(10)
    return out[0] if out else None


tmp = tempfile.mkdtemp(prefix="terms_")
try:
    root = os.path.join(tmp, "HoD Editor Files")   # (as in a package: the texts in its folder licenses)
    os.makedirs(root)
    terms = os.path.join(root, "licenses", "TERMS.txt")
    os.makedirs(os.path.dirname(terms))

    def write(n):
        with open(terms, "w", encoding="utf-8") as f:
            f.write("# Terms of Service\n\n**In force.** Version %d. Last changed: today.\n\nBe **nice**.\n" % n)
    write(2)
    with open(os.path.join(root, "licenses", "PRIVACY.txt"), "w", encoding="utf-8") as f:
        f.write("# Privacy Policy\n\nNothing.\n")
    before = sorted(os.listdir(root))

    t, out, port = asked(root)
    s, page, _ = get(port)
    check(s == 200 and "I accept" in page and "Close" in page and tg.FIRST in page, "the first start asks")
    check("Be nice." in get(port, "/terms.txt")[1] and "Nothing." in get(port, "/privacy.txt")[1], "both texts can be read, without marks")
    check(get(port, "/api/state")[0] == 404 and get(port, "/terms.js")[0] == 200, "nothing of the tools is there yet")
    yes = b'{"yes": true}'
    check(get(port, "/terms-answer", yes)[0] == 403, "an answer without the page's own header doesn't count")
    check(get(port, "/terms-answer", yes, X_HoD_Terms="1", Origin="http://example.org")[0] == 403, "nor one from another site")
    check(get(port, "/", None, Host="example.org:%d" % port)[0] == 403, "nor is the page there under another name")
    check(get(port, "/terms-answer", b'{"yes": 1}', X_HoD_Terms="1")[0] == 400 and not out, "nor one that is neither yes nor no")
    check(sorted(os.listdir(root)) == before, "nothing is written before the answer")
    check(get(port, "/terms-answer", b'{"yes": false}', X_HoD_Terms="1")[0] == 200 and ends(t, out) is False, '"Close": the tool doesn\'t start')
    check(sorted(os.listdir(root)) == before, "... and nothing was written")

    t, out, port = asked(root)
    check(get(port, "/terms-answer", yes, X_HoD_Terms="1", Origin="http://localhost:%d" % port)[0] == 200 and ends(t, out) is True,
          '"I accept": the tool goes on')
    with open(os.path.join(root, tg.ANSWER), encoding="utf-8") as f:
        kept = json.load(f)
    check(kept == {"version": 2}, "kept: the version, nothing else")
    check(tg.ask(root, lambda url: check(False, "it doesn't ask twice")) is True, "the next start doesn't ask")

    write(3)
    t, out, port = asked(root)
    check(tg.AGAIN in get(port)[1], "terms with a higher number: asked again, and said why")
    t2, out2, other = asked(root)
    get(other, "/terms-answer", yes, X_HoD_Terms="1")
    check(ends(t2, out2) is True and ends(t, out) is True and tg.accepted(root) == 3, "answered in one tab: the other tab goes on too")
    write(1)
    check(tg.ask(root) is True, "an older package: not asked")
    for bad in ("", "[]", '{"version": "3"}', '{"version": true}'):
        with open(os.path.join(root, tg.ANSWER), "w") as f:
            f.write(bad)
        check(tg.accepted(root) == 0, "a damaged answer is none: %r" % bad)
    os.remove(terms)
    check(tg.ask(root) is True, "the text is missing: said, not asked")
    check(tg.version(ROOT) >= 1, "TERMS.md has its number")

    # who asks: only a launcher
    with open(os.path.join(TOOLS, "host", "hodtools_host.cpp"), encoding="utf-8") as f:
        host = f.read()
    check("--no-browser --ask-terms" in host and "kTermsClosed = %d;" % tg.CLOSED in host and 'mark = L"%s";' % tg.LINE in host,
          "HoD Tools.exe asks, and knows the exit code of Close and the page's line")
    with open(os.path.join(TOOLS, "make_linux_package.py"), encoding="utf-8") as f:
        check("{arg} --ask-terms" in f.read(), "the Linux start scripts ask")
    with open(os.path.join(TOOLS, "make_package.py"), encoding="utf-8") as f:
        check("{arg} --ask-terms" in f.read(), "so do the start files of a package with Python")
    run = ("import sys; sys.path.insert(0, sys.argv.pop(1)); import start, hodlib.termsgate as g\n"
           "start.loader = lambda: print('LOADER')\n"
           "g.ask = lambda root, opened=None: print('ASKED', opened) or sys.argv[-1] != 'no'\n"
           "start.main()")

    def start(*args):
        r = subprocess.run([sys.executable, "-I", "-c", run, TOOLS, *args], capture_output=True, text=True, timeout=60)
        return r.returncode, r.stdout
    code, said = start("loader", "--no-browser")
    check(code == 0 and "LOADER" in said and "ASKED" not in said, "a start from a command line doesn't ask")
    code, said = start("loader", "--no-browser", "--ask-terms")
    check(code == 0 and "ASKED None" in said and said.index("ASKED") < said.index("LOADER"), "a launcher's asks first, and opens no browser by itself")
    code, said = start("loader", "--no-browser", "--ask-terms", "no")
    check(code == tg.CLOSED and "LOADER" not in said, "Close: exit code %d, no Mod Loader" % tg.CLOSED)
finally:
    time.sleep(0.1)
    shutil.rmtree(tmp, ignore_errors=True)
print("test_termsgate: %s" % ("FAIL %d" % len(FAILS) if FAILS else "all passed"))
sys.exit(1 if FAILS else 0)
