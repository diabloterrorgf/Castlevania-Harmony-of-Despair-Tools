"""Mods of format 2 in the Mod Loader's scan (docs/research/OPENHOD_100_CHAR_MODS.md section 12): how one is listed, and
whether it can be on.

  shim(mod)            what hodmod.parse_manifest gives for a hodmod2.Mod: a dict with every key a format 1 mod has, all empty,
                       plus "mod2" (the Mod), its head fields, its own characters and, with scripts, its behaviour block.
                       Code that handles format 2 apart asks p.m.get("mod2"); everything else reads the dict as before.
  Start(env, ...)      one scan's format 2 mods: which can't be on and why (out, errors), whose select voice plays (voices)
  Start.number(...)    this start's item numbers, put beside the format 1 items' in itemslots.Slots
  check(p, start, ...) a mod's result, in hodmod.check's form

Which engine functions are needed comes from the OpenHoD build's stamp (NEEDS, LOOT, SCRIPTS): a build without them lists a
format 2 mod as incompatible and says why. Nothing here installs anything.

Scripts run on behaviour `api` 2 on a build with SCRIPTS ("script-values"), else on `api` 1: the block names each script
files/behaviour/<id>.lua (lowered_files), and a script finds its mod's items in hod.data("items") by their ids. A build without SCRIPTS takes a mod with scripts only
when they mean the same in api 1 and api 2 (apiboth.check, the same for every mod), or when the Mod Loader runs with
HOD_DEV_FORMAT2=1 (tests and kits).
"""
import dataclasses
import functools
import itertools
import json
import os
import re

from . import (apiboth, behaviourmod, charmodules, gamepaths, identity, itemslots, mod2enemies, mod2files, modpackage, recipes,
               textkeys)

SHARED_ID = "openhod-shared"      # (mod.json "hodmod" of the one package every format 2 mod is in; no mod may have this id)
SHARED_PACKAGE = "shared"         # (its "package_id", and the "package" of every character here)
IDS_FILE = "openhod_ids.json"
NEEDS = ("shared-package", "item-table")   # (openhod.json "features" a build must list for any format 2 mod)
TOOLS_READY = True                # (the Mod Loader can install one: the shared package and the start. Off: no build may take
#                                   such a mod, whatever its stamp lists)
LOOT = "mod-loot"
LOOKS = "char-looks"              # (more colors and alternate sprites in the color picker: hodlib/looks.py)
SCRIPTS = "script-values"
DEV = "HOD_DEV_FORMAT2"
FAMILIES = ["harmonyrecomp"]           # (an OpenHoD build's family, as hodmod.check gives it)
SELECT_VOICE = "select-voice"     # (the build plays the shared package's select voices itself, for every character)
SELECT_VOICES = 15                # (older builds: the script engine plays them; it holds 16 sound banks, one for each)
SOUND_BANKS = 16                  # (the script engine's sound banks, all mods together, on a build without behaviourmod.GROWN_FEATURE)
# Which official DLC package adds which items of a kind: {kind: {package: (first index, last index)}}, from the packages' own
# item tables. Everything else below itemslots.KINDS[kind].official is the base game's.
ITEM_DLC = {"weapon": {3: (135, 136), 4: (137, 140), 7: (141, 142), 15: (143, 143), 16: (144, 144)},
            "armor": {2: (231, 235), 3: (236, 239), 4: (240, 244), 7: (245, 249)},
            "subweapon": {2: (12, 12), 4: (13, 16), 16: (17, 19)},
            "soul": {2: (53, 55), 3: (56, 59), 4: (60, 79), 7: (80, 89)},
            "spell": {4: (23, 25)}, "glyph": {2: (5, 5), 3: (6, 6), 7: (7, 7)},
            "consumable": {3: (62, 62), 4: (63, 63)}, "special": {4: (9, 10), 7: (11, 11)}}
SKILL_SHOTS = "skill-shots"       # (a copy of one of the game's skills fires its shot: the fork's items/shotcopies.h)
SHOT_KINDS = {"subweapon", "soul", "darkmagic", "spell", "glyph", "spirit", "beast"}   # (the skills that fire one. A martial art
#                                   is a move of the character's own module)
GLYPHS = "glyph-weapons"          # (a mod weapon is a glyph or a plain weapon in Shanoa's hands: the fork's items/glyphw.h)
SHANOA, SHANOA_RAPIER = "shanoa", "confodere"   # (the one weapon with art for her)
SHANOA_GLYPHS = ("lapiste", "pneuma", "dextro-custos", "sinestro-custos")
CLASS_AT = 8                      # (a weapon row's class word, in the table-row layout)
GLYPH_CLASS = 19                  # (that of Shanoa's weapon glyphs: the fork's items/glyphw.h kGlyphClass)
CAST_RE = re.compile(rb"""hod\.on\s*\(\s*["']cast["']""")
_NO_FILES = {"names": {}, "feature_data": {}, "feature_values": {}, "behaviour_data": {}, "icon_cells": {}, "files": {}}


# ------------------------------------------------------------------ the parsed manifest
def shim(mod):
    """A hodmod2.Mod as the dict hodmod.parse_manifest gives. Raises PatchError."""
    from . import hodmod
    if mod.id == SHARED_ID:
        raise hodmod.PatchError("id: %s is the Mod Loader's own package: give the mod another id" % SHARED_ID)
    # (every key comes from the smallest format 1 mod, so one added there later is never missing here)
    p = hodmod.parse_manifest({"format": hodmod.FORMAT, "format_version": 1, "uuid": mod.uuid, "id": mod.id,
                               "needs": ["text-keys"], "text_keys": {"x": "x"}})
    p.update(version=mod.version, title=mod.title, summary=mod.summary, author=mod.author, warning=mod.warning,
             made_with=mod.made_with, published=mod.published, depends=list(mod.depends) or None,
             conflicts_with=list(mod.conflicts_with) or None, load_after=list(mod.load_after),
             load_before=list(mod.load_before), needs_features=list(mod.needs_features), resources=mod.resources,
             needs=["text-keys"] if mod.text_keys else [], text_keys=dict(mod.text_keys) or None, mod2=mod, mod2_problem=None)
    p["characters"] = [{"uuid": c.uuid, "name": c.name.get("en"), "hidden": c.hidden, "package": SHARED_PACKAGE,
                        "def": charmodules.names(c.uuid)["def"], "equips": _equips(c), "owner": mod.uuid,
                        "id": c.id, "host": template_of(c.host)} for c in mod.characters] or None
    p["character_layout"] = [c.layout for c in mod.characters if c.layout] or None
    p["enemy_kit"] = mod2enemies.enemy_kit(mod)
    if mod.extra:
        p["options"] += [dict(o) for o in mod.extra.options]
        p["overlays"] = [dict(o) for o in mod.extra.overlays]
        p["needs"] = sorted(set(p["needs"]) | set(mod.extra.needs))
    if mod.scripts:
        try:
            p["behaviour"] = _behaviour(mod)
        except behaviourmod.BehaviourError as e:   # (a limit of the engine: the mod reads, but can't be on)
            p["mod2_problem"] = str(e)
        else:
            p["features"].append({"id": "behaviour", "families": list(FAMILIES)})
            p["options"].append(behaviourmod.debug_option())
    if mod.levels.kinds:   # ("levels": its collision shapes and mirror tags as format 1's engine kinds, so the start's
        # _kinds_plan and _kinds_tables (tools/modloader/modloader.py) take them unchanged: OPENHOD_FORMAT2_STAGE_KEYS.md 4)
        if not p.get("behaviour"):
            p["behaviour"] = _kinds_only_block()
        p["behaviour"]["kinds"] = dict(mod.levels.kinds)
        p["features"].append({"id": "kinds", "families": list(FAMILIES)})
    return p


