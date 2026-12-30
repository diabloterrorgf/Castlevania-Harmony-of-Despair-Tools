"""Build the host library of a new player module: Nathan's dllTest12.dll for the CVHDmods Nathan port
(docs/research/NATHAN_PORT.md §4.4, step N2), made by hodlib/xexclone.py from Simon's dllSimon.dll (DLC package 15).

The same machinery as hodlib/enemymodule.py (its profiles, msvc_env, reference_commands, module_defines, the privacy
check and the runtime import check, all called, not copied), for a player module:

  - guest path data/player/dlltest12.dll (the shape of the DLC players' own modules, data/player/dllsimon.dll in
    HarmonyRecomp's harmonyrecomp_manifest.local.toml), PE name dlltest12.dll, image base 0x836C0000;
  - no AI engine (no tools/enemyai/hodai_engine.cpp, no HODAI_* defines) and no enemy clone slot: the module keeps
    its own image size;
  - output harmonyrecomp_dlltest12.dll and dllTest12.<profile>.json.

Where the indirect-call table goes. The runtime (rexglue-sdk src/system/kernel_state.cpp, LoadModule) reads
ReXModule_TableBase() from the library (REX_FUNC_TABLE_BASE; 0 or missing = right after the image), then
FunctionDispatcher::InitializeFunctionTable (function_dispatcher.cpp) refuses the module when its image or its table
[table, table + (.text VirtualSize + 0x10000 thunk reserve) * 2) overlaps the image or the table of any module already
registered, or when its code range [.text, .text + VirtualSize + 0x10000) overlaps another module's code range
(function_dispatcher.cpp:208), and Memory::InitializeFunctionTable (xmemory.cpp) allocates the table at that fixed
address in the 0x80000000 heap, whose pages are 64 KB (so the allocation is rounded up to 64 KB). The image size is the
runtime's XexModule::image_size() (xex_module.h:72-84): the security info's page descriptors' page counts x 64 KB.
Nothing else fixes a range; placement() models all three checks.

In the v0.6.0 game (every module of its recompiled code: REX_IMAGE_BASE/SIZE from the
*_init.h headers, REX_FUNC_TABLE_BASE from build.ninja) the player modules' images run 0x83000000-0x836B0000 (dllfuma
the last, 0x83630000-0x836B0000; dllsimon 0x835A0000-0x83620000), the shot modules' images 0x83800000-0x85700000,
the enemy clone slots (a convention of our tools) 0x86000000-0x88000000 and 0x89F00000-0x8BF00000, the DLC enemies
0x88080000-0x89380000 and the big bosses 0x8BF00000-0x8BF80000; every module's table (with its thunk reserve) is packed by codegen into
0x8C000000-0x8F50A330 (dllsimon's at 0x8D2A0000). So the gap 0x836B0000-0x83800000 is free: the image
0x836C0000-0x83740000 and the table right after it, 0x83740000 + (0x1BED4 + 0x10000) * 2 = 0x83797DA8 (allocated
up to 0x837A0000, the next 64 KB), both fit (0x60000 bytes to spare before the first shot module); the module's code
range 0x836D0000-0x836FBED4 lies inside its own image. That is the SDK's own default placement, set explicitly here
(-DREX_FUNC_TABLE_BASE), and placement() checks it against V060_RANGES / V060_CODE_RANGES and, with the development
checkout, against every module that checkout generates.

Codegen's code range runs to the end of Dana's .nathan section (REX_CODE_SIZE 0x1C200), past .text (0x1BED4) which
alone sizes the runtime's table; .nathan's table slots lie inside the table's thunk reserve, so they are allocated,
and the build checks REX_CODE_SIZE stays inside .text + the reserve.

The thunk pool overlaps .nathan. The runtime's thunk pool for a module starts at code_base + .text size (0x836EBED4)
and runs through the reserve, so it covers .nathan (0x836EC000-0x836EC200); a thunk written there would replace a
.nathan function's table slot. That is safe here: thunks are made only by AllocateThunk (function_dispatcher.cpp),
for host functions handed out through XexGetProcedureAddress (or a kernel import resolved at run time), one per
distinct function, always in the pool of the CALLER's module; the module's generated code never imports
__imp__XexGetProcedureAddress (the build refuses it if it ever does), so only guest code elsewhere could ask, and
that lands in its own module's pool. Even a caller inside this module would get 75 slots (0x12C bytes / 4) before
the 76th thunk hit .nathan; the build writes that margin into the json ("thunk_margin"). In game (2026-11-24) the
module ran with no thunks in its range.
"""
import glob
import json
import os
import re
import shutil
import struct
import threading
import time

from . import charseats, enemymodule, library, modulelib, moduletarget, relocmodule

ROOT = library.ROOT
THUNK_RESERVE = 0x10000   # (rex::runtime::FunctionDispatcher::kThunkReserveSize: the table covers .text + this, x2)
TABLE_ALIGN = 0x10000     # (Memory::InitializeFunctionTable allocates it with 64 KB alignment)

# Seats (docs/research/CHARACTER_SLOTS_DESIGN.md §3-4, piece S4): a new character's id 12-15 is its seat, and each
# seat has its own player module: dllTest<seat>.dll at its own guest path, PE name, host library and image base, so up
# to four run side by side. Seat 12 is Nathan's (pinned; Dana's code and the proxy's checks name its base 0x836C0000,
# the gap after the official player images). Seats 13-15 lie in the pool 0x85700000-0x85D00000, one 2 MB slot each
# (image + call table), between the last shot module and the enemy clone slots (V060_RANGES): unused by the game.
SEATS = charseats.SEATS
POOL_BASE = 0x85700000
POOL_SLOT = charseats.SLOT_SIZE
BASES = {12: 0x836C0000}
BASES.update((s, POOL_BASE + (s - 13) * POOL_SLOT) for s in SEATS[1:])
if BASES != charseats.BASES:   # (charseats' "base" references give these numbers to the mods' settings)
    raise ImportError("playermodule.BASES and charseats.BASES disagree")
# Each seat's slot (start, end, what): its image, its call table (to the end of its 64 KB-rounded allocation) and its
# code range must lie inside (placement(slot=)). Seat 12's is the gap 0x836B0000-0x83800000 (V060_RANGES' neighbours).
SLOTS = {12: (0x836B0000, 0x83800000, "seat 12's room (the gap after the player module images)")}
SLOTS.update((s, (BASES[s], BASES[s] + POOL_SLOT, "seat %d's pool slot" % s)) for s in SEATS[1:])


def seat_constants(seat):
    """The names and addresses of seat `seat`'s player module: {"seat", "name" (dllTest<seat>), "pe_name", "guest_path",
    "image_base", "target", "library", "modules_line" (the hodmods\\modules.txt line, the proxy's form), "slot"}.
    Raises PlayerModuleError for a seat that is not 12-15."""
    if not isinstance(seat, int) or isinstance(seat, bool) or seat not in SEATS:
        raise PlayerModuleError("seat %r is not a character seat (%d-%d)" % (seat, SEATS[0], SEATS[-1]))
    pe = "dlltest%d.dll" % seat
    guest = "data/player/" + pe
    target = "harmonyrecomp_dlltest%d" % seat
    lib = modulelib.module_file("dlltest%d" % seat)
    return {"seat": seat, "name": "dllTest%d" % seat, "pe_name": pe, "guest_path": guest, "image_base": BASES[seat],
            "target": target, "library": lib,
            "modules_line": "module %s|%s|%s" % (guest, pe, modulelib.list_path(lib)), "slot": SLOTS[seat]}


