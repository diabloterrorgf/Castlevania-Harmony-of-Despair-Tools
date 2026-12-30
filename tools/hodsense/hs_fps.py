"""Game speed without focus (B-game-slow-unfocused, 2026-12-13).

Windows 11 throttles a process whose window is not in front: once the window is covered or minimized its
timeBeginPeriod(1) is ignored (every Sleep(1) lasts a 15.6 ms system tick: the runtime's guest vblank thread and the
guest's own delays), and a background process may get EcoQoS (low clock, efficiency cores). Game-sense never takes
focus, so every test game ran that way. The fix opts the game process out of both
(SetProcessInformation(ProcessPowerThrottling), control = EXECUTION_SPEED | IGNORE_TIMER_RESOLUTION, state = 0):
the proxy does it at boot (tools/hodproxy/powerqos.h), OpenHoD in its own source, and the launch here for any game
it starts (a game without either). HOD_POWER_THROTTLE=default in the setup's env leaves Windows' choice everywhere
(the kit's "before" case). Not a priority change: the priority class is never touched.

The `fps S` kit step: the game's frames per second over S wall seconds, from the stage clock (stage manager +0x50,
seconds of game time at 60 frames a second), with the window as it is or minimized first without activating it
(SW_SHOWMINNOACTIVE: no focus taken, nothing raised; it stays minimized). Also the process's throttling state.
"""
import ctypes
import os
import sys
from ctypes import wintypes as wt

PROCESS_POWER_THROTTLING = 4          # PROCESS_INFORMATION_CLASS ProcessPowerThrottling
EXECUTION_SPEED = 0x1                 # PROCESS_POWER_THROTTLING_EXECUTION_SPEED
IGNORE_TIMER_RESOLUTION = 0x4         # PROCESS_POWER_THROTTLING_IGNORE_TIMER_RESOLUTION (Windows 11)
PROCESS_SET_INFORMATION = 0x0200
PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
SW_SHOWMINNOACTIVE = 7
FPS_WINDOWS = ("as_is", "minimized")
SETTLE_S = 2.0                        # (after minimizing: Windows applies the background state, then the span starts)


class _State(ctypes.Structure):       # PROCESS_POWER_THROTTLING_STATE
    _fields_ = [("version", wt.ULONG), ("control", wt.ULONG), ("state", wt.ULONG)]


def wanted(env):
    """The setup's env (dict or None) -> opt the game out? (yes unless HOD_POWER_THROTTLE is "default"),
    the same rule as powerqos.h's wanted()."""
    v = (env or {}).get("HOD_POWER_THROTTLE")
    return not (isinstance(v, str) and v.lower() == "default")


def _k32():
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.OpenProcess.argtypes = [wt.DWORD, wt.BOOL, wt.DWORD]
    k.OpenProcess.restype = wt.HANDLE
    k.CloseHandle.argtypes = [wt.HANDLE]
    for f in (k.SetProcessInformation, k.GetProcessInformation):
        f.argtypes = [wt.HANDLE, ctypes.c_int, ctypes.c_void_p, wt.DWORD]
        f.restype = wt.BOOL
    return k


def optout(pid):
    """Opts game pid out of power throttling (both kinds; execution speed alone where Windows refuses the timer
    flag). -> (mask applied or 0, text)."""
    k = _k32()
    h = k.OpenProcess(PROCESS_SET_INFORMATION, False, int(pid))
    if not h:
        return 0, "power throttling: pid %d not opened (error %d)" % (pid, ctypes.get_last_error())
    try:
        err = 0
        for m in (EXECUTION_SPEED | IGNORE_TIMER_RESOLUTION, EXECUTION_SPEED):
            s = _State(1, m, 0)
            if k.SetProcessInformation(h, PROCESS_POWER_THROTTLING, ctypes.byref(s), ctypes.sizeof(s)):
                return m, "power throttling: pid %d opted out (%s)" % (
                    pid, "execution speed + timer resolution" if m & IGNORE_TIMER_RESOLUTION else "execution speed only")
            err = ctypes.get_last_error()
        return 0, "power throttling: pid %d refused (error %d)" % (pid, err)
    finally:
        k.CloseHandle(h)


def state(pid):
    """{"control", "state", "timer_kept", "speed_kept"} of game pid's power throttling, or None (unreadable).
    timer_kept / speed_kept: that kind is decided by the process and not throttled."""
    k = _k32()
    h = k.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, int(pid))
    if not h:
        return None
    try:
        s = _State(1, 0, 0)
        if not k.GetProcessInformation(h, PROCESS_POWER_THROTTLING, ctypes.byref(s), ctypes.sizeof(s)):
            return None
        return dict(control=s.control, state=s.state,
                    timer_kept=bool(s.control & IGNORE_TIMER_RESOLUTION and not s.state & IGNORE_TIMER_RESOLUTION),
                    speed_kept=bool(s.control & EXECUTION_SPEED and not s.state & EXECUTION_SPEED))
    finally:
        k.CloseHandle(h)


def minimize(hwnd):
    """Minimizes the window without activating it (no focus taken, nothing raised). -> iconic after."""
    u = ctypes.WinDLL("user32")
    u.ShowWindow.argtypes = [wt.HWND, ctypes.c_int]
    u.IsIconic.argtypes = [wt.HWND]
    u.ShowWindow(hwnd, SW_SHOWMINNOACTIVE)
    return bool(u.IsIconic(hwnd))


def measure(clock, now, sleep, seconds):
    """Frames per second over `seconds` of wall time from a stage clock: clock() -> game seconds or None, now() ->
    wall seconds, sleep(s). -> {"fps", "clock0", "clock1", "wall"}; fps None without a clock at both ends."""
    t0, c0 = now(), clock()
    sleep(float(seconds))
    t1, c1 = now(), clock()
    w = t1 - t0
    fps = round(60.0 * (c1 - c0) / w, 1) if c0 is not None and c1 is not None and w > 0.2 else None
    return dict(fps=fps, clock0=c0, clock1=c1, wall=round(w, 3))


def selftest():
    assert wanted(None) and wanted({}) and wanted({"HOD_POWER_THROTTLE": "1"})
    assert not wanted({"HOD_POWER_THROTTLE": "default"}) and not wanted({"HOD_POWER_THROTTLE": "DEFAULT"})
    t = [0.0]
    r = measure(lambda: t[0] * 0.5, lambda: t[0], lambda s: t.__setitem__(0, t[0] + s), 10)   # (half speed)
    assert r["fps"] == 30.0 and r["wall"] == 10.0, r
    r = measure(lambda: None, lambda: t[0], lambda s: t.__setitem__(0, t[0] + s), 10)
    assert r["fps"] is None, r
    st = state(os.getpid())   # (this Python: readable, and nothing it decided by default)
    assert st is None or set(st) == {"control", "state", "timer_kept", "speed_kept"}, st
    print("hs_fps selftest: PASS")


if __name__ == "__main__":
    if sys.argv[1:] == ["--selftest"]:
        selftest()
