"""Find game code that steps a field by a constant each call (frame-count logic in a variable-step game).

HoD measures every frame's time and hands it to objects (seconds; OPENHOD_GRAPHICS_MENU.md section 3), so code that
changes a field by a constant amount each update runs faster above 60 FPS and slower below it. This scans the
recompiled code (generated/default/*.cpp: each guest instruction is a "// mnemonic operands" comment in order) with a
small straight-line symbolic tracker (registers, VMX lanes and the stack frame in 4-byte words; a field is "base
register value + offset", so addis/addi/add pointer steps, mr copies and ld/std/stack round trips all keep it) and
reports, per kind:

    scalar_add     x = x +/- K           fadds/fsubs (float or double) of a field and a read-only constant; the
                                         constant may reach the register through fmr/fneg/frsp or a stack slot
    vector_add     x = x + K             vaddfp/vsubfp (also the 128 forms) of field lanes and constant lanes (lvx of
                                         read-only data, a splat of a constant, or a constant written to the stack)
                                         stored back to the same field (stvx, or through the stack and std/stfs)
    per_frame_mul  x = x * K             fmuls/vmulfp128 of a field by K in (0,1), (1,1.1] or K == -1 (damping,
                                         growth, per-frame sign flip), dropped when the same function also multiplies
                                         that field's value by the frame time (dt global or f1 on entry)
    rotation       a = a +/- K           a scalar add whose K looks like an angle step: radians that are a multiple of
                                         0.25 degrees (0.0436 = 2.5 deg), or |K| <= 45 in a function that also loads
                                         360/180/2pi/pi; the wrap adds themselves (K = 360, 2pi, ...) are dropped
    int_counter    n = n +/- 1           lwz/lhz/lbz, addi 1 or -1, stw/sth/stb back to the same field of an object or
                                         global (stack slots, r1-based, are skipped: loop counters)

    steps by a variable (second pass, which follows the branches and keeps whole expressions; the "step" column shows
    them):
    var_add        x = x +/- V           V comes from other fields or results and has no frame time in it
    timer_add      x = x +/- V(t)        the same with V made from a timer the function steps by the frame time: such a
                                         V grows right but is still added once a call (gravity as 9.8 * t)
    rand_add       x = x +/- V(random)
    const_add2     x = x +/- K           constant steps the first pass has no row for (fmadds, values from two branches)
    int_add        n = n +/- 2..255
    var_mul        x = x * V             V has no frame time in it; const_mul2: a constant the first pass has no row for
    approach       x = x + (T - x) * k   and other forms with x inside the added part (easing), no frame time in it
    arg_step       x = x + f1..f4        a helper that steps by what its caller hands it; its callers are
    call_step      f(&x, .., V)          a call of such a helper with a V that has no frame time in it
    getset         set(get() + V)        a virtual setter called with a virtual getter's result changed by V (an angle)
    frame_event    int(t * 60) % n, == n an event on a frame number: comes twice when the number lasts two calls
    roll           rand(a, b) < k        a compare of a random whole number: once a call it comes twice as often

The frame time is f1 on entry, the globals 0x8291CC50 / CC54 / CBA4, sub_825C01B8's result, the float at object +8
(the effect list keeps it there) and any field the function stores one of these in, and everything computed from them.
"state" is 1 when the same block also stores a constant whole number: often a one-time state change.

Each row gives the function, the step instruction's guest address, the field (base register at load time and
offset; "global" for a fixed address), the instruction, the constant, whether the function reads the frame time (the
global 0x8291CC50, or f1 before writing it), and the kind. Read-only data values come from the decrypted image
(work/re/default_image.bin, mapped 1:1 from 0x82000000). Straight-line tracking only (branches and labels reset
nothing), so it over-reports; a person or an Opus review sorts the list.

    py -3 -I tools/recompfork/fixedstep_scan.py [--gen DIR] [--image FILE] [--out FILE.tsv] [--selftest]
                                              [--ported DIR] [--range LO HI] [--module]

--ported DIR leaves out the functions that DIR's fs_*.cpp hook or have a copy of.
--module: --gen and --image are a character, enemy or shot DLL's (generated/dllsoma, its image unpacked with
tools/bin/hodxex.exe). The game's helpers are not known by address there, so rolls and rand_add rows are missing.
--range (default 0x82220000 0x82620000, the game's own code) limits the second pass.

--selftest checks the three Amalaric Sniper sites upstream fixed (0x822EE824, 0x822EFCE8, 0x822F0384) plus the known
misses of the first version: Dead Warrior vy += 5 (0x82324510), Moldy Corpse vy += K (0x8232F8EC), Sniper x0.9
(0x822EFFC4), Axe Armor vx x0.95 (0x822F44D0) and the sign flip in sub_82326FF8 (0x823274D4), each with its kind,
and for the second pass the variable steps the first triage missed (SELFTEST2).
The base column names the register the pointer came from (often r3, the object argument), not the one the store uses.
"""
import argparse
import bisect
import itertools
import math
import re
import struct
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
GEN = ROOT / "recomps" / "hodfork" / "HarmonyRecomp-sdk" / "generated" / "default"   # the fork sdk-newest worktree
IMAGE = ROOT / "work" / "re" / "default_image.bin"
BASE = 0x82000000
RODATA_END = 0x82200000          # constants pool and vtables; code starts above
FRAME_DT = 0x8291CC50            # the game's clamped frame time (sub_82222C08)
SELFTEST = {                     # guest address of the step instruction -> kind
    0x822EE824: "scalar_add", 0x822EFCE8: "scalar_add", 0x822F0384: "scalar_add",    # Amalaric Sniper (upstream)
    0x82324510: "vector_add",    # Dead Warrior vy += 5 per airborne frame (sub_82323778)
    0x8232F8EC: "vector_add",    # Moldy Corpse vy += K (sub_8232ED70, 0x8232F894..0x8232F940)
    0x822EFFC4: "per_frame_mul",  # Amalaric Sniper x0.9 of +0xF808 (sub_822EE1F8)
    0x823274D4: "per_frame_mul",  # sub_82326FF8: +0xF3C8 *= -1 each call
    0x822F44D0: "per_frame_mul",  # Axe Armor vx (+128) x0.95 a frame (sub_822F32D8, state 4 sub 3)
}

SAVE_REST = set()                # the compiler's register save/restore helpers, as the calls name them
HELPER = re.compile(r"^\s*__(?:save|rest)\w+\(ctx")

SELFTEST2 = {                    # second pass: address of the store (or of the event) -> kind
    0x82482384: "timer_add",     # shared gravity of thrown objects: vy += 9.8 * +264 (sub_824822B8)
    0x8249E074: "var_add",       # thrown bone: vy += (10 + 5 * +392) * +264 (sub_8249DFD0)
    0x8226D370: "var_add",       # Brauner: vx += +-20 a call, kept in a field (sub_8226B498)
    0x8229A3D8: "timer_add",     # Gergoth's drops: y += speed a call, through the vector add sub_824D3CB8
    0x82292A6C: "timer_add",     # Gergoth: vx += 128 * t * t a call (sub_82292760)
    0x82341574: "const_add2",    # Frozen Shade: speed -= 0.2, beside other steps of the same field (sub_82340EC8)
    0x82499724: "var_add",       # thrown axe: angle +364 += +368 * 1.5 (sub_82499240)
}

FUNC = re.compile(r"^DEFINE_REX_FUNC\(sub_([0-9A-F]{8})\)")
LABEL = re.compile(r"^loc_([0-9A-F]{8}):")
ASM = re.compile(r"^\s*// ([a-z][a-z0-9.]*)\s*(.*)$")
MEM = re.compile(r"^(-?\d+)\(r(\d+)\)$")
VOLATILE_F = {f"f{i}" for i in range(0, 14)}
VOLATILE_R = {f"r{i}" for i in range(0, 13)}
VOLATILE_V = {f"v{i}" for i in range(0, 14)} | {f"v{i}" for i in range(32, 64)}   # VMX128: v64-v127 are callee-saved
SP = "SP"                         # pointer id of r1
GLOBAL = "G"                      # pointer id of a fixed address

