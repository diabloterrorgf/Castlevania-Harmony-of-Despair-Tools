"""online.py against a made-up Cloudflare on this PC: what it sends, that it touches only its own Worker and never shows a secret.

  py -3 -I tools/roomserver/test_online.py"""
import contextlib
import http.server
import io
import json
import os
import sys
import tempfile
import threading

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import online  # noqa: E402

SECRETS = {"KEY_ID": "keyid0001", "SECRET": "secret0002", "ACCOUNT_ID": "account0003", "API_TOKEN": "upload0004", "USAGE_TOKEN": "usage0005"}
asked, scripts, refuse, stands = [], [], [], []
failed = 0


def check(ok, what, more=""):
    global failed
    failed += not ok
    if not ok:
        print("FAIL", what, more)


class Fake(http.server.BaseHTTPRequestHandler):
    def _do(self):
        body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
        asked.append((self.command, self.path, body, dict(self.headers)))
        if refuse:
            code, answer = 403, {"success": False, "errors": [{"code": 10000, "message": "no " + SECRETS["API_TOKEN"]}]}
        else:
            code, result = 200, {}
            if self.command == "GET" and self.path.endswith("/workers/scripts"):
                result = [dict(x) for x in scripts]
            elif self.path.endswith("/settings"):
                result = {"bindings": [{k: v for k, v in b.items() if b["type"] != "secret_text" or k != "text"} for b in stands]}
            elif self.path.endswith("/workers/subdomain"):
                result = {"subdomain": "neutral"}
            elif self.command == "PUT" and self.path.endswith("/scripts/openhod-rooms"):
                stands[:] = json.loads(body.split(b"\r\n\r\n", 1)[1].split(b"\r\n--", 1)[0])["bindings"]
                scripts[:] = [x for x in scripts if x["id"] != "openhod-rooms"] + [{"id": "openhod-rooms", "migration_tag": "v1", "modified_on": "now"}]
            elif self.command == "DELETE":
                scripts[:] = [x for x in scripts if x["id"] != "openhod-rooms"]
            answer = {"success": True, "result": result}
        data = json.dumps(answer).encode()
        self.send_response(code)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)
    do_GET = do_PUT = do_POST = do_DELETE = _do

    def log_message(self, *a):
        pass


def main():
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Fake)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    scripts.append({"id": "somebody-elses"})
    with tempfile.TemporaryDirectory() as folder:
        for name, keys in (("turn_key.txt", ("KEY_ID", "SECRET")), ("server_token.txt", ("ACCOUNT_ID", "API_TOKEN")), ("usage_token.txt", ("USAGE_TOKEN",))):
            with open(os.path.join(folder, name), "w", encoding="utf-8") as f:
                f.writelines("%s = %s\n" % (k, SECRETS[k]) for k in keys)

        def run(*args):
            del asked[:]
            out = io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
                code = online.main([*args, "--folder", folder, "--api", "http://127.0.0.1:%d" % server.server_port])
            check(not any(v in out.getvalue() for v in SECRETS.values()), "%s shows a secret" % args[0], out.getvalue())
            check(all("/accounts/account0003/workers/" in p and (m == "GET" or "/scripts/openhod-rooms" in p) for m, p, _, _ in asked), "%s changes only its own Worker" % args[0],
                  [x[:2] for x in asked])
            return code, out.getvalue()

        def meta():
            body = next(b for m, p, b, _ in asked if m == "PUT" and p.endswith("/scripts/openhod-rooms"))
            check(open(os.path.join(HERE, "worker.mjs"), "rb").read() in body and b"api_token" not in body.lower() and SECRETS["API_TOKEN"].encode() not in body,
                  "the server gets its file, and never the upload token")
            return json.loads(body.split(b"\r\n\r\n", 1)[1].split(b"\r\n--", 1)[0])

        check(run("off")[0] == 1 and len(asked) == 1, "off without a server")
        code, text = run("put")
        m = meta()
        b = {x["name"]: x for x in m["bindings"]}
        check(code == 0 and "https://openhod-rooms.neutral.workers.dev" in text, "put", text)
        check(m["migrations"] == {"new_tag": "v1", "new_sqlite_classes": ["Room", "Gate"]} and m["observability"] == {"enabled": False}, "the store, no log", m)
        check(all(b[k]["type"] == "secret_text" for k in ("TURN_KEY_ID", "TURN_KEY_SECRET", "ACCOUNT_ID", "ANALYTICS_TOKEN", "COUNT_WORD")) and b["OFF"]["text"] == "", "secrets are secrets", list(b))
        check(any(p.endswith("/schedules") and json.loads(x) == [{"cron": "* * * * *"}] for _, p, x, _ in asked), "the clock")
        check(any(p.endswith("/subdomain") and m == "POST" and json.loads(x) == {"enabled": True, "previews_enabled": False} for m, p, x, _ in asked), "its address")
        run("off")
        m = meta()
        check("migrations" not in m and {x["name"]: x for x in m["bindings"]}["OFF"]["text"] == "1", "off: the store stays", m)
        run("on")
        check({x["name"]: x for x in meta()["bindings"]}["OFF"]["text"] == "", "on")
        run("put", "--trial")
        first, online.fingerprint = online.fingerprint, lambda: "another"
        code, text = run("on")
        check(code == 1 and not any(m == "PUT" for m, *_ in asked), "on from an old folder uploads nothing", text)
        code, text = run("off")
        check(code == 0 and [json.loads(x) for m, p, x, _ in asked if m != "GET"] == [{"enabled": False, "previews_enabled": False}], "off from an old folder closes the address", text)
        online.fingerprint = first
        run("off")
        b = {x["name"]: x.get("text") for x in meta()["bindings"]}
        check(b["OFF"] == "1" and b["ROOMS_OPEN"] == "5" and b["ALL_PASSES_AN_HOUR"] == "40", "the trial's limits stay when it is turned off", b)
        run("put")
        check("ROOMS_OPEN" not in {x["name"] for x in meta()["bindings"]}, "a plain put: the server's own limits")
        check(run("delete")[0] == 1 and not asked, "delete asks for --yes")
        check(run("delete", "--yes")[0] == 0 and scripts == [{"id": "somebody-elses"}], "delete")
        refuse.append(1)
        code, text = run("put")
        check(code == 1 and "HTTP 403" in text, "a refusal is told", text)
    server.shutdown()
    print("test_online: %d failed" % failed)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
