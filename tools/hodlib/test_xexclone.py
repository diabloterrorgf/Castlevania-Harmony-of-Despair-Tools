"""The `xex-clone` converter (hodlib/xexclone.py): Nathan's dllTest12.dll from Simon's dllSimon.dll.

  .venv/Scripts/python.exe -I tools/hodlib/test_xexclone.py
Synthetic checks always: a small fake XEX2 (header, security info, PE image with code and data sections) rebased
(code high halves, data words, entry point, image base, load address, PE name, no padding), the patch step on plain
bytes, and every refusal. With Dana's repo (read, never run): our pinned shas and patch list equal his
nathan_module_patches.json. With package 15 (Simon 8-bit) in the older game's content folder: the real build
gives Dana's rebased and final sha256, and wrong inputs are refused. When Dana's repo or package 15 is missing, a
SKIPPED line says so (exit code still 0). Nothing is kept on disk, but unpacking writes two temporary files to a
private folder in the system temp directory: a copy of the source for hodxex.exe and the decrypted image it writes
back; both are removed afterwards.
"""
import hashlib
import json
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
REPO = os.path.dirname(TOOLS)
sys.path.insert(0, TOOLS)
from hodlib import xexclone as xc  # noqa: E402

DANA_PATCHES = os.path.join(REPO, "work", "cvhdmods_dl", "x", "CVHDmods-main", "mods", "nathan", "data",
                            "nathan_module_patches.json")
FAILS = []
E = xc.XexCloneError


def check(ok, what):
    print("%s  %s" % ("ok  " if ok else "FAIL", what))
    if not ok:
        FAILS.append(what)


def raises(fn, what, text="", kind=E):
    try:
        fn()
    except kind as e:
        check(text in str(e), "%s (%s)" % (what, e))
        return
    except Exception as e:  # noqa: BLE001
        check(False, "%s: %s instead of %s (%s)" % (what, type(e).__name__, kind.__name__, e))
        return
    check(False, "%s: nothing raised" % what)


def sha(b):
    return hashlib.sha256(b).hexdigest()


def be(b, o):
    return struct.unpack_from(">I", b, o)[0]


OLD = 0x835A0000
PE_OFF = 0x400
SEC = 0x100
IMG = 0x3000


def fake_xex(name=b"dllSimon.dll", sec_size=IMG):
    """(xex bytes, flat image): a plain XEX2 whose image has .text at 0x1000 and .rdata at 0x2000; `sec_size` is the
    security info's image size field."""
    img = bytearray(IMG)
    img[:2] = b"MZ"
    pe = 0x80
    struct.pack_into("<I", img, 0x3C, pe)
    img[pe:pe + 4] = b"PE\0\0"
    struct.pack_into("<H", img, pe + 6, 2)
    struct.pack_into("<H", img, pe + 20, 0xE0)
    struct.pack_into("<I", img, pe + 24 + 28, OLD)
    s = pe + 24 + 0xE0
    for i, (nm, rva, vs) in enumerate(((b".text", 0x1000, 0x100), (b".rdata", 0x2000, 0x100))):
        img[s + 40 * i:s + 40 * i + 8] = nm.ljust(8, b"\0")
        struct.pack_into("<II", img, s + 40 * i + 8, vs, rva)
    struct.pack_into(">I", img, 0x1000, 0x3D60835A)   # lis r11, 0x835A (inside the image's range)
    struct.pack_into(">I", img, 0x1004, 0x3D601234)   # lis r11, 0x1234 (outside: stays)
    struct.pack_into(">I", img, 0x1008, 0x396B5000)   # addi r11, r11, 0x5000 (low half: stays)
    struct.pack_into(">I", img, 0x2000, OLD + 0x1000)  # pointer into the image
    struct.pack_into(">I", img, 0x2004, 0x3F800000)    # 1.0f: stays
    struct.pack_into(">I", img, 0x2008, OLD + IMG)     # just past the end: stays
    x = bytearray(PE_OFF)
    x[:4] = b"XEX2"
    struct.pack_into(">III", x, 8, PE_OFF, 0, SEC)
    hdrs = [(0x3FF, 0x80), (0x10100, OLD + 0x1000), (0x10201, OLD), (0x183FF, 0x90)]
    struct.pack_into(">I", x, 0x14, len(hdrs))
    for i, (k, v) in enumerate(hdrs):
        struct.pack_into(">II", x, 0x18 + 8 * i, k, v)
    struct.pack_into(">IHH", x, 0x80, 8, 1, 2)          # file format info: size, encryption 1, compression 2
    struct.pack_into(">I", x, 0x90, 4 + 16)              # original PE name, 16 bytes of room
    x[0x94:0x94 + len(name)] = name
    struct.pack_into(">I", x, SEC + 4, sec_size)         # image size
    struct.pack_into(">I", x, SEC + 0x110, OLD)          # load address
    return bytes(x) + bytes(img), bytes(img)


