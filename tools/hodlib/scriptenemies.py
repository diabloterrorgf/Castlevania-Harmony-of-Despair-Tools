"""Enemies made from scratch as data and script (docs/research/SCRIPT_ENEMIES_PLAN.md step 7): how one travels in a level, a
chapter, a share pack or a mod, and how an install makes it. OpenHoD has the body of such an enemy built in, so there is no
code of any kind in a file: pictures, a description and a Lua text.

The old way (ownkind.py: Xbox code and a library, built by its author's PC) still runs on the PC that built it, until it goes.

A level's custom enemy {"base": "own", "own": {"name": "DLL_XXXXX", ...}} has its whole description in "own" too:

  "def": {"v": 1,
          "own": its own section (ownedit.py: pictures by name, frames, boxes, animations, shots, behaviour), without what
                 only a build needs (guest addresses, shot ids),
          "lua": its script; left out: it stands still}

  describe(e)        that, of an enemy of the library
  complete(project)  the level with the description in every enemy made from scratch that the library has as the level uses it
  clean(...)         one from a file, checked
  stage(...)         into a built package: its pictures in data/enemy/own/<name>/source/, the rest in the recipe
  finalize_one(...)  on install: its sprites (drawn here, from the author's pictures and the player's own game or ROM), its
                     script, sounds, portrait and record, and its entry in the package's openhod_enemies.json
"""
import hashlib
import json
import math
import os
import re
import shutil
import struct
import time
import types

from . import customenemies as ce
from . import identity, safejson

FEATURE = "script-enemies"      # (what an OpenHoD build with the body lists in its stamp: host.h kFeatures)
VERSION = 1
FILE = "openhod_enemies.json"
STAGE_DIR = "data/enemy/own"    # (as ownkind's: a .hodchapter carries it)
SCRIPT, WASM = "ai.lua", "ai.wasm"
BUILD_ONLY = ("image_base", "shot_base", "shot_id")
NEEDS_GAME = "%s was made from scratch and runs on its script: it needs a newer OpenHoD"
NEEDS_FALL = "%s has a projectile that falls, comes after the player, waits or has a strength of its own: it needs a newer OpenHoD"
NEEDS_THING = "%s is an object to pick up, throw or break: it needs a newer OpenHoD"
NEEDS_DEATH = "%s has a death animation: it needs a newer OpenHoD"
NEEDS_LETS_GO = "%s lets go other enemies: it needs a newer OpenHoD"
NEEDS_PARTS = "%s has parts of its own that move: it needs a newer OpenHoD"
NEEDS_ENDS = "%s lets go enemies that end with it: it needs a newer OpenHoD"
NEEDS_BRAKES = "%s has a projectile that brakes ahead: it needs a newer OpenHoD"
NEEDS_STRUCK = "%s has a projectile that a player's weapon treats in its own way: it needs a newer OpenHoD"
NEEDS_SHOT_ENDS = "%s has a projectile that ends with it: it needs a newer OpenHoD"
NEEDS_ELEMENT = "%s hurts with an element (fire, ice, poison or another): it needs a newer OpenHoD"
LUA_ID_RE = re.compile(r"\bhod\.enemy\s*(?:\(\s*)?[\"']([^\"'\n]+)[\"']")
ID_RE = re.compile(r"[a-z][a-z0-9_-]*\Z")
STEM_CHARS = "0123456789abcdefghijklmnopqrstuvwxyz"


class ScriptEnemyError(ce.CustomEnemyError):
    pass


def supported(exe=None):
    """Whether the game (the tools' own one, or that at `exe`) runs enemies from their script."""
    from . import toolcaps
    return toolcaps.has_feature(FEATURE, exe)


# Imported enemies whose script floats though they stand, sit or sleep on something at the start (the imported enemies' lead, 29 Dec 2026,
# tried in the original's own code): on
# the floor as ever. (table, enemy) of own["rom"]; only as imported: one with a script of the player's own goes by that script
STAND = {("ooe", n) for n in ("gargoyle", "jersey_devil", "scarecrow", "decarabia", "draculina", "owl", "peeping_eye", "bugbear")}


def hangs(own, lua):
    """Whether it starts in the air where a level puts it (openhod_enemies.json "hangs"), not on the floor under it."""
    from . import luaenemy
    rom = own.get("rom") or {}
    return bool(own["move"]["gravity"] and luaenemy.hangs(lua) and not ("local FLIES = " in lua and (rom.get("table"), rom.get("enemy")) in STAND))


def needs(own, lua=None, wasm=None):
    """[(the feature the game must list, what is said without it)] of an enemy's own section and script."""
    from .scratch import ownedit
    return [(f, text) for f, text, on in (
        (ownedit.FALL_FEATURE, NEEDS_FALL, ownedit.shots_fall(own) or waits(lua, wasm)),   # (the same OpenHoD knows both)
        (ownedit.BRAKES_FEATURE, NEEDS_BRAKES, ownedit.shots_brake(own)), (ownedit.STRUCK_FEATURE, NEEDS_STRUCK, ownedit.shots_struck(own)),
        (ownedit.SHOT_ENDS_FEATURE, NEEDS_SHOT_ENDS, ownedit.shots_end_with_it(own)), (ownedit.ELEMENT_FEATURE, NEEDS_ELEMENT, ownedit.has_element(own)),
        (ownedit.DEATH_FEATURE, NEEDS_DEATH, ownedit.shows_death(own)), (ownedit.LETS_GO_FEATURE, NEEDS_LETS_GO, bool(own.get("lets_go"))), (ownedit.PARTS_FEATURE, NEEDS_PARTS, bool(own.get("parts"))),
        (ownedit.ENDS_FEATURE, NEEDS_ENDS, any(isinstance(r, dict) and r.get("ends_with_parent") for r in own.get("lets_go") or ()))) if on]


def def_of(e):
    """The description a level's or recipe's custom enemy carries, or None."""
    own = e.get("own") if isinstance(e, dict) and e.get("base") == ce.OWN_BASE else None
    d = own.get("def") if isinstance(own, dict) else None
    return d if isinstance(d, dict) else None


# ------------------------------------------------------------------ an enemy of the library
def _slug(name):
    s = re.sub(r"[^a-z0-9]+", "_", str(name or "").lower()).strip("_")
    return s if s and s[0].isalpha() else "enemy"


def script_id(lua, name=""):
    """What the script calls the enemy, hod.enemy("snort"): the name the game's file has to give it."""
    m = LUA_ID_RE.search(lua or "")
    return m.group(1) if m else _slug(name)


def patrol_lua(own, sid):
    """The built-in patrol (walker.Patrol) as a script."""
    from . import enemylua
    from .scratch import walker
    p, names = walker.Patrol(**own["move"]["patrol"]), enemylua.anim_names([a["name"] for a in own["anims"]])
    num = lambda v: "%g" % v   # noqa: E731
    if p.ledges == "turn":
        walk = ["    me:patrol(%s)   -- turns around at walls and ledges" % num(p.speed)]
    else:
        walk = ["    if me:wall_ahead() then me:turn() end", "    me:walk_forward(%s)   -- walks off ledges" % num(p.speed)]
    out = ["-- Walks up and down" + (" and stops now and then" if p.pause_chance else ""), "local enemy = hod.enemy(%s)" % json.dumps(sid)] + \
        (['enemy.first = "walk"'] if p.pause_chance else []) + ["", "enemy.states.walk = {", '  on_enter = function(me) me:play("%s") end,' % names[p.walk], "  each_frame = function(me)"] + walk
    if p.pause_chance:
        out += ['    if me:random_int(1, 1000) <= %d then return "pause" end' % p.pause_chance]
    out += ["  end,", "}"]
    if p.pause_chance:
        out += ["", "local pauses = {%s}   -- seconds" % ", ".join(num(v) for v in p.pauses), "", "enemy.states.pause = function(me)", "  me:stop()",
                '  me:play("%s")' % names[p.idle], "  me:wait(pauses[me:random_int(1, #pauses)])", '  return "walk"', "end"]
    return "\n".join(out) + "\n"


def lua_of(own, ai, name, sounds):
    """The script of an enemy made from scratch: its Lua, or its AI in the old language as Lua (enemylua.py), or its built-in
    patrol as one; None: it stands still. Raises ScriptEnemyError, in words for its author."""
    from . import enemyai, enemylua
    think = own["move"]["think"]
    if think == "idle":
        return None
    if think == "patrol":
        return patrol_lua(own, _slug(name))
    if not isinstance(ai, dict) or ai.get("mode", "original") == "original":
        raise ScriptEnemyError("%s: its behaviour is \"my AI\" but it has no AI" % name)
    if ai.get("level") == "lua":
        return str(ai.get("lua") or "")
    try:
        return enemylua.convert(enemyai.to_script(ai), _slug(name), enemylua.anim_names([a["name"] for a in own["anims"]]), sounds, None,
                                {s["name"]: (11, 0) for s in own.get("shots") or ()} or None, whole=ai.get("level") == "timeline").lua
    except enemyai.ScriptError as ex:
        raise ScriptEnemyError("%s: its AI has a problem (%s): fix it in the Enemy Maker" % (name, ex))


