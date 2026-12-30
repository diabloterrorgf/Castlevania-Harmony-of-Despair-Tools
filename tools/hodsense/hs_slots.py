"""hodsense part: two or more game tests at the same time (`run`), each in a slot of its own.

A slot is one run's own copy folder, pad port and place in the count of pads, memory and disk. The shared test lock on
the Desktop stays what it was (one session holds it); the slots are what several `run` processes of that session share.

  slot 1     <copy_dir>/game and /kit, pad port 47615: exactly what the only run always had
  slot n     <copy_dir>_n/game and /kit, pad port 47618 + n. Online kits run in slot 1 only: Windows asks its firewall
             question once per exe that listens on the network, and slot 1's was answered long ago

A run takes a slot by a lock the system holds for the process on <slots_dir>/slot_<n>.lock: it is gone the moment the
process is, also after a crash or a kill, so a slot is never left taken. Beside it, slot_<n>.json says who has it (pid,
kit, pads) and lists every process the run started, each with its start time and its exe. The next run that looks at
the slots ends what a dead run left: only processes in that list whose start time and exe still match, so neither a
process id given to something else nor another run's game is ever touched.

Admission (refusal) is decided under one more lock, by the runs that are up now: how many (config "parallel",
default 2), their pads (4 in all; an online kit takes one per game), what only one run can use (the Windows Sandbox,
a kit's own files), free memory and disk, and runs that must be alone (a kit that measures frame time; `slots hold`).
With no other run up, nothing is refused that was not refused before.

merged() is the other half: results files and learned data two runs may write at the same moment."""
import contextlib
import ctypes
import hashlib
import importlib.util
import json
import os
import re
import shutil
import sys
import threading
import time

PADS = 4                 # (XInput's user slots)
PAD_PORT = 47615         # (slot 1's; slot n: PAD_PORT + 3 + n. 47616 is work/multi_instance/padd.py's own default)
PARALLEL = 2             # (runs at once; config "parallel")
GAME_GB = 3.0            # (one game: 2.4 GB in memory, measured 2026-12-20)
SPARE_GB = 6.0           # (memory left for everything else on the PC; config "parallel_spare_gb")
DISK_GB = 10.0           # (free where the copies go; a copy + kit is about 1 GB)
IS_WIN = os.name == "nt"


