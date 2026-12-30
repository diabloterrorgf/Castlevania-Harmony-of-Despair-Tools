"""Enemy and shot modules whose one host library runs at any address (docs/research/OPENHOD_ENEMY_MODULE_SLOTS.md §2.2,
T-recomp-fork-enemy-slots step 1). OpenHoD only: its SDK takes free guest memory when the module loads.

The guest image. An image address is always stored with its high half in one big-endian halfword (the low half never
changes: image bases are 64 KiB aligned), so moving a module adds the same number to a fixed list of halfwords. The list is
read off two images of the same module made at two bases (reloc()); nothing is guessed from one image.

The host library. codegen writes image addresses into the code as numbers. patch_generated() makes each one
`number + hodreloc_delta` (the base it runs at minus the base it was built at) and fails when the generated code holds
an image address in any other form. It also adds hodmod_reloc.cpp: ReXGetModuleImage for the base in use, and
ReXGetRelocatableImage (the SDK's PPCRelocatableImage, rex/ppc/image.h), whose two functions move the module's file and
place the library. The call table is placed on its own, so it has its own variable.

enemymodule.build makes one with reloc=...; the Enemy Maker does for every OpenHoD build (enemylib.build_modules,
scratch/ownedit.build). What tells such a module from a fixed one is its description: runs_anywhere().
"""
import os
import re
import struct

from . import enemyclone

BASE = enemyclone.SLOTS[0]   # (the base the file of a module is stored at when its enemy names none: the first clone
#                              slot. A detail of the file, never what the enemy is nor where the module runs)
PROFILE = "hodfork"   # (the only game that runs them: enemymodule.PROFILES)
MARK = "hodanymodule 1"   # (the fork's mark for modules.txt lines that say "any": its src/hod/modules.h kMarks)
LAYOUT = 3            # (the description's "layout": enemyclone.LAYOUT is 2, so older tools refuse the module)
# rex::ppc::PPCRelocatableImage::kVersion of the SDK a library is built with, and the first SDK version that has it. The game's
# module registry refuses a library of another one ("was built for another SDK"), so the tools compare first and build again.
SDK_VERSIONS = (((0, 15), 2), ((0, 14), 1))
INFO_KEY = "sdk_image"   # (the description's entry for it; a library without one was built before 2: version 1)
GRAIN = 0x10000
_GAME = {}   # (path of the game's SDK library, its size and time -> game_sdk_image)
SOURCE = "hodmod_reloc.cpp"


class RelocError(ValueError):
    pass


class Reloc:
    """base: the image base of the module `sites` was read from; size: the file's length; sites: file offsets of the
    big-endian halfwords that move; pe_base: file offset of the PE header's little-endian image base (moved too, so a
    moved file is the same as one made there); image: the image's own size; at: file offset of the image, which takes
    the rest of the file (its AI area too)."""

    def __init__(self, base, size, sites, pe_base, image, at):
        self.base, self.size, self.sites, self.pe_base, self.image, self.at = base, size, sites, pe_base, image, at


def other_base(base):
    """Another base to make the module at `base` at: reloc() reads the places that move off the two."""
    return BASE if base != BASE else BASE + enemyclone.SLOT_SIZE


def runs_anywhere(info):
    """Whether a module's description (enemymodule.build's) is that of a library that runs at any address."""
    return isinstance(info, dict) and info.get("relocatable") is True and info.get("layout") == LAYOUT and \
        str(info.get("profile")).partition("-")[0] == PROFILE   # (also "hodfork-<target>": moduletarget.tag)


def headers_sdk_image(include):
    """The version the SDK whose headers are in `include` asks of a library. Raises RelocError when it can't be read."""
    path = os.path.join(include, "rex", "ppc", "image.h")
    try:
        with open(path, encoding="utf-8") as f:
            text = f.read()
    except (OSError, UnicodeDecodeError) as e:
        raise RelocError("the SDK's %s can't be read (%s)" % (path, e)) from None
    at = text.find("struct PPCRelocatableImage {")
    if at < 0:
        return 1   # (before it: the struct is written out in the module then)
    m = re.search(r"kVersion\s*=\s*(\d+)\s*;", text[at:])
    if not m:
        raise RelocError("the SDK's PPCRelocatableImage has no version (%s)" % path)
    return int(m.group(1))


