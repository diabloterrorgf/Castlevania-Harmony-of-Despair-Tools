"""Tests for openhodapi.py (T-recomp-fork-api-pipe), offline: a fake game server over a socket pair, a
named pipe and a Unix-domain socket speaks the API
pipe's protocol (hello with launch id + token, grants, calls, batch, snapshots with dropped counts, events, refusals).
Also the hello helpers (F7's kept apart), the schema check, tokens, access files, the token pipe of start_with_tokens
(a child Python reads it as the game does) and watch()."""
import json
import os
import socket
import subprocess
import sys
import tempfile
import threading
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import openhodapi as oa  # noqa: E402

FAILS = []


def ok(what, cond):
    if not cond:
        FAILS.append(what)
        print("FAIL " + what)


LAUNCH = "launch-id-0123"
TOKENS = {"read": "r" * 20, "control": "c" * 20}
SCHEMA = {"api": [1, 1],
          "functions": {
              "api.describe": {"kind": "read", "args": {}},
              "game.frame": {"kind": "read", "args": {}},
              "game.scene": {"kind": "read", "args": {}},
              "stage.current": {"kind": "read", "args": {}, "stage": True},
              "players": {"kind": "read", "args": {}},
              "player.get": {"kind": "read", "args": {"h": {"type": "handle", "optional": False},
                                                      "fields": {"type": "array", "optional": True}}},
              "game.mark": {"kind": "command", "args": {"text": {"type": "string", "optional": False}}},
              "game.pause": {"kind": "test", "args": {"on": {"type": "bool", "optional": False}}},
              "player.heal": {"kind": "command", "args": {"h": {"type": "handle", "optional": False},
                                                         "hp": {"type": "number", "optional": False}}},
              "online.members": {"kind": "read", "args": {}},
              "stage.set_time": {"kind": "test", "args": {"elapsed": {"type": "number", "optional": False},
                                                          "limit": {"type": "number", "optional": True}}},
              "input.inject": {"kind": "test", "args": {"seat": {"type": "int", "optional": False},
                                                        "buttons": {"type": "array", "optional": False},
                                                        "ticks": {"type": "int", "optional": False}}}},
          "events": {"spawn": {}, "stage_start": {}}}


