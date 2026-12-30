"""DLC module UUID-rule scan (T-recomp-fork-dlc-uuid-study, OPENHOD_UUID_CONTENT.md section 4d).

Checks, over a fork codegen tree (generated/default + every generated/<module>), that no official module can read or
write a number-keyed thing (kill array, inventory, equipment, mastery, chapter arrays, the 9 character rows, the
character id byte) except through exe functions, where the fork's ports already answer by UUID:

  A. no module builds an address inside the exe image (lis + addi/ori/load/store);
  B. no module reads the player's character id field (+2328) or GameData +0xFC0/+0xFC1 off any pointer;
  C. no exe function passes a game-state pointer (sub_82223348's result or the static's address, + k) to an
     indirect call, and none stores one outside the stack except the two known stores past the save model;
  D. (with --image) no exe function that returns the game state has its address anywhere but in .pdata;
  E. (report) module x-form loads/stores indexed by an indirect call's result. Known: the player library's random
     pick (this+4 -> +824/+828 random callback, index into a stack table). Anything else is printed for review.

Usage: py -3 -I dlc_uuidscan.py GENERATED_DIR [--image work/re/default_image.bin] [--verbose]
Exit 0 when A-D pass, 1 otherwise. Rerun after every codegen change (new SDK, new DLC set).
"""
import argparse
import glob
import os
import re
import struct
import sys

FUNC = re.compile(r'^DEFINE_REX_FUNC\((\w+)\)')
INS = re.compile(r'^\s*// ([a-z][\w.]*)\s*(.*)$')
MEM = re.compile(r'^(-?\d+)\((r\d+)\)$')
VOL = [f'r{i}' for i in range(0, 13)]
EXE_LO, EXE_HI = 0x82000000, 0x82A00000
GS_GETTER = 'sub_82223348'
GS_STATIC = 0x82933588
# the getter and the 3 exe functions that return its result (check D lists them): a call to any seeds the tracking
GS_SEEDS = {'0x82223348', '0x82223e18', '0x8245f188', '0x82598bb8'}
GS_SPAN = 0x5000
# gs + 0x4D98 / gs + 0x4D78: stores of a pointer past the save model (sub_82220BD8, sub_825FCBD8), not save fields
KNOWN_GS_STORES = {('sub_82220BD8', 19864), ('sub_825FCBD8', 19832)}
# r10 = model pointer kept across the loop in sub_82459E30; the bctrl is ctrl vt+576 (the character id getter, no
# arguments), so the stale r10 is not an argument
KNOWN_GS_ARGS = {('sub_82459E30', 'r10')}
XFORM = re.compile(r'^(l[bhw]zx|lhax|lwax|ldx|lf[sd]x|st[bhwd]x|stf[sd]x)$')
PROP = ('mr', 'extsb', 'extsh', 'extsw', 'clrlwi', 'rlwinm', 'slwi', 'srwi', 'clrldi', 'rldicl', 'mulli', 'addi',
        'srawi', 'sldi', 'neg', 'divwu', 'subf')


def s16(v):
    v &= 0xFFFF
    return v - 0x10000 if v & 0x8000 else v


def instructions(paths):
    """Yield (function, op, args) for every disassembly comment line."""
    for path in paths:
        fn = None
        with open(path, encoding='utf-8', errors='replace') as f:
            for line in f:
                m = FUNC.match(line)
                if m:
                    fn = m.group(1)
                    yield fn, None, None
                    continue
                m = INS.match(line)
                if m and fn:
                    yield fn, m.group(1).rstrip('.'), [x.strip() for x in m.group(2).split(',')]


def module_dirs(gen):
    return [d for d in sorted(os.listdir(gen)) if d != 'default' and os.path.isdir(os.path.join(gen, d))]


def recomp_files(gen, d):
    return sorted(glob.glob(os.path.join(gen, d, 'harmonyrecomp_recomp.*.cpp')))


