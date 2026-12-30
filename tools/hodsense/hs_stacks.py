"""hs stacks: where each thread of the game process is, sampled a few times (a hang's diagnosis).

Every thread of the process is suspended for a moment (SuspendThread, GetThreadContext, ResumeThread: no debugger, the
game keeps running between samples), its instruction pointer named and its stack scanned for return addresses. Names
come from the build's `OpenHoD.map` beside the exe (recompiled guest functions are `sub_XXXXXXXX`, ports and
hooks their own names) and, for system modules (ntdll, kernelbase), from the module's export table read from the
process. A thread whose pointer sits in the exe in every sample is spinning; one in ntdll's NtWait* / NtDelay* is
waiting (the stack says on what).

Reads only: no write to the game's memory, no input, no focus. Windows x64 only.

    hodsense.py stacks [--pid N] [--samples 5] [--gap 0.3] [--frames 24] [--out FILE.json]
"""
import bisect
import ctypes
import ctypes.wintypes as wt
import json
import os
import re
import struct
import time

TH32CS_SNAPTHREAD = 0x4
TH32CS_SNAPMODULE = 0x8
TH32CS_SNAPMODULE32 = 0x10
THREAD_ACCESS = 0x0002 | 0x0008 | 0x0040 | 0x0800   # SUSPEND_RESUME | GET_CONTEXT | QUERY_INFORMATION | QUERY_LIMITED
PROCESS_ACCESS = 0x0010 | 0x0400 | 0x1000          # VM_READ | QUERY_INFORMATION | QUERY_LIMITED_INFORMATION
CONTEXT_AMD64 = 0x00100000
CONTEXT_CONTROL = CONTEXT_AMD64 | 0x1
CONTEXT_INTEGER = CONTEXT_AMD64 | 0x2
CONTEXT_FLOATING_POINT = CONTEXT_AMD64 | 0x8
CTX_SIZE = 1232
CTX_FLAGS_OFF = 0x30
CTX_RSP_OFF = 0x98
CTX_RIP_OFF = 0xF8
CTX_RBP_OFF = 0xA0
STACK_SCAN = 0x8000          # bytes of stack read from rsp per thread
MAP_LINE = re.compile(r"^\s*[0-9a-fA-F]{4}:[0-9a-fA-F]{8}\s+(\S+)\s+([0-9a-fA-F]{16})\s")


class THREADENTRY32(ctypes.Structure):
    _fields_ = [("dwSize", wt.DWORD), ("cntUsage", wt.DWORD), ("th32ThreadID", wt.DWORD),
                ("th32OwnerProcessID", wt.DWORD), ("tpBasePri", wt.LONG), ("tpDeltaPri", wt.LONG),
                ("dwFlags", wt.DWORD)]


class MODULEENTRY32W(ctypes.Structure):
    _fields_ = [("dwSize", wt.DWORD), ("th32ModuleID", wt.DWORD), ("th32ProcessID", wt.DWORD),
                ("GlblcntUsage", wt.DWORD), ("ProccntUsage", wt.DWORD), ("modBaseAddr", ctypes.c_void_p),
                ("modBaseSize", wt.DWORD), ("hModule", wt.HMODULE), ("szModule", wt.WCHAR * 256),
                ("szExePath", wt.WCHAR * 260)]