class FakeGame:
    """The game's side of one connection (a socket): the API pipe's protocol, enough for the client's paths."""

    def __init__(self, sock, in_stage=True):
        self.s, self.in_stage = sock, in_stage
        self.frame = 100
        self.snaps, self.subs = {}, {}
        self.seen = []
        self.grant = None
        self.lock = threading.Lock()
        self.t = threading.Thread(target=self.run, daemon=True)
        self.t.start()

    def send(self, obj):
        with self.lock:
            try:
                self.s.sendall((json.dumps(obj) + "\n").encode())
            except OSError:
                pass

    def answer(self, call, args):
        if call == "game.frame":
            return {"ok": {"frame": self.frame, "dt": 0.016}}
        if call == "game.scene":
            return {"ok": {"name": "stage" if self.in_stage else "menu", "in_stage": self.in_stage}}
        if call == "stage.current":
            return {"ok": {"state": 3}} if self.in_stage else {"error": "no stage"}
        if call == "players":
            return {"ok": [{"h": "p:3:1", "seat": 0, "local": True}]} if self.in_stage else {"ok": []}
        if call == "player.get":
            return {"error": "stale", "detail": "handle %s" % args.get("h")}
        if call == "game.mark":
            return {"ok": True} if self.grant in ("control", "test") else {"error": "permission", "need": "control"}
        if call == "api.describe":
            return {"ok": SCHEMA}
        if call == "player.heal":
            return {"ok": {"hp": 100 + args["hp"]}} if args.get("h") == "p:3:1" else {"error": "bad target"}
        if call == "online.members":
            return {"ok": [{"id": 1, "xuid": "0009000000000001", "local": True, "host": True, "seat": 0,
                            "h": "p:3:1", "character": 3}]}
        if call in ("stage.set_time", "input.inject"):
            return {"ok": dict(args)} if self.grant == "test" else {"error": "permission", "need": "test"}
        return {"error": "unknown", "detail": call}

    def tick(self, n=1, drop=0):
        for _ in range(n):
            self.frame += 1
            for sid, (want, every) in list(self.snaps.items()):
                line = {"snapshot": sid, "frame": self.frame,
                        "data": {w: dict(self.answer(w, {}), frame=self.frame) for w in want}}
                if drop:
                    line["dropped"] = drop
                self.send(line)

    def event(self, name, data):
        for sid, (names, flt) in list(self.subs.items()):
            if name in names and all(data.get(k) == v for k, v in (flt or {}).items()):
                self.send({"event": name, "frame": self.frame, "data": data, "sub": sid})
                return

    def run(self):
        buf = b""
        while True:
            try:
                d = self.s.recv(65536)
            except OSError:
                return
            if not d:
                return
            buf += d
            while b"\n" in buf:
                raw, buf = buf.split(b"\n", 1)
                msg = json.loads(raw)
                self.seen.append(msg)
                if self.grant is None:
                    tok = msg.get("token")
                    lvl = next((k for k, v in TOKENS.items() if v == tok), None)
                    if msg.get("hello") != LAUNCH or lvl is None:
                        self.send({"error": "hello", "detail": "wrong launch id or token"})
                        self.s.close()
                        return
                    self.grant = lvl
                    self.send({"hello": {"api": [1, 1], "openhod": "0.0-test",
                                         "grants": ["read"] + (["control"] if lvl in ("control", "test") else []) +
                                                   (["test"] if lvl == "test" else [])}})
                    continue
                rid, call, args = msg.get("id"), msg.get("call"), msg.get("args")
                if call == "batch":
                    out = [dict(self.answer(c["call"], c.get("args") or {}), frame=self.frame) for c in args]
                    self.send({"id": rid, "ok": out, "frame": self.frame})
                elif call == "snapshot":
                    self.snaps[rid] = (args["want"], args.get("every", 1))
                    self.send({"id": rid, "ok": {"snapshot": rid}, "frame": self.frame})
                elif call == "unsnapshot":
                    self.snaps.pop(args["id"], None)
                    self.send({"id": rid, "ok": True, "frame": self.frame})
                elif call == "sub":
                    self.subs[rid] = (args["events"], args.get("filter"))
                    self.send({"id": rid, "ok": {"sub": rid}, "frame": self.frame})
                elif call == "unsub":
                    self.subs.pop(args["id"], None)
                    self.send({"id": rid, "ok": True, "frame": self.frame})
                else:
                    self.send(dict(self.answer(call, args or {}), id=rid, frame=self.frame))


class PipeEnd:
    """The game's end of a named pipe, with the socket calls FakeGame uses."""

    def __init__(self, name):
        import ctypes
        from ctypes import wintypes as wt
        self.t = oa.PipeTransport.__new__(oa.PipeTransport)
        self.t._calls(ctypes, wt)
        k = self.t.k
        k.CreateNamedPipeW.restype = wt.HANDLE
        k.CreateNamedPipeW.argtypes = [wt.LPCWSTR] + [wt.DWORD] * 6 + [wt.LPVOID]
        self.t.h = k.CreateNamedPipeW(name, 3 | 0x40000000, 8, 1, 65536, 65536, 0, None)   # (duplex, this PC only)

    def recv(self, n):
        return self.t.recv(60)

    def sendall(self, data):
        self.t.send(data)

    def close(self):
        self.t.close()


def accept(listener):
    """One client of a listening unix_socket (Python's own accept needs AF_UNIX, which Windows builds may lack)."""
    if hasattr(socket, "AF_UNIX"):
        return listener.accept()[0]
    import ctypes
    ws = ctypes.WinDLL("ws2_32")
    ws.accept.restype = ctypes.c_size_t
    return socket.socket(1, socket.SOCK_STREAM, 0, fileno=ws.accept(ctypes.c_size_t(listener.fileno()), None, None))


WAY = "pair"   # the transport under test: pair (a socket pair), pipe, socket
WORK = tempfile.mkdtemp(prefix="oa")
COUNT = [0]


def pair(in_stage=True):
    COUNT[0] += 1
    if WAY == "pipe":
        name = r"\\.\pipe\openhodapi-test-%d-%d" % (os.getpid(), COUNT[0])
        end = PipeEnd(name)
        return oa.open_transport(("pipe", name), 3), FakeGame(end, in_stage)
    if WAY == "socket":
        path = os.path.join(WORK, "%d.sock" % COUNT[0])
        listener = oa.unix_socket(path, listen=True)
        t = oa.open_transport(("socket", path), 3)
        end = accept(listener)
        listener.close()
        os.remove(path)
        return t, FakeGame(end, in_stage)
    a, b = socket.socketpair()
    return oa.SocketTransport(a), FakeGame(b, in_stage)


