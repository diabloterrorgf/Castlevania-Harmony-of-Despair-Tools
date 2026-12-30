"""hs prof: where a running OpenHoD game spends its time, by thread and by guest function (a sampling profiler).

Every few milliseconds the game's main guest thread is suspended for a moment and its real call chain read (the same
way `hs stacks` does it: SuspendThread, GetThreadContext, ResumeThread, StackWalk64; no debugger). Only the registers and
the top of the stack are copied while it stands still; the walk reads that copy afterwards. The main thread is sampled on the wall clock, so its waits count too; every other thread is sampled only while it uses the CPU. Names come
from the build's OpenHoD.map beside the exe. The GPU's load comes from Windows' "GPU Engine" counters.

Reads only: no write to the game's memory, no input, no focus. Windows x64 only.

    py -3 tools/hodsense/hs_prof.py --copy work/hodsense_copy --seconds 60 --out FILE.json     sample, one JSON line
    py -3 tools/hodsense/hs_prof.py --report FILE.json [--thread MAIN] [--under NAME] [--depth N] [--min PCT]
"""
import argparse
import collections
import ctypes
import ctypes.wintypes as wt
import json
import os
import re
import struct
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import hs_slots  # noqa: E402
import hs_stacks as st  # noqa: E402

MAIN_NAME = "Main XThread"
STACK_COPY = 0x10000          # bytes of stack copied while the thread stands still
READ_CB = ctypes.CFUNCTYPE(wt.BOOL, wt.HANDLE, ctypes.c_uint64, ctypes.c_void_p, wt.DWORD, ctypes.POINTER(wt.DWORD))


def find_pid(folder):
    import psutil
    want, games = os.path.normcase(os.path.abspath(folder)) + os.sep, {n.lower() for n in hs_slots.game_names()}
    for p in psutil.process_iter(["name", "exe"]):
        if (p.info["name"] or "").lower() in games and os.path.normcase(p.info["exe"] or "").startswith(want):
            return p.pid
    return None


class Thread:
    def __init__(self, k, tid):
        self.tid, self.h = tid, k.OpenThread(st.THREAD_ACCESS, False, tid)
        self.name = st.thread_name(k, self.h) if self.h else ""
        self.cyc = self.cpu0 = None
        self.stacks = collections.Counter()      # call chain (innermost first) -> samples


