"""Recipes: files the Mod Loader makes on the player's machine from the player's own game files (and a mod's resources),
so a .hodmod carries only the recipe, never the game's file. Each kind is a function of the Mod Loader's own: a mod
only names a kind and gives its parameters (checked here). An overlay's result is checked against its sha256 by the
caller; a package's made file is not (give table-row `check` rows so another version of a table is refused).

Kinds (params checked by parse(kind, params), run by run(kind, params, read)):

  chest-items      a stage set file (data/stage/stage*_set*.dat) with items added to its treasure chests, or taken out
                   {"style": 4, "pools": [w2, w3] (optional), "expect_chests": n (optional),
                    "add": [[category, index, weight], ...]}
                   chests are treasureBox gimmicks whose first word is `style` (4: the boss chest) and, when given,
                   whose pool words match. The order is canonical, so several mods adding to one file make the same
                   bytes in any order: a chest's official entries (those of the same chest, by position, in the
                   game's own file: run()'s `base`) never move, and every entry a recipe adds is kept after them,
                   sorted by chest_order() (souls, category 6, such as the familiar cards, then glyphs, 9, then the
                   other categories by number; then index, then weight: Dana's CVHDmods order). Mind that order in a
                   chest with no official entries: when a roll misses and no pool item can drop, the game gives the
                   chest's FIRST item (docs/research/CHEST_POOLS.md), which is then the lowest entry by this order,
                   not the first one a mod lists. An added item already in the official
                   entries only gets the new weight, in place; one already added (by this mod or another) is replaced.
                   Run again on its own result, it changes nothing. (Two mods adding one item with different weights:
                   the later one's weight wins. An official item listed twice: only its first copy takes the new
                   weight.) When the file doesn't match the game's own (another mod carried a whole file with other
                   chests there), every chest keeps what it holds in place and only this recipe's entries are sorted
                   after them, so the bytes then depend on the order of the recipe mods.
  table-row        a new table of records cloned from a game table (a DLC table, like weaponset_dlcNN.dat)
                   {"from": "data/player/weaponset.dat", "magic": "WEPN", "version": 3, "size": 150, "row": 65,
                    "check": [[offset, "u16"|"u32", value], ...], "set": [[offset, "u8"|"u16"|"u32", value], ...],
                    "fill": [[offset, length, byte], ...], "first": global index of the new row}
                   A host character's weapon table (CHARACTER_HOST_DESIGN.md §12g, a package's): {"from": {"host":
                   "simon"}, "seat": n, "first": weapon index}: one row, the template's starting weapon ("equipment"
                   weapon in tools/charhost/templates/<host>.json, from and from_sha256 the template's) with its mask
                   the seat's bit only, the template character's sprite ids also in the seat's slot and its name and
                   description at index 0 of the package's own text bank (groups 0 and 1); first is no official or
                   pinned weapon index (itemslots), and the item the def's weapon fields name is 0x33 + first. The seat
                   follows the start's (reseat). "utility": n (optional) adds n rows after it (first + 1 ...): the same
                   row with no attack, stats or sprites, an item that only fills a slot (Nathan's Card Swap), named at
                   index k of the bank (_host_table_row).
                   or, for several rows, "rows": [{"row", "check", "set", "fill"}, ...] (1 to 32, numbered from
                   `first` in order) instead of row/check/set/fill. "from" may also be an official DLC's file
                   (dlc:NN/data/...); "from_sha256" (optional) is the source table the mod was made with: another
                   one still makes the file (its checks pass), but only "potentially" as tested.
                   header: magic, u32 version, u32 count, u32 first index (big-endian); the source table's header
                   must say version and the record size must divide its body; the result ends with 4 zero bytes,
                   or with "last": a u32 (big-endian) there instead (a soul or spell table's last word is the word
                   after its last row, which the game reads as that row's rarity; not in append mode).
                   A row spec may be {"blank": true, "set", "fill"} instead of {"row", "check"}: a row built from
                   zeros (souls made from scratch); when every row is blank, "from" may be left out. A row spec's
                   "text_ids": [offset, ...] are u32 text ids whose top byte the loader fills with the host package's
                   number x 4 (the package the file goes in: 15 -> 0x3C; a base file: 0), after "set" (which gives
                   the low 24 bits).
                   "mode": "append": the rows are appended to the target table itself (an existing file, such as the
                   base martialartsset.dat), which keeps its header but gets the new count; no from/from_sha256, the
                   rows' "row" numbers name rows of that table, and "first" is the global index the first new row
                   must get (the table's first index + count: the next free one, else refused; when the very rows
                   are already there, the table is left as it is). The table must be 16 + count x size + 4 bytes;
                   its last word, 0 or the last row's number (count - 1, as in the base martialartsset.dat), stays 0
                   or becomes the new last row's number, any other value is refused; count - 1 is taken as a row
                   number only when the rows' u32 at +0x00 are numbered k - 1 too (0, 0, 1, 2, ...: _numbered_rows),
                   else refused (guardset.dat's last word is count - 1 by chance).
  table-bits       a table (a base data/player/<set>.dat, or an official DLC's <set>_dlcNN.dat) with a bit set in every
                   row whose mask field matches
                   {"magic": "GURD", "version": 1, "size": 78, "offset": 0x14, "type": "u8"|"u16"|"u32",
                    "test": 0x21C, "set": 0x800, "expect_rows": n (optional)}
                   every row (at 16 + k x size) whose field at `offset` has (field & test) != 0 gets field | set; the
                   other rows and bytes stay as they are. No matching row is refused, and so is a match count other
                   than expect_rows. Run again on its own result, it changes nothing. The table must be
                   16 + count x size + 4 bytes.
                   Optional "copy": {"from": 0x54, "base": 0x54, "index": n}: in each matching row the u32 at `from`
                   is also copied to `base` + 4 x index (a weapon row's sprite ids, one u32 per character id: index
                   may be a character reference {"character", "as": "index"}, CHARACTER_HOST_DESIGN.md §12g). The
                   copy never lands on the mask field or on `from`; a target that already holds another nonzero
                   value is refused (another mod's sprites).
                   Optional "skip": [k, ...] (2026-12-06, CHARACTER_HOST_DESIGN.md §12l): rows (by position k) left
                   alone even though their mask field matches, and not counted in expect_rows; each must be a row of
                   the table whose field does match (else refused: another version of the table).
  def-clone       a new data/player/*.def made from another one (an official DLC's, like dlc:15/data/player/
                   player_simon.def), with fields set
                   {"from": "dlc:15/data/player/player_simon.def", "from_sha256": "...", "size": source length,
                    "check": [[offset, type, value], ...], "set": [[offset, type, value], ...] (up to 128),
                    "bits": [[offset, "u8"|"u16"|"u32", or, clear], ...], "text_ids": [offset, ...],
                    "cut": offset (optional), "append": [["u8"|"u16"|"u32", value], ...] (optional, with cut),
                    "record": offset (optional)}
                   offsets are the file's own; type is u8, u16, u32 or ascii:N (N bytes: the text, then zeros).
                   "record" (a file of several records whose kept one is not the first, Charlotte's in
                   player_default.def): the file's bytes from `record` on are first moved up behind its 4-byte count
                   word, and every other offset (check, set, bits, text_ids, cut) is one of those moved bytes.
                   The source must be `size` bytes long and pass every check; then each bits field becomes
                   (field | or) & ~clear, each set field takes its value, and each text_ids u32's top byte is the
                   host package's number x 4 (as table-row's; the source's must be its own package's: dlc:NN's
                   NN x 4, a base file's 0); then the file is cut at `cut` and the append values follow. The
                   fields written may not overlap (a text id may sit on a u32 set gives its index), and all lie
                   before cut. "seat" (optional, 12-15: a character's seat, CHARACTER_SLOTS_DESIGN §3) sets +0x04
                   (the id) to the seat and +0x6C (ascii:16) to "Test<seat>", the module's name; no set field may
                   touch those bytes.
                   A host character's record (CHARACTER_HOST_DESIGN.md §6.2) clones its character host template's
                   def: {"from": {"host": "simon"}, "seat": n (required), "fields": {"<field>": value, ...},
                   "set", "bits", "text_ids"}; from, from_sha256, size and the checks of every stock field come from
                   the template (tools/charhost/templates/<host>.json "def"), so the mod gives none of them and no
                   cut/append. "fields" names the template's fields a mod may set (clone "mod": hp, mp, weapon,
                   item_0...); the fields whose clone rule names the seat ("chost{seat}/p_ch{seat}") are set to it.
                   In a package (tools after 0.7.3) any value may be an item reference ({"item", "as": "id"}, a
                   starting item): hodmod resolves those to numbers for each start before this parse sees them.
  text-bank        a package text bank (data/text/textresNN_<lang>.txrc) of `groups` groups whose strings come from
                   the game's own text or the mod's own
                   {"lang": "en", "groups": 17, "strings": [[group, {"game": [group, index]} | {"text": "..."}], ...]}
                   (the game's: data/text/textres_<lang>.txrc, group = category of file 0)
  text-add         a text bank (data/text/textres[NN]_<lang>.txrc) with the mod's own strings appended
                   {"strings": [[group, index, "text"], ...]} (file 0's groups; in order, each goes at `index`, which
                   must be the group's next free one: the records that name it, a glyph row's text index, are fixed;
                   a group that already holds that very string there is left as it is); a string may instead be the
                   game's own, {"game": [group, index]} of data/text/textres_<lang>.txrc, with "lang": "en" (the
                   target's language), so a mod need not carry the game's text
  def-field        data/player/*.def with one field of one record changed
                   {"record": n, "size": record size, "header": header bytes, "offset": o, "type": "u16"|"u32",
                    "expect": value, "value": value}
  enemy-drops      an enemy table (data/enemy/EnemyParam.dat, or an official DLC's EnemyParamNN.dat) with items added to
                   enemies' drop slots
                   {"drops": [[enemy, item, rate], ...]} (1 to 16): every row whose resource name (+0x50) is `enemy`
                   gets `item` (u32, the drop code: category << 16 | index) at `rate` (1 to 1000, out of 1000 before
                   luck) in its first free slot (+0x1C / rate +0x46, else +0x20 / +0x48; free: item 0 or 0xFFFFFFFF);
                   a slot that already holds the item only gets the rate. An enemy not in the table, or one with both
                   slots taken by other items, is refused. Rows: "ENEM", u32 version 1, u32 count, then 96-byte rows.
  font-glyphs      the game's fonts (data/arc/font.arc) with a set of glyphs added to the three Latin fonts
                   {"set": "arrows"} (the eight arrows <- ^ -> v and the diagonals, U+2190-2193 and U+2196-2199, drawn
                   bold at each font's cap height: hodlib/font_glyphs.py, ported from Dana's font_arrows.py); a font
                   that already has the set is left as it is, so several mods asking for it make the same file, and
                   run again on its own result, it changes nothing. Text in the European languages draws only from
                   these fonts (the Japanese fonts have their own arrows).

read(path) gives the player's game file for a game path (data/...), as the mods above this one left it.
"""
import re
import struct

