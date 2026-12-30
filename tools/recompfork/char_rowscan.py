"""Row-reader scan for T-recomp-fork-uuid-char-re: a per-function linear tracker over the PPC disassembly comments of
the generated recomp tree. Each register holds base + const + sum(k * sym) (or unknown). Every load/store whose
address falls into one of the 9 per-character save rows (off the save model, or off the game state = model - 4120)
is reported, with the index coefficients, so folded (id - 1) * stride + base arithmetic is caught.

Usage: py -3 -I rowscan.py GENERATED_DIR OUT_TSV
"""
import glob
import os
import re
import sys
from collections import defaultdict
from itertools import count

GS_GETTER = 'sub_82223348'
# (name, start off the model, stride, rows)
REGIONS = [
    ('equip', 0x28, 60, 16), ('cnt2478', 0x2478, 4, 16), ('cnt24B8', 0x24B8, 4, 16), ('cnt24F8', 0x24F8, 4, 16),
    ('menu2538', 0x2538, 15, 16), ('init2628', 0x2628, 1, 16), ('mast2638', 0x2638, 200, 16),
    ('qty32B8', 0x32B8, 1, 16), ('col32C9', 0x32C9, 1, 16),
]
SINGLE = {0x32C8: 'sel32C8'}
GD = {0xFC0: 'gd_pos', 0xFC1: 'gd_id'}

FUNC = re.compile(r'^DEFINE_REX_FUNC\((\w+)\)')
INS = re.compile(r'^\s*// ([a-z][\w.]*)\s*(.*)$')
LOADS = re.compile(r'^(lbz|lhz|lha|lwz|lwa|ld|lfs|lfd)(u?)(x?)$')
STORES = re.compile(r'^(stb|sth|stw|std|stfs|stfd)(u?)(x?)$')
_fresh = count()


def fresh():
    return {f'v{next(_fresh)}': 1}, 0


def lin(e):
    return e


def add(a, b):
    if a is None or b is None:
        return None
    s = dict(a[0])
    for k, v in b[0].items():
        s[k] = s.get(k, 0) + v
        if s[k] == 0:
            del s[k]
    return s, a[1] + b[1]


def scale(a, k):
    if a is None:
        return None
    return {s: v * k for s, v in a[0].items()}, a[1] * k


def const(c):
    return {}, c


def regions_for(cm, idx):
    out = []
    ks = set(abs(v) for v in idx.values())
    if not idx:
        for name, st, stride, n in REGIONS:
            if st <= cm < st + stride * n:
                out.append((name, f'fixed:{(cm - st) // stride + 1}'))
        if cm in SINGLE:
            out.append((SINGLE[cm], 'fixed'))
        return out
    for name, st, stride, n in REGIONS:
        if stride in ks and st - stride <= cm < st + stride * n:
            out.append((name, 'idx'))
    if cm in SINGLE and False:
        out.append((SINGLE[cm], 'idx'))
    return out


def classify(addr):
    """Returns [(region, how, basekind)] for an address expression."""
    if addr is None:
        return []
    syms, c = addr
    bases = [s for s, v in syms.items() if v == 1 and not s.startswith('v') or s in ('GS',)]
    res = []
    for b in bases:
        idx = {s: v for s, v in syms.items() if s != b}
        if any(s in ('GS', 'SP') or s.startswith('A') or s.startswith('G') for s in idx if s != b):
            pass
        offs = [(c - 4120, 'gs')] if b == 'GS' else [(c, b + '=model'), (c - 4120, b + '=gs')]
        for cm, kind in offs:
            for r, how in regions_for(cm, idx):
                res.append((r, how, kind))
        if b == 'GS' and c in GD:
            res.append((GD[c], 'fixed', 'gs'))
    return res


