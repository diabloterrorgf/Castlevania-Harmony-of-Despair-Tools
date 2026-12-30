"""The character host build (docs/research/CHARACTER_HOST_DESIGN.md §2, piece H3).

A host build turns the player's own copy of a template's official player module (Simon's dllSimon.dll from DLC
package 15 first: tools/charhost/templates/simon.json) into seat `seat`'s player module, dllTest<seat>.dll, with
nothing of a character in it, so one build per (seat, template) serves every markup character (CH-5: no native code
in the clone, data patches only):

  1. the module file is checked against the template (its sha256: the bytes the template's facts were read from);
  2. xex-clone: hodlib/xexclone.official_clone unpacks it (tools/bin/hodxex.exe) and rebases it by whole 64 KB steps
     to the seat's base (playermodule.seat_constants: 0x836C0000 for seat 12, the pool slots 0x85700000+ for 13-15),
     with the PE name dlltest<seat>.dll;
  3. the moved image is checked against the template as stock (every fingerprint, moved vtable word and stock byte at
     a patch site: template.check_image);
  4. the template's seat patches (template.seat_patches: the id function `li r3,<seat>; blr` behind vtable entries
     143/144, the body sprite path and the voice bank and cue names at their per-seat names, each fixed length and
     NUL-padded in its room) are made through xexclone.apply_patches, which refuses any whose stock bytes differ.
     A template whose id function is shared by other users (Soma's `li r3,1; blr`, 34 references) gives an id_stub
     instead: the seat's `li r3,<seat>; blr` goes into an unused gap and entries 143/144 are pointed at it, the
     shared function untouched; step 3 refuses an id_function patch over a function anything else refers to.
     A vtable_word patch points one more vtable entry at another constant answer already in the code (Soma's entry
     147 at the shared `li r3,1; blr`: the player's package drive goes in front of the body sprite and voice bank
     paths); step 3 checks its stock word (image base + stock_rva) and both targets' two words, step 5 the new word.
     An imm16 patch writes a value into the 16-bit immediates of instructions the template names (Shanoa's six
     cmplwi r11,0xF: her weapon index compares): the seat, or a per-build value (`values`, template.host_values: the
     host character's own weapon index, which playerhost reads from its installed package and host_key holds).
     A word patch replaces whole instructions with one fixed instruction (Getsu's three wave requests: lwz r4 ->
     li r4,0x90), never a branch;
  5. the patched image is checked again with the seat's bytes (check_image(seat=)), and playermodule.id_function must
     find the id function answering the seat through the template's vtable.

The clone stays on the player's PC (Konami's code is never shipped): hodlib/playerhost.ensure_host compiles its host
library (playermodule.build, through the development checkout's build tree), caches both under
host_key(t, seat) and puts them into the character's installed package.

host_key(t, seat) is the design's cache key: the template's name, its module's sha256, the seat, the patches as the
template states them, and the tools' own build code (this file, template.py, and playerhost.extra_digest(None):
playermodule.py and enemymodule.py), so a new tools version that changes any of them builds again. The character in
the seat is not in it: changing the character on a seat needs a new start, not a new build.

  .venv/Scripts/python.exe -I tools/charhost/build.py --seat 13 [--template simon] [--module <dllSimon.dll>]
                                                       [--out <dllTest13.dll>] [--library]
makes the clone (default module: the development checkout's DLC 15 copy) and checks it; --out writes it, --library
also builds its host library into playerhost's cache (minutes; needs a builder and the game's runtime).
"""
import hashlib
import json
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
if __package__:
    from . import template as T
else:   # (run as a script, or imported with tools/charhost on the path, as test_template.py does)
    sys.path.insert(0, HERE)
    import template as T  # noqa: E402
if TOOLS not in sys.path:
    sys.path.insert(0, TOOLS)
from hodlib import playermodule, xexclone  # noqa: E402

VERSION = 1   # (the recipe below; raise it when the clone's steps change in a way the files' digests don't show)


class HostBuildError(ValueError):
    """A host build that can't be made: the template module missing or another file, or a check that fails."""


def _sha(b):
    return hashlib.sha256(b).hexdigest()


