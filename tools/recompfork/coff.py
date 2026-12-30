"""Reads COFF object files (Windows): their functions and data with what they refer to. Used to show that two compiles made the same
machine code (small_headers.py), and to look for the game's translated code in a file (pc_clean.py)."""
import bisect
import hashlib
import struct

CODE = ("rexguest", ".text", ".rdata", ".data", ".bss")


class Coff:
    def __init__(self, data):
        self.data = data
        if data[:4] == b"\0\0\xff\xff":   # (more than 65,279 sections)
            count, at, symbols = struct.unpack_from("<III", data, 44)
            first, self.big = 56, True
        else:
            count, = struct.unpack_from("<H", data, 2)
            at, symbols = struct.unpack_from("<II", data, 8)
            first, self.big = 20 + struct.unpack_from("<H", data, 16)[0], False
        size = 20 if self.big else 18
        self.strings = at + symbols * size
        self.symbols, i = {}, 0   # {index: (name, value, section from 1, class)}
        while i < symbols:
            o = at + i * size
            section, = struct.unpack_from("<i" if self.big else "<h", data, o + 12)
            self.symbols[i] = (self._name(data[o:o + 8]), struct.unpack_from("<I", data, o + 8)[0], section, data[o + size - 2])
            i += 1 + data[o + size - 1]
        self.sections = []   # [(name, bytes, [(offset, symbol, type)])]
        for k in range(count):
            o = first + k * 40
            name = data[o:o + 8].rstrip(b"\0").decode()
            if name.startswith("/"):
                name = self._string(int(name[1:]))
            length, start, relocations, _, n, _, flags = struct.unpack_from("<IIIIHHI", data, o + 16)
            begin = 0
            if flags & 0x01000000 and n == 0xFFFF:   # (the first one holds the real count)
                n, begin = struct.unpack_from("<I", data, relocations)[0], 1
            self.sections.append((name, data[start:start + length] if start else b"",
                                  [struct.unpack_from("<IIH", data, relocations + r * 10) for r in range(begin, n)]))

    def _string(self, at):
        return self.data[self.strings + at:self.data.index(b"\0", self.strings + at)].decode()

    def _name(self, raw):
        return raw.rstrip(b"\0").decode() if raw[:4] != b"\0\0\0\0" else self._string(struct.unpack("<I", raw[4:])[0])

    def _target(self, index):
        """What a relocation points at: a name others can see, else the bytes there."""
        name, value, section, kind = self.symbols[index]
        if section == 0 or kind == 2:
            return name
        where, data, _ = self.sections[section - 1]
        return "%s:%s" % (where, hashlib.sha1(data[value:value + 32]).hexdigest())

    def content(self):
        """{name: (its bytes, ((offset, type, what it refers to), ...))} of everything other files can see."""
        out = {}
        for number, (name, data, relocations) in enumerate(self.sections, 1):
            if name.split("$")[0] not in CODE:
                continue
            at = {}
            for n, value, section, kind in self.symbols.values():
                if section == number and kind == 2:
                    at.setdefault(value, []).append(n)
            refs = sorted((o, t, self._target(s)) for o, s, t in relocations)
            starts = sorted(at)
            for i, start in enumerate(starts):
                end = starts[i + 1] if i + 1 < len(starts) else len(data)
                own = refs[bisect.bisect_left(refs, (start,)):bisect.bisect_left(refs, (end,))]
                names = at[start]
                out[next((n for n in names if n.startswith("__imp__")), names[0])] = (
                    data[start:end].rstrip(b"\xcc\x90"), tuple((o - start, t, what) for o, t, what in own))
        return out


def content(path):
    with open(path, "rb") as f:
        return Coff(f.read()).content()
