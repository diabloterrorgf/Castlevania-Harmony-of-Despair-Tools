"""Seatless characters on OpenHoD: player modules, banks, def and body art named by the character's UUID tag
(docs/research/OPENHOD_CHAR_MODULES.md §3-§5, tools list T-1..T-11; row T-recomp-fork-uuid-char-seatless).

Only for an OpenHoD build whose stamp (openhod.json "features") lists FEATURE ("char-modules"; its marks carry
MARK). Without it every tool keeps the seat route (hodlib/charseats.py, playermodule seats 12-15) exactly as before:
nothing here is used on the HoD-proxy (the older PC build) route.

Every name below matches the fork (worktree recomps/hodfork/HarmonyRecomp-cmods, branch uuid-char-modules):
  - the tag: the first 8 hex digits of the UUID, upper case       src/hod/chars/modules.cpp Tag
  - body    data/opd/player/c/p_c<TAG>.opd                         NamesOf().body
  - banks   data/sound/VX_C<TAG>, data/sound/VXJ_C<TAG> (.xsb/.xwb)  NamesOf().bank_en / bank_ja (the fork's
            guest text is "\\data\\sound\\VX_C<TAG>"; the package's files sit at data/sound/)
  - cues    VX_C<TAG> + the template cue from its second '_' on   CueOf
  - images  data/player/dllh<template>.dll (one per template, shared by every character on it) and
            data/player/dllc<TAG>.dll (a character's own module)  src/hod/modules.cpp PlayerImage
  - modules.txt  module <guest>|<pe>|modules\\harmonyrecomp_<pe>|0x<player slot base>   (the slot field is required
            and must be one of the 11 player slot bases: src/hod/slots.cpp kPlayer)
  - openhod_ids.json characters[] "module": {"template": name} or {"own": guest, "base": "0x..", "id_rva": "0x.."},
            "host_values": {name: number}                         src/hod/ids/registry.cpp ReadModule
The def (data/player/player_c<TAG>.def), its +0x6C module name (H<template> / C<TAG>), its +0x7C model folder
(c/p_c<TAG>) and the menu art folder (data/menu/chara/<uuid32>/) are the doc's (§4, T-2): the fork reads the def by
the declared path and has no menu art reader yet.
"""
import json
import os
import re
import struct

from . import identity, modulelib

FEATURE = "char-modules"                 # (openhod.json "features": src/hod/chars kFeatures)
ART_NAMES = "char-art-names"             # (the build finds menu pictures by the tag: names short_art)
MARK = "hodplayermodule dllh-dllc"       # (the fork's modules.h kMarks: it reads dllh/dllc lines with a player slot)
TEMPLATES = ("alucard", "axearmor", "charlotte", "fuma", "jonathan", "julius",
             "maria", "richter", "shanoa", "simon", "soma", "yoko")   # (modules.h kTemplates; registry.cpp ReadModule)

# The 11 player slots (src/hod/slots.cpp kPlayer): (base, size). P0 and P10 are small.
PLAYER_SLOTS = ((0x836C0000, 0x140000),
                (0x85700000, 0x200000), (0x85900000, 0x200000), (0x85B00000, 0x200000), (0x85D00000, 0x200000),
                (0x89380000, 0x200000), (0x89580000, 0x200000), (0x89780000, 0x200000), (0x89980000, 0x200000),
                (0x89B80000, 0x200000),
                (0x89D80000, 0x180000))
FULL = 0x200000
# The "base" of an image that runs at any address: OpenHoD takes free memory for it at each load, as for an enemy module
# (hodlib/relocmodule.py), so any number of images can be on. Its file is stored at ANY_STORED, whatever its template is
# (a detail of the file); ANY_OTHER is where the build makes it once more to find the places that move.
ANY = "any"
ANY_MARK = "hodplayermodule any"         # (the fork's modules.h kMarks: it reads dllh/dllc lines that say "any")
ANY_STORED, ANY_OTHER = 0x85700000, 0x85900000
# The order bases are handed out in: the full slots first, then the small ones (an image of unknown size never goes
# in a small slot).
_ORDER = tuple(range(1, 10)) + (10, 0)

