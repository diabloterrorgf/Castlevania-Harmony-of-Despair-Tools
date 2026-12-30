"""OpenHoD's character declarations: what the Mod Loader writes so the fork's identity registry knows which character
each def file is (docs/research/OPENHOD_UUID_CONTENT.md §2.3, §4a.3, §4a.6; fork src/hod/ids/registry.cpp ReadList).

An installed package carries `openhod_ids.json` at its root (beside mod.json):

    {"version": 1, "package": {"uuid": "...", "name": "..."},
     "characters": [{"def": "data/player/player_test13.def", "uuid": "...", "name": "...", "hidden": false,
                     "equips": {"like": "<official character uuid>", "items": ["<item uuid>", ...],
                                "kinds": ["weapon", ...]}}],
     "items": [{"id": 252, "uuid": "...", "name": "host weapon"}]}

`items` (T-recomp-fork-uuid-char-seatless T-9): the item ids of the package's host weapon table (host_items) with the
uuid each has (identity.host_item); the fork's registry takes them as those items' UUIDs, and the package's character
lists them in its equips.items, so it may equip its own weapon without the row's seat bit.

`def` is the def file's path **as installed** (the seat's name, until the player modules are named by UUID:
T-recomp-fork-uuid-char-modules); the fork matches a record to a declaration by that path. `equips` is optional (a
character with none declares nothing and the fork decides; with `equips`, an item is allowed by `like`'s bit, a
listed item or a listed kind): charseats.parse_equips. `hidden` is true for a character the select list never shows.

Nothing here runs on the HoD-proxy route: the Mod Loader adds the file only for an OpenHoD build whose stamp lists
the "ids" feature (older builds never read it).
"""
import json
import os

from . import identity

FILE = "openhod_ids.json"
FEATURE = "ids"   # (openhod.json "features": the build reads the file; src/hod/host.h kFeatures)
VERSION = 1


def decl(c, def_path, extra=None, items=()):
    """One character's declaration: c is a manifest "characters" entry as hodmod parses it (uuid, name, hidden and
    equips when given), def_path the def file's installed path. extra: a seatless character's own keys on an
    OpenHoD build with "char-modules" (charmodules.decl_extra: its def path by tag, "module", "tag", "host_values");
    its "def" replaces def_path. items: item uuids the character may equip besides its equips' own (its host weapon
    rows: host_items), added to equips.items when it declares equips (without equips the fork keeps the game's own
    mask test, which a list alone would narrow to these items)."""
    out = {"def": def_path, "uuid": identity.parse(c["uuid"]), "name": c.get("name") or "",
           "hidden": bool(c.get("hidden", False))}
    if c.get("equips") is not None:
        out["equips"] = c["equips"]
    if c.get("weapon_sprites") is not None:   # (OPENHOD_CHAR_MODULES.md §6: its weapons draw with like's sprite slot)
        out["weapon_sprites"] = c["weapon_sprites"]
    if extra:   # (OPENHOD_CHAR_MODULES.md T-6)
        out.update(extra)
    if items and out.get("equips") is not None:
        eq = dict(out["equips"])
        eq["items"] = sorted({identity.parse(x) for x in list(eq.get("items") or []) + list(items)})
        out["equips"] = eq
    return out


HOST_ITEM_BASE = 0x33   # (a weapon's item id = 0x33 + its weapon index: itemslots' weapon kind base)


def host_items(spec, character_uuid):
    """[{"id", "uuid", "name"}] of the items of the package's host weapon table (a table-row `from: {"host": ...}`,
    recipes._host_table_row: its weapon at index "first", then "utility" rows): each item's id and the uuid
    identity.host_item gives it (k = 0 the weapon, 1.. the utility rows), for character_uuid, the package's one host
    character (T-recomp-fork-uuid-char-seatless T-9: the row's mask is a seat bit, which a seatless character has
    not, so the character lists these in its equips.items). [] when the package has no such table."""
    out = []
    for r in (spec.get("make") or {}).values():
        p = r.get("params") if isinstance(r, dict) and r.get("kind") == "table-row" else None
        # (parsed, as the Mod Loader's packages are: recipes._host_table_row puts "host" beside the plain recipe; the
        #  manifest's own form has it in "from")
        if not isinstance(p, dict) or not (p.get("host") or (isinstance(p.get("from"), dict) and "host" in p["from"])):
            continue
        first, n = p.get("first"), p.get("utility", 0)
        if isinstance(first, bool) or not isinstance(first, int) or isinstance(n, bool) or not isinstance(n, int):
            continue
        for k in range(n + 1):
            out.append({"id": HOST_ITEM_BASE + first + k, "uuid": identity.host_item(character_uuid, k),
                        "name": "host weapon" if k == 0 else "host utility %d" % k})
    return out


