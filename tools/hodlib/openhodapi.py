"""OpenHoD game API client and starter (docs/research/OPENHOD_GAME_API.md §2.2, §3.2, §5; T-recomp-fork-api-pipe).

The game serves \\\\.\\pipe\\openhod-api-<instance> (HOD_INSTANCE, missing = 1), next to F7's \\\\.\\pipe\\hodfork-<n>.
Off Windows, and on Windows for a start with HOD_IPC=socket, it is the Unix-domain socket openhod-api-<n>.sock instead
(address() names either one; the fork's src/hod/platform/localstream.h), with the same lines, hello, tokens and grants.
JSON lines both ways. The first line is the API hello, {"hello": HOD_LAUNCH_ID, "token": t, "client": name, "api": n};
F7's hello is the bare {"hello": HOD_LAUNCH_ID} on the other pipe (tools/modloader/forkonline.py): the two are kept
apart here (f7_hello / api_hello; Client refuses to send a hello without a token).

Tokens: the program that starts the game makes one random token per grant level it wants (read, control, test) and
hands them to the game once at boot on an inherited anonymous pipe (start_with_tokens): only the handle NUMBER goes
in the environment (HOD_API_TOKEN_PIPE), never a token. The game drops a test token on an online start. Give each
client only the token it needs. A phone's debug build gets them in a file: hand_tokens_to_phone, then connect_phone
(write_access writes one client's access file: same-user only, as the threat model
says, §2.2).

    c = Client.connect(instance=1, launch_id=..., token=..., client="hodsense")
    c.call("game.scene"); c.batch([("game.frame", None), ("players", None)])
    sid = c.snapshot(["game.scene", "stage.current", "players"], every=30); c.next_snapshot(sid, timeout=2)
    sub = c.subscribe(["spawn", "remove"], {"kind": "enemy"}); c.next_event(timeout=2)

Calls are checked against the game's own api.describe schema before they are sent (check(); unknown names, argument
types, the client's grants), so a Game-sense kit fails before it reaches the game.

Sizes: a line of the game may have any length (from game API 32 on; an older game answers "too long" in place of one
over 64 KiB). A line of ours holds at most MAX_REQUEST bytes, or the game closes the connection.

CLI (Game-sense kits, offline-safe): watch (a snapshot watcher writing a report), wait (prints that report), call (one
call or command, its reply on one line; "h": "@local" is this machine's first player).
"""
from __future__ import annotations

import collections
import json
import os
import re
import secrets
import socket
import subprocess
import sys
import tempfile
import threading
import time

API_VERSION = 1
PIPE = r"\\.\pipe\openhod-api-%d"
F7_PIPE = r"\\.\pipe\hodfork-%d"
TOKEN_ENV = "HOD_API_TOKEN_PIPE"
LEVELS = ("read", "control", "test")
MAX_REQUEST = 64 * 1024
_HANDLE = re.compile(r"^[a-z]:\d{1,5}:\d{1,5}$")


def pipe_name(instance=1):
    """The API pipe of an instance (n < 1: 1)."""
    n = int(instance or 1)
    return PIPE % (n if n >= 1 else 1)


def address(service="openhod-api", instance=1, env=None):
    """("pipe", name) or ("socket", path): where a game started with `env` (default: this process's) serves `service`
    ("openhod-api", or "hodfork", the Mod Loader's channel). The same rules as the fork's AddressOf."""
    env = os.environ if env is None else env
    n = int(instance or 1)
    name = "%s-%d" % (service, n if n >= 1 else 1)
    if os.name == "nt" and env.get("HOD_IPC") != "socket":
        return "pipe", "\\\\.\\pipe\\" + name
    folder = env.get("HOD_IPC_DIR")
    if not folder and os.name == "nt":
        folder = os.path.join(env.get("TEMP") or env.get("TMP") or tempfile.gettempdir(), "openhod")
    elif not folder and env.get("XDG_RUNTIME_DIR"):
        folder = os.path.join(env["XDG_RUNTIME_DIR"], "openhod")
    elif not folder:
        folder = os.path.join(env.get("TMPDIR") or "/tmp", "openhod-%d" % os.geteuid())
    return "socket", os.path.join(folder, name + ".sock")


def f7_hello(launch_id):
    """F7's hello (the Mod Loader's online link, \\\\.\\pipe\\hodfork-<n>): never sent on the API pipe."""
    return json.dumps({"hello": launch_id})


def api_hello(launch_id, token, client="hodtools", api=API_VERSION):
    """The API pipe's hello line: the launch id AND a grant token."""
    if not launch_id or not token:
        raise ValueError("an API hello needs the launch id and a token (a bare {\"hello\": id} is F7's)")
    return json.dumps({"hello": launch_id, "token": token, "client": str(client)[:64], "api": int(api)})


class ApiError(Exception):
    """A call the game (or the schema check) refused: .error is the name (permission, stale, no stage, unavailable,
    unknown, bad args, busy, ...), .detail its text, .need the grant or online role it needs."""

    def __init__(self, error, detail="", need="", reply=None):
        self.error, self.detail, self.need, self.reply = error, detail or "", need or "", reply
        super().__init__("%s%s%s" % (error, ": " + detail if detail else "", " (needs %s)" % need if need else ""))


