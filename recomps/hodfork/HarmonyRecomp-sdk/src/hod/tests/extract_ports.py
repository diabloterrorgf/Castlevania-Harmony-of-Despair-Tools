"""Copies named port functions out of a ported .cpp into one .inc, so a test runs the port's own code (not a copy of it
that could go stale) without linking the whole file.

usage: extract_ports.py PORTS.cpp OUT.inc sub_X [openhod_items_sub_Y ...]

Each function comes out as `extern "C" REX_FUNC(port_<name>)`, its body unchanged.
"""
import re
import sys


def main(argv):
    if len(argv) < 3:
        print(__doc__)
        return 2
    text = open(argv[0], encoding='utf-8').read()
    out = ['// Copied from %s by src/hod/tests/extract_ports.py at every test run.' % argv[0].replace('\\', '/').split('/')[-1]]
    for fn in argv[2:]:
        ms = list(re.finditer(r'^(?:REX_HOOK_RAW|(?:HUB_)?PORT_FUNC|extern "C" REX_FUNC)\(%s\) \{\n(.*?)^\}\n' % re.escape(fn), text, re.M | re.S))
        if len(ms) != 1:
            print('extract_ports: FAIL %s: %d definitions, not 1' % (fn, len(ms)))
            return 1
        out.append('extern "C" REX_FUNC(port_%s) {\n%s}\n' % (fn, ms[0].group(1)))
    open(argv[1], 'w', encoding='utf-8', newline='\n').write('\n'.join(out))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
