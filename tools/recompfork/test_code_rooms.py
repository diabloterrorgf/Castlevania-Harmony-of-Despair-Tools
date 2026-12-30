"""Rooms by code with everything real but the game and the internet (docs/research/OPENHOD_ROOM_CODE_INTERFACE.md, T-recomp-fork-relay).

  py -3 -I tools/recompfork/test_code_rooms.py --fork DIR [--jobs N] [--server dev.mjs]     on Windows; takes about 2 minutes
  python3 -I tools/recompfork/test_code_rooms.py --fork DIR --gns DIR --relay stun_server.py [--server dev.mjs]     on Linux

On Linux the players use the library as the game has it (--gns: its lib and include) and this computer's own network. All have one address
then, which is the relay's, too: who learns whose address is looked at on Windows only.

Players are processes of the fork's src/online/tests/code_player.cpp: the game's session, mesh, link, WebSocket and the network library. The
room server is tools/roomserver/dev.mjs on 127.0.0.1 (needs Node), the relay the library's own test relay, and the library's test network
stands for the internet: only addresses 127.0.x.x are used, so Windows asks nothing and nothing leaves this PC.
  - three players: each pair has a way of its own through the relay; what they send arrives;
  - no player's address is in what the relay passes on, nor in what a player says (the code and the key neither);
  - passes of 50 seconds: the game outlives them by the new ones;
  - the server's lines are cut: the game goes on, the players come back, a fourth can still join;
  - a host whose only guest has left asks for no pass, reads of no end, and lets a guest in after its old pass has run out;
  - a wrong code, a guest that leaves and comes again, the host that leaves."""
import argparse
import concurrent.futures
import hashlib
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fork_env as fe  # noqa: E402
import test_relay_only as tro  # noqa: E402

RELAY_PORT, LIFE = 3512, 50
FAULTS = []


def check(ok, what, more=""):
    print("%s %s%s" % ("ok  " if ok else "FAIL", what, "" if ok or not more else "\n     " + str(more)), flush=True)
    if not ok:
        FAULTS.append(what)


def build_linux(fork, gns, out):
    """The players with the game's own library -> the program."""
    os.makedirs(out, exist_ok=True)
    online = os.path.join(fork, "src", "online")
    common = ["-O2", "-w", "-DSTEAMNETWORKINGSOCKETS_STATIC_LINK", "-I", os.path.join(gns, "include", "GameNetworkingSockets"), "-I", os.path.join(online, "tests", "stub_sdk")]
    objs = []
    for i, f in enumerate(FILES):
        f = f.replace("ws_winhttp", "ws_other")
        obj = os.path.join(out, "%d.o" % i)
        subprocess.run((["clang", *common] if f.endswith(".c") else ["clang++", "-std=c++2c", *common]) + ["-c", os.path.normpath(os.path.join(online, f)), "-o", obj], check=True)
        objs.append(obj)
    player = os.path.join(out, "code_player")
    subprocess.run(["clang++", *objs, "-o", player, "-L", os.path.join(gns, "lib"), "-lGameNetworkingSockets_s", "-lprotobuf", "-lcrypto", "-ldl", "-lpthread"], check=True)
    return player


FILES = ["tests/code_player.cpp", "game/code_session.cpp", "game/vnet.cpp", "game/faults.cpp", "mesh/mesh.cpp", "link/link_gns.cpp",
         "room/ws_winhttp.cpp", "room/client.cpp", "room/message.cpp", "../hod/texts.cpp", "room/door.cpp", "room/seal_monocypher.cpp",
         "room/monocypher/monocypher.c", "../hod/ids/json_min.cpp"]


