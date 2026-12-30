"""Coverage scan for T-recomp-fork-chars-unlimited-re (OPENHOD_UUID_CONTENT.md §4b): every function of the generated
recomp tree that keeps, bounds, truncates or indexes by the character id or the character table position.

A per-function linear tracker over the PPC disassembly comments (same model as char_rowscan.py: each register is
base + const + sum(k * sym), plus a taint set that survives non-linear ops). Not proof: registers carry over branch
joins, so a site can be a false positive, and values that pass through memory other than the stack and the fields
listed below are not followed.

Sources (taint tags):
  ID    lbz GameData+0xFC1                      POS   lbz GameData+0xFC0
  RID   lwz record+0 (records off [0x8291D968]+4, stride 808)
  LPOS  r3 after bl 8245C6E8 (id -> position)   VID   r3 after a virtual call through slot 143/144 (+572/+576)
  PID   lwz player+2328 (vt 144's id)           PPOS  load of player+2348 (position)
  LST   load of party module list entry +0 ([0x8291D968]+0x1C, 12-byte entries)
  LID   load of a lobby member entry's +1 (the member's character id, u8)
  GDF   load of a GameData field another function stored a tagged value into (one level)
  RET   r3 after a call to a function that returns a tagged r3 (one level)
  ARG   an argument register a caller passed a tagged value in (one level; categories prefixed arg_)

Categories (one TSV row per function and category):
  id_read id_write pos_read pos_write gd_word   GameData+0xFC1 / +0xFC0 (gd_word: a 2/4-byte access covering them)
  rows          a load/store into one of the 9 per-character save rows (char_rowscan.py's regions)
  bound         a tagged value compared with 15..32, 255 or 256 and branched on order (blt/bgt/...)
  eq_const      the same compare branched on equality (beq/bne): e.g. `id == 16` (Axe Armor) tests
  trunc         a tagged value truncated to a byte or halfword (clrlwi 24/16, rlwinm ..,24,31, extsb/extsh)
  nstore        a tagged value stored with stb/sth (stack included, marked sp)
  wstore        a tagged value stored with stw/std off a non-stack base
  ctable        a load/store indexed by a tagged value off a constant address (bytetable when 1 byte wide)
  idx           a load/store indexed by a tagged value off a non-constant, non-GameData base
  gd60          a load of GameData+60 (record count - 1)
  mask          a load of the table's id mask (table +0x10)
  table         a load of the table global [0x8291D968]
  rec_id        a load of a record's +0 word
  lookup        a call to 8245C6E8
  vcall_id      a virtual call through slot 143/144 (+572/+576)
  pl2328 pl2348 a load/store at displacement 2328 / 2348 (player id / position; base type not checked)
  lobby_id      a load/store of a lobby member entry's +1 byte (members at lobby +284, 40 bytes; or 824021F8's answer)
  plist         a load of the table's party list (+0x1C/+0x20) or of an entry's +0 off it
  getter        the function returns a tagged r3
  bound_row     a value compared with 15..17 and branched on order, whose symbol also indexes a save row in this
                function (tagged or not: an id that came in as an argument; sites only, the guard checks each address)
  rows_doc      §4a.5's hand-checked list of 45 row functions (always listed)
  manual        a site found by hand (MANUAL below: the note says what it does)
  arg_*         a sink above reached only through an argument a caller passed a tagged value in
The `ported` column is y when src/ has a whole-function port of it (check_port_redirects.py's macro list).

Usage: py -3 -I char_widescan.py GENERATED_DIR OUT_TSV [SRC_DIR]
"""
import glob
import os
import re
import sys
from collections import defaultdict
from itertools import count

GS_GETTER = 0x82223348
GS_ADDR = 0x82933588
GS_SPAN = 0x6000
TABLE_GLOBAL = 0x8291D968
LOOKUP = 0x8245C6E8
VSLOTS = {572: 143, 576: 144}
REC = 808

REGIONS = [
    ('equip', 0x28, 60, 16), ('cnt2478', 0x2478, 4, 16), ('cnt24B8', 0x24B8, 4, 16), ('cnt24F8', 0x24F8, 4, 16),
    ('menu2538', 0x2538, 15, 16), ('init2628', 0x2628, 1, 16), ('mast2638', 0x2638, 200, 16),
    ('qty32B8', 0x32B8, 1, 16), ('col32C9', 0x32C9, 1, 16),
]
SINGLE = {0x32C8: 'sel32C8'}