def game_sdk_image(folder):
    """The version the game in `folder` asks of a library, from its SDK library's own version text; None when nothing here can
    tell (no such library, another naming)."""
    for name in ("rexkernel.dll", "librexkernel.so"):
        path = os.path.join(folder, name)
        try:
            st = os.stat(path)
            key = (os.path.abspath(path), st.st_size, st.st_mtime_ns)
            if key not in _GAME:
                with open(path, "rb") as f:
                    found = {tuple(map(int, m)) for m in re.findall(rb"(?<![\d.])(\d+)\.(\d+)\.\d+(?:\.\d+)?-dev\.g[0-9a-f]{7}", f.read())}
                if len(_GAME) > 16:
                    _GAME.clear()
                _GAME[key] = next((v for since, v in SDK_VERSIONS if since <= max(found)), None) if len(found) == 1 else None
            return _GAME[key]
        except OSError:
            continue
    return None


def other_sdk(info, folder):
    """Whether the library `info` describes was built for another SDK than the game in `folder` runs on: the game would refuse
    it. False when nothing can tell."""
    want = game_sdk_image(folder)
    return want is not None and isinstance(info, dict) and info.get(INFO_KEY, 1) != want


def layout_ok(info):
    """Whether a module's description fits the modules written now: a fixed one (enemyclone.LAYOUT) or one that runs at
    any address."""
    return isinstance(info, dict) and (runs_anywhere(info) or (
        info.get("layout") == enemyclone.LAYOUT and not info.get("relocatable")))


def _be16(b, o):
    return struct.unpack_from(">H", b, o)[0]


def _layout(xex):
    """(image base, file offset of the image, the PE header's SizeOfImage, its sections)"""
    try:
        base, at = enemyclone.image_base(xex), enemyclone._be32(xex, 8)
        sections, pe = enemyclone.pe_sections(xex[at:])
        size = struct.unpack_from("<I", xex, at + pe + 24 + 56)[0]
    except (enemyclone.CloneError, struct.error, IndexError) as ex:
        raise RelocError("the module's headers can't be read (%s)" % ex)
    if base % GRAIN or not 0 < size <= enemyclone.MAX_IMAGE:
        raise RelocError("not a module for a clone slot (base 0x%08X, image 0x%X)" % (base, size))
    return base, at, at + pe + 24 + 28, size, sections


def _bound(base, size):
    """The last high half an address of the image can have (its end, plus the carry of a negative low half)."""
    return (base + size + 0x8000) >> 16


def reloc(xex, other):
    """The Reloc of `xex`, from it and `other`: the same plain module made at another base."""
    (a, at, pe_base, size, sections), (b, bt, pb, sb, _) = _layout(xex), _layout(other)
    if a == b:
        raise RelocError("both images are at 0x%08X" % a)
    if len(xex) != len(other) or (at, pe_base, size) != (bt, pb, sb):
        raise RelocError("the two images are not the same module")
    for x, v in ((xex, a), (other, b)):
        if struct.unpack_from("<I", x, pe_base)[0] != v:
            raise RelocError("the PE header names another image base")
    dhi = ((b - a) >> 16) & 0xFFFF
    sites = []
    for o in range(0, len(xex) - 1, 2):
        if xex[o:o + 2] == other[o:o + 2] or pe_base <= o < pe_base + 4:
            continue
        if (_be16(other, o) - _be16(xex, o)) & 0xFFFF != dhi:
            raise RelocError("the two images differ at 0x%X by more than their base" % o)
        sites.append(o)
    if len(xex) % 2 and xex[-1] != other[-1]:
        raise RelocError("the two images differ in their last byte")
    r = Reloc(a, len(xex), sites, pe_base, size, at)
    _check_sites(xex, r)
    _check_code(xex, r, at, sections)
    return r


def from_sites(xex, sites):
    """The Reloc of `xex` from its list of moving halfwords (a build record's, that may come from another PC: checked as a
    list read off two images is)."""
    base, at, pe_base, size, sections = _layout(xex)
    if not all(isinstance(o, int) and 0 <= o < len(xex) - 1 and not o % 2 for o in sites) or \
            any(a >= b for a, b in zip(sites, sites[1:])):
        raise RelocError("the list of the module's moving places is damaged")
    r = Reloc(base, len(xex), list(sites), pe_base, size, at)
    _check_sites(xex, r)
    _check_code(xex, r, at, sections)
    return r


def _check_sites(xex, r):
    lo, hi = r.base >> 16, _bound(r.base, r.image)
    for o in r.sites:
        if not lo <= _be16(xex, o) <= hi:
            raise RelocError("the halfword at 0x%X is not part of an image address" % o)