def build(fork, jobs, out):
    exe, script = tro.build("rooms", jobs)
    top = os.path.dirname(os.path.dirname(os.path.dirname(exe)))
    src, lib = os.path.join(top, "src"), os.path.join(top, "build", "src")
    libs = [os.path.join(lib, n) for n in os.listdir(lib) if n.endswith("_test_s.lib")]
    if len(libs) != 1:
        sys.exit("no test library in " + lib)
    env = fe.build_env()
    online = os.path.join(fork, "src", "online")
    files = FILES
    os.makedirs(out, exist_ok=True)
    ready = os.path.join(fe.FORK, "gns-out", fe.GNS_DIRS["windows-x64"], "lib", "protobuf.lib")
    common = [fe.which("clang-cl", env), "/nologo", "/std:c++latest", "/EHsc", "/O2", "/MD", "/W3", "-Wno-unused-command-line-argument",
              "/DSTEAMNETWORKINGSOCKETS_STATIC_LINK", "/DSTEAMNETWORKINGSOCKETS_ENABLE_MOCK", "/DSTEAMNETWORKINGSOCKETS_OPENSOURCE",
              '/DHOD_MOCK_HEADER="%s"' % os.path.join(src, "src", "steamnetworkingsockets", "clientlib", "steamnetworkingsockets_mock.h").replace("\\", "/"),
              "/I", os.path.join(src, "include"), "/I", os.path.join(online, "tests", "stub_sdk")]

    def compiled(i, f):
        path = f if os.path.isabs(f) else os.path.normpath(os.path.join(online, f))
        obj = os.path.join(out, "%d_%s.obj" % (i, os.path.basename(f).split(".")[0]))
        fe.run([x for x in common if x != "/std:c++latest" or not f.endswith(".c")] + ["/c", path, "/Fo" + obj], env)
        return obj
    with concurrent.futures.ThreadPoolExecutor(max(1, jobs)) as pool:
        objs = list(pool.map(compiled, range(len(files)), files))
    player = os.path.join(out, "code_player.exe")
    fe.run(common + objs + ["/Fe" + player, "/link", libs[0], ready] +
           ["%s.lib" % n for n in ("ws2_32", "iphlpapi", "bcrypt", "winmm", "crypt32", "winhttp")], env)
    return player, script


