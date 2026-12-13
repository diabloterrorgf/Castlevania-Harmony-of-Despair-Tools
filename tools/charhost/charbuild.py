"""Build a template: a host character made from parts of the 12 base characters (docs/research/charhost/
CHARACTER_PARTS_DESIGN.md). A parts file ("hod-charparts/1") picks one frame (the host template: the moveset, attacks,
specials and hurt, which are code in that module and can't be mixed) and takes data parts from any character: stats,
movement scales, body art with its hurt boxes (the motion ids mean the same in all 12 modules, so the frame's motions
are remapped onto the donor's animations), voices (the donor's banks with cues renamed) and a name. The output is a
normal host character .hodmod that carries recipes only (host-body-art, host-voice-bank, the frame's weapon row and
art): nothing of the game is in it, so it can be shared.

  parts = {"schema": "hod-charparts/1", "name": "Vlad", "seat": 13, "frame": "jonathan",
           "stats": {"hp": 320, "mp": 120}, "move": {"walk_speed": 1.2, "air_jumps_max": 2},
           "body": {"from": "alucard", "pick": {"187": 12}}, "voice": {"from": "alucard"}, "native_off": [],
           "weapon": {"index": 200, "name": "Night Whip", "description": "..."}, "portrait": <PNG bytes or None>,
           "uuids": [mod, character, package] (kept so a rebuild updates the same mod; made when missing),
           "moves": [library moves {"id", ...} (movelib.py) and native moves from another character's module,
                     {"native": {"from": "simon", "state": 23}, "trigger": "up-x"} (nativemoves.py, spec v0.31)]}

  frames()                  the frames and donors the page offers (no game files needed)
  plan(frame, donor, read)  the body part's motion remaps and stand-ins from the player's modules and body art
  build(parts, read)        (manifest, {zip name: bytes}, notes)
  make(parts, read)         .hodmod bytes

  .venv/Scripts/python.exe -I tools/charhost/charbuild.py <parts.json> [--exe <harmonyrecomp.exe>] [--out <file>]
"""
import argparse
import hashlib
import io
import json
import os
import re
import sys
import uuid as _uuid

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
REPO = os.path.dirname(TOOLS)
if TOOLS not in sys.path:
    sys.path.insert(0, TOOLS)

SCHEMA = "hod-charparts/1"
CHARACTERS = ("simon", "soma", "maria", "charlotte", "shanoa", "julius", "jonathan", "alucard", "yoko", "richter",
              "fuma", "axearmor")
NAMES = {"simon": "Simon", "soma": "Soma", "maria": "Maria", "charlotte": "Charlotte", "shanoa": "Shanoa",
         "julius": "Julius", "jonathan": "Jonathan", "alucard": "Alucard", "yoko": "Yoko", "richter": "Richter",
         "fuma": "Getsu", "axearmor": "Axe Armor"}
STAT_FIELDS = ("hp", "mp", "stat_0", "stat_1", "stat_2", "stat_3", "stat_4")
STAT_RANGE = {"u8": 255, "u16": 9999}
BUILT = 17          # (the package's number as built; the loader gives it its own)
MAX_MOTIONS = 128   # (behaviourmod.MAX_MOTIONS: the proxy's kMaxCharMotions)
GROUPS = ((0, 75), (75, 197), (197, 268))   # (motion id groups, the base rule's: movement, attacks, the rest)
WEAPON_FIRST, WEAPON_LAST = 200, 499        # (the default weapon index's range: past the test rows (147-160), the
#                                            Shield Rod (160) and the glyphs' 161-163; itemslots: 145-499)
BUILDS = ("wrexxial-v0.6.0-2d977c2", "wrexxial-v0.6.0")   # (make_hodmods WREXXIAL_060, WREXXIAL_060_SETUP: the Wrexxial
#                                                         builds the HoD proxy runs behaviour mods on)
NAME_RE = re.compile(r"^[^\x00-\x1f\"\\]{1,24}\Z")
TEXT_GROUPS = 17    # (the host text banks' groups: equipment's text_groups)
NAME_TEXT = {"name_text": 0x00060000, "title_text": 0x00070000, "bio_text": 0x00080000}   # (groups 6-8, index 0 of the
TEXT_IDS = [0x08, 0x0C, 0x10]   # package's own banks: the loader puts its number in the top byte, as the host Nathan's)


class BuildError(Exception):
    pass


def bio_lines(text):
    """The biography as the base banks hold theirs: lines of at most 30 characters (a text with its own line breaks is
    kept as it is)."""
    if "\n" in text:
        return text
    import textwrap
    return "\n".join(textwrap.wrap(text, 30)) or text


def _T():
    from charhost import template
    return template


def _patch(t, name):
    return next((x for x in t["patches"] if x.get("name") == name), None)