def _check_code(xex, r, at, sections):
    """Every lis / addis in the code whose immediate looks like an image address is in the list: the generated code
    shows only the number, so a constant that happens to look like one would be moved there and not here."""
    have = set(r.sites)
    lo, hi = r.base >> 16, _bound(r.base, r.image)
    for name, rva, vsize in sections:
        if name != ".text":
            continue
        for o in range(at + rva, min(at + rva + vsize, len(xex)) - 3, 4):
            w = enemyclone._be32(xex, o)
            if w >> 26 == 15 and lo <= w & 0xFFFF <= hi and o + 2 not in have:
                raise RelocError("the code at 0x%08X holds a constant that looks like an address of this slot: build it "
                                 "at another one" % (r.base + o - at))


def move(xex, r, base):
    """`xex` (made at r.base) moved to `base`: what the library's own move_file does when the SDK loads the module."""
    if base % GRAIN:
        raise RelocError("image bases must be multiples of 0x10000")
    if len(xex) != r.size:
        raise RelocError("the file is not the size the library was built for (%d, not %d)" % (len(xex), r.size))
    if struct.unpack_from("<I", xex, r.pe_base)[0] != r.base:
        raise RelocError("the file is not at the base the library was built for")
    _check_sites(xex, r)
    out, dhi = bytearray(xex), ((base - r.base) >> 16) & 0xFFFF
    for o in r.sites:
        struct.pack_into(">H", out, o, (_be16(out, o) + dhi) & 0xFFFF)
    struct.pack_into("<I", out, r.pe_base, base)
    return bytes(out)


# ------------------------------------------------------------------------------------------------ generated code
_SYMBOL = re.compile(r"\b[A-Za-z_]\w*")
_NUMBER = re.compile(r"(?<![\w.])(-\s*)?(0[xX][0-9A-Fa-f]+|\d+)(?:[uUlL]*)(?![\w.])")
_LR = re.compile(r"^(\s*ctx\.lr = )0x([0-9A-Fa-f]{8});")
_LIS = re.compile(r"^(\s*(?:ctx\.)?r\d+\.s64 = (?:(?:ctx\.)?r\d+\.s64 \+ )?)(-\d+);")
_REG = re.compile(r"^(\s*registrar->SetFunction\()0x([0-9A-Fa-f]{8}), ")
_MAP = re.compile(r"^\s*\{ 0x[0-9A-Fa-f]{8}, [^{}]*\},\s*$")
_DEFINE = re.compile(r"^#define (REX_IMAGE_BASE|REX_FUNCTION_TABLE_BASE|REX_CODE_BASE) (0x[0-9A-Fa-f]+)ull\s*$", re.M)
_GETTER = re.compile(r'extern "C" REX_MODULE_EXPORT\s*\nconst rex::ppc::PPCImage\* ReXGetModuleImage\(\) \{\s*'
                     r"return &kPPCImageConfig;\s*\}\s*")


def _code(line):
    """The line without its comment (the generated code has no string holding //)."""
    return line.split("//", 1)[0]


def left_over(line, base):
    """The numbers of a line (outside names and comments) that are addresses of the slot at `base`."""
    out = []
    for m in _NUMBER.finditer(_code(line)):
        n = int(m.group(2), 0) if m.group(2)[:2] in ("0x", "0X") else int(m.group(2))
        # (a "-" may be a sign or a subtraction: both readings count)
        for v in {n, -n & 0xFFFFFFFFFFFFFFFF} if m.group(1) else {n}:
            if v >> 32 in (0, 0xFFFFFFFF) and base <= v & 0xFFFFFFFF < base + enemyclone.SLOT_SIZE:
                out.append(m.group(0))
                break
    return out


def patch_recomp(text, base, image):
    """A generated hodmod_recomp.N.cpp with its image addresses made relative to the base in use."""
    hi = _bound(base, image)
    out = []
    for n, line in enumerate(text.split("\n"), 1):
        m = _LR.match(line)
        if m and base <= int(m.group(2), 16) < base + image:
            out.append("%s0x%su + hodreloc_delta;%s" % (m.group(1), m.group(2), line[m.end():]))
            continue
        m = _LIS.match(line)
        if m:
            v = int(m.group(2)) & 0xFFFFFFFF
            if int(m.group(2)) >= -0x80000000 and not v & 0xFFFF and base >> 16 <= v >> 16 <= hi:
                out.append("%sstatic_cast<i32>(0x%08Xu + hodreloc_delta);%s" % (m.group(1), v, line[m.end():]))
                continue
        if left_over(line, base):
            raise RelocError("the generated code holds an image address in a form these tools don't know (line %d: %s)"
                             % (n, line.strip()[:120]))
        out.append(line)
    return "\n".join(out)


