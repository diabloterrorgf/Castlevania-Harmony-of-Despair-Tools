"""Game-sense's software pads: the pads of OpenHoD test games without a virtual controller
(docs/research/HODSENSE_SOFTWARE_PAD.md, T-hodsense-software-pad). No driver, no package, no XInput slot, no window focus.

usage: softpad.py --feed ADDRESS [--ports P1,P2,...] [--pads N]
ADDRESS (new_address()): the stream the games read their pads from; a game gets it in the environment variable
HOD_SOFT_PAD at its start. It says which instance it is (HOD_INSTANCE, 1 without one). Port k (default: one, 47615) moves
the pads of instance k; with a single port every game gets that port's pads. --pads: how many each game has in at the start
(default 1; 0: starts without a controller).

Lines on a port (paddaemon.py's, so clients need no change); each answers one line, "ok" once the games have the state:
  set A,R | reset | ls X Y | rs X Y | rsy F   the whole pad: what is not named is let go. Sticks -1..1, right and up positive.
                                              LSU: the left stick full up
  raw A,R LX LY RX RY LT RT                   everything at once ("-" for no button; triggers 0..1)
  pad K LINE                                  one of these for pad K (without it: pad 1)
  plug K | unplug K                           pad K goes in / out (1 up; no highest one here)
  start N                                     as at the server's start: pads 1..N in, nothing held, no other pad
  pads | games | soft | lines                 what is in ("pads 1 2"); the pids that read this port's pads ("games 123");
                                              "soft ADDRESS"; "lines ..." (what this server knows)
  quit                                        every pad out, the server ends
A connection that ends lets go what it holds, never another's."""
import collections
import json
import os
import re
import secrets
import socket
import sys
import threading
import time

ENV = "HOD_SOFT_PAD"
PORT = 47615
ACK_WAIT = 0.5       # (s: a line's answer waits for the games at most this long)
BITS = {"U": 0x1, "D": 0x2, "L": 0x4, "R": 0x8, "START": 0x10, "BACK": 0x20, "LS": 0x40, "RS": 0x80, "LB": 0x100, "RB": 0x200,
        "A": 0x1000, "B": 0x2000, "X": 0x4000, "Y": 0x8000}
OUT_OF_PADS = ("plug", "unplug")
KNOWN = "lines ls rs raw pad plug unplug start pads games soft"


def new_address():
    """An address nobody can guess, for one run's server and its games."""
    name = "openhod-pad-" + secrets.token_hex(16)
    if os.name == "nt":
        return "pipe:\\\\.\\pipe\\" + name
    import tempfile
    return "socket:" + os.path.join(tempfile.mkdtemp(prefix="openhod-pad-"), "s")   # (a folder of this user alone)


def exe_reads(exe):
    """Whether this game build has the driver (True / False), None when there is no such file to look into."""
    import mmap
    try:
        with open(exe, "rb") as f, mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ) as m:
            return m.find(ENV.encode()) >= 0
    except (OSError, ValueError):
        return None


def _axis(text):
    v = float(text)
    if not -1.0 <= v <= 1.0:
        raise ValueError("a stick goes from -1 to 1, not %s" % text)
    return int(round(v * 32767))


def _buttons(text):
    s = {}
    for b in text.split(","):
        if b in BITS:
            s["b"] = s.get("b", 0) | BITS[b]
        elif b in ("LT", "RT"):
            s[b.lower()] = 255
        elif b == "LSU":     # (Julius's whip swing needs the stick, not the d-pad)
            s["ly"] = 32767
        elif b not in ("", "-"):
            raise ValueError("unknown button %s" % b)
    return s


