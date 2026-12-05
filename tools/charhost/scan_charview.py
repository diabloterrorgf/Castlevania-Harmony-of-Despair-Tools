"""Character Viewer facts read from the 12 player modules' code (dev tool; needs capstone; nothing of the game is kept).

    py tools/charhost/scan_charview.py            print what it reads
    py tools/charhost/scan_charview.py --write    put it into tools/hodlib/charviewer_states.json ("scan" per state)

What it reads, per module (the player's own copy, unpacked in memory by charviewer.module_image; docs/research/
CHARACTER_VIEWER_DESIGN.md section 9):

- **State handlers.** The init builds each state object, stores its vtable (lis/addi + stw ...,0(obj)) and then the
  object in the ctrl's slot ctrl+0x5C+4*id. vtable words 0-2 = enter, update, exit (word 5 of states 23-25: the swing).
- **Sound helpers.** The exe plays ctrl entry 277's answer as the voice and pops entry 278's queue as sound effects
  every frame (exe 824470B8 -> 82453960 voice id -> entry 276's cue name; 82453918 -> 82250AD8 sound id). The two
  entries' code names the fields (Soma: voice ctrl+0x320, queue begin ctrl+0x32C). The module's helpers that write them:
  `set_voice(obj, id)` (stores the voice field), `push_se(obj, id)` (appends to the queue) and `chance_voice(obj, id)`
  (clears the voice, then sets it when the module's random number % 100 < N; Soma N = 30).
- **Per state:** the helper calls in the state's handlers and in the functions they call (two levels; a function that
  more than MAX_SHARED states reach is a shared helper and is left out), each with its id (a constant `li r4,N`, else
  "computed" with the ctrl entry that answers it), and the frame guard right before it when it is a plain compare of
  the current art frame ctrl+0x1C (entry 99: 823D4098 returns the key's cell, the art frame) with a constant.
- **Motions:** constants stored to the motion request ctrl+0x248 in the same functions (as SOMA_TEMPLATE_RE 4.5).
"""
import argparse
import json
import os
import re
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

from hodlib import charviewer  # noqa: E402

# ctrl vtable rvas (docs/research/charhost/*_TEMPLATE_RE.md R1) and the ids entry 144 answers
CTRL_VTABLE = {"soma": (0x2E50, 1), "alucard": (0x2DA0, 2), "jonathan": (0x2E18, 3), "julius": (0x2E40, 4),
               "richter": (0x2DA8, 5), "shanoa": (0x2D50, 6), "charlotte": (0x2EA0, 7), "yoko": (0x2CB0, 8),
               "maria": (0x2CA8, 9), "simon": (0x28E8, 10), "fuma": (0x2890, 11), "axearmor": (0x26C0, 16)}
SLOTS, SLOT0 = 54, 0x5C
MOTION_FIELD, CELL_FIELD = 0x248, 0x1C
MAX_SHARED = 3
HANDLERS = ("enter", "update", "exit")
SOUND_HANDLERS = ("enter", "update", "swing")   # (an exit's sounds belong to the state it leaves for)