FLOAT_LOAD = {"lfs": 4, "lfd": 8, "lfsu": 4, "lfdu": 8}
FLOAT_LOADX = {"lfsx": 4, "lfdx": 8, "lfsux": 4, "lfdux": 8}
FLOAT_STORE = {"stfs": 4, "stfd": 8, "stfsu": 4, "stfdu": 8}
FLOAT_STOREX = {"stfsx": 4, "stfdx": 8, "stfsux": 4, "stfdux": 8}
INT_LOAD = {"lwz": 4, "lhz": 2, "lbz": 1, "lha": 2, "lwa": 4, "lwzu": 4, "lhzu": 2, "lbzu": 1, "ld": 8, "ldu": 8}
INT_LOADX = {"lwzx": 4, "lhzx": 2, "lbzx": 1, "lhax": 2, "ldx": 8, "lwzux": 4, "lhzux": 2, "lbzux": 1}
INT_STORE = {"stw": 4, "sth": 2, "stb": 1, "std": 8, "stwu": 4, "sthu": 2, "stbu": 1, "stdu": 8}
INT_STOREX = {"stwx": 4, "sthx": 2, "stbx": 1, "stdx": 8, "stwux": 4, "sthux": 2, "stbux": 1, "stdux": 8}
FADD = {"fadds", "fadd", "fsubs", "fsub"}
FMUL = {"fmuls", "fmul"}
FCOPY = {"fmr", "frsp"}
VADD = {"vaddfp", "vaddfp128", "vsubfp", "vsubfp128"}
VMUL = {"vmulfp128"}
NO_DEST = ("st", "cmp", "fcmp", "b", "tw", "dcb", "mt", "lwsync", "sync", "nop", "eieio", "isync")
ANGLE_HINTS = (360.0, 180.0, 2 * math.pi, math.pi)


def s16(v):
    return v - 0x10000 if v & 0x8000 else v


class Image:
    def __init__(self, path):
        self.b = path.read_bytes()

    def value(self, addr, size):
        o = addr - BASE
        if o < 0 or o + size > len(self.b):
            return None
        return struct.unpack(">f" if size == 4 else ">d", self.b[o:o + size])[0]

    def lanes(self, addr):
        addr &= ~15
        o = addr - BASE
        if o < 0 or o + 16 > len(self.b):
            return None
        return list(struct.unpack(">4f", self.b[o:o + 16]))


# Symbols (tuples): ("K", value) constant; ("F", ptr_id, off, label) field value; ("DT",) frame time;
# ("OP", kind, field, const, addr, mnemonic) a field stepped by a constant; ("PAIR", hi, lo) an ld of two words.
def is_k(s):
    return s is not None and s[0] == "K"


def is_f(s):
    return s is not None and s[0] == "F"


def looks_like_radians(c):
    c = abs(c)
    if not 0.0 < c < 1.6:
        return False
    deg = c * 180.0 / math.pi
    if abs(deg * 4 - round(deg * 4)) > 0.004 * max(1.0, deg):
        return False
    return abs(c * 64 - round(c * 64)) > 1e-4      # 0.25, 0.5 ... are not angle steps


