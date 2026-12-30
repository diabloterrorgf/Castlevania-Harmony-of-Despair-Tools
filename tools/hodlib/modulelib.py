"""The host library of a module, per system: its file name, what it imports and exports, and which build of the SDK it
belongs to (docs/research/PLATFORMS_PLAN.md §2 G2). Reads Windows libraries (PE, with pefile) and Linux and Android ones
(64-bit ELF, read here). macOS and iOS (Mach-O) are not read yet.

Used by enemymodule.py and playermodule.py (building), enemyproxy.py (hodmods/modules.txt) and
tools/recompfork/write_stamp.py (openhod.json), which runs on its own: no imports from the other tools but buildtarget.

The build of an SDK library, as modules.txt and openhod.json name it ("stamp"):
  Windows          "<TimeDateStamp> <SizeOfImage>", 8 hex digits each, from the PE header
  Linux, Android   "id:<hex>", the GNU build id its linker wrote
The game reads the same from the library it runs (the fork's src/hod/platform/librarybuild.h)."""
import os
import struct

from . import buildtarget

DEFAULT = buildtarget.DEFAULT
# The target's library names: (before the name, after it)
NAMES = {"windows": ("", ".dll"), "linux": ("lib", ".so"), "android": ("lib", ".so"),
         "macos": ("lib", ".dylib"), "ios": ("lib", ".dylib")}


# This PC's own system: the libraries the tools build, keep and install here are named for it.
HOST = buildtarget.host() if buildtarget.host().partition("-")[0] in NAMES else DEFAULT
# Where a Linux system keeps the libraries every program shares (libc, libm, libstdc++)
SYSTEM_DIRS = ("/lib/x86_64-linux-gnu", "/usr/lib/x86_64-linux-gnu", "/lib/aarch64-linux-gnu", "/usr/lib/aarch64-linux-gnu",
               "/lib64", "/usr/lib64", "/lib", "/usr/lib")


class LibraryError(ValueError):
    pass


def library_file(name, target=DEFAULT):
    """The file name of the library `name` on `target`: "rexkernel" -> "rexkernel.dll", "librexkernel.so"."""
    before, after = NAMES[target.partition("-")[0]]
    return before + name + after


def module_file(name):
    """The file name of the module `name`'s host library on this PC: "harmonyrecomp_<name>.dll",
    "libharmonyrecomp_<name>.so"."""
    return library_file("harmonyrecomp_" + name, HOST)


def is_module_file(name):
    """Whether a file name is that of a module's host library, for any system."""
    low = name.lower()
    return low.startswith(("harmonyrecomp_", "libharmonyrecomp_")) and low.endswith((".dll", ".so", ".dylib"))


def list_path(library):
    """Where a module's line in modules.txt says its library is (the host takes exactly this form on its system)."""
    return ("modules\\%s" if library.lower().endswith(".dll") else "modules/%s") % library


def _magic(path):
    with open(path, "rb") as f:
        return f.read(4)


def is_elf(path):
    return _magic(path) == b"\x7fELF"