class Closed(ConnectionError):
    """The game closed the pipe (a refused hello, the game ended, a line too long)."""


# ---- transports: send(bytes), recv(timeout) -> bytes (b"" = closed), close()

class PipeTransport:
    """A Windows named pipe. Opened for overlapped calls: on a plain handle Windows runs one call at a time, so a write that
    waits (a game with over 4 MiB of answers for us takes no request until some are read) would stop the reads it waits
    for. Reads only what PeekNamedPipe says is there."""

    def __init__(self, name, timeout=10.0):
        import ctypes
        from ctypes import wintypes as wt
        self._calls(ctypes, wt)
        k = self.k
        invalid = wt.HANDLE(-1).value
        t0 = time.time()
        while True:
            h = k.CreateFileW(name, 0xC0000000, 0, None, 3, 0x40000000, None)   # GENERIC_READ|WRITE, OPEN_EXISTING, FILE_FLAG_OVERLAPPED
            if h and h != invalid:
                self.h = h
                return
            if time.time() - t0 > timeout:
                raise ConnectionError("no %s (error %d)" % (name, ctypes.get_last_error()))
            k.WaitNamedPipeW(name, 200)
            time.sleep(0.05)

    def _calls(self, ctypes, wt):
        self.ct = ctypes
        k = self.k = ctypes.WinDLL("kernel32", use_last_error=True)
        k.CreateFileW.restype = wt.HANDLE
        k.CreateFileW.argtypes = [wt.LPCWSTR, wt.DWORD, wt.DWORD, wt.LPVOID, wt.DWORD, wt.DWORD, wt.HANDLE]
        k.PeekNamedPipe.argtypes = [wt.HANDLE, wt.LPVOID, wt.DWORD, wt.LPVOID, ctypes.POINTER(wt.DWORD), wt.LPVOID]
        k.ReadFile.argtypes = [wt.HANDLE, wt.LPVOID, wt.DWORD, ctypes.POINTER(wt.DWORD), wt.LPVOID]
        k.WriteFile.argtypes = [wt.HANDLE, wt.LPCVOID, wt.DWORD, ctypes.POINTER(wt.DWORD), wt.LPVOID]
        k.WaitNamedPipeW.argtypes = [wt.LPCWSTR, wt.DWORD]
        k.CloseHandle.argtypes = [wt.HANDLE]
        k.CreateEventW.restype = wt.HANDLE
        k.CreateEventW.argtypes = [wt.LPVOID, wt.BOOL, wt.BOOL, wt.LPCWSTR]
        k.GetOverlappedResult.argtypes = [wt.HANDLE, wt.LPVOID, ctypes.POINTER(wt.DWORD), wt.BOOL]
        k.CancelIoEx.argtypes = [wt.HANDLE, wt.LPVOID]

        class Overlapped(ctypes.Structure):
            _fields_ = [("Internal", ctypes.c_void_p), ("InternalHigh", ctypes.c_void_p), ("Offset", wt.DWORD),
                        ("OffsetHigh", wt.DWORD), ("hEvent", wt.HANDLE)]
        self.Overlapped = Overlapped
        self.wt = wt
        self.wlock = threading.Lock()

    def _io(self, fn, buf, size):
        """One ReadFile or WriteFile to its end: the bytes moved, or None when the pipe is gone."""
        h, k = self.h, self.k
        event = k.CreateEventW(None, True, False, None) if h else None
        if not event:
            return None
        ov, n, going = self.Overlapped(hEvent=event), self.wt.DWORD(0), False
        try:
            going = True
            if not fn(h, buf, size, None, self.ct.byref(ov)) and self.ct.get_last_error() != 997:   # ERROR_IO_PENDING
                going = False
                return None
            done = k.GetOverlappedResult(h, self.ct.byref(ov), self.ct.byref(n), True)
            going = False
            return n.value if done else None
        finally:
            if going:   # (Ctrl+C in between: Windows may still use ov and buf)
                k.CancelIoEx(h, self.ct.byref(ov))
                k.GetOverlappedResult(h, self.ct.byref(ov), self.ct.byref(n), True)
            k.CloseHandle(event)

    def send(self, data):
        with self.wlock:
            done = 0
            while done < len(data):
                chunk = data[done:]
                n = self._io(self.k.WriteFile, chunk, len(chunk))
                if not n:
                    raise Closed("the game closed the pipe")
                done += n

    def recv(self, timeout):
        t0 = time.time()
        while True:
            avail = self.wt.DWORD(0)
            if not self.k.PeekNamedPipe(self.h, None, 0, None, self.ct.byref(avail), None):
                return b""
            if avail.value:
                buf = self.ct.create_string_buffer(min(avail.value, 1 << 20))
                n = self._io(self.k.ReadFile, buf, len(buf))
                return buf.raw[:n] if n else b""
            if time.time() - t0 >= timeout:
                return None
            time.sleep(0.005)

    def close(self):
        h, self.h = getattr(self, "h", None), None
        if h:
            self.k.CancelIoEx(h, None)   # (a write of another thread that waits ends now)
            while not self.wlock.acquire(timeout=0.05):
                self.k.CancelIoEx(h, None)
            try:
                self.k.CloseHandle(h)
            finally:
                self.wlock.release()


