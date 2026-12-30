"""Copy-ports of the Shanoa / Fuma template functions with a per-character weapon index (OPENHOD_CHAR_MODULES.md E-3;
T-recomp-fork-uuid-char-modules).

One template image (data/player/dllh<template>.dll) serves every template character of that template, but Shanoa's six
`cmplwi r11,15` and Fuma's four `cmplwi rN,144` compare the attack's weapon index with an immediate in the image's code:
the character's own weapon row (a package copy of Confodere / Getsu's sword) has another index per character. The fork
answers it per player: the functions holding the compares are ported as source and registered over the image's
functions at each load (modules_game.cpp, GuestAddressSpace::SetFunction, as the F4 answers), each compare taking the
bound character's declared `host_values.weapon_index` (modules.h Host::HostValue).

A port is the codegen's body of the function (generated/<module>/*_recomp.*.cpp) with these edits:
  - the compare's immediate -> `p.value` (the value chosen for the player at entry);
  - Fuma's wave request (`lwz r4,312(r11)`, which every template image replaces with `li r4,144`, the template's word
    patch) -> `p.wave_li ? p.wave : <the load>`, as the image's word says;
  - Shanoa's compares of the weapon's index -> through CHARMOD_WEAPON (gen_shanoa_ports.gate_edit; items/glyphw.h): a
    mod's weapon is compared as a glyph, or as the character's own weapon (`p.value`);
  - `lis` of an image address -> the same offset from the image's base `p.img` (the clone is moved to a player slot);
  - `bl` to another function of the image -> REX_CALL_INDIRECT_FUNC(p.img + its rva) (the image's own function: the
    clone's recompiled library has it at that address); the GPR save / restore helpers stay the codegen's calls;
  - `lr` values -> the plain image's addresses (p.img + its rvas). Labels and comments stay the codegen's, so that the public
    source can name these lines instead of holding them (scripts/game_copies.py).
The image the clone is built from is the plain module file (tools/charhost; the template JSON's rvas), while the fork's
generated official dllshanoa is title update 2's code (a `.dllp`), moved in places (OPENHOD_CHAR_MODULES.md §2.2 [F0]).
So each port is checked instruction by instruction against the plain image's code (the disassembly, branch offsets
relative, calls by the plain targets): any other difference fails the generator. The fork checks each loaded template image
against the plain one before it ports anything: charmod_ports_words.inc has a sum over the function's words and, one by one, only
the words that may differ (the game's code itself is not in our source).

usage (the plain images are the unpacked module files, e.g. by HoD Tools tools/bin/hodxex.exe; needs capstone):
  gen_charmod_ports.py write GENROOT FUMA_IMAGE SHANOA_IMAGE   writes charmod_ports.inc and charmod_ports_words.inc
  gen_charmod_ports.py check GENROOT FUMA_IMAGE SHANOA_IMAGE   fails when either differs from what the inputs give
GENROOT: the generated folder (holding dllfuma/ and dllshanoa/).
"""
import difflib
import glob
import os
import re
import struct
import sys

import capstone

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import gen_shanoa_ports  # noqa: E402
OUT_BODIES = os.path.join(HERE, 'charmod_ports.inc')
OUT_WORDS = os.path.join(HERE, 'charmod_ports_words.inc')

# template: its generated module folder, the image base its code was built for, the compare immediate's sites and
# stock value, the template's character-free word patches inside the ported functions (rva -> new word).
TEMPLATES = {
    'fuma': {'gen': 'dllfuma', 'base': 0x83630000, 'imm': (0x112F0, 0x1149C, 0x116B8, 0x11860), 'stock': 144,
             'words': {0x114E4: 0x38800090, 0x11704: 0x38800090, 0x118AC: 0x38800090}},
    'shanoa': {'gen': 'dllshanoa', 'base': 0x83240000,
               'imm': (0x11700, 0x11750, 0x119B4, 0x11A04, 0x11BFC, 0x11C48), 'stock': 15, 'words': {}},
}

