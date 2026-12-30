"""Coverage guard for the wide current character (HoD Tools docs/research/OPENHOD_UUID_CONTENT.md §4c.2 "Coverage guard",
rows T-recomp-fork-chars-unlimited-wide-id / -rows).

Reruns the RE scan (char_widescan.py, a copy of HoD Tools tools/recompfork/char_widescan.py) over the generated tree and
fails when:
  - a function the scan finds reading or writing GameData+0xFC1 / +0xFC0 or bounding the id is neither in
    src/hod/chars/wide_sites.py SITES nor in its ALLOW list (a new or missed site: port it, or allow it with its row);
  - a function in ALLOW is in SITES too, or ALLOW names a function the scan no longer finds (a stale entry);
  - a ported (SITES or ROW_SITES) function in HOOKED is not run as openhod_wide_<name> by some source file (its hook would bypass the port);
  - a function in ROW_SITES or ROW_ALLOW is unknown to the scan's row categories, or a row function the scan finds
    (rows / rows_doc) is in neither (once the -rows half has its edits: ROW_GUARD);
  - one bound of a value that indexes a save row (bound_row: also an id that came in as an argument) is not a bound edit
    in SITES, or one row access the scan finds (rows) has no edit at its address (functions in ROW_ALLOW aside);
  - row_flow.py, which follows every path of every function and has no list of row functions, finds an access to a
    character's save row that is neither edited (ROW_SITES) nor allowed with a reason (FLOW_ALLOW, ROW_ALLOW), or no
    longer finds one of ROW_SITES (then it is blind and proves nothing), or FLOW_ALLOW names an address it doesn't find;
  - a copy of a row function in src/hod (.inc, .cpp) has not exactly its row edits (a copy made without them);
  - a function the scan finds keeping the lobby member's character byte (lobby_id, or its hand-found lobby / member card
    functions) is neither in SITES nor in ONLINE_ALLOW (row -online);
  - one of the stage HUD panel's three functions (hand-found: PANEL_MANUAL) has no edit of its byte copy.
That each SITES edit is applied exactly is the generators' own check (gen_copyport.py, make_ports.py,
gen_items_walks.py: each counts its wide edits), and that a ported function is really redirected is
check_port_redirects.py's.

usage: check_chars_wide.py GENERATED_DIR
"""
import csv
import glob
import json
import os
import re
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.normpath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, os.path.join(HERE, '..', 'chars'))
import wide_sites  # noqa: E402

CATS = ('id_read', 'id_write', 'pos_read', 'pos_write', 'bound')
ROW_CATS = ('rows', 'rows_doc')
# the lobby member's character byte (-online): the scan's lobby_id category, and its hand-found functions on the same path
ONLINE_MANUAL = {'sub_8247D850', 'sub_825A9C00', 'sub_825A9F38', 'sub_825ABB20', 'sub_825ABBE0', 'sub_824022D0',
                 'sub_824023A8', 'sub_82401F10', 'sub_8247CB18', 'sub_8247D6C8', 'sub_8240FDA8', 'sub_82410AF8',
                 'sub_824135C0', 'sub_82400140', 'sub_82402E28', 'sub_8247D450'}

# the own player's HUD panel keeps the character byte too (+156): its constructor and the two readers, hand-found
PANEL_MANUAL = {'sub_825A45A8': 'wb_put', 'sub_825A4D58': 'wb_get', 'sub_825A4ED0': 'wb_get'}


ADDRESS = re.compile(r'(?:^| )([0-9A-F]{8}):')
BOUND_KINDS = ('bound', 'bound1', 'bound_sub')


def scan(gendir):
    fd, tsv = tempfile.mkstemp(suffix='.tsv')
    os.close(fd)
    try:
        r = subprocess.run([sys.executable, '-I', os.path.join(HERE, 'char_widescan.py'), gendir, tsv, SRC],
                           capture_output=True, text=True)
        if r.returncode:
            sys.stdout.write(r.stdout + r.stderr)
            raise SystemExit('check_chars_wide: the scan failed')
        found, at = {}, {}
        with open(tsv, encoding='utf8') as f:
            for row in csv.DictReader(f, delimiter='\t'):
                found.setdefault(row['function'], set()).add(row['category'])
                at[row['function'], row['category']] = {int(a, 16) for a in ADDRESS.findall(row['detail'])}
        return found, at
    finally:
        os.remove(tsv)


# a copy of a game function in the sources: `PORT_FUNC(sub_X) {` and its like, or gen_copyport.py's first line
_COPY = re.compile(r'^(?:static |extern "C" )*\w*(?:FUNC|PORT|HOOK_RAW)\w*\(\w*?(sub_[0-9A-F]{8})\w*\) \{|'
                   r'^// Generated .*Copy-port of (sub_[0-9A-F]{8}) ')


