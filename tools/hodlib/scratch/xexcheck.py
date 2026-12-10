"""Check a plain XEX2 DLL against what the loaders and codegens need (FROM_SCRATCH_ENEMY_DESIGN.md P0.3), and read
one for the harness.

check(xex) -> [problem] (empty when it is fine). It checks:
  * the XEX2 header: magic, module flags title | DLL, header size, security offset inside the header, optional
    headers inside the header; FILE_FORMAT_INFO present with no encryption and no compression; IMAGE_BASE equal to
    the security info's load address; no import libraries;
  * the security info: image size = the file after the header, page descriptors covering it exactly, 64 KB pages;
  * the PE image: MZ word, PE signature, machine 0x01F2, 32BIT_MACHINE, optional header 0x10B / 0xE0 bytes,
    subsystem 14, image base and size equal to the XEX's, sections inside the image and on pages of their kind
    (executable sections on code pages only, code pages holding only executable sections);
  * .pdata: present (exception directory), entries sorted, not overlapping, inside executable sections, with the
    32-bit flag; every function start and the entry point among them;
  * export 1: the XEX export table at the address the security info names, its magic, ordinal 1 = a .pdata start;
  * the code: every word decodes, no r2 / r13, no VMX (ppcasm.check_subset);
  * a clone slot address and room for the indirect-call table (hodlib/enemyclone.py SLOT_*, TABLE_OFFSET).
"""
import struct

from . import ppcasm

PAGE = 0x10000


def _be(b, o):
    return struct.unpack_from(">I", b, o)[0]


def parse(xex):
    """-> {"flags", "header_size", "sec", "opts": {key: value}, "base", "image", "image_size", "entry", "exports",
    "pages": [(count, type)]}; raises ValueError for a file that is not a plain XEX2."""
    x = bytes(xex)
    if x[:4] != b"XEX2":
        raise ValueError("not an XEX2 file")
    flags, hsize, _, sec, n = struct.unpack_from(">IIIII", x, 4)
    if hsize > len(x) or sec + 0x184 > hsize or 0x18 + 8 * n > hsize:
        raise ValueError("header fields out of range")
    opts = {}
    for i in range(n):
        k, v = struct.unpack_from(">II", x, 0x18 + 8 * i)
        opts[k] = v
    img = x[hsize:]
    pages = []
    for i in range(_be(x, sec + 0x180)):
        o = sec + 0x184 + 24 * i
        if o + 24 > hsize:
            raise ValueError("page descriptors past the header")
        w = _be(x, o)
        pages.append((w >> 4, w & 15))
    return {"flags": flags, "header_size": hsize, "sec": sec, "opts": opts, "base": opts.get(0x10201, _be(x, sec + 0x110)),
            "load": _be(x, sec + 0x110), "image": img, "image_size": _be(x, sec + 4), "entry": opts.get(0x10100),
            "exports": _be(x, sec + 0x160), "pages": pages, "raw": x}


def export1(info):
    """The address of export ordinal 1 from the XEX export table (as XexModule::GetProcAddress reads it)."""
    base, img = info["base"], info["image"]
    o = info["exports"] - base
    magic = struct.unpack_from(">3I", img, o)
    if magic != (0x48000000, 0x00485645, 0x48000000):
        raise ValueError("bad export table magic")
    ib, count, first = struct.unpack_from(">III", img, o + 32)
    if not first <= 1 < first + count:
        raise ValueError("no ordinal 1")
    return (ib << 16) + _be(img, o + 44 + 4 * (1 - first))


def pe(img):
    p = struct.unpack_from("<I", img, 0x3C)[0]
    nsec, = struct.unpack_from("<H", img, p + 6)
    opt = p + 24
    secs = []
    for i in range(nsec):
        o = opt + 0xE0 + 40 * i
        name = img[o:o + 8].rstrip(b"\0").decode("latin-1")
        vs, va, rs, ra = struct.unpack_from("<IIII", img, o + 8)
        secs.append({"name": name, "va": va, "vsize": vs, "raw": ra, "rsize": rs, "flags": struct.unpack_from("<I", img, o + 36)[0]})
    exc = struct.unpack_from("<II", img, opt + 96 + 8 * 3)
    return {"pe": p, "machine": struct.unpack_from("<H", img, p + 4)[0], "chars": struct.unpack_from("<H", img, p + 22)[0],
            "optsize": struct.unpack_from("<H", img, p + 20)[0], "magic": struct.unpack_from("<H", img, opt)[0],
            "entry_rva": struct.unpack_from("<I", img, opt + 16)[0], "base": struct.unpack_from("<I", img, opt + 28)[0],
            "image_size": struct.unpack_from("<I", img, opt + 56)[0], "subsystem": struct.unpack_from("<H", img, opt + 68)[0],
            "sections": secs, "exception": exc}