class Scan:
    def __init__(self, name, start, img):
        self.name, self.start, self.img = name, start, img
        self.ptr = {"r1": (SP, 0)}     # gpr -> (pointer id, offset)
        self.gconst = {}               # gpr -> known 32-bit value
        self.gsym = {}                 # gpr -> integer symbol
        self.fsym = {"f1": ("ARG1",)}  # fpr -> symbol
        self.vsym = {}                 # vr -> [4 symbols]
        self.stack = {}                # r1 offset -> word symbol
        self.next_id = 0
        self.uses_dt = False
        self.f1_written = False
        self.f1_read_first = False
        self.angle_hint = False
        self.dt_fields = set()         # (ptr id, off) multiplied by the frame time
        self.found = []                # (kind, field, const, addr, mnemonic)

    # registers -------------------------------------------------------------------------------------------------
    def new_ptr(self, r, label=None):
        self.next_id += 1
        self.ptr[r] = (f"{label or r}#{self.next_id}", 0)

    def write_gpr(self, r):
        self.gconst.pop(r, None)
        self.gsym.pop(r, None)
        if r == "r1":
            self.ptr["r1"] = (SP, 0)
            self.stack.clear()
        else:
            self.new_ptr(r)

    def addr_of(self, r, off):
        """(ptr id, offset) of r + off, or None."""
        if r == "r0":
            return None
        if r in self.gconst:
            return (GLOBAL, (self.gconst[r] + off) & 0xFFFFFFFF)
        p = self.ptr.get(r)
        if p is None:
            self.new_ptr(r)
            p = self.ptr[r]
        return (p[0], p[1] + off)

    def addr_x(self, ra, rb):
        if ra == "r0" and rb in self.gconst:
            return (GLOBAL, self.gconst[rb])
        if rb in self.gconst:
            return self.addr_of(ra, self.gconst[rb] if self.gconst[rb] < 0x80000000 else self.gconst[rb] - (1 << 32))
        if ra in self.gconst:
            return self.addr_of(rb, self.gconst[ra] if self.gconst[ra] < 0x80000000 else self.gconst[ra] - (1 << 32))
        return None

    # memory ----------------------------------------------------------------------------------------------------
    def load_word(self, where, size, kind):
        """Symbol of a load from (ptr id, off)."""
        if where is None:
            return None
        pid, off = where
        if pid == SP:
            if size == 8 and kind == "i":
                return ("PAIR", self.stack.get(off), self.stack.get(off + 4))
            return self.stack.get(off)
        if pid == GLOBAL:
            if off == FRAME_DT and kind == "f":
                self.uses_dt = True
                return ("DT",)
            if BASE <= off < RODATA_END and kind == "f":
                v = self.img.value(off, size)
                return ("K", v) if v is not None else None
            if kind == "f" and BASE <= off < RODATA_END:
                return None
        if size == 8 and kind == "i":
            return ("PAIR", ("F", pid, off, 4), ("F", pid, off + 4, 4))
        return ("F", pid, off, size)

    def store_word(self, where, size, sym, addr):
        if where is None:
            return
        pid, off = where
        words = [sym]
        if size == 8 and sym is not None and sym[0] == "PAIR":
            words = [sym[1], sym[2]]
        elif size == 8:
            words = [sym, None]
        if pid == SP:
            for i, w in enumerate(words):
                self.stack[off + 4 * i] = w if size >= 4 else None
            return
        for i, w in enumerate(words):
            self.check_store(pid, off + 4 * i, w)

    def check_store(self, pid, off, sym):
        if sym is None or sym[0] != "OP":
            return
        _, kind, field, const, at, mn = sym
        if field[1] == pid and field[2] == off:
            self.found.append((kind, field, const, at, mn, self.here))

    # main ------------------------------------------------------------------------------------------------------
    def step(self, op, args, here):
        if ("f1" in args[1:] or (op in FLOAT_STORE and args and args[0] == "f1")) and not self.f1_written:
            self.f1_read_first = True
        d = args[0] if args else None

        if op == "lis" and len(args) == 2:
            self.write_gpr(d)
            self.gconst[d] = (int(args[1]) & 0xFFFF) << 16
            return
        if op == "li" and len(args) == 2:
            self.write_gpr(d)
            self.gconst[d] = s16(int(args[1]) & 0xFFFF) & 0xFFFFFFFF
            return
        if op in ("addi", "addis", "ori", "oris") and len(args) == 3:
            src, v = args[1], int(args[2])
            if src in self.gconst:
                c = self.gconst[src]
                c = {"addi": c + s16(v & 0xFFFF), "addis": c + (s16(v & 0xFFFF) << 16),
                     "ori": c | (v & 0xFFFF), "oris": c | ((v & 0xFFFF) << 16)}[op] & 0xFFFFFFFF
                self.write_gpr(d)
                self.gconst[d] = c
                return
            if op in ("addi", "addis"):
                delta = s16(v & 0xFFFF) << (16 if op == "addis" else 0)
                base = self.ptr.get(src) if src != "r0" else None
                sym = self.gsym.get(src)
                self.write_gpr(d)
                if base is not None:
                    self.ptr[d] = (base[0], base[1] + delta)
                if op == "addi" and delta in (1, -1) and is_f(sym) and sym[1] != SP:
                    self.gsym[d] = ("OP", "int_counter", sym, delta, here, op)
                return
            self.write_gpr(d)
            return
        if op == "mr" and len(args) == 2:
            src = args[1]
            g, p, s = self.gconst.get(src), self.ptr.get(src), self.gsym.get(src)
            self.write_gpr(d)
            if g is not None:
                self.gconst[d] = g
            if p is not None:
                self.ptr[d] = p
            if s is not None:
                self.gsym[d] = s
            return
        if op == "add" and len(args) == 3:
            w = self.addr_x(args[1], args[2])
            self.write_gpr(d)
            if w is not None:
                if w[0] == GLOBAL:
                    self.gconst[d] = w[1] & 0xFFFFFFFF
                else:
                    self.ptr[d] = w
            return

        # integer loads and stores
        if op in INT_LOAD and len(args) == 2:
            mm = MEM.match(args[1])
            w = self.addr_of(f"r{mm.group(2)}", int(mm.group(1))) if mm else None
            sym = self.load_word(w, INT_LOAD[op], "i")
            if op.endswith("u") and mm:
                self.bump(f"r{mm.group(2)}", int(mm.group(1)))
            self.write_gpr(d)
            if sym is not None:
                self.gsym[d] = sym
            return
        if op in INT_LOADX and len(args) == 3:
            sym = self.load_word(self.addr_x(args[1], args[2]), INT_LOADX[op], "i")
            self.write_gpr(d)
            if sym is not None:
                self.gsym[d] = sym
            return
        if op in INT_STORE and len(args) == 2:
            mm = MEM.match(args[1])
            if mm:
                br, off = f"r{mm.group(2)}", int(mm.group(1))
                self.store_word(self.addr_of(br, off), INT_STORE[op], self.gsym.get(d), here)
                if op.endswith("u"):
                    if br == "r1":
                        self.stack.clear()
                    else:
                        self.bump(br, off)
            return
        if op in INT_STOREX and len(args) == 3:
            self.store_word(self.addr_x(args[1], args[2]), INT_STOREX[op], self.gsym.get(d), here)
            return

        # float loads, stores and arithmetic
        if op in FLOAT_LOAD and len(args) == 2:
            mm = MEM.match(args[1])
            sym = None
            if mm:
                br, off = f"r{mm.group(2)}", int(mm.group(1))
                sym = self.load_word(self.addr_of(br, off), FLOAT_LOAD[op], "f")
                if op.endswith("u"):
                    self.bump(br, off)
            self.write_fpr(d, sym)
            return
        if op in FLOAT_LOADX and len(args) == 3:
            self.write_fpr(d, self.load_word(self.addr_x(args[1], args[2]), FLOAT_LOADX[op], "f"))
            return
        if op in FLOAT_STORE and len(args) == 2:
            mm = MEM.match(args[1])
            if mm:
                br, off = f"r{mm.group(2)}", int(mm.group(1))
                self.store_word(self.addr_of(br, off), 4, self.fsym.get(d), here)
                if op.endswith("u") and br != "r1":
                    self.bump(br, off)
            return
        if op in FLOAT_STOREX and len(args) == 3:
            self.store_word(self.addr_x(args[1], args[2]), 4, self.fsym.get(d), here)
            return
        if op in FCOPY and len(args) == 2:
            self.write_fpr(d, self.fsym.get(args[1]))
            return
        if op == "fneg" and len(args) == 2:
            s = self.fsym.get(args[1])
            self.write_fpr(d, ("K", -s[1]) if is_k(s) else None)
            return
        if op in FADD and len(args) == 3:
            self.write_fpr(d, self.add_sym(self.fsym.get(args[1]), self.fsym.get(args[2]), op, here, "scalar"))
            return
        if op in FMUL and len(args) == 3:
            self.write_fpr(d, self.mul_sym(self.fsym.get(args[1]), self.fsym.get(args[2]), op, here))
            return
        if op in ("fmadds", "fmadd", "fmsubs", "fmsub", "fnmsubs", "fnmadds") and len(args) == 4:
            self.mul_sym(self.fsym.get(args[1]), self.fsym.get(args[2]), op, here)    # dt bookkeeping only
            self.write_fpr(d, None)
            return

        # vectors
        if (op.startswith("lvx") or op == "lvewx") and len(args) == 3:
            ea = self.addr_of(args[2], 0) if args[1] == "r0" else self.addr_x(args[1], args[2])
            lanes = [None] * 4
            if ea is not None and op.startswith("lvx"):
                pid, off = ea
                if pid == GLOBAL and BASE <= off < RODATA_END:
                    ks = self.img.lanes(off)
                    lanes = [("K", v) for v in ks] if ks else lanes
                elif pid == SP:
                    off &= ~15
                    lanes = [self.stack.get(off + 4 * i) for i in range(4)]
                elif pid != GLOBAL:
                    lanes = [("F", pid, off + 4 * i, 4) for i in range(4)]
            self.vsym[d] = lanes
            return
        if op.startswith("stvx") and len(args) == 3:
            ea = self.addr_of(args[2], 0) if args[1] == "r0" else self.addr_x(args[1], args[2])
            lanes = self.vsym.get(d, [None] * 4)
            if ea is not None:
                pid, off = ea
                if pid == SP:
                    off &= ~15
                    for i in range(4):
                        self.stack[off + 4 * i] = lanes[i]
                elif pid != GLOBAL:
                    for i in range(4):
                        self.check_store(pid, off + 4 * i, lanes[i])
            return
        if op in VADD and len(args) == 3:
            a, b = self.vsym.get(args[1], [None] * 4), self.vsym.get(args[2], [None] * 4)
            self.vsym[d] = [self.add_sym(a[i], b[i], op, here, "vector") for i in range(4)]
            return
        if op in VMUL and len(args) == 3:
            a, b = self.vsym.get(args[1], [None] * 4), self.vsym.get(args[2], [None] * 4)
            self.vsym[d] = [self.mul_sym(a[i], b[i], op, here) for i in range(4)]
            return
        if op in ("vor", "vor128") and len(args) == 3 and args[1] == args[2]:
            self.vsym[d] = list(self.vsym.get(args[1], [None] * 4))
            return
        if op in ("vspltw", "vspltw128") and len(args) == 3:
            src = self.vsym.get(args[1], [None] * 4)
            self.vsym[d] = [src[int(args[2]) & 3]] * 4
            return

        # calls clobber volatile registers
        if op in ("bl", "bctrl", "blrl"):
            for t, vol in ((self.fsym, VOLATILE_F), (self.vsym, VOLATILE_V), (self.gconst, VOLATILE_R),
                           (self.gsym, VOLATILE_R)):
                for r in [r for r in t if r in vol]:
                    del t[r]
            for r in VOLATILE_R:
                if r != "r1":
                    self.ptr.pop(r, None)
            return
        if d is None or op.startswith(NO_DEST):
            return
        if d.startswith("r"):
            self.write_gpr(d)
        elif d.startswith("f"):
            self.write_fpr(d, None)
        elif d.startswith("v"):
            self.vsym.pop(d, None)

    def bump(self, r, off):
        p = self.ptr.get(r)
        if r in self.gconst:
            self.gconst[r] = (self.gconst[r] + off) & 0xFFFFFFFF
        elif p is not None:
            self.ptr[r] = (p[0], p[1] + off)
        self.gsym.pop(r, None)

    def write_fpr(self, d, sym):
        if d == "f1":
            self.f1_written = True
        if sym is None:
            self.fsym.pop(d, None)
        else:
            self.fsym[d] = sym
            if is_k(sym) and any(abs(abs(sym[1]) - h) < 1e-4 for h in ANGLE_HINTS):
                self.angle_hint = True

    def is_dt(self, s):
        return s is not None and s[0] in ("DT", "ARG1")

    def add_sym(self, a, b, op, here, flavour):
        if is_f(a) and is_k(b) and b[1] != 0.0:
            c = -b[1] if "sub" in op else b[1]
            return ("OP", flavour, a, c, here, op)
        if is_f(b) and is_k(a) and a[1] != 0.0 and "sub" not in op:
            return ("OP", flavour, b, a[1], here, op)
        return None

    def mul_sym(self, a, b, op, here):
        for f, k in ((a, b), (b, a)):
            if is_f(f) and self.is_dt(k):
                self.dt_fields.add((f[1], f[2]))
        for f, k in ((a, b), (b, a)):
            if is_f(f) and is_k(k):
                c = k[1]
                if 0.0 < c < 1.0 or 1.0 < c <= 1.1 or c == -1.0:
                    return ("OP", "per_frame_mul", f, c, here, op)
        return None

    def rows(self):
        out = []
        seen = set()
        for kind, field, const, at, mn, stored in self.found:
            if kind == "scalar":
                kind = "scalar_add"
                if any(abs(abs(const) - h) < 1e-4 for h in ANGLE_HINTS):
                    continue
                if looks_like_radians(const) or (self.angle_hint and abs(const) <= 45.0 and
                                                 abs(const - round(const * 2) / 2) < 1e-6 and abs(const) != 1.0):
                    kind = "rotation"
            elif kind == "vector":
                kind = "vector_add"
            elif kind == "per_frame_mul" and (field[1], field[2]) in self.dt_fields:
                continue
            FIRST_STORES.add((self.name, stored, field[2]))
            key = (at, field[1], field[2])
            if key in seen:
                continue
            seen.add(key)
            pid, off = field[1], field[2]
            base = "global" if pid == GLOBAL else pid.split("#")[0]
            out.append((self.name, at, base, off, mn, const, self.uses_dt, self.f1_read_first, kind))
        return out


# ----------------------------------------------------------------------------------------------------------------------
# Steps by a variable: a second pass that follows the branches and keeps whole expressions (see the module text).
RAND_INT, RAND_FLOAT, RAND_RANGE, GET_DT = 0x825C08C8, 0x825C0858, 0x825C0958, 0x825C01B8   # the last: by clock number
VEC2 = {0x824D3CB8: "ADD", 0x82340028: "SUB"}                      # f(&out, &a, &b): out = a +/- b, two floats
DT_GLOBALS = {FRAME_DT, 0x8291CC54, 0x8291CBA4}
FIELD_DT_OFF = 8                 # the effect list's runner (sub_82232DD0) stores the frame time at object +8
VAR_KINDS = ("var_add", "timer_add", "rand_add", "const_add2", "int_add", "var_mul", "const_mul2", "approach",
             "arg_step", "call_step", "getset", "frame_event", "roll")