class Module:
    def __init__(self, key):
        import capstone
        t, img, why = charviewer.module_image(key)
        if img is None:
            raise SystemExit("%s: %s" % (key, why))
        self.key, self.t, self.img = key, t, img
        pe = struct.unpack_from("<I", img, 0x3C)[0]
        self.ib = struct.unpack_from("<I", img, pe + 24 + 28)[0]
        nsec, opt = struct.unpack_from("<H", img, pe + 6)[0], struct.unpack_from("<H", img, pe + 20)[0]
        self.text = None
        for i in range(nsec):
            s = pe + 24 + opt + 40 * i
            vsz, va = struct.unpack_from("<II", img, s + 8)
            if struct.unpack_from("<I", img, s + 36)[0] & 0x20000000:
                self.text = (va, va + vsz)
            if img[s:s + 6] == b".pdata":
                self.pdata = (va, vsz)
        md = capstone.Cs(capstone.CS_ARCH_PPC, capstone.CS_MODE_32 | capstone.CS_MODE_BIG_ENDIAN)
        md.skipdata = True
        a, b = self.text
        self.ins = [(i.address, i.mnemonic, i.op_str) for i in md.disasm(img[a:b], a)]
        self.at = {x[0]: k for k, x in enumerate(self.ins)}
        self.funcs = []   # (start, end) rvas from .pdata (length in words: bits 8-29)
        pa, pn = self.pdata
        for k in range(pn // 8):
            s, w = struct.unpack_from(">II", img, pa + 8 * k)
            if s:
                self.funcs.append((s - self.ib, s - self.ib + 4 * ((w >> 8) & 0x3FFFFF)))
        self.funcs.sort()

    def word(self, rva):
        return struct.unpack_from(">I", self.img, rva)[0]

    def code(self, absaddr):
        r = absaddr - self.ib
        return r if self.text[0] <= r < self.text[1] else None

    def func_of(self, rva):
        lo, hi = 0, len(self.funcs)
        while lo < hi:
            mid = (lo + hi) // 2
            if self.funcs[mid][0] <= rva:
                lo = mid + 1
            else:
                hi = mid
        if lo and self.funcs[lo - 1][0] <= rva < self.funcs[lo - 1][1]:
            return self.funcs[lo - 1]
        return None

    def body(self, start):
        f = self.func_of(start)
        end = f[1] if f and f[0] == start else None
        k = self.at.get(start)
        out = []
        while k is not None and k < len(self.ins):
            a, m, o = self.ins[k]
            if end is not None and a >= end:
                break
            out.append(self.ins[k])
            if end is None and m == "blr":   # (a leaf without .pdata: up to its first blr)
                break
            k += 1
        return out

    def entry(self, n):
        vt, _ = CTRL_VTABLE[self.key]
        return self.code(self.word(vt + 4 * n))

    def field_of(self, entry):
        """The ctrl field a one-load answer reads (`lwz r3,OFF(r3); blr`), or None."""
        b = self.body(self.entry(entry))
        m = re.match(r"r3, (0x[0-9a-f]+|\d+)\(r3\)$", b[0][2]) if b and b[0][1] == "lwz" else None
        return int(m.group(1), 0) if m else None


def imm(o):
    v = o.split(",")[-1].strip()
    try:
        return int(v, 0)
    except ValueError:
        return None


def _vtable_at(M, v):
    """The rva of a state vtable at absolute address v (in the image's data, its first three words code), or None."""
    r = v - M.ib
    if M.code(v) is not None or not 0 <= r < len(M.img) - 24:
        return None
    return r if all(M.code(M.word(r + 4 * j)) is not None for j in range(3)) else None


def _vtable_stores(M, body):
    """[(index in body, vtable rva, object register)] of `lis rX,hi / addi rX,rX,lo / stw rX,0(rObj)` in body."""
    out, his, addr = [], {}, {}
    for k, (a, m, o) in enumerate(body):
        ops = [x.strip() for x in o.split(",")]
        if m in ("bl", "bctrl", "blr"):
            his, addr = {}, {}
            continue
        mm = re.match(r"(r\d+), 0\((r\d+)\)$", o) if m == "stw" else None
        if mm and addr.get(mm.group(1)) is not None:
            out.append((k, addr[mm.group(1)], mm.group(2)))
            continue
        if m == "lis":
            his[ops[0]] = imm(o)
            addr.pop(ops[0], None)
        elif m == "addi" and len(ops) == 3 and his.get(ops[1]) is not None and imm(o) is not None:
            addr[ops[0]] = _vtable_at(M, ((his[ops[1]] << 16) + imm(o)) & 0xFFFFFFFF)
            if ops[0] != ops[1]:
                his.pop(ops[0], None)
        elif ops and ops[0] in addr and m not in ("stw", "stb", "sth", "stfs", "stfd", "cmplwi", "cmpwi", "cmpw",
                                                  "cmplw"):
            addr.pop(ops[0], None)
            his.pop(ops[0], None)
    return out


def _ctor_vtable(M, f, cache):
    """The vtable a constructor f stores at 0(r3) (or a copy of r3) last, or None."""
    if f not in cache:
        body = M.body(f)
        this, got = {"r3"}, None
        stores = {k: (r, reg) for k, r, reg in _vtable_stores(M, body)}
        for k, (a, m, o) in enumerate(body):
            ops = [x.strip() for x in o.split(",")]
            if m == "mr" and len(ops) == 2 and ops[1] in this:
                this.add(ops[0])
            if k in stores and stores[k][1] in this:
                got = stores[k][0]
        cache[f] = got
    return cache[f]


def state_vtables(M):
    """{state id: vtable rva} from the init's slot stores: a vtable (lis/addi of an address in the image's data whose
    first three words are code) stored at 0(obj) in the init or by the constructor it calls, then obj (or a copy)
    stored in a ctrl slot ctrl+0x5C+4*id within a few instructions."""
    out, pend, cache = {}, None, {}
    inline = {k: (r, reg) for k, r, reg in _vtable_stores(M, M.ins)}
    for k, (a, m, o) in enumerate(M.ins):
        ops = [x.strip() for x in o.split(",")]
        if k in inline:
            r, reg = inline[k]
            objs = {reg}
            for j in range(k - 1, max(-1, k - 10), -1):   # (copies made just before: mr r11,r30 ... addi ... stw)
                pm, po = M.ins[j][1], [x.strip() for x in M.ins[j][2].split(",")]
                if pm == "mr" and len(po) == 2 and po[1] in objs:
                    objs.add(po[0])
            pend = (r, objs, k)
            continue
        if m == "bl":
            t = int(o, 16)
            r = _ctor_vtable(M, t, cache) if M.func_of(t) else None
            pend = (r, {"r3"}, k) if r is not None else (pend if pend and pend[0] is not None else None)
            continue
        if pend and k - pend[2] > 10:
            pend = None
        if pend and m == "mr" and len(ops) == 2 and ops[1] in pend[1]:
            pend[1].add(ops[0])
        elif pend and m == "stw":
            mm = re.match(r"(r\d+), (0x[0-9a-f]+|\d+)\((r\d+)\)$", o)
            if mm and mm.group(1) in pend[1] and mm.group(3) not in pend[1]:
                off = int(mm.group(2), 0)
                if SLOT0 <= off < SLOT0 + 4 * SLOTS and (off - SLOT0) % 4 == 0:
                    out.setdefault((off - SLOT0) // 4, pend[0])
                    pend = None
    return out


def helpers(M):
    """{function rva: kind} of the module's sound helpers, and the fields."""
    voice = M.field_of(277)
    eb = M.body(M.entry(278))
    loads = {int(x.group(1), 0) for a, m, o in eb for x in [re.match(r"r\d+, (0x[0-9a-f]+)\(r(?:3|11)\)$", o)]
             if m == "lwz" and x}
    begin = None
    out = {}
    for f0, f1 in M.funcs:
        if f1 - f0 > 0x100:
            continue
        b = M.body(f0)
        ops = [(m, o) for a, m, o in b]
        if voice is not None and any(m == "stw" and o.endswith(", %s(r11)" % hex(voice)) for m, o in ops):
            out[f0] = "voice"
        for k2, (m, o) in enumerate(ops[:-1]):   # (push: addi rA,rB,K ; lwz rC,K+4(rB), K+4 a field entry 278 reads)
            if m == "addi" and imm(o) is not None and imm(o) + 4 in loads and ops[k2 + 1][0] == "lwz" and \
                    re.search(r", %s\(r\d+\)$" % hex(imm(o) + 4), ops[k2 + 1][1]):
                out[f0], begin = "se", imm(o) + 4
    for f0, f1 in M.funcs:   # chance_voice: calls set_voice twice, the first with 0, and takes % 100 of a random
        b = M.body(f0)
        calls = [k for k, (a, m, o) in enumerate(b) if m == "bl" and out.get(int(o, 16)) == "voice"]
        if len(calls) == 2 and f0 not in out and any(m == "li" and o.endswith(", 0x64") for a, m, o in b):
            lim = max((imm(o) for a, m, o in b if m == "cmplwi" and imm(o) is not None and imm(o) < 100), default=None)
            out[f0] = "voice%%%d" % lim if lim else "voice?"
    return out, voice, begin


def callees(M, start):
    return [int(o, 16) for a, m, o in M.body(start) if m == "bl" and M.func_of(int(o, 16))]


BRANCH_COND = {"beq": lambda c: c == 0, "bne": lambda c: c != 0, "blt": lambda c: c < 0, "bge": lambda c: c >= 0,
               "bgt": lambda c: c > 0, "ble": lambda c: c <= 0}


def answer(M, f, r4, r5, steps=200):
    """What a small answer function f(ctrl, r4, r5) returns in r3, run on its code (li, mr, compares, conditional and
    plain branches, blr); None when it does anything else (loads, calls) on the way."""
    regs = {"r4": r4, "r5": r5}
    k, cr = M.at.get(f), {}
    while k is not None and steps > 0:
        steps -= 1
        a, m, o = M.ins[k]
        ops = [x.strip() for x in o.split(",")]
        if m == "li":
            regs[ops[0]] = imm(o)
        elif m == "mr" and ops[1] in regs:
            regs[ops[0]] = regs[ops[1]]
        elif m in ("cmpwi", "cmplwi", "cmpw", "cmplw"):
            crn = ops[0] if len(ops) == 3 else "cr0"
            x, y = regs.get(ops[-2]), imm(o) if m.endswith("i") else regs.get(ops[-1])
            if x is None or y is None:
                return None
            if m.startswith("cmpl"):
                x, y = x & 0xFFFFFFFF, y & 0xFFFFFFFF
            cr[crn] = (x > y) - (x < y)
        elif m == "blr":
            return regs.get("r3")
        elif m in ("beqlr", "bnelr", "bltlr", "bgelr", "bgtlr", "blelr"):
            crn = ops[0] if ops and ops[0] else "cr0"
            if cr.get(crn) is None:
                return None
            if BRANCH_COND[m[:3]](cr[crn]):
                return regs.get("r3")
        elif m == "b":
            k = M.at.get(int(o, 16))
            continue
        elif m in BRANCH_COND:
            crn = ops[0] if len(ops) == 2 else "cr0"
            if cr.get(crn) is None:
                return None
            if BRANCH_COND[m](cr[crn]):
                k = M.at.get(int(ops[-1], 16))
                continue
        else:
            return None
        k += 1
    return None


def _r4_source(body, k):
    """(index, mnemonic, operands) of the instruction that last set r4 before body[k], or None (a call first)."""
    for j in range(k - 1, max(-1, k - 16), -1):
        a, m, o = body[j]
        if m in ("bl", "bctrl"):
            return None
        if o.startswith("r4,"):
            return j, m, o
    return None


def call_info(M, body, k):
    """What the r4 of a helper call at body[k] is: {"id": n} (a constant), {"ids": [...], "pick": n} (one of a list
    on the stack, chosen by the module's random number % n), {"entry": n, "attack_kind": k, "by": {voice: [params]}}
    (a ctrl entry's answer for the call's attack kind k, run for every param 0-511: the soul, spell or item id ctrl+312) or {"computed": "..."}, plus "frame": n when a compare of the current art
    frame ctrl+0x1C with n guards the call."""
    out = {"computed": "the module's code"}
    src = _r4_source(body, k)
    if src:
        j, m, o = src
        if m == "li":
            out = {"id": imm(o)}
        elif (m, o) in (("mr", "r4, r3"), ("or.", "r4, r3, r3")):
            jj = next((x for x in range(j - 1, max(-1, j - 8), -1) if body[x][1] in ("bctrl", "bl")), None)
            if jj is not None and body[jj][1] == "bctrl":
                ld = next((body[x][2] for x in range(jj - 1, max(-1, jj - 5), -1)
                           if body[x][1] == "lwz" and body[x][2].startswith("r11, 0x")), None)
                off = imm(ld.replace("(r11)", "")) if ld else None
                kind = next((imm(body[x][2]) for x in range(jj - 1, max(-1, jj - 8), -1)
                             if body[x][1] == "li" and body[x][2].startswith("r4,")), None)
                if off is not None and off % 4 == 0:
                    e = off // 4
                    out = {"entry": e, "computed": "ctrl entry %d" % e}
                    f = M.entry(e)
                    if f is not None:
                        by = {}
                        for p in range(512):
                            v = answer(M, f, kind, p)
                            if v is None:
                                by = None
                                break
                            if v:
                                by.setdefault(v, []).append(p)
                        if by is not None:
                            out = {"entry": e, "attack_kind": kind, "by": {str(v): ps for v, ps in sorted(by.items())}}
                            if len(by) == 1 and len(next(iter(by.values()))) == 512:
                                out = {"id": next(iter(by)), "entry": e}
            elif jj is not None:
                out = {"computed": "function 0x%X" % int(body[jj][2], 16)}
        elif m == "lwzx":   # one of a list the function stored at r1+base, picked by a random % n
            ops = [x.strip() for x in o.split(",")]
            base = n = None
            for x in range(j - 1, max(-1, j - 40), -1):
                bm, bo = body[x][1], [y.strip() for y in body[x][2].split(",")]
                if base is None and bm == "addi" and bo[0] == ops[2] and bo[1] == "r1":
                    base = imm(body[x][2])
                if n is None and bm == "rlwinm" and len(bo) == 5 and bo[0] == ops[1] and bo[2] == "2":
                    mb, me = int(bo[3], 0), int(bo[4], 0)
                    n = 1 << (me - mb + 1) if me == 29 else None
                if n is None and bm == "divwu":
                    d = bo[2]
                    n = next((imm(body[y][2]) for y in range(x - 1, max(-1, x - 6), -1)
                              if body[y][1] == "li" and body[y][2].startswith(d + ",")), None)
            if base is not None and n:
                vals, regs = {}, {}
                for x in range(0, j):
                    bm, bo = body[x][1], [y.strip() for y in body[x][2].split(",")]
                    if bm == "li":
                        regs[bo[0]] = imm(body[x][2])
                    elif bm == "stw":
                        mm = re.match(r"(r\d+), (0x[0-9a-f]+|\d+)\(r1\)$", body[x][2])
                        if mm and mm.group(1) in regs:
                            vals[int(mm.group(2), 0)] = regs[mm.group(1)]
                ids = [vals.get(base + 4 * i) for i in range(n)]
                if all(v is not None for v in ids):
                    out = {"ids": ids, "pick": n}
    guard = None
    call_at = body[k][0]
    for j in range(k - 1, max(-1, k - 12), -1):
        a, m, o = body[j]
        if m in ("bl", "bctrl"):
            break
        if m in BRANCH_COND and "0x" in o:
            tgt = int(o.split(",")[-1].strip(), 16)
            if tgt > call_at and j > 1 and m == "bne":
                cmp, ld = body[j - 1], body[j - 2]
                if cmp[1] in ("cmpwi", "cmplwi") and ld[1] == "lwz":
                    reg = cmp[2].split(",")[1].strip()
                    if ld[2].startswith(reg + ", %s(" % hex(CELL_FIELD)) and imm(cmp[2]) is not None:
                        guard = imm(cmp[2])
            break
    if guard is not None:
        out["frame"] = guard
    return out


CLASS_FIELD = 0x140   # (ctrl+320: the weapon's class, the WEPN record's +4, written by the attack request)


def class_motions(M, f):
    """{weapon class: [motion ids]} of an attack state's enter f that switches on the weapon class ctrl+0x140
    (lwz / addi -lo / cmplwi n / byte table lbzx / jump table bctr): per class, the motion constants its case block
    loads (li) before it joins (its first plain branch). Empty when f has no such switch."""
    body = M.body(f)
    out = {}
    for k, (a, m, o) in enumerate(body):
        if m != "bctr":
            continue
        regs, lo, n, tbl, base = {}, None, None, None, None
        his = {}
        for j in range(max(0, k - 16), k):
            bm, bo = body[j][1], [x.strip() for x in body[j][2].split(",")]
            if bm == "lwz" and bo[1].startswith("%s(" % hex(CLASS_FIELD)):
                lo = 0
            elif bm == "addi" and lo == 0 and imm(body[j][2]) is not None and bo[1] == bo[0] and bo[1] != "r12":
                lo = -imm(body[j][2])
            elif bm == "cmplwi" and imm(body[j][2]) is not None and lo is not None:
                n = imm(body[j][2])
            elif bm == "lis":
                his[bo[0]] = imm(body[j][2])
            elif bm == "addi" and bo[0] == "r12" and his.get("r12") is not None:
                v = ((his["r12"] << 16) + imm(body[j][2])) & 0xFFFFFFFF
                if body[j + 1][1] == "lbzx":
                    tbl = v - M.ib
                else:
                    base = v - M.ib
        if lo is None or n is None or tbl is None or base is None:
            continue
        for i in range(n + 1):
            tgt = base + 4 * M.img[tbl + i]
            kk = M.at.get(tgt)
            got = []
            while kk is not None and kk < len(M.ins):
                ca, cm, co = M.ins[kk]
                if cm == "li" and imm(co) is not None and 0 < imm(co) < 268:
                    got.append((co.split(",")[0], imm(co)))
                if cm in ("b", "blr", "bctr") or (cm.startswith("b") and cm not in ("bl",) and "0x" in co):
                    break
                kk += 1
            if got:
                out[i + lo] = got
        break
    # (the motion registers: those most cases load; another constant in a case is something else, e.g. an argument)
    count = {}
    for got in out.values():
        for r in {r for r, v in got}:
            count[r] = count.get(r, 0) + 1
    keep = {r for r, c in count.items() if 2 * c > len(out)}
    return {c: [v for r, v in got if r in keep] for c, got in out.items() if any(r in keep for r, v in got)}


def scan(key):
    M = Module(key)
    vts = state_vtables(M)
    hel, voice_field, queue = helpers(M)
    # which states reach which functions (two levels below the handlers)
    reach, roots = {}, {}
    for sid, vt in vts.items():
        hs = [(n, M.code(M.word(vt + 4 * i))) for i, n in enumerate(HANDLERS)]
        if sid in (23, 24, 25) and M.code(M.word(vt + 20)) is not None:
            hs.append(("swing", M.code(M.word(vt + 20))))
        for n, f in hs:
            if f is None:
                continue
            roots.setdefault(f, set()).add(sid)
            for g in callees(M, f):
                reach.setdefault(g, set()).add(sid)
                for h in callees(M, g):
                    reach.setdefault(h, set()).add(sid)
    states = {}
    for sid, vt in sorted(vts.items()):
        rec = {"vtable": "0x%X" % vt, "sounds": [], "motions": []}
        hs = [(n, M.code(M.word(vt + 4 * i))) for i, n in enumerate(HANDLERS)]
        if sid in (23, 24, 25) and M.code(M.word(vt + 20)) is not None:
            hs.append(("swing", M.code(M.word(vt + 20))))
        rec.update({n: "0x%X" % f for n, f in hs if f is not None})
        if sid in (23, 24, 25) and hs[0][1] is not None:
            cm = class_motions(M, hs[0][1])
            if cm:
                rec["class_motions"] = {str(c): v for c, v in sorted(cm.items())}
        shared_root = {f for n, f in hs if f is not None and len(roots.get(f, ())) > 1}
        for n, f in hs:
            if f is None or f in shared_root or n not in SOUND_HANDLERS:
                continue
            todo, seen = [(f, None, 0)], set()
            while todo:
                g, via, depth = todo.pop(0)
                if g in seen or g in hel:
                    continue
                seen.add(g)
                body = M.body(g)
                regs = {}
                for k, (a, m, o) in enumerate(body):
                    if m == "li":
                        regs[o.split(",")[0]] = imm(o)
                    elif m == "stw" and re.search(r", %s\(r\d+\)$" % hex(MOTION_FIELD), o):
                        v = regs.get(o.split(",")[0])
                        if v is not None and v >= 0 and v not in rec["motions"] and \
                                (depth == 0 or reach.get(g) == {sid}):   # (a shared helper's motion is not this state's)
                            rec["motions"].append(v)
                    elif m in ("bl", "bctrl"):
                        if m == "bl" and hel.get(int(o, 16)):
                            kind = hel[int(o, 16)]
                            s = {"kind": "se" if kind == "se" else "voice", "in": n}
                            if kind.startswith("voice%"):
                                s["chance"] = int(kind[6:])
                            s.update(call_info(M, body, k))
                            if via is not None:
                                s["via"] = "0x%X" % via
                            if s.get("id") != 0 and s not in rec["sounds"]:   # (0 clears the voice)
                                rec["sounds"].append(s)
                        elif m == "bl" and depth < 2:
                            t = int(o, 16)
                            if len(reach.get(t, ())) <= MAX_SHARED:
                                todo.append((t, t if via is None else via, depth + 1))
                        regs = {}
        states[sid] = rec
    return {"voice_field": voice_field, "se_queue": queue, "helpers": {"0x%X" % k: v for k, v in sorted(hel.items())},
            "swing_se": swing_se_rule(M), "states": states}


SWING_SE_ENTRY = 263   # (vt+1052: asked by the exe's 82450FA8 with the weapon index before it plays the row's swing SE)


def swing_se_rule(M):
    """Which weapon indexes get their swing SE: {"plays": "all" | "none" | "except", "except": [indexes]} from entry
    263 run on every index (None when it can't be run)."""
    f = M.entry(SWING_SE_ENTRY)
    if f is None:
        return None
    got = [answer(M, f, i, 0) for i in range(1024)]
    if any(v is None for v in got):
        return None
    no = [i for i, v in enumerate(got) if not v]
    if not no:
        return {"plays": "all"}
    if len(no) == len(got):
        return {"plays": "none"}
    return {"plays": "except", "except": no}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--write", action="store_true")
    ap.add_argument("keys", nargs="*")
    a = ap.parse_args()
    keys = a.keys or list(CTRL_VTABLE)
    got = {}
    for k in keys:
        r = scan(k)
        got[k] = r
        ns = sum(len(s["sounds"]) for s in r["states"].values())
        print("%-10s states %2d  helpers %s  voice +0x%s queue +0x%s  sounds %d" % (
            k, len(r["states"]), r["helpers"], format(r["voice_field"] or 0, "X"), format(r["se_queue"] or 0, "X"), ns))
    if not a.write:
        print(json.dumps(got, indent=1)[:200000])
        return
    path = charviewer.STATES_FILE
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    for k, r in got.items():
        ch = data["characters"][k]
        ch["scan"] = {"voice_field": r["voice_field"], "se_queue": r["se_queue"], "helpers": r["helpers"],
                      "swing_se": r["swing_se"]}
        by = {int(s["id"]): s for s in ch["states"]}
        for sid, rec in r["states"].items():
            st = by.get(sid)
            if st is None:
                st = {"id": sid, "name": "", "motions": [], "voices": [], "tag": "code"}
                ch["states"].append(st)
                by[sid] = st
            st["scan"] = rec
        ch["states"].sort(key=lambda s: int(s["id"]))
    data["scan_note"] = SCAN_NOTE
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(dump_states(data))
    print("written", path)


SCAN_NOTE = ("scan: read from the module's code by tools/charhost/scan_charview.py (CHARACTER_VIEWER_DESIGN.md section 9): "
             "the state's vtable and handlers, motions its own code writes to ctrl+0x248, sounds its enter/update queue "
             "(se: a sound id of the game's table; voice: an id of the module's voice table; chance: % the voice is set; "
             "ids + pick: one of these at random; entry + by: the voice ctrl entry 279 answers for the soul/spell/item "
             "id; via: through that function), and for attack states the swing motions per weapon class.")


def dump_states(data):
    """charviewer_states.json's layout: one line per state and per character field."""
    one = lambda v: json.dumps(v, ensure_ascii=False)   # noqa: E731
    out = ["{"]
    keys = list(data)
    for i, k in enumerate(keys):
        end = "," if i < len(keys) - 1 else ""
        if k != "characters":
            out.append(" %s: %s%s" % (one(k), one(data[k]), end))
            continue
        out.append(' "characters": {')
        chars = list(data[k])
        for ci, c in enumerate(chars):
            out.append("  %s: {" % one(c))
            fields = list(data[k][c])
            for fi, fk in enumerate(fields):
                fend = "," if fi < len(fields) - 1 else ""
                v = data[k][c][fk]
                if fk == "states":
                    out.append('   "states": [')
                    out += ["    %s%s" % (one(s), "," if si < len(v) - 1 else "") for si, s in enumerate(v)]
                    out.append("   ]%s" % fend)
                else:
                    out.append("   %s: %s%s" % (one(fk), one(v), fend))
            out.append("  }%s" % ("," if ci < len(chars) - 1 else ""))
        out.append(" }%s" % end)
    out.append("}")
    return "\n".join(out) + "\n"


if __name__ == "__main__":
    main()
