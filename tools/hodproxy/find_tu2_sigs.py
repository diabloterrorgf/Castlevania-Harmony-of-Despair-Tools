"""Finds the title update 2 (TU2) starts and fingerprints of the base-player functions `charhost.h` base_template checks
(the state-object constructor and TryHurt) in the six modules the game patches with a .dllp: soma, charlotte, shanoa,
jonathan, alucard, axearmor. The game runs the patched code (the SDK applies data/player_dll/<module>.dllp when it loads
the module), so a base player of those six never matched the plain image's fingerprints (FAIL EM2, 2026-12-03).

Nothing in the checkout applies a .dllp, so the TU2 words are rebuilt: the plain image's words (hodlib.xexclone) with
each relative branch re-aimed at the target the TU2 recompile names (recomps/gamefiles/code/generated/dll<name>,
one `// <instruction>` comment per guest word) and each `addi` immediate taken from it (TryHurt's word 65: a code
address, moved by the same shift). Every rebuilt word is then disassembled at its TU2 address (capstone) and must equal
the recompile's comment for that address, so the result is the TU2 code itself. The start is the one TU2 address whose
run of comments matches the plain function (branch targets and lis/addi immediates aside).

usage: py -3 -I tools/hodproxy/find_tu2_sigs.py [--check | --selftest] [--words <header>]   (--check: exit 1 unless gen_charhost.TU2
       matches; --selftest: the method on maria/richter/julius, no .dllp, must give back their plain fingerprints;
       --words: write work/behaviour_dev/out/test_tu2_words.h, test_charhost's vectors: game code, never committed)
needs capstone and the older PC build checkout (HarmonyRecomp assets + generated).
"""
import json
import os
import re
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(ROOT, "tools"))
sys.path.insert(0, HERE)
from hodlib import gamefiles, xexclone   # noqa: E402
from charhost import template as T    # noqa: E402
import gen_charhost as G              # noqa: E402

MODULES = ("soma", "charlotte", "shanoa", "jonathan", "alucard", "axearmor")
FACTS = ("ctor", "tryhurt")


def recomp_asm(name):
    """{guest address: instruction text} from the TU2 recompile's comments."""
    path = os.path.join(gamefiles.RECOMPILED, "dll" + name, "harmonyrecomp_recomp.0.cpp")
    asm, cur = {}, None
    with open(path, encoding="utf-8", errors="replace") as f:
        for line in f:
            m = re.match(r"DEFINE_REX_FUNC\(sub_([0-9A-F]{8})\)", line)
            if m:
                cur = int(m.group(1), 16)
            elif cur is not None:
                m = re.match(r"\t// (.*)$", line)
                if m:
                    asm[cur] = m.group(1).strip()
                    cur += 4
    return asm


def norm(s):
    s = re.sub(r"\s+", "", s.lower())
    s = re.sub(r"(-?)0x([0-9a-f]+)", lambda m: str(int(m.group(1) + m.group(2), 16)), s)
    return s.replace("cr0,", "")


def is_rel_branch(w):
    return (w >> 26) in (16, 18) and not (w & 2)


def loose(text, w):
    """The text without what may differ between the two versions: a branch target, a lis/addi immediate."""
    if is_rel_branch(w):
        return re.sub(r"-?[0-9]+$", "", text)
    if (w >> 26) in (14, 15):
        return text.rsplit(",", 1)[0]
    return text