def check_a_b_e(gen):
    a_hits, b_hits, e_hits = [], [], []
    mods = module_dirs(gen)
    for d in mods:
        hi, tag = {}, {}
        for fn, op, a in instructions(recomp_files(gen, d)):
            if op is None:
                hi, tag = {}, {}
                continue
            # A: absolute addresses
            if op == 'lis' and len(a) == 2:
                try:
                    hi[a[0]] = (int(a[1], 0) & 0xFFFF) << 16
                except ValueError:
                    hi.pop(a[0], None)
            elif op in ('addi', 'ori') and len(a) == 3 and a[1] in hi:
                try:
                    lo = int(a[2], 0)
                    addr = (hi[a[1]] + s16(lo)) & 0xFFFFFFFF if op == 'addi' else hi[a[1]] | (lo & 0xFFFF)
                except ValueError:
                    addr = 0
                if EXE_LO <= addr < EXE_HI:
                    a_hits.append((d, fn, op, addr))
                hi.pop(a[0], None)
            elif len(a) == 2 and MEM.match(a[1]):
                mm = MEM.match(a[1])
                disp, base = int(mm.group(1)), mm.group(2)
                if base in hi and EXE_LO <= (hi[base] + disp) & 0xFFFFFFFF < EXE_HI:
                    a_hits.append((d, fn, op, (hi[base] + disp) & 0xFFFFFFFF))
                # B: character id field / GameData id bytes, any base
                if op.startswith(('l', 'st')) and (disp in (2328, 2331) or (disp in (0xFC0, 0xFC1) and op[:3] in ('lbz', 'stb'))):
                    b_hits.append((d, fn, op, ','.join(a)))
                if op.startswith('l'):
                    hi.pop(a[0], None)
            elif a and a[0] in hi and not op.startswith(('st', 'cmp', 'b', 'mt')):
                hi.pop(a[0], None)
            # E: indexing by a call result
            if op == 'bctrl':
                for r in VOL:
                    tag.pop(r, None)
                tag['r3'] = True
            elif op == 'bl':
                for r in VOL:
                    tag.pop(r, None)
            elif XFORM.match(op or '') and len(a) == 3:
                if a[1] in tag or a[2] in tag:
                    e_hits.append((d, fn, op, ','.join(a)))
                if op.startswith('l'):
                    tag.pop(a[0], None)
            elif op in PROP + ('add',) and len(a) >= 2:
                if any(x in tag for x in a[1:3]):
                    tag[a[0]] = True
                else:
                    tag.pop(a[0], None)
            elif a and a[0] in tag and not op.startswith(('st', 'b', 'mt', 'cmp')):
                tag.pop(a[0], None)
    return mods, a_hits, b_hits, e_hits


def check_c(gen):
    args_hits, stores = [], []
    for fn, op, a in instructions(recomp_files(gen, 'default')):
        if op is None:
            gs, hi = {}, {}
            continue
        if op == 'bl':
            for r in VOL:
                gs.pop(r, None)
            if a and a[0].lower() in GS_SEEDS:
                gs['r3'] = 0
            continue
        if op == 'lis' and len(a) == 2:
            try:
                hi[a[0]] = (int(a[1], 0) & 0xFFFF) << 16
            except ValueError:
                hi.pop(a[0], None)
            gs.pop(a[0], None)
            continue
        if op == 'addi' and len(a) == 3 and a[1] in hi and a[1] not in gs:
            addr = (hi[a[1]] + s16(int(a[2], 0))) & 0xFFFFFFFF
            hi.pop(a[0], None)
            if GS_STATIC <= addr < GS_STATIC + GS_SPAN:
                gs[a[0]] = addr - GS_STATIC
            else:
                gs.pop(a[0], None)
            continue
        if op == 'bctrl':
            passed = [(r, gs[r]) for r in ('r3', 'r4', 'r5', 'r6', 'r7', 'r8', 'r9', 'r10')
                      if r in gs and (fn, r) not in KNOWN_GS_ARGS]
            if passed:
                args_hits.append((fn, passed))
            for r in VOL:
                gs.pop(r, None)
            continue
        if op == 'mr' and len(a) == 2:
            if a[1] in gs:
                gs[a[0]] = gs[a[1]]
            else:
                gs.pop(a[0], None)
            continue
        if op == 'addi' and len(a) == 3 and a[1] in gs:
            gs[a[0]] = gs[a[1]] + int(a[2], 0)
            continue
        if op.startswith('st') and len(a) == 2 and a[0] in gs:
            mm = MEM.match(a[1])
            if mm and mm.group(2) != 'r1' and (fn, gs[a[0]]) not in KNOWN_GS_STORES:
                stores.append((fn, op, gs[a[0]], a[1]))
            continue
        if a and a[0] in gs and not op.startswith(('st', 'cmp', 'b', 'mt')):
            gs.pop(a[0], None)
    return args_hits, stores


