"""M4 step 1 (FROM_SCRATCH_ENEMY_DESIGN.md "M4 plan" / "M4 step 1 results"): a from-scratch enemy described as data.

An enemy's `own` section (version "v": 1) is everything its build needs besides its stats, AI and portrait:

  {"v": 1, "name": "DLL_XXXXX", "image_base": "0x87C00000", "stem": "xxxxx",
   "images": [picture in projects/assets, ...]                    (frames' "src" index these) or
   "sheet": {"image": picture, "cell": [w, h], "count": n, "margin": [x, y], "spacing": [x, y], "columns": n|null}
                                                                  (frames' "src" index its cells, left to right,
                                                                   top to bottom; columns: as many as fit),
   "frames": [{"src": i | "game": k, "pivot": [x, y], "boxes": [[x0, y0, x1, y1], ...], "name": "..."}],
             (picture coordinates; up to 4 boxes; box 0 is the body: what players hit and what hurts on touch.
              "game": k is frame k of the "from" base's own sprite, drawn from this PC's game files at build time:
              its pivot and boxes default to the base frame's)
   "anims": [{"name": "...", "keys": [[frame, 1/60 s], ...], "loop": true}],   (animation 0 is what Init plays)
   "move": {"think": "idle" | "patrol" | "ai", "gravity": bool, "box": "auto" | [l, t, r, b] | null, "half": n | null,
            "patrol": {walker.Patrol's fields}},
            (box "auto": walker.box_from_hitbox of box 0 of animation 0's first frame, with half width `half`)
   "from": {"base": a DLC base or base-game class, "pieces": [its frame indices], "game_art": bool},
   "attack_box": true,       (M5, optional) box 1 of each frame is its attack box: it hurts players and can't be hit
                             (an invisible second part follows the body's animation; guestlib EnemySpec.ghost)
   "touch": false,           (M5, optional) the body (box 0) does not hurt on touch; players still hit it
   "shots": [...],           (M5, optional) its own projectiles: see SHOTS below (each may have "sound": REF)
   "boss": true,             (optional, 2026-12-02) a boss to the game, as a DLC clone made a boss: the first one the
                             stage creates is the stage's boss (intro, boss music, beating it clears the stage); others
                             play their boss music (guestlib EnemySpec.boss)
   "rom": {"game", "table"?, "enemy"?, "resources", "sources"},   (2026-12-05, optional; "v" 2 when present) frames
                             {"rom": {"src", "frame"} | {"src", "anim", "step"}, "palette": k} drawn from the player's own
                             ROM, kept on each PC only (ownrom.py); the library's sounds may be {"name", "rom": {...}}
   "sound_on": {"hurt": REF, "death": REF}}   (own sounds, optional) the sound on a hit that leaves it alive and on its
                             death. REF: the name of one of its own sounds (the library enemy's "sounds" list,
                             hodlib/enemysounds.py) or the number of a game sound (0-65535, as `sound N` plays)
            (user decision 2: game pictures are referenced, never embedded; a build refuses clearly when that base
             game or DLC is not installed here)

The pipeline is m3.build driven by data: frames -> artpack -> opd / csr / col -> guestlib.EnemySpec ->
ownkind.build_enemy (XEX and store), then a generic host build per recomp profile (enemymodule.available /
ownkind.build_modules: the recomp setup the editor uses, as clones' Build modules does).
"""
import hashlib
import io
import json
import math
import os
import re
import shutil
import tempfile

import numpy as np

from .. import customenemies as ce
from .. import library
from . import artpack, csrcol, opdfile, ownkind, stems, walker
from .csrcol import ArtError

V = 1          # (the version an own section without a ROM block keeps, so older tools read it)
V_ROM = 2      # (with a "rom" block: tools from before it say "made with newer tools"; the most these tools read)
THINKS = ("idle", "patrol", "ai")
NAME_RE = re.compile(r"DLL_[A-Za-z0-9]{5}\Z")
STEM_RE = re.compile(r"[a-z0-9_]{1,10}\Z")        # (p_<stem>.opd; pages f_<stem><n>.csr stay within 12)
# (Windows' reserved device names, with any extension: CON, PRN, AUX, NUL, COM1-9, LPT1-9 are refused, M4d)
RESERVED = r"(?!(?:CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9]) *(?:\.|\Z))"
ASSET_RE = re.compile(r"^" + RESERVED + r"[A-Za-z0-9_\- .]{1,64}\.(png|jpg|jpeg)\Z", re.I)   # (as sharepack.ASSET_RE)
MAX_FRAMES, MAX_ANIMS, MAX_KEYS, MAX_IMAGES, MAX_CELLS = 256, 64, 255, 256, 1024
COORD = 4096
# (M5) its own projectiles: SHOTS of them at most, each
#   {"name": "fireball" (1-15 lower-case letters, digits, spaces: `shoot "fireball" speed S angle A` in its AI),
#    "anim": k (one of its own animations, looped by the shot; each of its frames' box 0 is the shot's hit box),
#    "at": [dx, dy] (where it starts, px from the enemy's position: dx ahead of where it faces, dy down),
#    "life": seconds (0.1-30; it ends then), "walls": "end" | "pass", "hit": "end" | "pass" (ends when it hits a player)}
# all in one shot module of its own (hodlib/scratch/shotlib.py; dll/shot/dllshot<letters>.dll, its own guest slot
# "shot_base"), fired through the game's own shot request (ailib.ai_shoot)
SHOTS, SHOT_KEYS = 8, ("name", "anim", "at", "life", "walls", "hit", "sound")
SOUND_EVENTS = ("hurt", "death")   # (own sounds: "sound_on"; a shot's own "sound")
SHOT_LIFE = (0.1, 30.0)
SHOT_ENDS = ("end", "pass")
# box flag bits (FROM_SCRATCH_ENEMY_DESIGN.md P0.2 "flag_bits", inferred: 8 = can be hit, 1 = hurts on touch)
BOX_CATEGORY, BOX_HIT, BOX_TOUCH = 0x40000000, 8, 1
PATROL_KEYS = ("speed", "ledges", "pause_chance", "pauses", "idle", "walk", "cooldown")


class OwnEditError(ValueError):
    pass


def _assets():
    return os.path.join(library.ROOT, "projects", "assets")


# ---------------------------------------------------------------------- the model
def _int(v, lo, hi, what):
    if isinstance(v, bool) or not isinstance(v, (int, float)) or (isinstance(v, float) and not math.isfinite(v)) or \
            not lo <= v <= hi or int(v) != v:   # (Infinity, NaN or a huge number: refused, never OverflowError)
        raise OwnEditError("%s: a whole number from %d to %d" % (what, lo, hi))
    return int(v)


def _pair(v, lo, hi, what, default=None):
    if v is None and default is not None:
        return list(default)
    if not isinstance(v, (list, tuple)) or len(v) != 2:
        raise OwnEditError("%s: two numbers" % what)
    return [_int(v[0], lo, hi, what), _int(v[1], lo, hi, what)]