def _kinds_only_block():
    """A parsed behaviour block with no scripts, for a mod whose "levels" has kinds and that has no scripts (as format 1
    allows: a kinds-only block runs no script). parse_block takes such a block only with a kind row in it: the
    placeholder tag is replaced by the mod's own rows."""
    b = behaviourmod.parse_block({"api": 1, "families": list(FAMILIES), "gimmick_tags": [{"gimmick": "warpMirror", "tag": "    "}]},
                                 set(), FAMILIES)
    b["kinds"] = {}
    return b


def _equips(c):
    """What the character may use, in a format 1 character's form: as its host when the mod says nothing, and always its
    start items and skills."""
    eq = c.equips
    like = c.host if eq is None else eq.like
    out = {"items": sorted({r.uuid for r in (eq.items if eq else ()) + tuple(c.start.values()) + c.skill_list}),
           "kinds": list(eq.kinds) if eq else []}
    return dict(out, like=like.uuid) if like else out


@functools.lru_cache(maxsize=64)
def template_of(host):
    """The character host template's name of a game character's Ref ("axearmor" for game:character/axe-armor)."""
    from . import sharedchars
    return sharedchars.template_name(host)


def host_characters(m):
    """hodmod.host_characters for a format 2 mod: each of its own characters runs on a host, with scripts or without."""
    return [{"name": c["id"], "uuid": c["uuid"], "character": c["name"], "host": c["host"], "package": c["package"],
             "def": c["def"]} for c in m.get("characters") or []]


def identities(m):
    """Patch.identities for a format 2 mod: the mod, its items and its characters."""
    mod = m["mod2"]

    def row(path, uuid, kind, name, owner=mod.uuid, legacy=None):
        return {"path": path, "uuid": uuid, "from": "stored", "kind": kind, "name": name, "owner": owner, "legacy_id": legacy}
    return [row("", mod.uuid, "mod", mod.title, None, mod.id)] + \
        [row("item/%s/%s" % (i.kind, i.id), i.uuid, i.kind, i.name.get("en")) for i in mod.items] + \
        [row("character/%s" % c.id, c.uuid, "character", c.name.get("en")) for c in mod.characters] + \
        [row("enemy/%s" % e.id, e.uuid, "enemy", e.name.get("en")) for e in mod.enemies]


# ------------------------------------------------------------------ scripts (api 1 and 2)
def _script_file(s):
    return "%s%s.%s" % (behaviourmod.FOLDER, s.id, s.language)


def _motion_files(mod):
    """{character id: (data name, the mod's file)} of the characters whose motions a script engine reads."""
    names = (n for n in ("motions-%d" % k for k in itertools.count(1)) if n not in mod.data and not (mod.extra and n in mod.extra.data))
    return {c.id: (next(names), c.motions) for c in mod.characters if c.motions and c.scripts}


def _data_files(mod):
    """{data name: the mod's file} of everything the script engine reads: the mod's "data" and its characters' motions."""
    return dict(mod.data, **dict(_motion_files(mod).values()))


def lowered_files(mod, files):
    """The files the behaviour block names, under the names it uses: {name: bytes}."""
    out = {}
    if not mod.scripts:
        return out
    for s in mod.scripts:
        out[_script_file(s)] = files[s.path]
        if s.path + ".map" in files:   # (a wasm script's source map)
            out[_script_file(s) + ".map"] = files[s.path + ".map"]
    for name, path in _data_files(mod).items():
        out["%s%s.json" % (behaviourmod.FOLDER, name)] = files[path]
    if mod.extra:
        out.update(mod2files.lowered(mod.extra, files))
    return out


def item_tags(uuids, characters=()):
    """{item uuid: the tag its files are named by}: the first 8 hex digits of the UUID, or the next 8 (and so on) when an
    item before it, or one of these characters (their tags are their first 8), has those."""
    out, used = {}, {identity.compact(u).lower()[:8] for u in characters}
    for u in uuids:
        h = identity.compact(u).lower()
        out[u] = next((h[i:i + 8] for i in range(0, 32, 8) if h[i:i + 8] not in used), h)
        used.add(out[u])
    return out


def format1_characters(mods):
    """[uuid] of the characters of the format 1 mods among these parsed manifests: characters for item_tags too. Give it
    every mod that is switched on, also one that turns out not to fit: the scan and the package must name files alike."""
    return [c["uuid"] for m in mods if not m.get("mod2") for c in m.get("characters") or ()]


def _sprites(mod, tags):
    """The assets.sprites entries of the sprites a mod's scripts load: its items' (a weapon's is the game's to load) and "sprites"."""
    return [{"id": i.id, "path": "data/opd/skill/oh/p_%s.opd" % tags[i.uuid]} for i in tuple(
        i for i in mod.items if i.art is not None and i.kind != "weapon") + mod.sprites]


def sprite_data(mod, tags):
    """What the scripts find in hod.data("assets").sprites: _sprites and each weapon's first sprite, with "name", what the game
    knows it by once it is loaded ("palette_of" of a script's drawings)."""
    rows = _sprites(mod, tags) + [{"id": i.id, "path": "data/opd/weapon/wp/p_%s.opd" % tags[i.uuid]} for i in mod.items
                                  if i.kind == "weapon" and i.art is not None and i.art.source != "game"]
    return [dict(r, names=None, name=r["path"].rpartition("/")[2][:-4]) for r in rows]


def _command_files(mod):
    """{character id: data name} of the characters with typed commands of their own ("commands")."""
    used = set(mod.data) | set(mod.extra.data if mod.extra else ()) | {n for n, _f in _motion_files(mod).values()}
    names = (n for n in ("commands-%d" % k for k in itertools.count(1)) if n not in used)
    return {c.id: next(names) for c in mod.characters if c.commands and c.scripts}


def commands_data(mod, index_of):
    """{data name: what the script engine answers the host's typed commands with} (behaviourmod.check_commands' form).
    index_of(uuid): a mod's martial art's place in this start's table."""
    from . import hodmod2
    out, names = {}, _command_files(mod)
    for c in mod.characters:
        if c.id not in names:
            continue
        rows = []
        for x in c.commands:
            if x.ask is None or x.ask == hodmod2.WEAPON_SKILL:
                rows.append({"command": x.place, "art": -1, "type": 10 if x.ask is None else 9})
            else:
                rows.append({"command": x.place, "type": 10, "art": itemslots.index_of_id(x.ask.number)[1] if x.ask.source == "game"
                             else index_of(x.ask.uuid)})
        out[names[c.id]] = {"martial_query": rows}
    return out


