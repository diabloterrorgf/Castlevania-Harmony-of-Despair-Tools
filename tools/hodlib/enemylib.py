"""The editor's enemy library: enemies made in the Enemy Maker, kept apart from any level and usable in all of them.

An enemy is projects/enemies/<id>.json:
  {"format": 1, "id", "version", "name", "desc", "base", "kind": "variant" | "clone" | "basegame", stats (customenemies.FIELDS),
   "resist", "bestiary", "portrait" (a picture in projects/assets), "sounds" (clones and
   base-game copies: [{"name", "file": a WAV in projects/assets}], hodlib/enemysounds.py), "art" {hue, sat, light, colors, pages},
   "clone": {"name": "DLL_XXXXX", "image_base": "0x86000000"} (clones only), "gravity" (clones and basegame only: its
   own gravity multiplier, customenemies.clean_gravity; absent = as its base), "boss" / "floor_break" (basegame only:
   the stage's boss or not, and Gergoth's fall, customenemies.BASE_GAME_BOSSES; absent = as its base)}
  * variant: the base's code under a case-flipped name, made per level (hodlib/customenemies.py). Colours belong to
    the base's sprite folder, so in a level they are shared with other variants of the same base.
  * clone: an enemy module of its own (hodlib/enemyclone.py): its own name, guest address, code, globals and sprite
    folder, so its colours and repainted pages are its own, and the original can be in the same stage. It needs its
    modules built (hodlib/enemymodule.py) into projects/enemymods/<name>/<profile>/ and the HoD proxy in the game.
  * basegame: made from a base-game (exe) class (customenemies.BASE_GAME): the class's own code through the HoD proxy,
    no module and nothing to build; an AI (beside the class's own; "only mine" for customenemies.BASE_GAME_REPLACE) and
    colours / repainted pages of its own (classes in customenemies.BASE_GAME_SPRITES), which the proxy loads from the
    level's package.
  * own: made from scratch (hodlib/scratch/ownedit.py, FROM_SCRATCH_ENEMY_DESIGN.md M4): base "own", its own art,
    frames, animations, behaviour and code, described by its "own" section ({"v": 1, name DLL_<ID>, image_base, stem,
    images or sheet, frames, anims, move, from}) and an optional AI ("my AI", compiled into its XEX). Build makes its
    art, XEX and store (projects/enemymods/<name>/own/) and its host libraries; own.json records a SHA-256 of what it
    was built from, so a changed enemy shows as needing a build (build_state).
A level keeps a copy of the enemy (custom_enemies entry with "library": {id, version}); "Update from library" copies
the newer version in again.
A .hodenemy file (zip: enemy.json, assets/..., modules/<profile>/...) shares one enemy.
"""
import io
import json
import math
import os
import random
import re
import shutil
import time
import uuid
import wave
import zipfile

from . import customenemies, identity, library
from . import safejson  # (JSON from outside: depth-checked)

ROOT = library.ROOT
LIB = os.path.join(ROOT, "projects", "enemies")
ASSETS = os.path.join(ROOT, "projects", "assets")
ID_RE = re.compile(r"^[a-z][a-z0-9]{4}\Z")
STATS = tuple(customenemies.FIELDS)
EXT = ".hodenemy"
MAX_PACK = 64 << 20


class EnemyLibError(ValueError):
    pass


class ReplaceQuestion(EnemyLibError):
    """An import would replace the library's copy of a clone with different content (the page asks, then imports
    again with replace=True). Callers that don't ask treat it as a refusal: nothing was written."""


def path(eid):
    if not ID_RE.match(str(eid)):
        raise EnemyLibError("bad enemy id")
    return os.path.join(LIB, eid + ".json")


def clone_name(eid):
    """A clone's game name: DLL_ + its id in capitals (5 characters: within every base's limit of 9)."""
    return "DLL_" + eid.upper()


def _identity_keys(e):
    """The enemy's identity keys as the file holds them: "uuid" (what it is, on every PC; absent only in a file made
    before UUIDs, which load() gives one) and "forked_from" ({"uuid", "name"}: shown in details, never matched)."""
    out = {}
    if e.get("uuid") is not None:
        try:
            out["uuid"] = identity.parse(e["uuid"], "its uuid")
        except identity.IdentityError as ex:
            raise EnemyLibError(str(ex))
    ff = e.get("forked_from")
    if ff is not None:
        try:
            u, n = identity.read_ref(ff, "forked_from")
            out["forked_from"] = identity.ref(u, n[:80])
        except identity.IdentityError:
            pass   # (shown only; a damaged note is dropped, not an error)
    return out


def validate(e):
    """The enemy checked and cleaned (raises EnemyLibError)."""
    if not isinstance(e, dict) or not ID_RE.match(str(e.get("id", ""))):
        raise EnemyLibError("the enemy has no id")
    if e.get("base") == customenemies.OWN_BASE or e.get("kind") == "own":
        return _validate_own(e)
    kind = e.get("kind") if e.get("kind") in ("variant", "clone") else "variant"
    if e.get("base") in customenemies.BASE_GAME:   # (a base-game class: always this kind, whatever the file says)
        kind = "basegame"
    elif e.get("kind") == "basegame":
        raise EnemyLibError("%s is not a base-game enemy" % str(e.get("base"))[:40])
    entry = {k: e[k] for k in ("id", "base", "name", "desc", "bestiary", "portrait", "sounds", "resist", "gravity", "boss", "floor_break") + STATS if k in e}
    if kind == "basegame":
        entry["art"] = e.get("art") or {}
    if kind == "clone":
        cl = e.get("clone") or {}
        entry["clone"] = {"name": cl.get("name"), "image_base": cl.get("image_base")}
        if isinstance(cl.get("boss"), bool):   # (customenemies.check_project keeps it only when unlike its base)
            entry["clone"]["boss"] = cl["boss"]
        if cl.get("name") != clone_name(e["id"]):
            raise EnemyLibError("a clone's game name follows its id")
        entry["art"] = e.get("art") or {}
    try:
        enemies, _ = customenemies.check_project({"custom_enemies": [entry]})
        art = customenemies.clean_art(e.get("name") or e["id"], e.get("art") or {}) if e.get("art") else {}
    except customenemies.CustomEnemyError as ex:
        raise EnemyLibError(str(ex))
    c = dict(enemies[0])
    c.pop("library", None)
    c.pop("ai_note", None)   # (a level build's note; the library keeps the AI as it was made, below)
    out = {"format": 1, "id": e["id"], "version": _int(e.get("version"), "version"), "kind": kind}
    out.update(_identity_keys(e))
    out.update(c)
    if art:
        out["art"] = art
    else:
        out.pop("art", None)
    out.pop("ai", None)   # (kept below as made, with its draft error)
    if kind == "basegame" and e.get("art") and e["base"] not in customenemies.BASE_GAME_SPRITES:
        raise EnemyLibError("colours of its own are not available for %s yet" % e["base"])
    if kind == "basegame" and isinstance(e.get("ai"), dict) and e["ai"].get("mode", "original") not in customenemies.basegame_modes(e["base"]):
        raise EnemyLibError("\"only my AI\" is not available for %s yet: pick \"its base's AI plus mine\"" % e["base"])
    if kind == "clone":
        out["clone"] = {"name": c["clone"]["name"], "image_base": "0x%08X" % c["clone"]["image_base"]}
        if "boss" in c["clone"]:   # (the stage's boss or not, unlike its base: enemyclone.clone_fixes)
            out["clone"]["boss"] = c["clone"]["boss"]
    if kind in ("clone", "basegame"):
        if e.get("ai"):   # (its AI: hodlib/enemyai.py; a draft that does not compile yet is kept, with its error)
            from . import enemyai
            try:
                out["ai"], _, _ = enemyai.check(e["ai"], e.get("base"), [s["name"] for s in c.get("sounds") or []])
            except enemyai.ScriptError as ex:
                if not isinstance(e["ai"], dict) or e["ai"].get("mode") not in enemyai.MODES:
                    raise EnemyLibError("the AI is damaged (%s)" % ex)
                keep = {k: e["ai"][k] for k in ("mode", "level", "rules", "graph", "script", "timeline") if k in e["ai"]}
                try:
                    safejson.check_depth(keep, safejson.MAX_DEPTH - 8)   # (a draft is saved as it is: room for its files)
                except ValueError:
                    raise EnemyLibError("the AI is damaged (nested too deep)")
                try:   # (plain JSON only: NaN or Infinity would make the library unreadable for the pages)
                    text = json.dumps(keep, default=str, allow_nan=False)
                except ValueError:
                    raise EnemyLibError("the AI is damaged (a number that is not finite)")
                if len(text) > enemyai.MAX_SCRIPT * 10:   # (all forms together, as check() keeps them)
                    raise EnemyLibError("the AI is too large")
                out["ai"] = json.loads(text)
                out["ai_error"] = str(ex)
    elif e.get("ai") and (not isinstance(e["ai"], dict) or e["ai"].get("mode", "original") != "original"):
        raise EnemyLibError("only enemies with their own module (clones) or made from base-game enemies can have AI of their own")
    out["modified"] = _int(e.get("modified"), "save time")
    return out


