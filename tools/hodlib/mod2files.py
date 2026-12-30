"""Format 2's options and the game files a mod replaces (docs/research/OPENHOD_100_CHAR_MODS.md section 12; tests:
test_mod2files.py). They are written as in format 1, and hodmod.py's own code checks and makes them:

  "options"    format 1's. Scripts read the player's choices with hod.data("options") ({option id: value}).
  "overlays"   format 1's, for what no other key of format 2 does: a carried file over one of the game's, frames and
               animations added to one of its sprites ("opd-append"), arrows in its fonts ("font-glyphs"), and RECIPES, the
               resource recipes that change the game's own files. Every other recipe is refused with the key to use (NAMED).
  "data", "bins"   beside carried files, {"build": {kind, params, output}, "sha256"}: what a resource recipe works out for the
               scripts (hod.data, hod.bytes).
  "motions"    of a game: character: [{"action", "anim"}], other animations for moves it has, as format 1's behaviour.motions.

  read(m, files)    the Extra of a manifest: hodmod2's reader asks for it
  make(p, plan, ...)   a start's files, in a check's plan (mod2check.check)
"""
import dataclasses
import json
import re

from . import behaviourmod, gamenames, itemslots, resrecipes

OPTIONS_DATA = "options"          # (the data file of the player's choices; no data file of a mod may have this name)
RECIPES = ("sotn-shield-spells", "sotn-familiar-art", "debug-font-art")   # (the resource recipes an overlay may use)
_ICON = 'write the picture in the item\'s "icon", or the character\'s "slot_icons"'
_ART = 'write the recipe in "art", and name it where it is used: "art": {"art": "<id>"} in an item'
_SOUND = 'write the recipe in "art", and name it in "sounds", or in a character\'s "voice"'
NAMED = {"chest-items": 'write the items in "loot.chests"', "enemy-drops": 'write the items in "loot.drops"',
         "table-row": 'write the item in "items"', "table-bits": 'write the items in "equips" of the character',
         "text-add": 'write the text where it is used, or in "text_keys"',
         "def-field": 'write the character\'s own values in "characters"; a slot row is "equips": {"rows": [...]}',
         "def-clone": 'write the character in "characters"',
         "card-icon-art": _ICON, "item-icon-art": _ICON, "sotn-card-icon": _ICON, "rom-icon": _ICON,
         "nathan-menu-art": 'write "menu_art" in the character', "character-menu-art": 'write "menu_art" in the character',
         "rom-sound": _SOUND, "sotn-familiar-bank": _SOUND, "sotn-shield-rod-bank": _SOUND, "host-voice-bank": _SOUND,
         "host-voice-lines": _SOUND, "cotm-nathan-bank": _SOUND}
TABLE_RE = re.compile(r"data/(?:player|item)/(%s)(?:_dlc(?:[0-9]{2}|[1-9][0-9]{2,8}))?\.dat\Z" % "|".join(k.set for k in itemslots.KINDS.values()))

RES_RE = re.compile(r"\bres\.[^\"=]+=")


@dataclasses.dataclass(frozen=True)
class Extra:
    """What this module read of a mod, in hodmod.parse_manifest's form, but for data and bins (as written: a carried
    file's path, or {"build", "sha256"}; only the builds in data, the files are Mod.data) and motions (behaviourmod's
    block, with each base a host template's name)."""
    options: tuple = ()
    overlays: tuple = ()
    data: dict = dataclasses.field(default_factory=dict)
    bins: dict = dataclasses.field(default_factory=dict)
    motions: tuple = ()
    needs: tuple = ()              # (the capabilities its recipes have: the Mod Loader's page words)


def _bad(path, why):
    from . import hodmod2
    return hodmod2.Mod2Error(path, why)


def _list(m, key):
    v = m.get(key, [])
    if not isinstance(v, list) or not all(isinstance(x, dict) for x in v):
        raise _bad(key, "a list of objects")
    return v