FUNC = re.compile(r'^DEFINE_REX_FUNC\((\w+)\)')
LOC = re.compile(r'^loc_([0-9A-F]+):')
INS = re.compile(r'^\s*// ([a-z][\w.+-]*)\s*(.*)$')
LOADS = re.compile(r'^(lbz|lhz|lha|lwz|lwa|ld|lfs|lfd|lwbrx|lhbrx)(u?)(x?)$')
STORES = re.compile(r'^(stb|sth|stw|std|stfs|stfd|stwbrx|sthbrx)(u?)(x?)$')
WIDTH = {'lbz': 1, 'lhz': 2, 'lha': 2, 'lwz': 4, 'lwa': 4, 'ld': 8, 'lfs': 4, 'lfd': 8, 'lwbrx': 4, 'lhbrx': 2,
         'stb': 1, 'sth': 2, 'stw': 4, 'std': 8, 'stfs': 4, 'stfd': 8, 'stwbrx': 4, 'sthbrx': 2}
HOOK = re.compile(r"\b(?:REX_HOOK_RAW|PORT_FUNC|HUB_PORT_FUNC|COPY_PORT|CAI_PORT_FUNC)\(sub_([0-9A-Fa-f]{8})\)")
SOURCE_TAGS = {'ID', 'POS', 'RID', 'LPOS', 'VID', 'PID', 'PPOS', 'LST', 'GDF', 'RET', 'LID'}
MEMBER_GET = 0x824021F8
BOUNDS = set(range(15, 33)) | {255, 256}
# §4a.5's 45 row functions (hand-checked from char_rowscan.py's raw output; the tracker here finds 37 of them, the
# rest use the model as an argument at fixed offsets or a folded form): always listed, category rows_doc.
ROWS_DOC = '''8245D008 82224608 822244B0 82224948 82224A50 82224AE8 82224C80 82224DD0 82224F48 826B5DC8 823E5950 823E60C8
823E6340 823E8F50 823EA968 823EAC40 823EB128 823EB2E0 823EB730 823ED0A0 823EE0E0 823EE6E0 823EF520 823EF5D0 823F36F8
823F3E70 823F4090 823F48E8 824334F8 82439678 82411668 82411980 824132B0 82420700 82459E30 8245A400 8245B100 8245D178
8245D9A0 82476DE0 82477840 82477D00 82478148 82478540 82479490'''.split()
# Sites found by hand (T-recomp-fork-chars-unlimited-re, 2026-12-14) that the tracker can't see: a value through a
# branch join, a structure field read in another function, a data table. Category manual.
MANUAL = {
    0x825A45A8: 'stores GD+0xFC1 (0 -> 1) as u8 at obj+156 (branch join)',
    0x825A4D58: 'reads obj+156 (u8 id) -> 8245C6E8 -> 8245CDD8 art kind 3',
    0x825A4ED0: 'reads obj+156 (u8 id) -> 8245C6E8 -> 8245CDD8 art kind 3',
    0x825A9C00: 'member card: id arg clrlwi 24 -> obj+121 (u8); reads +121 -> lookup -> art kind 5',
    0x825A9F38: 'member card: obj+121 (u8 id) -> lookup -> record +660',
    0x825ABB20: 'member card: obj+121 != 0 test',
    0x825ABBE0: 'member card: obj+121 != 0 test',
    0x8247D850: 'lobby member +1 (u8) -> 825A9C00 r7 (the member card)',
    0x8242B1A0: 'leaderboard rows (this+224, 64 B each, 10): row +52 u8 id -> lookup',
    0x82431770: 'leaderboard row struct +54 u8 id -> lookup (8242FC30 clears it)',
    0x8242BAE0: 'leaderboard rows: clears row +52 (u8 id)',
    0x8246E108: 'data record (8246D8E8 key 150 off [0x8291D970]+4) +80 + (id-1)*4: 16 per-character columns; id-1<16',
    0x8246CA28: 'same data record: (id-1)*4 + 80 column, id-1<16 (called by 8246E108, 8246FC70)',
    0x8244FBC0: '9x9 table 0x821C9FB8 indexed by two ids 1..9 (else 8)',
    0x8244FD40: '9x9 table 0x821C9FB8 indexed by player+2328 of two players, 1..9 (else 8)',
    0x8247F938: 'replay start: id = u8 [[0x8291D9C0]+36]+1624; saves +0xFC0/+0xFC1 as u8 into task+21/+22',
    0x8247F750: 'restores +0xFC1/+0xFC0 from task+22/+21 (u8)',
    0x824022D0: 'sub-op 2 receive: u32 id compared (cmplw) with member+1 u8, then stb member+1',
    0x824023A8: 'sub-op 4 receive: id arg clrlwi 24, member+1 compare (colour pick)',
    0x82401F10: 'sub-op 0/1/4 receive: stb member+1',
    0x8247CB18: 'type-5 receiver: packet +2 (u8 sub-ops 0,1,4; u32 BE sub-op 2) -> 82401F10/824023A8/824022D0',
    0x8247D6C8: 'sub-op 0 send: GD+0xFC1 -> member+1 (u8) -> packet +2 (u8)',
    0x8240FDA8: 'sub-op 4 send: GD+0xFC1 -> packet +2 (u8)',
    0x82410AF8: 'sub-op 4 send: GD+0xFC1 -> packet +2 (u8)',
    0x824135C0: 'sub-op 2 send: record[select+312]+0 -> packet +2..5 (u32 BE)',
    0x82400140: 'lobby member +1 (u8) -> lookup -> widget +88 (u32 position)',
}
_fresh = count()