def _box(v, what):
    if not isinstance(v, (list, tuple)) or len(v) != 4:
        raise OwnEditError("%s: [x0, y0, x1, y1]" % what)
    b = [_int(x, -COORD, COORD, what) for x in v]
    if b[2] < b[0] or b[3] < b[1]:
        raise OwnEditError("%s has a negative size" % what)
    return b


def _picture_name(v, what):
    if not isinstance(v, str) or not ASSET_RE.match(v) or os.path.basename(v) != v:
        raise OwnEditError("%s: a picture name (png or jpg in projects/assets)" % what)
    return v


def new_own(eid, image_base):
    """The own section of a new enemy (no art yet: a draft the build refuses until it has frames and animations)."""
    return validate({"v": V, "name": "DLL_" + eid.upper(), "image_base": "0x%08X" % image_base, "stem": eid.lower(),
                     "images": [], "frames": [], "anims": [],
                     "move": {"think": "idle", "gravity": False, "box": None}})


def validate(own, label="it"):
    """An own section checked and cleaned (a draft may have no frames or animations yet; check_build tells what a
    build still needs). A version above V is refused: made with newer tools. Raises OwnEditError."""
    if not isinstance(own, dict):
        raise OwnEditError("%s: damaged data of an enemy made from scratch" % label)
    v = own.get("v")
    if isinstance(v, bool) or not isinstance(v, int) or v < 1:
        raise OwnEditError("%s: damaged data of an enemy made from scratch (no version)" % label)
    if v > V_ROM:
        raise OwnEditError("%s was made with newer tools (enemy-from-scratch data version %d; these tools read up to %d): "
                           "update the editor to open it" % (label, v, V_ROM))
    try:
        base = ownkind.clean(label, {"name": own.get("name"), "image_base": own.get("image_base")})
    except ce.CustomEnemyError as ex:
        raise OwnEditError(str(ex))
    if not NAME_RE.match(base["name"]):
        raise OwnEditError("%s: bad game name" % label)
    stem = own.get("stem")
    if not isinstance(stem, str) or not STEM_RE.match(stem):
        raise OwnEditError("%s: its sprite stem is 1-10 lower-case letters, digits or _" % label)
    out = {"v": V, "name": base["name"], "image_base": "0x%08X" % base["image_base"], "stem": stem}
    if own.get("sheet") is not None and own.get("images"):
        raise OwnEditError("%s: its frames come from pictures or from one sheet, not both" % label)
    ncells = 0
    if own.get("sheet") is not None:
        s = own["sheet"]
        if not isinstance(s, dict):
            raise OwnEditError("%s: damaged sheet" % label)
        sh = {"image": _picture_name(s.get("image"), "the sheet"), "cell": _pair(s.get("cell"), 1, COORD, "the sheet's cell size"),
              "count": _int(s.get("count"), 1, MAX_CELLS, "the sheet's cell count"),
              "margin": _pair(s.get("margin"), 0, COORD, "the sheet's margin", (0, 0)),
              "spacing": _pair(s.get("spacing"), 0, COORD, "the sheet's spacing", (0, 0)),
              "columns": None if s.get("columns") is None else _int(s.get("columns"), 1, MAX_CELLS, "the sheet's columns")}
        out["sheet"] = sh
        ncells = sh["count"]
    else:
        imgs = own.get("images") or []
        if not isinstance(imgs, list) or len(imgs) > MAX_IMAGES:
            raise OwnEditError("%s: at most %d pictures" % (label, MAX_IMAGES))
        out["images"] = [_picture_name(p, "picture %d" % i) for i, p in enumerate(imgs)]
        ncells = len(imgs)
    frm = own.get("from")
    if frm is not None:
        if not isinstance(frm, dict) or not isinstance(frm.get("base"), str) or \
                (frm["base"] not in ce.BASES and frm["base"] not in ce.BASE_GAME):
            raise OwnEditError("%s: \"start from\" names no known enemy" % label)
        pieces = frm.get("pieces") or []
        if not isinstance(pieces, list) or len(pieces) > MAX_FRAMES:
            raise OwnEditError("%s: damaged \"start from\" pieces" % label)
        pieces = [_int(p, 0, 0xFFFF, "a piece of %s" % frm["base"]) for p in pieces]
        if len(set(pieces)) != len(pieces):
            raise OwnEditError("%s: a piece of %s is listed twice" % (label, frm["base"]))
        out["from"] = {"base": frm["base"], "pieces": pieces, "game_art": frm.get("game_art") is True}
    if own.get("rom") is not None:   # (2026-12-05: the player's own ROM, ownrom.py)
        from . import ownrom
        try:
            out["rom"] = ownrom.clean(own["rom"], label)
        except ownrom.RomError as ex:
            raise OwnEditError(str(ex))
        out["v"] = V_ROM
    frames = own.get("frames") or []
    if not isinstance(frames, list) or len(frames) > MAX_FRAMES:
        raise OwnEditError("%s: at most %d frames" % (label, MAX_FRAMES))
    out["frames"] = []
    for i, f in enumerate(frames):
        what = "frame %d" % i
        if not isinstance(f, dict) or sum(k in f for k in ("src", "game", "rom")) != 1:
            raise OwnEditError("%s: %s needs a picture (src) or a game frame (game), or a ROM frame (rom)" % (label, what))
        c = {}
        if "rom" in f:
            r = f["rom"]
            if not out.get("rom"):
                raise OwnEditError("%s: %s is a ROM frame, but it has no ROM block" % (label, what))
            if not isinstance(r, dict) or not isinstance(r.get("src"), str) or r["src"] not in out["rom"]["sources"] or \
                    set(r) not in ({"src", "frame"}, {"src", "anim", "step"}):
                raise OwnEditError("%s: %s's ROM frame is {src, frame} or {src, anim, step} of its ROM sources" % (label, what))
            c["rom"] = {"src": r["src"]}
            for k in ("frame", "anim", "step"):
                if k in r:
                    c["rom"][k] = _int(r[k], 0, 0xFFFF, "%s's ROM %s" % (what, k))
            c["palette"] = _int(f.get("palette", 0), 0, 255, "%s's palette" % what)
            if f.get("pivot") is not None:
                c["pivot"] = _pair(f["pivot"], -COORD, COORD, "%s's pivot" % what)
            boxes = f.get("boxes")
        elif "src" in f:
            c["src"] = _int(f["src"], 0, max(0, ncells - 1), "%s's picture (there are %d)" % (what, ncells)) \
                if ncells else _int(-1, 0, 0, "%s's picture (there are none)" % what)
            c["pivot"] = _pair(f.get("pivot"), -COORD, COORD, "%s's pivot" % what)
            boxes = f.get("boxes") or []
        else:
            g = _int(f["game"], 0, 0xFFFF, "%s's game frame" % what)
            if not out.get("from") or not out["from"]["game_art"] or g not in out["from"]["pieces"]:
                raise OwnEditError("%s: %s uses a game picture that \"start from\" does not list" % (label, what))
            c["game"] = g
            if f.get("pivot") is not None:
                c["pivot"] = _pair(f["pivot"], -COORD, COORD, "%s's pivot" % what)
            boxes = f.get("boxes")
        if boxes is not None:
            if not isinstance(boxes, list) or len(boxes) > 4:
                raise OwnEditError("%s: %s has more than 4 boxes" % (label, what))
            c["boxes"] = [_box(b, "%s's box %d" % (what, k)) for k, b in enumerate(boxes)]
        if f.get("name") is not None:
            if not isinstance(f["name"], str) or not re.fullmatch(r"[\x20-\x7e]{0,15}", f["name"]):
                raise OwnEditError("%s: %s's name: up to 15 plain characters" % (label, what))
            c["name"] = f["name"]
        out["frames"].append(c)
    anims = own.get("anims") or []
    if not isinstance(anims, list) or len(anims) > MAX_ANIMS:
        raise OwnEditError("%s: at most %d animations" % (label, MAX_ANIMS))
    out["anims"] = []
    for i, a in enumerate(anims):
        what = "animation %d" % i
        if not isinstance(a, dict) or not isinstance(a.get("keys"), list) or len(a["keys"]) > MAX_KEYS:
            raise OwnEditError("%s: %s needs its keys (up to %d)" % (label, what, MAX_KEYS))
        name = a.get("name") if a.get("name") is not None else "anim%d" % i
        if not isinstance(name, str) or not re.fullmatch(r"[\x20-\x7e]{0,15}", name):
            raise OwnEditError("%s: %s's name: up to 15 plain characters" % (label, what))
        keys = []
        for k in a["keys"]:
            if not isinstance(k, (list, tuple)) or len(k) != 2:
                raise OwnEditError("%s: %s: a key is [frame, 1/60 s]" % (label, what))
            keys.append([_int(k[0], 0, max(0, len(out["frames"]) - 1), "%s: a key's frame (there are %d)"
                              % (what, len(out["frames"]))) if out["frames"] else
                         _int(-1, 0, 0, "%s: a key's frame (there are none)" % what),
                         _int(k[1], 1, 0xFFFF, "%s: a key's length (1/60 s)" % what)])
        out["anims"].append({"name": name, "keys": keys, "loop": a.get("loop", True) is not False})
    mv = own.get("move") or {}
    if not isinstance(mv, dict) or mv.get("think", "idle") not in THINKS:
        raise OwnEditError("%s: its behaviour is stand still, patrol or my AI" % label)
    m = {"think": mv.get("think", "idle"), "gravity": mv.get("gravity") is True}
    bx = mv.get("box")
    if bx is None or bx == "auto":
        m["box"] = bx
    else:
        b = _box(bx, "the collision box")
        if not (b[0] < b[2] and b[1] < b[3] and all(-256 < x < 256 for x in b)):
            raise OwnEditError("%s: the collision box is [l, t, r, b], l < r, t < b, within 256 px" % label)
        m["box"] = b
    m["half"] = None if mv.get("half") is None else _int(mv["half"], 1, 25, "the collision box's half width")
    if m["think"] in ("patrol", "ai") and not (m["gravity"] and m["box"] is not None):
        raise OwnEditError("%s: a patrol or an AI needs gravity on and a collision box" % label)
    if m["gravity"] and m["box"] is None:
        raise OwnEditError("%s: gravity needs a collision box (the game stands it on floors with it)" % label)
    if m["think"] == "patrol":
        p = mv.get("patrol") or {}
        if not isinstance(p, dict):
            raise OwnEditError("%s: damaged patrol settings" % label)
        kw = {k: p[k] for k in PATROL_KEYS if k in p}
        try:
            if "pauses" in kw and not isinstance(kw["pauses"], (list, tuple)):
                raise walker.WalkError("pauses: a list of seconds")
            pat = walker.Patrol(**kw)
            for k in ("idle", "walk"):
                _int(getattr(pat, k), 0, max(0, len(out["anims"]) - 1), "the patrol's %s animation" % k)
        except (walker.WalkError, TypeError, ValueError, ArithmeticError) as ex:   # (int(Infinity): OverflowError)
            raise OwnEditError("%s: patrol: %s" % (label, ex))
        m["patrol"] = {"speed": pat.speed, "ledges": pat.ledges, "pause_chance": pat.pause_chance,
                       "pauses": pat.pauses, "idle": pat.idle, "walk": pat.walk, "cooldown": pat.cooldown}
    out["move"] = m
    if own.get("attack_box") is not None and not isinstance(own["attack_box"], bool):
        raise OwnEditError("%s: attack box: on or off" % label)
    if own.get("touch") is not None and not isinstance(own["touch"], bool):
        raise OwnEditError("%s: hurts on touch: on or off" % label)
    if own.get("boss") is not None and not isinstance(own["boss"], bool):
        raise OwnEditError("%s: counts as the stage's boss: on or off" % label)
    sh = own.get("shots")
    if sh is not None:
        if not isinstance(sh, list) or len(sh) > SHOTS:
            raise OwnEditError("%s: at most %d projectiles of its own" % (label, SHOTS))
        shots = []
        for i, d in enumerate(sh):
            what = "projectile %d" % i
            if not isinstance(d, dict):
                raise OwnEditError("%s: damaged %s" % (label, what))
            nm = d.get("name")
            if not isinstance(nm, str) or not ownkind.SHOT_NAME_RE.match(nm) or nm != nm.rstrip():
                raise OwnEditError("%s: %s's name: 1-15 lower-case letters, digits or spaces" % (label, what))
            if any(x["name"] == nm for x in shots):
                raise OwnEditError("%s: two projectiles are called %r" % (label, nm))
            na = len(out["anims"])
            c = {"name": nm,
                 "anim": _int(d.get("anim", 0), 0, max(0, na - 1), "%s's animation (there are %d)" % (what, na))
                 if na else _int(-1, 0, 0, "%s's animation (there are none)" % what),
                 "at": _pair(d.get("at"), -256, 256, "%s's start (dx, dy)" % what, (0, 0))}
            life = d.get("life", 3.0)
            if isinstance(life, bool) or not isinstance(life, (int, float)) or not math.isfinite(life) or \
                    not SHOT_LIFE[0] <= life <= SHOT_LIFE[1]:
                raise OwnEditError("%s: %s lasts %g to %g s" % ((label, what) + SHOT_LIFE))
            c["life"] = round(float(life), 3)
            for k in ("walls", "hit"):
                v = d.get(k, "end")
                if v not in SHOT_ENDS:
                    raise OwnEditError("%s: %s: %s is \"end\" or \"pass\"" % (label, what, k))
                c[k] = v
            if d.get("sound") is not None:   # (own sounds: written only when set, so older enemies keep their SHA)
                c["sound"] = _sound_ref(d["sound"], "%s: %s's sound" % (label, nm))
            shots.append(c)
        if shots:
            out["shots"] = shots
    if own.get("shot_base") is not None:   # (given by enemylib.save with the first shot; kept once given)
        try:
            out["shot_base"] = "0x%08X" % ownkind.clean(label, {"name": out["name"], "image_base": own["shot_base"]})["image_base"]
        except ce.CustomEnemyError:
            raise OwnEditError("%s: bad guest address for its projectiles' module" % label)
        if out["shot_base"] == out["image_base"]:
            raise OwnEditError("%s: its projectiles' module needs a guest address of its own" % label)
    if own.get("attack_box"):   # (written only when not the default, so older enemies keep their description SHA)
        out["attack_box"] = True
    if own.get("touch") is False:
        out["touch"] = False
    if own.get("boss"):   # (written only when on, so older enemies keep their description SHA)
        out["boss"] = True
    so = own.get("sound_on")
    if so not in (None, {}):
        if not isinstance(so, dict) or any(k not in SOUND_EVENTS for k in so):
            raise OwnEditError("%s: its sounds on actions are damaged (hurt, death)" % label)
        c = {k: _sound_ref(so[k], "%s: its %s sound" % (label, k)) for k in SOUND_EVENTS if so.get(k) is not None}
        if c:
            out["sound_on"] = c
    return out