def _own_entry(own):
    """A level's "own" part of an enemy made from scratch: its module's name and address (+ its shots' names, M5)."""
    out = {"name": own["name"], "image_base": own["image_base"]}
    if own.get("shots"):
        out["shots"] = [s["name"] for s in own["shots"]]
    if own.get("boss"):   # (a boss: the level check counts it among the stage's bosses; ownkind.stage checks the build)
        out["boss"] = True
    return out


def _own_shots(own):
    from .scratch import ownkind
    return ownkind.own_shots([s["name"] for s in own.get("shots") or ()], int(own["image_base"], 16))


def _validate_own(e):
    """validate() for an enemy made from scratch (kind "own", base "own")."""
    from .scratch import ownedit
    if e.get("base") != customenemies.OWN_BASE or e.get("kind", "own") != "own":
        raise EnemyLibError("an enemy made from scratch has the base \"own\" and the kind \"own\"")
    try:
        own = ownedit.validate(e.get("own"), str(e.get("name") or e["id"])[:40])
    except ownedit.OwnEditError as ex:
        raise EnemyLibError(str(ex))
    if own["name"] != clone_name(e["id"]) or own["stem"] != e["id"]:
        raise EnemyLibError("an enemy made from scratch has the game name and sprite stem of its id")
    entry = {k: e[k] for k in ("id", "base", "name", "desc", "bestiary", "portrait", "sounds", "resist") + STATS if k in e}
    entry["own"] = _own_entry(own)
    try:
        enemies, _ = customenemies.check_project({"custom_enemies": [entry]})
    except customenemies.CustomEnemyError as ex:
        raise EnemyLibError(str(ex))
    c = dict(enemies[0])
    for k in ("library", "ai_note", "ai", "own"):
        c.pop(k, None)
    out = {"format": 1, "id": e["id"], "version": _int(e.get("version"), "version"), "kind": "own"}
    out.update(_identity_keys(e))
    out.update(c)
    out["own"] = own
    if e.get("ai"):   # (its AI, compiled into its XEX for "my AI"; a draft that does not compile yet is kept, with its error)
        from . import enemyai
        from .scratch import aicomp
        try:
            out["ai"], _, _ = aicomp.check_ai(e["ai"], _own_shots(own), [x["name"] for x in c.get("sounds") or ()])
        except enemyai.ScriptError as ex:
            out["ai"] = _ai_draft(e["ai"], ex)
            out["ai_error"] = str(ex)
    out["modified"] = _int(e.get("modified"), "save time")
    return out


def _ai_draft(ai, ex):
    """An AI that does not compile yet, kept as it is (as validate does for clones)."""
    from . import enemyai
    if not isinstance(ai, dict) or ai.get("mode") not in enemyai.MODES:
        raise EnemyLibError("the AI is damaged (%s)" % ex)
    keep = {k: ai[k] for k in ("mode", "level", "rules", "graph", "script", "timeline") if k in ai}
    try:
        safejson.check_depth(keep, safejson.MAX_DEPTH - 8)
        text = json.dumps(keep, default=str, allow_nan=False)
    except ValueError:
        raise EnemyLibError("the AI is damaged (nested too deep, or a number that is not finite)")
    if len(text) > enemyai.MAX_SCRIPT * 10:
        raise EnemyLibError("the AI is too large")
    return json.loads(text)


def _int(v, what):
    """A whole number field of an enemy file (missing: 0); anything else is a damaged file, not a crash."""
    try:
        n = int(v or 0)
    except (TypeError, ValueError, OverflowError):
        raise EnemyLibError("the enemy's %s is damaged" % what)
    if not 0 <= n < 1 << 53:
        raise EnemyLibError("the enemy's %s is out of range" % what)
    return n


def _engine_now():
    try:
        from .enemymodule import engine_version
        return engine_version()
    except OSError:   # (no engine sources here: nothing to compare)
        return None


def _boss_as_now(d, e, prof):
    """Whether a clone's built module has its "counts as the stage's boss" setting as it is now (enemyclone.clone_fixes:
    built into its code); an unreadable description counts as not."""
    try:
        with open(os.path.join(d, "%s.%s.json" % (e["clone"]["name"], prof)), encoding="utf-8") as f:
            return safejson.load(f).get("boss") == e["clone"].get("boss")
    except (OSError, ValueError, AttributeError):
        return False


def _engine_of(d, name, prof):
    """The AI engine a built module records; None when it records none (built before modules recorded it), its JSON is
    missing or unreadable, or these tools' own engine is unknown. None never equals the current engine, so the module
    is flagged (old_engine_notes asks only when the current one is known)."""
    now = _engine_now()
    if now is None:
        return None
    try:
        with open(os.path.join(d, "%s.%s.json" % (name, prof)), encoding="utf-8") as f:
            return safejson.load(f).get("engine")
    except (OSError, ValueError, AttributeError):
        return None


def old_engine_notes(project):
    """Notes (never refusals) for the level's cloned enemies whose built modules record other AI engine sources than
    these tools' (older or newer tools alike: a hash tells no order; or none: built before 0.1.1): what a chapter or
    share pack carries would run with the rules it was built with."""
    now = _engine_now()
    if now is None:
        return []
    out = []
    for c in project.get("custom_enemies") or [] if isinstance(project, dict) else []:
        clone = c.get("clone") if isinstance(c, dict) else None
        name = str(clone.get("name", "")) if isinstance(clone, dict) else ""
        if not customenemies.clone_letters_ok(name):
            continue
        built = customenemies.module_profiles(name)
        if any(_engine_of(d, name, prof) != now for prof, d in built.items()):
            label = " ".join(str(c.get("name") or name).split())[:40] or name
            out.append("%s: its enemy module was built with different AI rules than these tools: rebuild it in the Enemy "
                       "Maker (Build modules), then export again (until then it runs with the rules it was built with)"
                       % label)
    return out


def _content(e, pic_bytes=None):
    """An enemy without its save time: two copies of one version compare by what they hold. With pic_bytes(name), its
    pictures compare by their bytes, not their names (an import may have had to rename one)."""
    out = {k: v for k, v in e.items() if k != "modified"}
    if pic_bytes:
        import hashlib

        def h(p):
            return hashlib.sha256(pic_bytes(p) or b"").hexdigest() if p else p
        out = json.loads(json.dumps(out))
        if out.get("portrait"):
            out["portrait"] = h(out["portrait"])
        if isinstance(out.get("sounds"), list):   # (its sounds' WAV files: by their bytes, the names stay)
            out["sounds"] = [dict(s, file=h(s.get("file"))) for s in out["sounds"] if isinstance(s, dict)]
        pages = (out.get("art") or {}).get("pages")
        if isinstance(pages, dict):
            out["art"]["pages"] = {k: h(v) for k, v in pages.items()}
        own = out.get("own")
        if isinstance(own, dict):   # (an enemy made from scratch: its frame pictures)
            if isinstance(own.get("images"), list):
                own["images"] = [h(p) for p in own["images"]]
            if isinstance(own.get("sheet"), dict):
                own["sheet"]["image"] = h(own["sheet"].get("image"))
    return out


def _indexed_png(blob):
    try:
        from PIL import Image
        with Image.open(io.BytesIO(blob)) as im:
            return im.format == "PNG" and im.mode in ("P", "L")   # (as spritepages.png_indices)
    except Exception:  # noqa: BLE001
        return False


def _sound_problem(blob):
    """Why a .hodenemy's sound file is not usable (enemysounds.read_wav's rules, on bytes), or ''."""
    from . import enemysounds as es
    try:
        with wave.open(io.BytesIO(blob), "rb") as w:
            if w.getnchannels() != es.CHANNELS or w.getsampwidth() != 2 or w.getframerate() != es.RATE:
                return "not 16-bit mono %d Hz" % es.RATE
            n = w.getnframes()
            if not 0 < n <= int(es.MAX_SECONDS * es.RATE) + 1:
                return "empty or longer than %g s" % es.MAX_SECONDS
            if len(w.readframes(n)) != n * 2:
                return "cut short"
    except (OSError, EOFError, wave.Error):
        return "not a usable WAV"
    return ""


def _asset_bytes(p):
    try:
        with open(os.path.join(ASSETS, p), "rb") as f:
            return f.read()
    except OSError:
        return b""


def load(eid):
    try:
        p = path(eid)
        with open(p, "rb") as f:
            raw = f.read()
        e = validate(safejson.loads(raw))
        if "uuid" not in e:   # (made before UUIDs: a random one at first sight, written into the file (design 9.3))
            e["uuid"] = identity.mint()
            try:
                if e["id"] != eid:   # (a file copied under another name: never written over that other enemy's file)
                    raise OSError("file name and id differ")
                _write(e)
            except OSError:   # (not writable: a stable one from the file's bytes, so it is the same on the next read)
                import hashlib
                e["uuid"] = identity.migrate_hodenemy(hashlib.sha256(raw).hexdigest())
        return e
    except FileNotFoundError:
        raise EnemyLibError("there is no enemy %s in the library" % eid)
    except (ValueError, TypeError, OverflowError, AttributeError) as ex:
        raise EnemyLibError("%s is damaged (%s)" % (eid, ex))


