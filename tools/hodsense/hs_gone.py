"""hodsense part: the end of the game under test, seen at once (`run`): GameWatch for a launch with one game, GamesWatch
for one with several (setup.ml_pads), where a crash of ANY of them fails the case that runs.

GameWatch keeps a handle of the game's process (it may ask for its end, nothing else), so the exit code and the exit
time stay readable after the game is gone and its process id can't be given to another process. crashed() is the
runner's question after every step and at the start of every case; poll() is asked inside a command's own waiting loops
(hs_scene.wait_until, hs_run.open_waiting, hs_api.pool_client) and raises GameGone there, so a wait ends when the game
does and not at its timeout.

A crash is the end of the process with an exception's exit code (0x80000000 and up), or with any other code but 0 that
no kit step asked for. The newest crash report since the watch began (logs\\crash_*.txt next to its log) is named with
it, but is no crash by itself: the game writes one for a fault its own code catches too, and plays on (crash_log.cpp
WriteReport). A game that closes normally (code 0: WM_CLOSE, Exit Game) is no crash.
[2026-12-16, oh_chars: the game crashed at 03:31:46 and 22 cases went on for 7 minutes on its dead process id]"""
import ctypes
import glob
import os
import threading
import time

ACTIVE = [None]   # the watch of the launch that runs (Runner sets it; None outside a kit run)
EVERY = 0.25      # (s: between two looks of poll(), which loops ask far more often)


class GameGone(RuntimeError):
    """The game under test crashed."""


def _process(pid):
    """(handle, look) of a running process, look() -> None while it runs, else (exit code, exit time s since 1970);
    (None, None) when there is no such process or this is not Windows."""
    if os.name != "nt":
        return None, None
    from ctypes import wintypes as wt
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.OpenProcess.restype, k.OpenProcess.argtypes = wt.HANDLE, (wt.DWORD, wt.BOOL, wt.DWORD)
    k.CloseHandle.argtypes = (wt.HANDLE,)
    k.WaitForSingleObject.argtypes = (wt.HANDLE, wt.DWORD)
    k.GetExitCodeProcess.argtypes = (wt.HANDLE, ctypes.POINTER(wt.DWORD))
    k.GetProcessTimes.argtypes = (wt.HANDLE,) + (ctypes.POINTER(wt.FILETIME),) * 4
    h = k.OpenProcess(0x100000 | 0x1000, False, int(pid))   # SYNCHRONIZE | PROCESS_QUERY_LIMITED_INFORMATION
    if not h:
        return None, None

    def look():
        if k.WaitForSingleObject(h, 0) != 0:   # (WAIT_OBJECT_0: it ended)
            return None
        code, t = wt.DWORD(), [wt.FILETIME() for _ in range(4)]
        k.GetExitCodeProcess(h, ctypes.byref(code))
        at = time.time()
        if k.GetProcessTimes(h, *[ctypes.byref(x) for x in t]):
            at = ((t[1].dwHighDateTime << 32) | t[1].dwLowDateTime) / 1e7 - 11644473600.0
        return code.value, at
    return (lambda: k.CloseHandle(h)), look


class GameWatch:
    """The end of one game. log: its log's path ("" unknown), asked each time: the game may make it later."""

    def __init__(self, pid, log=lambda: "", process=_process, now=time.time):
        self.pid, self.log, self.now, self.t0 = pid, log, now, now()
        self._close, self._look = process(pid)
        self.asked = False        # (a step closed the game, or may end it: its exit is no crash, whatever the code)
        self.crash, self._next = None, 0.0

    def close(self):
        if self._close:
            self._close()
        self._close = self._look = None

    def live(self):
        """Whether the process is watched and still runs."""
        return bool(self._look) and self._look() is None

    def ended(self):
        """Whether the process was watched and is gone, crashed or closed."""
        return bool(self._look) and self._look() is not None

    def _report(self):
        """The newest crash report written since the watch began, or None."""
        d = os.path.dirname(self.log() or "")
        files = glob.glob(os.path.join(d, "crash_*.txt")) if d else []
        new = [(os.path.getmtime(f), f) for f in files if os.path.getmtime(f) >= self.t0 - 1.0]
        return max(new) if new else None

    def crashed(self):
        """None, or {"pid", "at" (s since 1970), "code", "report", "text"}; the same one from then on."""
        if self.crash:
            return self.crash
        end = self._look() if self._look else None
        if end is None or end[0] == 0 or (self.asked and end[0] < 0x80000000):
            return None
        (code, at), rep = end, self._report()
        self.crash = dict(pid=self.pid, at=at, code=code, report=rep[1] if rep else None)
        self.crash["text"] = "the game (pid %d) crashed at %s (exit code 0x%08X%s)" % (
            self.pid, time.strftime("%H:%M:%S", time.localtime(at)), code,
            ", report %s" % os.path.basename(rep[1]) if rep else ", no crash report")
        return self.crash