_runs = {}


def script_runs(own, ai, name, sounds):
    """Whether the game runs this AI from its script, also where the old way (aicomp) can't compile it."""
    from . import luaast
    if not supported():
        return False
    key = repr((ai, name, list(sounds), [a.get("name") for a in own["anims"]], [s.get("name") for s in own.get("shots") or ()], own["move"], own.get("lets_go"), own.get("parts")))
    got = _runs.pop(key, None)   # (kept: the library asks for each of its enemies whenever it is read)
    if got is None:
        try:
            lua = lua_of(dict(own, move=dict(own["move"], think="ai")), ai, name, sounds)
            _text(lua, name)
            bad = [] if lua is None else problems(own, lua, name, sounds)
            if any(luaast.TOO_MUCH in t for t in bad):   # (it goes by time: the next look tries again)
                return False
            got = lua is not None and not bad
        except (ce.CustomEnemyError, TypeError, KeyError, ValueError, AttributeError):
            got = False
    _runs[key] = got
    while len(_runs) > 200:
        _runs.pop(next(iter(_runs)), None)
    return got


_checked = {}   # ({a script and the names it may use: [text]}: a heavy one takes seconds, and a level asks for each of its enemies more than once)


def problems(own, lua, name, sounds):
    """[text] of what keeps the script from running (enemychecks: its errors, not its warnings)."""
    from . import enemychecks, enemylua, luaast, luaenemy, soundnames
    if lua is None:
        return []
    kind = luaenemy.Kind(script_id(lua, name), enemylua.anim_names([a["name"] for a in own["anims"]]), list(sounds), [s["name"] for s in own.get("shots") or ()],
                         soundnames.known(), [], [r["name"] for r in own.get("lets_go") or ()], [p["name"] for p in own.get("parts") or ()])
    if not ID_RE.match(kind.id):
        return ['line 1: the name in hod.enemy("%s") has to be small letters, digits, _ and -, and start with a letter' % kind.id[:40]]
    key = hashlib.sha256(repr((lua, kind.id, list(kind.anims or ()), list(sounds), list(kind.shots or ()), kind.lets_go, kind.parts)).encode("utf-8", "surrogatepass")).digest()
    got = _checked.pop(key, None)
    if got is None:
        got = [("line %d: %s" % (p.line, p.text) if p.line else p.text) for p in enemychecks.check(lua, kind) if p.level == "error"]
        if any(luaast.TOO_MUCH in t for t in got):   # (it goes by time: never kept)
            return got
    _checked[key] = got
    while len(_checked) > 200:
        _checked.pop(next(iter(_checked)), None)
    return list(got)


def describe(e):
    """{"v", "own", "lua"} of an enemy made from scratch of the library (enemylib.load). Raises ScriptEnemyError: what it still
    lacks, in words for its author."""
    from .scratch import ownedit
    name = str(e.get("name") or e.get("id"))
    try:
        own = ownedit.validate(e.get("own"), name)
        sounds = ownedit.sound_names(e)
        ownedit.sound_spec(own, sounds, name)
    except (ownedit.OwnEditError, TypeError, KeyError) as ex:
        raise ScriptEnemyError(str(ex))
    _drawable(own, name)
    lua = lua_of(own, e.get("ai"), name, sounds)
    _text(lua, name)
    bad = problems(own, lua, name, sounds)
    if bad:
        raise ScriptEnemyError("%s: its script has a mistake (%s): fix it in the Enemy Maker" % (name, bad[0]))
    return _def(own, lua)