def list_all():
    """Every enemy of the library (damaged files are listed with their error)."""
    out = []
    for f in sorted(os.listdir(LIB)) if os.path.isdir(LIB) else []:
        if not f.endswith(".json") or not ID_RE.match(f[:-5]):
            continue
        try:
            e = load(f[:-5])
            if e["kind"] == "clone":
                built = customenemies.module_profiles(e["clone"]["name"])
                e["modules"] = sorted(built)
                e["modules_old_engine"] = sorted(p for p, d in built.items() if _engine_of(d, e["clone"]["name"], p) != _engine_now()
                                                 or not _boss_as_now(d, e, p))
            elif e["kind"] == "own":
                e["build"] = build_state(e)
                e["modules"] = e["build"]["modules"]
            out.append(e)
        except EnemyLibError as ex:
            out.append({"id": f[:-5], "error": str(ex)})
    twins = {}
    for e in out:
        if e.get("uuid"):
            twins.setdefault(e["uuid"], []).append(e["id"])
    for e in out:   # (two files with one uuid: a copy made outside the tools, design 12 D3; the page asks)
        if e.get("uuid") and len(twins[e["uuid"]]) > 1:
            e["uuid_twins"] = [i for i in twins[e["uuid"]] if i != e["id"]]
    return out


def duplicate(eid):
    """A copy of a variant or base-game copy under a new id with a new uuid (and forked_from), saved; returns it. A
    clone or an enemy made from scratch cannot be: its modules are built for its name."""
    e = load(eid)
    if e["kind"] in ("clone", "own"):
        raise EnemyLibError("an enemy with a module of its own cannot be duplicated: its modules are built for its name")
    nid = _new_id()
    e["id"] = nid
    e["uuid"], e["forked_from"] = identity.fork(e["uuid"], e["name"])
    e["name"] = ("%s copy" % e["name"])[:40]
    e["version"] = 0
    return save(e)


def new_identity(eid):
    """Give the enemy its own identity (a copy made outside the tools, design 12 D3): a new uuid, forked_from the old."""
    e = load(eid)
    e["uuid"], e["forked_from"] = identity.fork(e["uuid"], e["name"])
    _write(e)
    return e


def save(e, version=None, keep_uuid=False):
    """Write the enemy (its version goes up by one, or is `version` when given: an import keeps the file's);
    returns what was written. (M5) An enemy made from scratch that has projectiles gets a guest address for their
    module the first time (kept after: its host libraries are built for it)."""
    old = None
    try:
        old = load(e["id"])
    except EnemyLibError:
        pass
    own = e.get("own") if isinstance(e, dict) else None
    if isinstance(own, dict) and own.get("shots") and not own.get("shot_base"):
        keep = old.get("own", {}).get("shot_base") if old and old.get("kind") == "own" else None
        if not keep:   # (never its own address: a new enemy's is not in the library yet)
            for _ in range(64):
                sb = "0x%08X" % free_slot()
                if sb.lower() != str(own.get("image_base", "")).lower():
                    keep = sb
                    break
            else:
                raise EnemyLibError("no free guest address left for its projectiles' module")
        e = dict(e, own=dict(own, shot_base=keep))
    e = validate(e)
    same_module = lambda a, b: (a["name"], a["image_base"]) == (b["name"], b["image_base"])   # (its "boss" may change: a rebuild)
    if old and old["kind"] == "clone" and (e["kind"] != "clone" or not same_module(old["clone"], e["clone"]) or old["base"] != e["base"]):
        raise EnemyLibError("a cloned enemy keeps its base and kind (its modules are built for them): make a new one")
    if old and old["kind"] == "own" and (e["kind"] != "own" or old["own"]["name"] != e["own"]["name"]
                                         or old["own"]["image_base"] != e["own"]["image_base"]):
        raise EnemyLibError("an enemy made from scratch keeps its kind, game name and guest address: make a new one")
    if old and old["kind"] == "own" and old["own"].get("shot_base") and e["own"].get("shot_base") not in (None, old["own"]["shot_base"]):
        raise EnemyLibError("an enemy made from scratch keeps its projectiles' guest address: make a new one")
    if old and old["kind"] == "own" and old["own"].get("shot_base") and not e["own"].get("shot_base"):
        e["own"]["shot_base"] = old["own"]["shot_base"]   # (its shots removed: the address stays its own)
    if old and old.get("uuid") and not (keep_uuid and e.get("uuid")):   # (an enemy's uuid never changes by saving: the page's copy may be older or lack it)
        e["uuid"] = old["uuid"]
        if "forked_from" in old:
            e["forked_from"] = old["forked_from"]
        else:
            e.pop("forked_from", None)
    elif "uuid" not in e:
        e["uuid"] = identity.mint()
    e["version"] = (old["version"] if old else 0) + 1 if version is None else max(int(version), 1)
    e["modified"] = int(time.time())
    _write(e)
    return e


def _write(e):
    os.makedirs(LIB, exist_ok=True)
    tmp = path(e["id"]) + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(e, f, indent=1, ensure_ascii=False)
    os.replace(tmp, path(e["id"]))


def delete(eid):
    """Take an enemy out of the library. A clone's built modules stay (projects/enemymods): levels that use it keep
    working, as their copies need them."""
    load(eid)
    os.remove(path(eid))


# ------------------------------------------------------------------------------------------------ leftover builds
BUILD_RE = re.compile(r"DLL_[A-Za-z0-9]{5}")


def _project_clone_names(kinds=("clone", "own")):
    """{lower clone name: [level names]} of the levels in projects/ (a level that can't be read uses nothing); kinds:
    the custom-enemy sections counted (a clone's "clone", a from-scratch enemy's "own")."""
    out = {}
    d = os.path.join(ROOT, "projects")
    for f in sorted(os.listdir(d)) if os.path.isdir(d) else []:
        if not f.lower().endswith(".json"):
            continue
        try:
            with open(os.path.join(d, f), encoding="utf-8") as fh:
                proj = safejson.load(fh)
        except (OSError, ValueError, RecursionError):
            continue
        ces = proj.get("custom_enemies") if isinstance(proj, dict) else None
        for e in ces if isinstance(ces, list) else []:
            c = e.get("clone") if isinstance(e, dict) and "clone" in kinds else None
            if isinstance(c, dict) and isinstance(c.get("name"), str):
                out.setdefault(c["name"].lower(), []).append(f[:-5])
            c = e.get("own") if isinstance(e, dict) and "own" in kinds else None   # (made from scratch: kept the same way)
            if isinstance(c, dict) and isinstance(c.get("name"), str):
                out.setdefault(c["name"].lower(), []).append(f[:-5])
    return out


def _foreign_modules(name):
    """{profile: folder} of the host libraries kept under `name` that no from-scratch build made (no XEX record, or
    unreadable): a deleted clone's, whose levels may still use them."""
    from .scratch import ownkind
    out = {}
    for prof, d in customenemies.module_profiles(name).items():
        ok, xs = ownkind._module_xex_sha(ownkind.module_json(d, name, prof))
        if xs is None:
            out[prof] = d
    return out


def _own_name_clash(name):
    """Why a from-scratch enemy named `name` must not build or import its modules here (a deleted clone's host
    libraries under that name that levels still use: an own build would overwrite them), or None."""
    if not _foreign_modules(name):
        return None
    levels = _project_clone_names(("clone",)).get(name.lower())
    if not levels:
        return None
    return ("its game name %s is held by the kept modules of a cloned enemy that is no longer in the library, which "
            "the level%s %s still use%s: building it would replace them and break those levels (take that enemy out of "
            "them first)" % (name, "s" if len(levels) > 1 else "", ", ".join(levels[:3]), "" if len(levels) > 1 else "s"))


def _drop_foreign_modules(name):
    """Remove the unused host libraries of a deleted clone kept under `name` (renamed away first). -> profiles."""
    gone = []
    for prof, d in _foreign_modules(name).items():
        old = "%s.%s.old" % (d, uuid.uuid4().hex[:6])
        try:
            os.rename(d, old)
        except OSError:
            continue
        shutil.rmtree(old, ignore_errors=True)
        gone.append(prof)
    return gone


def build_users(market=None):
    """{lower clone name: [who still needs its built modules]}: library enemies (Build modules makes them again,
    but at the same guest address only while it is kept), levels in projects/ (their installs copy the modules from
    here), and installed packages in `market` (they hold the address)."""
    users = {}
    for e in list_all():
        if e.get("kind") == "clone":
            users.setdefault(e["clone"]["name"].lower(), []).append("the library enemy %s" % e.get("name", e["id"]))
        elif e.get("kind") == "own":
            users.setdefault(e["own"]["name"].lower(), []).append("the library enemy %s" % e.get("name", e["id"]))
        elif e.get("error"):   # (a library file that can't be read now may still be a clone: its build stays)
            users.setdefault(clone_name(e["id"]).lower(), []).append("the damaged library file %s.json" % e["id"])
    for n, levels in _project_clone_names().items():
        users.setdefault(n, []).extend("the level %s" % x for x in levels)
    if market:
        from . import enemyproxy
        for prof in ("dojutsu", "wrexxial"):
            for folder, info, _ in enemyproxy.package_modules(market, prof):
                who = "the installed package %s" % os.path.basename(folder)
                if who not in users.get(info["name"].lower(), []):
                    users.setdefault(info["name"].lower(), []).append(who)
    return users


