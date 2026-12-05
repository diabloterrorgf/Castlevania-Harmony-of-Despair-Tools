"""A small 6502 (the NES 2A03's CPU: no decimal mode) for running a game's own sound driver (hodlib/nes_sound.py).

Official opcodes only: an unofficial one stops the run (NesCpuError) rather than guessing. Memory is a Bus object with
read(addr) and write(addr, value); the CPU counts cycles (branch and page-cross penalties included) so the bus can
time its writes."""


class NesCpuError(ValueError):
    pass


C, Z, I, D, B, U, V, N = 0x01, 0x02, 0x04, 0x08, 0x10, 0x20, 0x40, 0x80


class Cpu:
    def __init__(self, bus):
        self.bus = bus
        self.a = self.x = self.y = 0
        self.s = 0xFD
        self.p = I | U
        self.pc = 0
        self.cycles = 0

    # -------------------------------------------------------------------------------------------- helpers
    def rd(self, a):
        return self.bus.read(a & 0xFFFF)

    def wr(self, a, v):
        self.bus.write(a & 0xFFFF, v & 0xFF)

    def rd16(self, a):
        return self.rd(a) | (self.rd(a + 1) << 8)

    def rd16zp(self, a):
        return self.rd(a & 0xFF) | (self.rd((a + 1) & 0xFF) << 8)

    def push(self, v):
        self.wr(0x100 | self.s, v)
        self.s = (self.s - 1) & 0xFF

    def pull(self):
        self.s = (self.s + 1) & 0xFF
        return self.rd(0x100 | self.s)

    def nz(self, v):
        self.p = (self.p & ~(Z | N)) | (Z if v == 0 else 0) | (v & N)
        return v

    def call(self, addr, a=0, x=0, y=0, max_cycles=2_000_000):
        """Run the subroutine at addr (a JSR from a sentinel return address) until it returns: NesCpuError when it
        runs longer than max_cycles or hits an opcode this CPU doesn't run."""
        self.a, self.x, self.y = a & 0xFF, x & 0xFF, y & 0xFF
        self.push(0xFF)          # (returns to $0000 + 1 = sentinel: RTS pulls $FFFF -> pc $0000)
        self.push(0xFF)
        depth_s = self.s
        self.pc = addr & 0xFFFF
        end = self.cycles + max_cycles
        while True:
            if self.pc == 0x0000 and self.s == ((depth_s + 2) & 0xFF):
                return
            self.step()
            if self.cycles > end:
                raise NesCpuError("the routine at $%04X ran more than %d cycles" % (addr, max_cycles))

    # -------------------------------------------------------------------------------------------- one instruction
    def step(self):
        pc = self.pc
        op = self.rd(pc)
        e = OPS.get(op)
        if e is None:
            raise NesCpuError("opcode $%02X at $%04X is not an official 6502 opcode" % (op, pc))
        name, mode, cyc = e
        self.pc = (pc + MODE_LEN[mode]) & 0xFFFF
        self.cycles += cyc
        addr = None
        if mode == "imp" or mode == "acc":
            pass
        elif mode == "imm":
            addr = (pc + 1) & 0xFFFF
        elif mode == "zp":
            addr = self.rd(pc + 1)
        elif mode == "zpx":
            addr = (self.rd(pc + 1) + self.x) & 0xFF
        elif mode == "zpy":
            addr = (self.rd(pc + 1) + self.y) & 0xFF
        elif mode == "abs":
            addr = self.rd16(pc + 1)
        elif mode in ("abx", "aby"):
            base = self.rd16(pc + 1)
            addr = (base + (self.x if mode == "abx" else self.y)) & 0xFFFF
            if (base ^ addr) & 0xFF00 and name in PAGE_PENALTY:
                self.cycles += 1
        elif mode == "ind":
            ptr = self.rd16(pc + 1)
            addr = self.rd(ptr) | (self.rd((ptr & 0xFF00) | ((ptr + 1) & 0xFF)) << 8)   # (the JMP ($xxFF) bug)
        elif mode == "izx":
            addr = self.rd16zp(self.rd(pc + 1) + self.x)
        elif mode == "izy":
            base = self.rd16zp(self.rd(pc + 1))
            addr = (base + self.y) & 0xFFFF
            if (base ^ addr) & 0xFF00 and name in PAGE_PENALTY:
                self.cycles += 1
        elif mode == "rel":
            off = self.rd(pc + 1)
            addr = (self.pc + (off - 256 if off & 0x80 else off)) & 0xFFFF
        getattr(self, "op_" + name)(addr, mode)

    # -------------------------------------------------------------------------------------------- loads, stores
    def op_LDA(self, a, m): self.a = self.nz(self.rd(a))
    def op_LDX(self, a, m): self.x = self.nz(self.rd(a))
    def op_LDY(self, a, m): self.y = self.nz(self.rd(a))
    def op_STA(self, a, m): self.wr(a, self.a)
    def op_STX(self, a, m): self.wr(a, self.x)
    def op_STY(self, a, m): self.wr(a, self.y)
    def op_TAX(self, a, m): self.x = self.nz(self.a)
    def op_TAY(self, a, m): self.y = self.nz(self.a)
    def op_TXA(self, a, m): self.a = self.nz(self.x)
    def op_TYA(self, a, m): self.a = self.nz(self.y)
    def op_TSX(self, a, m): self.x = self.nz(self.s)
    def op_TXS(self, a, m): self.s = self.x
    def op_PHA(self, a, m): self.push(self.a)
    def op_PHP(self, a, m): self.push(self.p | B | U)
    def op_PLA(self, a, m): self.a = self.nz(self.pull())
    def op_PLP(self, a, m): self.p = (self.pull() & ~B) | U

    # -------------------------------------------------------------------------------------------- arithmetic
    def _adc(self, v):
        t = self.a + v + (self.p & C)
        r = t & 0xFF
        self.p = (self.p & ~(C | V)) | (C if t > 0xFF else 0) | (V if (~(self.a ^ v) & (self.a ^ r) & 0x80) else 0)
        self.a = self.nz(r)

    def op_ADC(self, a, m): self._adc(self.rd(a))
    def op_SBC(self, a, m): self._adc(self.rd(a) ^ 0xFF)
    def op_AND(self, a, m): self.a = self.nz(self.a & self.rd(a))
    def op_ORA(self, a, m): self.a = self.nz(self.a | self.rd(a))
    def op_EOR(self, a, m): self.a = self.nz(self.a ^ self.rd(a))

    def _cmp(self, r, v):
        t = (r - v) & 0x1FF
        self.p = (self.p & ~C) | (C if r >= v else 0)
        self.nz(t & 0xFF)

    def op_CMP(self, a, m): self._cmp(self.a, self.rd(a))
    def op_CPX(self, a, m): self._cmp(self.x, self.rd(a))
    def op_CPY(self, a, m): self._cmp(self.y, self.rd(a))

    def op_BIT(self, a, m):
        v = self.rd(a)
        self.p = (self.p & ~(Z | V | N)) | (Z if not (self.a & v) else 0) | (v & (V | N))

    def op_INC(self, a, m): self.wr(a, self.nz((self.rd(a) + 1) & 0xFF))
    def op_DEC(self, a, m): self.wr(a, self.nz((self.rd(a) - 1) & 0xFF))
    def op_INX(self, a, m): self.x = self.nz((self.x + 1) & 0xFF)
    def op_INY(self, a, m): self.y = self.nz((self.y + 1) & 0xFF)
    def op_DEX(self, a, m): self.x = self.nz((self.x - 1) & 0xFF)
    def op_DEY(self, a, m): self.y = self.nz((self.y - 1) & 0xFF)

    # -------------------------------------------------------------------------------------------- shifts
    def _rmw(self, a, m, f):
        if m == "acc":
            self.a = self.nz(f(self.a))
        else:
            self.wr(a, self.nz(f(self.rd(a))))

    def op_ASL(self, a, m):
        def f(v):
            self.p = (self.p & ~C) | (v >> 7)
            return (v << 1) & 0xFF
        self._rmw(a, m, f)

    def op_LSR(self, a, m):
        def f(v):
            self.p = (self.p & ~C) | (v & 1)
            return v >> 1
        self._rmw(a, m, f)

    def op_ROL(self, a, m):
        def f(v):
            c = self.p & C
            self.p = (self.p & ~C) | (v >> 7)
            return ((v << 1) | c) & 0xFF
        self._rmw(a, m, f)

    def op_ROR(self, a, m):
        def f(v):
            c = self.p & C
            self.p = (self.p & ~C) | (v & 1)
            return (v >> 1) | (c << 7)
        self._rmw(a, m, f)

    # -------------------------------------------------------------------------------------------- flow
    def op_JMP(self, a, m): self.pc = a

    def op_JSR(self, a, m):
        r = (self.pc - 1) & 0xFFFF
        self.push(r >> 8)
        self.push(r & 0xFF)
        self.pc = a

    def op_RTS(self, a, m):
        lo = self.pull()
        self.pc = ((self.pull() << 8) | lo) + 1 & 0xFFFF

    def op_RTI(self, a, m):
        self.p = (self.pull() & ~B) | U
        lo = self.pull()
        self.pc = (self.pull() << 8) | lo

    def op_BRK(self, a, m):
        raise NesCpuError("BRK at $%04X" % ((self.pc - 1) & 0xFFFF))

    def _br(self, a, cond):
        if cond:
            self.cycles += 1 + (1 if (a ^ self.pc) & 0xFF00 else 0)
            self.pc = a

    def op_BPL(self, a, m): self._br(a, not self.p & N)
    def op_BMI(self, a, m): self._br(a, self.p & N)
    def op_BVC(self, a, m): self._br(a, not self.p & V)
    def op_BVS(self, a, m): self._br(a, self.p & V)
    def op_BCC(self, a, m): self._br(a, not self.p & C)
    def op_BCS(self, a, m): self._br(a, self.p & C)
    def op_BNE(self, a, m): self._br(a, not self.p & Z)
    def op_BEQ(self, a, m): self._br(a, self.p & Z)

    def op_CLC(self, a, m): self.p &= ~C
    def op_SEC(self, a, m): self.p |= C
    def op_CLI(self, a, m): self.p &= ~I
    def op_SEI(self, a, m): self.p |= I
    def op_CLV(self, a, m): self.p &= ~V
    def op_CLD(self, a, m): self.p &= ~D
    def op_SED(self, a, m): self.p |= D
    def op_NOP(self, a, m): pass