def patch_pch(text, base):
    """The generated hodmod_pch.h: its three base defines follow the base in use (the sizes stay)."""
    names = []

    def sub(m):
        names.append(m.group(1))
        if m.group(1) == "REX_FUNCTION_TABLE_BASE":
            return "#define %s_BUILT %sull\n#define %s (static_cast<unsigned long long>(hodreloc_table))" % (
                m.group(1), m.group(2), m.group(1))
        return "#define %s_BUILT %sull\n#define %s (static_cast<unsigned long long>(%su + hodreloc_delta))" % (
            m.group(1), m.group(2), m.group(1), m.group(2))
    text = _DEFINE.sub(sub, text)
    if sorted(names) != ["REX_CODE_BASE", "REX_FUNCTION_TABLE_BASE", "REX_IMAGE_BASE"]:
        raise RelocError("the generated header's bases were not found (%s)" % ", ".join(names))
    for line in text.split("\n"):
        if left_over(line, base) and not re.match(r"#define REX_\w+_BASE", line):
            raise RelocError("the generated header holds an image address: %s" % line.strip()[:120])
    out, n = re.subn(r"^#pragma once\s*$", "#pragma once\n\n// (hodlib/relocmodule.py: the base this module runs at minus the "
                     'one it was built at, and its call table)\n'
                     'extern "C" unsigned int hodreloc_delta;\nextern "C" unsigned int hodreloc_table;', text, count=1, flags=re.M)
    if n != 1:
        raise RelocError("the generated header has no #pragma once")
    return out


def patch_init(text, base):
    """The generated hodmod_init.cpp: kPPCImageConfig stays the constant layout it was built with (no start-up code);
    its two function lists stay at the built addresses, and hodmod_reloc.cpp gives neither of them out."""
    for k in ("REX_IMAGE_BASE", "REX_FUNCTION_TABLE_BASE", "REX_CODE_BASE"):
        text, n = re.subn(r"(=\s*)%s,$" % k, r"\1%s_BUILT," % k, text, flags=re.M)
        if n != 1 or re.search(r"\b%s\b" % k, text):
            raise RelocError("the generated image description uses %s in a way these tools don't know" % k)
    for line in text.split("\n"):
        if left_over(line, base) and not _MAP.match(line):
            raise RelocError("the generated image description holds an image address: %s" % line.strip()[:120])
    return text


def patch_register(text, base):
    """The generated hodmod_register.cpp: each function registered at the base in use, ReXGetModuleImage left to
    hodmod_reloc.cpp."""
    out = []
    for line in text.split("\n"):
        m = _REG.match(line)
        if m:
            line = "%s0x%su + hodreloc_delta, %s" % (m.group(1), m.group(2), line[m.end():])
        elif left_over(line, base):
            raise RelocError("the generated registration holds an image address: %s" % line.strip()[:120])
        out.append(line)
    text, n = _GETTER.subn("", "\n".join(out))
    if n != 1:
        raise RelocError("the generated ReXGetModuleImage was not found")
    return text


