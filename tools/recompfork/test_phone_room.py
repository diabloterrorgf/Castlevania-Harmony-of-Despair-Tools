"""The room's setups and the host's files between the phone and a PC (docs/research/F7_ONLINE.md section 5.6), on this PC: the app's Mod
Loader from its own archive, told that it is on Android, behind the app's own Java relay (RoomRelay.java), and a PC's Mod Loader
on an install of its own. Between them stands a made-up game that only carries their messages, as the real one does (its limits too).
First the PC is the host and has what the phone lacks, then the phone is.

  py -3 -u -I tools/recompfork/test_phone_room.py [--game GAME-DATA] [--dlc FOLDER] [--build FOLDER] [--lib FOLDER]

The options as in test_phone_online.py. Needs a JDK. Everything is copied to %TEMP%. Windows only. A few minutes."""
import base64
import json
import os
import queue
import shutil
import socket
import subprocess
import sys
import threading
import time
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
sys.path[:0] = [HERE, TOOLS, os.path.join(TOOLS, "modloader")]
import test_android_settings as J   # noqa: E402
import test_phone_content   # noqa: E402
import test_phone_online as O   # noqa: E402

T, TE = O.T, O.TE
check = T.check
PC_PEER, PHONE_PEER = "a" * 16, "b" * 16
PLAIN, EXTRA = "5a1d7c3e-2b4f-4c6a-9e8d-2f2a3b4c5d6e", "5a1d7c3e-2b4f-4c6a-9e8d-3f2a3b4c5d6e"
# (the app gets an open file from Android: here the port of the Java side)
T.LOOP = T.LOOP.replace("for line in sys.stdin:\n", """for line in sys.stdin:
    if json.loads(line)[1] == "online_room":
        import socket
        import phone_room
        phone_room._given = lambda a: socket.create_connection(("127.0.0.1", json.loads(a)["files"][0]["fd"]))
""")
# The PC's Mod Loader, its own code. argv: tools, install, JSON of what goes in. Then a line of JSON for each question.
PC = r"""
import json, os, shutil, socket, sys, time
tools, home, todo = sys.argv[1:]
todo = json.loads(todo)
os.environ["HOD_LOADER_DATA"] = os.path.join(home, "loader_data")
sys.path[:0] = [tools]
from modloader import modloader as ml
from modloader import forkonline
ml.game_running = lambda *a, **k: False
with open(os.environ["HOD_PATHS_JSON"], encoding="utf-8") as f:
    ml._store("config.json", {k: v for k, v in json.load(f).items() if k != "game_data"})
cfg = ml.config()
for path in todo["mods"]:
    with open(path, "rb") as f:
        ml.HODMODS.add(f.read(), os.path.basename(path))
ml.HODMODS.apply(cfg, {m["id"]: {"enabled": m["id"] in todo["on"], "options": dict(m.get("chosen") or {})}
                       for m in ml.HODMODS.list(cfg) if not m.get("builtin")}, None, running=False)
def packages():
    for _ in range(120):
        bad = []
        ml.hodmod_packages_sync(cfg, bad)
        if not bad:
            return
        time.sleep(1)
    raise SystemExit("packages: %s" % bad)
packages()
for path, chapter in todo["chapters"]:
    ml.install(ml.track(path, False)["id"], chapter)
packages()
class Tcp(forkonline._Sock):
    port = 0
    def open(self, name):
        try:
            s = socket.create_connection(("127.0.0.1", self.port), 2)
        except OSError:
            return None
        s.settimeout(self.WRITE_TIMEOUT)
        return s
playing = [False]
online = forkonline.ForkOnline(ml._load, ml._store, lambda n, i, alive: forkonline.PipeClient(n, i, alive, win=Tcp()), ml.ROOM_GAME,
                               lambda m: print("LOG " + m, file=sys.stderr, flush=True))
print("ANSWER " + json.dumps("ready"), flush=True)
for line in sys.stdin:
    ask = json.loads(line)
    out = None
    try:
        if ask[0] == "play":
            Tcp.port, playing[0] = ask[1], True
            online.started(1, {"mode": "ip-host"}, "pc", lambda: playing[0])
        elif ask[0] == "end":
            playing[0] = False
        elif ask[0] == "share":
            online.set_share(1, ask[1])
        elif ask[0] == "fetch":
            online.fetch(1)
        elif ask[0] == "room":
            out = online.games[1]["room"].state()
        elif ask[0] == "add":
            out = ml.check_list(ml._list_path({"token": ask[1]}), add=True)["added"]
        elif ask[0] == "kinds":
            out = os.path.join(ml.start_setup(cfg)["env"]["HOD_FEATURE_DATA"], "kinds")
    except Exception as e:
        out = "%s: %s" % (type(e).__name__, e)
    print("ANSWER " + json.dumps(out), flush=True)
"""