# The Mod Loader runs a start seatless only when this is true as well as the install's stamp listing FEATURE (on since
# 2026-12-14: the template images are built, T-3, 17270b7e). Tests switch it off to check the seat route.
TOOLS_READY = True

LEGACY_SEATS = "legacy_seats.json"       # (<exe folder>\hodmods\: the last seat map, for F3's rows adoption; T-1)
VERSION = 1


class CharModuleError(ValueError):
    pass


# ------------------------------------------------------------------ names (T-2)
def tag(u):
    """The character's tag: the first 8 hex digits of its UUID, upper case ("1A2B3C4D")."""
    return identity.parse(u).replace("-", "")[:8].upper()


def template_guest(template):
    _template(template)
    return "data/player/dllh%s.dll" % template


def own_guest(u):
    return "data/player/dllc%s.dll" % tag(u)


def placed_name(guest):
    """The module image's file name in the package, spelled as the game's DLC loop needs it: 8245BFA8 makes a
    package's player record for the first data/player/ .dll whose path holds the def's module name (+0x6C), compared
    with its case, and loads the character's module from that path (B-fork-seatless-standin). The def says H<template>
    (C<TAG> for an own module), so "dllhsimon.dll" never matches: "dllHsimon.dll". modules.txt and the fork's and the
    runtime's lookups go by the lower-case guest path and ignore the case."""
    pe = guest.rpartition("/")[2]
    if not re.fullmatch(r"dll[hc][0-9A-Za-z]+\.dll", pe):
        raise CharModuleError("%r is not a player module image path" % guest)
    return "dll" + pe[3].upper() + pe[4:]


def names(u, template=None, short_art=False):
    """Every file name a seatless character's package carries ({...}): def, def_module (+0x6C), model (+0x7C), body,
    body_folder (its pages and palette), bank_en / bank_ja (without .xsb/.xwb), cue_prefix, menu_art (what goes before
    <kind>.dds in its menu pictures' paths: short_art, for a build that lists ART_NAMES, fits every slot of the game's
    record; the other form is all an older build finds), and guest (its module image: the template's shared one, or its
    own when template is None)."""
    t = tag(u)
    if template is not None:
        _template(template)
    return {"tag": t,
            "def": "data/player/player_c%s.def" % t,
            "def_module": ("H" + template) if template else "C" + t,
            "model": "c/p_c%s" % t,
            "body": "data/opd/player/c/p_c%s.opd" % t,
            "body_folder": "data/opd/player/c/",
            "bank_en": "data/sound/VX_C%s" % t,
            "bank_ja": "data/sound/VXJ_C%s" % t,
            "cue_prefix": "VX_C%s" % t,
            "menu_art": "data/menu/chara/c%s_" % t if short_art else "data/menu/chara/%s/" % identity.compact(u),
            "guest": template_guest(template) if template else own_guest(u)}


def cue_of(u, template_cue):
    """A template cue name as the character's (the fork's CueOf): its prefix up to the second '_' replaced by
    VX_C<TAG> ("VX_CIM_DAM" -> "VX_C1A2B3C4D_DAM"); a name with fewer than two '_' gets the prefix + "_" before it."""
    p = "VX_C" + tag(u)
    first = template_cue.find("_")
    second = -1 if first < 0 else template_cue.find("_", first + 1)
    return p + "_" + template_cue if second < 0 else p + template_cue[second:]