def unix_socket(path, listen=False):
    """A Unix-domain socket connected to `path`, or listening on it. Python on Windows may have no AF_UNIX although the
    system does: then the socket is made through ctypes (and a listening one can't accept() by itself)."""
    if hasattr(socket, "AF_UNIX"):
        s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        try:
            if listen:
                s.bind(path)
                s.listen()
            else:
                s.connect(path)
        except BaseException:
            s.close()
            raise
        return s
    import ctypes
    ws = ctypes.WinDLL("ws2_32", use_last_error=True)
    ws.socket.restype = ctypes.c_size_t
    raw = os.fsencode(path)
    if len(raw) >= 108:   # (sockaddr_un.sun_path, the system's)
        raise OSError("the socket's path is longer than 107 bytes: set HOD_IPC_DIR to a shorter folder (%s)" % path)
    addr = b"\x01\x00" + raw + b"\0"
    h = ws.socket(1, 1, 0)   # AF_UNIX, SOCK_STREAM
    if h == ctypes.c_size_t(-1).value:
        raise OSError(ctypes.get_last_error(), "no Unix-domain socket")
    s = socket.socket(1, socket.SOCK_STREAM, 0, fileno=h)
    fn = ws.bind if listen else ws.connect
    if fn(ctypes.c_size_t(h), addr, len(addr)) != 0 or (listen and ws.listen(ctypes.c_size_t(h), 16) != 0):
        err = ctypes.get_last_error()
        s.close()
        raise ConnectionError("cannot %s %s (error %d)" % ("listen on" if listen else "connect to", path, err))
    s.set_inheritable(False)
    return s


def _open_unix(path, timeout):
    """The game's socket, waiting up to timeout for it to be served. Off Windows its folder must be this user's alone:
    the token is never sent into a socket another user could have put there."""
    t0 = time.time()
    while True:
        try:
            if os.name != "nt":
                st = os.lstat(os.path.dirname(path))
                if st.st_uid != os.geteuid() or st.st_mode & 0o077:
                    raise PermissionError("%s is not this user's alone" % os.path.dirname(path))
            return unix_socket(path)
        except PermissionError:
            raise
        except OSError as e:
            if time.time() - t0 > timeout:
                raise ConnectionError("no %s (%s)" % (path, e)) from None
            time.sleep(0.05)


def open_transport(addr, timeout=10.0):
    """The transport for an address() pair."""
    kind, name = addr
    return PipeTransport(name, timeout) if kind == "pipe" else SocketTransport(_open_unix(name, timeout))


class SocketTransport:
    """A connected socket: the Unix-domain one, a phone's through adb forward, the tests' socket pair."""

    def __init__(self, sock):
        self.s = sock
        self.wlock = threading.Lock()

    def send(self, data):
        with self.wlock:
            try:
                self.s.sendall(data)
            except OSError:
                raise Closed("the server closed the connection") from None

    def recv(self, timeout):
        import select
        try:
            r, _, _ = select.select([self.s], [], [], timeout)
            if not r:
                return None
            return self.s.recv(65536)
        except (OSError, ValueError):   # (ValueError: closed here meanwhile)
            return b""

    def close(self):
        try:
            self.s.close()
        except OSError:
            pass


# ---- the schema check

def _type_ok(t, v):
    if t == "int":
        return isinstance(v, int) and not isinstance(v, bool)
    if t == "number":
        return isinstance(v, (int, float)) and not isinstance(v, bool) and v == v and abs(v) != float("inf")
    if t == "string":
        return isinstance(v, str)
    if t == "bool":
        return isinstance(v, bool)
    if t == "handle":
        return isinstance(v, str) and bool(_HANDLE.match(v))
    if t == "array":
        return isinstance(v, list)
    if t == "object":
        return isinstance(v, dict)
    if t == "id":   # (API 6: a number, or a thing by its UUID's text; the game resolves it through its registry)
        return (isinstance(v, int) and not isinstance(v, bool)) or isinstance(v, str)
    return False


PIPE_CALLS = {"batch", "snapshot", "unsnapshot", "sub", "unsub"}


def check_call(schema, name, args=None, grants=("read", "control", "test")):
    """Raises ApiError when the game would refuse this call: an unknown name, args that don't fit the declaration, a
    grant the client doesn't hold. schema: api.describe's answer."""
    fns = (schema or {}).get("functions", {})
    if name not in fns:
        raise ApiError("unknown", name)
    f = fns[name]
    need = {"command": "control", "test": "test"}.get(f.get("kind"))
    if need and need not in grants:
        raise ApiError("permission", name, need)
    if args is not None and not isinstance(args, dict):
        raise ApiError("bad args", "args must be an object")
    decl = f.get("args", {})
    for k in (args or {}):
        if k not in decl:
            raise ApiError("bad args", "unknown arg '%s'" % k)
    for k, a in decl.items():
        if k not in (args or {}):
            if not a.get("optional"):
                raise ApiError("bad args", "missing arg '%s'" % k)
            continue
        if not _type_ok(a.get("type"), args[k]):
            raise ApiError("bad args", "arg '%s' must be %s" % (k, a.get("type")))