def stored_builds():
    """[(clone name, folder)] of the built modules kept in projects/enemymods (any recomp, any layout)."""
    store = customenemies.module_store()
    return [(n, os.path.join(store, n)) for n in sorted(os.listdir(store)) if os.path.isdir(store)
            and BUILD_RE.fullmatch(n) and os.path.isdir(os.path.join(store, n))] if os.path.isdir(store) else []


def leftover_builds(market=None):
    """[{"name", "profiles"}] of the kept builds nothing uses (each holds a guest address for good). Folders a
    removal left half deleted (DLL_X.<hex>.old) are swept here."""
    store = customenemies.module_store()
    for n in os.listdir(store) if os.path.isdir(store) else []:
        if re.fullmatch(r"DLL_[A-Za-z0-9]{5}\.[0-9a-f]{6}\.old", n):
            shutil.rmtree(os.path.join(store, n), ignore_errors=True)
    users = build_users(market)
    return [{"name": n, "profiles": sorted(p for p in os.listdir(d) if os.path.isdir(os.path.join(d, p)))}
            for n, d in stored_builds() if n.lower() not in users]


WORK = os.path.join(ROOT, "work", "enemy_modules")   # (a module build's own folder per recomp, and the clone image)


def _work_dirs(name):
    """The build folders of clone `name` under work/enemy_modules (one per recomp, plus its xex image)."""
    out = []
    for d in os.listdir(WORK) if os.path.isdir(WORK) else []:
        p = os.path.join(WORK, d, name) if d != "xex" else os.path.join(WORK, d, name + ".dll")
        if os.path.exists(p):
            out.append(p)
    return out


def _size(p):
    if os.path.isfile(p):
        return os.path.getsize(p)
    total = 0
    for dp, _, fs in os.walk(p):
        for f in fs:
            try:
                total += os.path.getsize(os.path.join(dp, f))
            except OSError:
                pass
    return total


def _drop(p):
    if os.path.isdir(p):
        shutil.rmtree(p, ignore_errors=True)
    else:
        try:
            os.remove(p)
        except OSError:
            pass


def _busy(p):
    """True while a module build (in any process: the Enemy Maker's, a from-scratch build) may be using p: a build
    folder whose busy mark is fresh, or a clone image written less than BUSY_HOURS ago (build_modules reads it for each
    recomp in turn)."""
    import time
    from . import enemymodule
    m = os.path.join(p, enemymodule.BUSY) if os.path.isdir(p) else p   # (the clone image xex/<NAME>.dll: a file,
    try:                                                                   #  written as build_modules starts)
        return time.time() - os.path.getmtime(m) < enemymodule.BUSY_HOURS * 3600
    except OSError:
        return False


def leftover_work(skip=None):
    """[(path, bytes)] of build folders left in work/enemy_modules by earlier builds (a finished module is kept in the
    module store, so these are never needed again), except clone `skip`'s (its build may be running now)."""
    out = []
    for d in os.listdir(WORK) if os.path.isdir(WORK) else []:
        sub = os.path.join(WORK, d)
        if not os.path.isdir(sub):
            continue
        for n in os.listdir(sub):
            stem = n[:-4] if d == "xex" and n.lower().endswith(".dll") else n
            if not re.fullmatch(r"DLL_[A-Za-z0-9]{5}", stem) or (skip and stem.lower() == skip.lower()):
                continue
            p = os.path.join(sub, n)
            if _busy(p):
                continue
            out.append((p, _size(p)))
    return out


def sweep_work(skip=None):
    """Remove leftover_work(skip); returns the bytes freed (what is gone afterwards)."""
    freed = 0
    for p, b in leftover_work(skip):
        _drop(p)
        if not os.path.exists(p):
            freed += b
    return freed


def remove_builds(names, market=None):
    """Remove the kept builds `names` that nothing uses (checked again here); returns {"removed": [..], "kept":
    {name: why}}."""
    users = build_users(market)
    have = dict(stored_builds())
    out = {"removed": [], "kept": {}}
    for n in names:
        n = str(n)
        if n not in have:
            out["kept"][n] = "no such build"
        elif n.lower() in users:
            out["kept"][n] = "still used by " + ", ".join(users[n.lower()][:3])
        else:
            gone = "%s.%s.old" % (have[n], uuid.uuid4().hex[:6])
            try:   # (renamed first: a build half deleted would look like one that can be used)
                os.rename(have[n], gone)
            except OSError as e:
                out["kept"][n] = "could not be removed (%s)" % (e.strerror or e)
                continue
            shutil.rmtree(gone, ignore_errors=True)
            for p in _work_dirs(n):   # (its build folders too: ~140 MB per recomp)
                _drop(p)
            out["removed"].append(n)
    return out


ID_LETTERS, ID_CHARS = "abcdefghijkmnpqrstuvwxyz", "abcdefghijkmnpqrstuvwxyz23456789"


def _new_id():
    taken = {f[:-5] for f in os.listdir(LIB)} if os.path.isdir(LIB) else set()
    taken |= {n[4:].lower() for n in os.listdir(customenemies.module_store())} if os.path.isdir(customenemies.module_store()) else set()
    rnd = random.SystemRandom()
    while True:   # (3 letters at least: each package gets its own case flip of a clone's name)
        eid = rnd.choice(ID_LETTERS) + "".join(rnd.choice(ID_CHARS) for _ in range(4))
        if eid not in taken and sum(c.isalpha() for c in eid) >= 3 and "dll_" + eid not in ("dll_fcaxe", "dll_fcbat", "dll_fcskl"):
            return eid


def used_slots(market=None):
    """Guest image bases taken: the library's clones, every built module kept here (also those that came with
    levels), and the modules of the packages installed in `market`."""
    used = set()
    for e in list_all():
        if e.get("kind") == "clone":
            used.add(int(e["clone"]["image_base"], 16))
        elif e.get("kind") == "own":   # (made from scratch: its module holds an address as a clone's does)
            used.add(int(e["own"]["image_base"], 16))
            if e["own"].get("shot_base"):   # (M5: and its shot module another)
                used.add(int(e["own"]["shot_base"], 16))
    store = customenemies.module_store()
    levels = None
    for name in os.listdir(store) if os.path.isdir(store) else []:
        if os.path.isfile(os.path.join(store, name, "own", "own.json")):   # (made from scratch, stored only: while
            if levels is None:                                               #  levels use it, its address is theirs)
                levels = _project_clone_names()
            if name.lower() in levels:
                try:
                    from .scratch import ownkind
                    info = ownkind.read_store(os.path.join(store, name, "own"))
                    used.add(int(str(info.get("image_base", "")), 16))
                    if info.get("shot_base"):
                        used.add(int(str(info["shot_base"]), 16))
                except (OSError, ValueError, TypeError, AttributeError, RecursionError, customenemies.CustomEnemyError):
                    pass
        for prof, d in customenemies.module_profiles(name).items():
            try:
                with open(os.path.join(d, "%s.%s.json" % (name, prof)), encoding="utf-8") as f:
                    used.add(int(str(safejson.load(f).get("image_base", "")), 16))
            except (OSError, ValueError, AttributeError):
                pass
    if market:
        from . import enemyproxy
        for prof in ("dojutsu", "wrexxial"):
            for _, info, _ in enemyproxy.package_modules(market, prof):
                used.add(info["image_base"])
    return used


def free_slot(market=None):
    """A free guest address, picked at random among the free ones: authors who never met each other then rarely pick
    the same one (two levels whose clones share an address cannot be installed together). The slots the CotM
    enemies' modules keep for themselves (moduleclone.RESERVED_SLOTS) are never picked. Slots 0-31 come first while
    one is free (a clone there also loads with a proxy older than the 64 slots); then slots 32-63."""
    from .enemyclone import SLOTS, SLOT_RUNS, SLOT_COUNT
    from .moduleclone import RESERVED_SLOTS
    used = set(used_slots(market)) | set(RESERVED_SLOTS) | customenemies.kit_slots()   # (and the game mods' enemy kits')
    first = SLOT_RUNS[0][1]
    for run in (SLOTS[:first], SLOTS[first:]):
        free = [b for b in run if b not in used]
        if free:
            return random.SystemRandom().choice(free)
    raise EnemyLibError("every guest address for cloned enemies is in use (%d): free one first" % SLOT_COUNT)


def new(base, kind, content_dir, market=None):
    """A new enemy made from `base` (the base's own values), not saved yet."""
    if base == customenemies.OWN_BASE or kind == "own":
        return _new_own(market)
    folders = customenemies.package_folders(content_dir)
    try:
        if base in customenemies.BASE_GAME:   # (the game's own record; no module, so no guest address)
            rec, _ = customenemies.basegame_record(base, folders=folders)
            kind = "basegame"
        else:
            rec, _ = customenemies.base_record(base, folders)
            if kind == "basegame":
                raise customenemies.CustomEnemyError("%s is not a base-game enemy" % base)
    except customenemies.CustomEnemyError as ex:
        raise EnemyLibError(str(ex))
    v = customenemies.record_values(rec)
    eid = _new_id()
    e = {"id": eid, "uuid": identity.mint(), "version": 0, "kind": kind, "base": base, "name": "New enemy", "desc": "", "bestiary": True}
    e.update({k: v[k] for k in STATS})
    e["hp"] = max(1, e["hp"])
    e["resist"] = v["resist"]
    if kind == "clone":
        e["clone"] = {"name": clone_name(eid), "image_base": "0x%08X" % free_slot(market)}
    return validate(e)


