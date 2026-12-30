"""Straight runs of ARM code as one Python function each: what makes arm9.ARM9 fast. The results are those of the plain loop in arm7.py to the
bit: registers, flags, memory, the number of steps, and where and how a fault stops the run.

A block begins where a jump leads, follows the code through jumps whose goal is known, leaves it at the others, and ends before a hook, a stop
address, Thumb code or an instruction it doesn't know: those, and code that rarely runs, go the plain way. In a block the registers are local
names, a flag is worked out only where it is asked for, and main memory is read and written in place. Its source is made once for each piece
of code (TEMPLATES, all processors of this Python share it) and bound to a processor's registers and memory.

A write over code drops the blocks that hold it. A block that writes over itself is refused (CpuError): the plain loop would run the new code
in the middle of it."""
import re
import sys

from . import arm7
from .arm7 import M32, CpuError, CpuException

HOT = 48                       # (so often a place is reached before its block is made)
LONGEST = 96                   # (instructions in a block at most)
TEMPLATES, COUNTS = {}, {}
RUNNING = {}                   # (a block's code: the addresses it holds)
_COND = {0: ("Z", 1), 1: ("Z", 0), 2: ("C", 1), 3: ("C", 0), 4: ("N", 1), 5: ("N", 0), 6: ("V", 1), 7: ("V", 0)}
_SUB = {0: "==", 1: "!=", 2: ">=", 3: "<", 8: ">", 9: "<=", 10: ">=", 11: "<", 12: ">", 13: "<="}
_NAME = re.compile(r"\br\[(\w+)\]")


class _Unknown(Exception):
    pass


