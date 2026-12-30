"""Copy ports out of src/hod/items/items_walks.cpp into a test include, so a test runs the text the game build compiles
(items_walks.cpp itself needs the whole generated tree).

usage: walks_extract.py OUT sub_A [sub_B ...]
"""
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))


def main(argv):
    src = open(os.path.join(HERE, '..', 'items', 'items_walks.cpp'), encoding='utf8').read()
    out = []
    for fn in argv[1:]:
        m = re.search(r'^(?:REX_HOOK_RAW\(%s\)|extern "C" REX_FUNC\(openhod_items_%s\)) \{\n.*?^\}\n' % (fn, fn), src, re.S | re.M)
        if not m:
            raise SystemExit('walks_extract: no port of %s' % fn)
        out.append(m.group(0))
    with open(argv[0], 'w', encoding='utf8', newline='\n') as f:
        f.write('\n'.join(out))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