# ------------------------------------------------------------------------------------------------ quick variants
# A quick variant (T-em-quick-variants): one step from an existing enemy to a new library enemy with its own name,
# colours and stats, keeping the source's code, AI, animations and sounds. It is an ordinary library enemy of the
# source's kind (a DLC base: a variant, or a clone when asked; a base-game class: a base-game copy; a library enemy:
# its kind, a clone getting a name and guest address of its own), so it lists, places and packages like any other.
# Size is not offered: see ENEMY_AI.md "Quick variants: why no size".
VARIANT_ART_KEYS = ("hue", "sat", "light", "tint", "tint_amount", "swap", "colors")
ITEM_STATS = ("common", "rare", "soul")   # (item references: set only, never multiplied)


def _rounded(v):
    return int(math.floor(v + 0.5))


def variant_stat(key, now, how):
    """One stat of a quick variant: how = {"mul": x} (now times x, rounded) or {"set": v} (v), kept within
    customenemies.LIMITS. Raises EnemyLibError."""
    lo, hi = customenemies.LIMITS[key]
    if not isinstance(how, dict) or len(how) != 1 or next(iter(how)) not in ("mul", "set"):
        raise EnemyLibError("%s: give {\"mul\": x} or {\"set\": value}" % key)
    (op, v), = how.items()
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v):
        raise EnemyLibError("%s must be a number" % key)
    if op == "mul":
        if key in ITEM_STATS:
            raise EnemyLibError("%s is an item: set it, don't multiply it" % key)
        if not 0 <= v <= 1000:
            raise EnemyLibError("%s: the multiplier must be 0-1000" % key)
        v = _rounded(int(now or 0) * v)
    elif key not in ITEM_STATS:
        v = _rounded(v)
    elif v != int(v):
        raise EnemyLibError("%s must be a whole number" % key)
    return min(max(int(v), lo), hi)


def variant_resist(now, spec):
    """A quick variant's resistances: spec {element (index 0-10 or its name, customenemies.ELEMENTS): {"set": v} or
    {"add": n}} over `now`, or a list of 11 exact values; each kept within -100..100 (weak .. immune)."""
    n = customenemies.RESIST[1]
    out = [int(x) for x in (now or [0] * n)]
    if isinstance(spec, list):
        if len(spec) != n:
            raise EnemyLibError("resistances: give %d values" % n)
        spec = {i: {"set": v} for i, v in enumerate(spec)}
    if not isinstance(spec, dict):
        raise EnemyLibError("resistances: give an object or a list")
    names = [x.lower() for x in customenemies.ELEMENTS]
    for k, how in spec.items():
        k = str(k)
        i = int(k) if k.isascii() and k.isdigit() else names.index(k.lower()) if k.lower() in names else -1
        if not 0 <= i < n:
            raise EnemyLibError("resistances: no element %r" % k[:20])
        if not isinstance(how, dict) or len(how) != 1 or next(iter(how)) not in ("set", "add"):
            raise EnemyLibError("resistances: give {\"set\": value} or {\"add\": n}")
        (op, v), = how.items()
        if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v):
            raise EnemyLibError("resistances must be numbers")
        out[i] = min(max(_rounded(v if op == "set" else out[i] + v), -100), 100)
    return out


def make_variant(source, spec, content_dir, market=None, save_it=True):
    """A quick variant of `source` ({"id": a library enemy} or {"base": a DLC base or base-game class}) with `spec`:
    {"name" (required), "desc", "kind" ("variant" or "clone": a DLC base only, "variant" when absent), "art" (keys of
    VARIANT_ART_KEYS over the source's colours; null removes one), "stats" ({stat: {"mul"|"set": v}}), "resist"
    (variant_resist)}. Saved and returned (save_it=False: checked and returned, nothing written: the dialog's live
    values). Its forked_from names the source enemy. Raises EnemyLibError."""
    if not isinstance(spec, dict) or not isinstance(source, dict):
        raise EnemyLibError("damaged variant request")
    name = customenemies._clean_text(spec.get("name"), 40)
    if not name:
        raise EnemyLibError("give the variant a name")
    if source.get("id"):
        src = load(str(source["id"]))
        if src["kind"] == "own":
            raise EnemyLibError("an enemy made from scratch has no quick variants: its art and code are built for its "
                                "own name (copy its pieces with \"Start from…\" instead)")
        keep = ("base", "kind", "desc", "bestiary", "portrait", "sounds", "resist", "gravity", "boss", "floor_break",
                "art", "ai") + STATS
        e = {k: json.loads(json.dumps(src[k])) for k in keep if k in src}
        e["id"] = _new_id()
        if src["kind"] == "clone":   # (a module of its own: a new game name and guest address; its boss setting kept)
            e["clone"] = {"name": clone_name(e["id"]), "image_base": "0x%08X" % free_slot(market)}
            if "boss" in src["clone"]:
                e["clone"]["boss"] = src["clone"]["boss"]
        e["uuid"], e["forked_from"] = identity.fork(src["uuid"], src["name"])
    elif source.get("base"):
        base = str(source["base"])
        kind = spec.get("kind") or "variant"
        if kind not in ("variant", "clone"):
            raise EnemyLibError("a variant of a game enemy is a variant or a clone")
        if base == customenemies.OWN_BASE or customenemies.is_mod_base(base):
            raise EnemyLibError("%s has no quick variants" % base[:40])
        e = new(base, "variant" if base in customenemies.BASE_GAME else kind, content_dir, market)
        e.pop("uuid", None)
        e["uuid"] = identity.mint()
    else:
        raise EnemyLibError("pick the enemy to make a variant of")
    e["version"] = 0
    e["name"] = name
    if spec.get("desc") is not None:
        e["desc"] = customenemies._clean_text(spec["desc"], 120)
    if spec.get("art") is not None:
        if not isinstance(spec["art"], dict):
            raise EnemyLibError("colours must be an object")
        before = dict(e.get("art") or {})
        a = dict(e.get("art") or {})
        for k, v in spec["art"].items():
            if k not in VARIANT_ART_KEYS:
                raise EnemyLibError("colours: %r can't be set here" % str(k)[:20])
            if v is None:
                a.pop(k, None)
            else:
                a[k] = v
        if a != before and e["kind"] == "variant" and e["base"] not in customenemies.BASE_GAME:
            # (a DLC variant runs the official module, which draws with the official DLC's sprite files: its colours
            #  never reach the game, B-em-dlc-variant-colours; GTC 7 2026-12-12 pair D. An own module's do)
            raise EnemyLibError("a variant of a DLC enemy draws with the official DLC's sprites in the game, so its "
                                "colours can't change: make it as an own module (clone) to change them")
        if a:
            e["art"] = a
        else:
            e.pop("art", None)
    locked = e["base"] in customenemies.BASE_GAME_BASE_STATS
    stats = spec.get("stats") or {}
    if not isinstance(stats, dict):
        raise EnemyLibError("stats must be an object")
    if locked and (stats or spec.get("resist")):
        raise EnemyLibError("a copy of %s fights with its base's own stats and resistances: they can't be changed"
                            % e["base"])
    for k, how in stats.items():
        if k not in STATS:
            raise EnemyLibError("no stat %r" % str(k)[:20])
        e[k] = variant_stat(k, e.get(k), how)
    if spec.get("resist") is not None:
        e["resist"] = variant_resist(e.get("resist"), spec["resist"])
    return save(e) if save_it else validate(e)


def _new_own(market=None):
    """A new enemy made from scratch (no art yet), with the from-scratch record defaults, not saved yet."""
    from .scratch import ownedit, records
    eid = _new_id()
    e = {"id": eid, "uuid": identity.mint(), "version": 0, "kind": "own", "base": customenemies.OWN_BASE, "name": "New enemy", "desc": "",
         "bestiary": True, "resist": [0] * customenemies.RESIST[1]}
    e.update({k: records.DEFAULTS[k] for k in STATS})
    e["own"] = ownedit.new_own(eid, free_slot(market))
    return validate(e)


def to_level(e):
    """(custom_enemies entry, (sprite folder, colours) for the level's enemy_art or None) of a library enemy."""
    entry = {k: e[k] for k in ("base", "name", "desc", "bestiary", "portrait", "sounds", "resist", "gravity", "boss", "floor_break") + STATS if k in e}
    entry["library"] = {"id": e["id"], "version": e["version"]}
    if e["kind"] == "own":   # (its build is in the module store; the level names it, and its AI for "my AI")
        entry.pop("gravity", None)
        entry["own"] = _own_entry(e["own"])
        if e["own"]["move"]["think"] == "ai" and e.get("ai") and e["ai"].get("mode", "original") != "original" \
                and not e.get("ai_error"):
            entry["ai"] = e["ai"]
        return entry, None
    if e["kind"] == "clone":
        entry["clone"] = {"name": e["clone"]["name"], "image_base": e["clone"]["image_base"]}
        if "boss" in e["clone"]:
            entry["clone"]["boss"] = e["clone"]["boss"]
        if e.get("art"):
            entry["art"] = e["art"]
        if e.get("ai") and e["ai"].get("mode", "original") != "original" and not e.get("ai_error"):
            entry["ai"] = e["ai"]   # (a draft that does not compile stays in the library, as the level editor does)
        return entry, None
    if e["kind"] == "basegame":   # (its colours are its own sprite folder in the package: no shared art)
        if e.get("art"):
            entry["art"] = e["art"]
        if e.get("ai") and e["ai"].get("mode", "original") != "original" and not e.get("ai_error"):
            entry["ai"] = e["ai"]
        return entry, None
    return entry, ((customenemies.BASES[e["base"]][1][0], e["art"]) if e.get("art") else None)