# ---- fields a script asks for and no answer has (Game-sense runs)

ASKED_ENV = "HODSENSE_ASKED"   # (a folder: hs_run sets it for a kit's `run` steps)
_asked, _asked_lock = {}, threading.Lock()   # ({(call, field): [times missing, times there]})


class _Answer(dict):
    """An answer that notes a .get() of a field it doesn't have: a wrong field name reads as None and nothing else says so
    (gb_step.py asked stage.enemies for held, which only entity.get answers, 2026-12-23)."""
    __slots__ = ("call",)

    def get(self, key, default=None):
        there = key in self
        if isinstance(key, str):
            _note_asked(self.call, key, there)
        return dict.get(self, key, default)


def _note_asked(call, key, there):
    with _asked_lock:
        c = _asked.setdefault((call, key), [0, 0])
        c[there] += 1
        if c[there] > 1 and not (c[0] == 100 and not there):   # (written when something new is known: a killed script says it too)
            return
        rows = [[n, k, v[0]] for (n, k), v in sorted(_asked.items()) if v[0] and not v[1]]
        path = os.path.join(os.environ.get(ASKED_ENV, ""), "asked_%d.json" % os.getpid())
        try:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path + ".tmp", "w", encoding="utf-8") as f:
                json.dump({"script": os.path.basename(sys.argv[0] if sys.argv else ""), "asked": rows}, f)
            os.replace(path + ".tmp", path)
        except OSError:   # (a note only)
            pass


def _noted(v, call):
    """An answer as _Answer when ASKED_ENV is set; as it is otherwise."""
    if not os.environ.get(ASKED_ENV):
        return v

    def go(x):
        if isinstance(x, dict):
            a = _Answer((k, go(y)) for k, y in x.items())
            a.call = call
            return a
        return [go(y) for y in x] if isinstance(x, list) else x
    return go(v)


# ---- the client

