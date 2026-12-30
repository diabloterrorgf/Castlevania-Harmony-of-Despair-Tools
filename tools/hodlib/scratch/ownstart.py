"""M4 step 5: "Start from..." for an enemy made from scratch (FROM_SCRATCH_ENEMY_DESIGN.md "M4 plan", section 2.g).

Each helper fills ONE piece of the enemy from an installed base-game or DLC enemy and leaves the rest as it is:

  art      its frames become the base's own frames, drawn from this PC's game files at build time: the enemy keeps
           a reference (own["from"] = {base, pieces, game_art: True}, frames {"game": k}), never the pictures (user
           decision 2: "Allow game art but make it require dependency that the base game or dlc is installed")
  frames   the pivots and boxes of the base's frames: a game frame goes back to its base frame's own; a frame of the
           author's picture k gets the boxes of the base's k-th frame, placed on its own pivot
  anims    the base's animations (keys mapped to the enemy's frames: a base frame k is the game frame of k when there
           is one, else frame k), loop flags where they are known (customenemies.BASE_GAME_LOOPS)
  ai       the base's own AI written down in HoD Script (hodlib/aioriginals.py, "Its own AI") as "only my AI"; the
           behaviour becomes "my AI" (gravity on, a collision box from box 0 when it had none)
  stats    the base's record values (enemylib.new's): HP, attack, defences, points, drops, resistances

start() never saves: the Enemy Maker's page applies the answer to that tab after the author agreed.
"""
import copy

from .. import customenemies as ce

PIECES = ("art", "frames", "anims", "ai", "stats")


class StartError(ValueError):
    pass


def needs_text(base):
    """What must be installed for base's pictures: "the base game" or "the DLC <name> (package N)"."""
    if base in ce.BASE_GAME:
        return "the base game"
    from ..gamepaths import OFFICIAL_NAMES
    pkg = ce.BASES.get(base, (None,))[0]
    return "the DLC %s (package %s)" % (OFFICIAL_NAMES.get(pkg, "package %s" % pkg), pkg)


def base_title(base):
    t = ce.BASE_GAME_TITLES.get(base)
    if not t:
        try:   # (a DLC base's name as its written-down AI gives it)
            from .. import aioriginals
            t = aioriginals.for_base(base).get("title")
        except (OSError, ValueError):
            t = None
    return t or base


def _sprite(base, content_dir=None):
    from ..sprites import Sprite
    from . import ownedit
    try:
        folder = ownedit.art_folder(base, content_dir)
    except ownedit.OwnEditError as ex:
        raise StartError(str(ex))
    try:
        sp = Sprite(ownedit._main_opd(folder, base))
    except (OSError, ValueError, IndexError, ownedit.OwnEditError) as ex:
        raise StartError("%s's sprite cannot be read on this PC (%s)" % (base, ex))
    return sp


def game_pieces(base, content_dir=None):
    """The base's frames that have pictures (what "art" uses), at most ownedit.MAX_FRAMES."""
    from . import ownedit
    sp = _sprite(base, content_dir)
    return [k for k, f in enumerate(sp.opd.frames) if f.parts][:ownedit.MAX_FRAMES]


def _clamp_anims(own):
    """Keys of frames that are gone are dropped; animations left without keys too. A patrol and the projectiles keep
    their own animations under the new numbers (one that is gone: animation 0), its death too (gone: none)."""
    from . import ownedit
    n = len(own.get("frames") or [])
    anims, at = [], {}   # (at: old number -> new one)
    for i, a in enumerate(own.get("anims") or []):
        keys = [k for k in a.get("keys") or [] if 0 <= k[0] < n]
        if keys:
            at[i] = len(anims)
            anims.append(dict(a, keys=keys))
    dropped = len(own.get("anims") or []) - len(anims)
    own["anims"] = anims
    p = (own.get("move") or {}).get("patrol")
    if isinstance(p, dict):
        for k in ("idle", "walk"):
            if k in p:
                p[k] = at.get(p[k], 0)
    for s in own.get("shots") or []:
        s["anim"] = at.get(s.get("anim", 0), 0)
    ownedit.parts_follow(own, at)
    k = at.get(own.pop("death_anim", None))
    if k:   # (never the first one)
        own["death_anim"] = k
    return dropped


