"""Does a player's save carry over when a mod is replaced by another version of it (a format 1 mod by its format 2 one)?

A save keeps a mod's things by UUID: its items (owned, worn, mastered), its characters (records, equipment) and its enemies
(kills), and hod.store keeps what the mod remembers by the mod's UUID. So the new version must have every UUID of the old one,
for the same kind of thing. A lost or changed one is progress a player loses.

  old = read(path)                a .hodmod or a mod folder, format 1 or 2 -> Identity
  differences(old, new)           [text]: what a save would lose, [] when it carries over
  notes(old, new)                 [text]: what a player may see that is no loss (a new item, a warning)

A format 1 mod says only some of its UUIDs; the rest are made as OpenHoD's tools make them for a running format 1 mod: the
weapons of a host character's own table (forkchars.host_items), a legacy pin its own table fills (itemslots.pins), and its
enemies (levelrefs.enemy_uuid). Who may wear an item of the mod is read as `hodtools modernize` reads it.

  .venv/Scripts/python.exe -I tools/hodlib/modswap.py OLD NEW [OLD NEW ...]      (exit code 1: something would be lost)
"""
import argparse
import dataclasses
import os
import sys

if not __package__:
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from hodlib import forkchars, hodmod, hodmod2, identity, itemslots, levelrefs, modernize  # noqa: E402


NO_WEARS = "who may wear its items is not known"


class SwapError(ValueError):
    pass


@dataclasses.dataclass
class Identity:
    """What saves know of one version of a mod."""
    uuid: str
    id: str                 # (the Mod Loader keeps a mod's place and whether it is on by its id)
    version: int
    fmt: int                # (1 or 2)
    items: dict             # ({uuid: (kind, id)})
    characters: dict        # ({uuid: id or name})
    enemies: dict           # ({uuid: id or module name})
    wears: set              # ({(character uuid or "game:..." name, item uuid)}: who may wear the mod's own items)
    scripts: bool = False
    layouts: dict = dataclasses.field(default_factory=dict)    # ({character uuid or name: (skill sets, {slot group: slots})})
    looks: dict = dataclasses.field(default_factory=dict)      # ({look uuid: id})
    problems: list = dataclasses.field(default_factory=list)   # (why the Mod Loader would refuse the manifest now)


def _pins(p):
    """{pin uuid: (kind, "pin <n>")} of the legacy pins of this mod that its own tables fill (itemslots.PINS): a row it appends
    to that kind's base table. A pin no table of the mod fills is no item any more (a compiled mod's old weapon)."""
    out, own = {}, {it["uuid"]: (it["kind"], it["tested_index"]) for it in p.get("item_slots") or []}
    for kind, by in itemslots.PINS.items():
        target = itemslots.table_target(kind, itemslots.BASE)
        if not any(o.get("target") == target for o in p.get("overlays") or []):
            continue
        for index, mod in by.items():
            if mod == p["uuid"] and (kind, index) not in own.values():
                out[itemslots.pin_uuid(mod, kind, index)] = (kind, "pin %d" % index)
    return out


def _layout(v):
    """(skill sets, {group name: slots}) of a character's layout: saves keep a set by its place, a group's items by its name."""
    return v.get("sets") or 1, {str(g.get("name")): g.get("slots") or 1 for g in v.get("groups") or [] if isinstance(g, dict)}


def _wears(manifest):
    """{(character, item uuid)} of a format 2 manifest's "equips", for the mod's own items."""
    uuid_of = {i.get("id"): identity.parse(i["uuid"]) for i in manifest.get("items") or [] if identity.is_uuid(i.get("uuid"))}
    kinds, own = {}, set(uuid_of.values())
    for i in manifest.get("items") or []:
        if i.get("id") in uuid_of:
            kinds.setdefault(i.get("kind"), []).append(uuid_of[i["id"]])
    out = set()
    for c in manifest.get("characters") or []:
        who = identity.parse(c["uuid"]) if identity.is_uuid(c.get("uuid")) else str(c.get("id"))
        eq = c.get("equips") if isinstance(c.get("equips"), dict) else {}
        start = c.get("start") if isinstance(c.get("start"), dict) else {}
        for ref in list(eq.get("items") or []) + list(start.values()):   # (an id, a uuid or {"uuid", "name"}: hodmod2.ref)
            v = ref.get("uuid") if isinstance(ref, dict) else ref
            u = identity.parse(v) if identity.is_uuid(v) else uuid_of.get(v) if isinstance(v, str) else None
            if u in own:
                out.add((who, u))
        for k in eq.get("kinds") or []:
            out.update((who, u) for u in kinds.get(k, ()))
    return out


