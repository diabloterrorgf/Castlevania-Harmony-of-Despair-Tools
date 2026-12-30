"""Copy one block of a port in src/hod/items/items_walks.cpp into a test include, as a function of its own: for a line added to a
function far too large to run whole in a test. The text is the one the game build compiles.

usage: cut_block.py OUT (sub_A FROM TO)...   writes OUT with cut_sub_A(ctx, base) for each
FROM and TO are labels (loc_X) or instructions' asm comments, TO the first after FROM; the block is FROM up to TO, TO not included. A jump
out of it, and its end, return: g_cut_exit names the label (0 at the end).
"""
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))


def at(lines, what, start=0):
    for i in range(start, len(lines)):
        if lines[i] in (what + ':', '\t// ' + what):
            return i
    raise SystemExit('cut_block: no %r' % what)


def main(argv):
    src = open(os.path.join(HERE, '..', 'items', 'items_walks.cpp'), encoding='utf8').read()
    out = ['static u32 g_cut_exit = 0;']
    for fn, frm, to in zip(argv[1::3], argv[2::3], argv[3::3]):
        m = re.search(r'^(?:REX_HOOK_RAW\(%s\)|extern "C" REX_FUNC\(openhod_items_%s\)) \{\n(.*?)^\}\n' % (fn, fn), src, re.S | re.M)
        if not m:
            raise SystemExit('cut_block: no port of %s' % fn)
        lines = m.group(1).split('\n')
        a = at(lines, frm)
        block = lines[a:at(lines, to, a + 1)]
        if not any('goto %s;' % frm in l for l in block):
            block = block[1:] if frm.startswith('loc_') else block
        has = {l[:-1] for l in block if re.match(r'loc_[0-9A-F]+:$', l)}
        jumps = sorted({j for l in block for j in re.findall(r'goto (loc_[0-9A-F]+);', l)} - has)
        out += ['static REX_FUNC(cut_%s) {' % fn, '\t[[maybe_unused]] u32 ea{};', '\t[[maybe_unused]] PPCRegister temp{};', *block, '\tg_cut_exit = 0;', '\treturn;']
        for j in jumps:
            out += ['%s:' % j, '\tg_cut_exit = 0x%s;' % j[4:], '\treturn;']
        out += ['}', '']
    with open(argv[0], 'w', encoding='utf8', newline='\n') as f:
        f.write('\n'.join(out))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