def fresh():
    return {f'v{next(_fresh)}': 1}, 0


def add(a, b):
    if a is None or b is None:
        return None
    s = dict(a[0])
    for k, v in b[0].items():
        s[k] = s.get(k, 0) + v
        if s[k] == 0:
            del s[k]
    return norm((s, a[1] + b[1]))


def scale(a, k):
    if a is None:
        return None
    return {s: v * k for s, v in a[0].items()}, a[1] * k


def const(c):
    return norm(({}, c))


def norm(e):
    """A constant inside GameData becomes GS + offset."""
    if e is not None and not e[0] and GS_ADDR <= (e[1] & 0xFFFFFFFF) < GS_ADDR + GS_SPAN:
        return {'GS': 1}, (e[1] & 0xFFFFFFFF) - GS_ADDR
    return e


def parse(gen):
    """{func: [(addr, op, args)]} from the generated tree."""
    funcs = {}
    for path in sorted(glob.glob(os.path.join(gen, 'harmonyrecomp_recomp.*.cpp'))):
        name, lines, pc = None, None, 0
        with open(path, encoding='utf-8', errors='replace') as f:
            for line in f:
                m = FUNC.match(line)
                if m:
                    name = m.group(1)
                    lines = funcs.setdefault(name, [])
                    try:
                        pc = int(name[4:], 16)
                    except ValueError:
                        pc = 0
                    continue
                m = LOC.match(line)
                if m:
                    pc = int(m.group(1), 16)
                    continue
                m = INS.match(line)
                if m and name:
                    lines.append((pc, m.group(1).rstrip('.'), m.group(2).strip()))
                    pc += 4
    return funcs


def clobbers(funcs):
    """{func address: the volatile registers (r0, r3-r12) a call to it can change}: its own writes and its callees'. The
    game's compiler keeps values in volatile registers over a call to a function that leaves them alone (823CA6D8 and
    823E5050 keep the character id in r7 over 823C8BE8). An indirect call or an unknown callee changes all of them."""
    every = frozenset(['r0'] + [f'r{i}' for i in range(3, 13)])
    own, callees = {}, {}
    for name, lines in funcs.items():
        if not name.startswith('sub_'):
            continue
        me = int(name[4:], 16)
        w, c = set(), set()
        for _, op, args in lines:
            a = [x.strip() for x in args.split(',')] if args else []
            if op in ('bctrl', 'bctr', 'blrl'):
                w |= every
            elif op.startswith('b'):
                if a and re.fullmatch(r'0x[0-9a-f]+', a[-1]):
                    tgt = int(a[-1], 16)
                    if op.endswith('l') or (f'sub_{tgt:08X}' in funcs and tgt != me):
                        c.add(tgt)
            elif a and re.fullmatch(r'r\d+', a[0]) and not op.startswith(('cmp', 'st', 'mt')):
                w.add(a[0])
            if LOADS.match(op) or STORES.match(op):
                mm = re.search(r'\((r\d+)\)', args)
                if 'u' in op[-2:]:
                    w.add(mm.group(1) if mm else a[1])
        own[me], callees[me] = w & every, c
    out = dict(own)
    while True:
        changed = False
        for f, cs in callees.items():
            n = out[f].union(*(out.get(t, every) for t in cs)) if cs else out[f]
            if n != out[f]:
                out[f], changed = n, True
        if not changed:
            return out


