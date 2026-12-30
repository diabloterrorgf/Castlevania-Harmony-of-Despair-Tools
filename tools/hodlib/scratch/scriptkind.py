"""Script enemies (docs/research/SCRIPT_ENEMIES_PLAN.md step 1; row T-em-script-enemies): an enemy that is only data.

OpenHoD has the body of such an enemy built in and fills it from the package's openhod_enemies.json, beside
openhod_ids.json (the fork's src/hod/scriptenemy/kinds.h says what may stand there). This module writes that file from an
enemy made from scratch (an `own` section, ownedit.py):

  entry(own, uid, sid, box, sprite, script)   its entry
  convert(package, own, sid, script)          an INSTALLED level with that enemy: the entry is written, by the uuid
                                              openhod_ids.json gives its record, and its module's file goes away

Levels, chapters and share packs carry such enemies themselves (hodlib/scriptenemies.py); convert is for tests of a level
that was installed the old way: give it a test copy, never a player's folder.

  py -3 -m hodlib.scratch.scriptkind PACKAGE_FOLDER ENEMY.json ID [SCRIPT.json]
"""
import json
import os
import re
import sys

from .. import customenemies as ce
from .. import safejson

FILE = "openhod_enemies.json"
FORMAT = 1
ID_RE = re.compile(r"[a-z][a-z0-9_-]*\Z")


class ScriptKindError(ValueError):
    pass


def anim_names(own):
    """The names a script plays its animations by (enemylua.anim_names: the pages and the converter give the same ones)."""
    from .. import enemylua
    return enemylua.anim_names([a.get("name") for a in own["anims"]])


def _sound(ref, names):
    """A sound an enemy picks: ("own", place) as its name, ("game", number) as the number."""
    return names[ref[1]] if ref[0] == "own" else ref[1]


def fighting(own, packed, sounds=(), bank=None):
    """What it fights with, for its entry: the attack box, being a boss, its shots and its sounds. packed: its art
    (ownedit.make_art), for each shot's box; sounds: its own sounds' names, in the bank's order; bank: its bank's tag (None: the
    one today's build has)."""
    from . import ownedit
    e, names = {}, [str(n) for n in sounds or ()]
    if own.get("attack_box"):
        e["attack_box"] = True
    e.update({k: list(own[k]) for k in ("touch_element", "attack_element") if own.get(k)})
    if own.get("boss"):
        e["boss"] = True
    snd = ownedit.sound_spec(own, names, own["name"])
    if snd:
        e["sounds"] = {"bank": bank or snd["tag"], "names": names}
        e["sounds"].update({k: _sound(snd[k], names) for k in ("hurt", "death") if snd[k]})
    anims, shots = anim_names(own), []
    for i, s in enumerate(own.get("shots") or ()):
        d = {"name": s["name"], "anim": anims[s["anim"]], "at": list(s["at"]), "life": s["life"], "walls": s["walls"], "hit": s["hit"]}
        d.update({k: s[k] for k in (*ownedit.SHOT_FALL, "chase", "keeps_ahead", "element", "ends_with_enemy") if k in s})   # ("element": the game needs ownedit.ELEMENT_FEATURE)
        if s.get("struck", s["hit"]) != s["hit"]:
            d["struck"] = s["struck"]
        first = packed.frames[own["anims"][s["anim"]]["keys"][0][0]]
        box = [int(v) for v in first.box(0)] if first.hitboxes else None
        if box and box[0] < box[2] and box[1] < box[3]:   # (a box without a size: as none)
            d["box"] = box
        if snd and snd["shots"][i]:
            d["sound"] = _sound(snd["shots"][i], names)
        shots.append(d)
    if shots:
        e["shots"] = shots
    return e


def entry(own, uid, sid, box, sprite, name=None, script=None, packed=None, sounds=(), bank=None):
    """box: its collision box (l, t, r, b) or None (ownedit.collision_box); sprite: its main .opd in the package; packed,
    sounds, bank: as fighting."""
    if not ID_RE.match(sid or ""):
        raise ScriptKindError("a script enemy's id is small letters, digits, _ and -, and starts with a letter")
    e = {"uuid": uid, "id": sid, "name": name or sid, "sprite": sprite,
         "anims": [{"name": n, "loop": bool(a["loop"])} for n, a in zip(anim_names(own), own["anims"])]}
    if box is not None:
        e["box"] = [int(v) for v in box]
        e["gravity"] = bool(own["move"]["gravity"])
    if own.get("touch") is False:
        e["touch"] = False
    e.update(fighting(own, packed, sounds, bank))
    from . import ownedit
    if ownedit.shows_death(own):   # (the game needs ownedit.DEATH_FEATURE)
        e["death_anim"] = e["anims"][own["death_anim"]]["name"]
        e["anims"][own["death_anim"]]["loop"] = False
    if own.get("object"):   # (a thing: hodlib/things.py; the game reads "object" and "death_anim", the start's script the numbers)
        t = own["object"]
        e["object"] = {k: v for k, v in t.items() if k != "break"}
        if t.get("break") is not None:
            e["death_anim"] = e["anims"][t["break"]]["name"]
            e["anims"][t["break"]]["loop"] = False
    if own.get("lets_go"):   # (the game needs ownedit.LETS_GO_FEATURE)
        e["lets_go"] = [dict(r, enemy=ownedit.let_go_uuid(r), at=list(r["at"])) for r in own["lets_go"]]
    if own.get("parts"):   # (the game needs ownedit.PARTS_FEATURE)
        e["parts"] = [dict(p, anim=e["anims"][p["anim"]]["name"]) for p in own["parts"]]
    if script is not None:
        e["script"] = script
    return e