MAX_NODE = 48                    # an expression larger than this keeps its leaves only
MAX_ALT = 6                      # alternatives kept where branches meet
FLOAT_ARGS = [f"f{i}" for i in range(1, 14)]
BRANCH = re.compile(r"0x([0-9a-f]{8})$")


class Exprs:
    """Hash-consed expressions: an expression is an index into `node`, equal ones have the same index."""

    def __init__(self):
        self.node, self.ids, self.leaf, self.size = [], {}, [], []

    def mk(self, *n):
        i = self.ids.get(n)
        if i is not None:
            return i
        kids = self.kids(n)
        leaves = frozenset().union(*(self.leaf[k] for k in kids)) if kids else frozenset()
        size = 1 + sum(self.size[k] for k in kids)
        if size > MAX_NODE and n[0] != "BIG":
            return self.mk("BIG", tuple(sorted(leaves))[:24])
        i = len(self.node)
        self.ids[n] = i
        self.node.append(n)
        self.size.append(1 if n[0] == "BIG" else size)
        if n[0] in ("F", "ARG", "FARG", "DT", "RET", "RETF", "OUT", "UNK"):
            leaves = leaves | {i} if n[0] == "RET" else frozenset((i,))
        self.leaf.append(leaves)
        return i

    @staticmethod
    def kids(n):
        t = n[0]
        if t in ("ADD", "SUB", "MUL", "DIV"):
            return n[1:3]
        if t in ("NEG", "F2I", "I2F"):
            return n[1:2]
        if t == "P":
            return n[1:2]
        if t in ("PHI", "BIG", "FN"):
            return n[-1]
        return ()

    def k(self, i):
        n = self.node[i] if i is not None else None
        return n[1] if n is not None and n[0] == "K" else None