def row_regions(cm, idx):
    out = []
    ks = set(abs(v) for v in idx.values())
    if not idx:
        for name, st, stride, n in REGIONS:
            if st <= cm < st + stride * n:
                out.append(name)
        if cm in SINGLE:
            out.append(SINGLE[cm])
        return out
    for name, st, stride, n in REGIONS:
        if stride in ks and st - stride <= cm < st + stride * n:
            out.append(name)
    return out


class Ctx:
    def __init__(self, gdf_fields, getters, arg_taint, clobber):
        self.clobber = clobber            # {func address: volatile registers a call to it changes}
        self.gdf_fields = gdf_fields      # {GS offset: width} that received a tagged value somewhere
        self.getters = getters            # {func address: tags} returning a tagged r3
        self.arg_taint = arg_taint        # {func name: {reg: tags}}


def scan(name, lines, ctx, hits, gd_stores, ret_tags, calls_out, funcnames):
    """One linear pass. hits[(name, cat)] gets details."""
    regs = {f'r{i}': ({f'A{i}': 1}, 0) for i in range(3, 11)}
    regs['r1'] = ({'SP': 1}, 0)
    taint = defaultdict(frozenset)
    for r, tags in ctx.arg_taint.get(name, {}).items():
        taint[r] = frozenset(tags | {'ARG'})
    vslot = {}
    stack = {}
    ctr = None
    row_syms = set()    # symbols that index a save row here
    row_bounds = []     # (pc, detail, symbols) of the compares with 15..17 branched on order

    def hit(cat, addr, detail, tags=None):
        if tags is not None and 'ARG' in tags and not (tags & SOURCE_TAGS):
            cat = 'arg_' + cat
        hits[(name, cat)].add(f'{addr:08X}:{detail}')

    def setr(rd, e, t=frozenset()):
        regs[rd] = e
        taint[rd] = t
        vslot.pop(rd, None)

    def ea_of(m, a):
        if m.group(3):
            base = regs.get(a[1]) if a[1] != 'r0' else const(0)
            return add(base, regs.get(a[2])), taint[a[1]] | taint[a[2]], a[1]
        mm = re.match(r'(-?\d+)\((r\d+)\)', a[1])
        d, ra = int(mm.group(1)), mm.group(2)
        return (add(regs.get(ra), const(d)) if ra != 'r0' else const(d)), taint[ra] if ra != 'r0' else frozenset(), ra

    def addr_kind(addr, op, pc, idx_tags, is_store, val_tags):
        """Classifies a memory address; returns (tags of the loaded value)."""
        w = WIDTH.get(op[:-1] if op.endswith(('u', 'x')) and op[:-1] in WIDTH else op, 4)
        for suffix in ('ux', 'x', 'u'):
            if op.endswith(suffix) and op[:-len(suffix)] in WIDTH:
                w = WIDTH[op[:-len(suffix)]]
                break
        new = frozenset()
        if addr is None:
            if idx_tags & (SOURCE_TAGS | {'ARG'}):
                hit('idx', pc, f'{op} tagged-index unknown-base', idx_tags)
            return new
        syms, c = addr
        tagsyms = {s: v for s, v in syms.items() if s in SOURCE_TAGS}
        others = {s: v for s, v in syms.items() if s not in tagsyms}
        # GameData
        if others.get('GS') == 1 and not any(k in ('TBL', 'RECB', 'PLB', 'SP') for k in others):
            plain = len(others) == 1
            if not tagsyms and plain:
                if c == 0xFC1 and w == 1:
                    hit('id_write' if is_store else 'id_read', pc, op)
                    if not is_store:
                        new = frozenset({'ID'})
                elif c == 0xFC0 and w == 1:
                    hit('pos_write' if is_store else 'pos_read', pc, op)
                    if not is_store:
                        new = frozenset({'POS'})
                elif w > 1 and c <= 0xFC1 and c + w > 0xFC0:
                    hit('gd_word', pc, f'{op} +{c:#x}')
                elif c == 60:
                    hit('gd60', pc, f'{op} +60')
                elif not is_store and c in ctx.gdf_fields:
                    hit('gdf', pc, f'{op} GS+{c:#x}')
                    new = frozenset({'GDF'})
            for r in row_regions(c - 4120, {k: v for k, v in tagsyms.items()} or
                                 {s: v for s, v in others.items() if s != 'GS'}):
                hit('rows', pc, f'{op} {r}' + (' idx' if tagsyms else ''))
                stride = {name: n for name, _, n, _ in REGIONS}.get(r)
                row_syms.update(s for s, v in syms.items() if s != 'GS' and abs(v) == stride)
            if tagsyms and not row_regions(c - 4120, tagsyms) and plain:
                hit('idx', pc, f'{op} GS+{c:#x} k={list(tagsyms.values())}', idx_tags)
            return new
        # arguments as the model or GameData (char_rowscan.py's rule)
        # (indexed by a tagged value only: fixed offsets off an argument are any structure's fields)
        for b, v in others.items():
            idx = {k: x for k, x in syms.items() if k != b}
            if v == 1 and b.startswith('A') and idx and not any(
                    k in ('GS', 'SP') or (k.startswith('A') and abs(x) == 1) for k, x in idx.items()):
                for off in (c, c - 4120):
                    for r in row_regions(off, idx):
                        hit('rows', pc, f'{op} {r} off {b}')
                        stride = {name: n for name, _, n, _ in REGIONS}.get(r)
                        row_syms.update(s for s, x in idx.items() if abs(x) == stride)
        if not others and not tagsyms:
            cc = c & 0xFFFFFFFF
            if cc == TABLE_GLOBAL and not is_store:
                hit('table', pc, op)
                return frozenset({'_TBL'})
            return new
        if others == {'TBL': 1} and not tagsyms:
            if c == 16 and not is_store:
                hit('mask', pc, f'{op} +0x10')
            if c in (28, 32) and not is_store:
                hit('plist', pc, f'{op} +{c:#x}')
                return frozenset({'_PLB'})
            if c == 4 and not is_store:
                return frozenset({'_RECB'})
            return new
        if others in ({'LMEM': 1}, {'LMB': 1}) and not tagsyms and (c == 1 or (others == {'LMB': 1} and c % 40 == 1)):
            hit('lobby_id', pc, f'{op} member+1 w{w}')
            if not is_store:
                return frozenset({'LID'})
            return new
        if c == 284 and w == 4 and not is_store and not tagsyms and len(others) == 1:
            new = frozenset({'_LMB'})
        if others == {'RECB': 1} and c % REC == 0 and w == 4 and not is_store:
            hit('rec_id', pc, f'{op} rec+0')
            return frozenset({'RID'})
        if others == {'PLB': 1} and c % 12 == 0 and not is_store:
            hit('plist', pc, f'{op} entry+0 w{w}')
            return frozenset({'LST'})
        if c == 2328 and len(others) == 1 and not tagsyms:
            hit('pl2328', pc, f'{op} w{w}')
            if not is_store:
                new = frozenset({'PID'})
        if c == 2348 and len(others) == 1 and not tagsyms:
            hit('pl2348', pc, f'{op} w{w}')
            if not is_store:
                new = frozenset({'PPOS'})
        if tagsyms or idx_tags & (SOURCE_TAGS | {'ARG'}):
            k = list(tagsyms.values())
            if not others:
                hit('bytetable' if w == 1 else 'ctable', pc, f'{op} {c & 0xFFFFFFFF:#010x} k={k}', idx_tags)
            elif 'SP' not in others:
                hit('idx', pc, f'{op} +{c:#x} k={k}', idx_tags)
        return new

    def tagged(r):
        return bool(taint[r] & (SOURCE_TAGS | {'ARG'}))

    def do_call(tgt, pc):
        nonlocal ctr
        calls_out.append((tgt, {f'r{i}': taint[f'r{i}'] for i in range(3, 11) if tagged(f'r{i}')}))
        kept = ctx.clobber.get(tgt)
        for i in [0] + list(range(3, 13)):
            if i == 3 or kept is None or f'r{i}' in kept:
                setr(f'r{i}', fresh())
        if tgt == GS_GETTER:
            setr('r3', ({'GS': 1}, 0))
        elif tgt == LOOKUP:
            hit('lookup', pc, 'bl')
            setr('r3', ({'LPOS': 1}, 0), frozenset({'LPOS'}))
        elif tgt == MEMBER_GET:
            setr('r3', ({'LMEM': 1}, 0))
        elif tgt in ctx.getters:
            setr('r3', ({'RET': 1}, 0), frozenset({'RET'}))

    pending = []  # compares waiting for their branch: beq/bne = an equality test, else a bound

    def settle(eq):
        for ppc, d, tg in pending:
            hit('eq_const' if eq else 'bound', ppc, d, tg)
        pending.clear()
        if not eq:
            row_bounds.extend(pending_rows)
        pending_rows.clear()

    pending_rows = []
    for pc, op, args in lines:
        a = [x.strip() for x in args.split(',')] if args else []
        if (pending or pending_rows) and op.startswith('b') and op not in ('b', 'bl', 'bctrl', 'bctr', 'blr', 'bdnz', 'bdz'):
            settle(op.startswith(('beq', 'bne')))
        try:
            if op in ('bl', 'bctrl') or (op.startswith('b') and op.endswith('l') and op != 'bl'):
                if op == 'bl':
                    tgt = int(a[0], 16)
                    if 0x82756600 <= tgt < 0x82756C00:
                        continue
                    do_call(tgt, pc)
                elif op == 'bctrl':
                    calls_out.append((None, {}))
                    for i in range(3, 13):
                        setr(f'r{i}', fresh())
                    setr('r0', fresh())
                    if ctr in VSLOTS:
                        hit('vcall_id', pc, f'slot {VSLOTS[ctr]}')
                        setr('r3', ({'VID': 1}, 0), frozenset({'VID'}))
                continue
            if op == 'b' and a:
                tgt = int(a[0], 16)
                if f'sub_{tgt:08X}' in funcnames and f'sub_{tgt:08X}' != name:
                    calls_out.append((tgt, {f'r{i}': taint[f'r{i}'] for i in range(3, 11) if tagged(f'r{i}')}))
                    if tagged('r3'):
                        ret_tags.add(frozenset(taint['r3']))
                continue
            if op in ('blr',) or (op.startswith('b') and op.endswith('lr') and op not in ('mflr', 'mtlr')):
                if tagged('r3'):
                    ret_tags.add(frozenset(taint['r3']))
                continue
            if op == 'mtctr':
                ctr = vslot.get(a[0])
                continue
            m = LOADS.match(op)
            if m:
                rd = a[0]
                addr, itags, ra = ea_of(m, a)
                newt = addr_kind(addr, op, pc, itags, False, None)
                if m.group(2) and not m.group(3):
                    regs[ra] = addr
                if rd.startswith('r'):
                    if addr is not None and addr[0] == {'SP': 1} and addr[1] in stack:
                        e, t = stack[addr[1]]
                        if op == 'lbz' and t & SOURCE_TAGS:
                            pass
                        setr(rd, e, t)
                    elif '_TBL' in newt:
                        setr(rd, ({'TBL': 1}, 0))
                    elif '_RECB' in newt:
                        setr(rd, ({'RECB': 1}, 0))
                    elif '_PLB' in newt:
                        setr(rd, ({'PLB': 1}, 0))
                    elif '_LMB' in newt:
                        setr(rd, ({'LMB': 1}, 0))
                    elif newt:
                        tag = next(iter(newt))
                        setr(rd, ({tag: 1}, 0), newt)
                    else:
                        setr(rd, fresh())
                        if addr is not None and m.group(1) == 'lwz' and not m.group(3):
                            mm = re.match(r'(-?\d+)\(', a[1])
                            if mm and int(mm.group(1)) in VSLOTS:
                                vslot[rd] = int(mm.group(1))
                continue
            m = STORES.match(op)
            if m:
                rs = a[0]
                addr, itags, ra = ea_of(m, a)
                if m.group(2) and not m.group(3):
                    regs[ra] = addr
                addr_kind(addr, op, pc, itags, True, None)
                w = WIDTH.get(m.group(1), 4)
                if rs.startswith('r') and tagged(rs):
                    vt = taint[rs]
                    onstack = addr is not None and addr[0] == {'SP': 1}
                    if onstack:
                        stack[addr[1]] = (regs.get(rs), vt)
                    where = 'sp' if onstack else (
                        'GS+%#x' % addr[1] if addr is not None and addr[0] == {'GS': 1} else
                        ('%s+%#x' % ('+'.join(k for k in addr[0] if not k.startswith('v')) or 'ptr', addr[1])
                         if addr is not None else '?'))
                    tg = '/'.join(sorted(vt))
                    if w <= 2:
                        hit('nstore', pc, f'{op} {where} [{tg}]', vt)
                    elif not onstack:
                        hit('wstore', pc, f'{op} {where} [{tg}]', vt)
                    if addr is not None and addr[0] == {'GS': 1} and vt & SOURCE_TAGS:
                        gd_stores[addr[1]] = w
                elif addr is not None and addr[0] == {'SP': 1}:
                    stack.pop(addr[1], None)
                continue
            if op in ('cmplwi', 'cmpwi', 'cmpldi', 'cmpdi'):
                ra, n = (a[1], a[2]) if len(a) == 3 else (a[0], a[1])
                if tagged(ra) and int(n, 0) in BOUNDS:
                    pending.append((pc, f'{op} {n} [{"/".join(sorted(taint[ra]))}]', taint[ra]))
                if regs.get(ra) and int(n, 0) in (15, 16, 17):
                    pending_rows.append((pc, f'{op} {n}', frozenset(regs[ra][0])))
                continue
            if op in ('cmplw', 'cmpw'):
                ra, rb = (a[1], a[2]) if len(a) == 3 else (a[0], a[1])
                for x, y in ((ra, rb), (rb, ra)):
                    e = regs.get(y)
                    if tagged(x) and e is not None and not e[0] and e[1] in BOUNDS:
                        pending.append((pc, f'{op} reg={e[1]} [{"/".join(sorted(taint[x]))}]', taint[x]))
                continue
            if not a or not a[0].startswith('r'):
                continue
            rd = a[0]
            srcs = [x for x in a[1:] if re.fullmatch(r'r\d+', x)]
            t = frozenset().union(*(taint[x] for x in srcs)) if srcs else frozenset()
            if op == 'li':
                setr(rd, const(int(a[1], 0)))
            elif op == 'lis':
                setr(rd, const((int(a[1], 0) << 16) & 0xFFFFFFFF))
            elif op in ('addi', 'addic', 'subi'):
                v = int(a[2], 0) * (-1 if op == 'subi' else 1)
                setr(rd, add(regs.get(a[1]), const(v)) if a[1] != 'r0' else const(v), t)
            elif op == 'addis':
                v = int(a[2], 0) << 16
                setr(rd, add(regs.get(a[1]), const(v)) if a[1] != 'r0' else const(v), t)
            elif op == 'ori' and regs.get(a[1]) is not None and not regs[a[1]][0]:
                setr(rd, const(regs[a[1]][1] | int(a[2], 0)), t)
            elif op == 'mr':
                e = regs.get(a[1])
                setr(rd, e, t)
                if a[1] in vslot:
                    vslot[rd] = vslot[a[1]]
            elif op == 'add':
                setr(rd, add(regs.get(a[1]), regs.get(a[2])), t)
            elif op == 'subf':
                setr(rd, add(regs.get(a[2]), scale(regs.get(a[1]), -1)), t)
            elif op == 'neg':
                setr(rd, scale(regs.get(a[1]), -1), t)
            elif op == 'mulli':
                setr(rd, scale(regs.get(a[1]), int(a[2], 0)), t)
            elif op in ('extsb', 'extsh'):
                if tagged(a[1]):
                    hit('trunc', pc, f'{op} [{"/".join(sorted(taint[a[1]]))}]', taint[a[1]])
                setr(rd, regs.get(a[1]), t)
            elif op in ('extsw', 'clrldi'):
                setr(rd, regs.get(a[1]), t)
            elif op == 'clrlwi':
                n = int(a[2])
                if tagged(a[1]) and n >= 16:
                    hit('trunc', pc, f'clrlwi {n} [{"/".join(sorted(taint[a[1]]))}]', taint[a[1]])
                setr(rd, regs.get(a[1]) if n == 0 else
                     (regs.get(a[1]) if regs.get(a[1]) and len(regs[a[1]][0]) <= 1 else fresh()), t)
            elif op in ('rlwinm', 'rldicr', 'rldicl', 'slwi', 'srwi', 'rotlwi'):
                src = regs.get(a[1])
                if op == 'slwi':
                    setr(rd, scale(src, 1 << int(a[2])), t)
                    continue
                if op in ('srwi', 'rotlwi'):
                    setr(rd, fresh(), t)
                    continue
                sh, mb, me = (int(x) for x in a[2:5]) if len(a) >= 5 else (None, None, None)
                if op == 'rlwinm' and tagged(a[1]) and sh == 0 and me == 31 and mb >= 16:
                    hit('trunc', pc, f'rlwinm 0,{mb},31 [{"/".join(sorted(taint[a[1]]))}]', taint[a[1]])
                if op == 'rlwinm' and sh is not None and mb == 0 and me == 31 - sh:
                    setr(rd, scale(src, 1 << sh), t)
                elif op == 'rlwinm' and sh == 0 and me == 31 and src is not None and len(src[0]) <= 1:
                    setr(rd, src, t)
                elif op == 'rldicr' and sh is not None and mb == 63 - sh:
                    setr(rd, scale(src, 1 << sh), t)
                elif op == 'rldicl' and sh == 0 and src is not None:
                    setr(rd, src, t)
                else:
                    setr(rd, fresh(), t)
            elif op in ('mflr', 'mfcr', 'mfmsr', 'mftb', 'cntlzw', 'cntlzd'):
                setr(rd, fresh())
            else:
                setr(rd, fresh(), t)
        except (ValueError, AttributeError, IndexError, KeyError, TypeError):
            if a and a[0].startswith('r'):
                setr(a[0], fresh())
    settle(False)
    for pc, d, syms in row_bounds:
        if syms & row_syms:
            hits[(name, 'bound_row')].add(f'{pc:08X}:{d}')