def _format1(m, files):
    try:
        p = hodmod.parse_manifest(m, sorted(files))
    except hodmod.PatchError as e:
        raise SwapError("not a mod the tools read: %s" % e) from None
    items = {it["uuid"]: (it["kind"], it["id"]) for it in p["item_slots"] or []}
    for spec in p["packages"] or []:
        mine = [c for c in p["characters"] or [] if c.get("package") == spec["id"]]
        if len(mine) == 1:   # (as forkchars.package_ids: a package with two characters gives its host rows no owner)
            items.update({h["uuid"]: ("weapon", h["name"]) for h in forkchars.host_items(spec, mine[0]["uuid"])})
    items.update(_pins(p))
    enemies = {levelrefs.kit_enemy_uuid(p["uuid"], name, {name: e["uuid"]} if e.get("uuid") else None): name
               for name, e in ((p.get("enemy_kit") or {}).get("enemies") or {}).items()}
    problems = []
    try:
        wears = _wears(modernize.convert(m, files).out)
    except modernize.ModernizeError as e:
        wears, problems = set(), ["%s (%s)" % (NO_WEARS, e)]
    return Identity(p["uuid"], p["id"], p["version"], 1, items, {c["uuid"]: c["name"] for c in p["characters"] or []}, enemies,
                    wears, bool((p.get("behaviour") or {}).get("scripts")),
                    {v["character"]: _layout(v) for v in p.get("character_layout") or []}, {}, problems)


def _format2(m, files):
    problems = ["it has open points (\"_todo\")"] if "_todo" in m else []
    try:
        hodmod2.parse({k: v for k, v in m.items() if k != "_todo"}, sorted(files))
    except hodmod2.Mod2Error as e:
        problems.append(str(e))
    try:
        pairs = [(e["uuid"], "%s %s" % (what, e.get("id"))) for what in ("items", "characters", "enemies") for e in m.get(what) or []
                 if "uuid" in e]
        identity.check_unique(pairs, "the mod")
        for what in ("items", "enemies"):
            lacks = [e.get("id") for e in m.get(what) or [] if "uuid" not in e]
            if lacks:
                raise SwapError("%s without a uuid: %s" % (what, ", ".join(map(str, lacks))))
        # (read from the manifest as written, so that one the owner is still working on is compared too)
        return Identity(identity.parse(m.get("uuid")), str(m.get("id")), m.get("version") or 0, 2,
                        {identity.parse(i["uuid"]): (i.get("kind"), i.get("id")) for i in m.get("items") or []},
                        {identity.parse(c["uuid"]): c.get("id") for c in m.get("characters") or [] if "uuid" in c},
                        {identity.parse(e["uuid"]): e.get("id") for e in m.get("enemies") or []}, _wears(m),
                        bool(m.get("scripts")),
                        {identity.parse(c["uuid"]): _layout(c["layout"]) for c in m.get("characters") or []
                         if "uuid" in c and isinstance(c.get("layout"), dict)},
                        {identity.parse(k["uuid"]): k.get("id") for k in m.get("looks") or [] if "uuid" in k}, problems)
    except identity.IdentityError as e:
        raise SwapError(str(e)) from None


def of_manifest(m, files=()):
    """The Identity of a manifest (either format). files: {path: bytes} of what the mod carries."""
    if not isinstance(m, dict):
        raise SwapError("no manifest")
    return (_format2 if m.get("format_version") == 2 else _format1)(m, dict(files))


