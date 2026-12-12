"""`hodtools new <kind> <name> [--out FOLDER] [--title TEXT]`: a working mod skeleton to start from.

Kinds (the folders under hodlib/templates/, each based on a shipped example):
  script         a plain behaviour mod: a Lua script, a settings file
  item           an item mod: one armour item (item_slots) and a script that raises ATK while it is worn
  enemy          a mod's own enemy (enemy_kit, a clone of the Bat) with a script beside the Bat's code
  character      a host character (a new playable character on Simon's character host) with its script
  level-feature  new collision shapes for the Level Editor (behaviour.collision_shapes)

<name> is the mod's id (lower case letters, digits and dashes, 1-40, starting with a letter or digit). The folder
(default ./<name>, never an existing one) gets hodmod.json (with notes), files/ (script, data, kit), README.md, the
editor autocomplete (luals/hod_api.lua and .luarc.json, from hodlib/luals_gen.py) and new UUIDs. Next steps it prints:
`hodtools pack <folder>`, then `hodtools check <folder>/<name>.hodmod`. Every skeleton passes both
(test_modnew.py)."""
import argparse
import os
import re
import shutil
import struct
import sys
import uuid
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
TEMPLATES = os.path.join(HERE, "templates")
LUALS = os.path.join(HERE, "luals")
KINDS = ("script", "item", "enemy", "character", "level-feature")
ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,39}$")
SLOT_FIRST, SLOT_STEPS = 0x86000000, 0x10   # 0x86000000 .. 0x87500000 in 1 MB steps (the kit rules, 9.0)


def _png(w=64, h=64):
    """A small valid PNG (a dark gradient with a light frame): the enemy's placeholder Compendium picture."""
    raw = b""
    for y in range(h):
        row = b""
        for x in range(w):
            edge = x in (0, w - 1) or y in (0, h - 1)
            row += bytes((230, 230, 230)) if edge else bytes((40 + y, 20 + x // 2, 90))
        raw += b"\x00" + row

    def chunk(t, d):
        c = struct.pack(">I", len(d)) + t + d
        return c + struct.pack(">I", zlib.crc32(t + d) & 0xFFFFFFFF)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)) +
            chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b""))


def _words(name):
    return " ".join(w.capitalize() for w in name.split("-") if w)


def values(name, title=None):
    """The placeholders: {{id}} {{title}} {{uuid}} {{uuid2}} {{uuid3}} {{dll}} {{dll5}} {{slot}}."""
    u = [str(uuid.uuid4()) for _ in range(3)]
    five = re.sub(r"[^A-Za-z0-9]", "", _words(name))[:5].ljust(5, "x")
    five = five[0].upper() + five[1:]
    slot = SLOT_FIRST + (uuid.UUID(u[0]).int % SLOT_STEPS) * 0x100000
    return {"id": name, "title": title or _words(name), "uuid": u[0], "uuid2": u[1], "uuid3": u[2],
            "dll5": five, "dll": "DLL_" + five, "slot": "0x%08X" % slot}


def _sub(text, vals):
    return re.sub(r"\{\{(\w+)\}\}", lambda m: vals[m.group(1)] if m.group(1) in vals else m.group(0), text)


def create(kind, name, out=None, title=None):
    """Makes the skeleton; -> the folder. Raises ValueError for a bad kind or name or an existing folder."""
    if kind not in KINDS:
        raise ValueError("kind %r: one of %s" % (kind, ", ".join(KINDS)))
    if not ID_RE.match(name):
        raise ValueError("name %r: lower case letters, digits and dashes, 1-40, starting with a letter or digit" % name)
    dst = os.path.abspath(out or os.path.join(os.getcwd(), name))
    if os.path.exists(dst):
        raise ValueError("%s exists: pick another name or --out" % dst)
    vals = values(name, title)
    if "\n" in vals["title"] or len(vals["title"]) > 80:
        raise ValueError("title: one line, at most 80 characters")
    src = os.path.join(TEMPLATES, kind)
    made = []
    try:
        for d, _, files in os.walk(src):
            for f in files:
                rel = os.path.relpath(os.path.join(d, f), src)
                target = os.path.join(dst, _sub(rel, vals))
                os.makedirs(os.path.dirname(target), exist_ok=True)
                with open(os.path.join(d, f), encoding="utf-8") as fh:
                    text = _sub(fh.read(), vals)
                with open(target, "w", encoding="utf-8", newline="\n") as fh:
                    fh.write(text)
                made.append(target)
        shutil.copy2(os.path.join(TEMPLATES, "_common", "luarc.json"), os.path.join(dst, ".luarc.json"))
        os.makedirs(os.path.join(dst, "luals"), exist_ok=True)
        shutil.copy2(os.path.join(LUALS, "hod_api.lua"), os.path.join(dst, "luals", "hod_api.lua"))
        if kind == "enemy":
            os.makedirs(os.path.join(dst, "files", "kit"), exist_ok=True)
            with open(os.path.join(dst, "files", "kit", "portrait.png"), "wb") as fh:
                fh.write(_png())
    except BaseException:
        shutil.rmtree(dst, ignore_errors=True)   # (never leave half a skeleton; dst did not exist before)
        raise
    return dst


def main(argv=None):
    ap = argparse.ArgumentParser(prog="hodtools new", description=__doc__.split("\n")[0])
    ap.add_argument("kind", choices=KINDS)
    ap.add_argument("name", help="the mod's id: lower case letters, digits, dashes")
    ap.add_argument("--out", help="the folder to make (default: ./<name>)")
    ap.add_argument("--title", help="the title shown in the Mod Loader (default: the name in words)")
    a = ap.parse_args(argv)
    try:
        dst = create(a.kind, a.name, a.out, a.title)
    except (ValueError, OSError) as e:
        print("new: %s" % e, file=sys.stderr)
        return 1
    print("new: made %s (%s). Next:" % (dst, a.kind))
    print("  hodtools pack \"%s\"" % dst)
    print("  hodtools check \"%s\"" % os.path.join(dst, a.name + ".hodmod"))
    print("  open the folder in VS Code (Lua extension by sumneko) for hod.* autocomplete; README.md has the rest")
    return 0


if __name__ == "__main__":
    sys.exit(main())