# ---- hello helpers: F7's and the API's are apart
ok("f7 hello is bare", json.loads(oa.f7_hello("x")) == {"hello": "x"})
ok("api hello carries the token", json.loads(oa.api_hello("x", "t", "c", 1)) == {"hello": "x", "token": "t", "client": "c",
                                                                                   "api": 1})
try:
    oa.api_hello("x", "")
    ok("an API hello without a token is refused", False)
except ValueError:
    pass
ok("pipe names", oa.pipe_name(2) == r"\\.\pipe\openhod-api-2" and oa.pipe_name(0) == r"\\.\pipe\openhod-api-1"
   and oa.F7_PIPE % 1 == r"\\.\pipe\hodfork-1")

# ---- schema check
try:
    oa.check_call(SCHEMA, "game.mark", {"text": "x"}, ("read",))
    ok("read grant: a command is refused before sending", False)
except oa.ApiError as e:
    ok("permission need control", e.error == "permission" and e.need == "control")
for name, args, err in (("nope", None, "unknown"), ("player.get", {}, "bad args"), ("player.get", {"h": "x"}, "bad args"),
                        ("player.get", {"h": "p:3:1", "more": 1}, "bad args"), ("game.mark", {"text": 5}, "bad args"),
                        ("game.pause", {"on": True}, "permission")):
    try:
        oa.check_call(SCHEMA, name, args, ("read", "control"))
        ok("check refuses %s %s" % (name, args), False)
    except oa.ApiError as e:
        ok("check %s %s -> %s (got %s)" % (name, args, err, e.error), e.error == err)
oa.check_call(SCHEMA, "player.get", {"h": "p:3:1", "fields": ["x"]}, ("read",))
# (API 6: the "id" type takes a number or a UUID's text, never a bool)
_ID = {"functions": {"save.owned": {"kind": "read", "args": {"item": {"type": "id", "optional": False}}}}}
oa.check_call(_ID, "save.owned", {"item": 41}, ("read",))
oa.check_call(_ID, "save.owned", {"item": "aaaaaaaa-2222-4333-8444-555555555555"}, ("read",))
for bad in (True, 1.5, None, [1]):
    try:
        oa.check_call(_ID, "save.owned", {"item": bad}, ("read",))
        ok("id refuses %r" % (bad,), False)
    except oa.ApiError as e:
        ok("id refuses %r: bad args" % (bad,), e.error == "bad args")

class Deaf:
    """The game while it is behind: it takes no request, and sends."""

    def __init__(self, sock, in_stage=True):
        self.s = sock


def both_ways():
    """A write that waits for the game doesn't stop the reads (the game takes no request while over 4 MiB of answers
    wait for us), and close() ends such a write."""
    global FakeGame
    fake, FakeGame = FakeGame, Deaf
    try:
        t, g = pair()
        t2, g2 = pair()
    finally:
        FakeGame = fake
    out = b"r" * (3 << 20)
    sent = []
    w = threading.Thread(target=lambda: (t.send(out), sent.append(1)), daemon=True)
    w.start()
    time.sleep(0.3)
    ok("a write of 3 MiB nobody takes waits", not sent or WAY != "pipe")   # (a socket may keep it all)
    a = threading.Thread(target=lambda: g.s.sendall(b"a" * (2 << 20)), daemon=True)
    a.start()
    got, t0 = 0, time.time()
    while got < 2 << 20 and time.time() - t0 < 10:
        got += len(t.recv(0.25) or b"")
    ok("the answers come meanwhile (%d bytes)" % got, got == 2 << 20 and (not sent or WAY != "pipe"))
    n = 0
    while n < len(out) and time.time() - t0 < 20:
        d = g.s.recv(65536)
        if not d:
            break
        n += len(d)
    w.join(5)
    ok("then the write goes through", n == len(out) and sent == [1])
    t.close()
    err = []

    def stuck():
        try:
            t2.send(out)
        except oa.Closed as e:
            err.append(e)
    w = threading.Thread(target=stuck, daemon=True)
    w.start()
    time.sleep(0.3)
    t0 = time.time()
    if WAY == "pipe":
        t2.close()
        w.join(5)
        ok("close ends a write that waits", not w.is_alive() and len(err) == 1 and time.time() - t0 < 3)
    g2.s.close()


