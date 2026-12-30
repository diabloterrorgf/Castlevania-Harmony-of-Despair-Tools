"""Coverage guard for the chapter number's and the stage list position's one-byte fields (T-recomp-fork-nolimit-chapters;
HoD Tools docs/research/OPENHOD_NOLIMIT_CHAPTERS.md section 4).

Without a generated tree: our own sources that name one of the fields' offsets (GameData +4035 / 0xFC3 among them) and read or
write it as a byte: each such line must go through chars/current.h (GetWideByte, PutWideByte, ...) or be in SOURCES_ALLOW.
With one (the argument): every lbz / stb at one of the offsets of wide_sites.py CHAPTER_FIELDS in the game's code is an edit in
CHAPTER_SITES or in CHAPTER_ALLOW, and every CHAPTER_SITES address is still such an instruction (or one of the kinds that are
no plain field access). A field of another object may have the same offset: then it is named in OTHER_OBJECTS with why.

usage: check_chapters_wide.py [GENERATED_DIR]
"""
import glob
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.normpath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, os.path.join(HERE, '..', 'chars'))
import wide_sites as ws  # noqa: E402

_FN = re.compile(r'DEFINE_REX_FUNC\((?:__imp__)?(sub_[0-9A-F]+)\)')
_LOC = re.compile(r'^loc_([0-9A-F]+):')
_INS = re.compile(r'^\s*// ([a-z][\w.+-]*)\s*(.*)$')
_BYTE = re.compile(r'(?:lbz|stb|lbzu|stbu) r\d+,(\d+)\(r\d+\)$')
# kinds whose instruction is no access of a field in CHAPTER_FIELDS
_NOT_FIELD = {'ch_keep', 'ch_start', 'bg_put', 'bg_num', 'bg_track', 'ch_copy', 'nt_wire', 'nt_wire_mr', 'nt_wire_stb', 'nt_send', 'nt_keep',
              'nt_start', 'nt_room'}
# CHAPTER_SITES of a field at a smaller offset (a widget's or a structure's own), named by address
_WIDGET = {0x8240351C, 0x82403820, 0x8240440C, 0x8240478C, 0x82404A58, 0x824055EC, 0x8240462C, 0x82404714, 0x82430524, 0x82431830, 0x82431B04,
           0x82400510, 0x82401FA8, 0x8247D78C, 0x8240F05C, 0x82401BD8}
# Accesses at a _WIDGET site's offset in the same function that are no use of the value: address -> why.
_WIDGET_ALLOW = {
    0x82403408: "the picker's constructor clears it; the count is put at 8240351C, on every way through",
    0x824046D8: "the picker's constructor clears it; the count is put at 8240478C, on every way through",
    0x8240EE78: 'a new row of the room list, cleared before its chapter is put at 8240F05C',
    0x8247D7CC: 'no chapter: the byte 0 is no number above 255 (current.h Narrow)',
    0x82431A24: 'only asks whether there is a chapter: the byte of a number above 255 is not 0 (current.h Narrow)',
}

# (file, a piece of the line): why this byte access of our own is right
SOURCES_ALLOW = {
    ('hod/play/replay_ids.cpp', 'byte = port::L8(base, header + kProfile + kPChapter)'): 'RecordedChapter: compared with the '
                                                                                         'whole number in the header',
    ('online/game/desync_game.cpp', 'U8(kGameState + kChapterAt, &row)'): 'the byte for WideOfByte on the next line',
}
_NAMES = r'(?:4035|0xFC3|kGsStagePos|kChapterAt|18196|14076|0x36FC|kLastChapter|kPChapter)'
_ACCESS = re.compile(r'\b(?:L8|S8|U8|Put8|Get8|R8|W8|g_base|base|REX_LOAD_U8|REX_STORE_U8)\s*[\[(][^;]*\b' + _NAMES + r'\b')
_WIDE = re.compile(r'WideByte|WideOfByte|Readable\(')


def own_sources():
    bad, used = [], set()
    for path in sorted(p for e in ('cpp', 'h') for p in glob.glob(os.path.join(SRC, '**', '*.' + e), recursive=True)):
        rel = os.path.relpath(path, SRC).replace(os.sep, '/')
        if '/tests/' in rel or '/proxy/' in rel or rel.endswith(('_gen.cpp', 'model_gen.h')):
            continue
        with open(path, encoding='utf8', errors='replace') as f:
            for n, line in enumerate(f, 1):
                code = line.split('//')[0]
                if not _ACCESS.search(code) or _WIDE.search(code):
                    continue
                key = next((k for k in SOURCES_ALLOW if k[0] == rel and k[1] in code), None)
                if key:
                    used.add(key)
                else:
                    bad.append('%s:%d: a chapter number or stage position read or written as a byte (chars/current.h '
                               'GetWideByte / PutWideByte): %s' % (rel, n, code.strip()))
    bad += ['SOURCES_ALLOW names a line that is gone: %s' % (k,) for k in SOURCES_ALLOW if k not in used]
    return bad


