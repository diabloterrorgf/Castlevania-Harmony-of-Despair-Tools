"""Item words of installed chapters, by UUID at each start (docs/research/ITEM_WORDS_AT_START.md,
B-tools-mod2-items-installed-chapters).

A level holds an item as a number word (type << 16 | index, big-endian u32) in its built files, and format 2 items are
numbered anew at every start. Each installed chapter keeps the map of the items it gives ({uuid: kind, index}, as its
files hold them); a start maps old word -> this start's word by UUID and serves rewritten copies of the files that
changed (the start's redirect table, content: rows). The install itself is never written."""
import glob
import json
import os
import struct

from . import levelrefs
from .stage import GIMMICK_LEN_MASK

RECORD = 0x60                      # (customenemies.RECORD)
DROP_FIELDS = (0x1C, 0x20, 0x24)   # (customenemies.FIELDS common, rare, soul)


def chapter_map(p):
    """The item map of an installed package (packages()' entry): an editor install's editor_project.json, a Mod
    Loader install's mod.json (the pack's manifest) -> {uuid: {"kind", "index", ...}} ({} for none)."""
    if p.get("kind") == "editor":
        try:
            with open(os.path.join(p["folder"], "editor_project.json"), encoding="utf-8") as f:
                v = json.load(f)
        except (OSError, ValueError, RecursionError):
            return {}
        return levelrefs.clean_map(v.get("item_slots") if isinstance(v, dict) else None)
    if p.get("kind") == "mod":
        return levelrefs.clean_map((p.get("mod") or {}).get("item_slots"))
    return {}


def moves(m, at):
    """{old word: new word} for the map's items this start numbers elsewhere. at: {uuid: (kind, index)}."""
    out = {}
    for u, e in m.items():
        now = (at or {}).get(u)
        if not now:
            continue
        try:
            old, new = levelrefs._word(e["kind"], e["index"]), levelrefs._word(now[0], now[1])
        except Exception:   # (an index past the ref form: such an item can't be in a level word anyway)
            continue
        if old != new:
            out[old] = new
    return out


def _slots(name, words):
    """Word positions of a gimmick's items (levelrefs._gimmick_slots on raw words)."""
    params = "".join("%08x" % w for w in words)
    return levelrefs._gimmick_slots({"name": name, "params": params})


def rewrite_set(b, move):
    """A set file (bytes) with its gimmicks' item words moved -> new bytes, or None when nothing changed. Patches in
    place: every other byte stays (the wide table, sizes). Raises ValueError for a file that isn't a set file."""
    if b[:4] != b"SSD*" or len(b) < 0x20:
        raise ValueError("not a set file")
    g_off, g_size = struct.unpack_from(">2I", b, 16)
    out = bytearray(b)
    o, end, changed = g_off, min(g_off + g_size, len(b)), False
    while o + 0x20 <= end:
        raw = struct.unpack_from(">H", b, o)[0]
        n = raw & GIMMICK_LEN_MASK
        if o + 0x20 + n > len(b):
            raise ValueError("damaged set file: a gimmick runs past its end")
        name = b[o + 6:o + 22].split(b"\0")[0].decode("ascii", "replace")
        words = [struct.unpack_from(">I", b, o + 0x20 + 4 * k)[0] for k in range(n // 4)]
        for k in _slots(name, words):
            new = move.get(words[k])
            if new is not None:
                struct.pack_into(">I", out, o + 0x20 + 4 * k, new)
                changed = True
        o += 0x20 + n
    return bytes(out) if changed else None


def rewrite_enemies(b, move):
    """An EnemyParam table (bytes) with its records' common/rare/soul words moved -> new bytes, or None."""
    if b[:4] != b"ENEM" or len(b) < 12:
        raise ValueError("not an enemy table")
    n = struct.unpack_from(">I", b, 8)[0]
    out, changed = bytearray(b), False
    for i in range(n):
        r = 12 + RECORD * i
        if r + RECORD > len(b):
            break
        for f in DROP_FIELDS:
            new = move.get(struct.unpack_from(">I", b, r + f)[0])
            if new is not None:
                struct.pack_into(">I", out, r + f, new)
                changed = True
    return bytes(out) if changed else None


def _files(folder):
    """(rel path, kind) of a package's files that hold item words."""
    out = []
    for f in sorted(glob.glob(os.path.join(glob.escape(folder), "data", "stage", "*.dat"))):
        b = os.path.basename(f)
        if b.lower().endswith(("_set.dat", "_set_hard.dat")):
            out.append(("data/stage/" + b, "set"))
    for f in sorted(glob.glob(os.path.join(glob.escape(folder), "data", "enemy", "EnemyParam*.dat"))):
        out.append(("data/enemy/" + os.path.basename(f), "enemy"))
    return out


def plan(pkgs, at, taken=()):
    """The files a start serves for the installed chapters whose item words moved. pkgs: packages(cfg); at: this
    start's {uuid: (kind, index)}; taken: game paths the redirect table serves already. -> ({"content:<folder>/<rel>":
    the rewritten file's bytes}, [notes]); HoDMods.add_redirects writes them into the start's own folder."""
    extra, notes = {}, []
    taken = {t.lower() for t in taken}
    for p in pkgs:
        if p.get("kind") not in ("mod", "editor"):
            continue
        move = moves(chapter_map(p), at)
        if not move:
            continue
        for rel, kind in _files(p["folder"]):
            game = "content:%s/%s" % (p["name"], rel)
            try:
                with open(os.path.join(p["folder"], *rel.split("/")), "rb") as f:
                    b = f.read()
                new = rewrite_set(b, move) if kind == "set" else rewrite_enemies(b, move)
            except (OSError, ValueError, struct.error) as e:
                notes.append("%s: %s keeps its item numbers (%s)" % (p.get("title") or p["name"], rel, e))
                continue
            if new is None:
                continue
            if game.lower() in taken:
                notes.append("%s: %s keeps its item numbers (a game mod serves that file)" % (p.get("title") or p["name"], rel))
                continue
            extra[game] = new
    return extra, notes
