"""Map the zombie module's functions to their copies in every other dll_* module.

Static, reads only Dojutsu's generated recompiled sources:
    external/Harmony-of-Despair/generated/<module>/harmonyrecomp_recomp.*.cpp

Method
  1. Each DEFINE_REX_FUNC(sub_ADDR) body is turned into its list of PPC instructions (the `// insn` comments).
  2. The list is normalised so that a body copied to another image base compares equal:
       - branch targets inside the function  -> offset from the function start ("@+0x1C")
       - branch targets outside the function -> "EXT"  (callee checked in step 4)
       - `lis/addis rX,IMM` whose high half points into the module's image -> "HI"
       - the low half used with such a register (addi/lwz/lfs/stw... rY,LO(rX)) -> "LO"
     Everything else (registers, struct offsets, constants) must match exactly.
  3. Bodies are hashed. A zombie function maps to the function in module M with the same hash when that hash
     occurs the same number of times in both modules; several equal bodies (tiny getters, stubs) are paired in
     address order, since the linker keeps the library's order.
  4. Callees are then checked: for every matched pair, the list of `bl` targets (in order) must map pairwise
     through the matches already made; pairs whose callees disagree are dropped, and ambiguous hashes (several
     bodies equal, e.g. one-instruction getters) are resolved by their position among callers' callee lists.
     Repeated until stable.
  5. A zombie function is "shared by all" when every other module has a match for it.

Usage
  python re_map_library.py [--root <generated dir>] [--ref dll_fczombi] [--out map.tsv] [--names names.tsv]
  Output: TSV, one row per zombie function: zombie_addr, then one column per module (address or "-").
  --names: optional TSV "addr<TAB>name" (zombie addresses) to add a name column.
"""
import argparse, glob, hashlib, os, re, sys
from collections import defaultdict

DEF_ROOT = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "external", "Harmony-of-Despair", "generated")

FUNC_RE = re.compile(r"^DEFINE_REX_FUNC\((\w+)\)")
INSN_RE = re.compile(r"^\s*//\s+(\S+)\s*(.*)$")
BRANCH_OPS = re.compile(r"^b[a-z]*[+-]?$")  # b, bl, beq, bne, bdnz, ... (not blr/bctr handled: no target)
LOAD_STORE = re.compile(r"^(l|st)[bhwdf][a-z]*$|^lwa$|^addi$|^addic\.?$|^la$")


def image_info(moddir):
    base = size = None
    with open(os.path.join(moddir, "harmonyrecomp_pch.h"), encoding="utf-8", errors="replace") as f:
        for line in f:
            m = re.match(r"#define REX_IMAGE_BASE(?:_BUILT)? (0x[0-9A-Fa-f]+)", line)
            if m: base = int(m.group(1), 16)
            m = re.match(r"#define REX_IMAGE_SIZE (0x[0-9A-Fa-f]+)", line)
            if m: size = int(m.group(1), 16)
    return base, size


def parse_module(moddir):
    """-> {name: [(op, args), ...]} in file order, and {name: start_addr}"""
    funcs = {}
    cur = None
    for path in sorted(glob.glob(os.path.join(moddir, "harmonyrecomp_recomp.*.cpp"))):
        with open(path, encoding="utf-8", errors="replace") as f:
            for line in f:
                m = FUNC_RE.match(line)
                if m:
                    cur = m.group(1); funcs[cur] = []; continue
                if cur is None: continue
                m = INSN_RE.match(line)
                if m:
                    funcs[cur].append((m.group(1), m.group(2).replace(" ", "")))
    return funcs


def func_addr(name):
    m = re.match(r"sub_([0-9A-Fa-f]+)$", name)
    return int(m.group(1), 16) if m else None


def to_int(s):
    s = s.strip()
    try:
        return int(s, 16) if s.lower().startswith(("0x", "-0x")) else int(s)
    except ValueError:
        return None


