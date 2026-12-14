"""Running processes: find the game and stop it, by its exe's full path (another install's game, running under the
same exe name, is never touched).

Windows' own process calls (a ToolHelp snapshot, QueryFullProcessImageNameW, TerminateProcess) rather than
tasklist/taskkill, whose output is not dependable under Wine/Proton; /proc on a native Linux system.
"""
import ctypes
import os
import time

if os.name == "nt":
    import ctypes.wintypes as wt

    _k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    _k32.CreateToolhelp32Snapshot.restype = wt.HANDLE
    _k32.CreateToolhelp32Snapshot.argtypes = (wt.DWORD, wt.DWORD)
    _k32.OpenProcess.restype = wt.HANDLE
    _k32.OpenProcess.argtypes = (wt.DWORD, wt.BOOL, wt.DWORD)
    _k32.TerminateProcess.argtypes = (wt.HANDLE, wt.UINT)
    _k32.CloseHandle.argtypes = (wt.HANDLE,)
    _k32.QueryFullProcessImageNameW.argtypes = (wt.HANDLE, wt.DWORD, wt.LPWSTR, ctypes.POINTER(wt.DWORD))
    _k32.GetExitCodeProcess.argtypes = (wt.HANDLE, ctypes.POINTER(wt.DWORD))
    _k32.GetProcessTimes.argtypes = (wt.HANDLE,) + (ctypes.POINTER(wt.FILETIME),) * 4

    class _Entry(ctypes.Structure):
        _fields_ = [("dwSize", wt.DWORD), ("cntUsage", wt.DWORD), ("th32ProcessID", wt.DWORD),
                    ("th32DefaultHeapID", ctypes.c_void_p), ("th32ModuleID", wt.DWORD), ("cntThreads", wt.DWORD),
                    ("th32ParentProcessID", wt.DWORD), ("pcPriClassBase", ctypes.c_long), ("dwFlags", wt.DWORD),
                    ("szExeFile", wt.WCHAR * 260)]

    _k32.Process32FirstW.argtypes = (wt.HANDLE, ctypes.POINTER(_Entry))
    _k32.Process32NextW.argtypes = (wt.HANDLE, ctypes.POINTER(_Entry))


def processes():
    """[(pid, exe name in lower case)] of the processes running now."""
    out = []
    if os.name == "nt":
        snap = _k32.CreateToolhelp32Snapshot(0x2, 0)   # TH32CS_SNAPPROCESS
        if not snap or snap == wt.HANDLE(-1).value:
            return out
        try:
            e = _Entry()
            e.dwSize = ctypes.sizeof(_Entry)
            ok = _k32.Process32FirstW(snap, ctypes.byref(e))
            while ok:
                out.append((e.th32ProcessID, e.szExeFile.lower()))
                ok = _k32.Process32NextW(snap, ctypes.byref(e))
        finally:
            _k32.CloseHandle(snap)
        return out
    return _linux_processes()


def _linux_processes(proc="/proc", readlink=os.readlink):
    """[(pid, exe name in lower case)] from /proc (a native Linux system). comm holds only the first 15 characters of
    the name, so the exe link's base name is used where it can be read."""
    out = []
    for d in os.listdir(proc):
        if d.isdigit():
            try:
                with open(os.path.join(proc, d, "comm")) as f:
                    name = f.read().strip()
            except OSError:
                continue
            try:
                link = readlink(os.path.join(proc, d, "exe"))
                if link.endswith(" (deleted)"):
                    link = link[:-10]
                name = os.path.basename(link) or name
            except OSError:
                pass   # (another user's process: comm only)
            out.append((int(d), name.lower()))
    return out