def image_constants(guest, image_base, id_value=32):
    """seat_constants' counterpart for an OpenHoD "char-modules" player module image (OPENHOD_CHAR_MODULES.md T-3/T-4,
    hodlib/charmodules.py): data/player/dllh<template>.dll or dllc<TAG>.dll at one of the 11 player slot bases ->
    the same keys, "seat" None, "id_value" the placeholder its id function answers (the fork answers per player),
    "modules_line" with the slot field (charmodules.modules_line), "slot" the player slot. "relocatable": whether it
    runs at any address (image_base charmodules.ANY; "image_base" is then where its file is stored).
    PlayerModuleError for another path or base."""
    from . import charmodules
    try:
        line = charmodules.modules_line(guest, image_base)
    except charmodules.CharModuleError as e:
        raise PlayerModuleError(str(e)) from None
    g, pe = line.split(" ", 1)[1].split("|")[:2]
    mid = pe[4:-4]
    if not ((pe.startswith("dllh") and mid in charmodules.TEMPLATES) or
            (pe.startswith("dllc") and re.fullmatch(r"[0-9A-F]{8}", mid))):
        raise PlayerModuleError("%r is not a player module image (dllh<template> or dllc<TAG>)" % guest)
    anywhere = image_base == charmodules.ANY
    if anywhere:
        image_base = charmodules.ANY_STORED
    size = dict(charmodules.PLAYER_SLOTS)[image_base]
    target = "harmonyrecomp_" + pe[:-4]
    return {"seat": None, "id_value": id_value, "name": pe[:-4], "pe_name": pe, "guest_path": g,
            "image_base": image_base, "target": target, "library": modulelib.module_file(pe[:-4]), "modules_line": line,
            "slot": (image_base, image_base + size, "player slot 0x%08X" % image_base), "relocatable": anywhere}


def seat_of_guest(guest):
    """The seat whose guest path is `guest` (any case), else None."""
    if isinstance(guest, str):
        for s in SEATS:
            if guest.lower() == "data/player/dlltest%d.dll" % s:
                return s
    return None


NATHAN_SEAT = 12   # (the module-level names below are seat 12's, seat_constants(12): the Nathan port's dllTest12.dll)
NAME = "dllTest12"
PE_NAME = "dlltest12.dll"
GUEST_PATH = "data/player/dlltest12.dll"
IMAGE_BASE = 0x836C0000
TARGET = "harmonyrecomp_dlltest12"
LIBRARY = modulelib.module_file("dlltest12")
MODULES_LINE = "module %s|%s|%s" % (GUEST_PATH, PE_NAME, modulelib.list_path(LIBRARY))   # (hodmods\modules.txt; the proxy's form)

# Guest ranges the v0.6.0 game uses (start, end, what): read from HarmonyRecomp's checkout (tag v0.6.0)
# generated/*/harmonyrecomp_init.h and out/build/win-amd64-release/build.ninja, merged where contiguous.
V060_RANGES = (
    (0x82000000, 0x82980000, "default.xex image"),
    (0x83000000, 0x836B0000, "player module images (dllalucard .. dllfuma)"),
    (0x83800000, 0x85700000, "shot module images (dllshotregionfire .. dllshotfcdramaku)"),
    (0x86000000, 0x88000000, "enemy clone slots 0-31 (hodlib/enemyclone.py SLOTS)"),
    (0x88080000, 0x89380000, "DLC enemy module images (dll_fcaxe .. dll_fuhbsr)"),
    (0x89F00000, 0x8BF00000, "enemy clone slots 32-63 (hodlib/enemyclone.py SLOTS)"),
    (0x8BF00000, 0x8BF80000, "big boss module images (dll_fcdracula, dll_psbeel, dll_region, dll_ryukotsu)"),
    (0x8C000000, 0x8F510000, "every module's indirect-call table (packed by codegen)"),
)
# Their code ranges (the runtime's third check: .text + the thunk reserve), bounded from above: a module's code lies
# inside its image, so its code range ends at most a thunk reserve past the image's end.
V060_CODE_RANGES = tuple((lo, hi + THUNK_RESERVE, "code of the " + what)
                         for lo, hi, what in V060_RANGES if "table" not in what)


# Functions codegen must make although nothing it scans calls them directly (no .pdata entry, reached only through
# the vtable and the state table): Dana's .nathan section (RVA 0x2C000, 0x200 bytes, no .pdata) entry points and his
# patched character-id function (li r3,12; blr at RVA 0x24018, vtable entries 143/144). Dana's own codegen found them
# with --force-codegen (his HISTORY.md:579); here they are listed in module_functions.toml (the mechanism of
# enemymodule.shifted_overrides) and the build checks each one is in the generated code.
FUNCTIONS = (
    (0x836E4018, "character id 12 (li r3,12; blr): vtable entries 143/144"),
    (0x836EC000, ".nathan: state 23 update hook"),
    (0x836EC04C, ".nathan: state hook"),
    (0x836EC098, ".nathan: setState hook (vtable entry 86)"),
)
NATHAN_SECTION = ".nathan"
NATHAN_FUNCTIONS = FUNCTIONS[1:]   # (listed only for a module that has Dana's .nathan section: seat_functions)

# The character id. A clone answers its official character's id unless its id function is patched: the player class's
# vtable entries 143 and 144 (both) point at a function `li r3,<id>; blr`. Nathan's clone has it from Dana's patches
# (xexclone.PATCHES: entries 143/144 -> RVA 0x24018, li r3,12; blr). Each seat's build patches that function's
# immediate to the seat (patch_id: found through the two entries, never at a fixed address), so the lobby (the id
# from the def, S3's def-clone) and the stage (the id from the module) agree. The vtable's RVA is the template's:
# 0x28E8 in Simon's dllSimon.dll and every clone of it (the only template so far); a clone of another official module
# names its own (build(id_vtable=)). The function's first instruction must already be `li r3,<n>` and its second
# `blr` (the clone's patches put it there): anything else is refused, never guessed.
ID_VTABLE_RVA = 0x28E8
ID_ENTRIES = (143, 144)
LI_R3 = 0x38600000      # (addi r3,r0,<simm16>; the id goes in the low 16 bits)
BLR = 0x4E800020


class PlayerModuleError(enemymodule.ModuleBuildError):
    pass


def _image_offset(xex):
    """The file offset of the flat PE image in a plain XEX2 (an RVA r is at that offset + r)."""
    try:
        if xex[:4] != b"XEX2":
            raise PlayerModuleError("not an XEX2 module")
        pe = struct.unpack_from(">I", xex, 8)[0]
    except struct.error as e:
        raise PlayerModuleError("malformed XEX (%s)" % e)
    if xex[pe:pe + 2] != b"MZ":
        raise PlayerModuleError("the module's PE image is not plain (compressed or encrypted XEX)")
    return pe


