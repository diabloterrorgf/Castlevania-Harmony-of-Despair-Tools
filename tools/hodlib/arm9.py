"""The Nintendo DS's main processor for running small pieces of a DS game's own code (Enemy Import: the test room of Order of Ecclesia,
Portrait of Ruin and Dawn of Sorrow), read from the player's own ROM. arm7.ARM7 with what ARMv5TE adds, and the DS's memory.

ARM9 adds to arm7.ARM7: BLX (both forms, and Thumb's), CLZ, QADD/QSUB/QDADD/QDSUB, SMULxy/SMLAxy/SMULWy/SMLAWy/SMLALxy, LDRD/STRD, PLD (does
nothing), and a load into PC that switches between ARM and Thumb by its lowest bit. System coprocessor instructions (caches, memory
protection) do nothing; a read of them gives 0. The Q flag is not kept. Not taken over, since compilers don't write them: a store of several
registers that changes a base in its own list, a halfword read from an odd address.

DSMemory: main memory 4 MB at 0x02000000 (mirrored every 4 MB up to 0x02700000; the last MB, where the data TCM and the shared area lie, is
storage of its own), instruction TCM 32 KB at 0x01FF8000 and its mirrors below 0x02000000, the registers at 0x04000000 as plain storage except the
divider (0x04000280) and the square root (0x040002B0), palettes, picture memory and OAM as plain storage. Anything else is a data abort. No
clocks, no interrupts, no DMA: code that waits for one has to be stubbed with a hook.
"""
import math

from . import arm7, arm9_blocks
from .arm7 import M32, CpuException, EXC_DABT, EXC_PABT

__all__ = ["ARM9", "DSMemory"]

MAIN, MAIN_SIZE = 0x02000000, 0x400000
HIGH, HIGH_SIZE = 0x02700000, 0x100000
ITCM, ITCM_SIZE = 0x01FF8000, 0x8000
_PLAIN = {4: (0x04000000, 0x2000), 5: (0x05000000, 0x800), 6: (0x06000000, 0x8A4000), 7: (0x07000000, 0x800)}
_DIV, _DIV_END, _SQRT, _SQRT_END = 0x04000280, 0x040002B0, 0x040002B0, 0x040002C0
_INTS, _BITS = {int}, frozenset((0, 1))


def _interwork(v):
    return v if v & 1 else v & 0xFFFFFFFC


def _signed(v, bits):
    return v - (1 << bits) if v >> (bits - 1) & 1 else v