def frames():
    """[{key, name, slots, native_off, move, stats, voiced, plays_voices, equipment}] for every frame (template), in
    CHARACTERS order: what the page offers. Reads only the templates."""
    from hodlib import hostparts as hp
    T = _T()
    out = []
    for k in CHARACTERS:
        t = T.load(k)
        f = t["def"]["fields"]
        stats = {s: _num(f[s]["stock"]) for s in STAT_FIELDS if s in f}
        out.append({"key": k, "name": NAMES[k], "title": t["title"], "slots": len(t["states"]["slots"]),
                    "native_off": [{"group": g["group"], "buttons": g.get("buttons", []), "required": bool(
                        g.get("required"))} for g in t["native_off"]],
                    "move": {m: {"range": d["range"], "kind": d.get("kind"), "native": d.get("native")}
                             for m, d in t["move"].items()},
                    "stats": stats, "voiced": hp.voiced(k),
                    "plays_voices": hp.cue_prefix(t) != (None, None, None),
                    "equipment": T.equipment(t) is not None,
                    "weapon_text": bool(T.equipment(t)) and T.equipment(t)["weapon"].get("text") is not None})
    return out


def _num(v):
    return int(v, 0) if isinstance(v, str) else v


# ---------------------------------------------------------------------------------------------- the player's files

def game_reader(exe, content=None):
    """read("data/..." or "dlc:NN/data/...") -> bytes or None over the player's game and installed official DLC."""
    from hodlib import gamepaths, hodmod
    gd = hodmod._wrexxial_game_data(exe)
    if not content:
        own = os.path.join(os.path.dirname(os.path.abspath(exe)), "user")
        content = own if os.path.isdir(os.path.join(own, "0000000000000000")) else None
    if not gd or not content:
        raise BuildError("the game's data or content folder was not found next to %s" % exe)
    stack = hodmod.Stack(gd, None, os.path.join(content, "0000000000000000", gamepaths.TITLE_ID, "00000002"))
    return stack.get


def _under(read):
    """hostparts' reader form (paths under data/ or dlc:NN/data/...) over a game reader."""
    return lambda rel: read(rel if rel.startswith("dlc:") else "data/" + rel)


def motion_table(name, read):
    """{motion id: animation index} of a base character's module (its template's motions table, 0xFF left out)."""
    import struct
    from hodlib import xexclone
    T = _T()
    t = T.load(name)
    raw = read(t["module"]["path"])
    if raw is None:
        raise BuildError("the game's %s is missing (%s)" % (t["module"]["path"], t["module"].get("missing") or name))
    if hashlib.sha256(raw).hexdigest() != t["module"]["sha256"]:
        raise BuildError("your %s is another version than the one these tools know" % t["module"]["file"])
    img = xexclone.unpack_bytes(raw, t["module"]["file"])
    h = next(x for x in t["hooks"] if x.get("name") == "motions")
    r = _num(h["rva"])
    out = {}
    for i in range(int(h["count"])):
        a = struct.unpack_from(">I", img, r + 8 * i)[0]
        if a != 0xFF:
            out[i] = a
    return out


def body_info(name, read):
    """(sha256 of the body .opd, [animation names], {animation index: frames}) of a base character's body art; the
    last: the animations whose own frames carry an attack box (the opd's box 1, as the Character Viewer's "attack"),
    and how many of their keys do. Such an animation strikes in the game by itself (T-charmods-custom-move-anim-hitboxes:
    Simon's 7 "sly", 8 "kick", 9 "kick naname")."""
    from hodlib import hostparts as hp
    from hodlib import sprites
    import tempfile
    path = hp.body_path(name)
    b = read(path)
    if b is None:
        raise BuildError("the game's %s is missing" % path)
    fd, tmp = tempfile.mkstemp(suffix=".opd")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(b)
        o = sprites.Opd(tmp)
        names = [a.name for a in o.anims]
        strikes = {}
        for i, a in enumerate(o.anims):
            n = sum(1 for k in a.keys if 0 <= k[0] < len(o.frames) and any(
                w > 0 and h > 0 for _x, _y, w, h in o.frames[k[0]].hitboxes[1:2]))
            if n:
                strikes[i] = n
    finally:
        os.unlink(tmp)
    return hashlib.sha256(b).hexdigest(), names, strikes


def _stand_in(m, donor):
    """The donor motion id standing in for the frame's motion m (which the donor lacks): the closest id the donor has
    in m's group, else its stand (0)."""
    lo, hi = next((a, b) for a, b in GROUPS if a <= m < b)
    have = [i for i in donor if lo <= i < hi]
    return min(have, key=lambda i: (abs(i - m), i)) if have else 0


