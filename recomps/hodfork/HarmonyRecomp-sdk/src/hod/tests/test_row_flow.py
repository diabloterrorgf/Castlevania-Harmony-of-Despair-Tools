"""row_flow.py on small made-up functions in the codegen's form: what it has to find (each case is a way the game or a
compiler hides a character's save row) and what it must leave alone. No generated tree needed."""
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import row_flow  # noqa: E402

GD = 'bl 0x82223348'
# name -> [(address, [instructions; 'L:' + address before one is its label])], expected {address: a kind it must have}
CASES = {
    # the stage update's play time: the id is 0 where the table has no record, and both ways meet before the index
    'join': ('''
        bl 0x82223348 | addi r8,r3,4120 | lwz r11,0(r30) | cmplwi cr6,r11,0 | beq cr6,0x@7
        lwz r11,0(r11) | b 0x@8 | @7 li r11,0 | @8 addi r11,r11,-1 | addi r11,r11,2334 | rlwinm r9,r11,2,0,29
        !play/idx lwzx r11,r9,r8 | addi r11,r11,1 | !play/idx stwx r11,r9,r8 | blr'''),
    # the pointer comes in as an argument
    'argument': (GD + ''' | addi r3,r3,4120 | lwz r4,0(r30) | bl 0x$callee | blr'''),
    'callee': ('mulli r11,r4,60 | add r11,r11,r3 | !equip/idx lwz r3,-20(r11) | blr'),
    # an answer that is a pointer
    'getter': (GD + ' | addi r3,r3,4120 | blr'),
    'uses_getter': ('bl 0x$getter | mulli r11,r31,200 | add r11,r11,r3 | !mastery/idx stw r5,9584(r11) | blr'),
    # ... from a function that ends by the register restore helper, and from a copy (it answers where it wrote)
    'getter2': (GD + ' | addi r3,r3,4120 | b 0x827566f8'),
    'uses_getter2': ('bl 0x$getter2 | mulli r11,r31,60 | add r11,r11,r3 | !equip/idx stw r5,40(r11) | blr'),
    'copied': (GD + ''' | addi r3,r3,4120 | li r5,40 | bl 0x827567D0 | mulli r11,r31,60 | add r11,r11,r3
        !equip/idx stw r5,40(r11) | blr'''),
    # the address made in two halves, no call
    'absolute': ('lis r11,-32109 | addi r11,r11,17824 | mulli r10,r31,15 | add r10,r10,r11 | !menu/idx stb r5,9513(r10) | blr'),
    # a loop over the rows, and one character's row for everyone
    'loop': (GD + ' | addi r10,r3,13452 | li r9,16 | mtctr r9 | @4 !play/loop lwzu r9,4(r10) | bdnz 0x@4 | blr'),
    'fixed': (GD + ' | !colour/fixed stb r5,17125(r3) | blr'),
    # a clear over the rows
    'block': (GD + ' | addi r3,r3,13456 | li r4,0 | li r5,64 | bl 0x82756D30 | blr'),
    # an unknown pointer with the model's offsets
    'unknown': ('lwz r10,16(r31) | rlwinm r9,r30,2,0,29 | add r9,r9,r10 | !play/any lwz r3,9332(r9) | blr'),
    # not rows: the gold just before them, the header, another object's small array
    'gold': (GD + ' | lwz r3,13452(r3) | blr'),
    'other': ('lwz r10,16(r31) | rlwinm r9,r30,2,0,29 | lwzx r3,r9,r10 | blr'),
    # a conditional jump into another function hands its arguments on
    'jump': (GD + ' | addi r3,r3,4120 | lwz r4,0(r30) | cmplwi cr6,r4,0 | bne cr6,0x$jumped | blr'),
    'jumped': ('mulli r11,r4,60 | add r11,r11,r3 | !equip/idx lwz r3,-20(r11) | blr'),
    # an index that grows in a loop, scaled after it
    'counted': (GD + ''' | addi r8,r3,4120 | li r11,0 | @3 addi r11,r11,1 | lwz r9,0(r30) | cmpw cr6,r11,r9 | blt cr6,0x@3
        rlwinm r9,r11,2,0,29 | add r9,r9,r8 | !play/loop lwz r3,9332(r9) | blr'''),
    # ... and one that falls
    'countdown': (GD + ''' | addi r8,r3,4120 | lwz r11,0(r30) | @3 addi r11,r11,-1 | cmpwi cr6,r11,0 | bgt cr6,0x@3
        rlwinm r9,r11,2,0,29 | add r9,r9,r8 | !play/idx lwz r3,9332(r9) | blr'''),
    # rows handed to an indirect call
    'tail': (GD + ' | addi r4,r3,4120 | mtctr r11 | bctr '),
    'indirect': (GD + ' | addi r4,r3,4120 | lwz r3,0(r31) | mtctr r11 | bctrl | blr'),
}


def write(folder):
    """The cases as one generated file; {case: (function address, {address: kind})}."""
    where = {n: 0x82300000 + 0x1000 * i for i, n in enumerate(CASES)}
    out, want = [], {}
    for n, text in CASES.items():
        a = where[n]
        ins = [x.strip() for line in text.strip().split('\n') for x in line.split('|')]
        labels = {x.split('@')[1].split()[0] for x in ins if x.startswith('@')}
        want[n] = (a, {})
        out.append('DEFINE_REX_FUNC(sub_%08X) {' % a)
        for i, x in enumerate(ins):
            if x.startswith('@'):
                out.append('loc_%08X:' % (a + 4 * i))
                assert x[1:].split()[0] == str(i), (n, i, x)
                x = x.split(' ', 1)[1]
            if x.startswith('!'):
                kind, x = x[1:].split(' ', 1)
                want[n][1][a + 4 * i] = kind
            goto = None
            for k in labels:
                if '0x@' + k in x:
                    goto = a + 4 * int(k)
                    x = x.replace('0x@' + k, '0x%x' % goto)
            for m, b in where.items():
                x = x.replace('0x$' + m, '0x%x' % b) if x.endswith('$' + m) else x
            out.append('\t// ' + x)
            out.append('\tgoto loc_%08X;' % goto if goto else '\t;')
        out.append('}')
    want['block'][1][where['block'] + 16] = 'rows/block'
    with open(os.path.join(folder, 'cases_recomp.0.cpp'), 'w', encoding='utf8', newline='\n') as f:
        f.write('\n'.join(out) + '\n')
    return want


def main():
    bad = 0
    with tempfile.TemporaryDirectory() as folder:
        want = write(folder)
        fl = row_flow.scan(folder)
    for n, (a, sites) in want.items():
        hits = {pc: {'%s/%s' % x[:2] for x in h} for pc, h in fl.hits.get(a, {}).items()}
        ok = set(hits) == set(sites) and all(k in hits[pc] for pc, k in sites.items())
        bad += not ok
        print('%s %s: %s' % ('ok  ' if ok else 'FAIL', n, '' if ok else 'found %s, wanted %s' % (hits, sites)))
    ind = {pc for pc in fl.indirect}
    ok = ind == {want['indirect'][0] + 16, want['tail'][0] + 12} and not fl.gave_up
    bad += not ok
    print('%s the indirect call: %s' % ('ok  ' if ok else 'FAIL', ['%08X' % x for x in ind]))
    print('row_flow: %d cases, %d failed' % (len(want) + 1, bad))
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main())
