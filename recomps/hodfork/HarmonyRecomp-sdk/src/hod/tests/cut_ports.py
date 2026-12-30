"""Copy functions out of a generated port file (items/items_walks.cpp) into a test include, so a test can run them on
the fake guest memory: the file itself needs the whole codegen's headers.

Each `REX_HOOK_RAW(sub_X)` becomes `extern "C" REX_FUNC(port_sub_X)`; the file's helper namespace (hod::items::walks)
comes first. The test includes the headers the ports name. A `PORT_FUNC(sub_X)` (ports/chapters_gen.cpp) is copied as it is.

usage: cut_ports.py FILE OUT sub_A [sub_B ...]
"""
import re
import sys


def main(argv):
    if len(argv) < 3:
        print(__doc__)
        return 2
    text = open(argv[0], encoding='utf8').read()
    m = re.search(r'^namespace hod::items::walks \{\n.*?^\}  // namespace hod::items::walks\n', text, re.S | re.M)
    out = [m.group(0)] if m else []
    for fn in argv[2:]:
        port = re.search(r'^PORT_FUNC\(%s\) \{\n.*?^\}\n' % re.escape(fn), text, re.S | re.M)
        if port:
            out.append(port.group(0))
            continue
        if not out:
            raise SystemExit('cut_ports: %s: no helper namespace' % argv[0])
        m = re.search(r'^REX_HOOK_RAW\(%s\) (\{\n.*?^\}\n)' % re.escape(fn), text, re.S | re.M)
        if not m:
            raise SystemExit('cut_ports: %s: no %s' % (argv[0], fn))
        out.append('extern "C" REX_FUNC(port_%s) %s' % (fn, m.group(1)))
    with open(argv[1], 'w', encoding='utf8', newline='\n') as f:
        f.write('\n'.join(out))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