class Player:
    def __init__(self, exe, how, server, code, number, relay, name, folder):
        self.name, self.lines = name, []
        self.addresses = ["127.0.100.%d" % (10 + number), "127.0.%d.10" % (10 + number)]
        env = dict(os.environ, HOD_LOG_FULL="")
        self.proc = subprocess.Popen([exe, how, server, code or "-", *self.addresses, relay, name, str(number)], stdout=subprocess.PIPE,
                                     stderr=subprocess.STDOUT, stdin=subprocess.PIPE, text=True, cwd=folder, encoding="utf-8", errors="replace", env=env,
                                     creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        self.reader = threading.Thread(target=lambda: self.lines.extend(iter(self.proc.stdout.readline, "")), daemon=True)
        self.reader.start()

    def text(self):
        return "".join(list(self.lines))

    def state(self):
        return ([x for x in list(self.lines) if " state " in x] or [""])[-1]

    def got(self):
        return ([x for x in list(self.lines) if " got " in x] or [""])[-1]

    def say(self, what):
        try:
            self.proc.stdin.write(what + "\n")
            self.proc.stdin.flush()
        except OSError:
            pass

    def end(self):
        self.say("quit")
        try:
            return self.proc.wait(10)
        except subprocess.TimeoutExpired:
            self.proc.kill()
            return "did not end"


def until(seconds, done):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if done():
            return True
        time.sleep(0.1)
    return False


class Passes:
    """dev.mjs gives out user<N> and word<N>; this relay lets each work LIFE seconds, and drops the places of one that ended."""
    def __init__(self, relay):
        self.m, self.ends, self.last, self.used, self.dropped = relay.mod, {}, {}, set(), 0
        m, check_auth = relay.mod, relay.mod._check_turn_auth

        def auth(sock, data, attrs, tid, addr, error_type):
            user = bytes(m._get_attr(attrs, m.ATTR_USERNAME) or b"").decode()
            if not re.fullmatch(r"user\d+", user):
                return check_auth(sock, data, attrs, tid, addr, error_type)
            end = self.ends.setdefault(user, time.monotonic() + LIFE)
            m._g_turn_hmac_key = hashlib.md5(("%s:%s:word%s" % (user, m._g_turn_realm, user[4:])).encode()).digest() if time.monotonic() < end else os.urandom(16)
            good = check_auth(sock, data, attrs, tid, addr, error_type)
            if good:
                self.last[(addr[0], addr[1])] = user
                self.used.add(user)
            return good
        m._check_turn_auth = auth
        threading.Thread(target=self._drop, daemon=True).start()

    def _drop(self):
        while True:
            time.sleep(0.5)
            for who, user in list(self.last.items()):
                if self.ends[user] < time.monotonic():
                    del self.last[who]
                    if who in self.m._allocations:
                        self.m._delete_allocation(who)
                        self.dropped += 1


def main():
    ap = argparse.ArgumentParser(usage=__doc__)
    ap.add_argument("--fork", required=True)
    ap.add_argument("--jobs", type=int, default=6)
    ap.add_argument("--gns", help="Linux: the network library with the relay")
    ap.add_argument("--relay", help="Linux: the library's tests/stun_server.py")
    ap.add_argument("--server", default=os.path.join(os.path.dirname(tro.HERE), "roomserver", "dev.mjs"))
    a = ap.parse_args()
    node = shutil.which("node")
    if not node:
        sys.exit("this test needs Node")
    windows = os.name == "nt"
    if windows:
        exe, script = build(os.path.abspath(a.fork), a.jobs, os.path.join(fe.FORK, "gns-relay-test", "rooms", "player"))
    else:
        exe, script = build_linux(os.path.abspath(a.fork), os.path.abspath(a.gns), os.path.join(tempfile.gettempdir(), "code_rooms_player")), a.relay
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:   # (this computer's address in its own network; nothing is sent)
            s.connect(("192.0.2.1", 9))
            tro.RELAY_IP = s.getsockname()[0]
    tro.RELAY_PORT = RELAY_PORT
    relay = tro.Relay(script)
    passes = Passes(relay)
    old_node = [] if windows else ["--experimental-global-webcrypto"]   # (Ubuntu's Node 18 wants to be asked)
    server = subprocess.Popen([node, *old_node, a.server, "--port", "8797", "--dev", "--turn", "%s:%d" % (tro.RELAY_IP, RELAY_PORT)], stdout=subprocess.PIPE,
                              stderr=subprocess.STDOUT, text=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    url, players = "http://127.0.0.1:8797", []

    def dev(**q):
        return json.load(urllib.request.urlopen(urllib.request.Request(url + "/dev", json.dumps(q).encode(), method="POST"), timeout=10))

    folder = tempfile.mkdtemp(prefix="code_rooms_")

    def player(how, code, name):
        p = Player(exe, how, url, code, len(players), tro.RELAY_IP, name, folder)
        players.append(p)
        return p
    try:
        server.stdout.readline()
        dev(set={"PASS_SECONDS": LIFE, "RENEW_SECONDS": 10, "RENEW_EARLIEST_SECONDS": 5,
                 "PASSES_A_MINUTE": 1000, "PASSES_AN_HOUR": 1000})   # (all players here have one address)
        host = player("host", None, "Host")
        check(until(15, lambda: " up " in host.text()), "the host opens a room", host.text())
        code = (re.findall(r" up (\S+)", host.text()) or ["-"])[0]
        # A second room meanwhile: its guest leaves at once, and the next one comes when the host's pass has run out.
        host2 = player("host", None, "Hal")
        check(until(15, lambda: " up " in host2.text()), "another host opens a room", host2.text())
        code2 = (re.findall(r" up (\S+)", host2.text()) or ["-"])[0]
        first2 = player("join", code2, "Fay")
        check(until(25, lambda: "Hal=direct" in first2.state() and "Fay=direct" in host2.state()), "... and gets a guest", first2.text() + host2.text())
        first2.say("leave")
        check(until(15, lambda: "Fay" not in host2.state() and host2.got().rstrip().endswith("ends_in=0")), "... who leaves: no end for a host alone", host2.text())
        alone, words2 = time.monotonic(), len(host2.text())
        start = time.monotonic()
        a1 = player("join", code, "Ann")
        check(until(25, lambda: "Host=direct" in a1.state() and "session=in" in a1.state()), "a guest joins", a1.text() + host.text())
        b1 = player("join", code.lower().replace("-", " "), "Bob")
        everybody = lambda: all("=over_host" not in p.state() and p.state().count("=direct") == 2 and "session=in" in p.state() for p in (host, a1, b1))
        check(until(30, everybody), "three players, each pair with a way of its own", "\n".join(p.state() for p in players))
        took = time.monotonic() - start
        time.sleep(5)
        counts = [int(n) for p in (host, a1, b1) for n in re.findall(r" \w+=(\d+)(?= )", p.got())]
        check(len(counts) == 6 and min(counts) >= 25, "what they send arrives (about 20 a second each)", [p.got() for p in players])

        wrong = player("join", code[:-1] + ("A" if code[-1] != "A" else "B"), "Eve")
        check(until(15, lambda: "failed wrong_key" in wrong.text()), "a wrong key: not let in", wrong.text())

        dev(drop="all")
        check(until(5, lambda: all("server=2" in p.text() for p in (host, a1, b1))), "the server's lines are cut: said, and the game goes on",
              [p.state() for p in players])
        check(until(10, lambda: all("server=1" in p.state() for p in (host, a1, b1))) and everybody(), "... and they come back", [p.state() for p in players])
        d1 = player("join", code, "Dan")
        check(until(30, lambda: d1.state().count("=direct") == 3 and "session=in" in d1.state()), "a fourth joins after that", d1.text())
        d1.say("leave")
        check(until(15, lambda: "Dan" not in host.state() and "Dan" not in a1.state()), "it leaves", host.state())
        again = player("join", code, "Dan")
        check(until(30, lambda: again.state().count("=direct") == 3 and "session=in" in again.state()), "... and comes again from another start", again.text())
        again.end()
        check(until(20, everybody), "three are left", [p.state() for p in players])

        rest = LIFE + 40 - (time.monotonic() - start)
        print("     (passes last %d seconds; waiting %d more)" % (LIFE, rest), flush=True)
        broke = until(alone + LIFE + 15 - time.monotonic(), lambda: not everybody())
        since = host2.text()[words2:]
        check("notice" not in since and set(re.findall(r"ends_in=(-?\d+)", since)) == {"0"}, "the host alone, its pass run out: no word of an end", since[-1500:])
        late = player("join", code2, "Gil")
        check(until(25, lambda: "Hal=direct" in late.state() and "Gil=direct" in host2.state()), "a guest gets in after the host's pass has run out", late.text() + host2.text()[-1500:])
        time.sleep(5)
        counts = [int(n) for p in (host2, late) for n in re.findall(r" (?:Hal|Gil)=(\d+)(?= )", p.got())]
        check(len(counts) == 2 and min(counts) >= 25, "... and they play", counts)
        late.end(), first2.end(), host2.end()
        rest = LIFE + 40 - (time.monotonic() - start)
        broke = broke or until(rest, lambda: not everybody())
        counts = [int(n) for p in (host, a1, b1) for n in re.findall(r" (?:Host|Ann|Bob)=(\d+)(?= )", p.got())]
        check(not broke and min(counts or [0]) >= 25, "the game outlives its first passes", [p.text()[-1500:] for p in (host, a1, b1)] if broke else counts)
        check(len(passes.used) >= 6, "new passes were used at the relay: %d in all" % len(passes.used))

        host.say("leave")
        check(until(15, lambda: all("room_over" in p.state() for p in (a1, b1))), "the host leaves: the guests hear that the room is over",
              [p.state() for p in (a1, b1)])
        check(until(3, lambda: all("Lost the link to the host" in p.text() for p in (a1, b1))), "... and their links end at once, not after 12 s", [p.text()[-600:] for p in (a1, b1)])
        codes = [p.end() for p in (host, a1, b1)]
        check(codes == [0, 0, 0], "all end cleanly", codes)

        # ---- who learnt what
        key = code.replace("-", "")[6:]
        secrets = [x for p in players for x in p.addresses]
        raw = [bytes(int(n) for n in x.split(".")) for x in secrets]
        found = [x for _, data in relay.packets for x, r in zip(secrets, raw) if r in data or x.encode() in data]
        if windows:
            check(len(relay.packets) > 1000 and not found, "no player's address in the %d packets that went through the relay" % len(relay.packets), sorted(set(found)))
        others = [(p.name, x) for p in players for q in players if q is not p for x in q.addresses if x in p.text()]
        if windows:
            check(not others, "... nor in what another player's game says", others)
        kept = json.dumps(dev(dump=True))
        check(key not in kept and not (windows and any(x in kept for x in secrets)), "the room server has neither the key nor an address")
        check(not dev()["problems"], "the room server met no error", dev()["problems"][:2])
        print("     (three players were together after %.1f s)" % took)
    finally:
        for p in players:
            if p.proc.poll() is None:
                p.proc.kill()
        server.kill()
        shutil.rmtree(folder, ignore_errors=True)
    print("test_code_rooms: %d failed" % len(FAULTS))
    return 1 if FAULTS else 0


if __name__ == "__main__":
    sys.exit(main())
