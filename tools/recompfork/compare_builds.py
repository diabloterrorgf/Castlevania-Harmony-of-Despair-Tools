r"""Compare two HarmonyRecomp builds of the same code: is build B identical to build A where it matters?
Phase F1 of docs/research/RECOMP_FORK_PLAN.md ("the fork builds and boots identically"), offline part.

Checks, each printed as PASS / DIFF:
  1. generated C++ (optional, --gen-a/--gen-b): every file under the two codegen output folders byte-identical
     (the stamp file .harmonyrecomp-codegen is listed but not counted).
  2. exe sections: per PE section, raw bytes identical? Reported for reading; only a different section list or a
     moved/resized .text is counted (data sections change with the version string and source paths, and the
     function check decides about code).
  3. exe functions: every recompiled game function (sub_XXXXXXXX in A's link map) present in B's map with the same
     size, and its code identical, each at its own RVA (all game code may sit a few bytes further in B); where raw bytes differ, identical after masking the relocatable 4-byte fields
     (RIP-relative disp32, rel32 of call/jmp/jcc, .reloc'd addresses: tools/hodproxy/gen_hubmasks.py's rule, which
     is what the proxy's fingerprints use).
  4. other binaries in the install (the per-module DLLs, rexruntime.dll, TracyClient.dll): byte-identical, or the
     same function table (.pdata) with every function identical after the same masking (their data sections hold
     source-path strings whose length depends on the build folder).

usage: py -3 -I tools/recompfork/compare_builds.py INSTALL_A INSTALL_B [--gen-a DIR --gen-b DIR] [--allow-diff N]
Exit status 0 when every counted check passes (or at most N functions differ with --allow-diff), 1 otherwise.

Function-set mode (F7b P8, docs/research/FORK_SDK_NEWEST.md section 3): two codegen outputs of the same game from
different ReXGlue versions never match byte for byte, so this mode compares what must stay the same: the set of
recompiled guest functions and their boundaries (guest instruction count), per module.

usage: py -3 -I tools/recompfork/compare_builds.py --funcset GEN_A GEN_B [--allow-diff N] [--list FILE]
  GEN_A / GEN_B: codegen output roots (a fork checkout's generated/ folder, one subfolder per module), one module
  folder, or a .json written by --funcset-dump GEN OUT_JSON (to keep a reference set before codegen overwrites it).
Explained (reported, not counted): a function only in A that is one instruction long (data the older scanner took
for code); a function only in B that starts outside every A function (gap-filled code nothing reached before); a
function that is shorter in B and now ends exactly where another function of both sets starts (A ran on into it).
Counted: a module only on one side, a longer function only in A, a function only in B that starts inside an A
function (a split), and a function in both whose instruction count differs (a moved boundary).
"""
import argparse
import bisect
import hashlib
import json
import os
import re
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "hodproxy"))
import gen_hubmasks as gh  # noqa: E402  (Pe, mask_offsets, masked_fnv)