from . import stage, txrc

KINDS = ("chest-items", "table-row", "text-bank", "text-add", "def-field", "enemy-drops", "table-bits", "def-clone",
         "font-glyphs")
TYPES = {"u8": (">B", 1), "u16": (">H", 2), "u32": (">I", 4)}
MAX_ROWS = 64
MAX_DEF_SETS = 128   # (a def-clone's "set": a character host's record with its whole growth list, Soma's 50 items)
SEAT_MIN, SEAT_MAX = 12, 15    # (a character's seat: charseats.SEATS)
SEAT_NAME_AT, SEAT_NAME_LEN = 0x6C, 16   # (the record's module name, "Test<seat>")
MAX_TABLE_ROWS = 32   # (records in one table-row table, or appended by one recipe)
MAX_TEXT_IDS = 16
ROW_KEYS = {"row", "blank", "check", "set", "fill", "text_ids"}
DLC_PATH_RE = r"dlc:(\d\d)/(data/[A-Za-z0-9_\-./]{1,200})"


class RecipeError(ValueError):
    """A recipe whose parameters are not valid, or whose game file is not what it expects."""


def _int(v, what, lo, hi):
    if isinstance(v, str) and v.lower().startswith("0x"):
        try:
            v = int(v, 16)
        except ValueError:
            raise RecipeError("%s: a number" % what) from None
    if not isinstance(v, int) or isinstance(v, bool) or not lo <= v <= hi:
        raise RecipeError("%s: a number from %d to %d" % (what, lo, hi))
    return v


def _path(v, what, dlc=False):
    """A game path (data/...), lower case; dlc: also a file of official DLC package NN (dlc:NN/data/...)."""
    import re
    m = re.fullmatch(DLC_PATH_RE, v, re.I) if dlc and isinstance(v, str) else None
    rel = m.group(2) if m else v
    if not isinstance(rel, str) or not re.fullmatch(r"data/[A-Za-z0-9_\-./]{1,200}", rel) or \
            any(p in ("", ".", "..") for p in rel.split("/")):
        raise RecipeError("%s: a game path (data/...%s)" % (what, " or dlc:NN/data/..." if dlc else ""))
    return ("dlc:%s/%s" % (m.group(1), rel.lower())) if m else rel.lower()


def _text(t, what):
    try:
        n = len(t.encode("utf-8")) if isinstance(t, str) else 1 << 20
    except UnicodeEncodeError:
        n = 1 << 20
    if n >= 1024 or any(ord(c) < 32 and c != "\n" for c in t):
        raise RecipeError("%s: a string of under 1024 bytes" % what)
    return t


def _row_spec(p, size, what):
    fill = p.get("fill", [])
    if not isinstance(fill, list) or len(fill) > MAX_ROWS:
        raise RecipeError("%s fill: a list" % what)
    fills = []
    for f in fill:
        if not isinstance(f, list) or len(f) != 3:
            raise RecipeError("%s fill: [offset, length, byte]" % what)
        o = _int(f[0], "fill offset", 0, size - 1)
        fills.append([o, _int(f[1], "fill length", 1, size - o), _int(f[2], "fill byte", 0, 255)])
    blank = p.get("blank", False)
    if blank is not False and blank is not True:
        raise RecipeError("%s blank: true or false" % what)
    if blank and ("row" in p or "check" in p):
        raise RecipeError("%s: a blank row (built from zeros) has no row or check" % what)
    out = {"row": None, "blank": True} if blank else {"row": _int(p.get("row"), what + " row", 0, 65535)}
    out.update({"check": _fields(p.get("check", []), what + " check", size, ("u16", "u32")),
                "set": _fields(p.get("set", []), what + " set", size), "fill": fills})
    if p.get("text_ids") is not None:
        out["text_ids"] = _text_ids(p["text_ids"], what + " text_ids", size)
    return out


def _text_ids(lst, what, size):
    """Offsets of u32 text ids whose top byte the loader fills with the host package's number x 4."""
    if not isinstance(lst, list) or not 1 <= len(lst) <= MAX_TEXT_IDS:
        raise RecipeError("%s: a list of 1 to %d offsets" % (what, MAX_TEXT_IDS))
    out = [_int(o, what + " offset", 0, size - 4) for o in lst]
    if any(abs(a - b) < 4 for k, a in enumerate(out) for b in out[k + 1:]):
        raise RecipeError("%s: text ids may not overlap" % what)
    return out


def _package_byte(pkg, what):
    """The top byte of a text id in package pkg (a base file: 0). Above 63 it is only right on a game with
    "wide-text-banks": whoever picks the number knows the game (chapterpack.top_package)."""
    from . import chapterpack
    if pkg is None or isinstance(pkg, bool) or not isinstance(pkg, int) or not 0 <= pkg <= chapterpack.TEXT_PACKAGES:
        raise RecipeError("%s: text ids need the number of the package the file goes in (0 to %d)" % (
            what, chapterpack.TEXT_PACKAGES))
    return chapterpack.wide_bank(pkg) >> 24


def _set_text_ids(row, offsets, pkg, what):
    b = _package_byte(pkg, what)
    for o in offsets:
        row[o] = b


def _fields(lst, what, size, kinds=("u8", "u16", "u32")):
    if not isinstance(lst, list) or len(lst) > MAX_ROWS:
        raise RecipeError("%s: a list of up to %d" % (what, MAX_ROWS))
    out = []
    for f in lst:
        if not isinstance(f, list) or len(f) != 3 or f[1] not in kinds:
            raise RecipeError("%s: [offset, %s, value]" % (what, "|".join(kinds)))
        n = TYPES[f[1]][1]
        off = _int(f[0], what + " offset", 0, size - n)
        out.append([off, f[1], _int(f[2], what + " value", 0, (1 << (8 * n)) - 1)])
    return out


