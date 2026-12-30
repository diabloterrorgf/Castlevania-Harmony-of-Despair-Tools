"""Copy whole functions of a hand-written source into a test include, so a test runs the game build's own text where the
file itself needs headers the test has no use for.

usage: cut_text.py SOURCE OUT START...   each START is how the function's first line begins (without its indent): the text
from that one line to the first line that is the same indent and "}"
       cut_text.py --calls SOURCE START TEXT   exit code 1 unless that function holds TEXT
"""
import sys


def cut(lines, start, source):
    at = [i for i, l in enumerate(lines) if l.lstrip().startswith(start)]
    if len(at) != 1:
        sys.exit('cut_text: %d lines of %s begin with %r' % (len(at), source, start))
    indent = lines[at[0]][:len(lines[at[0]]) - len(lines[at[0]].lstrip())]
    return lines[at[0]:lines.index(indent + '}', at[0]) + 1]


def main(argv):
    if len(argv) == 4 and argv[0] == '--calls':
        body = cut(open(argv[1], encoding='utf8').read().split('\n'), argv[2], argv[1])
        if any(argv[3] in l.split('//')[0] for l in body):
            return 0
        print('FAIL: %s of %s does not hold %s' % (argv[2], argv[1], argv[3]))
        return 1
    if len(argv) < 3:
        sys.exit(__doc__)
    lines = open(argv[0], encoding='utf8').read().split('\n')
    out = [l for start in argv[2:] for l in cut(lines, start, argv[0]) + ['']]
    with open(argv[1], 'w', encoding='utf8', newline='\n') as f:
        f.write('\n'.join(out))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
