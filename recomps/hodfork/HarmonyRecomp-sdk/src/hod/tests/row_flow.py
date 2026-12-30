"""Finds every access to a per-character save row (chars/rowblocks.h) in the game's generated code, without a list of
functions to look at (B-fork-mod-char-playtime-in-mastery: char_widescan.py walks a function in a straight line, so at
`id = found ? record.id : 0` it kept only the 0, and the stage update's play time store stayed unseen).

Each function that can hold a pointer into GameData is run as a data flow over its real branches: a register holds the
set of every value it can have there, each value `base + constant + sum(k * unknown)`. A pointer into GameData starts at
sub_82223348's answer (or a function that returns one), at an address made with lis / addi, or in an argument a caller
passed one in (followed through all direct calls). Where a value takes too many forms (a loop), it stays "GameData +
start + something" and matches any row length.

Kinds of a hit (address, field, kind):
  idx     GameData + row + unknown * the row's length
  loop    the same with a step the scan does not know (a loop over the rows)
  from-below  a loop that starts in GameData before the rows and climbs by a step the scan does not know
  fixed   a fixed address in a row: one character's row for everyone
  any     unknown pointer + row + unknown * the row's length, for the rows past 0x2400 (equip: only as GameData + 4120 +
          0x28): a save model reached through an object or an indirect call; another object's array can look the same
  block   a memory copy / clear whose range is known and touches the rows
A store of such a pointer into an object is reported as well.
Not seen: the one-byte rows through an unknown pointer, a pointer handed to a kernel import, a pointer kept in an object and used with an offset the function does not show, and an indirect call's answer
used at the equip rows off the model.

An indirect call with a pointer into GameData in an argument register is reported too (what it calls is unknown); most
are only left over from earlier code, which has to be looked at once.

usage: row_flow.py GENERATED_DIR [--json]
"""
import glob
import json
import os
import re
import sys
import time
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import char_widescan  # noqa: E402  (clobbers: which registers a call changes)

GS_GETTER, GS_ADDR, GS_SPAN, MODEL = 0x82223348, 0x82933588, 0x6000, 4120
REGIONS = [('equip', 0x28, 60), ('play', 0x2478, 4), ('cnt1', 0x24B8, 4), ('cnt2', 0x24F8, 4), ('menu', 0x2538, 15),
           ('init', 0x2628, 1), ('mastery', 0x2638, 200), ('qty', 0x32B8, 1), ('colour', 0x32C9, 1)]
ROWS = [(0x28, 0x28 + 16 * 60), (0x2478, 0x2638 + 16 * 200), (0x32B8, 0x32C8), (0x32C9, 0x32D9)]
COPY, MOVE, SET = 0x827567D0, 0x827574A0, 0x82756D30
HELPERS = 0x82756600, 0x827567D0  # the register save / restore helpers (a function's end jumps to one)
# (what makes a function worth a look on an unknown pointer: an offset in this range, an index times a row's length)
LOW, HIGH = 0x2478 - 200, 0x32D9 + MODEL
INDEX = re.compile(r',(?:15|50|60|200|2,0,29|3,0,28)$')
MOST = 8           # the values one register keeps apart
FUNC = re.compile(r'^DEFINE_REX_FUNC\((\w+)\)')
LOC = re.compile(r'^loc_([0-9A-F]+):')
INS = re.compile(r'^\s*// ([a-z][\w.+-]*)\s*(.*)$')
GOTO = re.compile(r'\bgoto loc_([0-9A-F]+);')
LOADS = {'lbz': 1, 'lhz': 2, 'lha': 2, 'lwz': 4, 'lwa': 4, 'ld': 8, 'lfs': 4, 'lfd': 8, 'lwbr': 4, 'lhbr': 2, 'lwar': 4,
         'ldar': 8, 'lv': 16, 'lvl': 16, 'lvr': 16}
