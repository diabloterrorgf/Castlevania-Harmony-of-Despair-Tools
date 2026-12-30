"""The -moveslots-ids sweep (OPENHOD_MOVE_SLOTS.md §3.4): every read of the item type table (0x821D4878) in the
ReXGlue codegen, sorted into the shapes the port generator (gen_items_ports.py) knows.

usage: sweep_items.py GENDIR [--json OUT]

Kinds:
  walk     the inline decode: `lwz L,0(P); cmplw ID,L; blt EXIT; addi C,C,1; addi P,P,4; cmplwi C,16; blt LOOP`.
           Roles: ID (the id), C (the type counter), P (the pointer into T), L (the loaded bound), B (the table base
           register, when the code keeps it), EXIT, LOOP.
  build    an id from (type, index): `lwzx X,..,B` then `add` with an index (16-bit masked or not).
  index    `lwzx X,..,B` then `subf Y,X,ID`: an inline id - T[type] (needs the extension index).
  other    something else: read by hand (listed with its lines).
Each site also lists the other tables read off the same base (B + k, k != 0, 4), which are indexed by type and so
need nothing.
"""
import glob
import json
import os
import re
import sys

TABLE_LO = 18552          # 0x821D4878 = lis -32227 (0x821D0000) + 18552
LIS_HI = '-32227'


def load_funcs(gendir):
    """name -> list of (asm or label, line index in body), body lines."""
    funcs = {}
    for f in sorted(glob.glob(os.path.join(gendir, '*_recomp.*.cpp'))):
        txt = open(f, encoding='utf8').read().replace('\r\n', '\n')
        for m in re.finditer(r'^DEFINE_REX_FUNC\((sub_[0-9A-F]+)\) \{\n(.*?)^\}\n', txt, re.S | re.M):
            body = m.group(2).split('\n')
            ins = []
            for i, l in enumerate(body):
                s = l.strip()
                if s.startswith('// '):
                    ins.append((s[3:], i))
                elif re.match(r'^loc_[0-9A-F]+:$', s):
                    ins.append((s, i))
            funcs[m.group(1)] = (ins, body)
    return funcs


TABLE_ADDR = 0x821D4878


def table_defs(ins):
    """The indexes k of the instructions that leave the table's address in a register: `addi X,S,imm` where S holds a
    constant (lis, then any chain of addi, in linear order) and the sum is 0x821D4878. Most code builds it as
    `lis -32227; addi 18552`; some keeps a nearby data base (`lis -32226; addi -15280` = 0x821DC450) in a register
    for the whole function and reaches the table off it (`addi X,r31,-31704`): sub_823E5050, the mastery menu."""
    known = {}
    out = set()
    for k, (a, _) in enumerate(ins):
        if a.startswith('loc_'):
            continue
        m = re.match(r'lis (r\d+),(-?\d+)$', a)
        if m:
            known[m.group(1)] = (int(m.group(2)) << 16) & 0xFFFFFFFF
            continue
        m = re.match(r'addi (r\d+),(r\d+),(-?\d+)$', a)
        if m and int(m.group(3)) == TABLE_LO:
            out.add(k)  # the usual low half (the sweep's first rule, kept whatever the lis)
        if m and m.group(2) in known:
            v = (known[m.group(2)] + int(m.group(3))) & 0xFFFFFFFF
            known[m.group(1)] = v
            if v == TABLE_ADDR:
                out.add(k)
            continue
        w = reg_written(a)
        if w:
            known.pop(w, None)
        if a.startswith(('bl ', 'bctrl')):
            for r in ['r0'] + ['r%d' % n for n in range(3, 13)]:
                known.pop(r, None)
    return out


def reg_written(a):
    m = re.match(r'(?:[a-z.]+) (r\d+),', a)
    if m and not a.startswith(('stw', 'stb', 'sth', 'std', 'cmp', 'b', 'st')):
        return m.group(1)
    return None