class Pc:
    def __init__(self, tmp, app, build, **todo):
        self.home, _content, paths = O.pc_home(tmp, app, build, "pc")
        self.log = os.path.join(tmp, "pc_log.txt")
        self.p = subprocess.Popen([sys.executable, "-I", "-c", PC, TOOLS, self.home, json.dumps(todo)], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                  stderr=open(self.log, "w"), encoding="utf-8", errors="replace", env=dict(os.environ, HOD_PATHS_JSON=paths, PYTHONIOENCODING="utf-8"))
        check(self.read() == "ready", "the PC's Mod Loader has its mods and chapters")

    def read(self):
        for line in self.p.stdout:
            if line.startswith("ANSWER "):
                return json.loads(line[7:])
        return "the PC's side ended: %s" % open(self.log, encoding="utf-8", errors="replace").read()[-1500:]

    def __call__(self, *ask):
        self.p.stdin.write(json.dumps(ask) + "\n")
        self.p.stdin.flush()
        return self.read()

    def close(self):
        self.p.stdin.close()
        self.p.wait(30)
        os.rmdir(os.path.join(self.home, "assets"))


class Game:
    """What stands between the two Mod Loaders: a port for each, their hello, who is in the room, and the ctl lines, which it carries
    unread to the other one (ctl.h: 256 KB a message, 512 KB a line)."""

    def __init__(self, host):
        self.host, self.socks, self.hello, self.wrong, self.lock, self.seen = host, {}, {}, [], threading.Lock(), []
        self.ports, self.names = {}, {PC_PEER: "Ann", PHONE_PEER: "T\u00e9o"}
        for peer in self.names:
            s = socket.create_server(("127.0.0.1", 0))
            self.ports[peer] = s.getsockname()[1]
            threading.Thread(target=self.serve, args=(peer, s), daemon=True).start()

    def serve(self, peer, server):
        s, _ = server.accept()
        server.close()
        try:
            for n, line in enumerate(s.makefile("rb")):
                if len(line) > 512 * 1024:
                    self.wrong.append("a line of %d" % len(line))
                msg = json.loads(line)
                if n == 0:
                    self.hello[peer] = msg.get("hello")
                    self.socks[peer] = s
                    self.put(peer, {"online": {"mode": "x", "state": "in", "members": [
                        {"name": name, "peer": p, "host": p == self.host, "self": p == peer} for p, name in self.names.items()]}})
                    continue
                if list(msg) != ["ctl"]:
                    self.wrong.append(line[:80])
                    continue
                to, _, data = msg["ctl"].partition(":")
                if len(base64.b64decode(data, validate=True)) > 256 * 1024 or to not in ("all", *self.names) or to == peer:
                    self.wrong.append("to %s, %d" % (to, len(data)))
                self.carry(peer, data)
        except OSError:
            pass

    def carry(self, peer, data):
        self.seen.append((peer, base64.b64decode(data)[:3]))
        self.put(next(p for p in self.names if p != peer), {"ctl": "%s:%s" % (peer, data)})

    def put(self, peer, msg):
        s = self.socks.get(peer)
        if s:   # (else that Mod Loader isn't linked yet: the game drops the message, and so does this)
            with self.lock:
                s.sendall((json.dumps(msg) + "\n").encode())

    def end(self):
        for s in self.socks.values():
            s.shutdown(socket.SHUT_RDWR)