def build_modules(eid, content_dir, log=print, profiles=None):
    """Build a cloned enemy's module for every recomp that can build here (hodlib/enemymodule.py). Returns
    {"built": [profile], "skipped": {profile: why}}."""
    from . import enemyclone, enemymodule
    e = load(eid)
    if e["kind"] == "own":
        return build_own(eid, content_dir, log, profiles)
    if e["kind"] != "clone":
        raise EnemyLibError("only cloned enemies have modules")
    base, name, ib = e["base"], e["clone"]["name"], int(e["clone"]["image_base"], 16)
    try:
        _, dlc = customenemies.base_record(base, customenemies.package_folders(content_dir))
    except customenemies.CustomEnemyError as ex:
        raise EnemyLibError(str(ex))
    src = os.path.join(dlc, "dll", "enemy", base + ".dll")
    try:
        boss = e["clone"].get("boss")
        xex = customenemies.clone_image(base, name, ib, src, e["name"], boss)
        base_image = enemyclone.image_base(open(src, "rb").read())
    except (customenemies.CustomEnemyError, OSError, enemyclone.CloneError) as ex:
        raise EnemyLibError(str(ex))
    tmp = os.path.join(ROOT, "work", "enemy_modules", "xex", name + ".dll")
    os.makedirs(os.path.dirname(tmp), exist_ok=True)
    open(tmp, "wb").write(xex)
    res = {"built": [], "skipped": {}}
    for prof in profiles or list(enemymodule.PROFILES):
        why = enemymodule.available(prof)
        if why:
            res["skipped"][prof] = why
            continue
        log("%s: %s" % (enemymodule.PROFILES[prof]["title"], "building"))
        try:
            enemymodule.build(prof, tmp, name, ib, os.path.join(customenemies.module_store(), name, prof),
                              base=base, base_image=base_image, boss=boss, log=lambda m, p=prof: log("%s: %s" % (enemymodule.PROFILES[p]["title"], m)))
        except enemymodule.ModuleBuildError as ex:
            res["skipped"][prof] = str(ex)   # (its build folder stays for a look at what went wrong)
            continue
        res["built"].append(prof)
        _drop(os.path.join(WORK, prof, name))   # (the module is in the store now: its ~140 MB build folder goes)
    if not res["skipped"]:
        _drop(tmp)
    return res


def build_own(eid, content_dir, log=print, profiles=None):
    """Build an enemy made from scratch whole (hodlib/scratch/ownedit.build: art, XEX, store, then the host library for
    every recomp that can build here). Returns {"built": [profile], "skipped": {profile: why}, ...}."""
    from . import enemymodule
    from .scratch import ownedit
    e = load(eid)
    if e["kind"] != "own":
        raise EnemyLibError("not an enemy made from scratch")
    if e.get("ai_error") and e["own"]["move"]["think"] == "ai":
        raise EnemyLibError("its AI does not compile yet (%s): fix it first" % e["ai_error"])
    why = _own_name_clash(e["own"]["name"])   # (never over a deleted clone's host libraries that levels use)
    if why:
        raise EnemyLibError("not built: " + why)
    try:
        return ownedit.build(e, profiles or list(enemymodule.PROFILES), assets=ASSETS, content_dir=content_dir, log=log)
    except ownedit.OwnEditError as ex:
        raise EnemyLibError(str(ex))


_STATE_CACHE = {}   # {enemy id: (key, build state)}: list_all re-hashes and re-compiles only what changed


def _stat(p):
    try:
        st = os.stat(p)
        return st.st_mtime_ns, st.st_size
    except OSError:
        return None


def build_state(e):
    """An enemy made from scratch: whether its build is current (ownedit.build_state), cached per enemy by its
    description and the times and sizes of its pictures, its stored files and its module descriptions (game frames:
    never cached, their game files are hashed each time). Never raises: a state that can't be read is stale."""
    import copy
    from .scratch import ownedit, ownkind
    try:
        own = e["own"]
        st = ownkind.store(own["name"])
        sp = os.path.join(st, "sprites")
        files = [os.path.join(ASSETS, os.path.basename(p)) for p in _own_pictures(e) + [e.get("portrait")] if p]
        files += [os.path.join(st, "own.json"), os.path.join(st, "portrait.dds"), os.path.join(st, own["name"] + ".xex")]
        files += [os.path.join(sp, f) for f in sorted(os.listdir(sp))] if os.path.isdir(sp) else []
        files += [ownkind.module_json(d, own["name"], p) for p, d in sorted(customenemies.module_profiles(own["name"]).items())]
        key = (ASSETS, json.dumps([own, e.get("ai"), e.get("portrait"), [x.get("name") for x in e.get("sounds") or () if isinstance(x, dict)]], sort_keys=True), tuple((f, _stat(f)) for f in files))
        hit = _STATE_CACHE.get(e.get("id"))
        if hit and hit[0] == key:
            return copy.deepcopy(hit[1])
        state = ownedit.build_state(e, assets=ASSETS)
    except (OSError, ValueError, TypeError, KeyError, AttributeError, RecursionError, customenemies.CustomEnemyError) as ex:
        return {"built": False, "stale": True, "why": "its build cannot be checked (%s)" % ex, "modules": [],
                "modules_stale": []}
    if not ownedit.uses_game_art(own):   # (ROM frames: the block names its files' sha256, so a state stays true)
        _STATE_CACHE[e.get("id")] = (key, copy.deepcopy(state))
    return state


# ------------------------------------------------------------------------------------------------ .hodenemy
def export_pack(eid, out_dir):
    """Write <out_dir>/<name>-<id>.hodenemy; returns its path."""
    e = load(eid)
    own_built = e["kind"] == "own" and _own_shareable_build(e)   # (made from scratch: its build travels when current)
    if e["kind"] == "clone" or own_built:   # (modules built before paths were mapped away hold the user folder: not shared)
        from .enemymodule import PrivatePathError, check_shareable
        try:
            check_shareable(os.path.join(d, f) for d in customenemies.module_profiles(_module_name(e), shared=True).values()
                            for f in os.listdir(d) if f.endswith((".dll", ".json")))
        except PrivatePathError as ex:
            raise EnemyLibError("not exported: its %s, then export again" % ex)
    os.makedirs(out_dir, exist_ok=True)
    out = os.path.join(out_dir, "%s-%s%s" % (re.sub(r"[^A-Za-z0-9_-]", "_", e["name"])[:40] or "enemy", eid, EXT))
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("enemy.json", json.dumps(e, indent=1, ensure_ascii=False))
        pics = [e.get("portrait")] + list((e.get("art") or {}).get("pages", {}).values()) + _own_pictures(e)
        for pic in {p for p in pics if p}:
            src = os.path.join(ASSETS, os.path.basename(pic))
            if os.path.exists(src):
                z.write(src, "assets/" + os.path.basename(pic))
        for snd in {s.get("file") for s in e.get("sounds") or [] if isinstance(s, dict)} - {None}:   # (its sounds' WAV files)
            src = os.path.join(ASSETS, os.path.basename(snd))
            if os.path.exists(src):
                z.write(src, "sounds/" + os.path.basename(snd))
        if own_built:   # its store (own.json, XEX, sprites, portrait): never when it holds game pictures (own_built)
            from .scratch import ownkind
            st = os.path.join(customenemies.module_store(), e["own"]["name"], "own")
            for rel in ownkind.shared_files(st, ownkind.read_store(st)):   # (only the files its build lists, M4d)
                z.write(os.path.join(st, *rel.split("/")), "own/" + rel)
        if e["kind"] == "clone" or own_built:
            for prof, d in customenemies.module_profiles(_module_name(e), shared=True).items():
                for f in os.listdir(d):
                    if f.endswith((".dll", ".json")):
                        z.write(os.path.join(d, f), "modules/%s/%s" % (prof, f))
    return out


def _module_name(e):
    return e["own"]["name"] if e["kind"] == "own" else e["clone"]["name"]


def _own_pictures(e):
    """The pictures an enemy made from scratch draws its frames from (projects/assets names)."""
    own = e.get("own") if e.get("kind") == "own" else None
    if not isinstance(own, dict):
        return []
    return list(own.get("images") or []) + ([own["sheet"]["image"]] if own.get("sheet") else [])


def _own_shareable_build(e):
    """Whether an enemy made from scratch's build goes into its .hodenemy: a current build, with no game pictures in
    it (user decision 2: the base game's or a DLC's pictures are referenced, never shared; the importer builds it from
    their own game files)."""
    from .scratch import ownedit
    return not ownedit.drawn_art(e["own"]) and not build_state(e)["stale"]   # (2026-12-05: nor a ROM's pictures)


def _identity(e):
    """What a clone's or own enemy's modules are built for: two copies with one id must agree on it."""
    if e.get("kind") == "own":
        return ("own", e["own"]["name"], e["own"]["image_base"].lower())
    return (e.get("kind"), e.get("base"), json.dumps(e.get("clone"), sort_keys=True))