MODE_LEN = {"imp": 1, "acc": 1, "imm": 2, "zp": 2, "zpx": 2, "zpy": 2, "rel": 2, "izx": 2, "izy": 2,
            "abs": 3, "abx": 3, "aby": 3, "ind": 3}
PAGE_PENALTY = {"LDA", "LDX", "LDY", "ADC", "SBC", "AND", "ORA", "EOR", "CMP"}


def _table():
    t = {}

    def add(name, *rows):
        for op, mode, cyc in rows:
            t[op] = (name, mode, cyc)

    alu = {"ORA": 0x00, "AND": 0x20, "EOR": 0x40, "ADC": 0x60, "STA": 0x80, "LDA": 0xA0, "CMP": 0xC0, "SBC": 0xE0}
    for n, b in alu.items():
        rows = [(b + 0x01, "izx", 6), (b + 0x05, "zp", 3), (b + 0x0D, "abs", 4), (b + 0x11, "izy", 5),
                (b + 0x15, "zpx", 4), (b + 0x19, "aby", 4), (b + 0x1D, "abx", 4)]
        if n != "STA":
            rows.append((b + 0x09, "imm", 2))
        else:
            rows = [(o, m, {"izy": 6, "aby": 5, "abx": 5}.get(m, c)) for o, m, c in rows]
        add(n, *rows)
    for n, b in {"ASL": 0x00, "ROL": 0x20, "LSR": 0x40, "ROR": 0x60}.items():
        add(n, (b + 0x0A, "acc", 2), (b + 0x06, "zp", 5), (b + 0x16, "zpx", 6), (b + 0x0E, "abs", 6),
            (b + 0x1E, "abx", 7))
    add("INC", (0xE6, "zp", 5), (0xF6, "zpx", 6), (0xEE, "abs", 6), (0xFE, "abx", 7))
    add("DEC", (0xC6, "zp", 5), (0xD6, "zpx", 6), (0xCE, "abs", 6), (0xDE, "abx", 7))
    add("LDX", (0xA2, "imm", 2), (0xA6, "zp", 3), (0xB6, "zpy", 4), (0xAE, "abs", 4), (0xBE, "aby", 4))
    add("LDY", (0xA0, "imm", 2), (0xA4, "zp", 3), (0xB4, "zpx", 4), (0xAC, "abs", 4), (0xBC, "abx", 4))
    add("STX", (0x86, "zp", 3), (0x96, "zpy", 4), (0x8E, "abs", 4))
    add("STY", (0x84, "zp", 3), (0x94, "zpx", 4), (0x8C, "abs", 4))
    add("CPX", (0xE0, "imm", 2), (0xE4, "zp", 3), (0xEC, "abs", 4))
    add("CPY", (0xC0, "imm", 2), (0xC4, "zp", 3), (0xCC, "abs", 4))
    add("BIT", (0x24, "zp", 3), (0x2C, "abs", 4))
    add("JMP", (0x4C, "abs", 3), (0x6C, "ind", 5))
    add("JSR", (0x20, "abs", 6))
    for n, o in {"BPL": 0x10, "BMI": 0x30, "BVC": 0x50, "BVS": 0x70, "BCC": 0x90, "BCS": 0xB0, "BNE": 0xD0,
                 "BEQ": 0xF0}.items():
        add(n, (o, "rel", 2))
    for n, o, c in (("BRK", 0x00, 7), ("RTI", 0x40, 6), ("RTS", 0x60, 6), ("PHP", 0x08, 3), ("PLP", 0x28, 4),
                    ("PHA", 0x48, 3), ("PLA", 0x68, 4), ("DEY", 0x88, 2), ("TAY", 0xA8, 2), ("INY", 0xC8, 2),
                    ("INX", 0xE8, 2), ("CLC", 0x18, 2), ("SEC", 0x38, 2), ("CLI", 0x58, 2), ("SEI", 0x78, 2),
                    ("TYA", 0x98, 2), ("CLV", 0xB8, 2), ("CLD", 0xD8, 2), ("SED", 0xF8, 2), ("TXA", 0x8A, 2),
                    ("TXS", 0x9A, 2), ("TAX", 0xAA, 2), ("TSX", 0xBA, 2), ("DEX", 0xCA, 2), ("NOP", 0xEA, 2)):
        add(n, (o, "imp", c))
    return t


OPS = _table()
assert len(OPS) == 151, len(OPS)
