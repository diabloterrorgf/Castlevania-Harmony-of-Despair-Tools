"""Test games listen on 127.0.0.1 only (hs_net.py). No game: a small Python program opens the sockets, on 127.0.0.x (bound to
another loopback address, never to an interface of this PC, so nothing is reachable and Windows asks nothing)."""
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import hs_mi      # noqa: E402
import hs_net     # noqa: E402
import hs_run     # noqa: E402
import hs_setup   # noqa: E402
import test_hs_slots   # noqa: E402

ML = {"launch_by": "modloader", "ml_pads": 2}
HOST = {"ml": "/api/forkonline/start", "body": {"mode": "ip-host", "port": 47731, "upnp": False}}


def launch(*steps):
    return {"id": "L1", "cases": [{"id": "A1", "title": "a", "steps": list(steps)}]}


class Kit(unittest.TestCase):
    def test_other_address_or_upnp(self):
        ok = [({}, []), ({"env": {"HOD_LISTEN": "127.0.0.1"}}, [HOST]), ({}, [{"listen": "start", "as": "a"}]),
              ({"toml": {"hod": {"listen": "127.0.0.1", "upnp": False}}}, []), ({}, [{"hs": "wait log hod.listen"}])]
        for s, steps in ok:
            self.assertEqual(hs_net.kit_errs(s, launch(*steps)), [], (s, steps))
        bad = [({"env": {"HOD_LISTEN": "0.0.0.0"}}, []), ({"env": {"HOD_LISTEN": ""}}, []), ({"toml": {"hod.listen": "192.168.1.5"}}, []),
               ({"toml": {"hod": {"listen": "0.0.0.0"}}}, []), ({"start": {"args": ["--hod.listen=0.0.0.0"]}}, []),
               ({"toml": {"hod": {"upnp": True}}}, []), ({"start": {"args": ["--hod.upnp=true"]}}, []),
               ({"instances": {"n": 2, "env": {"HOD_LISTEN": "10.0.0.1"}}}, []), ({"env": {"REX_HOD_LISTEN": "0.0.0.0"}}, []),
               ({"env": {"REX_HOD_UPNP": "true"}}, []), ({"env": {"HOD_UPNP": "1"}}, []),
               ({"edit_at_start": [{"file": "harmonyrecomp.toml", "re": "$", "to": "\n[hod]\nonline = 'ip-host'"}]}, []),
               ({}, [dict(HOST, body={"mode": "ip-host", "upnp": True})]), ({}, [{"box": "start --hod.listen=0.0.0.0"}])]
        for s, steps in bad:
            self.assertTrue(hs_net.kit_errs(s, launch(*steps)), (s, steps))

    def test_stand_in_router(self):
        """The router's port may be asked for when a stand-in on this PC gets the question, and only then."""
        on = [dict(HOST, body={"mode": "ip-host", "upnp": True})]
        for v, fine in (("127.0.0.1:5351", True), ("127.0.0.1", False), ("127.0.0.1:0", False), ("192.168.1.1:5351", False), ("127.0.0.1:5351 ", False),
                        ("127.0.0.999:5351", False), ("", False)):
            s = {"env": {"HOD_TEST_GATEWAY": v}}
            self.assertEqual(not hs_net.kit_errs(s, launch(*on)), fine, v)
            self.assertEqual(not hs_net.kit_errs(dict(s, start={"args": ["--hod.upnp=true"]}), launch()), fine, v)
        self.assertTrue(hs_net.kit_errs({"env": {"HOD_TEST_GATEWAY": "127.0.0.1:5351", "HOD_LISTEN": "0.0.0.0"}}, launch(*on)))

    def test_the_check_refuses_it(self):
        k = {"kit": "k", "title": "t", "setup": {"copy": "c", "source": "../hodfork/x", "env": {"HOD_LISTEN": "0.0.0.0"}},
             "launches": [launch({"sleep": 1})]}
        self.assertTrue([e for e in hs_run.validate(k) if "listens on 127.0.0.1 only" in e])

    def test_online_why(self):
        yes = [(ML, []), ({"instances": {"n": 2}}, []), ({"netplay": {"name": "a"}}, []), ({"launch_by": "modloader"}, [HOST]),
               ({"launch_by": "modloader"}, [{"ml": "/api/launch_instance", "body": {"n": 2}}]), ({"env": {"HOD_ONLINE": "ip-host"}}, []),
               ({"start": {"args": ["--hod.online=steam-host"]}}, []), ({"toml": {"hod": {"online": "ip-host"}}}, []),
               ({"env": {"REX_HOD_ONLINE": "ip-host"}}, []), ({"env": {"REX_HOD_JOIN": "1.2.3.4:5#K"}}, []),
               ({"attach": True}, [{"ml": "/api/online/launch"}])]
        for s, steps in yes:
            self.assertTrue(hs_net.online_why(s, launch(*steps)), (s, steps))
        no = [({}, []), ({"launch_by": "modloader"}, [{"ml": "/api/forkonline/state"}]), ({"netplay": {"enabled": False}}, []),
              ({"env": {"HOD_ONLINE": "off"}}, []), ({"toml": {"hod": {"online": "off", "name": "a"}}}, []), (dict(ML, attach=True), []),
              ({}, [{"ml": "/api/online/launch", "loader": "box"}]), ({"launch_by": "modloader"}, [{"ml": "/api/launch"}])]
        for s, steps in no:
            self.assertEqual(hs_net.online_why(s, launch(*steps)), "", (s, steps))

    def test_steam(self):
        self.assertIsNone(hs_net.steam_ports(ML, launch(HOST)))
        steam, word = launch(dict(HOST, body={"mode": "steam-host", "port": 47731})), {"steam_sockets": {"user_said": "yes, fine", "date": "2026-12-31"}}
        self.assertIsNone(hs_net.steam_ports(ML, steam))   # (not asked for: no exception)
        self.assertEqual(hs_net.steam_ports(dict(ML, **word), steam), {47731} | set(range(47661, 47668)))
        self.assertIsNone(hs_net.steam_ports(dict(ML, **word), launch(HOST)))