def id_function(xex, image_base, vtable_rva=ID_VTABLE_RVA):
    """(address, id it answers now) of the module's character-id function: vtable entries 143 and 144 (at
    image_base + vtable_rva) both pointing at one `li r3,<id>; blr` inside .text. Raises PlayerModuleError naming what
    does not hold (a module that is not a clone with the id function, or another template's vtable)."""
    pe = _image_offset(xex)
    secs = pe_sections(xex)
    if ".text" not in secs:
        raise PlayerModuleError("the module has no .text section")
    tva, tsz = secs[".text"]
    try:
        ents = [struct.unpack_from(">I", xex, pe + vtable_rva + 4 * i)[0] for i in ID_ENTRIES]
    except struct.error:
        raise PlayerModuleError("the vtable at RVA 0x%X runs past the module's end" % vtable_rva)
    if ents[0] != ents[1]:
        raise PlayerModuleError("the vtable at 0x%08X: entries %d/%d point at 0x%08X and 0x%08X, not one id function "
                                "(not a clone with its id function, or another template's vtable)"
                                % (image_base + vtable_rva, ID_ENTRIES[0], ID_ENTRIES[1], ents[0], ents[1]))
    a = ents[0]
    rva = a - image_base
    if a % 4 or not tva <= rva <= tva + tsz - 8:
        raise PlayerModuleError("the vtable at 0x%08X: entries %d/%d point at 0x%08X, outside the module's .text "
                                "(0x%08X-0x%08X): not this module's vtable, or the module is at another base"
                                % (image_base + vtable_rva, ID_ENTRIES[0], ID_ENTRIES[1], a, image_base + tva,
                                   image_base + tva + tsz))
    w0, w1 = struct.unpack_from(">II", xex, pe + rva)
    if w0 & 0xFFFF0000 != LI_R3 or w1 != BLR:
        raise PlayerModuleError("the id function at 0x%08X is not li r3,<id>; blr (%08X %08X): the clone's patches "
                                "must give it one" % (a, w0, w1))
    v = w0 & 0xFFFF
    return a, v - 0x10000 if v & 0x8000 else v


ID_VTABLE_MIN = 145   # (a player class vtable reaches past entry 144; the official ones hold 311-456 entries)


def find_id_vtable(xex, image_base):
    """The RVA of the player class vtable in a plain XEX2 at image_base whose entries 143 and 144 both point at one
    `li r3,<id>; blr` in .text (id_function's test), for a clone of any official player module (each answers its own
    character id there: Soma 1 ... Simon 10, Axe Armor 16; Simon's is ID_VTABLE_RVA). Looks in every section but
    the code for runs of at least ID_VTABLE_MIN words that all point into code (.text, and .nathan in Nathan's clone,
    whose vtable Dana's patches point there: it gives ID_VTABLE_RVA). Exactly one run must pass: none or several
    raise PlayerModuleError (never guessed)."""
    pe = _image_offset(xex)
    secs = pe_sections(xex)
    if ".text" not in secs:
        raise PlayerModuleError("the module has no .text section")
    # code: .text, and Dana's .nathan in Nathan's clone (his patches point vtable entries there)
    code = [(image_base + va, image_base + va + vs) for n, (va, vs) in secs.items() if n in (".text", NATHAN_SECTION)]
    end = len(xex) - pe

    def word(rva):
        return struct.unpack_from(">I", xex, pe + rva)[0]

    def is_code(v):
        return any(lo <= v < hi for lo, hi in code)

    found = []
    for name, (va, vs) in secs.items():
        if name in (".text", NATHAN_SECTION):
            continue
        top = min(va + vs, end) - 3
        o = va
        while o < top:
            n = 0
            while o + 4 * n < top and is_code(word(o + 4 * n)):
                n += 1
            if n >= ID_VTABLE_MIN:
                try:
                    id_function(xex, image_base, o)
                    found.append(o)
                except PlayerModuleError:
                    pass
            o += 4 * max(n, 1)
    if len(found) != 1:
        raise PlayerModuleError("the module's player vtable (entries %d/%d -> li r3,<id>; blr) was found %s"
                                % (ID_ENTRIES[0], ID_ENTRIES[1], "nowhere" if not found else
                                   "%d times (RVAs %s)" % (len(found), ", ".join("0x%X" % f for f in found))))
    return found[0]


def image_refs(image, image_base, address):
    """The rvas of every aligned big-endian word equal to `address` in a flat PE image (a module's image at
    image_base), outside its code (.text, .nathan) and .pdata: the data that refers to that address (vtables, tables;
    not code that builds it with lis/addi)."""
    try:
        nt = struct.unpack_from("<I", image, 0x3C)[0]
        if image[:2] != b"MZ" or image[nt:nt + 4] != b"PE\0\0":
            raise PlayerModuleError("not a flat PE image")
        n, opt = struct.unpack_from("<H", image, nt + 6)[0], struct.unpack_from("<H", image, nt + 20)[0]
        s = nt + 24 + opt
        secs = []
        for i in range(n):
            h = image[s + 40 * i:s + 40 * i + 40]
            secs.append((h[:8].rstrip(b"\0").decode("latin-1"), struct.unpack_from("<I", h, 12)[0],
                         struct.unpack_from("<I", h, 8)[0]))
    except struct.error as e:
        raise PlayerModuleError("malformed PE image (%s)" % e)
    want = struct.pack(">I", address)
    out = []
    for name, va, vs in secs:
        if name in (".text", ".pdata", NATHAN_SECTION):
            continue
        o = image.find(want, va, min(va + vs, len(image)))
        while o >= 0:
            if o % 4 == 0:
                out.append(o)
            o = image.find(want, o + 1, min(va + vs, len(image)))
    return out


PLAYER_VTABLE_ENTRIES = 288   # (the base player class's vtable: Simon's and Soma's both 288, the shared base code)


def shared_id_refs(image, image_base, address, vtable_rva):
    """The rvas of the data words outside the player vtable at vtable_rva that refer to the id function at `address`
    (image_refs): other objects' vtables or tables using it, so it is a shared stub (Soma's li r3,1; blr: states'
    accept-attack slots). Other entries of the player vtable itself (its first PLAYER_VTABLE_ENTRIES words) don't
    count: Jonathan's, Julius's (entry 287) and Richter's (entry 145) private id functions are behind a third entry of
    their own vtable."""
    lo, hi = vtable_rva, vtable_rva + 4 * PLAYER_VTABLE_ENTRIES
    return [r for r in image_refs(image, image_base, address) if not lo <= r < hi]


def patch_id(xex, seat, image_base=None, vtable_rva=ID_VTABLE_RVA):   # (seat: the id it answers; a player module
    # image's placeholder with its image_base given, image_constants)
    """The module bytes with its id function answering `seat` (li r3,<seat>; blr) -> (bytes, function address, the id
    it answered before). Unchanged bytes when it answers the seat already (Nathan's clone at seat 12, a character
    host clone with its own id stub). Refused (PlayerModuleError) when data outside the player vtable refers to the
    function (shared_id_refs): a shared stub (Soma's `li r3,1; blr`, used by its states' vtables) would change for
    all of them; such a module needs a private id stub first (its character host template's id_stub)."""
    if image_base is None:
        image_base = seat_constants(seat)["image_base"]
    a, was = id_function(xex, image_base, vtable_rva)
    if was == seat:
        return xex, a, was
    pe = _image_offset(xex)
    other = shared_id_refs(xex[pe:], image_base, a, vtable_rva)
    if other:
        raise PlayerModuleError("the id function at 0x%08X is shared: %d references outside the player vtable (e.g. "
                                "RVA 0x%X), so writing the seat's id over it would change them all; this module needs "
                                "a private id stub (its character host template's id_stub)" % (a, len(other), other[0]))
    out = bytearray(xex)
    struct.pack_into(">I", out, _image_offset(xex) + a - image_base, LI_R3 | seat)
    return bytes(out), a, was


def seat_functions(seat, id_address, image_base, secs=()):
    """The functions codegen must make for seat `seat`'s module (as FUNCTIONS: addresses at IMAGE_BASE, moved by
    functions_text): its id function at id_address (in the module at image_base), and Dana's .nathan entry points
    when the module has that section (`secs`: pe_sections). Seat 12 with Nathan's module gives exactly FUNCTIONS."""
    out = [(id_address - image_base + IMAGE_BASE,
            "character id %d (li r3,%d; blr): vtable entries %d/%d" % (seat, seat, ID_ENTRIES[0], ID_ENTRIES[1]))]
    if NATHAN_SECTION in secs:
        out += NATHAN_FUNCTIONS
    return tuple(out)


