"""Offline test of oldonline.py: the settings of HarmonyRecomp v0.6.0 come back after an online game of an older Mod Loader (up to 0.10),
also for somebody who updated in the middle of one. The changed file and the two backups are made here as that Mod Loader's
write_netplay made them. No game, no Mod Loader: whether the game runs is told by the test.

  .venv/Scripts/python.exe -I tools/modloader/test_oldonline.py"""
import json
import os
import shutil
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from modloader import oldonline as O  # noqa: E402
from modloader import roomsetup  # noqa: E402

FAILS = []
OWN = ('fullscreen = false\r\nnetplay_enabled = false\r\n# netplay_ip = "26.12.34.56"\r\nnetplay_name = "Me"\r\nlicense_mask = 1\r\n'
       '[other]\r\nnetplay_peers = "x"\r\n')
CHANGED = ('fullscreen = false\r\nnetplay_enabled = true\r\n# netplay_ip = "26.12.34.56"\r\nnetplay_name = "Shanoa"\r\nlicense_mask = 1\r\n'
           'netplay_server = ""\r\nnetplay_ip = "127.66.0.2"\r\nnetplay_peers = "127.66.0.1:47658"\r\nnetplay_remote_port = 47662\r\n'
           '[other]\r\nnetplay_peers = "x"\r\n')
LINES = {"netplay_enabled": "netplay_enabled = false", "netplay_server": None, "netplay_ip": None, "netplay_peers": None,
         "netplay_name": 'netplay_name = "Me"', "netplay_remote_port": None}


def check(cond, what):
    print(("ok   " if cond else "FAIL ") + what)
    if not cond:
        FAILS.append(what)


class Case:
    """An old game's folder in the middle of an online game, and a Mod Loader's data folder."""

    def __init__(self, tmp, name, data=True, side=True):
        self.game, self.data = os.path.join(tmp, name, "game"), os.path.join(tmp, name, "data")
        os.makedirs(self.game), os.makedirs(self.data)
        self.toml = os.path.join(self.game, "harmonyrecomp.toml")
        self.put(CHANGED)
        b = {"path": self.toml, "lines": LINES, "time": 1.0}
        for on, p in ((data, os.path.join(self.data, O.BACKUP)), (side, O.side_backup(self.toml))):
            if on:
                with open(p, "w", encoding="utf-8") as f:
                    json.dump(b, f)
        self.runs, self.log = False, []

    def put(self, text):
        with open(self.toml, "wb") as f:
            f.write(text.encode())

    def text(self):
        with open(self.toml, "rb") as f:
            return f.read().decode()

    def left(self):
        return [p for p in (os.path.join(self.data, O.BACKUP), O.side_backup(self.toml)) if os.path.exists(p)]

    def restorer(self, *tomls, data=None):
        r = O.Restorer(data or self.data, lambda: list(tomls), lambda p: self.runs, self.log.append)
        r.WAIT = 0.05
        return r


def wait(cond, secs=5.0):
    def now():
        try:
            return cond()
        except PermissionError:   # (Windows: the file is being replaced this very moment)
            return False
    end = time.time() + secs
    while time.time() < end and not now():
        time.sleep(0.02)
    return cond()