def normalise(name, insns, base, size, ends):
    """-> (normalised tuple, [call targets])"""
    start = func_addr(name)
    end = ends.get(name)
    hi_regs = set()
    out, calls = [], []
    for op, args in insns:
        parts = args.split(",") if args else []
        if BRANCH_OPS.match(op) and parts:
            tgt = to_int(parts[-1])
            if tgt is not None and tgt > 0x1000:
                pre = parts[:-1]
                if start is not None and end is not None and start <= tgt < end:
                    t = "@+0x%X" % (tgt - start)
                else:
                    t = "EXT"
                    if op in ("bl", "b"): calls.append(tgt)
                out.append((op, ",".join(pre + [t]))); continue
        if op in ("lis", "addis") and len(parts) >= 2:
            imm = to_int(parts[-1])
            if imm is not None:
                hi = (imm & 0xFFFF) << 16
                if base <= hi < base + size + 0x10000 or (base - 0x10000) <= hi < base + size:
                    out.append((op, parts[0] + ",HI")); hi_regs.add(parts[0]); continue
            hi_regs.discard(parts[0])
            out.append((op, args)); continue
        if LOAD_STORE.match(op) and len(parts) >= 2:
            m = re.match(r"^(-?\w+)\((r\d+)\)$", parts[-1])
            if m and m.group(2) in hi_regs:
                parts = parts[:-1] + ["LO(%s)" % m.group(2)]
                out.append((op, ",".join(parts)))
                if not op.startswith("st") and parts[0] in hi_regs and parts[0] != m.group(2):
                    hi_regs.discard(parts[0])
                continue
            if op in ("addi", "addic", "addic.") and len(parts) == 3 and parts[1] in hi_regs:
                out.append((op, "%s,%s,LO" % (parts[0], parts[1])))
                if parts[0] != parts[1]: hi_regs.add(parts[0])
                continue
        # any other write to a register drops it from hi_regs (first operand of non-store ops)
        if parts and not op.startswith("st") and not op.startswith("cmp") and parts[0] in hi_regs:
            hi_regs.discard(parts[0])
        out.append((op, args))
    # loose form: constant-pool loads may sit at other offsets inside .rdata in another module; mask the
    # displacement of every load/store whose base register was EVER derived from an image high half here
    ever = set()
    for op, args in out:
        p = args.split(",")
        if args.endswith(",HI") or args.endswith(",LO"): ever.add(p[0])
    loose = []
    for op, args in out:
        m = re.match(r"^(.*,)?(-?\w+)\((r\d+)\)$", args)
        if m and m.group(3) in ever and op.startswith(("lf", "stf", "lw", "lh", "lb")):
            args = (m.group(1) or "") + "K(%s)" % m.group(3)
        loose.append((op, args))
    return tuple(out), calls, tuple(loose)


def load(moddir):
    base, size = image_info(moddir)
    funcs = parse_module(moddir)
    named = sorted((func_addr(n), n) for n in funcs if func_addr(n) is not None)
    ends = {}
    for i, (a, n) in enumerate(named):
        ends[n] = named[i + 1][0] if i + 1 < len(named) else a + 4 * len(funcs[n]) + 4
    norm, calls, h, hl = {}, {}, {}, {}
    for n, ins in funcs.items():
        t, c, lo = normalise(n, ins, base, size, ends)
        norm[n] = t; calls[n] = c
        h[n] = hashlib.sha1(repr(t).encode()).hexdigest()
        hl[n] = hashlib.sha1(repr(lo).encode()).hexdigest()
    return dict(base=base, size=size, funcs=funcs, norm=norm, calls=calls, hash=h, hashl=hl,
                addr2name={func_addr(n): n for n in funcs if func_addr(n) is not None})


LOOSE = set()