def _layout():
    from .enemyclone import LAYOUT
    return LAYOUT


OWN_FILE_RE = re.compile(r"own/(own\.json|DLL_[A-Za-z0-9]{5}\.xex|portrait\.dds|sprites/[pfc]_[a-z0-9_]{1,12}\.(opd|csr|col))\Z")


def _import_own_build(z, names, e, wrote=None):
    """A .hodenemy's build of an enemy made from scratch (own/: own.json, XEX, sprites, portrait; modules/<profile>/)
    into the module store, checked: own.json names this enemy, every file it lists is there with its SHA-256 and
    nothing else is; each module is this enemy's, built from that XEX. A build already here is never replaced.
    wrote: gets what it wrote (import_pack takes it back on a later failure). -> notes."""
    import hashlib
    from .scratch import ownkind
    wrote = [] if wrote is None else wrote
    notes = []
    name, ib = e["own"]["name"], int(e["own"]["image_base"], 16)
    files = {n[4:]: n for n in names if n.startswith("own/") and not n.endswith("/")}
    if not files:
        if not customenemies.module_profiles(name):
            notes.append("it brings no build: build it in the Enemy Maker")
        return notes
    from .scratch import ownedit
    if ownedit.uses_game_art(e["own"]):   # (user decision 2: game pictures are never shared, whatever own.json says)
        notes.append("its build in the file is left out: it draws pictures from the game, so it is built from your "
                     "own game files (build it in the Enemy Maker)")
        return notes
    if ownedit.uses_rom_art(e["own"]):   # (2026-12-05: nor a ROM's pictures)
        notes.append("its build in the file is left out: it draws pictures from a ROM, so it is built from your own "
                     "copy (Art: From a ROM…, then build it in the Enemy Maker)")
        return notes
    mine_re = re.compile(r"(%s\.xex|portrait\.dds|own\.json|sprites/[pfc]_%s[0-9]*\.(opd|csr|col))\Z"
                         % (re.escape(name), re.escape(e["own"]["stem"])))   # (only this enemy's names)
    try:
        if any(not OWN_FILE_RE.match(n) or not mine_re.match(rel) for rel, n in files.items()) or "own.json" not in files:
            raise ValueError("unexpected files")
        info = safejson.loads(z.read("own/own.json"))
        if not isinstance(info, dict) or info.get("kind") != "own" or info.get("format") != ownkind.FORMAT \
                or info.get("name") != name or int(str(info.get("image_base")), 16) != ib or info.get("game_art") \
                or (isinstance(info.get("rom"), dict) and info["rom"].get("art")):
            raise ValueError("not this enemy's build")
        ownkind.check_info(info, "its build")   # ("sha256" a dict of checksums, the portrait's record)
        listed = {(fn if fn.endswith(".xex") else "sprites/" + fn): sha for fn, sha in info["sha256"].items()}
        if info.get("portrait"):   # (its checksum; none recorded: a build from before that record, unchecked)
            listed.setdefault("portrait.dds", info.get("portrait_sha256"))
        if set(listed) | {"own.json"} != set(files) or (name + ".xex") not in listed:
            raise ValueError("files missing or extra")
        for rel, sha in listed.items():
            if sha is not None and hashlib.sha256(z.read(files[rel])).hexdigest() != sha:
                raise ValueError("a file differs from its record")
        xex_sha = listed[name + ".xex"]
    except (ValueError, TypeError, KeyError, AttributeError, RecursionError, customenemies.CustomEnemyError):
        notes.append("its build in the file is damaged or not this enemy's: left out (build it again)")
        return notes
    if not _own_name_clash(name):   # (only once the file's build is checked: unused ones go, so its own fit; installs
                                    #  keep their own copies of modules)
        gone = _drop_foreign_modules(name)
        if gone:
            notes.append("removed the unused modules (%s) of a deleted cloned enemy that had its game name %s"
                         % (", ".join(gone), name))
    st = ownkind.store(name)
    if os.path.isdir(st):
        try:
            mine = ownkind.read_store(st).get("sha256", {}).get(name + ".xex")
        except (OSError, ValueError, customenemies.CustomEnemyError):
            mine = None
        if mine != xex_sha:
            notes.append("another build of it is here already: kept that one (build it again if it is not current)")
            return notes
    else:
        tmp = st + ".%s.tmp" % uuid.uuid4().hex[:6]
        wrote.append(tmp)
        for rel, n in files.items():
            p = os.path.join(tmp, *rel.split("/"))
            os.makedirs(os.path.dirname(p), exist_ok=True)
            with open(p, "wb") as f:
                f.write(z.read(n))
        os.replace(tmp, st)
        wrote[-1] = st
        notes.append("brought its build (its XEX: native code that runs in the game; keep enemies like this to people "
                     "you trust)")
    for prof in ("dojutsu", "wrexxial"):
        dll_n, json_n = "modules/%s/harmonyrecomp_%s.dll" % (prof, name), "modules/%s/%s.%s.json" % (prof, name, prof)
        if dll_n not in names or json_n not in names:
            continue
        try:
            mi = safejson.loads(z.read(json_n))
            ok = (isinstance(mi, dict) and mi.get("name") == name and mi.get("profile") == prof
                  and int(str(mi.get("image_base", "")), 16) == ib and mi.get("xex_sha256") == xex_sha
                  and mi.get("layout") == _layout())
        except (ValueError, TypeError, RecursionError):
            ok = False
        if not ok:
            notes.append("its module for %s does not match its build: left out (build it again)" % prof)
            continue
        d = os.path.join(customenemies.module_store(), name, prof)
        out = {os.path.join(d, os.path.basename(dll_n)): z.read(dll_n), os.path.join(d, os.path.basename(json_n)): z.read(json_n)}
        have = [p for p in out if os.path.exists(p)]
        if any(open(p, "rb").read() != out[p] for p in have):
            notes.append("another build of its module for %s is here already: kept that one" % prof)
            continue
        if len(have) == len(out):
            continue
        if not os.path.isdir(d):   # (taken back too on a later failure)
            os.makedirs(d)
            wrote.append(d)
        for p, b in out.items():
            if p not in have:
                wrote.append(p)
                with open(p, "wb") as f:
                    f.write(b)
        notes.append("brought its module for %s: native code that runs in the game (keep enemies like this to people "
                     "you trust)" % prof)
    for other in list_all():
        if other.get("kind") in ("clone", "own") and other["id"] != e["id"] and \
                int(other[other["kind"]]["image_base"], 16) == ib:
            notes.append("it uses the same guest address as your %s: levels with both cannot be installed together"
                         % other.get("name"))
    return notes


def import_pack(data, replace=False):
    """Add a .hodenemy to the library; returns {id, name, notes}. An enemy whose id is taken by another one gets a new
    id (a clone cannot: its modules are built for its name, so an identical clone replaces the old one and a
    different one is refused). The same clone: a copy here with the same content stays as it is (no question; nothing
    of it is written again, its version is left as it is); one whose content differs is replaced only when `replace` (else ReplaceQuestion, before
    anything is written: edits made here would be lost), whatever the version numbers say (they count saves per copy,
    so a higher number here is no proof of anything). An import that fails after writing pictures (or a build) takes
    back what it wrote."""
    wrote = []
    try:
        return _import_pack(data, replace, wrote)
    except BaseException:
        for p in reversed(wrote):
            _drop(p)
            parent = os.path.dirname(p)   # (a build's DLL_X folder it made, left empty)
            if os.path.basename(p) == "own" and os.path.isdir(parent) and not os.listdir(parent):
                os.rmdir(parent)
        raise