def plan(frame, donor, read, pick=None, cap=MAX_MOTIONS, native=None):
    """The body part: {"remaps": [[motion id, donor anim, how]], "anims": [donor animation names], "sha256", "dropped":
    [motion ids left as the frame's]}; how is "same" (the donor's own animation for that id), "stand-in" (closest id)
    or "picked" (pick: {motion id: anim}). Same frame and donor: no remaps. cap: the most remaps kept (MAX_MOTIONS less
    the move library's named motions, which share the motions file). native: {motion id: animation} the native moves'
    donor code plays (movelib.make's native_motions): rows "native" (kept first; on the frame's own art only those that
    differ from its own)."""
    ftab = motion_table(frame, read)
    sha, anims, strikes = body_info(donor, read)
    out = {"remaps": [], "anims": anims, "sha256": sha, "dropped": [], "frame_motions": len(ftab),
           "strikes": {str(i): n for i, n in sorted(strikes.items())}}
    native = {int(k): int(v) for k, v in (native or {}).items()}
    if donor == frame:
        rows = [[m, a, "native"] for m, a in sorted(native.items()) if ftab.get(m) != a]
        for m, a, _how in rows:
            if not 0 <= a <= 254 or a >= len(anims):
                raise BuildError("motion %d: %s's body has no animation %d (0-%d)" % (m, donor, a, len(anims) - 1))
        out["remaps"] = rows
        return out
    dtab = motion_table(donor, read)
    pick = {int(k): int(v) for k, v in (pick or {}).items()}
    rows = []
    for m in sorted(set(ftab) | set(native)):
        if m in native:
            rows.append([m, native[m], "native"])
        elif m in pick:
            rows.append([m, pick[m], "picked"])
        elif m in dtab:
            rows.append([m, dtab[m], "same"])
        else:
            rows.append([m, dtab[_stand_in(m, dtab)], "stand-in"])
    for m, a, _how in rows:
        if not 0 <= a <= 254 or a >= len(anims):
            raise BuildError("motion %d: %s's body has no animation %d (0-%d)" % (m, donor, a, len(anims) - 1))
    if len(rows) > cap:   # (Soma's 134. A dropped motion keeps the frame's own animation index, which must be
        #                             one the donor's art has: those whose index it lacks are kept first, then the ids
        #                             the donor has, then the stand-ins, by id)
        fits = lambda m: 0 <= ftab.get(m, -1) < len(anims)  # noqa: E731
        rows.sort(key=lambda r: (r[2] != "native", fits(r[0]), r[2] == "stand-in", r[0]))
        out["dropped"] = sorted(r[0] for r in rows[cap:])
        bad = [m for m in out["dropped"] if not fits(m)]
        if bad:
            raise BuildError("%s's body has too few animations for the %s frame: motions %s would play animations "
                             "it lacks" % (donor, frame, ", ".join(map(str, bad))))
        rows = sorted(rows[:cap])
    out["remaps"] = rows
    return out


# ------------------------------------------------------------------------------------------------------- checks