def seat_pattern_value(pattern, u, template=None):
    """A character host template's per-seat value (its "{seat}" patterns: def rows, string patches) as a seatless
    character's (§4, T-2), in the pattern's own form (slashes, extension):
      "Test{seat}" -> H<template> (C<TAG> for an own module), "chost{seat}/p_ch{seat}" / "ch{seat}/p_ch{seat}" ->
      c/p_c<TAG>, data/opd/player/(c)h{seat}/p_ch{seat}.opd -> data/opd/player/c/p_c<TAG>.opd,
      ...VX_CH{seat} / ...VXJ_CH{seat} -> ...VX_C<TAG> / ...VXJ_C<TAG>, "VX_C{seat}_" -> VX_C<TAG>_ and
      "VX_CH{seat}_<cue>" -> VX_C<TAG>_<cue> (the fork's CueOf).
    CharModuleError for a pattern of another shape (a template the fork's names don't cover yet)."""
    n = names(u, template)
    if pattern == "Test{seat}":
        return n["def_module"]
    if pattern in ("chost{seat}/p_ch{seat}", "ch{seat}/p_ch{seat}"):
        return n["model"]
    if pattern in ("data/opd/player/chost{seat}/p_ch{seat}.opd", "data/opd/player/ch{seat}/p_ch{seat}.opd"):
        return n["body"]
    if pattern == "VX_C{seat}_":
        return n["cue_prefix"] + "_"
    for bank, new in (("VX_CH{seat}", "VX_C"), ("VXJ_CH{seat}", "VXJ_C")):   # (a bank: in data/sound, any slashes)
        head, sep, rest = pattern.rpartition(bank)
        if sep and head.replace("\\", "/").strip("/") == "data/sound" and "{seat}" not in rest:
            return head + new + n["tag"] + rest
    if pattern.startswith("VX_CH{seat}_"):
        return cue_of(u, pattern.replace("{seat}", ""))
    raise CharModuleError("per-seat value %r has no seatless name (OPENHOD_CHAR_MODULES.md §4)" % pattern)


def tag_clashes(uuids):
    """[uuid] of the characters whose tag an earlier one (in the order given) already has: the second is refused
    (§4: the fork's TagClashes refuses it too, so it can't overwrite the first one's banks)."""
    first, out = {}, []
    for u in uuids:
        u = identity.parse(u)
        w = first.setdefault(tag(u), u)
        if w != u and u not in out:
            out.append(u)
    return out


def _template(t):
    if t not in TEMPLATES:
        raise CharModuleError("%r is not one of the 12 template names (%s)" % (t, ", ".join(TEMPLATES)))
    return t


# ------------------------------------------------------------------ images and player slots (T-3, T-4, T-5; U-2 (b))
def image_key(template=None, u=None):
    """The image's key, the fork's slot owner name: "tmpl:<name>" or "own:<TAG>"."""
    return "tmpl:" + _template(template) if template else "own:" + tag(u)


def images_of(characters):
    """The module images the enabled characters need: {key: {"key", "guest", "template" or None, "uuid" (own only),
    "characters": [uuid, ...]}}. characters: [{"uuid", "template"} or {"uuid", "own": True}]. Two characters on one
    template give one image (T-5)."""
    out = {}
    for c in characters:
        u = identity.parse(c["uuid"])
        t = c.get("template")
        if t and c.get("own"):
            raise CharModuleError("character %s: a template or its own module, not both" % identity.short(u))
        if not t and not c.get("own"):
            raise CharModuleError("character %s: no template and no own module" % identity.short(u))
        k = image_key(t, u)
        im = out.setdefault(k, {"key": k, "guest": template_guest(t) if t else own_guest(u), "template": t or None,
                                "uuid": None if t else u, "characters": []})
        if not t and im["uuid"] != u:
            raise CharModuleError("characters %s and %s share the tag %s" % (
                identity.short(im["uuid"]), identity.short(u), tag(u)))
        if u not in im["characters"]:
            im["characters"].append(u)
    return out