def _import_pack(data, replace, wrote):
    from .sharepack import ASSET_RE
    notes, replaced_v, same = [], None, False
    try:
        z = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile:
        raise EnemyLibError("not an enemy file (.hodenemy)")
    with z:
        names = z.namelist()
        if "enemy.json" not in names or sum(i.file_size for i in z.infolist()) > MAX_PACK:
            raise EnemyLibError("not an enemy file (.hodenemy), or too large")
        try:
            raw = z.read("enemy.json")
            e = validate(safejson.loads(raw))
            if "uuid" not in e:   # (made before UUIDs: the same on every PC that imports this file, design 9.3)
                import hashlib
                e["uuid"] = identity.migrate_hodenemy(hashlib.sha256(raw).hexdigest())
        except (ValueError, KeyError, TypeError, OverflowError, AttributeError, RecursionError) as ex:
            raise EnemyLibError("the enemy file is damaged (%s)" % type(ex).__name__ if isinstance(ex, RecursionError) else
                                "the enemy file is damaged (%s)" % ex)
        if e["kind"] == "own":   # (its frames index its pictures: the file must carry each, usable)
            from .sharepack import _image_ok
            for pic in _own_pictures(e):
                if "assets/" + pic not in names or not _image_ok(z.read("assets/" + pic)):
                    raise EnemyLibError("the enemy file lacks its picture %s (or it is not a usable image)" % pic)
            why = _own_name_clash(e["own"]["name"])   # (a deleted clone's modules under its name that levels use)
            if why:
                raise EnemyLibError("not imported: " + why)
        if os.path.exists(path(e["id"])):
            if e["kind"] in ("clone", "own"):   # (its modules are built for its name: never given a new id)
                old = load(e["id"])
                if _identity(old) != _identity(e):
                    raise EnemyLibError("another enemy has this id (%s) here" % e["id"])
                ov, nv = int(old.get("version") or 0), int(e.get("version") or 0)
                mine = dict(_content(old, _asset_bytes), version=None)
                theirs = dict(_content(e, lambda p: z.read("sounds/" + p) if p.endswith(".wav") and "sounds/" + p in names else
                                       z.read("assets/" + p) if "assets/" + p in names else b""), version=None)
                same = mine == theirs
                if mine != theirs and not replace:   # (version numbers are no proof either way: it may hold edits)
                    raise ReplaceQuestion("Your library already has %s (version %s), and it is not the same as the "
                                          "file's copy (version %s%s). Replace your copy with the file's? Changes made "
                                          "to your copy are lost. (Cancel keeps your copy and imports nothing.)"
                                          % (old.get("name"), ov, nv, "; yours has the higher number" if ov > nv else
                                             "; both have the same number" if ov == nv else ""))
                if mine != theirs:
                    replaced_v = max(nv, ov + 1)   # (other content than any copy here had: a number it never had)
                    notes.append("replaced the library's copy of %s (version %s with the file's, now version %s, as "
                                 "you chose)" % (e["name"], ov, replaced_v))
                else:   # (the same content: the copy here is not written again, whatever the numbers say)
                    notes.append("%s is already in your library (same content): your copy is kept as it is (version %s)"
                                 % (e["name"], ov))
            else:
                e["id"] = _new_id()
                notes.append("given a new id (%s)" % e["id"])
        twin = [o for o in list_all() if o.get("uuid") == e["uuid"] and o["id"] != e["id"]]
        if twin:   # (it keeps its uuid; the page asks, as for any two files with one uuid)
            notes.append("it has the same identity as your %s: the Enemy Maker asks whether it is a copy" % twin[0].get("name"))
        # pictures it names but does not carry: not pointed at (never a same-named picture of the library instead)
        zpics = {n[7:] for n in names if n.startswith("assets/")}
        if e.get("portrait") and e["portrait"] not in zpics:
            e.pop("portrait", None)
        pages = (e.get("art") or {}).get("pages")
        if isinstance(pages, dict):
            e["art"]["pages"] = {k: v for k, v in pages.items() if v in zpics}
        os.makedirs(ASSETS, exist_ok=True)
        # each picture of the file goes to a name of its own (the same picture already here: that one); references
        # are rewritten once at the end from the file's name to where it went, so renames never chain
        from .sharepack import _image_ok
        pages0 = dict(((e.get("art") or {}).get("pages") or {}))
        portrait0 = e.get("portrait")
        where = {}   # file's picture name -> library name (None: left out)
        for n in names:
            if same or not n.startswith("assets/"):   # (the same content: its pictures are here already)
                continue
            pic = n[7:]
            if not ASSET_RE.match(pic):
                continue
            blob = z.read(n)
            as_page = pic in pages0.values()
            if not _image_ok(blob) or (as_page and pic != portrait0 and not _indexed_png(blob)):
                notes.append("left out the picture %s (not a usable image%s)" % (pic, ", or a page that is not an "
                             "indexed PNG" if as_page else ""))
                where[pic] = None
                continue
            new_pic = pic
            k = 2
            while os.path.exists(os.path.join(ASSETS, new_pic)) and open(os.path.join(ASSETS, new_pic), "rb").read() != blob                     or new_pic in where.values():
                stem, ext = os.path.splitext(pic)
                new_pic = "%s_%d%s" % (stem[:50], k, ext)
                k += 1
            if not os.path.exists(os.path.join(ASSETS, new_pic)):
                open(os.path.join(ASSETS, new_pic), "wb").write(blob)
                wrote.append(os.path.join(ASSETS, new_pic))   # (taken back when the import fails later)
            where[pic] = new_pic
        if e.get("sounds") and not same:   # its sounds' WAV files (sounds/): each to a name of its own, as the pictures
            swhere, kept = {}, []
            for s in e["sounds"]:
                if s.get("rom") is not None:   # (from the player's ROM: no file, decoded on install)
                    kept.append({"name": s["name"], "rom": s["rom"]})
                    continue
                f = s["file"]
                if f not in swhere:
                    blob = z.read("sounds/" + f) if "sounds/" + f in names else b""
                    why = _sound_problem(blob) if blob else "the file does not carry it"
                    if why:
                        notes.append("left out the sound %s (%s)" % (s["name"], why))
                        swhere[f] = None
                    else:
                        new_f, k = f, 2
                        while (os.path.exists(os.path.join(ASSETS, new_f)) and open(os.path.join(ASSETS, new_f), "rb").read() != blob) \
                                or new_f in swhere.values():
                            new_f = "%s_%d.wav" % (f[:-4][:50], k)
                            k += 1
                        if not os.path.exists(os.path.join(ASSETS, new_f)):
                            open(os.path.join(ASSETS, new_f), "wb").write(blob)
                            wrote.append(os.path.join(ASSETS, new_f))   # (taken back when the import fails later)
                        swhere[f] = new_f
                if swhere[f]:
                    kept.append({"name": s["name"], "file": swhere[f]})
            if kept:
                e["sounds"] = kept
            else:
                e.pop("sounds", None)
        if portrait0:
            if where.get(portrait0):
                e["portrait"] = where[portrait0]
            else:
                e.pop("portrait", None)
        if pages0:   # (a page must be an indexed picture: one that is also the portrait but is not indexed is left out)
            e["art"]["pages"] = {k: where[v] for k, v in pages0.items()
                                 if where.get(v) and _indexed_png(open(os.path.join(ASSETS, where[v]), "rb").read())}
        if e["kind"] == "own" and not same:   # (its frame pictures, where they went)
            if e["own"].get("images") is not None:
                e["own"]["images"] = [where[p] for p in e["own"]["images"]]
            if e["own"].get("sheet"):
                e["own"]["sheet"]["image"] = where[e["own"]["sheet"]["image"]]
        if e["kind"] == "own":   # its build (store and modules), when the file brings one: never replacing a build here
            notes.extend(_import_own_build(z, names, e, wrote))
        if e["kind"] == "clone":   # its modules: native code (said so), each recomp's pair as one, never replacing a build
            name = e["clone"]["name"]
            for prof in ("dojutsu", "wrexxial"):
                dll_n, json_n = "modules/%s/harmonyrecomp_%s.dll" % (prof, name), "modules/%s/%s.%s.json" % (prof, name, prof)
                if dll_n not in names or json_n not in names:
                    continue
                try:
                    info = safejson.loads(z.read(json_n))
                    from .enemyclone import LAYOUT
                    ok = (isinstance(info, dict) and info.get("name") == name and info.get("profile") == prof
                          and int(str(info.get("image_base", "")), 16) == int(e["clone"]["image_base"], 16)
                          and info.get("layout") == LAYOUT)
                except (ValueError, TypeError, RecursionError):
                    ok = False
                if not ok:
                    notes.append("its module for %s does not match the enemy or is from an older version: left out (build it again)" % prof)
                    continue
                d = os.path.join(customenemies.module_store(), name, prof)
                files = {os.path.join(d, os.path.basename(dll_n)): z.read(dll_n), os.path.join(d, os.path.basename(json_n)): z.read(json_n)}
                have = [p for p in files if os.path.exists(p)]   # (never replace any part of a build that is here)
                if any(open(p, "rb").read() != files[p] for p in have):
                    try:   # (kept; but say so when that build is for another address or an older layout)
                        mine = safejson.load(open(os.path.join(d, os.path.basename(json_n)), encoding="utf-8"))
                        fits = (int(str(mine.get("image_base", "")), 16) == int(e["clone"]["image_base"], 16)
                                and mine.get("layout") == LAYOUT)
                    except (OSError, ValueError, TypeError):
                        fits = False
                    notes.append("another build of its module for %s is here already: kept that one%s" % (prof, "" if fits else
                                 ", but it does not fit this enemy: build its modules again in the Enemy Maker"))
                    continue
                if len(have) == len(files):
                    continue
                os.makedirs(d, exist_ok=True)
                for p, b in files.items():
                    if p not in have:
                        open(p, "wb").write(b)
                notes.append("brought its module for %s: native code that runs in the game (keep enemies like this "
                             "to people you trust)" % prof)
            if not customenemies.module_profiles(name):
                notes.append("it brings no built modules: build them in the Enemy Maker")
            for other in list_all():
                if other.get("kind") == "clone" and other["clone"]["name"] != name and \
                        int(other["clone"]["image_base"], 16) == int(e["clone"]["image_base"], 16):
                    notes.append("it uses the same guest address as your %s: levels with both cannot be installed together"
                                 % other.get("name"))
        if same:   # (only modules it brought, if any, were added)
            return {"id": e["id"], "name": e["name"], "notes": notes}
        # the file's version is kept (levels made from it compare library versions), never below a copy it replaced
        old_v = int(load(e["id"]).get("version") or 0) if os.path.exists(path(e["id"])) else 0
        e = save(e, version=replaced_v or max(int(e.get("version") or 1), old_v), keep_uuid=True)
    return {"id": e["id"], "name": e["name"], "notes": notes}
