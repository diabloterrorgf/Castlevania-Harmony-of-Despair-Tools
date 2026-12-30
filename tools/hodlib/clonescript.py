"""The AI of a copy of a base-game enemy as Lua, for the game (T-em-script-enemies step 9, docs/research/SCRIPT_ENEMIES_PLAN.md
5.4). OpenHoD runs such a copy on its base's own code, as before; what decides each frame is a script in place of bytecode.

    program(ai, base, sounds)  -> "lua:<hex>", the program of the copy's clone line in hodmods/baseclones.txt
                                  (enemyproxy.base_clone_settings), or None: its AI stays bytecode

The line carries everything the game needs (JSON, src/hod/behaviour/bh_clonescript.h): the text, what the names in it stand
for, and where the base's own code keeps the level editor's settings.

An AI from before (rules, a state machine, a timeline, the old language) is made Lua here, at each start of the game, from the
installed level's recipe: no file is changed. The converter's proof is test_enemylua.py, that of the copies' whole engine
test_clonescript.py. One with a loop without a wait, which the old engine cut
after 2,000 steps, keeps its bytecode: it would not be the same."""
import json

from . import enemyai, enemylua, soundnames

FEATURE = "base-copies-lua"    # (what an OpenHoD build that reads such lines lists in its stamp: host.h kFeatures)
ID = "copy"                    # (what hod.enemy calls a converted one)


def supported(exe=None):
    """Whether the game (the tools' own one, or that at `exe`) runs copies' AIs in Lua."""
    from . import toolcaps
    return toolcaps.has_feature(FEATURE, exe)


def is_copy(base):
    """Whether `base` is a base-game enemy: a copy of it needs no module."""
    from . import customenemies
    return isinstance(base, str) and base in customenemies.BASE_GAME


def kind_of(ai, base, sounds=()):
    """What a script of a copy may name: luaenemy.Kind."""
    from . import luaenemy, scriptenemies
    lua = str(ai.get("lua") or "")
    return luaenemy.Kind(scriptenemies.script_id(lua, ID), anims_of(ai, base), list(sounds or ()), [], soundnames.known(),
                         [n for n, _ in enemylua.base_settings(base)], [], [])   # (a copy has no lets_go and no parts)


def anims_of(ai, base):
    return list(ai["anims"]) if isinstance(ai.get("anims"), list) and ai["anims"] else enemylua.base_anims(base)


def problems(ai, base, sounds=(), gravity=None):
    """The mistakes of a copy's Lua: [(line, text)]; [] when it can run."""
    from . import enemychecks
    return [(p.line, p.text) for p in enemychecks.check(str(ai.get("lua") or ""), kind_of(ai, base, sounds), base, ai.get("mode") or "replace", gravity)
            if p.level == "error"]


def describe(ai, base, sounds=()):
    """The description the game gets, or None for an AI that stays bytecode."""
    from . import scriptenemies
    if ai.get("mode") not in ("extend", "replace"):
        return None
    ai = enemyai.mended(ai, base)
    if ai.get("level") == "lua":
        lua, anims = str(ai.get("lua") or ""), anims_of(ai, base)
        if problems(ai, base, sounds):
            return None
        sid = scriptenemies.script_id(lua, ID)
    else:
        sid, anims = ID, enemylua.base_anims(base)
        c = enemylua.convert(enemyai.to_script(ai), sid, anims, list(sounds or ()), base, whole=ai.get("level") == "timeline")
        if any(text == enemylua.LOOP_NOTE for _, text in c.notes):   # (the other notes: what is the same, said for the reader)
            return None
        lua = c.lua
    d = {"id": sid, "lua": lua}
    for k, v in (("anims", anims), ("sounds", list(sounds or ())), ("settings", [list(x) for x in enemylua.base_settings(base)])):
        if v:
            d[k] = v
    return d


def program(ai, base, sounds=()):
    """The clone line's program ("lua:<hex>"), or None: the AI stays bytecode. Never raises for what an AI says."""
    try:
        d = describe(ai, base, sounds)
    except (enemyai.ScriptError, TypeError, AttributeError, KeyError, ValueError, OverflowError):
        return None
    return "lua:" + json.dumps(d, ensure_ascii=False, separators=(",", ":")).encode("utf-8").hex() if d else None


def read(line_program):
    """The description in a clone line's program, None for bytecode (tests, debug views)."""
    return json.loads(bytes.fromhex(line_program[4:]).decode("utf-8")) if line_program.startswith("lua:") else None