STORES = {'stb': 1, 'sth': 2, 'stw': 4, 'std': 8, 'stfs': 4, 'stfd': 8, 'stwbr': 4, 'sthbr': 2, 'stwc': 4, 'stdc': 8,
          'stv': 16, 'stvl': 16, 'stvr': 16}
# {function address: (pointer arguments, length argument)}: memcpy, memmove, memset (harmonyrecomp_config_tu2.toml), and
# memcpy's own head for short copies, and the game's own copy and clear that align first
COPIES = {COPY: ((3, 4), 5), MOVE: ((3, 4), 5), SET: ((3,), 5), 0x82756C58: ((3, 4), 5),
          0x82656938: ((3, 4), 5), 0x82655B00: ((3,), 5)}


def mem_op(op):
    """(is a store, width, updates, indexed) of a load / store mnemonic, None of another."""
    o, upd, idx = op, False, False
    if o in LOADS or o in STORES:
        return o in STORES, (LOADS.get(o) or STORES.get(o)), False, False
    if o.endswith('x'):
        o, idx = o[:-1], True
    if o in ('stfiw',):
        return True, 4, False, True
    if o.endswith('u') and o[:-1] in LOADS or o.endswith('u') and o[:-1] in STORES:
        o, upd = o[:-1], True
    if o in LOADS:
        return False, LOADS[o], upd, idx
    if o in STORES:
        return True, STORES[o], upd, idx
    if o.endswith('128') or re.match(r'^(lv|stv)\w*$', o):
        return o.startswith('st'), 16, False, True
    return None


def parse(gen):
    """{function: [(address, op, args, [goto targets])]}; the codegen writes a jump table's targets as gotos too."""
    funcs = {}
    for path in sorted(glob.glob(os.path.join(gen, '*_recomp.*.cpp'))):
        lines, pc = None, 0
        with open(path, encoding='utf-8', errors='replace') as f:
            for line in f:
                c = line[:1]
                if c == '\t':
                    if lines is None:
                        continue
                    if line.startswith('\t// '):
                        m = INS.match(line)
                        if m:
                            lines.append((pc, m.group(1).rstrip('.'), m.group(2).strip(), []))
                            pc += 4
                    elif 'goto loc_' in line and lines:
                        lines[-1][3].extend(int(x, 16) for x in GOTO.findall(line))
                elif c == 'l':
                    m = LOC.match(line)
                    if m:
                        pc = int(m.group(1), 16)
                elif c == 'D':
                    m = FUNC.match(line)
                    if m:
                        lines = funcs.setdefault(m.group(1), [])
                        pc = int(m.group(1)[4:], 16) if m.group(1).startswith('sub_') else 0
    return funcs


# a value: (tuple of sorted (symbol, factor), constant). 'GS' the GameData, 'SP' the stack, 'L' a loop's unknown step.
def make(syms, c):
    c &= 0xFFFFFFFF
    if c >= 0x80000000 and 'GS' in syms:
        c -= 1 << 32
    if 'GS' not in syms and 'SP' not in syms:
        s = c
        if GS_ADDR <= s < GS_ADDR + GS_SPAN:
            syms, c = dict(syms, GS=1), s - GS_ADDR
        elif c >= 0x80000000:
            c -= 1 << 32
    return tuple(sorted(syms.items())), c


def plus(a, b, neg=False):
    s = dict(a[0])
    for k, v in b[0]:
        if k == 'L':
            s[k] = 1
            continue
        n = s.get(k, 0) + (-v if neg else v)
        if n:
            s[k] = n
        else:
            s.pop(k, None)
    if s.get('GS', 1) != 1 or s.get('SP', 1) != 1 or ('GS' in s and 'SP' in s):
        return None
    if len(s) > 6:
        if 'GS' not in s:
            return None
        s = {'GS': 1, 'L': 1}
    # (an address made in halves: 0x8293_0000 + 0x3588 becomes GameData once whole)
    base = GS_ADDR if 'GS' in s and not any(k == 'GS' for k, _ in a[0] + b[0]) else 0
    return make(s, a[1] + (-b[1] if neg else b[1]) + base)