def _load(path):
    try:
        with open(path, encoding="utf-8") as f:
            return safejson.load(f)
    except (OSError, ValueError, RecursionError) as ex:
        raise ScriptKindError("%s can't be read (%s)" % (path, ex))


def write(package, entries):
    """Writes or replaces the entries (by uuid) in the package's file. -> its path."""
    path = os.path.join(package, FILE)
    old = _load(path).get("enemies") or [] if os.path.exists(path) else []
    new = {e["uuid"] for e in entries}
    doc = {"v": FORMAT, "enemies": [e for e in old if e.get("uuid") not in new] + list(entries)}
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(doc, f, indent=1, ensure_ascii=False)
        f.write("\n")
    return path


def convert(package, own, sid, script=None, assets=None, sounds=()):
    """sounds: its own sounds' names, in the bank's order. -> {"record", "uuid", "sprite", "removed": the module files that are no longer needed}."""
    from . import ownedit
    own = ownedit.validate(own)
    recipe = _load(os.path.join(package, *ce.RECIPE.split("/")))
    # (which enemy an installed entry is: the recipe says it by the entry's id. Its record can have a name of its own, "runs")
    names = {e.get("id"): str(e["own"].get("name")) for e in recipe.get("enemies") or [] if isinstance(e, dict) and isinstance(e.get("own"), dict)}
    made = [o for o in recipe.get("installed", {}).get("enemies") or [] if isinstance(o, dict) and o.get("own") and (
        names.get(o.get("id"), "").lower() == own["name"].lower() or own["name"].lower() in [str(o.get(k)).lower() for k in ("own_name", "module", "runs", "game_name")])]
    if len(made) != 1:
        raise ScriptKindError("%s is not one of the enemies made from scratch in %s" % (own["name"], package))
    o = made[0]
    uid = next((x.get("uuid") for x in _load(os.path.join(package, "openhod_ids.json")).get("enemies") or []
                if x.get("record") == o["game_name"]), None)
    if not uid:
        raise ScriptKindError("openhod_ids.json gives %s no uuid" % o["game_name"])
    folder = o.get("module") or own["name"]
    d = os.path.join(package, "data", "enemy", folder)
    mains = [n for n in (os.listdir(d) if os.path.isdir(d) else []) if n.startswith("p_") and n.endswith(".opd")]
    if len(mains) != 1:
        raise ScriptKindError("%s has %d main sprite files, not one" % (d, len(mains)))
    packed, _, _ = ownedit.make_art(own, ownedit.frame_inputs(own, assets))
    e = entry(own, uid, sid, ownedit.collision_box(own, packed), "data/enemy/%s/%s" % (folder, mains[0]), o.get("name"), script, packed, sounds)
    e["record"] = o["game_name"]   # (its record as this package has it: found also where the package declares no ids)
    write(package, [e])
    dll = os.path.join(package, "dll", "enemy", (o.get("runs") or o["game_name"]) + ".dll")
    removed = [dll] if os.path.isfile(dll) else []
    if own.get("shots"):   # (its shots are made by OpenHoD, too)
        from . import ownkind
        shot = os.path.join(package, "dll", "shot", ownkind.shot_module_name(own["name"]) + ".dll")
        removed += [shot] if os.path.isfile(shot) else []
    for path in removed:
        os.remove(path)
    for k in ("runs", "own_name", "module"):   # (its record runs no module any more: the Mod Loader asks for none)
        o.pop(k, None)
    o["script"] = True
    with open(os.path.join(package, *ce.RECIPE.split("/")), "w", encoding="utf-8") as f:
        json.dump(recipe, f, indent=1, ensure_ascii=False)
    return {"record": o["game_name"], "uuid": uid, "sprite": e["sprite"], "removed": removed}


def main(argv):
    if len(argv) not in (3, 4):
        print(__doc__)
        return 2
    enemy = _load(argv[1])
    r = convert(argv[0], enemy["own"], argv[2], _load(argv[3]) if len(argv) == 4 else None,
                sounds=[s["name"] for s in enemy.get("sounds") or ()])
    print("%(record)s (%(uuid)s) is a script enemy now: %(sprite)s; taken away: %(removed)s" % dict(r, removed=", ".join(r["removed"]) or "nothing"))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