def main():
    tmp = tempfile.mkdtemp(prefix="hodold_")
    try:
        c = Case(tmp, "closed")
        c.restorer(c.toml).restore_when_closed()
        check(c.text() == OWN and not c.left() and len(c.log) == 1, "the game is closed: back at once, both backups gone, said once")
        c.restorer(c.toml).restore_when_closed()
        check(c.text() == OWN and len(c.log) == 1, "a second start has nothing to do")

        c = Case(tmp, "running")   # (updated while the online game still runs)
        c.runs = True
        r = c.restorer(c.toml)
        r.restore_when_closed()
        time.sleep(0.3)
        check(c.text() == CHANGED and len(c.left()) == 2, "the game runs: nothing is touched yet")
        c.put(CHANGED.replace("\r\n", "\n").replace("fullscreen = false", "fullscreen = true"))   # (it saves its window as it closes)
        c.runs = False
        check(wait(lambda: not c.left()), "once it is closed: put back")
        check(c.text() == OWN.replace("\r\n", "\n").replace("fullscreen = false", "fullscreen = true"), "and the game's own change is kept")
        check(wait(lambda: not r._thread.is_alive()), "then nothing looks any more")

        c = Case(tmp, "openhod")   # (after the update OpenHoD is the chosen game: only loader_data still names the old one)
        c.restorer().restore_when_closed()
        check(c.text() == OWN and not c.left(), "another game chosen meanwhile: the old one's settings come back all the same")

        c = Case(tmp, "fresh", data=False)   # (a new tools folder: only the copy beside the game's file is left)
        r = c.restorer()
        r.restore_when_closed()
        check(c.text() == CHANGED, "a new tools folder that knows no game yet finds nothing")
        r.tomls = lambda: [c.toml]
        r.restore_when_closed()
        check(c.text() == OWN and not c.left(), "and puts them back when the game is chosen")

        c = Case(tmp, "switched", data=False)   # (the old game runs, then OpenHoD is chosen)
        c.runs = True
        r = c.restorer(c.toml)
        r.restore_when_closed()
        r.tomls = lambda: []
        c.runs = False
        check(wait(lambda: c.text() == OWN), "chosen away from while it still ran: not forgotten")

        c = Case(tmp, "shut")
        c.runs = True
        r = c.restorer(c.toml)
        r.restore_when_closed()
        r.shutdown()
        c.runs = False
        check(wait(lambda: not r._thread.is_alive()) and len(c.left()) == 2, "the Mod Loader closes first: the backups wait for its next start")
        c.restorer(c.toml).restore_when_closed()
        check(c.text() == OWN, "which puts them back")

        c = Case(tmp, "older", side=False)   # (a backup from before netplay_remote_port was changed)
        with open(os.path.join(c.data, O.BACKUP), "w", encoding="utf-8") as f:
            json.dump({"path": c.toml, "lines": {k: v for k, v in LINES.items() if k != "netplay_remote_port"}}, f)
        c.restorer().restore_when_closed()
        check("netplay_remote_port = 47662" in c.text() and "netplay_enabled = false" in c.text(), "an older backup puts back only its own lines")

        c = Case(tmp, "bad")
        for p in c.left():
            with open(p, "w") as f:
                f.write("{not json")
        c.restorer(c.toml).restore_when_closed()
        check(c.text() == CHANGED and not c.left() and os.path.exists(os.path.join(c.data, O.BACKUP + ".bad")),
              "a damaged backup is set aside and stops nothing")

        c = Case(tmp, "odd", data=False)
        with open(O.side_backup(c.toml), "w") as f:
            json.dump({"path": "x", "lines": {"netplay_ip": "fullscreen = true", "netplay_name": "netplay_name = 1\nx = 2"}}, f)
        c.put('netplay_ip = "9.9.9.9"\nnetplay_name = "Me"\nfullscreen = false\n')
        c.restorer(c.toml).restore_when_closed()
        check(c.text() == "fullscreen = false\n", "a backup line that is not one line of its own key is not written")

        c = Case(tmp, "gone")
        shutil.rmtree(c.game)
        c.restorer(c.toml).restore_when_closed()
        check(not c.left(), "the old game was deleted: the backup goes, nothing is made")

        # the Mod Loader's own part: whose file it looks beside, and whether that game runs
        from modloader import modloader as ml
        c = Case(tmp, "[own] folder")
        exe = os.path.join(c.game, "harmonyrecomp-060.exe")   # (a renamed game)
        for p in (exe, os.path.join(c.game, "HoD Tools.exe")):   # (the tools beside the game always run: they don't count)
            open(p, "wb").close()
        asked, real = [], (ml.procs.exe_running, ml.gamepaths.build_family, ml.gamepaths.find_exe, ml.forkstamp.is_fork, ml.saved_exe)
        try:
            ml.procs.exe_running = lambda p: asked.append(os.path.basename(p)) or p == exe
            check(ml._old_running(c.toml) and asked == ["harmonyrecomp-060.exe"], "a renamed game that runs counts as running")
            ml.procs.exe_running = lambda p: p != exe
            check(not ml._old_running(c.toml), "and closed when it is closed")
            ml.saved_exe, ml.gamepaths.find_exe = lambda: exe, lambda *a: None
            ml.gamepaths.build_family = lambda p: "harmonyrecomp"
            ml.forkstamp.is_fork = lambda p: False
            check(ml._old_tomls() == [c.toml], "it looks beside the chosen game's file")
            ml.forkstamp.is_fork = lambda p: True
            check(ml._old_tomls() == [], "never beside OpenHoD's")
        finally:
            ml.procs.exe_running, ml.gamepaths.build_family, ml.gamepaths.find_exe, ml.forkstamp.is_fork, ml.saved_exe = real

        check(roomsetup.setup_diff({"c": [], "m": []}, {"c": [], "m": [["a", "h", "A"]]}) == ["you don't have A"], "the words of a room (roomsetup.py)")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print("\n%s" % ("all passed" if not FAILS else "%d FAILED" % len(FAILS)))
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