def _sound_ref(v, what):
    """A sound pick: one of its own sounds by name (str) or a game sound by number (int 0-65535)."""
    from .. import enemysounds
    if isinstance(v, str) and enemysounds.NAME_RE.match(v):
        return v
    if isinstance(v, int) and not isinstance(v, bool) and 0 <= v < 0x10000:
        return v
    raise OwnEditError("%s must be a sound name or a game sound number 0 to 65535" % what)


def sound_spec(own, sounds, label="it"):
    """(own sounds) guestlib's `sounds` for an own section and its sounds' names (the library enemy's "sounds" list, in
    cue order), or None when it has no sounds and picks none (its XEX then stays as before). Raises OwnEditError when
    a pick names a sound that is not in the list."""
    names = [str(n) for n in sounds or ()]
    low = [n.lower() for n in names]

    def ref(v, what):
        if v is None:
            return None
        if isinstance(v, int):
            return ("game", v)
        if v.lower() not in low:
            raise OwnEditError('%s: its %s sound "%s" is not one of its sounds%s' % (
                label, what, v, (" (" + ", ".join('"%s"' % n for n in names) + ")") if names else " (it has none yet)"))
        return ("own", low.index(v.lower()))
    so = own.get("sound_on") or {}
    out = {"hurt": ref(so.get("hurt"), "hurt"), "death": ref(so.get("death"), "death"),
           "shots": [ref(s.get("sound"), "projectile %s's" % s["name"]) for s in own.get("shots") or ()]}
    if not names and not any([out["hurt"], out["death"]] + out["shots"]):
        return None
    from .. import enemysounds
    if len(names) > enemysounds.MAX_SOUNDS:
        raise OwnEditError("%s: at most %d sounds of its own" % (label, enemysounds.MAX_SOUNDS))
    from . import soundlib
    out.update(tag=soundlib.own_tag(own["name"]), count=len(names))
    return out


