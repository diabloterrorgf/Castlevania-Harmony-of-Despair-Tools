r"""Generate tools/hodproxy/hubmasks.h: the AOB-style fingerprints of every game function the HoD proxy hooks or checks
(features.h's hub hooks and hodproxy.cpp's Extended collision table), from HarmonyRecomp v0.6.0's harmonyrecomp.exe and its
link map.

Why: the raw FNV-1a over a host function also hashes its address fields, and those move between builds of the same code
from different folders. On a player's Setup build (0.5.0's report) the recompiled code sat at the same addresses but the
runtime's import stubs after it moved by 16 bytes, so every rel32 call into them changed (21 of the 47 functions); a
build whose data moves would change RIP-relative fields the same way. Masked here:
  - RIP-relative displacements (disp32 of [rip+x]),
  - rel32 of call / jmp / jcc,
  - absolute addresses the .reloc table covers (DIR64: 8 bytes),
each as 4-byte fields; the proxy zeroes those bytes in a copy and hashes that (hubmasks::masked_fnv).

usage: python -I tools/hodproxy/gen_hubmasks.py [--exe EXE --map MAP] [--check OTHER_EXE [--check-map MAP]]
  --check: compare another build of the same code with the table: masked fingerprints must match. Functions are read
  at the RVAs of the other build's map (--check-map, default its .map next to it), else at the table's RVAs."""
import argparse
import hashlib
import os
import re
import struct
import sys

import capstone
from capstone import x86

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "tools"))
from hodlib import gamefiles  # noqa: E402
DEF_EXE = gamefiles.STOCK_EXE   # (the table is the stock v0.6.0 build's)
DEF_MAP = os.path.join(gamefiles.STOCK, "harmonyrecomp.map")
IMAGE = os.path.join(ROOT, "work", "re", "default_image.bin")   # (the game's TU2 guest image, from 0x82000000)
FUNCS = os.path.join(ROOT, "work", "re", "funcs.txt")           # (its function starts, one hex address a line)
IMAGE_BASE = 0x82000000
OUT = os.path.join(HERE, "hubmasks.h")


class Pe:
    def __init__(self, path):
        self.data = open(path, "rb").read()
        d = self.data
        pe = struct.unpack_from("<I", d, 0x3C)[0]
        nsec = struct.unpack_from("<H", d, pe + 6)[0]
        opt = pe + 24
        osz = struct.unpack_from("<H", d, pe + 20)[0]
        self.base = struct.unpack_from("<Q", d, opt + 24)[0]
        self.secs = [struct.unpack_from("<IIII", d, opt + osz + 40 * i + 8) for i in range(nsec)]   # vsize, va, rsize, raw
        rdir = struct.unpack_from("<II", d, opt + 112 + 5 * 8)   # IMAGE_DIRECTORY_ENTRY_BASERELOC
        self.relocs = set()
        va, size = rdir
        o, end = self.off(va), None
        if o is not None:
            end = o + size
            while o < end:
                page, block = struct.unpack_from("<II", d, o)
                if block < 8:
                    break
                for i in range((block - 8) // 2):
                    e = struct.unpack_from("<H", d, o + 8 + 2 * i)[0]
                    if e >> 12 == 10:   # IMAGE_REL_BASED_DIR64
                        self.relocs.add(page + (e & 0xFFF))
                o += block

    def off(self, rva):
        for vs, va, rs, raw in self.secs:
            if va <= rva < va + max(vs, rs):
                return raw + rva - va
        return None


def fnv(b):
    h = 0xcbf29ce484222325
    for x in b:
        h = ((h ^ x) * 0x100000001b3) & 0xFFFFFFFFFFFFFFFF
    return h


def masked_fnv(code, offs):
    b = bytearray(code)
    for o in offs:
        b[o:o + 4] = b"\0\0\0\0"
    return fnv(bytes(b))


def mask_offsets(pe, rva, size):
    """4-byte fields to ignore in the function at rva (offsets from its start)."""
    o = pe.off(rva)
    code = pe.data[o:o + size]
    md = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_64)
    md.detail = True
    offs = set()
    pos = 0
    while pos < size:
        got = False
        for ins in md.disasm(code[pos:], rva + pos):
            got = True
            start = ins.address - rva
            # A RIP-relative operand always carries a disp32 at disp_offset. Capstone 5.0.7's disp_size is 2 for some
            # SSE ones (e.g. paddq xmm0, [rip+x]), so it isn't used (B-proxy-hubmasks-sse-riprel); the field's bytes
            # must read back as the operand's displacement instead.
            rip = [op for op in ins.operands if op.type == x86.X86_OP_MEM and op.mem.base == x86.X86_REG_RIP]
            if rip:
                f = start + ins.disp_offset
                assert ins.disp_offset and f + 4 <= start + ins.size and \
                    struct.unpack_from("<i", code, f)[0] == rip[0].mem.disp, \
                    "%X %s %s: RIP displacement not at disp_offset %d" % (ins.address, ins.mnemonic, ins.op_str,
                                                                         ins.disp_offset)
                offs.add(f)
            if ins.group(capstone.CS_GRP_JUMP) or ins.group(capstone.CS_GRP_CALL):
                if ins.imm_size == 4 and any(op.type == x86.X86_OP_IMM for op in ins.operands):
                    offs.add(start + ins.imm_offset)
            pos = start + ins.size
        if not got:   # (bytes capstone can't decode, e.g. a jump table: skip one)
            pos += 1
    for r in pe.relocs:
        if rva <= r < rva + size:
            offs.update({r - rva, r - rva + 4})
    return sorted(x for x in offs if 0 <= x and x + 4 <= size), code