def template_module(t, read):
    """The player's own copy of the template's module through `read` (a reader of the template's path, e.g.
    hodlib.moduleclone.content_reader(content folder) for "dlc:NN/..." paths: bytes or None) -> bytes.
    Raises HostBuildError: not installed (the template's "missing" text), or another file than the template's."""
    m = t["module"]
    try:
        data = read(m["path"])
    except Exception as e:  # noqa: BLE001  (a reader that can't tell: the module counts as not there, with why)
        raise HostBuildError("%s (%s)" % (m["missing"], e)) from None
    if data is None:
        raise HostBuildError(m["missing"])
    if _sha(data) != m["sha256"]:
        raise HostBuildError("the installed %s is not the one the %s character host was made from (another version "
                             "of %s): its host can't be built" % (
                                 m["file"], t["template"],
                                 "DLC package %s" % m["package"] if m.get("package") else "the game"))
    return data


def _image_offset(xex):
    try:
        pe = struct.unpack_from(">I", xex, 8)[0]
    except struct.error as e:
        raise HostBuildError("the clone's headers are not as expected (%s)" % e)
    if xex[pe:pe + 2] != b"MZ":
        raise HostBuildError("the clone's PE image is not plain")
    return pe


def clone(t, source, seat, unpack=None, values=None):
    """Seat `seat`'s host module from the template module's bytes `source` -> (plain XEX2 bytes, report). Every step's
    check (module docstring 1-5) must hold, else HostBuildError. `unpack`: xexclone.unpack_bytes's stand-in (tests).
    `values`: the per-build values of the template's imm16 patches (template.host_values: Shanoa's
    package_weapon_index), {} or None keeps their stock immediates."""
    if seat not in T.SEATS:
        raise HostBuildError("seat %r is not a character seat (12-15)" % (seat,))
    m = t["module"]
    if not isinstance(source, (bytes, bytearray)) or _sha(bytes(source)) != m["sha256"]:
        raise HostBuildError("not the template's module %s (sha256 differs)" % m["file"])
    sc = playermodule.seat_constants(seat)
    base = sc["image_base"]
    size = T.num(m["image_size"])
    try:
        out, rep = xexclone.official_clone(bytes(source), base, sc["pe_name"], unpack=unpack or xexclone.unpack_bytes,
                                           name=m["file"])
    except xexclone.XexCloneError as e:
        raise HostBuildError(str(e)) from None
    pe = _image_offset(out)
    if len(out) - pe != size:
        raise HostBuildError("the clone's image is 0x%X bytes, the template's %s" % (len(out) - pe, m["image_size"]))
    errs = T.check_image(t, out[pe:], image_base=base)
    if errs:
        raise HostBuildError("the moved module doesn't match the %s template: %s" % (t["template"], "; ".join(errs[:4])))
    try:
        patches = T.seat_patches(t, seat, base, values)
    except T.TemplateError as e:
        raise HostBuildError(str(e)) from None
    try:
        out, rows = xexclone.apply_patches(out, tuple((pe + p["rva"], _sha(p["stock"]), p["new"].hex(), p["name"])
                                                      for p in patches))
    except xexclone.XexCloneError as e:
        raise HostBuildError(str(e)) from None
    errs = T.check_image(t, out[pe:], image_base=base, seat=seat, values=values)
    if errs:
        raise HostBuildError("seat %d's clone doesn't hold after its patches: %s" % (seat, "; ".join(errs[:4])))
    vt = T.num(m["vtable_rva"])
    try:
        at, now = playermodule.id_function(out, base, vt)
    except playermodule.PlayerModuleError as e:
        raise HostBuildError("seat %d's clone: %s" % (seat, e)) from None
    if (at, now) != (base + T.id_address_rva(t), seat):
        raise HostBuildError("seat %d's clone: its id function at 0x%08X answers %d" % (seat, at, now))
    report = {"template": t["template"], "seat": seat, "image_base": "0x%08X" % base, "pe_name": sc["pe_name"],
              "source_sha256": m["sha256"], "from": rep["from"], "to": rep["to"], "lis": rep["lis"],
              "words": rep["words"], "patches": [dict(r, name=r["what"]) for r in rows],
              "names": T.seat_names(t, seat), "prefixes": T.seat_prefixes(t, seat), "sha256": _sha(out),
              "values": {k: (values or {}).get(k) for k in T.host_values(t)},
              "size": len(out)}
    return out, report