def start(base, piece, enemy, content_dir=None):
    """The enemy ({"name", "own", "ai", stats...}: the page's) with `piece` filled from `base`. -> {"piece", "base",
    "own"? , "ai"?, "stats"?, "note", "game_art"?: {"base", "needs"}}. Raises StartError."""
    from . import ownedit
    if piece not in PIECES:
        raise StartError("start from: the piece is art, frames, anims, ai or stats")
    if not isinstance(base, str) or (base not in ce.BASES and base not in ce.BASE_GAME):
        raise StartError("start from: pick an enemy of the base game or a DLC")
    if not isinstance(enemy, dict):
        raise StartError("no enemy sent")
    label = str(enemy.get("name") or "it")[:40]
    title = base_title(base)
    out = {"piece": piece, "base": base}
    if piece == "stats":
        from .. import enemylib
        try:
            e = enemylib.new(base, "basegame" if base in ce.BASE_GAME else "variant", content_dir or _content())
        except enemylib.EnemyLibError as ex:
            raise StartError(str(ex))
        out["stats"] = {k: e[k] for k in enemylib.STATS}
        out["stats"]["resist"] = list(e["resist"])
        out["note"] = "stats, drops and resistances of %s" % title
        return out
    if piece == "ai":
        from .. import aioriginals, enemyai
        from . import aicomp
        d = aioriginals.for_base(base)
        if not d.get("found"):
            raise StartError("%s's own AI isn't written down yet%s" % (title, (": " + d["error"]) if d.get("error") else ""))
        ai = {"mode": "replace", "level": "script", "script": d["script"]}
        out["ai"] = ai
        try:
            aicomp.check_ai(ai)
            out["problem"] = ""
        except enemyai.ScriptError as ex:   # (kept as a draft: the page shows the problem, the build waits for a fix)
            out["problem"] = str(ex)
        own = _own(enemy, label)
        mv = own["move"]
        mv["think"], mv["gravity"] = "ai", True
        if mv.get("box") is None:
            mv["box"] = "auto"
        mv.pop("patrol", None)
        out["own"] = ownedit.validate(own, label)
        out["note"] = "%s's own AI (%s copy: an approximation of its real AI, not the real code)" % (title, d["fidelity"])
        return out
    own = _own(enemy, label)
    if piece == "art":
        pieces = game_pieces(base, content_dir)
        if not pieces:
            raise StartError("%s's sprite has no frames with pictures" % title)
        had = len(own.get("images") or []) + (1 if own.get("sheet") else 0)   # (the author's own pictures, M4d)
        if had:
            out["removed"] = ("its own picture%s (%d) %s removed from this enemy; the file%s stay%s in projects/assets"
                              % ("" if had == 1 else "s", had, "was" if had == 1 else "were", "" if had == 1 else "s",
                                 "s" if had == 1 else ""))
        own.pop("sheet", None)
        own["images"] = []
        own["frames"] = [{"game": k, "name": "game %d" % k} for k in pieces]
        own["from"] = {"base": base, "pieces": pieces, "game_art": True}
        dropped = _clamp_anims(own)
        out["own"] = ownedit.validate(own, label)
        out["game_art"] = {"base": base, "needs": needs_text(base)}
        out["note"] = "%d frames of %s, drawn from your game's files (it needs %s installed)%s" % (
            len(pieces), title, needs_text(base), "; %d animations lost all their keys and are gone (the AI's anim numbers are not changed)" % dropped if dropped else "")
        if had:
            out["note"] += "; " + out["removed"]
        return out
    if not own["frames"]:
        raise StartError("it has no frames yet: start its Art from an enemy first, or add pictures")
    sp = _sprite(base, content_dir)
    if piece == "frames":
        gf = own.get("from") or {}
        same = gf.get("base") == base and gf.get("game_art")
        want = sorted({i for i, f in enumerate(own["frames"]) if "src" in f and i < len(sp.opd.frames) and sp.opd.frames[i].parts})
        base_f = ownedit.game_frames(base, want, content_dir) if want else {}
        n = 0
        for i, f in enumerate(own["frames"]):
            if "game" in f:
                if same:   # (its base's own pivot and boxes again)
                    f.pop("pivot", None)
                    f.pop("boxes", None)
                    n += 1
                continue
            if i not in base_f:
                continue
            _, (bx, by), boxes = base_f[i]
            px, py = f["pivot"]
            f["boxes"] = [[b[0] - bx + px, b[1] - by + py, b[2] - bx + px, b[3] - by + py] for b in boxes[:4]]
            n += 1
        if not n:
            raise StartError("none of its frames has a frame of %s to take boxes from" % title)
        out["own"] = ownedit.validate(own, label)
        out["note"] = "pivots and boxes of %d frame%s from %s" % (n, "" if n == 1 else "s", title)
        return out
    # anims
    if not sp.opd.anims:
        raise StartError("%s's sprite has no animations" % title)
    gf = own.get("from") or {}
    by_game = {f["game"]: i for i, f in enumerate(own["frames"]) if "game" in f} if gf.get("base") == base else {}
    loops = ce.BASE_GAME_LOOPS.get(base) or {}
    anims, cut = [], 0
    for ai_, a in enumerate(sp.opd.anims[:ownedit.MAX_ANIMS]):
        keys = []
        for k, d in a.keys[:ownedit.MAX_KEYS]:
            f = by_game.get(k, k if not by_game else None)
            if f is None or not 0 <= f < len(own["frames"]):
                cut += 1
                continue
            keys.append([f, max(1, min(0xFFFF, int(d)))])
        if keys:
            name = "".join(ch if 32 <= ord(ch) < 127 else "_" for ch in str(a.name))[:15] or "anim%d" % ai_
            anims.append({"name": name, "keys": keys, "loop": loops.get(ai_, 1) != 0})
    if not anims:
        raise StartError("none of %s's animations uses frames this enemy has (start its Art from %s first)" % (title, title))
    own["anims"] = anims
    own.pop("death_anim", None)   # (none of these is its death)
    _clamp_anims(own)
    out["own"] = ownedit.validate(own, label)
    out["note"] = "%d animations of %s%s" % (len(anims), title, "; %d keys left out (frames it doesn't have)" % cut if cut else "")
    return out


def _own(enemy, label):
    from . import ownedit
    try:
        return copy.deepcopy(ownedit.validate(enemy.get("own"), label))
    except ownedit.OwnEditError as ex:
        raise StartError(str(ex))


def _content():
    from .. import library
    return library.CONTENT
