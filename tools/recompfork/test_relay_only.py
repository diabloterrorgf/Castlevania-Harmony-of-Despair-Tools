"""GameNetworkingSockets' "relay only" gives no player's address away (patches/gns-relay-only.patch, our own notes 3.1).

  py -3 -I tools/recompfork/test_relay_only.py [--no-proof] [--jobs N]     on Windows

Two copies of the library's own test program (tests/test_p2p) play two players on the library's mock network: only addresses
127.0.x.x are used, so Windows asks nothing about its firewall and no server on the internet is needed. This script is the relay
and the room server between them. It reads every message that a relay-only player ("hidden") sends:
  - the messages through the room server, and every packet through the relay: none may hold an address of that player, as text or
    as bytes, or a number made from one (the "foundation" of a candidate: the same whatever address the player has);
  - where its packets go: to the relay only, also when the other player names addresses of their own, on the internet and in the
    same home network;
  - a request that comes straight to its own port, with the right password, gets no answer.
Then the same with the library as it comes, without the patch: each of these has to be found there, or the test itself is broken.

The library is built from recomps/hodfork/gns in recomps/hodfork/gns-relay-test (git-ignored; relay client on). The players' build
(build_gns.py) keeps it off."""
import argparse
import binascii
import hashlib
import hmac
import importlib.util
import os
import re
import shutil
import socket
import struct
import subprocess
import sys
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.dirname(HERE)]
import build_gns  # noqa: E402
import fork_env as fe  # noqa: E402

# (a worktree of HoD Tools beside the fork's folders uses the main checkout's library, compiler and Python packages)
if os.path.basename(os.path.dirname(fe.ROOT)) == "hodfork" and not os.path.isdir(os.path.join(fe.FORK, "gns")):
    fe.FORK = os.path.dirname(fe.ROOT)
    MAIN = os.path.dirname(os.path.dirname(fe.FORK))
    fe.LLVM = os.path.join(MAIN, "toolchain", os.path.basename(os.path.dirname(fe.LLVM)), "bin")

# The copies of the library that get built, and the patches each one lacks.
WITHOUT = {"patched": (), "plain": ("gns-relay-only.patch", "gns-relay-renew.patch"), "norenew": ("gns-relay-renew.patch",)}
RELAY_IP, RELAY_PORT = "127.0.100.1", 3488
USER, PASSWORD = "testuser", "testpass"
RELAY_ONLY, EVERYTHING = "1", "2147483647"   # k_nSteamNetworkingConfig_P2P_Transport_ICE_Enable_Relay, _All
MAGIC = 0x2112A442


# ---- the library's test program, with and without the patch

def build(kind, jobs, change=None):
    """change: (text for the stamp, function(source folder)) for a copy of another test's own."""
    top = os.path.join(fe.FORK, "gns-relay-test", kind)
    src, out = os.path.join(top, "src"), os.path.join(top, "build")
    env = fe.build_env()
    git = fe.which("git", env)
    original = os.path.join(fe.FORK, "gns")
    patches = [os.path.join(HERE, "patches", p) for p in sorted(os.listdir(os.path.join(HERE, "patches"))) if p.startswith("gns-")]
    patches = [p for p in patches if os.path.basename(p) not in WITHOUT.get(kind, ())]
    stamp = subprocess.run([git, "-C", original, "rev-parse", "HEAD"], capture_output=True, text=True, check=True).stdout
    for p in patches:
        with open(p, "rb") as f:
            stamp += "%s %s\n" % (os.path.basename(p), hashlib.sha256(f.read()).hexdigest())
    stamp += "changed: %s\n" % change[0] if change else ""
    # (worktrees share this folder, each with its own path to the compiler: CMake drops its other settings when that changes)
    stamp += "built from %s with %s\n" % (fe.FORK, fe.which("clang", env))
    stamp_file = os.path.join(top, "stamp.txt")
    old = open(stamp_file, encoding="utf-8").read() if os.path.isfile(stamp_file) else ""
    if old != stamp:
        if os.path.isdir(top):   # (this test's own folder; git's files are read-only)
            shutil.rmtree(top, onexc=lambda f, p, e: (os.chmod(p, 0o700), f(p)))
        os.makedirs(top)
        subprocess.run([git, "clone", "-q", "--local", "--no-hardlinks", original, src], check=True, capture_output=True)
        for p in patches:
            subprocess.run([git, "-C", src, "apply", p], check=True)
        if change:
            change[1](src)
        with open(stamp_file, "w", encoding="utf-8", newline="\n") as f:
            f.write(stamp)
    ready = os.path.join(fe.FORK, "gns-out", fe.GNS_DIRS["windows-x64"])   # (protobuf comes from the players' build)
    configure = [c for c in build_gns.plan("windows-x64", ready, os.path.join(top, "unused"), "", host="windows-x64")
                 if "-S" in c and c[c.index("-S") + 1] == original][0]
    configure = [x for x in configure if not x.startswith(("-DENABLE_ICE", "-DBUILD_TESTS", "-DCMAKE_INSTALL_PREFIX"))]
    configure[configure.index("-S") + 1] = src
    configure[configure.index("-B") + 1] = out
    configure += ["-DENABLE_ICE=ON", "-DBUILD_TESTS=ON"]
    fe.run(configure, env)
    fe.run(["cmake", "--build", out, "--target", "test_p2p", "--parallel", str(jobs)], env)
    return os.path.join(out, "bin", "test_p2p.exe"), os.path.join(src, "tests", "stun_server.py")