# ------------------------------------------------------------------------------------------------ file locks
class FileLock:
    """One lock file, held by this process until release() or its end. take() -> True, or False when another holds it."""

    def __init__(self, path):
        self.path, self.f = path, None

    def take(self):
        if self.f:
            return True
        os.makedirs(os.path.dirname(os.path.abspath(self.path)), exist_ok=True)
        f = open(self.path, "a+b")
        try:
            f.seek(0)
            if IS_WIN:
                import msvcrt
                msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(f.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            f.close()
            return False
        self.f = f
        return True

    def release(self):
        f, self.f = self.f, None
        if f:
            try:
                if IS_WIN:
                    import msvcrt
                    f.seek(0)
                    msvcrt.locking(f.fileno(), msvcrt.LK_UNLCK, 1)
            except OSError:
                pass
            f.close()


@contextlib.contextmanager
def held(path, wait=60.0, step=0.05):
    """The lock file `path` held for the with block; TimeoutError after `wait` s."""
    lk, end = FileLock(path), time.monotonic() + wait
    while not lk.take():
        if time.monotonic() > end:
            raise TimeoutError("%s is still held by another run after %g s" % (path, wait))
        time.sleep(step)
    try:
        yield
    finally:
        lk.release()


def slots_dir():
    """Where the slot files are: config "slots_dir", else work/hodsense_slots of the checkout the config file is in (a
    worktree run with the main checkout's config shares its lock file and results, so it must share its slots too)."""
    import hs_setup
    return os.path.abspath(hs_setup.CFG.get("slots_dir") or os.path.join(hs_setup.config_root(), "work", "hodsense_slots"))


def write_whole(path, data, wait=10.0, old=None):
    """`data` (bytes) becomes the file in one go (a temp file beside it, then os.replace): a reader never sees half. A
    reader that has it open for a moment is waited for. old: what the file must still hold (False when it does not)."""
    tmp = "%s.%d_%d.tmp" % (path, os.getpid(), threading.get_ident())
    with open(tmp, "wb") as f:
        f.write(data)
    end = time.monotonic() + wait
    while True:
        try:
            if old is not None and _read(path) != old:
                os.remove(tmp)
                return False
            os.replace(tmp, path)
            return True
        except PermissionError:
            if time.monotonic() > end:
                os.remove(tmp)
                raise
            time.sleep(0.05)


def guard(path):
    """held() on the lock that belongs to the file `path` (kept in slots_dir, so nothing appears beside the file)."""
    p = os.path.normcase(os.path.realpath(path))
    return held(os.path.join(slots_dir(), "file_%s_%s.lock" % (
        "".join(c if c.isalnum() else "_" for c in os.path.basename(p))[:40], hashlib.md5(p.encode("utf-8")).hexdigest()[:10])))


def merged(path, change):
    """change(bytes now in the file, b"" when there is none) -> the new bytes (None: leave it), with no other run between
    the read and the write. A change made meanwhile by something that takes no locks (an editor) is seen: again then."""
    with guard(path):
        for _ in range(20):
            old = _read(path)
            new = change(old)
            if new is None or new == old:
                return
            if write_whole(path, new, old=old):
                return
    raise OSError("%s keeps changing: not written" % path)


def _read(path):
    try:
        with open(path, "rb") as f:
            return f.read()
    except FileNotFoundError:
        return b""


def merge_json(path, change, **dump):
    """change(dict) edits the JSON object in `path` in place (a broken one counts as {}; it is kept beside as .broken),
    as merged() does."""
    def new(old):
        try:
            d = json.loads(old.decode("utf-8")) if old.strip() else {}
        except ValueError:
            d = {}
            with open(path + ".broken", "wb") as f:
                f.write(old)
        change(d)
        return json.dumps(d, **(dump or {"indent": 1})).encode("utf-8")
    merged(path, new)


def merge3(base, mine, now):
    """What `now` becomes when this run's changes go in: base is what it read, mine what it has. A value it changed is
    its own, one it left alone is `now`'s, one it took out is gone; objects are merged key by key."""
    if mine == base:
        return now
    if not (isinstance(mine, dict) and isinstance(now, dict)):
        return mine
    base = base if isinstance(base, dict) else {}
    out = {k: v for k, v in now.items() if k in mine or k not in base}
    for k, v in mine.items():
        if k not in base or v != base[k]:
            out[k] = merge3(base.get(k), v, now[k]) if k in now else v
    return out


def save_changes(path, base, mine, **dump):
    """The JSON object `mine`, read earlier from `path` as `base`, written back with only this run's changes."""
    def change(d):
        new = merge3(base, mine, dict(d))
        d.clear()
        d.update(new)
    merge_json(path, change, **dump)


# ------------------------------------------------------------------------------------------------ processes
def _k32():
    from ctypes import wintypes as wt
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.OpenProcess.restype, k.OpenProcess.argtypes = wt.HANDLE, (wt.DWORD, wt.BOOL, wt.DWORD)
    k.CloseHandle.argtypes = (wt.HANDLE,)
    k.TerminateProcess.argtypes = (wt.HANDLE, wt.UINT)
    k.WaitForSingleObject.argtypes = (wt.HANDLE, wt.DWORD)
    k.GetProcessTimes.argtypes = (wt.HANDLE,) + (ctypes.POINTER(wt.FILETIME),) * 4
    k.QueryFullProcessImageNameW.argtypes = (wt.HANDLE, wt.DWORD, wt.LPWSTR, ctypes.POINTER(wt.DWORD))
    return k


def _handle_info(k, h):
    """(start time as Windows counts it, exe path) of an open process handle; None when it has ended."""
    from ctypes import wintypes as wt
    if k.WaitForSingleObject(h, 0) == 0:
        return None
    t = [wt.FILETIME() for _ in range(4)]
    if not k.GetProcessTimes(h, *[ctypes.byref(x) for x in t]):
        return None
    n, buf = wt.DWORD(32768), ctypes.create_unicode_buffer(32768)
    if not k.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(n)):
        return None
    return (t[0].dwHighDateTime << 32) | t[0].dwLowDateTime, buf.value


def identity(pid):
    """(start time, exe path) of the running process pid, or None. The pair names one process for good: a process id
    alone is given to another process once the first is gone."""
    if not pid:
        return None
    if not IS_WIN:
        return None
    k = _k32()
    h = k.OpenProcess(0x100000 | 0x1000, False, int(pid))   # SYNCHRONIZE | PROCESS_QUERY_LIMITED_INFORMATION
    if not h:
        return None
    try:
        return _handle_info(k, h)
    finally:
        k.CloseHandle(h)