def check(parts):
    """The parts checked and normalised (defaults filled). Raises BuildError."""
    from hodlib import hostparts as hp
    T = _T()
    if not isinstance(parts, dict) or parts.get("schema", SCHEMA) != SCHEMA:
        raise BuildError("a parts file is {\"schema\": \"%s\", ...}" % SCHEMA)
    known = {"schema", "name", "seat", "frame", "stats", "move", "body", "voice", "native_off", "weapon", "portrait",
             "uuids", "bio", "moves"}
    extra = sorted(set(parts) - known)
    if extra:
        raise BuildError("unknown part %r (%s)" % (extra[0], ", ".join(sorted(known))))
    frame = parts.get("frame")
    if frame not in CHARACTERS:
        raise BuildError("frame: one of %s" % ", ".join(CHARACTERS))
    t = T.load(frame)
    name = parts.get("name")
    if not isinstance(name, str) or not NAME_RE.match(name.strip()):
        raise BuildError("name: 1 to 24 characters")
    seat = parts.get("seat", 13)
    if not isinstance(seat, int) or isinstance(seat, bool) or not 12 <= seat <= 15:
        raise BuildError("seat: 12 to 15")
    out = {"schema": SCHEMA, "name": name.strip(), "seat": seat, "frame": frame,
           "bio": str(parts.get("bio") or "")[:200]}
    f = t["def"]["fields"]
    stats = parts.get("stats") or {}
    if not isinstance(stats, dict):
        raise BuildError("stats: {field: value}")
    for k, v in stats.items():
        if k not in STAT_FIELDS or k not in f:
            raise BuildError("stats: the %s frame's fields are %s" % (frame, ", ".join(s for s in STAT_FIELDS if s in f)))
        top = STAT_RANGE[f[k]["type"]]
        if not isinstance(v, int) or isinstance(v, bool) or not (1 if k in ("hp",) else 0) <= v <= top:
            raise BuildError("stats.%s: a whole number up to %d" % (k, top))
    out["stats"] = dict(stats)
    move = parts.get("move") or {}
    if not isinstance(move, dict):
        raise BuildError("move: {field: value}")
    for k, v in move.items():
        d = t["move"].get(k)
        if d is None:
            raise BuildError("move: the %s frame's fields are %s" % (frame, ", ".join(t["move"])))
        lo, hi = d["range"]
        whole = d.get("kind") != "scale"
        if isinstance(v, bool) or not isinstance(v, (int, float)) or (whole and v != int(v)) or not lo <= v <= hi:
            raise BuildError("move.%s: %s to %s" % (k, lo, hi))
    out["move"] = {k: (int(v) if t["move"][k].get("kind") != "scale" else float(v)) for k, v in move.items()
                   if not (t["move"][k].get("kind") == "scale" and float(v) == 1.0)}
    body = parts.get("body") or {}
    if not isinstance(body, dict) or set(body) - {"from", "pick", "art"} or body.get("from", frame) not in CHARACTERS:
        raise BuildError("body: {\"from\": one of the 12, \"pick\": {motion id: animation}, \"art\": [own animations]}")
    pick = body.get("pick") or {}
    if not isinstance(pick, dict) or any(not re.fullmatch(r"\d{1,3}", str(k)) or not isinstance(v, int) or
                                         isinstance(v, bool) or not 0 <= v <= 254 for k, v in pick.items()):
        raise BuildError("body.pick: {motion id: animation index 0-254}")
    out["body"] = {"from": body.get("from", frame), "pick": {str(int(k)): v for k, v in pick.items()}}
    from hodlib import moveart   # (the character's own animations: docs/research/charhost/CUSTOM_MOVE_ART_DESIGN.md)
    try:
        art = moveart.check(body.get("art"))
    except moveart.ArtError as e:
        raise BuildError(str(e)) from None
    if art:
        out["body"]["art"] = art
    voice = parts.get("voice") or {}
    if not isinstance(voice, dict) or set(voice) - {"from"}:
        raise BuildError("voice: {\"from\": a voiced character} or none")
    vf = voice.get("from")
    plays = hp.cue_prefix(t) != (None, None, None)
    if vf is not None and (vf not in CHARACTERS or not hp.voiced(vf)):
        raise BuildError("voice.from: one of %s" % ", ".join(c for c in CHARACTERS if hp.voiced(c)))
    if vf is not None and not plays:
        raise BuildError("voice: the %s frame plays no voices" % frame)
    out["voice"] = {"from": vf if vf is not None else (frame if plays else None)}
    no = parts.get("native_off") or []
    groups = [g["group"] for g in t["native_off"]]
    if not isinstance(no, list) or any(g not in groups for g in no) or len(set(no)) != len(no):
        raise BuildError("native_off: the %s frame's groups, each once (%s)" % (frame, ", ".join(groups)))
    out["native_off"] = list(no)
    w = parts.get("weapon") or {}
    if not isinstance(w, dict) or set(w) - {"index", "name", "description"}:
        raise BuildError("weapon: {\"index\", \"name\", \"description\"}")
    uu = parts.get("uuids")
    if uu is None:
        uu = [str(_uuid.uuid4()) for _ in range(3)]
    if not isinstance(uu, list) or len(uu) != 3 or any(not isinstance(x, str) for x in uu):
        raise BuildError("uuids: [mod, character, package]")
    try:
        uu = [str(_uuid.UUID(x)) for x in uu]
    except ValueError:
        raise BuildError("uuids: three UUIDs") from None
    out["uuids"] = uu
    idx = w.get("index", WEAPON_FIRST + _uuid.UUID(uu[1]).int % (WEAPON_LAST - WEAPON_FIRST + 1))
    from hodlib import itemslots
    k = itemslots.KINDS["weapon"]
    if not isinstance(idx, int) or isinstance(idx, bool) or not k.official <= idx < k.count or \
            idx in itemslots.LEGACY["weapon"] or 0x93 <= idx <= 0xA3:
        raise BuildError("weapon.index: %d to %d, not 145-146 or 147-163 (other mods')" % (k.official, k.count - 1))
    wname = w.get("name") or "%s's Weapon" % out["name"]
    wdesc = w.get("description") or "The weapon of %s." % out["name"]
    if not isinstance(wname, str) or not isinstance(wdesc, str) or len(wname) > 40 or len(wdesc) > 120:
        raise BuildError("weapon.name up to 40 characters, weapon.description up to 120")
    out["weapon"] = {"index": idx, "name": wname, "description": wdesc}
    p = parts.get("portrait")
    if p is not None and (not isinstance(p, (bytes, bytearray)) or p[:8] != b"\x89PNG\r\n\x1a\n" or len(p) > 4 << 20):
        raise BuildError("portrait: a PNG up to 4 MB")
    out["portrait"] = p
    from charhost import movelib   # (the scripted moves: CHARACTER_PARTS_LATER_STEPS.md section 3)
    try:
        out["moves"] = movelib.check(parts.get("moves"), frame)
    except movelib.MoveError as e:
        raise BuildError(str(e)) from None
    own = {a["name"] for a in out["body"].get("art", [])}
    for m in out["moves"]:   # (a custom move's "art:<name>" must name one of the character's own animations)
        for name, a in sorted(((m.get("anims") or {}) if isinstance(m, dict) and "custom" in m else {}).items()):
            if isinstance(a, str) and a[4:] not in own:
                raise BuildError("%s: %s plays the own animation %s, which the Own animations list lacks" % (
                    m["custom"].get("name") or m["custom"].get("id"), name, a[4:]))
    return out