class Sampler:
    def __init__(self, pid, frames=64):
        self.k = k = st._k32()
        k.QueryThreadCycleTime.argtypes = [wt.HANDLE, ctypes.POINTER(ctypes.c_uint64)]
        k.GetThreadTimes.argtypes = [wt.HANDLE] + [ctypes.POINTER(ctypes.c_uint64)] * 4
        self.hp = k.OpenProcess(st.PROCESS_ACCESS, False, pid)
        if not self.hp:
            raise RuntimeError("the process %d can't be opened" % pid)
        self.pid, self.frames = pid, frames
        buf, n = ctypes.create_unicode_buffer(1024), wt.DWORD(1024)
        k.QueryFullProcessImageNameW(self.hp, 0, buf, ctypes.byref(n))
        self.exe = buf.value
        self.namer = st.Namer(k, self.hp, st.modules_of(k, pid), self.exe)
        self.walker = st.Walker(self.hp, os.path.dirname(self.exe))
        self.raw = ctypes.create_string_buffer(st.CTX_SIZE + 16)
        self.off = (-ctypes.addressof(self.raw)) % 16
        self.threads = {}
        self.held = 0.0
        self.copy = ctypes.create_string_buffer(STACK_COPY)
        self.copied = (0, 0)                     # address, bytes
        self.read_cb = READ_CB(self._read)

    def refresh(self):
        for tid in st.threads_of(self.k, self.pid):
            if tid not in self.threads:
                t = Thread(self.k, tid)
                if t.h:
                    t.cyc, t.cpu0 = self.cycles(t), self.cpu(t)
                    self.threads[tid] = t

    def _read(self, _hp, addr, buf, n, got):
        """StackWalk64's reads: the stack as it was while the thread stood still, all else from the process."""
        a, size = self.copied
        if a <= addr and addr + n <= a + size:
            ctypes.memmove(buf, ctypes.addressof(self.copy) + addr - a, n)
            if got:
                got[0] = n
            return 1
        done = ctypes.c_size_t()
        ok = self.k.ReadProcessMemory(self.hp, ctypes.c_void_p(addr), buf, n, ctypes.byref(done))
        if got:
            got[0] = done.value
        return 1 if ok else 0

    def walk(self, t, ctx, rip, rsp, rbp):
        d, sf = self.walker.d, st.STACKFRAME64()
        for part, v in ((sf.AddrPC, rip), (sf.AddrStack, rsp), (sf.AddrFrame, rbp)):
            part.Offset, part.Mode = v, 3        # AddrModeFlat
        out = []
        while len(out) < self.frames and d.StackWalk64(
                0x8664, self.hp, t.h, ctypes.byref(sf), ctypes.c_void_p(ctx), ctypes.cast(self.read_cb, ctypes.c_void_p),
                ctypes.cast(self.walker.fta, ctypes.c_void_p), ctypes.cast(self.walker.gmb, ctypes.c_void_p), None):
            if not sf.AddrPC.Offset:
                break
            out.append(sf.AddrPC.Offset)
        return out

    def cycles(self, t):
        v = ctypes.c_uint64()
        return v.value if self.k.QueryThreadCycleTime(t.h, ctypes.byref(v)) else 0

    def cpu(self, t):
        a = [ctypes.c_uint64() for _ in range(4)]
        return (a[2].value + a[3].value) / 1e7 if self.k.GetThreadTimes(t.h, *[ctypes.byref(x) for x in a]) else 0.0

    def sample(self, t):
        ctx = ctypes.addressof(self.raw) + self.off
        struct.pack_into("<I", self.raw, self.off + st.CTX_FLAGS_OFF,
                         st.CONTEXT_CONTROL | st.CONTEXT_INTEGER | st.CONTEXT_FLOATING_POINT)
        a = time.perf_counter()
        if self.k.SuspendThread(t.h) == 0xFFFFFFFF:
            return
        try:
            if not self.k.GetThreadContext(t.h, ctypes.c_void_p(ctx)):
                return
            rip, rsp, rbp = (struct.unpack_from("<Q", self.raw, self.off + o)[0]
                             for o in (st.CTX_RIP_OFF, st.CTX_RSP_OFF, st.CTX_RBP_OFF))
            n, done = STACK_COPY, ctypes.c_size_t()
            while n >= 0x1000 and not self.k.ReadProcessMemory(self.hp, ctypes.c_void_p(rsp), self.copy, n,
                                                               ctypes.byref(done)):
                n //= 2                          # (a read past the stack's end fails whole)
        finally:
            self.k.ResumeThread(t.h)
            self.held += time.perf_counter() - a
        self.copied = (rsp, done.value)
        chain = self.walk(t, ctx, rip, rsp, rbp) if self.walker.ok else [rip]
        t.stacks[tuple(chain or [rip])] += 1

    def run(self, seconds, gap, every):
        """The main thread each `gap` seconds; each `every`-th time also the other threads that used the CPU since."""
        self.refresh()
        main = next((t for t in self.threads.values() if t.name.startswith(MAIN_NAME)), None)
        if main is None:
            raise RuntimeError("no thread named %r: %s" % (MAIN_NAME, sorted(t.name for t in self.threads.values())))
        for t in list(self.threads.values()):    # (the first walk loads the modules' tables: not part of the span)
            self.sample(t)
            t.stacks.clear()
            t.cyc, t.cpu0 = self.cycles(t), self.cpu(t)
        self.held = 0.0
        ctypes.windll.winmm.timeBeginPeriod(1)
        t0 = time.perf_counter()
        n = 0
        while time.perf_counter() - t0 < seconds:
            self.sample(main)
            n += 1
            if n % every == 0:
                for t in self.threads.values():
                    if t is not main:
                        c = self.cycles(t)
                        if c - t.cyc > 200000:      # (about 50 us of work since the last look)
                            self.sample(t)
                        t.cyc = c
            if n % (every * 200) == 0:
                self.refresh()
            time.sleep(gap)
        wall = time.perf_counter() - t0
        ctypes.windll.winmm.timeEndPeriod(1)
        out = []
        for t in self.threads.values():
            out.append({"tid": t.tid, "name": t.name, "main": t is main, "cpu_s": round(self.cpu(t) - t.cpu0, 3),
                        "samples": sum(t.stacks.values()), "stacks": t.stacks})
        return wall, n, sorted(out, key=lambda x: -x["cpu_s"])


class GpuLoad:
    """Windows' per-process GPU engine counters (the numbers Task Manager shows), read before and after a span."""

    def __init__(self, pid):
        self.ok = False
        try:
            self.p = p = ctypes.WinDLL("pdh")
            self.q, self.c = ctypes.c_void_p(), ctypes.c_void_p()
            p.PdhAddEnglishCounterW.argtypes = [ctypes.c_void_p, wt.LPCWSTR, ctypes.c_void_p, ctypes.c_void_p]
            p.PdhCollectQueryData.argtypes = [ctypes.c_void_p]
            p.PdhGetFormattedCounterArrayW.argtypes = [ctypes.c_void_p, wt.DWORD, ctypes.c_void_p, ctypes.c_void_p,
                                                       ctypes.c_void_p]
            self.ok = (p.PdhOpenQueryW(None, None, ctypes.byref(self.q)) == 0 and p.PdhAddEnglishCounterW(
                self.q, "\\GPU Engine(pid_%d_*)\\Utilization Percentage" % pid, None, ctypes.byref(self.c)) == 0)
            if self.ok:
                p.PdhCollectQueryData(self.q)
        except (OSError, AttributeError):
            pass

    def read(self):
        """{engine type: percent} over the span since the last read."""
        if not self.ok or self.p.PdhCollectQueryData(self.q) != 0:
            return {}
        size, count = wt.DWORD(0), wt.DWORD(0)
        self.p.PdhGetFormattedCounterArrayW(self.c, 0x200, ctypes.byref(size), ctypes.byref(count), None)
        if not size.value:
            return {}
        buf = ctypes.create_string_buffer(size.value)
        if self.p.PdhGetFormattedCounterArrayW(self.c, 0x200, ctypes.byref(size), ctypes.byref(count), buf) != 0:
            return {}
        out = collections.Counter()
        for i in range(count.value):             # PDH_FMT_COUNTERVALUE_ITEM_W: name pointer, status, double
            ptr, status, val = struct.unpack_from("<QI4xd", buf.raw, i * 24)
            m = re.search(r"engtype_(.*)$", ctypes.wstring_at(ptr))
            if status in (0, 1) and m:
                out[m.group(1)] += val
        return {k: round(v, 1) for k, v in out.items() if v >= 0.05}


