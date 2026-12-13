"""Source check of "only my AI" (mode 2) for base-game classes: the proxy's tables against the tools' and the game.

- kReplace's classes are customenemies.BASE_GAME_REPLACE, and their loop tables are BASE_GAME_LOOPS;
- a kReplace class without collision of its own (kNoCollision) is a flyer, one with collision is not;
- kHiddenStart's classes are kReplace classes with show_at_start (hodai_exe.h only holds a show it would make);
- kStartWrite's classes are kReplace classes, each site word is the TU2 image's (work/re/default_image.bin; skipped
  when the image is not there), and its "from" is not its "to";
- kDmSync's classes are kReplace classes in kHiddenStart, flagged TF_DM in kTurn (and only they), and its and
  kDmShared's and kDmLook's words are the image's (bl_word(pc, target) computed).
docs/research/ai_copies/*_MODE2.md, AI_ENGINE_SHARED_RULES.md section 4.

Run: python -I tools/hodproxy/test_replace_classes.py
"""
import os
import re
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(ROOT, "tools"))
from hodlib import customenemies as CE  # noqa: E402

SRC = os.path.join(HERE, "bcxclasses.h")   # (the tables moved out of hodproxy.cpp: plan 9g)
IMAGE = os.path.join(ROOT, "work", "re", "default_image.bin")
BASE = 0x82000000


def table(text, name):
    m = re.search(r"static const \w+(?: const)? " + re.escape(name) + r"\[\] = \{(.*?)\n\};", text, re.S)
    if not m:
        m = re.search(r"static const char\* const " + re.escape(name) + r"\[\] = \{(.*?)\};", text, re.S)
    if not m:
        raise SystemExit("FAIL: %s not found in bcxclasses.h" % name)
    return re.sub(r"//[^\n]*", "", m.group(1))


