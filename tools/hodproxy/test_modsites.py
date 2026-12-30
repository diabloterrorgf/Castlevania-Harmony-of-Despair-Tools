r"""Offline checks of the wide-maps DLC rows (hub late hooks: features.h wmap::kModSites, kModSpecs and the two module-load
rows on the exe) against their sources:
  1. kModSites / kModSpecs agree with each other and with hodlib/enemyclone.WIDE_POINTS (guest, kind, offset, module file,
     template index, the same order);
  2. the two trigger rows (826565F0 / 826565A8) are in kSpecs with part "dlc-modules" and hodproxy.cpp passes kModSpecs to
     hub::boot;
  3. gsig / gwords of each row against the user's DLC images (enemyclone.unpack; skipped when a DLC is not installed);
  4. the host functions in recomps/gamefiles/stock_v060/game/harmonyrecomp_DLL_<name>.dll (skipped when a DLL is not there): the entry of
     each guest function is found by parsing ReXModule_Register (mov edx, guest; lea r8, [rip+host]; call), is unique
     among the module's entries, has a size of its own in the unwind table (>= 14), is called only by direct E8 calls (and
     the one lea in ReXModule_Register), and starts with a prologue hub.h's decoder accepts (work/proxy_dev/out/
     test_hub.exe decode; the lengths are also compared with capstone: work/proxy_dev/test_hub.py calls entries()).
usage: python -I tools/hodproxy/test_modsites.py"""
import os
import re
import struct
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "tools"))
sys.path.insert(0, HERE)
from modhost import Dll, entries  # noqa: E402,F401
from hodlib import customenemies, enemyclone, library  # noqa: E402
from hodlib import gamefiles  # noqa: E402

GAME = gamefiles.STOCK   # (the sites are the stock v0.6.0 build's)
HUB_EXE = os.path.join(ROOT, "work", "proxy_dev", "out", "test_hub.exe")
fails = 0
skips = []


def check(cond, what):
    global fails
    print(("ok   " if cond else "FAIL ") + what)
    fails += not cond


# ---- 1. features.h
feats = open(os.path.join(HERE, "features.h"), encoding="utf-8").read()
m = re.search(r"kModSites\[\] = \{(.*?)\n\};", feats, re.S)
sites = [(int(a, 16), k, int(b)) for a, k, b in re.findall(r"\{(0x[0-9A-Fa-f]{8}), (kModSpot|kModMove), (\d+)\}", m.group(1))]
m = re.search(r"kModSpecs\[\] = \{(.*?)\n\};", feats, re.S)
rows = re.findall(r'\{"wide-maps", "(dll_\w+\.dll)", (0x[0-9A-Fa-f]{8}), (\d+), (0x[0-9A-Fa-f]{16})ull, (\d+), '
                  r'&wmap::mod_site<(\d+)>, "([^"]+)", "dlc-modules"\}', m.group(1))
rows = [(f, int(g, 16), int(w), int(s, 16), int(o), int(i), nm) for f, g, w, s, o, i, nm in rows]
check(len(sites) == 9 and len(rows) == 9, "kModSites and kModSpecs have 9 rows each (%d, %d)" % (len(sites), len(rows)))
check(len(re.findall(r"\{\"wide-maps\", \"dll_", m.group(1))) == len(rows), "every kModSpecs row is a wide-maps row the check reads")
check([r[5] for r in rows] == list(range(len(rows))), "kModSpecs rows are mod_site<0..n-1> in order")
wp = []
for base, pts in enemyclone.WIDE_POINTS.items():
    for p in pts:
        wp.append((base, p[1], "kModSpot" if p[0] == "spot" else "kModMove", p[2] if len(p) > 2 else 0))
check([(g, k, a) for _, g, k, a in wp] == sites, "kModSites == enemyclone.WIDE_POINTS (guest, kind, offset; same order)")
check([(b.lower() + ".dll", g) for b, g, _, _ in wp] == [(r[0], r[1]) for r in rows],
      "kModSpecs' module file and guest == WIDE_POINTS' (same order)")
check(all(r[2] > 0 and r[4] == 50 for r in rows), "every row has a guest check (words) and order 50")
check(len({(r[0], r[1]) for r in rows}) == len(rows), "no function is listed twice")
check(all(s[1] == "kModMove" and s[2] > 0 or s[1] == "kModSpot" and s[2] == 0 for s in sites), "kModSpot rows have offset 0, kModMove rows an offset")
specs_part = re.findall(r'\{"wide-maps", (0x826565F0|0x826565A8), (0x130), (0x[0-9A-F]{16})ull, 50, &wmap::module_load, "[^"]+", nullptr, "dlc-modules"\}', feats)
check(sorted(x[0] for x in specs_part) == ["0x826565A8", "0x826565F0"], "the two module-load trigger rows are in kSpecs, part dlc-modules")
cpp = open(os.path.join(HERE, "hodproxy.cpp"), encoding="utf-8").read()
check("features::kModSpecs" in cpp, "hodproxy.cpp passes features::kModSpecs to hub::boot")
check(len(set(r[0] for r in rows) - {"dll_fcdeath.dll"}) == 7, "8 modules: Grim Reaper twice, the other 7 once")

# ---- 3. gsig against the user's DLC images
import gen_modsites as gm  # noqa: E402