def host_key(t, seat, values=None):
    """The cache key of seat `seat`'s host of template `t` (hex, 64): module docstring. `values`: as clone's; only the
    ones the template's imm16 patches use count (a template without them has the same key for any)."""
    from hodlib import playerhost
    h = hashlib.sha256()
    h.update(("charhost %d|%s|%s|%d|" % (VERSION, t["template"], t["module"]["sha256"], seat)).encode())
    h.update(json.dumps([t["module"]["image_base"], t["module"]["vtable_rva"], t["patches"]], sort_keys=True).encode())
    need = T.host_values(t)
    if need:   # (Shanoa's: the host character's own weapon index is in its clone's code)
        h.update(json.dumps({k: (values or {}).get(k) for k in need}, sort_keys=True).encode())
    for f in (os.path.join(HERE, "build.py"), os.path.join(HERE, "template.py")):
        h.update(os.path.basename(f).encode() + b"\0")
        h.update(playerhost._step_file_digest(f))
    h.update(playerhost.extra_digest(None).encode())
    return h.hexdigest()


# ---------------------------------------------------------------- OpenHoD "char-modules": one image per template
def image_values(t, values):
    """The values a template image bakes in (OPENHOD_CHAR_MODULES.md E-3): `values` ({name: int}, e.g. the one value
    every character on the image shares) limited to the template's host_values; {} keeps every stock immediate."""
    need = T.host_values(t)
    return {k: v for k, v in (values or {}).items() if k in need and v is not None}


def image_clone(t, source, image_base, unpack=None, values=None):
    """The template image data/player/dllh<template>.dll at player slot `image_base` (OpenHoD "char-modules",
    OPENHOD_CHAR_MODULES.md T-3) from the template module's bytes -> (plain XEX2 bytes, report). As clone(), but with
    no seat: the id function answers T.SEATLESS_ID (the fork answers vt 143/144 per player), the body / bank / cue
    strings stay stock (the fork answers vt 152 / 274 / 276 from the character's tag), and only the character-free
    patches are made (package_files' vtable word, Fuma's words; `values`: imm16 / weapon_art values every character on
    the image shares, image_values). HostBuildError when a check fails."""
    from hodlib import charmodules
    m = t["module"]
    if not isinstance(source, (bytes, bytearray)) or _sha(bytes(source)) != m["sha256"]:
        raise HostBuildError("not the template's module %s (sha256 differs)" % m["file"])
    if image_base not in [b for b, _ in charmodules.PLAYER_SLOTS]:
        raise HostBuildError("0x%X is not a player slot base" % (image_base,))
    values = image_values(t, values)
    pe_name = charmodules.template_guest(t["template"]).rpartition("/")[2]
    size = T.num(m["image_size"])
    try:
        out, rep = xexclone.official_clone(bytes(source), image_base, pe_name, unpack=unpack or xexclone.unpack_bytes,
                                           name=m["file"])
    except xexclone.XexCloneError as e:
        raise HostBuildError(str(e)) from None
    pe = _image_offset(out)
    if len(out) - pe != size:
        raise HostBuildError("the clone's image is 0x%X bytes, the template's %s" % (len(out) - pe, m["image_size"]))
    errs = T.check_image(t, out[pe:], image_base=image_base)
    if errs:
        raise HostBuildError("the moved module doesn't match the %s template: %s" % (t["template"], "; ".join(errs[:4])))
    try:
        patches = T.seat_patches(t, None, image_base, values, seatless=True)
    except T.TemplateError as e:
        raise HostBuildError(str(e)) from None
    try:
        out, rows = xexclone.apply_patches(out, tuple((pe + p["rva"], _sha(p["stock"]), p["new"].hex(), p["name"])
                                                      for p in patches))
    except xexclone.XexCloneError as e:
        raise HostBuildError(str(e)) from None
    errs = T.check_image(t, out[pe:], image_base=image_base, values=values, seatless=True)
    if errs:
        raise HostBuildError("the %s template image doesn't hold after its patches: %s" % (t["template"],
                                                                                         "; ".join(errs[:4])))
    try:
        at, now = playermodule.id_function(out, image_base, T.num(m["vtable_rva"]))
    except playermodule.PlayerModuleError as e:
        raise HostBuildError("the %s template image: %s" % (t["template"], e)) from None
    if (at, now) != (image_base + T.id_address_rva(t), T.SEATLESS_ID):
        raise HostBuildError("the %s template image: its id function at 0x%08X answers %d" % (t["template"], at, now))
    report = {"template": t["template"], "seat": None, "image_base": "0x%08X" % image_base, "pe_name": pe_name,
              "source_sha256": m["sha256"], "from": rep["from"], "to": rep["to"], "lis": rep["lis"],
              "words": rep["words"], "patches": [dict(r, name=r["what"]) for r in rows], "values": values,
              "sha256": _sha(out), "size": len(out)}
    return out, report


