"""POST /api/launch answers (B-modloader-launch-body-reread): route() reads the request body once, and the launch branch
read it a second time, which waits forever for bytes already taken (the Start button and a kit's `ml` step hung).
A real HTTP server on a free port with the real Handler; launch_game is a stand-in (no game starts).

  .venv/Scripts/python.exe -I tools/modloader/test_launch_body.py
"""
import json
import os
import socket
import sys
import threading
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
sys.path.insert(0, TOOLS)
from modloader import modloader as ml  # noqa: E402

FAILS = []


def check(cond, what):
    print(("ok   " if cond else "FAIL ") + what)
    if not cond:
        FAILS.append(what)


def post(port, body):
    data = json.dumps(body).encode("utf-8")
    rq = urllib.request.Request("http://127.0.0.1:%d/api/launch" % port, data=data, method="POST",
                                headers={"X-HoD-Loader": "1", "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(rq, timeout=5) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read() or b"{}")


def main():
    saved = {k: getattr(ml, k) for k in ("launch_game", "LOCK", "_wait_cancel", "ONLINE")}
    calls = []

    def fake_launch(play=None, **kw):
        calls.append(play)
        return {"state": "started"}

    srv = None
    try:
        ml.launch_game = fake_launch
        ml.LOCK = threading.Lock()
        ml._wait_cancel = lambda why=None: None
        ml.ONLINE = type("O", (), {"recheck": staticmethod(lambda: None)})()
        srv = ml.Server(("127.0.0.1", 0), ml.Handler)
        port = srv.server_address[1]
        threading.Thread(target=srv.serve_forever, daemon=True).start()

        st, r = post(port, {})
        check(st == 200 and r.get("ok") and r.get("launch") == {"state": "started"} and calls == [None],
              "POST /api/launch with {} answers at once and starts once (%s %s)" % (st, calls))
        st, r = post(port, {"play": {"chapter": 1, "character": 1, "difficulty": 0}})
        check(st == 200 and calls[-1] == {"chapter": 1, "character": 1, "difficulty": 0},
              "the play options reach launch_game (%s)" % (calls[-1:],))
        st, r = post(port, {"play": "x"})
        check(st == 400 and len(calls) == 2, "a play that is not an object is refused and starts nothing (%s)" % st)

        def unbuilt(play=None, **kw):
            raise ml.NeedsEnemies("the game was not started: Bat isn't built", [{"id": "m1", "title": "Cave"}])
        ml.launch_game = unbuilt
        st, r = post(port, {"ask": True})
        check(st == 200 and r.get("needs_enemies") == [{"id": "m1", "title": "Cave"}] and "launch" not in r, "an unbuilt enemy: the page's Start gets the question (%s %s)" % (st, r))
        st, r = post(port, {})
        check(st == 400 and "isn't built" in r.get("error", ""), "every other caller the refusal (%s %s)" % (st, r))
    finally:
        if srv:
            srv.shutdown()
            srv.server_close()
        for k, v in saved.items():
            setattr(ml, k, v)
    print("\n%d failed" % len(FAILS) if FAILS else "\nall ok")
    return 1 if FAILS else 0


if __name__ == "__main__":
    socket.setdefaulttimeout(10)
    sys.exit(main())