def pdata(img, base, p):
    rva, size = p["exception"]
    out = []
    for i in range(size // 8):
        start, w = struct.unpack_from(">II", img, rva + 8 * i)
        out.append((start, w & 0xFF, (w >> 8) & 0x3FFFFF, (w >> 30) & 1, (w >> 31) & 1))
    return out


def check(xex, functions=None, slot_rules=True):
    """[problem] of a plain XEX2 DLL; functions: function starts that must be in .pdata (the generator's list)."""
    probs = []
    try:
        info = parse(xex)
    except (ValueError, struct.error) as e:
        return [str(e)]
    x, img, base = info["raw"], info["image"], info["base"]
    if info["flags"] & 0x9 != 0x9:
        probs.append("module flags are not title | DLL (0x%X)" % info["flags"])
    ff = info["opts"].get(0x3FF)
    if ff is None:
        probs.append("no FILE_FORMAT_INFO")
    else:
        size, enc, comp = struct.unpack_from(">IHH", x, ff)
        if enc or comp:
            probs.append("encrypted or compressed (enc %d, comp %d): we write plain files" % (enc, comp))
    if 0x10201 in info["opts"] and info["opts"][0x10201] != info["load"]:
        probs.append("IMAGE_BASE differs from the security info's load address")
    if 0x103FF in info["opts"]:
        probs.append("it has import libraries (none are needed)")
    if base & 0xFFFF:
        probs.append("image base not on a 64 KB boundary")
    if info["image_size"] != len(img):
        probs.append("image size %X but the file holds %X after the header" % (info["image_size"], len(img)))
    if info["image_size"] % PAGE:
        probs.append("image size is not a whole number of 64 KB pages")
    if sum(c for c, _ in info["pages"]) * PAGE != info["image_size"]:
        probs.append("page descriptors do not cover the image")
    kinds = []
    for c, t in info["pages"]:
        if t not in (1, 2, 3):
            probs.append("page type %d" % t)
        kinds += [t] * c
    if len(img) < 0x400 or _be(img, 0) != 0x4D5A9000:
        probs.append("the image does not start with 4D 5A 90 00")
        return probs
    try:
        p = pe(img)
    except struct.error:
        return probs + ["damaged PE header"]
    if img[p["pe"]:p["pe"] + 4] != b"PE\0\0":
        probs.append("no PE signature")
    if p["machine"] != 0x01F2:
        probs.append("machine %X is not PowerPC big endian (0x1F2)" % p["machine"])
    if not p["chars"] & 0x100:
        probs.append("not marked 32BIT_MACHINE")
    if p["magic"] != 0x10B or p["optsize"] != 0xE0:
        probs.append("optional header is not 0x10B / 0xE0 bytes")
    if p["subsystem"] != 14:
        probs.append("subsystem %d is not Xbox (14)" % p["subsystem"])
    if p["base"] != base or p["image_size"] != info["image_size"]:
        probs.append("PE image base / size differ from the XEX's")
    execs = []
    for s in p["sections"]:
        if s["va"] + s["vsize"] > len(img) or s["raw"] != s["va"]:
            probs.append("section %s outside the image or not flat" % s["name"])
            continue
        ex = bool(s["flags"] & 0x20000000)
        for pg in range(s["va"] // PAGE, (s["va"] + max(s["vsize"], 1) - 1) // PAGE + 1):
            if pg < len(kinds) and (kinds[pg] == 1) != ex:
                probs.append("section %s sits on a %s page" % (s["name"], {1: "code", 2: "data", 3: "read-only"}[kinds[pg]]))
                break
        if ex:
            execs.append((base + s["va"], base + s["va"] + s["vsize"]))
    for pg, t in enumerate(kinds):
        if t == 1 and not any(a <= base + pg * PAGE < b or base + pg * PAGE <= a < base + (pg + 1) * PAGE for a, b in execs):
            probs.append("code page %d holds no executable section" % pg)
    rva, size = p["exception"]
    if not size:
        probs.append("no exception directory (.pdata): codegen needs it")
        return probs
    pd = pdata(img, base, p)
    starts = set()
    end = 0
    for start, prolog, words, b32, exflag in pd:
        if start < end:
            probs.append(".pdata entries not sorted or overlapping at %08X" % start)
        end = start + 4 * words
        if not words:
            probs.append(".pdata entry %08X has length 0" % start)
        if not b32:
            probs.append(".pdata entry %08X lacks the 32-bit flag" % start)
        if prolog > words:
            probs.append(".pdata entry %08X: prolog longer than the function" % start)
        if not any(a <= start and start + 4 * words <= b for a, b in execs):
            probs.append(".pdata entry %08X outside the code" % start)
        starts.add(start)
    for f in functions or ():
        if f not in starts:
            probs.append("function %08X has no .pdata entry" % f)
    covered = sum(4 * w for _, _, w, _, _ in pd)
    code = sum(b - a for a, b in execs)
    if covered != code:
        probs.append(".pdata covers %d of %d code bytes (codegen would not see the rest)" % (covered, code))
    if info["entry"] is not None and info["entry"] not in starts:
        probs.append("the entry point %08X is not a function" % info["entry"])
    try:
        e1 = export1(info)
        if e1 not in starts:
            probs.append("export 1 (%08X) is not a function" % e1)
    except (ValueError, struct.error) as e:
        probs.append("export table: %s" % e)
    for a, b in execs:
        probs += ppcasm.check_subset(img[a - base:b - base], a)
    if slot_rules:
        from ..enemyclone import SLOT_SIZE, TABLE_OFFSET, is_slot, slot_text
        if not is_slot(base):
            probs.append("image base %08X is not a guest slot (%s)" % (base, slot_text()))
        if info["image_size"] > TABLE_OFFSET:
            probs.append("image larger than its slot leaves room for (0x%X)" % TABLE_OFFSET)
        if code and (code + 0x10000) * 2 > SLOT_SIZE - TABLE_OFFSET:
            probs.append("code too large for the slot's indirect-call table")
    return probs