# ------------------------------------------------------------------------------------------------ ELF
class Elf:
    """A 64-bit little-endian ELF library's dynamic part. needed: the libraries it names; imports: the symbols it needs
    and can't do without (no weak ones); exports: the ones it gives; build_id: hex, or ""."""

    def __init__(self, path):
        with open(path, "rb") as f:
            self.b = f.read()
        self.path = path
        try:
            self._read()
        except (struct.error, IndexError, ValueError) as e:
            if isinstance(e, LibraryError):
                raise
            raise LibraryError("%s is damaged (%s)" % (os.path.basename(path), e)) from None

    def _u(self, fmt, at):
        if at < 0:
            raise LibraryError("%s is damaged" % os.path.basename(self.path))
        return struct.unpack_from("<" + fmt, self.b, at)

    def _read(self):
        b = self.b
        if b[:4] != b"\x7fELF" or b[4:6] != b"\x02\x01":
            raise LibraryError("%s is no 64-bit ELF library" % os.path.basename(self.path))
        self.machine = self._u("H", 18)[0]
        phoff, = self._u("Q", 32)
        phsize, phnum = self._u("HH", 54)
        self.loads, notes, dyn = [], [], None
        for i in range(phnum):
            kind, _, off, va, _, size, _, align = self._u("IIQQQQQQ", phoff + i * phsize)
            if kind == 1:
                self.loads.append((va, off, size))
            elif kind == 2:
                dyn = (off, size)
            elif kind == 4:
                notes.append((off, size, align))
        self.build_id = next((x for x in (self._note(*n) for n in notes) if x), "")
        tags, needed = {}, []
        if dyn:
            for at in range(dyn[0], dyn[0] + dyn[1] - 15, 16):
                tag, val = self._u("qQ", at)
                if tag == 0:
                    break
                if tag == 1:
                    needed.append(val)
                else:
                    tags[tag] = val
        self.imports, self.exports, self.needed, self.soname = [], set(), [], ""
        if 5 not in tags or 6 not in tags:   # (DT_STRTAB, DT_SYMTAB)
            raise LibraryError("%s has no dynamic symbols" % os.path.basename(self.path))
        self.strings = self._at(tags[5])
        self.needed = [self._name(n) for n in needed]
        self.soname = self._name(tags[14]) if 14 in tags else ""
        sym = self._at(tags[6])
        want = set()
        for i in range(1, self._symbols(tags)):
            name, info, _, section, _, _ = self._u("IBBHQQ", sym + 24 * i)
            bind, text = info >> 4, self._name(name)
            if not text or bind not in (1, 2, 10):   # (global, weak, unique)
                continue
            if section:
                self.exports.add(text)
            elif bind != 2:
                want.add(text)
        self.imports = sorted(want)

    def _note(self, off, size, align):
        up = (lambda v: (v + 7) & ~7) if align == 8 else (lambda v: (v + 3) & ~3)
        at = 0
        while at + 12 <= size:
            n, d, kind = self._u("III", off + at)
            value = up(at + 12 + n)
            if value + d > size:
                return ""
            if kind == 3 and self.b[off + at + 12:off + at + 12 + n] == b"GNU\0":
                return self.b[off + value:off + value + d].hex()
            at = up(value + d)
        return ""

    def _at(self, va):
        for start, off, size in self.loads:
            if start <= va < start + size:
                return va - start + off
        raise LibraryError("%s is damaged (0x%X is in no segment)" % (os.path.basename(self.path), va))

    def _name(self, n):
        at = self.strings + n
        end = self.b.index(b"\0", at)
        return self.b[at:end].decode("utf-8", "replace")

    def _symbols(self, tags):
        """How many entries the symbol table has: the hash tables say it, the table itself doesn't."""
        if 4 in tags:   # (DT_HASH: one chain entry per symbol)
            return self._u("II", self._at(tags[4]))[1]
        if 0x6FFFFEF5 not in tags:   # (DT_GNU_HASH)
            raise LibraryError("%s has no symbol hash table" % os.path.basename(self.path))
        at = self._at(tags[0x6FFFFEF5])
        buckets, first, bloom, _ = self._u("IIII", at)
        table = at + 16 + 8 * bloom
        last = max(self._u("%dI" % buckets, table), default=0)
        if last < first:
            return first   # (nothing is exported: only the symbols before the hashed ones)
        chain = table + 4 * buckets
        while not self._u("I", chain + 4 * (last - first))[0] & 1:
            last += 1
        return last + 1


# ------------------------------------------------------------------------------------------------ PE
def _pe(path):
    import pefile
    return pefile.PE(path, fast_load=True)