def same_path(a, b):
    return os.path.normcase(os.path.abspath(a)) == os.path.normcase(os.path.abspath(b))


def end(pid, start=None, exe=None, wait=15.0):
    """Ends process pid when it is the one meant: its start time is `start` and its exe `exe` (one of them at least).
    -> "ended", "gone" (it runs no more), "other" (the id belongs to another process now: not touched), "stays"."""
    if start is None and not exe:
        raise ValueError("end(%s): needs the start time or the exe" % pid)
    k = _k32()
    h = k.OpenProcess(0x100000 | 0x1000 | 0x0001, False, int(pid))   # ... | PROCESS_TERMINATE
    if not h:
        return "stays" if identity(pid) else "gone"
    try:   # (the handle keeps the id from being given away between the look and the end)
        info = _handle_info(k, h)
        if info is None:
            return "gone"
        if (start is not None and info[0] != start) or (exe and not same_path(info[1], exe)):
            return "other"
        if not k.TerminateProcess(h, 1) and k.WaitForSingleObject(h, 0) != 0:
            return "stays"
        return "ended" if k.WaitForSingleObject(h, int(wait * 1000)) == 0 else "stays"
    finally:
        k.CloseHandle(h)


def xinput():
    """The XInput user slots (1-4) that hold a pad now."""
    if not IS_WIN:
        return []
    xi = ctypes.WinDLL("xinput1_4")
    buf = ctypes.create_string_buffer(16)
    return [u + 1 for u in range(PADS) if xi.XInputGetState(u, buf) == 0]


def free_gb():
    """Free physical memory, in GB."""
    if not IS_WIN:
        return 1e9

    class MS(ctypes.Structure):
        _fields_ = [("n", ctypes.c_uint32), ("load", ctypes.c_uint32)] + [
            (x, ctypes.c_uint64) for x in ("total", "avail", "tpage", "apage", "tv", "av", "ext")]
    m = MS(n=ctypes.sizeof(MS))
    ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m))
    return min(m.avail, m.apage) / 2.0 ** 30


# ------------------------------------------------------------------------------------------------ admission
GAME_EXE = None   # (test_hs_slots gives its stand-ins a name of their own, so that no real launch or Mod Loader takes them for a
#                   game that is up)


def _names(kept=[]):
    """hodlib/buildtarget.py of the tools this file is part of (by its path: a run puts its kit's own tools into sys.path)."""
    if not kept:
        path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "hodlib", "buildtarget.py")
        if os.path.isfile(path):
            spec = importlib.util.spec_from_file_location("hs_buildtarget", path)
            kept.append(importlib.util.module_from_spec(spec))
            spec.loader.exec_module(kept[0])
        else:   # (compiled into one program)
            from hodlib import buildtarget
            kept.append(buildtarget)
    return kept[0]


def game_names():
    """The file names a game can run under: OpenHoD.exe, and the one of the installs from before 1.0.0."""
    return (GAME_EXE,) if GAME_EXE else _names().exe_names()


def game_exe(folder):
    """The game's program in an install or copy, whichever of the two names it has (the new one while none is there)."""
    paths = [os.path.join(folder, n) for n in game_names()]
    return next((p for p in paths if os.path.isfile(p)), paths[0])


def both_programs(exe):
    """[exe, and the game's program under its other name in the same folder]: an update or Roll back in a run changes the name.
    Just [exe] when that isn't the game's program."""
    d, n = os.path.split(str(exe))
    names = game_names()
    if n.lower() not in [x.lower() for x in names]:
        return [exe]
    return [exe] + [os.path.join(d, x) for x in names if x.lower() != n.lower()]


def game_toml(folder):
    """The settings file the game in this folder reads (hodlib/gamepaths.game_config_path)."""
    b = _names()
    new, old = os.path.join(folder, b.CONFIG), os.path.join(folder, b.OLD_CONFIG)
    return old if b.old_name(game_exe(folder)) or (os.path.isfile(old) and not os.path.isfile(new)) else new


def today(path):
    """A path a kit or an earlier note names: when nothing is there, the same file under its other name (OpenHoD.exe, .toml, .log,
    .map for harmonyrecomp's, and back)."""
    path = str(path or "")
    if not path or os.path.exists(path):
        return path
    d, n = os.path.split(path)
    b = _names()
    for a, c in ((b.OLD_FOLDER, b.FOLDER), (b.FOLDER, b.OLD_FOLDER)):
        if n.lower().startswith(a.lower()):
            other = os.path.join(d, c + n[len(a):])
            if os.path.exists(other):
                return other
    return path