def _slug(name):
    s = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:24]
    return s or "character"


def portrait(name):
    """A plain placeholder portrait (a figure and the name's first letter): PNG bytes."""
    from PIL import Image, ImageDraw
    h = hashlib.sha256(name.encode()).digest()
    im = Image.new("RGBA", (400, 600), (20 + h[0] % 40, 20 + h[1] % 40, 50 + h[2] % 60, 255))
    d = ImageDraw.Draw(im)
    d.ellipse((140, 60, 260, 190), fill=(200, 190, 185, 255))
    d.rectangle((120, 190, 280, 470), fill=(110 + h[3] % 100, 90 + h[4] % 80, 120 + h[5] % 100, 255))
    d.rectangle((130, 470, 190, 590), fill=(90, 90, 105, 255))
    d.rectangle((210, 470, 270, 590), fill=(90, 90, 105, 255))
    d.text((192, 300), name[:1].upper(), fill=(255, 230, 90, 255))
    b = io.BytesIO()
    im.save(b, "PNG")
    return b.getvalue()


# ------------------------------------------------------------------------------------------------------- the mod

def _lua(mod_id, p):
    return ("-- %s: %s, built from parts (frame %s, body %s, voice %s): no moves of its own yet\n"
            "hod.on(\"stage_start\", function() hod.log(\"info\", \"%s: frame %s, body %s\") end)\n" % (
                mod_id, p["name"].replace("\n", " "), p["frame"], p["body"]["from"], p["voice"]["from"] or "none",
                mod_id, p["frame"], p["body"]["from"])).encode()