def synthetic():
    x, img = fake_xex()
    NEW = 0x836C0000
    out, rep = xc.rebase(x, img, NEW, "dllTest12.dll")
    d = NEW - OLD
    im = out[PE_OFF:]
    check(len(out) == PE_OFF + IMG and be(out, SEC + 4) == be(x, SEC + 4) == IMG,
          "rebase: no clone slot padding, the security info keeps the source's own image size")
    # a source whose security info size differs from the image: writing len(image) would hide it, so it is refused
    x2, _ = fake_xex(sec_size=IMG + 0x1000)
    raises(lambda: xc.rebase(x2, img, NEW, "dllTest12.dll"),
           "rebase refuses an image whose size is not the security info's own value",
           "the image is 0x3000 bytes but the module's security info says 0x4000")
    check(be(im, 0x1000) == 0x3D600000 | (0x835A + (d >> 16)) and be(im, 0x1004) == 0x3D601234 and
          be(im, 0x1008) == 0x396B5000, "rebase: lis high half inside the image moved, others left")
    check(be(im, 0x2000) == NEW + 0x1000 and be(im, 0x2004) == 0x3F800000 and be(im, 0x2008) == OLD + IMG,
          "rebase: data word into the image moved, a float and an out-of-range word left")
    check(struct.unpack_from("<I", im, 0x80 + 24 + 28)[0] == NEW, "rebase: PE ImageBase")
    check(be(out, 0x18) == 0x3FF and be(out, 0x24) == NEW + 0x1000 and be(out, 0x2C) == NEW and
          be(out, SEC + 0x110) == NEW, "rebase: entry point, image base, load address")
    check(struct.unpack_from(">HH", out, 0x84) == (0, 0), "rebase: plain format (no encryption or compression)")
    check(out[0x94:0xA4] == b"dllTest12.dll".ljust(16, b"\0"), "rebase: original PE name")
    check(rep["lis"] == 1 and rep["words"] == 1, "rebase report: 1 lis, 1 word (%r)" % rep)
    raises(lambda: xc.rebase(x, img, NEW + 0x8000), "rebase refuses a base that is not a multiple of 0x10000",
           "multiples of 0x10000")
    raises(lambda: xc.rebase(x[:0x20], img, NEW), "rebase refuses truncated headers",
           "rebase: the module's headers are not as expected")

    # the patch step on plain bytes
    data = bytes(range(64))
    p = ((4, sha(data[4:6]), "aabb", "two"), (60, sha(data[60:64]), "01020304", "last four"))
    got, rows = xc.apply_patches(data, p)
    check(got == data[:4] + b"\xaa\xbb" + data[6:60] + b"\x01\x02\x03\x04" and
          [(r["offset"], r["size"]) for r in rows] == [(4, 2), (60, 4)], "patches applied in place, report rows")
    raises(lambda: xc.apply_patches(data, ((4, sha(b"xx"), "aabb", "two"),)),
           "a patch whose original bytes differ is refused", "original bytes differ")
    raises(lambda: xc.apply_patches(data, ((62, sha(data[62:64]), "01020304", "past end"),)),
           "a patch past the end is refused", "outside the file")
    raises(lambda: xc.apply_patches(data, p + ((5, sha(data[5:6]), "00", "overlap"),)),
           "a later patch over an earlier one is refused", "patch at 0x5 (overlap) overlaps the patch at 0x4 (two)")
    raises(lambda: xc.apply_patches(data, ((6, sha(data[6:8]), "aabb", "a"), (4, sha(data[4:7]), "ccddee", "b"))),
           "an overlap is refused in either order, even over unchanged-looking bytes",
           "patch at 0x4 (b) overlaps the patch at 0x6 (a)")

    # build() with the fake module (identity unpack) and its own pins
    ident = lambda s: s[PE_OFF:]  # noqa: E731
    rebased, _ = xc.rebase(x, img, NEW, "dllTest12.dll")
    pp = ((0x2010, sha(rebased[0x2010:0x2014]), "deadbeef", "fake"),)
    final, _ = xc.apply_patches(rebased, pp)
    kw = dict(unpack=ident, source_sha=sha(x), rebased_sha=sha(rebased), result_sha=sha(final), patches=pp)
    out, rep = xc.build(x, **kw)
    check(out == final and rep["rebased_sha256"] == sha(rebased) and rep["result_sha256"] == sha(final) and
          rep["image_size"] == IMG and len(rep["patches"]) == 1, "build: fake module end to end, report")
    raises(lambda: xc.build(x + b"\0", **kw), "build refuses another source", "not the expected Simon module")
    raises(lambda: xc.build("text", **kw), "build refuses a non-bytes source", "must be bytes")
    raises(lambda: xc.build(x, **dict(kw, rebased_sha="0" * 64)), "build refuses a rebase that is not Dana's",
           "rebased module differs")
    raises(lambda: xc.build(x, **dict(kw, result_sha="0" * 64)), "build refuses a final file that is not Dana's",
           "patched module differs")
    bad = ((0x2010, sha(b"nope"), "deadbeef", "fake"),)
    raises(lambda: xc.build(x, **dict(kw, patches=bad)), "build refuses a patch over other bytes",
           "original bytes differ")
    y = b"XEX1" + x[4:]
    raises(lambda: xc.build(y, **dict(kw, source_sha=sha(y))), "build refuses a non-XEX2 source", "not an XEX2")

    # unpack_bytes error paths, with enemyclone.unpack stubbed (hodxex.exe is not run here)
    real_unpack, real_remove = xc.enemyclone.unpack, os.remove
    seen = []

    def blocked(src, out):
        seen.append(os.path.dirname(src))
        raise PermissionError(13, "Access is denied (blocked)")

    def writes(src, out):
        seen.append(os.path.dirname(src))
        with open(out, "wb") as f:
            f.write(b"img")
        return b"img"

    def no_remove(p):
        raise PermissionError(13, "in use")
    try:
        xc.enemyclone.unpack = blocked
        raises(lambda: xc.unpack_bytes(b"XEX2"), "unpack_bytes turns an OSError from hodxex.exe into XexCloneError",
               "could not run tools/bin/hodxex.exe")
        check(seen and not os.path.exists(seen[-1]), "unpack_bytes removed its temporary folder after the failure")
        xc.enemyclone.unpack = writes
        check(xc.unpack_bytes(b"XEX2") == b"img" and not os.path.exists(seen[-1]),
              "unpack_bytes returns the image and removes both temporary files and the folder")
        os.remove = no_remove
        raises(lambda: xc.unpack_bytes(b"XEX2"), "unpack_bytes reports temporary files it could not remove",
               "could not remove the temporary files")
    finally:
        xc.enemyclone.unpack, os.remove = real_unpack, real_remove
    if seen and os.path.isdir(seen[-1]):
        for n in os.listdir(seen[-1]):
            os.remove(os.path.join(seen[-1], n))
        os.rmdir(seen[-1])

    # the real patch list: offsets ascending, no overlaps, sizes as Dana's list
    ok = all(a[0] + len(bytes.fromhex(a[2])) <= b[0] for a, b in zip(xc.PATCHES, xc.PATCHES[1:]))
    check(len(xc.PATCHES) == 12 and ok and sum(len(bytes.fromhex(p[2])) for p in xc.PATCHES) == 421,
          "12 patches, ascending, no overlap, 421 new bytes")