ONLINE = "online play"   # (the Mod Loader's games 1-4 and online starts: their pipe numbers and ports are fixed)
SANDBOX = "the Windows Sandbox"


def need(pads=1, games=1, alone=None, uses=(), only=None, writes=(), keeps=()):
    """What a run asks for. alone: "" / None, or the reason it must be the only one. uses: names of things only one run
    can have at a time. writes: files its set-up makes anew; keeps: those of them it reads again later, so no other run
    may make them meanwhile. only: the one slot it can run in (a kit whose scripts name slot 1's folder)."""
    return {"pads": int(pads), "games": int(games), "alone": alone or "", "uses": sorted(set(uses)), "only": only,
            "writes": sorted(set(writes)), "keeps": sorted(set(keeps))}


def refusal(ask, live, most=PARALLEL, mem=None, disk=None, spare=SPARE_GB, foreign=0):
    """None when a run asking for `ask` may start beside the runs in `live` (their slot_<n>.json), else why not. With
    nothing live: always None (the set-up's own checks say the rest, as they always did)."""
    if not live:
        return None
    who = lambda r: "%s (slot %s, pid %s)" % (r.get("kit") or "a run", r.get("slot"), r.get("pid"))   # noqa: E731
    for r in live:
        if r.get("alone") or "pads" not in r:   # (a slot file that can't be read: nothing is known, so nothing beside it)
            return "%s runs alone: %s" % (who(r), r.get("alone") or "its slot file can't be read")
    if ask["alone"]:
        return "this run must be alone (%s), and %s is up" % (ask["alone"], ", ".join(map(who, live)))
    if len(live) >= most:
        return "%d runs at once are the most here (config \"parallel\"): %s" % (most, ", ".join(map(who, live)))
    for r in live:
        both = sorted(set(ask["uses"]) & set(r.get("uses") or ()))
        if both:
            return "%s uses %s, which only one run can" % (who(r), " and ".join(both))
        both = sorted(set(ask["keeps"]) & set(r.get("writes") or ()) | set(ask["writes"]) & set(r.get("keeps") or ()))
        if both:
            return "%s makes or reads the same file: %s" % (who(r), ", ".join(both))
        if ask["only"] and r.get("slot") == ask["only"]:
            return "this run works only in slot %d, which %s has" % (ask["only"], who(r))
    pads = sum(r["pads"] for r in live)
    if ask["pads"] and pads + foreign + ask["pads"] > PADS:   # (software pads take no XInput slot: 0)
        return "pads: %d needed, %d of %d in use%s" % (ask["pads"], pads + foreign, PADS,
                                                      " (%d not a run's)" % foreign if foreign else "")
    if mem is not None and mem < ask["games"] * GAME_GB + spare:
        return "memory: %.1f GB free, %.1f needed (%d game(s) of %.0f GB and %.0f to spare)" % (
            mem, ask["games"] * GAME_GB + spare, ask["games"], GAME_GB, spare)
    if disk is not None and disk < DISK_GB:
        return "disk: %.1f GB free, %.0f needed" % (disk, DISK_GB)
    return None