class Install(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = tmp.name
        self.exe = self.put("harmonyrecomp.exe", b"MZ.." + hs_net.TEXT + b"..")
        self.old = self.put("old.exe", b"MZ an exe from before hod.listen")

    def put(self, name, data):
        p = os.path.join(self.dir, name)
        with open(p, "wb") as f:
            f.write(data)
        return p

    def test_exe(self):
        self.assertIsNone(hs_net.refused(ML, launch(HOST), self.exe))
        self.assertIn("doesn't know hod.listen", hs_net.refused(ML, launch(HOST), self.old))
        self.assertIn("can't be read", hs_net.refused(ML, launch(HOST), os.path.join(self.dir, "none.exe")))
        self.assertIsNone(hs_net.refused({}, launch({"sleep": 1}), self.old))   # (it never goes online)
        self.put("harmonyrecomp.exe", b"MZ rebuilt from an older branch")       # (looked at again when the file changed)
        self.assertIn("doesn't know", hs_net.refused(ML, launch(HOST), self.exe))

    def test_steam_needs_the_kits_word(self):
        steam = launch(dict(HOST, body={"mode": "steam-host"}))
        self.assertIn("steam_sockets", hs_net.refused(ML, steam, self.exe))
        for v in (True, "Pre-game test coordinator, 2026-12-22", {"user_said": "yes"}, {"user_said": " ", "date": "2026-12-31"},
                  {"user_said": "yes", "date": "today"}, {"by": "review", "user_said": "yes", "date": "2026-12-31"}):
            self.assertIn("steam_sockets", hs_net.refused(dict(ML, steam_sockets=v), steam, self.exe), v)
            self.assertTrue(hs_net.kit_errs(dict(ML, steam_sockets=v), steam), v)
        self.assertIsNone(hs_net.refused(dict(ML, steam_sockets={"user_said": "yes, fine", "date": "2026-12-31"}), steam, self.exe))

    def test_the_users_two_steam_checks_wait_for_the_user(self):
        if not os.path.isdir(os.path.join(HERE, "..", "..", "work", "user_checks_1222")):
            self.skipTest("the two checks are our own notes: not in the public source")
        for n in ("steam_two_pc", "steam_two_pc_ip"):
            with open(os.path.join(HERE, "..", "..", "work", "user_checks_1222", "kits", n + ".json"), encoding="utf-8") as f:
                k = json.load(f)
            word = k["setup"].get("steam_sockets")   # (none, or what the user said)
            self.assertEqual("steam_sockets" in (hs_net.refused(k["setup"], k["launches"][0], self.exe) or ""), word is None, n)

    def test_another_mod_loader(self):
        """An `ml` step without launch_by goes to a Mod Loader whose game nobody here looks at (two_pc_mirror M1), attach or not."""
        for s in ({"attach": True}, {}, {"attach": True, "launch_by": "modloader"}, dict(ML, attach=True)):
            for route in ("/api/online/launch", "/api/launch", "/api/launch_instance", "/api/forkonline/start"):
                self.assertIn("isn't this launch's", hs_net.refused(s, launch({"ml": route}), self.exe), (s, route))
            self.assertIn("isn't this launch's", hs_net.refused(s, launch({"run": ["py", "x.py", "post", "/api/launch_instance"]}), self.exe))
            self.assertIsNone(hs_net.refused(s, launch({"ml": "/api/online/state"}, {"ml": "/api/online/launch", "loader": "box"}), self.exe))

    def test_online_in_the_copys_toml(self):
        p = self.put("harmonyrecomp.toml", b"[hod]\nonline = \"ip-host\"\n")
        self.assertIn("doesn't know hod.listen", hs_net.refused({}, launch(), self.old, [p]))
        self.assertIsNone(hs_net.refused({}, launch(), self.exe, [p]))
        p = self.put("harmonyrecomp.toml", b"[hod]\nupnp = true\n")
        self.assertIn("upnp", hs_net.refused({}, launch(), self.exe, [p]))

    def test_toml(self):
        for text, bad in (("", False), ("[hod]\nlisten = \"127.0.0.1\"\n", False), ("[hod]\nlisten = \"0.0.0.0\"\n", True),
                          ("hod.listen = '192.168.1.2'\n", True), ("[hod]\n# listen = \"0.0.0.0\"\n", False)):
            p = self.put("harmonyrecomp.toml", text.encode())
            self.assertEqual(bool(hs_net.refused(ML, launch(HOST), self.exe, [p])), bad, text)

    def test_default_env(self):
        for openhod in (True, False):
            s = object.__new__(hs_setup.Setup)
            s.s, s.copy, s.src = {}, self.dir, self.dir
            if openhod:
                self.put("openhod.json", b"{}")
            else:
                os.remove(os.path.join(self.dir, "openhod.json"))
            self.assertEqual(s.quiet_env().get("HOD_LISTEN"), "127.0.0.1")
        mi = object.__new__(hs_mi.MiSetup)
        mi.s = {"instances": {"n": 2, "env": {"A": "b"}}}
        self.assertEqual(mi.ml_env(), {"HOD_LISTEN": "127.0.0.1", "HOD_LOG_FULL": "1", "A": "b"})
        mi.s = {"instances": {"n": 2, "env": {"HOD_LOG_FULL": "0"}}}   # (a kit that looks at what a player's log says)
        self.assertEqual(mi.ml_env()["HOD_LOG_FULL"], "0")


CHILD = """import socket, sys, time
socks = []
for a in sys.argv[1:]:
    kind, addr, late = a.split(",")
    time.sleep(float(late))
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM if kind == "udp" else socket.SOCK_STREAM)
    s.bind((addr, 0))
    if kind == "tcp":
        s.listen(1)
    socks.append(s)
    print(s.getsockname()[1], flush=True)
time.sleep(60)
"""


@unittest.skipUnless(os.name == "nt", "Windows only")
class Sockets(unittest.TestCase):
    def setUp(self):
        self.said, self.guard = [], hs_net.Guard(lambda m: self.said.append(m))

    def child(self, *what):
        p = subprocess.Popen([sys._base_executable, "-c", CHILD] + list(what), stdout=subprocess.PIPE, text=True)
        self.addCleanup(lambda: (p.kill(), p.wait(), p.stdout.close()))
        return p

    def watch(self, p, steam=None, **kw):
        w = hs_net.Watch(self.guard, sys._base_executable, steam, every=0.1, pids=lambda exe: [p.pid] if p.poll() is None else [], **kw)
        self.addCleanup(w.stop)
        return w

    def test_read(self):
        p = self.child("udp,127.0.0.1,0", "tcp,127.0.0.2,0")
        a, b = (int(p.stdout.readline()) for _ in range(2))
        self.assertEqual(sorted(hs_net.sockets([p.pid])[p.pid]), [("tcp", "127.0.0.2", b), ("udp", "127.0.0.1", a)])
        self.assertEqual(hs_net.sockets([]), {})
        s6 = socket.socket(socket.AF_INET6, socket.SOCK_DGRAM)
        self.addCleanup(s6.close)
        s6.bind(("::1", 0))
        self.assertIn(("udp", "::1", s6.getsockname()[1]), hs_net.sockets([os.getpid()])[os.getpid()])

    def test_fine(self):
        p = self.child("udp,127.0.0.1,0", "tcp,127.0.0.1,0")
        [p.stdout.readline() for _ in range(2)]
        w = self.watch(p)
        w.look()
        w.look()
        self.assertIsNone(self.guard.why)
        self.assertIsNone(p.poll())
        self.assertEqual(len(self.said), 1, self.said)   # (told once)

    def test_elsewhere_ends_it_and_every_later_start(self):
        for what in (("udp,127.0.0.2,0.5",), ("udp,127.0.0.1,0", "tcp,127.0.0.2,0.5")):   # (it opens some time after the start)
            self.guard.why = None
            p = self.child(*what)
            self.watch(p).start()
            self.assertEqual(p.wait(20), 1)
            self.assertIn("127.0.0.2", self.guard.why)
            with self.assertRaisesRegex(RuntimeError, "no more starts in this run"):
                self.guard.before({}, launch({"sleep": 1}), "x")
        p = self.child("udp,127.0.0.1,0")     # (a game that starts afterwards goes too)
        self.watch(p).start()
        self.assertEqual(p.wait(20), 1)

    def test_not_readable(self):
        def broken(pids):
            raise OSError("no table")
        p = self.child("udp,127.0.0.1,0")
        self.watch(p, read=broken).start()
        self.assertEqual(p.wait(20), 1)
        self.assertIn("can't be read", self.guard.why)

    def test_every_launch_is_watched(self):
        w = self.guard.watch({}, launch(), sys._base_executable + ".none")
        self.addCleanup(w.stop)
        self.assertIsNotNone(w)
        self.assertIsNone(self.guard.watch({"attach": True}, launch(), "x"))

    def test_last_look_and_a_log_that_fails(self):
        p = self.child("udp,127.0.0.2,0")
        p.stdout.readline()
        w = self.watch(p)
        w.stop()   # (it never ran: the look at the end sees it)
        self.assertIn("127.0.0.2", self.guard.why)
        self.assertEqual(p.wait(20), 1)
        self.guard.why, n = None, []

        def log(m):
            n.append(m)
            if len(n) == 1:
                raise OSError("disk full")
        self.guard.log = log
        q = self.child("udp,127.0.0.2,0")
        self.watch(q).start()
        self.assertEqual(q.wait(20), 1)

    def test_steam_library(self):
        p = self.child("udp,127.0.0.2,0")
        port = int(p.stdout.readline())
        self.watch(p, steam={1}).look()
        self.assertIsNone(self.guard.why)
        self.assertIn("Steam library", self.said[0])
        self.watch(p, steam={port}).look()   # (the game's own port)
        self.assertIn("127.0.0.2", self.guard.why)
        self.guard.why = None
        t = self.child("tcp,127.0.0.2,0")
        t.stdout.readline()
        self.watch(t, steam={1}).look()
        self.assertIn("tcp 127.0.0.2", self.guard.why)

    def test_only_the_copys_games_are_ended(self):
        p = self.child("udp,127.0.0.2,0")
        p.stdout.readline()
        w = self.watch(p)
        w.exe = r"C:\somebody\elses\harmonyrecomp.exe"
        w.look()
        self.assertTrue(self.guard.why)
        self.assertIsNone(p.poll())

    def test_both_names_of_the_program(self):
        """An update or Roll back in a run gives the program its other name: that game is watched and ended too."""
        for was, now in (("harmonyrecomp.exe", "OpenHoD.exe"), ("OpenHoD.exe", "harmonyrecomp.exe")):
            was, now = (os.path.join("C:\\", "copy", n) for n in (was, now))
            for runs in (was, now):
                self.guard.why, ended = None, []
                w = hs_net.Watch(self.guard, was, pids=lambda exe: [7] if exe == runs else [], read=lambda pids: {p: [("udp", "0.0.0.0", 47625)] for p in pids},
                                 ender=lambda pid, exe: ended.append((pid, exe)))
                w.look()
                self.assertIn("0.0.0.0", self.guard.why or "", (was, runs))
                self.assertEqual(ended, [(7, os.path.realpath(runs))])
        self.assertEqual(hs_net.hs_slots.both_programs(sys._base_executable), [sys._base_executable])   # (another program: itself alone)

    def test_pids_by_path(self):
        self.assertIn(os.getpid(), hs_net._pids(sys._base_executable))


class Trip(test_hs_slots.Runs):
    """The runner when the guard trips (test_hs_slots' stand-in games: nothing listens, the reader says so once a file is there)."""

    def two(self, trip):
        """L1: A1 passes, A2 waits (and trips), A3 leaves a mark; L2: B1. -> (exit code, output, {case: result})."""
        flag = os.path.join(self.t, "elsewhere")
        self.put("kn/trip.py", "import os,sys,time\nprint(os.environ.get('HOD_LISTEN'))\n" + (
            "open(%r, 'w').close()\ntime.sleep(3)\n" % flag if trip else ""))
        self.put("kn/mark.py", "open(%r, 'a').write('x')\n" % os.path.join(self.t, "mark"))
        ok = [{"expr": "True", "what": "always"}]

        def case(i, *steps):
            return {"id": i, "title": i, "steps": list(steps), "expect": ok}
        k = {"kit": "kn", "title": "fake kn", "status_rows": {"C-ka": ["A1"], "C-kb": ["B1"]},
             "setup": {"copy": "kn", "source": "game_fake", "start": {"fast": False}}, "launches": [
                 {"id": "L1", "cases": [case("A1", {"sleep": 0.1}), dict(case("A2", {"run": ["py", "trip.py"], "as": "o"}), expect=[
                     {"expr": "'127.0.0.1' in str(o)", "what": "a kit's script has HOD_LISTEN"}]), case("A3", {"run": ["py", "mark.py"]})]},
                 {"id": "L2", "cases": [case("B1", {"run": ["py", "mark.py"]})]}]}
        was = os.environ.get("FAKE_NET")
        os.environ["FAKE_NET"] = flag
        try:
            p = self.start(self.put("kn/kn.json", json.dumps(k)))
        finally:
            os.environ.pop("FAKE_NET")
            if was is not None:
                os.environ["FAKE_NET"] = was
        out = p.communicate(timeout=100)[0]
        d = os.path.join(self.t, "runs")
        with open(os.path.join(d, os.listdir(d)[0], "results.json")) as f:
            return p.returncode, out, {c["id"]: c["result"] for c in json.load(f)}

    def rows(self):
        return [x.split(" | ")[2] for x in self.text("index.md").splitlines()[2:4]]

    def test_no_trip(self):
        rc, out, res = self.two(False)
        self.assertEqual((rc, res, self.rows()), (0, dict.fromkeys(("A1", "A2", "A3", "B1"), "PASS"), ["PASS", "PASS"]), out)
        self.assertEqual(self.text("mark"), "xx")

    def test_trip(self):
        rc, out, res = self.two(True)
        self.assertEqual((rc, res), (1, dict.fromkeys(("A1", "A2", "A3", "B1"), "ERROR")), out)
        self.assertNotIn("PASS", self.rows())
        self.assertFalse(os.path.exists(os.path.join(self.t, "mark")), "a case or a launch went on after the trip: " + out)
        self.assertEqual(out.count("game pid") - out.count("NETWORK GUARD") > 0, True, out)
        self.assertIn("NETWORK GUARD", out)
        self.assertIn("ended", out)


for _n in [x for x in dir(test_hs_slots.Runs) if x.startswith("test_")]:   # (only the ones above; the others run in their own file)
    setattr(Trip, _n, None)


class Runs(unittest.TestCase):
    """The runner itself: refused before the lock's slot is used for anything, and an unsafe launch's results don't count."""

    def test_refused_run_starts_nothing(self):
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, ignore_errors=True)
        os.makedirs(os.path.join(tmp, "games", "old"))
        for n in ("harmonyrecomp.exe", "openhod.json"):
            with open(os.path.join(tmp, "games", "old", n), "w") as f:
                f.write("{}")
        kit = {"kit": "k", "title": "t", "setup": dict(ML, copy="c", source="old", proxy="none"), "launches": [launch(HOST)]}
        with open(os.path.join(tmp, "k.json"), "w") as f:
            json.dump(kit, f)
        with open(os.path.join(tmp, "lock.md"), "w") as f:
            f.write("## Current holder\ntest of hs_net\n")
        with open(os.path.join(tmp, "conf.json"), "w") as f:
            json.dump({"games_dir": "games", "lock_file": "lock.md", "runs_dir": "runs", "copy_dir": "copy", "slots_dir": "slots",
                       "results": "results.md", "index": "index.md", "sandbox_dir": "box"}, f)
        code = ("import sys; sys.path.insert(0, %r)\nimport hodsense as hs\nsys.modules['hodsense'] = hs\n"
                "hs.pad_python_check = lambda exe=None: None\nsys.exit(hs.main(sys.argv[1:]))" % HERE)   # (any Python: no pad is made)
        r = subprocess.run([sys.executable, "-B", "-c", code, "run", os.path.join(tmp, "k.json"), "--lock-ok",
                            "--holder", "test of hs_net", "--config", os.path.join(tmp, "conf.json")], capture_output=True, text=True, timeout=100)
        said = r.stdout + r.stderr
        self.assertNotEqual(r.returncode, 0, said)
        self.assertIn("doesn't know hod.listen", said)
        self.assertIn("Nothing was launched or recorded", said)
        self.assertFalse(os.path.exists(os.path.join(tmp, "copy")), said)
        self.assertFalse(os.path.exists(os.path.join(tmp, "results.md")))


if __name__ == "__main__":
    unittest.main()