def state_of(w):
    """One state line's words -> the pad's whole state ({} at rest); None: not a state line. ValueError: a wrong one."""
    n = {"reset": 1, "rsy": 2, "ls": 3, "rs": 3, "raw": 8}.get(w[0])
    if w[0] == "set":
        return _buttons(w[1]) if len(w) > 1 else {}
    if n is None:
        return None
    if len(w) != n:
        raise ValueError("%s takes %d values" % (w[0], n - 1))
    if w[0] == "rsy":
        return {"ry": _axis(w[1])}
    if w[0] in ("ls", "rs"):
        return {w[0][0] + "x": _axis(w[1]), w[0][0] + "y": _axis(w[2])}
    if w[0] == "raw":
        s = _buttons(w[1])
        s.update(zip(("lx", "ly", "rx", "ry"), map(_axis, w[2:6])))
        for key, t in zip(("lt", "rt"), map(float, w[6:8])):
            if not 0.0 <= t <= 1.0:
                raise ValueError("a trigger goes from 0 to 1")
            s[key] = max(s.get(key, 0), int(round(t * 255)))
        return s
    return {}


def line_error(text):
    """Why softpad.py would refuse this line of a kit's (`pad_line` step), or None."""
    w = str(text).split()
    try:
        if w and w[0] == "pad" or w and w[0] in OUT_OF_PADS:
            if int(w[1]) < 1 or (w[0] == "pad") != (len(w) > 2):
                raise ValueError("pads count from 1; pad K LINE, plug K, unplug K")
            w = w[2:] if w[0] == "pad" else ["reset"]
        if not w or w[0] not in ("pads", "games") and state_of(w) is None:
            raise ValueError("unknown line")
    except (ValueError, IndexError) as e:
        return "%r: %s" % (text, e)
    return None


class PipeEnd:
    """One game's end of the named pipe. One thread uses it: it writes a line, then reads the answer."""

    def __init__(self, handle):
        self.h, self.buf = handle, b""

    def write(self, data):
        import _winapi
        while data:
            data = data[_winapi.WriteFile(self.h, data)[0]:]

    def line(self):
        import _winapi
        while b"\n" not in self.buf:
            self.buf += _winapi.ReadFile(self.h, 4096)[0]
        line, _, self.buf = self.buf.partition(b"\n")
        return line

    def check(self):
        """OSError when the game is gone."""
        import _winapi
        _winapi.PeekNamedPipe(self.h)

    def close(self):
        import _winapi
        _winapi.CloseHandle(self.h)


class SocketEnd:
    def __init__(self, s):
        self.s, self.f = s, s.makefile("rb")

    def write(self, data):
        self.s.sendall(data)

    def line(self):
        line = self.f.readline()
        if not line.endswith(b"\n"):
            raise OSError("closed")
        return line

    def check(self):
        self.s.setblocking(False)
        try:
            if self.s.recv(1, socket.MSG_PEEK) == b"":
                raise OSError("closed")
        except BlockingIOError:
            pass
        finally:
            self.s.setblocking(True)

    def close(self):
        self.f.close()
        self.s.close()


class Game:
    """One connected game: the lines it has not taken yet (each is sent: a short tap is never skipped)."""

    def __init__(self, instance, pid):
        self.instance, self.pid, self.lines, self.acked, self.gone = instance, pid, collections.deque(), 0, False


