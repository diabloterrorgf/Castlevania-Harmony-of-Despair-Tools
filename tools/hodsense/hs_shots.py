"""Key-moment screenshots of a play run (test window B / user, 2026-12-06): a PrintWindow shot of the game window
(no focus, never a desktop grab), half size, into one folder a watcher can follow, named t<seconds>_<reason>.png,
each one also a line in shots.log there (tail it). At most `cap` shots per run, none within `gap` s of the last one
for the same reason. Reasons: hit (an HP drop over the threshold), stuck (a stalled or stuck move), death, boss (a
boss first seen), boss_dead.

Selftest: hodsense.py --selftest shots (a fake grab)."""
import os
import re
import time

SHOT_CAP = 40
SHOT_GAP = 2.0           # (s: no second shot for one reason within this)
SHOT_HIT_PCT = 5.0       # (% of max HP: a smaller hit takes no shot)
SHOT_KEEP = 5            # (the last shots of the cap are kept for death, boss and boss_dead, not hit or stuck)
KEY_REASONS = ("death", "boss", "boss_dead")


class Shots:
    def __init__(self, folder, pid=None, cap=SHOT_CAP, gap=SHOT_GAP, grab=None, log=None, now=time.monotonic):
        self.folder, self.pid, self.cap, self.gap = folder, pid, cap, gap
        self.grab, self.log, self.now = grab or self._grab, log, now
        self.taken, self.last, self.failed = [], {}, None

    def _grab(self):
        import hodsense as hs
        import winshot
        hwnd = hs.window_of_pid(self.pid) if self.pid else None
        if not hwnd:
            raise RuntimeError("no game window for pid %s" % self.pid)
        im = winshot.grab(hwnd)
        return im.resize((max(1, im.width // 2), max(1, im.height // 2)))

    def take(self, t, reason, note=""):
        """One shot at play time t (s) for reason; returns its path, or None (capped, too soon, or it failed)."""
        if len(self.taken) >= self.cap or (reason not in KEY_REASONS and
                                           len(self.taken) >= self.cap - min(SHOT_KEEP, self.cap // 2)):
            return None
        now = self.now()
        if reason in self.last and now - self.last[reason] < self.gap:
            return None
        self.last[reason] = now
        reason = re.sub(r"[^A-Za-z0-9_-]+", "_", reason)[:40]
        name = "t%07.1f_%s.png" % (max(0.0, t), reason)
        try:
            os.makedirs(self.folder, exist_ok=True)
            im = self.grab()
            path = os.path.join(self.folder, name)
            im.save(path)
            with open(os.path.join(self.folder, "shots.log"), "a", encoding="utf-8") as f:
                f.write("%7.1f  %-10s %s  %s\n" % (t, reason, name, note))
        except Exception as e:  # noqa: BLE001  (a shot never stops the run)
            if self.failed is None and self.log:
                self.log("  shots: no shot (%s); the run goes on" % e)
            self.failed = str(e)
            return None
        self.taken.append(dict(t=round(t, 1), reason=reason, file=name, note=note))
        if self.log:
            self.log("  shot %s: %s" % (reason, path))
        return path


def selftest():
    import shutil
    import tempfile
    print("hs_shots selftest")
    d = tempfile.mkdtemp()
    clock = [100.0]

    class Im:
        def save(self, p):
            open(p, "wb").write(b"png")
    try:
        sh = Shots(os.path.join(d, "x_shots"), grab=Im, now=lambda: clock[0], cap=4)
        assert sh.take(12.34, "hit", "hp 100 -> 80")
        assert sh.take(12.5, "hit") is None                  # (same reason within 2 s)
        assert sh.take(12.6, "boss")                         # (another reason: taken)
        clock[0] += 2.5
        assert sh.take(15.0, "hit") is None                  # (the last 2 of 4 kept for death/boss)
        assert sh.take(16.0, "death") and sh.take(16.1, "boss_dead")
        assert sh.take(20.0, "boss") is None                 # (cap 4)
        files = sorted(os.listdir(os.path.join(d, "x_shots")))
        assert files == ["shots.log", "t00012.3_hit.png", "t00012.6_boss.png", "t00016.0_death.png",
                         "t00016.1_boss_dead.png"], files
        lines = open(os.path.join(d, "x_shots", "shots.log"), encoding="utf-8").read().splitlines()
        assert len(lines) == 4 and "hp 100 -> 80" in lines[0], lines
        print("  ok   shots: named t<s>_<reason>.png, logged in shots.log, 2 s per reason, capped (last ones kept "
              "for death and boss)")

        def bad():
            raise RuntimeError("no game window")
        logs = []
        sb = Shots(os.path.join(d, "y"), grab=bad, log=logs.append)
        assert sb.take(1.0, "death") is None and sb.take(9.0, "stuck") is None and len(logs) == 1, logs
        print("  ok   a failing grab never stops the run (logged once)")
    finally:
        shutil.rmtree(d, ignore_errors=True)
    print("hs_shots selftest: all ok")