def fold(namer, stacks):
    """[[names from the outermost in, samples]]: addresses of one function folded together."""
    names, out = {}, collections.Counter()
    for chain, n in stacks.items():
        row = []
        for i, a in enumerate(chain):
            key = a if i == 0 else a - 1         # (a return address may be the next function's first byte)
            if key not in names:
                names[key] = re.sub(r"\+0x[0-9A-F]+$", "", namer.name(key))
            row.append(names[key])
        out[tuple(reversed(row))] += n
    return [[list(k), n] for k, n in out.most_common()]


def short(name):
    return re.sub(r"^__imp__", "", name)


def report(data, thread=None, under=None, depth=14, floor=1.0, echo=print):
    echo("%.1f s, main thread sampled %d times, held %.1f%% of the time by the sampler; GPU %s" % (
        data["wall"], data["ticks"], 100 * data["held"] / data["wall"], data["gpu"]))
    for t in data["threads"][:16]:
        echo("  %6d %-34s cpu %6.1f%% of a core, %6d samples" % (t["tid"], t["name"][:34],
                                                                100 * t["cpu_s"] / data["wall"], t["samples"]))
    for t in data["threads"]:
        if not (t["main"] if thread is None else (thread.lower() in t["name"].lower() or thread == str(t["tid"]))):
            continue
        total = sum(n for _, n in t["stacks"]) or 1
        tree, incl, leaf = {}, collections.Counter(), collections.Counter()
        for names, n in t["stacks"]:
            names = [short(x) for x in names]
            if under:
                if under not in names:
                    continue
                names = names[names.index(under):]
            for x in set(names):
                incl[x] += n
            leaf[names[-1]] += n
            node = tree
            for x in names:
                node = node.setdefault(x, [0, {}])
                node[0] += n
                node = node[1]
        echo("\n== %s (%d): %d samples%s" % (t["name"], t["tid"], total, " under " + under if under else ""))

        def show(node, level):
            for name, (n, kids) in sorted(node.items(), key=lambda kv: -kv[1][0]):
                if 100.0 * n / total >= floor and level < depth:
                    echo("%6.1f%% %s%s" % (100.0 * n / total, "  " * level, name))
                    show(kids, level + 1)
        show(tree, 0)
        echo("\n  by function, callees included:")
        for x, n in incl.most_common(60):
            echo("%6.1f%%  %s" % (100.0 * n / total, x))
        echo("\n  by function, its own code only:")
        for x, n in leaf.most_common(45):
            echo("%6.1f%%  %s" % (100.0 * n / total, x))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pid", type=int)
    ap.add_argument("--copy", help="the folder the running game's exe is in (or under)")
    ap.add_argument("--seconds", type=float, default=30)
    ap.add_argument("--gap", type=float, default=0.004)
    ap.add_argument("--every", type=int, default=5)
    ap.add_argument("--out")
    ap.add_argument("--report")
    ap.add_argument("--thread")
    ap.add_argument("--under")
    ap.add_argument("--depth", type=int, default=14)
    ap.add_argument("--min", type=float, default=1.0)
    a = ap.parse_args()
    if a.report:
        with open(a.report, encoding="utf-8") as f:
            report(json.load(f), a.thread, a.under, a.depth, a.min)
        return 0
    pid = a.pid or (find_pid(a.copy) if a.copy else None)
    if not pid:
        print("no game to sample (--pid or --copy)")
        return 1
    s = Sampler(pid)
    gpu = GpuLoad(pid)
    wall, n, threads = s.run(a.seconds, a.gap, a.every)
    load = gpu.read()
    for t in threads:
        t["stacks"] = fold(s.namer, t["stacks"])
    s.walker.close()
    data = {"exe": s.exe, "wall": wall, "ticks": n, "held": s.held, "gpu": load, "threads": threads}
    if a.out:
        os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
        with open(a.out, "w", encoding="utf-8") as f:
            json.dump(data, f)
    print(json.dumps({"pid": pid, "seconds": round(wall, 1), "ticks": n, "held_pct": round(100 * s.held / wall, 1),
                      "gpu": load, "busy": [[t["name"], round(100 * t["cpu_s"] / wall, 1)] for t in threads[:10]],
                      "out": a.out}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
