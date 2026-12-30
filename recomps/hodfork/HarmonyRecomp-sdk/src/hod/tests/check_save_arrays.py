"""Coverage guard for the save's numbered arrays (save_flow.py): the inventory by item id, the chapters' five arrays, the
kill counts. A mod's number can be past the game's array, and an access that is not ported then changes another field of
the player's save. Fails when:
  - the scan finds an access by a number (idx, any) that SITES doesn't name: a new or missed site, port it first;
  - it no longer finds one of SITES (then it is blind and proves nothing);
  - a function of SITES has no port in src/hod, or its port has fewer edited accesses than SITES says.
An access with a fixed place, or a loop over the game's own count, stays inside the array and is not listed.

usage: check_save_arrays.py GENERATED_DIR | --selftest
"""
import glob
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import save_flow  # noqa: E402

INV, CHAP, KILL, PAGE = (r'walks::Inv(?:Load|Store)\(', r'hod::chapters::(?:Load|Store)(?:8|32)\(',
                         r'hod::bestiary::CountKill\(', r'hod::bestiary::KillsOf\(')
# function: (its accesses, the edited call in its port, how many of those)
SITES = {
    0x82224C80: ('82224D0C', INV, 1), 0x82224DD0: ('82224E74', INV, 1),
    0x82240CB0: ('82240D08 82240D10 82240D84 82240D8C', INV, 4),
    0x823CA6D8: ('823CA768 823CA818', INV, 2), 0x823CAC80: ('823CACC0', INV, 1),
    0x823F9370: ('823F93BC', INV, 1), 0x823FC8A0: ('823FCB34', INV, 1), 0x82451BA8: ('82451C34', INV, 1),
    0x8245A000: ('8245A044', INV, 1), 0x8245D320: ('8245D454', INV, 1), 0x82460F40: ('8246120C 82461214', INV, 2),
    0x822251E0: ('82225224', CHAP, 1), 0x823EF8F0: ('823EFAC0 823EFAF4', CHAP, 2), 0x823F0158: ('823F0368', CHAP, 1),
    0x823F1AE0: ('823F1C68', CHAP, 1), 0x823F27A8: ('823F280C 823F2828 823F2878 823F28A4', CHAP, 4),
    0x82415780: ('824158A8 82415944', CHAP, 2),
    0x82479998: ('8247B044 8247B6B4 8247B6C0 8247B708 8247B714', CHAP, 5),
    0x82593438: ('825934B0 825934C4 825934C8', r'hod::chaptermusic::StageKey\(', 3),
    # (the read, the count and its cap are one call)
    0x82247990: ('82247BD4 82247BDC 82247BE8', KILL, 1), 0x82285218: ('82285314 8228531C 82285328', KILL, 1),
    0x823F82A0: ('823F841C 823F8958', PAGE, 2),
}
PORT = re.compile(r'^(?:extern "C" )?\w*(?:FUNC|HOOK_RAW)\w*(?:\(\w*?sub_([0-9A-F]{8})\w*\))? \{', re.M)


def ports(src):
    out, src = {}, os.path.normpath(src)
    for p in glob.glob(os.path.join(src, '**', '*.cpp'), recursive=True):
        if os.sep + 'tests' + os.sep in p:
            continue
        with open(p, encoding='utf8', errors='replace') as f:
            text = f.read()
        for m in PORT.finditer(text):
            name = m[1] or (re.search(r'#define KILL_PORT_FUNC PORT_FUNC\(sub_([0-9A-F]{8})\)', text) or [0, None])[1]
            if name:
                body = text[m.end():text.find('\n}', m.end())]
                for inc in re.findall(r'#include "([^"]+\.inc)"', body):
                    q = [x for x in (os.path.join(os.path.dirname(p), inc), os.path.join(src, inc),
                                     os.path.join(src, '..', inc)) if os.path.exists(x)]
                    if q:
                        with open(q[0], encoding='utf8', errors='replace') as f:
                            body += f.read()
                out.setdefault(int(name, 16), []).append(body)
    return out


def check(hits, port, sites=None):
    """hits: {function: {address: {(array, kind, op)}}}; port: {function: [the text of its ports]} -> what is wrong"""
    sites, bad = SITES if sites is None else sites, []
    for fa in sorted(set(hits) | set(sites)):
        found = {'%08X' % pc for pc, w in hits.get(fa, {}).items() if any(x[1] in ('idx', 'any') for x in w)}
        want = set(sites[fa][0].split()) if fa in sites else set()
        for pc in sorted(found - want):
            bad.append('sub_%08X at %s: an access to a save array by a number, not in SITES: port it' % (fa, pc))
        for pc in sorted(want - found):
            bad.append('sub_%08X at %s: SITES names it, but the scan does not find it' % (fa, pc))
        if fa in sites:
            n = max((len(re.findall(sites[fa][1], t)) for t in port.get(fa, [])), default=-1)
            if n < sites[fa][2]:
                bad.append('sub_%08X: %s' % (fa, 'no port in src/hod' if n < 0 else
                                             'its port has %d edited accesses, not %d' % (n, sites[fa][2])))
    return bad


def selftest():
    s = {1: ('00000010 00000014', r'Load\(', 2)}
    h = {1: {0x10: {('kills', 'idx', 'lwzx')}, 0x14: {('kills', 'any', 'stwx')}, 0x18: {('kills', 'fixed', 'stw')}}}
    ok = {1: ['Load( Load(']}
    tests = [(check(h, ok, s), 0), (check(h, {}, s), 1), (check(h, {1: ['Load(']}, s), 1), (check({}, ok, s), 2),
             (check({**h, 2: {0x20: {('time', 'idx', 'stwx')}}}, ok, s), 1), (check({**h, 2: {0x20: {('time', 'loop', 'stw')}}}, ok, s), 0)]
    bad = sum(len(got) != n for got, n in tests)
    # every site's port as the sources have it now (needs no generated tree)
    found = {fa: {int(pc, 16): {('x', 'idx', 'x')} for pc in v[0].split()} for fa, v in SITES.items()}
    real = check(found, ports(os.path.join(HERE, '..')))
    print('\n'.join(real), end='\n' if real else '')
    bad += len(real)
    print('save arrays guard, own test: %d functions, %d failed' % (len(SITES), bad))
    return bad


def main():
    if sys.argv[1] == '--selftest':
        return 1 if selftest() else 0
    fl = save_flow.scan(sys.argv[1])
    bad = check(fl.hits, ports(os.path.join(HERE, '..')))
    bad += ['sub_%08X: the scan gave up on it' % a for a in sorted(fl.gave_up)]
    print('\n'.join(bad), end='\n' if bad else '')
    print('save arrays guard: %d functions with an access by number, %d failed' % (len(SITES), len(bad)))
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main())
