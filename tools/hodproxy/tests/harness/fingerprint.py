"""Host size and FNV-1a 64 of recompiled guest functions (as phase0c.py: to the next map symbol), and whether the hub's
whitelist decoder can move their first 14 bytes. usage: python fingerprint.py <exe> <map> 825BDD98 825BD700 ..."""
import re
import struct
import sys

import capstone

exe, mp, want = sys.argv[1], sys.argv[2], {a.upper() for a in sys.argv[3:]}
data = open(exe, "rb").read()
pe = struct.unpack_from("<I", data, 0x3C)[0]
nsec = struct.unpack_from("<H", data, pe + 6)[0]
opt = struct.unpack_from("<H", data, pe + 20)[0]
secs = [struct.unpack_from("<IIII", data, pe + 24 + opt + 40 * i + 8) for i in range(nsec)]
IMAGE_BASE = struct.unpack_from("<Q", data, pe + 24 + 24)[0]


def off(rva):
    for vs, va, rs, raw in secs:
        if va <= rva < va + vs:
            return raw + rva - va
    raise KeyError(hex(rva))


syms = sorted((int(m.group(3), 16), m.group(2)) for m in
              (re.match(r"\s*0001:([0-9a-f]+)\s+(\S+)\s+([0-9a-f]{16})", l) for l in open(mp, encoding="latin-1")) if m)
md = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_64)
OK_MN = {"push", "mov", "sub", "add", "lea", "movaps", "movdqa", "movapd", "xor", "nop", "and", "cmp", "shl", "shr",
         "movzx", "movsxd", "bswap", "setae", "setb", "setne", "test", "movups"}
for (a, n), (b, _) in zip(syms, syms[1:]):
    g = n[4:].upper() if n.startswith("sub_") else None
    if g not in want:
        continue
    o, size = off(a - IMAGE_BASE), b - a
    h = 0xcbf29ce484222325
    for x in data[o:o + size]:
        h = ((h ^ x) * 0x100000001b3) & 0xFFFFFFFFFFFFFFFF
    cov, why, ins = 0, [], []
    for i in md.disasm(data[o:o + 64], a):
        if cov >= 14:
            break
        ins.append(f"{i.mnemonic} {i.op_str}")
        if i.mnemonic not in OK_MN or "rip" in i.op_str:
            why.append(i.mnemonic)
        cov += i.size
    print(f"{{0x{g}, 0x{size:X}, 0x{h:016X}ull}}  entry {'OK' if not why else 'NEEDS CARE ' + ','.join(why)} | {' ; '.join(ins)}")