def _k32():
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.CreateToolhelp32Snapshot.restype = wt.HANDLE
    k.CreateToolhelp32Snapshot.argtypes = [wt.DWORD, wt.DWORD]
    k.Thread32First.argtypes = k.Thread32Next.argtypes = [wt.HANDLE, ctypes.POINTER(THREADENTRY32)]
    k.Module32FirstW.argtypes = k.Module32NextW.argtypes = [wt.HANDLE, ctypes.POINTER(MODULEENTRY32W)]
    k.OpenThread.restype = wt.HANDLE
    k.OpenThread.argtypes = [wt.DWORD, wt.BOOL, wt.DWORD]
    k.OpenProcess.restype = wt.HANDLE
    k.OpenProcess.argtypes = [wt.DWORD, wt.BOOL, wt.DWORD]
    k.SuspendThread.restype = wt.DWORD
    k.SuspendThread.argtypes = [wt.HANDLE]
    k.ResumeThread.restype = wt.DWORD
    k.ResumeThread.argtypes = [wt.HANDLE]
    k.GetThreadContext.argtypes = [wt.HANDLE, ctypes.c_void_p]
    k.ReadProcessMemory.argtypes = [wt.HANDLE, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_size_t,
                                    ctypes.POINTER(ctypes.c_size_t)]
    k.CloseHandle.argtypes = [wt.HANDLE]
    k.QueryFullProcessImageNameW.argtypes = [wt.HANDLE, wt.DWORD, wt.LPWSTR, ctypes.POINTER(wt.DWORD)]
    try:
        k.GetThreadDescription.argtypes = [wt.HANDLE, ctypes.POINTER(ctypes.c_wchar_p)]
    except AttributeError:
        pass
    return k


def threads_of(k, pid):
    snap = k.CreateToolhelp32Snapshot(TH32CS_SNAPTHREAD, 0)
    out = []
    try:
        te = THREADENTRY32()
        te.dwSize = ctypes.sizeof(te)
        ok = k.Thread32First(snap, ctypes.byref(te))
        while ok:
            if te.th32OwnerProcessID == pid:
                out.append(te.th32ThreadID)
            ok = k.Thread32Next(snap, ctypes.byref(te))
    finally:
        k.CloseHandle(snap)
    return out


def modules_of(k, pid):
    snap = k.CreateToolhelp32Snapshot(TH32CS_SNAPMODULE | TH32CS_SNAPMODULE32, pid)
    out = []
    try:
        me = MODULEENTRY32W()
        me.dwSize = ctypes.sizeof(me)
        ok = k.Module32FirstW(snap, ctypes.byref(me))
        while ok:
            out.append((me.modBaseAddr or 0, me.modBaseSize, me.szModule, me.szExePath))
            ok = k.Module32NextW(snap, ctypes.byref(me))
    finally:
        k.CloseHandle(snap)
    return sorted(out)


def read(k, hp, addr, n):
    buf = ctypes.create_string_buffer(n)
    got = ctypes.c_size_t(0)
    if not k.ReadProcessMemory(hp, ctypes.c_void_p(addr), buf, n, ctypes.byref(got)):
        return b""
    return buf.raw[:got.value]


def exports_of(k, hp, base):
    """(sorted rvas, names) of a module's exported functions, read from the process."""
    hdr = read(k, hp, base, 0x1000)
    if len(hdr) < 0x200 or hdr[:2] != b"MZ":
        return [], []
    pe = struct.unpack_from("<I", hdr, 0x3C)[0]
    if pe + 0x90 > len(hdr) or hdr[pe:pe + 4] != b"PE\0\0":
        return [], []
    opt = pe + 24
    if struct.unpack_from("<H", hdr, opt)[0] != 0x20B:   # PE32+
        return [], []
    rva, size = struct.unpack_from("<II", hdr, opt + 112)
    if not rva:
        return [], []
    ed = read(k, hp, base + rva, 40)
    if len(ed) < 40:
        return [], []
    nfun, nnames, afun, anames, aords = struct.unpack_from("<IIIII", ed, 20)
    funs = read(k, hp, base + afun, 4 * nfun)
    names = read(k, hp, base + anames, 4 * nnames)
    ords = read(k, hp, base + aords, 2 * nnames)
    if len(funs) < 4 * nfun or len(names) < 4 * nnames or len(ords) < 2 * nnames:
        return [], []
    pairs = []
    for i in range(nnames):
        nrva = struct.unpack_from("<I", names, 4 * i)[0]
        o = struct.unpack_from("<H", ords, 2 * i)[0]
        frva = struct.unpack_from("<I", funs, 4 * o)[0]
        if rva <= frva < rva + size:   # (a forwarder, not code)
            continue
        nm = read(k, hp, base + nrva, 96).split(b"\0", 1)[0].decode("ascii", "replace")
        pairs.append((frva, nm))
    pairs.sort()
    return [p[0] for p in pairs], [p[1] for p in pairs]