class Claim:
    """A slot this process holds. child(pid, what) puts a started process on its list; give_back() frees the slot."""

    def __init__(self, n, lock, path, info):
        self.n, self.lock, self.path, self.info = n, lock, path, info
        self.mutex = threading.RLock()

    def _save(self):
        write_whole(self.path, json.dumps(self.info, indent=1).encode("utf-8"))

    def note(self, **kw):
        with self.mutex:
            self.info.update(kw)
            self._save()

    def child(self, pid, what, exe=None):
        """Process pid was started by this run (or by something it started). Cheap when it is on the list already.
        exe: what it must run (the pid came from a look a moment ago)."""
        with self.mutex:
            got = identity(pid)
            if got is None or (exe and not same_path(got[1], exe)) or any(c["pid"] == pid and c["start"] == got[0] for c in self.info["children"]):
                return
            self.info["children"].append({"pid": int(pid), "start": got[0], "exe": got[1], "what": what})
            self._save()

    def be_alone(self, why):
        """This run turns out to need to be alone: True when no other is up (none starts beside it from then on)."""
        folder = os.path.dirname(self.path)
        with held(os.path.join(folder, "admit.lock")):
            if others(folder, self.n):
                return False
            self.note(alone=why)
            return True

    def give_back(self, last=None, log=print):
        """The slot is free again. Under the admission's lock: a look at the slots never sees half of it. last() is called
        under it too when no other run is up (the Desktop lock goes with the last run). Whatever this run started and
        its own end did not stop (Ctrl+C in a start, a failed stop) is ended first; what can't be ended keeps the slot
        file, so the next run that looks tries again, and the Desktop lock stays."""
        if self.lock.f is None:
            return
        left = True
        try:
            with self.mutex:
                left = clear_dead(self.path, log, why="left running by this run", remove=False)
        except Exception as e:   # noqa: BLE001  (the slot goes back whatever happens)
            log("slot %d: clean-up failed, the slot file stays: %s" % (self.n, e))
            left = False
        try:
            with held(os.path.join(os.path.dirname(self.path), "admit.lock")):
                if left:   # (file and lock together, under admit.lock: a look sees a run or a free slot)
                    try:
                        os.remove(self.path)
                    except OSError:
                        pass
                self.lock.release()
                if last and left and not others(os.path.dirname(self.path), self.n):
                    last()
        except TimeoutError:
            self.lock.release()
            log("slot %d: the admission's lock stayed held: the Desktop lock was not looked at" % self.n)


def others(folder, n):
    """Whether a slot other than n is held now, or keeps a process of a dead run that can't be ended (the caller holds
    admit.lock)."""
    stuck = []
    live, free = look(folder, stuck.append)
    for lk in free.values():
        lk.release()
    return any(r["slot"] != n for r in live) or any(s.endswith(NOT_USED) for s in stuck)


MINE = [None]   # (the claim of the run in this process: set by run_kit)


def child(pid, what, exe=None):
    """MINE's child(), nothing without a slot (a Setup used on its own). Never fails a launch."""
    if MINE[0] and pid:
        try:
            MINE[0].child(pid, what, exe)
        except OSError:
            pass


def note_pads(slots):
    """The XInput slots of this run's own pads go into its slot file (they are nobody's foreign pads)."""
    if MINE[0]:
        MINE[0].note(xinput=sorted(slots))


@contextlib.contextmanager
def setting_up(log=print, wait=3000.0):
    """One run sets up at a time: the kits' make scripts write the same files (194 kits make one test level under one
    name), and the Mod Loader's builds share folders. Held from a launch's prepare until its pads are in, never while a
    game is played. Nothing to wait for without a slot."""
    if not MINE[0]:
        yield
        return
    lk, end_at, said = FileLock(os.path.join(os.path.dirname(MINE[0].path), "setup.lock")), time.monotonic() + wait, False
    while not lk.take():
        if not said:
            log("waiting for the other run's set-up")
            said = True
        if time.monotonic() > end_at:
            raise TimeoutError("the other run's set-up took over %d minutes" % (wait / 60))
        time.sleep(0.2)
    try:
        yield
    finally:
        lk.release()


def suffix():
    """What a file of one run's own gets in its name ("" in slot 1 and outside a run): also in the commands it starts."""
    n = os.environ.get("HODSENSE_SLOT") or "1"
    return "" if n == "1" else "_" + n


def slot_copy_dir(base, n):
    return base if n == 1 else "%s_%d" % (base, n)


def pad_port(n):
    return PAD_PORT if n == 1 else PAD_PORT + 3 + n


NOT_USED = "could not be ended: not used"


def _info(path):
    for _ in range(5):   # (a read may meet the moment the file is replaced)
        try:
            b = _read(path)
            if not b:
                return {}
            d = json.loads(b.decode("utf-8"))
            return d if isinstance(d, dict) else {}
        except (OSError, ValueError):
            time.sleep(0.02)
    return {}


def _games_of(exe):
    import hs_setup
    return hs_setup._pids_of(exe)