def read(m, files):
    """The Extra of a format 2 manifest (its head already checked); hodmod2.Mod2Error when it is wrong. files: the names of
    the files the mod carries, or None to leave them unchecked."""
    from . import hodmod, hodmod2
    options, overlays = _list(m, "options"), _list(m, "overlays")
    for i, o in enumerate(options):
        if o.get("id") == behaviourmod.DEBUG_OPTION:
            raise _bad("options[%d].id" % i, "the Mod Loader adds this option itself: give it another id")
    data = {k: v for k, v in (m.get("data") or {}).items() if isinstance(v, dict)} if isinstance(m.get("data"), dict) else {}
    if OPTIONS_DATA in (m.get("data") or {}):
        raise _bad("data." + OPTIONS_DATA, 'the Mod Loader writes this one itself, from "options": give it another name')
    bins = m.get("bins", {})
    if not isinstance(bins, dict):
        raise _bad("bins", 'an object: {"shapes": "files/shapes.bin"}')
    builds = [("overlays[%d].build" % i, o["build"]) for i, o in enumerate(overlays) if o.get("build") is not None]
    for path, b in builds:
        _allowed(path, b)
    for key, block in (("data", data), ("bins", bins)):
        for name, x in block.items():
            path = "%s.%s" % (key, name)
            hodmod2._id(name, path)
            if isinstance(x, dict):
                if set(x) != {"build", "sha256"} or not isinstance(x["build"], dict):
                    raise _bad(path, 'a file of the mod, or {"build": {"kind", "params", "output"}, "sha256"}')
                builds.append((path + ".build", x["build"]))
            else:
                _file(x, path, files)
    names = files if files is not None else [x for x in [o.get("file") for o in overlays] + list(bins.values())
                                             if isinstance(x, str)]
    try:
        needs = {"text-keys"} | ({"file-overlay"} if overlays else set())
        for path, b in builds:
            needs.add(_capability(b, path))
        if files is None:   # (the files a recipe reads can't be looked for either)
            names = list(names) + [x for _p, b in builds if b["kind"] in resrecipes.KINDS
                                   for x in resrecipes.carried(b["kind"], resrecipes.parse(b["kind"], b.get("params"))).values()]
        raw = [b for _p, b in builds if b["kind"] in resrecipes.KINDS and not resrecipes.is_game(b["kind"])]
        asked = RES_RE.search(json.dumps([overlays, [c.get("motions") for c in m.get("characters") or [] if isinstance(c, dict)]]))
        if (raw or asked) and m.get("resources") is not None:   # (asked: a condition on an optional source)
            needs.add("resources")
        small = {"format": hodmod.FORMAT, "format_version": 1, "uuid": m["uuid"], "id": m["id"], "needs": sorted(needs),
                 "text_keys": {"x": "x"}, "options": options, "overlays": overlays}
        if "resources" in needs:
            small["resources"] = m["resources"]
        p = hodmod.parse_manifest(small, names)
        _made(hodmod, m, data, bins, needs, names, p)
        motions = _motions(hodmod, m, p)
    except hodmod.PatchError as e:
        raise _bad("", str(e)) from None
    except (behaviourmod.BehaviourError, resrecipes.RecipeError) as e:
        raise _bad("", str(e)) from None
    for o in p["overlays"]:   # (a misspelt condition would leave the file out for ever)
        _conditions(o["if"], p["options"], "overlay %s" % o["id"])
    return Extra(tuple(p["options"]), tuple(p["overlays"]), data, dict(bins), tuple(motions), tuple(sorted(needs - {"text-keys"})))


def _allowed(path, b):
    """Refuse a recipe that another key of format 2 stands for."""
    from . import hodmod
    kind = b.get("kind") if isinstance(b, dict) else None
    if kind in ("opd-append", "font-glyphs") + RECIPES:
        return
    if not isinstance(kind, str) or kind not in hodmod.RECIPES:
        raise _bad(path, "a recipe: opd-append, font-glyphs, %s" % ", ".join(RECIPES))
    raise _bad(path + ".kind", "%s isn't for a replaced game file in format 2: %s" % (kind, NAMED.get(kind, _ART)))