def _moves(c):
    """A character's movement values, own moves turned off, borrowed moves and mechanics as the host entry's keys."""
    out = {"move": dict(c.move), **{k: list(getattr(c, k)) for k in ("native_off", "states", "held", "hurt")}}
    for key in ("borrow", "mechanics"):
        out[key] = [dict(x, **{"from": template_of(x["from"])}) for x in getattr(c, key)]
    return {k: v for k, v in out.items() if v}


def _behaviour(mod):
    """The mod's scripts as a parsed "behaviour" block; _behaviour_plan says which api a start runs them as. Raises BehaviourError for one past the engine's limits."""
    from . import hodmod
    motions = _motion_files(mod)
    b = {"api": 1, "families": FAMILIES, "scripts": [{"id": s.id, s.language: _script_file(s)} for s in mod.scripts]}
    chars = {c.id: dict({"character": c.uuid, "name": c.name.get("en")[:80], "host": template_of(c.host),
                         "scripts": list(c.scripts)}, **({"motions": motions[c.id][0]} if c.id in motions else {}),
                        **_moves(c))
             for c in mod.characters if c.scripts}
    behaviourmod.builder_off(chars, mod.charparts)
    if chars:
        b["characters"] = chars
    data = _data_files(mod)
    if data:
        b["data"] = {name: "%s%s.json" % (behaviourmod.FOLDER, name) for name in data}
    if mod.extra:
        more, b["bins"], b["motions"] = mod2files.block(mod.extra)
        b["data"] = dict(b.get("data") or {}, **more)
    sprites = _sprites(mod, item_tags(i.uuid for i in mod.items + mod.sprites))
    if sprites or mod.sounds:   # (the banks' files are made later: here a path that only lets the engine's rules be checked)
        b["assets"] = {"sprites": sprites, "sounds": [{"id": s.id, "bank": "data/sound/VX_X.xsb"} for s in mod.sounds]}
    names = {_script_file(s) for s in mod.scripts} | {x for k in ("data", "bins") for x in (b.get(k) or {}).values() if isinstance(x, str)}
    own = mod2enemies.behaviour(mod)
    if own:
        b.update(own, api=behaviourmod.VALUES_API if own["shots"] else b["api"])   # (scripts name a shot in this api only)
    out = behaviourmod.parse_block(b, names, FAMILIES, **({"kit_modules": {
        "enemies": [e.id for e in mod.enemies], "shots": [s.id for s in mod.shots]}} if own else {}))
    for cid, name in _command_files(mod).items():   # (the file itself: commands_data, for each start)
        out["characters"][cid]["commands"] = name
    if mod.extra:
        hodmod._behaviour_builds(out, mod.extra.needs)
    if mod.sounds:   # (_behaviour_plan has the real ones)
        out["assets"]["sounds"], out["sound_banks"] = [], len(mod.sounds)   # (the count: behaviourmod.grown_needs)
    if mod.items:   # (set as format 1's "behaviour.items": the data file "items", filled for each start by check)
        out["items"] = {i.id: {"item": i.uuid, "kind": i.kind} for i in mod.items}
    return out


# ------------------------------------------------------------------ the game a scan looks at
class Env:
    """What the chosen game can do. fork: it is an OpenHoD build with its own mod host; has(feature): its stamp lists it;
    seatless: its characters need no seat; dlc(n): official package n is installed."""

    def __init__(self, exe, fork, has, seatless, dlc):
        self.exe, self.fork, self.seatless, self.dlc = exe, bool(fork), bool(seatless), dlc
        self._has, self._got = has, {}

    def has(self, feature):
        if feature not in self._got:
            self._got[feature] = bool(self.fork and self._has(feature))
        return self._got[feature]

    @property
    def scripts(self):
        return self.has(SCRIPTS) or os.environ.get(DEV) == "1"


def env_of(exe, stack):
    """The Env of a game by its exe, for a check outside the Mod Loader's scan (hodtools)."""
    from . import enemyproxy
    exe = gamepaths.game_exe(exe) or exe if exe else exe
    try:
        fork, got = (enemyproxy.fork_host(exe), enemyproxy.fork_features(exe)) if exe else (False, set())
    except (OSError, ValueError):
        fork, got = False, set()
    return Env(exe, fork, got.__contains__, charmodules.TOOLS_READY and charmodules.FEATURE in got, stack.dlc_folder)


def item_dlc(ref):
    """The official DLC package a game item (a Ref) comes with, or None for the base game's and for a mod's item."""
    if ref.source != "game":
        return None
    kind, index = itemslots.index_of_id(ref.number)
    return next((n for n, (a, b) in ITEM_DLC.get(kind, {}).items() if a <= index <= b), None)


def _dlc_text(n):
    return "the %s DLC (official package %02d)" % (gamepaths.OFFICIAL_NAMES.get(n, n), n)


def _scripts_differ(mod, files):
    """Why the mod's scripts may not mean the same in api 1 and api 2 (apiboth.check's text), or None."""
    owners = {}   # (a script that a game: character lists: an owner without a name a filter can use)
    for c in mod.character_changes:
        owners.update((s, []) for s in c.scripts)
    for c in mod.characters:
        for s in c.scripts:
            owners.setdefault(s, []).append(c.id)
    return apiboth.check([(s.id, s.language, files[s.path]) for s in mod.scripts], owners)


def readiness(mod, env, problem=None, files=None):
    """(why the mod can't be on or None, [notes]) from the mod and the game alone. problem: the shim's "mod2_problem". files: the
    mod's own ({name: bytes}): a build without SCRIPTS runs scripts that mean the same in api 1 and 2 (None: no scripts)."""
    from . import hodmod2, resrecipes, sharedchars
    if not env.exe:
        return "choose the game in Settings first", []
    if not env.fork:
        return "it is a mod of format 2, which only OpenHoD runs: the game in use is another build", []
    lacks = [f for f in NEEDS if not env.has(f)]
    if lacks:
        return ("it is a mod of format 2, which is not supported by this build yet: it needs %s, which a newer OpenHoD build "
                "has" % " and ".join(lacks)), []
    if not TOOLS_READY:
        return "it is a mod of format 2, which this version of the Mod Loader can't install yet", []
    if mod.missing_art:
        return "it names the art %s, and has no \"art\" list that makes it" % ", ".join(mod.missing_art), []
    raw = next((a for a in mod.art if not resrecipes.is_game(a.kind)), None)
    if raw is not None and not mod.resources:
        return ("its art %s is made from files of another game, and the mod has no \"resources\" that take them" % raw.id), []
    from . import sharedpack   # (it imports this module)
    for a in mod.art:
        try:
            sharedpack.recipe_params(a)
        except sharedpack.PackError as e:
            return "its %s" % e, []
    for i in mod.items if files is not None else ():
        if i.hit_boxes:
            try:
                sharedpack.hit_boxes(files[i.hit_boxes])
            except (ValueError, RecursionError) as e:
                return "its item %s: hit_boxes: %s: %s" % (i.id, i.hit_boxes, e), []
    if mod.characters and not env.seatless:
        return "its characters need %s, which this OpenHoD build doesn't have" % charmodules.FEATURE, []
    if mod.text_keys and not env.has(textkeys.FORK_FEATURE):
        return "it has text by name (text_keys), and this OpenHoD build doesn't have %s" % textkeys.FORK_FEATURE, []
    why = _levels_why(mod, env)
    if why:
        return why, []
    if mod.scripts and not env.scripts:
        differ = _scripts_differ(mod, files) if files is not None else "they were not read"
        if differ:
            return ("it has scripts, and this OpenHoD build can't run all scripts of a format 2 mod yet (it needs %s): %s"
                    % (SCRIPTS, differ)), []
    if problem:
        return "its scripts can't run: %s" % problem, []
    for c in mod.characters:
        try:
            sharedchars.check(c)
        except sharedchars.SharedCharError as e:
            return "its character %s" % e, []
    why = _enemies_why(mod, env, files)
    if why:
        return why, []
    for n, what in dlc_needs(mod):
        if n and not env.dlc(n):
            return "%s, which needs %s, and that is not installed" % (what, _dlc_text(n)), []
    return None, _notes(mod, env) + _shot_notes(mod, env, files)