class _Maker:
    """The source of one block. read(address): the instruction there; cut(address): must a block end before it?
    likely(address): is a jump there taken more often than not? Then the block goes on there."""

    def __init__(self, head, read, cut, likely=lambda goal: False):
        # (a name of its own: two pieces of code that read the same would else be one key in RUNNING)
        self.likely, self.called = likely, "arm9_block_%08X_%d" % (head, len(RUNNING))
        self.head, self.lines, self.at, self.addrs = head, [], [], []
        self.flags, self.sub = {"N": "fl[0]", "Z": "fl[1]", "C": "fl[2]", "V": "fl[3]"}, None
        self.known, self.load, self.first, self.loops = {}, set(), {}, False
        self.open, self.ind, self.cond, self.states, self.wrote, self.forgets = None, "", 14, [], [], None
        a, end = head, None
        while True:
            if a in self.addrs or len(self.addrs) >= LONGEST or cut(a):
                end = a
                break
            w = read(a)
            if w is None:
                end = a
                break
            keep = len(self.lines), dict(self.flags), self.sub, self.open, set(self.load), dict(self.first), dict(self.known), len(self.wrote)
            self.i = len(self.addrs)
            self.addrs.append(a)
            try:
                a = self.one(w, a)
            except _Unknown:
                n, self.flags, self.sub, self.open, self.load, self.first, self.known, m = keep
                del self.lines[n:], self.at[n:], self.wrote[m:]
                self.addrs.pop()
                end = a
                break
            self.states.append(tuple(self.flags[n] for n in "NZCV"))
            if self.forgets is None:                   # (does it set all flags before anything can ask for them or leave?)
                so_far = " ".join(self.lines)
                if re.search(r"fl\[|return|rd\d|wr\d", so_far):
                    self.forgets = False
                elif not any("fl[" in x for x in self.states[-1]):
                    self.forgets = True
            if a is None:
                break
        if end is not None and self.addrs:
            self.ind, self.i = "", len(self.addrs) - 1
            self.leave(end)

    # ---- pieces of source
    def put(self, line):
        self.lines.append(self.ind + line)
        self.at.append(self.i)

    def reg(self, n, pv):
        if n == 15:
            return str(pv)
        if n not in self.first:
            self.load.add(n)
        return "R%d" % n

    def set(self, n):
        """Its name, to be written (after everything an instruction reads)."""
        if self.cond != 14 and n not in self.first:
            self.load.add(n)
        self.first.setdefault(n, self.i)
        self.wrote.append((len(self.lines), n))
        self.known.pop(n, None)
        return "R%d" % n

    def cond_src(self, c):
        """A condition as source."""
        if self.sub:
            a, b = self.sub
            if c in (4, 5):
                return "%s(%s - %s) & 0x80000000" % ("" if c == 4 else "not ", a, b)
            if c in (10, 11, 12, 13):
                a, b = (str(int(x) ^ 0x80000000) if x.isdigit() else "(%s ^ 0x80000000)" % x for x in (a, b))
            if c in _SUB:
                return "%s %s %s" % (a, _SUB[c], b)
        f = self.flags
        if c in _COND:
            n, on = _COND[c]
            return f[n] if on else "not " + f[n]
        return {8: "%(C)s and not %(Z)s", 9: "not %(C)s or %(Z)s", 10: "%(N)s == %(V)s", 11: "%(N)s != %(V)s", 12: "not %(Z)s and %(N)s == %(V)s",
                13: "%(Z)s or %(N)s != %(V)s"}[c] % f

    def leave(self, goal):
        """The way out: what changed goes back, then on to `goal` (a number or source)."""
        steps = self.i + 1
        if goal == self.head and self.forgets:
            self.loops = True
            self.put("if left[0] >= %d:" % (LONGEST + steps))
            self.put(" left[0] -= %d" % steps)
            self.put(" continue")
        for k, n in enumerate("NZCV"):
            if self.flags[n] != "fl[%d]" % k:
                self.put("%s = %s" % ("t%d" % k, self.flags[n]))
        for k, n in enumerate("NZCV"):
            if self.flags[n] != "fl[%d]" % k:
                self.put("fl[%d] = t%d" % (k, k))
        self.put("left[0] -= %d" % steps)
        if goal == self.head:
            self.loops = True
            self.put("if left[0] >= %d: continue" % LONGEST)
        self.put("@back")                              # (which registers: known once all is written)
        self.put("return %s" % goal)

    def new_flags(self, **f):
        """Flags an instruction sets, as source; where it may be left out, they are worked out both ways."""
        self.sub = None
        if self.cond == 14:
            self.flags.update(f)
            return
        for n in self.flags:
            if n in f:
                self.put("%s%d = %s" % (n, self.i, f[n]))

    # ---- one instruction
    def one(self, w, a):
        """Its source; where it goes on, None when the block ends here."""
        cond = self.cond = w >> 28
        nx = (a + 4) & M32
        if cond == 15:
            if (w & 0x0D70F000) == 0x0550F000:
                return nx                              # (PLD)
            raise _Unknown
        cls = w >> 25 & 7
        if cls == 5 and cond != 14 and not w >> 24 & 1:
            goal = self.goal(w, a)
            if goal not in (nx, self.head) and self.likely(goal):
                self.ind, self.open = "", None
                self.put("if %s:" % self.cond_src(cond ^ 1))
                self.ind = " "
                self.leave(nx)
                return goal
        sets = cls <= 1 and w >> 20 & 1 and not (cls == 0 and (w & 0x90) == 0x90 and w & 0x60) or cls == 0 and (w & 0xF0) == 0x90 and w >> 20 & 1
        self.ind = ""
        if cond != 14:
            if self.open == cond and not sets:
                self.ind = " "
            else:
                test = self.cond_src(cond)
                if sets:                               # (every flag gets a name of its own first: this may change them or not)
                    self.put("K%d = %s" % (self.i, test))
                    test = "K%d" % self.i
                    for n in "NZCV":
                        self.put("%s%d = %s" % (n, self.i, self.flags[n]))
                self.put("if %s:" % test)
                self.ind = " "
                self.lines.append(" pass")
                self.at.append(self.i)
        known = dict(self.known)
        goes = self.body(w, a, nx, cls)
        if cond != 14 and sets:
            self.flags, self.sub = {f: "%s%d" % (f, self.i) for f in "NZCV"}, None
        self.open = cond if cond != 14 and not sets else None
        if cond == 14:
            return goes
        self.known = {k: v for k, v in self.known.items() if known.get(k) == v}
        if goes != nx:                                 # (a jump that may be left out: the way out stands inside)
            if goes is not None:
                self.leave(goes)
            self.open = None
        return nx

    def shifted(self, w, need_c, pv):
        """(operand 2 as source, its carry as source or None) of a register that is shifted."""
        i, m = self.i, self.reg(w & 15, pv)
        typ = w >> 5 & 3
        if w & 0x10:
            s = self.reg(w >> 8 & 15, pv)
            form = ("rlsl", "rlsr", "rasr", "rror")[typ]
            sub = dict(m=m, s=s)
        else:
            form, k, k2, k3 = arm7._imm_shift_form(typ, w >> 7 & 31)
            if form == "lsl0":
                return m, None
            sub = dict(m=m, k=k, k2=k2, k3=k3)
        lines, carry = arm7._op2(form, need_c)

        def fill(x):
            x = _NAME.sub(lambda g: sub[g.group(1)], x).replace("fl[2]", "(%s)" % self.flags["C"])
            x = re.sub(r"\bk([23]?)\b", lambda g: str(sub["k" + g.group(1)]), x)
            return re.sub(r"\b(b|v|t|sc)\b", lambda g: "%s_%d" % (g.group(1), i), x)
        if len(lines) == 1 and not need_c:
            return "(%s)" % fill(lines[0]).split(" = ", 1)[1], None
        for x in lines:
            self.put(fill(x))
        return "b_%d" % i, fill(carry) if carry else None

    def name(self, src, letter):
        """A value under a name nothing else gets (numbers stay as they are)."""
        if src.isdigit():
            return src
        self.put("%s%d = %s" % (letter, self.i, src))
        return "%s%d" % (letter, self.i)

    def body(self, w, a, nx, cls):
        if cls > 5:
            raise _Unknown                             # (coprocessors, SWI)
        i, pv = self.i, (a + 8) & M32
        n, d, s, m = w >> 16 & 15, w >> 12 & 15, w >> 8 & 15, w & 15
        if cls == 5:
            goal = self.goal(w, a)
            if w >> 24 & 1:
                self.put("%s = %d" % (self.set(14), nx))
                self.known[14] = nx
            return goal
        if cls == 4:
            return self.several(w, nx, n, a)
        if cls in (2, 3):
            if cls == 3 and w & 0x10 or n == 15 and (w >> 21 & 1 or not w >> 24 & 1):
                raise _Unknown
            b = str(w & 0xFFF) if cls == 2 else self.shifted(w, False, pv)[0]
            kind = ("ldrb" if w >> 22 & 1 else "ldr") if w >> 20 & 1 else ("strb" if w >> 22 & 1 else "str")
            return self.single(kind, w, n, d, b, a, nx)
        if cls == 0 and (w & 0x90) == 0x90:
            if w & 0x60:
                if not w >> 20 & 1 and w & 0x60 != 0x20 or n == 15 and (w >> 21 & 1 or not w >> 24 & 1):
                    raise _Unknown                     # (two words at once)
                kind = {1: "ldrh", 2: "ldrsb", 3: "ldrsh"}[w >> 5 & 3] if w >> 20 & 1 else "strh"
                return self.single(kind, w, n, d, str(w >> 4 & 0xF0 | m) if w >> 22 & 1 else self.reg(m, pv), a, nx)
            return self.product(w, nx)
        op, S = w >> 21 & 15, w >> 20 & 1
        if cls == 0 and (w & 0x0FFFFFD0) == 0x012FFF10:                 # BX, BLX
            if m == 15:
                raise _Unknown
            t = self.reg(m, pv)
            if w & 0x20:
                self.put("g%d = %s" % (i, t))
                t = "g%d" % i
                self.put("%s = %d" % (self.set(14), nx))
            elif m in self.known and self.cond == 14:
                return self.known[m]
            self.leave("%s if %s & 1 else %s & 0xFFFFFFFC" % (t, t, t))
            return None
        if cls == 0 and (w & 0x0FFF0FF0) == 0x016F0F10 and 15 not in (m, d):              # CLZ
            t = self.reg(m, pv)
            self.put("%s = 32 - %s.bit_length()" % (self.set(d), t))
            return nx
        if cls == 0 and (w & 0x0F900090) == 0x01000080 and 15 not in (n, m, s) and w >> 21 & 3 in (0, 3):      # SMLAxy, SMULxy
            x, y = 16 * (w >> 5 & 1), 16 * (w >> 6 & 1)
            t = "((%s >> %d & 0xFFFF ^ 0x8000) - 0x8000) * ((%s >> %d & 0xFFFF ^ 0x8000) - 0x8000)" % (self.reg(m, pv), x, self.reg(s, pv), y)
            if w >> 21 & 3 == 0:
                if d == 15:
                    raise _Unknown
                t += " + " + self.reg(d, pv)
            self.put("%s = (%s) & 0xFFFFFFFF" % (self.set(n), t))
            return nx
        if 8 <= op <= 11 and not S:
            raise _Unknown                             # (the status registers, the rest of ARMv5)
        if d == 15 and (S and not 8 <= op <= 11):
            raise _Unknown                             # (the return from an exception)
        logical = op in arm7._LOGICAL
        if cls == 1:
            rot, v = w >> 7 & 0x1E, w & 0xFF
            v = (v >> rot | v << 32 - rot) & M32 if rot else v
            b, carry = str(v), str(v >> 31) if rot else None
        else:
            if w & 0x10:
                pv += 4
            b, carry = self.shifted(w, bool(S and logical), pv)
        x = None if op in (13, 15) else self.reg(n, pv)
        if logical:
            src = {0: "%s & %s", 1: "%s ^ %s", 8: "%s & %s", 9: "%s ^ %s", 12: "%s | %s", 14: "%s & (%s ^ 0xFFFFFFFF)"}.get(op)
            src = src % (x, b) if src else b if op == 13 else str(int(b) ^ M32) if b.isdigit() else "%s ^ 0xFFFFFFFF" % b
            if op == 14 and b.isdigit():
                src = "%s & %d" % (x, int(b) ^ M32)
            if not S:
                return self.result(d, src, nx)
            q = self.name(src, "q")
            if carry and not carry.isdigit():
                carry = self.name(carry, "c")
            if op not in arm7._TESTS:
                self.put("%s = %s" % (self.set(d), q))
            self.new_flags(N="(%s >> 31)" % q, Z="(%s == 0)" % q, **({"C": carry} if carry else {}))
            return nx
        C = "(%s)" % self.flags["C"]
        if not S:
            src = {2: "%s - %s", 3: "%s - %s", 4: "%s + %s", 5: "%s + %s + " + C, 6: "%s - %s - 1 + " + C, 7: "%s - %s - 1 + " + C}[op]
            return self.result(d, "(%s) & 0xFFFFFFFF" % (src % ((b, x) if op in (3, 7) else (x, b))), nx)
        x, b = self.name(x, "x"), self.name(b, "y")
        if op in (3, 7):
            x, b = b, x
        if op in (2, 3, 10):
            if op != 10:
                self.put("%s = (%s - %s) & 0xFFFFFFFF" % (self.set(d), x, b))
            q = "((%s - %s) & 0xFFFFFFFF)" % (x, b)
            self.new_flags(N="(%s >> 31)" % q, Z="(%s == %s)" % (x, b), C="(%s >= %s)" % (x, b), V="(((%s ^ %s) & (%s ^ %s)) >> 31)" % (x, b, x, q))
            if self.cond == 14:
                self.sub = x, b
            return nx
        self.put("w%d = %s" % (i, "%s + %s" % (x, b) if op in (4, 11) else "%s + %s + %s" % (x, b, C) if op == 5 else "%s - %s - 1 + %s" % (x, b, C)))
        q = self.name("w%d & 0xFFFFFFFF" % i, "q")
        if op != 11:
            self.put("%s = %s" % (self.set(d), q))
        if op in (4, 5, 11):
            self.new_flags(N="(%s >> 31)" % q, Z="(%s == 0)" % q, C="(w%d >> 32)" % i, V="(((%s ^ %s) & (%s ^ %s)) >> 31)" % (x, q, b, q))
        else:
            self.new_flags(N="(%s >> 31)" % q, Z="(%s == 0)" % q, C="(w%d >= 0)" % i, V="(((%s ^ %s) & (%s ^ %s)) >> 31)" % (x, b, x, q))
        return nx

    @staticmethod
    def goal(w, a):
        off = w & 0xFFFFFF
        return (a + 8 + ((off - 0x1000000 if off & 0x800000 else off) << 2)) & M32

    def result(self, d, src, nx):
        if d == 15:
            self.leave("(%s) & 0xFFFFFFFC" % src)
            return None
        self.put("%s = %s" % (self.set(d), src))
        return nx

    def product(self, w, nx):
        """MUL, MLA and the four long ones."""
        dh, dl, s, m = w >> 16 & 15, w >> 12 & 15, w >> 8 & 15, w & 15
        kind, S = w >> 21 & 7, w >> 20 & 1
        if w >> 24 & 15 or 15 in (dh, s, m) or kind in (2, 3) or dl == 15 and kind != 0 or kind >= 4 and dh == dl:
            raise _Unknown
        x, y = self.reg(m, 0), self.reg(s, 0)
        if kind < 2:
            q = "(%s * %s%s) & 0xFFFFFFFF" % (x, y, " + " + self.reg(dl, 0) if kind else "")
            if S:
                q = self.name(q, "q")
            self.put("%s = %s" % (self.set(dh), q))
            if S:
                self.new_flags(N="(%s >> 31)" % q, Z="(%s == 0)" % q)
            return nx
        if kind & 2:
            x, y = "((%s ^ 0x80000000) - 0x80000000)" % x, "((%s ^ 0x80000000) - 0x80000000)" % y
        q = "%s * %s" % (x, y)
        if kind & 1:
            q += " + (%s << 32 | %s)" % (self.reg(dh, 0), self.reg(dl, 0))
        q = self.name("(%s) & 0xFFFFFFFFFFFFFFFF" % q, "q")
        self.put("%s = %s & 0xFFFFFFFF" % (self.set(dl), q))
        self.put("%s = %s >> 32" % (self.set(dh), q))
        if S:
            self.new_flags(N="(%s >> 63)" % q, Z="(%s == 0)" % q)
        return nx

    def single(self, kind, w, n, d, b, a, nx):
        """One value read or written."""
        P, U, back = w >> 24 & 1, w >> 23 & 1, not w >> 24 & 1 or w >> 21 & 1
        base, sign, load = self.reg(n, a + 8), "+-"[not U], kind.startswith("ldr")
        if load and d == 15 and kind != "ldr":
            raise _Unknown
        val = None if load else str((a + 12) & M32) if d == 15 else self.reg(d, 0)
        new = "(%s %s %s) & 0xFFFFFFFF" % (base, sign, b)
        if P:
            if base.isdigit() and b.isdigit():
                new = str((int(base) + (int(b) if U else -int(b))) & M32)
            at = new if b == "0" else None
            at = base if b == "0" and not base.isdigit() else self.name(new, "a")
            new = at
        else:
            at = self.name(base, "a")
            new = "(%s %s %s) & 0xFFFFFFFF" % (at, sign, b)
        # (what the stack pointer leads to lies in the upper part, all else in main memory: that is asked first, in place)
        area, inside, off = ("h", "0x02700000 <= %s < 0x02800000" % at, "%s - 0x02700000" % at) if n == 13 else ("m", "0x02000000 <= %s < 0x02700000" % at, "%s & 0x3FFFFF" % at)
        if load:
            v = "v%d" % self.i
            if kind == "ldr":
                self.put("%s = %sw[(%s) >> 2] if %s else rd32(%s)" % (v, area, off, inside, at))
                if at.isdigit():
                    if int(at) & 3:
                        raise _Unknown
                else:
                    self.put("if %s & 3: %s = (%s >> ((%s & 3) << 3) | %s << 32 - ((%s & 3) << 3)) & 0xFFFFFFFF" % (at, v, v, at, v, at))
            elif kind in ("ldrb", "ldrsb"):
                self.put("%s = %sb[%s] if %s else rd8(%s)" % (v, area, off, inside, at))
                if kind == "ldrsb":
                    self.put("if %s & 0x80: %s |= 0xFFFFFF00" % (v, v))
            else:
                if kind == "ldrsh":
                    self.put("if %s & 1:" % at)
                    self.put(" %s = rd8(%s)" % (v, at))
                    self.put(" if %s & 0x80: %s |= 0xFFFFFF00" % (v, v))
                    self.put("else:")
                    self.put(" %s = %sh[(%s) >> 1] if %s else rd16(%s)" % (v, area, off, inside, at))
                    self.put(" if %s & 0x8000: %s |= 0xFFFF0000" % (v, v))
                else:
                    self.put("%s = %sh[(%s) >> 1] if %s else rd16(%s)" % (v, area, off, inside, at))
                    self.put("if %s & 1: %s = (%s >> 8 | %s << 24) & 0xFFFFFFFF" % (at, v, v, v))
            if back:
                self.put("%s = %s" % (self.set(n), new))
            if d == 15:
                self.leave("%s if %s & 1 else %s & 0xFFFFFFFC" % (v, v, v))
                return None
            self.put("%s = %s" % (self.set(d), v))
            return nx
        view, sh, call, val = {"str": ("w", 2, "wr32", val), "strb": ("b", 0, "wr8", "%s & 255" % val), "strh": ("h", 1, "wr16", "%s & 65535" % val)}[kind]
        self.put("if %s:" % inside)
        self.put(" o = %s" % off)
        self.put(" %s[o%s] = %s" % (area + view, " >> %d" % sh if sh else "", val))
        self.put(" if %sk[o >> 2]: inval(%d + (o & 0xFFFFFFFC))" % (area, 0x02700000 if area == "h" else 0x02000000))
        self.put("else: %s(%s, %s)" % (call, at, val))
        if back:
            self.put("%s = %s" % (self.set(n), new))
        return nx

    def several(self, w, nx, n, a):
        """LDM, STM."""
        P, U, W, load, regs = w >> 24 & 1, w >> 23 & 1, w >> 21 & 1, w >> 20 & 1, [k for k in range(16) if w >> k & 1]
        if w >> 22 & 1 or n == 15 or not regs or not load and 15 in regs or not load and W and n in regs:
            raise _Unknown
        size, i = 4 * len(regs), self.i
        base = self.reg(n, 0)
        start = (4 if P else 0) if U else -size + (0 if P else 4)
        self.put("a%d = (%s + %d) & 0xFFFFFFFF" % (i, base, start))
        new = "(%s + %d) & 0xFFFFFFFF" % (base, size if U else -size)
        if W:
            new = self.name(new, "n")
        area = "h" if n == 13 else "m"
        if n == 13:
            self.put("o = a%d - 0x02700000 >> 2" % i)
            self.put("if 0x02700000 <= a%d <= %d:" % (i, 0x02800000 - size))
        else:
            self.put("o = (a%d & 0x3FFFFF) >> 2" % i)
            self.put("if 0x02000000 <= a%d < %d and o <= %d:" % (i, 0x02700000 - size, 0x100000 - len(regs)))
        if load:
            names = ["u%d_%d" % (i, k) for k in regs]
            if len(regs) == 1:
                self.put(" %s = %sw[o]" % (names[0], area))
            else:
                self.put(" %s = %sw[o:o + %d]" % (", ".join(names), area, len(regs)))
            self.put("else:")
            for k, x in enumerate(names):
                self.put(" %s = rd32((a%d + %d) & 0xFFFFFFFF)" % (x, i, 4 * k))
            if W:
                self.put("%s = %s" % (self.set(n), new))
            for k, x in zip(regs, names):
                if k != 15:
                    self.put("%s = %s" % (self.set(k), x))
            if 15 in regs:
                v = names[-1]
                self.leave("%s if %s & 1 else %s & 0xFFFFFFFC" % (v, v, v))
                return None
            return nx
        vals = [self.reg(k, 0) for k in regs]
        for k, x in enumerate(vals):
            self.put(" %sw[o%s] = %s" % (area, " + %d" % k if k else "", x))
        self.put(" if 1 in %sk[o:o + %d]: over(%d + 4 * o, %d)" % (area, len(regs), 0x02700000 if n == 13 else 0x02000000, len(regs)))
        self.put("else:")
        for k, x in enumerate(vals):
            self.put(" wr32((a%d + %d) & 0xFFFFFFFF, %s)" % (i, 4 * k, x))
        if W:
            self.put("%s = %s" % (self.set(n), new))
        return nx

    # ---- the whole
    def source(self):
        """(source, {its line: the instruction's number})."""
        load = sorted(self.load | (set(self.first) if self.loops else set()))
        head = ["def mk(r, fl, left, mw, mh, mb, mk, hw, hh, hb, hk, rd8, rd16, rd32, wr8, wr16, wr32, inval, over, Fault, failed):", " def %s():" % self.called]
        head += ["  R%d = r[%d]" % (n, n) for n in load] + ["  try:"]
        pad = "   "
        if self.loops:
            head.append("   while True:")
            pad = "    "
        out, lines = head, {}
        for k, (line, i) in enumerate(zip(self.lines, self.at)):
            if line.endswith("@back"):
                ind = line[:-5]
                more = ["%sr[%d] = R%d" % (ind, n, n) for n in sorted(self.first) if self.loops or any(at < k and x == n for at, x in self.wrote)]
            else:
                more = [line]
            for x in more:
                out.append(pad + x)
                lines[len(out)] = i
        out += ["  except Fault as ex:", "   i = failed(ex)"]
        for n, k0 in sorted(self.first.items()):
            out.append("   r[%d] = R%d" % (n, n) if self.loops or n in self.load else "   if i > %d: r[%d] = R%d" % (k0, n, n))
        out += self._flags_after()
        out += ["   raise", " return " + self.called]
        return "\n".join(out) + "\n", lines

    def _flags_after(self):
        """How a fault leaves the flags: as after the last instruction that was done."""
        out, was = [], ("fl[0]", "fl[1]", "fl[2]", "fl[3]")
        for i, now in enumerate(self.states):
            if now != was:
                was = now
                out.append((i, now))
        lines = []
        for k, (i, now) in enumerate(reversed(out)):
            lines.append("   %sif i > %d: fl[:] = %s" % ("el" if k else "", i, ", ".join(now)))
        return lines