# ---- the relay (the library's own test server) and the room server; both write down what passes

class Relay:
    def __init__(self, script):
        spec = importlib.util.spec_from_file_location("stun_server", script)
        self.mod = m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
        m.print = lambda *a, **k: None
        m._g_turn_realm, m._g_turn_nonce = "test", os.urandom(16).hex()
        m._g_turn_hmac_key = hashlib.md5(("%s:test:%s" % (USER, PASSWORD)).encode()).digest()
        self.packets = []   # (the player's address, as the relay sees it; what it sends to the other player)
        send = m._handle_send_indication

        def note(data, addr):
            payload = m._get_attr(m._parse_attrs(data), m.ATTR_DATA)
            if payload is not None:
                self.packets.append((addr[0], bytes(payload)))
            send(data, addr)
        m._handle_send_indication = note
        threading.Thread(target=m.run, args=(RELAY_IP, None, RELAY_PORT), daemon=True).start()


class RoomServer:
    """examples/trivial_signaling_server.py's lines ("<to> <hex>"), on 127.0.0.1 only."""
    delay = 0   # seconds each message takes (test_relay_rebuild.py)

    def __init__(self):
        self.signals, self.clients, self.lock = [], {}, threading.Lock()   # signals: (from, bytes)
        self.sock = socket.create_server(("127.0.0.1", 0))
        self.port = self.sock.getsockname()[1]
        threading.Thread(target=self._accept, daemon=True).start()

    def _accept(self):
        while True:
            try:
                conn, _ = self.sock.accept()
            except OSError:
                return
            threading.Thread(target=self._serve, args=(conn,), daemon=True).start()

    def _late(self, other, line):
        with self.lock:
            try:
                other.sendall(line)
            except OSError:
                pass

    def _serve(self, conn):
        try:
            lines = conn.makefile("rb")
            me = lines.readline().strip().decode()
            with self.lock:
                self.clients[me] = conn
            for line in lines:
                to, _, payload = line.decode().strip().partition(" ")
                with self.lock:
                    self.signals.append((me, bytes.fromhex(payload)))
                    other = self.clients.get(to)
                    if other and self.delay:
                        threading.Timer(self.delay, self._late, (other, ("%s %s\n" % (me, payload)).encode())).start()
                    elif other:
                        other.sendall(("%s %s\n" % (me, payload)).encode())
        except OSError:
            pass


# ---- reading a message of the room server (protobuf: CMsgSteamNetworkingP2PRendezvous)

def fields(b):
    out, i = [], 0

    def varint():
        nonlocal i
        v = shift = 0
        while True:
            v |= (b[i] & 127) << shift
            shift += 7
            i += 1
            if not b[i - 1] & 128:
                return v
    while i < len(b):
        key = varint()
        kind = key & 7
        if kind == 0:
            v = varint()
        elif kind == 2:
            n = varint()
            v = b[i:i + n]
            i += n
        else:
            n = 4 if kind == 5 else 8
            v = int.from_bytes(b[i:i + n], "little")
            i += n
        out.append((key >> 3, v))
    return out