def match(ref, oth):
    """-> {ref_name: oth_name}"""
    by_h_ref, by_h_oth = defaultdict(list), defaultdict(list)
    for n, hh in ref["hash"].items(): by_h_ref[hh].append(n)
    for n, hh in oth["hash"].items(): by_h_oth[hh].append(n)
    m = {}
    for hh, rl in by_h_ref.items():
        ol = by_h_oth.get(hh, [])
        if len(rl) == len(ol):
            # equal bodies, same count in both modules: the linker kept the library's order, pair by address
            for r, o in zip(sorted(rl, key=lambda x: (func_addr(x) or 0, x)), sorted(ol, key=lambda x: (func_addr(x) or 0, x))):
                m[r] = o
    # pass 2 (loose): bodies equal except constant-pool displacements, among functions still unmatched
    inv = set(m.values())
    lr, lo = defaultdict(list), defaultdict(list)
    for n, hh in ref["hashl"].items():
        if n not in m: lr[hh].append(n)
    for n, hh in oth["hashl"].items():
        if n not in inv: lo[hh].append(n)
    for hh, rl in lr.items():
        ol = lo.get(hh, [])
        if len(rl) == len(ol):
            for r, o in zip(sorted(rl, key=lambda x: (func_addr(x) or 0, x)), sorted(ol, key=lambda x: (func_addr(x) or 0, x))):
                m[r] = o; LOOSE.add((r, o))
    # propagate through call lists: resolve ambiguous bodies and check consistency
    for _ in range(10):
        changed = False
        inv = {v: k for k, v in m.items()}
        for rn, on in list(m.items()):
            rc, oc = ref["calls"][rn], oth["calls"][on]
            if len(rc) != len(oc): continue
            for ra, oa in zip(rc, oc):
                rcn, ocn = ref["addr2name"].get(ra), oth["addr2name"].get(oa)
                if rcn is None or ocn is None: continue
                if rcn in m:
                    continue
                if ocn in inv: continue
                if ref["hash"][rcn] == oth["hash"][ocn] or ref["hashl"][rcn] == oth["hashl"][ocn]:
                    m[rcn] = ocn; inv[ocn] = rcn; changed = True
        if not changed: break
    # drop pairs whose callees disagree with the map
    bad = set()
    for rn, on in m.items():
        rc, oc = ref["calls"][rn], oth["calls"][on]
        for ra, oa in zip(rc, oc):
            rcn, ocn = ref["addr2name"].get(ra), oth["addr2name"].get(oa)
            if rcn in m and m[rcn] != ocn: bad.add(rn)
    for b in bad: m.pop(b, None)
    return m


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=DEF_ROOT)
    ap.add_argument("--ref", default="dll_fczombi")
    ap.add_argument("--out", default=None)
    ap.add_argument("--names", default=None)
    ap.add_argument("--modules", default="dll_*", help="glob of module folders to compare")
    a = ap.parse_args()
    mods = sorted(os.path.basename(p) for p in glob.glob(os.path.join(a.root, a.modules)) if os.path.isdir(p))
    ref = load(os.path.join(a.root, a.ref))
    names = {}
    if a.names and os.path.exists(a.names):
        for line in open(a.names, encoding="utf-8"):
            p = line.rstrip("\n").split("\t")
            if len(p) >= 2: names[int(p[0], 16)] = p[1]
    maps = {}
    for md in mods:
        if md == a.ref: continue
        maps[md] = match(ref, load(os.path.join(a.root, md)))
        print("%-20s %4d / %d matched" % (md, len(maps[md]), len(ref["funcs"])), file=sys.stderr)
    others = [m for m in mods if m != a.ref]
    shared_all = [n for n in ref["funcs"] if all(n in maps[m] for m in others)]
    strict_all = [n for n in shared_all if not any((n, maps[m][n]) in LOOSE for m in others)]
    print("in every module with strictly equal bodies: %d; needing the loose (constant-pool) form somewhere: %d"
          % (len(strict_all), len(shared_all) - len(strict_all)), file=sys.stderr)
    print("modules compared: %d (+ %s); reference functions: %d; in every module: %d"
          % (len(others), a.ref, len(ref["funcs"]), len(shared_all)), file=sys.stderr)
    out = open(a.out, "w", encoding="utf-8") if a.out else sys.stdout
    out.write("\t".join(["zombie", "name", "n_modules"] + others) + "\n")
    for n in sorted(ref["funcs"], key=lambda x: (func_addr(x) or 0, x)):
        ad = func_addr(n)
        row = [n, names.get(ad, ""), str(sum(1 for m in others if n in maps[m]))]
        row += [maps[m].get(n, "-") for m in others]
        out.write("\t".join(row) + "\n")


if __name__ == "__main__":
    main()
