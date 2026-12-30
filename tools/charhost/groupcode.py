"""What a player module's own code says about its mechanic groups (dev tool for test_groups.py; needs capstone and the
player's module; docs/research/charhost/CHARACTER_MIX_MECHANICS_DESIGN.md 1.1, 4.1).

Facts(M, groups) reads the code of scan_charview.Module M; differences(facts, groups) compares template.groups(t) with
it. Walk follows a function over every path with the few instructions these functions use.
"""
import difflib
import re
import struct

import scan_charview as S
import template as T

# Where the reading starts (rvas in the plain modules; twin() finds them in a title update 2 image):
OTHER_CLASS = {"alucard": {3}}       # (his index 2 with the button still held at its frame: class 3, index 3)
TRY = {"guardian": ("soma", 0x12F98), "magnes": ("shanoa", 0x114D0), "charge": ("charlotte", 0x1B8A8),
       "mist": ("alucard", 0x1D428), "beasts": ("maria", 0x1B148), "mp_skill": ("jonathan", 0x1CB98)}
COMPONENT_FN = {"shanoa": 0x164D8}   # (switches a component: r4 its number. The others': `addi r3,r11,0x180`)
COMPONENT_CAP = {3: 0x20, 4: 0x20, 5: 0x4, 14: 0x4, 8: 0x10, 9: 0x10, 10: 0x40, 11: 0x100, 13: 0x200}   # (exe 82464070)
# The groups the exe runs itself (capability bit, button, equipment words): 8244FFF8 asks entry 265 for 0x80 (words:
# 8246EC70), 82450658 for 0x100, 82450860 for 0x200 (then pressed 0x100 counts as X)
EXE_GROUPS = {"guardian": (0x80, 0x100, [12]), "shield": (0x100, None, []), "whip_alt": (0x200, 0x100, [])}
MAGNES_RADIUS2 = 0x2D14              # (Shanoa: TryMagnes's distance squared, a float)
# ctrl fields
GROUNDED, INDEX, CLASS, COMMAND_STATE, CAPS, STATE, NEXT, MOTION, KIND, SOUL = (308, 312, 316, 356, 528, 572, 580, 584,
                                                                                 608, 760)
SKILL = 364                          # (ctrl+364: the weapon skill or art a command asked for)
COMMAND_CAP, SKILL_OK = 0x1, 95      # (the capability bit of the command step; entry 95: may it do weapon skill r4)
ASKED = 604                          # (the attack asked for, 6: none; KIND is the one begun)
# ctrl vtable entries, and the state's own reset (word 4 of its vtable)
GET_MP, ADD_MP, IS_HURT, IS_HELD, SET_STATE, COST_ITEM, GET_GROUNDED, RESET = 36, 37, 39, 42, 86, 139, 163, 4
STATE_TIME = 568                     # (ctrl+568: seconds in the state, what an update that fires later looks at)
COND = {"beq": lambda c: c == 0, "bne": lambda c: c != 0, "blt": lambda c: c < 0, "bge": lambda c: c >= 0,
        "bgt": lambda c: c > 0, "ble": lambda c: c <= 0}


def switch_targets(M, k):
    """The places the compiler's jump through a table at instruction k (bctr) goes to: cmplwi rX,LAST / bgt / lis, addi
    (the table) / lbzx, lhzx r0 / slwi r0 / lis, addi (what its numbers are added to) / add / mtctr / bctr. None: another
    kind of jump."""
    b = [x for x in M.ins[max(0, k - 24):k] if x[1] != "nop"]
    at = next((i for i in range(len(b) - 1, -1, -1) if b[i][1] in ("lbzx", "lhzx")), None)
    if at is None or at < 4 or [x[1] for x in b[-2:]] != ["add", "mtctr"]:
        return None
    adds = [(b[i - 1], b[i]) for i in range(1, len(b)) if b[i][1] == "addi" and b[i - 1][1] == "lis"]
    adds = [((S.imm(h[2]) << 16) + S.imm(o[2]) - M.ib & 0xFFFFFFFF, o[0]) for h, o in adds]
    last = [S.imm(o) for _, m, o in b[:at] if m == "cmplwi"]
    if len(adds) < 2 or not last or last[-1] > 0x200:
        return None
    (table, _), (base, _) = adds[-2:]
    shift = next((S.imm(o) for _, m, o in b[at:] if m == "slwi"), 0)
    size, fmt = (1, ">%dB") if b[at][1] == "lbzx" else (2, ">%dH")
    if table + size * (last[-1] + 1) > len(M.img):
        return None
    out = {base + (x << shift) for x in struct.unpack_from(fmt % (last[-1] + 1), M.img, table)}
    return sorted(out) if out <= set(M.at) else None