def client_part():
    # ---- refused hellos close
    for tok, launch in ((TOKENS["read"], "wrong"), ("bad-token-xxxxxxxxxx", LAUNCH)):
        t, g = pair()
        try:
            oa.Client(t, launch, tok, timeout=3)
            ok("a wrong hello raises", False)
        except oa.Closed as e:
            ok("refusal names hello", "hello" in str(e))

    # ---- a read client
    t, g = pair()
    c = oa.Client(t, LAUNCH, TOKENS["read"], "test", timeout=3)
    ok("hello answer", c.hello.get("openhod") == "0.0-test" and c.grants == ("read",))
    ok("call", c.call("game.frame")["frame"] == 100)
    ok("describe cached", c.describe() is c.describe() and "game.frame" in c.describe()["functions"])
    try:
        c.call("game.mark", {"text": "x"})
        ok("read client: command refused locally", False)
    except oa.ApiError as e:
        ok("local refusal", e.error == "permission")
    ok("nothing sent for the refused command", not any(m.get("call") == "game.mark" for m in g.seen))
    c.check = False
    try:
        c.call("game.mark", {"text": "x"})
        ok("the game's refusal comes back as ApiError", False)
    except oa.ApiError as e:
        ok("game refusal need", e.error == "permission" and e.need == "control")
    c.check = True
    try:
        c.call("player.get", {"h": "p:9:1"})
        ok("stale raises", False)
    except oa.ApiError as e:
        ok("stale", e.error == "stale")
    # a line of several MB, in whatever pieces it comes (game API 32: answers have no size limit)
    big = {"id": "x" * 1000, "text": "\u00e9" * (3 << 20)}
    plain = FakeGame.answer
    try:
        FakeGame.answer = lambda self, call, args: {"ok": big} if call == "players" else plain(self, call, args)
        t0 = time.time()
        r = c.batch([("players", None), ("game.frame", None)], timeout=20)
        ok("an answer of several MB is whole", r[0]["ok"] == big and r[1]["ok"]["frame"] == 100)
        ok("and takes no more than a moment (%.1f s)" % (time.time() - t0), time.time() - t0 < 10)
        ok("the next answer is its own", c.call("game.frame")["frame"] == 100)
    finally:
        FakeGame.answer = plain
    try:
        c.request({"call": "game.mark", "args": {"text": "x" * oa.MAX_REQUEST}})
        ok("a request over 64 KiB is not sent", False)
    except oa.ApiError as e:
        ok("a request over 64 KiB: too long", e.error == "too long")
    b = c.batch([("game.frame", None), ("players", None), ("stage.current", None)])
    ok("batch", len(b) == 3 and len({r["frame"] for r in b}) == 1 and b[1]["ok"][0]["h"] == "p:3:1")
    sid = c.snapshot(["game.scene", "stage.current", "players"], every=1)
    g.tick(2)
    g.tick(1, drop=7)
    s1, s2, s3 = (c.next_snapshot(sid, 2) for _ in range(3))
    ok("snapshots in order", s1 and s3 and s1["frame"] + 2 == s3["frame"] and s2["data"]["players"]["ok"])
    ok("dropped counted", c.dropped == 7)
    ok("unsnapshot", c.unsnapshot(sid) is True)
    g.tick(1)
    ok("no snapshot after unsnapshot", c.next_snapshot(sid, 0.3) is None)
    try:
        c.snapshot(["game.mark"])
        ok("snapshot of a command refused", False)
    except oa.ApiError:
        pass
    sub = c.subscribe(["spawn"], {"kind": "enemy"})
    g.event("spawn", {"kind": "player"})
    g.event("spawn", {"kind": "enemy", "h": "e:5:1"})
    ev = c.next_event(2)
    ok("event filtered", ev and ev["data"]["h"] == "e:5:1" and ev["sub"] == sub)
    ok("unsubscribe", c.unsubscribe(sub) is True)
    try:
        c.subscribe(["no_such"])
        ok("unknown event refused", False)
    except oa.ApiError:
        pass
    rep = {}
    th = threading.Thread(target=lambda: rep.update(oa.watch(c, 1.5, every=1)))
    th.start()
    time.sleep(0.3)
    for _ in range(5):
        g.tick(1)
        time.sleep(0.05)
    th.join()
    ok("watch report", rep.get("lines", 0) >= 5 and rep["ok"]["players"] >= 5 and rep["in_stage"] >= 5
       and rep["stage_ok"] >= 5 and rep["players_seen"] >= 5 and not rep["errors"])
    c.close()
    ok("closed", c.closed)

    # a control client; a menu (no stage) in watch
    t, g = pair(in_stage=False)
    c = oa.Client(t, LAUNCH, TOKENS["control"], timeout=3)
    ok("control grants", c.grants == ("read", "control") and c.call("game.mark", {"text": "x"}) is True)
    rep = {}
    th = threading.Thread(target=lambda: rep.update(oa.watch(c, 1.0, every=1)))
    th.start()
    time.sleep(0.3)
    g.tick(3)
    th.join()
    ok("watch outside a stage counts no stage", rep["in_stage"] == 0 and rep["errors"].get("stage.current: no stage") == 3)
    c.close()