def run(funcs, ctx):
    hits = defaultdict(set)
    gd_stores = {}
    rets = {}
    calls = {}
    names = set(funcs)
    for name, lines in funcs.items():
        rt = set()
        co = []
        scan(name, lines, ctx, hits, gd_stores, rt, co, names)
        if rt:
            rets[name] = rt
        calls[name] = co
    return hits, gd_stores, rets, calls


def ported_set(src):
    out = set()
    if not src:
        return out
    for path in glob.glob(os.path.join(src, '**', '*.cpp'), recursive=True):
        if os.sep + 'tests' + os.sep in path:
            continue
        try:
            text = open(path, encoding='utf-8', errors='replace').read()
        except OSError:
            continue
        out.update(int(x, 16) for x in HOOK.findall(text))
    return out


def main():
    gen, out = sys.argv[1], sys.argv[2]
    src = sys.argv[3] if len(sys.argv) > 3 else os.path.normpath(os.path.join(gen, '..', '..', 'src'))
    funcs = parse(gen)
    clob = clobbers(funcs)
    # Pass 1: direct sources only, to learn the GameData fields, getters and argument flows.
    hits, gd_stores, rets, calls = run(funcs, Ctx({}, {}, {}, clob))
    gdf = {o: w for o, w in gd_stores.items() if o not in (0xFC0, 0xFC1)}
    getters = {}
    for name, tags in rets.items():
        flat = frozenset().union(*tags) & SOURCE_TAGS
        if flat and name.startswith('sub_'):
            getters[int(name[4:], 16)] = flat
    arg_taint = defaultdict(lambda: defaultdict(set))
    for name, co in calls.items():
        for tgt, regs in co:
            if tgt is None or not regs:
                continue
            for r, tags in regs.items():
                st = tags & SOURCE_TAGS
                if st:
                    arg_taint[f'sub_{tgt:08X}'][r] |= st
    # Pass 2: with one level of GameData fields, getters and arguments.
    hits, _, rets2, _ = run(funcs, Ctx(gdf, getters, arg_taint, clob))
    for name, tags in rets2.items():
        if frozenset().union(*tags) & SOURCE_TAGS:
            hits[(name, 'getter')].add('blr:r3 ' + '/'.join(sorted(frozenset().union(*tags))))
    for a in ROWS_DOC:
        hits[(f'sub_{a}', 'rows_doc')].add('OPENHOD_UUID_CONTENT.md 4a.5')
    for a, note in MANUAL.items():
        hits[(f'sub_{a:08X}', 'manual')].add(note.replace('\t', ' '))
    ported = ported_set(src)
    rows = defaultdict(dict)
    for (fn, cat), d in hits.items():
        rows[fn][cat] = d
    percat = defaultdict(int)
    with open(out, 'w', encoding='utf-8', newline='\n') as o:
        o.write('function\tcategory\tsites\tported\tdetail\n')
        for fn in sorted(rows):
            addr = int(fn[4:], 16) if fn.startswith('sub_') else 0
            for cat in sorted(rows[fn]):
                d = sorted(rows[fn][cat])
                percat[cat] += 1
                o.write(f'{fn}\t{cat}\t{len(d)}\t{"y" if addr in ported else "n"}\t{" ".join(d if cat in ("rows", "bound_row") else d[:40])}\n')
    print(len(rows), 'functions;', 'GameData fields fed:', ', '.join(f'+{o:#x}/w{w}' for o, w in sorted(gdf.items())))
    print('getters:', ' '.join(f'{a:08X}' for a in sorted(getters)))
    for cat in sorted(percat):
        print(f'{cat}\t{percat[cat]}')


if __name__ == '__main__':
    main()