def find_walk(ins, j, bases, tdefs=None):
    """Walk roles for a loop whose label is ins[j], or None. bases: the registers holding T (addi X,S,18552).
    tdefs: table_defs(ins) (computed when not given)."""
    if tdefs is None:
        tdefs = table_defs(ins)
    if not ins[j][0].startswith('loc_'):
        return None
    loop = ins[j][0][:-1]
    seq = [s for s, _ in ins[j + 1:j + 8]]
    mm = re.match(r'lwz (r\d+),0\((r\d+)\)$', seq[0]) if seq else None
    if not mm:
        return None
    p = mm.group(2)
    # P's init before the label: addi P,X,4 with X a base (P may be X itself)
    b = None
    pi = last_def_at(ins, j, p)
    m2 = re.match(r'addi %s,(r\d+),4$' % p, ins[pi][0]) if pi is not None else None
    if m2:
        di = last_def_at(ins, pi, m2.group(1))
        if di is not None and di in tdefs:
            b = m2.group(1)
    if b is None:
        return None
    k = j
    pat = [r'lwz (r\d+),0\(%s\)$' % p, r'cmplw (cr\d),(r\d+),(r\d+)$', r'blt (cr\d),0x([0-9a-f]+)$',
           r'addi (r\d+),\1,1$', r'addi %s,%s,4$' % (p, p), r'cmplwi (cr\d),(r\d+),16$', r'blt (cr\d),0x([0-9a-f]+)$']
    got = []
    for s, pt in zip(seq, pat):
        mm = re.match(pt, s)
        if not mm:
            return None
        got.append(mm)
    lreg = got[0].group(1)
    if got[1].group(3) != lreg:
        return None
    idr = got[1].group(2)
    exitl = 'loc_' + got[2].group(2).upper()
    c = got[3].group(1)
    if got[5].group(2) != c or ('loc_' + got[6].group(2).upper()) != loop:
        return None
    # counter init between the lis and the loop
    # the counter's start: its last write before the loop (linear order; the loop label has no other entry)
    init = last_def(ins, j, c)
    return {'B': b if b != p else None, 'P': p, 'L': lreg, 'ID': idr, 'C': c, 'LOOP': loop, 'EXIT': exitl,
            'CR': got[1].group(1), 'init': init, 'loop_at': ins[j][1], 'after': ins[j + 7][1]}


def last_def_at(ins, i, reg):
    """The index of the last instruction before ins[i] (linear order) that writes reg."""
    for k in range(i - 1, -1, -1):
        if reg_written(ins[k][0]) == reg:
            return k
    return None


def last_def(ins, i, reg):
    k = last_def_at(ins, i, reg)
    return ins[k][0] if k is not None else None


def exit_uses(ins, w):
    """What the code after a walk's exit does with P, L or the id: reads of P or L (T[t+1], or T[t] at -4(P)), a
    subtraction with the id (an inline index) and 16-bit uses of the id. Follows the code linearly from EXIT through
    up to 3 unconditional branches, 60 instructions, until blr or until the register is overwritten."""
    pos = {s[:-1]: i for i, (s, _) in enumerate(ins) if s.startswith('loc_')}
    out = []
    live = {w['P'], w['L'], w['ID']}
    i = pos.get(w['EXIT'])
    jumps, n = 0, 0
    while i is not None and i < len(ins) and n < 60 and live:
        s = ins[i][0]
        n += 1
        if s.startswith('loc_'):
            i += 1
            continue
        if s == 'blr' or s.startswith('bctr'):
            break
        mb = re.match(r'b 0x([0-9a-f]+)$', s)
        if mb:
            jumps += 1
            if jumps > 3:
                break
            i = pos.get('loc_' + mb.group(1).upper())
            continue
        ops = re.findall(r'r\d+', s)
        reads = ops[1:] if reg_written(s) else ops
        if s.startswith('bl '):
            reads = []
        hit = [r for r in reads if r in live]
        if hit:
            r = hit[0]
            if r == w['ID']:
                if re.match(r'(subf|clrlwi|rlwinm|sth|rlwimi|extsh)', s):
                    out.append(s)
            else:
                out.append(s)
        wr = reg_written(s)
        if wr in live:
            live.discard(wr)
        if s.startswith('bl '):
            live -= {'r%d' % k for k in range(3, 13)}
        i += 1
    return out