def copies(src):
    """{function: [(file, how many RowEA)]} of the copies of a game function's generated body in the sources."""
    out = {}
    for path in sorted(p for ext in ('cpp', 'inc', 'h') for p in glob.glob(os.path.join(src, '**', '*.' + ext), recursive=True)):
        if os.sep + 'tests' + os.sep in path:
            continue
        fn, rows, asm = None, 0, 0
        with open(path, encoding='utf8', errors='replace') as f:
            for line in list(f) + ['}']:
                m = _COPY.match(line)
                if m or (fn and line.startswith('}')):
                    if fn and asm > 3:  # (more than a wrapper: the generated `// asm` lines)
                        out.setdefault(fn, []).append((os.path.basename(path), rows))
                    fn, rows, asm = (m.group(1) or m.group(2)) if m else None, 0, 0
                elif fn:
                    rows += line.count('RowEA(')
                    asm += line.startswith('\t// ')
    return out


FIELDS = {'kRowEquip': 'equip', 'kRowPlay': 'play', 'kRowCnt1': 'cnt1', 'kRowCnt2': 'cnt2', 'kRowMenu': 'menu',
          'kRowInit': 'init', 'kRowMastery': 'mastery', 'kRowQty': 'qty', 'kRowColour': 'colour'}


def check_flow(hits, indirect, have, saved):
    """The failures of row_flow.py's hits ({function: {address: [field/kind]}}) and of the sources' copies."""
    bad = []
    for fn, sites in sorted(hits.items()):
        allowed = wide_sites.FLOW_ALLOW.get(fn, ((), ''))[0]
        for a, what in sorted(sites.items()):
            if fn not in wide_sites.ROW_ALLOW and a not in wide_sites.ROW_SITES.get(fn, {}) and a not in allowed:
                bad.append('%s %08X: reaches a character\'s save row (%s) with no edit: a mod character would read or '
                           'write another character\'s values. Add it to wide_sites.py ROW_SITES (or FLOW_ALLOW with its '
                           'reason)' % (fn, a, ' '.join(what)))
    for name, table in (('ROW_SITES', wide_sites.ROW_SITES), ('FLOW_ALLOW', {f: v[0] for f, v in wide_sites.FLOW_ALLOW.items()})):
        for fn, sites in sorted(table.items()):
            for a in sorted(set(sites) - set(hits.get(fn, {}))):
                bad.append('%s %08X: %s names it, row_flow.py does not find it' % (fn, a, name))
    for fn, sites in sorted(wide_sites.ROW_SITES.items()):
        for a, field in sorted(sites.items()):  # (RowEA with another field's name answers the stock address)
            what = {w.split('/')[0] for w in hits.get(fn, {}).get(a, ())}
            if what and FIELDS[field] not in what:
                bad.append('%s %08X: ROW_SITES says %s, the access is to %s' % (fn, a, field, ' '.join(sorted(what))))
    for a in sorted(set(saved) ^ set(wide_sites.SAVED_ALLOW)):
        bad.append('%08X: %s' % (a, 'a pointer into GameData (%s) is stored in an object: look at who uses it (wide_sites.py '
                                    'SAVED_ALLOW)' % saved[a] if a in saved else 'SAVED_ALLOW names it, row_flow.py does not find it'))
    for a in sorted(set(indirect) - set(wide_sites.INDIRECT_ALLOW)):
        bad.append('%08X: an indirect call gets a pointer into GameData (%s), and what it calls is not known: look at it '
                   '(wide_sites.py INDIRECT_ALLOW)' % (a, indirect[a]))
    for a in sorted(set(wide_sites.INDIRECT_ALLOW) - set(indirect)):
        bad.append('%08X: INDIRECT_ALLOW names it, row_flow.py does not find it' % a)
    for fn, sites in sorted(wide_sites.ROW_SITES.items()):
        if not have.get(fn):
            bad.append('%s: has row edits, and no copy of it is in the sources' % fn)
        for path, n in have.get(fn, []):
            if n != len(sites):
                bad.append('%s: its copy in %s has %d row edits, not %d' % (fn, path, n, len(sites)))
    return bad