def dlc_needs(mod):
    """[(official DLC package or None, what needs it)] of a format 2 mod: without that DLC the mod can't be on. (Its
    characters' menu pictures need none: resrecipes._menu_art.)"""
    from . import hodmod2, resrecipes
    need = mod2enemies.dlc_needs(mod) + [(item_dlc(i.copy_of), "its item %s is a copy of %s" % (i.id, i.copy_of)) for i in mod.items if i.copy_of]
    for a in mod.art:   # (parts copied from a character of the game)
        need += [(_package_of(n), "it has %s from %s" % (resrecipes.HOST_PARTS[a.kind], n.capitalize())) for n in resrecipes.host_parts_of(a.kind, a.params)]
    for c in mod.characters:
        need.append((_host_dlc(c.host), "its character %s is made on %s" % (c.id, c.host)))
        need += [(item_dlc(x.ask), "a typed command of its character %s asks for %s" % (c.id, x.ask)) for x in c.commands
                 if isinstance(x.ask, hodmod2.Ref)]
        need += [(item_dlc(r), "its character %s starts with %s" % (c.id, r)) for r in c.start.values()]
        need += [(item_dlc(r), "its character %s learns %s" % (c.id, r)) for r in c.skill_list]
        need += [(_host_dlc(x["from"]), "its character %s uses moves of %s" % (c.id, x["from"])) for x in c.borrow + c.mechanics]
    return need


def players_need(mod):
    """The names of the official DLC that every player of the mod needs, for its author ([]: none)."""
    from . import gamepaths
    return [gamepaths.OFFICIAL_NAMES.get(n, "package %d" % n) for n in sorted({n for n, _ in dlc_needs(mod) if n})]


def _levels_why(mod, env):
    """Why the build can't run what the mod gives levels ("levels"), or None. A time limit needs the build's own stage
    start (no watcher writes game memory on OpenHoD); shapes and tags need its engine kinds (the start says which single
    kind an older build lacks, as for format 1: modloader._kinds_tables)."""
    from . import hodmod
    lv = mod.levels
    if lv.time_limit and not env.has(hodmod.FORK_STAGE_TIME):
        return "it gives levels their own time limit, and this OpenHoD build doesn't have %s" % hodmod.FORK_STAGE_TIME
    if lv.kinds and not env.has("kinds"):
        return "it has collision shapes or mirror tags, and this OpenHoD build doesn't have engine kinds (kinds)"
    return None


def _enemies_why(mod, env, files=None):
    """Why the build can't run the mod's enemies and shots, or None. (files: the mod's; None: what its enemies made from scratch need isn't asked)"""
    from . import dlccopies, scriptenemies
    need = [behaviourmod.MODULE_FEATURE] * bool([e for e in mod.enemies if not e.file] or mod.shots) + \
        [behaviourmod.SHOTS_FEATURE, mod2enemies.SHOTS_FEATURE] * bool(mod.shots) + [scriptenemies.FEATURE] * any(e.file for e in mod.enemies) + \
        [dlccopies.FEATURE] * any(mod2enemies.official(e) for e in mod.enemies)
    lacks = [f for f in need if not env.has(f)]
    if lacks:
        return "it has %s, and this OpenHoD build doesn't have %s" % ("enemies" if mod.enemies else "shots of its own", " and ".join(lacks))
    for e in mod.enemies if files is not None else ():
        for feature, text in scriptenemies.file_needs(e, files) if e.file else ():
            if not env.has(feature):
                return text % ("its enemy %s" % e.id)
    if mod.shots and mod.scripts and not env.scripts:
        return "its scripts name its own shots, and this OpenHoD build doesn't have %s" % SCRIPTS
    return None


@functools.lru_cache(maxsize=64)
def _host_dlc(host):
    """The official DLC package a host comes with, or None."""
    return _package_of(template_of(host))


def _package_of(name):
    """The same for a host template's name."""
    return behaviourmod.host_template(name)["module"]["package"] or None


def is_glyph(item):
    """Whether a weapon of the mod is a glyph in Shanoa's hands, by the game's rule (the fork's items/glyphw.h): its "glyph"
    key, else a copy of one of her weapon glyphs without its own art. None: its row's class is set by hand."""
    if item.glyph is not None:
        return item.glyph
    if any(v.offset < CLASS_AT + 4 and v.offset + recipes.TYPES[v.type][1] > CLASS_AT for v in item.values):
        return None
    if item.copy_of is None or item.copy_of.name not in SHANOA_GLYPHS:
        return False
    return item.art is None or (item.art.source == "game" and item.art.ref.name != SHANOA_RAPIER)


def _glyph_row(item):
    """Whether a weapon whose class is set by hand has the class of Shanoa's glyphs."""
    return any(v.offset + recipes.TYPES[v.type][1] == CLASS_AT + 4 and v.value == GLYPH_CLASS for v in item.values)


def shot_of(item, skills):
    """The official UUID of the game's item this one is a copy of, whose shot its cast fires, or None: a skill's (skills: the
    build has SKILL_SHOTS), or that of one of Shanoa's weapon glyphs."""
    copy = item.copy_of
    if copy is None or item.shot or not (skills if item.kind in SHOT_KINDS else item.kind == "weapon" and copy.name in SHANOA_GLYPHS):
        return None
    return copy.uuid


def _hears_casts_only(mod, files):
    """Whether the mod's scripts hear casts and none of them claims a skill: all Lua, read as text (a WebAssembly script is
    not looked into: False)."""
    text = [files[s.path] for s in mod.scripts if s.language == "lua"]
    return len(text) == len(mod.scripts) and any(CAST_RE.search(t) for t in text) and not any(b"claim_skill" in t for t in text)


def _shot_notes(mod, env, files):
    """What the Mod Loader says of the shots of the mod's skills."""
    skills, out = env.has(SKILL_SHOTS), []
    if not mod.scripts:
        for i in mod.items:
            if i.shot:
                continue
            if i.kind == "martial":
                out.append("its martial art %s does nothing: a new one needs a script that makes its move" % i.id)
            elif i.kind in SHOT_KINDS and i.copy_of is None and i.slot != "enchant":
                out.append("its %s %s shoots nothing: it is a blank one, and the mod has no script that makes its shot" % (i.kind, i.id))
            elif i.kind in SHOT_KINDS and i.copy_of is not None and not skills:
                out.append("its %s %s shoots nothing: this OpenHoD build doesn't have %s" % (i.kind, i.id, SKILL_SHOTS))
    elif skills and files is not None and _hears_casts_only(mod, files):
        names = [i.id for i in mod.items if shot_of(i, skills)]
        if names:
            out.append("its %s fire%s the game's own shot too: the mod's scripts hear casts and claim none (hod.claim_skill)"
                       % (", ".join(names), "" if len(names) > 1 else "s"))
    return out