KILLED = 0xFFFFFFFF   # (PowerShell's Stop-Process: an end from outside, no exception)


class GamesWatch:
    """The ends of every game of a launch with several (setup.ml_pads). pids: (fresh) -> {instance: pid of its newest game};
    fresh: from a new list of the PC's processes, which takes 0.3 s, so only where a game may have started.

    Any game that ends with another code than 0 is a crash of the case that runs, unless the step that ran may end it
    (`asked`: instance numbers, or ALL) or the case says so ("may_end": [2]). An exception's exit code is always a crash.
    A game started again takes its number's place, and is watched anew."""
    ALL = frozenset(range(1, 65))

    def __init__(self, pids, log=lambda n: "", process=_process, now=time.time):
        self.pids, self.log, self.process, self.now = pids, log, process, now
        self.games, self.asked, self.may_end = {}, frozenset(), frozenset()
        self.new, self.told, self.closed = [], [], []   # (crashes nobody has told yet; told ones of games not started again;
        self._next, self._lock = 0.0, threading.RLock()                        #  [text] of games that closed by themselves with code 0)

    def update(self, fresh=True):
        """Takes in the games that started since."""
        with self._lock:   # (the heal thread and a step's own threads poll too)
            self._update(fresh)

    def _update(self, fresh):
        for n, pid in sorted(self.pids(fresh).items()):
            w = self.games.get(n)
            if w and w.pid == pid:
                continue
            if w:
                self._end(n)      # (how the one before ended still counts)
                w.close()
            w = self.games[n] = GameWatch(pid, lambda n=n: self.log(n), self.process, self.now)
            if w._look is None and os.name == "nt":   # (listed as running a moment ago)
                self.new.append(dict(n=n, pid=pid, text="instance %d: the game (pid %d) ended right after its start" % (n, pid)))
            self.told = [c for c in self.told if c["n"] != n]

    def _end(self, n):
        w = self.games[n]
        end = w._look() if w._look else None
        if end is None:
            return
        code = end[0]
        w.asked = n in self.asked or n in self.may_end
        if code == 0 and not w.asked:
            self.closed.append("instance %d (pid %d) closed by itself (exit code 0)" % (n, w.pid))
        elif code and w.asked and (code == KILLED or code < 0x80000000):
            self.closed.append("instance %d (pid %d) was ended (exit code 0x%X) by a step or script that may do that" % (n, w.pid, code))
        elif code and w.crashed():
            self.new.append(dict(w.crash, n=n, text="instance %d: %s" % (n, w.crash["text"])))
        w.close()                 # (looked at once: it has no _look any more)

    def look(self, fresh=True):
        """Looks at every game -> the crashes nobody has told yet."""
        with self._lock:
            self._update(fresh)
            for n in sorted(self.games):
                self._end(n)
            return self.new

    def live(self):
        """The instances whose games run (none: nothing to wait for)."""
        return [n for n, w in sorted(self.games.items()) if w.live()]

    def crashed(self):
        """The first crash nobody has told yet, or None (poll and settle ask this)."""
        with self._lock:
            self._update(False)
            for n in sorted(self.games):
                self._end(n)
            return self.new[0] if self.new else None

    def ended(self):
        """Whether games were watched and none runs any more."""
        return bool(self.games) and not self.live()

    @property
    def crash(self):
        return self.new[0] if self.new else None

    def tell(self):
        """The crashes are in a result now: waits go on, and cases that need those games know it by `told`."""
        self.told, self.new = self.told + self.new, []

    def close(self):
        for w in self.games.values():
            w.close()
        self.games = {}


def settle(seconds=1.5):
    """Waits up to seconds for a game that is going down to be gone (raises GameGone); returns at once outside a run."""
    end = time.monotonic() + seconds
    while ACTIVE[0] is not None and ACTIVE[0].live() and time.monotonic() < end:
        ACTIVE[0]._next = 0.0
        poll()
        time.sleep(0.1)


def poll():
    """Raises GameGone when the game of the running launch has crashed. Cheap: looks every EVERY seconds at most."""
    w = ACTIVE[0]
    if w is None:
        return
    t = time.monotonic()
    if t < w._next and not w.crash:
        return
    w._next = t + EVERY
    c = w.crashed()
    if c:
        raise GameGone(c["text"])
