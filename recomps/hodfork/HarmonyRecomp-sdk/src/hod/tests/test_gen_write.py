"""A generator that is given --check without a GENDIR, or a GENDIR it cannot render from, must leave its committed
outputs as they were (B-fork-gen-items-ports-check-writes). Runs copies of the scripts in a temporary tree."""
import os
import shutil
import subprocess
import sys
import tempfile

SRC = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
SCRIPTS = ['genfile.py', 'items/gen_items_ports.py', 'items/gen_items_walks.py', 'items/sweep_items.py',
           'ports/gen_copyport.py', 'tests/gen_extract.py', 'chars/wide_sites.py']
OUTPUTS = ['items/items_ports.cpp', 'items/items_walks.cpp', 'items/items_ported.txt',
           'tests/gen/keep.inc', 'ports/chars_wide_gen.cpp', 'tests/gen/chars_wide_callees.h']
KEEP = b'keep me\n'


def main():
    with tempfile.TemporaryDirectory() as tmp:
        root = os.path.join(tmp, 'hod')
        shutil.copytree(os.path.join(SRC, 'behaviour'), os.path.join(root, 'behaviour'))
        for rel in SCRIPTS:
            os.makedirs(os.path.dirname(os.path.join(root, rel)), exist_ok=True)
            shutil.copyfile(os.path.join(SRC, rel), os.path.join(root, rel))
        sys.path.insert(0, os.path.join(root, 'ports'))
        import gen_copyport
        outputs = OUTPUTS + ['ports/%s.inc' % n for n in gen_copyport.PORTS]
        os.makedirs(os.path.join(root, 'tests', 'gen'), exist_ok=True)
        for rel in outputs:
            with open(os.path.join(root, rel), 'wb') as f:
                f.write(KEEP)
        empty = os.path.join(tmp, 'empty')
        os.makedirs(empty)
        runs = [('items/gen_items_ports.py', ['--check']), ('items/gen_items_ports.py', [empty]),
                ('items/gen_items_walks.py', ['--check']), ('items/gen_items_walks.py', [empty]),
                ('ports/gen_copyport.py', ['--check']), ('ports/gen_copyport.py', ['write', empty]),
                ('tests/gen_extract.py', ['--check']), ('tests/gen_extract.py', ['write', empty, 'keep', 'sub_1'])]
        bad = []
        for script, args in runs:
            r = subprocess.run([sys.executable, os.path.join(root, script)] + args, capture_output=True)
            what = '%s %s' % (script, ' '.join(a if a != empty else 'EMPTY' for a in args))
            if r.returncode == 0:
                bad.append('%s: exit 0' % what)
            for rel in outputs:
                with open(os.path.join(root, rel), 'rb') as f:
                    if f.read() != KEEP:
                        bad.append('%s: changed %s' % (what, rel))
        import genfile
        out = os.path.join(tmp, 'out.txt')
        genfile.write_text(out, 'a\n')
        genfile.write_text(out, 'b\n')
        with open(out, 'rb') as f:
            if f.read() != b'b\n' or os.path.exists(out + '.tmp'):
                bad.append('genfile.write_text')
    for b in bad:
        print('FAILED', b)
    print('test_gen_write: %s' % ('%d failures' % len(bad) if bad else 'ok'))
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main())