def assign_bases(keys, sizes=None):
    """{image key: player slot base}, by sorted key (the same set gives the same bases on every PC). Distinct while
    there are slots that fit; past that, bases repeat (U-2 (b), decided 2026-12-13: only a party that loads two
    same-base images is refused, by the fork at the pick). Only for an OpenHoD without ANY_MARK. sizes: {key: image bytes incl. its call table}; a key with
    no size only goes in a full (2 MB) slot. An image larger than 2 MB raises CharModuleError."""
    sizes = sizes or {}
    use = {i: 0 for i in range(len(PLAYER_SLOTS))}
    out = {}
    for k in sorted(set(keys)):
        n = sizes.get(k)
        if n is not None and n > FULL:
            raise CharModuleError("module image %s is 0x%X bytes: a player slot holds at most 0x%X" % (k, n, FULL))
        fits = [i for i in _ORDER if PLAYER_SLOTS[i][1] >= (FULL if n is None else n)]
        i = min(fits, key=lambda j: (use[j], _ORDER.index(j)))
        use[i] += 1
        out[k] = PLAYER_SLOTS[i][0]
    return out


TEMPLATE_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "charhost", "templates")
TABLE_PAGE = 0x10000      # (playermodule: the call table right after the image, (code + thunk reserve) x 2, 64 KB pages)
THUNK_RESERVE = 0x10000