class Client:
    """One connection to the game's API pipe. A reader thread sorts the game's lines: replies by id, snapshot lines
    per snapshot, events in one queue."""

    def __init__(self, transport, launch_id, token, client="hodtools", api=API_VERSION, timeout=5.0, check=True):
        self.t = transport
        self.timeout = timeout
        self.check = check
        self._lock = threading.Condition()
        self._replies = {}
        self._snaps = collections.defaultdict(collections.deque)
        self._events = collections.deque()
        self._errors = collections.deque(maxlen=50)   # lines with an error and no id
        self._hello = None
        self._closed = False
        self._next = 1
        self._schema = None
        self.dropped = 0   # snapshot frames and events the game dropped for this client (its "dropped" counts)
        self.hello = {}
        self.grants = ()
        self._reader = threading.Thread(target=self._read, name="openhodapi-reader", daemon=True)
        self._reader.start()
        try:
            self.t.send((api_hello(launch_id, token, client, api) + "\n").encode("utf-8"))
            with self._lock:
                if not self._lock.wait_for(lambda: self._hello is not None or self._closed, timeout):
                    raise ConnectionError("no hello answer within %.0f s" % timeout)
                if self._hello is None or "hello" not in self._hello:
                    err = (self._hello or {}).get("error") or "closed"
                    raise Closed("the game refused the hello (%s)" % err)
            self.hello = self._hello["hello"]
            self.grants = tuple(self.hello.get("grants") or ())
        except BaseException:
            self.close()
            raise

    @classmethod
    def connect(cls, instance=1, launch_id="", token="", client="hodtools", timeout=10.0, addr=None, **kw):
        """addr: an address() pair; default: this process's own environment says pipe or socket."""
        return cls(open_transport(addr or address(instance=instance), timeout), launch_id, token, client,
                   timeout=timeout, **kw)

    @classmethod
    def from_access(cls, path, client="hodtools", timeout=10.0, level=None, **kw):
        """Connects with an access file (write_access): its instance, launch id and the token of `level` (default:
        the highest it holds)."""
        a = read_access(path)
        tokens = a["tokens"]
        lvl = level or next(x for x in reversed(LEVELS) if x in tokens)
        addr = ("socket", a["socket"]) if a.get("socket") else None
        return cls.connect(a.get("instance", 1), a["launch_id"], tokens[lvl], client, timeout, addr=addr, **kw)

    # -- lines in
    def _read(self):
        parts = []   # (a line still coming, as it came: joined once, so a line of many MB costs no more than its size)
        try:
            while True:
                data = self.t.recv(0.25)
                if data is None:
                    if self._closed:
                        return
                    continue
                if not data:
                    return
                *lines, rest = data.split(b"\n")
                for piece in lines:
                    line = b"".join(parts) + piece
                    parts = []
                    if line.strip():
                        self._line(line)
                if rest:
                    parts.append(rest)
        finally:
            with self._lock:
                self._closed = True
                self._lock.notify_all()

    def _line(self, raw):
        try:
            msg = json.loads(raw.decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            return
        if not isinstance(msg, dict):
            return
        with self._lock:
            if self._hello is None:
                self._hello = msg   # (the first line: the hello answer or its refusal)
            elif "snapshot" in msg and "id" not in msg:
                self.dropped += int(msg.get("dropped") or 0)
                q = self._snaps[json.dumps(msg["snapshot"])]
                q.append(msg)
                while len(q) > 1000:
                    q.popleft()
            elif "event" in msg:
                self.dropped += int(msg.get("dropped") or 0)
                self._events.append(msg)
                while len(self._events) > 10000:
                    self._events.popleft()
            elif "id" in msg:
                self._replies[json.dumps(msg["id"])] = msg
            else:
                self._errors.append(msg)
            self._lock.notify_all()

    # -- calls
    def _send(self, obj):
        line = json.dumps(obj, separators=(",", ":"))
        if len(line.encode("utf-8")) > MAX_REQUEST:
            raise ApiError("too long", "a request holds at most %d bytes" % MAX_REQUEST)
        self.t.send((line + "\n").encode("utf-8"))

    def request(self, obj, timeout=None):
        """Sends {"id": n, ...} and waits for the line with that id; returns it (ok or error) as it came."""
        return self._wait(self._start(obj), obj, timeout)

    def _start(self, obj):
        """Sends {"id": n, ...} without waiting; returns the key _wait takes."""
        with self._lock:
            rid = self._next
            self._next += 1
        obj = dict(obj, id=rid)
        self._send(obj)
        return json.dumps(rid)

    def _wait(self, key, obj, timeout=None):
        with self._lock:
            if not self._lock.wait_for(lambda: key in self._replies or self._closed, timeout or self.timeout):
                raise TimeoutError("no answer to %s within %.1f s" % (obj.get("call"), timeout or self.timeout))
            if key not in self._replies:
                raise Closed("the game closed the pipe")
            return self._replies.pop(key)

    @staticmethod
    def _ok(reply):
        if "error" in reply:
            raise ApiError(reply["error"], reply.get("detail", ""), reply.get("need", ""), reply)
        return reply.get("ok")

    def describe(self, refresh=False):
        if self._schema is None or refresh:
            self._schema = self._ok(self.request({"call": "api.describe"}))
        return self._schema

    def check_call(self, name, args=None):
        check_call(self.describe(), name, args, self.grants)

    def call(self, name, args=None, timeout=None):
        """One call: its "ok" value; ApiError on an error."""
        if self.check and name not in PIPE_CALLS and name != "api.describe":
            self.check_call(name, args)
        msg = {"call": name}
        if args is not None:
            msg["args"] = args
        return _noted(self._ok(self.request(msg, timeout)), name)

    def call_frame(self, name, args=None, timeout=None):
        """(ok value, frame) of one call."""
        if self.check and name != "api.describe":
            self.check_call(name, args)
        r = self.request({"call": name, "args": args} if args is not None else {"call": name}, timeout)
        return _noted(self._ok(r), name), r.get("frame")

    def batch(self, calls, timeout=None):
        """[(name, args), ...] answered at one drain point: the list of replies ({"ok"/"error", "frame"}), in order."""
        return self.batches([calls], timeout)[0]

    def batches(self, groups, timeout=None):
        """Several batches sent one right after the other, before the first answer: normally all answered at the same
        drain point, each in a line of its own (a game before API 32 cuts a line at 64 KiB). Their lists of replies."""
        msgs = [{"call": "batch", "args": self._items(g)} for g in groups]   # (all checked before any is sent)
        keys = [self._start(m) for m in msgs]
        replies = [self._wait(k, m, timeout) for k, m in zip(keys, msgs)]   # (every answer taken before one raises)
        got = [self._ok(r) for r in replies]
        if os.environ.get(ASKED_ENV):   # (each item's own answer under "ok")
            got = [[dict(x, ok=_noted(x["ok"], c[0])) if isinstance(x, dict) and "ok" in x else x for x, c in zip(g, cs)]
                   for g, cs in zip(got, groups)]
        return got

    def _items(self, calls):
        items = []
        for name, args in calls:
            if self.check:
                self.check_call(name, args)
            items.append({"call": name, "args": args} if args is not None else {"call": name})
        return items

    def snapshot(self, want, every=1):
        """Reads sent every `every` frames until unsnapshot; want: names or (name, args). Returns its id."""
        items = []
        for w in want:
            name, args = (w, None) if isinstance(w, str) else (w[0], w[1])
            if self.check:
                self.check_call(name, args)
                if self.describe()["functions"][name]["kind"] != "read":
                    raise ApiError("not a read", name)
            items.append(name if args is None else {"call": name, "args": args})
        r = self.request({"call": "snapshot", "args": {"want": items, "every": int(every)}})
        self._ok(r)
        return r["id"]

    def next_snapshot(self, sid, timeout=None):
        """The oldest unread snapshot line of sid ({"snapshot", "frame", "data", "dropped"?}), or None."""
        key = json.dumps(sid)
        with self._lock:
            self._lock.wait_for(lambda: self._snaps[key] or self._closed, timeout or self.timeout)
            return self._snaps[key].popleft() if self._snaps[key] else None

    def unsnapshot(self, sid):
        return self._ok(self.request({"call": "unsnapshot", "args": {"id": sid}}))

    def subscribe(self, events, filter=None):
        """Event lines of these names (a filter {key: value or [values]} on their data). Returns the sub's id."""
        if self.check:
            known = self.describe().get("events", {})
            for e in events:
                if e not in known:
                    raise ApiError("unknown", e)
        args = {"events": list(events)}
        if filter:
            args["filter"] = filter
        r = self.request({"call": "sub", "args": args})
        self._ok(r)
        return r["id"]

    def next_event(self, timeout=None):
        with self._lock:
            self._lock.wait_for(lambda: self._events or self._closed, timeout or self.timeout)
            return self._events.popleft() if self._events else None

    def unsubscribe(self, sub_id):
        return self._ok(self.request({"call": "unsub", "args": {"id": sub_id}}))

    @property
    def closed(self):
        return self._closed

    def close(self):
        self._closed = True
        try:
            self.t.close()
        finally:
            with self._lock:
                self._lock.notify_all()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()


# ---- the starter side

def make_tokens(grants=("read", "control"), online=False):
    """One random token per grant level (43 characters of [A-Za-z0-9_-]). An online start never gets a test token
    (the game would drop it anyway, §2.2)."""
    out = {}
    for g in grants:
        if g not in LEVELS:
            raise ValueError("unknown grant level %r" % g)
        if g == "test" and online:
            continue
        out[g] = secrets.token_urlsafe(32)
    if not out:
        raise ValueError("no grant level")
    return out


def start_with_tokens(cmd, env=None, grants=("read", "control"), online=False, start=None, **kw):
    """Starts the game with this start's tokens on an inherited anonymous pipe: (process, tokens). Only that pipe's
    read handle is inherited (STARTUPINFO handle_list; off Windows pass_fds) and only its NUMBER goes into the environment (HOD_API_TOKEN_PIPE);
    the tokens are written into the pipe after the start and the starter's end is closed, so the game reads them once
    at boot. start: the function that starts the process (default subprocess.Popen; tools/hodlib/procs.start_detached
    for the Mod Loader). env must carry HOD_LAUNCH_ID (the hello's id) for the pipe to be served."""
    tokens = make_tokens(grants, online)
    env = dict(os.environ if env is None else env)
    if not env.get("HOD_LAUNCH_ID"):
        raise ValueError("env has no HOD_LAUNCH_ID: the game would serve no API pipe")
    r, w = os.pipe()
    try:
        if os.name == "nt":
            import msvcrt
            hr = msvcrt.get_osfhandle(r)
            os.set_handle_inheritable(hr, True)
            si = kw.pop("startupinfo", None) or subprocess.STARTUPINFO()
            if os.environ.get("HOD_START_NOACTIVATE") == "1":
                si.dwFlags |= subprocess.STARTF_USESHOWWINDOW
                si.wShowWindow = 4   # SW_SHOWNOACTIVATE (as procs.start_detached does)
            si.lpAttributeList = dict(si.lpAttributeList or {}, handle_list=[hr])
            kw["startupinfo"] = si
            if start is None:
                kw["close_fds"] = True
        else:
            hr = r
            kw["pass_fds"] = tuple(kw.get("pass_fds", ())) + (r,)
        env[TOKEN_ENV] = str(hr)
        proc = (start or subprocess.Popen)(cmd, env=env, **kw)
    except BaseException:
        os.close(r)
        os.close(w)
        raise
    os.close(r)
    try:
        os.write(w, (json.dumps(tokens) + "\n").encode("ascii"))
    finally:
        os.close(w)   # (the game reads to the end: closed now, so its boot never waits)
    return proc, tokens


def write_access(path, instance, launch_id, tokens, levels=("read",), addr=None):
    """One client's access file: the instance, launch id and only the tokens of `levels`. addr: address()'s answer for
    the game's environment; a socket's path is written too, so the client needs no environment of its own. Same-user only (§2.2 threat
    model): put it in that client's own run folder and delete it after the run."""
    keep = {k: v for k, v in tokens.items() if k in levels}
    if not keep:
        raise ValueError("none of %s in this start's tokens" % (levels,))
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    a = {"instance": int(instance or 1), "launch_id": launch_id, "tokens": keep}
    if addr and addr[0] == "socket":
        a["socket"] = addr[1]
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with open(fd, "w", encoding="utf-8") as f:
        json.dump(a, f)
    return path


def read_access(path):
    with open(path, encoding="utf-8") as f:
        a = json.load(f)
    if not isinstance(a, dict) or not a.get("launch_id") or not isinstance(a.get("tokens"), dict) or not a["tokens"]:
        raise ValueError("%s is not an API access file" % path)
    return a


# ---- a phone's debug build, over adb. The game there has no starter to inherit a pipe from: it reads its tokens and
# launch id from a file in its own folder (HOD_API_TOKEN_FILE, set by the Android app to PHONE_FILE) and deletes it.
# Only `run-as` can put one there, and Android allows that for debuggable builds only.

PHONE_FILE = "files/openhod_api_access.json"


def hand_tokens_to_phone(package, launch_id, tokens, instance=1, adb=("adb",), run=subprocess.run):
    """Writes the tokens into the app's own folder, before it starts. They go through adb's input, never a command
    line. adb: the adb command with its options (["adb", "-s", serial])."""
    if not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]*(\.[A-Za-z][A-Za-z0-9_]*)+", package or ""):
        raise ValueError("not an Android package name: %r" % (package,))
    text = json.dumps({"instance": int(instance or 1), "launch_id": launch_id, "tokens": dict(tokens)})
    cmd = "run-as %s sh -c 'umask 077; mkdir -p files; rm -f %s; cat > %s'" % (package, PHONE_FILE, PHONE_FILE)
    r = run(list(adb) + ["shell", cmd], input=text.encode("ascii"), stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    if r.returncode != 0:
        raise OSError("adb could not hand over the tokens: %s" % (r.stdout or b"").decode("utf-8", "replace").strip())


class _ForwardTransport(SocketTransport):
    """A phone's socket through `adb forward`, which is taken away with it."""

    def __init__(self, sock, forget):
        super().__init__(sock)
        self.forget = forget

    def close(self):
        super().close()
        forget, self.forget = self.forget, None
        if forget:
            forget()


def connect_phone(launch_id, token, client="hodtools", instance=1, adb=("adb",), timeout=30.0, run=subprocess.run, **kw):
    """A Client to the game on a phone: adb forwards a free local port to its abstract socket. Waits for the game to
    serve it (adb takes the connection either way, and closes it while nobody serves)."""
    adb = list(adb)
    t0 = time.time()
    while True:
        r = run(adb + ["forward", "tcp:0", "localabstract:openhod-api-%d" % max(int(instance or 1), 1)],
                stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        out = (r.stdout or b"").decode("utf-8", "replace").strip()
        if r.returncode != 0 or not out.isdigit():
            raise ConnectionError("adb forward: %s" % out)

        def forget(port=out):
            run(adb + ["forward", "--remove", "tcp:" + port], stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        try:
            s = socket.create_connection(("127.0.0.1", int(out)), timeout=5)
        except OSError:
            forget()
            raise
        s.settimeout(None)
        try:
            return Client(_ForwardTransport(s, forget), launch_id, token, client, **kw)   # (closes it when it fails)
        except Closed as e:
            if "(closed)" not in str(e) or time.time() - t0 > timeout:
                raise
        time.sleep(0.5)


# ---- commands (T-recomp-fork-api-commands, OPENHOD_GAME_API.md §4.4): thin helpers over Client.call. The game checks
# everything again at its drain point; test commands need the test grant and are refused in an online group.

BUTTONS = ("up", "down", "left", "right", "start", "back", "ls", "rs", "lb", "rb", "lt", "rt", "a", "b", "x", "y")
LOCAL = "@local"   # (an "h" argument the helpers and the `call` CLI replace with this machine's first player)


def local_player(client):
    """This machine's first player's handle in the stage (players(): local true), or None."""
    for p in client.call("players") or []:
        if p.get("local"):
            return p.get("h")
    return None


def _resolve(client, args):
    if isinstance(args, dict) and args.get("h") == LOCAL:
        h = local_player(client)
        if not h:
            raise ApiError("bad target", "no local player in the stage")
        args = dict(args, h=h)
    return args


def heal(client, hp, h=LOCAL):
    """player.heal: the game's recovery on this machine's player (control grant)."""
    return client.call("player.heal", _resolve(client, {"h": h, "hp": hp}))


def set_time(client, elapsed, limit=None):
    """stage.set_time (test grant): the stage clock's elapsed (and limit) seconds."""
    args = {"elapsed": elapsed}
    if limit is not None:
        args["limit"] = limit
    return client.call("stage.set_time", args)


def members(client):
    """online.members (read): the online group's members [{id, xuid, local, host, seat, h, character, character_uuid}]; [] offline."""
    return client.call("online.members") or []


def inject(client, buttons, ticks, seat=0, suppress=False):
    """input.inject / input.suppress (test grant): button names (BUTTONS) held or masked for `ticks` frames."""
    names = [buttons] if isinstance(buttons, str) else list(buttons)
    bad = [b for b in names if str(b).lower() not in BUTTONS]
    if bad:
        raise ApiError("bad args", "unknown button(s) %s (%s)" % (bad, " ".join(BUTTONS)))
    return client.call("input.suppress" if suppress else "input.inject",
                       {"seat": int(seat), "buttons": [str(b).lower() for b in names], "ticks": int(ticks)})


# ---- CLI: a snapshot watcher for Game-sense kits

WATCH_WANT = ["game.scene", "stage.current", "players"]


def watch(client, seconds, every=30, want=None):
    """A snapshot of `want` every `every` frames for `seconds`: counts per read (ok / each error), in-stage frames,
    frames with players, the first and last frame, dropped frames. The report Game-sense kits check."""
    want = list(want or WATCH_WANT)
    rep = {"want": want, "every": every, "lines": 0, "ok": {w: 0 for w in want}, "errors": {}, "in_stage": 0,
           "stage_ok": 0, "players_seen": 0, "first_frame": None, "last_frame": None, "dropped": 0,
           "hello": client.hello, "schema_functions": len(client.describe().get("functions", {}))}
    sid = client.snapshot(want, every)
    t_end = time.time() + seconds
    while time.time() < t_end and not client.closed:
        s = client.next_snapshot(sid, timeout=min(1.0, max(0.05, t_end - time.time())))
        if not s:
            continue
        rep["lines"] += 1
        rep["dropped"] += int(s.get("dropped") or 0)
        rep["first_frame"] = s.get("frame") if rep["first_frame"] is None else rep["first_frame"]
        rep["last_frame"] = s.get("frame")
        data = s.get("data") or {}
        for w in want:
            r = data.get(w) or {}
            if "ok" in r:
                rep["ok"][w] += 1
            else:
                key = "%s: %s" % (w, r.get("error", "missing"))
                rep["errors"][key] = rep["errors"].get(key, 0) + 1
        scene = (data.get("game.scene") or {}).get("ok") or {}
        if scene.get("in_stage"):
            rep["in_stage"] += 1
            if "ok" in (data.get("stage.current") or {}):
                rep["stage_ok"] += 1
            if (data.get("players") or {}).get("ok"):
                rep["players_seen"] += 1
    if not client.closed:
        try:
            client.unsnapshot(sid)
        except (ApiError, TimeoutError, ConnectionError):
            pass
    rep["closed_early"] = client.closed
    return rep


def _cli_call(a, connect=None):
    """The `call` CLI: {"ok": value} or {"error": e, "detail": d, "need": n} on one line; rc 0 only for ok."""
    try:
        args = json.loads(a.args) if a.args else None
        if args is not None and not isinstance(args, dict):
            raise ValueError("args must be a JSON object")
        connect = connect or (lambda: Client.from_access(a.access, client="openhodapi-call", timeout=a.connect_timeout,
                                                         level=a.level))
        with connect() as c:
            out = {"ok": c.call(a.name, _resolve(c, args))}
    except ApiError as e:
        out = {"error": e.error, "detail": e.detail, "need": e.need}
    except (ConnectionError, TimeoutError, OSError, ValueError) as e:
        out = {"error": type(e).__name__, "detail": str(e)}
    print(json.dumps(out))
    return 0 if "ok" in out else 1


def _main(argv):
    import argparse
    ap = argparse.ArgumentParser(prog="openhodapi.py", description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    w = sub.add_parser("watch", help="snapshot game.scene / stage.current / players for N seconds, write a report")
    w.add_argument("--access", required=True, help="the access file (write_access) of this start")
    w.add_argument("--seconds", type=float, default=60)
    w.add_argument("--every", type=int, default=30)
    w.add_argument("--want", default=",".join(WATCH_WANT))
    w.add_argument("--out", required=True, help="the report JSON")
    w.add_argument("--connect-timeout", type=float, default=60)
    w.add_argument("--detach", action="store_true", help="run in the background and return at once")
    k = sub.add_parser("call", help="one call (a command too): prints its reply as one JSON line; \"h\": \"@local\" "
                                    "is this machine's first player")
    k.add_argument("--access", required=True, help="the access file (write_access) of this start")
    k.add_argument("--level", choices=LEVELS, help="the token to use (default: the highest the file holds)")
    k.add_argument("--connect-timeout", type=float, default=30)
    k.add_argument("name")
    k.add_argument("args", nargs="?", default=None, help="the arguments as a JSON object")
    r = sub.add_parser("wait", help="wait for a watch report and print it as one JSON line")
    r.add_argument("--report", required=True)
    r.add_argument("--timeout", type=float, default=120)
    a = ap.parse_args(argv)
    if a.cmd == "call":
        return _cli_call(a)
    if a.cmd == "watch":
        if a.detach:
            args = [sys.executable, "-I", os.path.abspath(__file__)] + [x for x in argv if x != "--detach"]
            try:
                os.remove(a.out)
            except OSError:
                pass
            subprocess.Popen(args, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                             creationflags=0x00000008 if os.name == "nt" else 0, close_fds=True)
            print(json.dumps({"watch": "started", "out": a.out}))
            return 0
        rep = {"error": None}
        try:
            with Client.from_access(a.access, client="openhodapi-watch", timeout=a.connect_timeout) as c:
                rep = watch(c, a.seconds, a.every, [x for x in a.want.split(",") if x])
                rep["error"] = None
        except (ApiError, ConnectionError, TimeoutError, OSError, ValueError) as e:
            rep = {"error": "%s: %s" % (type(e).__name__, e)}
        tmp = a.out + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(rep, f)
        os.replace(tmp, a.out)
        print(json.dumps(rep))
        return 0 if not rep.get("error") else 1
    t0 = time.time()
    while time.time() - t0 < a.timeout:
        if os.path.isfile(a.report):
            with open(a.report, encoding="utf-8") as f:
                rep = json.load(f)
            print(json.dumps(rep))
            return 0 if not rep.get("error") else 1
        time.sleep(0.5)
    print(json.dumps({"error": "no report %s within %.0f s" % (a.report, a.timeout)}))
    return 1


if __name__ == "__main__":
    sys.exit(_main(sys.argv[1:]))