def check_build(own, ai=None, label="it"):
    """What a build needs beyond a valid draft (raises OwnEditError)."""
    if not own["frames"]:
        raise OwnEditError("%s has no frames yet" % label)
    if not own["anims"] or not all(a["keys"] for a in own["anims"]):
        raise OwnEditError("%s needs at least one animation, each with a key" % label)
    if own["move"]["think"] == "ai" and not ai:
        raise OwnEditError("%s: its behaviour is \"my AI\" but it has no AI (or its AI does not compile yet)" % label)
    if own.get("shots") and not own.get("shot_base"):
        raise OwnEditError("%s: save it first (its projectiles get a guest address for their module then)" % label)


def uses_game_art(own):
    return any("game" in f for f in own.get("frames") or [])


def uses_rom_art(own):
    """(2026-12-05) Frames drawn from the player's ROM (ownrom.py): never shared, drawn again on each PC."""
    return any("rom" in f for f in own.get("frames") or [])


def drawn_art(own):
    """Frames drawn on each PC from files never shared (the game's or a ROM's)."""
    return uses_game_art(own) or uses_rom_art(own)


def rom_sounds(sounds):
    """(index, romsound source) of a library enemy's sounds that come from its ROM."""
    return [(i, s["rom"]) for i, s in enumerate(sounds or ()) if isinstance(s, dict) and s.get("rom") is not None]


def check_rom_sounds(own, sounds, label="it"):
    """Its ROM sounds need its rom block and read only what the block takes (OwnEditError)."""
    from . import ownrom
    for i, spec in rom_sounds(sounds):
        try:
            ownrom.check_sound(own.get("rom"), spec, label, 'its sound "%s"' % sounds[i].get("name"))
        except ownrom.RomError as ex:
            raise OwnEditError(str(ex))


# ---------------------------------------------------------------------- pictures
def picture(name, assets=None):
    """An asset picture as an RGBA array (raises OwnEditError when it is missing or unreadable)."""
    p = os.path.join(assets or _assets(), os.path.basename(name))
    if not os.path.exists(p):
        raise OwnEditError("the picture %s is missing" % name)
    try:
        return np.ascontiguousarray(artpack._rgba(p))
    except ArtError as ex:
        raise OwnEditError("the picture %s: %s" % (name, ex))
    except Exception as ex:  # noqa: BLE001  (not a picture PIL can read, or a decompression bomb)
        raise OwnEditError("the picture %s cannot be read (%s)" % (name, ex))


