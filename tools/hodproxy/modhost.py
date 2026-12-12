r"""Read a recompiled module's host DLL (recomps/wrexxial/game/harmonyrecomp_DLL_<name>.dll) without loading it: the PE
sections, the unwind table (function sizes), the code, and the guest -> host function map that ReXModule_Register builds
(mov edx, guest; lea r8, [rip+host]; call SetFunction). Used by test_modsites.py and work/proxy_dev/test_hub.py. Read only."""
import struct


class Dll:
    def __init__(self, path):
        self.d = d = open(path, "rb").read()
        pe = struct.unpack_from("<I", d, 0x3C)[0]
        nsec = struct.unpack_from("<H", d, pe + 6)[0]
        opt = struct.unpack_from("<H", d, pe + 20)[0]
        self.secs = [struct.unpack_from("<IIIII", d, pe + 24 + opt + 40 * i + 8) for i in range(nsec)]   # vsize, va, rsize, raw, (flags next)
        self.secs = [(s[0], s[1], s[2], s[3]) for s in self.secs]
        self.flags = [struct.unpack_from("<I", d, pe + 24 + opt + 40 * i + 36)[0] for i in range(nsec)]
        self.pe = pe
        dd = pe + 24 + 112
        self.export = struct.unpack_from("<II", d, dd)
        self.pdata = struct.unpack_from("<II", d, dd + 3 * 8)

    def off(self, rva):
        for vs, va, rs, raw in self.secs:
            if va <= rva < va + max(vs, rs):
                return raw + rva - va
        return None

    def export_rva(self, name):
        eo = self.off(self.export[0])
        nn = struct.unpack_from("<I", self.d, eo + 24)[0]
        fn, no, oo = struct.unpack_from("<III", self.d, eo + 28)
        for i in range(nn):
            nm = struct.unpack_from("<I", self.d, self.off(no + 4 * i))[0]
            o = self.off(nm)
            if self.d[o:o + len(name) + 1] == name.encode() + b"\0":
                ordn = struct.unpack_from("<H", self.d, self.off(oo + 2 * i))[0]
                return struct.unpack_from("<I", self.d, self.off(fn + 4 * ordn))[0]
        return None

    def sizes(self):
        """{begin rva: end rva} of the unwind table (.pdata)"""
        o, n = self.off(self.pdata[0]), self.pdata[1] // 12
        return {b: e for b, e, _ in (struct.unpack_from("<III", self.d, o + 12 * i) for i in range(n))}

    def text(self):
        """(rva, bytes) of the executable sections"""
        return [(va, self.d[raw:raw + min(vs, rs)]) for (vs, va, rs, raw), f in zip(self.secs, self.flags) if f & 0x20000000]


def entries(path):
    """{guest: host rva} from ReXModule_Register: mov edx, guest / lea r8, [rip + host] / call, until its ret.
    Also returns the rva of each lea (so that a scan for references to a host function can leave them out)."""
    import capstone
    dll = Dll(path)
    rva = dll.export_rva("ReXModule_Register")
    md = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_64)
    md.detail = True
    o = dll.off(rva)
    out, leas = {}, []
    host = guest = None
    for ins in md.disasm(dll.d[o:o + 0x40000], rva):
        if ins.mnemonic == "ret":
            break
        if ins.mnemonic == "lea" and ins.op_str.startswith("r8, [rip"):
            host = ins.address + ins.size + ins.operands[1].mem.disp
            leas.append(ins.address)
        elif ins.mnemonic == "mov" and ins.op_str.startswith("edx, 0x"):
            guest = int(ins.op_str.split(", ")[1], 16)
        elif ins.mnemonic == "call" and host is not None and guest is not None:
            out.setdefault(guest, []).append(host)
            host = guest = None
    return dll, out, leas