def build(parts, read):
    """(manifest, {zip name: bytes}, notes) of the character the parts make; read: game_reader's (the player's files:
    the motion tables, the donor body's sha and animations, the equipment tables for the overlays)."""
    from charhost import equipment
    from hodlib import behaviourmod, hodmod
    T = _T()
    p = check(parts)
    t = T.load(p["frame"])
    seat = p["seat"]
    mod_uuid, char_uuid, pkg_uuid = p["uuids"]
    slug = _slug(p["name"])
    mod_id = "charparts-" + slug
    pid = "c" + hashlib.sha256(char_uuid.encode()).hexdigest()[:8]
    deff = "data/player/player_test%d.def" % seat
    script = "files/behaviour/%s/main.lua" % slug
    motions = "files/behaviour/%s/motions.json" % slug
    port = "files/%s/portrait.png" % slug
    notes = []
    from charhost import movelib
    from hodlib import moveart
    art = p["body"].get("art") or []
    moves = p["moves"]
    if art:   # ("art:<name>" -> its index once merged after the donor body's own animations: moveart.merge's order)
        donor_anims = len(body_info(p["body"]["from"], read)[1])
        if donor_anims + len(art) - 1 > moveart.MAX_ANIM_INDEX:
            raise BuildError("%s's body has %d animations: %d own ones would pass %d" % (
                NAMES[p["body"]["from"]], donor_anims, len(art), moveart.MAX_ANIM_INDEX))
        for m in moves:   # (a number past the body's own would play an own animation by its index: name it instead)
            for name, a in sorted((m.get("anims") or {}).items()):
                if isinstance(a, int) and a >= donor_anims:
                    raise BuildError("moves: %s plays animation %d, %s's body has 0-%d (own animations: \"art:<name>\")"
                                     % (name, a, NAMES[p["body"]["from"]], donor_anims - 1))
        moves =[dict(m, anims={k: (moveart.anim_index(donor_anims, art, a[4:]) if isinstance(a, str) else a)
                                for k, a in m["anims"].items()}) if "custom" in m else m for m in moves]
    try:
        mv = movelib.make(slug, moves, p["frame"], motion_table(p["body"]["from"], read), slug)
    except movelib.MoveError as e:
        raise BuildError(str(e)) from None
    notes += mv["notes"]
    native = {}   # (the motions the borrowed states' donor code plays: the frame's table must show them in this body)
    for m, (a, how) in sorted(mv.get("native_motions", {}).items()):
        bp = p["body"]["pick"].get(str(m)) if p["body"]["from"] != p["frame"] else None
        if bp is not None and how == "picked" and bp != a:
            raise BuildError("motion %d: the Looks part picks animation %d and a native move %d: pick one" % (m, bp, a))
        native[m] = bp if bp is not None else a
    from charhost import nativemoves
    for b in mv.get("borrow", []):
        e = nativemoves.TABLE[(b["from"], b["state"])]
        dlc = re.search(r"needs (.+'s DLC \(package \d+\))", T.load(b["from"])["module"].get("missing") or "")
        notes.append("%s runs %s's own code, borrowed (%s)%s" % (
            e["label"], NAMES[b["from"]], "tested in the game" if e["tested"] else "not tested in the game yet",
            "; every PC that plays this character needs %s" % dlc.group(1) if dlc else ""))
    cap = MAX_MOTIONS - len(mv["motions"])
    pl = plan(p["frame"], p["body"]["from"], read, p["body"]["pick"], cap, native)
    for name, d in mv["motions"].items():   # (a move's animation must be one the chosen body's art has)
        if d["anim"] >= len(pl["anims"]) + len(art):   # (own animations come after the body's)
            raise BuildError("moves: %s plays animation %d, %s's body has 0-%d" % (
                name, d["anim"], NAMES[p["body"]["from"]], len(pl["anims"]) - 1))
    for m in p["moves"]:   # (a custom move's animation that strikes by itself: its own attack boxes hit on top)
        c = m.get("custom") if isinstance(m, dict) else None
        if c:
            for name, a in sorted((m.get("anims") or {}).items()):
                if not isinstance(a, str) and str(a) in pl["strikes"]:
                    notes.append("%s: %s plays animation %d (%s), whose own frames carry an attack box: it strikes in "
                                 "the game on top of the move's hit boxes" % (c.get("name") or c.get("id"), name, a,
                                                                              pl["anims"][a].strip()))
    stand = [r[0] for r in pl["remaps"] if r[2] == "stand-in"]
    if stand:
        notes.append("%d of the %s frame's motions have no %s animation of their own and show a stand-in (pick one "
                     "for each in the Body part): %s" % (len(stand), NAMES[p["frame"]], NAMES[p["body"]["from"]],
                                                         ", ".join(map(str, stand[:20])) + (" ..." if len(stand) > 20
                                                                                             else "")))
    if pl["dropped"]:
        notes.append("motions %s keep the frame's animation index (a motions file holds at most %d)" % (
            ", ".join(map(str, pl["dropped"])), MAX_MOTIONS) + (" with the moves' own" if mv["motions"] else ""))
    equip = T.equipment(t) is not None
    fields = dict(p["stats"])
    named = _num(t["def"]["fields"]["name_text"]["stock"]) != 0xFFFFFFFF   # (Axe Armor's def names no text: the
    if named:                                                             # def-clone keeps it so, text_ids refuse it)
        fields.update(NAME_TEXT)
    else:
        notes.append("the %s frame's def has no name text: the character's name shows only where the Mod Loader "
                     "names it" % NAMES[p["frame"]])
    if equip:
        fields.update(equipment.def_fields(t, p["weapon"]["index"]))
    dc = {"from": {"host": p["frame"]}, "seat": seat, "fields": fields}
    if named:
        dc["text_ids"] = TEXT_IDS
    make = {deff: {"kind": "def-clone", "params": dc},
            "data/menu/": {"kind": "nathan-menu-art", "params": {"files": {"nathan_menu_art.png": port}, "seat": seat}}}
    # (the base banks: group 6 the full name, 7 the Character Select biography in lines of about 30 characters, 8 the
    #  short name the game draws in the stage and menus; the defs' "title_text" field is the biography, "bio_text"
    #  the short name. Game check 2026-12-05: a biography in group 8 showed at the screen's top left)
    texts = [[6, {"text": p["name"]}], [7, {"text": bio_lines(p["bio"] or "Built from parts: %s's moves, %s's looks." % (
                 NAMES[p["frame"]], NAMES[p["body"]["from"]]))}], [8, {"text": p["name"]}]]
    if equip:
        make.update(equipment.package_make(t, seat, p["weapon"]["index"], BUILT,
                                           {"en": [p["weapon"]["name"], p["weapon"]["description"]]}))
        for lang in equipment.LANGS:
            bank = make["data/text/textres%02d_%s.txrc" % (BUILT, lang)]["params"]
            bank["strings"] = bank["strings"] + texts
    else:
        for lang in equipment.LANGS:
            make["data/text/textres%02d_%s.txrc" % (BUILT, lang)] = {"kind": "text-bank", "params": {
                "lang": lang, "groups": TEXT_GROUPS, "strings": texts}}
    body = {"from": p["body"]["from"], "host": p["frame"], "sha256": pl["sha256"]}
    opd = hp_body_name(p["body"]["from"])
    art_files = {}
    if art:   # (the mod carries the PNGs and their spec; the recipe merges them into the player's copy of the body)
        art_files = moveart.spec_files(art)
        body["files"] = {n: "files/%s/move_art/%s" % (slug, n) for n in sorted(art_files)}
        from hodlib import hostparts as hp
        try:   # (here too, on the author's PC: the same merge refuses what the player's would, and gives its notes)
            _merged, art_notes = moveart.merge(hp.body_files(p["body"]["from"], _under(read)), opd, art_files,
                                               pl["sha256"])
        except (moveart.ArtError, hp.HostPartsError) as e:
            raise BuildError("own animations: %s" % e) from None
        notes += ["own animations: %s" % n for n in art_notes]
    place = _patch(t, "body_sprite")["placeholder"]
    make[place] = {"kind": "host-body-art", "params": body, "take": opd}
    make[place.rpartition("/")[0] + "/"] = {"kind": "host-body-art", "params": body,
                                            "take": "data/opd/player/hostbody/"}
    if p["voice"]["from"]:
        vb = {"from": p["voice"]["from"], "host": p["frame"], "seat": seat}
        for out in ("VX_CH.xsb", "VX_CH.xwb", "VXJ_CH.xsb", "VXJ_CH.xwb"):
            make["data/sound/" + out] = {"kind": "host-voice-bank", "params": vb, "take": out}
    mo = {"m%d" % m: {"action": m, "anim": a} for m, a, _how in pl["remaps"]}
    mo.update(mv["motions"])
    host = {"character": char_uuid, "host": p["frame"], "scripts": [slug] + [s["id"] for s in mv["scripts"]]}
    if mo:
        host["motions"] = "motions"
    if p["move"]:
        host["move"] = p["move"]
    if p["native_off"]:
        host["native_off"] = p["native_off"]
    if mv.get("borrow"):
        host["borrow"] = mv["borrow"]
    block = {"api": 1, "families": ["wrexxial"], "scripts": [{"id": slug, "lua": script}] + mv["scripts"],
             "characters": {slug: host}}
    files = {script: _lua(mod_id, p), port: bytes(p["portrait"] or portrait(p["name"]))}
    files.update({body["files"][n]: b for n, b in art_files.items()})
    if mo:
        block["data"] = {"motions": motions}
        files[motions] = json.dumps(mo, indent=1).encode()
    if mv["data"]:
        block.setdefault("data", {}).update(mv["data"])
    files.update(mv["files"])
    try:
        parsed = behaviourmod.parse_block(block, set(files), ["wrexxial"])
        behaviourmod.check_files(parsed, files)
    except behaviourmod.BehaviourError as e:
        raise BuildError("behaviour: %s" % e) from None
    m = {"format": "hodmod", "format_version": 1, "uuid": mod_uuid, "id": mod_id, "version": 1,
         "title": "%s (built from parts)" % p["name"],
         "summary": "A custom character built from parts: %s's moves (frame), %s's body art%s. Made with HoD Tools' "
                    "Build a character; the art and voices are copied from your own game when the mod is turned on." % (
                        NAMES[p["frame"]], NAMES[p["body"]["from"]],
                        ", %s's voice" % NAMES[p["voice"]["from"]] if p["voice"]["from"] else ", no voice"),
         "author": "HoD Tools character builder", "needs": ["packages", "behaviour", "file-overlay", "table-edit"],
         "builds": [{"name": n, "family": "wrexxial", "tested": False}
                    for n in BUILDS],
         "characters": [{"uuid": char_uuid, "name": p["name"], "seat": seat, "package": pid, "def": deff}],
         "packages": [{"id": pid, "uuid": pkg_uuid, "title": p["name"], "built_package": BUILT, "seat_names": True,
                       "make": make}],
         "behaviour": block,
         "charparts": _charparts(p)}
    if equip:
        m["overlays"] = equipment.bits_overlays(t, char_uuid, seat, read)
    return m, files, notes