# (template, port name, rva in the plain image, generated function, the ctrl the weapon index is asked for)
PORTS = (
    ('fuma', 'vt261', 0x112F0, 'sub_836412F0', 'ctx.r3.u32'),  # ctrl vtable 261 (r3 the ctrl, r4 the weapon index)
    ('fuma', 'st23', 0x11438, 'sub_83641438', 'REX_LOAD_U32(ctx.r3.u32 + 4)'),  # state 23's update (r3 the state)
    ('fuma', 'st24', 0x11668, 'sub_83641668', 'REX_LOAD_U32(ctx.r3.u32 + 4)'),  # state 24's update
    ('fuma', 'st25', 0x11810, 'sub_83641810', 'REX_LOAD_U32(ctx.r3.u32 + 4)'),  # state 25's update
    ('shanoa', 'st23', 0x11668, 'sub_83251680', 'REX_LOAD_U32(ctx.r3.u32 + 4)'),  # state 23's enter
    ('shanoa', 'st24', 0x118B0, 'sub_832518D8', 'REX_LOAD_U32(ctx.r3.u32 + 4)'),  # state 24's enter
    ('shanoa', 'st25', 0x11B68, 'sub_83251BA0', 'REX_LOAD_U32(ctx.r3.u32 + 4)'),  # state 25's enter
)

KIND_SAME, KIND_IMM, KIND_WORD, KIND_LIS = 0, 1, 2, 3

_NUM = re.compile(r'^-?(0x[0-9a-f]+|\d+)$')
_BRANCH_SKIP = {'blr', 'bctrl', 'bctr', 'blrl'}
_HELPER = re.compile(r'^__(save|rest)(gpr|fpr)lr_(\d+)$')
_DROPPABLE = {'cmplwi', 'cmpwi', 'cmplw', 'cmpw', 'beq', 'bne', 'blt', 'ble', 'bgt', 'bge'}
IMAGE_SIZE = 0x80000  # (both templates' images)


def word_sum(words):
    """FNV-1a 64 over the words, highest byte first (modules.h PortSum)."""
    s = 0xCBF29CE484222325
    for b in b''.join(struct.pack('>I', w) for w in words):
        s = (s ^ b) * 0x100000001B3 & 0xFFFFFFFFFFFFFFFF
    return s


def fail(msg):
    raise SystemExit('gen_charmod_ports: ' + msg)


def find_body(gendir, name):
    for f in sorted(glob.glob(os.path.join(gendir, '*_recomp.*.cpp'))):
        txt = open(f, encoding='utf8').read()
        m = re.search(r'^DEFINE_REX_FUNC\(' + re.escape(name) + r'\) \{\n(.*?)^\}\n', txt, re.S | re.M)
        if m:
            return m.group(1).replace('\r\n', '\n')
    fail('%s is not in %s' % (name, gendir))


def split_body(body):
    """-> (preamble lines, [(asm text, [statement lines])], {label: index of the instruction it precedes})."""
    pre, insns, labels = [], [], {}
    cur = None
    for line in body.split('\n'):
        if not line:
            continue
        m = re.match(r'^(loc_[0-9A-F]+):$', line)
        if m:
            labels[m.group(1)] = len(insns)
            cur = None
            continue
        if line.startswith('\t// '):
            cur = (line[4:], [])
            insns.append(cur)
            continue
        if cur is None:
            if insns:
                fail('a statement after a label and before its instruction: %r' % line)
            pre.append(line)
        else:
            cur[1].append(line)
    return pre, insns, labels


def norm(mn, ops, pc):
    """An instruction's text as comparable tokens: numbers as ints, a branch target relative to pc."""
    toks = [t for t in re.split(r'[ ,()]+', ops.strip().lower()) if t]
    out = []
    for t in toks:
        out.append(int(t, 0) if _NUM.match(t) else t)
    target = None
    if mn.startswith('b') and mn not in _BRANCH_SKIP and out and isinstance(out[-1], int):
        target = out[-1] & 0xFFFFFFFF
        out[-1] = ('rel', (target - pc) & 0xFFFFFFFF)
    return [mn] + out, target


def disasm(image, base, rva, n):
    md = capstone.Cs(capstone.CS_ARCH_PPC, capstone.CS_MODE_32 | capstone.CS_MODE_BIG_ENDIAN)
    out = []
    for i in range(n):
        w = struct.unpack_from('>I', image, rva + 4 * i)[0]
        got = list(md.disasm(image[rva + 4 * i:rva + 4 * i + 4], base + rva + 4 * i))
        out.append((w, got[0].mnemonic, got[0].op_str) if got else (w, '.word', '0x%08x' % w))
    return out


def gen_addr(name):
    return int(name[4:], 16)


def _key(mn, ops):
    """An instruction's tokens for the alignment: a branch's target left out (compared separately)."""
    toks, target = norm(mn, ops, 0)
    return repr(toks[:-1] + ['T'] if target is not None else toks)