def _shanoa_weapons(mod):
    """The mod's weapons that Shanoa, or a character of the mod on her moves, may use by this mod."""
    mine = [c.equips for c in mod.characters if c.host.name == SHANOA]
    mine += [c.equips for c in mod.character_changes if c.character.name == SHANOA]
    started = {r.uuid for c in mod.characters if c.host.name == SHANOA for r in c.start.values()}
    named = {r.uuid for e in mine if e for r in e.items} | started
    every = any("weapon" in e.kinds for e in mine if e)
    return [i for i in mod.items if i.kind == "weapon" and (every or i.uuid in named)]


def _unusable(mod):
    """The mod's items no character of the mod or of the game may use (shareditems clears the copied row's own list): only
    what an "equips" names, and what a character starts with or learns."""
    may, kinds = set(), set()
    for c in mod.characters + mod.character_changes:
        may |= {r.uuid for r in c.equips.items} if c.equips else set()
        kinds |= set(c.equips.kinds) if c.equips else set()
    for c in mod.characters:
        may |= {r.uuid for r in tuple(c.start.values()) + tuple(c.skill_list)}
    return [i for i in mod.items if itemslots.KINDS[i.kind].mask is not None and i.uuid not in may and i.kind not in kinds]


def _notes(mod, env):
    out = []
    if any(i.glyph is not None for i in mod.items) and not env.has(GLYPHS):
        out.append("its weapons' \"glyph\" is not used: this OpenHoD build doesn't have %s" % GLYPHS)
    for i in _shanoa_weapons(mod):
        glyph = is_glyph(i)
        if glyph and not mod.scripts and not shot_of(i, False):
            out.append("its weapon %s shoots nothing when Shanoa uses it: only a copy of one of her weapon glyphs has a shot "
                       "without a script" % i.id)
        elif glyph is False and i.art is None and (i.copy_of is None or i.copy_of.name != SHANOA_RAPIER):
            out.append("its weapon %s hits nothing when Shanoa uses it: it has no art of its own, and the game's has none for her"
                       % i.id)
    if (mod.chests or mod.drops) and not env.has(LOOT):
        out.append("its chests and drops stay the game's: this OpenHoD build doesn't have %s" % LOOT)
    if mod.looks and not env.has(LOOKS):
        out.append("its extra colors and sprites are left out: this OpenHoD build doesn't have %s" % LOOKS)
    for ref in {k.character.uuid: k.character for k in mod.looks if k.character.source == "game"}.values():
        n = _host_dlc(ref)
        if n and not env.dlc(n):
            out.append("its looks of %s are left out: %s is not installed" % (ref, _dlc_text(n)))
    for c in mod.characters:
        if c.motions and not c.scripts:
            out.append("the motions of its character %s are not used: only a character with a script has them" % c.id)
    lost = {}
    for e in mod.characters + mod.character_changes:
        for r in e.equips.items if e.equips else ():
            lost.setdefault(item_dlc(r), {})[str(r)] = None
    for e in mod.chests + mod.drops:
        lost.setdefault(item_dlc(e.item), {})[str(e.item)] = None
    for i in mod.items:
        for a in (i.art, i.icon):
            if a is not None and a.source == "game":
                lost.setdefault(item_dlc(a.ref), {})[str(a.ref)] = None
        if i.chests_like and item_dlc(i.chests_like) and not env.dlc(item_dlc(i.chests_like)):
            out.append("its item %s is in no chest by chance: %s, whose chests it shares, needs %s" % (
                i.id, i.chests_like, _dlc_text(item_dlc(i.chests_like))))
    for n, names in lost.items():
        if n and not env.dlc(n):
            out.append("%s %s missing: %s is not installed" % (", ".join(names), "are" if len(names) > 1 else "is", _dlc_text(n)))
    idle = [i.id for i in _unusable(mod)]
    if idle:
        out.append("nobody can use its item%s %s unless another mod's character does: name %s in the \"equips\" of a character" % (
            "s" if len(idle) > 1 else "", ", ".join(idle), "them" if len(idle) > 1 else "it"))
    return out


# ------------------------------------------------------------------ the shared package as it is installed
def shared_folders(content_root):
    """[folder path] of the packages in the content folder that are the shared one (more than one only after a mishap)."""
    if not content_root:
        return []
    dup = []
    e = modpackage.installed(content_root, dup).get((SHARED_ID, SHARED_PACKAGE))
    if e is None:
        return []
    out = [e["folder"]]
    for d in dup:
        try:
            with open(os.path.join(d["folder"], "mod.json"), encoding="utf-8") as f:
                if json.load(f).get("hodmod") == SHARED_ID:
                    out.append(d["folder"])
        except (OSError, ValueError, AttributeError):
            continue
    return out


def installed_numbers(folder):
    """{item uuid: (kind, index, id)} an installed shared package gives its items (IDS_FILE), {} when it can't be read."""
    out = {}
    try:
        with open(os.path.join(folder, IDS_FILE), encoding="utf-8") as f:
            for e in json.load(f)["items"]:
                at = itemslots.index_of_id(e["id"])
                if at is not None:
                    out[identity.parse(e["uuid"])] = at + (e["id"],)
    except (OSError, ValueError, KeyError, TypeError):
        return {}
    return out


def select_voices(folder):
    """{character uuid: {"bank": the .xsb's path, "cue", "cue_ja"}} of an installed shared package (its mod.json)."""
    try:
        with open(os.path.join(folder, "mod.json"), encoding="utf-8") as f:
            got = json.load(f).get("select_voice")
        return {u: dict(v) for u, v in got.items() if v["bank"] and v["cue"]}
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return {}


def mod_sounds(folder):
    """{mod uuid: {sound id: the .xsb's path}} of an installed shared package (its mod.json)."""
    try:
        with open(os.path.join(folder, "mod.json"), encoding="utf-8") as f:
            got = json.load(f).get("sounds")
        return {u: {k: str(b) for k, b in v.items()} for u, v in got.items()}
    except (OSError, ValueError, TypeError, AttributeError):
        return {}


def taken_numbers(registry, tables, declared=(), more=None):
    """{kind: {index}} no format 2 item may have (plan 2.3): registry (itemslots.Registry, after the format 1 items got their
    numbers: mods that are off and pins of mods that moved count too), tables (itemslots.disk_tables without the shared
    package), declared ([(kind, first, count, target)] of the format 1 mods that are on) and more ({kind: {index}})."""
    out = {k: set(tables.get(k, ())) | set((more or {}).get(k, ())) | set(registry.get(k, {}).values()) |
           set((getattr(registry, "former", None) or {}).get(k, {}).values()) | itemslots.LEGACY.get(k, set()) |
           itemslots.RESERVED.get(k, set()) | set(itemslots.SEED.get(k, {}).values()) for k in itemslots.KINDS}
    for kind, first, count, _t in declared:
        out[kind] |= set(range(first, first + count))
    return out