def label_refs(ins, label):
    addr = '0x' + label[4:].lower()
    return [s for s, _ in ins if re.search(r'\b%s$' % addr, s)]


def table_uses(ins, k, breg):
    """Reads off the base register after ins[k]: (offset, asm) for addi breg+k and lwzx with breg, until breg is
    overwritten."""
    out = []
    for s, _ in ins[k + 1:k + 400]:
        if re.match(r'(lwzx|lwz) r\d+,.*\b%s\b' % breg, s) or re.match(r'addi r\d+,%s,\d+$' % breg, s):
            out.append(s)
        w = reg_written(s)
        if w == breg and not s.startswith('addi %s,%s,' % (breg, breg)):
            break
    return out


def inline_index_sites(ins, base_regs):
    """`lwzx X,.,B` (B a T base) followed within 8 by `subf Y,X,Z` or `subf Y,Z,X`: (line, asm)."""
    out = []
    for i, (s, li) in enumerate(ins):
        m = re.match(r'lwzx (r\d+),(r\d+),(r\d+)$', s)
        if not m or not ({m.group(2), m.group(3)} & base_regs):
            continue
        x = m.group(1)
        for s2, l2 in ins[i + 1:i + 9]:
            if re.match(r'subf r\d+,%s,r\d+$' % x, s2) or re.match(r'subf r\d+,r\d+,%s$' % x, s2):
                out.append({'lwzx': s, 'subf': s2, 'line': l2})
                break
            if reg_written(s2) == x:
                break
    return out


def build_sites(ins, base_regs):
    out = []
    for i, (s, li) in enumerate(ins):
        m = re.match(r'lwzx (r\d+),(r\d+),(r\d+)$', s)
        if not m or not ({m.group(2), m.group(3)} & base_regs):
            continue
        x = m.group(1)
        for s2, l2 in ins[i + 1:i + 6]:
            if re.match(r'add\.? r\d+,(%s,r\d+|r\d+,%s)$' % (x, x), s2):
                out.append({'lwzx': s, 'add': s2, 'line': l2})
                break
            if reg_written(s2) == x:
                break
    return out


def inv_sites(ins):
    """The inventory byte accesses of one function: `lbz V,1000(A)` / `stb V,1000(A)` where A's last write is
    `add A,X,Y` and the nearest `cmplwi cr,R,8331` before that add has R in {X, Y} (the id), with no write to R in
    between. Returns (accesses, compares, unmatched): accesses as dicts {i, op, V, A, add, R}, compares as the
    indexes of the cmplwi instructions those accesses rely on, unmatched as the access asm with no such shape."""
    acc, cmps, bad = [], set(), []
    for i, (a, _) in enumerate(ins):
        m = re.match(r'(lbz|stb) (r\d+),1000\((r\d+)\)$', a)
        if not m:
            continue
        op, v, ra = m.groups()
        k = last_def_at(ins, i, ra)
        ma = re.match(r'add %s,(r\d+),(r\d+)$' % ra, ins[k][0]) if k is not None else None
        if not ma:
            bad.append(a)
            continue
        found = None
        for j in range(k - 1, -1, -1):
            mc = re.match(r'cmplwi (cr\d),(r\d+),8331$', ins[j][0])
            if mc:
                if mc.group(2) in ma.groups():
                    found = (j, mc.group(2))
                break
        if found is None or any(reg_written(s) == found[1] for s, _ in ins[found[0] + 1:k]):
            bad.append(a)
            continue
        cmps.add(found[0])
        acc.append({'i': i, 'op': op, 'V': v, 'A': ra, 'add': k, 'R': found[1]})
    return acc, sorted(cmps), bad


# The type bases the compiler also folds into immediates (T[3..16]; 0, 1 and 41 are too common to search for).
LITERAL_BASES = (51, 551, 1551, 1651, 1851, 1861, 2061, 2161, 2211, 2221, 2321, 7321, 8321)