def port(t, pname, rva, gname, ctrl, genroot, image):
    tp = TEMPLATES[t]
    pbase = tp['base']
    pfn = pbase + rva
    body = find_body(os.path.join(genroot, tp['gen']), gname)
    pre, insns, labels = split_body(body)
    g0 = gen_addr(gname)
    ng = len(insns)
    plain = disasm(image, pbase, rva, ng)  # (at most as long as the generated one: the alignment says how long)
    gkeys = [_key(*(a.strip().partition(' ')[::2])) for a, _ in insns]
    pkeys = [_key(mn, ops) for _, mn, ops in plain]
    # The alignment: the plain image's instructions must be the generated ones, in order, except that the generated
    # (title update) code may hold extra compares and conditional branches the plain one hasn't (Shanoa's weapon
    # range 137-138). Anything else fails.
    g2p = {}
    sm = difflib.SequenceMatcher(None, gkeys, pkeys, autojunk=False)
    ops = sm.get_opcodes()
    while ops and ops[-1][0] == 'insert' and ops[-1][2] == ng:  # (the plain words past the function's end)
        ops.pop()
    for op, i1, i2, j1, j2 in ops:
        if op == 'equal':
            for k in range(i2 - i1):
                g2p[i1 + k] = j1 + k
        elif op == 'delete':
            for i in range(i1, i2):
                mn = insns[i][0].strip().partition(' ')[0]
                if mn not in _DROPPABLE:
                    fail('%s %s: the generated %r is not in the plain image (only compares and conditional '
                         'branches may be left out)' % (t, pname, insns[i][0]))
        else:
            fail('%s %s: the plain image differs from the generated code: %s gen %r plain %r' % (
                t, pname, op, [insns[i][0] for i in range(i1, i2)],
                ['%X %s %s' % (rva + 4 * j, plain[j][1], plain[j][2]) for j in range(j1, j2)]))
    n = max(g2p.values()) + 1
    if sorted(g2p.values()) != list(range(n)):
        fail('%s %s: the alignment leaves plain instructions out' % (t, pname))
    if plain[n - 1][1] not in ('blr', 'b'):
        fail('%s %s: the plain function does not end with blr / b at rva 0x%X' % (t, pname, rva + 4 * (n - 1)))
    in_g = lambda a: g0 <= a < g0 + 4 * ng  # noqa: E731
    in_p = lambda a: pfn <= a < pfn + 4 * n  # noqa: E731

    def label_index(gi):  # a generated label's instruction -> the plain index (the next one kept)
        while gi < ng and gi not in g2p:
            gi += 1
        return g2p[gi] if gi < ng else None

    new_label = {}
    for lab, gi in labels.items():
        pi = label_index(gi)
        if pi is None:
            fail('%s %s: label %s after the last kept instruction' % (t, pname, lab))
        new_label[lab] = pi
    imm_sites = {a for a in tp['imm'] if rva <= a < rva + 4 * n}
    word_sites = {a: v for a, v in tp['words'].items() if rva <= a < rva + 4 * n}
    words, callees, out, used_labels = [], [], [], set()
    for gi, (gasm, stmts) in enumerate(insns):
        if gi not in g2p:
            continue
        pi = g2p[gi]
        w, pmn, pops = plain[pi]
        a = rva + 4 * pi
        gmn, _, gops = gasm.strip().partition(' ')
        _, gtarget = norm(gmn, gops, g0 + 4 * gi)
        _, ptarget = norm(pmn, pops, pbase + a)
        if (gtarget is None) != (ptarget is None):
            fail('%s %s +0x%X: a branch on one side only' % (t, pname, 4 * pi))
        if gtarget is not None:
            if in_g(gtarget) != in_p(ptarget):
                fail('%s %s +0x%X: a branch in the function on one side only' % (t, pname, 4 * pi))
            if in_g(gtarget) and label_index((gtarget - g0) // 4) != (ptarget - pfn) // 4:
                fail('%s %s +0x%X: the branch targets differ (generated %08X, plain %08X)' % (
                    t, pname, 4 * pi, gtarget, ptarget))
        kind = KIND_SAME
        if a in imm_sites:
            kind = KIND_IMM
        elif a in word_sites:
            kind = KIND_WORD
        elif (w >> 26) == 15 and ((w >> 16) & 31) == 0 and 0 <= ((w & 0xFFFF) << 16) - pbase < IMAGE_SIZE:
            kind = KIND_LIS  # lis rD,<the image's half>
        words.append((w, kind, word_sites.get(a, 0)))
        out.append((pi, '\t// ' + gasm))
        text = '\n'.join(stmts)

        for lab in re.findall(r'\bloc_[0-9A-F]+\b', text):
            if lab not in new_label:
                fail('%s %s: a jump to %s, which is no label of the function' % (t, pname, lab))
            used_labels.add(lab)
        text = re.sub(r'ctx\.lr = 0x[0-9A-F]+;', 'ctx.lr = p.img + 0x%X;' % (a + 4), text)
        call = re.search(r'\b((?:sub_[0-9A-F]+)|(?:__\w+lr_\d+))\(ctx, base\)', text)
        if call:
            if ptarget is None or in_p(ptarget):
                fail('%s %s +0x%X: a call with no call in the plain image' % (t, pname, 4 * pi))
            callee = call.group(1)
            hm = _HELPER.match(callee)
            if hm:
                # the GPR helpers: the plain target must be the same helper (its first instruction saves / loads rN)
                hw = disasm(image, pbase, ptarget - pbase, 1)[0]
                want = ('std' if hm.group(1) == 'save' else 'ld') if hm.group(2) == 'gpr' else None
                if want is None or hw[1] != want or not hw[2].startswith('r%s,' % hm.group(3)):
                    fail('%s %s +0x%X: %s, but the plain image calls %08X (%s %s)' % (
                        t, pname, 4 * pi, callee, ptarget, hw[1], hw[2]))
            else:
                prva = ptarget - pbase
                callees.append((prva, callee))
                text = re.sub(r'REX_MUSTTAIL return ' + re.escape(callee) + r'\(ctx, base\);',
                              'REX_CALL_INDIRECT_FUNC(p.img + 0x%X);\n\treturn;' % prva, text)
                text = text.replace(callee + '(ctx, base);', 'REX_CALL_INDIRECT_FUNC(p.img + 0x%X);' % prva)
            if re.search(r'\bsub_[0-9A-F]+\(', text):
                fail('%s %s +0x%X: a call left unchanged: %r' % (t, pname, 4 * pi, text))
        elif ptarget is not None and not in_p(ptarget):
            fail('%s %s +0x%X: a branch out of the function the generated code does not call' % (t, pname, 4 * pi))
        if kind == KIND_IMM:
            imm = w & 0xFFFF
            if imm != tp['stock']:
                fail('%s %s +0x%X: the compare is %d, not the stock %d' % (t, pname, 4 * pi, imm, tp['stock']))
            pat = r'(ctx\.cr\d\.Compare<u32>\(ctx\.r\d+\.u32, )%d(, ctx\.xer\);)' % imm
            text, k = re.subn(pat, r"\1p.value\2  // openhod: the character's weapon index (E-3)", text)
            if k != 1:
                fail('%s %s +0x%X: the compare statement was not found: %r' % (t, pname, 4 * pi, text))
        elif kind == KIND_WORD:
            new = word_sites[a]
            if (new >> 16) != 0x3880 or not re.fullmatch(r'\tctx\.r4\.u64 = REX_LOAD_U32\(ctx\.r11\.u32 \+ 312\);',
                                                            text):
                fail('%s %s +0x%X: the word patch is not the wave request: %r' % (t, pname, 4 * pi, text))
            text = ("\t// openhod: as the image's word (the template's li r4,%d, or the stock load)\n"
                    '\tctx.r4.u64 = p.wave_li ? static_cast<u64>(static_cast<i64>(p.wave)) : '
                    'REX_LOAD_U32(ctx.r11.u32 + 312);' % (new & 0xFFFF))
        elif kind == KIND_LIS:
            off = (((w & 0xFFFF) << 16) - pbase) & 0xFFFFFFFF
            text, k = re.subn(r'(ctx\.r\d+\.s64 = )-?\d+;',
                              lambda m: "%sstatic_cast<i32>(p.img + 0x%X);  // openhod: the image's address"
                              % (m.group(1), off), text)
            if k != 1:
                fail('%s %s +0x%X: the lis statement was not found: %r' % (t, pname, 4 * pi, text))
        if re.search(r'0x8[0-9A-Fa-f]{7}|-20\d{8}\b', text):
            fail('%s %s +0x%X: an address left in %r' % (t, pname, 4 * pi, text))
        out.append((None, text))
    # labels: before their instruction, only the ones a kept jump names
    body_lines = []
    at = {}
    for lab in sorted(used_labels):
        at.setdefault(new_label[lab], []).append(lab)
    for pi, line in out:
        body_lines += [lab + ':' for lab in at.get(pi, ())] if pi is not None else []
        body_lines.append(line)
    head = ["\t// %s %s: rva 0x%X, %d instructions: the codegen's %s, checked against the plain image%s" % (
        t, pname, rva, n, gname, '' if ng == n else ' (%d generated instructions it hasn\'t left out)' % (ng - n))]
    head += pre
    head.append('\tconst ::hod::chars::modules::PortParams p = CHARMOD_PARAMS(%s, %s);' % (t, ctrl))
    text = '\n'.join(head + body_lines) + '\n'
    if t == 'shanoa':
        text, k = gen_shanoa_ports.gate_edit(text, 'CHARMOD_WEAPON')
        if k != 9:
            fail('%s %s: %d weapon compares, not 9' % (t, pname, k))
    return text, words, callees, n


def render(genroot, images):
    bodies = ['// Generated by src/hod/chars/gen_charmod_ports.py: do not edit. The Shanoa / Fuma copy-ports '
              '(OPENHOD_CHAR_MODULES.md E-3).\n'
              '// Included by modules_ports_game.cpp (and the equivalence test) with CHARMOD_PORT(t, name), '
              'CHARMOD_PARAMS(t, ctrl) and\n// CHARMOD_WEAPON(index) defined.\n\n']
    words = ['// Generated by src/hod/chars/gen_charmod_ports.py: do not edit. What the plain images hold where the '
             'Shanoa / Fuma copy-ports go (OPENHOD_CHAR_MODULES.md E-3):\n'
             '// the words that may differ, {index, word, kind, alt}, and in kPortDefs a sum over all others.\n'
             '// kind: 1 the weapon compare (its immediate is the image\'s), 2 a template word patch '
             '(stock or `alt`), 3 lis of an image address.\n\n']
    table = []
    for t, pname, rva, gname, ctrl in PORTS:
        tp = TEMPLATES[t]
        body, ws, callees, n = port(t, pname, rva, gname, ctrl, genroot, images[t])
        bodies.append('CHARMOD_PORT(%s, %s) {\n%s}\n\n' % (t, pname, body))
        ident = '%s_%s' % (t, pname)
        words.append('inline constexpr PortWord kWords_%s[] = {\n' % ident)
        own = [(k,) + w for k, w in enumerate(ws) if w[1] != KIND_SAME]
        for k in range(0, len(own), 4):
            words.append('    ' + ' '.join('{%d, 0x%08X, %d, 0x%08X},' % x for x in own[k:k + 4]) + '\n')
        words.append('};\n')
        uniq = sorted({c[0] for c in callees})
        words.append('inline constexpr uint32_t kCallees_%s[] = {%s};\n\n' % (
            ident, ', '.join('0x%X' % c for c in uniq) if uniq else '0'))
        table.append('    {"%s", "%s", 0x%X, 0x%08X, %d, 0x%016Xull, kWords_%s, %d, kCallees_%s, %d, %d},\n' % (
            t, pname, rva, tp['base'], n, word_sum(w[0] for w in ws if w[1] == KIND_SAME), ident, len(own), ident, len(uniq),
            tp['stock']))
        # (the generated callee each plain callee stands for: the equivalence test maps them)
        bodies.append('// %s callees: %s\n\n' % (ident, ' '.join(
            '0x%X=%s' % (c, g) for c, g in sorted(set(callees))) or 'none'))
    words.append('inline constexpr PortDef kPortDefs[] = {\n' + ''.join(table) + '};\n')
    bodies.append('// The ports in kPortDefs\' order (charmod_ports_words.inc).\n#define CHARMOD_PORT_LIST(X) %s\n' % ' '.join(
        'X(%s, %s)' % (t, pname) for t, pname, _, _, _ in PORTS))
    return ''.join(bodies), ''.join(words)


def load_image(path, t):
    data = open(path, 'rb').read()
    if data[:4] == b'XEX2':
        fail('%s is an XEX: give the unpacked image (HoD Tools tools/bin/hodxex.exe)' % path)
    if data[:2] != b'MZ' or len(data) < 0x20000:
        fail('%s is not an unpacked module image' % path)
    return data


def main(argv):
    if len(argv) != 4 or argv[0] not in ('write', 'check'):
        print(__doc__)
        return 2
    genroot = argv[1]
    images = {'fuma': load_image(argv[2], 'fuma'), 'shanoa': load_image(argv[3], 'shanoa')}
    bodies, words = render(genroot, images)
    if argv[0] == 'write':
        for path, text in ((OUT_BODIES, bodies), (OUT_WORDS, words)):
            with open(path, 'w', encoding='utf8', newline='\n') as f:
                f.write(text)
            print('gen_charmod_ports: wrote %s' % path)
        return 0
    bad = 0
    for path, text in ((OUT_BODIES, bodies), (OUT_WORDS, words)):
        have = open(path, encoding='utf8').read() if os.path.exists(path) else None
        if have != text:
            print('gen_charmod_ports: %s differs: rerun write' % os.path.basename(path))
            bad += 1
    print('gen_charmod_ports: check %s' % ('FAILED' if bad else 'ok'))
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