def make_numbers(mods, taken, stack, ext=True):
    """({item uuid: (kind, index, id)}, {mod uuid: why it got none}) for `mods` (hodmod2.Mod) in load order: the one place that
    asks shareditems for numbers."""
    from . import shareditems
    b = shareditems.build(
        mods, taken, shareditems.rowsource(stack.original),
        {lang: stack.original(itemslots.bank_target(itemslots.BASE, lang)) for lang in itemslots.LANGS},
        stack.original(itemslots.table_target("martial", itemslots.BASE)), ext=ext)
    ids = {m.uuid: (m.id or m.title) + ": " for m in mods}
    return b.numbers, {u: why[len(ids[u]):] if why.startswith(ids[u]) else why for u, why in zip(b.refused, b.problems)}


# ------------------------------------------------------------------ one scan
class Start:
    """The format 2 mods of one scan. mods: every readable mod, [(hodmod.Patch, on)] in load order; left_out: the uuids an
    earlier pass of the scan found can't be on.
    why {mod uuid: reason} and notes {mod uuid: [text]}: readiness, of every format 2 mod, on or off.
    errors {mod uuid: reason}: the mods that are on and can't be, for a clash or their numbers: a format 1 mod too, when a
    format 2 mod above it has one of its items or characters.
    out: the uuids of the mods on that take no item number and no character this start (an unfit mod never moves another's).
    voices: the characters whose select voice plays. from_package: the numbers are those of the installed package. tags: each
    numbered item's file tag (item_tags). select: {character uuid: {"bank", "cue", "cue_ja"}}, the select voices in the
    installed package. sounds: {mod uuid: {sound id: its bank's path}}, the mods' sound banks in it."""

    def __init__(self, env, mods, left_out=frozenset()):
        self.env, self.why, self.notes, self.errors = env, {}, {}, {}
        self.voices, self.from_package, self.tags, self._taken = set(), False, {}, None
        self.select, self.sounds, self._martial = {}, {}, set()
        self._apart = format1_characters([p.m for p, on in mods if on])
        for p, _on in mods:
            if p.m.get("mod2"):
                try:
                    self.why[p.uuid], self.notes[p.uuid] = readiness(p.m["mod2"], env, p.m.get("mod2_problem"), p.files)
                except Exception as e:  # noqa: BLE001  (only this mod is broken: the others are listed, removed and started as ever)
                    self.why[p.uuid], self.notes[p.uuid] = "one of its files is damaged (%s: %s)" % (type(e).__name__, e), []
        self.on = [p for p, on in mods if on and p.uuid not in left_out and not self.why.get(p.uuid)]
        self._claims()
        self._sounds()
        self.out = frozenset([p.uuid for p, on in mods if on and self.why.get(p.uuid)] + list(self.errors))
        self.on = [p for p in self.on if p.uuid not in self.errors]
        self._voices()

    def _claims(self):
        """One item or character in two mods, at least one of them of format 2: the lower mod is refused. (Two format 1 mods:
        itemslots.assign and charmodules.enable say so.)"""
        first = {}
        for p in self.on:
            mine = claimed(p.m)
            hit = next((u for u in mine if u in first and (p.m.get("mod2") or first[u][0].m.get("mod2"))), None)
            if hit:
                q, _n = first[hit]
                self.errors[p.uuid] = "its %s is also in %s, which is above it: only one of the two can be on" % (
                    mine[hit], q.m["title"])
                continue
            for u, n in mine.items():
                first.setdefault(u, (p, n))

    def _banks(self):
        """The sound banks of the format 1 mods that are on."""
        return {s["xsb"].lower() for p in self.on if not p.m.get("mod2") and p.uuid not in self.errors
                for s in ((p.m.get("behaviour") or {}).get("assets") or {}).get("sounds") or ()}

    def _sounds(self):
        """An older build's script engine holds SOUND_BANKS banks, and refuses the mod whose bank finds no place: said here
        instead. One with behaviourmod.GROWN_FEATURE holds any number."""
        if self.env.has(behaviourmod.GROWN_FEATURE):
            return
        used = len(self._banks())
        for p in self.on:
            n = len(p.m["mod2"].sounds) if p.m.get("mod2") and p.uuid not in self.errors else 0
            if n and used + n > SOUND_BANKS:
                self.errors[p.uuid] = "it has %d sound bank%s for its scripts, and the mods above it leave room for %d of the %d " \
                                      "this OpenHoD build holds" % (n, "" if n == 1 else "s", max(0, SOUND_BANKS - used), SOUND_BANKS)
            else:
                used += n

    def _voices(self):
        """Every character with a select voice, on a build that plays them itself (SELECT_VOICE).
        Older builds: the first SELECT_VOICES characters with a script and a select voice have it, fewer when mods that are on
        have sound banks of their own; a note for the mods of the others. (The script engine plays it, so a character
        without a script has none; it refuses a whole mod whose bank finds no place.) A voice in one of its mod's "sounds" takes no
        place of its own."""
        mods = [p for p in self.on if p.m.get("mod2")]
        grown = self.env.has(behaviourmod.GROWN_FEATURE)   # (room for any number)
        most = float("inf") if grown else max(0, SELECT_VOICES - len(self._banks()) - sum(len(p.m["mod2"].sounds) for p in mods))
        free = 0   # (voices that take no place)
        for p in mods:
            mod = p.m["mod2"]
            room = float("inf") if grown else behaviourmod.MAX_BANKS - len(mod.sounds)   # (an older engine's limit for one mod)
            shared = {s.art for s in mod.sounds}
            for c in mod.characters:
                v = c.voice
                if c.select_voice is None and (v is None or v.source != "folder" or not any(
                        n.lower() == v.path.lower() + "select.wav" for n in p.files)):
                    continue
                own = c.select_voice is None or c.select_voice.art not in shared
                if self.env.has(SELECT_VOICE):
                    self.voices.add(c.uuid)
                elif not c.scripts:
                    self.notes[p.uuid].append("its character %s has no voice on Character Select: only a character with a "
                                              "script has one" % c.id)
                elif not own:
                    self.voices.add(c.uuid)
                    free += 1
                elif room <= 0:
                    self.notes[p.uuid].append("its character %s has no voice on Character Select: this OpenHoD build has room for "
                                              "%d sound banks in one mod" % (c.id, behaviourmod.MAX_BANKS))
                elif len(self.voices) - free < most:
                    self.voices.add(c.uuid)
                    room -= 1
                else:
                    self.notes[p.uuid].append("its character %s has no voice on Character Select: there is room for %d with "
                                              "the mods that are on, and mods above it have them" % (c.id, most))

    def number(self, slots, registry, stack, declared=(), ext=True):
        """The items of the format 2 mods that are on, put in slots (itemslots.Slots, after the format 1 items and their host
        packages: these have no segment, their tables are the shared package's). registry() -> (the start's
        itemslots.Registry, why it can't be used or ""), asked only when there are items. declared: taken_numbers'. A mod
        that gets no number has its reason in slots.errors."""
        for u, why in self.errors.items():
            slots.mod_error(u, why)
        itemslots.drop_errors(slots)
        mods = [p for p in self.on if p.m.get("mod2") and p.uuid not in slots.errors]
        shared = shared_folders(stack.dlc_root) if mods else []
        self.select = select_voices(shared[0]) if shared else {}
        self.sounds = mod_sounds(shared[0]) if shared else {}
        self.tags = self._file_tags(mods)   # (made again below without the mods that get no number)
        if not any(p.m["mod2"].items for p in mods):
            return
        reg, bad = registry()
        bad = bad or ("" if stack.game_data else "the game's data folder was not found")
        if bad:
            for p in mods:
                if p.m["mod2"].items:
                    slots.mod_error(p.uuid, "it adds items, and " + bad)
            return
        tables = itemslots.disk_tables(stack.dlc_root, [os.path.basename(f) for f in shared])
        more = {}
        for kind, index in slots.at.values():
            more.setdefault(kind, set()).add(index)
        self._taken = (reg, list(declared), more)
        taken = taken_numbers(reg, tables, declared, more)
        self._martial = taken["martial"]
        wanted = {i.uuid: i.kind for p in mods for i in p.m["mod2"].items}
        numbers, refused = installed_numbers(shared[0]) if shared else {}, {}
        self.from_package = bool(numbers) and all(
            u in numbers and numbers[u][0] == k and numbers[u][1] not in taken[k] for u, k in wanted.items())
        if not self.from_package:
            numbers, refused = make_numbers([p.m["mod2"] for p in mods], taken, stack, ext)
        for p in mods:
            if p.uuid in refused:
                slots.mod_error(p.uuid, refused[p.uuid])
                continue
            slots.mod_ids[p.uuid] = p.id
            for i in p.m["mod2"].items:
                slots.at[i.uuid], slots.owner[i.uuid] = numbers[i.uuid][:2], p.uuid
                slots.items[i.uuid] = {"id": i.id, "kind": i.kind, "slot": i.slot, "motion": i.motion,
                                       "menu_category": i.menu_category, "glyph": i.glyph, "shot_of": shot_of(i, self.env.has(SKILL_SHOTS)),
                                       "shot": {"type": itemslots.SHOT_TYPE[i.kind], "module": p.uuid, "own": i.shot}
                                       if i.shot else None, "mod2": True}
        self.tags = self._file_tags([p for p in mods if p.uuid not in refused])

    def _file_tags(self, mods):
        """The tags of what these mods' files are named by, as sharedpack.plan gives them (tags_of)."""
        from . import sharedpack
        return sharedpack.tags_of([p.m["mod2"] for p in mods], self._apart)

    def martial_files(self, slots, read, original, on_ids):
        """{target: bytes}: the game's martial arts table and text with the martial arts of the format 2 mods that are on
        (on_ids), {} without any. The other items' tables are in the shared package, but the game has no package table of
        this kind. read(target): the files as the format 1 mods and their items leave them; original: the game's own.
        Raises itemslots.ItemError, also when a number here isn't the one this start gave the item (slots)."""
        from . import shareditems
        mods = []
        for p in self.on:
            mine = tuple(i for i in p.m["mod2"].items if i.kind == "martial") if p.m.get("mod2") and p.uuid in on_ids else ()
            if mine:
                mods.append(dataclasses.replace(p.m["mod2"], items=mine, characters=()))
        if not mods:
            return {}
        b = shareditems.build(mods, {"martial": self._martial}, shareditems.rowsource(original),
                              {lang: read(itemslots.bank_target(itemslots.BASE, lang)) for lang in itemslots.LANGS},
                              read(itemslots.table_target("martial", itemslots.BASE)))
        if b.refused:
            raise itemslots.ItemError("; ".join(b.problems))
        bad = next((i for m in mods for i in m.items if slots.at.get(i.uuid) != b.numbers[i.uuid][:2]), None)
        if bad is not None:
            raise itemslots.ItemError("%s is martial art %s in the mods' package and %d in the game's table, which another "
                                      "mod changes" % (bad.id, (slots.at.get(bad.uuid) or (None, "none"))[1],
                                                       b.numbers[bad.uuid][1]))
        out = {itemslots.bank_target(itemslots.BASE, lang): data for lang, data in b.martial["banks"].items()}
        return dict(out, **{itemslots.table_target("martial", itemslots.BASE): b.martial["table"]})

    def taken_now(self, dlc_root):
        """taken_numbers with the packages as they are installed now (a sync: the format 1 mods' packages were just put
        right), {} when this scan had no items to number."""
        if self._taken is None:
            return {}
        reg, declared, more = self._taken
        shared = [os.path.basename(f) for f in shared_folders(dlc_root)]
        return taken_numbers(reg, itemslots.disk_tables(dlc_root, shared), declared, more)