def source(r, header="hodmod_init.h", version=1):
    """hodmod_reloc.cpp: the base in use, and what the SDK's module registry asks a relocatable library for. version:
    headers_sdk_image of the SDK it is built with."""
    rows = "\n".join("    " + " ".join("0x%X," % o for o in r.sites[i:i + 12]) for i in range(0, len(r.sites), 12))
    return """// Written by the HoD Tools (hodlib/relocmodule.py): this module runs at any image base.
#include "%s"
#include <rex/ppc/image.h>

#ifdef _WIN32
#define HODRELOC_EXPORT __declspec(dllexport)
#else
#define HODRELOC_EXPORT __attribute__((visibility("default")))
#endif

extern "C" unsigned int hodreloc_delta = 0;
extern "C" unsigned int hodreloc_table = static_cast<unsigned int>(REX_FUNCTION_TABLE_BASE_BUILT);

namespace {

// rex::ppc::PPCRelocatableImage of the SDK, written out so a module also builds with an SDK without it.
struct RelocatableImage {
  u32 version;
  u32 image_bytes;
  bool (*move_file)(u8* file, u64 size, u32 image_base);
  bool (*place)(u32 image_base, u32 table_base);
};

constexpr u32 kBase = 0x%08Xu;    // the image base the file is stored at
constexpr u32 kImageSize = 0x%Xu;
constexpr u64 kFileSize = %du;
constexpr u32 kPEBase = 0x%Xu;    // file offset of the PE header's image base (little-endian)

// File offsets of the big-endian halfwords that hold the high half of an image address.
constexpr u32 kSites[] = {
%s
};

u32 High(const u8* file, u32 at) { return u32{file[at]} << 8 | file[at + 1]; }

bool MoveFile(u8* file, u64 size, u32 image_base) {
  if (size != kFileSize || image_base & 0xFFFFu) return false;
  u32 stored = 0;
  for (u32 i = 0; i < 4; ++i) stored |= u32{file[kPEBase + i]} << (8 * i);
  if (stored != kBase) return false;
  for (const u32 at : kSites) {
    if (High(file, at) < kBase >> 16 || High(file, at) > (kBase + kImageSize + 0x8000u) >> 16) return false;
  }
  const u32 delta = (image_base - kBase) >> 16;
  for (const u32 at : kSites) {
    const u32 high = High(file, at) + delta;
    file[at] = static_cast<u8>(high >> 8);
    file[at + 1] = static_cast<u8>(high);
  }
  for (u32 i = 0; i < 4; ++i) file[kPEBase + i] = static_cast<u8>(image_base >> (8 * i));
  return true;
}

// Called while no function of the module is registered: before its first load and between two loads.
bool Place(u32 image_base, u32 table_base) {
  if (image_base & 0xFFFFu) return false;
  hodreloc_delta = image_base - kBase;
  hodreloc_table = table_base;
  return true;
}

constexpr RelocatableImage kRelocatable = {%d, 0x%Xu, MoveFile, Place};

}  // namespace

extern "C" HODRELOC_EXPORT const void* ReXGetRelocatableImage() { return &kRelocatable; }

extern "C" HODRELOC_EXPORT const rex::ppc::PPCImage* ReXGetModuleImage() {
  static rex::ppc::PPCImage image;
  image = kPPCImageConfig;
  image.code_base += hodreloc_delta;
  image.image_base += hodreloc_delta;
  image.function_table_base = hodreloc_table;
  image.func_mappings = nullptr;   // (read for the game's own image only; these two hold the built addresses)
  image.call_usage = nullptr;
  return &image;
}
""" % (header, r.base, r.image, r.size, r.pe_base, rows, version, r.size - r.at)


def patch_generated(gen, sources, r, version=1):
    """Make the module codegen wrote into `gen` run at any base; `sources`: its .cpp files (from sources.cmake).
    Returns the sources with hodmod_reloc.cpp."""
    def edit(name, fn, *args):
        path = os.path.join(gen, name)
        with open(path, encoding="utf-8", newline="") as f:
            text = f.read().replace("\r\n", "\n")
        text = fn(text, r.base, *args)
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
    known = {"hodmod_init.cpp": patch_init, "hodmod_register.cpp": patch_register}
    done = set()
    for s in sources:
        if s in known:
            edit(s, known[s])
            done.add(s)
        elif re.fullmatch(r"hodmod_recomp\.\d+\.cpp", s):
            edit(s, patch_recomp, r.image)
            done.add("recomp")
        else:
            raise RelocError("codegen wrote a source these tools don't know: %s" % s)
    if done != set(known) | {"recomp"}:
        raise RelocError("codegen did not write the sources these tools know")
    edit("hodmod_pch.h", patch_pch)
    with open(os.path.join(gen, SOURCE), "w", encoding="utf-8", newline="\n") as f:
        f.write(source(r, version=version))
    return list(sources) + [SOURCE]


def patch_defines(defines, base):
    """The AI engine's compile definitions: each image address among them (HODAI_AI_AREA, HODAI_TURN, HODAI_PUSH_FX,
    HODAI_PART_BREAK, HODAI_ROOM_X_IMAGE) follows the base in use. A partner's addresses (HODAI_PARTNER_*) are another
    module's and stay."""
    def sub(m):
        v = int(m.group(2), 16)
        if not base <= v < base + enemyclone.SLOT_SIZE:
            return m.group(0)
        return "%s(0x%su+hodreloc_delta)" % (m.group(1), m.group(2))
    return re.sub(r"(-DHODAI_\w+=)0x([0-9A-Fa-f]{8})u(?=\s|$)", sub, defines)
