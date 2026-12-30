"""A level's own things to pick up, throw and break (docs/research/OPENHOD_GRAB_OBJECTS.md), OpenHoD only.

A thing (a barrel, a table) is an enemy made from scratch without a script (scriptenemies.py) whose description has

  "object": {"lift": true,        a player can pick it up, where the level lets players pick up things
             "breaks": true,      it breaks when it lands or hits something after a throw
             "hit": 20,           the blow to an enemy it is thrown at (a strike's power; 0: none)
             "blast": null | {"size": 60 (pixels to each side), "enemies": 80, "players": 40, "deadly": false},   it explodes when it breaks
             "break": 1 | null}   the animation shown once when it breaks (null: it is gone at once)

It has health, drops and sounds as every enemy has, and is none otherwise: OpenHoD counts no kill for it (FEATURE).

The level's setting KEY, "Players can pick up things", is in the level, the chapter's manifest and mod.json, so in its content
hashes and its online fingerprint (levelsettings), as "Skeletons fight on" (skeletons.py).

Nothing of the script is in a file: each start writes it for every installed level that needs one, from the numbers in the
package's openhod_enemies.json and things.lua beside this file (collect). It runs as a level's script does (levelscript.py),
beside the level's own.
"""
import json
import os

KEY = "pick_up_things"               # in the level, the chapter's manifest and mod.json: true, or not there
FEATURE = "maker-objects"            # (openhod.json "features")
LIMITS = {"hit": (0, 9999), "size": (8, 512), "enemies": (0, 9999), "players": (0, 9999)}
SCRIPT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "things.lua")
NEW = {"lift": True, "breaks": True, "hit": 20, "blast": None, "break": None}
MARK = "--[[THE LEVEL'S THINGS]]"


class ThingError(ValueError):
    pass


def on(v):
    """Whether a level project, manifest or mod.json lets players pick up things: only true does."""
    return isinstance(v, dict) and v.get(KEY) is True


def clean(o, anims, label="it"):
    """An "object" part checked, None for none. anims: how many animations it has. Raises ThingError."""
    if o is None:
        return None
    if not isinstance(o, dict):
        raise ThingError("%s: its settings as a thing are damaged" % label)

    def flag(d, k, default):
        v = d.get(k, default)
        if not isinstance(v, bool):
            raise ThingError("%s: its settings as a thing are damaged (%s)" % (label, k))
        return v

    def number(d, k, default, what):
        lo, hi = LIMITS[k]
        v = d.get(k, default)
        if isinstance(v, bool) or not isinstance(v, (int, float)) or not lo <= v <= hi or int(v) != v:
            raise ThingError("%s: %s is a whole number from %d to %d" % (label, what, lo, hi))
        return int(v)

    out = {"lift": flag(o, "lift", True), "breaks": flag(o, "breaks", True),
           "hit": number(o, "hit", 0, "the damage to an enemy it is thrown at"), "blast": None, "break": None}
    b = o.get("blast")
    if b is not None:
        if not isinstance(b, dict):
            raise ThingError("%s: its explosion is damaged" % label)
        out["blast"] = {"size": number(b, "size", 60, "the size of its explosion"), "enemies": number(b, "enemies", 0, "its explosion's damage to enemies"),
                        "players": number(b, "players", 0, "its explosion's damage to players"), "deadly": flag(b, "deadly", False)}
    k = o.get("break")
    if k is not None:
        if isinstance(k, bool) or not isinstance(k, int) or not 0 <= k < anims:
            raise ThingError("%s: its breaking animation is none of its animations" % label)
        if k == 0:
            raise ThingError("%s: its first animation is how it stands: its breaking pictures need one of their own" % label)
        out["break"] = k
    return out


def is_thing(e):
    """Whether a level's custom enemy or one of the enemy library is a thing."""
    own = e.get("own") if isinstance(e, dict) else None
    if not isinstance(own, dict):
        return False
    d = own.get("def")
    return own.get("thing") is True or isinstance((d.get("own") if isinstance(d, dict) and isinstance(d.get("own"), dict) else own).get("object"), dict)