def times(a, k):
    if any(s in ('GS', 'SP') for s, _ in a[0]) and k != 1:
        return None
    if k == 0:
        return (), 0
    s = {x: (1 if x == 'L' else v * k) for x, v in a[0]}
    if any(abs(v) > 1 << 20 for v in s.values()):
        return None
    return make(s, a[1] * k)


def narrow(vals, name):
    """At most MOST values: forms that differ in the constant alone become one with an unknown step; the rest one symbol."""
    vals = frozenset(vals)
    if len(vals) <= MOST:
        return vals
    by = defaultdict(list)
    for s, c in vals:
        by[tuple(x for x in s if x[0] != 'L')].append((s, c))
    out = set()
    for s, vs in by.items():
        out.add(vs[0] if len(vs) == 1 else (tuple(sorted(s + (('L', 1),))), min(c for _, c in vs)))
    if len(out) > MOST:
        gs = {v for v in out if any(k == 'GS' for k, _ in v[0])}
        out = set(gs) if len(gs) < MOST else {(tuple(sorted({'GS': 1, 'L': 1}.items())), min(c for _, c in gs))}
        out.add((((name, 1),), 0))
    return frozenset(out)


def pointer(v):
    return any(k == 'GS' for k, _ in v[0])


def classify(v, w):
    """[(field, kind)] of the rows an access at value v touches."""
    syms, c = dict(v[0]), v[1]
    if 'SP' in syms:
        return []
    if syms.pop('GS', 0):
        off = c - MODEL
        if not syms:
            return [(n, 'fixed') for n, st, sz in REGIONS if st <= off < st + 16 * sz or st < off + w <= st + 16 * sz]
        out = []
        for n, st, sz in REGIONS:
            # (an index of any value: what was taken off it in the loop is in the constant too)
            low = 64 if 'L' in syms and any(k != 'L' and abs(f) == sz for k, f in syms.items()) else 1
            if st - low * sz <= off < st + 16 * sz:
                if any(k != 'L' and abs(f) == sz for k, f in syms.items()):
                    out.append((n, 'idx'))
                elif 'L' in syms or (any(abs(f) == 1 for f in syms.values()) and w > 1):
                    out.append((n, 'loop'))
        if set(syms) == {'L'} and -MODEL <= off < ROWS[-1][1] and not out:
            out.append(('rows', 'from-below'))
        return out
    out = []
    ones = [k for k, f in syms.items() if f == 1 and k != 'L']
    if not ones or len(syms) < 2:
        return []
    for n, st, sz in REGIONS:
        if sz == 1 or not any(abs(f) == sz for k, f in syms.items() if k != 'L'):
            continue
        for off in ((c - MODEL,) if n == 'equip' else (c - MODEL, c)):
            if st - sz <= off < st + 16 * sz:
                out.append((n, 'any'))
                break
    return out


