"""Dump a range of guest memory from a running OpenHoD.exe.

ReXGlue maps the 4 GiB guest address space at host 0x1_0000_0000, so guest
address G lives at host 0x100000000 + G.

  python tools/dump_guest.py <guest_start_hex> <length_hex> <out_file>
"""
import ctypes
import ctypes.wintypes as wt
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from hodlib import buildtarget, procs  # noqa: E402

GUEST_BASE = 0x100000000
PROCESS_VM_READ = 0x0010
PROCESS_QUERY_INFORMATION = 0x0400


TARGET = None   # the game exe's full path (set_target): only that file's process is read and written


def set_target(exe):
    """Read and write only the game run from this exe file (a full path; None: any OpenHoD.exe), never another
    install's game running at the same time."""
    global TARGET
    TARGET = exe or None


def find_pid(name=None):
    """The game's process id: `name` is an exe's full path (that file's process only) or an exe name; by default the
    set_target exe, else any OpenHoD.exe. SystemExit when it is not running."""
    names = [name or TARGET] if name or TARGET else list(buildtarget.exe_names())
    name = names[0]
    pid = next((p for p in map(procs.find_pid, names) if p), None)   # (Windows' process calls: also dependable under Wine/Proton)
    if pid is None:
        raise SystemExit(f"{name} is not running")
    return pid


def open_process(pid):
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.OpenProcess.restype = wt.HANDLE
    h = k32.OpenProcess(PROCESS_VM_READ | PROCESS_QUERY_INFORMATION, False, pid)
    if not h:
        raise OSError(ctypes.get_last_error(), "OpenProcess failed")
    return k32, h


def read_guest(k32, h, guest, length, page=0x1000):
    """Reads page by page; unreadable pages come back as zeros."""
    out = bytearray(length)
    buf = ctypes.create_string_buffer(page)
    got = ctypes.c_size_t()
    for off in range(0, length, page):
        n = min(page, length - off)
        if k32.ReadProcessMemory(h, ctypes.c_void_p(GUEST_BASE + guest + off), buf, n, ctypes.byref(got)):
            out[off:off + got.value] = buf.raw[:got.value]
    return bytes(out)


if __name__ == "__main__":
    start, length, path = int(sys.argv[1], 16), int(sys.argv[2], 16), sys.argv[3]
    k32, h = open_process(find_pid())
    data = read_guest(k32, h, start, length)
    open(path, "wb").write(data)
    print(f"wrote {len(data):#x} bytes from guest {start:#x}")


def write_guest(guest, data):
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.OpenProcess.restype = wt.HANDLE
    h = k32.OpenProcess(0x0008 | 0x0020 | 0x0010 | 0x0400, False, find_pid())  # VM_OPERATION|VM_WRITE|VM_READ|QUERY
    if not h:
        raise OSError(ctypes.get_last_error(), "OpenProcess failed")
    try:
        done = ctypes.c_size_t()
        if not k32.WriteProcessMemory(h, ctypes.c_void_p(GUEST_BASE + guest), data, len(data), ctypes.byref(done)):
            raise OSError(ctypes.get_last_error(), "WriteProcessMemory failed")
        return done.value
    finally:
        k32.CloseHandle(h)