def parse(kind, p):
    """The recipe's params checked and normalised; raises RecipeError."""
    if kind not in KINDS:
        raise RecipeError("recipe kind is one of %s" % ", ".join(KINDS))
    if not isinstance(p, dict):
        raise RecipeError("%s: params are an object" % kind)
    if kind == "chest-items":
        add, remove = p.get("add", []), p.get("remove")
        if not isinstance(add, list) or len(add) > 16:
            raise RecipeError("chest-items: add is a list of up to 16 [category, index, weight]")
        if remove is not None and (not isinstance(remove, list) or not 1 <= len(remove) <= 16):
            raise RecipeError("chest-items: remove is a list of 1 to 16 [category, index]")
        if not add and not remove:
            raise RecipeError("chest-items: add (1 to 16 [category, index, weight]) or remove (1 to 16 [category, "
                              "index]) is required")
        out = {"style": _int(p.get("style"), "chest-items style", 0, 0xFFFFFFFF),
               "add": [[_int(a[0], "category", 0, 0xFFFF), _int(a[1], "index", 0, 0xFFFF),
                        _int(a[2], "weight", 0, 0xFFFFFFFF)] if isinstance(a, list) and len(a) == 3 else
                       (_ for _ in ()).throw(RecipeError("chest-items: add entries are [category, index, weight]"))
                       for a in add]}
        if remove:   # (entries taken out of the matched chests: the game's own or another mod's, wherever they are)
            out["remove"] = [[_int(a[0], "category", 0, 0xFFFF), _int(a[1], "index", 0, 0xFFFF)]
                             if isinstance(a, list) and len(a) == 2 else
                             (_ for _ in ()).throw(RecipeError("chest-items: remove entries are [category, index]"))
                             for a in remove]
            both = {tuple(a) for a in out["remove"]} & {tuple(a[:2]) for a in out["add"]}
            if both:
                raise RecipeError("chest-items: [%d, %d] is in both add and remove" % min(both))
        if p.get("pools") is not None:
            pl = p["pools"]
            if not isinstance(pl, list) or len(pl) != 2:
                raise RecipeError("chest-items: pools is [word 2, word 3]")
            out["pools"] = [_int(v, "pool", -0x80000000, 0xFFFFFFFF) & 0xFFFFFFFF for v in pl]
        if p.get("expect_chests") is not None:
            out["expect_chests"] = _int(p["expect_chests"], "expect_chests", 1, 64)
        return out
    if kind == "table-row":
        if isinstance(p.get("from"), dict):
            return _host_table_row(p)
        size = _int(p.get("size"), "table-row size", 4, 4096)
        magic = p.get("magic")
        if not isinstance(magic, str) or len(magic) != 4 or not magic.isascii():
            raise RecipeError("table-row: magic is 4 ASCII characters")
        mode = p.get("mode", "new")
        if mode not in ("new", "append"):
            raise RecipeError("table-row: mode is new (a new table, the default) or append (rows added to the target)")
        out = {"magic": magic, "version": _int(p.get("version"), "table-row version", 0, 0xFFFFFFFF), "size": size,
               "first": _int(p.get("first"), "table-row first", 0, 0xFFFFFFFF)}
        if "rows" in p:   # (several records: each its own row spec, numbered from first)
            rows = p["rows"]
            if set(p) & ROW_KEYS or not isinstance(rows, list) or \
                    not 1 <= len(rows) <= MAX_TABLE_ROWS or not all(isinstance(r, dict) for r in rows):
                raise RecipeError("table-row: rows is a list of 1 to %d {row, check, set, fill}, instead of row, "
                                  "check, set and fill" % MAX_TABLE_ROWS)
            if any(set(r) - ROW_KEYS for r in rows):
                raise RecipeError("table-row rows: {row, check, set, fill, text_ids} or {blank: true, set, fill, "
                                  "text_ids}")
            out["rows"] = [_row_spec(r, size, "table-row rows[%d]" % k) for k, r in enumerate(rows)]
            if out["first"] + len(rows) - 1 > 0xFFFFFFFF:
                raise RecipeError("table-row: first + rows past 0xFFFFFFFF")
        else:
            out.update(_row_spec(p, size, "table-row"))
        blank = all(s.get("blank") for s in out.get("rows") or [out])
        if p.get("last") is not None:
            if mode == "append":
                raise RecipeError("table-row: last is the last word of a new table (an append recipe keeps its "
                                  "target's)")
            out["last"] = _int(p["last"], "table-row last", 0, 0xFFFFFFFF)
        if mode == "append":
            if "from" in p or "from_sha256" in p:
                raise RecipeError("table-row: an append recipe takes its rows from the target table itself (no from "
                                  "or from_sha256)")
            out["mode"] = "append"
            return out
        if "from" in p or not blank:
            out["from"] = _path(p.get("from"), "table-row from", dlc=True)
        elif "from_sha256" in p:
            raise RecipeError("table-row: from_sha256 pins the table named by from")
        if p.get("from_sha256") is not None:
            sha = p["from_sha256"]
            if not isinstance(sha, str) or len(sha) != 64 or any(c not in "0123456789abcdef" for c in sha.lower()):
                raise RecipeError("table-row from_sha256: 64 hex digits")
            out["from_sha256"] = sha.lower()
        return out
    if kind == "text-add":
        strs = p.get("strings")
        if set(p) - {"strings", "lang"} or not isinstance(strs, list) or not 1 <= len(strs) <= 64:
            raise RecipeError("text-add: {strings: 1 to 64 [group, index, text]}")
        out = []
        for s in strs:
            if not isinstance(s, list) or len(s) != 3:
                raise RecipeError("text-add strings: [group, index, text | {game: [group, index]}]")
            g, i = _int(s[0], "text-add group", 0, 255), _int(s[1], "text-add index", 0, 65535)
            if isinstance(s[2], dict):   # (the game's own string, from its base text bank in the same language)
                gi = s[2].get("game")
                if set(s[2]) != {"game"} or not isinstance(gi, list) or len(gi) != 2:
                    raise RecipeError("text-add strings: a game string is {game: [group, index]}")
                out.append([g, i, {"game": [_int(gi[0], "game group", 0, 255), _int(gi[1], "game index", 0, 65535)]}])
            else:
                out.append([g, i, _text(s[2], "text-add text")])
        res = {"strings": out}
        if "lang" in p or any(isinstance(s[2], dict) for s in out):
            if p.get("lang") not in ("de", "en", "es", "fr", "it", "ja"):
                raise RecipeError("text-add: lang (de, en, es, fr, it or ja) names the game text its game strings come from")
            res["lang"] = p["lang"]
        return res
    if kind == "text-bank":
        lang = p.get("lang")
        if lang not in ("de", "en", "es", "fr", "it", "ja"):
            raise RecipeError("text-bank: lang is de, en, es, fr, it or ja")
        groups = _int(p.get("groups"), "text-bank groups", 1, 64)
        strs = p.get("strings")
        if not isinstance(strs, list) or len(strs) > 256:
            raise RecipeError("text-bank: strings is a list of up to 256 [group, source]")
        out = []
        for s in strs:
            if not isinstance(s, list) or len(s) != 2 or not isinstance(s[1], dict) or len(s[1]) != 1:
                raise RecipeError("text-bank strings: [group, {game: [group, index]} | {text: str}]")
            g = _int(s[0], "text-bank group", 0, groups - 1)
            src = s[1]
            if "game" in src:
                gi = src["game"]
                if not isinstance(gi, list) or len(gi) != 2:
                    raise RecipeError("text-bank game: [group, index]")
                out.append([g, {"game": [_int(gi[0], "game group", 0, 255), _int(gi[1], "game index", 0, 65535)]}])
            elif "text" in src:
                out.append([g, {"text": _text(src["text"], "text-bank text")}])
            else:
                raise RecipeError("text-bank strings: game or text")
        return {"lang": lang, "groups": groups, "strings": out}
    if kind == "table-bits":
        if set(p) - {"magic", "version", "size", "offset", "type", "test", "set", "expect_rows", "copy", "skip"}:
            raise RecipeError("table-bits: {magic, version, size, offset, type, test, set, expect_rows, copy, skip}")
        magic, t = p.get("magic"), p.get("type")
        if not isinstance(magic, str) or len(magic) != 4 or not magic.isascii():
            raise RecipeError("table-bits: magic is 4 ASCII characters")
        if t not in TYPES:
            raise RecipeError("table-bits: type is u8, u16 or u32")
        size, n = _int(p.get("size"), "table-bits size", 4, 4096), TYPES[t][1]
        top = (1 << (8 * n)) - 1
        out = {"magic": magic, "version": _int(p.get("version"), "table-bits version", 0, 0xFFFFFFFF), "size": size,
               "offset": _int(p.get("offset"), "table-bits offset", 0, size - n), "type": t,
               "test": _int(p.get("test"), "table-bits test", 1, top), "set": _int(p.get("set"), "table-bits set", 1, top)}
        if p.get("expect_rows") is not None:
            out["expect_rows"] = _int(p["expect_rows"], "table-bits expect_rows", 1, 65535)
        if p.get("copy") is not None:
            c = p["copy"]
            if not isinstance(c, dict) or set(c) != {"from", "base", "index"}:
                raise RecipeError("table-bits copy: {from, base, index}")
            frm = _int(c["from"], "table-bits copy from", 0, size - 4)
            base = _int(c["base"], "table-bits copy base", 0, size - 4)
            index = _int(c["index"], "table-bits copy index", 0, (size - 4 - base) // 4)
            to = base + 4 * index
            if to < frm + 4 and frm < to + 4:
                raise RecipeError("table-bits copy: its target +0x%X overlaps its source +0x%X" % (to, frm))
            if to < out["offset"] + n and out["offset"] < to + 4:
                raise RecipeError("table-bits copy: its target +0x%X overlaps the mask field +0x%X" % (to, out["offset"]))
            out["copy"] = {"from": frm, "base": base, "index": index}
        if p.get("skip") is not None:
            s = p["skip"]
            if not isinstance(s, list) or not 1 <= len(s) <= 64:
                raise RecipeError("table-bits skip: a list of 1-64 row numbers")
            rows = [_int(k, "table-bits skip row", 0, 65535) for k in s]
            if len(set(rows)) != len(rows):
                raise RecipeError("table-bits skip: each row once")
            out["skip"] = sorted(rows)
        return out
    if kind == "def-clone":
        return _parse_def_clone(p)
    if kind == "enemy-drops":
        drops = p.get("drops")
        if set(p) != {"drops"} or not isinstance(drops, list) or not 1 <= len(drops) <= 16:
            raise RecipeError("enemy-drops: {drops: 1 to 16 [enemy, item, rate]}")
        out = []
        for d in drops:
            if not isinstance(d, list) or len(d) != 3 or not isinstance(d[0], str) or \
                    not re.fullmatch(r"[A-Za-z0-9_]{1,15}", d[0]):
                raise RecipeError("enemy-drops drops: [enemy resource name (letters, digits, _), item, rate]")
            out.append([d[0], _int(d[1], "enemy-drops item", 1, 0xFFFFFFFE), _int(d[2], "enemy-drops rate", 1, 1000)])
        if len({(e, i) for e, i, _r in out}) != len(out):
            raise RecipeError("enemy-drops: each enemy and item once")
        return {"drops": out}
    if kind == "font-glyphs":
        from . import font_glyphs
        if set(p) != {"set"} or not isinstance(p["set"], str) or p["set"] not in font_glyphs.SETS:
            raise RecipeError("font-glyphs: {set: %s}" % " | ".join(sorted(font_glyphs.SETS)))
        return {"set": p["set"]}
    # def-field
    size = _int(p.get("size"), "def-field size", 4, 4096)
    t = p.get("type")
    if t not in ("u16", "u32"):
        raise RecipeError("def-field: type is u16 or u32")
    n = TYPES[t][1]
    return {"record": _int(p.get("record"), "def-field record", 0, 255), "size": size,
            "header": _int(p.get("header", 0), "def-field header", 0, 4096),
            "offset": _int(p.get("offset"), "def-field offset", 0, size - n), "type": t,
            "expect": _int(p.get("expect"), "def-field expect", 0, (1 << (8 * n)) - 1),
            "value": _int(p.get("value"), "def-field value", 0, (1 << (8 * n)) - 1)}


ASCII_RE = re.compile(r"ascii:(\d{1,2})\Z")


def _def_type(t, what, ascii_ok=True):
    """(type, byte width) of a def-clone field type: u8, u16, u32 or ascii:N (1 to 64)."""
    if t in TYPES:
        return t, TYPES[t][1]
    m = ASCII_RE.match(t) if ascii_ok and isinstance(t, str) else None
    if not m or not 1 <= int(m.group(1)) <= 64:
        raise RecipeError("%s: type is u8, u16, u32%s" % (what, " or ascii:N (N from 1 to 64)" if ascii_ok else ""))
    return t, int(m.group(1))


def _def_fields(lst, what, size, limit=MAX_ROWS):
    if not isinstance(lst, list) or len(lst) > limit:
        raise RecipeError("%s: a list of up to %d [offset, type, value]" % (what, limit))
    out = []
    for f in lst:
        if not isinstance(f, list) or len(f) != 3:
            raise RecipeError("%s: [offset, type, value]" % what)
        t, n = _def_type(f[1], what)
        off = _int(f[0], what + " offset", 0, size - n)
        if t in TYPES:
            v = _int(f[2], what + " value", 0, (1 << (8 * n)) - 1)
        elif not isinstance(f[2], str) or len(f[2]) > n or any(not 32 <= ord(c) < 127 for c in f[2]):
            raise RecipeError("%s: an %s value is up to %d printable ASCII characters" % (what, t, n))
        else:
            v = f[2]
        out.append([off, t, v])
    return out


HOST_DEF_KEYS = {"from", "seat", "fields", "set", "bits", "text_ids"}   # (a def-clone from a character host template)


def _host_def(p):
    """A def-clone `from: {"host": <template>}` as the plain recipe it stands for (the template's def path, sha256,
    size and stock fields as checks; "fields" by name and the seat-named fields as set rows), plus "host" (the
    template's name) and "missing" (why it can't be made when the template's DLC isn't there)."""
    from . import behaviourmod   # (the templates' one loader)
    src = p["from"]
    if set(src) != {"host"}:
        raise RecipeError("def-clone from: a game path, or {\"host\": \"<character host template>\"}")
    bad = sorted(set(p) - HOST_DEF_KEYS)
    if bad:
        raise RecipeError("def-clone from a host: no %s (the template gives the source; it takes %s)" % (
            bad[0], ", ".join(sorted(HOST_DEF_KEYS))))
    try:
        t = behaviourmod.host_template(src["host"])
    except behaviourmod.BehaviourError as e:
        raise RecipeError("def-clone from: %s" % e) from None
    if p.get("seat") is None:
        raise RecipeError("def-clone from a host: seat (the character's, a character reference as id)")
    seat = _int(p["seat"], "def-clone seat", SEAT_MIN, SEAT_MAX)
    template = behaviourmod.charhost_template()
    rows = template.def_rows(t)
    by = {r[0]: r for r in rows}
    fields = p.get("fields", {})
    if not isinstance(fields, dict):
        raise RecipeError("def-clone fields: {field name: value}")
    sets = []
    for name, v in fields.items():
        r = by.get(name)
        if r is None or r[4] != "mod":
            raise RecipeError("def-clone fields: host %s's record has no field %r a mod sets (%s)" % (
                src["host"], str(name)[:40], ", ".join(x[0] for x in rows if x[4] == "mod")))
        sets.append([r[1], r[2], v])
    for name, off, ty, _stock, rule in rows:   # (the fields named for the seat; the id and module name are "seat"'s)
        if isinstance(rule, str) and "{seat}" in rule and off != SEAT_NAME_AT:
            sets.append([off, ty, template.seat_value(rule, seat)])
    d = t["def"]
    plain = {"from": d["path"], "from_sha256": d["sha256"], "size": template.num(d["size"]), "seat": seat,
             "check": [[off, ty, stock] for _n, off, ty, stock, _r in rows],
             "set": sets + list(p.get("set") or [])}
    if d.get("cut") is not None:   # (a file of several records, Soma's player_default.def: keep record 0, count 1)
        plain["cut"] = template.num(d["cut"])
        plain["set"].insert(0, [0, "u32", 1])
    if d.get("record") is not None:   # (a later record of such a file, Charlotte's: moved up behind the count word)
        plain["record"] = template.num(d["record"])
    plain.update((k, p[k]) for k in ("bits", "text_ids") if k in p)
    checks = plain.pop("check")   # (the template's own stock fields: more rows than a mod may write, Soma's 70)
    out = _parse_def_clone(plain)
    out["check"] = _def_fields(checks, "def-clone check", out["size"], limit=max(MAX_ROWS, len(checks)))
    out["host"] = src["host"]
    out["missing"] = t["module"].get("missing") or "needs the DLC of character host %s" % src["host"]
    return out


HOST_ROW_KEYS = {"from", "seat", "first", "utility", "sprites"}   # (a table-row from a character host template: its
#                                                                    weapon row)
# A host table's "utility" rows (an item that only fills an equipment slot, such as Nathan's Card Swap in Y): the
# template's weapon row with its attack and stats cleared and no sprites (the compiled Nathan's utility row, Simon's
# weaponset_dlc15 row 0, nathan_weapon_params). Offsets of the WEPN record (itemslots weapon, 150 bytes).
HOST_UTILITY_FILL = [[0x0C, 4, 0], [0x12, 0x18, 0], [0x44, 0x10, 0], [0x54, 0x40, 0xFF]]


def _host_table_row(p):
    """A table-row `from: {"host": <template>}` (CHARACTER_HOST_DESIGN.md §12g): a one-row weapon table holding a copy
    of the template character's starting weapon (the template's "equipment" weapon) for the seat's character: its
    permission mask the seat's bit only, and the template character's sprite ids also in the seat's sprite slot (the
    game's rows leave ids 12-16 at 0). "utility": n (optional, 0 to 31) appends n rows after it (indexes first + 1 to
    first + n), each the same template row with HOST_UTILITY_FILL (no attack, stats or sprites), the seat's bit as its
    mask and text index k (its name and description at index k of groups 0 and 1 of the package's bank; the weapon is
    k = 0). "sprites" (optional, a u32): the sprite ids the weapon row gets in the seat's slot instead of the template
    character's (the mod's own weapon sprites, as the compiled Nathan's invisible whip 0xFFF2F1F0 = p_wpf0-2: the hit
    clips are the sprite's, so a mod whose body art draws its weapon names its own). The game looks for a DLC row's
    weapon sprites in the package that holds the row (CHARACTER_HOST_DESIGN.md 12j), so that package must carry their
    p/f/c files in data/opd/weapon/wp/. As the plain recipe it stands for, plus "host", "seat", "missing" and, when
    given, "utility" (n > 0) and "sprites". The row's template-character slot gets the seat's sprite ids too ("sprites",
    else the template's seat_sprites: e.g. Alucard's art published as p_wp0c, where his own slot's 0 would name the
    game's p_wp00): the row is the package's own and its mask is the seat's bit only, so no official character draws
    from it, and an OpenHoD character that declares weapon_sprites.like = the template character (charbuild does)
    reads that slot with no seat slot used (OPENHOD_CHAR_MODULES.md §6)."""
    from . import behaviourmod   # (the templates' one loader)
    src = p["from"]
    if set(src) != {"host"}:
        raise RecipeError("table-row from: a game path, or {\"host\": \"<character host template>\"}")
    bad = sorted(set(p) - HOST_ROW_KEYS)
    if bad:
        raise RecipeError("table-row from a host: no %s (the template gives the row; it takes %s)" % (
            bad[0], ", ".join(sorted(HOST_ROW_KEYS))))
    try:
        t = behaviourmod.host_template(src["host"])
    except behaviourmod.BehaviourError as e:
        raise RecipeError("table-row from: %s" % e) from None
    template = behaviourmod.charhost_template()
    e = template.equipment(t)
    if e is None:
        raise RecipeError("table-row from: host %s's template lists no equipment" % src["host"])
    if p.get("seat") is None:
        raise RecipeError("table-row from a host: seat (the character's, as its def-clone's)")
    seat = _int(p["seat"], "table-row seat", SEAT_MIN, SEAT_MAX)
    from . import itemslots   # (weapon indexes: the official ones and the pinned ones are never a mod's)
    kind = itemslots.KINDS["weapon"]
    first = _int(p.get("first"), "table-row first", kind.official, kind.count - 1)
    if first in itemslots.LEGACY["weapon"]:
        raise RecipeError("table-row first: weapon %d is pinned to another mod (%s)" % (
            first, ", ".join(map(str, sorted(itemslots.LEGACY["weapon"])))))
    utility = _int(p.get("utility", 0), "table-row utility", 0, MAX_TABLE_ROWS - 1)
    if first + utility > kind.count - 1:
        raise RecipeError("table-row: first + utility past weapon %d" % (kind.count - 1))
    if any(i in itemslots.LEGACY["weapon"] for i in range(first + 1, first + utility + 1)):
        raise RecipeError("table-row utility: a weapon index from first + 1 to first + %d is pinned to another mod "
                          "(%s)" % (utility, ", ".join(map(str, sorted(itemslots.LEGACY["weapon"])))))
    w = e["weapon"]
    sprites = w["seat_sprites"] if p.get("sprites") is None else _int(p["sprites"], "table-row sprites", 0, 0xFFFFFFFF)
    magic, version, size, mask_at, _spr = template.WEAPON_ROW
    own, mine = template.sprite_offset(w["slot"]), template.sprite_offset(seat)
    rows = [{"row": w["row"], "check": [[mask_at, "u32", w["mask"]], [own, "u32", w["sprites"]]],
             "set": [[mask_at, "u32", template.seat_bit(seat)], [mine, "u32", sprites]] +
                    ([[own, "u32", sprites]] if own != mine else []) +
                    [[o, "u32", 0] for o in kind.text]}]   # (its name and description: index 0 of the package's own
    #                    bank, groups 0 and 1: a row's text indexes are its package's)
    rows += [{"row": w["row"], "check": [[mask_at, "u32", w["mask"]]], "fill": HOST_UTILITY_FILL,
              "set": [[mask_at, "u32", template.seat_bit(seat)]] + [[o, "u32", k] for o in kind.text]}
             for k in range(1, utility + 1)]   # (a utility row: text index k)
    plain = {"from": w["from"], "from_sha256": w["sha256"], "magic": magic, "version": version, "size": size,
             "first": first, "rows": rows}
    out = parse("table-row", plain)
    out.update(host=src["host"], seat=seat,
               missing=t["module"].get("missing") or "needs the DLC of character host %s" % src["host"])
    if utility:
        out["utility"] = utility
    if p.get("sprites") is not None:
        out["sprites"] = sprites
    return out


def _parse_def_clone(p):
    if isinstance(p.get("from"), dict):
        return _host_def(p)
    keys = {"from", "from_sha256", "size", "check", "set", "bits", "text_ids", "cut", "append", "seat", "record"}
    if set(p) - keys:
        raise RecipeError("def-clone: {%s}" % ", ".join(sorted(keys)))
    file_size = _int(p.get("size"), "def-clone size", 8, 4096)
    size = file_size
    rec = None
    if p.get("record") is not None:   # (a later record of a file of several: moved up behind the count word first)
        rec = _int(p["record"], "def-clone record", 8, file_size - 4)
        size = file_size - (rec - 4)
    out = {"from": _path(p.get("from"), "def-clone from", dlc=True), "size": file_size,
           "check": _def_fields(p.get("check", []), "def-clone check", size),
           "set": _def_fields(p.get("set", []), "def-clone set", size, limit=MAX_DEF_SETS)}
    if rec is not None:
        out["record"] = rec
    if not out["from"].endswith(".def"):
        raise RecipeError("def-clone from: a .def file")
    if p.get("seat") is not None:   # (a character's seat, 12-15: +0x04 = the id, +0x6C = "Test<id>", the module's name)
        out["seat"] = _int(p["seat"], "def-clone seat", SEAT_MIN, SEAT_MAX)
        if size < SEAT_NAME_AT + SEAT_NAME_LEN:
            raise RecipeError("def-clone seat: the record is at least 0x%X bytes" % (SEAT_NAME_AT + SEAT_NAME_LEN))
    bits = p.get("bits", [])
    if not isinstance(bits, list) or len(bits) > MAX_ROWS:
        raise RecipeError("def-clone bits: a list of up to %d [offset, type, or, clear]" % MAX_ROWS)
    out["bits"] = []
    for b in bits:
        if not isinstance(b, list) or len(b) != 4:
            raise RecipeError("def-clone bits: [offset, u8|u16|u32, or, clear]")
        t, n = _def_type(b[1], "def-clone bits", ascii_ok=False)
        top = (1 << (8 * n)) - 1
        o, orb, clr = (_int(b[0], "def-clone bits offset", 0, size - n), _int(b[2], "def-clone bits or", 0, top),
                       _int(b[3], "def-clone bits clear", 0, top))
        if not orb | clr or orb & clr:
            raise RecipeError("def-clone bits: or and clear name different bits, and at least one")
        out["bits"].append([o, t, orb, clr])
    out["text_ids"] = _text_ids(p["text_ids"], "def-clone text_ids", size) if p.get("text_ids") is not None else []
    if not (out["set"] or out["bits"] or out["text_ids"] or "cut" in p or "seat" in out):
        raise RecipeError("def-clone: changes nothing (give set, bits, text_ids or cut)")
    end = size
    if p.get("cut") is not None:
        end = out["cut"] = _int(p["cut"], "def-clone cut", 4, size)
        app = p.get("append", [])
        if not isinstance(app, list) or len(app) > MAX_ROWS:
            raise RecipeError("def-clone append: a list of up to %d [u8|u16|u32, value]" % MAX_ROWS)
        out["append"] = []
        for a in app:
            if not isinstance(a, list) or len(a) != 2:
                raise RecipeError("def-clone append: [u8|u16|u32, value]")
            t, n = _def_type(a[0], "def-clone append", ascii_ok=False)
            out["append"].append([t, _int(a[1], "def-clone append value", 0, (1 << (8 * n)) - 1)])
    elif p.get("append") is not None:
        raise RecipeError("def-clone: append goes with cut (the offset the appended values start at)")
    # (the bytes each write covers: none may overlap another, except a text id on the u32 a set gives its index; all
    # before cut, which would throw them away)
    spans = [(o, o + _def_type(t, "")[1], "set") for o, t, _v in out["set"]] + \
            [(o, o + TYPES[t][1], "bits") for o, t, _a, _b in out["bits"]]
    if "seat" in out:   # (the seat's two fields count like two "set" ones, so a set of the same bytes is refused)
        spans += [(0x04, 0x08, "seat id"), (SEAT_NAME_AT, SEAT_NAME_AT + SEAT_NAME_LEN, "seat name")]
    sets32 = {o for o, t, _v in out["set"] if t == "u32"}
    spans += [(o, o + 4, "text id") for o in out["text_ids"] if o not in sets32]
    for k, (a0, a1, aw) in enumerate(spans):
        if a1 > end:
            raise RecipeError("def-clone: a %s field at +0x%X lies past cut (+0x%X)" % (aw, a0, end))
        for b0, b1, bw in spans[k + 1:]:
            if a0 < b1 and b0 < a1:
                raise RecipeError("def-clone: the %s field at +0x%X overlaps the %s field at +0x%X" % (aw, a0, bw, b0))
    if p.get("from_sha256") is not None:
        sha = p["from_sha256"]
        if not isinstance(sha, str) or len(sha) != 64 or any(c not in "0123456789abcdef" for c in sha.lower()):
            raise RecipeError("def-clone from_sha256: 64 hex digits")
        out["from_sha256"] = sha.lower()
    return out


def run(kind, p, read, data=None, base=None, pkg=None):
    """Make the file: `data` is the target's current bytes (chest-items, def-field, text-add, table-bits, table-row
    append: the file being changed); read(game path) gives another game file (table-row's and def-clone's source,
    text-bank's game text); `base` is the game's own copy of the target, before any mod (chest-items: which entries are
    official; None: all of data's are); `pkg` is the number of the package the file goes in (0: a base file), for
    text ids (table-row text_ids, def-clone)."""
    if kind == "chest-items":
        return _chest_items(data, p, base)
    if kind == "def-field":
        return _def_field(data, p)
    if kind == "font-glyphs":
        from . import font_glyphs
        try:
            return font_glyphs.add(data, p["set"])
        except font_glyphs.FontError as e:
            raise RecipeError("font-glyphs: %s" % e) from None
    if kind == "enemy-drops":
        return _enemy_drops(data, p)
    if kind == "text-add":
        return _text_add(data, p, read)
    if kind == "table-bits":
        return _table_bits(data, p)
    if kind == "def-clone":
        return _def_clone(read(p["from"]), p, pkg)
    if kind == "table-row":
        if p.get("mode") == "append":
            return _table_append(data, p, pkg)
        src = read(p["from"]) if "from" in p else None
        if src is None and p.get("host"):
            raise RecipeError("its character %s" % p["missing"])
        return _table_row(src, p, pkg)
    return _text_bank(read("data/text/textres_%s.txrc" % p["lang"]), p)


# (kinds that can make a file from other game files only, never from the target's own bytes: a new file; see makes_new)
MAKES_NEW = ("table-row", "def-clone")


def makes_new(kind, p):
    """Whether this recipe makes a new file (True) or changes the target's own bytes (False)."""
    return kind == "def-clone" or (kind == "table-row" and p.get("mode") != "append")


def reseat(kind, p, seat):
    """A parsed def-clone's params (parse()'s) moved to character seat `seat` (12-15) -> new params: "seat" set and,
    for one from a character host, the fields whose clone rule names the seat ("chost{seat}/p_ch{seat}") set to the new
    seat's value (the start's seat, CHARACTER_HOST_DESIGN.md §12d; the record's id and module name follow "seat" at
    run). A table-row from a character host (its weapon row, §12g) is made again for the new seat: the seat's bit as
    its mask, the sprite ids in the new seat's slot. Params without a seat are returned as they are. Raises
    RecipeError."""
    if kind == "table-row" and p.get("host") and "seat" in p:
        return _host_table_row({"from": {"host": p["host"]}, "seat": seat, "first": p["first"],
                                "utility": p.get("utility", 0), "sprites": p.get("sprites")})
    if kind != "def-clone" or "seat" not in p:
        return p
    seat = _int(seat, "def-clone seat", SEAT_MIN, SEAT_MAX)
    out = dict(p, seat=seat)
    if p.get("host"):
        from . import behaviourmod
        try:
            t = behaviourmod.host_template(p["host"])
        except behaviourmod.BehaviourError as e:
            raise RecipeError("def-clone from: %s" % e) from None
        template = behaviourmod.charhost_template()
        rules = {off: rule for _n, off, _t, _s, rule in template.def_rows(t)
                 if isinstance(rule, str) and "{seat}" in rule and off != SEAT_NAME_AT}
        out["set"] = [[o, ty, template.seat_value(rules[o], seat)] if o in rules else [o, ty, v]
                      for o, ty, v in p.get("set") or []]
    return out


def sources(kind, p):
    """The game files a recipe reads besides its target: [(game path, sha256 the mod was made with, or None)]."""
    if kind in ("table-row", "def-clone"):
        return [(p["from"], p.get("from_sha256"))] if "from" in p else []
    if kind == "text-bank" or (kind == "text-add" and any(isinstance(s[2], dict) for s in p["strings"])):
        return [("data/text/textres_%s.txrc" % p["lang"], None)]
    return []


CHEST_RANK = {6: 0, 9: 1}   # (familiar cards first, then glyphs, then the rest by category: Dana's order)


def chest_order(item):
    """The sort key of an added chest entry (category, index, weight)."""
    return (CHEST_RANK.get(item[0], 2), item[0], item[1], item[2])


def _chests(sf):
    """The set file's treasure chests (gimmicks), in file order."""
    return [g for g in sf.gimmicks if g.name == "treasureBox" and len(g.params) >= 16 and not (len(g.params) - 16) % 8]


def _chest_list(params):
    return [struct.unpack_from(">HHI", params, 16 + k) for k in range(0, len(params) - 16, 8)]


def _chest_items(data, p, base=None):
    try:
        sf = stage.SetFile.parse(data)
    except (ValueError, struct.error) as e:
        raise RecipeError("not a stage set file (%s)" % e) from None
    chests = _chests(sf)
    official = None   # (each chest's official entries, from the game's own file, when its chests match this one's)
    if base is not None:
        try:
            bc = _chests(stage.SetFile.parse(base))
        except (ValueError, struct.error):
            bc = None
        if bc is not None and len(bc) == len(chests):
            official = [_chest_list(b.params) if b.params[:16] == g.params[:16] else None for b, g in zip(bc, chests)]
    hit = 0
    for n, g in enumerate(chests):
        style, _flag, w2, w3 = struct.unpack_from(">IIII", g.params, 0)
        if style != p["style"] or ("pools" in p and [w2, w3] != p["pools"]):
            continue
        items = _chest_list(g.params)
        off = official[n] if official else None
        # the official entries stay where they are (only a weight may differ: a mod's in place); the rest are added
        if off is None:
            k = len(items)
        elif [it[:2] for it in items[:len(off)]] == [it[:2] for it in off]:
            k = len(off)
        else:   # (official entries a mod removed: the ones left, in the game's order, are still the head)
            keys, k, j = [it[:2] for it in off], 0, 0
            while k < len(items) and items[k][:2] in keys[j:]:
                j = keys.index(items[k][:2], j) + 1
                k += 1
            if any(it[:2] in keys for it in items[k:]):
                k = len(items)   # (an official entry out of its place: not the game's order, all kept as they are)
        head, added = items[:k], items[k:]
        gone = {tuple(r) for r in p.get("remove", ())}
        head, added = [it for it in head if it[:2] not in gone], [it for it in added if it[:2] not in gone]
        for cat, idx, weight in p["add"]:
            at = next((j for j, it in enumerate(head) if it[:2] == (cat, idx)), None)
            if at is not None:
                head[at] = (cat, idx, weight)
            else:
                added = [it for it in added if it[:2] != (cat, idx)] + [(cat, idx, weight)]
        items = head + sorted(added, key=chest_order)
        params = g.params[:16] + b"".join(struct.pack(">HHI", *it) for it in items)
        if len(params) > stage.GIMMICK_LEN_MASK:
            raise RecipeError("a chest would hold too many items")
        g.params = params
        hit += 1
    if not hit:
        raise RecipeError("no treasure chest of style %d%s in the file" % (
            p["style"], " with pools %s" % p["pools"] if "pools" in p else ""))
    if "expect_chests" in p and hit != p["expect_chests"]:
        raise RecipeError("%d chests matched, the recipe expects %d (another version of the stage?)" % (hit, p["expect_chests"]))
    out = sf.serialize()
    stage.SetFile.parse(out)   # (must read back)
    return out


def _get(b, off, t):
    return struct.unpack_from(TYPES[t][0], b, off)[0]


def _table_rows(src, name, p, pkg):
    """The rows a table-row recipe makes: cloned from src's (rows below `count` only) or blank, then edited."""
    rows = []
    for s in p.get("rows") or [p]:
        if s.get("blank"):
            row = bytearray(p["size"])
        else:
            count = struct.unpack_from(">I", src, 8)[0]
            if s["row"] >= count or 16 + (s["row"] + 1) * p["size"] > len(src):
                raise RecipeError("%s has no row %d" % (name, s["row"]))
            row = bytearray(src[16 + s["row"] * p["size"]:16 + (s["row"] + 1) * p["size"]])
        for off, t, v in s["check"]:
            if _get(row, off, t) != v:
                raise RecipeError("%s row %d: +0x%X is %d, the recipe expects %d (another version of the table?)" % (
                    name, s["row"], off, _get(row, off, t), v))
        for off, n, byte in s["fill"]:
            row[off:off + n] = bytes([byte]) * n
        for off, t, v in s["set"]:
            struct.pack_into(TYPES[t][0], row, off, v)
        if s.get("text_ids"):
            _set_text_ids(row, s["text_ids"], pkg, "table-row")
        rows.append(bytes(row))
    return rows


def _table_row(src, p, pkg=None):
    if "from" in p:
        if src is None or len(src) < 16 or src[:4] != p["magic"].encode():
            raise RecipeError("%s is not a %s table" % (p["from"], p["magic"]))
        version = struct.unpack_from(">I", src, 4)[0]
        if version != p["version"]:
            raise RecipeError("%s: table version %d, the recipe expects %d" % (p["from"], version, p["version"]))
    rows = _table_rows(src, p.get("from"), p, pkg)
    return p["magic"].encode() + struct.pack(">III", p["version"], len(rows), p["first"]) + b"".join(rows) + \
        struct.pack(">I", p.get("last", 0))


def _table(data, p):
    """(count, first index) of a table the recipe changes in place: magic, version, 16 + count x size + 4 bytes."""
    if data is None or len(data) < 20 or data[:4] != p["magic"].encode():
        raise RecipeError("not a %s table" % p["magic"])
    version, count, first = struct.unpack_from(">III", data, 4)
    if version != p["version"]:
        raise RecipeError("table version %d, the recipe expects %d" % (version, p["version"]))
    if len(data) != 16 + count * p["size"] + 4:
        raise RecipeError("the table is %d bytes, not 16 + %d rows of %d + 4 (another version of the file, or another "
                          "row size?)" % (len(data), count, p["size"]))
    return count, first


def _numbered_rows(data, count, size):
    """Whether a table's last word can be a row number: its rows' u32 at +0x00 are numbered k - 1 (row 0: 0; the base
    martialartsset.dat's 0, 0, 1 .. 9, last word 10) over a run from row 0 of at least 3 rows (or all, in a smaller
    table) that is more than half the table; rows after it are rows mods appended (clones keep their source's word).
    A table whose last word only happens to be count - 1 (guardset.dat's) has no such run."""
    run = 0
    for k in range(count):
        if struct.unpack_from(">I", data, 16 + k * size)[0] != max(k - 1, 0):
            break
        run = k + 1
    return run >= min(3, count) and run * 2 > count


def _table_append(data, p, pkg=None):
    count, first = _table(data, p)
    at = p["first"] - first   # (where the first new row goes: the next free one)
    if not 0 <= at <= count:
        raise RecipeError("the table holds %d rows (indexes %d to %d), the recipe appends index %d (another version of "
                          "the table?)" % (count, first, first + count - 1, p["first"]))
    if any(s.get("row") is not None and s["row"] >= at for s in p.get("rows") or [p]):
        raise RecipeError("a row is cloned from row %d or later, which the recipe appends itself" % at)
    rows = _table_rows(data, "the table", p, pkg)
    size, n = p["size"], len(rows)
    if at + n <= count and data[16 + at * size:16 + (at + n) * size] == b"".join(rows):
        return bytes(data)   # (already there: the same file again)
    if at != count:
        raise RecipeError("the table holds %d rows (indexes %d to %d), the recipe appends index %d (another version of "
                          "the table, or another mod's rows there)" % (count, first, first + count - 1, p["first"]))
    last = struct.unpack_from(">I", data, len(data) - 4)[0]
    if last not in (0, count - 1):
        raise RecipeError("the table's last word is %d, neither 0 nor its last row's number (%d): another layout" % (
            last, count - 1))
    if last and not _numbered_rows(data, count, size):
        raise RecipeError("the table's last word is %d, but its rows' +0x00 words are not numbered k - 1 (as in the "
                          "base martialartsset.dat): another layout" % last)
    return data[:8] + struct.pack(">I", count + n) + data[12:16 + count * size] + b"".join(rows) + \
        struct.pack(">I", count + n - 1 if last else 0)


def _table_bits(data, p):
    count, _first = _table(data, p)
    out = bytearray(data)
    hit = 0
    skip = set(p.get("skip") or ())
    for k in sorted(skip):   # (a skipped row must exist and match: else the table is another version)
        if k >= count or not _get(out, 16 + k * p["size"] + p["offset"], p["type"]) & p["test"]:
            raise RecipeError("skip: row %d %s (another version of the table?)" % (
                k, "is past the table's %d rows" % count if k >= count else "has none of the bits 0x%X" % p["test"]))
    for k in range(count):
        if k in skip:
            continue
        at = 16 + k * p["size"] + p["offset"]
        v = _get(out, at, p["type"])
        if v & p["test"]:
            struct.pack_into(TYPES[p["type"]][0], out, at, v | p["set"])
            hit += 1
            c = p.get("copy")
            if c:
                row = 16 + k * p["size"]
                to = c["base"] + 4 * c["index"]
                src, cur = _get(out, row + c["from"], "u32"), _get(out, row + to, "u32")
                if cur not in (0, src):
                    raise RecipeError("row %d's +0x%X already holds 0x%08X, not 0 or its +0x%X (another mod's?)" % (
                        k, to, cur, c["from"]))
                struct.pack_into(">I", out, row + to, src)
    if not hit:
        raise RecipeError("no row's +0x%X has any of the bits 0x%X" % (p["offset"], p["test"]))
    if "expect_rows" in p and hit != p["expect_rows"]:
        raise RecipeError("%d rows matched, the recipe expects %d (another version of the table?)" % (hit, p["expect_rows"]))
    return bytes(out)


def _def_read(b, off, t):
    if t in TYPES:
        return _get(b, off, t)
    return bytes(b[off:off + int(t[6:])])


def _def_clone(src, p, pkg=None):
    if src is None and p.get("host"):
        raise RecipeError("its character %s" % p["missing"])
    if src is None or len(src) != p["size"]:
        raise RecipeError("%s is %s, the recipe expects %d bytes (another version of the file?)" % (
            p["from"], "missing" if src is None else "%d bytes" % len(src), p["size"]))
    if p.get("record") is not None:   # (the kept record moved up behind the file's count word: offsets are of this)
        src = src[:4] + src[p["record"]:]
    for off, t, v in p["check"]:
        want = v.encode("ascii").ljust(int(t[6:]), b"\0") if t not in TYPES else v
        if _def_read(src, off, t) != want:
            raise RecipeError("%s +0x%X is %r, the recipe expects %r (another version of the file?)" % (
                p["from"], off, _def_read(src, off, t), want))
    if p["text_ids"]:
        m = re.match(DLC_PATH_RE, p["from"])
        own = int(m.group(1)) * 4 if m else 0
        for off in p["text_ids"]:
            if src[off] != own:
                raise RecipeError("%s +0x%X: text id 0x%08X is not one of its own package's (top byte 0x%02X)" % (
                    p["from"], off, _get(src, off, "u32"), own))
    out = bytearray(src)
    for off, t, orb, clr in p["bits"]:
        struct.pack_into(TYPES[t][0], out, off, (_get(out, off, t) | orb) & ~clr)
    for off, t, v in p["set"]:
        if t in TYPES:
            struct.pack_into(TYPES[t][0], out, off, v)
        else:
            n = int(t[6:])
            out[off:off + n] = v.encode("ascii").ljust(n, b"\0")
    if "seat" in p:   # ("parking": a benched character's parking id 17-31, CHARACTER_ROSTER_DESIGN §7, which the
        # Mod Loader alone adds after the parse, modpackage.bench: the id is the parking id, the module name the seat's)
        # ("module_name": a seatless character's on OpenHoD with "char-modules", modpackage.seatless: H<template> or
        # C<TAG>, with "parking" its def id placeholder, OPENHOD_CHAR_MODULES.md T-2 / E-5)
        struct.pack_into(TYPES["u32"][0], out, 0x04, p.get("parking", p["seat"]))
        out[SEAT_NAME_AT:SEAT_NAME_AT + SEAT_NAME_LEN] = (p.get("module_name") or "Test%d" % p["seat"]).encode(
            "ascii").ljust(SEAT_NAME_LEN, bytes(1))
    if p["text_ids"]:
        _set_text_ids(out, p["text_ids"], pkg, "def-clone")
    if "cut" in p:
        out = out[:p["cut"]] + b"".join(struct.pack(TYPES[t][0], v) for t, v in p["append"])
    return bytes(out)


def _text_add(data, p, read=None):
    try:
        key, files = txrc.read(data) if data is not None else (None, None)
    except (ValueError, struct.error) as e:
        raise RecipeError("not a text bank (%s)" % e) from None
    if not files:
        raise RecipeError("not a text bank (no text in it)")
    game = None
    if any(isinstance(s[2], dict) for s in p["strings"]):
        b = read("data/text/textres_%s.txrc" % p["lang"]) if read else None
        try:
            game = txrc.read(b)[1] if b is not None else None
        except (ValueError, struct.error) as e:
            raise RecipeError("the game's text (%s) can't be read (%s)" % (p["lang"], e)) from None
        if not game:
            raise RecipeError("the game's text for %s is missing" % p["lang"])
    groups = files[0]
    for g, i, text in p["strings"]:
        if isinstance(text, dict):
            cg, ci = text["game"]
            try:
                text = game[0][cg][ci]
            except IndexError:
                raise RecipeError("the game's %s text has no string %d in group %d" % (p["lang"], ci, cg)) from None
        if g >= len(groups):
            raise RecipeError("the text bank has no group %d (%d groups)" % (g, len(groups)))
        if len(groups[g]) > i and groups[g][i] == text:
            continue   # (already there: the same file again)
        if len(groups[g]) != i:
            raise RecipeError("group %d holds %d strings, the recipe adds string %d (another version of the text, or "
                              "another mod's strings there)" % (g, len(groups[g]), i))
        groups[g].append(text)
    try:
        out = txrc.write(files, key)
    except ValueError as e:
        raise RecipeError("the text bank can't be written (%s)" % e) from None
    if txrc.read(out)[1] != files:   # (must read back)
        raise RecipeError("the text bank does not read back")
    return out


def _text_bank(game, p):
    try:
        _key, files = txrc.read(game) if game is not None else (None, None)
    except (ValueError, struct.error) as e:
        raise RecipeError("the game's text (%s) can't be read (%s)" % (p["lang"], e)) from None
    if files is None:
        raise RecipeError("the game's text for %s is missing" % p["lang"])
    groups = [[] for _ in range(p["groups"])]
    for g, src in p["strings"]:
        if "text" in src:
            groups[g].append(src["text"])
            continue
        cg, ci = src["game"]
        try:
            groups[g].append(files[0][cg][ci])
        except IndexError:
            raise RecipeError("the game's %s text has no string %d in group %d" % (p["lang"], ci, cg)) from None
    return txrc.write([groups])


def _def_field(data, p):
    at = p["header"] + p["record"] * p["size"] + p["offset"]
    n = TYPES[p["type"]][1]
    if data is None or at + n > len(data):
        raise RecipeError("the file has no record %d" % p["record"])
    if _get(data, at, p["type"]) != p["expect"]:
        raise RecipeError("record %d +0x%X is 0x%X, the recipe expects 0x%X (another version of the file?)" % (
            p["record"], p["offset"], _get(data, at, p["type"]), p["expect"]))
    out = bytearray(data)
    struct.pack_into(TYPES[p["type"]][0], out, at, p["value"])
    return bytes(out)


ENEMY_ROW = 96
ENEMY_SLOTS = ((0x1C, 0x46), (0x20, 0x48))   # (item, rate) of drop slots A and B
ENEMY_FREE = (0, 0xFFFFFFFF)


def _enemy_drops(data, p):
    if data is None or len(data) < 12 or data[:4] != b"ENEM":
        raise RecipeError("not an enemy table (ENEM)")
    version, count = struct.unpack_from(">II", data, 4)
    if version != 1 or len(data) != 12 + ENEMY_ROW * count:
        raise RecipeError("the enemy table is not version 1 with %d-byte rows (another version of the file?)" % ENEMY_ROW)
    out = bytearray(data)
    names = [bytes(out[12 + ENEMY_ROW * k + 0x50:12 + ENEMY_ROW * k + 0x60]).split(b"\0")[0].decode("latin-1")
             for k in range(count)]
    for enemy, item, rate in p["drops"]:
        rows = [k for k, n in enumerate(names) if n == enemy]
        if not rows:
            raise RecipeError("the enemy table has no %s" % enemy)
        for k in rows:
            at = 12 + ENEMY_ROW * k
            items = [struct.unpack_from(">I", out, at + o)[0] for o, _r in ENEMY_SLOTS]
            slot = next((s for s in (0, 1) if items[s] == item), None)   # (the same table again: only the rate)
            if slot is None:
                slot = next((s for s in (0, 1) if items[s] in ENEMY_FREE), None)
            if slot is None:
                raise RecipeError("%s already drops two other items (0x%X, 0x%X)" % (enemy, items[0], items[1]))
            struct.pack_into(">I", out, at + ENEMY_SLOTS[slot][0], item)
            struct.pack_into(">H", out, at + ENEMY_SLOTS[slot][1], rate)
    return bytes(out)