def read(path):
    try:
        return of_manifest(*modernize.load(path))
    except modernize.ModernizeError as e:
        raise SwapError(str(e)) from None


def differences(old, new):
    """What a save made with `old` would lose under `new`: [text]."""
    out = []
    if old.uuid != new.uuid:
        out.append("the mod's UUID changed (%s, was %s): it is another mod, and what it remembers stays with the old one"
                   % (new.uuid, old.uuid))
    for u, (kind, name) in sorted(old.items.items(), key=lambda kv: kv[1]):
        if u not in new.items:
            same = next((v for v, (k, n) in new.items.items() if n == name and v not in old.items), None)
            out.append("the item %s (%s, %s) is gone%s" % (name, kind, u, ": %s has another UUID now, %s" % (name, same) if same else ""))
        elif new.items[u][0] != kind:
            out.append("the item %s (%s) is a %s now, was a %s: a save can't wear it in its place" % (name, u, new.items[u][0], kind))
    for what, a, b in (("character", old.characters, new.characters), ("enemy", old.enemies, new.enemies),
                       ("look", old.looks, new.looks)):
        out += ["the %s %s (%s) is gone" % (what, name, u) for u, name in sorted(a.items(), key=lambda kv: str(kv[1])) if u not in b]
    for who, (sets, groups) in old.layouts.items():
        now = new.layouts.get(who, (1, {}))
        if now[0] < sets:
            out.append("%s has %d skill sets, had %d" % (new.characters.get(who, who), now[0], sets))
        out += ["%s: the slots \"%s\" are %d, were %d" % (new.characters.get(who, who), g, now[1].get(g, 0), n)
                for g, n in groups.items() if now[1].get(g, 0) < n]
    if any(p.startswith(NO_WEARS) for p in old.problems):
        out.append("not compared: " + next(p for p in old.problems if p.startswith(NO_WEARS)))
    else:
        for who, u in sorted(old.wears - new.wears):
            if u in new.items:
                out.append("%s can't wear %s any more" % (new.characters.get(who, who), new.items[u][1]))
    if old.scripts and new.version < old.version:
        out.append("version %s is below %s: the game would only read what the mod remembers, not write it" % (new.version, old.version))
    return out


def notes(old, new):
    out = ["%s: %s" % (n, p) for n, v in (("old", old), ("new", new)) for p in v.problems]
    if old.id != new.id:
        out.append("the mod's id changed (%s, was %s): the Mod Loader forgets whether it was on and its place in the list" % (new.id, old.id))
    if new.version == old.version:
        out.append("the version is still %s" % new.version)
    out += ["new item: %s (%s, %s)" % (n, k, u) for u, (k, n) in sorted(new.items.items(), key=lambda kv: str(kv[1])) if u not in old.items]
    for what, a, b in (("character", old.characters, new.characters), ("enemy", old.enemies, new.enemies)):
        out += ["new %s: %s (%s)" % (what, n, u) for u, n in b.items() if u not in a]
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description="Compare what saves know of an old and a new version of a mod.")
    ap.add_argument("paths", nargs="+", metavar="OLD NEW", help="mod folders or .hodmod files, in pairs")
    a = ap.parse_args(argv)
    if len(a.paths) % 2:
        ap.error("give an old and a new version for each mod")
    lost = 0
    for o, n in zip(a.paths[::2], a.paths[1::2]):
        try:
            old, new = read(o), read(n)
        except SwapError as e:
            print("%s -> %s: %s" % (o, n, e))
            lost += 1
            continue
        d = differences(old, new)
        lost += bool(d)
        print("%s version %s -> %s: %d items, %d characters, %d enemies, %d (character, item) pairs: %s" % (
            old.id, old.version, new.version, len(old.items), len(old.characters), len(old.enemies), len(old.wears),
            "a save carries over" if not d else "%d THING(S) LOST" % len(d)))
        for t in d:
            print("  LOST  " + t)
        for t in notes(old, new):
            print("  note  " + t)
    return 1 if lost else 0


if __name__ == "__main__":
    sys.exit(main())