class Server:
    """The pads of `games` instances (1..games) and the games that read them."""

    def __init__(self, address, games=1, pads=1, log=print):
        self.address, self.n, self.log = address, games, log
        self.cv = threading.Condition()
        self.pads = {k: {i: {} for i in range(1, pads + 1)} for k in range(1, games + 1)}
        self.holder = {}        # ((instance, pad) -> the connection that holds something there)
        self.seq, self.games, self.ending = 0, [], False
        self._open()
        threading.Thread(target=self._accept, daemon=True).start()

    # -- the games' stream
    def _pipe(self, first=False):
        import _winapi
        name = self.address.partition(":")[2]
        reject_remote, first_instance = 0x8, 0x80000
        return _winapi.CreateNamedPipe(name, _winapi.PIPE_ACCESS_DUPLEX | (first_instance if first else 0), reject_remote,
                                       _winapi.PIPE_UNLIMITED_INSTANCES, 65536, 65536, 0, 0)

    def _open(self):
        kind, _, name = self.address.partition(":")
        if kind == "pipe":
            self.next = self._pipe(first=True)
        else:
            self.srv = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            self.srv.bind(name)
            os.chmod(name, 0o600)
            self.srv.listen(8)

    def _take(self):
        if not self.address.startswith("pipe:"):
            return SocketEnd(self.srv.accept()[0])
        import _winapi
        h = self.next
        try:
            _winapi.ConnectNamedPipe(h, False)
        except OSError as e:
            if e.winerror != 535:   # (ERROR_PIPE_CONNECTED: the game was there first)
                _winapi.CloseHandle(h)
                self.next = self._pipe()
                raise
        self.next = self._pipe()
        return PipeEnd(h)

    def _accept(self):
        while not self.ending:
            try:
                end = self._take()
            except OSError as e:
                if self.ending:
                    return
                self.log("a game's connection failed: %s" % e)
                time.sleep(0.05)
                continue
            threading.Thread(target=self._serve, args=(end,), daemon=True).start()

    def _state_line(self, k):
        """(under cv) The next line for instance k's games, every pad's whole state."""
        self.seq += 1
        return self.seq, (json.dumps({"seq": self.seq, "pads": [dict(s, id=i) for i, s in sorted(self.pads[k].items())]},
                                     separators=(",", ":")) + "\n").encode()

    def _serve(self, end):
        g = None
        try:
            hello = json.loads(end.line())
            k = 1 if self.n == 1 else int(hello["instance"])   # (one port: a run beside another numbers its game 12, 13)
            if hello.get("softpad") != 1:
                raise ValueError("no game: %r" % hello)
            if k not in self.pads:   # (told so once and kept: it would come back at once)
                self.log("a game that says %r gets no pads (instances 1-%d)" % (hello, self.n))
                end.write(b'{"seq":0,"pads":[]}\n')
                end.line()
                while not self.ending:
                    end.check()
                    time.sleep(0.25)
                return
            g = Game(k, hello.get("pid"))
            with self.cv:
                g.lines.append(self._state_line(k))
                self.games.append(g)
            self.log("game pid %s reads instance %d's pads" % (g.pid, k))
            while not self.ending:
                with self.cv:
                    if not g.lines:
                        self.cv.wait(0.25)
                    seq, line = g.lines.popleft() if g.lines else (0, None)
                if line is None:
                    end.check()
                    continue
                end.write(line)
                ack = json.loads(end.line()).get("ack")
                if ack != seq:
                    raise ValueError("the game answered %r to line %d" % (ack, seq))
                with self.cv:
                    g.acked = seq
                    self.cv.notify_all()
        except (OSError, ValueError, KeyError, TypeError, AttributeError) as e:
            if g and not self.ending:
                self.log("game pid %s is gone (%s)" % (g.pid, e))
        finally:
            with self.cv:
                if g:
                    g.gone = True
                    self.games.remove(g)
                    self.cv.notify_all()
            try:
                end.close()
            except OSError:
                pass

    # -- the pads
    def _tell(self, k):
        """(under cv) Instance k's games get its pads as they are now; returns once they have them, after ACK_WAIT at
        most; at once without a game."""
        seq, line = self._state_line(k)
        mine = [g for g in self.games if g.instance == k]
        for g in mine:
            g.lines.append((seq, line))
        self.cv.notify_all()
        return self.cv.wait_for(lambda: all(g.gone or g.acked >= seq for g in mine), ACK_WAIT)

    def change(self, k, pad, state, holder=None):
        """Pad `pad` of instance k has this whole state now (None: unplugged)."""
        with self.cv:
            if state is None:
                self.pads[k].pop(pad, None)
            else:
                self.pads[k][pad] = state
            self.holder[(k, pad)] = holder if state else None
            return self._tell(k)

    def plugged(self, k, n):
        """Instance k has pads 1..n in and nothing held, whatever was before."""
        with self.cv:
            self.pads[k] = {i: {} for i in range(1, n + 1)}
            for key in [key for key in self.holder if key[0] == k]:
                del self.holder[key]
            return self._tell(k)

    def release(self, holder):
        """A client is gone: what it holds is let go."""
        with self.cv:
            held = [key for key, c in self.holder.items() if c is holder]
        for k, pad in held:
            with self.cv:
                if self.holder.get((k, pad)) is holder and pad in self.pads[k]:
                    self.change(k, pad, {})

    def do(self, k, text, holder=None):
        """One client line for instance k -> the answer."""
        w = text.split()
        if w[0] == "lines":
            return KNOWN
        if w[0] == "soft":
            return "soft " + self.address
        if w[0] == "pads":
            return " ".join(["pads"] + [str(i) for i in sorted(self.pads[k])])
        if w[0] == "games":
            return " ".join(["games"] + [str(g.pid) for g in list(self.games) if g.instance == k])
        try:
            pad = 1
            if w[0] == "start":
                n = int(w[1])
                if n < 0:
                    raise ValueError("no pads: 0")
                self.plugged(k, n)
                return "ok"
            if w[0] == "pad":
                pad, w = int(w[1]), w[2:]
            elif w[0] in OUT_OF_PADS:
                pad, w = int(w[1]), w[:1]
            if pad < 1 or not w:
                raise ValueError("pads count from 1")
            with self.cv:   # (looked at and changed in one go)
                there = pad in self.pads[k]
                if w[0] == "plug":
                    if there:
                        return "ok"
                    state = {}
                elif w[0] == "unplug":
                    state = None
                else:
                    state = state_of(w)
                    if state is None:
                        raise ValueError("unknown line")
                    if not there:
                        return "ok" if not state else "error pad %d is not plugged in" % pad
                self.change(k, pad, state, holder)
        except (ValueError, IndexError) as e:
            return "error %s: %s" % (text, e)
        return "ok"

    def close(self):
        """Every pad out; the games keep running without one."""
        for k in self.pads:
            self.plugged(k, 0)
        self.ending = True
        with self.cv:
            self.cv.notify_all()