def main(argv):
    if len(argv) != 1:
        print(__doc__)
        return 2
    # (the two scans side by side: row_flow.py takes most of a minute)
    flow = subprocess.Popen([sys.executable, '-I', os.path.join(HERE, 'row_flow.py'), argv[0], '--json'],
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    try:
        found, at = scan(argv[0])
        out, err = flow.communicate()
    finally:
        if flow.poll() is None:
            flow.kill()
    if flow.returncode:
        sys.stdout.write(err)
        raise SystemExit('check_chars_wide: row_flow.py failed')
    got = json.loads(out)
    hits = {fn: {int(a, 16): w for a, w in s.items()} for fn, s in got['hits'].items()}
    bad = check_flow(hits, {int(a, 16): r for a, r in got['indirect'].items()}, copies(os.path.join(SRC, 'hod')),
                     {int(a, 16): v for a, v in got['saved'].items()})
    bad += ['%s: row_flow.py gave up on it (its values did not settle): it may have missed a row access' % fn
            for fn in got['gave_up']]
    wide = {fn for fn, cats in found.items() if cats & set(CATS)}
    for fn in sorted(wide - set(wide_sites.SITES) - set(wide_sites.ALLOW)):
        bad.append('%s (%s): reads/writes the current character or bounds the id, and is not ported: add it to '
                   'wide_sites.py SITES (or ALLOW with its row)' % (fn, ' '.join(sorted(found[fn] & set(CATS)))))
    for fn in sorted(set(wide_sites.ALLOW) & set(wide_sites.SITES)):
        bad.append('%s: in both SITES and ALLOW' % fn)
    for fn in sorted(set(wide_sites.ALLOW) - wide):
        bad.append('%s: ALLOW names it, the scan no longer finds it (remove the entry)' % fn)
    texts = []
    for path in [p for ext in ('cpp', 'inc') for p in glob.glob(os.path.join(SRC, 'hod', '**', '*.' + ext), recursive=True)]:
        if os.sep + 'tests' + os.sep in path or path.endswith('chars_wide_gen.cpp') or path.endswith('chars_wide.inc'):
            continue
        texts.append(open(path, encoding='utf8', errors='replace').read())
    every = '\n'.join(texts)
    for fn in sorted(wide_sites.HOOKED):
        if fn not in wide_sites.edited():
            bad.append('%s: HOOKED but has no edits (SITES or ROW_SITES)' % fn)
        # a use other than its declaration: a call, or a macro naming it (play_game.cpp's PLAY_*_NEXT)
        uses = every.count('openhod_wide_' + fn) - every.count('REX_FUNC(openhod_wide_%s)' % fn)
        # (or a file that names it and builds the name with a macro: items_replay.cpp's REPLAY_ORIG)
        uses += sum(1 for x in texts if 'openhod_wide_##' in x and ('(%s)(ctx, base)' % fn) in x)
        if uses < 1:
            bad.append('%s: HOOKED, but no source file runs openhod_wide_%s (its hook bypasses the port)' % (fn, fn))
    if wide_sites.ROW_GUARD:
        rowfns = {fn for fn, cats in found.items() if cats & set(ROW_CATS)}
        known = set(wide_sites.ROW_SITES) | set(wide_sites.ROW_ALLOW)
        for fn in sorted(rowfns - known):
            bad.append('%s (%s): touches a character row, and has no row edits: add it to wide_sites.py ROW_SITES (or '
                       'ROW_ALLOW with its reason)' % (fn, ' '.join(sorted(found[fn] & set(ROW_CATS)))))
        for fn in sorted(known - rowfns - set(hits)):
            bad.append('%s: ROW_SITES / ROW_ALLOW names it, the scan finds no row access in it' % fn)
        for (fn, cat), addrs in sorted(at.items()):
            if fn in wide_sites.ROW_ALLOW or cat not in ('rows', 'bound_row'):
                continue
            sites = wide_sites.SITES.get(fn, {})
            for a in sorted(addrs):
                if cat == 'bound_row' and sites.get(a) not in BOUND_KINDS:
                    bad.append('%s %08X: bounds a value that indexes a character row, and is not a bound edit in '
                               'wide_sites.py SITES: a mod character would fail it' % (fn, a))
                if cat == 'rows' and a not in sites and a not in wide_sites.ROW_SITES.get(fn, {}):
                    bad.append('%s %08X: a character row access with no edit in wide_sites.py ROW_SITES' % (fn, a))
        if not any(cat == 'bound_row' for _, cat in at):
            bad.append('the scan found no bound_row at all: the scan is broken')
    online = {fn for fn, cats in found.items() if 'lobby_id' in cats} | ONLINE_MANUAL
    for fn in sorted(online - set(wide_sites.SITES) - set(wide_sites.ONLINE_ALLOW)):
        bad.append('%s: keeps the lobby member\'s character byte and is not ported: add it to wide_sites.py SITES (or '
                   'ONLINE_ALLOW with its reason)' % fn)
    for fn in sorted(set(wide_sites.ONLINE_ALLOW) & set(wide_sites.SITES)):
        bad.append('%s: in both SITES and ONLINE_ALLOW' % fn)
    for fn in sorted(set(wide_sites.ONLINE_ALLOW) - online):
        bad.append('%s: ONLINE_ALLOW names it, the scan no longer lists it (remove the entry)' % fn)
    for fn, kind in sorted(PANEL_MANUAL.items()):
        if kind not in wide_sites.SITES.get(fn, {}).values():
            bad.append('%s: the stage HUD panel\'s character byte (+156) has no %s edit in wide_sites.py SITES' % (fn, kind))
    for b in bad:
        print('check_chars_wide: FAIL %s' % b)
    print('check_chars_wide: %d row accesses on every path of %d functions, %d of them edited' % (
        sum(map(len, hits.values())), got['functions'], sum(map(len, wide_sites.ROW_SITES.values()))))
    print('check_chars_wide: %d functions with wide sites (%d ported, %d allowed)%s: %s' % (
        len(wide), len(wide & set(wide_sites.SITES)), len(wide & set(wide_sites.ALLOW)),
        '; rows guarded' if wide_sites.ROW_GUARD else '', 'FAILED' if bad else 'ok'))
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