def _pe_imports(path, prefix):
    import pefile
    pe = _pe(path)
    pe.parse_data_directories(directories=[pefile.DIRECTORY_ENTRY["IMAGE_DIRECTORY_ENTRY_IMPORT"]])
    out = {}
    for d in getattr(pe, "DIRECTORY_ENTRY_IMPORT", []):
        n = d.dll.decode()
        if n.lower().startswith(prefix):
            out[n] = sorted(i.name.decode() for i in d.imports if i.name)
    pe.close()
    return out


def _pe_exports(path):
    pe = _pe(path)
    try:
        d = pe.OPTIONAL_HEADER.DATA_DIRECTORY[0]
        if not d.VirtualAddress:
            return set()
        raw = pe.get_data(d.VirtualAddress, 40)
        n_names, names_rva = struct.unpack_from("<I", raw, 24)[0], struct.unpack_from("<I", raw, 32)[0]
        ptrs = struct.unpack("<%dI" % n_names, pe.get_data(names_rva, 4 * n_names))
        out = set()
        for rva in ptrs:   # (mangled C++ names run past 512 bytes)
            out.add(pe.get_string_at_rva(rva, 1 << 16).decode("latin-1"))
        return out
    finally:
        pe.close()


def pe_stamp(path):
    """(TimeDateStamp, SizeOfImage) of a Windows library."""
    with open(path, "rb") as f:
        b = f.read(4096)
    pe = struct.unpack_from("<I", b, 0x3C)[0]
    return struct.unpack_from("<I", b, pe + 8)[0], struct.unpack_from("<I", b, pe + 24 + 56)[0]


# ------------------------------------------------------------------------------------------------ both
def exports(path):
    """Every name a library gives (pefile's own list stops at 8192; the SDK's libraries have more)."""
    return Elf(path).exports if is_elf(path) else _pe_exports(path)


def imports(path, prefix, folders=()):
    """{library: [symbol]} a module needs from the SDK's libraries, whose file names start with `prefix` (off Windows
    after "lib"). An ELF library doesn't say which of its libraries has a symbol: the ones in `folders` are looked at.
    What none of them has is listed under "" ({"": [...]}): such a module can't load."""
    if not is_elf(path):
        return _pe_imports(path, prefix)
    e = Elf(path)
    left, out = set(e.imports), {}
    for lib in e.needed:
        f = next((x for x in (os.path.join(d, lib) for d in folders) if os.path.isfile(x)), None)
        have = Elf(f).exports & left if f else set()
        left -= have
        if lib.lower().startswith("lib" + prefix):
            out[lib] = sorted(have)
    if left:
        out[""] = sorted(left)
    return out


def game_imports(path, prefix, folder):
    """imports() of a module for the game in `folder`. A symbol no library there has is looked for in the system's own;
    "" lists the ones that are nowhere, and only when every library the module names was found (else nobody can say)."""
    if not is_elf(path):
        return _pe_imports(path, prefix)
    dirs = (folder,) + SYSTEM_DIRS
    out = imports(path, prefix, dirs)
    if "" in out and not all(any(os.path.isfile(os.path.join(d, n)) for d in dirs) for n in Elf(path).needed):
        del out[""]
    return out


def stamp(path):
    """The build of an SDK library as modules.txt names it: "66AABBCC 00123000" or "id:<hex>"."""
    magic = _magic(path)
    if magic == b"\x7fELF":
        e = Elf(path)
        if not e.build_id:
            raise LibraryError("%s has no build id (link it with -Wl,--build-id)" % os.path.basename(path))
        return "id:" + e.build_id
    if magic[:2] != b"MZ":
        raise LibraryError("%s is neither a Windows nor an ELF library" % os.path.basename(path))
    return "%08X %08X" % pe_stamp(path)


def runtime_line(path):
    """modules.txt's runtime line for the SDK library the game runs (rexkernel.dll, librexkernel.so)."""
    return "runtime %s %s" % (os.path.basename(path), stamp(path))