FORK_ROW = r'\{"[\w-]+", 0x([0-9A-Fa-f]{8}), 0, 0, '


def fork_targets():
    """The functions only OpenHoD hooks (features.h rows with size 0 and sum 0): no code of the exe to check, but the
    game's own."""
    return {int(g, 16) for g in re.findall(FORK_ROW, open(os.path.join(HERE, "features.h"), encoding="utf-8").read())}


def targets():
    feats = open(os.path.join(HERE, "features.h"), encoding="utf-8").read()
    feats = re.sub(FORK_ROW, "", feats)   # (fork_targets)
    rows = re.findall(r'\{"[\w-]+", 0x([0-9A-Fa-f]{8}), 0x([0-9A-Fa-f]+), 0x([0-9A-Fa-f]{16})ull', feats)
    loose = re.findall(r'\{"[\w-]+", 0x', feats)   # (every hook row, as rows finds them: one in another form would be skipped)
    assert len(rows) == len(loose), "features.h: %d hook rows, %d parsed" % (len(loose), len(rows))
    cpp = open(os.path.join(HERE, "hodproxy.cpp"), encoding="utf-8").read()
    cs = cpp[cpp.index("kCsFuncs[8] = {"):]
    cs = cs[:cs.index("};")]
    rows += re.findall(r"\{0x([0-9A-Fa-f]{8}), 0x([0-9A-Fa-f]+), 0x([0-9A-Fa-f]{16})ull\}", cs)
    out = {}
    for g, s, f in rows:
        out[int(g, 16)] = (int(s, 16), int(f, 16))
    return out


def map_rvas(path, base):
    syms = sorted((int(m.group(3), 16), m.group(2)) for m in
                  (re.match(r"\s*0001:([0-9a-f]+)\s+(\S+)\s+([0-9a-f]{16})", l) for l in open(path, encoding="latin-1"))
                  if m)
    return {int(n[4:], 16): (a - base, b - a) for (a, n), (b, _) in zip(syms, syms[1:]) if n.startswith("sub_")}