def clear_dead(path, log, ender=end, games=_games_of, why="left by a dead run", remove=True):
    """The slot file of a run that is gone (the caller holds its lock): what that run started and left running is ended,
    each only when its start time and exe are still the listed ones. Games that came up in its copy folder after it took
    the slot are its own too (one its Mod Loader or fast start was just making). True when nothing of it is left (the
    file goes then, unless remove is False)."""
    info, ok = _info(path), True

    def stop(c):
        try:
            got = ender(c["pid"], c["start"], c["exe"])
        except (KeyError, TypeError, ValueError):
            return True
        if got in ("ended", "stays"):
            log("slot %s (%s, pid %s): its %s pid %d %s" % (
                why, info.get("kit"), info.get("pid"), c.get("what"), c["pid"], got))
        return got != "stays"
    kids = [c for c in info.get("children") or [] if isinstance(c, dict)]
    for c in sorted(kids, key=lambda c: str(c.get("what")).startswith("game")):   # (first what could still start a game)
        ok = stop(c) and ok
    if info.get("exe") and info.get("pid_start"):
        info["exe"] = today(info["exe"])
        for pid in games(info["exe"]):
            got = identity(pid)
            if got and got[0] >= info["pid_start"]:
                ok = stop({"pid": pid, "start": got[0], "exe": info["exe"], "what": "game"}) and ok
    if ok and remove:
        try:
            os.remove(path)
        except FileNotFoundError:
            pass
    return ok


def look(folder, log=print, most=None):
    """(live runs' slot files, {n: held FileLock} of the free slots). The caller releases the locks it does not keep."""
    live, free = [], {}
    ns = set(range(1, (most or PARALLEL) + 1))
    for f in os.listdir(folder) if os.path.isdir(folder) else ():   # (a run started under a higher setting counts too)
        if f.startswith("slot_") and f.endswith(".lock") and f[5:-5].isdigit():
            ns.add(int(f[5:-5]))
    for n in sorted(ns):
        lk, path = FileLock(os.path.join(folder, "slot_%d.lock" % n)), os.path.join(folder, "slot_%d.json" % n)
        if not lk.take():
            live.append(dict(_info(path), slot=n))
        elif clear_dead(path, log):
            free[n] = lk
        else:
            lk.release()
            log("slot %d: a process of a dead run %s" % (n, NOT_USED))
    return live, free


def foreign_pads(live, now=None):
    """How many pads are in that no run plugged (the user's own controller). 0 while a run has not said yet which of the
    pads are its own: those would look foreign."""
    if any(r.get("pads") and not r.get("xinput") for r in live):
        return 0
    mine = {x for r in live for x in r.get("xinput") or ()}
    return len(set(xinput() if now is None else now) - mine)


def claim(ask, kit="", folder=None, base=None, most=None, spare=SPARE_GB, wait=0.0, log=print, step=2.0,
          mem=None, pads=None, usable=lambda n: None, sleep=time.sleep):
    """A Claim for a run asking for `ask`, waited for up to `wait` s; RuntimeError (why) when there is none.
    base: slot 1's copy folder. mem(): the free memory in GB (free_gb unless given). usable(n) -> why slot n can't be used although nobody holds it, or None."""
    folder, most = folder or slots_dir(), max(1, int(most or PARALLEL))
    end_at, said = time.monotonic() + wait, None
    while True:
        why = None
        with held(os.path.join(folder, "admit.lock")):
            live, free = look(folder, log, most)
            got = None
            try:
                disk = None
                if base:
                    d = os.path.abspath(base)
                    while not os.path.isdir(d):
                        d = os.path.dirname(d)
                    disk = shutil.disk_usage(d).free / 2.0 ** 30
                why = refusal(ask, live, most, (mem or free_gb)(), disk, spare, foreign_pads(live, pads))
                if not why:
                    bad = []
                    for n in sorted(free):
                        if n > most or (ask["only"] and n != ask["only"]):
                            continue
                        w = usable(n)
                        if w:
                            bad.append(w)
                            continue
                        me = identity(os.getpid()) or (None, None)
                        info = {"slot": n, "pid": os.getpid(), "pid_start": me[0], "kit": kit, "pads": ask["pads"],
                                "games": ask["games"], "alone": ask["alone"], "uses": ask["uses"], "xinput": [],
                                "writes": ask["writes"], "keeps": ask["keeps"],
                                "exe": game_exe(os.path.join(slot_copy_dir(base, n), "game")) if base else None,
                                "since": time.strftime("%Y-%m-%d %H:%M:%S"), "children": []}
                        got = Claim(n, free[n], os.path.join(folder, "slot_%d.json" % n), info)
                        got._save()
                        return got
                    why = "; ".join(bad) or "no free slot"
            finally:
                for n, lk in free.items():
                    if not (got and n == got.n):
                        lk.release()
        left = end_at - time.monotonic()
        if left <= 0:
            raise RuntimeError("no slot for this run: %s" % why)
        if why != said:
            log("waiting for a slot (%d min at most): %s" % (round(left / 60.0), why))
            said = why
        sleep(min(step, max(0.05, left)))