def claimed(m):
    """{uuid: what it is} of the items and characters a parsed manifest (of either form) adds."""
    items = [(i.uuid, i.id) for i in m["mod2"].items] if m.get("mod2") else \
        [(i["uuid"], i["id"]) for i in m.get("item_slots") or []]
    return dict([(u, "item %s" % n) for u, n in items] + [
        (c["uuid"], "character %s" % (c.get("name") or identity.short(c["uuid"]))) for c in m.get("characters") or []] + [
        (e.uuid, "enemy %s" % e.id) for e in (m["mod2"].enemies if m.get("mod2") else ())])


def check(p, start, slots=None, seats=None, **made):
    """How a format 2 mod fits, as hodmod.check gives it: {status, reason, build, family, plan, tested}. slots, seats: this
    start's, for a mod that is on (None: off, or left out of this pass). plan["mod2"] = {"select_voice": [character uuid],
    "loot": bool, "voice_banks": [.xsb path]}; plan["behaviour"]: the script engine's rows, items, characters and, with art, "assets"."""
    mod, env = p.m["mod2"], start.env
    res = {"status": "incompatible", "reason": start.why[p.uuid], "build": "hodfork" if env.fork else None,
           "family": FAMILIES[0] if env.fork else None, "plan": None}
    if res["reason"]:
        return res
    plan = dict({"early": [], "early_lib": [], "modules": {}, "overlays": [], "features": [f["id"] for f in p.m["features"]],
                 "stage_time": False, "survival_arena": False, "settings": {}, "make_params": {}},
                **{k: dict(v) for k, v in _NO_FILES.items()})
    plan["mod2"] = {"select_voice": [c.uuid for c in mod.characters if c.uuid in start.voices],
                    "loot": bool(mod.chests or mod.drops) and env.has(LOOT),
                    # (its characters' own sound banks, the select voices' too, for hodmods.mod_voices)
                    "voice_banks": sorted(set((start.sounds.get(mod.uuid) or {}).values()) | {
                        start.select[c.uuid]["bank"] for c in mod.characters if c.uuid in start.select})
                    if mod.characters else []}
    if p.m["text_keys"]:
        plan["fork_text_keys"] = True
    if mod.levels.time_limit:   # (the start writes kinds\stage_time.txt from the chapters: modloader._stage_time_text)
        plan["fork_stage_time"] = True
    if mod.characters and getattr(seats, "seatless", False):
        gone = next((c for c in mod.characters if c.uuid not in seats.owner), None)
        if gone:
            return dict(res, reason="its character %s is not on this start" % gone.id)
        us = [c.uuid for c in mod.characters]
        plan["seatless"] = {u: seats.templates.get(u) for u in us}
        plan["seatless_bases"] = {u: seats.base_of(u) for u in us}
        plan["seatless_items"] = {u: list(seats.equip_items.get(u) or []) for u in us}
    if slots is not None:
        why = _other_mods(mod, slots)
        if why:
            return dict(res, reason=why)
    if p.m["behaviour"] and p.m["behaviour"]["scripts"] and slots is not None:   # (a kinds-only block: no scripts)
        try:
            plan["behaviour"] = _behaviour_plan(p, start, slots, seats)
        except behaviourmod.BehaviourError as e:
            return dict(res, reason="its scripts can't run: %s" % e)
    notes = []
    if mod2files.makes(p) and made.get("stack") is not None:   # (made: mod2files.make's stack, chosen, packages, reader, record)
        from . import hodmod
        try:
            notes = mod2files.make(p, plan, **made)
        except hodmod.PatchError as e:
            return dict(res, reason=str(e))
        except hodmod.NeedsResources:
            return dict(res, status="needs-files", reason="needs files from your own copy of another game: choose them in its "
                                                          "settings (the gear)")
    if notes:   # (hodmod.check's words for the same)
        fine = all(hodmod.STACKED_RE.search(n) for n in notes)
        notes[-1] += ": the result was checked for its structure only, which is usually enough; if this mod misbehaves, try it " \
                     "without the other mod" if fine else ": it may still not work"
    res.update(status="potential" if notes else "compatible", plan=plan, tested=False,
               reason="; ".join(start.notes[p.uuid] + notes) or "runs on this OpenHoD build (not yet tested in the game)")
    return res