def _charparts(p):
    """The checked parts as the manifest keeps them: no portrait, and the own animations without their PNG bytes (the
    mod carries those as files)."""
    out = {k: v for k, v in p.items() if k != "portrait"}
    if out["body"].get("art"):
        out["body"] = dict(out["body"], art=[{k: v for k, v in a.items() if k != "png"} for a in out["body"]["art"]])
    return out


def hp_body_name(donor):
    from hodlib import hostparts as hp
    return hp.body_path(donor).rpartition("/")[2]


def make(parts, read):
    """(.hodmod bytes, manifest, notes)."""
    from hodlib import hodmod
    m, files, notes = build(parts, read)
    try:
        return hodmod.build_patch(m, files), m, notes
    except (hodmod.PatchError, ValueError) as e:
        raise BuildError(str(e)) from None


# ------------------------------------------------------------------------------------- the Mod Loader's page
# GET  /charbuild, /charbuild.js           the page (tools/editor/static/charbuild.{html,js}; charviewer.css)
# GET  /api/charbuild/frames               {frames: frames(), characters: [{key, name, voiced}]}
# POST /api/charbuild/plan   {frame, donor, pick}   plan() (needs the game)
# POST /api/charbuild/check  {parts}                {parts: check()'s, without the portrait}
# POST /api/charbuild/custom_check {custom, anims}  one move of your own checked and compiled: {states, motions, lua, model}
# POST /api/charbuild/make   {parts, portrait: base64 PNG or null}   built and added to the Mod Loader (add(bytes, name))
_READERS = {}