for WAY in ("pair", "pipe", "socket") if os.name == "nt" else ("pair", "socket"):
    before = len(FAILS)
    both_ways()
    client_part()
    print("over the %s: %s" % (WAY, "ok" if len(FAILS) == before else "FAIL"))
WAY = "pair"

# ---- where a start serves: the fork's AddressOf
e = {"TEMP": "T", "HOD_IPC": "socket"}
ok("HOD_IPC_DIR", oa.address("hodfork", 2, dict(e, HOD_IPC_DIR="D")) == ("socket", os.path.join("D", "hodfork-2.sock")))
if os.name == "nt":
    ok("Windows: a pipe by default", oa.address("openhod-api", 0, {}) == ("pipe", oa.pipe_name(1)))
    ok("Windows: HOD_IPC=socket", oa.address("openhod-api", 3, e) == ("socket", r"T\openhod\openhod-api-3.sock"))
else:
    ok("a socket off Windows", oa.address("openhod-api", 1, {"XDG_RUNTIME_DIR": "/r"}) ==
       ("socket", "/r/openhod/openhod-api-1.sock"))
try:
    oa.open_transport(("socket", os.path.join(WORK, "none.sock")), 0.1)
    ok("no socket raises", False)
except ConnectionError:
    pass

# ---- tokens and access files
tk = oa.make_tokens(("read", "control", "test"))
ok("three distinct tokens", len(set(tk.values())) == 3 and all(16 <= len(v) <= 128 for v in tk.values()))
ok("online: no test token", "test" not in oa.make_tokens(("read", "test"), online=True))
d = tempfile.mkdtemp()
p = oa.write_access(os.path.join(d, "a.json"), 2, LAUNCH, tk, ("read",))
a = oa.read_access(p)
ok("access file holds only the read token", a["tokens"] == {"read": tk["read"]} and a["instance"] == 2)
ok("no socket for a pipe start", "socket" not in a)
oa.write_access(p, 1, LAUNCH, TOKENS, ("read", "control"), addr=("socket", os.path.join(WORK, "acc.sock")))
listener = oa.unix_socket(os.path.join(WORK, "acc.sock"), listen=True)
served = []
threading.Thread(target=lambda: served.append(FakeGame(accept(listener))), daemon=True).start()
with oa.Client.from_access(p, timeout=3) as c:
    ok("an access file with a socket connects there, with its highest level", c.grants == ("read", "control"))
listener.close()
os.remove(os.path.join(WORK, "acc.sock"))
os.remove(p)
os.rmdir(d)

