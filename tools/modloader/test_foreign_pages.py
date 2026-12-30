"""Web pages of other sites can't use the tools' local servers, and no page runs script out of its HTML (hodlib/webguard.py).
Starts both servers on free ports with their own data folder, GETs only.  py -3 tools/modloader/test_foreign_pages.py"""
import http.client
import os
import re
import socket
import subprocess
import sys
import tempfile
import time
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
sys.path.insert(0, TOOLS)
from hodlib import webguard  # noqa: E402

BAD = []


def check(ok, what):
    print("ok  " if ok else "FAIL", what)
    if not ok:
        BAD.append(what)


def get(port, path, **headers):
    c = http.client.HTTPConnection("127.0.0.1", port, timeout=30)
    c.request("GET", path, headers={"Host": "localhost:%d" % port, **{k.replace("_", "-"): v for k, v in headers.items()}})
    r = c.getresponse()
    body = r.read()
    c.close()
    return r.status, dict(r.getheaders()), body


def start(script, *args):
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    p = subprocess.Popen([sys.executable, script, *args, "--port", str(port)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for _ in range(240):
        try:
            socket.create_connection(("127.0.0.1", port), 1).close()
            return p, port
        except OSError:
            if p.poll() is not None:
                break
            time.sleep(0.25)
    p.kill()
    raise SystemExit("%s did not start" % script)


def server(name, port, pages, script):
    img = {"Sec_Fetch_Site": "cross-site", "Sec_Fetch_Mode": "no-cors", "Sec_Fetch_Dest": "image"}
    with tempfile.TemporaryDirectory() as d:
        z = os.path.join(d, "a.zip")
        with zipfile.ZipFile(z, "w") as f:
            f.writestr("a.png", b"x")
        for site in ("cross-site", "same-site"):
            check(get(port, "/api/modview/list", **dict(img, Sec_Fetch_Site=site))[0] == 403, "%s: a %s picture address is refused" % (name, site))
        check(get(port, "/api/modview/raw?name=a.png&src=p:" + z.replace("\\", "/"))[0] == 404, "%s: no address opens a file by its path" % name)
    check(get(port, script, **dict(img, Sec_Fetch_Dest="script"))[0] == 403, "%s: nor can its scripts be taken into another page" % name)
    nav = {"Sec_Fetch_Site": "cross-site", "Sec_Fetch_Mode": "navigate"}
    check(get(port, "/", Sec_Fetch_Dest="iframe", **nav)[0] == 403, "%s: not in another page's frame" % name)
    check(get(port, "/api/modview/list", Sec_Fetch_Dest="document", **nav)[0] == 403, "%s: a link can't open an /api/ address" % name)
    check(get(port, "/", Sec_Fetch_Dest="document", **nav)[0] == 200, "%s: a link still opens the page" % name)
    check(get(port, script, Sec_Fetch_Site="same-origin", Sec_Fetch_Mode="no-cors", Sec_Fetch_Dest="script")[0] == 200,
          "%s: its own page gets its script" % name)
    check(get(port, "/api/modview/list")[0] == 200, "%s: a program that is no browser too" % name)
    for p in pages:
        code, h, body = get(port, p)
        text = body.decode("utf-8", "replace")
        check(code == 200 and h.get("Content-Security-Policy") == webguard.POLICY and h.get("X-Frame-Options") == "SAMEORIGIN",
              "%s: %s carries the page policy" % (name, p))
        inline = re.findall(r"<script(?![^>]*\bsrc=)[^>]*>|<[a-z][^<>]*\son[a-z]+\s*=[^<>]*>|javascript:", text, re.I)
        check(not inline, "%s: %s holds no script inside its HTML %s" % (name, p, inline[:2]))
    check(get(port, "/nope")[1].get("X-Frame-Options") == "SAMEORIGIN", "%s: an error page carries it too" % name)


if __name__ == "__main__":
    ps = []
    try:
        a, pa = start(os.path.join(HERE, "modloader.py"), "--no-browser")
        ps.append(a)
        server("Mod Loader", pa, ["/", "/hodmods", "/characters", "/artbrowser", "/charbuild"], "/loader.js")
        if not os.path.isfile(os.path.join(os.path.dirname(TOOLS), "library", "index.json")):
            print("skip: the Level Editor's half (its library is not built here)")
        else:
            b, pb = start(os.path.join(TOOLS, "editor", "server.py"))
            ps.append(b)
            server("Level Editor", pb, ["/", "/enemies", "/music", "/hodmods"], "/static/editor.js")
    finally:
        for p in ps:
            p.kill()
            p.wait()
    print("%d failed" % len(BAD) if BAD else "all ok")
    sys.exit(1 if BAD else 0)