def _reader(cfg):
    exe = (cfg or {}).get("exe")
    if not exe:
        raise BuildError("choose the game in Settings first")
    key = (exe, (cfg or {}).get("content_root"))
    if key not in _READERS:
        _READERS.clear()
        _READERS[key] = game_reader(exe, (cfg or {}).get("content_root"))
    return _READERS[key]


def handle_get(h, url, q):
    """True when the path is the builder's (the page and its frames list: no game files)."""
    from hodlib import charviewer
    mv = charviewer._modview()
    pages = {"/charbuild": ("charbuild.html", "text/html; charset=utf-8"),
             "/charbuild.js": ("charbuild.js", "text/javascript; charset=utf-8")}
    if url.path in pages:
        mv._page_file(h, *pages[url.path])
        return True
    if url.path == "/api/charbuild/frames":
        from hodlib import hostparts as hp
        mv._json(h, {"frames": frames(), "schema": SCHEMA,
                     "characters": [{"key": k, "name": NAMES[k], "voiced": hp.voiced(k)} for k in CHARACTERS]})
        return True
    from charhost import movelib
    return movelib.handle_get(h, url, q)


def handle_post(path, req, cfg, add):
    """The answer to a builder POST (a JSON-able dict; {"error"} for a refusal). add(bytes, file name) adds a .hodmod
    to the Mod Loader and returns what the loader answers for it."""
    import base64
    try:
        if not isinstance(req, dict) or not isinstance(req.get("pick") or {}, dict) or not isinstance(
                req.get("parts") or {}, dict):
            raise BuildError("not a builder request (parts and pick are JSON objects)")
        if path == "/api/charbuild/plan":
            return plan(str(req.get("frame")), str(req.get("donor")), _reader(cfg), req.get("pick") or {})
        if path == "/api/charbuild/custom_check":   # (the move editor: one custom move, hodlib/charmoves.py)
            from charhost import movelib
            return movelib.custom_check({k: req[k] for k in ("custom", "anims") if k in req})
        parts = dict(req.get("parts") or {})
        if path == "/api/charbuild/check":
            parts.pop("portrait", None)
            c = check(parts)
            c.pop("portrait", None)
            return {"parts": c}
        if path == "/api/charbuild/make":
            pic = req.get("portrait")
            parts["portrait"] = base64.b64decode(pic) if pic else None
            data, m, notes = make(parts, _reader(cfg))
            added = add(data, m["id"] + ".hodmod")
            c = dict(m["charparts"])
            return {"ok": True, "hodmod": added, "id": m["id"], "title": m["title"], "notes": notes, "parts": c,
                    "bytes": len(data)}
    except BuildError as e:
        return {"error": str(e)}
    except (ValueError, TypeError, AttributeError, KeyError) as e:
        return {"error": "can't build it: %s" % e}
    return {"error": "no such builder call"}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("parts")
    ap.add_argument("--exe", default=os.path.join(REPO, "recomps", "wrexxial", "game", "harmonyrecomp.exe"))
    ap.add_argument("--out", default=None, help="default work/charhost/<mod id>.hodmod")
    a = ap.parse_args(argv)
    with open(a.parts, encoding="utf-8") as f:
        parts = json.load(f)
    try:
        data, m, notes = make(parts, game_reader(a.exe))
    except BuildError as e:
        raise SystemExit("can't build it: %s" % e)
    out = a.out or os.path.join(REPO, "work", "charhost", m["id"] + ".hodmod")
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    with open(out, "wb") as f:
        f.write(data)
    for n in notes:
        print("note:", n)
    print("%s (%d bytes, sha256 %s)" % (out, len(data), hashlib.sha256(data).hexdigest()[:16]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
