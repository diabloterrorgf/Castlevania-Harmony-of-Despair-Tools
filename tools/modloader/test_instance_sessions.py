"""Offline checks for Start Instance 2-6's game mods (hodmods.Mods.after_instance): each instance's game gets a
session of its own, on its own process (by the pid it was started with), with Play's game mods; a new start of the
same instance stops the old one; Play's own session and the instances' are apart; the state lists them per instance.
A stand-in process and Session.run: nothing is started or written.
  .venv/Scripts/python.exe -I tools/modloader/test_instance_sessions.py"""
import os
import shutil
import sys
import tempfile
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from hodlib import hodmod  # noqa: E402
from modloader import hodmods  # noqa: E402

FAILS = []


def check(c, what):
    print(("ok   " if c else "FAIL ") + what)
    if not c:
        FAILS.append(what)


class FakeProc:
    images = {}   # pid -> image path

    def __init__(self, pid, write=True):
        if pid not in self.images:
            raise OSError("no such process %s" % pid)
        self.pid = pid

    def image_path(self):
        return self.images[self.pid]


RAN = []   # (session, its proc's pid) as Session.run was called


def fake_run(self):
    RAN.append((self, self.proc.pid))
    for mid, _ in self.entries:
        self._set(mid, state="applied", msg="applied")
    self.stop.wait(5)
    for mid, _ in self.entries:
        self._set(mid, state="ended", msg="the game it was in has closed")


def wait(cond, t=3.0):
    end = time.time() + t
    while time.time() < end and not cond():
        time.sleep(0.01)
    return cond()


def main():
    tmp = tempfile.mkdtemp(prefix="instsess_")
    old_proc, old_run = hodmod.Proc, hodmod.Session.run
    hodmod.Proc, hodmod.Session.run = FakeProc, fake_run
    try:
        game = os.path.join(tmp, "game")
        os.makedirs(game)
        exe = os.path.join(game, "harmonyrecomp.exe")
        open(exe, "wb").close()
        other = os.path.join(tmp, "other.exe")
        open(other, "wb").close()
        FakeProc.images = {101: exe, 202: exe, 303: exe, 404: other}
        hm = hodmods.Mods(os.path.join(tmp, "builtin"), os.path.join(tmp, "data"), lambda n, d: d,
                             lambda n, v: None, lambda cfg: None)
        cfg = {"exe": exe}
        act = [{"id": "stage-time-ish", "chosen": {"a": "1"},
                "check": {"plan": {"modules": {}, "early": [], "early_lib": [], "stage_time": False}}},
               {"id": "module-mod", "chosen": {},
                "check": {"plan": {"modules": {"m": []}, "early": [], "early_lib": []}}}]
        # Play: instance 1's session, by find_pid
        hm.after_start(cfg, act, lambda e: 101)
        check(wait(lambda: any(p == 101 for _s, p in RAN)), "Play: a session on instance 1's game")
        # Start Instance 2: its own session on its own pid, Play's game mods
        hm.after_instance(2, cfg, act, 202)
        check(wait(lambda: any(p == 202 for _s, p in RAN)), "instance 2: a session of its own on its own process")
        s2 = hm.instance_sessions[2]
        check(s2 is not hm.session and [e[0] for e in s2.entries] == ["stage-time-ish", "module-mod"],
              "instance 2: apart from Play's, with Play's game mods")
        st = s2.status()
        check(st["stage-time-ish"]["options"] == {"a": "1"} and st["module-mod"]["needs_loader"] is True,
              "instance 2: the options of Play's start, and needs the loader for module writes")
        ist = hm.instance_status()
        check(list(ist) == ["2"] and ist["2"]["module-mod"]["state"] == "applied", "state: per instance (\"2\")")
        # instance 3 too; both run
        hm.after_instance(3, cfg, act, 303)
        check(wait(lambda: any(p == 303 for _s, p in RAN)) and list(hm.instance_status()) == ["2", "3"],
              "instance 3: its own session as well")
        # a new start of instance 2: the old session stops
        hm.after_instance(2, cfg, act, 202)
        check(s2.stop.is_set() and hm.instance_sessions[2] is not s2, "a new start of instance 2 stops its old session")
        check(wait(lambda: s2.status()["module-mod"]["state"] == "ended"), "the old one ends")
        # Play again: instance 1's session is new; the instances' sessions keep running
        s3 = hm.instance_sessions[3]
        hm.after_start(cfg, act, lambda e: 101)
        check(not s3.stop.is_set(), "a new Play leaves the instances' sessions running")
        # a process that is not the game, and one that is gone
        hm.after_instance(4, cfg, act, 404)
        check(wait(lambda: hm.instance_status()["4"]["module-mod"]["state"] == "failed") and
              "not the one in Settings" in hm.instance_status()["4"]["module-mod"]["msg"],
              "instance 4: another program's process: failed, says why")
        hm.after_instance(5, cfg, act, 505)
        check(wait(lambda: hm.instance_status()["5"]["module-mod"]["state"] == "failed"), "instance 5: no process: failed")
        # no game mods at Play: no session (an old one stops)
        s3 = hm.instance_sessions[3]
        hm.after_instance(3, cfg, [], 303)
        check(s3.stop.is_set() and 3 not in hm.instance_sessions, "no game mods: no session for that instance")
        for s in list(hm.instance_sessions.values()) + [hm.session]:
            s.stop.set()
    finally:
        hodmod.Proc, hodmod.Session.run = old_proc, old_run
        shutil.rmtree(tmp, ignore_errors=True)
    print("FAILED: %s" % FAILS if FAILS else "all passed")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