def dana():
    if not os.path.isfile(DANA_PATCHES):
        print("SKIPPED  Dana's patch list comparison: his repo is not at %s" % DANA_PATCHES)
        return
    with open(DANA_PATCHES, encoding="utf-8") as f:
        j = json.load(f)
    check(int(j["rebase"]["base"], 16) == xc.NEW_BASE and j["rebase"]["name"] == xc.OUTPUT_NAME and
          j["rebase"]["rebased_sha256"] == xc.REBASED_SHA256 and j["result_sha256"] == xc.RESULT_SHA256,
          "Dana's base, name and shas are ours")
    mine = [(o, s, n, w) for o, s, n, w in xc.PATCHES]
    his = [(int(p["offset"], 16), p["original_sha256"], p["new"], p["what"]) for p in j["patches"]]
    check(mine == his and all(len(bytes.fromhex(p["new"])) == p["size"] for p in j["patches"]),
          "Dana's 12 patches are ours (offsets, original shas, new bytes, sizes)")


def real():
    try:
        from hodlib import library
        src = os.path.join(library.CONTENT, "2DFBA40020122B64483033DAAF9ABDCA3D88E1CB58", "data", "player",
                           "dllSimon.dll")
    except Exception as e:  # noqa: BLE001
        print("SKIPPED  real module checks: no game paths (%s)" % e)
        return
    if not os.path.isfile(src):
        print("SKIPPED  real module checks: package 15 (Simon 8-bit) dllSimon.dll is not at %s" % src)
        return
    if not os.path.isfile(xc.enemyclone.HODXEX):
        print("SKIPPED  real module checks: tools/bin/hodxex.exe is missing")
        return
    with open(src, "rb") as f:
        x = f.read()
    check(sha(x) == xc.SOURCE_SHA256, "the installed dllSimon.dll is the expected one (%s)" % src)
    image = xc.unpack_bytes(x)
    check(len(image) == 0x80000 and xc.enemyclone.image_base(x) == xc.SOURCE_BASE,
          "unpacked image 0x80000 bytes at 0x%X" % xc.SOURCE_BASE)
    once = lambda s: image  # noqa: E731
    out, rep = xc.build(x, unpack=once)
    check(sha(out) == xc.RESULT_SHA256 and rep["rebased_sha256"] == xc.REBASED_SHA256 and len(rep["patches"]) == 12,
          "real build: rebased sha %s..., result sha %s... (%d bytes, %d lis, %d words)"
          % (rep["rebased_sha256"][:8], sha(out)[:8], len(out), rep["lis"], rep["words"]))
    out2, _ = xc.build(x)
    check(out2 == out, "real build with hodxex.exe unpacking the bytes gives the same file")
    raises(lambda: xc.build(x[:-1] + bytes([x[-1] ^ 1]), unpack=once), "a changed dllSimon.dll is refused",
           "not the expected Simon module")
    raises(lambda: xc.build(x, unpack=lambda s: image[:-0x1000] + b"\1" * 0x1000),
           "a rebase that does not give Dana's bytes is refused", "rebased module differs")
    p = list(xc.PATCHES)
    p[4] = (p[4][0] + 1,) + p[4][1:]
    raises(lambda: xc.build(x, unpack=once, patches=tuple(p)), "a patch at the wrong place is refused",
           "original bytes differ")


def main():
    synthetic()
    dana()
    real()
    print("\n%d failed" % len(FAILS) if FAILS else "\nall passed")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