def literal_sites(funcs, table_funcs):
    """Functions that use a type base as an immediate (li / addi / subfic / cmplwi / cmpwi with +-base) in a function
    that also touches item code: it calls one of the table readers, or has the 8331 inventory bound. These loops and
    builds (`li r31,51 ... cmplwi r31,8331`, `addi r31,r30,1651`) work on stock ids by kind and never see extension
    ids: they are ported by hand in the rows that own them (menus, shops, drops). Returns {func: [asm, ...]}."""
    calls = {'bl 0x' + f[4:].lower() for f in table_funcs}
    out = {}
    for fn, (ins, body) in funcs.items():
        asm = [a for a, _ in ins]
        itemish = any(a in calls for a in asm) or any(re.match(r'cmplwi (cr\d,)?r\d+,8331$', a) for a in asm)
        if not itemish:
            continue
        hits = [a for a in asm if re.match(r'(li|addi|subfic|cmplwi|cmpwi|addis) .*,(-?\d+)$', a)
                and abs(int(a.rsplit(',', 1)[1])) in LITERAL_BASES]
        if hits:
            out[fn] = hits
    return out


def sweep(gendir):
    funcs = load_funcs(gendir)
    sites = []
    for fn, (ins, body) in funcs.items():
        bases = set()
        tdefs = table_defs(ins)
        for k, (a, li) in enumerate(ins):
            if k not in tdefs:
                continue
            m = re.match(r'addi (r\d+),(r\d+),(-?\d+)$', a)
            bases.add(m.group(1))
            lis = any(re.match(r'lis %s,%s$' % (m.group(2), LIS_HI), s) for s, _ in ins[max(0, k - 14):k])
            site = {'func': fn, 'at': li, 'asm': a, 'lis': lis, 'kind': 'base'}
            bregs = {m.group(1)}
            site['uses'] = table_uses(ins, k, m.group(1))
            site['index'] = inline_index_sites(ins[k:k + 400], bregs)
            site['build'] = build_sites(ins[k:k + 60], bregs)
            sites.append(site)
        if not bases:
            continue
        for j in range(len(ins)):
            w = find_walk(ins, j, bases, tdefs)
            if w:
                site = {'func': fn, 'at': ins[j][1], 'asm': w['LOOP'], 'kind': 'walk'}
                site.update(w)
                site['loop_refs'] = len(label_refs(ins, w['LOOP']))
                site['exit_refs'] = len(label_refs(ins, w['EXIT']))
                site['index'] = []
                site['build'] = []
                site['uses'] = []
                site['exit_uses'] = exit_uses(ins, w)
                sites.append(site)
    # a base with no walk, build or index is 'other'
    walked = {s['func'] for s in sites if s['kind'] == 'walk'}
    for s in sites:
        if s['kind'] == 'base':
            s['kind'] = ('build' if s['build'] else 'index' if s['index'] else
                         'base(walk)' if s['func'] in walked else 'other')
    return sites


def main(argv):
    if not argv:
        print(__doc__)
        return 2
    sites = sweep(argv[0])
    from collections import Counter
    c = Counter(s['kind'] for s in sites)
    for s in sites:
        extra = ''
        if s['kind'] == 'walk':
            extra = ' ID=%s C=%s P=%s L=%s B=%s init=%s loop_refs=%d exit_refs=%d' % (
                s['ID'], s['C'], s['P'], s['L'], s['B'], s['init'], s['loop_refs'], s['exit_refs']) + ' EXITUSES=' + ';'.join(s['exit_uses'])
        idx = ' INDEX:' + ';'.join(x['subf'] for x in s['index']) if s['index'] else ''
        bld = ' BUILD:' + ';'.join(x['add'] for x in s['build']) if s['build'] else ''
        offs = sorted({u for u in s['uses'] if not u.startswith('addi') or not u.endswith(',4')})
        print('%s %s %s%s%s%s lis=%s uses=%s' % (s['func'], s['kind'], s['asm'], extra, idx, bld, s.get('lis'), offs))
    print('sites', len(sites), 'functions', len({s['func'] for s in sites}), dict(c))
    if len(argv) == 3 and argv[1] == '--json':
        with open(argv[2], 'w', encoding='utf8', newline='\n') as f:
            json.dump(sites, f, indent=1)
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