def describe(folder=None):
    """The lines of `hodsense.py slots`."""
    folder = folder or slots_dir()
    with held(os.path.join(folder, "admit.lock")):
        out = []
        live, free = [], {}
        try:
            live, free = look(folder, out.append)
        finally:
            for lk in free.values():
                lk.release()
    for r in live:
        out.append("slot %d: %s, pid %s since %s, pads %s%s%s%s" % (
            r["slot"], r.get("kit"), r.get("pid"), r.get("since"), r.get("pads"),
            " (XInput %s)" % ",".join(map(str, r["xinput"])) if r.get("xinput") else "",
            ", uses " + ", ".join(r["uses"]) if r.get("uses") else "", ", ALONE: " + r["alone"] if r.get("alone") else ""))
    return out + ["slot %d: free" % n for n in sorted(free)]


def hold(cmd, why, name, wait=0.0, log=print):
    """`hodsense.py slots hold`: runs a command that is no kit (the Android emulator) as a run that must be alone."""
    import subprocess
    c = claim(need(pads=0, games=0, alone=why), name, wait=wait, log=log)
    try:
        log("slot %d held for %s" % (c.n, name))
        p = subprocess.Popen(cmd)
        c.child(p.pid, name)
        return p.wait()
    finally:
        c.give_back()


# ------------------------------------------------------------------------------------------------ what a kit needs
LEVEL_MAKERS = {"mklevel_mp.py", "mklevel_mi.py"}   # (they write one level file, read again at once: setting_up)
SPEED_SCRIPTS = ("hs_prof.py", "procmem.py")
SPEED_TEXT = re.compile(rb"far_pictures|ms_a_frame|frame_ms")   # (in a kit's own script: it times frames)
SPEED_EXPR = re.compile(r"ms_a_frame|\[\s*['\"]fps['\"]\s*\](?:\s*or\s*0\s*\))?\s*>=?\s*(\d+)")


def _steps(x):
    """Every dict inside a kit's cases (steps, the steps in them, expects)."""
    if isinstance(x, dict):
        yield x
        for v in x.values():
            yield from _steps(v)
    elif isinstance(x, list):
        for v in x:
            yield from _steps(v)


def measures_speed(launches):
    """Why these launches' numbers mean nothing with another game running beside theirs, or None."""
    for ln in launches:
        for c in ln.get("cases") or ():
            for st in _steps([c.get("steps"), c.get("expect")]):
                why = "a step reads frames a second" if "fps" in st else None
                argv = " ".join(map(str, st["run"])) if isinstance(st.get("run"), list) else ""
                why = why or next(("a step runs %s" % s for s in SPEED_SCRIPTS if s in argv), None)
                if st.get("api") == "drawing.far_pictures":
                    why = why or "a step times the drawing"
                m = SPEED_EXPR.search(st["expr"]) if isinstance(st.get("expr"), str) else None
                if m and (not m.group(1) or int(m.group(1)) >= 20):
                    why = why or "an expect compares the frame time"
                if why:
                    return "measures speed: %s (case %s)" % (why, c.get("id"))
    return None


def alone_warning(kit):
    """--check's question to a kit that measures speed and says nothing about it, or None."""
    why = None if "alone" in kit else measures_speed(kit["launches"])
    return why and ("%s: it runs alone (never beside another run). Say so: \"alone\": \"<why>\", or \"alone\": false "
                    "when another game beside it can't change a result" % why)


