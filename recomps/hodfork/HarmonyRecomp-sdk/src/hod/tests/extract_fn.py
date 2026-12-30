"""extract_fn.py SOURCE OUT NAME: the static function NAME's text (from its line to the first "}" line) into OUT, for a
test that runs one function of a header whose other includes it does not need."""
import sys

source, out, name = sys.argv[1:]
lines = open(source, encoding='utf8').read().split('\n')
starts = [i for i, l in enumerate(lines) if l.startswith('static ') and ' %s(' % name in l and l.endswith('{')]
if len(starts) != 1:
    sys.exit('extract_fn: %d definitions of %s in %s' % (len(starts), name, source))
end = lines.index('}', starts[0])
with open(out, 'w', encoding='utf8', newline='\n') as f:
    f.write('\n'.join(lines[starts[0]:end + 1]) + '\n')