def ice_parts(signals):
    """(candidates, password, connection id) that a player's messages hold."""
    cands, password, conn = [], None, None
    for s in signals:
        for n, v in fields(s):
            if n == 9:
                conn = v
            if n != 13:   # reliable_messages
                continue
            for n1, ice in fields(v):
                for n2, part in fields(ice) if n1 == 1 else ():
                    for n3, text in fields(part):
                        if n2 == 1 and n3 == 3 and text.decode() not in cands:
                            cands.append(text.decode())
                        if n2 == 2 and n3 == 1:
                            password = text.decode()
    return cands, password, conn


def user_name(conn):   # Base64EncodeLower30Bits
    abc = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/"
    return "".join(abc[conn >> s & 63] for s in (24, 18, 12, 6, 0))


def direct_request(user, password):
    """A binding request as a player's own library sends it."""
    def attr(kind, v):
        return struct.pack("!HH", kind, len(v)) + v + b"\0" * (-len(v) % 4)
    body = attr(0x0006, user.encode()) + attr(0x0024, struct.pack("!I", 0x6EFFFFFF))
    tid = os.urandom(12)
    head = struct.pack("!HHI", 1, len(body) + 24, MAGIC) + tid
    body += attr(0x0008, hmac.new(password.encode(), head + body, hashlib.sha1).digest())
    head = struct.pack("!HHI", 1, len(body) + 8, MAGIC) + tid
    return head + body + attr(0x8028, struct.pack("!I", binascii.crc32(head + body) ^ 0x5354554E))


# ---- one game of two players

class Player:
    def __init__(self, exe, name, other, role, server, adapters, ice, ticks):
        self.name, self.lines, self.adapters = name, [], adapters
        home = os.path.join(os.path.dirname(exe), name)   # (the program writes a log.txt where it runs)
        os.makedirs(home, exist_ok=True)
        cmd = [exe, "--" + role, "--identity-local", "str:" + name, "--identity-remote", "str:" + other, "--signaling-server",
               "127.0.0.1:%d" % server.port, "--stun-server", "%s:%d" % (RELAY_IP, RELAY_PORT), "--turn-server",
               "%s:%d" % (RELAY_IP, RELAY_PORT), "--turn-username", USER, "--turn-password", PASSWORD, "--ice-implementation", "1",
               "--ice-enable", ice, "--ticks", str(ticks), "--spewlevel", "verbose", "--loglevel-p2prendezvous", "verbose"]
        for gateway, nat, adapter in adapters:
            cmd += (["--mock-gateway", gateway, "--mock-nat", nat] if gateway else []) + ["--mock-adapter", adapter]
        self.proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, text=True, cwd=home,
                                     encoding="utf-8", errors="replace", creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        self.reader = threading.Thread(target=lambda: self.lines.extend(iter(self.proc.stdout.readline, "")), daemon=True)
        self.reader.start()

    def own(self):
        return sorted({a for gateway, _, adapter in self.adapters for a in (gateway, adapter) if a})

    def text(self):
        return "".join(list(self.lines))

    def wait(self, seconds):
        try:
            code = self.proc.wait(seconds)
        except subprocess.TimeoutExpired:
            self.proc.kill()
            code = "no end after %d s" % seconds
        self.reader.join(5)
        return code


def leaks(hidden, other, signals, relayed):
    """What the hidden player gave away, as {kind: text}."""
    found = {}
    for what, blobs in (("room server", signals), ("relay", relayed)):
        for ip in hidden.own():
            raw = socket.inet_aton(ip)
            mapped = struct.pack("!I", struct.unpack("!I", raw)[0] ^ MAGIC)
            for shape, needle in (("text", ip.encode()), ("bytes", raw), ("bytes turned round", raw[::-1]), ("STUN's form", mapped)):
                if any(needle in b for b in blobs):
                    found["address in a message"] = "%s as %s in what went through the %s" % (ip, shape, what)
    for c in ice_parts(signals)[0]:
        if " typ relay" not in c:
            found["candidate"] = c
    # (the library's own number: port + 32768 * the sum of the address's bytes + 3 for a relay; the port alone gives it away)
    ports = [int(p) for p in re.findall(r"\[MOCK NAT\] Created +\[internal [\d.]+:(\d+)\]", hidden.text())]
    for number in re.findall(r"candidate:(\d+) ", " ".join(ice_parts(signals)[0])):
        if any((int(number) - 3 - p) % 32768 == 0 for p in ports):
            found["number made from the address"] = "%s holds the own port, one of %s" % (number, ports)
    went = set(re.findall(r"\[MOCK NAT\] Created .*<-> \[remote ([\d.]+:\d+)\]", hidden.text()))
    aside = went - {"%s:%d" % (RELAY_IP, RELAY_PORT)}
    came = {a for a in re.findall(r"Incoming binding request from ([\d.]+):\d+ to", other.text()) if a in hidden.own()}
    if aside or came:
        found["direct packet"] = "sent to %s; the other player got one from %s" % (sorted(aside) or "nobody (by the router's list)",
                                                                                 sorted(came) or "none")
    return found


