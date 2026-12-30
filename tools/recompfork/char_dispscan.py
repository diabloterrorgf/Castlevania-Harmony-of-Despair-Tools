"""Displacement scan for T-recomp-fork-uuid-char-re over the generated recomp tree.

Usage: py -3 -I charscan.py GENERATED_DIR OUT_TSV
Per function: hits of the character row displacements (off the save model, and off the game state = model - 4120),
the selected-id byte, GameData+0xFC0/+0xFC1, the row strides (mulli 60/200/15) and the 16/15 clamps.
"""
import re
import sys
import glob
import os
from collections import defaultdict

MODEL = {
    0x2478: 'cnt2478', 0x24B8: 'cnt24B8', 0x24F8: 'cnt24F8', 0x2538: 'menu2538', 0x2628: 'init2628',
    0x2638: 'mast2638', 0x32B8: 'qty32B8', 0x32C8: 'sel32C8', 0x32C9: 'col32C9',
}
# the same fields off the game state (model = state + 4120) and the equipment rows (0x28 + 4120 = 4160)
DISP = {}
for k, v in MODEL.items():
    DISP[k] = v
    DISP[k + 4120] = v + '@gs'
DISP[0x28 + 4120] = 'equip28@gs'
# 0x2628 rows are often read as (id - 1) + base + 0x2628: the -1 folded gives 0x2627
for k, v in list(MODEL.items()):
    DISP[k - 1] = v + '-1'
    DISP[k - 1 + 4120] = v + '-1@gs'
GDATA = {0xFC0: 'gd_FC0', 0xFC1: 'gd_FC1'}

FUNC = re.compile(r'^DEFINE_REX_FUNC\((\w+)\)')
INS = re.compile(r'^\s*// (\w+\.?)\s+(.*)$')
MEM = re.compile(r'(-?\d+)\((r\d+)\)')
IMM = re.compile(r',(-?(?:0x[0-9a-fA-F]+|\d+))$')

def main():
    gen, out = sys.argv[1], sys.argv[2]
    hits = defaultdict(lambda: defaultdict(int))
    for path in sorted(glob.glob(os.path.join(gen, 'harmonyrecomp_recomp.*.cpp'))):
        fn = None
        with open(path, encoding='utf-8', errors='replace') as f:
            for line in f:
                m = FUNC.match(line)
                if m:
                    fn = m.group(1)
                    continue
                if fn is None:
                    continue
                m = INS.match(line)
                if not m:
                    continue
                op, args = m.group(1), m.group(2)
                mm = MEM.search(args)
                if mm:
                    d = int(mm.group(1))
                    if d in DISP:
                        hits[fn][f'{op}:{DISP[d]}'] += 1
                    if d in GDATA and op.startswith(('lbz', 'stb', 'lhz')):
                        hits[fn][f'{op}:{GDATA[d]}'] += 1
                    continue
                im = IMM.search(args)
                if not im:
                    continue
                v = int(im.group(1), 0)
                if op in ('addi', 'addis', 'ori', 'li') and v in DISP and op != 'li':
                    hits[fn][f'{op}:{DISP[v]}'] += 1
                if op in ('addi',) and v in GDATA:
                    hits[fn][f'addi:{GDATA[v]}'] += 1
                if op == 'mulli' and v in (60, 200, 15, 290):
                    hits[fn][f'mulli{v}'] += 1
                if op in ('cmplwi', 'cmpwi') and v in (15, 16, 17):
                    hits[fn][f'{op}{v}'] += 1
    with open(out, 'w', encoding='utf-8') as o:
        for fn in sorted(hits):
            h = hits[fn]
            o.write(fn + '\t' + ' '.join(f'{k}x{n}' for k, n in sorted(h.items())) + '\n')
    print(len(hits), 'functions')

main()