def start_detached(cmd, cwd=None, **kw):
    """Start a program that must outlive the tools (the game): detached, and out of the job object HoD Tools.exe
    runs the tools in (closing that window ends the tools, not the game). Where the job forbids that, without.
    HOD_START_NOACTIVATE=1 in this process's environment (test harnesses: work/mi_harness.py): the program's first
    window shows without taking the focus (STARTUPINFO SW_SHOWNOACTIVATE), so tests run while the user types."""
    import subprocess
    if os.name != "nt":
        return subprocess.Popen(cmd, cwd=cwd, start_new_session=True, **kw)
    if os.environ.get("HOD_START_NOACTIVATE") == "1" and "startupinfo" not in kw:
        si = subprocess.STARTUPINFO()
        si.dwFlags |= subprocess.STARTF_USESHOWWINDOW
        si.wShowWindow = 4   # SW_SHOWNOACTIVATE
        kw["startupinfo"] = si
    flags = 0x00000008 | 0x00000200   # DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP
    try:
        return subprocess.Popen(cmd, cwd=cwd, creationflags=flags | 0x01000000, close_fds=True, **kw)   # CREATE_BREAKAWAY_FROM_JOB
    except OSError:
        return subprocess.Popen(cmd, cwd=cwd, creationflags=flags, close_fds=True, **kw)


def _open(pid, access):
    return _k32.OpenProcess(access, False, pid) or None


def _close(h):
    _k32.CloseHandle(h)


def _handle_image(h):
    """The full exe path of an open process handle, or None."""
    buf, n = ctypes.create_unicode_buffer(32768), wt.DWORD(32768)
    return buf.value if _k32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(n)) and buf.value else None


def _terminate(h):
    _k32.TerminateProcess(h, 1)


def image_path(pid):
    """The full path of a process's exe, or None when it can't be read (access denied, or the process is gone)."""
    if os.name == "nt":
        h = _open(pid, 0x1000)   # PROCESS_QUERY_LIMITED_INFORMATION
        if not h:
            return None
        try:
            return _handle_image(h)
        finally:
            _close(h)
    try:
        return os.readlink("/proc/%d/exe" % pid)
    except OSError:
        return None


def running_since(pid):
    """When the running process `pid` started, as a number that stays the same for its whole life and differs for a
    later process given the same id (Windows: its creation time in seconds since 1970; Linux: its start in clock ticks
    after boot, from /proc), or None: no such process running, or it can't be read (access denied)."""
    try:
        pid = int(pid)
    except (TypeError, ValueError):
        return None
    if os.name == "nt":
        h = _open(pid, 0x1000)   # PROCESS_QUERY_LIMITED_INFORMATION
        if not h:
            return None
        try:
            code = wt.DWORD()
            if not _k32.GetExitCodeProcess(h, ctypes.byref(code)) or code.value != 259:   # (STILL_ACTIVE)
                return None
            t = [wt.FILETIME() for _ in range(4)]
            if not _k32.GetProcessTimes(h, *[ctypes.byref(x) for x in t]):
                return None
            return round(((t[0].dwHighDateTime << 32) | t[0].dwLowDateTime) / 1e7 - 11644473600.0, 3)
        finally:
            _close(h)
    try:
        with open("/proc/%d/stat" % pid) as f:
            s = f.read()
        return float(s[s.rindex(")") + 2:].split()[19])   # (field 22, starttime; the name in parentheses may hold spaces)
    except (OSError, ValueError, IndexError):
        return None


def norm_path(path):
    """A path in one spelling for comparing: absolute, links and junctions followed, case folded (Windows)."""
    path = str(path)
    if path.startswith("\\\\?\\") and not path.upper().startswith("\\\\?\\UNC\\"):
        path = path[4:]
    try:
        path = os.path.realpath(os.path.abspath(path))
    except (OSError, ValueError):
        path = os.path.abspath(path)
    return os.path.normcase(path)


def same_exe(a, b):
    """Whether two paths name the same exe (spelling, case, junctions and 8.3 names do not matter)."""
    if not a or not b:
        return False
    if norm_path(a) == norm_path(b):
        return True
    try:   # (by the file itself, only where the file system gives real file ids: 0 means it has none)
        sa, sb = _stat(a), _stat(b)
    except (OSError, ValueError):
        return False
    if getattr(sa, "st_nlink", 1) > 1 or getattr(sb, "st_nlink", 1) > 1:   # (hard-linked copies: other installs' too)
        return False
    return bool(sa.st_ino and sb.st_ino and sa.st_ino == sb.st_ino and sa.st_dev == sb.st_dev)