def main():
    text = open(SRC, encoding="utf-8").read()
    fails = []

    replace = {}
    for m in re.finditer(r'\{"(\w+)",\s*(true|false),\s*(true|false),\s*\{([^}]*)\}\}', table(text, "kReplace")):
        loops = [int(v) for v in m.group(4).split(",")]
        if len(loops) != 16:
            fails.append("kReplace %s: %d loop flags, not 16" % (m.group(1), len(loops)))
        replace[m.group(1)] = (m.group(2) == "true", m.group(3) == "true", loops)
    hidden = re.findall(r'"(\w+)"', table(text, "kHiddenStart"))
    nocoll = set(re.findall(r'"(\w+)"', table(text, "kNoCollision")))

    if set(replace) != set(CE.BASE_GAME_REPLACE):
        fails.append("kReplace %s != BASE_GAME_REPLACE %s" % (sorted(replace), sorted(CE.BASE_GAME_REPLACE)))
    for name, (flyer, show, loops) in replace.items():
        want = {i: v for i, v in enumerate(loops) if v >= 0}
        if CE.BASE_GAME_LOOPS.get(name) != want:
            fails.append("%s: BASE_GAME_LOOPS %s != kReplace %s" % (name, CE.BASE_GAME_LOOPS.get(name), want))
        if flyer != (name in nocoll):
            fails.append("%s: flyer %s but %s kNoCollision" % (name, flyer, "in" if name in nocoll else "not in"))
    for name in hidden:
        if name not in replace or not replace[name][1]:
            fails.append("kHiddenStart %s: not a kReplace class with show_at_start" % name)

    img = open(IMAGE, "rb").read() if os.path.exists(IMAGE) else None
    sw_text = table(text, "kStartWrite")
    starts = list(re.finditer(r'\{"(\w+)",\s*(0x[0-9A-Fa-f]+),\s*(\w+),\s*(\w+),\s*\{(.*?\})\s*\}(?:,\s*(\w+)\s*)?\},?\s*(?=\{"|$)',
                              sw_text, re.S))
    if len(starts) != sw_text.count('{"'):
        fails.append("kStartWrite: %d entries parsed of %d" % (len(starts), sw_text.count('{"')))
    words = 0
    for m in starts:
        name, frm, to = m.group(1), int(m.group(3), 0), int(m.group(4), 0)
        if name not in replace:
            fails.append("kStartWrite %s: not a kReplace class" % name)
        if frm == to:
            fails.append("kStartWrite %s: from == to" % name)
        sites = re.findall(r"\{(0x[0-9A-Fa-f]+),\s*(0x[0-9A-Fa-f]+)u?\}", m.group(5))
        if not sites:
            fails.append("kStartWrite %s: no sites" % name)
        for at, word in sites:
            if img is None:
                continue
            got = struct.unpack_from(">I", img, int(at, 16) - BASE)[0]
            words += 1
            if got != int(word, 16):
                fails.append("kStartWrite %s: %s holds %08X, not %s" % (name, at, got, word))

    def bl_word(pc, target):
        return 0x48000001 | ((target - pc) & 0x03FFFFFC)
    consts = {"kFnDmLatch": None, "kFnDmStep": None}
    for k in consts:
        m = re.search(k + r"\s*=\s*(0x[0-9A-Fa-f]+)", text)
        consts[k] = int(m.group(1), 16) if m else None
        if m is None:
            fails.append("%s not found" % k)

    def word_of(w):
        m = re.fullmatch(r"bl_word\((0x[0-9A-Fa-f]+),\s*(\w+)\)", w.strip())
        if m:
            t = consts.get(m.group(2)) if not m.group(2).startswith("0x") else int(m.group(2), 16)
            return bl_word(int(m.group(1), 16), t) if t is not None else None
        return int(w.strip().rstrip("u"), 0)
    site_re = r"\{(0x[0-9A-Fa-f]+),\s*(bl_word\([^)]*\)|0x[0-9A-Fa-f]+u?|0)\}"
    dm_text = table(text, "kDmSync")
    dm = re.findall(r'\{"(\w+)",\s*\{(.*?\})\}\}', dm_text, re.S)
    if len(dm) != dm_text.count('{"') or not dm:
        fails.append("kDmSync: %d entries parsed of %d" % (len(dm), dm_text.count('{"')))
    tf_dm = set(re.findall(r'\{"(\w+)",\s*CI::\w+,[^{]*?TF_DM', table(text, "kTurn")))
    if tf_dm != {n for n, _ in dm}:
        fails.append("kTurn TF_DM %s != kDmSync %s" % (sorted(tf_dm), sorted(n for n, _ in dm)))
    dm_sites = [("kDmShared", s) for s in re.findall(site_re, table(text, "kDmShared"))]
    look = re.findall(site_re, table(text, "kDmLook"))   # (the part looks: T-em-ai-dm-part-looks)
    if len(look) != 11:
        fails.append("kDmLook: %d sites, not 11" % len(look))
    dm_sites += [("kDmLook", s) for s in look]
    for name, body in dm:
        if name not in replace or name not in hidden:
            fails.append("kDmSync %s: not a kReplace class in kHiddenStart" % name)
        ss = re.findall(site_re, body)
        if len(ss) != 11:
            fails.append("kDmSync %s: %d sites, not 11" % (name, len(ss)))
        dm_sites += [(name, s) for s in ss]
    dm_words = 0
    for name, (at, w) in dm_sites:
        want = word_of(w)
        if want is None:
            fails.append("%s %s: word %s not understood" % (name, at, w))
            continue
        if img is None:
            continue
        got = struct.unpack_from(">I", img, int(at, 16) - BASE)[0]
        dm_words += 1
        if got != want:
            fails.append("%s: %s holds %08X, not %08X" % (name, at, got, want))
    words += dm_words

    print("kReplace %d classes, kHiddenStart %d, kStartWrite %d (%s)"
          % (len(replace), len(hidden), len(starts),
             "%d site words checked in the image" % words if img else "image not there: words skipped"))
    for f in fails:
        print("FAIL:", f)
    print("PASS" if not fails else "%d FAIL" % len(fails))
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