def run_func(name, lines, hits):
    regs = {f'r{i}': ({f'A{i}': 1}, 0) for i in range(3, 11)}
    regs['r1'] = ({'SP': 1}, 0)
    for op, args in lines:
        a = [x.strip() for x in args.split(',')] if args else []
        try:
            if op == 'bl' or op == 'bctrl' or op.startswith('bl'):
                tgt = a[0] if a else ''
                if op == 'bl' and tgt.lower().startswith('0x82756') and 0x82756600 <= int(tgt, 16) < 0x82756C00:
                    continue  # __savegprlr / __savefpr helpers: no argument registers clobbered
                for i in range(3, 13):
                    regs[f'r{i}'] = fresh()
                regs['r0'] = fresh()
                if op == 'bl' and tgt.lower() == '0x82223348':
                    regs['r3'] = ({'GS': 1}, 0)
                continue
            m = LOADS.match(op)
            if m:
                rd = a[0]
                if m.group(3):
                    addr = add(regs.get(a[1]), regs.get(a[2])) if a[1] != 'r0' else regs.get(a[2])
                else:
                    mm = re.match(r'(-?\d+)\((r\d+)\)', a[1])
                    d, ra = int(mm.group(1)), mm.group(2)
                    addr = add(regs.get(ra), const(d)) if ra != 'r0' else const(d)
                for r in classify(addr):
                    hits[name].add((op,) + r)
                if m.group(2) and not m.group(3):
                    regs[ra] = addr
                if rd.startswith('r'):
                    if addr and addr[0] == {'GS': 1} and addr[1] == 0xFC1:
                        regs[rd] = ({'ID': 1}, 0)
                    else:
                        regs[rd] = fresh()
                continue
            m = STORES.match(op)
            if m:
                if m.group(3):
                    addr = add(regs.get(a[1]), regs.get(a[2])) if a[1] != 'r0' else regs.get(a[2])
                else:
                    mm = re.match(r'(-?\d+)\((r\d+)\)', a[1])
                    d, ra = int(mm.group(1)), mm.group(2)
                    addr = add(regs.get(ra), const(d)) if ra != 'r0' else const(d)
                    if m.group(2):
                        regs[ra] = addr
                for r in classify(addr):
                    hits[name].add((op,) + r)
                continue
            if not a or not a[0].startswith('r'):
                continue
            rd = a[0]
            if op == 'li':
                regs[rd] = const(int(a[1], 0))
            elif op == 'lis':
                regs[rd] = const(int(a[1], 0) << 16)
            elif op in ('addi', 'addic', 'subi'):
                v = int(a[2], 0) * (-1 if op == 'subi' else 1)
                regs[rd] = add(regs.get(a[1]), const(v)) if a[1] != 'r0' else const(v)
            elif op == 'addis':
                v = int(a[2], 0) << 16
                regs[rd] = add(regs.get(a[1]), const(v)) if a[1] != 'r0' else const(v)
            elif op == 'ori' and regs.get(a[1]) is not None and not regs[a[1]][0]:
                regs[rd] = const(regs[a[1]][1] | int(a[2], 0))
            elif op == 'mr':
                regs[rd] = regs.get(a[1])
            elif op == 'add':
                regs[rd] = add(regs.get(a[1]), regs.get(a[2]))
            elif op == 'subf':
                regs[rd] = add(regs.get(a[2]), scale(regs.get(a[1]), -1))
            elif op == 'neg':
                regs[rd] = scale(regs.get(a[1]), -1)
            elif op == 'mulli':
                regs[rd] = scale(regs.get(a[1]), int(a[2], 0))
            elif op in ('extsb', 'extsh', 'extsw', 'clrldi'):
                regs[rd] = regs.get(a[1])
            elif op in ('rlwinm', 'rldicr', 'rldicl'):
                src = regs.get(a[1])
                sh, mb, me = (int(x) for x in a[2:5]) if len(a) >= 5 else (None, None, None)
                if op == 'rlwinm' and sh is not None and mb == 0 and me == 31 - sh:
                    regs[rd] = scale(src, 1 << sh)
                elif op == 'rlwinm' and sh == 0 and me == 31 and src is not None and len(src[0]) <= 1:
                    regs[rd] = src  # zero extension of a small value
                elif op == 'rldicr' and sh is not None and mb == 63 - sh:
                    regs[rd] = scale(src, 1 << sh)
                else:
                    regs[rd] = fresh()
            else:
                regs[rd] = fresh()
        except (ValueError, AttributeError, IndexError, KeyError):
            if a and a[0].startswith('r'):
                regs[a[0]] = fresh()


def main():
    gen, out = sys.argv[1], sys.argv[2]
    hits = defaultdict(set)
    for path in sorted(glob.glob(os.path.join(gen, 'harmonyrecomp_recomp.*.cpp'))):
        name, lines = None, []
        with open(path, encoding='utf-8', errors='replace') as f:
            for line in f:
                m = FUNC.match(line)
                if m:
                    if name:
                        run_func(name, lines, hits)
                    name, lines = m.group(1), []
                    continue
                m = INS.match(line)
                if m and name:
                    lines.append((m.group(1), m.group(2).strip()))
        if name:
            run_func(name, lines, hits)
    with open(out, 'w', encoding='utf-8') as o:
        for fn in sorted(hits):
            o.write(fn + '\t' + ' '.join(sorted('/'.join(h) for h in hits[fn])) + '\n')
    print(len(hits), 'functions')


main()