# ------------------------------------------------------------------------------------------------ pure parts
def functions_text(functions=FUNCTIONS, image_base=IMAGE_BASE):
    """module_functions.toml: FUNCTIONS (listed for IMAGE_BASE) moved to image_base."""
    return "[functions]\n" + "".join("0x%08X = {}   # %s\n" % (a - IMAGE_BASE + image_base, what)
                                     for a, what in functions)


def manifest_text(sdk_version, guest_path=GUEST_PATH, name=NAME, region="", includes=("module_functions.toml",),
                  table=None):
    """The codegen manifest: the game's default.xex as the entrypoint (codegen requires one; its output is not used)
    and the player module at its guest path, with its function list. table: the module's function_table_base (the
    "manifest" table profiles: OpenHoD on ReXGlue v0.14, enemymodule.HODFORK), else none."""
    return ('[project]\nname = "hodmod"\nsdk_version = "%s"\ngame_root = "."\n%s\n'
            '[entrypoint]\nfile_path = "default.xex"\nout_directory_path = "generated/default"\n'
            'includes = ["entry_config.toml"]\n\n'
            '[[modules]]\nguest_path = "%s"\nfile_path = "%s.dll"\nout_directory_path = "generated/%s"\n'
            'includes = [%s]\n%s' % (sdk_version, region, guest_path, name, name.lower(),
                                     ", ".join('"%s"' % i for i in includes),
                                     "function_table_base = 0x%08x\n" % table if table is not None else ""))


def missing_functions(code, functions=FUNCTIONS, image_base=IMAGE_BASE):
    """The FUNCTIONS (moved to image_base) that the generated code `code` does not define."""
    return ["sub_%08X" % (a - IMAGE_BASE + image_base) for a, _ in functions
            if not re.search(r"DEFINE_REX_FUNC\(sub_%08X\)" % (a - IMAGE_BASE + image_base), code)]


def pe_sections(xex):
    """{name: (virtual address, virtual size)} of the PE image inside a plain (uncompressed) XEX2, as the runtime's
    XexModule reads them (little-endian PE headers; .text's VirtualSize sizes the call table)."""
    try:
        if xex[:4] != b"XEX2":
            raise PlayerModuleError("not an XEX2 module")
        pe = struct.unpack_from(">I", xex, 8)[0]
        if xex[pe:pe + 2] != b"MZ":
            raise PlayerModuleError("the module's PE image is not plain (compressed or encrypted XEX)")
        nt = pe + struct.unpack_from("<I", xex, pe + 0x3C)[0]
        if xex[nt:nt + 4] != b"PE\0\0":
            raise PlayerModuleError("no PE header in the module")
        n, opt = struct.unpack_from("<H", xex, nt + 6)[0], struct.unpack_from("<H", xex, nt + 20)[0]
        s = nt + 24 + opt
        if s + 40 * n > len(xex):
            raise PlayerModuleError("the module's PE section table runs past its end (malformed XEX)")
        out = {}
        for i in range(n):
            h = xex[s + 40 * i:s + 40 * i + 40]
            out[h[:8].rstrip(b"\0").decode("latin-1")] = (struct.unpack_from("<I", h, 12)[0],
                                                           struct.unpack_from("<I", h, 8)[0])
        return out
    except struct.error as e:
        raise PlayerModuleError("malformed XEX (its headers run past its end: %s)" % e)


PAGE_SIZE = 0x10000   # (the 0x80000000 heap's page size: the runtime counts a module's pages in it)


def xex_image_size(xex):
    """The image size of a plain XEX2 as the runtime computes it (XexModule::image_size(), xex_module.h:72-84): the
    security info's page descriptors' page counts x 64 KB. Raises PlayerModuleError when the security info's own
    image size disagrees (the loader would map one size and the runtime check another) or the XEX is malformed."""
    try:
        sec = struct.unpack_from(">I", xex, 0x10)[0]
        stated = struct.unpack_from(">I", xex, sec + 4)[0]
        n = struct.unpack_from(">I", xex, sec + 0x180)[0]
        if sec + 0x184 + 24 * n > len(xex):
            raise PlayerModuleError("the module's page descriptors run past its end (malformed XEX)")
        pages = sum(struct.unpack_from(">I", xex, sec + 0x184 + 24 * i)[0] >> 4 for i in range(n))
    except struct.error as e:
        raise PlayerModuleError("malformed XEX (its security info runs past its end: %s)" % e)
    size = pages * PAGE_SIZE
    if size != stated:
        raise PlayerModuleError("the module's page descriptors give an image of 0x%X bytes, its security info 0x%X"
                                % (size, stated))
    return size


def thunk_margin(secs, text_name=".text"):
    """How many 4-byte thunks fit in the module's thunk pool (from the end of .text) before the next section after
    .text (Dana's .nathan) starts; capped at the reserve."""
    text_va, text_size = secs[text_name]
    nxt = [va for va, _ in secs.values() if va >= text_va + text_size]
    room = (min(nxt) - (text_va + text_size)) if nxt else THUNK_RESERVE
    return min(room, THUNK_RESERVE) // 4


def table_size(text_size):
    return (text_size + THUNK_RESERVE) * 2