class VarScan:
    def __init__(self, name, start, ins, img, helpers=None, quiet_calls=frozenset(), writes=None):
        self.name, self.start, self.ins, self.img = name, start, ins, img
        self.helpers = helpers or {}
        self.quiet = quiet_calls
        self.writes = writes or {}   # function -> the volatile registers it and its callees write
        self.x = Exprs()
        self.dtid = self.x.mk("DT")
        self.zero = self.x.mk("K", 0)
        self.uid = 0
        self.raw = []                # (addr, op, base, off, expr, in_state_change)
        self.calls = {}              # call address -> (target or vt offset text, args)
        self.events = []             # (kind, addr, base, off, text)
        self.timers, self.dt_fields = set(), set()
        self.summary = []            # (int arg, offset, float arg): *(rN + off) += fK, for the callers

    # expressions -------------------------------------------------------------------------------------------------
    def unk(self):
        self.uid += 1
        return self.x.mk("UNK", self.uid)

    def bin(self, t, a, b):
        ka, kb = self.x.k(a), self.x.k(b)
        if ka is not None and kb is not None:
            try:
                v = {"ADD": lambda: ka + kb, "SUB": lambda: ka - kb,
                     "MUL": lambda: ka * kb, "DIV": lambda: ka / kb}[t]()
                return self.x.mk("K", v)
            except (ZeroDivisionError, OverflowError):
                return self.unk()
        if t in ("ADD", "SUB") and kb == 0 or t in ("MUL", "DIV") and kb == 1:
            return a
        if t == "ADD" and ka == 0 or t == "MUL" and ka == 1:
            return b
        if t == "MUL" and (ka == 0 or kb == 0):
            return self.x.mk("K", 0.0)
        if t in ("ADD", "MUL") and b < a:
            a, b = b, a
        return self.x.mk(t, a, b)

    def neg(self, a):
        k = self.x.k(a)
        return self.x.mk("K", -k) if k is not None else self.x.mk("NEG", a)

    def plus(self, a, d):
        """Integer a + constant d (also pointers)."""
        k = self.x.k(a)
        if k is not None:
            return self.x.mk("K", (int(k) + d) & 0xFFFFFFFF) if isinstance(k, int) else self.unk()
        n = self.x.node[a]
        if n[0] == "P":
            a, d = n[1], n[2] + d
        return self.x.mk("P", a, d) if d else a

    def phi(self, a, b):
        if a == b:
            return a
        alts = []
        for i in (a, b):
            n = self.x.node[i]
            for k in (n[1] if n[0] == "PHI" else (i,)):
                if k not in alts:
                    alts.append(k)
        if len(alts) > MAX_ALT:
            alts = alts[:MAX_ALT]
        return self.x.mk("PHI", tuple(sorted(alts)))

    def split(self, p):
        """(base expr, offset) of a pointer; base 0 = a fixed address."""
        n = self.x.node[p]
        if n[0] == "K":
            return (0, int(n[1]) & 0xFFFFFFFF)
        if n[0] == "P":
            return (n[1], n[2])
        return (p, 0)

    # state -------------------------------------------------------------------------------------------------------
    def reg(self, r):
        v = self.r.get(r)
        if v is None:
            v = self.r[r] = self.unk()
        return v

    def ea(self, mem):
        m = MEM.match(mem)
        if not m:
            return self.unk(), None
        base = self.reg(f"r{m.group(2)}") if m.group(2) != "0" else self.zero
        return self.plus(base, int(m.group(1))), f"r{m.group(2)}"

    def eax(self, a, b):
        if a in ("r0", "0"):
            return self.reg(b)
        x, y = self.reg(a), self.reg(b)
        for p, q in ((x, y), (y, x)):
            k = self.x.k(q)
            if k is not None:
                return self.plus(p, k - (1 << 32) if k >= 0x80000000 else int(k))
        (bx, ox), (by, oy) = self.split(x), self.split(y)
        if by < bx:
            bx, by = by, bx
        return self.plus(self.x.mk("FN", "+", (bx, by)), ox + oy)

    def load(self, p, size, fl):
        base, off = self.split(p)
        got = self.m.get((base, off))
        if got is not None:
            return got
        if base == 0 and fl:
            if off in DT_GLOBALS:
                return self.dtid
            if BASE <= off < RODATA_END:
                v = self.img.value(off, size)
                if v is not None and v == v:
                    return self.x.mk("K", v)
        if base == self.arg3 and off == FIELD_DT_OFF and fl:
            return self.dtid
        if base == self.sp:
            return self.x.mk("OUT", off, self.last_call)
        return self.x.mk("F", base, off)

    def load8(self, p):
        a, b = self.load(p, 4, False), self.load(self.plus(p, 4), 4, False)
        return a if a == b else self.x.mk("FN", "pair", (a, b))

    def store(self, p, size, v, here, op):
        n = self.x.node[v]
        if size == 8 and n[0] == "FN" and n[1] == "pair":       # two floats copied as one 8-byte word
            self.store(p, 4, n[2][0], here, op)
            self.store(self.plus(p, 4), 4, n[2][1], here, op)
            return
        base, off = self.split(p)
        if base != self.sp and v is not None:
            self.raw.append((here, op, base, off, v, self.block))
        self.m[(base, off)] = v
        if size == 8 and base == self.sp:
            self.m[(base, off + 4)] = v

    def lanes(self, p):
        base, off = self.split(p)
        off &= ~15 if base in (0, self.sp) else ~0
        return [self.load(self.x.mk("K", off + 4 * i) if base == 0 else self.plus(base, off + 4 * i), 4, True)
                for i in range(4)]

    def vec(self, v):
        got = self.v.get(v)
        if got is None:
            got = self.v[v] = [self.unk() for _ in range(4)]
        return got

    # one instruction ---------------------------------------------------------------------------------------------
    def call(self, op, args, here):
        target = None
        if op == "bl":
            m = BRANCH.search(args[0]) if args else None
            target = int(m.group(1), 16) if m else None
            if target in self.quiet:
                return
            label = target
        else:
            n = self.x.node[self.ctr] if self.ctr is not None else ("UNK",)
            label = f"vt+{n[2]}" if n[0] == "F" else "?"
        iargs = [self.r.get(f"r{i}") for i in range(3, 11)]
        fargs = [self.f.get(f) for f in FLOAT_ARGS[:4]]
        self.calls[here] = (label, iargs, fargs, self.block)
        if target in self.helpers:
            for ia, off, fk in self.helpers[target]:
                if ia < 8 and iargs[ia] is not None and fk < 4 and fargs[fk] is not None:
                    base, o = self.split(self.plus(iargs[ia], off))
                    if base != self.sp:
                        self.events.append(("arg", here, base, o, fargs[fk]))
        ret_i = self.x.mk("RET", here, label)
        pair = None
        if target in VEC2 and iargs[1] is not None and iargs[2] is not None:
            a, b = ([self.load(self.plus(q, o), 4, True) for o in (0, 4)] for q in iargs[1:3])
            pair = [self.bin(VEC2[target], a[i], b[i]) for i in (0, 1)]
        ret_f = self.x.mk("RETF", here, label)
        if target == GET_DT:
            ret_f = self.x.mk("K", self.img.value(0x821030C4, 4)) if self.x.k(iargs[0]) == 3 else self.dtid
        for t, vol in ((self.r, VOLATILE_R), (self.f, VOLATILE_F), (self.v, VOLATILE_V)):
            for r in (vol if target not in self.writes else vol & self.writes[target]):
                if r != "r1":
                    t.pop(r, None)
        self.last_call = here
        out = []
        for a in iargs:
            if a is not None:
                b, o = self.split(a)
                if b == self.sp:
                    out.append(o)
        self.m = {k: v for k, v in self.m.items()
                  if k[0] == self.sp and not any(o <= k[1] < o + 32 for o in out)}
        self.r["r3"], self.f["f1"] = ret_i, ret_f
        if pair is not None:
            for q in (ret_i, iargs[0]):
                if q is not None:
                    base, o = self.split(q)
                    self.m[(base, o)], self.m[(base, o + 4)] = pair

    def step(self, op, args, here):
        r, f, x = self.r, self.f, self.x
        d = args[0] if args else None
        if op == "lis":
            r[d] = x.mk("K", (int(args[1]) & 0xFFFF) << 16)
        elif op == "li":
            r[d] = x.mk("K", s16(int(args[1]) & 0xFFFF) & 0xFFFFFFFF)
        elif op in ("addi", "addis", "addic", "addic."):
            v = s16(int(args[2]) & 0xFFFF) << (16 if op == "addis" else 0)
            zero = args[1] == "r0" and op in ("addi", "addis")
            r[d] = x.mk("K", v & 0xFFFFFFFF) if zero else self.plus(self.reg(args[1]), v)
        elif op in ("ori", "oris"):
            k = x.k(self.reg(args[1]))
            v = int(args[2]) << (16 if op == "oris" else 0)
            r[d] = x.mk("K", int(k) | v) if k is not None else x.mk("FN", "or", (self.reg(args[1]),))
        elif op in ("mr", "mr.", "extsw", "extsw.", "extsh", "extsh.", "extsb", "extsb.", "clrldi", "rotlwi"):
            if op == "rotlwi" and args[2] != "0":
                r[d] = x.mk("FN", "rot", (self.reg(args[1]),))
            else:
                r[d] = self.reg(args[1])
        elif op in ("clrlwi", "clrlwi."):
            s = self.reg(args[1])
            if int(args[2]) in (16, 24):
                r[d] = s
            else:
                self.modulo(s, 1 << (32 - int(args[2])), here)
                r[d] = x.mk("FN", "and", (s,))
        elif op in ("add", "add."):
            r[d] = self.eax(args[1], args[2])
        elif op in ("subf", "subf."):
            r[d] = self.int_sub(self.reg(args[2]), self.reg(args[1]))
        elif op == "subfic":
            r[d] = x.mk("SUB", x.mk("K", int(args[2])), self.reg(args[1]))
        elif op == "neg":
            r[d] = self.neg(self.reg(args[1]))
        elif op in ("divw", "divwu", "divw.", "divwu."):
            self.modulo(self.reg(args[1]), x.k(self.reg(args[2])), here)
            r[d] = x.mk("FN", "div", (self.reg(args[1]), self.reg(args[2])))
        elif op in ("mulli", "mullw"):
            b = x.mk("K", int(args[2])) if op == "mulli" else self.reg(args[2])
            r[d] = self.bin("MUL", self.reg(args[1]), b)
        elif op in ("rlwinm", "rlwinm.") and len(args) == 5:
            s, sh, mb, me = self.reg(args[1]), int(args[2]), int(args[3]), int(args[4])
            if mb == 0 and me == 31 - sh:
                r[d] = self.bin("MUL", s, x.mk("K", 1 << sh))
            else:
                r[d] = x.mk("FN", "rot", (s,))
        elif op in INT_LOAD:
            p, br = self.ea(args[1])
            v = self.load8(p) if INT_LOAD[op] == 8 else self.load(p, INT_LOAD[op], False)
            if op.endswith("u"):
                r[br] = p
            r[d] = v
        elif op in INT_LOADX:
            r[d] = self.load(self.eax(args[1], args[2]), INT_LOADX[op], False)
        elif op in INT_STORE:
            p, br = self.ea(args[1])
            self.store(p, INT_STORE[op], self.reg(d), here, op)
            if op.endswith("u"):
                r[br] = p
        elif op in INT_STOREX:
            p = self.eax(args[1], args[2])
            self.store(p, INT_STOREX[op], self.reg(d), here, op)
            if op.endswith("ux"):
                r[args[1]] = p
        elif op in FLOAT_LOAD:
            p, br = self.ea(args[1])
            f[d] = self.load(p, FLOAT_LOAD[op], True)
            if op.endswith("u"):
                r[br] = p
        elif op in FLOAT_LOADX:
            f[d] = self.load(self.eax(args[1], args[2]), FLOAT_LOADX[op], True)
        elif op in FLOAT_STORE:
            p, br = self.ea(args[1])
            self.store(p, FLOAT_STORE[op], self.freg(d), here, op)
            if op.endswith("u"):
                r[br] = p
        elif op in FLOAT_STOREX or op == "stfiwx":
            self.store(self.eax(args[1], args[2]), FLOAT_STOREX.get(op, 4), self.freg(d), here, op)
        elif op in ("fmr", "frsp"):
            f[d] = self.freg(args[1])
        elif op == "fcfid":
            s = self.freg(args[1])
            k = x.k(s)
            if k is not None:
                k = float(k - (1 << 32) if isinstance(k, int) and k >= 0x80000000 else k)
            f[d] = x.mk("K", k) if k is not None else x.mk("I2F", s)
        elif op in ("fctiwz", "fctidz", "fctid", "fctiw"):
            f[d] = x.mk("F2I", self.freg(args[1]))
        elif op == "fneg":
            f[d] = self.neg(self.freg(args[1]))
        elif op in ("fabs", "fsqrts", "fsqrt", "frsqrte", "fres"):
            f[d] = x.mk("FN", op[1:], (self.freg(args[1]),))
        elif op in ("fadds", "fadd", "fsubs", "fsub", "fmuls", "fmul", "fdivs", "fdiv"):
            f[d] = self.bin(op[1:4].upper(), self.freg(args[1]), self.freg(args[2]))
        elif op in ("fmadds", "fmadd", "fmsubs", "fmsub", "fnmsubs", "fnmsub", "fnmadds"):
            p, b = self.bin("MUL", self.freg(args[1]), self.freg(args[2])), self.freg(args[3])
            if op.startswith("fmadd"):
                f[d] = self.bin("ADD", p, b)
            elif op.startswith("fmsub"):
                f[d] = self.bin("SUB", p, b)
            elif op.startswith("fnmsub"):
                f[d] = self.bin("SUB", b, p)
            else:
                f[d] = self.neg(self.bin("ADD", p, b))
        elif op == "fsel":
            f[d] = self.phi(self.freg(args[2]), self.freg(args[3]))
        elif op in ("cmpwi", "cmplwi"):
            self.compare(self.reg(args[1] if len(args) == 3 else args[0]), int(args[-1]), here)
        elif op == "mtctr":
            self.ctr = self.reg(d)
        elif op in ("bl", "bctrl", "blrl"):
            self.call(op, args, here)
        elif op[0] == "v" or op[:3] in ("lvx", "lvl", "lvr", "stv", "lve"):
            self.vector(op, args)
            if op.startswith(("stvx", "stvlx")):
                p = self.eax(args[1], args[2])
                base, off = self.split(p)
                if base in (0, self.sp):
                    off &= ~15
                for i, v in enumerate(self.vec(d)):
                    self.store(x.mk("K", off + 4 * i) if base == 0 else self.plus(base, off + 4 * i), 4, v, here, op)
        elif d is None or op.startswith(NO_DEST):
            pass
        elif d[0] == "r":
            r[d] = self.unk()
        elif d[0] == "f":
            f[d] = self.unk()

    def freg(self, d):
        v = self.f.get(d)
        if v is None:
            v = self.f[d] = self.unk()
        return v

    def int_sub(self, a, b):
        k = self.x.k(b)
        if k is not None:
            return self.plus(a, -(k - (1 << 32) if k >= 0x80000000 else int(k)))
        return self.x.mk("SUB", a, b)

    def vector(self, op, args):
        op = op.replace("128", "").rstrip(".")
        d = args[0]
        if op in ("lvx", "lvlx"):
            self.v[d] = self.lanes(self.eax(args[1], args[2]))
        elif op in ("vaddfp", "vsubfp", "vmulfp"):
            a, b = self.vec(args[1]), self.vec(args[2])
            self.v[d] = [self.bin(op[1:4].upper(), a[i], b[i]) for i in range(4)]
        elif op in ("vmaddfp", "vmaddcfp", "vnmsubfp"):
            a, b, c = (self.vec(q) for q in args[1:4])
            t = "SUB" if op == "vnmsubfp" else "ADD"
            self.v[d] = [self.bin(t, c[i], self.bin("MUL", a[i], b[i])) for i in range(4)]
        elif op == "vor" and args[1] == args[2]:
            self.v[d] = list(self.vec(args[1]))
        elif op == "vxor" and args[1] == args[2]:
            self.v[d] = [self.zero] * 4
        elif op == "vspltw":
            self.v[d] = [self.vec(args[1])[int(args[2]) & 3]] * 4
        elif op == "vpermwi":
            s, k = self.vec(args[1]), int(args[2])
            self.v[d] = [s[(k >> (6 - 2 * i)) & 3] for i in range(4)]
        elif op == "vsldoi" and int(args[3]) % 4 == 0:
            self.v[d] = (self.vec(args[1]) + self.vec(args[2]))[int(args[3]) // 4:][:4]
        elif op == "vmrghw":
            a, b = self.vec(args[1]), self.vec(args[2])
            self.v[d] = [a[0], b[0], a[1], b[1]]
        elif op == "vmrglw":
            a, b = self.vec(args[1]), self.vec(args[2])
            self.v[d] = [a[2], b[2], a[3], b[3]]
        elif op == "vrlimi":
            a, b, mask, rot = self.vec(d), self.vec(args[1]), int(args[2]), int(args[3])
            self.v[d] = [b[(i + rot) & 3] if mask >> (3 - i) & 1 else a[i] for i in range(4)]
        elif op in ("vsel", "vmaxfp", "vminfp"):
            a, b = self.vec(args[1]), self.vec(args[2])
            self.v[d] = [self.phi(a[i], b[i]) for i in range(4)]
        elif not op.startswith("st") and d[0] == "v":
            self.v[d] = [self.unk() for _ in range(4)]

    # events ------------------------------------------------------------------------------------------------------
    def frames_of(self, s):
        """The operand is int(t * 60) of something kept in a field or handed in: say of what."""
        n = self.x.node[s]
        if n[0] == "P":
            n = self.x.node[n[1]]
        if n[0] != "F2I":
            return None
        m = self.x.node[n[1]]
        if m[0] != "MUL":
            return None
        for a, b in (m[1:3], m[2:0:-1]):
            k = self.x.k(a)
            if k is not None and 29 <= abs(k) <= 121:
                return b
        return None

    def modulo(self, s, k, here):
        t = self.frames_of(s)
        if t is not None:
            self.events.append(("frame", here, t, 0, f"int(t*60) % {k if k is not None else '?'}"))

    def compare(self, s, k, here):
        if self.next_op not in ("beq", "bne", "blt", "bge", "ble", "bgt"):
            return
        n = self.x.node[s]
        t = self.frames_of(s)
        if t is not None and self.next_op in ("beq", "bne"):
            self.events.append(("frame", here, t, 0, f"int(t*60) == {k}"))
        lv = self.x.leaf[s]
        if n[0] != "RET" and len(lv) == 1:                      # rand() % n, also of a whole-number cut
            n = self.x.node[next(iter(lv))]
        if n[0] == "RET" and n[2] == RAND_INT:
            lo, hi = (self.x.k(a) if a is not None else None for a in self.calls[n[1]][1][:2])
            lo = lo - (1 << 32) if isinstance(lo, int) and lo >= 0x80000000 else lo
            self.events.append(("roll", here, 0, 0, f"rand({lo},{hi}) {self.next_op[1:]} {k}"))

    # the function -----------------------------------------------------------------------------------------------
    def run(self):
        ins, x = self.ins, self.x
        starts = {self.start}
        for i, (a, op, args) in enumerate(ins):
            if op[0] == "b" and op not in ("bl", "bctrl", "blrl"):
                m = BRANCH.search(args[-1]) if args else None
                if m:
                    starts.add(int(m.group(1), 16))
                if i + 1 < len(ins):
                    starts.add(ins[i + 1][0])
        self.arg3 = x.mk("ARG", 3)
        self.sp = x.mk("SP")
        self.zero = x.mk("K", 0)
        self.ctr, self.last_call, self.block = None, 0, self.start
        self.r = {f"r{i}": x.mk("ARG", i) for i in range(3, 11)}
        self.r["r1"] = self.sp
        self.f = {f"f{i}": x.mk("FARG", i) for i in range(1, 9)}
        self.v, self.m = {}, {}
        entry, switch, live, last = {}, None, True, None
        n = len(ins)
        for i in range(n):
            a, op, args = ins[i]
            if a in starts and a != self.start:
                inc = entry.pop(a, None)
                cur = (self.r, self.f, self.v, self.m) if live else None
                if inc is not None and cur is not None:
                    self.merge(cur, inc)
                elif inc is not None:
                    self.r, self.f, self.v, self.m = inc
                elif cur is None:
                    s = switch or last
                    self.r, self.f, self.v, self.m = (dict(t) for t in s)
                self.block, live = a, True
            self.next_op = ins[i + 1][1] if i + 1 < n else ""
            try:
                self.step(op, args, a)
            except (ValueError, IndexError):
                if args and args[0] in self.r:
                    self.r[args[0]] = self.unk()
            if op[0] == "b" and op not in ("bl", "bctrl", "blrl"):
                m = BRANCH.search(args[-1]) if args else None
                t = int(m.group(1), 16) if m else 0
                if t > a:
                    snap = tuple(dict(q) for q in (self.r, self.f, self.v, self.m))
                    if t in entry:
                        cr, cf, cv, cm = self.r, self.f, self.v, self.m
                        self.merge(snap, entry[t])
                        snap = (self.r, self.f, self.v, self.m)
                        self.r, self.f, self.v, self.m = cr, cf, cv, cm
                    entry[t] = snap
                if op in ("b", "bctr", "blr"):
                    live = False
                    last = (self.r, self.f, self.v, self.m)
                    if op == "bctr":
                        switch = last
        return self

    def merge(self, a, b):
        ra, fa, va, ma = a
        rb, fb, vb, mb = b
        phi = self.phi
        self.r = {k: v if v == rb[k] else phi(v, rb[k]) for k, v in ra.items() if k in rb}
        self.f = {k: v if v == fb[k] else phi(v, fb[k]) for k, v in fa.items() if k in fb}
        self.v = {k: v if v == vb[k] else [phi(v[i], vb[k][i]) for i in range(4)] for k, v in va.items() if k in vb}
        self.m = {k: v if v == mb[k] else phi(v, mb[k]) for k, v in ma.items()
                  if k in mb and (k[0] == self.sp or v == mb[k])}

    # judging the stores ----------------------------------------------------------------------------------------
    def is_dt(self, i):
        n = self.x.node[i]
        return n[0] == "DT" or n == ("FARG", 1) or n[0] == "F" and (n[1], n[2]) in self.dt_fields

    def has_dt(self, i):
        """The expression goes to 0 with the frame time (a timer plus the frame time does not)."""
        n = self.x.node[i]
        t = n[0]
        if self.is_dt(i):
            return True
        if t in ("PHI", "ADD", "SUB"):
            ks = [k for k in (n[1] if t == "PHI" else n[1:3]) if self.x.k(k) != 0]
            return bool(ks) and all(self.has_dt(k) for k in ks)
        if t == "DIV":
            return self.has_dt(n[1])
        if t == "RETF":
            return n[2] not in (RAND_FLOAT, RAND_RANGE) and \
                any(q is not None and self.x.node[q][0] != "UNK" and self.has_dt(q) for q in self.calls[n[1]][2][:2])
        if t == "BIG":
            return any(self.is_dt(k) for k in n[1])
        return any(self.has_dt(k) for k in self.x.kids(n))

    def near_one(self, i):
        """A factor that goes to 1 with the frame time (1 - k * dt)."""
        if self.has_dt(i):
            return True
        return all(sum(s * (self.x.k(t) or 0) for s, t in alt) == 1 and
                   all(self.x.k(t) is not None or self.has_dt(t) for s, t in alt) for alt in self.terms(i))

    def terms(self, i, sign=1):
        """The alternatives of an expression, each a list of (sign, term)."""
        n = self.x.node[i]
        t = n[0]
        if t in ("ADD", "SUB"):
            a, b = self.terms(n[1], sign), self.terms(n[2], sign if t == "ADD" else -sign)
            return [p + q for p in a for q in b][:12]
        if t in ("NEG",):
            return self.terms(n[1], -sign)
        if t in ("I2F", "F2I"):
            return self.terms(n[1], sign)
        if t == "P":
            return [p + [(sign, self.x.mk("K", n[2]))] for p in self.terms(n[1], sign)]
        if t == "FN" and n[1] == "+":
            a, b = self.terms(n[2][0], sign), self.terms(n[2][1], sign)
            return [p + q for p in a for q in b][:12]
        if t == "PHI":
            return [p for k in n[1] for p in self.terms(k, sign)][:12]
        return [[(sign, i)]]

    def judge(self, base, off, v):
        """The kinds of step a store of v into (base, off) is, with the step's expression."""
        self_id = self.x.ids.get(("F", base, off))
        if self_id is None or self_id not in self.x.leaf[v] or self.x.node[base][0] == "OUT":
            return []
        out = []
        for alt in self.terms(v):
            own = [(s, t) for s, t in alt if t == self_id]
            rest = [(s, t) for s, t in alt if t != self_id]
            inner = [(s, t) for s, t in rest if self_id in self.x.leaf[t]]
            if not own and not inner:
                continue
            free = [(s, t) for s, t in rest if (s, t) not in inner and not self.has_dt(t) and self.x.k(t) != 0]
            if own and not inner and len(own) == 1 and own[0][0] == 1:
                ks = [s * self.x.k(t) for s, t in free if self.x.k(t) is not None]
                vs = [(s, t) for s, t in free if self.x.k(t) is None]
                if any(self.is_dt(l) for s, t in rest for l in self.x.leaf[t]):
                    if not free:
                        self.timers.add(self_id)
                if not vs:
                    k = sum(ks)
                    if k and rest:
                        out.append(("const", k, None))
                    continue
                out.append(("add", ks and sum(ks), vs))
            elif inner:
                bad = [(s, t) for s, t in inner if not self.has_dt(t)]
                if not bad:
                    continue
                n = self.x.node[bad[0][1]]
                if n[0] == "MUL" and not own and not free and len(bad) == 1 and self_id in n[1:3]:
                    m = n[2] if n[1] == self_id else n[1]
                    if self_id in self.x.leaf[m] or self.near_one(m):
                        continue
                    out.append(("mul", self.x.k(m), [(bad[0][0], m)]))
                elif n[0] in ("MUL", "DIV") or own:
                    out.append(("approach", None, bad + free))
        return out

    def rows(self):
        out, seen = [], set()
        for here, op, base, off, v, blk in self.raw:       # a field the function keeps its frame time in
            if self.x.node[v][0] == "DT" or self.x.node[v] == ("FARG", 1):
                self.dt_fields.add((base, off))
        for q in self.raw:
            self.judge(q[2], q[3], q[4])                    # fills self.timers
        judged = [(q, self.judge(q[2], q[3], q[4])) for q in self.raw]
        # A block that also stores a constant whole number in another field of the object: likely a state change.
        sets = Counter(b for h, op, base, off, v, b in self.raw if op in ("stw", "stwx") and self.x.k(v) is not None)
        for (here, op, base, off, v, blk), steps in judged:
            for how, k, vs in steps:
                is_int = op in INT_STORE and op != "std" or op in INT_STOREX and op != "stdx"
                if how == "const":
                    kind = "int_add" if is_int else "const_add2"
                    if isinstance(k, int):
                        k = k - (1 << 32) if k >= 0x80000000 else k
                    if is_int and abs(k) > 255 or is_int and abs(k) == 1:
                        continue                            # +-1 is int_counter's
                    text = f"{k:+g}"
                elif how == "add":
                    leaves = set().union(*(self.x.leaf[t] for _, t in vs))
                    nodes = [self.x.node[l] for l in leaves]
                    if any(n[0] in ("RET", "RETF") and n[2] in (RAND_INT, RAND_FLOAT, RAND_RANGE) for n in nodes):
                        kind = "rand_add"
                    elif leaves & self.timers:
                        kind = "timer_add"
                    elif nodes and all(n[0] == "FARG" for n in nodes):
                        kind = "arg_step"
                    elif not leaves or all(n[0] in ("UNK", "ARG") for n in nodes) and is_int:
                        continue
                    else:
                        kind = "var_add"
                    text = " ".join(("+ " if s > 0 else "- ") + self.show(t) for s, t in vs) + (f" {k:+g}" if k else "")
                elif how == "mul":
                    if k is not None and (is_int or k == 0 or not (0 < abs(k) <= 1.25) or k == 1):
                        continue
                    if k is None and is_int:
                        continue
                    kind = "const_mul2" if k is not None else "var_mul"
                    text = "* " + self.show(vs[0][1])
                else:
                    if is_int and op not in ("stb", "stw", "sth"):
                        continue
                    kind = "approach"
                    text = " ".join(("+ " if s > 0 else "- ") + self.show(t) for s, t in vs)
                key = (here, base, off, kind)
                if key in seen:
                    continue
                seen.add(key)
                out.append((self.name, here, self.show(base) if base else "global", off, op, text, kind,
                            int(sets[blk] > 0)))
        for kind, here, base, off, what in self.events:
            if kind == "arg":
                if self.has_dt(what):
                    continue
                n = self.x.node[what]
                if n[0] == "FARG" or n[0] == "K" and n[1] == 0:
                    continue
                out.append((self.name, here, self.show(base) if base else "global", off, "bl", self.show(what),
                            "call_step", int(sets[self.calls[here][3]] > 0)))
            elif kind == "frame":
                out.append((self.name, here, self.show(base), 0, "", what, "frame_event", 0))
            else:
                out.append((self.name, here, "", 0, "", what, "roll", 0))
        for here, (label, iargs, fargs, blk) in self.calls.items():
            if not isinstance(label, str):
                continue
            for q, isf in ((fargs[0], True), (iargs[1], False)):
                if q is None or self.x.node[q][0] in ("RET", "RETF"):
                    continue
                for alt in self.terms(q):
                    want = "RETF" if isf else "RET"
                    got = [t for _, t in alt if self.x.node[t][0] == want and isinstance(self.x.node[t][2], str)]
                    rest = [(s, t) for s, t in alt if t not in got]
                    if len(got) == 1 and rest and not any(self.has_dt(t) for _, t in rest) and \
                            self.x.node[got[0]][1] < here and any(self.x.k(t) != 0 for _, t in rest):
                        text = f"{label}({self.show(got[0])} " + \
                            " ".join(("+ " if s > 0 else "- ") + self.show(t) for s, t in rest) + ")"
                        out.append((self.name, here, self.show(iargs[0]) if iargs[0] is not None else "?", 0, "bctrl",
                                    text, "getset", int(sets[blk] > 0)))
                        break
        # what this function steps by a float argument, for its callers
        for here, op, base, off, v, blk in self.raw:
            b = self.x.node[base] if base else ("K",)
            self_id = self.x.ids.get(("F", base, off))
            if b[0] != "ARG" or self_id is None or self_id not in self.x.leaf[v]:
                continue
            for l in self.x.leaf[v]:
                n = self.x.node[l]
                if n[0] == "FARG" and n[1] <= 4 and (b[1] - 3, off, n[1] - 1) not in self.summary:
                    self.summary.append((b[1] - 3, off, n[1] - 1))
        return out

    def show(self, i, depth=0):
        n = self.x.node[i]
        t = n[0]
        if depth > 5:
            return ".."
        s = lambda k: self.show(k, depth + 1)
        if t == "K":
            return f"{n[1]:g}" if isinstance(n[1], float) else (f"{n[1]}" if n[1] < 65536 else f"0x{n[1]:X}")
        if t == "F":
            if n[1] == 0:
                return f"[{n[2]:X}]"
            return f"[{s(n[1])}+{n[2]}]"
        if t == "ARG":
            return f"r{n[1]}"
        if t == "FARG":
            return f"f{n[1]}"
        if t in ("RET", "RETF"):
            w = f"{n[2]:X}" if isinstance(n[2], int) else n[2]
            w = {RAND_INT: "rand", RAND_FLOAT: "rand01", RAND_RANGE: "randf"}.get(n[2], w)
            return f"{w}()@{n[1] & 0xFFFF:X}"
        if t in ("ADD", "SUB", "MUL", "DIV"):
            return f"({s(n[1])}{dict(ADD='+', SUB='-', MUL='*', DIV='/')[t]}{s(n[2])})"
        if t == "P":
            return f"({s(n[1])}+{n[2]})"
        if t in ("NEG", "F2I", "I2F"):
            return f"{dict(NEG='-', F2I='int', I2F='')[t]}({s(n[1])})"
        if t == "PHI":
            return "{" + "|".join(s(k) for k in n[1]) + "}"
        if t == "FN":
            return f"{n[1]}({','.join(s(k) for k in n[2])})"
        if t == "BIG":
            return "big(" + ",".join(s(k) for k in n[1][:8]) + ")"
        return t.lower() + (str(n[1]) if t == "OUT" else "")


FIRST_STORES = set()         # (function, store instruction, field offset) of every row of the first pass


def scan_function(name, start, lines, img, hits, keep=None):
    s = Scan(name, start, img)
    ins = []
    addr = start
    for line in lines:
        m = LABEL.match(line)
        if m:
            addr = int(m.group(1), 16)
            continue
        m = ASM.match(line)
        if not m:
            if ins and ins[-1][1] == "bl" and HELPER.match(line) and (m := BRANCH.search(ins[-1][2][0])):
                SAVE_REST.add(int(m.group(1), 16))
            continue
        op = m.group(1)
        args = [a.strip() for a in m.group(2).split(",") if a.strip()]
        here = addr
        addr += 4
        ins.append((here, op, args))
        s.here = here
        try:
            s.step(op, args, here)
        except (ValueError, IndexError, KeyError):
            if args:
                s.fsym.pop(args[0], None)
                s.vsym.pop(args[0], None)
                if args[0].startswith("r"):
                    s.write_gpr(args[0])
    hits.extend(s.rows())
    if keep is not None:
        keep[start] = (name, ins)


def volatile_writes(funcs, quiet):
    """{function: volatile registers it can write}; a function that calls through a pointer is left out (all of them).
    The game's compiler keeps values in volatile registers over calls of functions it knows not to write them."""
    vol = VOLATILE_R | VOLATILE_F | VOLATILE_V
    own, calls = {}, {}
    for start, (_, ins) in funcs.items():
        w, c, open_end = set(), set(), False
        for _, op, args in ins:
            if op in ("bctrl", "blrl"):
                open_end = True
                break
            if op[0] == "b":
                m = BRANCH.search(args[-1]) if args else None
                t = int(m.group(1), 16) if m else None
                if t is not None and t not in quiet and (op == "bl" or t in funcs):
                    c.add(t)
            elif args and not op.startswith(NO_DEST) and args[0] in vol:
                w.add(args[0])
            if op.endswith(("u", "ux")) and args:
                w |= {a for a in re.findall(r"r\d+", " ".join(args[1:])) if a in vol}
        if not open_end:
            own[start], calls[start] = w, c
    changed = True
    while changed:
        changed = False
        for f in list(own):
            for c in calls[f]:
                if c not in own:
                    del own[f]
                    changed = True
                    break
                if not own[c] <= own[f]:
                    own[f] |= own[c]
                    changed = True
    return own


def scan_variable(funcs, img):
    """Second pass over {start: (name, instructions)}: rows of VAR_KINDS. A step by a constant that the first pass has
    is left out by its own store instruction (FIRST_STORES), never by function and field: other sites can step that field."""
    quiet = set(SAVE_REST)
    writes = volatile_writes(funcs, quiet)
    helpers, waiting = {}, []
    out = []
    for start, (name, ins) in funcs.items():
        s = VarScan(name, start, ins, img, helpers, quiet, writes).run()
        rows = s.rows()
        if s.summary:
            helpers[start] = s.summary
        calls = {c[0] for c in s.calls.values() if isinstance(c[0], int)}
        waiting.append((start, name, ins, calls, rows, set(helpers)))
    for start, name, ins, calls, rows, had in waiting:      # again for callers of a helper that came after them
        if any(c in helpers and c not in had for c in calls):
            rows = VarScan(name, start, ins, img, helpers, quiet, writes).run().rows()
        out += [r for r in rows if not (r[6] in ("const_add2", "const_mul2") and (name, r[1], r[3]) in FIRST_STORES)]
    out.sort(key=lambda h: (h[1], h[3]))
    return out


def use_module(image):
    """Scan a character, enemy or shot DLL: --image is its flat image; its base is in the PE header."""
    global BASE, RODATA_END
    b = image.read_bytes()
    pe = struct.unpack_from("<I", b, 0x3C)[0]
    BASE = struct.unpack_from("<I", b, pe + 0x34)[0]
    count, opt = struct.unpack_from("<H", b, pe + 6)[0], struct.unpack_from("<H", b, pe + 20)[0]
    for i in range(count):
        at = pe + 24 + opt + 40 * i
        if b[at:at + 6] == b".text\0":
            RODATA_END = BASE + struct.unpack_from("<I", b, at + 12)[0]    # the constants are before the code


def ported(folder, starts):
    """The functions the ports in a folder replace: the hooked ones, those whose generated body a fs_*.inc has (by its
    labels), and those the first paragraph of a file's head comment names and its code never calls (a copy in C++)."""
    got = set()
    starts = sorted(starts)
    for p in sorted(folder.glob("fs_*.inc")):
        m = re.search(r"\bloc_([0-9A-F]{8})\b", p.read_text(encoding="utf-8", errors="replace"))
        if m and starts and starts[0] <= int(m.group(1), 16):
            got.add(f"sub_{starts[bisect.bisect(starts, int(m.group(1), 16)) - 1]:08X}")
    for p in sorted(folder.glob("fs_*.cpp")):
        text = p.read_text(encoding="utf-8", errors="replace")
        got |= set(re.findall(r"^\s*(?:\w*PORT_FUNC|REX_HOOK_RAW)\((sub_[0-9A-F]{8})\)", text, re.M))
        head = re.split(r"^//\s*$", text, maxsplit=1, flags=re.M)[0]
        code = re.sub(r"//.*", "", text)
        got |= {f for f in re.findall(r"sub_[0-9A-F]{8}", head) if f + "(" not in code}
    if not got:
        raise SystemExit(f"no ports in {folder}")
    return got


def scan(gen, img, keep=None, limits=(0, 0)):
    hits = []
    files = sorted(gen.glob("harmonyrecomp_recomp.*.cpp"))
    if not files:
        raise SystemExit(f"no generated code in {gen}")

    def done(name, start, lines):
        scan_function(name, start, lines, img, hits, keep if limits[0] <= start < limits[1] else None)

    for path in files:
        name, start, lines = None, 0, []
        with path.open(encoding="utf-8", errors="replace") as fh:
            for line in fh:
                m = FUNC.match(line)
                if m:
                    if name:
                        done(name, start, lines)
                    name, start, lines = f"sub_{m.group(1)}", int(m.group(1), 16), []
                    continue
                if name:
                    lines.append(line)
        if name:
            done(name, start, lines)
    hits.sort(key=lambda h: (h[1], h[3]))
    return hits


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--gen", type=Path, default=GEN)
    ap.add_argument("--image", type=Path, default=IMAGE)
    ap.add_argument("--out", type=Path)
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--ported", type=Path)
    ap.add_argument("--range", nargs=2, type=lambda t: int(t, 16), default=(0x82220000, 0x82620000))
    ap.add_argument("--module", action="store_true")
    a = ap.parse_args()
    if a.module:
        use_module(a.image)
        a.range = (BASE, BASE + 0x10000000)
    img, keep = Image(a.image), {}
    hits = scan(a.gen, img, keep, a.range)
    more = scan_variable(keep, img)
    if a.ported:
        gone = ported(a.ported, keep)
        hits, more = ([h for h in rows if h[0] not in gone] for rows in (hits, more))
        print(f"left out: {len(gone)} ported functions", file=sys.stderr)
    counts = Counter(h[8] for h in hits)
    summary = ", ".join(f"{k} {counts[k]}" for k in
                        ("scalar_add", "vector_add", "per_frame_mul", "rotation", "int_counter"))
    counts2 = Counter(h[6] for h in more)
    summary += "; " + ", ".join(f"{k} {counts2[k]}" for k in VAR_KINDS)
    if a.selftest:
        got = {}
        for h in hits:
            got.setdefault(h[1], set()).add(h[8])
        bad = 0
        for h in more:
            got.setdefault(h[1], set()).add(h[6])
        tests = {**SELFTEST, **SELFTEST2}
        for at, kind in sorted(tests.items()):
            ok = kind in got.get(at, set())
            bad += not ok
            print(f"  0x{at:08X} {kind:14s} {'found' if ok else 'MISSING (got ' + str(sorted(got.get(at, []))) + ')'}")
        print(f"{len(hits) + len(more)} sites ({summary}); known sites found: {len(tests) - bad}/{len(tests)}")
        return 1 if bad else 0
    rows = ["function\tadd_at\tbase\toffset\top\tconstant\treads_dt_global\tf1_on_entry\tkind\tstep\tstate"]
    rows += [f"{n}\t0x{h:08X}\t{b}\t{o if b != 'global' else f'0x{o:08X}'}\t{op}\t{c:g}\t{int(u)}\t{int(f)}\t{k}\t\t"
             for n, h, b, o, op, c, u, f, k in hits]
    rows += [f"{n}\t0x{h:08X}\t{b}\t{o if b != 'global' else f'0x{o:08X}'}\t{op}\t\t\t\t{k}\t{t}\t{st}"
             for n, h, b, o, op, t, k, st in more]
    text = "\n".join(rows) + "\n"
    if a.out:
        a.out.write_text(text, encoding="utf-8", newline="\n")
        print(f"{len(hits) + len(more)} sites -> {a.out}")
    else:
        sys.stdout.write(text)
    print(summary, file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