folders = customenemies.package_folders(library.CONTENT)
cache = {}


def image(mod):
    if mod not in cache:
        try:
            _, dlc = customenemies.base_record(mod, folders)
            src = os.path.join(dlc, "dll", "enemy", mod + ".dll")
            cache[mod] = (enemyclone.image_base(open(src, "rb").read()), bytes(enemyclone.unpack(src)), gm.starts(mod))
        except Exception as e:   # noqa: BLE001
            cache[mod] = None
            skips.append("%s: %s" % (mod, e))
    return cache[mod]


gs_done = 0
for (base, g, kind, at), r in zip(wp, rows):
    c = image(base)
    if not c:
        continue
    ib, img, st = c
    k = st.index(g) if g in st else -1
    ok = k >= 0 and k + 1 < len(st) and (st[k + 1] - g) // 4 == r[2] and gm.code_sig(img, ib, g, r[2]) == r[3]
    check(ok, "gwords / gsig of %s %08X match its DLC image" % (base, g))
    gs_done += 1
if gs_done < len(rows):
    print("skip: gsig of %d rows (DLC image not present: %s)" % (len(rows) - gs_done, "; ".join(sorted(set(skips)))[:200]))

# ---- 4. the host functions
out_entries = {}   # (file, guest) -> (path, host rva, size)
have = 0
for base, g, kind, at in wp:
    path = os.path.join(GAME, "harmonyrecomp_%s.dll" % base)
    if not os.path.exists(path):
        continue
    if base not in out_entries:
        dll, ents, leas = entries(path)
        out_entries[base] = (dll, ents, leas, path)
    dll, ents, leas, path = out_entries[base]
    hs = ents.get(g)
    check(hs is not None and len(hs) == 1, "%s %08X: one SetFunction in ReXModule_Register (%s)" % (base, g, hs and len(hs)))
    if not hs:
        continue
    host = hs[0]
    others = [gg for gg, l in ents.items() if gg != g and host in l]
    check(not others, "%s %08X: its host function is nobody else's entry" % (base, g))
    sz = dll.sizes()
    size = sz.get(host, 0) - host
    check(sz.get(host) is not None and size >= 14, "%s %08X: an unwind entry of its own, %d bytes" % (base, g, size))
    have += 1

if have:
    # references to each host entry, by a linear sweep of the code: calls (E8), other branches, RIP-relative operands
    import capstone
    md = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_64)
    md.detail = True
    from capstone import x86
    for base in out_entries:
        dll, ents, leas, path = out_entries[base]
        want = {ents[g][0]: g for bb, g, _, _ in wp if bb == base and g in ents and len(ents[g]) == 1}
        refs = {h: {"call": 0, "other": []} for h in want}
        for va, code in dll.text():
            for ins in md.disasm(code, va):
                tgt = None
                if ins.group(capstone.CS_GRP_JUMP) or ins.group(capstone.CS_GRP_CALL):
                    if ins.operands and ins.operands[0].type == x86.X86_OP_IMM:
                        tgt = ins.operands[0].imm
                elif ins.operands:
                    for op in ins.operands:
                        if op.type == x86.X86_OP_MEM and op.mem.base == x86.X86_REG_RIP:
                            tgt = ins.address + ins.size + op.mem.disp
                if tgt in refs:
                    if ins.mnemonic == "call" and ins.bytes[0] == 0xE8:
                        refs[tgt]["call"] += 1
                    elif ins.address not in leas:
                        refs[tgt]["other"].append("%x %s %s" % (ins.address, ins.mnemonic, ins.op_str))
        for h, g in want.items():
            r = refs[h]
            check(r["call"] > 0 and not r["other"], "%s %08X: %d direct E8 calls, no other reference%s"
                  % (base, g, r["call"], " (%r)" % r["other"][:3] if r["other"] else ""))
    # the decoder (hub.h insn_len, the harness's decode mode) on each entry's first 14 bytes
    if os.path.exists(HUB_EXE):
        with tempfile.TemporaryDirectory() as td:
            res = {}
            for base, (dll, ents, leas, path) in out_entries.items():
                lst = os.path.join(td, base + ".txt")
                with open(lst, "w") as f:
                    for g, hs in ents.items():
                        if len(hs) == 1 and any(bb == base and gg == g for bb, gg, _, _ in wp):
                            f.write("%08X %x 20\n" % (g, dll.off(hs[0])))
                got = subprocess.run([HUB_EXE, "decode", path, lst], capture_output=True, text=True, timeout=60).stdout.splitlines()
                for l in got:
                    n, r = l.split(" ", 1)
                    res[(base, int(n, 16))] = r
            for base, g, kind, at in wp:
                if (base, g) in res:
                    check(not res[(base, g)].startswith("refused"), "%s %08X: the decoder accepts its prologue (%s)" % (base, g, res[(base, g)]))
    else:
        print("skip: the decoder check (build work/proxy_dev/build_dev.cmd for out/test_hub.exe)")
else:
    print("skip: host function checks (recomps/gamefiles/stock_v060/game/harmonyrecomp_DLL_*.dll not present)")

print("test_modsites: %s" % ("FAILED %d" % fails if fails else "all passed"))
sys.exit(1 if fails else 0)
