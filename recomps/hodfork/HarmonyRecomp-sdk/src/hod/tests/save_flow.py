"""Finds every access to the save model's other numbered arrays (row_flow.py finds the characters' rows): the inventory by
item id, the five arrays by chapter number, the kill counts by enemy record. A mod's number can be past the game's array,
so an access that is not ported, or not bounded by the game, reads or writes another field of the save.

usage: save_flow.py GENERATED_DIR [--json]
"""
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import row_flow  # noqa: E402

MODEL = row_flow.MODEL
# name, the first element's place in the model, bytes per number, how many
AREAS = [('inventory', 1000, 1, 8331), ('score', 13020, 8, 32), ('time', 13276, 8, 32), ('music', 13532, 12, 32),
         ('musicflag', 13916, 3, 32), ('cleared', 14012, 2, 32), ('kills', 14080, 4, 256)]


def classify(v, w):
    syms, c = dict(v[0]), v[1]
    if 'SP' in syms:
        return []
    if syms.pop('GS', 0):
        off = c - MODEL
        if not syms:
            return [(n, 'fixed') for n, st, sz, k in AREAS if st <= off < st + sz * k]
        out = []
        for n, st, sz, k in AREAS:
            # (numbers count from 1 or 0: the constant can be up to two elements before the first)
            if not st - 2 * sz <= off < st + sz * k:
                continue
            if any(s != 'L' and abs(f) == sz for s, f in syms.items()):
                out.append((n, 'idx'))
            elif 'L' in syms:
                out.append((n, 'loop'))
        return out
    out = []
    for n, st, sz, k in AREAS:
        if n == 'inventory' or len(syms) < 2 or not any(abs(f) == sz for s, f in syms.items() if s != 'L') \
                or not any(f == 1 for s, f in syms.items() if s != 'L'):
            continue
        if any(st - 2 * sz <= off < st + sz * k for off in (c, c - MODEL)):
            out.append((n, 'any'))
    return out


def scan(gen):
    row_flow.classify = classify
    row_flow.ROWS = [(1000, 9331), (13020, 15104)]
    row_flow.LOW, row_flow.HIGH = 13020 - 24, 15104 + MODEL
    row_flow.INDEX = re.compile(r',(?:3|12|1,0,30|2,0,29|3,0,28|1|2)$')
    return row_flow.scan(gen)


def main():
    fl = scan(sys.argv[1])
    hits = {'sub_%08X' % fa: {'%08X' % pc: sorted({'%s/%s/%s' % x for x in w}) for pc, w in h.items()}
            for fa, h in fl.hits.items() if h}
    if '--json' in sys.argv:
        json.dump({'hits': hits, 'gave_up': ['sub_%08X' % a for a in sorted(fl.gave_up)]}, sys.stdout)
        return
    for fn, h in sorted(hits.items()):
        for a, w in sorted(h.items()):
            print(fn, a, ' '.join(w))
    print('gave up: %s' % (' '.join('%08X' % a for a in sorted(fl.gave_up)) or 'none'))


if __name__ == '__main__':
    main()