class Template:
    """A block's function before it is bound to a processor."""

    def __init__(self, head, read, cut, likely, mem):
        made = _Maker(head, read, cut, likely)
        self.addrs = made.addrs
        if not self.addrs:
            return
        self.parts, k = [], 0                                  # (its code: [(address, bytes)])
        for n in range(1, len(self.addrs) + 1):
            if n == len(self.addrs) or self.addrs[n] != self.addrs[n - 1] + 4:
                self.parts.append((self.addrs[k], mem.read_bytes(self.addrs[k], 4 * (n - k))))
                k = n
        src, self.lines = made.source()
        ns = {}
        exec(compile(src, "<ARM9 block %08X>" % head, "exec"), ns)  # noqa: S102 - our own templates, filled with numbers
        self.make, self.held = ns["mk"], frozenset(self.addrs)

    def fits(self, mem, cuts):
        return all(self.held.isdisjoint(c) for c in cuts) and all(mem.read_bytes(at, len(code)) == code for at, code in self.parts)

    def bind(self, cpu):
        mem, left, lines, addrs = cpu.mem, cpu._left, self.lines, self.addrs

        def failed(ex):
            i = lines[ex.__traceback__.tb_lineno]
            if ex.pc is None:
                ex.pc = addrs[i]
            left[0] -= i
            cpu._fault = addrs[i]
            return i

        def over(at, n):
            for k in range(n):
                if mem.code_marks_at(at + 4 * k):
                    mem._code_written(at + 4 * k)
        for at, code in self.parts:
            mem.mark(at, len(code))
        f = self.make(cpu.regs, cpu.flags, left, *mem.views, mem.r8, mem.r16, mem.r32, mem.w8, mem.w16, mem.w32, mem._code_written, over, CpuException, failed)
        RUNNING[f.__code__] = self.held
        return f


def template(cpu, head):
    """The block that begins at `head` as this processor has it in memory; None: it has to go the plain way."""
    mem, cuts = cpu.mem, (cpu.pc_hooks, cpu._stops)
    for t in TEMPLATES.get(head, ()):
        if t.fits(mem, cuts):
            return t
    COUNTS[head] = COUNTS.get(head, 0) + 1
    if COUNTS[head] < HOT:
        return None

    def read(a):
        try:
            w, can = mem.fetch(a, 4)
        except CpuException:
            return None
        return w if can == a else None                         # (through a mirror: the plain way)
    t = Template(head, read, lambda a: a & 3 or a in cuts[0] or a in cuts[1], lambda a: 2 * COUNTS.get(a, 0) > COUNTS[head], mem)
    if not t.addrs:
        return False
    TEMPLATES.setdefault(head, []).append(t)
    return t


def check_running(word):
    """Refuses a write over the code of a block that is running."""
    f = sys._getframe(1)
    while f:
        if word in RUNNING.get(f.f_code, ()):
            raise CpuError("a block of code writes over itself at %08X" % word)
        f = f.f_back