def in_package(folder):
    """Whether an installed or built package has a thing among its enemies."""
    from . import scriptenemies
    if any(isinstance(e.get("object"), dict) for e in scriptenemies.read_file(folder)):
        return True
    from . import customenemies, safejson   # (a built one says it in its recipe; its enemies are drawn at the install)
    try:
        with open(os.path.join(folder, *customenemies.RECIPE.split("/")), encoding="utf-8") as f:
            return any(is_thing(e) for e in safejson.load(f).get("enemies") or [])
    except (OSError, ValueError, AttributeError, TypeError, RecursionError):
        return False


def used(project):
    """Whether a level needs FEATURE: it lets players pick up things, or has one."""
    ce = project.get("custom_enemies") if isinstance(project, dict) else None
    return on(project) or (isinstance(ce, list) and any(is_thing(e) for e in ce))


# ------------------------------------------------------------------ the script of a start
def _lua(v):
    if v is None or isinstance(v, bool):
        return {None: "nil", True: "true", False: "false"}[v]
    if isinstance(v, dict):
        return "{%s}" % ", ".join("%s = %s" % (k, _lua(x)) for k, x in v.items() if x is not None)
    return "%d" % v if isinstance(v, int) else '"%s"' % v


def rows(entries):
    """{record: numbers} of the things among an installed package's openhod_enemies.json entries. One with damaged numbers is
    left out: it stands there, and only breaks."""
    out = {}
    for e in entries:
        rec, box = e.get("record"), e.get("box")
        if not isinstance(e.get("object"), dict) or not isinstance(rec, str) or not rec or not rec.isascii() or not rec.replace("_", "").isalnum():
            continue
        try:
            t = clean({k: v for k, v in e["object"].items() if k != "break"}, 0)
        except ThingError:
            continue
        ok = isinstance(box, list) and len(box) == 4 and all(isinstance(v, int) and not isinstance(v, bool) for v in box)
        name = "".join(c for c in str(e.get("name") or "") if c.isascii() and (c.isalnum() or c in " _-.'"))[:40]   # (for the log)
        out[rec] = {"name": name or rec, "lift": t["lift"], "breaks": t["breaks"], "hit": t["hit"], "mid": (box[1] + box[3]) // 2 if ok else -16, "blast": t["blast"]}
    return out


def script(pick_up, things):
    """The Lua for a level, "" when it needs none."""
    if not (pick_up or any(t["blast"] for t in things.values())):
        return ""
    with open(SCRIPT, encoding="utf-8") as f:
        text = f.read()
    head = ["local PICK_UP = %s" % _lua(bool(pick_up)), "local THINGS = {"] + ["  %s = %s," % (r, _lua(things[r])) for r in sorted(things)] + ["}"]
    assert text.count(MARK) == 1
    return text.replace(MARK, "\n".join(head))


def collect(pkgs, chapters):
    """The scripts of the installed levels with things, as levelscript.collect gives the levels' own (its rows go behind those).
    pkgs, chapters: as there."""
    from . import identity, levelscript, scriptenemies
    out, seen = [], set()
    for p in pkgs:
        folder = p.get("folder") or ""
        if p.get("kind") == "editor" and folder:
            try:
                with open(os.path.join(folder, "editor_project.json"), encoding="utf-8") as f:
                    info = json.load(f)
            except (OSError, ValueError, RecursionError):
                continue
            stages = p.get("stages") or []
            ch = stages[0].get("chapter") if stages and isinstance(stages[0], dict) else None
            who = ["things", "play-copy"] if isinstance(info, dict) and info.get("id") == "__playtest__" else ["things"]
        elif p.get("kind") == "mod":
            info, who = p.get("mod") or {}, ["things"]
            ch = (chapters or {}).get(identity.parse(info["uuid"])) if identity.is_uuid(info.get("uuid")) else None
        else:
            continue
        if not isinstance(info, dict) or not identity.is_uuid(info.get("uuid")) or not isinstance(ch, int) or isinstance(ch, bool) or \
                not 1 <= ch <= levelscript.MAX_CHAPTER:
            continue
        lua = script(on(info), rows(scriptenemies.read_file(folder)))
        u = identity._v5(identity.parse(info["uuid"]), who, "things")
        mid = levelscript.mod_id(u)
        if not lua or mid in seen:
            continue
        seen.add(mid)
        title = info.get("title") or info.get("name") or p.get("title") or mid
        out.append({"id": mid, "uuid": levelscript.compact(u), "chapter": ch, "lua": lua.encode("utf-8"), "title": "%s (its things)" % title})
    return out