class DSMemory:
    """See the module's head. The CPU's accessors r8 ... w32, and for the host load, read_bytes, u8 ... s32, w8h ... w32h."""

    def __init__(self):
        self.main, self.high, self.itcm = bytearray(MAIN_SIZE), bytearray(HIGH_SIZE), bytearray(ITCM_SIZE)
        self.plain = {top: (base, bytearray(n)) for top, (base, n) in _PLAIN.items()}
        self.code_marks = {id(b): bytearray(len(b) >> 2) for b in (self.main, self.high, self.itcm)}
        self._listeners, self._invalidators = [], []
        views = [memoryview(b).cast(t) for b in (self.main, self.high) for t in "IHB"]
        self.views = views[:3] + [self.code_marks[id(self.main)]] + views[3:] + [self.code_marks[id(self.high)]]        # (for arm9_blocks.py)
        for size in (1, 2, 4):
            setattr(self, "r%d" % (8 * size), self._reader(size))
            setattr(self, "w%d" % (8 * size), self._writer(size))
        self._host()

    # ---- where an address lies
    def _where(self, a):
        """(buffer, offset, the address without mirrors), or None."""
        top = a >> 24
        if top == 2:
            if HIGH <= a < HIGH + HIGH_SIZE:
                return self.high, a - HIGH, a
            o = a & (MAIN_SIZE - 1)
            return self.main, o, MAIN | o
        if top == 1:
            o = a & (ITCM_SIZE - 1)
            return self.itcm, o, ITCM | o
        got = self.plain.get(top)
        if got and a - got[0] < len(got[1]):
            return got[1], a - got[0], a
        return None

    def _reader(self, size):
        sh, low = size >> 1, ~(size - 1)
        main, high = (memoryview(b).cast("BHxI"[size - 1]) for b in (self.main, self.high))
        where, sums = self._where, self._sums

        def rd(a):
            if 0x02000000 <= a < 0x02700000:
                return main[(a & 0x3FFFFF) >> sh]
            if 0x02700000 <= a < 0x02800000:
                return high[a - 0x02700000 >> sh]
            a &= low
            got = where(a)
            if got is None:
                raise CpuException(EXC_DABT, badvaddr=a, detail="read of %d byte(s) from unmapped memory" % size)
            if _DIV <= a < _SQRT_END:
                sums(a)
            return int.from_bytes(got[0][got[1]:got[1] + size], "little")
        return rd

    def _writer(self, size):
        sh, low = size >> 1, ~(size - 1)
        main, high = (memoryview(b).cast("BHxI"[size - 1]) for b in (self.main, self.high))
        marks, above, where = self.code_marks[id(self.main)], self.code_marks[id(self.high)], self._where

        def wr(a, v):
            if 0x02000000 <= a < 0x02700000:
                o = a & 0x3FFFFF
                main[o >> sh] = v
                if marks[o >> 2]:
                    self._code_written(MAIN | o & ~3)
                return
            if 0x02700000 <= a < 0x02800000:
                o = a - 0x02700000
                high[o >> sh] = v
                if above[o >> 2]:
                    self._code_written(HIGH + (o & ~3))
                return
            a &= low
            got = where(a)
            if got is None:
                raise CpuException(EXC_DABT, badvaddr=a, detail="write of %d byte(s) to unmapped memory" % size)
            got[0][got[1]:got[1] + size] = v.to_bytes(size, "little")
            m = self.code_marks.get(id(got[0]))
            if m and m[got[1] >> 2]:
                self._code_written(got[2] & ~3)
        return wr

    def _sums(self, a):
        """The divider's and the square root's results, worked out when they are read."""
        io = self.plain[4][1]

        def get(at, n):
            return int.from_bytes(io[at - 0x04000000:at - 0x04000000 + n], "little")

        def put(at, v):
            io[at - 0x04000000:at - 0x04000000 + 8] = (v & arm7.M64).to_bytes(8, "little")
        if a < _DIV_END:
            mode = get(0x04000280, 2) & 3
            n = _signed(get(0x04000290, 4), 32) if mode == 0 else _signed(get(0x04000290, 8), 64)
            d = _signed(get(0x04000298, 8), 64) if mode == 2 else _signed(get(0x04000298, 4), 32)
            io[0x281] = io[0x281] & 0x3F | (0x40 if get(0x04000298, 8) == 0 else 0)          # (and it is never busy)
            if d == 0:
                q, r = (1 if n < 0 else -1), n
                if mode == 0:                         # (the upper half comes out the other way round there)
                    q = (q & M32) | ((0 if n < 0 else M32) ^ M32) << 32
            else:
                q = abs(n) // abs(d) * (1 if (n < 0) == (d < 0) else -1)
                r = n - q * d
                if mode == 0 and q == 1 << 31:        # (the one quotient that doesn't fit)
                    q = 0x80000000
            put(0x040002A0, q)
            put(0x040002A8, r)
        else:
            io[0x2B1] &= 0x7F
            v = get(0x040002B8, 8) if io[0x2B0] & 1 else get(0x040002B8, 4)
            io[0x2B4:0x2B8] = math.isqrt(v).to_bytes(4, "little")

    # ---- code
    def fetch(self, a, size):
        got = self._where(a & M32)
        marks = got and self.code_marks.get(id(got[0]))
        if not marks:
            raise CpuException(EXC_PABT, badvaddr=a, detail="instructions run only from main memory and the TCM")
        marks[got[1] >> 2] = 1
        return int.from_bytes(got[0][got[1]:got[1] + size], "little"), got[2]

    def mark(self, a, n):
        """These words are code somebody keeps in another form."""
        buf, o, _ = self._region(a, n)
        self.code_marks[id(buf)][o >> 2:(o + n + 3) >> 2] = b"\1" * ((o + n + 3 >> 2) - (o >> 2))

    def code_marks_at(self, a):
        buf, o, _ = self._where(a)
        return self.code_marks[id(buf)][o >> 2]

    def _code_written(self, word):
        buf, o, _ = self._where(word)
        self.code_marks[id(buf)][o >> 2] = 0
        for f in self._invalidators:
            f(word)

    # ---- for the host
    def _region(self, a, n):
        got = self._where(a & M32)
        if got is None or got[1] + n > len(got[0]):
            raise ValueError("range %08X+%X is not inside one memory region" % (a, n))
        return got

    def load(self, a, data):
        data = bytes(data)
        buf, o, can = self._region(a, len(data))
        buf[o:o + len(data)] = data
        marks = self.code_marks.get(id(buf))
        if marks:
            lo, hi = o >> 2, (o + len(data) + 3) >> 2
            i = marks.find(1, lo, hi)
            while i >= 0:
                self._code_written(can - o + (i << 2))
                i = marks.find(1, i + 1, hi)

    def read_bytes(self, a, n):
        buf, o, _ = self._region(a, n)
        return bytes(buf[o:o + n])

    def _host(self):
        """u8 ... s32 and w8h ... w32h: main memory in place, the rest as read_bytes and load have it."""
        marks = self.code_marks[id(self.main)]

        def one(size, signed):
            view, bits = memoryview(self.main).cast(("Bb", "Hh", "", "Ii")[size - 1][signed]), 8 * size

            def get(a):
                if 0x02000000 <= a < 0x02700000 and not a & size - 1:
                    return view[(a & 0x3FFFFF) // size]
                v = int.from_bytes(self.read_bytes(a, size), "little")
                return _signed(v, bits) if signed else v

            def put(a, v):
                if 0x02000000 <= a < 0x02700000 and not a & size - 1 and not marks[(a & 0x3FFFFF) >> 2]:
                    view[(a & 0x3FFFFF) // size] = v & (1 << bits) - 1
                else:
                    self.load(a, (v & (1 << bits) - 1).to_bytes(size, "little"))
            return get, put
        for size in (1, 2, 4):
            n = 8 * size
            get, put = one(size, 0)
            setattr(self, "u%d" % n, get)
            setattr(self, "w%dh" % n, put)
            setattr(self, "s%d" % n, one(size, 1)[0])


class ARM9(arm7.ARM7):
    def __init__(self, mem=None, **k):
        super().__init__(DSMemory() if mem is None else mem, **k)
        self._blocks, self._held, self._left, self._fault = {}, set(), [0], None          # (where a block begins: its function, False for the plain way)

    # ---- straight runs of code at once (arm9_blocks.py)
    def flush_cache(self):
        super().flush_cache()
        self._blocks.clear()
        self._held.clear()

    def _drop(self, a):
        """No block may hold this word any more."""
        self._blocks.pop(a, None)
        if a in self._held:
            for head in [h for h, f in self._blocks.items() if f and a in arm9_blocks.RUNNING[f.__code__]]:
                del self._blocks[head]
            self._held.discard(a)

    def _invalidate_word(self, can):
        super()._invalidate_word(can)
        held = can in self._held
        self._drop(can)
        if held:
            arm9_blocks.check_running(can)

    def _forget(self, addr):
        super()._forget(addr)
        self._drop(addr & 0xFFFFFFFC)

    def _block_at(self, pc):
        """The block that begins here, or None; what can't have one is remembered."""
        if pc & 3 or pc in self.pc_hooks or pc in self._stops:
            self._blocks[pc] = False
            return None
        t = arm9_blocks.template(self, pc)
        if not t:
            if t is False:
                self._blocks[pc] = False
            return None
        f = self._blocks[pc] = t.bind(self)
        self._held |= t.held
        return f

    def _check_regs(self, who):
        r, fl = self._own
        if self.regs is r and self.flags is fl and len(r) == 16 and len(fl) == 4 and set(map(type, r)) == _INTS and min(r) >= 0 and max(r) <= M32 and _BITS.issuperset(fl):
            return
        super()._check_regs(who)                                               # (which says what is wrong)

    def run_call(self, func, args=(), ra_trap=arm7.RA_TRAP, max_steps=1000000, sp=None, on_limit="raise", thumb=None):
        """arm7.ARM7.run_call; the common kind (no hook around it, up to four plain numbers, a stop that is already there) the short way."""
        if self._depth or thumb is not None or ra_trap not in self._stops or type(args) is not tuple or len(args) > 4 or any(
                type(v) is not int or not 0 <= v <= M32 for v in args + (func, self.regs[13] if sp is None else sp)):
            return super().run_call(func, args, ra_trap, max_steps, sp, on_limit, thumb)
        if on_limit not in ("raise", "return") or type(max_steps) is not int or not 0 <= max_steps <= arm7.MAX_STEPS or self._closed:
            return super().run_call(func, args, ra_trap, max_steps, sp, on_limit, thumb)
        r = self.regs
        if sp is not None:
            r[13] = sp
        r[:len(args)] = args
        r[14] = ra_trap
        self._pcx = func if func & 1 else func & 0xFFFFFFFC
        r[15] = self._pcx & 0xFFFFFFFE
        return self.run(max_steps, on_limit)

    def run(self, max_steps=1000000, on_limit="raise"):
        """arm7.ARM7.run with the same results, in blocks where there are some. The last steps before the limit go one by one."""
        if on_limit not in ("raise", "return") or self.exceptions != "raise" or self._ranges is not None or self._closed or type(max_steps) is not int or not arm9_blocks.LONGEST <= max_steps <= arm7.MAX_STEPS:
            return super().run(max_steps, on_limit)
        self._check_regs("the caller")
        r, left, blocks, get, decode, longest = self.regs, self._left, self._blocks, self._cache.get, self._decode, arm9_blocks.LONGEST
        saved, before = (self._redirect, self._halt, self._bios_left), left[0]
        self._redirect, self._halt, self._bios_left = None, False, max(max_steps, arm7.BIOS_BUDGET_FLOOR)
        self._depth += 1
        pc, left[0], reason = self._pcx, max_steps, None
        try:
            while reason is None and left[0] >= longest:
                f = blocks.get(pc)
                if f is None:
                    f = self._block_at(pc)
                if f:
                    pc = f()
                    continue
                while True:                                                     # (one by one, up to the next jump)
                    f = get(pc) or decode(pc)
                    t = f()
                    if t < 0:
                        if t == arm7._SIG_STOP:
                            reason = "trap"
                            break
                        if t == arm7._SIG_HALT:
                            pc, reason = self._resume, "hook"
                            left[0] -= 1
                            break
                        cb = self.pc_hooks.get(pc & 0xFFFFFFFE)
                        self._pcx, r[15] = pc, pc & 0xFFFFFFFE
                        self._redirect, self._halt = None, False
                        cb(self)
                        self._check_regs("the hook at PC=%08X" % (pc & 0xFFFFFFFE))
                        if self._halt:
                            pc, reason = self._pcx if self._redirect is None else self._redirect, "hook"
                            break
                        t = self._redirect if self._redirect is not None else self._pcx if self._pcx != pc else self._original(pc)()
                        if t == arm7._SIG_HALT:
                            pc, reason = self._resume, "hook"
                            left[0] -= 1
                            break
                    left[0] -= 1
                    on = t == pc + 4
                    pc = t
                    if not on or left[0] < longest:
                        break
        except CpuException as ex:
            if self._fault is not None:                                         # (inside a block, which has said how far it came)
                pc, self._fault = self._fault, None
            if ex.pc is None:
                ex.pc = pc & 0xFFFFFFFE
            raise
        finally:
            done = max_steps - left[0]
            self._pcx, r[15] = pc, pc & 0xFFFFFFFE
            self.steps += done
            self._depth -= 1
            self._redirect, self._halt, self._bios_left = saved
            rest, left[0] = left[0], before
        if reason is None:
            res = super().run(rest, "return")
            reason, done = res.reason, done + res.steps
            if reason == "limit" and on_limit == "raise":
                raise arm7.StepLimit(done, self._pcx & 0xFFFFFFFE)
        return arm7.RunResult(reason, done, r[0], r[1], self._pcx & 0xFFFFFFFE)

    # ---- a load into PC switches the state
    def _ls(self, kind, d, n, oform, P_, U, wb, nx, cond=14, setpc=False, pv=0, sval=None, thumb=False, **kw):
        if d != 15 or kind != "ldr":
            return super()._ls(kind, d, n, oform, P_, U, wb, nx, cond, setpc, pv, sval, thumb, **kw)
        P = self._params(nx)
        P.update(kw, n=n, d=d, pv=pv, sv=0, wpc=_interwork)
        return arm7._compile(arm7._ls_src(kind, oform, P_, U, wb, cond, setpc, True, False))(**P)

    def _block(self, a, nx, n, rlist, load, P_, U, W, S, thumb, pcstore):
        f = super()._block(a, nx, n, rlist, load, P_, U, W, S, thumb, pcstore)
        if not load or not rlist >> 15 & 1 or S:
            return f
        r = self.regs

        def g():
            f()
            return _interwork(r[15])
        return g

    # ---- the new instructions
    def _build_arm(self, w, a):
        cond, nx, r = w >> 28, (a + 4) & M32, self.regs
        if cond == 15:
            if (w >> 25) & 7 == 5:                                      # BLX to Thumb code
                off = _signed(w & 0xFFFFFF, 24) << 2 | (w >> 24 & 1) << 1
                tgt = (a + 8 + off) & M32 | 1

                def f():
                    r[14] = nx
                    return tgt
                return f
            if (w & 0x0D70F000) == 0x0550F000:                          # PLD
                return arm7._nop_maker(nx)
            return self._undef("ARM %08X at %08X" % (w, a))
        f = self._new(w, a, nx)
        return super()._build_arm(w, a) if f is None else self._cond_wrap(cond, f, nx)

    def _new(self, w, a, nx):
        r = self.regs
        n, d, s, m = w >> 16 & 15, w >> 12 & 15, w >> 8 & 15, w & 15
        if (w & 0x0FFFFFF0) == 0x012FFF30:                              # BLX to a register
            def f():
                t = r[m]
                r[14] = nx
                return _interwork(t)
            return f
        if (w & 0x0FFF0FF0) == 0x016F0F10:                              # CLZ
            def f():
                r[d] = 32 - r[m].bit_length()
                return nx
            return f
        if (w & 0x0F900FF0) == 0x01000050:                              # QADD, QSUB, QDADD, QDSUB
            op = w >> 21 & 3

            def fit(v):
                return max(-0x80000000, min(0x7FFFFFFF, v))

            def f():
                b = _signed(r[n], 32)
                b = fit(2 * b) if op & 2 else b
                x = _signed(r[m], 32)
                r[d] = fit(x - b if op & 1 else x + b) & M32
                return nx
            return f
        if (w & 0x0F900090) == 0x01000080:                              # the short multiplications (rd is at 16, rn at 12)
            op, x, y = w >> 21 & 3, 16 * (w >> 5 & 1), 16 * (w >> 6 & 1)

            def f():
                b = _signed(r[s] >> y & 0xFFFF, 16)
                if op == 1:                                             # SMLAWy, SMULWy
                    v = _signed(r[m], 32) * b >> 16
                    r[n] = (v if x else v + r[d]) & M32
                    return nx
                v = _signed(r[m] >> x & 0xFFFF, 16) * b
                if op == 2:                                             # SMLALxy
                    v = (v + (r[n] << 32 | r[d])) & arm7.M64
                    r[d], r[n] = v & M32, v >> 32
                else:                                                   # SMLAxy, SMULxy
                    r[n] = (v if op == 3 else v + r[d]) & M32
                return nx
            return f
        if (w & 0x0E1000D0) == 0x000000D0:                              # LDRD, STRD
            pre, up, imm, back = w >> 24 & 1, w >> 23 & 1, w >> 22 & 1, w >> 21 & 1
            store, k = w >> 5 & 1, (w >> 4 & 0xF0) | m
            rd32, wr32 = self.mem.r32, self.mem.w32

            def f():
                base = r[n] if n != 15 else a + 8
                off = k if imm else r[m]
                new = (base + off if up else base - off) & M32
                at = new if pre else base
                if store:
                    wr32(at, r[d])
                    wr32((at + 4) & M32, r[d + 1])
                if back or not pre:
                    r[n] = new
                if not store:
                    r[d], r[d + 1] = rd32(at), rd32((at + 4) & M32)
                return nx
            if d & 1 or d == 14:
                return self._undef("ARM %08X at %08X (an odd pair of registers)" % (w, a))
            return f
        if (w & 0x0F000010) == 0x0E000010 and s == 15:                  # the system coprocessor
            if w >> 20 & 1 and d != 15:
                def f():
                    r[d] = 0
                    return nx
                return f
            return arm7._nop_maker(nx)
        return None

    def _build_thumb(self, h, a):
        r, nx = self.regs, (a + 2) & M32 | 1
        if (h & 0xFF87) == 0x4780:                                      # BLX to a register
            m = h >> 3 & 15

            def f():
                t = r[m]
                r[14] = nx
                return _interwork(t)
            return f
        if h >> 11 == 0x1D:                                             # BLX's second half: to ARM code
            off = (h & 0x7FF) << 1

            def f():
                t = (r[14] + off) & 0xFFFFFFFC
                r[14] = nx
                return t
            return f
        return super()._build_thumb(h, a)