_stat = os.stat


def _short_name(path):
    """The 8.3 base name of an existing file (a game started through it is listed under it), else its given name."""
    if os.name == "nt":
        try:
            buf = ctypes.create_unicode_buffer(32768)
            if ctypes.windll.kernel32.GetShortPathNameW(str(path), buf, 32768) and buf.value:
                return os.path.basename(buf.value).lower()
        except (OSError, ValueError, AttributeError):
            pass
    return os.path.basename(str(path)).lower()


def exe_pids(exe):
    """([pid], [(pid, why)]): the processes whose full exe path is `exe`, and the ones with its exe name whose path
    could not be read (never taken for it and never stopped; the callers say so)."""
    mine, unknown = [], []
    if not exe:
        return mine, unknown
    # (both spellings of its name: the expanded one, and the 8.3 one a game started through a short path is listed under)
    names = {os.path.basename(norm_path(exe)).lower(), _short_name(exe)} - {""}
    names |= {n[:15] for n in names}   # (native Linux: a process whose exe link can't be read is listed under comm, cut to 15)
    if not names:
        return mine, unknown
    for pid, pname in processes():
        if pname not in names:   # (a process running this file has one of its names: no other process is opened)
            continue
        path = image_path(pid)
        if path is None:
            unknown.append((pid, "its path could not be read"))
        elif same_exe(path, exe):
            mine.append(pid)
    return mine, unknown


def _is_path(name):
    return os.sep in str(name) or "/" in str(name)


def find_pid(name):
    """The id of a running process, or None. `name` is an exe's full path (only that file's process: another install
    of the game is never it) or else an exe name (case ignored: any process with it)."""
    if _is_path(name):
        mine = exe_pids(name)[0]
        return mine[0] if mine else None
    name = name.lower()
    for pid, exe in processes():
        if exe == name:
            return pid
    return None


def exe_running(exe, unreadable=True):
    """Whether this exe file runs. A process with its name whose path can't be read counts when `unreadable` (it may
    be this exe: a check that keeps files from being written while the game runs errs on the safe side)."""
    mine, unknown = exe_pids(exe)
    return bool(mine or (unreadable and unknown))


def running(names):
    """Whether any process has one of these exe names (any install). Prefer exe_running for the game."""
    want = {n.lower() for n in names}
    return any(exe in want for _, exe in processes())


def _log(msg):
    print(msg, flush=True)


def kill_pids(pids, exe):
    """Stop these processes (ids the caller found itself), each only if it still runs `exe`: the path is read on the
    same handle the process is stopped through, so an id the system gave to another process since is never stopped.
    [pid] of the ones stopped."""
    done = []
    for pid in pids:
        if os.name == "nt":
            h = _open(pid, 0x1001)   # PROCESS_TERMINATE | PROCESS_QUERY_LIMITED_INFORMATION
            if not h:
                continue
            try:
                if same_exe(_handle_image(h), exe):
                    _terminate(h)
                    done.append(pid)
            finally:
                _close(h)
        else:
            try:
                if same_exe(image_path(pid), exe):
                    os.kill(pid, 9)
                    done.append(pid)
            except OSError:
                pass
    return done


def kill_exe(exe, wait=6.0, log=_log):
    """Stop the processes running this exe file, by its full path: never another install's game with the same exe
    name. One whose path can't be read is left running and said through `log`. True once none of this exe's is left
    (waits up to `wait` seconds). There is no stop by exe name: it would close other installs' games too."""
    if not exe:
        return True
    mine, unknown = exe_pids(exe)
    for pid, why in unknown:
        log("process %d (%s) was left running: %s, so it may be another install's game"
            % (pid, os.path.basename(str(exe)), why))
    kill_pids(mine, exe)
    end = time.time() + wait
    while time.time() < end:
        if not exe_pids(exe)[0]:
            return True
        time.sleep(0.1)
    return not exe_pids(exe)[0]