class Flow:
    def __init__(self, funcs):
        self.funcs = {int(n[4:], 16): l for n, l in funcs.items() if n.startswith('sub_')}
        self.entry = defaultdict(lambda: defaultdict(frozenset))  # function -> argument -> the pointers callers pass
        self.returns = {GS_GETTER: frozenset({((('GS', 1),), 0)})}
        self.callers = defaultdict(set)
        self.hits = {}
        self.gave_up = set()  # functions whose values did not settle: the scan may have missed something in them
        self.indirect = {}   # {address of an indirect call: {argument: a pointer into GameData it passes}}
        self.clobber = char_widescan.clobbers(
            {n: [(pc, op, args) for pc, op, args, _ in l] for n, l in funcs.items()})
        self.saved = {}      # stores of a pointer into GameData outside the stack: {address: value}
        for a, lines in self.funcs.items():
            for _, op, args, _ in lines:
                if op.startswith('b') and '0x' in args:
                    self.callers[int(args[args.index('0x'):], 16)].add(a)

    def run(self):
        todo = set(self.callers[GS_GETTER])
        hi = {(GS_ADDR >> 16) - 0x10000, (GS_ADDR + GS_SPAN + 0x8000 >> 16) - 0x10000, (GS_ADDR >> 16) + 1 - 0x10000}
        anys = re.compile(r'(?:^|,)(-?\d+)(?:\(|$)')
        lo, up = LOW, HIGH
        for a, lines in self.funcs.items():
            # (a row is reached with an index times its length: a function without one can't, on an unknown pointer)
            steps = any(op in ('mulli', 'rlwinm', 'slwi', 'rldicr') and INDEX.search(args) for _, op, args, _ in lines)
            for _, op, args, _ in lines:
                if op == 'lis' and int(args.split(',')[1]) in hi:
                    todo.add(a)
                    break
                # (an unknown pointer: only a function that names an offset in the rows' part of the model)
                m = anys.search(args) if steps and op[:1] in 'als' else None
                if m and (lo <= int(m.group(1)) < up or lo // 4 <= int(m.group(1)) <= up // 4 and op == 'addi'):
                    todo.add(a)
                    break
        self.count = 0
        done = defaultdict(int)
        while todo:
            a = todo.pop()
            if a not in self.funcs or a == GS_GETTER:
                continue
            done[a] += 1
            self.count += 1
            calls, ret = self.function(a)
            if a not in self.returns and ret or ret - self.returns.get(a, frozenset()):
                new = narrow(self.returns.get(a, frozenset()) | ret, 'R')
                if new != self.returns.get(a):
                    if done[a] < 12:
                        self.returns[a] = new
                        todo |= self.callers[a]
                    else:
                        self.gave_up.add(a)
            for t, regs in calls.items():
                for r, vals in regs.items():
                    have = self.entry[t][r]
                    new = narrow(have | vals, 'A' + r)
                    if new != have:
                        if done[t] < 12:
                            self.entry[t][r] = new
                            todo.add(t)
                        elif t in self.funcs:
                            self.gave_up.add(t)

    def function(self, fa):
        lines = self.funcs[fa]
        at = {pc: i for i, (pc, *_) in enumerate(lines)}
        lead = {0}
        for i, (pc, op, args, gotos) in enumerate(lines):
            if gotos or op in ('b', 'blr', 'bctr'):
                lead.add(i + 1)
                lead.update(at[g] for g in gotos if g in at)
        lead = sorted(x for x in lead if x < len(lines))
        end = {x: (lead[k + 1] if k + 1 < len(lead) else len(lines)) for k, x in enumerate(lead)}
        start = {}
        for i in range(3, 11):
            start[f'r{i}'] = frozenset({(((f'A{i}', 1),), 0)}) | self.entry[fa][f'r{i}']
        start['r1'] = frozenset({((('SP', 1),), 0)})
        states, visits = {0: start}, defaultdict(int)
        work, calls, rets, hits = [0], defaultdict(dict), set(), {}
        while work:
            b = min(work)
            work.remove(b)
            visits[b] += 1
            st = dict(states[b])
            outs = self.block(lines, b, end[b], st, calls, rets, hits, at)
            for o in outs:
                old = states.get(o)
                if old is None:
                    states[o] = dict(st)
                    work.append(o) if o not in work else None
                    continue
                changed = False
                for r, was in list(old.items()):
                    now = st.get(r)  # (None: unknown on this path, the other path's pointers stay possible)
                    if now is None or now is was or now <= was:
                        continue
                    new = narrow(was | now, f'p{o}{r}')
                    if new != old[r]:
                        if visits[o] > 24:
                            # (it grows round after round: each form with an unknown step, an index as well)
                            by = {}
                            for s, c in was | now:
                                s = tuple(sorted(dict(s, L=1).items()))
                                by[s] = min(c, by.get(s, c))
                            if visits[o] > 32 and not any(pointer(v) for v in was | now):
                                # (a count down has no lowest start: an index of any value)
                                by = {(('L', 1), (f'p{o}{r}', 1)): 0}
                            new = narrow(by.items(), f'p{o}{r}')
                            if new == old[r]:
                                continue
                            if visits[o] > 60:
                                self.gave_up.add(fa)
                                continue
                        old[r] = new
                        changed = True
                for r in st:
                    if r not in old:
                        old[r] = st[r]
                        changed = True
                if changed and o not in work:
                    work.append(o)
        self.hits[fa] = hits
        return calls, frozenset(rets)

    def block(self, lines, i, stop, st, calls, rets, hits, at):
        def get(r):
            v = st.get(r)
            return v if v is not None else frozenset({(((f'u{r}', 1),), 0)})

        def put(r, vals, pc):
            vals = {v for v in vals if v is not None}
            st[r] = narrow(vals, f'd{pc:X}') if vals else frozenset({(((f'd{pc:X}', 1),), 0)})

        def fresh(r, pc):
            st[r] = frozenset({(((f'd{pc:X}' if r != 'r3' else f'c{pc:X}', 1),), 0)})

        def both(x, y, neg=False):
            return {plus(p, q, neg) for p in x for q in y}

        def passed(pc):
            for n in range(3, 11):
                for v in st.get(f'r{n}', ()):
                    if pointer(v):
                        self.indirect.setdefault(pc, {})[f'r{n}'] = v

        def call(tgt, pc):
            if tgt in COPIES:
                return self.copy(tgt, pc, get, hits)
            for n in range(3, 11):
                ps = {(tuple((k if k in ('GS', 'L') else f'X{f}', f) for k, f in v[0]), v[1])
                      for v in st.get(f'r{n}', ()) if pointer(v)}
                ps = {(tuple(sorted(dict(s).items())), c) for s, c in ps}
                if ps:
                    calls[tgt].setdefault(f'r{n}', frozenset())
                    calls[tgt][f'r{n}'] |= ps

        for i in range(i, stop):
            pc, op, args, gotos = lines[i]
            a = [x.strip() for x in args.split(',')] if args else []
            m = mem_op(op) if op[:1] in 'ls' else None
            if m:
                store, w, upd, idx = m
                if idx:
                    if len(a) < 3:
                        continue
                    ea = both(get(a[1]) if a[1] != 'r0' else {((), 0)}, get(a[2]))
                    ra = a[1]
                else:
                    mm = re.match(r'(-?\d+)\((r\d+)\)', a[1])
                    if not mm:
                        continue
                    ra = mm.group(2)
                    ea = both(get(ra), {((), int(mm.group(1)))})
                ea.discard(None)
                for v in ea:
                    for h in classify(v, w):
                        hits.setdefault(pc, set()).add(h + (op,))
                slot = next(iter(ea)) if len(ea) == 1 else None
                slot = 'S%d' % slot[1] if slot and slot[0] == (('SP', 1),) else None
                if store:
                    if slot:
                        if a[0].startswith('r') and w in (4, 8):
                            st[slot] = get(a[0])
                        else:
                            st.pop(slot, None)
                    elif a[0].startswith('r'):
                        for v in get(a[0]):
                            if pointer(v) and v[1] < MODEL + 0x32D9:
                                self.saved[pc] = v
                elif a[0].startswith('r'):
                    if slot and slot in st and w in (4, 8):
                        st[a[0]] = st[slot]
                    else:
                        put(a[0], set(), pc)
                if upd:
                    put(ra, ea, pc)
                continue
            if op == 'bl' or op == 'bctrl' or op.endswith('lrl'):
                if op == 'bl':
                    t = int(a[0], 16)
                    if HELPERS[0] <= t < HELPERS[1]:
                        continue
                    call(t, pc)
                    ans, kept = self.returns.get(t), self.clobber.get(t)
                    if t in COPIES:
                        ans = st.get('r3')  # (they answer where they wrote)
                else:
                    ans, kept = None, None
                    passed(pc)
                for n in [0] + list(range(3, 13)):
                    if n == 3 or kept is None or f'r{n}' in kept:
                        fresh(f'r{n}', pc)
                if ans:
                    st['r3'] = ans
                continue
            if op == 'b' and not gotos and a and HELPERS[0] <= int(a[0], 16) < HELPERS[1]:
                rets.update(v for v in st.get('r3', ()) if pointer(v))  # (the function's own end)
                return []
            if op == 'b' and not gotos and a:
                call(int(a[0], 16), pc)
                rets.update(v for v in self.returns.get(int(a[0], 16), ()))
                return []
            if op.startswith('b'):
                if op == 'blr' or op.endswith('lr') and op not in ('mflr', 'mtlr'):
                    rets.update(v for v in st.get('r3', ()) if pointer(v))
                if op == 'bctr' and not gotos:
                    passed(pc)
                if op in ('blr', 'bctr', 'b'):
                    return [at[g] for g in gotos if g in at]
                if gotos:
                    return [at[g] for g in gotos if g in at] + ([i + 1] if i + 1 < len(lines) else [])
                t = int(a[-1], 16) if a and a[-1].startswith('0x') else 0
                if t in self.funcs:  # (a conditional jump into another function: a call that does not come back)
                    call(t, pc)
                    rets.update(self.returns.get(t, ()))
                continue
            if not a or not re.fullmatch(r'r\d+', a[0]) or op.startswith(('cmp', 'mt', 'dcb', 'tw', 'td')):
                continue
            rd = a[0]
            if op == 'li':
                st[rd] = frozenset({make({}, int(a[1], 0))})
            elif op == 'lis':
                st[rd] = frozenset({make({}, int(a[1], 0) << 16)})
            elif op in ('addi', 'addic', 'subi', 'addis'):
                v = int(a[2], 0) * (-1 if op == 'subi' else 1) << (16 if op == 'addis' else 0)
                put(rd, both(get(a[1]) if a[1] != 'r0' or op == 'addic' else {((), 0)}, {((), v)}), pc)
            elif op == 'ori':
                put(rd, {make({}, v[1] | int(a[2], 0)) if not v[0] else v if int(a[2], 0) == 0 else None
                         for v in get(a[1])}, pc)
            elif op in ('oris',):
                put(rd, {make({}, v[1] | int(a[2], 0) << 16) if not v[0] else None for v in get(a[1])}, pc)
            elif op in ('mr', 'extsw', 'extsh', 'extsb', 'clrldi'):
                # (a truncated index is still the index)
                st[rd] = get(a[1])
            elif op == 'clrlwi':
                st[rd] = get(a[1]) if int(a[2]) in (0, 16, 24) else frozenset({(((f'd{pc:X}', 1),), 0)})
            elif op == 'add':
                put(rd, both(get(a[1]), get(a[2])), pc)
            elif op in ('subf', 'subfc'):
                put(rd, both(get(a[2]), get(a[1]), True), pc)
            elif op == 'subfic':
                put(rd, both({((), int(a[2], 0))}, get(a[1]), True), pc)
            elif op == 'neg':
                put(rd, {times(v, -1) for v in get(a[1])}, pc)
            elif op == 'mulli':
                put(rd, {times(v, int(a[2], 0)) for v in get(a[1])}, pc)
            elif op in ('mullw', 'mulld'):
                x, y = get(a[1]), get(a[2])
                if all(not v[0] for v in x):
                    x, y = y, x
                put(rd, {times(p, q[1]) if not q[0] else None for p in x for q in y}, pc)
            elif op in ('slwi', 'sldi'):
                put(rd, {times(v, 1 << int(a[2])) for v in get(a[1])}, pc)
            elif op == 'rlwinm' and len(a) >= 5:
                sh, mb, me = int(a[2]), int(a[3]), int(a[4])
                if me == 31 - sh and mb <= me:            # a shift left (its top bits cut: an index narrowed first)
                    put(rd, {times(v, 1 << sh) for v in get(a[1])}, pc)
                elif sh == 0 and me == 31:
                    st[rd] = get(a[1]) if mb in (0, 16, 24) else frozenset({(((f'd{pc:X}', 1),), 0)})
                else:
                    put(rd, set(), pc)
            elif op in ('rldicr', 'rldic') and len(a) >= 4:
                sh = int(a[2])
                ok = int(a[3]) == 63 - sh if op == 'rldicr' else True
                put(rd, {times(v, 1 << sh) for v in get(a[1])} if ok else set(), pc)
            elif op == 'rldicl' and len(a) >= 4 and int(a[2]) == 0:
                st[rd] = get(a[1])
            elif op == 'or' and a[1] == a[2]:
                st[rd] = get(a[1])
            else:
                put(rd, set(), pc)
        return [stop] if stop < len(lines) else []

    def copy(self, tgt, pc, get, hits):
        ptrs, length = COPIES[tgt]
        for n in get(f'r{length}'):
            for p in ptrs:
                for v in get(f'r{p}'):
                    if not pointer(v):
                        continue
                    lo = v[1] - MODEL
                    hi = lo + (n[1] if not n[0] else 1)
                    if any(lo < e and hi > s for s, e in ROWS) or (len(v[0]) > 1 or n[0]) and lo < 0x32D9:
                        hits.setdefault(pc, set()).add(('rows', 'block', '%08X' % tgt))


def scan(gen):
    t = time.time()
    funcs = parse(gen)
    t1 = time.time()
    fl = Flow(funcs)
    t2 = time.time()
    fl.run()
    print('parse %.0f, prepare %.0f, flow %.0f s' % (t1 - t, t2 - t1, time.time() - t2), file=sys.stderr)
    return fl


def main():
    if '--json' in sys.argv:
        fl = scan(sys.argv[1])
        json.dump({'hits': {'sub_%08X' % fa: {'%08X' % pc: sorted({'%s/%s' % x[:2] for x in w}) for pc, w in h.items()}
                            for fa, h in fl.hits.items() if h},
                   'indirect': {'%08X' % pc: ' '.join('%s = GameData +%d' % (k, v[1]) for k, v in sorted(r.items()))
                                for pc, r in fl.indirect.items()},
                   'saved': {'%08X' % pc: 'GameData +%d' % v[1] for pc, v in fl.saved.items()},
                   'gave_up': ['sub_%08X' % a for a in sorted(fl.gave_up)], 'functions': len(fl.funcs)}, sys.stdout)
        return
    t = time.time()
    fl = scan(sys.argv[1])
    n = 0
    for fa in sorted(fl.hits):
        h = fl.hits[fa]
        if h:
            n += 1
            print('sub_%08X ' % fa + ' '.join('%08X:%s' % (pc, '+'.join(sorted({f'{x[0]}/{x[1]}' for x in h[pc]}))) for pc in sorted(h)))
    print('%d functions touch a row; %d functions, %d runs, %.0f s' % (n, len(fl.hits), fl.count, time.time() - t))
    print('gave up: %s' % (' '.join('%08X' % a for a in sorted(fl.gave_up)) or 'none'))
    if '--saved' in sys.argv:
        for pc, v in sorted(fl.saved.items()):
            print('saved %08X %s' % (pc, v))
        for pc, v in sorted(fl.indirect.items()):
            print('indirect %08X %s' % (pc, v))


if __name__ == '__main__':
    main()