class PhoneRoom:
    """The app while its game runs: the loader's command, and the Java between it and the game."""

    def __init__(self, phone, game, classes):
        server = socket.create_server(("127.0.0.1", 0))   # (Java's side of the pair meets Python's here)
        self.answer, self.shown, self.lines = [], {}, queue.Queue()
        both = socket.create_server(("127.0.0.1", 0))
        for one in (server, both):
            one.settimeout(60)

        def pair():
            a, b = server.accept()[0], both.accept()[0]
            for x, y in ((a, b), (b, a)):
                threading.Thread(target=self.pour, args=(x, y), daemon=True).start()
        threading.Thread(target=pair, daemon=True).start()
        self.java = subprocess.Popen([os.path.join(J.jdk(), "java.exe"), "-Dfile.encoding=UTF-8", "-Dstdout.encoding=UTF-8", "-cp", classes, "dev.openhod.app.SettingsTest", "relay",
                                      str(game.ports[PHONE_PEER]), str(server.getsockname()[1]), "phone"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, encoding="utf-8")
        threading.Thread(target=self.follow, daemon=True).start()
        ask = json.dumps({"files": [{"name": "room", "fd": both.getsockname()[1], "size": 0}]})
        self.thread = threading.Thread(target=lambda: self.answer.append(phone("online_room", ask)), daemon=True)
        self.thread.start()

    @staticmethod
    def pour(a, b):
        try:
            while True:
                data = a.recv(65536)
                if not data:
                    break
                b.sendall(data)
        except OSError:
            pass
        try:
            b.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass

    def follow(self):
        for line in self.java.stdout:
            self.shown = json.loads(line)

    def ask(self, **what):
        self.java.stdin.write(json.dumps(what) + "\n")
        self.java.stdin.flush()

    def ended(self):
        self.thread.join(30)
        self.java.wait(30)
        return bool(self.answer) and self.answer[0]["ok"]


def wait(cond, secs=60):
    end = time.time() + secs
    while time.time() < end:
        if cond():
            return True
        time.sleep(0.1)
    return False


def swapped(path, out, title):
    """The host's list with another file under the hash of the chapter `title`."""
    with zipfile.ZipFile(path) as z:
        files = {n: z.read(n) for n in z.namelist()}
    lst = json.loads(files["hodlist.json"])
    name = next(c["file"] for c in lst["chapters"] if c["title"] == title)
    files[name] = files[next(c["file"] for c in lst["chapters"] if c["title"] != title)]
    with zipfile.ZipFile(out, "w") as z:
        for n, data in files.items():
            z.writestr(n, data)


def endings():
    from modloader import phone_room
    at = 1798804800
    for word, want in (("down", "don't work right now"), ("limit", "used up"), ("unreachable", "can't be reached")):
        said = phone_room.ending({"ending": True, "ends": at, "word": word})
        check(said.startswith("This room ends at ") and want in said, "a room by code that ends, %s: %s" % (word, said))
    check(not any(phone_room.ending(v) for v in ({}, {"ends": at}, {"ending": True}, {"ending": True, "ends": "x"}, {"ending": "yes", "ends": at})), "and nothing while it goes on")


def steps(tmp, app, phone, made, build):
    endings()
    classes, data = os.path.join(tmp, "classes"), os.path.join(app, "modloader")
    folder = os.path.join(HERE, "android", "java", "dev", "openhod", "app")
    subprocess.run([os.path.join(J.jdk(), "javac.exe"), "-encoding", "UTF-8", "--release", "11", "-d", classes] +
                   [os.path.join(folder, n + ".java") for n in J.PLAIN] + [os.path.join(HERE, "android", "test", "SettingsTest.java")], check=True)
    old, new = [test_phone_content.chapter(tmp, "plain %d.hodchapter" % n, "Plain hall", PLAIN, set_data=b"set%d" % n) for n in (1, 2)]
    extra = test_phone_content.chapter(tmp, "extra.hodchapter", "Extra hall", EXTRA, set_data=b"extra")

    def add(*paths):
        files = []
        for path in paths:
            copy = os.path.join(tmp, "sent %d %s" % (time.time_ns(), len(files)))
            shutil.copy(path, copy)
            files.append({"path": copy, "name": os.path.basename(path)})
        return phone("add_many", json.dumps({"files": files}))

    def chapters():
        return {c["title"]: c["on"] for c in TE.shown(data)}
    check(add(made["rules"], TE.EXAMPLE, old)["ok"], "the phone has two mods and an old version of a chapter")
    phone("take_out", next(c["id"] for c in TE.shown(data) if c["title"] == "Plain hall"))
    phone.turn(hard_rules=True, example_mod_enemies=True)
    check(phone("prepare")["ok"], "it prepares")
    pc = Pc(tmp, app, build, mods=[made["rules"], TE.EXAMPLE, made["spitters"]], on=["hard-rules", "example-mod-enemies", "spitters"],
            chapters=[[made["level"], 44], [made["own"], 57], [new, 61]])
    kept = os.path.join(data, "host_files.hodlist")
    try:
        # ---- the PC is the host
        game = Game(PC_PEER)
        pc("play", game.ports[PC_PEER])
        room = PhoneRoom(phone, game, classes)

        def of_phone():
            r = pc("room")
            return r["members"].get(PHONE_PEER, {}) if isinstance(r, dict) else {}
        check(wait(lambda: of_phone().get("known")), "the PC sees the phone's setup")
        there = of_phone()
        check(there["name"] == "T\u00e9o" and not there["same"] and any("they don't have" in d for d in there["differences"]), "and what the phone lacks: %s" % there)
        check(wait(lambda: "missing" in room.shown.get("text", "")), "the phone compared itself with the host's list")
        s = room.shown
        print("      ", s)
        check("missing 4 of" in s["text"] and "another version of Plain hall" in s["text"] and "hasn't allowed" in s["text"] and not s["ask"] and not s["host"],
              "it reads what it lacks, and that the host doesn't give it")
        check("Tap here" in s["banner"] and len(s["players"]) == 1 and s["players"][0].startswith("Ann (host): ") and "you don't have" in s["players"][0], "the banner and the host's setup")
        room.ask(do="fetch")
        check(wait(lambda: "hasn't allowed downloads" in room.shown["text"]) and not os.path.exists(kept), "asked all the same: refused here")
        n = len(game.seen)
        game.carry(PHONE_PEER, base64.b64encode(b"\x53\x04\x02").decode())   # (a changed app that asks although it isn't allowed: ASK, BUNDLE)
        check(wait(lambda: (PC_PEER, b"\x53\x05\x02") in game.seen[n:], 15), "and by the PC, whatever an app says")
        pc("share", True)
        check(wait(lambda: room.shown.get("ask")), "the host allows it: the button is there")
        room.ask(do="fetch")
        check(wait(lambda: "on this device now" in room.shown["text"], 120), "the files came")
        check(os.path.isfile(kept) and chapters() == {"Plain hall": False}, "they are kept, and nothing is installed while the game runs")
        check("closed the game" in room.shown["banner"], "the banner says what to do")
        game.end()
        pc("end")
        check(room.ended() and os.path.isfile(kept), "the game ends: so does the room, and the files stay")
        check(not game.wrong and game.hello == {PC_PEER: "pc", PHONE_PEER: "phone"}, "only messages for the other Mod Loader went to the game: %s" % game.wrong[:3])

        # ---- they go in
        whole = os.path.join(tmp, "whole.hodlist")
        shutil.copy(kept, whole)
        swapped(whole, kept, "Own enemies")
        r = phone("add_host")
        check(r["ok"] and "Own enemies in the list is damaged" in r["text"] and "add them again" in r["text"] and os.path.isfile(kept), "a file that isn't the listed one is refused: %s" % r["text"])
        check(chapters() == {"Plain hall": True, "Spitter hall": True}, "the others are in, the host's version of the chapter too, which was out: %s" % chapters())
        shutil.copy(whole, kept)
        r = phone("add_host")
        check(r["ok"] and not os.path.exists(kept) and "Own enemies was added as chapter 57" in r["text"] and "Plain" not in r["text"], "the rest follows: %s" % r["text"])
        check(next(m for m in phone("list")["mods"] if m["id"] == "spitters")["on"] is False, "the new mod is off, as after any adding")
        check(not phone("add_host")["ok"], "nothing is left to add")
        shutil.copy(whole, kept)
        check(phone("online_drop")["ok"] and not os.path.exists(kept), "what came can be deleted")
        phone.turn(spitters=True)
        check(phone("prepare")["ok"], "the phone prepares with the host's mod on")
        with open(os.path.join(data, "start.json"), encoding="utf-8") as f:
            here = O.kinds(os.path.join(json.load(f)["env"]["HOD_FEATURE_DATA"], "kinds"))
        there = O.kinds(pc("kinds"))
        check(here == there and here["stage_fp.txt"].count(b"\n") == 4, "now both write the same game mods and stage fingerprints: they can play all of it together")

        left = os.path.join(data, "imports", "x.part")   # (the app's process ended in the middle of a file)
        os.makedirs(os.path.dirname(left), exist_ok=True)
        open(left, "w").close()
        os.makedirs(os.path.join(data, "hodlist_x"))   # (a phone host's, while it packs)
        phone("online")
        check(not os.path.exists(left) and not os.path.exists(os.path.join(data, "hodlist_x")), "half a file of an ended room is cleared away")

        # ---- the phone is the host
        check(add(extra)["ok"], "the phone has a chapter of its own")
        check(phone("prepare")["ok"], "it prepares")
        game = Game(PHONE_PEER)
        pc("play", game.ports[PC_PEER])
        room = PhoneRoom(phone, game, classes)
        report = lambda: ((pc("room") or {}).get("list") or {}).get("report")   # noqa: E731
        check(wait(report) and report()["titles"] == ["Extra hall"], "the PC reads what it lacks of a phone's room: %s" % report())
        check(wait(lambda: room.shown.get("host")) and not room.shown["share"] and room.shown["text"] == "", "the phone is the host, and gives nothing at first")
        n = len(game.seen)
        game.carry(PC_PEER, base64.b64encode(b"\x53\x04\x02").decode())
        check(wait(lambda: (PHONE_PEER, b"\x53\x05\x02") in game.seen[n:], 15), "it says no to who asks all the same")
        check(wait(lambda: "the host said no" in pc("room")["msg"]), "the PC has read that")   # (its next tick; read later it would end the ask below)
        room.ask(do="share", on=True)
        check(wait(lambda: room.shown["share"]) and wait(lambda: pc("room")["share_on"]), "its switch is on, and the PC knows")
        r = pc("fetch")
        check(r is None and pc("room")["asked"], "the PC asks for the files")
        check(wait(lambda: pc("room")["files"], 120), "the PC gets the phone's files")
        got = pc("add", pc("room")["files"])
        check(got == ["Extra hall"], "and adds the chapter it lacked: %s" % got)
        game.end()
        pc("end")
        check(room.ended() and not game.wrong, "the room ends: %s" % game.wrong[:3])
    finally:
        pc.close()
        if T.FAILS:
            print(open(pc.log, encoding="utf-8", errors="replace").read()[-3000:])


if __name__ == "__main__":
    sys.exit(O.main(steps))