def template_size(template):
    """The room a template image takes in its player slot (image + call table to its 64 KB-rounded end, the way
    playermodule.placement counts it), from the template's module facts (image_size, code_size = its .text); None when
    they can't be read (assign_bases then gives it a full slot)."""
    try:
        with open(os.path.join(TEMPLATE_DIR, "%s.json" % _template(template)), encoding="utf-8") as f:
            m = json.load(f)["module"]
        size, code = int(str(m["image_size"]), 0), int(str(m["code_size"]), 0)
    except (OSError, ValueError, KeyError, TypeError, CharModuleError):
        return None
    end = size + (code + THUNK_RESERVE) * 2
    return -(-end // TABLE_PAGE) * TABLE_PAGE


def image_sizes(images):
    """{image key: its room} of images_of's template images whose size is known (own modules: unknown, full slots)."""
    out = {}
    for k, im in images.items():
        n = template_size(im["template"]) if im.get("template") else None
        if n is not None:
            out[k] = n
    return out


def shared_bases(bases):
    """[(base, [key, ...])] of the bases two or more images were given (the U-2 (b) notice's text)."""
    by = {}
    for k, b in sorted(bases.items()):
        if b != ANY:
            by.setdefault(b, []).append(k)
    return [(b, ks) for b, ks in sorted(by.items()) if len(ks) > 1]


def modules_line(guest, base):
    """The hodmods\\modules.txt line of a player module image (the fork's modules.cpp: the guest path lower case,
    the PE name its file name, the library modules\\harmonyrecomp_<pe>, the player slot base as 0x + 8 hex, or ANY)."""
    g = guest.lower()
    if not g.startswith("data/player/dll") or not g.endswith(".dll"):
        raise CharModuleError("%r is not a player module image path" % guest)
    if base != ANY and base not in [b for b, _ in PLAYER_SLOTS]:
        raise CharModuleError("%s is not one of the 11 player slot bases" % (
            "0x%X" % base if isinstance(base, int) else repr(base)))
    pe = g.rpartition("/")[2]
    if g.startswith("data/player/dllc"):   # (the tag's hex in upper case, as the fork's names give it)
        pe = "dllc" + pe[4:-4].upper() + ".dll"
        g = "data/player/" + pe
    return "module %s|%s|%s|%s" % (g, pe, modulelib.list_path(modulelib.module_file(pe[:-4])), ANY if base == ANY else "0x%08X" % base)


def modules_lines(images, bases):
    """The modules.txt lines of the images in use: one per image, however many characters use it (T-5)."""
    return [modules_line(images[k]["guest"], bases[k]) for k in sorted(images)]


# ------------------------------------------------------------------ declarations (T-6) and behaviour lines (T-7)
def module_decl(template=None, u=None, base=None, id_rva=None):
    """A characters[] entry's "module" (registry.cpp ReadModule): {"template": name} or {"own": guest, "base",
    "id_rva"} (hex texts)."""
    if template:
        return {"template": _template(template)}
    if base is None or id_rva is None:
        raise CharModuleError("an own module needs its player slot base and its id function's rva")
    return {"own": own_guest(u), "base": "0x%08X" % base, "id_rva": "0x%X" % id_rva}


def host_values_decl(v):
    """A characters[] entry's "host_values": {name: number} (E-3: "weapon_index" for Shanoa/Fuma, "whip_sprite" for
    Julius); None when empty. Keys sorted (the same declaration gives the same bytes)."""
    if not v:
        return None
    out = {}
    for k in sorted(v):
        n = v[k]
        if not isinstance(k, str) or not k or isinstance(n, bool) or not isinstance(n, int) or not 0 <= n <= 0xFFFFFFFF:
            raise CharModuleError("host_values %r: a name and a number 0..0xFFFFFFFF" % (k,))
        out[k] = n
    return out


def decl_extra(u, template=None, base=None, id_rva=None, host_values=None):
    """What a seatless character's openhod_ids.json entry adds (T-6): {"def": its def path, "module", "tag",
    "host_values" when given}. The fork reads "module" and "host_values" and builds the tag itself; "tag" is written
    for people and the checks (the doc's T-6)."""
    out = {"def": names(u, template)["def"], "module": module_decl(template, u, base, id_rva), "tag": tag(u)}
    hv = host_values_decl(host_values)
    if hv:
        out["host_values"] = hv
    return out


HOST_VALUE_NAMES = {"package_weapon_index": "weapon_index", "package_weapon_art": "whip_sprite"}   # (charhost
# template.host_values -> the declaration's host_values names, E-3)


def host_values_from_files(template, files):
    """A seatless character's declaration "host_values" (E-3) from its package's assembled files ({path: bytes}): the
    template's per-character values the fork's ports answer (Shanoa's / Fuma's weapon_index: the first index of the
    package's one weapon table data/item/weaponset_dlcNN.dat; Julius's whip_sprite: the sprite id in the template
    character's own slot of that table's first row). {} when the template has none or the table can't be read."""
    import re
    import struct
    try:
        with open(os.path.join(TEMPLATE_DIR, "%s.json" % _template(template)), encoding="utf-8") as f:
            t = json.load(f)
    except (OSError, ValueError):
        return {}
    kinds = {p.get("value") for p in t.get("patches") or [] if p.get("kind") == "imm16"}
    art = any(p.get("kind") == "weapon_art" for p in t.get("patches") or [])
    if "package_weapon_index" not in kinds and not art:
        return {}
    tables = [k for k in files if re.fullmatch(r"data/item/weaponset_dlc(?:[0-9]{2}|[1-9][0-9]{2,8})\.dat", k, re.I)]
    data = files[tables[0]] if len(tables) == 1 else b""
    if len(data) < 16 + 150 or data[:4] != b"WEPN" or struct.unpack_from(">I", data, 8)[0] < 1:
        return {}
    out = {}
    if "package_weapon_index" in kinds:
        out["weapon_index"] = struct.unpack_from(">I", data, 12)[0]
    cid = t["module"].get("character_id")
    if art and isinstance(cid, int) and 1 <= cid <= 16:
        word = struct.unpack_from(">I", data, 16 + 0x54 + 4 * (cid - 1))[0]
        ids = [(word >> s) & 0xFF for s in (0, 8, 16, 24) if (word >> s) & 0xFF != 0xFF]
        if ids:
            out["whip_sprite"] = ids[0]
    return out


def equips_with_items(equips, items):
    """A character's declaration "equips" with `items` (item uuids, T-8) added to its "items" (sorted, once); equips
    None: {"items": [...]}. Unchanged when there are none."""
    if not items:
        return equips
    out = dict(equips or {})
    out["items"] = sorted({identity.parse(x) for x in list(out.get("items") or []) + list(items)})
    return out


def behaviour_line(name, u, template):
    """A behaviour index line: "character <name> <uuid> <template>" (T-7)."""
    return "character %s %s %s" % (name, identity.parse(u), _template(template))


# ------------------------------------------------------------------ references (T-8)
def resolve_ref(as_, u, bases_by_uuid, plus=0, what="reference"):
    """The number a character reference {"as": ...} stands for on OpenHoD -> (value, bit_uuid):
      - "base": the player slot base of the character's image (+ plus); refused when the image runs at any address (ANY:
        there is no number before the game loads it);
      - "bit": 0, and the character's uuid as bit_uuid: the caller puts the item into that character's
        equips.items (no seat bit exists);
      - "id" / "index": refused (run ids are runtime: a mod asks the game API by UUID).
    CharModuleError for a refused one (a notice, never a silent drop)."""
    u = identity.parse(u)
    if as_ in ("id", "index"):
        raise CharModuleError("%s: \"as\": %r names a seat number, which OpenHoD characters don't have (run ids are "
                              "given at run time: ask the game API by the character's UUID)" % (what, as_))
    if as_ == "bit":
        return 0, u
    if as_ == "base":
        if u not in bases_by_uuid:
            raise CharModuleError("%s: character %s has no module image this start" % (what, identity.short(u)))
        if bases_by_uuid[u] == ANY:
            raise CharModuleError("%s: \"as\": \"base\" names the address of character %s's module, and OpenHoD picks "
                                  "that each time the module loads" % (what, identity.short(u)))
        return bases_by_uuid[u] + (plus or 0), None
    raise CharModuleError("%s: as is id, bit, index or base" % what)


def bases_by_uuid(images, bases):
    """{character uuid: its image's player slot base, or ANY}."""
    return {u: bases[k] for k, im in images.items() for u in im["characters"]}


def seat_edit_refs(o):
    """The character references a table-bits overlay takes seat numbers from ("set" as bit, "copy" index as bit or
    index), [] for any other overlay. A seatless character has no seat, so on such a start the whole overlay is left
    out (B-fork-seatless-bit-overlay): what it may equip is its "equips" (T-8), its weapon art "weapon_sprites"."""
    p = o.get("raw_params")
    if (o.get("build") or {}).get("kind") != "table-bits" or not isinstance(p, dict):
        return []
    copy = p.get("copy")
    return [v for v in (p.get("set"), copy.get("index") if isinstance(copy, dict) else None)
            if isinstance(v, dict) and isinstance(v.get("character"), str) and v.get("as") in ("bit", "index")]


def seat_edit_items(o, read):
    """[official item uuid] of the game's items a table-bits overlay on an item table's mask opens to its character: the
    rows with a bit of "test", less "skip". None when that can't be told (no item table, another field than the mask, the
    file isn't here, or not the number of rows the mod expects). read(target): the game's own file, or None."""
    from . import itemslots   # (itemslots imports charseats, which this module's callers import first)
    p = o.get("raw_params") or o["build"].get("params") or {}
    kind = itemslots._source_kind(o["target"])
    if kind is None or kind.mask is None or p.get("offset") != kind.mask or p.get("type") != "u32":
        return None
    b = read(o["target"])
    if b is None or len(b) < 16:
        return None
    count, first = struct.unpack_from(">II", b, 8)
    if p.get("size") != kind.size or len(b) < 16 + count * kind.size:
        return None
    skip = set(p.get("skip") or ())
    rows = [k for k in range(count) if k not in skip and
            struct.unpack_from(">I", b, 16 + k * kind.size + kind.mask)[0] & p["test"]]
    if len(rows) != p.get("expect_rows", len(rows)):
        return None
    return [identity.official("item", itemslots.value(kind.name, first + k, "id")) for k in rows]


def seat_edit_covered(o, characters, read=None):
    """True when seatless "equips" already gives what overlay o (seat_edit_refs) adds: each character it names is one
    of `characters` (the mod's own entries) whose equips.like is the official character whose bit the overlay tests, or
    whose equips.items / kinds hold every item it opens (read(target): the game's own file, seat_edit_items)."""
    from . import itemslots
    test = o["raw_params"].get("test")
    own = {c["uuid"]: c for c in characters or []}
    for ref in seat_edit_refs(o):
        c = own.get(identity.parse(ref["character"])) or {}
        equips = c.get("equips") or {}
        like = equips.get("like")
        if like and any(identity.official("character", n) == like and test == 1 << (n - 1) for n in range(1, 17)):
            continue
        kind = itemslots._source_kind(o.get("target") or "")
        if kind is not None and kind.name in (equips.get("kinds") or ()):
            continue
        opened = seat_edit_items(o, read) if read is not None and equips.get("items") else None
        if opened is None or not set(opened) <= set(equips["items"]):
            return False
    return True


# ------------------------------------------------------------------ which characters are on (T-1)
def enable(wanted):
    """The seatless counterpart of charseats.assign (T-1): every mod's characters are on, with no seat, no 4-seat
    limit and no per-mod limit; an entry's "seat" / "pin" keys are ignored. wanted: [(mod uuid, title, [character
    entry {"uuid", "name", ...}])], in any order. -> (owner {character uuid: mod uuid}, errors {mod uuid: reason}).
    A mod whose character's tag another, already-taken character has (mods taken in the order of their first
    character's UUID, as charseats) is refused whole as incompatible ("two characters share the name tag"), and so is
    a mod repeating a character another mod has."""
    order = sorted(wanted, key=lambda w: min((identity.parse(c["uuid"]) for c in w[2]), default=""))
    owner, errors, tags = {}, {}, {}
    for mod, title, chars in order:
        us = [identity.parse(c["uuid"]) for c in chars]
        why = None
        for c, u in zip(chars, us):
            label = (c.get("name") or "").strip() or identity.short(u)
            if u in owner:
                why = "its character %s is also another mod's" % label
            elif tags.get(tag(u), u) != u:
                why = ("two characters share the name tag %s: its character %s and an installed one (%s); one of "
                       "them must be turned off" % (tag(u), label, identity.short(tags[tag(u)])))
            if why:
                break
        if not why and len({tag(u) for u in us}) != len(set(us)):
            why = "two of its characters share one name tag"
        if why:
            errors[mod] = why
            continue
        for u in us:
            owner[u] = mod
            tags[tag(u)] = u
    return owner, errors


class SeatlessSeats:
    """A seatless start's stand-in for charseats.Seats (the scan's `seats`, hodmods.char_seats): at and bench empty
    (no seats), characters / owner / mod_ids / errors / notes / templates as Seats', and `seatless` True. Character
    references resolve by T-8 (resolve_ref): "base" the image's player slot base, "bit" 0 (the item goes through the
    character's equips: `bits` records (mod uuid, character uuid, what)), "id" / "index" refused."""
    seatless = True

    def __init__(self, anywhere=False):
        self.anywhere = anywhere   # (the game takes images that run at any address: every base is ANY)
        self.at, self.characters, self.owner, self.mod_ids = {}, {}, {}, {}
        self.errors, self.notes = {}, {}
        self.bench, self.templates = {}, {}
        self.images, self.bases, self.bits = {}, {}, []
        self.equip_items = {}   # ({character uuid: [item uuid]}: items whose "characters" name it, itemslots.seat_bits)

    def numbers(self):
        return {}

    def holder(self, seat):
        return None

    def place(self, sizes=None):
        """The images this start's characters need and their player slot bases (images_of, assign_bases)."""
        self.images = images_of([{"uuid": u, "template": self.templates[u]} if self.templates.get(u) else
                                 {"uuid": u, "own": True} for u in sorted(self.owner)])
        self.bases = dict.fromkeys(self.images, ANY) if self.anywhere else \
            assign_bases(self.images, image_sizes(self.images) if sizes is None else sizes)
        return self

    def base_of(self, u):
        return bases_by_uuid(self.images, self.bases).get(identity.parse(u))

    def info(self, u):
        u = identity.parse(u)
        return {"uuid": u, "seat": None, "template": self.templates.get(u), "base": self.base_of(u)}

    def resolve(self, v, mod_uuid, characters, what):
        from . import charseats

        def fn(ref):
            u, as_, plus, _t = charseats._ref_parts(ref, characters, what)
            if u not in self.owner:
                raise charseats.SeatError("%s: the character %s is not on this start" % (
                    what, charseats._ref_name(ref, u)))
            try:
                val, bit = resolve_ref(as_, u, bases_by_uuid(self.images, self.bases), plus, what)
            except CharModuleError as e:
                raise charseats.SeatError(str(e)) from None
            if bit is not None:
                self.bits.append((mod_uuid, bit, what))
            return val
        return charseats.walk(v, fn)


def seatless_seats(wanted, templates, anywhere=False):
    """SeatlessSeats for the mods that are on (enable's rule): wanted as enable's, templates {character uuid: its host
    template}. A character on no host (its own player module) has no seatless build yet (T-4): its mod is refused.
    anywhere: the game takes images that run at any address (enemyproxy.any_player_ok)."""
    s = SeatlessSeats(anywhere)
    ok = []
    for mod, title, chars in wanted:
        s.mod_ids[mod] = title
        bare = [c for c in chars if not templates.get(identity.parse(c["uuid"]))]
        if bare:
            s.errors[mod] = ("its character %s has its own player module, which these tools don't build for OpenHoD's "
                             "seatless characters yet" % ((bare[0].get("name") or "").strip() or
                                                          identity.short(bare[0]["uuid"])))
        else:
            ok.append((mod, title, chars))
    owner, errors = enable(ok)
    s.errors.update(errors)
    for mod, _t, chars in ok:
        for c in chars:
            u = identity.parse(c["uuid"])
            if owner.get(u) == mod:
                s.owner[u] = mod
                s.characters[u] = dict(c, uuid=u)
                s.templates[u] = templates[u]
    return s.place()


# ------------------------------------------------------------------ the old seat map (T-1)
def legacy_seats_path(exe):
    from . import forkidentity
    return os.path.join(os.path.dirname(os.path.abspath(exe)), forkidentity.FOLDER, LEGACY_SEATS)


def legacy_seats_from_catalog(path):
    """{uuid: seat} of identity.json "numbers"."character" (the last seated start's map), or {}."""
    try:
        with open(path, encoding="utf-8") as f:
            v = json.load(f)
    except (OSError, ValueError):
        return {}
    n = ((v or {}).get("numbers") or {}).get("character") if isinstance(v, dict) else None
    out = {}
    for k, s in (n or {}).items() if isinstance(n, dict) else ():
        if identity.is_uuid(k) and isinstance(s, int) and not isinstance(s, bool) and 12 <= s <= 15:
            out[identity.parse(k)] = s
    return out


def write_legacy_seats(exe, seats):
    """Writes <exe folder>\\hodmods\\legacy_seats.json ({"version": 1, "seats": {uuid: seat}}) once: an existing file
    is kept (the first seatless start's map is the one rows saved before it were filed under). -> True when written.
    Nothing is written for an empty map. Raises OSError."""
    p = legacy_seats_path(exe)
    if not seats or os.path.exists(p):
        return False
    text = json.dumps({"version": VERSION, "seats": {u: seats[u] for u in sorted(seats)}}, indent=1) + "\n"
    os.makedirs(os.path.dirname(p), exist_ok=True)
    tmp = p + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    os.replace(tmp, p)
    return True