def alloc_end(end):
    """Where the runtime's table allocation really ends: rounded up to the heap's 64 KB pages."""
    return -(-end // TABLE_ALIGN) * TABLE_ALIGN


def placement(image_base, image_size, text_size, ranges=V060_RANGES, text_va=0x10000, code_ranges=V060_CODE_RANGES,
              slot=None):
    """(table base, table end, allocation end) for a module at image_base: right after its image (the SDK's
    default), checked like the runtime does: neither the image nor the table (to the end of its 64 KB-rounded
    allocation) may touch any of `ranges` ((start, end, what)), the code range [image_base + text_va, + text_size +
    the thunk reserve) may not touch any of `code_ranges` (function_dispatcher.cpp:208), and the table must be 64 KB
    aligned. `slot` (start, end, what): a seat's room (SLOTS[seat]); the image, the table's allocation and the code
    range must all lie inside it, so the four seats' modules never touch each other. Raises PlayerModuleError naming
    the collision."""
    base = image_base + image_size
    end = base + table_size(text_size)
    aend = alloc_end(end)
    if base % TABLE_ALIGN:
        raise PlayerModuleError("the call table at 0x%08X is not 64 KB aligned" % base)
    if aend > 0x90000000:
        raise PlayerModuleError("the call table runs past the 0x80000000 heap (0x%08X)" % aend)
    if slot is not None:
        lo, hi, what = slot
        cb = image_base + text_va + text_size + THUNK_RESERVE
        if image_base < lo or max(aend, cb) > hi:
            raise PlayerModuleError("the module (image 0x%08X-0x%08X, call table to 0x%08X, code to 0x%08X) does not "
                                    "fit %s (0x%08X-0x%08X)" % (image_base, base, aend, cb, what, lo, hi))
    for lo, hi, what in ranges:
        for kind, a, b in (("image", image_base, base), ("call table", base, aend)):
            if a < hi and lo < b:
                raise PlayerModuleError("the module's %s 0x%08X-0x%08X overlaps %s (0x%08X-0x%08X)"
                                        % (kind, a, b, what, lo, hi))
    ca, cb = image_base + text_va, image_base + text_va + text_size + THUNK_RESERVE
    for lo, hi, what in code_ranges:
        if ca < hi and lo < cb:
            raise PlayerModuleError("the module's code range 0x%08X-0x%08X overlaps %s (0x%08X-0x%08X)"
                                    % (ca, cb, what, lo, hi))
    return base, end, aend


def _checkout_modules(checkout):
    """[(name, image base, image size, code base, code size, table base)] of every module a HarmonyRecomp checkout
    generates (generated/<m>/*_init.h; REX_FUNC_TABLE_BASE from out/build/win-amd64-release/build.ninja, else right
    after the image; code base / size None when the header lacks them)."""
    bn = os.path.join(checkout, "out", "build", "win-amd64-release", "build.ninja")
    tables, cur = {}, None
    if os.path.isfile(bn):
        with open(bn, encoding="utf-8", errors="replace") as f:
            for line in f:
                if not line.startswith((" ", "\t")):   # (a new statement ends the block before it)
                    m = re.match(r"build CMakeFiles/\w+\.dir/generated/([^/ ]+)/[^ ]+_recomp\.0\.cpp\.obj:", line)
                    cur = m.group(1) if m else None
                elif cur and line.startswith("  DEFINES = "):
                    t = re.search(r"-DREX_FUNC_TABLE_BASE=(0x[0-9A-Fa-f]+)", line)
                    tables[cur] = int(t.group(1), 16) if t else None
                    cur = None
    out = []
    for d in sorted(glob.glob(os.path.join(glob.escape(checkout), "generated", "*", ""))):
        text = ""
        for h in glob.glob(os.path.join(glob.escape(d), "*_init.h")):
            with open(h, encoding="utf-8", errors="replace") as f:
                text += f.read()

        def g(n):
            m = re.search(r"#define %s(?:_BUILT)? (0x[0-9A-Fa-f]+)" % n, text)   # (_BUILT: a movable module's own base)
            return int(m.group(1), 16) if m else None
        # (ReXGlue v0.14, OpenHoD: the image, code and table defines are in *_pch.h, the table base set by codegen)
        for h in glob.glob(os.path.join(glob.escape(d), "*_pch.h")):
            with open(h, encoding="utf-8", errors="replace") as f:
                text += f.read()
        ib, isz = g("REX_IMAGE_BASE"), g("REX_IMAGE_SIZE")
        if ib is None or isz is None:
            continue
        name = os.path.basename(os.path.dirname(d))
        out.append((name, ib, isz, g("REX_CODE_BASE"), g("REX_CODE_SIZE"),
                    tables.get(name) or g("REX_FUNCTION_TABLE_BASE") or ib + isz))
    return out


def checkout_ranges(checkout):
    """[(start, end, what)] of every module a HarmonyRecomp checkout generates: its image (REX_IMAGE_BASE/SIZE) and its
    call table (sized from REX_CODE_SIZE + the thunk reserve, an upper bound of the runtime's .text-sized one). []
    when the checkout is not there."""
    out = []
    for name, ib, isz, _, cs, tb in _checkout_modules(checkout):
        out.append((ib, ib + isz, "%s image" % name))
        if cs is not None:
            out.append((tb, tb + table_size(cs), "%s call table" % name))
    return out


def checkout_code_ranges(checkout):
    """[(start, end, what)] of the code range (REX_CODE_BASE + REX_CODE_SIZE + the thunk reserve) of every module a
    HarmonyRecomp checkout generates (the runtime's third check)."""
    return [(cb, cb + cs + THUNK_RESERVE, "%s code" % name)
            for name, _, _, cb, cs, _ in _checkout_modules(checkout) if cb is not None and cs is not None]


# ------------------------------------------------------------------------------------------------ build
def _checkout(p):
    """The HarmonyRecomp checkout of a profile built from it (its build tree's ../../..), else None (on a phone)."""
    if p.get("source") != "root":
        return None
    c = os.path.dirname(os.path.dirname(os.path.dirname(p["build_dir"])))
    return c if os.path.isdir(os.path.join(c, "generated")) else None


def missing_runtime_exports(imports, rt):
    """The symbols of `imports` ({runtime dll: [symbol]}) that the game's libraries lack: each dll's beside the game's
    runtime `rt` (OpenHoD on v0.14: rexkernel.dll, rexppc.dll, rexbase.dll, ...; the older PC build: rexruntime.dll alone, so
    the same as enemymodule.missing_exports). A library that is not there lacks all of its symbols."""
    lost = []
    for k, syms in imports.items():
        f = rt if k.lower() == os.path.basename(rt).lower() else os.path.join(os.path.dirname(rt), k)
        have = enemymodule.export_names(f) if os.path.isfile(f) else set()
        lost += [s for s in syms if s not in have]
    return lost


def _game_runtime(p, runtime=None):
    """The game's rexruntime.dll to check the imports against: given, or the game paths' exe
    folder's (paths.json); for another system than this PC's the one its build tree links. None when there is none."""
    if runtime:
        return runtime
    if moduletarget.of(p) not in (moduletarget.DEFAULT, moduletarget.HOST):   # (never this PC's game: the library the target's build tree links)
        return moduletarget.sdk_library(p, enemymodule.reference_commands(p)["link"], enemymodule._ninja_unescape)
    try:
        with open(os.path.join(ROOT, "paths.json"), encoding="utf-8") as f:
            exe = json.load(f).get("exe") or ""
    except (OSError, ValueError):
        return None
    rt = os.path.join(os.path.dirname(exe), p["runtime_dll"])
    return rt if exe and os.path.isfile(rt) else None


# The busy mark (enemymodule.BUSY) in a build folder names the build's process: {"pid", "process_started" (its start,
# procs.running_since), "made"}. A build killed with its program (the Mod Loader closed during a background build: its
# thread dies with it) leaves the mark behind; _busy() tells such a mark from a build that runs now, so the next build
# goes ahead at once instead of waiting hours (0.10.0: "its _building mark is fresh" for a 31-minute-old mark).
BUSY_MINUTES = 30       # (a mark older than this never counts: a player module build takes minutes, and each of
#                         its steps renews the mark)
BUSY_OLD_MINUTES = 5    # (a mark without a process id, from tools before 0.10.1: no build of theirs runs from this
#                         folder after an update; it counts this long only)
_MINE = set()           # (the build folders this process is building in now: normcase absolute paths)
_MINE_LOCK = threading.Lock()


def _norm(work):
    return os.path.normcase(os.path.abspath(work))


def _mark(work):
    """Put the busy mark into the build folder `work` for this process."""
    from . import procs
    with _MINE_LOCK:
        _MINE.add(_norm(work))
    pid = os.getpid()
    with open(os.path.join(work, enemymodule.BUSY), "w", encoding="utf-8") as f:
        json.dump({"pid": pid, "process_started": procs.running_since(pid), "made": time.time()}, f)


def _busy(work):
    """The build that may be using the build folder `work` now -> {"pid": its process id (None: an older tools'
    mark), "minutes": the mark's age}, or None: no busy mark, or a stale one: its process is gone, or that id is
    another process's now (another start time), or it is this process's id and no build of this process is in the
    folder (an earlier process had the id); older than BUSY_MINUTES; without a process id, older than
    BUSY_OLD_MINUTES. A process that is there but can't be read (another user's) counts as the build's."""
    from . import procs
    p = os.path.join(work, enemymodule.BUSY)
    try:
        with open(p, "rb") as f:
            raw = f.read(4096)
        made = os.path.getmtime(p)
    except OSError:
        return None
    try:
        rec = json.loads(raw.decode("utf-8"))
    except ValueError:
        rec = None
    rec = rec if isinstance(rec, dict) else {}
    pid, since = rec.get("pid"), rec.get("process_started")
    if isinstance(rec.get("made"), (int, float)) and not isinstance(rec.get("made"), bool):
        made = rec["made"]
    minutes = (time.time() - made) / 60.0
    busy = {"pid": pid, "minutes": minutes}
    if not (isinstance(pid, int) and not isinstance(pid, bool) and pid > 0):
        return dict(busy, pid=None) if minutes < BUSY_OLD_MINUTES else None
    if not isinstance(since, (int, float)) or isinstance(since, bool):
        since = None
    if pid == os.getpid():   # (this process: busy while one of its builds is in the folder, whatever its age)
        with _MINE_LOCK:
            mine = _norm(work) in _MINE
        now = procs.running_since(pid)
        return busy if mine and (since is None or now is None or abs(now - since) < 1) else None
    if minutes >= BUSY_MINUTES:
        return None
    now = procs.running_since(pid)
    if now is None:   # (not running, or not readable: the process list tells them apart)
        listed = {x for x, _name in procs.processes()}
        return None if listed and pid not in listed else busy
    return None if since is not None and abs(now - since) >= 1 else busy


def _unmark(work):
    with _MINE_LOCK:
        _MINE.discard(_norm(work))
    try:
        os.remove(os.path.join(work, enemymodule.BUSY))
    except OSError:
        pass


def _inside(path, folder):
    path, folder = os.path.normcase(os.path.abspath(path)), os.path.normcase(os.path.abspath(folder))
    return path == folder or path.startswith(folder.rstrip("\\/") + os.sep)


def build(profile, dll_path, out_dir, image_base=None, runtime=None, work=None, allow_unchecked_runtime=False,
          log=print, extra=None, seat=NATHAN_SEAT, id_vtable=ID_VTABLE_RVA, image=None, reloc=None,
          target=moduletarget.HOST):
    """Build seat `seat`'s host library (harmonyrecomp_dlltest<seat>.dll; 12, Nathan's, by default) for `profile` (an
    enemymodule.PROFILES name) from the module `dll_path` (dllTest12.dll from xexclone.build, a plain XEX2 at
    image_base) into out_dir. `runtime`: the rexruntime.dll whose exports the imports are checked against (default:
    the game in use); when there is none the build is refused unless allow_unchecked_runtime (the development path),
    and the json then says the check was skipped. `image_base`: the seat's base (BASES; another is refused). The
    module's id function (found through its vtable at RVA `id_vtable`, patch_id) is patched to answer the seat in the
    bytes codegen reads, and listed for codegen (seat_functions). `work`: the build folder (default
    work/player_modules/<profile>/dllTest<seat>): refused while another build uses it (its busy mark names a process
    that runs: _busy), else emptied first; removed after a successful build (the outputs are in out_dir, which may not
    lie inside it); kept after a failed one with its logs (codegen.log, compile_<source>.log, link.log) and without
    the busy mark, so the next build may empty it. `extra`: module code compiled over the generated functions
    (tools/nathanmodule's nathanmodule.extra(): Nathan's DSS), a dict of "sources" (C++ files, each compiled with the reference module's
    flags), "includes" (folders added for them), "header_define" (the macro naming the module's generated header,
    as -D<name>="<header>"), "functions" ((address, what) pairs codegen must make too, checked as FUNCTIONS) and
    "patch" (a function (xex, image_base) -> the module bytes codegen reads). Returns the description, also written
    to out_dir/dllTest<seat>.<profile>.json. `image`: an OpenHoD player module image's image_constants instead of the
    seat's (its names, base, slot and id placeholder; <name>.<profile>.json). `reloc`: for an image that runs at any
    address (image_constants' "relocatable"), and only then: the bytes of the same image made at another base
    (relocmodule.reloc, as enemymodule.build's). `target`: the system it is for, as enemymodule.build's."""
    sc = image if image is not None else seat_constants(seat)
    if bool(sc.get("relocatable")) != (reloc is not None):
        raise PlayerModuleError("a module that runs at any address is built from two images of it, another from one")
    if reloc is not None and extra:
        raise PlayerModuleError("a module with extra code can't be built for any address")
    if image_base is None:
        image_base = sc["image_base"]
    if image_base != sc["image_base"]:
        raise PlayerModuleError("%s's module is at 0x%08X, not 0x%08X" % (
            sc["name"] if image is not None else "seat %d" % seat, sc["image_base"], image_base))
    t0 = time.time()
    times = {}
    if profile == "dojutsu":
        raise PlayerModuleError("the Dojutsu recomp is not supported (player modules build for OpenHoD's)")
    if profile not in enemymodule.PROFILES:
        raise PlayerModuleError("unknown recomp profile %s" % profile)
    missing = enemymodule.available(profile, target)
    if missing:
        raise PlayerModuleError("%s: %s" % (enemymodule.PROFILES[profile]["title"], missing))
    p = enemymodule.profile(profile, target)
    key = moduletarget.tag(profile, target)
    rt = _game_runtime(p, runtime)
    if rt and not os.path.isfile(rt):
        raise PlayerModuleError("the game runtime %s is not there" % rt)
    if not rt and not allow_unchecked_runtime:
        raise PlayerModuleError("no game runtime (%s) found to check the module's imports against (paths.json's exe "
                                "folder); pass the runtime, or allow_unchecked_runtime for a "
                                "development build" % p.get("runtime_dll", "rexruntime.dll"))
    with open(dll_path, "rb") as f:
        xex = f.read()
    secs = pe_sections(xex)
    if ".text" not in secs:
        raise PlayerModuleError("the module has no .text section")
    text_va, text_size = secs[".text"]
    image_size = xex_image_size(xex)
    margin = thunk_margin(secs)
    ranges, code_ranges = list(V060_RANGES), list(V060_CODE_RANGES)
    co = _checkout(p)
    if co:
        ranges += checkout_ranges(co)
        code_ranges += checkout_code_ranges(co)
    table, table_end, table_alloc = placement(image_base, image_size, text_size, ranges, text_va, code_ranges,
                                              slot=sc["slot"])
    log("call table 0x%08X-0x%08X (allocated to 0x%08X; after the image 0x%08X-0x%08X)"
        % (table, table_end, table_alloc, image_base, image_base + image_size))

    work = work or os.path.join(ROOT, "work", "player_modules", key, sc["name"])
    if _inside(out_dir, work):
        raise PlayerModuleError("the output folder %s lies inside the build folder %s (which is emptied)"
                                % (out_dir, work))
    _claim(work)

    def step(text):   # (each step's line also renews the busy mark: BUSY_MINUTES counts from the last step)
        try:
            _mark(work)
        except OSError:
            pass
        log(text)
    try:
        info = _build_in(work, p, profile, xex, out_dir, image_base, image_size, text_va, text_size, margin, table,
                         table_end, table_alloc, rt, times, step, extra or {}, sc, secs, id_vtable, reloc)
        info["seconds"] = dict(times, total=round(time.time() - t0, 1))
        with open(os.path.join(out_dir, sc["name"] + "." + key + ".json"), "w", newline="\n") as f:
            json.dump(info, f, indent=1)
    except BaseException:
        _unmark(work)   # (kept with its logs; not busy any more, so the next build empties it)
        raise
    shutil.rmtree(work, ignore_errors=True)   # (the outputs are in out_dir)
    _unmark(work)
    return info


def _claim(work):
    """Make the build folder `work` this build's: refused while another build uses it (_busy), else emptied (a stale
    mark and a failed build's logs go with it) and marked (_mark)."""
    if os.path.isdir(work):
        who = _busy(work)
        if who and who["pid"] is not None:
            raise PlayerModuleError("another build (process %d, started %d minutes ago) is using %s: wait for it to "
                                    "end, then try again" % (who["pid"], who["minutes"], work))
        if who:
            raise PlayerModuleError("another build may be using %s: an older version of the tools marked it busy %d "
                                    "minutes ago (its %s mark names no process), which counts for %d minutes: try "
                                    "again then" % (work, who["minutes"], enemymodule.BUSY, BUSY_OLD_MINUTES))
        shutil.rmtree(work, ignore_errors=True)
        if os.path.exists(work):
            raise PlayerModuleError("could not empty the build folder %s (a file in it is in use)" % work)
    os.makedirs(work)
    _mark(work)


def _build_in(work, p, profile, xex, out_dir, image_base, image_size, text_va, text_size, margin, table, table_end,
              table_alloc, rt, times, log, extra, sc, secs, id_vtable, reloc=None):
    """build()'s steps inside the build folder; returns the description (build() writes it)."""
    unknown = set(extra) - {"sources", "includes", "header_define", "functions", "patch"}
    if unknown:
        raise PlayerModuleError("unknown extra fields %s" % ", ".join(sorted(unknown)))
    NAME, TARGET, LIBRARY = sc["name"], sc["target"], sc["library"]   # (this seat's, shadowing seat 12's)
    target, modules_line = moduletarget.of(p), sc["modules_line"]
    key = moduletarget.tag(profile, target)
    if target != moduletarget.DEFAULT:
        LIBRARY = modulelib.library_file(TARGET, target)
        modules_line = modules_line.replace(modulelib.list_path(sc["library"]), modulelib.list_path(LIBRARY))
    seat = sc["seat"] if sc["seat"] is not None else sc["id_value"]   # (an image's: its id placeholder)
    xex, id_at, id_was = patch_id(xex, seat, image_base, id_vtable)
    if id_was != seat:
        log("id function 0x%08X: li r3,%d -> li r3,%d (seat %d)" % (id_at, id_was, seat, seat))
    functions = seat_functions(seat, id_at, image_base, secs) + tuple(extra.get("functions", ()))
    extra_sources = list(extra.get("sources", ()))
    for s in extra_sources:
        if not os.path.isfile(s):
            raise PlayerModuleError("the extra source %s is not there" % s)
    codegen_xex = extra["patch"](xex, image_base) if extra.get("patch") else xex
    if len(codegen_xex) != len(xex):
        raise PlayerModuleError("the extra patch changed the module's size")
    sites = None
    if reloc is not None:   # (the library moves the module file itself, so the file must be the bytes it was built from)
        if id_was != seat or not enemymodule.PROFILES[profile].get("relocatable"):
            raise PlayerModuleError("the module can't be built for any address: %s" % (
                "its id function answers %d, not %d" % (id_was, seat) if id_was != seat else
                "%s can't run one" % p["title"]))
        try:
            sites = relocmodule.reloc(codegen_xex, bytes(reloc))
        except relocmodule.RelocError as e:
            raise PlayerModuleError("the module can't be built for any address: %s" % e) from None
        if sites.base != image_base:
            raise PlayerModuleError("the module's image is at 0x%08X, not 0x%08X" % (sites.base, image_base))
    with open(os.path.join(work, NAME + ".dll"), "wb") as f:
        f.write(codegen_xex)
    try:   # (with the fork's title update patch beside it: enemymodule.copy_entrypoint)
        enemymodule.copy_entrypoint(p, work)
    except enemymodule.ModuleBuildError as e:
        raise PlayerModuleError(str(e))
    shutil.copyfile(p["entry_config"], os.path.join(work, "entry_config.toml"))
    region = "function_table_region_base = 0x8A000000\n" if p["table"] == "pch" else ""
    with open(os.path.join(work, "module_functions.toml"), "w", newline="\n") as f:
        f.write(functions_text(functions, image_base=image_base))
    with open(os.path.join(work, "manifest.toml"), "w", newline="\n") as f:
        f.write(manifest_text(p["sdk_version"], guest_path=sc["guest_path"], name=NAME, region=region,
                              table=table if p["table"] == "manifest" else None))
    for inc in enemymodule._config_includes(p["entry_config"]):   # (OpenHoD's includes its hooks file beside it)
        shutil.copyfile(inc, os.path.join(work, os.path.basename(inc)))

    log("codegen (%s)…" % p["title"])
    t = time.time()
    r = moduletarget.RUN([p["codegen"], "-f", "codegen", "manifest.toml"], cwd=work, capture_output=True, text=True, encoding="utf-8", errors="replace")
    with open(os.path.join(work, "codegen.log"), "w") as f:
        f.write(r.stdout + r.stderr)
    times["codegen"] = round(time.time() - t, 1)
    gen = os.path.join(work, "generated", NAME.lower())
    if r.returncode or not os.path.exists(os.path.join(gen, "sources.cmake")):
        raise PlayerModuleError("codegen failed: %s" % (r.stdout + r.stderr).strip().splitlines()[-1:])
    text = ""
    for h in glob.glob(os.path.join(glob.escape(gen), "*_pch.h")) + glob.glob(os.path.join(glob.escape(gen), "*_init.h")):
        with open(h) as f:
            text += f.read()

    def define(n):
        m = re.search(r"#define %s (0x[0-9A-Fa-f]+)" % n, text)
        return int(m.group(1), 16) if m else None
    if define("REX_IMAGE_BASE") != image_base or define("REX_IMAGE_SIZE") != image_size:
        raise PlayerModuleError("codegen placed the image elsewhere (0x%X, size 0x%X)"
                                % (define("REX_IMAGE_BASE") or 0, define("REX_IMAGE_SIZE") or 0))
    code_base, code = define("REX_CODE_BASE"), define("REX_CODE_SIZE")
    if code_base != image_base + text_va:
        raise PlayerModuleError("codegen's code starts at 0x%X, the module's .text at 0x%X"
                                % (code_base or 0, image_base + text_va))
    # (indirect calls index the table by (address - REX_CODE_BASE) * 2; the runtime sizes it from .text + the thunk
    # reserve, so code past .text, such as a section added after it, must stay inside that reserve)
    if code is None or code > text_size + THUNK_RESERVE:
        raise PlayerModuleError("codegen's code (0x%X) runs past the call table the runtime allocates" % (code or 0))
    if p["table"] == "manifest" and define("REX_FUNCTION_TABLE_BASE") != table:   # (the manifest's base, in *_pch.h)
        raise PlayerModuleError("codegen placed the call table elsewhere (0x%X, not 0x%08X)"
                                % (define("REX_FUNCTION_TABLE_BASE") or 0, table))
    if p["table"] == "pch":
        h = glob.glob(os.path.join(glob.escape(gen), "*_pch.h"))[0]
        with open(h) as f:
            tx = f.read()
        t2 = re.sub(r"#define REX_FUNCTION_TABLE_BASE 0x[0-9A-Fa-f]+ull",
                    "#define REX_FUNCTION_TABLE_BASE 0x%Xull" % table, tx)
        if t2 == tx:
            raise PlayerModuleError("no REX_FUNCTION_TABLE_BASE in %s" % os.path.basename(h))
        with open(h, "w") as f:
            f.write(t2)
    with open(os.path.join(gen, "sources.cmake")) as f:
        sources = re.findall(r"\$\{CMAKE_CURRENT_LIST_DIR\}/(\S+\.cpp)", f.read())
    gen_code = ""
    for s in sources:
        with open(os.path.join(gen, s), encoding="utf-8", errors="replace") as f:
            gen_code += f.read()
    lost_funcs = missing_functions(gen_code, functions, image_base=image_base)
    if lost_funcs:
        raise PlayerModuleError("codegen did not make %s (reached only through the vtable / state table: the module "
                                "would crash there)" % ", ".join(lost_funcs))
    # (the thunk pool overlaps .nathan, safe only while no code of this module asks for thunks: see the docstring)
    if "__imp__XexGetProcedureAddress" in gen_code:
        raise PlayerModuleError("the generated code imports __imp__XexGetProcedureAddress: its thunks would go to this "
                                "module's pool, which reaches .nathan's table slots after %d of them" % margin)
    del gen_code
    sdk_image = None   # (OpenHoD: what its SDK asks of a library, fixed ones too: they hold the same PPCImage)
    if profile == "hodfork":
        try:
            sdk_image = relocmodule.headers_sdk_image(
                p.get("sdk_include") or os.path.join(os.path.dirname(os.path.dirname(p["codegen"])), "include"))
        except relocmodule.RelocError as e:
            raise PlayerModuleError("the module can't be built: %s" % e) from None
    if sites:   # (after the checks above, which read the addresses as codegen wrote them)
        try:
            sources = relocmodule.patch_generated(gen, sources, sites, sdk_image or 1)
        except relocmodule.RelocError as e:
            raise PlayerModuleError("the module can't be built for any address: %s" % e) from None

    ref = enemymodule.reference_commands(p)
    sdk_sources = []   # (v0.14: the reference's sources outside generated/, the SDK's host allocation stub)
    if p.get("ref_extra_sources"):
        sdk_sources = list(ref.get("extra_sources") or ())
        if not sdk_sources:
            raise PlayerModuleError("the reference module %s has no SDK sources of its own (its host allocation stub)"
                                    % ref["module"])
    env = dict(enemymodule.msvc_env(p))
    compiler = ref["compiler"]
    if not compiler:
        raise PlayerModuleError("no compiler in the rule %s" % ref["compile_rule"][:120])
    comp = ref["comp"]
    defines = enemymodule.module_defines(comp["DEFINES"], ref["module"], TARGET,
                                         table if p["table"] == "define" else None)
    includes = enemymodule._remap(enemymodule._ninja_unescape(comp["INCLUDES"]), p)
    includes = enemymodule.replace_gen_include(includes, ref["gen_dir"], gen)
    if gen.replace("\\", "/") not in includes:
        raise PlayerModuleError("the reference module's include folder was not found in its flags")
    flags = enemymodule._strip_pch(enemymodule._ninja_unescape(comp["FLAGS"])) + enemymodule._prefix_maps(p)
    objdir = os.path.join(work, "obj")
    os.makedirs(objdir)
    extra_flags = ""
    if extra_sources:
        header = os.path.basename((glob.glob(os.path.join(glob.escape(gen), "*_init.h")) or [""])[0])
        if not header:
            raise PlayerModuleError("codegen made no *_init.h for the extra sources")
        extra_flags = "".join(' -I"%s"' % d.replace("\\", "/") for d in extra.get("includes", ()))
        if extra.get("header_define"):
            extra_flags += ' -D%s=\\"%s\\"' % (extra["header_define"], header)
    sources = sources + extra_sources + sdk_sources
    log("compiling %d sources…" % len(sources))
    t = time.time()

    def compile_one(src):
        obj = os.path.join(objdir, os.path.basename(src) + ".obj")
        more = extra_flags if src in extra_sources else ""
        cmd = '%s %s%s %s %s -o "%s" -c "%s"' % (compiler, defines, more, includes, flags, obj, os.path.join(gen, src))
        rr = moduletarget.run(cmd, env=env, capture_output=True, text=True, encoding="utf-8", errors="replace", cwd=work)
        if rr.returncode:
            with open(os.path.join(work, "compile_%s.log" % os.path.basename(src)), "w") as f:
                f.write(rr.stdout + rr.stderr)
            raise PlayerModuleError("compile of %s failed:\n%s" % (src, (rr.stderr or rr.stdout)[-2000:]))
        return obj

    import concurrent.futures
    with concurrent.futures.ThreadPoolExecutor(p.get("jobs") or max(2, min(8, (os.cpu_count() or 4) // 2))) as ex:
        objs = list(ex.map(compile_one, sources))
    times["compile"] = round(time.time() - t, 1)
    link = ref["link"]
    dll = os.path.join(work, LIBRARY)
    cmd = moduletarget.link_command(p, compiler, link, dll, objs, work, TARGET, enemymodule._ninja_unescape,
                                    enemymodule._remap, enemymodule.PDB_NAME_ONLY)
    log("linking…")
    t = time.time()
    rr = moduletarget.run(cmd, env=env, capture_output=True, text=True, encoding="utf-8", errors="replace", cwd=moduletarget.link_folder(p, work))
    with open(os.path.join(work, "link.log"), "w") as f:
        f.write(rr.stdout + rr.stderr)
    times["link"] = round(time.time() - t, 1)
    if rr.returncode or not os.path.exists(dll):
        raise PlayerModuleError("link failed:\n%s" % (rr.stderr or rr.stdout)[-2000:])
    with open(dll, "rb") as f:
        blob = f.read()
    left = [] if p.get("recipe") and not p.get("pc_kit") else enemymodule.private_hits(blob)   # (a phone's names nobody and is never shared)
    if left:
        raise PlayerModuleError(enemymodule.leak_message(blob, left))
    exports = enemymodule.export_names(dll)
    lacking = [e for e in p.get("module_exports", ("ReXModule_Register", "ReXModule_TableBase")) if e not in exports]
    if lacking:
        raise PlayerModuleError("the built module does not export %s" % ", ".join(lacking))
    if target == moduletarget.DEFAULT:
        imports = enemymodule.runtime_imports(dll, p.get("runtime_prefix", "rexruntime"))
    else:
        try:
            imports = moduletarget.imports(dll, p, compiler, link, enemymodule._ninja_unescape)
        except ValueError as e:
            raise PlayerModuleError(str(e)) from None
    lost = missing_runtime_exports(imports, rt) if rt else None
    if lost:
        raise PlayerModuleError("the built module needs %d functions the game's %s lacks (%s…), so it was not kept"
                                % (len(lost), os.path.basename(rt), lost[0][:60]))
    os.makedirs(out_dir, exist_ok=True)
    jp = os.path.join(out_dir, NAME + "." + key + ".json")
    if os.path.exists(jp):   # (the description goes first, so an interrupted rebuild never pairs a new DLL with it)
        os.remove(jp)
    shutil.copyfile(dll, os.path.join(out_dir, LIBRARY))
    stamp = modulelib.stamp(rt).split() if rt else None   # (Windows: its time stamp and its size)
    code_lo = image_base + text_va
    return {**({"target": target} if target != moduletarget.DEFAULT else {}),
            **({"relocatable": True, "layout": relocmodule.LAYOUT} if sites else {}),
            **({relocmodule.INFO_KEY: sdk_image} if sdk_image is not None else {}),   # (relocmodule.runs_anywhere)
            "name": NAME, "seat": sc["seat"], "profile": key, "source": p["source"], "guest_path": sc["guest_path"],
            "pe_name": sc["pe_name"],
            "library": LIBRARY, "image_base": "0x%08X" % image_base, "image_size": "0x%X" % image_size,
            "text": ["0x%08X" % code_lo, "0x%X" % text_size], "code_size": "0x%X" % code,
            "code_range": ["0x%08X" % code_lo, "0x%08X" % (code_lo + text_size + THUNK_RESERVE)],
            "table_base": "0x%08X" % table, "table_end": "0x%08X" % table_end,
            "table_alloc_end": "0x%08X" % table_alloc,
            "thunk_pool": "0x%08X" % (code_lo + text_size), "thunk_margin": margin,
            "functions": ["0x%08X" % (a - IMAGE_BASE + image_base) for a, _ in functions],
            "extra_sources": [os.path.basename(s) for s in extra_sources],
            "runtime_imports": imports, "runtime_checked": os.path.basename(rt) if rt else None,
            "runtime_check": "checked" if rt else "skipped: no game runtime found (allow_unchecked_runtime)",
            "runtime_stamp": stamp,
            "id_function": "0x%08X" % id_at, "id_was": id_was, "modules_line": modules_line}