class Walk:
    """One function (from `f` to its .pdata end, or `inside`: the rvas it has) followed over every path: a branch on an
    unknown compare goes both ways. A register holds a constant, a loaded word ("ld", offset) or None (unknown). `mem`: {offset: value} of loads that are known, `ret`:
    {vtable entry: what its call returns}. .calls {(rva, r4, r5)}, .vcalls {(entry, r4)}, .stores {(offset, value)},
    .returns {r3}, .times {a constant ctrl+568 is compared with}, .seen_at {rva}. `switches`: jumps through a table are
    followed too (a swing's, hurt's); .lost {rva of a jump that can't be}."""
    LIMIT = 60000

    def __init__(self, M, f, r4=None, r5=None, r6=None, mem=None, ret=None, inside=None, switches=False):
        self.M, self.mem, self.ret, self.switches = M, mem or {}, ret or {}, switches
        self.seen_at, self.lost, self.addresses = set(), set(), set()
        self.calls, self.vcalls, self.stores, self.returns, self.times = set(), set(), set(), set(), set()
        fn = M.func_of(f)
        self.inside = inside or (range(f, fn[1]) if fn and fn[0] == f else ())   # (a leaf has no .pdata: every `b`
        #                                                                          leaves it)
        todo, seen = [(M.at[f], {"r4": r4, "r5": r5, "r6": r6}, {})], set()
        while todo:
            k, regs, cr = todo.pop()
            while k is not None:
                key = (k, tuple(sorted((r, str(v)) for r, v in regs.items() if v is not None)), tuple(sorted(cr.items())))
                if key in seen:
                    break
                seen.add(key)
                if len(seen) > self.LIMIT:
                    raise RuntimeError("%s 0x%X: too many paths" % (M.key, f))
                self.seen_at.add(M.ins[k][0])
                k, other = self._step(k, regs, cr)
                for x in other if isinstance(other, list) else [] if other is None else [other]:
                    todo.append((x, dict(regs), dict(cr)))

    def _step(self, k, regs, cr):
        """The next instruction (None: the path ends), and the other way of a branch that can go both (a switch: a list)."""
        a, m, o = self.M.ins[k]
        ops = [x.strip() for x in o.split(",")]

        def num(r):
            return regs.get(r) if isinstance(regs.get(r), int) else None

        def arg(r):   # (what is recorded: an address is nothing to compare)
            v = regs.get(r)
            return None if isinstance(v, tuple) and v[0] == "hi" else v

        def called(result=None):
            for r in ["r%d" % i for i in range(3, 13)] + ["f%d" % i for i in range(14)] + ["r0", "ctr", "ca"]:
                regs.pop(r, None)
            cr.clear()
            regs["r3"] = result
        if m in ("b", "bl"):
            t = int(o, 16)
            if m == "b" and t in self.inside:
                return self.M.at[t], None
            if (self.M.func_of(t) or (None,))[0] != t and self.M.ins[self.M.at[t]][1] in ("std", "ld", "stfd", "lfd"):
                return (None if m == "b" else k + 1), None   # (the compiler's register save / restore, entered midway)
            self.calls.add((t, arg("r4"), arg("r5")))
            if m == "b":   # (a tail call)
                self.returns.add(None)
                return None, None
            called()
            return k + 1, None
        if m == "bctrl":
            c = regs.get("ctr")
            entry = c[1] // 4 if isinstance(c, tuple) else None
            self.vcalls.add((entry, arg("r4")))
            called(self.ret.get(entry))
            return k + 1, None
        if m in ("blr", "bctr"):   # (bctr: a tail call through a vtable, or a switch)
            if m == "bctr" and isinstance(regs.get("ctr"), tuple) and regs["ctr"][0] == "ld":
                self.vcalls.add((regs["ctr"][1] // 4, arg("r4")))
            elif m == "bctr" and self.switches:
                to = switch_targets(self.M, k)
                if to:
                    return None, [self.M.at[t] for t in to]
                self.lost.add(a)
            self.returns.add(num("r3") if m == "blr" else None)
            return None, None
        if m[:-2] in COND and m.endswith("lr"):   # (a conditional blr)
            x = cr.get(ops[0] or "cr0")
            if x is None or COND[m[:-2]](x):
                self.returns.add(num("r3"))
            return (None if x is not None and COND[m[:-2]](x) else k + 1), None
        if m in COND:
            x, t = cr.get(ops[0] if len(ops) == 2 else "cr0"), self.M.at[int(ops[-1], 16)]
            return (k + 1, t) if x is None else (t if COND[m](x) else k + 1, None)
        mm = m.rstrip(".")
        mem = re.match(r"([rf]\d+), (-?0x[0-9a-f]+|-?\d+)\((r\d+)\)$", o)
        if mm in ("cmpwi", "cmplwi", "cmpw", "cmplw"):
            c = ops[0] if len(ops) == 3 else "cr0"
            x, y = num(ops[-2]), int(ops[-1], 0) if mm.endswith("i") else num(ops[-1])
            cr.pop(c, None)
            if x is not None and y is not None:
                cr[c] = (x > y) - (x < y)
        elif mm == "fcmpu":
            cr.pop(ops[0], None)
            a, b = regs.get(ops[1]), regs.get(ops[2])
            self.times |= {y for x, y in ((a, b), (b, a)) if x == ("ld", STATE_TIME) and isinstance(y, float)}
        elif mm == "lfs" and mem:
            base, off = regs.get(mem.group(3)), int(mem.group(2), 0)
            at = base[1] + off - self.M.ib if isinstance(base, tuple) and base[0] == "hi" else -1
            regs[ops[0]] = struct.unpack_from(">f", self.M.img, at)[0] if 0 <= at < len(self.M.img) - 4 else ("ld", off)
        elif re.match(r"f\d+$", ops[0]) and not mm.startswith("st"):
            regs.pop(ops[0], None)
        elif mm == "mtctr":
            regs["ctr"] = regs.get(ops[0])
        elif mm == "stw" and mem:
            self.stores.add((int(mem.group(2), 0), arg(mem.group(1))))
            if isinstance(regs.get(mem.group(1)), tuple) and regs[mem.group(1)][0] == "hi":
                self.addresses.add((int(mem.group(2), 0), regs[mem.group(1)][1] - self.M.ib))
        elif not mm.startswith("st") and ops and re.match(r"r\d+$", ops[0]):
            v = self._value(mm, ops, mem, regs, num)
            regs[ops[0]] = v
            if m.endswith("."):
                cr.pop("cr0", None)
                if isinstance(v, int):
                    cr["cr0"] = (v > 0) - (v < 0)
        return k + 1, None

    def _value(self, mm, ops, mem, regs, num):
        if mem:
            off = int(mem.group(2), 0)
            return self.mem.get(off, ("ld", off)) if mm in ("lwz", "lbz") else None
        if mm == "li":
            return int(ops[1], 0)
        if mm == "mr":
            return regs.get(ops[1])
        if mm == "lis":
            return ("hi", (int(ops[1], 0) << 16) & 0xFFFFFFFF)
        if mm == "addi" and isinstance(regs.get(ops[1]), tuple) and regs[ops[1]][0] == "hi":
            return ("hi", regs[ops[1]][1] + int(ops[2], 0))
        if mm == "cntlzw" and num(ops[1]) is not None:
            return 32 - (num(ops[1]) & 0xFFFFFFFF).bit_length()
        if mm == "rlwinm" and num(ops[1]) is not None and int(ops[3], 0) <= int(ops[4], 0):
            x, n, b, e = num(ops[1]) & 0xFFFFFFFF, *(int(y, 0) for y in ops[2:])
            return (x << n | x >> 32 - n) & 0xFFFFFFFF & 0xFFFFFFFF >> b & 0xFFFFFFFF << 31 - e
        x = num(ops[1]) if len(ops) == 3 else None
        if x is None or ops[0] == ops[1]:   # (a register counted up: a loop, which would never end here)
            return None
        if mm in ("addi", "addic"):
            i = int(ops[2], 0)
            if mm == "addic":
                regs["ca"] = int((x & 0xFFFFFFFF) + (i & 0xFFFFFFFF) > 0xFFFFFFFF)
            return x + i
        if mm == "subfe" and num(ops[2]) is not None and regs.get("ca") is not None:   # (~rA + rB + CA)
            return (~x & 0xFFFFFFFF) + (num(ops[2]) & 0xFFFFFFFF) + regs["ca"] & 0xFFFFFFFF
        if mm == "clrlwi":
            return x & (0xFFFFFFFF >> int(ops[2], 0))
        return None


def walks(M, f, depth, r4=None, seen=None, mem=None):
    """f and the module functions it calls, `depth` levels down, each walked with the r4 it gets."""
    seen = set() if seen is None else seen
    r4 = r4 if isinstance(r4, int) else None
    if (f, r4) in seen:
        return
    seen.add((f, r4))
    w = Walk(M, f, r4, mem=mem)
    yield w
    if depth:
        for t, a4, _ in sorted(w.calls, key=str):
            yield from walks(M, t, depth - 1, a4, seen, mem)


def masked(M, f):
    """f's code without the numbers that differ between two builds of it: branch targets and parts of addresses."""
    return tuple((m, "" if m.startswith("b") and m not in ("blr", "bctr", "bctrl") else
                  re.sub(r"-?(0x[0-9a-f]+|\d+)(?=$|\()", "#", o) if m in ("lis", "addi", "lfs") else o) for _, m, o in M.body(f))


def twin(P, M, f):
    """The function of M that is f of P, another build of the same module: the same code, and the same place among the
    functions with that code; when the title update changed it, the only one at least 80 % like it. Raises LookupError."""
    want = masked(P, f)
    a, b = ([s for s, _ in X.funcs if masked(X, s) == want] for X in (P, M))
    if a == [f] and not b:
        b = [s for s, e in M.funcs if abs((e - s) // 4 - len(want)) < len(want) // 4 and
             difflib.SequenceMatcher(None, want, masked(M, s), False).ratio() >= 0.8]
    if f not in a or len(a) != len(b):
        raise LookupError("%s 0x%X: %d functions with its code, %d in the other build" % (P.key, f, len(a), len(b)))
    return b[a.index(f)]


CAST = {CLASS: 0}   # (a cast runs with kinds 2-5; the class matters only to weapon code and Alucard's, see OTHER_CLASS)


def own_casts(M):
    """(the function that queues a shot: r4 the index, r5 the class; the item classes the module's own casts queue): what
    the enter and update of 23 call with ctrl+312 and an item class. (None, set()) when they queue none (Axe Armor)."""
    vt = S.state_vtables(M)[23]
    got = {(t, r5) for h in (M.code(M.word(vt)), M.code(M.word(vt + 4))) for w in walks(M, h, 2, mem={KIND: 2, **CAST})
           for t, r4, r5 in w.calls if r4 == ("ld", INDEX) and isinstance(r5, int) and 2 <= r5 <= 8}
    if len({t for t, _ in got}) > 1:
        raise LookupError("%s: shots queued by %s" % (M.key, sorted({hex(t) for t, _ in got})))
    return next(iter(got), (None,))[0], {c for _, c in got}


class Facts:
    """The module's answers for its groups: .name, .caps (the bits its init sets), .cost (the cost item it sets or
    None), .air ({index: a cast may start in the air}, or a text when entry 283 isn't followed), .group {group: {...}}."""

    def __init__(self, M, groups, plain=None):
        """plain: the plain module when M is its title update 2 image."""
        self.name, self.M = M.key, M
        at = (lambda f: twin(plain, M, f)) if plain else (lambda f: f)
        self.caps, self.cost = self._init()
        self.air = self._air()
        self.commands = own_commands(M)
        self.skills = {i for i in range(256) if any(x is None or x & 0xFF for x in Walk(M, M.entry(SKILL_OK), i).returns)}
        vts = S.state_vtables(M)
        self.handlers = {s: [M.code(M.word(v + 4 * i)) for i in (0, 1, 2, 4)] for s, v in vts.items()}   # (enter,
        #                                                                                       update, exit, reset)
        self.queue = self.queue_skill = own_casts(M)[0]
        self.component_fn = at(COMPONENT_FN[M.key]) if M.key in COMPONENT_FN else next(M.func_of(a)[0] for a, m, o in M.ins
                                                            if m == "addi" and o == "r3, r11, 0x180")
        self.group = {}
        for name, g in groups.items():
            F = self.group[name] = {"asks": {}, "motions": {}, "classes": set(), "components": set()}
            for s in (x["state"] for x in g["states"]):
                self._state(F, s, "casts" in g)
                if g.get("trigger", {}).get("kind") == "command":
                    self._skills(F, s, g["trigger"].get("skills"))
            if "casts" in g:
                F["plays"] = {s["state"]: self._plays(s["state"], g["casts"]["class"]) for s in g["states"]}
            if name in TRY and TRY[name][0] == M.key:
                self._try(F, at(TRY[name][1]))

    def _init(self):
        b, caps, cost = self.M.body(self.M.entry(1)), 0, None
        for i, (a, m, o) in enumerate(b):
            x = re.match(r"(r\d+), 0x%x\(" % CAPS, o) if m == "stw" else None
            if x:
                caps |= next(int(y[2].split(",")[-1], 0) for y in reversed(b[:i])
                             if y[1] == "ori" and y[2].startswith(x.group(1) + ","))
            if m == "lwz" and re.search(r", 0x%x\(r\d+\)$" % (4 * COST_ITEM), o):
                li = dict(y[2].split(", ") for y in b[i - 6:i + 6] if y[1] == "li")
                cost = [int(li["r4"], 0), int(li["r5"], 0)]
        return caps, cost

    def _air(self):
        """Entry 283 for every index and cast kind, with ctrl+308 = 0-3 (0, 1: on the ground)."""
        f, air = self.M.entry(283), {}
        for kind in range(2, 6):
            for i in range(256):
                for g in range(4):
                    r = Walk(self.M, f, kind, i, 0, ret={GET_GROUNDED: g}).returns
                    if len(r) != 1 or None in r:
                        return "index %d not followed (%s)" % (i, r)
                    ok = bool(r.pop() & 0xFF)
                    if (g < 2 and not ok) or (g >= 2 and air.setdefault(i, ok) != ok):
                        return "index %d kind %d at ctrl+308 = %d: %s" % (i, kind, g, ok)
        return air

    def _state(self, F, s, casts):
        M, asks = self.M, set()
        for h in self.handlers[s]:
            for w in walks(M, h, 4):
                asks |= {r4 for e, r4 in w.vcalls if e == SET_STATE}
                asks |= {v for off, v in w.stores if off in (STATE, NEXT) and isinstance(v, int)}
                F["classes"] |= {r5 for t, _, r5 in w.calls if self.queue and t == self.queue}
                F["components"] |= {r4 for t, r4, _ in w.calls if t == self.component_fn}
        # (ctrl+356: the state a command move asks for, the player's own number)
        F["asks"][s] = {x for x in asks if x in T.OWN_STATES or not isinstance(x, int) and x != ("ld", COMMAND_STATE)}
        hs, motions = self.handlers[s], set()
        if casts:   # (the enter run for the cast kinds and every index: its weapon motions are not the group's)
            c = {CLASS: 0}
            for kind in range(2, 6):
                for i in range(256):
                    for ms, _, done, _ in S.run_enter(M, hs[0], {KIND: kind, INDEX: i, **c}):
                        motions |= set(ms) if done else {"not followed"}
            hs = hs[1:]
        F["motions"][s] = motions | {v for h in hs for off, v in Walk(M, h).stores if off == MOTION}

    def _skills(self, F, s, skills):
        """What a command's state plays: F["motions"][s], of the enter run for each skill (an art: once) and of the
        update; F["skills"] {skill: its motions} and F["late"] {skill: when its shot leaves, from the update}."""
        M, (enter, update) = self.M, self.handlers[s][:2]
        F["skills"], F["late"] = {}, {}
        for i in sorted(self.skills) if skills is not None else [None]:
            mem = {} if i is None else {SKILL: i}
            ms = {m for p in S.run_enter(M, enter, mem) for m in p[0]}
            ms |= {v for h in self.handlers[s][1:] for off, v in Walk(M, h, mem=mem).stores if off == MOTION}
            F["motions"][s] |= ms
            if i is not None:
                F["skills"][i] = ms
                shot = lambda w: any(t == self.queue_skill and r4 == i and r5 == 9 for t, r4, r5 in w.calls)   # noqa: E731
                w = Walk(M, update, mem=mem)
                if shot(w):
                    F["late"][i] = round(max(w.times, default=0.0), 4)
                elif not shot(Walk(M, enter, mem=mem)):
                    F["late"][i] = None   # (no shot: a swing of its own)

    def _plays(self, s, cls):
        """{motion: {index: seconds into the state its shot leaves (None: at the enter)}} of a cast state, for items of
        class cls."""
        M, out, (enter, update) = self.M, {}, self.handlers[s][:2]
        for i in range(256):
            mem = {KIND: 2, INDEX: i, CLASS: cls}
            ms = {m for p in S.run_enter(M, enter, mem) for m in p[0]}
            now = any(t == self.queue for t, _, _ in Walk(M, enter, mem=mem).calls)
            w = None if now else Walk(M, update, mem=mem)
            late = max(w.times, default=0.0) if w and any(t == self.queue for t, _, _ in w.calls) else None
            for m in ms:
                out.setdefault(m, {})[i] = late
        return out

    def _try(self, F, fn):
        M, w = self.M, Walk(self.M, fn)
        F["from"] = {}   # {state: (r4, r5) its update calls the Try function with}
        for s, h in self.handlers.items():
            for t, r4, r5 in Walk(M, h[1]).calls:
                if t == fn:
                    F["from"].setdefault(s, set()).add((r4, r5))
        F["fn"], F["entries"] = fn, {e for e, _ in w.vcalls}
        F["targets"] = {r4 for e, r4 in w.vcalls if e == SET_STATE}
        b = M.body(fn)
        F["button"] = [(b[i - 1][2], o) for i, (_, m, o) in enumerate(b) if m == "rlwinm."]
        F["components_set"] = {int(o.split(",")[1], 0) for _, m, o in b if m == "li" and o.startswith("r4,")}


def differences(facts, groups):
    """Every difference between the template's groups (template.groups) and the module's code, as texts."""
    errs = []

    def differ(g, what, got, want):
        if got != want:
            errs.append("%s %s: %s is %s, the code's %s" % (facts.name, g, what, got, want))
    for name, g in groups.items():
        F, caps = facts.group[name], g.get("caps", 0)
        differ(name, "caps the init doesn't set", hex(caps & ~facts.caps), "0x0")
        need = {COMPONENT_CAP.get(c, 0) for c in F["components"] if isinstance(c, int)}
        if any(not isinstance(c, int) for c in F["components"]):
            errs.append("%s %s: a component number is not read" % (facts.name, name))
        bits = sum(need)
        have = caps | sum(groups[x].get("caps", 0) for x in g.get("with", []))
        differ(name, "caps missing for its components %s" % sorted(F["components"], key=str), hex(bits & ~have), "0x0")
        exe = EXE_GROUPS.get(name, (None, None, []))
        if g.get("trigger", {}).get("kind") == "command":
            differ(name, "caps", hex(caps), hex(bits | COMMAND_CAP))
        elif not g["states"] or name in EXE_GROUPS:
            differ(name, "caps, button", (caps, g.get("trigger", {}).get("button")), exe[:2])
        else:
            differ(name, "caps no component of its needs", hex(caps & ~bits), "0x0")
        differ(name, "rows", g.get("rows", []), exe[2])
        for s in g["states"]:
            n = s["state"]
            differ(name, "state %d's remap" % n, sorted(s["remap"].items()), sorted((x, x) for x in F["asks"][n]
                                                                                    if isinstance(x, int)))
            differ(name, "state %d's unread setState" % n, [], [x for x in F["asks"][n] if not isinstance(x, int)])
            differ(name, "state %d's motions" % n, set(s["motions"]), F["motions"][n])
        if "casts" in g:
            c, r = g["casts"], g["casts"].get("air_rule", {})
            differ(name, "class", {c["class"]} | OTHER_CLASS.get(facts.name, set()), F["classes"] - {1})   # (1: weapon
            differ(name, "cast states", (c["ground"], c["air"]), (23, 25))                                # swings)
            for s in g["states"]:
                data = {p["motion"]: p for p in c["plays"] if p["state"] == s["state"]}
                for m in sorted(set(data) | set(F["plays"][s["state"]])):
                    code, d = F["plays"][s["state"]].get(m, {}), data.get(m)
                    what = "state %d's motion %d" % (s["state"], m)
                    differ(name, what + " indexes", sorted(T.play_indexes(d)) if d else [], sorted(code))
                    differ(name, what + " shot_at", d and d.get("shot_at"),
                           next(iter({None if x is None else round(x, 4) for x in code.values()}), None)
                           if len(set(code.values())) == 1 else "mixed")
            rule = {i: i in r["only"] if "only" in r else i not in r.get("not", []) for i in range(256)}
            if rule != facts.air:
                differ(name, "air_rule", r, facts.air if isinstance(facts.air, str) else
                       "refuses %s" % [i for i in facts.air if not facts.air[i]][:8])
        if g.get("trigger", {}).get("kind", "none") != "none":
            _trigger(facts, name, g["trigger"], F, differ)
    return errs


def _soul_reset(M, fn, soul, at):
    """When TryGuardian resets the running state before this soul's pose: True, False, "attack" (only with an attack asked
    for, ctrl+604 not 6, and none begun, ctrl+608 = 6), or the {(asked, begun)} it does it for."""
    cases = {(asked, kind) for asked in (0, 5, 6) for kind in (0, 5, 6)}
    got = {(a, k) for a, k in cases if any(e == RESET for e, _ in Walk(
        M, fn, mem={SOUL: soul, GROUNDED: at, ASKED: a, KIND: k}).vcalls)}
    return {0: False, len(cases): True}.get(len(got), "attack" if got == {(0, 6), (5, 6)} else got)


def own_commands(M):
    """The typed commands its init sets up, as template.commands gives them (from ctrl+332 inputs, +336 states, +340 how
    many, +344 the kind, +348 arts); [] when none, None when they can't be read."""
    w = Walk(M, M.entry(1))
    lists = {off: {v for o, v in w.addresses if o == off} for off in (332, 336, 348)}
    nums = {off: {v for o, v in w.stores if o == off and isinstance(v, int)} for off in (340, 344)}
    if not any(lists.values()):
        return []
    kind = {v: k for k, v in T.COMMAND_KINDS.items()}.get(min(nums[344], default=0))
    if any(len(lists[o]) != 1 for o in (332, 336)) or any(len(x) != 1 for x in nums.values()) or not kind or len(lists[348]) > 1:
        return None
    inputs, states = min(lists[332]), min(lists[336])
    out = []
    for i in range(min(nums[340])):
        at, ts = M.word(inputs + 4 * i) - M.ib, []
        while M.word(at + 4 * len(ts)) and len(ts) < 32:
            ts.append(M.word(at + 4 * len(ts)))
        c = {"state": M.word(states + 4 * i), "kind": kind, "input": ts}
        if kind == "martial_art":
            c["art"] = M.word(min(lists[348]) + 4 * i)
        out.append(c)
    return out


def _trigger(facts, name, tr, F, differ):
    M, kind = facts.M, tr["kind"]
    if kind == "command":   # (its input, art: the template's "commands", compared by differences)
        if "skills" in tr:
            differ(name, "skills", {i: set(x) for i, x in tr["skills"].items()}, F["skills"])
            late = {x for x in F["late"].values() if x is not None}
            differ(name, "shot_at", {tr["shot_at"]} if "shot_at" in tr else set(), late)
        return
    if kind == "press":
        # (TryMist fixes its target itself; only TryCharge takes r5, 0: don't look at ctrl+596)
        fixed, two = facts.name == "alucard", facts.name == "charlotte"
        unchecked = tr.get("ready_unchecked", [])
        got = {s: (None if fixed else tr[p], int(p not in unchecked) if two else None)
               for p in T.PLACES if p in tr for s in tr["from"][p]}
        want = {s: next(iter(x)) if len(x) == 1 else x for s, x in F["from"].items()}
        if not two:
            want = {s: (x[0] if isinstance(x[0], int) else None, None) for s, x in want.items()}
            differ(name, "ready_unchecked", unchecked, [])
        differ(name, "from", got, want)
        if fixed:
            differ(name, "target", {tr.get("any")}, F["targets"])
        differ(name, "cost_item", tr.get("cost_item"), facts.cost)
        differ(name, "the entries its Try function calls",
               sorted({SET_STATE, RESET, IS_HELD, IS_HURT, GET_MP, ADD_MP} | ({tr["entry_yes"]} if "entry_yes" in tr else set())),
               sorted(F["entries"]))
    else:
        differ(name, "from", sorted(tr["from"]), sorted(F["from"]))
    # (the input object: +0 held, +4 pressed; rlwinm. by 24, the last bit: 0x100)
    load = {"press": "r11, 4(r11)", "guardian": "r11, 0(r11)"}.get(kind)
    differ(name, "button", hex(tr["button"]), "0x100" if len(F["button"]) == 1 and
           F["button"][0][1] == "r11, r11, 0x18, 0x1f, 0x1f" and load in (None, F["button"][0][0]) else F["button"])
    if kind == "guardian":   # (the pose by soul and by ctrl+308)
        poses = {(s["soul"], s["place"]): (s["to"], s["reset"]) for s in tr["souls"]}
        for soul in range(256):
            for at in range(4):
                w = Walk(M, F["fn"], mem={SOUL: soul, GROUNDED: at})
                to = {r4 for e, r4 in w.vcalls if e == SET_STATE}
                code = (next(iter(to)), _soul_reset(M, F["fn"], soul, at)) if len(to) == 1 else to or None
                differ(name, "soul %d at ctrl+308 = %d" % (soul, at), poses.get((soul, "ground" if at < 2 else "air")), code)
    if kind == "magnet":
        differ(name, "component", {tr["component"]}, F["components_set"])
        differ(name, "radius squared", float(tr["radius"] ** 2), struct.unpack_from(">f", M.img, MAGNES_RADIUS2)[0])
        # (TryMagnes only says yes; the updates that call it ask for the state)
        ask = {x for s in tr["from"] if s in facts.handlers for e, x in Walk(M, facts.handlers[s][1]).vcalls
               if e == SET_STATE and x in T.OWN_STATES}
        differ(name, "to", {tr["to"]}, ask)


def entry112(M):
    """Entry 112's code with the module's own addresses and float constants left out."""
    f, out = M.entry(112), []
    for a, m, o in M.body(f):
        x = re.search(r"0x[0-9a-f]+$", o) if m.startswith("b") else None
        if x:   # (a branch: by its distance; a call: without its target)
            t = int(x.group(0), 16)
            o = o[:x.start()] + (str(t - a) if M.func_of(t) and M.func_of(t)[0] == f else "#")
        elif m in ("lis", "lfs"):
            o = re.sub(r"(?<= )-?(0x[0-9a-f]+|\d+)", "#", o)
        out.append((m, o))
    return out


# ---------------------------------------------------------------- what the cast router stands on (CAST_ROUTER_PLAN.md)

def _pieces(M):
    """[(start, end)] of all code: the .pdata functions, and the leaves between them cut after each blr / bctr / b."""
    out, at = list(M.funcs), None
    for a, m, _ in M.ins:
        if M.func_of(a) or m == ".byte":
            at = None
            continue
        at = a if at is None else at
        if m in ("blr", "bctr", "b"):
            out.append((at, a + 4))
            at = None
    return out


def command_states(M):
    """The states its command moves ask for: the list its init puts at ctrl+336 (count: ctrl+340), which entry 89 reads
    into ctrl+356. None when the init sets a list that can't be read."""
    w = Walk(M, M.entry(1))
    lists, counts = ({v for off, v in x if off == want} for x, want in ((w.addresses, 336), (w.stores, 340)))
    if not lists:
        return set() if not any(off == 336 for off, _ in w.stores) else None
    if len(lists) != 1 or len(counts) != 1 or not isinstance(min(counts), int):
        return None
    return {M.word(min(lists) + 4 * i) for i in range(min(counts))}


def asked_states(M):
    """({every number asked of entry 86 (setState) or written to ctrl+572 / +580 by the module's code}, {(function, what)}
    of the sites whose number isn't a constant there or in a caller, and of those no path reaches)."""
    asks = re.compile(r", 0x%x\(" % (4 * SET_STATE))
    puts = re.compile(r", 0x(%x|%x)\(" % (STATE, NEXT))
    got, odd, todo, seen, size = set(), set(), [], set(), dict(_pieces(M))
    sites = {}
    for f, end in size.items():
        at = {a for a, m, o in M.ins[M.at[f]:M.at.get(end, len(M.ins))]
              if m == "lwz" and asks.search(o) or m == "stw" and puts.search(o)}
        if at:
            sites[f] = at
            todo.append((f, end))
    while todo:
        f, end = todo.pop()
        if f in seen:
            continue
        seen.add(f)
        w = Walk(M, f, ("arg",), inside=range(f, end), switches=True)
        odd |= {(f, "no path to 0x%X" % a) for a in sites.get(f, set()) - w.seen_at}
        odd |= {(f, "a jump at 0x%X" % a) for a in w.lost}
        values = {r4 for e, r4 in w.vcalls if e == SET_STATE} | {v for off, v in w.stores if off in (STATE, NEXT)}
        got |= {x for x in values if isinstance(x, int)}
        odd |= {(f, str(x)) for x in values if not isinstance(x, int) and x != ("arg",)}
        if ("arg",) not in values:
            continue
        callers = {s for a, m, o in M.ins if m in ("b", "bl") and o == "0x%x" % f for s, e in size.items() if s <= a < e}
        if not callers:   # (entry 86 and the base update's own switch: their callers are the sites above)
            odd.add((f, "its argument"))
        for c in callers:
            for t, r4, _ in Walk(M, c, inside=range(c, size[c]), switches=True).calls:
                if t == f:
                    (got if isinstance(r4, int) else odd).add(r4 if isinstance(r4, int) else (c, "for 0x%X: %s" % (f, r4)))
    return got, odd


def cast_words(M):
    """{(state, word): (function, how many words of the image hold its address, direct branches to it)} of 23 and 25."""
    n = len(M.img) // 4
    a, b = M.pdata[0] // 4, (M.pdata[0] + M.pdata[1]) // 4
    words = struct.unpack_from(">%dI" % n, M.img)
    vts, out = S.state_vtables(M), {}
    for s in (23, 25):
        for w in range(3):
            f = M.code(M.word(vts[s] + 4 * w))
            out[s, w] = (f, sum(x == f + M.ib for k, x in enumerate(words) if not a <= k < b),
                         sum(m.startswith("b") and o.split(", ")[-1] == "0x%x" % f for _, m, o in M.ins))
    return out


def ground_twin(M, motion):
    """Entry 285's answer: the ground motion an air motion goes on as when its owner lands (0: none, the cast ends)."""
    return S.answer(M, M.entry(285), motion, 0)


PLAYER_CTRL = 0x924   # (the exe's player object: its ctrl)


def exe_sites(ppc, fields=range(92, 92 + 4 * S.SLOTS)):
    """What the exe (tools/ppc.py's dump of it) does with a ctrl behind the modules' backs: ({function} calling vtable
    entry 86 of anything, {address} reading one of `fields`, the state slots, of the ctrl at player+0x924). The second follows each
    load of a ctrl for 60 instructions over every path."""
    w, at0 = ppc.words(), ppc.CODE_BASE
    asks, reads = set(), set()
    for i, x in enumerate(w):
        if x >> 26 != 32 or x >> 16 & 31 == 1:
            continue
        rd = x >> 21 & 31
        if x & 0xFFFF == 4 * SET_STATE and any(y == 0x7C0903A6 | rd << 21 for y in w[i + 1:i + 6]):   # (mtctr rd)
            asks.add(ppc.func_of(at0 + 4 * i))
        if x & 0xFFFF == PLAYER_CTRL:
            todo, seen = [(i + 1, frozenset([rd]), 60)], set()
            while todo:
                k, regs, left = todo.pop()
                if not regs or not left or (k, regs) in seen or not 0 <= k < len(w):
                    continue
                seen.add((k, regs))
                y = w[k]
                op, d, a, imm = y >> 26, y >> 21 & 31, y >> 16 & 31, y & 0xFFFF
                if op == 18:   # b / bl (a call keeps r14-r31)
                    if y & 1:
                        regs = frozenset(r for r in regs if r >= 14)
                    else:
                        k += ((y & 0x3FFFFFC ^ 0x2000000) - 0x2000000) // 4 - 1
                elif op == 16 and not y & 1:
                    todo.append((k + ((y & 0xFFFC ^ 0x8000) - 0x8000) // 4, regs, left - 1))
                elif op == 19 and y & 0x7FE in (0x020, 0x420):   # (blr, bctr; bctrl is a call)
                    if y & 1:
                        regs = frozenset(r for r in regs if r >= 14)
                    elif d & 0x14 == 0x14:   # (always; a conditional one goes on)
                        continue
                elif 32 <= op <= 47 or op in (14, 48, 50, 58):
                    if a in regs and imm in fields and op != 14:
                        reads.add(at0 + 4 * k)
                    if op in (14, 32, 33, 34, 35, 40, 41, 42, 43, 58):
                        regs -= {d}
                elif op == 31:
                    if y >> 1 & 0x3FF == 444 and d == y >> 11 & 31:   # (mr a, d)
                        regs = regs | {a} if d in regs else regs - {a}
                    elif y >> 1 & 0x3FF == 23:   # (lwzx)
                        if regs & {a, y >> 11 & 31}:
                            reads.add(at0 + 4 * k)
                        regs -= {d}
                elif op == 15:
                    regs -= {d}
                elif op in (20, 21, 24, 28):
                    regs = regs | {a} if op == 21 and d in regs and y & 0xFFFE == 0x003E else regs - {a}
                todo.append((k + 1, regs, left - 1))
    return asks, reads