def _other_mods(mod, slots):
    """Why a character can't start with or learn another mod's item, or None."""
    from . import hodmod2
    for c in mod.characters:
        for slot, r in list(c.start.items()) + [(None, r) for r in c.skill_list]:
            if r.source != "mod":
                continue
            what = "its character %s %s %s" % (c.id, "starts with" if slot else "learns", r.name or identity.short(r.uuid))
            at = slots.at.get(r.uuid)
            if at is None:
                return "%s, an item of a mod that is not on" % what
            own = slots.items[r.uuid].get("slot")
            if slot and (slot not in hodmod2.DECLARED_SLOT[own] if own else at[0] not in hodmod2.SLOT_KINDS[slot]):
                return "%s, a %s that doesn't go in %s" % (what, at[0], slot)
        for x in c.commands:
            if isinstance(x.ask, hodmod2.Ref) and x.ask.source == "mod":
                at = slots.at.get(x.ask.uuid)
                if at is None or at[0] != "martial":
                    return "a typed command of its character %s asks for %s, %s" % (c.id, x.ask.name or identity.short(x.ask.uuid), (
                        "an item of a mod that is not on" if at is None else "a %s, and no martial art" % at[0]))
    return None


def _behaviour_plan(p, start, slots, seats):
    """This start's numbers for the mod's script block, as hodmod.check's plan["behaviour"]."""
    mod, b = p.m["mod2"], p.m["behaviour"]
    at = {i.id: slots.info(i.uuid) for i in mod.items}
    # (a skill nobody claims is refused, but a copy that fires its original's shot is cast as the game's own skills are, and a
    #  weapon that is no glyph strikes by itself: refused, its swing would not come out)
    fires = {i.id for i in mod.items if i.shot or start.env.has(SKILL_SHOTS) and shot_of(i, True) or
             i.kind == "weapon" and not (_glyph_row(i) if is_glyph(i) is None else is_glyph(i))}
    rows = {True: [], False: []}
    for name, n in at.items():
        if itemslots.KINDS[n["kind"]].cast:
            rows[name in fires].append((itemslots.KINDS[n["kind"]].cast, n["index"]))
    rows = behaviourmod.merge_rows([(k, n, True) for k, n in rows[True]], rows[False])
    chars = None
    if b.get("characters"):
        # ("base": the address of its module, which only a fixed one has)
        chars = {name: dict({"uuid": r["character"], "name": r.get("name")},
                            **({} if getattr(seats, "anywhere", False) else
                               {"base": seats.base_of(r["character"]) if seats is not None else None}),
                            **dict(behaviourmod.host_keys(r))) for name, r in b["characters"].items()}
    api, own = behaviourmod.API, None
    if start.env.has(SCRIPTS):   # (else api 1: readiness took only scripts that mean the same in both)
        api, own = behaviourmod.VALUES_API, mod.uuid.replace("-", "").lower()
        # (a script a game character lists hears that character's player: an entry of its UUID and scripts alone)
        for c in mod.character_changes:
            if c.scripts:
                chars = chars or {}
                name = next(n for n in itertools.chain(("game-" + c.character.name,), (
                    "game-%s-%d" % (c.character.name, k) for k in itertools.count(2))) if n not in chars)
                chars[name] = {"uuid": c.character.uuid, "scripts": list(c.scripts)}
    commands = commands_data(mod, lambda u: slots.at[u][1])
    if not b.get("assets") and any(i.kind == "weapon" and i.art is not None and i.art.source != "game" for i in mod.items):   # (the data file: sprite_data)
        b = dict(b, assets={"sprites": [], "sounds": [], "textures": []})
    size = behaviourmod.fits(dict(b, api=api, mod_uuid=own, characters_data=chars, commands_data=commands), rows, items=bool(at))
    out = {"commands": commands, "size": size, "api": api, "mod_uuid": own, "rows": rows, "items": at or None, "characters": chars, "motions": [], "textures": None,
           "item_rows": [(n["type"], n["index"]) for n in at.values() if n["kind"] == "consumable"]}
    made = start.sounds.get(mod.uuid) or {}
    sounds = [{"id": s.id, "xsb": made[s.id], "xwb": made[s.id][:-4] + ".xwb"} for s in mod.sounds if s.id in made]
    # (the select voices: none here on a build that plays them from the package's mod.json)
    for c in mod.characters if not start.env.has(SELECT_VOICE) else ():
        v = start.select.get(c.uuid) if c.uuid in start.voices and c.id in (chars or {}) else None
        if v:   # (its bank is one of the mod's sound banks: bh_character_api.h char_select_voice)
            bank = next((s for s in sounds if s["xsb"].lower() == v["bank"].lower()), None)   # (one of the mod's "sounds")
            if bank is None:
                ids = {s["id"] for s in sounds} | {s.id for s in mod.sounds}
                bank = {"id": next(n for n in ("select-voice-%d" % k for k in itertools.count(1)) if n not in ids),
                        "xsb": v["bank"], "xwb": v["bank"][:-4] + ".xwb"}
                sounds.append(bank)
            chars[c.id]["select_voice"] = dict({k: v[k] for k in ("cue", "cue_ja") if v.get(k)}, bank=bank["id"])
    sprites = sprite_data(mod, start.tags)
    if b.get("assets") or sounds or sprites:
        out["assets"] = dict(b.get("assets") or {"textures": []}, sounds=sounds, sprites=sprites)
    return out