def image_key(t, image_base, values=None):
    """The cache key of the template image of `t` at player slot `image_base` (hex, 64): (template, its module's sha,
    the base, the baked values, the tools' build code), as host_key's (T-3: cached per template, base and tools
    digest). image_base charmodules.ANY: an image that runs at any address (relocmodule.py is in its key too)."""
    from hodlib import charmodules, playerhost
    h = hashlib.sha256()
    anywhere = image_base == charmodules.ANY
    h.update(("charhost-image %d|%s|%s|%s|" % (VERSION, t["template"], t["module"]["sha256"],
                                               charmodules.ANY if anywhere else "0x%08X" % image_base)).encode())
    h.update(json.dumps([t["module"]["image_base"], t["module"]["vtable_rva"], t["patches"]], sort_keys=True).encode())
    h.update(json.dumps(image_values(t, values), sort_keys=True).encode())
    steps = [os.path.join(HERE, "build.py"), os.path.join(HERE, "template.py")]
    if anywhere:
        steps.append(os.path.join(os.path.dirname(HERE), "hodlib", "relocmodule.py"))
    for f in steps:
        h.update(os.path.basename(f).encode() + b"\0")
        h.update(playerhost._step_file_digest(f))
    h.update(playerhost.extra_digest(None).encode())
    return h.hexdigest()


def main(argv):
    import argparse
    ap = argparse.ArgumentParser(description="Make (and check) a seat's character host module.")
    ap.add_argument("--seat", type=int, required=True)
    ap.add_argument("--template", default="simon")
    ap.add_argument("--module")
    ap.add_argument("--out")
    ap.add_argument("--library", action="store_true")
    ap.add_argument("--weapon-index", type=int, help="the host character's own weapon row index (a template whose "
                                                     "imm16 patches take package_weapon_index: Shanoa)")
    ap.add_argument("--weapon-art", type=lambda x: int(x, 16), help="the host character's own weapon art sprite id, "
                                                                     "hex (a template with a weapon_art patch: "
                                                                     "Julius's whip art, p_wp<id>.opd in its package)")
    a = ap.parse_args(argv)
    t = T.load(a.template)
    path = a.module or T.default_module(t)
    if not path:
        print("no %s to build from (pass --module)" % t["module"]["file"])
        return 2
    with open(path, "rb") as f:
        src = f.read()
    try:
        values = {"package_weapon_index": a.weapon_index} if a.weapon_index is not None else {}
        if a.weapon_art is not None:
            values[T.WEAPON_ART_VALUE] = a.weapon_art
        values = values or None
        xex, rep = clone(t, src, a.seat, values=values)
    except HostBuildError as e:
        print("BAD  %s" % e)
        return 1
    print("ok   seat %d %s host: %s, %d bytes, sha256 %s, key %s" % (a.seat, a.template, rep["pe_name"], rep["size"],
                                                                     rep["sha256"][:16], host_key(t, a.seat, values)[:16]))
    for n, v in rep["names"].items():
        print("     %s -> %s" % (n, v))
    for n, v in rep["prefixes"].items():
        print("     %s -> %s... (prefix)" % (n, v))
    if a.out:
        with open(a.out, "wb") as f:
            f.write(xex)
        print("     written to %s" % a.out)
    if a.library:
        from hodlib import playerhost
        import tempfile
        with open(os.path.join(os.path.dirname(TOOLS), "paths.json"), encoding="utf-8") as f:
            runtime = playerhost.runtime_of(json.load(f).get("exe"))
        if not runtime:
            print("BAD  no game runtime to build against (paths.json's exe)")
            return 1
        d = tempfile.mkdtemp(prefix="charhost_")
        src = os.path.join(d, "dllTest%d.dll" % a.seat)
        with open(src, "wb") as f:
            f.write(xex)
        folder, entry = playerhost.build(src, runtime, seat=a.seat, id_vtable=T.num(t["module"]["vtable_rva"]),
                                         host=playerhost.host_info(t, a.seat, values))
        os.remove(src)
        os.rmdir(d)
        print("ok   host library built: %s (%s)" % (folder, entry["modules_line"]))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