def load_map(path):
    """(sorted addresses at the preferred base, names) from an MSVC-style .map (the Rva+Base column)."""
    addrs, names = [], []
    pref = 0x140000000
    with open(path, encoding="utf-8", errors="replace") as f:
        for line in f:
            if line.startswith(" Preferred load address is"):
                pref = int(line.split()[-1], 16)
                continue
            m = MAP_LINE.match(line)
            if m:
                a = int(m.group(2), 16)
                if a:
                    addrs.append(a)
                    names.append(m.group(1))
    order = sorted(range(len(addrs)), key=addrs.__getitem__)
    return pref, [addrs[i] for i in order], [names[i] for i in order]


class Namer:
    def __init__(self, k, hp, mods, exe_path):
        self.k, self.hp, self.mods = k, hp, mods
        self.bases = [m[0] for m in mods]
        self.exe = next((m for m in mods if m[3].lower() == (exe_path or "").lower()), mods[0] if mods else None)
        self.map = None
        mp = os.path.splitext(exe_path or "")[0] + ".map"
        if exe_path and os.path.isfile(mp):
            self.map = load_map(mp)
        self.exports = {}

    def module(self, a):
        i = bisect.bisect_right(self.bases, a) - 1
        if i >= 0:
            b, sz, nm, path = self.mods[i]
            if a < b + sz:
                return self.mods[i]
        return None

    def in_exe(self, a):
        return self.exe is not None and self.exe[0] <= a < self.exe[0] + self.exe[1]

    def name(self, a):
        m = self.module(a)
        if m is None:
            return "%016X" % a
        b, sz, nm, path = m
        if m is self.exe and self.map:
            pref, addrs, names = self.map
            p = a - b + pref
            i = bisect.bisect_right(addrs, p) - 1
            if i >= 0:
                return "%s+0x%X" % (names[i], p - addrs[i])
        if m is not self.exe:
            if b not in self.exports:
                self.exports[b] = exports_of(self.k, self.hp, b)
            rvas, enames = self.exports[b]
            i = bisect.bisect_right(rvas, a - b) - 1
            if i >= 0:
                return "%s!%s+0x%X" % (nm, enames[i], a - b - rvas[i])
        return "%s+0x%X" % (nm, a - b)


def thread_name(k, ht):
    if not hasattr(k, "GetThreadDescription"):
        return ""
    p = ctypes.c_wchar_p()
    if k.GetThreadDescription(ht, ctypes.byref(p)) >= 0 and p.value:
        s = p.value
        ctypes.windll.kernel32.LocalFree(ctypes.cast(p, ctypes.c_void_p))
        return s
    return ""


class ADDRESS64(ctypes.Structure):
    _fields_ = [("Offset", ctypes.c_uint64), ("Segment", ctypes.c_uint16), ("Mode", ctypes.c_uint32)]


class STACKFRAME64(ctypes.Structure):
    _fields_ = [("AddrPC", ADDRESS64), ("AddrReturn", ADDRESS64), ("AddrFrame", ADDRESS64), ("AddrStack", ADDRESS64),
                ("AddrBStore", ADDRESS64), ("FuncTableEntry", ctypes.c_void_p), ("Params", ctypes.c_uint64 * 4),
                ("Far", wt.BOOL), ("Virtual", wt.BOOL), ("Reserved", ctypes.c_uint64 * 3),
                ("KdHelp", ctypes.c_byte * 256)]   # (KDHELP64 is 112 bytes; room to spare at the end)