def check_d(gen, image):
    """Exe functions whose last call is the game-state getter and that return its result: address-taken anywhere
    but in .pdata (pairs {begin, packed length} with the 0x40000000-style flags word)?"""
    returners = set()
    body, cur = [], None

    def judge(addr, ins):
        calls = [i for i, (op, a) in enumerate(ins) if op == 'bl']
        if not calls or len(ins) > 40:
            return False
        i = calls[-1]
        if ins[i][1][0].lower() != '0x' + GS_GETTER[4:].lower():
            return False
        for op, a in ins[i + 1:]:
            if a and a[0] == 'r3' and not op.startswith(('st', 'cmp')) and not (op == 'addi' and a[1] == 'r3'):
                return False
        return True

    for fn, op, a in instructions(recomp_files(gen, 'default')):
        if op is None:
            if cur and judge(cur, body):
                returners.add(int(cur[4:], 16))
            cur, body = fn, []
            continue
        body.append((op, a))
    if cur and judge(cur, body):
        returners.add(int(cur[4:], 16))
    data = open(image, 'rb').read()
    bad = []
    for off in range(0, len(data) - 7, 4):
        w = struct.unpack_from('>I', data, off)[0]
        if w in returners:
            nxt = struct.unpack_from('>I', data, off + 4)[0]
            if (nxt >> 24) != 0x40:  # not a .pdata {begin, flags|length} record
                bad.append((w, EXE_LO + off))
    return returners, bad


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('generated')
    ap.add_argument('--image')
    ap.add_argument('--verbose', action='store_true')
    o = ap.parse_args()
    ok = True
    mods, a_hits, b_hits, e_hits = check_a_b_e(o.generated)
    print(f'modules scanned: {len(mods)}')
    print(f'A. exe addresses built in module code: {len(a_hits)}')
    for h in a_hits[:40]:
        print(f'   {h[0]} {h[1]} {h[2]} {h[3]:08X}')
    ok &= not a_hits
    print(f'B. character id field / GameData id byte accesses in module code: {len(b_hits)}')
    for h in b_hits[:40]:
        print('  ', *h)
    ok &= not b_hits
    args_hits, stores = check_c(o.generated)
    gs_ptr_args = [(fn, p) for fn, p in args_hits if any(isinstance(v, int) for _, v in p)]
    print(f'C. exe indirect calls given a game-state pointer: {len(gs_ptr_args)}; new gs pointer stores: {len(stores)}')
    for h in gs_ptr_args + stores:
        print('  ', h)
    ok &= not gs_ptr_args and not stores
    if o.image:
        returners, bad = check_d(o.generated, o.image)
        print(f'D. game-state returners: {len(returners)}; address taken outside .pdata: {len(bad)}')
        for w, at in bad:
            print(f'   {w:08X} at {at:08X}')
        ok &= not bad
    else:
        print('D. skipped (no --image)')
    # E: drop the known random-pick pattern by shape: same (op, operands) in >= 10 modules is shared library code
    from collections import Counter
    per = Counter()
    for d, f, op, ins in e_hits:
        per[(op, ins)] += 1
    rare = [h for h in e_hits if per[(h[2], h[3])] < 3]
    print(f'E. x-form accesses indexed by a call result: {len(e_hits)} ({len(rare)} outside shared library shapes)')
    for h in (e_hits if o.verbose else rare)[:60]:
        print('  ', *h)
    print('RESULT:', 'PASS' if ok else 'FAIL')
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main())