def serve_port(server, k, srv, stop):
    """Clients' lines on one listening socket, a thread each."""
    def client(c):
        try:
            f = c.makefile("rw", encoding="utf-8", newline="\n")
            for line in f:
                if not line.strip():
                    continue
                if re.match(r"(GET|POST|PUT|HEAD|OPTIONS) ", line):   # (a web page, not Game-sense)
                    break
                if line.split()[0] == "quit":
                    stop.set()
                    break
                f.write(server.do(k, line.strip(), c) + "\n")
                f.flush()
        except (OSError, ValueError) as e:      # (a client gone mid-line: that connection ends, the server stays)
            print("connection ended: %s" % e, flush=True)
        finally:
            server.release(c)
            try:
                c.close()
            except OSError:
                pass

    while not stop.is_set():
        try:
            c, _ = srv.accept()
        except OSError:
            return
        threading.Thread(target=client, args=(c,), daemon=True).start()


def main(argv):
    import argparse
    ap = argparse.ArgumentParser(description="Game-sense's software pads (docs/research/HODSENSE_SOFTWARE_PAD.md)")
    ap.add_argument("--feed", required=True)
    ap.add_argument("--ports", default=str(PORT))
    ap.add_argument("--pads", type=int, default=1)
    a = ap.parse_args(argv)
    if not re.fullmatch(r"pipe:\\\\\.\\pipe\\openhod-pad-[0-9A-Za-z_-]+|socket:.+", a.feed):
        ap.error("--feed is not a pad stream's address (softpad.new_address())")
    ports, stop, socks = [int(x) for x in a.ports.split(",")], threading.Event(), []
    for p in ports:
        s = socket.socket()
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):   # (Windows: never two servers on one port)
            s.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        else:
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        s.bind(("127.0.0.1", p))
        s.listen(8)
        socks.append(s)
    server = Server(a.feed, len(ports), a.pads, lambda t: print(t, flush=True))
    for k, s in enumerate(socks, 1):
        threading.Thread(target=serve_port, args=(server, k, s, stop), daemon=True).start()
    print("software pads up: %d game(s), %d pad(s) each, port(s) %s" % (len(ports), a.pads, a.ports), flush=True)
    while not stop.wait(1.0):   # (short waits: Ctrl+C reaches a waiting main thread on Windows)
        pass
    server.close()
    print("software pads gone", flush=True)
    sys.stdout.flush()
    os._exit(0)   # (threads still wait in the system for a next game or client)


if __name__ == "__main__":
    main(sys.argv[1:])