# ---- the token pipe: a child reads the handle number from the environment, as the game does
if os.name == "nt":
    child = ("import os,sys,msvcrt,json\n"
             "h=int(os.environ['HOD_API_TOKEN_PIPE'])\n"
             "fd=msvcrt.open_osfhandle(h,os.O_RDONLY)\n"
             "data=os.read(fd,4096)\n"
             "rest=os.read(fd,4096)\n"
             "t=json.loads(data)\n"
             "print(json.dumps({'levels':sorted(t),'eof':rest==b'','argv':sys.argv[1:]}))\n")
    env = dict(os.environ, HOD_LAUNCH_ID="abc")
    proc, tk = oa.start_with_tokens([sys.executable, "-I", "-c", child], env, ("read", "control"),
                                    stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    out, err = proc.communicate(timeout=30)
    try:
        got = json.loads(out.decode().strip().splitlines()[-1])
    except (ValueError, IndexError):
        got = {}
        print(err.decode())
    ok("the child read both tokens, then the end", got.get("levels") == ["control", "read"] and got.get("eof"))
    ok("no token on the command line", not any(v in json.dumps(got) for v in tk.values()))
    ok("no token in the environment", all(v not in json.dumps(env) for v in tk.values()))
    try:
        oa.start_with_tokens([sys.executable, "-c", "pass"], {"PATH": os.environ.get("PATH", "")})
        ok("no HOD_LAUNCH_ID refused", False)
    except ValueError:
        pass

# ---- a phone (a fake adb: a forward leads to a fake game once it "serves")
calls, tcp, serving = [], socket.create_server(("127.0.0.1", 0)), [False]


def phone():
    while True:
        try:
            conn, _ = tcp.accept()
        except OSError:
            return
        if serving[0]:
            FakeGame(conn)
        else:
            conn.close()
            serving[0] = True


def adb_run(cmd, input=None, **kw):
    calls.append((cmd, input))
    out = str(tcp.getsockname()[1]).encode() if "tcp:0" in cmd else b""
    return subprocess.CompletedProcess(cmd, 0, out)


threading.Thread(target=phone, daemon=True).start()
oa.hand_tokens_to_phone("org.openhod.app", LAUNCH, TOKENS, adb=["adb", "-s", "x"], run=adb_run)
ok("phone: run-as writes the tokens from adb's input", calls[0][0][:4] == ["adb", "-s", "x", "shell"] and
   "run-as org.openhod.app " in calls[0][0][4] and json.loads(calls[0][1])["tokens"] == TOKENS)
ok("phone: no token on a command line", not any(v in " ".join(calls[0][0]) for v in TOKENS.values()))
try:
    oa.hand_tokens_to_phone("a.b; rm x", LAUNCH, TOKENS, run=adb_run)
    ok("phone: a bad package name is refused", False)
except ValueError:
    pass
with oa.connect_phone(LAUNCH, TOKENS["read"], adb=["adb"], run=adb_run, timeout=10) as c:
    ok("phone: connects once the game serves", c.call("game.frame")["frame"] == 100)
fw = [c for c, _ in calls if "forward" in c]
ok("phone: every forward is taken away", sum("--remove" in c for c in fw) * 2 == len(fw) == 4 and
   "localabstract:openhod-api-1" in fw[0])
tcp.close()

# ---- the command helpers (T-recomp-fork-api-commands) and the `call` CLI
TOKENS["test"] = "t" * 20
t, g = pair()
c = oa.Client(t, LAUNCH, TOKENS["test"], "test", timeout=3)
ok("local_player", oa.local_player(c) == "p:3:1")
ok("heal resolves @local", oa.heal(c, 25) == {"hp": 125} and
   any(m.get("call") == "player.heal" and m.get("args", {}).get("h") == "p:3:1" for m in g.seen))
ok("members", [m["character"] for m in oa.members(c)] == [3])
ok("set_time sends limit only when given", oa.set_time(c, 10) == {"elapsed": 10} and
   oa.set_time(c, 10, 600) == {"elapsed": 10, "limit": 600})
ok("inject lowers names", oa.inject(c, ["Right", "A"], 30) == {"seat": 0, "buttons": ["right", "a"], "ticks": 30})
try:
    oa.inject(c, "jump", 1)
    ok("an unknown button is refused before sending", False)
except oa.ApiError as e:
    ok("unknown button: bad args", e.error == "bad args")


class _Args:
    def __init__(self, name, args):
        self.name, self.args = name, args


def _cli(name, args, client):
    import contextlib
    import io
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        rc = oa._cli_call(_Args(name, args), connect=lambda: client)
    return rc, json.loads(buf.getvalue().strip().splitlines()[-1])


rc, out = _cli("player.heal", '{"h": "@local", "hp": 5}', c)
ok("call CLI: ok line, rc 0", rc == 0 and out == {"ok": {"hp": 105}})
t2, g2 = pair()
c2 = oa.Client(t2, LAUNCH, TOKENS["control"], "test", timeout=3)
rc, out = _cli("stage.set_time", '{"elapsed": 5}', c2)
ok("call CLI: a refused test command, rc 1", rc == 1 and out.get("error") == "permission" and out.get("need") == "test")
rc, out = _cli("player.heal", "[1]", c2)
ok("call CLI: args must be an object", rc == 1 and out.get("error") == "ValueError")
del TOKENS["test"]

os.rmdir(WORK)
print("test_openhodapi: %s" % ("FAIL %d" % len(FAILS) if FAILS else "all passed"))
sys.exit(1 if FAILS else 0)