def installed_defs(spec_before, spec_after):
    """{def path in the manifest: its path in the installed package}: the package's def-clone recipes before and after
    this start's re-seating (modpackage.reseat keeps the order of the make table, one entry for one)."""
    a = [k for k, r in spec_before["make"].items()]
    b = [k for k, r in spec_after["make"].items()]
    return dict(zip(a, b)) if len(a) == len(b) else {k: k for k in a}


def package_ids(spec, characters, spec_before=None, extra=None):
    """The package's openhod_ids.json as bytes, or None when it has no character to declare. spec: the package as
    installed (after reseat); spec_before: as the manifest has it (the same spec when nothing was moved); characters:
    the mod's manifest "characters" entries (hodmod parse: package, def, uuid, name, ...). extra: {character uuid:
    decl's extra} for seatless characters (OpenHoD "char-modules": charmodules.decl_extra)."""
    where = installed_defs(spec_before or spec, spec)
    mine = [c for c in characters or [] if c.get("package") == spec["id"] and c.get("def") in where]
    if not mine:
        return None
    doc = {"version": VERSION}
    if spec.get("uuid"):
        doc["package"] = {"uuid": identity.parse(spec["uuid"]), "name": spec.get("title") or ""}
    ex = {identity.parse(k): v for k, v in (extra or {}).items()}
    # (its host weapon rows' items, T-9: for the package's one character; a package with two has no owner to give)
    owned = host_items(spec, mine[0]["uuid"]) if len(mine) == 1 else []
    if owned:
        doc["items"] = owned
    doc["characters"] = [decl(c, where[c["def"]], ex.get(identity.parse(c["uuid"])), [i["uuid"] for i in owned])
                         for c in sorted(mine, key=lambda c: where[c["def"]])]
    return (json.dumps(doc, indent=1, ensure_ascii=False) + "\n").encode("utf-8")


def add_ids(files, spec, characters, spec_before=None, extra=None):
    """files (a package's assembled files: {path: bytes}) with its openhod_ids.json added when it declares characters
    (the same dict, changed in place, and returned). extra: as package_ids'."""
    b = package_ids(spec, characters, spec_before, extra)
    if b is not None:
        files[FILE] = b
    return files


# ------------------------------------------------------------------ the select list's order (a Mod Loader setting)
ORDER_FILE = "characters.json"   # (<exe folder>\hodmods\: {"version": 1, "order": [character uuid, ...]}; §4a.3 Character Select)
MAX_ORDER = 4096


def clean_order(v):
    """The player's character order as a list of canonical uuids, from a list of uuid texts: anything that isn't a
    UUID, and a repeat, left out (the first stands). Not a list: []. Never raises."""
    out, seen = [], set()
    for x in v if isinstance(v, list) else []:
        try:
            u = identity.parse(x)
        except (identity.IdentityError, TypeError, AttributeError):
            continue
        if u not in seen and len(out) < MAX_ORDER:
            seen.add(u)
            out.append(u)
    return out


def order_path_for(exe):
    """<exe folder>\\hodmods\\characters.json."""
    from . import forkidentity
    return os.path.join(os.path.dirname(os.path.abspath(exe)), forkidentity.FOLDER, ORDER_FILE)


def write_order(exe, order):
    """Writes <exe folder>\\hodmods\\characters.json (UTF-8, LF) when its text changed -> True when written. The
    character select lists the characters of `order` first, in that order, then the others as the game's own order
    (official first, then the mods' by name). An empty order removes the file (a build never reads another start's).
    Raises OSError."""
    p = order_path_for(exe)
    order = clean_order(order)
    if not order:
        try:
            os.remove(p)
            return True
        except FileNotFoundError:
            return False
    want = json.dumps({"version": VERSION, "order": order}, indent=1) + "\n"
    try:
        with open(p, encoding="utf-8", newline="") as f:
            if f.read() == want:
                return False
    except (OSError, ValueError):
        pass
    os.makedirs(os.path.dirname(p), exist_ok=True)
    tmp = p + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        f.write(want)
    os.replace(tmp, p)
    return True