def kit_need(kit, setups, launches, base):
    """What `run` of this kit asks for. setups: the launches' whole setups (hs_run.launch_setup), base: the folder the
    kit's relative paths start at."""
    import hs_setup

    def p(x):
        return os.path.normcase(os.path.normpath(x if os.path.isabs(x) else os.path.join(base, x)))

    def scripts(argv):
        return [p(x) for x in argv if isinstance(x, str) and x.lower().endswith(".py")]
    said = kit.get("alone")
    alone = [said if isinstance(said, str) else "the kit says so"] if said else \
        [w for w in [measures_speed(launches)] if w and said is None]
    uses, writes, keeps, pads, games, only = {"the kit %s" % p(kit["_path"])}, set(), set(), 0, 1, None
    cases, ran = json.dumps([ln.get("cases") for ln in launches]), []
    for st in _steps([ln.get("cases") for ln in launches]):
        ran += scripts(st["run"]) if isinstance(st.get("run"), list) else []
        if any(str(k).startswith(("box", "with_box")) for k in st):
            uses |= {SANDBOX, ONLINE}
    if "steam_sandbox" in cases:
        uses |= {SANDBOX, ONLINE}
    for s, ln in zip(setups, launches):
        env, src = s.get("env") or {}, os.path.join(hs_setup.games_dir(), s.get("source", "game"))
        if s.get("attach"):
            alone.append("it attaches to a game somebody started")
        elif s.get("instances"):
            alone.append("setup.instances uses one shared install and every pad")
        elif not any(os.path.isfile(os.path.join(src, f)) for f in ("openhod.json", "hodfork.json")):
            alone.append("%s is no OpenHoD build (its pads can't be told apart)" % s.get("source", "game"))
        if s.get("data") == "none":
            alone.append("setup data none: its box has no pad of its own")
        if any(str(k).startswith(("HOD_PAD", "HOD_INSTANCE", "HOD_IPC")) for k in env) or \
                any(str(k).split(".")[0] == "hid" for k in (s.get("toml") or {})):
            alone.append("the kit sets the game's pads or pipe itself")
        games = max(games, int(s.get("ml_pads") or 1))
        if hs_setup.pad_kind(s) not in hs_setup.SOFT_PADS:   # (an install that isn't there yet counts as one with ViGEm)
            pads = max(pads, int(s.get("ml_pads") or 1))
        np = s.get("netplay")
        if s.get("launch_by") or s.get("ml_pads") or (np and np.get("enabled", True) is not False):
            uses.add(ONLINE)
        api = s.get("api_access") or {}
        if api.get("file"):
            uses.add("the file %s" % p(api["file"]))
        if api.get("box"):
            uses |= {SANDBOX, ONLINE}
        if s.get("kit"):
            uses.add("the kit folder %s" % p(s["kit"]))
        lv = s.get("level") if isinstance(s.get("level"), dict) else {}
        for c in s.get("prepare") or ():
            ran += scripts(c)
        ran += scripts([lv.get("make")])
        if lv.get("json"):
            mine = p(lv["json"])
            if s.get("prepare") or lv.get("make"):
                writes.add(mine)
            if os.path.basename(lv["json"]) in cases or (s.get("reuse") and "level" in (ln.get("setup") or {})):
                keeps.add(mine)
    if "/api/stores/" in cases or "copy_saves" in cases:
        alone.append("the Mod Loader's save tools refuse while any game runs")
    tools = os.path.normcase(os.path.join(hs_setup.ROOT, "tools")) + os.sep
    for f in sorted(set(ran)):
        if f.startswith(tools):
            continue
        if os.path.basename(f) not in LEVEL_MAKERS:   # (what a script writes isn't known: one run at a time per folder)
            uses.add("the scripts in %s" % os.path.dirname(f))
        text = _script(f)
        if said is None and not alone and SPEED_TEXT.search(text):
            alone.append("measures speed: %s times frames" % os.path.basename(f))
        if os.path.basename(hs_setup.base_copy_dir()).encode() in text or (
                str(PAD_PORT).encode() in text and b"HODSENSE_PAD" not in text):   # (slot 1's folder or pad port, fixed)
            only = 1
    if ONLINE in uses:   # (an OpenHoD game listens on the network only when it plays online: no new exe asks for that)
        only = 1
    return need(pads, games + (2 if SANDBOX in uses else 0), "; ".join(dict.fromkeys(alone)), uses, only, writes, keeps)


def _script(path):
    try:
        return _read(path)
    except OSError:
        return b""


def localized(x, base, n):
    """A kit (or a part of it) with slot 1's copy folder and pad port in its texts made slot n's."""
    if n == 1:
        return x
    name = os.path.basename(base)
    rx = re.compile(re.escape(name) + r"(?![\w-])")

    def go(v):
        if isinstance(v, str):
            return rx.sub("%s_%d" % (name, n), v).replace("127.0.0.1:%d" % PAD_PORT, "127.0.0.1:%d" % pad_port(n))
        if isinstance(v, dict):
            return {k: w if k == "_path" else go(w) for k, w in v.items()}
        return [go(w) for w in v] if isinstance(v, list) else v
    return go(x)


if __name__ == "__main__":
    sys.exit("hs_slots is a part of hodsense.py: hodsense.py slots")