def sha(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def compare_trees(a, b):
    def files(root):
        out = {}
        for d, _, names in os.walk(root):
            for n in names:
                p = os.path.join(d, n)
                out[os.path.relpath(p, root).replace("\\", "/")] = p
        return out
    fa, fb = files(a), files(b)
    only_a = sorted(set(fa) - set(fb))
    only_b = sorted(set(fb) - set(fa))
    diff = []
    for rel in sorted(set(fa) & set(fb)):
        if os.path.getsize(fa[rel]) != os.path.getsize(fb[rel]) or sha(fa[rel]) != sha(fb[rel]):
            diff.append(rel)
    counted = [x for x in only_a + only_b + diff if not x.endswith(".harmonyrecomp-codegen")]
    print("generated: %d files in A, %d in B; only in A %d, only in B %d, differing %d"
          % (len(fa), len(fb), len(only_a), len(only_b), len(diff)))
    for x in (only_a[:5] + only_b[:5] + diff[:10]):
        print("   ", x)
    print("  %s generated C++" % ("PASS" if not counted else "DIFF"))
    return not counted


def section_names(pe):
    d = pe.data
    off = struct.unpack_from("<I", d, 0x3C)[0]
    nsec = struct.unpack_from("<H", d, off + 6)[0]
    osz = struct.unpack_from("<H", d, off + 20)[0]
    first = off + 24 + osz
    return [d[first + 40 * i:first + 40 * i + 8].rstrip(b"\0").decode("latin-1") for i in range(nsec)]


def debug_dir_range(pe):
    """File offsets [start, end) of the debug directory's entries and the data they point at (timestamps, PDB path)."""
    d = pe.data
    off = struct.unpack_from("<I", d, 0x3C)[0]
    opt = off + 24
    va, size = struct.unpack_from("<II", d, opt + 112 + 6 * 8)   # IMAGE_DIRECTORY_ENTRY_DEBUG
    spans = []
    o = pe.off(va) if va else None
    if o is not None:
        spans.append((o, o + size))
        for i in range(size // 28):
            _, _, _, _, dsize, _, raw = struct.unpack_from("<IIHHIII", d, o + 28 * i)
            if raw and dsize:
                spans.append((raw, raw + dsize))
    return spans


def compare_sections(pa, pb):
    names = section_names(pa)
    ok = True
    if names != section_names(pb):
        print("  DIFF section list: %s vs %s" % (names, section_names(pb)))
        return False
    skip = debug_dir_range(pa) + debug_dir_range(pb)
    for name, (vs, va, rs, raw), (vs2, va2, rs2, raw2) in zip(names, pa.secs, pb.secs):
        if (vs, va, rs) != (vs2, va2, rs2):
            # Only a moved code section or one with another file size is counted: sections change their exact size
            # with strings such as the version or source paths, and the function check below decides about code.
            counted = name == ".text" and (va, rs) != (va2, rs2)
            print("  %s section %-8s layout: vsize %X/%X va %X/%X rsize %X/%X%s"
                  % ("DIFF" if counted else "note", name, vs, vs2, va, va2, rs, rs2, "" if counted else " (not counted)"))
            ok &= not counted
            continue
        a, b = pa.data[raw:raw + rs], pb.data[raw2:raw2 + rs2]
        if a == b:
            print("  same section %-8s (%d bytes)" % (name, rs))
            continue
        n = sum(1 for x, y in zip(a, b) if x != y)
        only_debug = all(any(s <= raw + i < e for s, e in skip) for i, (x, y) in enumerate(zip(a, b)) if x != y)
        if only_debug:
            print("  note section %-8s: %d bytes differ, all in the debug directory / PDB path (not counted)" % (name, n))
        else:
            print("  diff section %-8s: %d of %d bytes differ" % (name, n, rs))
    return ok


mask_offsets = gh.mask_offsets   # (masks every RIP-relative disp32 since B-proxy-hubmasks-sse-riprel's fix)


def map_functions(path, pe):
    """{guest: (RVA, size)} of every sub_XXXXXXXX in a link map, in whichever code section it sits: ReXGlue v0.14 puts
    the recompiled functions in "rexguest", older builds in .text (gen_hubmasks.map_rvas reads .text only). A function
    ends at the next symbol of its section; the section's last one is left out (its end is not in the map)."""
    by_section = {}
    with open(path, encoding="latin-1") as f:
        for line in f:
            m = re.match(r"\s*([0-9a-f]{4}):[0-9a-f]+\s+(\S+)\s+([0-9a-f]{16})", line)
            if m and 1 <= int(m.group(1), 16) <= len(pe.secs):
                by_section.setdefault(int(m.group(1), 16), []).append((int(m.group(3), 16) - pe.base, m.group(2)))
    out = {}
    for syms in by_section.values():
        syms.sort()
        for (a, n), (b, _) in zip(syms, syms[1:]):
            if re.fullmatch(r"sub_[0-9A-Fa-f]{8}", n):
                out[int(n[4:], 16)] = (a, b - a)
    return out


def compare_functions(pa, pb, map_a, map_b, allow):
    """Every recompiled game function of A's map against the same function in B's map, each at its own RVA (a
    build may place all game code a few bytes further, e.g. after a longer version string in the app code)."""
    fa = map_functions(map_a, pa)
    fb = map_functions(map_b, pb)
    if len(fa) < 1000 or len(fb) != len(fa):
        print("  DIFF game functions: the maps list %d and %d sub_ functions (an empty or other map can't pass)"
              % (len(fa), len(fb)))
        return False
    missing = [g for g in fa if g not in fb]
    resized = [g for g in fa if g in fb and fb[g][1] != fa[g][1]]
    shifts = {}
    raw_diff, masked_diff = [], []
    for g, (rva, size) in fa.items():
        if g in missing or g in resized:
            continue
        rvb = fb[g][0]
        shifts[rvb - rva] = shifts.get(rvb - rva, 0) + 1
        oa, ob = pa.off(rva), pb.off(rvb)
        code_b = pb.data[ob:ob + size]
        if pa.data[oa:oa + size] == code_b:
            continue
        raw_diff.append(g)
        offs, code_a = mask_offsets(pa, rva, size)
        offs_b, _ = mask_offsets(pb, rvb, size)
        if offs != offs_b or gh.masked_fnv(code_a, offs) != gh.masked_fnv(code_b, offs):
            masked_diff.append(g)
    print("functions: %d in A's map, %d in B's; missing in B %d; resized %d; raw bytes differ %d; differ after masking %d"
          % (len(fa), len(fb), len(missing), len(resized), len(raw_diff), len(masked_diff)))
    print("  address shift B-A: %s" % ", ".join("%+#x x%d" % (k, v) for k, v in sorted(shifts.items(), key=lambda x: -x[1])[:5]))
    for g in (missing[:10] + resized[:10] + masked_diff[:20]):
        print("    sub_%08X" % g)
    bad = len(missing) + len(resized) + len(masked_diff)
    ok = bad <= allow
    print("  %s game functions" % ("PASS" if ok else "DIFF"))
    return ok


def pdata_functions(pe):
    """[(begin RVA, size)] of every function in the .pdata exception table (x64 RUNTIME_FUNCTION entries)."""
    d = pe.data
    off = struct.unpack_from("<I", d, 0x3C)[0]
    va, size = struct.unpack_from("<II", d, off + 24 + 112 + 3 * 8)   # IMAGE_DIRECTORY_ENTRY_EXCEPTION
    o = pe.off(va) if va else None
    if o is None:
        return []
    out = []
    for k in range(size // 12):
        b, e, _ = struct.unpack_from("<III", d, o + 12 * k)
        if e > b:
            out.append((b, e - b))
    return out


def same_functions(pa, pb):
    """(functions, differing after masking) for two builds of the same module: functions from .pdata, compared at the
    same RVA (raw first, then masked as in gen_hubmasks); a different function table counts every function."""
    fa, fb = pdata_functions(pa), pdata_functions(pb)
    if fa != fb or not fa:   # (no function table: nothing to compare, so a differing file can't pass)
        return len(fa), max(len(fa), 1)
    bad = 0
    for rva, size in fa:
        oa, ob = pa.off(rva), pb.off(rva)
        if pa.data[oa:oa + size] == pb.data[ob:ob + size]:
            continue
        offs, code_a = mask_offsets(pa, rva, size)
        if gh.masked_fnv(code_a, offs) != gh.masked_fnv(pb.data[ob:ob + size], offs):
            bad += 1
    return len(fa), bad


def compare_other(a, b):
    """The install's other binaries: byte-identical, or the same functions (.pdata table, masked code). Data such as
    source-path strings may differ in length between build folders, so data sections are not compared."""
    ok = True
    def dlls(folder):
        return {n for n in os.listdir(folder) if n.lower().endswith(".dll") and n.lower() != "dxgi.dll"}
    names = sorted(dlls(a))
    for n in sorted(dlls(b) - dlls(a)):
        print("  DIFF %s only in B" % n)
        ok = False
    same = code_same = 0
    for n in names:
        pa_, pb_ = os.path.join(a, n), os.path.join(b, n)
        if not os.path.isfile(pb_):
            print("  DIFF %s missing in B" % n)
            ok = False
            continue
        if sha(pa_) == sha(pb_):
            same += 1
            continue
        nf, bad = same_functions(gh.Pe(pa_), gh.Pe(pb_))
        if bad:
            print("  DIFF %s: %d of %d functions differ (or a different function table)" % (n, bad, nf))
            ok = False
        else:
            code_same += 1
    print("  %s %d other binaries: %d byte-identical, %d with identical functions (%d differ)"
          % ("PASS" if ok else "DIFF", len(names), same, code_same, len(names) - same - code_same))
    return ok


FUNC_DEF_RE = re.compile(r"^(?:DEFINE_REX_FUNC|PPC_FUNC_IMPL)\((?:__imp__)?(\w+)\)")
INSN_RE = re.compile(r"^\s+// [a-z]")   # each guest instruction is emitted once, after a comment naming it
SUB_RE = re.compile(r"^sub_([0-9A-Fa-f]{8})$")


def gen_modules(root):
    """{module name: folder} for a codegen output root (subfolders with *_recomp.*.cpp) or a single module folder."""
    def has_code(d):
        return any(re.search(r"_recomp\.\d+\.cpp$", n) for n in os.listdir(d))
    if has_code(root):
        return {os.path.basename(os.path.normpath(root)): root}
    out = {}
    for n in sorted(os.listdir(root)):
        d = os.path.join(root, n)
        if os.path.isdir(d) and has_code(d):
            out[n] = d
    return out


def gen_functions(folder):
    """{function name: guest instruction count} from one module's generated C++."""
    funcs = {}
    for n in sorted(os.listdir(folder)):
        if not re.search(r"_recomp\.\d+\.cpp$", n):
            continue
        cur = None
        with open(os.path.join(folder, n), encoding="utf-8", errors="replace") as f:
            for line in f:
                m = FUNC_DEF_RE.match(line)
                if m:
                    cur = m.group(1)
                    funcs[cur] = 0
                elif cur is not None and INSN_RE.match(line):
                    funcs[cur] += 1
    return funcs


def funcset_module(fa, fb):
    """Compares one module; returns (counted problems, explained notes) as lists of text lines."""
    counted, explained = [], []
    spans = sorted((int(SUB_RE.match(k).group(1), 16), n) for k, n in fa.items() if SUB_RE.match(k))
    starts = [a for a, _ in spans]
    reach, far = [], 0   # reach[i]: the furthest end of A functions 0..i (A functions may overlap)
    for a, n in spans:
        far = max(far, a + 4 * max(n, 1))
        reach.append(far)

    def inside_a(addr):
        i = bisect.bisect_right(starts, addr) - 1
        return i >= 0 and addr < reach[i] and addr not in fa_starts

    fa_starts = set(starts)

    for k in sorted(set(fa) - set(fb)):
        if fa[k] == 1:
            explained.append("fragment only in A: %s (1 instruction)" % k)
        else:
            counted.append("only in A: %s (%d instructions)" % (k, fa[k]))
    for k in sorted(set(fb) - set(fa)):
        m = SUB_RE.match(k)
        if not m:
            counted.append("named function only in B: %s (%d instructions)" % (k, fb[k]))
        elif inside_a(int(m.group(1), 16)):
            counted.append("only in B, splits an A function: %s (%d instructions)" % (k, fb[k]))
        else:
            explained.append("gap-filled only in B: %s (%d instructions)" % (k, fb[k]))
    both = set(fa) & set(fb)
    for k in sorted(both):
        if fa[k] != fb[k]:
            m = SUB_RE.match(k)
            end_b = "sub_%08X" % (int(m.group(1), 16) + 4 * fb[k]) if m else None
            if m and fb[k] < fa[k] and end_b in both:
                # A's body ran on into the next function's code (an alternate entry, or one instruction past a
                # configured end); B stops where that function starts and calls or falls into it.
                explained.append("ends at the next function in B: %s A %d B %d instructions (A overlapped %s)"
                                 % (k, fa[k], fb[k], end_b))
            else:
                counted.append("boundary moved: %s A %d B %d instructions" % (k, fa[k], fb[k]))
    return counted, explained


def load_funcset(path):
    """{module: {function: instruction count}} from a codegen output root, one module folder, or a --funcset-dump."""
    if path.lower().endswith(".json"):
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    return {name: gen_functions(d) for name, d in gen_modules(path).items()}


def compare_funcset(gen_a, gen_b, allow, list_file=None):
    ma, mb = load_funcset(gen_a), load_funcset(gen_b)
    if not ma or not mb:
        print("funcset: no generated modules in %s" % (gen_a if not ma else gen_b))
        return False
    if len(ma) == 1 and len(mb) == 1:   # one module each: compare them whatever their names
        mb = {next(iter(ma)): next(iter(mb.values()))}
    lines, counted_total = [], 0
    tot = {"a": 0, "b": 0, "expl": 0}
    for name in sorted(set(ma) - set(mb)):
        lines.append("%s: module only in A" % name)
        counted_total += 1
    for name in sorted(set(mb) - set(ma)):
        lines.append("%s: module only in B" % name)
        counted_total += 1
    for name in sorted(set(ma) & set(mb)):
        fa, fb = ma[name], mb[name]
        tot["a"] += len(fa)
        tot["b"] += len(fb)
        counted, explained = funcset_module(fa, fb)
        counted_total += len(counted)
        tot["expl"] += len(explained)
        if counted or explained:
            lines.append("%s: A %d B %d functions; counted %d, explained %d"
                         % (name, len(fa), len(fb), len(counted), len(explained)))
            lines.extend("    DIFF " + c for c in counted)
            lines.extend("    note " + e for e in explained)
    print("funcset: modules A %d B %d; functions A %d B %d; explained %d; counted %d"
          % (len(ma), len(mb), tot["a"], tot["b"], tot["expl"], counted_total))
    shown = 0
    for ln in lines:
        if not ln.startswith("    note") or shown < 40:
            if ln.startswith("    note"):
                shown += 1
            print("  " + ln)
    if shown >= 40:
        print("  (notes cut; --list FILE writes them all)")
    if list_file:
        with open(list_file, "w", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")
    ok = counted_total <= allow
    print("  %s function set and boundaries" % ("PASS" if ok else "DIFF"))
    return ok


def named(folder, now, before):
    """The file under its name of today, or the one of builds before 1.0.0."""
    path = os.path.join(folder, now)
    return path if os.path.isfile(path) else os.path.join(folder, before)


def main():
    if "--funcset-dump" in sys.argv[1:]:
        dp = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
        dp.add_argument("--funcset-dump", nargs=2, metavar=("GEN", "OUT_JSON"), required=True)
        gen, out = dp.parse_args().funcset_dump
        data = load_funcset(gen)
        if not data:
            print("funcset: no generated modules in %s" % gen)
            sys.exit(1)
        with open(out, "w", encoding="utf-8") as f:
            json.dump(data, f, sort_keys=True)
        print("funcset: %d modules, %d functions -> %s" % (len(data), sum(len(v) for v in data.values()), out))
        sys.exit(0)
    if "--funcset" in sys.argv[1:]:
        fp = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
        fp.add_argument("--funcset", action="store_true")
        fp.add_argument("gen_a")
        fp.add_argument("gen_b")
        fp.add_argument("--allow-diff", type=int, default=0)
        fp.add_argument("--list")
        fa = fp.parse_args()
        ok = compare_funcset(fa.gen_a, fa.gen_b, fa.allow_diff, fa.list)
        print("RESULT", "PASS" if ok else "DIFF")
        sys.exit(0 if ok else 1)
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("a")
    ap.add_argument("b")
    ap.add_argument("--gen-a")
    ap.add_argument("--gen-b")
    ap.add_argument("--allow-diff", type=int, default=0)
    args = ap.parse_args()
    ok = True
    if args.gen_a and args.gen_b:
        ok &= compare_trees(args.gen_a, args.gen_b)
    exe_a = named(args.a, "OpenHoD.exe", "harmonyrecomp.exe")
    exe_b = named(args.b, "OpenHoD.exe", "harmonyrecomp.exe")
    pa, pb = gh.Pe(exe_a), gh.Pe(exe_b)
    print("exe: A %s (%d bytes), B %s (%d bytes)" % (sha(exe_a)[:16], len(pa.data), sha(exe_b)[:16], len(pb.data)))
    if pa.data == pb.data:
        print("  PASS exe byte-identical")
    else:
        ok &= compare_sections(pa, pb)
        ok &= compare_functions(pa, pb, named(args.a, "OpenHoD.map", "harmonyrecomp.map"),
                                named(args.b, "OpenHoD.map", "harmonyrecomp.map"), args.allow_diff)
    ok &= compare_other(args.a, args.b)
    print("RESULT", "PASS" if ok else "DIFF")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
