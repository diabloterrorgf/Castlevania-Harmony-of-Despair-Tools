r"""Print features.h's kModSpecs rows (hub late hooks, feature "wide-maps"): the official DLC bosses' functions that
unpack a host-packed point (enemyclone.WIDE_POINTS), each with its guest check: gwords = the function's words to the
next function start (the older PC build's generated PPCFuncMappings, harmonyrecomp_init.cpp) and gsig = code_sig over them
(FNV-1a 64 over the big-endian words, opcode-15 immediates masked: hodai_engine.cpp code_sig, hub.h code_sig), read
from the user's own DLC module images (enemyclone.unpack). Read-only.

0x8BF00000 is shared by DLL_Ryukotsu, DLL_Region, DLL_PsBeel and DLL_FcDracula; the last three are listed too, to show
that 0x8BF11800 is not a function start there.

usage: python -I tools/hodproxy/gen_modsites.py"""
import os
import re
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "tools"))
from hodlib import customenemies, enemyclone, library  # noqa: E402
from hodlib import gamefiles  # noqa: E402

GEN = gamefiles.RECOMPILED
# (base, guest): the row's display name; the order is wmap::kModSites'
NAMES = {("DLL_FCdeath", 0x88393018): "Grim Reaper sickle spot",
         ("DLL_FCdeath", 0x883923E8): "Grim Reaper hop",
         ("DLL_FuDokugan", 0x89192C68): "Decapiclops move",
         ("DLL_FCbigbat", 0x88A922B0): "Phantom Bat hop",
         ("DLL_FCmedusa", 0x88B12088): "Queen Medusa hop",
         ("DLL_FCmummy", 0x88B922F0): "Mummy Man hop",
         ("DLL_FCnomi", 0x888933D0): "Hunchback hop",
         ("DLL_FCfranc", 0x88A12350): "The Creature hop",
         ("DLL_Ryukotsu", 0x8BF11800): "Ryukotsuki record"}
SHARED = {0x8BF11800: ("DLL_Region", "DLL_PsBeel", "DLL_FcDracula")}


def code_sig(img, ib, a, n):
    h = 0xCBF29CE484222325
    for i in range(n):
        w = struct.unpack(">I", img[a - ib + 4 * i:a - ib + 4 * i + 4])[0]
        if (w >> 26) == 15:
            w &= 0xFFFF0000
        for b in (24, 16, 8, 0):
            h = ((h ^ ((w >> b) & 0xFF)) * 1099511628211) & 0xFFFFFFFFFFFFFFFF
    return h


def starts(mod):
    t = open(os.path.join(GEN, mod.lower(), "harmonyrecomp_init.cpp"), encoding="utf-8").read()
    return sorted(int(x, 16) for x in re.findall(r"\{ 0x([0-9A-Fa-f]{8}), sub_", t))


def sites():
    """(base, kind, guest, at) in WIDE_POINTS order"""
    out = []
    for base, pts in enemyclone.WIDE_POINTS.items():
        for p in pts:
            out.append((base, p[0], p[1], p[2] if len(p) > 2 else 0))
    return out


def main():
    folders = customenemies.package_folders(library.CONTENT)
    cache = {}

    def image(mod):
        if mod not in cache:
            try:
                _, dlc = customenemies.base_record(mod, folders)
                src = os.path.join(dlc, "dll", "enemy", mod + ".dll")
                xex = open(src, "rb").read()
                cache[mod] = (enemyclone.image_base(xex), bytes(enemyclone.unpack(src)), starts(mod))
            except Exception as e:   # noqa: BLE001 (a DLC not installed, a generated folder missing)
                print("// %s: %s" % (mod, e), file=sys.stderr)
                cache[mod] = None
        return cache[mod]

    bad = 0
    for i, (mod, kind, fn, at) in enumerate(sites()):
        c = image(mod)
        if not c:
            bad += 1
            continue
        ib, img, st = c
        if fn not in st:
            print("// %s %08X: not a function start in its generated code" % (mod, fn), file=sys.stderr)
            bad += 1
            continue
        k = st.index(fn)
        if k + 1 >= len(st):
            print("// %s %08X: the last function (no next start)" % (mod, fn), file=sys.stderr)
            bad += 1
            continue
        words = (st[k + 1] - fn) // 4
        name = NAMES.get((mod, fn), "%s %s" % (mod, kind))
        print('    {"wide-maps", "%s.dll", 0x%08X, %d, 0x%016Xull, 50, &wmap::mod_site<%d>, "%s (wide maps)", '
              '"dlc-modules"},   // %s +%d' % (mod.lower(), fn, words, code_sig(img, ib, fn, words), i, name, kind, at))
        for other in SHARED.get(fn, ()):
            o = image(other)
            if o and fn in o[2]:
                print("// warning: %08X is a function start in %s too" % (fn, other), file=sys.stderr)
                bad += 1
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