def slice_sheet(img, cell, count, margin=(0, 0), spacing=(0, 0), columns=None):
    """Cut a sheet (RGBA array) into `count` cells of cell = (w, h), left to right, top to bottom; margin: the
    sheet's border (x, y) before the first cell; spacing: the gap between cells (x, y); columns: cells a row (None:
    as many as fit). -> ([RGBA array per cell], [indices of the empty cells]). Raises OwnEditError when the sheet holds
    fewer cells."""
    a = np.asarray(img)
    H, W = a.shape[:2]
    (cw, ch), (mx, my), (sx, sy) = cell, margin, spacing
    fit = max(0, (W - mx + sx) // (cw + sx))
    cols = fit if columns is None else min(int(columns), fit)
    rows = max(0, (H - my + sy) // (ch + sy))
    if cols * rows < count:
        raise OwnEditError("the sheet (%dx%d) holds %d cells of %dx%d with that margin and spacing, not %d"
                           % (W, H, cols * rows, cw, ch, count))
    out, empty = [], []
    for i in range(count):
        x, y = mx + (i % cols) * (cw + sx), my + (i // cols) * (ch + sy)
        c = np.ascontiguousarray(a[y:y + ch, x:x + cw])
        out.append(c)
        if not (c[..., 3] >= artpack.ALPHA_CUT).any():
            empty.append(i)
    return out, empty


def _main_opd(folder, base):
    """The opd a base draws (as the Enemy Maker's _main_opd: for a base-game class p_<its folder>.opd)."""
    opds = sorted(f for f in os.listdir(folder) if f.lower().endswith(".opd"))
    if not opds:
        raise OwnEditError("%s has no sprite" % os.path.basename(folder))
    if base in ce.BASE_GAME:
        want = "p_%s.opd" % os.path.basename(folder).lower()
        return os.path.join(folder, next((f for f in opds if f.lower() == want), opds[0]))
    want = base[4:].lower()
    for f in opds:
        if want.endswith(f[2:-4].lower()) or f[2:-4].lower().endswith(want[-5:]):
            return os.path.join(folder, f)
    return os.path.join(folder, opds[0])


def art_folder(base, content_dir=None, game_data=None):
    """The folder of base's own sprites on this PC: the game's data for a base-game class, the installed DLC for a
    DLC base. Raises OwnEditError, saying what to install, when it is not here. game_data: the game folder in use (an
    install by the Mod Loader names its own; else this PC's)."""
    if base in ce.BASE_GAME:
        d = ce.basegame_art_dir(base, game_data)
        if not d:
            raise OwnEditError("%s has no pictures of its own in the game to start from" % base)
        if not os.path.isdir(d):
            raise OwnEditError("its pictures come from the base game's %s, whose files were not found on this PC (%s): "
                               "point the editor at the game, or use pictures of your own for those frames" % (base, d))
        return d
    if base not in ce.BASES:
        raise OwnEditError("%s is not an enemy whose pictures can be used" % base)
    try:
        _, dlc = ce.base_record(base, ce.package_folders(content_dir or library.CONTENT))
    except ce.CustomEnemyError as ex:
        raise OwnEditError("its pictures come from %s: %s on this PC: install it, or use pictures of your own for "
                           "those frames" % (base, ex))
    d = os.path.join(dlc, "data", "enemy", ce.BASES[base][1][0])
    if not os.path.isdir(d):
        raise OwnEditError("its pictures come from %s, whose sprite folder is missing from the installed DLC (%s)" % (base, d))
    return d


def game_frames(base, pieces, content_dir=None, game_data=None):
    """{k: (RGBA, pivot (x, y), [boxes x0, y0, x1, y1])} of frames `pieces` of base's sprite, drawn from this PC's
    files (picture coordinates, as an author's frame). Raises OwnEditError."""
    from ..sprites import Sprite
    folder = art_folder(base, content_dir, game_data)
    try:
        sp = Sprite(_main_opd(folder, base))
    except (OSError, ValueError, IndexError) as ex:
        raise OwnEditError("%s's sprite cannot be read on this PC (%s)" % (base, ex))
    sp.pal_shift = ce.BASE_GAME_PAL_SHIFT.get(base, 0)
    out = {}
    for k in pieces:
        if not 0 <= k < len(sp.opd.frames) or not sp.opd.frames[k].parts:
            raise OwnEditError("%s's sprite has no frame %d to start from" % (base, k))
        fr = sp.opd.frames[k]
        img, (x0, y0) = sp.render(k)
        boxes = [[hx - fr.ox - x0, hy - fr.oy - y0, hx - fr.ox - x0 + hw, hy - fr.oy - y0 + hh] for hx, hy, hw, hh in fr.hitboxes]
        out[k] = (img, (-x0, -y0), boxes[:4])
    return out


def frame_inputs(own, assets=None, content_dir=None, game_data=None):
    """artpack's frames from the own section: [{"image", "pivot", "hitboxes", "name"}]."""
    cells = None
    if own.get("sheet"):
        s = own["sheet"]
        cells, empty = slice_sheet(picture(s["image"], assets), s["cell"], s["count"], s["margin"], s["spacing"], s["columns"])
    else:
        cache = {}
    game = {}
    if uses_game_art(own):
        game = game_frames(own["from"]["base"], sorted({f["game"] for f in own["frames"] if "game" in f}), content_dir, game_data)
    rom = None
    if uses_rom_art(own):   # (this PC's store of its ROM's files: ownrom)
        from . import ownrom
        try:
            rom = ownrom.open_sources(own)
        except ownrom.RomError as ex:
            raise OwnEditError(str(ex))
    out = []
    for i, f in enumerate(own["frames"]):
        if "rom" in f:
            from . import ownrom
            try:
                img, rp = ownrom.draw(rom, f["rom"], f["palette"])
            except ownrom.RomError as ex:
                raise OwnEditError("frame %d: %s" % (i, ex))
            pivot = tuple(f["pivot"]) if f.get("pivot") is not None else rp
            boxes = f.get("boxes") or []
        elif "src" in f:
            if cells is not None:
                img = cells[f["src"]]
                if f["src"] in empty:
                    raise OwnEditError("frame %d uses cell %d of the sheet, which is empty" % (i, f["src"]))
            else:
                n = own["images"][f["src"]]
                if n not in cache:
                    cache[n] = picture(n, assets)
                img = cache[n]
            pivot, boxes = tuple(f["pivot"]), f.get("boxes") or []
        else:
            img, gp, gb = game[f["game"]]
            pivot = tuple(f["pivot"]) if f.get("pivot") is not None else gp
            boxes = f["boxes"] if f.get("boxes") is not None else gb
        out.append({"image": img, "pivot": pivot, "hitboxes": [tuple(b) for b in boxes], "name": f.get("name") or "f%d" % i})
    return out


# ---------------------------------------------------------------------- art, box, spec
def resource(own):
    return "data/enemy/%s/p_%s.opd" % (own["name"], own["stem"])


def stems_of(own):
    return ["p_" + own["stem"], "f_" + own["stem"], "c_" + own["stem"]]


GHOST_ROW_T = 15            # a palette row of transparency 15 (alpha 0): the attack-box part draws nothing


def ghost_of(packed, anims):
    """(M5, the attack box) -> (frames, anims, palette row) to append: frame F + i is frame i's invisible copy whose only
    hitbox is frame i's box 1 (none when it has no box 1: the exe then registers no box for it, sub_82256B88), drawn
    as one 2x2 piece of page 0 through a fully transparent palette row; animation G + k is animation k on those
    frames. The body's own frames and animations stay as they are."""
    rows = packed.rows
    row = len(rows)
    if row >= artpack.MAX_ROWS:
        raise OwnEditError("the attack box needs a palette row of its own, and all 256 are used: use fewer colours")
    nf = len(packed.frames)
    frames = []
    for i, fr in enumerate(packed.frames):
        hb = [fr.hitboxes[1]] if len(fr.hitboxes) > 1 else []
        frames.append(opdfile.Frame("atk%d" % i, fr.ox, fr.oy, hb, [opdfile.Part(0, 0, 0, 0, 0, 2, 2, pal=row)]))
    ga = [opdfile.Anim(("atk " + a["name"])[:15], [(k[0] + nf, k[1]) for k in a["keys"]]) for a in anims]
    return frames, ga, row


def make_art(own, frames):
    """frames (frame_inputs) -> (packed art, opd bytes, {sprite file: bytes}), as m3.make_art. With the attack box
    (own "attack_box"), the opd also holds ghost_of's frames and animations after the enemy's own."""
    try:
        packed = artpack.pack(frames)
    except ArtError as ex:
        raise OwnEditError(str(ex))
    stem = own["stem"]
    col_name = "c_%s.col" % stem
    page_names = ["f_%s%s.csr" % (stem, "" if i == 0 else "%d" % i) for i in range(len(packed.pages))]
    opd_frames = list(packed.frames)
    opd_anims = [opdfile.Anim(a["name"], [tuple(k) for k in a["keys"]]) for a in own["anims"]]
    rows = packed.rows
    if own.get("attack_box"):
        gf, ga, row = ghost_of(packed, own["anims"])
        opd_frames += gf
        opd_anims += ga
        rows = dict(rows)
        rows[row] = [(0, 0, 0, GHOST_ROW_T)] * 16
    opd = opdfile.OpdFile(col_name, page_names, opd_frames, opd_anims)
    try:
        blob = opd.write()
    except opdfile.OpdError as ex:
        raise OwnEditError(str(ex))
    files = {"p_%s.opd" % stem: blob, col_name: csrcol.write_col(rows)}
    for n, page in zip(page_names, packed.pages):
        files[n] = csrcol.write_csr(page)
    return packed, blob, files


def collision_box(own, packed):
    """The collision box: none, the author's, or "auto" = box 0 of animation 0's first frame (walker.box_from_hitbox,
    with the author's half width)."""
    b = own["move"]["box"]
    if b is None:
        return None
    if b != "auto":
        return tuple(b)
    f = own["anims"][0]["keys"][0][0]
    hb = packed.frames[f].hitboxes
    if not hb:
        raise OwnEditError("the collision box comes from box 0 of animation 0's first frame (frame %d), which has no "
                           "box: draw one, or set the collision box by hand" % f)
    x, y, w, h = hb[0]
    return walker.box_from_hitbox((x, y, x + w, y + h), half=own["move"]["half"])


def shot_spec(own, packed):
    """(M5) The shotlib.ShotSpec of its own projectiles (None without any): one module, dllshot + its letters, its
    key from its guest slot, each shot's animation, life, ends and the hit box of its animation's first frame."""
    if not own.get("shots"):
        return None
    from . import shotlib
    t, i = ownkind.shot_key(int(own["image_base"], 16))
    out = []
    for s in own["shots"]:
        f = own["anims"][s["anim"]]["keys"][0][0]
        fr = packed.frames[f]
        box = fr.box(0) if fr.hitboxes else None
        ends = (shotlib.END_WALL if s["walls"] == "end" else 0) | (shotlib.END_HIT if s["hit"] == "end" else 0)
        out.append(shotlib.Shot(s["anim"], s["life"], ends, box))
    try:
        return shotlib.ShotSpec(ownkind.shot_module_name(own["name"]), resource(own), t, i, out,
                                title=ownkind.shot_module_name(own["name"]))
    except shotlib.ShotError as ex:
        raise OwnEditError(str(ex))


def spec(own, box, prog=None, sounds=None):
    """sounds: (own sounds) its sounds' names in cue order (sound_spec)."""
    from . import guestlib
    m = own["move"]
    patrol = walker.Patrol(**m["patrol"]) if m["think"] == "patrol" else None
    mode = 1 if own["anims"][0]["loop"] else 0
    # M4 step 3: the AI's `anim N` plays N with its own loop flag (a mode table) when the flags differ; when they are
    # all animation 0's, part 0's own mode is the same thing and the XEX stays as before (Snort's M3 build)
    modes = [1 if a["loop"] else 0 for a in own["anims"]]
    modes = tuple(modes) if m["think"] == "ai" and any(v != mode for v in modes) else None
    parts, kw = [(1, 0, mode, 0)], {}
    if own.get("shots"):   # (M5: its own shot module's key; where each shot starts)
        t, i = ownkind.shot_key(int(own["image_base"], 16))
        kw["shots"] = {"type": t, "id": i, "at": [tuple(s["at"]) for s in own["shots"]]}
    # (M5) box flags per part (guestlib EnemySpec.part_flags): only when the enemy uses the attack box or turns touch
    # damage off; otherwise +476 stays 0 (the exe's 0x40000009) and the XEX is as before
    if own.get("attack_box") or own.get("touch") is False:
        kw["part_flags"] = {0: BOX_HIT | (0 if own.get("touch") is False else BOX_TOUCH)}
        kw["attack_flags"] = BOX_CATEGORY
        if own.get("attack_box"):
            g = len(own["anims"])
            parts.append((1, g, mode, 0))
            kw["ghost"] = (1, g)
            kw["part_flags"][1] = BOX_TOUCH
    if own.get("boss"):
        kw["boss"] = True
    snd = sound_spec(own, sounds)
    if snd or (prog is not None and (prog.game_sounds or prog.own_sounds)):
        kw["sounds"] = snd or {"tag": own_tag_of(own), "count": 0}
    try:
        return guestlib.EnemySpec(own["name"], [resource(own)], parts, body=(1, 0), attack_flags=kw.pop("attack_flags", 0),
                                  gravity=m["gravity"], think=m["think"], on_died="hide", box=box, patrol=patrol,
                                  ai=prog if m["think"] == "ai" else None, anim_modes=modes, **kw)
    except guestlib.SpecError as ex:
        raise OwnEditError(str(ex))


def own_tag_of(own):
    from . import soundlib
    return soundlib.own_tag(own["name"])


def own_shots(own):
    """(M5) {name: (type, id)} of its own projectiles, in index order (enemyai's own_shots)."""
    return ownkind.own_shots([s["name"] for s in own.get("shots") or ()], int(own["image_base"], 16))


def clean_ai(ai, label="it", shots=None, sounds=None):
    """An own enemy's AI checked for a build (ownkind.check_ai) -> clean dict or None ("original")."""
    if not ai:
        return None
    try:
        return ownkind.check_ai(label, ai, shots, sounds)
    except ce.CustomEnemyError as ex:
        raise OwnEditError(str(ex))


def build_ai(own, ai, label="it", sounds=None):
    """The AI a build uses: only when the behaviour is "my AI". sounds: its own sounds' names (`sound "NAME"`)."""
    return clean_ai(ai, label, own_shots(own), sounds) if own["move"]["think"] == "ai" else None


def sound_names(e):
    """(own sounds) The names of a library enemy's own sounds, in cue order."""
    return [s.get("name") for s in e.get("sounds") or () if isinstance(s, dict)]


def _sha_bytes(b):
    return hashlib.sha256(b).hexdigest()


def _asset_sha(name, assets):
    p = os.path.join(assets or _assets(), os.path.basename(name))
    try:
        with open(p, "rb") as f:
            return _sha_bytes(f.read())
    except OSError:
        raise OwnEditError("the picture %s is missing" % name)


def game_source_sha(base, content_dir=None):
    """The SHA-256 of the game or DLC files game frames are drawn from (the opd / col / csr files of base's sprite
    folder on this PC) and the palette shift used for that base: a changed install or shift makes the build stale.
    Raises OwnEditError when they are not here."""
    folder = art_folder(base, content_dir)
    h = hashlib.sha256()
    try:
        for fn in sorted(os.listdir(folder), key=str.lower):
            if fn.lower().endswith((".opd", ".col", ".csr")):
                with open(os.path.join(folder, fn), "rb") as f:
                    h.update(fn.lower().encode("utf-8") + b"\0" + hashlib.sha256(f.read()).digest())
    except OSError as ex:
        raise OwnEditError("%s's game files cannot be read on this PC (%s)" % (base, ex))
    h.update(b"pal_shift=%d" % ce.BASE_GAME_PAL_SHIFT.get(base, 0))
    return h.hexdigest()


def description_sha(own, ai=None, portrait=None, assets=None, content_dir=None, sounds=None):
    """The SHA-256 of everything a build is made from: the own section (its pictures by their bytes, not their names,
    so an import that renames one keeps the build current), the AI it uses, the portrait's bytes and, for game frames,
    the game files they come from (game_source_sha). own.json records it; a different one means the build is stale.
    Raises OwnEditError when a picture (or the game art) is missing."""
    d = json.loads(json.dumps(own))
    if d.get("images") is not None:
        d["images"] = [_asset_sha(p, assets) for p in d["images"]]
    if d.get("sheet"):
        d["sheet"]["image"] = _asset_sha(d["sheet"]["image"], assets)
    body = {"own": d, "ai": build_ai(own, ai, sounds=sounds), "portrait": _asset_sha(portrait, assets) if portrait else None}
    if sounds:   # (own sounds: their names, in cue order; only then, so an enemy without any keeps its SHA)
        body["sounds"] = list(sounds)
    if uses_game_art(own):   # (only then: an enemy of the author's own pictures keeps the SHA it had)
        body["game"] = game_source_sha(own["from"]["base"], content_dir)
    if own.get("rom"):   # (the block is in "own" with its files' sha256; its spec hash names the store's folder)
        from . import ownrom
        body["rom"] = ownrom.spec_hash(own["rom"])
    return _sha_bytes(json.dumps(body, sort_keys=True, separators=(",", ":")).encode("utf-8"))


def _portrait(own, packed, portrait, assets):
    """The compendium portrait: the author's picture, else animation 0's first frame enlarged (as m3)."""
    from PIL import Image
    from . import records
    if portrait:
        p = os.path.join(assets or _assets(), os.path.basename(portrait))
        if not os.path.exists(p):
            raise OwnEditError("the portrait %s is missing" % portrait)
        try:
            return records.portrait_dds(p)
        except ce.CustomEnemyError as ex:
            raise OwnEditError(str(ex))
    img, _ = artpack.render(packed, own["anims"][0]["keys"][0][0])
    k = max(1, min(5, 272 // max(1, img.shape[0]), 384 // max(1, img.shape[1])))
    big = Image.fromarray(img).resize((img.shape[1] * k, img.shape[0] * k), Image.NEAREST)
    tmp = tempfile.mkdtemp()
    try:
        pic = os.path.join(tmp, "portrait.png")
        big.save(pic, "PNG")
        return records.portrait_dds(pic)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


# ---------------------------------------------------------------------- build
def prepare(own, ai=None, assets=None, content_dir=None, label="it", sounds=None):
    """Everything but the store: -> {"packed", "opd", "files", "box", "ai" (clean or None), "spec"}. sounds: its own
    sounds' names, in cue order."""
    from . import aicomp
    own = validate(own, label)
    sounds = list(sounds or [])
    sound_spec(own, sounds, label)   # (its picks name its sounds: said before anything is drawn)
    clean = build_ai(own, ai, label, sounds)
    check_build(own, clean, label)
    packed, blob, files = make_art(own, frame_inputs(own, assets, content_dir))
    box = collision_box(own, packed)
    prog = aicomp.compile(clean, own_shots=own_shots(own), sounds=sounds) if clean else None
    return {"own": own, "packed": packed, "opd": blob, "files": files, "box": box, "ai": clean,
            "spec": spec(own, box, prog, sounds), "shot_spec": shot_spec(own, packed), "sounds": sounds}


def build_xex(own, ai=None, assets=None, content_dir=None, sounds=None):
    """The XEX of an own section (nothing written). -> (xex, info, prepared)."""
    p = prepare(own, ai, assets, content_dir, sounds=sounds)
    xex, info, _ = ownkind.build_xex(p["spec"], int(p["own"]["image_base"], 16))
    return xex, info, p


def build(e, profiles=("dojutsu", "wrexxial"), assets=None, content_dir=None, root=None, log=print, check_stems=True):
    """Build a from-scratch enemy `e` ({"own", "ai", "portrait", "name"}: a library enemy) whole: art, XEX, the store
    (own.json records the description SHA-256 and any game-art reference) and the host library for each profile that
    can build here (build_profiles). -> {"store", "xex", "functions", "art", "built", "skipped"}."""
    label = str(e.get("name") or "the enemy")
    p = prepare(e.get("own"), e.get("ai"), assets, content_dir, label, sounds=sound_names(e))
    own = p["own"]
    check_rom_sounds(own, e.get("sounds"), label)
    if check_stems:
        try:
            stems.check(stems_of(own), skip=own["name"])
        except ValueError as ex:
            raise OwnEditError(str(ex))
    portrait = _portrait(own, p["packed"], e.get("portrait"), assets)
    ib = int(own["image_base"], 16)
    extra = {"stems": stems_of(own), "milestone": "M4", "own_v": own["v"],
             "desc_sha256": description_sha(own, e.get("ai"), e.get("portrait"), assets, content_dir, p["sounds"]),
             "game_art": ({"base": own["from"]["base"], "pieces": sorted({f["game"] for f in own["frames"] if "game" in f})}
                          if uses_game_art(own) else None)}
    if uses_game_art(own) or own.get("rom"):   # (M4 step 5: what another PC rebuilds its sprites from, never the game
        # pictures themselves; a ROM block's too: its sprites and sounds are drawn from that PC's ROM)
        extra["rebuild"] = rebuild_record(own, bool(e.get("portrait")))
    if own.get("rom"):
        from . import ownrom
        extra["rom"] = ownrom.info_of(own["rom"], uses_rom_art(own))
    if p["sounds"]:   # (own sounds: the names its XEX's cues are for; a level's entry must have the same, ownkind.stage)
        extra["sounds"] = p["sounds"]
    if own.get("boss"):   # (a boss: built into its XEX; a level's entry must say the same, ownkind.stage)
        extra["boss"] = True
    try:
        shot = (p["shot_spec"], int(own["shot_base"], 16)) if p["shot_spec"] else None
        d, xex, info = ownkind.build_enemy(own["name"], ib, p["spec"], p["files"], portrait, ai=p["ai"], extra=extra,
                                           modules=(), log=log, root=root, shots=own_shots(own), shot=shot,
                                           sounds=p["sounds"])
        if drawn_art(own):
            write_source(d, own, assets)
    except ce.CustomEnemyError as ex:
        raise OwnEditError(str(ex))
    log("%s: art %d frames on %d page(s), XEX %d bytes, %d functions" % (own["name"], len(p["packed"].frames),
                                                                         len(p["packed"].pages), len(xex), len(info["funcs"])))
    for w in artpack.warnings(p["packed"]):   # (colour loss: parts with more than 15 colours were reduced)
        log("%s: %s" % (own["name"], w))
    res = build_profiles(own["name"], ib, profiles, root=root, log=log)
    res.update(store=d, xex=len(xex), functions=len(info["funcs"]), box=p["box"], warnings=artpack.warnings(p["packed"]),
               art={"frames": len(p["packed"].frames), "pages": len(p["packed"].pages), "rows": len(p["packed"].rows)})
    return res


def rebuild_record(own, author_portrait):
    """(M4 step 5) own.json's "rebuild" of a game-art enemy: its own section (its author pictures by name, kept in the
    store's source/) and whether its portrait is the author's ("author") or drawn from animation 0's first frame
    ("auto", drawn again where it is rebuilt: it may show game pictures)."""
    return {"own": json.loads(json.dumps(own)), "portrait": "author" if author_portrait else "auto"}


def source_pictures(own):
    return list(own.get("images") or []) + ([own["sheet"]["image"]] if own.get("sheet") else [])


def write_source(d, own, assets=None):
    """The author's pictures of a game-art enemy into its store's source/ (what a rebuild elsewhere needs besides
    that PC's game files)."""
    if not source_pictures(own):
        return
    os.makedirs(os.path.join(d, "source"), exist_ok=True)
    for n in source_pictures(own):
        src = os.path.join(assets or _assets(), os.path.basename(n))
        if not os.path.exists(src):
            raise OwnEditError("the picture %s is missing" % n)
        shutil.copyfile(src, os.path.join(d, "source", os.path.basename(n)))


def rebuild_art(rec, source_dir, content_dir=None, game_data=None):
    """(M4 step 5) A game-art (or ROM-art) enemy's sprites and (auto) portrait made again from its "rebuild" record,
    its author pictures in source_dir and THIS PC's game files (or its store of the ROM's files, ownrom). -> ({sprite file: bytes}, portrait DDS bytes or None).
    Raises OwnEditError (a missing base game or DLC says what to install)."""
    if not isinstance(rec, dict) or rec.get("portrait") not in ("author", "auto"):
        raise OwnEditError("its rebuild record is damaged")
    own = validate(rec.get("own"))
    if not drawn_art(own):
        raise OwnEditError("its rebuild record is damaged (no game or ROM frames)")
    packed, _, files = make_art(own, frame_inputs(own, source_dir, content_dir, game_data))
    portrait = _portrait(own, packed, None, source_dir) if rec["portrait"] == "auto" else None
    return files, portrait


def build_profiles(name, image_base, profiles=("dojutsu", "wrexxial"), root=None, log=print):
    """The generic host build: for each profile, the recomp setup the editor uses (enemymodule.available: Dojutsu's
    source tree, Wrexxial's checkout or the clone kit for the game in use), from the stored XEX
    (ownkind.build_modules, which records the XEX in the module description). A profile that can't build here is
    skipped with the reason. -> {"built": [profile], "skipped": {profile: why}}."""
    from .. import enemymodule
    res = {"built": [], "skipped": {}}
    for prof in profiles:
        if prof not in enemymodule.PROFILES:
            res["skipped"][prof] = "unknown recomp"
            continue
        why = enemymodule.available(prof)
        if why:
            res["skipped"][prof] = why
            continue
        title = enemymodule.PROFILES[prof]["title"]
        log("%s: building" % title)
        try:
            ownkind.build_modules(name, image_base, (prof,), root=root, log=lambda m, t=title: log("%s: %s" % (t, m)))
        except enemymodule.ModuleBuildError as ex:
            res["skipped"][prof] = str(ex)   # (its build folder stays for a look at what went wrong)
            continue
        res["built"].append(prof)
        for n in (name, ownkind.shot_module_name(name)):   # (M5: its shot module's build folder too)
            shutil.rmtree(os.path.join(library.ROOT, "work", "enemy_modules", prof, n), ignore_errors=True)
    return res


def build_state(e, assets=None, root=None, content_dir=None):
    """Whether a from-scratch enemy's build is current: {"built", "stale", "why", "modules", "modules_stale"}.
    Stale: no build, a damaged own.json, a description SHA-256 that differs from own.json's (art, frames, behaviour,
    AI, portrait or the game files of its game frames changed since), or a stored file (portrait.dds too, when
    own.json records it) that is missing or changed. modules_stale: profiles whose host library was built from
    another XEX than the stored one. Never raises for a damaged store."""
    own = e["own"]
    d = ownkind.store(own["name"], root)
    out = {"built": False, "stale": True, "why": "not built yet", "modules": [], "modules_stale": []}
    try:
        info = ownkind.read_store(d)
    except FileNotFoundError:
        return out
    except (OSError, ValueError, TypeError, AttributeError, RecursionError, ce.CustomEnemyError):
        out["built"], out["why"] = True, "its build is damaged: build it again"
        info = None
    if info is None:
        for prof in ce.module_profiles(own["name"], ce.module_store(root)):
            out["modules"].append(prof)
            out["modules_stale"].append(prof)
        return out
    out["built"] = True
    try:
        want = description_sha(own, e.get("ai"), e.get("portrait"), assets, content_dir, sound_names(e))
    except OwnEditError as ex:
        want, out["why"] = None, str(ex)
    if want is not None:
        if info.get("desc_sha256") != want or info.get("name") != own["name"] or \
                str(info.get("image_base")).lower() != own["image_base"].lower():
            out["why"] = "changed since its last build: build it again"
        else:
            bad = None
            for fn, sha in (info.get("sha256") or {}).items():
                fp = os.path.join(d, fn) if fn.endswith(".xex") else os.path.join(d, "sprites", fn)
                try:
                    with open(fp, "rb") as f:
                        ok = _sha_bytes(f.read()) == sha
                except OSError:
                    ok = False
                if not ok:
                    bad = fn
                    break
            if not bad and not ownkind.portrait_ok(d, info):   # (unchecked for a build from before that record)
                bad = "portrait.dds"
            if bad:
                out["why"] = "its built file %s is missing or changed: build it again" % bad
            else:
                out["stale"], out["why"] = False, ""
    xs = (info.get("sha256") or {}).get(own["name"] + ".xex")
    for prof, md in ce.module_profiles(own["name"], ce.module_store(root)).items():
        out["modules"].append(prof)
        ok, theirs = ownkind._module_xex_sha(ownkind.module_json(md, own["name"], prof))
        if not ok or theirs != xs:
            out["modules_stale"].append(prof)
    return out