def guest_code(addrs):
    """{guest: (size, FNV-1a 64)} of each function's PowerPC code in the TU2 image: from its start (which must be a
    function start of funcs.txt) to the next function start."""
    img = open(IMAGE, "rb").read()
    starts = sorted({int(l, 16) for l in open(FUNCS, encoding="ascii") if l.strip()})
    idx = {a: i for i, a in enumerate(starts)}
    out = {}
    for g in addrs:
        assert g in idx and idx[g] + 1 < len(starts), "sub_%08X is not a function start of funcs.txt" % g
        size = starts[idx[g] + 1] - g
        o = g - IMAGE_BASE
        assert 0 < size < 0x10000 and o + size <= len(img), "sub_%08X: guest size 0x%X" % (g, size)
        out[g] = (size, fnv(img[o:o + size]))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--exe", default=DEF_EXE)
    ap.add_argument("--map", default=DEF_MAP)
    ap.add_argument("--check", default="")
    ap.add_argument("--check-map", default="", help="the --check exe's map (default: its .map next to it, if any)")
    a = ap.parse_args()
    pe = Pe(a.exe)
    funcs = map_rvas(a.map, pe.base)
    want = targets()
    table = []
    for g in sorted(want):
        size, raw = want[g]
        rva, msize = funcs[g]
        assert msize == size, "sub_%08X: the map says 0x%X bytes, the table 0x%X" % (g, msize, size)
        offs, code = mask_offsets(pe, rva, size)
        assert fnv(code) == raw, "sub_%08X: the raw fingerprint isn't this exe's" % g
        table.append((g, rva, size, masked_fnv(code, offs), offs))
    fork = sorted(fork_targets() - set(want))
    guest = guest_code(sorted(want) + fork)
    if a.check:
        other = Pe(a.check)
        # Each function at its own RVA in the other build (from its map, if it has one): a build may place all game
        # code a few bytes further (e.g. the hodfork's longer version string, +0x20).
        assert not a.check_map or os.path.isfile(a.check_map), "--check-map: no file %s" % a.check_map
        cmap = a.check_map or os.path.splitext(a.check)[0] + ".map"
        ofuncs = map_rvas(cmap, other.base) if os.path.isfile(cmap) else None
        bad = 0
        for g, rva, size, mf, offs in table:
            if ofuncs is not None:
                assert g in ofuncs and ofuncs[g][1] == size, "sub_%08X: not in %s at 0x%X bytes" % (g, cmap, size)
                rva = ofuncs[g][0]
            o = other.off(rva)
            code = other.data[o:o + size]
            raw_ok = fnv(code) == want[g][1]
            ok = masked_fnv(code, offs) == mf
            bad += not ok
            print("sub_%08X raw %s masked %s" % (g, "match" if raw_ok else "DIFF ", "match" if ok else "DIFF"))
        print("%d of %d functions differ after masking" % (bad, len(table)))
        sys.exit(1 if bad else 0)
    sha = hashlib.sha256(pe.data).hexdigest()[:16]
    lines = ["// hubmasks.h: GENERATED by tools/hodproxy/gen_hubmasks.py from HarmonyRecomp v0.6.0's harmonyrecomp.exe",
             "// (sha256 %s...) and its map: do not edit. Per hooked or checked game function, the FNV-1a 64 of its host" % sha,
             "// code with its relocatable 4-byte fields zeroed (RIP-relative disp32, rel32 of call/jmp/jcc, .reloc'd absolute",
             "// addresses), and those fields' offsets: a build of the same code from another folder (other address",
             "// displacements) gives the same masked fingerprint (0.5.1). Also each function's guest (PowerPC) code in the",
             "// game's title update 2 image (work/re/default_image.bin, to the next function start of funcs.txt): its size",
             "// and FNV-1a 64, the same in every build of v0.6.0 (hub.h's guest check at the first chain call).",
             "#pragma once",
             "#include <cstdint>",
             "#include <cstring>",
             "",
             "namespace hubmasks {",
             "struct Entry {",
             "  uint32_t guest, size;",
             "  uint64_t fnv;           // masked",
             "  uint32_t n;",
             "  const uint16_t* offs;   // the 4-byte fields zeroed before hashing",
             "  uint32_t gsize;         // the guest code: bytes from the function's start, and their FNV-1a 64",
             "  uint64_t gfnv;",
             "};"]
    for g, rva, size, mf, offs in table:
        body = ", ".join("0x%X" % o for o in offs) or "0"
        lines.append("static const uint16_t k%08X[] = {%s};" % (g, body))
    lines.append("static const Entry kEntries[] = {")
    for g, rva, size, mf, offs in table:
        lines.append("    {0x%08X, 0x%X, 0x%016Xull, %d, k%08X, 0x%X, 0x%016Xull}," % ((g, size, mf, len(offs), g) + guest[g]))
    if fork:
        lines.append("    // (hooked by OpenHoD only: the game's own code, no exe's)")
    for g in fork:
        lines.append("    {0x%08X, 0, 0, 0, nullptr, 0x%X, 0x%016Xull}," % ((g,) + guest[g]))
    lines += ["};",
              "inline const Entry* find(uint32_t guest) {",
              "  for (const Entry& e : kEntries)",
              "    if (e.guest == guest) return &e;",
              "  return nullptr;",
              "}",
              "// FNV-1a 64 of p[0..e.size) with e's fields read as zero (p must be readable for e.size bytes)",
              "inline uint64_t masked_fnv(const uint8_t* p, const Entry& e) {",
              "  uint64_t h = 0xcbf29ce484222325ull;",
              "  uint32_t k = 0;",
              "  for (uint32_t i = 0; i < e.size; i++) {",
              "    while (k < e.n && e.offs[k] + 4u <= i) k++;",
              "    bool zero = k < e.n && e.offs[k] <= i && i < e.offs[k] + 4u;",
              "    if (!zero && k + 1 < e.n && e.offs[k + 1] <= i && i < e.offs[k + 1] + 4u) zero = true;",
              "    h = (h ^ (zero ? 0u : p[i])) * 0x100000001b3ull;",
              "  }",
              "  return h;",
              "}",
              "}  // namespace hubmasks",
              ""]
    open(OUT, "w", encoding="utf-8", newline="\n").write("\n".join(lines))
    print("wrote", OUT, len(table), "functions,", sum(len(t[4]) for t in table), "masked fields,",
          sum(v[0] for v in guest.values()), "bytes of guest code")


if __name__ == "__main__":
    main()