class Walker:
    """The real call chain of a suspended thread: dbghelp's StackWalk64 over the modules' x64 unwind tables (.pdata),
    read from the process. Recompiled guest functions are ordinary x64 functions with unwind data, so the chain is
    exact where the stack scan only lists addresses found on the stack (stale ones included). None when dbghelp is
    missing or SymInitialize fails: the scan stays the only view."""

    def __init__(self, hp, exe_dir):
        self.hp = hp
        self.ok = False
        try:
            d = ctypes.WinDLL("dbghelp", use_last_error=True)
        except OSError:
            return
        self.d = d
        d.SymSetOptions.argtypes = [wt.DWORD]
        d.SymInitializeW.argtypes = [wt.HANDLE, wt.LPCWSTR, wt.BOOL]
        d.SymCleanup.argtypes = [wt.HANDLE]
        d.SymFunctionTableAccess64.restype = ctypes.c_void_p
        d.SymFunctionTableAccess64.argtypes = [wt.HANDLE, ctypes.c_uint64]
        d.SymGetModuleBase64.restype = ctypes.c_uint64
        d.SymGetModuleBase64.argtypes = [wt.HANDLE, ctypes.c_uint64]
        self.fta = ctypes.CFUNCTYPE(ctypes.c_void_p, wt.HANDLE, ctypes.c_uint64)(d.SymFunctionTableAccess64)
        self.gmb = ctypes.CFUNCTYPE(ctypes.c_uint64, wt.HANDLE, ctypes.c_uint64)(d.SymGetModuleBase64)
        d.StackWalk64.argtypes = [wt.DWORD, wt.HANDLE, wt.HANDLE, ctypes.POINTER(STACKFRAME64), ctypes.c_void_p,
                                  ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p]
        d.SymSetOptions(0x4 | 0x200 | 0x80000)   # DEFERRED_LOADS | FAIL_CRITICAL_ERRORS | NO_PROMPTS (no symbol server)
        # (the search path is the exe's folder only: no download, no network)
        self.ok = bool(d.SymInitializeW(hp, exe_dir or ".", True))   # (never NULL: that would read _NT_SYMBOL_PATH)

    def close(self):
        if self.ok:
            self.d.SymCleanup(self.hp)
            self.ok = False

    def walk(self, ht, ctx_addr, rip, rsp, rbp, frames):
        sf = STACKFRAME64()
        sf.AddrPC.Offset, sf.AddrPC.Mode = rip, 3        # AddrModeFlat
        sf.AddrStack.Offset, sf.AddrStack.Mode = rsp, 3
        sf.AddrFrame.Offset, sf.AddrFrame.Mode = rbp, 3
        out = []
        for _ in range(frames + 1):
            if not self.d.StackWalk64(0x8664, self.hp, ht, ctypes.byref(sf), ctypes.c_void_p(ctx_addr), None,
                                      ctypes.cast(self.fta, ctypes.c_void_p), ctypes.cast(self.gmb, ctypes.c_void_p),
                                      None):
                break
            if sf.AddrPC.Offset == 0:
                break
            out.append(sf.AddrPC.Offset)
        return out