def game(exe, relay, case):
    """Plays one case; returns ({player: leaks}, {player: foundations}, faults of the game itself)."""
    server = RoomServer()
    relay.packets.clear()
    players = [Player(exe, name, other, role, server, adapters, ice, case.get("ticks", 40)) for name, other, role, adapters, ice in (
        ("alice", "bob", "server", *case["alice"]), ("bob", "alice", "client", *case["bob"]))]
    answered = probe(case["probe"], players, server) if "probe" in case else None
    faults = []
    for p in players:
        code = p.wait(25)
        if code != 0:
            faults.append("%s ended with %s: %s" % (p.name, code, " | ".join(x.strip() for x in p.lines[-4:])))
    found, foundations = {}, {}
    for p, other, ice in zip(players, players[::-1], (case["alice"][1], case["bob"][1])):
        mine = [s for who, s in server.signals if who.endswith(p.name)]
        if ice != RELAY_ONLY:   # (hides nothing on purpose: shows that the reading itself works)
            blind = {"address in a message", "candidate"} - set(leaks(p, other, mine, []))
            if blind:
                faults.append("%s names addresses, and the test doesn't see: %s" % (p.name, ", ".join(sorted(blind))))
            continue
        relayed = [b for a, b in relay.packets if a in p.own()]
        cands = ice_parts(mine)[0]
        if not mine or not relayed or not cands:
            faults.append("%s: read %d messages, %d packets and %d candidates: nothing to judge" % (p.name, len(mine), len(relayed), len(cands)))
        found[p.name] = leaks(p, other, mine, relayed)
        if answered and case["probe"] == p.name:
            found[p.name]["answer to a direct request"] = answered
        foundations[p.name] = sorted(re.match(r"candidate:(\d+) ", c).group(1) for c in cands)
    if "probe" in case and answered is None:
        faults.append("no direct request could be sent")
    server.sock.close()
    return found, foundations, faults


def probe(name, players, server):
    """Sends the player a request straight to its port, from the internet and from its home network. "" = no answer."""
    me = [p for p in players if p.name == name][0]
    end = time.monotonic() + 10
    while time.monotonic() < end:
        with server.lock:
            sent = list(server.signals)
        _, password, conn = ice_parts([s for who, s in sent if who.endswith(name)])
        _, _, other = ice_parts([s for who, s in sent if not who.endswith(name)])
        at = re.search(r"\[MOCK NAT\] Created +\[internal ([\d.]+):(\d+)\] <-> \[public ([\d.]+):(\d+)\] <-> \(any\)", me.text())
        if password and conn and other and at:
            break
        time.sleep(0.05)
    else:
        return None
    socks, answers = [], []
    try:
        for source, target in (("127.0.100.66", (at[3], int(at[4]))), (at[1].rsplit(".", 1)[0] + ".66", (at[1], int(at[2])))):
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            s.bind((source, 0))
            s.settimeout(0.3)
            socks.append((s, target))
        for _ in range(5):
            for s, target in socks:
                s.sendto(direct_request("%s:%s" % (user_name(conn), user_name(other)), password), target)
                try:
                    _, where = s.recvfrom(2000)
                    answers.append("%s:%d" % where)
                except (TimeoutError, ConnectionError):
                    pass
        if me.proc.poll() is not None:   # (it was gone: no answer means nothing)
            return None
        return "from " + ", ".join(sorted(set(answers))) if answers else ""
    finally:
        for s, _ in socks:
            s.close()