def main(argv):
    import capstone
    md = capstone.Cs(capstone.CS_ARCH_PPC, capstone.CS_MODE_32 | capstone.CS_MODE_BIG_ENDIAN)

    def dis(w, a):
        ins = list(md.disasm(struct.pack(">I", w), a))
        return norm(ins[0].mnemonic + " " + ins[0].op_str) if ins else ".long%d" % w

    # --selftest: the same rebuild over modules with no .dllp (their recompile is the plain code) must give back each
    # function's plain rva and fingerprint
    selftest = "--selftest" in argv
    plain, found, vectors = {}, {}, {}
    for name in (("maria", "richter", "julius") if selftest else MODULES):
        t = T.load(name)
        base = int(t["module"]["image_base"], 16)
        path = T.default_module(t)   # (the plain module, its sha256 checked)
        if not path:
            raise SystemExit("%s: the plain module is not in the checkout" % name)
        with open(path, "rb") as f:
            image = xexclone.unpack_bytes(f.read(), name)
        asm = recomp_asm(name)
        found[name] = {}
        for fact in FACTS:
            rva, words = G.EXTRA[name][fact]
            pw = [struct.unpack_from(">I", image, rva + 4 * i)[0] for i in range(words)]
            pk = [loose(dis(w, base + rva + 4 * i), w) for i, w in enumerate(pw)]
            cands = [a for a in sorted(asm) if all(
                a + 4 * i in asm and loose(norm(asm[a + 4 * i]), pw[i]) == pk[i] for i in range(words))]
            if len(cands) != 1:
                raise SystemExit("%s %s: %d TU2 candidates" % (name, fact, len(cands)))
            a = cands[0]
            tw = []
            for i, w in enumerate(pw):
                c = norm(asm[a + 4 * i])
                if is_rel_branch(w):
                    d = (int(re.search(r"(-?[0-9]+)$", c).group(1)) - (a + 4 * i)) & 0xFFFFFFFF
                    w = (w & 0xFC000003) | (d & 0x03FFFFFC) if (w >> 26) == 18 else (w & 0xFFFF0003) | (d & 0xFFFC)
                elif (w >> 26) == 14:
                    w = (w & 0xFFFF0000) | (int(c.rsplit(",", 1)[1]) & 0xFFFF)
                if dis(w, a + 4 * i) != c:
                    raise SystemExit("%s %s word %d: rebuilt %s, TU2 %s" % (name, fact, i, dis(w, a + 4 * i), c))
                tw.append(w)
            blob = b"".join(struct.pack(">I", w) for w in tw)
            found[name][fact] = (a - base, words, T.code_sig(blob, 0, words))
            plain[(name, fact)] = (rva, words, T.code_sig(image, rva, words))
            vectors[(name, fact)] = (pw, tw)
            print("%-9s %-8s plain 0x%05X -> TU2 0x%05X (%+d) sig %016X" % (
                name, fact, rva, a - base, a - base - rva, found[name][fact][2]))
    if selftest:
        bad = [k for k in plain if plain[k] != found[k[0]][k[1]]]
        print("selftest: %s" % ("FAIL %s" % bad if bad else "the rebuild gives back all %d plain fingerprints" % len(plain)))
        return 1 if bad else 0
    if "--words" in argv:   # (the offline harness's vectors: Soma's plain and TU2 words, test_charhost.cpp)
        out = argv[argv.index("--words") + 1]
        lines = ["// test_tu2_words.h: generated by tools/hodproxy/find_tu2_sigs.py --words (DO NOT EDIT): Soma's",
                 "// state-object constructor and TryHurt, plain image words and the rebuilt TU2 words (base_template test)",
                 "#pragma once", "#include <cstdint>"]
        for fact in FACTS:
            pw, tw = vectors[("soma", fact)]
            for tag, ws in (("plain", pw), ("tu2", tw)):
                lines.append("static const uint32_t kSoma_%s_%s[%d] = {" % (fact, tag, len(ws)))
                lines += ["    " + ", ".join("0x%08X" % w for w in ws[i:i + 8]) + "," for i in range(0, len(ws), 8)]
                lines.append("};")
        with open(out, "w", encoding="utf-8", newline="\n") as f:
            f.write("\n".join(lines) + "\n")
        print("wrote %s" % out)
    if "--check" in argv:
        if found != G.TU2:
            print("gen_charhost.TU2 differs from the TU2 code")
            return 1
        print("gen_charhost.TU2 matches the TU2 code")
    else:
        print(json.dumps({n: {k: [hex(v[0]), v[1], "0x%016X" % v[2]] for k, v in d.items()} for n, d in found.items()}))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