def _file(v, path, files):
    from . import hodmod2
    hodmod2._safe_name(v, path)
    if not isinstance(v, str) or not v.startswith("files/") or "\\" in v or not v.lower().endswith(".bin") or \
            any(p in ("", ".", "..") for p in v.split("/")):
        raise _bad(path, "a .bin file of the mod: files/<name>.bin")
    if files is not None and v not in files:
        raise _bad(path, "the mod has no file %s" % v)


def _capability(b, path):
    from . import hodmod
    if not isinstance(b.get("kind"), str) or b["kind"] not in hodmod.RECIPES:
        raise _bad(path + ".kind", "a resource recipe: %s" % ", ".join(resrecipes.KINDS))
    return hodmod.recipe_capability(b["kind"], resrecipes.parse(b["kind"], b.get("params")) if b["kind"] in resrecipes.KINDS
                                    else None)


def _made(hodmod, m, data, bins, needs, names, p):
    """Check the data and bins a recipe makes: the kind, its output, the files it reads and the player's game it reads them
    from (hodmod.parse_manifest's rules for a behaviour block)."""
    block = {"data": [dict(x, name=n, sha256=str(x["sha256"]).lower()) for n, x in data.items()],
             "bins": [dict(x, name=n, sha256=str(x["sha256"]).lower()) for n, x in bins.items() if isinstance(x, dict)]}
    for key, entries in block.items():
        for d in entries:
            if not hodmod.SHA_RE.match(d["sha256"]):
                raise _bad("%s.%s.sha256" % (key, d["name"]), "64 hex digits (write 64 zeros for now: hodtools build-hashes "
                                                            "then writes the real ones)")
    hodmod._behaviour_builds(block, needs)
    for what, b in hodmod.behaviour_builds({"behaviour": block}):
        for name, path in resrecipes.carried(b["kind"], b["params"]).items():
            if path not in names:
                raise hodmod.PatchError("%s: %s reads the mod's %s (%s), which the mod does not carry" % (what, b["kind"], path, name))
        if resrecipes.is_game(b["kind"]):
            continue
        sid = hodmod._disc_source(p["resources"], b["kind"], b["params"]) if p["resources"] else None
        if sid is None:
            raise hodmod.PatchError("%s: \"resources\" doesn't take the files %s reads from the player's own game" % (what, b["kind"]))
        if hodmod._optional_source(p["resources"], sid):
            raise hodmod.PatchError("%s: %s reads the optional source %s: a file for scripts comes from a required one" % (
                what, b["kind"], sid))


def _conditions(conds, options, what):
    known = {o["id"]: [c["value"] for c in o["choices"]] for o in options}
    for k, v in conds:
        if k.startswith(("res.", "dlc.")):
            continue
        if k not in known:
            raise _bad("", "%s: enabled_if names the option %s, which the mod doesn't have" % (what, k))
        if v not in known[k]:
            raise _bad("", "%s: the option %s has no choice %r (%s)" % (what, k, v, ", ".join(known[k])))


def _motions(hodmod, m, p):
    """The "motions" of the game: characters, as one block of behaviourmod.parse_motions."""
    from . import mod2check
    out = []
    for i, c in enumerate(m.get("characters") or []):
        if not str(c.get("id")).startswith(gamenames.PREFIX) or "motions" not in c:
            continue
        path = "characters[%d].motions" % i
        if not isinstance(c["motions"], list) or any(not isinstance(e, dict) or set(e) != {"action", "anim"} for e in c["motions"]):
            raise _bad(path, 'a list of {"action": a move\'s number in the game, "anim": the animation it shows}')
        found = gamenames.find("character", c["id"][len(gamenames.PREFIX + "character/"):])
        if found is None:
            continue   # (hodmod2 says so)
        base = mod2check.template_of(found)
        out += behaviourmod.parse_motions([dict(e, base=base) for e in c["motions"]], path)
    appends = {o["id"]: len(o["build"]["anims"]) for o in p["overlays"] if o["build"] and o["build"]["kind"] == "opd-append"}
    for e in out:
        w = "%s motion %d" % (e["base"], e["action"])
        for cond, v in _values(e["anim"]):
            _conditions(hodmod._write_conds(cond, w, p["resources"]), p["options"], w)
            if isinstance(v, dict) and v["overlay"] not in appends:
                raise _bad("", "%s: %s is not one of the mod's opd-append overlays" % (w, v["overlay"]))
            if isinstance(v, dict) and v["new_anim"] >= appends[v["overlay"]]:
                raise _bad("", "%s: the overlay %s adds %d animations, counted from 0" % (w, v["overlay"], appends[v["overlay"]]))
    return out