def _text(lua, name):
    """Refuse a script that is no text, or an endless one."""
    from . import enemyai
    if lua is None:
        return
    if not isinstance(lua, str):
        raise ScriptEnemyError("%s: its script is damaged" % name)
    if len(lua) > enemyai.MAX_LUA:
        raise ScriptEnemyError("%s: its script is too long (%d characters, at most %d)" % (name, len(lua), enemyai.MAX_LUA))
    if re.search(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", lua):   # (compiled Lua starts with \x1b; the engine takes text only, too)
        raise ScriptEnemyError("%s: its script is not a text: only Lua as text is taken" % name)


def _drawable(own, name):
    if not own["frames"]:
        raise ScriptEnemyError("%s has no frames yet" % name)
    if not own["anims"] or not all(a["keys"] for a in own["anims"]):
        raise ScriptEnemyError("%s needs at least one animation, each with a frame" % name)
    # what the game refuses, and then leaves the enemy out: said here, to its author
    for i, f in enumerate(own["frames"]):
        b = (f.get("boxes") or [None])[0]
        if b and (b[2] <= b[0] or b[3] <= b[1]):
            raise ScriptEnemyError("%s: the first box of its frame %d has no size: make it wider and higher, or remove it" % (name, i))
    for v in [s.get("sound") for s in own.get("shots") or ()] + list((own.get("sound_on") or {}).values()):
        if isinstance(v, int) and v >= 0x8000:
            raise ScriptEnemyError("%s: there is no game sound %d" % (name, v))


def _def(own, lua):
    return dict({"v": VERSION, "own": {k: v for k, v in own.items() if k not in BUILD_ONLY}}, **({} if lua is None else {"lua": lua}))


def why_not(e):
    """Why the enemy of the library a level's enemy comes from has no description to share ("" when it has one)."""
    from . import enemylib
    lib = e.get("library") if isinstance(e.get("library"), dict) else {}
    name = " ".join(str(e.get("name") or "it").split())[:40]
    try:
        have = enemylib.load(str(lib.get("id")))
    except enemylib.EnemyLibError:
        return "%s is not in your enemy library any more, and this level has only its old build" % name
    if have.get("kind") != "own" or not _same(lib, have):
        return "%s in your enemy library is another enemy" % name
    try:
        describe(have)
    except ce.CustomEnemyError as ex:
        return str(ex)
    if int(lib.get("version") or 0) != int(have.get("version") or 0):
        return "%s was changed in the Enemy Maker since: press Update from library in this level's Custom enemies" % name
    return ""


def _same(lib, have):
    a, b = lib.get("uuid"), have.get("uuid")
    return not (identity.is_uuid(a) and identity.is_uuid(b)) or identity.parse(a) == identity.parse(b)


def complete(project):
    """The level with "def" in each of its enemies made from scratch that has none yet and is the library's (same enemy, same
    version). The level itself is not changed; without anything to add it is given back as it is."""
    from . import enemylib
    ces = project.get("custom_enemies") if isinstance(project, dict) else None
    out = None
    for i, e in enumerate(ces if isinstance(ces, list) else []):
        if not isinstance(e, dict) or e.get("base") != ce.OWN_BASE or not isinstance(e.get("own"), dict) or def_of(e):
            continue
        lib = e.get("library") if isinstance(e.get("library"), dict) else {}
        try:
            have = enemylib.load(str(lib.get("id")))
            if have.get("kind") != "own" or not _same(lib, have) or int(lib.get("version") or 0) != int(have.get("version") or 0):
                continue
            d = describe(have)
        except (enemylib.EnemyLibError, ce.CustomEnemyError, TypeError, ValueError):
            continue
        out = out or list(ces)
        out[i] = dict(e, own=dict(e["own"], **{"def": d}))
    return with_let_go(dict(project, custom_enemies=out) if out else project)


_mod_rows = {}   # (a mod enemy's base -> (when read, its "lets_go", its UUID, whether it is a boss): placed_ids asks often)


def _of_mod(base):
    """(its "lets_go" rows, where it is made from scratch; its UUID; whether it is a boss) of an enemy that a mod brings
    ((None, None, False): another base, or not here)."""
    if not isinstance(base, str) or not base.startswith(ce.MOD_PREFIX):
        return None, None, False
    at, rows, uid, boss = _mod_rows.get(base, (None, None, None, False))
    if at is None or time.monotonic() - at > 2:
        try:
            k = ce.read_mod_enemy(base, need_module=False)
            rows, uid = (k["made"]["def"]["own"].get("lets_go") if k.get("script") else None), k.get("enemy")
            boss = bool(k.get("boss")) or k.get("template") in ce.BOSSES
        except (ce.CustomEnemyError, OSError, KeyError, ValueError, TypeError):
            rows, uid, boss = None, None, False
        if len(_mod_rows) > 500:
            _mod_rows.clear()
        _mod_rows[base] = (time.monotonic(), rows, uid, boss)
    return rows, uid, boss


def let_go_of(e):
    """[(name, UUID)] of the enemies that a level's enemy made from scratch may let go (its own, known once it has its "def"; or
    a mod's)."""
    from .scratch import ownedit
    d = def_of(e)
    rows = d["own"].get("lets_go") if d and isinstance(d.get("own"), dict) else _of_mod(e.get("base"))[0]
    try:
        return [(r["name"], ownedit.let_go_uuid(r)) for r in ownedit.lets_go(rows)] if rows else []
    except ownedit.OwnEditError:   # (clean says it)
        return []


def _uuid_of(e):
    u = (e.get("library") or {}).get("uuid") if isinstance(e.get("library"), dict) else _of_mod(e.get("base"))[1]
    if not u and ce.is_mod_base(e.get("base")) and isinstance(e.get("enemy"), dict):   # (its mod is off, or has another id now)
        u = e["enemy"].get("uuid")
    return identity.parse(u) if identity.is_uuid(u) else None


def with_let_go(project):
    """The level with every enemy that a placed one of its enemies may let go: those it doesn't have come from the library, on a
    copy. One that is nowhere is for let_go_missing to say."""
    from . import enemylib
    if not isinstance(project, dict) or not isinstance(project.get("custom_enemies"), list):
        return project
    ces, used = list(project["custom_enemies"]), ce.direct_ids(project)
    placed = [e for e in ces if isinstance(e, dict) and isinstance(e.get("id"), str) and e["id"] in used]
    asked = {u for e in placed for _, u in let_go_of(e)}
    if not asked:
        return project
    changed = False
    for i, e in enumerate(ces):   # (a link to the library from before UUIDs: the same enemy, not a second one)
        lib = e.get("library") if isinstance(e, dict) else None
        if isinstance(lib, dict) and lib.get("id") and not lib.get("uuid"):
            try:
                own = enemylib.load(str(lib["id"]))
            except enemylib.EnemyLibError:
                continue
            if own.get("base") == e.get("base") and identity.is_uuid(own.get("uuid")) and identity.parse(own["uuid"]) in asked:
                ces[i], changed = dict(e, library=dict(lib, uuid=own["uuid"])), True
    want = asked - {_uuid_of(e) for e in ces if isinstance(e, dict)}
    if not want:
        return dict(project, custom_enemies=ces) if changed else project
    ids = {e["id"] for e in ces if isinstance(e, dict) and isinstance(e.get("id"), str)}

    def add(entry, u):   # (the id by its UUID: in every build of the level the same, whatever comes beside it. The game's own UUID of it goes by it)
        eid = "go" + identity.parse(u).replace("-", "")[:10]
        if eid not in ids:
            ids.add(eid)
            ces.append(dict(entry, id=eid))
    # another enemy of the same mod
    kits = ce.kit_mods() if any(str(e.get("base")).startswith(ce.MOD_PREFIX) for e in placed) else {}
    for mod in sorted({ce.mod_base_parts(e["base"])[0] for e in placed if ce.mod_base_parts(e.get("base") or "")}):
        for name in (kits.get(mod) or {}).get("names") or ():
            base = "%s%s/%s" % (ce.MOD_PREFIX, mod, name)
            if _of_mod(base)[1] in want:
                k = ce.read_mod_enemy(base, need_module=False)
                want.discard(k["enemy"])
                add(dict(k["stats"], base=base, name=k["title"], desc=k["desc"]), k["enemy"])
    for lib in enemylib.list_all():
        if lib.get("error") or not identity.is_uuid(lib.get("uuid")) or identity.parse(lib["uuid"]) not in want:
            continue
        want.discard(identity.parse(lib["uuid"]))
        entry, art = enemylib.to_level(enemylib.load(lib["id"]))
        if art:   # (its colours are the level's shared art: only a level that has the enemy can keep them)
            continue
        if entry.get("base") == ce.OWN_BASE:
            try:
                entry["own"] = dict(entry["own"], **{"def": describe(enemylib.load(lib["id"]))})
            except ce.CustomEnemyError:   # (let_go_missing says it: the parent is fine without)
                continue
        add(entry, lib["uuid"])
    return dict(project, custom_enemies=ces) if changed or len(ces) > len(project["custom_enemies"]) else project


# The game's own that it never lets go (spawn.cpp IsBossName): a base-game one's copies neither. The DLC's four big ones: ce.BOSSES
GAME_NEVER = set(ce.BASE_GAME_BOSSES) | {"x1dr01", "DRA3", "honeb", "DLL_FCmedusa"}


def can_be_let_go():
    """For the Enemy Maker's list: the game's own enemies that another may let go ({"enemy": the word for it, "uuid", "title", "dlc"}),
    and the base-game classes no copy of which ever is."""
    from . import gamenames
    never = GAME_NEVER | set(ce.BOSSES)
    return {"game": [{"enemy": g.ref, "uuid": g.uuid, "title": g.title, "dlc": g.key.startswith("DLL_")} for g in gamenames.names()["enemy"].values() if g.key not in never],
            "never": sorted(k for k in never if not k.startswith("DLL_"))}


def never_let_go(e):
    """Whether a level's enemy is a boss or a thing: the game doesn't let such a one go (spawn_game.cpp NoChild)."""
    base, clone = e.get("base"), e.get("clone") if isinstance(e.get("clone"), dict) else {}
    own = e.get("own") if isinstance(e.get("own"), dict) else {}
    if base in ce.BOSSES:   # (a copy with "boss" off is an enemy like others)
        return clone.get("boss") is not False
    return bool(own.get("boss") or own.get("thing") or clone.get("boss") or e.get("boss") or base in GAME_NEVER - {"DLL_FCmedusa"} or _of_mod(base)[2])


def let_go_missing(project):
    """[text] of the enemies that a placed enemy lets go and that neither the level nor the game has."""
    from . import gamenames
    ces = [e for e in project.get("custom_enemies") or [] if isinstance(e, dict)]
    here = {}   # (the UUIDs the level itself gives its enemies: not the ones a row names them by)
    for e in ces:
        u = identity.parse(e["uuid"]) if identity.is_uuid(e.get("uuid")) else identity._v5(project["uuid"], ["enemy", e["id"]], "custom enemy") \
            if identity.is_uuid(project.get("uuid")) and isinstance(e.get("id"), str) else None
        here[u] = e
    have, direct, out = {_uuid_of(e) for e in ces}, ce.direct_ids(project), []
    never = {_uuid_of(e) for e in ces if never_let_go(e)}
    for e in ces:
        for name, u in let_go_of(e) if isinstance(e.get("id"), str) and e["id"] in direct else ():
            if u not in have and here.get(u) is not None:
                mine = _uuid_of(here[u])
                out.append("%s names an enemy that it lets go (%s) by the UUID that this level gives it: in the game nothing comes. %s" % (
                    " ".join(str(e.get("name") or "?").split())[:40], name, "In your library it is %s" % mine if mine else "Only one of your enemy library, a mod or the game can be let go"))
            elif u not in have and not (gamenames.by_uuid(u) and gamenames.by_uuid(u).kind == "enemy"):
                out.append("%s lets go an enemy (%s) that is neither in this level nor ready in your enemy library: in the game nothing comes. Add it to this level's Custom enemies"
                           % (" ".join(str(e.get("name") or "?").split())[:40], name))
            elif u in never or gamenames.by_uuid(u) and gamenames.by_uuid(u).key in GAME_NEVER | ce.BOSSES:
                out.append("%s lets go an enemy (%s) that is a boss or a thing: the game doesn't let such a one go" % (" ".join(str(e.get("name") or "?").split())[:40], name))
    return out


# ------------------------------------------------------------------ one from a file
def clean(label, d, own, sounds=()):
    """A level's or recipe's "def" checked: what is written on, or CustomEnemyError. own: the enemy's checked "own" part (its
    name, its shots' names, whether it is a boss), which has to say the same; sounds: its sounds' names."""
    from .scratch import ownedit
    if not isinstance(d, dict) or not isinstance(d.get("v"), int) or isinstance(d.get("v"), bool):
        raise ScriptEnemyError("%s: its description is damaged" % label)
    if d["v"] > VERSION:
        raise ScriptEnemyError("%s was made with newer tools: update HoD Tools" % label)
    try:
        o = ownedit.validate({k: v for k, v in d["own"].items() if k not in BUILD_ONLY} if isinstance(d.get("own"), dict) else None, label)
        ownedit.sound_spec(o, list(sounds), label)
    except ownedit.OwnEditError as ex:
        raise ScriptEnemyError(str(ex))
    except (TypeError, ValueError, KeyError, AttributeError, RecursionError):
        raise ScriptEnemyError("%s: its description is damaged" % label)
    _drawable(o, label)
    if o["name"] != own["name"] or [s["name"] for s in o.get("shots") or ()] != list(own.get("shots") or ()) or bool(o.get("boss")) != bool(own.get("boss")):
        raise ScriptEnemyError("%s: its description is another enemy's" % label)
    lua = d.get("lua")
    _text(lua, label)
    bad = problems(o, lua, label, sounds)
    if bad:
        raise ScriptEnemyError("%s: its script has a mistake (%s)" % (label, bad[0]))
    return _def(o, lua)


def pictures(d):
    """The author's pictures a description draws from (names in projects/assets, or in a file's assets/)."""
    own = d.get("own") if isinstance(d, dict) else None
    if not isinstance(own, dict):
        return []
    im, sh = own.get("images"), own.get("sheet")
    return [str(p) for p in im] if isinstance(im, list) and im else [str(sh.get("image"))] if isinstance(sh, dict) else []


def with_pictures(d, where):
    """The description with its pictures under other names. where: {name: new name}."""
    own = dict(d["own"])
    if isinstance(own.get("images"), list):
        own["images"] = [where.get(str(p), p) for p in own["images"]]
    if isinstance(own.get("sheet"), dict):
        own["sheet"] = dict(own["sheet"], image=where.get(str(own["sheet"].get("image")), own["sheet"].get("image")))
    return dict(d, own=own)


def names_of(project):
    """The names, for people, of a level's or recipe's enemies that travel as data and script."""
    ces = project.get("custom_enemies") if isinstance(project, dict) else project
    return [" ".join(str(e.get("name") or "?").split())[:40] for e in ces if def_of(e)] if isinstance(ces, list) else []


# ------------------------------------------------------------------ into a built package
def stage(dst, e, assets_dir):
    """write_recipe's part for one that goes as data and script. -> the recipe entry's "own"."""
    from .scratch import ownedit, ownkind
    own, d, name = e["own"], e["own"]["def"], e["name"]
    game, rom = ownedit.uses_game_art(d["own"]), d["own"].get("rom")
    if game:
        ownkind.need_game_here(d["own"]["from"]["base"], name)
    if rom:
        ownkind.need_rom_here(d["own"], name)
    t = os.path.join(dst, *STAGE_DIR.split("/"), own["name"].lower())
    shutil.rmtree(t, ignore_errors=True)
    os.makedirs(os.path.join(t, "source"))
    where = {}
    for p in pictures(d):   # (numbered: nobody else needs the author's file names)
        if p in where:
            continue
        src = os.path.join(assets_dir or "", os.path.basename(p))
        if not os.path.isfile(src):
            raise ScriptEnemyError("%s: its picture %s is missing" % (name, p))
        where[p] = "%03d%s" % (len(where), os.path.splitext(p)[1].lower())
        shutil.copyfile(src, os.path.join(t, "source", where[p]))
    out = {k: v for k, v in own.items() if k not in BUILD_ONLY}
    out["def"] = with_pictures(d, where)
    if game:   # (as ownkind.stage: what the Mod Loader says a chapter needs)
        from .scratch.ownstart import needs_text
        out["game_art"] = {"base": d["own"]["from"]["base"], "needs": needs_text(d["own"]["from"]["base"])}
    if rom:
        from .scratch import ownrom
        out["rom"] = ownrom.info_of(rom, ownedit.uses_rom_art(d["own"]))
    return out


# ------------------------------------------------------------------ the install
def content_tag(e, folder, sounds):
    """8 letters and digits of what the enemy is: its description, script, pictures and sounds (`sounds`: their folder). The game keeps pictures and sound banks
    by their bare file names, so two enemies, or two versions of one, never have the same; the same one has everywhere."""
    h = hashlib.sha256(json.dumps([(e.get("library") or {}).get("uuid"), e["own"]["name"], e["own"]["def"], 
                                   [[s.get("name"), s.get("rom")] + [h for h in (s.get("heard"),) if h] for s in e.get("sounds") or ()]],
                                  sort_keys=True).encode("utf-8"))
    for p in sorted(set(pictures(e["own"]["def"]))):
        with open(os.path.join(folder, os.path.basename(p)), "rb") as f:
            h.update(hashlib.sha256(f.read()).digest())
    for s in e.get("sounds") or ():
        p = os.path.join(sounds, os.path.basename(str(s.get("file") or "")))
        if s.get("file") and os.path.isfile(p):   # (one from a ROM: its name and its place there are in the description)
            with open(p, "rb") as f:
                h.update(hashlib.sha256(f.read()).digest())
    n = int.from_bytes(h.digest(), "big")
    return "".join(STEM_CHARS[n // 36 ** k % 36] for k in range(8))


def _sound_clips(e, own, dst):
    """The clips of its sounds, in order: the WAVs of the package, and those from this PC's store of the player's ROM."""
    from . import enemysounds
    from .scratch import ownedit, ownkind, ownrom
    rs, clips = ownedit.rom_sounds(e["sounds"]), {}
    if rs:
        if not own.get("rom"):
            raise ScriptEnemyError("%s: its sounds come from a ROM its description does not name" % e["name"])
        ownkind.need_rom_here(own, e["name"])
        try:
            for i, spec in rs:
                ownrom.check_sound(own["rom"], spec, e["name"], 'its sound "%s"' % e["sounds"][i].get("name"))
            clips = {i: c for (i, _), c in zip(rs, ownrom.sound_clips(own["rom"], [s for _, s in rs], ownrom.reader(own)))}
        except ownrom.RomError as ex:
            raise ScriptEnemyError("%s: its sounds could not be drawn from your %s (%s)" % (e["name"], ownrom.label_of(own["rom"]), ex))
    for i, s in enumerate(e["sounds"]):
        if i not in clips:
            clips[i] = enemysounds.read_wav(os.path.join(dst, *ce.SOUNDS_DIR.split("/"), os.path.basename(s["file"])))
    return [clips[i] for i in range(len(e["sounds"]))]


def waits(lua, wasm=None):
    """Whether its script (a mod's module in place of its Lua: that) lets a shot wait: only an OpenHoD with ownedit.FALL_FEATURE knows the call."""
    return b"me_shoot_later" in wasm if wasm is not None else "shoot_later" in (lua or "")   # (a module names what it calls)


def shot_ends_held(own, lua=None):
    """own with the last picture of some shots' animations held longer. A shot's picture always loops, and the game starts a loop over one
    tick before its end (823D3330): one that lives as long as its animation showed its first picture once more as it ended, and hurt with
    its box. Only where the first picture has a box, the last has none, and every shot with that animation ends about when it does; not
    what the body, its parts or its death show, by the data or by the script. The shot's life stays. own itself isn't changed; it comes back
    as it is when nothing is to do."""
    from . import enemylua
    anims, frames, by = own.get("anims") or [], own.get("frames") or [], {}
    names, shots = enemylua.anim_names([a.get("name") for a in anims]), {s["name"] for s in own.get("shots") or []}   # (as the script says them)
    for s in own.get("shots") or []:
        by.setdefault(s["anim"], []).append(s["life"] * 60)
    others = {0, own.get("death_anim")} | {k for p in own.get("parts") or [] for k in range(p["anim"], p["anim"] + p.get("turned", 1))}
    held = {}
    for k, lives in by.items():
        keys = anims[k]["keys"]
        # (the script names it: its body shows it. Where a shot has the same name, only a call or a value that is about an animation counts)
        said = (r"\b(?:play|part_play|attack|anim\w*)\W[^)\n]*" if names[k] in shots else "") + r"[\"']%s[\"']" % re.escape(names[k])
        ticks = sum(n for _, n in keys)
        first, last = (frames[keys[i][0]].get("boxes") for i in (0, -1))
        if k in others or not first or last != [] or re.search(said, lua or ""):
            continue
        if all(ticks - 3 < n <= ticks + min(4, ticks / 4) for n in lives):   # (30 frames a second: its last frame may come 2 ticks later)
            more = math.ceil(max(lives)) + 6 - ticks
            held[k] = dict(anims[k], keys=[*keys[:-1], [keys[-1][0], keys[-1][1] + more]])
    return dict(own, anims=[held.get(k, a) for k, a in enumerate(anims)]) if held else own


def _made(e, own, tag, src, root, content_dir, game_data):
    """What an enemy's description, pictures, sounds and ROM give: (its sprite files, its frames' boxes as artpack.Packed has them, its collision
    box, its Compendium picture or None, its sound bank's files). Taken from this PC's kept ones where they are the same (enemy_made.py)."""
    from . import enemy_made, enemysounds
    from .scratch import opdfile, ownedit
    own = shot_ends_held(own, e["own"]["def"].get("lua"))
    custom = e.get("portrait") and os.path.join(root, "data", "enemy", "custom", e["portrait"])
    custom = custom if custom and os.path.isfile(custom) else None
    wavs = [p for p in (os.path.join(root, *ce.SOUNDS_DIR.split("/"), os.path.basename(str(s["file"]))) for s in e.get("sounds") or () if s.get("file")) if os.path.isfile(p)]
    key = enemy_made.key(e, own, [os.path.join(src, os.path.basename(p)) for p in sorted(set(pictures(e["own"]["def"])))], wavs, custom)
    made = enemy_made.load(key)
    try:
        if made is None:
            packed, _, files = ownedit.make_art(own, ownedit.frame_inputs(own, src, content_dir, game_data))
            blob = ownedit._portrait(own, packed, e["portrait"] if custom else None, os.path.dirname(custom) if custom else None) if e.get("bestiary") else None
            banks = {}
            if e.get("sounds"):
                try:
                    banks = enemysounds.build_bank("O_" + tag, _sound_clips(e, own, root), enemysounds.nears(e["sounds"]))
                except enemysounds.SoundError as ex:
                    raise ScriptEnemyError("%s: its sounds could not be made into a bank (%s)" % (e["name"], ex))
            made = {"sprite": files, "portrait": {} if blob is None else {"portrait.dds": blob}, "sound": banks,
                    "frames": [(f.ox, f.oy, f.hitboxes) for f in packed.frames]}
            enemy_made.save(key, made)
        light = types.SimpleNamespace(frames=[opdfile.Frame("", x, y, boxes) for x, y, boxes in made["frames"]])
        return made["sprite"], light, ownedit.collision_box(own, light), made["portrait"].get("portrait.dds"), made["sound"]
    except ownedit.OwnEditError as ex:
        raise ScriptEnemyError("%s: its pictures could not be made (%s)" % (e["name"], ex))
    except ce.CustomEnemyError:
        raise
    except (OSError, ValueError, TypeError, KeyError, IndexError, MemoryError, OverflowError, opdfile.OpdError) as ex:
        raise ScriptEnemyError("%s: its pictures could not be made (%s: %s)" % (e["name"], type(ex).__name__, str(ex)[:200]))


def finalize_one(dst, pkg, k, e, taken, content_dir, game_data=None, src_root=None, wasm=None, limits=None):
    """customenemies._finalize's part for one that came as data and script. src_root: the folder its pictures, sounds and
    portrait are in as in a package (finalize_mod's; None: dst itself); wasm: a mod's WebAssembly in place of its Lua; limits:
    what a mod lets it make at once, over its own limits. -> (record, installed entry)."""
    from .scratch import ownedit, ownkind, records, scriptkind
    if not supported():
        raise ScriptEnemyError(NEEDS_GAME % e["name"])
    d, name = e["own"]["def"], e["own"]["name"]
    from . import toolcaps
    asks = needs(d["own"], d.get("lua"), wasm)
    for feature, text in asks:
        if not toolcaps.has_feature(feature):
            raise ScriptEnemyError(text % e["name"])
    root = src_root or dst
    src = os.path.join(root, *STAGE_DIR.split("/"), name.lower(), "source")
    for p in pictures(d):
        if not os.path.isfile(os.path.join(src, os.path.basename(p))):
            raise ScriptEnemyError("%s: its picture %s is missing in the file" % (e["name"], p))
    tag = content_tag(e, src, os.path.join(root, *ce.SOUNDS_DIR.split("/")))
    own = dict(d["own"], stem=tag)
    if ownedit.uses_game_art(own):
        ownkind.need_game_here(own["from"]["base"], e["name"], content_dir, game_data)
    if own.get("rom"):
        ownkind.need_rom_here(own, e["name"])
    files, packed, box, blob, banks = _made(e, own, tag, src, root, content_dir, game_data)
    folder = os.path.join(dst, "data", "enemy", name)
    shutil.rmtree(folder, ignore_errors=True)
    os.makedirs(folder)
    for fn, b in files.items():
        with open(os.path.join(folder, fn), "wb") as f:
            f.write(b)
    script = None
    if wasm is not None:
        with open(os.path.join(folder, WASM), "wb") as f:
            f.write(wasm)
        script = {"file": "data/enemy/%s/%s" % (name, WASM)}
    elif d.get("lua") is not None:
        with open(os.path.join(folder, SCRIPT), "w", encoding="utf-8", newline="\n") as f:
            f.write(d["lua"])
        script = {"file": "data/enemy/%s/%s" % (name, SCRIPT)}
    limits = {**(d["own"].get("limits") or {}), **(limits or {})}
    if script and limits:
        script["limits"] = limits
    sounds = [s["name"] for s in e.get("sounds") or ()]
    if sounds:
        os.makedirs(os.path.join(dst, "data", "sound"), exist_ok=True)
        for fn, b in banks.items():
            with open(os.path.join(dst, "data", "sound", fn), "wb") as f:
                f.write(b)
    game_name, more = ce.record_name_for(e["name"], pkg, e["id"], name, lambda: ce.clone_game_name(name, pkg), taken)
    more.pop("runs", None)   # (its record runs no module)
    taken[ce.fnv1(game_name)] = game_name
    if blob is not None:
        ce._write_portrait(dst, pkg, k, blob)
    r = records.make_record(e, game_name, pkg, k, blob is not None)
    said = {x["uuid"] for x in read_file(dst)}
    uid = (e.get("library") or {}).get("uuid")
    if not uid or uid in said:   # (a level from before UUIDs, or two copies of one enemy: told apart by their names)
        uid = identity._v5(uid or identity.migrate_hodenemy(hashlib.sha256(json.dumps(d, sort_keys=True).encode("utf-8")).hexdigest()), ["enemy", name, e["id"]], "script enemy")
    entry = scriptkind.entry(own, uid, script_id(d.get("lua"), e["name"]), box, "data/enemy/%s/p_%s.opd" % (name, tag), e["name"], script, packed, sounds,
                             bank="O_" + tag)
    entry["record"] = game_name
    if box is not None and hangs(own, d.get("lua")):   # (builds before "enemy-hangs" name it in their log and go on)
        entry["hangs"] = True
    scriptkind.write(dst, [entry])
    o = {"id": e["id"], "name": e["name"], "game_name": game_name, "index": ce.record_index(pkg, k), "base": ce.OWN_BASE, "clone": False,
         "own": True, "script": True, **({"needs": [f for f, _ in asks]} if asks else {}), **more}
    return r, ce._overflow_entry(o, pkg, k)


def name_children(dst, enemies, installed):
    """In an installed package: each "lets_go" row gets the "record" of the enemy it means, where that is one of the package's. (The
    row's UUID is the enemy's own, of the library or its mod; the game knows its record by the UUID that the level gave it, and
    in Play's copy by none.) enemies, installed: the recipe's and what became of them, in one order."""
    from .scratch import scriptkind
    records = {}
    for e, o in zip(enemies, installed):
        u = o.get("enemy") if ce.is_mod_base(e.get("base")) else (e.get("library") or {}).get("uuid") if isinstance(e.get("library"), dict) else None
        if identity.is_uuid(u) and o.get("game_name"):
            records.setdefault(identity.parse(u), o["game_name"])
    entries = [x for x in read_file(dst) if x.get("lets_go")]
    for x in entries:
        x["lets_go"] = [dict(r, **({"record": records[r["enemy"]]} if r["enemy"] in records else {})) for r in x["lets_go"]]
    if entries:
        scriptkind.write(dst, entries)


def read_file(package):
    """The entries of an installed package's openhod_enemies.json, [] without a readable one."""
    try:
        with open(os.path.join(package, FILE), encoding="utf-8") as f:
            v = safejson.load(f)
        return [x for x in v.get("enemies") or [] if isinstance(x, dict)]
    except (OSError, ValueError, AttributeError, TypeError, RecursionError):
        return []


def refresh_hangs(content_dir):
    """Levels installed by tools that didn't know "hangs" yet (before 29 Dec 2026): the word is added for their enemies that fly, as an
    install does now, so nobody has to install a level again. At each start of the game (modloader.check_installed, on the phone too);
    a file that is right isn't touched. -> the packages' folders that changed. Never raises: such an enemy starts on the floor, as before."""
    from . import saveio
    out = []
    try:
        names = sorted(os.listdir(content_dir))
    except OSError:
        return out
    for name in names:
        folder = os.path.join(content_dir, name)
        path = os.path.join(folder, FILE)
        try:
            if not os.path.isfile(path):
                continue
            with open(path, encoding="utf-8") as f:
                doc = safejson.load(f)
            with open(os.path.join(folder, *ce.RECIPE.split("/")), encoding="utf-8") as f:
                recipe = safejson.load(f)
            ids = {o.get("game_name"): o.get("id") for o in ce._installed_enemies(folder)}
            owns = {e.get("id"): (def_of(e) or {}).get("own") for e in recipe.get("enemies") or [] if isinstance(e, dict)}
            changed = False
            for e in doc["enemies"]:
                file = str((e.get("script") or {}).get("file") or "")
                if "hangs" in e or not e.get("box") or e.get("gravity") is not True or not re.fullmatch(r"data/enemy/[A-Za-z0-9_]+/%s" % re.escape(SCRIPT), file):
                    continue
                with open(os.path.join(folder, *file.split("/")), encoding="utf-8") as f:
                    lua = f.read()
                own = owns.get(ids.get(e.get("record")))
                if not own and "local FLIES = " in lua:   # (an imported one of a game mod: which one isn't said here, it could be one of STAND)
                    continue
                if hangs({"move": {"gravity": True}, "rom": (own or {}).get("rom")}, lua):
                    e["hangs"] = changed = True
            if changed:
                saveio.write_whole(path, (json.dumps(doc, indent=1, ensure_ascii=False) + "\n").encode("utf-8"))
                out.append(folder)
        except Exception:  # noqa: BLE001  (a damaged level says so elsewhere)
            continue
    return out


THIN_TOPS = (0x21, 0x29, 0x23, 0x2B)   # (floors that catch in their cell's upper 8 px only: the jump-through platform, the block; in water)


def stands_on_thin_floor(edge, up):
    """Whether an enemy that a level puts `up` px over the top of a THIN_TOPS floor stands on it at the start; edge: how many px under its
    place its collision box ends. The game looks twice (82240CB0, 82240970): down from the enemy's place in steps of 16 px, 100 px far, and
    its feet go where that ends, onto the floor's top or, in the empty half of its cell, there; then once more from its new place, 256 px far."""
    def look(y, far):   # (px under the floor's top) -> where the feet go: -1 on the top, 8..15 in the empty half, None: past the floor, or not down to it
        at = next((q for q in (*range(y, y + far, 16), y + far) if 0 <= q < 16), None)
        return -1 if at is not None and at < 8 else at
    feet = look(-up, 100)
    if feet is None:
        feet = 100 - up
    place = feet - edge + 1
    if not 0 <= place + 1 < 8:   # (one whose place is inside the floor stays as the first look left it)
        again = look(place, 256)
        feet = feet if again is None else again + 1
    return feet < 8


def thin_floor_lift(edge):
    """The px over the top of a THIN_TOPS floor where it stands (12, 8 or 2 to 7: always in the cell right over the floor). None: there
    are none (edges 17, 33, 49, ...)."""
    return next((up for up in (12, 8, 7, 6, 5, 4, 3, 2) if stands_on_thin_floor(edge, up)), None)


def _walkers(entries):
    """{record: px under its place where its box ends} of the enemies in read_file's entries that the game puts on the floor at the start."""
    out = {e["record"]: e["box"][3] for e in entries if e.get("record") and e.get("box") and e.get("gravity") is True and not e.get("hangs") and not e.get("object")}
    return {k: v for k, v in out.items() if thin_floor_lift(v) is not None}


def _thin_floors(package, name):
    """For the set file `name` of a package: f(x, y, edge) -> the y where one that falls through the THIN_TOPS floor under (x, y) stands on
    it, None for who stands as placed or has another floor first. None without a map."""
    stage = os.path.join(package, "data", "stage")
    hit = re.sub(r"_set(_hard)?\.dat$", "_hit.hit2", name)
    if not os.path.isfile(os.path.join(stage, hit)):   # (Survival's own set files: over the package's map)
        maps = [f for f in os.listdir(stage) if f.endswith("_hit.hit2")]
        if len(maps) != 1:
            return None
        hit = maps[0]
    with open(os.path.join(stage, hit), "rb") as f:
        b = f.read()
    if b[:4] != b"*HT*":
        return None
    w, h, cells = struct.unpack_from(">HHI", b, 4)

    def lifted(x, y, edge):
        x //= 16
        if not 0 <= x < w or y < 0:
            return None
        above, foot = 3, (y + edge + 8) // 16   # (foot: the row whose top is nearest to its feet)
        for row in range(y // 16, h):   # (the first floor at or under its place)
            code = b[cells + 2 * (row * w + x) + 1]
            if code & 0xF0 == 0x10:   # (a shape of the level's own, kinds.py: which part of the cell is solid isn't said here)
                return None
            if code in THIN_TOPS and y - row * 16 >= 8:   # (its place is in the empty half of such a cell, where the first look ends: it is put onto that floor, or drops onto the next)
                if stands_on_thin_floor(edge, row * 16 - y):
                    return None
            elif code & 1:
                if row == y // 16 and row:
                    above = b[cells + 2 * ((row - 1) * w + x) + 1]
                if code not in THIN_TOPS or above & 3 or above & 0xF0 == 0x10 or stands_on_thin_floor(edge, row * 16 - y):   # (above: no place for it there)
                    return None
                under = b[cells + 2 * (foot * w + x) + 1] if row < foot < h else 0
                if under & 1 or under & 0xF0 == 0x10:   # (its feet are on a floor under this one, which only crosses its body: it drops onto that)
                    return None
                return row * 16 - thin_floor_lift(edge)
            above = code
        return None
    return lifted


def lift_off_thin_floors(package, name, sf, entries=None):
    """Puts the script enemies of the set file `name` (parsed: sf) that would fall through the THIN_TOPS floor under them at the start
    where they stand on it. Nobody else is touched: not the game's own enemies, not who stands on it as placed, not who flies, hangs
    or has another floor first. The level's rules know a placement by its place: lifted_rows. entries: read_file's. -> whether something
    changed (the caller writes the file)."""
    from .stage import y_px, y_word, x_px, Y_GATE
    edges = _walkers(read_file(package) if entries is None else entries)
    placed = [o for o in sf.enemies if o.name in edges]
    lifted = _thin_floors(package, name) if placed else None
    changed = False
    for o in placed if lifted else []:
        y = lifted(x_px(o.x), y_px(o.y), edges[o.name])
        if y is not None:
            o.y, changed = y_word(y, o.y & Y_GATE), True
    return changed


def lifted_rows(package, rows, layer=None):
    """The rules of a level (boss_rules, a boss room's "bind", enemy_paths' links, enemy_grab) name a placement by its place as the author
    set it, and the game finds one of the level's own enemies (name "*") by that place alone. -> the rows with the places that
    lift_off_thin_floors gave them in the installed set files, one for each difficulty where the two differ; the others as they are.
    layer: "normal" / "hard" of rows that don't say theirs. The new place is worked out again here, nothing keeps it: whoever changes where
    lift_off_thin_floors puts one has to know the old places here, too. Never raises."""
    if not package or not any(r.get("name") == "*" for r in rows):
        return rows
    from .stage import SetFile, x_px, y_px, y_word, Y_GATE
    try:
        edges, stage = _walkers(read_file(package)), os.path.join(package, "data", "stage")
        own, files = {o.get("game_name") for o in ce._installed_enemies(package)}, {"normal": [], "hard": []}
        for f in sorted(os.listdir(stage)) if edges else []:
            m = re.fullmatch(r"stage.*_set(_hard)?\.dat", f)
            lifted = m and _thin_floors(package, f)
            if lifted:
                with open(os.path.join(stage, f), "rb") as h:
                    files["hard" if m.group(1) else "normal"].append((lifted, [(x_px(o.x), y_px(o.y), o.name) for o in SetFile.parse(h.read()).enemies]))

        def places(r, lay):
            x, y = x_px(r["x"]), y_px(r["y"])
            if any((x, y) == o[:2] and o[2] in own for _, there in files[lay] for o in there):   # (one of them stands there)
                return [y]
            return sorted({b for lifted, there in files[lay] for a, b, n in there if a == x and n in edges and lifted(x, y, edges[n]) == b}) or [y]
        out = []
        for r in rows:
            if r.get("name") != "*":
                out.append(r)
                continue
            lays = [r.get("layer") or layer] if r.get("layer") or layer else ["normal", "hard"]
            at = [places(r, lay) for lay in lays]
            for lay, ys in [(None, at[0])] if at.count(at[0]) == len(at) else zip(lays, at):
                out += [r if y == y_px(r["y"]) and not lay else dict(r, y=y_word(y, r["y"] & Y_GATE), **({"layer": lay} if lay else {})) for y in ys]
        return out
    except Exception:  # noqa: BLE001  (a damaged level says so elsewhere)
        return rows


def refresh_thin_floors(content_dir):
    """lift_off_thin_floors for levels that tools from before it installed, at each start of the game as refresh_hangs (and after it: who
    hangs stays). -> the packages' folders that changed. Never raises: such an enemy falls, as before."""
    from . import saveio
    from .stage import SetFile
    out = []
    try:
        names = sorted(os.listdir(content_dir))
    except OSError:
        return out
    for n in names:
        folder = os.path.join(content_dir, n)
        try:
            entries = read_file(folder)
            stage = os.path.join(folder, "data", "stage")
            for f in sorted(os.listdir(stage)) if entries and os.path.isdir(stage) else []:
                if not re.search(r"_set(_hard)?\.dat$", f):
                    continue
                path = os.path.join(stage, f)
                with open(path, "rb") as x:
                    was = x.read()
                sf = SetFile.parse(was)
                if sf.serialize() == was and lift_off_thin_floors(folder, f, sf, entries):
                    saveio.write_whole(path, sf.serialize())
                    if folder not in out:
                        out.append(folder)
        except Exception:  # noqa: BLE001  (a damaged level says so elsewhere)
            continue
    return out


def runs_script(o):
    """Whether an installed entry (customenemies' "installed") is an enemy that runs on its script and has no module."""
    return isinstance(o, dict) and o.get("script") is True


# ------------------------------------------------------------------ from a game mod (format 2, "body": "own")
PACK, KIT_CODE = "enemy.hodenemy", ("script.lua", "script.wasm")


def read_pack(data):
    """The enemy of a .hodenemy file's bytes, nothing written: (the enemy as the library would have it, {picture: bytes},
    {sound file: bytes}). Raises CustomEnemyError."""
    import io
    import zipfile
    import zlib
    from . import enemylib, levelmodules, sharepack, ziputil
    try:
        with ziputil.SafeZip(io.BytesIO(data)) as z:
            names = z.namelist()
            if "enemy.json" not in names or sum(i.file_size for i in z.infolist()) > enemylib.MAX_PACK:
                raise ScriptEnemyError("not an enemy file (.hodenemy), or too large")
            bad = levelmodules.hidden_programs(z, enemylib._old_code)
            if bad:
                raise ScriptEnemyError("the enemy file holds a program where none belongs (%s)" % bad[0])
            e = enemylib.validate(safejson.loads(z.read("enemy.json")))
            if e["kind"] != "own":
                raise ScriptEnemyError("%s is not an enemy made from scratch: only such a one runs on its file alone" % e["name"])
            pics, sounds = {}, {}
            for p in set(enemylib._own_pictures(e) + [e.get("portrait")]) - {None}:
                b = z.read("assets/" + p) if "assets/" + p in names else b""
                if not sharepack._image_ok(b):
                    if p == e.get("portrait") and p not in enemylib._own_pictures(e):
                        e.pop("portrait")   # (as an import: its first frame is its picture then)
                        continue
                    raise ScriptEnemyError("the enemy file lacks its picture %s (or it is not a usable image)" % p)
                pics[p] = b
            for s in e.get("sounds") or ():
                if s.get("file"):
                    b = z.read("sounds/" + s["file"]) if "sounds/" + s["file"] in names else b""
                    why = enemylib._sound_problem(b)
                    if why:
                        raise ScriptEnemyError("the enemy file's sound %s: %s" % (s["name"], why))
                    sounds[s["file"]] = b
            return e, pics, sounds
    except (zipfile.BadZipFile, EOFError, zlib.error, RuntimeError):   # (RuntimeError: a zip with a password)
        raise ScriptEnemyError("not an enemy file (.hodenemy), or a damaged one")
    except ce.CustomEnemyError:
        raise
    except (ValueError, KeyError, TypeError, AttributeError, OverflowError, RecursionError) as ex:
        raise ScriptEnemyError("the enemy file is damaged (%s)" % ex)


def _with_script(e, code, blob):
    """The enemy with the mod's script in place of its own -> (it, its WebAssembly or None)."""
    if not code:
        return e, None
    own = dict(e["own"], move=dict(e["own"]["move"], think="ai"))
    if code.lower().endswith(".wasm"):
        from . import wasmcheck
        try:
            wasmcheck.check(blob, enemy=True)
        except wasmcheck.WasmError as ex:
            raise ScriptEnemyError("%s: %s" % (code, ex))
        return dict(e, own=dict(own, move=dict(own["move"], think="idle"))), blob
    try:
        return dict(e, own=own, ai={"mode": "replace", "level": "lua", "lua": blob.decode("utf-8-sig")}), None
    except UnicodeDecodeError:
        raise ScriptEnemyError("%s is not a UTF-8 text" % code)


def kit_files(me, files):
    """{file: bytes} of the kit of a format 2 mod's enemy made from scratch (mod2enemies.Enemy with "file"): its .hodenemy, the
    mod's script for it, and what the mod says of it. files: the mod's. Read and checked here, so a mod with a bad one is
    refused before a level uses it."""
    data = files[me.file]
    e, wasm = _with_script(read_pack(data)[0], me.code, files.get(me.code))
    describe(e)
    out = {PACK: data, "kit.json": json.dumps({"stats": me.stats, "limits": me.limits}, sort_keys=True).encode("utf-8")}
    if me.code:
        out[KIT_CODE[wasm is not None]] = files[me.code]
    return out


_file_needs = {}   # (sha256 of the file and its script -> file_needs: the mod list asks at every look)


def file_needs(me, files):
    """needs() of a format 2 mod's enemy made from scratch, from the mod's files; [] for one that kit_files refuses (that is said
    in its own words)."""
    from . import things
    try:
        data, code = files[me.file], files[me.code] if me.code else b""
        key = hashlib.sha256(hashlib.sha256(data).digest() + me.code.encode("utf-8") + code).digest()
        if key not in _file_needs:
            e, wasm = _with_script(read_pack(data)[0], me.code, code if me.code else None)   # (an empty one is refused in words)
            d = describe(e)
            if len(_file_needs) > 200:
                _file_needs.clear()
            _file_needs[key] = ([(things.FEATURE, NEEDS_THING)] if d["own"].get("object") else []) + needs(d["own"], d.get("lua"), wasm)   # (a level's own things: modloader._things, at the start)
        return _file_needs[key]
    except Exception:  # noqa: BLE001  (whatever a mod's file holds: only this mod is broken, never the list of mods)
        return []


_rom_art = {}      # (the same key -> what rom_art found in one file)


def rom_art(mod, files):
    """[(its id in the mod, its name, the "rom" block of its own section as {"rom": ...})] of a format 2 mod's enemies made from scratch whose art or sounds come from the player's
    ROM: the mod carries none of it, so a level with one goes in only where that ROM is. One that kit_files refuses is left out."""
    out = []
    for me in mod.enemies if mod else ():
        if not me.file:
            continue
        try:
            data, code = files[me.file], files[me.code] if me.code else b""
            key = hashlib.sha256(hashlib.sha256(data).digest() + me.code.encode("utf-8") + code).digest()
            if key not in _rom_art:
                e = _with_script(read_pack(data)[0], me.code, code if me.code else None)[0]
                own = describe(e)["own"]
                if len(_rom_art) > 200:
                    _rom_art.clear()
                _rom_art[key] = (str(e["name"]), {"rom": own["rom"]} if own.get("rom") else None)
            name, own = _rom_art[key]
        except Exception:  # noqa: BLE001  (as file_needs)
            continue
        if own:
            out.append((me.id, me.name and me.name.get("en") or name, own))
    return out


def read_kit(base, label, k, d, mod):
    """customenemies.read_mod_enemy's answer for such an enemy: the same keys, no module."""
    from . import levelrefs, mod2enemies
    try:
        h, blobs = hashlib.sha256(), {}
        for n in (PACK, "kit.json") + KIT_CODE:
            p = os.path.join(d, n)
            if os.path.isfile(p):
                with open(p, "rb") as f:
                    blobs[n] = f.read()
                h.update(n.encode() + hashlib.sha256(blobs[n]).digest())
        said = safejson.loads(blobs["kit.json"])
        code = next((n for n in KIT_CODE if n in blobs), "")
        e, pics, sounds = read_pack(blobs[PACK])
        e, wasm = _with_script(e, code, blobs.get(code))
        desc = describe(e)
        st = said["stats"]
        stats = {f: e[f] for f in ce.FIELDS if f in e}
        stats.update({f: st[f] for f in mod2enemies.STATS if f in st}, **mod2enemies.NO_DROPS)   # (a format 2 mod's drops are in "loot")
        res = list(e.get("resist") or [0] * ce.RESIST[1])
        stats["resist"] = [st.get("resist_" + r, res[i]) for i, r in enumerate(mod2enemies.RESIST)]
        stats = ce._kit_stats(label, stats)
    except (OSError, KeyError, ValueError, TypeError, AttributeError) as ex:
        raise ScriptEnemyError("%s: its enemy kit is missing or damaged (%s): turn the mod off and on again" % (label, ex))
    name, uid = k["name"], mod.get("uuid") or k.get("mod_uuid")
    return {"base": base, "mod": k["mod"], "name": name, "title": ce._clean_text(k.get("title"), 40) or name, "desc": ce._clean_text(k.get("desc"), 120) or e["desc"],
            "boss": bool(e["own"].get("boss")), "template": None, "image_base": None, "stats": stats, "sprites": {}, "portrait": None, "voice": None,
            "voice_files": [], "module": None, "profiles": {}, "dir": d, "kit_shots": [], "local": name,
            "enemy": levelrefs.kit_enemy_uuid(uid, name, mod.get("uuids")), "mod_version": k.get("mod_version"), "mod_uuid": uid, "added": not mod.get("builtin"),
            "script": True, "sha": h.hexdigest(), "made": {"e": e, "def": desc, "pics": pics, "sounds": sounds, "wasm": wasm, "limits": said.get("limits") or {}}}


def finalize_mod(dst, pkg, k, e, kit, taken, content_dir):
    """customenemies._finalize_mod for an enemy a mod brings made from scratch. e: the level's enemy (its own name, stats and
    picture win). -> (record, installed entry, name, description)."""
    import tempfile
    m, lib = kit["made"], kit["made"]["e"]
    name = next(n for n in ce.local_names(kit["enemy"]) if ce.clone_letters_ok(n))   # (only its folder's name: its own in every package)
    title = kit["title"] if e["name"] == kit["name"] else e["name"]
    d = dict(m["def"], own=dict(m["def"]["own"], name=name))
    one = dict({f: v for f, v in kit["stats"].items()}, **{f: e[f] for f in list(ce.FIELDS) + ["resist"] if f in e})
    one.update(id=e["id"], name=title, desc=e["desc"] or kit["desc"], bestiary=e["bestiary"], base=ce.OWN_BASE, library={"uuid": kit["enemy"]},
               own={"name": name, "def": d}, sounds=lib.get("sounds") or [])
    if e.get("can_grab") or lib.get("can_grab"):
        one["can_grab"] = e.get("can_grab") or lib["can_grab"]
    tmp = tempfile.mkdtemp(prefix="hod_modenemy_")
    try:
        at = lambda *p: os.path.join(tmp, *p)   # noqa: E731
        folders = at(*STAGE_DIR.split("/"), name.lower(), "source"), at(*ce.SOUNDS_DIR.split("/")), at("data", "enemy", "custom")
        for f in folders:
            os.makedirs(f, exist_ok=True)
        for p in pictures(d):
            with open(os.path.join(folders[0], p), "wb") as f:
                f.write(m["pics"][p])
        for fn, b in m["sounds"].items():
            with open(os.path.join(folders[1], fn), "wb") as f:
                f.write(b)
        mine = e.get("portrait") and os.path.join(dst, "data", "enemy", "custom", e["portrait"])
        if mine and os.path.isfile(mine):
            shutil.copyfile(mine, os.path.join(folders[2], e["portrait"]))
            one["portrait"] = e["portrait"]
        elif lib.get("portrait"):
            with open(os.path.join(folders[2], lib["portrait"]), "wb") as f:
                f.write(m["pics"][lib["portrait"]])
            one["portrait"] = lib["portrait"]
        r, o = finalize_one(dst, pkg, k, one, taken, content_dir, src_root=tmp, wasm=m["wasm"], limits=m["limits"])
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    o.pop("own")
    o.update(base=e["base"], mod=kit["mod"], enemy=kit["enemy"], kit_sha=kit["sha"])
    return r, o, title, one["desc"]


# ------------------------------------------------------------------ a library, on a copy
def convert_library(projects, dest, content_dir=None, log=print):
    """A copy of the enemies made from scratch in a library (`projects`: the folder with enemies/ and assets/), each AI as Lua,
    in dest/enemies and dest/assets; the files as they were in dest/before. `projects` is only read. Every enemy is described and
    drawn as an install does it, and its Lua runs beside its old AI in the script runner where there is one.
    -> [(id, name, "" or what it lacks)]."""
    from . import enemyai, enemylib, enemylua, enemyrun, library
    from .scratch import ownedit
    src, out = os.path.join(projects, "enemies"), []
    if os.path.exists(dest) and os.listdir(dest) or os.path.normcase(os.path.realpath(dest)).startswith(os.path.normcase(os.path.realpath(projects)) + os.sep):
        raise ScriptEnemyError("the copy needs an empty folder outside the library: %s" % dest)
    lib, assets, before = (os.path.join(dest, x) for x in ("enemies", "assets", "before"))
    for d in (lib, assets, before):
        os.makedirs(d)
    saved = enemylib.LIB, enemylib.ASSETS
    enemylib.LIB, enemylib.ASSETS = lib, assets
    try:
        for fn in sorted(os.listdir(src)):
            try:
                with open(os.path.join(src, fn), "rb") as f:
                    raw = f.read()
                e = safejson.loads(raw)
                if not fn.endswith(".json") or not isinstance(e, dict) or e.get("kind") != "own":
                    continue
            except (OSError, ValueError, RecursionError):
                continue
            for folder in (lib, before):
                with open(os.path.join(folder, fn), "wb") as f:
                    f.write(raw)
            name = str(e.get("name") or fn)
            try:
                e = enemylib.load(fn[:-5])
                files = pictures({"own": e["own"]}) + [e.get("portrait")] + [s.get("file") for s in e.get("sounds") or ()]
                for p in {os.path.basename(p) for p in files if p}:
                    if os.path.isfile(os.path.join(projects, "assets", p)):
                        shutil.copyfile(os.path.join(projects, "assets", p), os.path.join(assets, p))
                ai, think = e.get("ai"), e["own"]["move"]["think"]
                if think == "ai" and isinstance(ai, dict) and ai.get("mode", "original") != "original" and ai.get("level") != "lua":
                    old, sounds, anims = enemyai.to_script(ai), ownedit.sound_names(e), enemylua.anim_names([a["name"] for a in e["own"]["anims"]])
                    e["ai"] = dict(ai, level="lua", lua=lua_of(e["own"], ai, e["name"], sounds), anims=anims, converted_from=old)
                    enemylib._write(enemylib.validate(e))
                    e = enemylib.load(e["id"])
                    if enemyrun.available():
                        shots = {s["name"]: (11, 0) for s in e["own"].get("shots") or ()} or None
                        for _, same, text in enemyrun.compare([enemyrun.Case(name, old, _slug(e["name"]), None, sounds, shots, anims)]):
                            if not same:
                                raise ScriptEnemyError("its Lua does something else than its old AI: %s" % text[:300])
                d = describe(e)
                own = d["own"]
                packed, _, _ = ownedit.make_art(own, ownedit.frame_inputs(own, assets, content_dir or library.CONTENT))
                ownedit.collision_box(own, packed)
                why, how = "", "" if enemyrun.available() else " (its Lua was not compared with its old AI: no script runner here)"
            except (enemylib.EnemyLibError, ce.CustomEnemyError, ownedit.OwnEditError, enemyai.ScriptError, enemyrun.RunError) as ex:
                why = str(ex)
            out.append((fn[:-5], name, why))
            log("%s %s: %s" % (fn[:-5], name, why or "ready to share" + how))
    finally:
        enemylib.LIB, enemylib.ASSETS = saved
    return out


def main(argv):
    if len(argv) != 2:
        print("python -m hodlib.scriptenemies PROJECTS_FOLDER COPY_FOLDER\n" + convert_library.__doc__)
        return 2
    got = convert_library(*argv)
    print("%d of %d enemies made from scratch are ready to share; the library itself is unchanged" % (sum(1 for x in got if not x[2]), len(got)))
    return 0


if __name__ == "__main__":
    import sys
    sys.exit(main(sys.argv[1:]))