def generated(gendir):
    bad, found = [], {}
    files = sorted(glob.glob(os.path.join(gendir, '*recomp.*.cpp')))
    if not files:
        return ['no generated code in %s' % gendir]
    asked = 0  # where the function last asked for a number by its place
    at, near = {}, {}  # near: function -> address -> offset, every byte access in a function with a _WIDGET site
    for path in files:
        fn = None
        with open(path, encoding='utf8', errors='replace') as f:
            for line in f:
                m = _FN.match(line)
                if m:
                    fn, pc = m.group(1), int(m.group(1)[4:], 16)
                    continue
                if fn is None:
                    continue
                m = _LOC.match(line)
                if m:
                    pc = int(m.group(1), 16)
                    continue
                m = _INS.match(line)
                if not m:
                    continue
                text = (m.group(1) + ' ' + m.group(2)).strip()
                if pc in _SITE_ADDR:
                    at[pc] = text
                # a number asked for by its place and cut to a byte (every sender of a chapter in a message does it so)
                if fn in _WIRE_FN and 0 < pc - asked <= 32 and re.match(r'clrlwi r\d+,r3,24$', text) and \
                        pc not in ws.CHAPTER_SITES[fn]:
                    bad.append('%s %08X: %s: a chapter number cut to a byte with no edit (nt_wire)' % (fn, pc, text))
                if text == 'bl 0x82592710':
                    asked = pc
                b = _BYTE.match(text)
                if b and fn in _WIDGET_FN:
                    near.setdefault(fn, {})[pc] = int(b.group(1))
                if b and int(b.group(1)) in ws.CHAPTER_FIELDS:
                    found.setdefault(fn, {})[pc] = int(b.group(1))
                pc += 4
    for fn, sites in sorted(found.items()):
        allowed = ws.CHAPTER_ALLOW.get(fn, ((), ''))[0]
        for a, off in sorted(sites.items()):
            if a not in ws.CHAPTER_SITES.get(fn, {}) and a not in allowed:
                bad.append('%s %08X: %s at +%d as a byte with no edit (wide_sites.py CHAPTER_SITES, or CHAPTER_ALLOW with its '
                           'reason)' % (fn, a, ws.CHAPTER_FIELDS[off], off))
    for fn, sites in sorted(ws.CHAPTER_SITES.items()):
        for a, kind in sorted(sites.items()):
            if a not in at:
                bad.append('%s %08X: no such instruction' % (fn, a))
            elif kind not in _NOT_FIELD and a not in _WIDGET and a not in found.get(fn, {}):
                bad.append('%s %08X (%s): %s is no access of one of the fields' % (fn, a, kind, at[a]))
    # a widget's or a list entry's own field: its offset says nothing elsewhere, but in the same function another byte
    # access at it may be the same field
    for fn, sites in sorted(near.items()):
        offsets = {sites[a] for a in _WIDGET if a in sites}
        bad += ['%s %08X: a byte at +%d, as the chapter field listed for this function, with no edit (CHAPTER_SITES and '
                '_WIDGET, or _WIDGET_ALLOW with its reason)' % (fn, a, off)
                for a, off in sorted(sites.items()) if off in offsets and a not in ws.CHAPTER_SITES[fn] and a not in _WIDGET_ALLOW]
    bad += ['_WIDGET_ALLOW names %08X, it is not there' % a for a in _WIDGET_ALLOW if not any(a in s for s in near.values())]
    for fn, (sites, _why) in ws.CHAPTER_ALLOW.items():
        bad += ['%s %08X: CHAPTER_ALLOW names it, it is not there' % (fn, a) for a in sites if a not in found.get(fn, {})]
    return bad


_SITE_ADDR = {a for s in ws.CHAPTER_SITES.values() for a in s}
_WIRE_FN = {fn for fn, s in ws.CHAPTER_SITES.items() if any(k.startswith('nt_') for k in s.values())}
_WIDGET_FN = {fn for fn, s in ws.CHAPTER_SITES.items() if any(a in _WIDGET for a in s)}


def main():
    bad = own_sources()
    if len(sys.argv) > 1:
        bad += generated(sys.argv[1])
    for b in bad:
        print('FAIL ' + b)
    n = sum(len(s) for s in ws.CHAPTER_SITES.values())
    print('check_chapters_wide: %d FAILED' % len(bad) if bad else 'check_chapters_wide: ok (%d edits in %d functions%s)' % (
        n, len(ws.CHAPTER_SITES), '' if len(sys.argv) > 1 else '; our own sources only: no generated tree'))
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main())
