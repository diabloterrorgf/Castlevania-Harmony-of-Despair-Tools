"""Mods in OpenHoD's Android app that are made from the player's own copy of another game. The copy is the one kept for levels too, whole, one for
each game (hodlib/scratch/ownrom.py KEPT). Out of it each mod takes the few files its manifest names (hodlib/resources.py, as on the PC), and its
pictures, sounds and tables are made from those by the same recipes: the mod then no longer needs the copy.

A mod may also bring enemies drawn from the player's ROM (Enemy Maker, .hodenemy). Those take nothing here: the copy only has to be kept when a
level with one goes in (phone_content.py roms), so such a mod can be on without it.

NEEDS has what the page Mods asks for, so that it starts no Python (ModList.java): {mod id: {"name": the game, "source", "required",
"here": the copy is kept already, only the mod's files are still to be made, "text": what the page says instead of its own words}}."""
import os
import shutil

NEEDS = "own_games.json"
FOLDER = "it needs the installed folder of your own %s, and this app can only take a game that is one file: play it on a PC"
ENEMIES = "enemies "      # (the "source" of a mod's enemies: this and the game's code. A mod's own names of its sources have no space)
SPACE = 40 << 20   # (what the largest of these mods takes and makes)
UNFIT = [lambda mod: never(getattr(mod.get("patch"), "m", None) or {})]   # (why a mod can never run here, or None: phone.py has more reasons)


def never(manifest):
    """Why no phone can make such a mod, or None: its game is a PC game's folder. (The manifest as written: "label" and "required" may be left out.)"""
    from hodlib.scratch import ownrom
    for s in (manifest.get("resources") or {}).get("sources") or ():
        if isinstance(s, dict) and s.get("required", True) is not False and s.get("kind") not in ownrom.KEPT_KINDS:
            return FOLDER % ownrom.game_name(s.get("label") or s.get("id") or "game")
    return None


def _lacks(ml, mod):
    """[(Resources, source, Need)] of a listed mod: what it takes from other games and doesn't have, the required ones first."""
    from hodlib import resources
    from hodlib.scratch import ownrom
    if not (mod.get("resources") and mod.get("patch")) or UNFIT[0](mod):
        return []
    try:
        res = ml.HODMODS.resources_of(mod["patch"])
    except resources.ResourceError:
        return []
    missing = {s["id"] for s in res.status()["sources"] if s["state"] != "ready"}
    return [(res, s, ownrom.source_need(res.spec, s)) for s in sorted(res.spec["sources"], key=lambda s: not s["required"])
            if s["id"] in missing and s["kind"] in ownrom.KEPT_KINDS]


def enemies(mod):
    """[(id, name, own section)] of a listed mod's enemies that are drawn from the player's ROM."""
    from hodlib import scriptenemies
    patch = mod.get("patch")
    return scriptenemies.rom_art((getattr(patch, "m", None) or {}).get("mod2"), getattr(patch, "files", None) or {}) if patch else []


def _enemy_lacks(mod):
    """{game: ([the enemies' names], [ownrom.Need])}: the games whose copy a mod's enemies are drawn from and that isn't kept (or doesn't do for one)."""
    from hodlib.scratch import ownrom
    out = {}
    for _id, name, own in [] if UNFIT[0](mod) else enemies(mod):
        n = ownrom.need_of(own)
        if n.kind in ownrom.KEPT_KINDS:
            names, needs, lacks = out.setdefault(own["rom"]["game"], ([], [], []))
            names.append(name)
            needs.append(n)
            lacks.append(not ownrom.kept_for(n))
    return {game: (names, needs) for game, (names, needs, lacks) in sorted(out.items()) if any(lacks)}


def enemy_text(asked):
    """What is said of enemies whose game's copy isn't here."""
    return "Levels with its %s need your own copy of %s." % (asked["enemies"], asked["name"])


def need(ml, mod):
    """What the page asks for at this mod, or None: one game after the other, first what it can't be on without, then its enemies', then the rest."""
    from hodlib.scratch import ownrom
    lacks = _lacks(ml, mod)
    if not lacks or not lacks[0][1]["required"]:
        for game, (names, needs) in _enemy_lacks(mod).items():
            asked = {"name": needs[0].label, "source": ENEMIES + game, "required": False, "here": False,
                     "enemies": ("enemy " if len(names) == 1 else "enemies ") + ", ".join(names[:3]) + (" and %d more" % (len(names) - 3) if len(names) > 3 else "")}
            return dict(asked, text=enemy_text(asked))
    if not lacks:
        return None
    _res, s, n = lacks[0]
    return {"name": n.label, "source": s["id"], "required": s["required"], "here": bool(ownrom.kept_for(n))}


def words(asked):
    """Why a mod can't be on yet."""
    if asked["here"]:
        return "its files are still to be made from your copy of %s: press Make its files at the mod" % asked["name"]
    return "it needs your own copy of %s: choose that file at the mod" % asked["name"]


def enemy_needs(mod, source):
    """[ownrom.Need] for what the page asked at a mod's enemies ("source"), all of one game; [] when it is nothing of that, or nothing is lacking."""
    return _enemy_lacks(mod).get(source[len(ENEMIES):], ((), []))[1] if source.startswith(ENEMIES) else []


def fill(ml, cfg, mod, progress, cancel):
    """Takes the mod's files out of the kept copies and makes what it makes of them. -> what to tell the player, "" when nothing was taken. Whole or not
    at all: a mod whose making was stopped, or had no space, is as before."""
    from hodlib import resources
    from hodlib.scratch import ownrom
    import phone_content
    done, why = [], None
    try:
        for res, s, n in _lacks(ml, mod):
            path = ownrom.kept_for(n)
            if not path:
                continue
            phone_content._room(res.root if os.path.isdir(res.root) else ml.DATA, SPACE, mod["title"])
            progress("%s: taking its files" % mod["title"])
            done.append((res, s["id"]))
            res.extract(s["id"], path, cancel=cancel)
        if done:
            progress("%s: making its pictures and sounds, this can take some minutes" % mod["title"])
            now = next((m for m in ml.HODMODS.scan(cfg, preparing=mod["id"])[0] if m["id"] == mod["id"]), {})
            why = now.get("reason") if now.get("status") not in ("compatible", "potential") else None   # (a DLC it needs too, say)
    except BaseException as e:
        for res, sid in done:
            _undo(res, sid)
        if isinstance(e, resources.ResourceError) and cancel():
            raise _stopped() from None
        raise
    return ("%s has its files now%s." % (mod["title"], ", but it can't be on yet: %s" % why if why else "")) if done else ""


def _undo(res, sid):
    """The mod has nothing of this game again. (On a full device its record may not have been written: its files are there and count for nothing.)"""
    try:
        res.forget_source(sid)
    except OSError:
        pass
    if not res.record()["sources"]:
        shutil.rmtree(res.folder, ignore_errors=True)


def _stopped():
    from hodlib import resrecipes
    return resrecipes.Stopped()


def fill_all(ml, cfg, progress, cancel, first=None):
    """Every mod here that a kept copy does for, the one asked for first. -> ([what to tell], [what went wrong]). One that can't be made
    doesn't keep the others out."""
    import phone_content
    made, bad = [], []
    for m in sorted((m for m in ml.HODMODS.list(cfg) if not m.get("built_in")), key=lambda m: m["id"] != first):
        try:
            text = fill(ml, cfg, m, progress, cancel)
            if text:
                made.append(text)
        except phone_content.Stopped:
            raise
        except Exception as e:  # noqa: BLE001
            bad.append(phone_content.said(e, m["title"]))
    return made, bad