# Adapters: (router's public address or None, kind of router, own address). A "symmetric" router's list names every single target.
CASES = {
    "both hidden": {"alice": ([("127.0.100.2", "symmetric", "127.0.1.10")], RELAY_ONLY),
                    "bob": ([("127.0.100.3", "symmetric", "127.0.2.10")], RELAY_ONLY)},
    "both hidden, other addresses": {"alice": ([("127.0.100.22", "symmetric", "127.0.7.77")], RELAY_ONLY),
                                     "bob": ([("127.0.100.33", "symmetric", "127.0.8.200")], RELAY_ONLY)},
    "the joiner names addresses": {"alice": ([("127.0.100.2", "symmetric", "127.0.1.10")], RELAY_ONLY),
                                   "bob": ([(None, "", "127.0.100.5"), ("127.0.100.6", "full-cone", "127.0.1.5")], EVERYTHING)},
    "the host names addresses": {"alice": ([(None, "", "127.0.100.5"), ("127.0.100.6", "full-cone", "127.0.1.5")], EVERYTHING),
                                 "bob": ([("127.0.100.2", "symmetric", "127.0.1.10")], RELAY_ONLY)},
    "two adapters": {"alice": ([("127.0.100.2", "symmetric", "127.0.1.10"), ("127.0.100.12", "symmetric", "127.0.3.10")], RELAY_ONLY),
                     "bob": ([(None, "", "127.0.100.5"), ("127.0.100.6", "full-cone", "127.0.3.5")], EVERYTHING)},
    "a request straight to the port": {"alice": ([("127.0.100.2", "full-cone", "127.0.1.10")], RELAY_ONLY),
                                       "bob": ([("127.0.100.3", "full-cone", "127.0.2.10")], RELAY_ONLY), "probe": "alice", "ticks": 120},
}


def play_all(exe, script):
    relay = Relay(script)
    results, foundations, faults = {}, {}, []
    for name, case in CASES.items():
        found, foundations[name], bad = game(exe, relay, case)
        faults += ["%s: %s" % (name, b) for b in bad]
        results[name] = found
        print("  %s: %s%s" % (name, "; ".join("%s: %s" % (p, f or "nothing given away") for p, f in found.items()),
                              " (FAULT: %s)" % "; ".join(bad) if bad else ""), flush=True)
    a, b = foundations["both hidden"], foundations["both hidden, other addresses"]
    if a != b:
        results["foundations"] = {"both": {"number that changes with the address": "%s, with other addresses %s" % (a, b)}}
    print("  the candidates' numbers: %s and, with other addresses, %s" % (a, b))
    kinds = {}
    for name, found in results.items():
        for f in found.values():
            for kind, text in f.items():
                kinds.setdefault(kind, []).append("%s: %s" % (name, text))
    return kinds, faults


def main():
    ap = argparse.ArgumentParser(usage=__doc__)
    ap.add_argument("--no-proof", action="store_true", help="only the patched library")
    ap.add_argument("--jobs", type=int, default=6)
    ap.add_argument("--only", choices=("patched", "plain"), help=argparse.SUPPRESS)   # (each in a process of its own: one relay)
    a = ap.parse_args()
    if a.only:
        global RELAY_PORT
        RELAY_PORT += a.only == "plain"   # (so that the two can run side by side)
        kinds, faults = play_all(*build(a.only, a.jobs))
        failed = 0
        for f in faults:
            failed += 1
            print("FAIL %s" % f)
        if a.only == "patched":
            for kind, where in kinds.items():
                failed += 1
                print("FAIL given away, %s: %s" % (kind, "; ".join(where)))
        else:
            for kind in ("direct packet", "answer to a direct request", "number made from the address"):
                if kind not in kinds:
                    failed += 1
                    print("FAIL without the patch the test doesn't see: " + kind)
            if "," not in " ".join(kinds.get("answer to a direct request", [])):
                failed += 1
                print("FAIL without the patch only one of the two direct requests was answered")
        return 1 if failed else 0
    failed = 0
    for kind in ("patched",) if a.no_proof else ("patched", "plain"):
        print("== %s" % ("with the patch" if kind == "patched" else "without the patch: the leaks have to be found"), flush=True)
        failed += subprocess.run([sys.executable, "-I", os.path.abspath(__file__), "--only", kind, "--jobs", str(a.jobs)]).returncode != 0
    print("test_relay_only: %d failed" % failed)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