def sample_thread(k, hp, tid, namer, frames, walker=None):
    ht = k.OpenThread(THREAD_ACCESS, False, tid)
    if not ht:
        return None
    try:
        raw = ctypes.create_string_buffer(CTX_SIZE + 16)
        off = (-ctypes.addressof(raw)) % 16
        ctx = ctypes.addressof(raw) + off
        struct.pack_into("<I", raw, off + CTX_FLAGS_OFF, CONTEXT_CONTROL | CONTEXT_INTEGER | CONTEXT_FLOATING_POINT)
        if k.SuspendThread(ht) == 0xFFFFFFFF:
            return None
        try:
            if not k.GetThreadContext(ht, ctypes.c_void_p(ctx)):
                return None
            rip = struct.unpack_from("<Q", raw, off + CTX_RIP_OFF)[0]
            rsp = struct.unpack_from("<Q", raw, off + CTX_RSP_OFF)[0]
            rbp = struct.unpack_from("<Q", raw, off + CTX_RBP_OFF)[0]
            chain = []
            if walker is not None and walker.ok:
                try:   # (while still suspended: the stack must not move under the unwind)
                    chain = walker.walk(ht, ctx, rip, rsp, rbp, frames)
                except Exception:
                    chain = []
            stack = b""
            a = rsp
            while len(stack) < STACK_SCAN:   # (page by page: a read past the stack's top fails whole)
                part = read(k, hp, a, 0x1000 - (a & 0xFFF))
                if not part:
                    break
                stack += part
                a += len(part)
        finally:
            k.ResumeThread(ht)
        name = thread_name(k, ht)
    finally:
        k.CloseHandle(ht)
    trail = []
    for i in range(0, len(stack) - 7, 8):
        v = struct.unpack_from("<Q", stack, i)[0]
        if namer.module(v) is None:
            continue
        nm = namer.name(v)
        if trail and trail[-1] == nm:
            continue
        trail.append(nm)
        if len(trail) >= frames:
            break
    return {"tid": tid, "name": name, "rip": "%016X" % rip, "at": namer.name(rip), "in_exe": namer.in_exe(rip),
            "stack": trail, "walk": [namer.name(a) for a in chain]}


def run(pid, samples=5, gap=0.3, frames=24, out=None, echo=print):
    if not pid:
        echo("FAIL stacks: no game process (give --pid)")
        return 1
    k = _k32()
    hp = k.OpenProcess(PROCESS_ACCESS, False, pid)
    if not hp:
        echo("FAIL stacks: can't open pid %s (error %d)" % (pid, ctypes.get_last_error()))
        return 1
    unwound = False
    try:
        buf = ctypes.create_unicode_buffer(1024)
        n = wt.DWORD(1024)
        exe = buf.value if k.QueryFullProcessImageNameW(hp, 0, buf, ctypes.byref(n)) else ""
        namer = Namer(k, hp, modules_of(k, pid), exe)
        walker = Walker(hp, os.path.dirname(exe))
        unwound = walker.ok
        rounds = []
        try:
            for s in range(max(1, samples)):
                if s:
                    time.sleep(gap)
                rounds.append([r for r in (sample_thread(k, hp, t, namer, frames, walker) for t in threads_of(k, pid))
                               if r])
        finally:
            walker.close()
    finally:
        k.CloseHandle(hp)
    by = {}
    for rnd in rounds:
        for r in rnd:
            by.setdefault(r["tid"], []).append(r)
    # threads in the exe in every sample first (spinning), then the rest; the same top for every sample is a hang
    def key(item):
        tid, rs = item
        return (not all(r["in_exe"] for r in rs), tid)
    lines = ["stacks: pid %s, %d threads, %d samples, map %s, unwind %s" % (
        pid, len(by), len(rounds), "yes" if namer.map else "none", "yes" if unwound else "no (stack scan only)")]
    for tid, rs in sorted(by.items(), key=key):
        tops = []
        for r in rs:
            if not tops or tops[-1][0] != r["at"]:
                tops.append([r["at"], 1])
            else:
                tops[-1][1] += 1
        state = "SPIN" if all(r["in_exe"] for r in rs) else ("same" if len(tops) == 1 else "moving")
        lines.append("thread %d %s[%s] at: %s" % (tid, ("'%s' " % rs[0]["name"]) if rs[0]["name"] else "", state,
                                                 " | ".join("%s x%d" % (a, c) for a, c in tops)))
        if rs[-1].get("walk"):
            lines.append("    calls: " + " <- ".join(rs[-1]["walk"]))
        else:
            lines.append("    stack: " + " <- ".join(rs[-1]["stack"]))
    for ln in lines:
        echo(ln)
    if out:
        with open(out, "w", encoding="utf-8") as f:
            json.dump({"pid": pid, "exe": exe, "samples": rounds}, f, indent=1)
        echo("stacks: written to %s" % out)
    echo("PASS stacks: %d threads sampled" % len(by))
    return 0