def _values(anim):
    """[(condition text or None, number or {"overlay", "new_anim"})] of a motion's "anim"."""
    return list(anim.items()) if isinstance(anim, dict) and "new_anim" not in anim else [(None, anim)]


# ------------------------------------------------------------------ the script engine's block
def block(extra):
    """({data name: entry}, {bins name: entry}, motions) for a format 1 behaviour block; carried bins under the names
    lowered() gives them."""
    data = {n: dict(x) for n, x in extra.data.items()}
    if extra.options:
        data[OPTIONS_DATA] = {"computed": "options"}
    bins = {n: dict(x) if isinstance(x, dict) else "%s%s.bin" % (behaviourmod.FOLDER, n) for n, x in extra.bins.items()}
    return data, bins, [dict(e) for e in extra.motions]


def lowered(extra, files):
    """{name in the block: bytes} of the carried bins."""
    return {"%s%s.bin" % (behaviourmod.FOLDER, n): files[x] for n, x in extra.bins.items() if isinstance(x, str)}


# ------------------------------------------------------------------ a start's files
def makes(p):
    """Whether a start makes or changes anything for the mod here."""
    e = p.m["mod2"].extra
    return bool(e and (e.overlays or e.motions or any(isinstance(x, dict) for b in (e.data, e.bins) for x in b.values())))


def make(p, plan, stack, chosen=None, packages=None, reader=None, record=None):
    """Put a start's files in a check's plan (its "overlays", "files", "names", "behaviour_data", and the motions of
    plan["behaviour"]) -> [note]. stack: the game as the mods above leave it; chosen: the player's options; reader: the mod's
    files from the player's own games (resources.Reader), None when they are not taken yet. Raises hodmod.PatchError, or
    hodmod.NeedsResources."""
    from . import hodmod
    values, notes = p.option_values(chosen), []
    values.update(hodmod.source_values(p, reader))
    values.update(hodmod.dlc_values(p, stack))
    plan["overlays"] = [o for o in p.m["overlays"] if hodmod._holds(o["if"], values)]
    for o in plan["overlays"]:
        _table_size(hodmod, p, o, stack)
    plan["files"], infos = hodmod._overlays(p, values, stack.game_data, stack, packages, notes, reader, {}, plan["names"], None,
                                            plan["features"], None, None, plan["behaviour_data"], record)
    if plan.get("behaviour") is not None:
        lines = []
        for e in p.m["mod2"].extra.motions:
            v = next((v for c, v in _values(e["anim"]) if hodmod._holds(hodmod._conds(c, "motions"), values)), None)
            if isinstance(v, dict):
                if v["overlay"] not in infos:
                    raise hodmod.PatchError("its %s motion %d shows an animation of %s, which is off with these options" % (
                        e["base"], e["action"], v["overlay"]))
                v = infos[v["overlay"]]["anims"][v["new_anim"]]
            if v is not None:
                lines.append((e["base"], e["action"], v))
        plan["behaviour"]["motions"] = lines
    return notes


def _table_size(hodmod, p, o, stack):
    """A carried item table may change the game's rows, never add some: a new row is a slot number of the mod's choice."""
    if not o["file"] or not TABLE_RE.search(o["target"]):
        return
    if not stack.game_data:
        raise hodmod.PatchError("the game's data folder was not found (it holds %s)" % o["target"])
    now = stack.original(o["target"])
    if now is not None and len(p.files[o["file"]]) != len(now):
        raise hodmod.PatchError("its %s has other rows than the game's: new items go in \"items\"" % o["target"])
