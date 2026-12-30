"""Build a template: a host character made from parts of the 12 base characters (docs/research/charhost/
CHARACTER_PARTS_DESIGN.md). A parts file ("hod-charparts/1") picks one frame (the host template: the moveset, attacks,
specials and hurt, which are code in that module and can't be mixed) and takes data parts from any character: stats,
movement scales, body art with its hurt boxes (the motion ids mean the same in all 12 modules, so the frame's motions
are remapped onto the donor's animations), voices (the donor's banks with cues renamed) and a name. The output is a
.hodmod of format 2 (hodlib/hodmod2.py; docs/research/charhost/BUILDER_FORMAT2_PLAN.md) that carries recipes only
(host-body-art, host-voice-bank): nothing of the game is in it, so it can be shared, and nothing in it has a number of
its own. A parts file saved by an older version still opens: its "seat" and its weapon's "index" are ignored.

  parts = {"schema": "hod-charparts/1", "name": "Vlad", "frame": "jonathan",
           "stats": {"hp": 320, "mp": 120}, "move": {"walk_speed": 1.2, "air_jumps_max": 2},
           "body": {"from": "alucard", "pick": {"187": 12}} (or {"from": "soma", "rom": "soma-dos"}: that body drawn
           with the sprites of the player's own DS ROM, romchar.py), "voice": {"from": "alucard"} (single lines,
           own recordings, the select voice and extra lines: charvoice.py), "native_off": [],
           "weapon": {"name": "Night Whip", "description": "..."}, "portrait": <PNG bytes or None>,
           "hud_icon": [left, top, right, bottom] (the part of the portrait with the head, 0 to 1: the HUD shows it;
           needed with a portrait),
           "uuids": [mod, character, one that format 1 used] (kept so a rebuild updates the same mod; made when missing),
           "moves": [library moves {"id", ...} (movelib.py) and native moves from another character's module,
                     {"native": {"from": "simon", "state": 23}, "trigger": "up-x"} (nativemoves.py, spec v0.31)],
           "mechanics": [{"from": "shanoa", "group": "magnes"}] (whole mechanics of other characters: mechanics.py)}

  frames()                  the frames and donors the page offers (no game files needed)
  plan(frame, donor, read)  the body part's motion remaps and stand-ins from the player's modules and body art
  build(parts, read, rom)   (manifest, {zip name: bytes}, notes); rom: the DS ROM's path, for a "rom" body
  make(parts, read, rom)    .hodmod bytes

  .venv/Scripts/python.exe -I tools/charhost/charbuild.py <parts.json> [--exe <harmonyrecomp.exe>] [--rom <rom.nds>]
      [--out <file>]
"""
import argparse
import hashlib
import io
import json
import os
import re
import struct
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
MAX_MOTIONS = 512   # (the engine's kMaxCharMotions on OpenHoD, more than any host has; an older engine takes 128: behaviourmod.char_needs)
GROUPS = ((0, 75), (75, 197), (197, 268))   # (motion id groups, the base rule's: movement, attacks, the rest)
NAME_RE = re.compile(r"^[^\x00-\x1f\"\\]{1,24}\Z")
NAME_TEXT = {"name_text": 0x00060000, "title_text": 0x00070000, "bio_text": 0x00080000}   # (groups 6-8 of the
TEXT_IDS = [0x08, 0x0C, 0x10]   # shared package's text banks, its number in the top byte: sharedchars.def_file)


BODY_SHAPE = ("body: {\"from\": one of the 12, \"pick\": {motion id: animation}, \"art\": [own animations], "
              "\"art_feet\": their pivots are at the feet (true), \"rom\": a character of your own DS ROM}")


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
    from charhost import mechanics
    from hodlib import hostparts as hp
    T = _T()
    out = []
    for k in CHARACTERS:
        t = T.load(k)
        f = t["def"]["fields"]
        stats = {s: _num(f[s]["stock"]) for s in STAT_FIELDS if s in f}
        rb = {n for n, _how in mechanics.own_actions(t)}
        out.append({"key": k, "name": NAMES[k], "title": t["title"], "slots": len(t["states"]["slots"]),
                    "native_off": [{"group": g["group"], "buttons": g.get("buttons") or (["RB"] if g["group"] in rb else []),
                                    "required": bool(g.get("required")) and not g.get("free_in_openhod"),
                                    "only_openhod": bool(g.get("free_in_openhod"))} for g in t["native_off"]],
                    "move": {m: {"range": d["range"], "kind": d.get("kind"), "native": d.get("native")}
                             for m, d in t["move"].items()},
                    "stats": stats, "voiced": hp.voiced(k),
                    "plays_voices": hp.cue_prefix(t) != (None, None, None),
                    "equipment": T.equipment(t) is not None, "record": record_stock(t),
                    "weapon_text": bool(T.equipment(t)) and T.equipment(t)["weapon"].get("text") is not None,
                    "mechanics": mechanics.catalog(k)})
    return out


def _num(v):
    return int(v, 0) if isinstance(v, str) else v


# ---------------------------------------------------------------------------------------------- the player's files

def game_reader(exe, content=None):
    """read("data/..." or "dlc:NN/data/...") -> bytes or None over the player's game and installed official DLC."""
    from hodlib import gamepaths, hodmod
    gd = hodmod.exe_game_data(exe)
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


def anim_seconds(name, read):
    """{animation index: how long it lasts in seconds} of a base character's body art (its keys' 1/60 s ticks, at least
    one each: as the motions file's player plays them)."""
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
        return {i: sum(max(1, d) for _f, d in a.keys) / 60.0 for i, a in enumerate(sprites.Opd(tmp).anims)}
    finally:
        os.unlink(tmp)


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


def plan(frame, donor, read, pick=None, cap=MAX_MOTIONS, native=None, fog=None):
    """The body part: {"remaps": [[motion id, donor anim, how]], "anims": [donor animation names], "sha256", "dropped":
    [motion ids left as the frame's]}; how is "same" (the donor's own animation for that id), "stand-in" (closest id)
    or "picked" (pick: {motion id: anim}). Same frame and donor: no remaps. cap: the most remaps kept (MAX_MOTIONS less
    the move library's named motions, which share the motions file). native: {motion id: animation} the native moves'
    donor code plays (movelib.make's native_motions): rows "native" (kept first; on the frame's own art only those that
    differ from its own). fog: the index of an animation the build adds to the body, for a native motion."""
    ftab = motion_table(frame, read)
    sha, anims, strikes = body_info(donor, read)
    out = {"remaps": [], "anims": anims, "sha256": sha, "dropped": [], "frame_motions": len(ftab),
           "strikes": {str(i): n for i, n in sorted(strikes.items())}}
    native = {int(k): int(v) for k, v in (native or {}).items()}
    if donor == frame:
        rows = [[m, a, "native"] for m, a in sorted(native.items()) if ftab.get(m) != a]
        for m, a, _how in rows:
            if not 0 <= a <= 254 or a >= len(anims) and a != fog:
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
    for m, a, how in rows:
        if not 0 <= a <= 254 or a >= len(anims) and (a != fog or how != "native"):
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
    known = {"schema", "name", "seat", "frame", "stats", "move", "body", "voice", "native_off", "weapon", "portrait", "hud_icon",
             "uuids", "bio", "moves", "slots", "equips", "record",
             "abilities", "costumes", "mechanics", "looks"}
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
    out = {"schema": SCHEMA, "name": name.strip(), "frame": frame,   # ("seat": format 1's, ignored)
           "bio": _plain(str(parts.get("bio") or ""), True)[:200]}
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
    if not isinstance(body, dict) or set(body) - {"from", "pick", "art", "art_feet", "rom"}:
        raise BuildError(BODY_SHAPE)
    rom = body.get("rom")   # (the body drawn from the player's own DS ROM: on the HoD body of the same character)
    if rom is not None:
        from charhost import romchar
        if not isinstance(rom, str) or rom not in romchar.CHARACTERS:
            raise BuildError("body.rom: one of %s" % ", ".join(sorted(romchar.CHARACTERS)))
        twin = romchar.CHARACTERS[rom]["twin"]
        if body.get("from", twin) != twin:
            raise BuildError("body.rom: %s goes on %s's body (\"from\": \"%s\")" % (rom, NAMES[twin], twin))
        body = dict(body, **{"from": twin})
    if body.get("from", frame) not in CHARACTERS:
        raise BuildError(BODY_SHAPE)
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
    # (the own animations' pivots stand on the floor on every frame. Without the mark they are at the character's position, in
    # the body on some frames: a file from before it, whose author may have moved the pivots, builds as it did)
    if not isinstance(body.get("art_feet", False), bool):
        raise BuildError("body.art_feet: true or false")
    if art and body.get("art_feet"):
        out["body"]["art_feet"] = True
    if rom is not None:
        out["body"]["rom"] = rom
    from charhost import charvoice
    try:
        out["voice"] = charvoice.check(parts.get("voice"), frame, CHARACTERS)
    except charvoice.VoiceError as e:
        raise BuildError(str(e)) from None
    no = parts.get("native_off") or []
    groups = [g["group"] for g in t["native_off"]]
    if not isinstance(no, list) or any(g not in groups for g in no) or len(set(no)) != len(no):
        raise BuildError("native_off: the %s frame's groups, each once (%s)" % (frame, ", ".join(groups)))
    out["native_off"] = list(no)
    w = parts.get("weapon") or {}
    if not isinstance(w, dict) or set(w) - {"index", "name", "description"}:   # ("index": format 1's, ignored)
        raise BuildError("weapon: {\"name\", \"description\"}")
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
    wname = w.get("name") or "%s's Weapon" % out["name"]
    wdesc = w.get("description") or "The weapon of %s." % out["name"]
    if not isinstance(wname, str) or not isinstance(wdesc, str) or len(wname) > 40 or len(wdesc) > 120:
        raise BuildError("weapon.name up to 40 characters, weapon.description up to 120")
    out["weapon"] = {"name": _plain(wname), "description": _plain(wdesc, True)}
    sl = parts.get("slots")   # (the slot layout: skill sets and extra slot groups, hodlib/charlayout.py; the stock
    # layout when left out)
    from hodlib import charlayout
    if sl is not None:
        if not isinstance(sl, dict) or set(sl) - {"sets", "groups"}:
            raise BuildError("slots: {\"sets\": 1-%d, \"groups\": [extra slot groups]}" % charlayout.MAX_SETS)
        try:
            got = charlayout.parse([dict(sl, character=uu[1])], [uu[1]], "slots") \
                if sl.get("sets", 1) != 1 or sl.get("groups") else []
        except charlayout.LayoutError as e:
            raise BuildError(str(e).replace("slots[0]", "slots")) from None
        sl = {"sets": got[0]["sets"], "groups": got[0]["groups"]} if got else None
    out["slots"] = sl
    out["equips"] = _check_equips(parts.get("equips"))
    out["record"] = _check_record(parts.get("record"), t)
    out["abilities"] = _check_abilities(parts.get("abilities"))
    try:   # (its own costume colours: {"0"-"7": {"1"-"15": "rrggbb"}}, the colours that differ from the body's)
        out["costumes"] = hp.check_costumes(parts.get("costumes"))
    except hp.HostPartsError as e:
        raise BuildError(str(e)) from None
    lk = _check_looks(parts.get("looks"), uu)   # (no "looks" key without one: the saved parts stay as they were)
    if lk:
        out["looks"] = lk
    p = parts.get("portrait")
    if p is not None and (not isinstance(p, (bytes, bytearray)) or p[:8] != b"\x89PNG\r\n\x1a\n" or len(p) > 4 << 20):
        raise BuildError("portrait: a PNG up to 4 MB")
    out["portrait"] = p
    out["hud_icon"] = _check_hud_icon(parts.get("hud_icon"), p)
    from charhost import movelib   # (the scripted moves: CHARACTER_PARTS_LATER_STEPS.md section 3)
    try:
        out["moves"] = movelib.check(parts.get("moves"), frame)
    except movelib.MoveError as e:
        raise BuildError(str(e)) from None
    from charhost import mechanics
    out["native_off"] += [g for g in mechanics.off_for_mech(parts.get("mechanics"), t) if g not in out["native_off"]]
    try:   # (no "mechanics" key without one: the saved parts stay as they were)
        mech = mechanics.check(parts.get("mechanics"), frame, out["native_off"], out["moves"], out["record"])
    except mechanics.MechError as e:
        raise BuildError(str(e)) from None
    if mech:
        out["mechanics"] = mech
    own = {a["name"] for a in out["body"].get("art", [])}
    for m in out["moves"]:   # (a custom move's "art:<name>" must name one of the character's own animations)
        for name, a in sorted(((m.get("anims") or {}) if isinstance(m, dict) and "custom" in m else {}).items()):
            if isinstance(a, str) and a[4:] not in own:
                raise BuildError("%s: %s plays the own animation %s, which the Own animations list lacks" % (
                    m["custom"].get("name") or m["custom"].get("id"), name, a[4:]))
    try:   # (a custom move's "own:<NAME>" cue must name one of the voice part's extra lines)
        charvoice.check_moves(out["voice"], out["moves"])
    except charvoice.VoiceError as e:
        raise BuildError(str(e)) from None
    return out


LOOK_PART_KEYS = ("uuid", "name", "base", "colors", "frames", "mosaic")
LOOK_SHAPE = ("looks: [{\"uuid\", \"name\", \"base\": 0-7, \"colors\": {colour 1-15: \"rrggbb\"}, \"frames\": "
              "{\"0012.png\": base64 PNG}, \"mosaic\": 2-8}]")


def _check_looks(v, uuids):
    """The Costumes section's extra colours and alternate sprites (T-charmods-builder-looks; docs/research/OPENHOD_LOOKS.md):
    [{"uuid", "name", "base", "colors"?, "frames"? {file name: base64 PNG}, "mosaic"?}], each a look of this character in the
    game's colour picker. A look without a uuid gets one (kept so a rebuild keeps the player's pick)."""
    if v is None:
        return []
    if not isinstance(v, list):
        raise BuildError(LOOK_SHAPE)
    import base64
    from hodlib import hostparts as hp, looks
    out, seen = [], set(uuids)
    for n, k in enumerate(v):
        w = "looks[%d]" % n
        if not isinstance(k, dict) or set(k) - set(LOOK_PART_KEYS):
            raise BuildError("%s: %s" % (w, LOOK_SHAPE))
        u = k.get("uuid") or str(_uuid.uuid4())
        try:
            u = str(_uuid.UUID(u)) if isinstance(u, str) else None
        except ValueError:
            u = None
        if u is None:
            raise BuildError("%s.uuid: a UUID" % w)
        if u in seen:
            raise BuildError("%s.uuid: used twice (each look has its own)" % w)
        seen.add(u)
        name = k.get("name")
        if not isinstance(name, str) or not NAME_RE.match(name.strip()):
            raise BuildError("%s.name: 1 to 24 characters" % w)
        base = k.get("base", 0)
        if not isinstance(base, int) or isinstance(base, bool) or not 0 <= base <= 7:
            raise BuildError("%s.base: the game's colour 0 to 7 that stands in for it" % w)
        e = {"uuid": u, "name": name.strip(), "base": base}
        try:
            cols = hp.check_costumes({"0": k["colors"]} if k.get("colors") is not None else None)
        except hp.HostPartsError as x:
            raise BuildError("%s.colors: %s" % (w, str(x).replace("costumes.0.", "colour ").replace("costumes", "colors")))
        if cols:
            e["colors"] = cols["0"]
        fr = k["frames"] if k.get("frames") is not None else {}
        if not isinstance(fr, dict):
            raise BuildError("%s.frames: {\"0012.png\": a PNG as base64 text}" % w)
        try:
            looks.check_frames(fr)
        except looks.LookError as x:
            raise BuildError("%s.frames: %s" % (w, x)) from None
        for f, b64 in sorted(fr.items()):
            try:
                raw = base64.b64decode(b64 if isinstance(b64, str) else "", validate=True)
            except ValueError:
                raw = b""
            if raw[:8] != b"\x89PNG\r\n\x1a\n" or len(raw) > 4 << 20:
                raise BuildError("%s.frames: %s is not a PNG (up to 4 MB) as base64 text" % (w, f))
            try:
                looks._picture(raw, f)
            except looks.LookError as x:
                raise BuildError("%s.frames: %s" % (w, x)) from None
        if fr:
            e["frames"] = {f: fr[f] for f in sorted(fr)}
        mo = k.get("mosaic")
        if mo is not None:
            if not isinstance(mo, int) or isinstance(mo, bool) or not 2 <= mo <= 8:
                raise BuildError("%s.mosaic: 2 to 8 (the pixel size)" % w)
            e["mosaic"] = mo
        if not (cols or fr or mo):
            raise BuildError("%s (%s): give it colours, pictures or a mosaic" % (w, e["name"]))
        out.append(e)
    return out


def looks_entries(p, slug):
    """(the manifest's "looks", {zip name: bytes} of their pictures) of the checked parts: each look is a look of the
    character itself (its id in the mod), its pictures in files/<slug>/looks/<uuid>/."""
    import base64
    out, files = [], {}
    for k in p.get("looks") or ():
        e = {"uuid": k["uuid"], "character": slug, "name": k["name"], "base": k["base"]}
        if k.get("colors"):
            e["colors"] = dict(k["colors"])
        if k.get("frames"):
            e["frames"] = "files/%s/looks/%s/" % (slug, k["uuid"])
            files.update({e["frames"] + f: base64.b64decode(b) for f, b in k["frames"].items()})
        if k.get("mosaic"):
            e["filter"] = {"mosaic": k["mosaic"]}
        out.append(e)
    return out, files


def _make_looks(m, files, body, notes):
    """Each look made here once from the character's body as it is built (body: looks.Body; None: not checked), so what the
    player's start would leave out is refused on the author's PC."""
    import struct
    from hodlib import hodmod2, looks
    from hodlib.scratch import csrcol, opdfile
    if body is None or not m.get("looks"):
        return
    try:
        mod = hodmod2.parse(m, set(files))
    except hodmod2.Mod2Error as e:
        raise BuildError(str(e)) from None
    for k in mod.looks:
        try:
            made = looks.make(k, body, files)
        except (looks.LookError, opdfile.OpdError, csrcol.ArtError, struct.error, IndexError) as e:
            raise BuildError("look %s: %s" % (k.name.get("en"), e)) from None
        notes += ["look %s: %s" % (k.name.get("en"), n) for n in made.notes]


EQUIP_KINDS = ("weapon", "armor", "subweapon", "soul", "darkmagic", "spell", "glyph", "spirit", "beast", "martial",
               "consumable")   # (the kinds the equipment rule decides: types 3-13; 0-2 and 14 are allowed for everyone)


def official_item(n):
    """The kind of an official item's global id (the kind's base + its index, base game and official DLC: itemslots'
    official counts), or None."""
    from hodlib import itemslots
    if isinstance(n, int) and not isinstance(n, bool):
        for k in itemslots.KINDS.values():
            if k.base <= n < k.base + k.official:
                return k.name
    return None


def item_list():
    """[{id, kind, name}] of the game's own items of kinds 3-14 (weapon ... special), by global id (the kind's base +
    its index, as official_item and the def record use): the base game's and the installed official DLC's
    (hodlib/items.catalog). For the Builder's item pickers."""
    from hodlib import itemslots, items
    by_type = {k.type: k for k in itemslots.KINDS.values()}
    out = []
    for it in items.catalog():
        k = by_type.get(it["type"])
        if k is not None and it["index"] < k.official:
            out.append({"id": k.base + it["index"], "kind": k.name, "name": it["name"]})
    return out


def mod_item_list(patches):
    """[{uuid, kind, name, mod: {uuid, name}, slot (its declared one, if any)}] of the items other mods add, for the
    Builder's pickers. patches: every readable mod in the Mod Loader (hodmod.Patch), of both formats: a character can name
    either's items."""
    from hodlib import levelrefs
    out, seen = [], set()
    for p in patches:
        mod = p.m.get("mod2")
        items = [(i.uuid, i.kind, i.name.get("en"), i.slot) for i in mod.items] if mod else [
            (i.get("uuid"), i["kind"], levelrefs._item_name(i), i.get("slot")) for i in p.m.get("item_slots") or []]
        for u, kind, name, slot in items:
            if not u or u in seen:
                continue
            seen.add(u)
            e = {"uuid": u, "kind": kind, "name": " ".join(str(name or "").split())[:60] or u[:8],
                 "mod": {"uuid": p.uuid, "name": str(p.m.get("title") or p.id)[:80]}}
            if slot:
                e["slot"] = slot
            out.append(e)
    return sorted(out, key=lambda e: (e["mod"]["name"], e["name"], e["uuid"]))


MOD_ITEM_KEYS = {"item", "kind", "tested", "name", "slot", "mod"}
MOD_ITEM_SLOTS = {"skill": (8, 9, 10, 11), "special": (12,), "enchant": (13,)}   # (an item's declared slot)


def _mod_item(x, what):
    """Another mod's item in the record, checked and normalised: {"item": its UUID, "kind", "name", "mod": {"uuid",
    "name"}, "slot": its declared slot (left out: none)}, mod_item_list's values. Only the UUID says which item it is: its
    number is given at each start ("tested", the one a project of format 1 kept, is ignored)."""
    from hodlib import identity, itemslots
    bad = "%s: another mod's item is {\"item\": uuid, \"kind\", \"name\", \"mod\": {\"uuid\", \"name\"}}" % what
    m = x.get("mod")
    if set(x) - MOD_ITEM_KEYS or not isinstance(m, dict) or set(m) - {"uuid", "name"}:
        raise BuildError(bad)
    try:
        u, mu = identity.parse(x.get("item"), what), identity.parse(m.get("uuid"), what + " mod")
    except identity.IdentityError as e:
        raise BuildError(str(e)) from None
    kind = x.get("kind")
    if not isinstance(kind, str) or kind not in itemslots.KINDS:
        raise BuildError("%s: \"kind\" is one of %s" % (what, ", ".join(itemslots.KINDS)))
    names = [x.get("name", ""), m.get("name", "")]
    if any(not isinstance(s, str) or len(s) > 80 for s in names):
        raise BuildError("%s: names of up to 80 characters" % what)
    out = {"item": u, "kind": kind, "name": names[0] or identity.short(u),
           "mod": {"uuid": mu, "name": names[1]}}
    if x.get("slot") is not None:
        if x["slot"] not in itemslots.SLOT_VALUES or kind not in itemslots.SLOT_KINDS:
            raise BuildError("%s: \"slot\" is %s, for skills" % (what, ", ".join(itemslots.SLOT_VALUES)))
        out["slot"] = x["slot"]
    return out


def mod_items(rec):
    """The other mods' items in a checked record, each once."""
    out = {}
    for x in list(((rec or {}).get("start") or {}).values()) + (((rec or {}).get("growth") or {}).get("items") or []):
        if isinstance(x, dict):
            out.setdefault(x["item"], x)
    return list(out.values())


# The def record's equipment defaults, slot mask and growth list (docs/research/charhost/DEF_RECORD_FIELDS.md;
# T-charmods-record-fields). Slot n's default is the u32 at 0x30 + 4n; slots 0-1 (hands) belong to the Weapon part.
SLOT_AT = 0x30
SLOT_KINDS = {2: ("armor",), 3: ("armor",), 4: ("armor",), 5: ("armor",), 6: ("armor",), 7: ("armor",),
              8: ("subweapon", "darkmagic", "spell", "spirit", "soul", "glyph", "beast"),
              12: ("soul", "glyph", "beast", "martial"), 13: ("soul",), 14: ("consumable",)}
for _n in (9, 10, 11):
    SLOT_KINDS[_n] = SLOT_KINDS[8]
SLOT_NAMES = {2: "armour (head)", 3: "armour (body)", 4: "armour (arms)", 5: "armour (feet)", 6: "accessory 1",
              7: "accessory 2", 8: "skill 1", 9: "skill 2", 10: "skill 3", 11: "skill 4", 12: "special", 13: "soul",
              14: "item"}
GROWTH = {"none": 0, "owned": 1, "mastery": 2}
GROWTH_KINDS = ("subweapon", "glyph", "spirit", "beast")   # (the kinds with mastery, index < 50: mode 2)


def _slot_ok(n, item):
    """None when the item (an official one's id, or another mod's: _mod_item) may be slot n's default, else why not (the
    game's slot categories, 823C96C8: glyph 4 / beast 3 / martial 2 and 10 only in the special slot 12, the other glyphs
    and beasts only in the skill slots; armour parts and soul types are the rows' own and not checked here). A mod's item
    goes by the slot it declares, else by its kind: its number is never one of those special ones."""
    from hodlib import itemslots
    if isinstance(item, dict):
        k, own = item["kind"], item.get("slot")
        if own:
            if n in MOD_ITEM_SLOTS[own]:
                return None
            return "slot %d (%s): %s goes in the %s slot" % (n, SLOT_NAMES[n], item["name"], own)
        if k in SLOT_KINDS[n] and (n != 12 or k == "soul"):
            return None
        return "slot %d (%s) takes %s, and %s is a %s with no slot of its own named" % (
            n, SLOT_NAMES[n], ", ".join(SLOT_KINDS[n]), item["name"], k)
    k = official_item(item)
    if k not in SLOT_KINDS[n]:
        return "slot %d (%s) takes %s" % (n, SLOT_NAMES[n], ", ".join(SLOT_KINDS[n]))
    i = item - itemslots.KINDS[k].base
    special = (k == "glyph" and i == 4) or (k == "beast" and i == 3) or (k == "martial" and i in (2, 10))
    if k in ("glyph", "beast", "martial") and special != (n == 12):
        return "slot %d (%s): that %s goes in the %s slot" % (n, SLOT_NAMES[n], k, "special" if special else "skill")
    return None


def record_room(t):
    """How many growth items the frame's def record holds: its collection_N fields (the room up to the record's end)."""
    return sum(1 for k in t["def"]["fields"] if re.fullmatch(r"collection_\d+", k))


def record_stock(t):
    """The frame's own record values the Builder shows: {"fixed": [slots with a clear mask bit], "start": {slot: id}
    (the named slot fields; others unknown offline), "growth": {"by", "items"}}."""
    f = t["def"]["fields"]
    mask = _num(f["permission_bits"]["stock"]) if "permission_bits" in f else 0x7FFF
    by_off = {_num(d["offset"]): d for d in f.values()}
    start = {}
    for n in range(15):
        d = by_off.get(SLOT_AT + 4 * n)
        if d is not None and d["type"] == "u32":
            start[n] = _num(d["stock"])
    mode = _num(f["collection_mode"]["stock"]) if "collection_mode" in f else 0
    cnt = _num(f["collection_count"]["stock"]) if "collection_count" in f else 0
    items = [_num(f["collection_%d" % i]["stock"]) for i in range(cnt) if "collection_%d" % i in f]
    return {"fixed": [n for n in range(15) if not mask >> n & 1], "start": start,
            "growth": {"by": {v: k for k, v in GROWTH.items()}.get(mode, "none"), "items": items},
            "room": record_room(t)}


def _check_record(v, t):
    """The parts' "record" (def record fields): None, or {"start": {slot 2-14: an official item's id,
    another mod's item (_mod_item) or 0 (empty)}, "fixed": [slots 0-14 the player can't change: the mask's clear bits] (left out: the frame's mask),
    "growth": {"by": "none" | "owned" | "mastery", "items": [items, the same two forms]} (left out: the frame's)},
    normalised."""
    if v is None:
        return None
    if not isinstance(v, dict) or set(v) - {"start", "fixed", "growth"}:
        raise BuildError("record: {\"start\": {slot: item}, \"fixed\": [slots], \"growth\": {\"by\", \"items\"}}")
    out = {}
    st = v.get("start")
    if st is not None:
        if not isinstance(st, dict):
            raise BuildError("record.start: {slot 2-14: item id}")
        out["start"] = {}
        for k, item in st.items():
            n = int(k) if isinstance(k, str) and re.fullmatch(r"\d{1,2}", k) else k
            if not isinstance(n, int) or isinstance(n, bool) or n not in SLOT_KINDS:
                raise BuildError("record.start: slots 2-14 (0 and 1, the hands, are the Weapon part's): %r" % (k,))
            if isinstance(item, dict):
                item = _mod_item(item, "record.start.%d" % n)
            elif isinstance(item, bool) or not isinstance(item, int):
                raise BuildError("record.start.%d: an official item's id, another mod's item, or 0 for empty" % n)
            if item:
                why = _slot_ok(n, item)
                if why:
                    raise BuildError("record.start: %s%s" % (why, "" if isinstance(item, dict) else ", not %r" % (item,)))
            out["start"][str(n)] = item
    fx = v.get("fixed")
    if fx is not None:
        if not isinstance(fx, list) or any(isinstance(n, bool) or not isinstance(n, int) or not 0 <= n <= 14
                                           for n in fx):
            raise BuildError("record.fixed: a list of slots 0-14")
        out["fixed"] = sorted(set(fx))
    g = v.get("growth")
    if g is not None:
        room = record_room(t)
        if not isinstance(g, dict) or set(g) - {"by", "items"} or \
                not isinstance(g.get("by", "none"), str) or g.get("by", "none") not in GROWTH:
            raise BuildError("record.growth: {\"by\": none | owned | mastery, \"items\": [item ids]}")
        items = g.get("items") or []
        if not isinstance(items, list) or len(items) > room:
            raise BuildError("record.growth.items: at most %d (the %s frame's record holds %d)" % (
                room, t["template"], room))
        items = [_mod_item(x, "record.growth.items") if isinstance(x, dict) else x for x in items]
        for x in items:
            mod = isinstance(x, dict)
            k = x["kind"] if mod else official_item(x)
            if k is None:
                raise BuildError("record.growth.items: %r is neither an official item's id nor another mod's item" % (x,))
            if g.get("by") == "mastery" and (k not in GROWTH_KINDS or not mod and x - _kind_base(k) >= 50):
                raise BuildError("record.growth.items: growth by mastery counts %s (official ones: index below 50), "
                                 "not %s" % (", ".join(GROWTH_KINDS), x["name"] if mod else x))
        out["growth"] = {"by": g.get("by", "none"), "items": list(items)}
    return out


def _kind_base(k):
    from hodlib import itemslots
    return itemslots.KINDS[k].base


def item_name(x):
    """An item of the checked parts as a format 2 mod names it: an official item's id -> "game:<kind>/<name>", another
    mod's item -> {"uuid", "name"}, or the UUID alone (the parts' "equips")."""
    from hodlib import gamenames, identity
    if isinstance(x, int):
        return gamenames.by_uuid(identity.official("item", x)).ref
    return {"uuid": x["item"], "name": x["name"]} if isinstance(x, dict) else x


def record_keys(rec, t):
    """(the character's "start", {"fixed_slots", "growth"}, [notes]) that say the parts' record in format 2. What the
    frame's def has no field for (Axe Armor's) is left out."""
    from hodlib import hodmod2
    f, rec, out, notes = t["def"]["fields"], rec or {}, {}, []
    start = {hodmod2.SLOTS[int(n)]: item_name(x) if x else None for n, x in sorted(
        rec.get("start", {}).items(), key=lambda kv: int(kv[0]))}
    if "fixed" in rec and "permission_bits" in f:
        out["fixed_slots"] = [hodmod2.SLOTS[n] for n in rec["fixed"]]
    g = rec.get("growth")
    if g is not None and "collection_mode" in f:
        items, seen = [], set()
        for x in g["items"]:   # (an older project may list one twice, which format 2 refuses)
            k = x["item"] if isinstance(x, dict) else x
            if k not in seen:
                items.append(item_name(x))
            seen.add(k)
        if len(items) < len(g["items"]):
            notes.append("the growth list names %d items more than once: each counts once" % (len(g["items"]) - len(items)))
        out["growth"] = {"by": g["by"], "items": items}
    return start, out, notes


def _check_equips(v):
    """The parts' "equips" (OPENHOD_UUID_CONTENT §4a.7): None (equips like the frame), or {"like": bool
    (its frame's official character's equipment, default true), "kinds": [item kinds whose every item it may equip],
    "items": [an official item's global id, or another mod's item UUID]}, normalised (kinds and items sorted, unique)."""
    if v is None:
        return None
    from hodlib import charseats, identity
    if not isinstance(v, dict) or set(v) - {"like", "kinds", "items"}:
        raise BuildError("equips: {\"like\": true|false, \"kinds\": [item kinds], \"items\": [item ids or UUIDs]}")
    like = v.get("like", True)
    if not isinstance(like, bool):
        raise BuildError("equips.like: true (what the frame's character equips) or false")
    kinds = v.get("kinds") or []
    if not isinstance(kinds, list) or any(k not in EQUIP_KINDS for k in kinds):
        raise BuildError("equips.kinds: a list of %s" % ", ".join(EQUIP_KINDS))
    items = v.get("items") or []
    if not isinstance(items, list) or len(items) > charseats.MAX_EQUIPS_ITEMS:
        raise BuildError("equips.items: a list of at most %d items" % charseats.MAX_EQUIPS_ITEMS)
    nums, uus = set(), set()
    for x in items:
        if isinstance(x, str):
            try:
                uus.add(identity.parse(x, "equips.items"))
            except identity.IdentityError as e:
                raise BuildError(str(e)) from None
        elif official_item(x) is None:
            raise BuildError("equips.items: %r is neither an official item's id nor an item UUID" % (x,))
        else:
            nums.add(x)
    return {"like": like, "kinds": sorted(set(kinds)), "items": sorted(nums) + sorted(uus)}


# The character's move settings beyond the template's "move" (T-charmods-builder-moves): hod.modifier calls its script
# makes when the character spawns (BEHAVIOUR_API_SPEC "Equipment moves 1-3", "Equipment abilities"; they work on host
# characters). {field: (lowest, highest, the frame's own / no change)}; "kick" is true / false / left out (the frame's).
ABILITIES = {"kick_speed": (25, 400, 100), "backdash": (25, 400, 100), "air_backdash": (0, 3, 0),
             "slide": (0, 100, 0), "run": (0, 100, 0)}


def _check_abilities(v):
    """The parts' "abilities", normalised: {field: value} without the values that change nothing, or None."""
    if v is None:
        return None
    if not isinstance(v, dict) or set(v) - set(ABILITIES) - {"kick"}:
        raise BuildError("abilities: {%s}" % ", ".join(["kick"] + list(ABILITIES)))
    out = {}
    if v.get("kick") is not None:
        if not isinstance(v["kick"], bool):
            raise BuildError("abilities.kick: true (may dive kick), false (may not) or left out (the frame's own)")
        out["kick"] = v["kick"]
    for k, (lo, hi, own) in ABILITIES.items():
        x = v.get(k)
        if x is None:
            continue
        if isinstance(x, bool) or not isinstance(x, (int, float)) or not lo <= x <= hi or x != int(x):
            raise BuildError("abilities.%s: a whole number, %d to %d" % (k, lo, hi))
        if int(x) != own:
            out[k] = int(x)
    return out or None


def _abilities_lua(ab, slug):
    """The script lines that give the character (its local name: slug) its move settings, or "" for none."""
    if not ab:
        return ""
    out = []
    if "kick" in ab:
        out.append('stat = "can_kick", ' + ("at_least = 1" if ab["kick"] else "at_most = 0"))
    for k, stat in (("kick_speed", "kick"), ("backdash", "backdash")):
        if k in ab:
            out.append('stat = "%s", scale = %g' % (stat, ab[k] / 100))
    for k, stat in (("air_backdash", "air_backdash"), ("slide", "ability.slick_boots"),
                    ("run", "ability.winged_boots")):
        if k in ab:
            out.append('stat = "%s", add = %d' % (stat, ab[k]))
    return ("-- its move settings (Build a character, Movement): each copy of the player gets them when it is made\n"
            "hod.on(\"character_spawn\", function(p)\n" +
            "".join("  hod.modifier{player = p, %s}\n" % x for x in out) + "end, {filter = {character = \"%s\"}})\n" % slug)


def _romchar(fn, *a, **kw):
    """fn(...) with romchar's and romart's refusals as BuildErrors."""
    from charhost import romchar
    from hodlib import romart
    try:
        return fn(*a, **kw)
    except (romchar.RomCharError, romart.RomArtError) as e:
        raise BuildError(str(e)) from None
    except (OSError, struct.error, IndexError, KeyError) as e:
        raise BuildError("that ROM can't be read (%s: %s)" % (type(e).__name__, e)) from None


def rom_body(path, char, read):
    """({file name: bytes} of the body drawn from the ROM at path, its .opd's name): what the page shows of it."""
    from charhost import romchar
    from hodlib import romart

    def made():
        rom = romchar.open_rom(path, char)
        params, _files, opd = romchar.builder_body(rom, char, read, "data/opd/player/chost/", "view")
        return romart.run(romart.parse(params), rom.files, _under(read)), opd
    st = os.stat(path) if path and os.path.isfile(path) else None
    if st is None:
        raise BuildError("choose your %s ROM first" % _rom_title(char))
    key = (os.path.abspath(path), st.st_mtime, st.st_size, char, id(read))
    if key not in _ROM_BODIES:
        _ROM_BODIES.clear()   # (one at a time: a few MB each)
        _ROM_BODIES[key] = (_romchar(made), read)   # (read is kept with it, so its id stays its own)
    return _ROM_BODIES[key][0]


_ROM_BODIES = {}


def _rom_title(char):
    from charhost import romchar
    c = romchar.CHARACTERS.get(char)
    return romchar.GAMES[c["game"]].replace("Castlevania: ", "") if c else "DS Castlevania"


def linked_roms():
    """{game's name: path} of the player's linked DS ROMs that hold characters (Settings > Your games)."""
    from charhost import romchar
    from hodlib import artbrowse, gamelibrary, romart
    out = {}
    try:
        lib = gamelibrary.of(artbrowse._CONF["data"])
        for code in romart.ROMS:   # (the USA ones first, as the table has them)
            name = romchar.GAMES.get(code[:3], "").replace("Castlevania: ", "")   # (as _rom_title)
            if name and name not in out:
                p = lib.path_for(code, "nds-rom", collections=False)
                if p:
                    out[name] = p
    except (gamelibrary.LibraryError, OSError):
        pass
    return out


def rom_bodies():
    """[{id, name, game, twin}] of the bodies a DS ROM can give (no ROM needed)."""
    from charhost import romchar
    return [{"id": k, "name": c["name"], "game": _rom_title(k), "twin": c["twin"]}
            for k, c in romchar.CHARACTERS.items()]


def rom_view(path, char, read):
    """The body drawn from the ROM as the page's preview takes one: {"d": {"frames", "anims"}, "sheet": base64 PNG}
    (charviewer's sheet data)."""
    import base64
    import shutil
    import tempfile
    from hodlib import charviewer, sprites
    files, opd = rom_body(path, char, read)
    d = tempfile.mkdtemp(prefix="hodrombody-")
    try:
        for n, b in files.items():
            with open(os.path.join(d, n), "wb") as f:
                f.write(b)
        sp = sprites.Sprite(os.path.join(d, opd))
        data, png = charviewer.art_model(sp)
    finally:
        shutil.rmtree(d, ignore_errors=True)
    return {"d": data, "sheet": base64.b64encode(png).decode()}


def costume_view(donor, read, rom=None):
    """What the Builder's Costumes section draws of a body: {"rows": its 8 costume rows [["rrggbb" x 16] x 8], "w", "h",
    "px": base64 of the stand frame's pixels, one byte each (0 clear, 1-15 a colour of the costume's row, 16 up: 16 + an
    index into "fixed"), "fixed": ["rrggbb"] the frame's colours from other rows, the same in every costume here}. rom: (path, character),
    the body drawn from that ROM."""
    import base64
    import numpy as np
    from hodlib import hostparts as hp
    from hodlib.scratch import csrcol, opdfile
    if donor not in CHARACTERS:
        raise BuildError("body: one of %s" % ", ".join(CHARACTERS))
    try:
        if rom:
            files, opd = rom_body(rom[0], rom[1], read)
        else:
            files, opd = hp.body_files(donor, _under(read)), hp.body_path(donor).rpartition("/")[2]
        rows = hp.costume_rows(files, opd)
        o, _name, col = hp._body_palette(files, opd)
        low = {n.lower(): b for n, b in files.items()}
        fr = o.frames[o.anims[0].keys[0].frame]
        x0, y0 = min(p.x for p in fr.parts), min(p.y for p in fr.parts)
        w, h = max(p.x + p.w for p in fr.parts) - x0, max(p.y + p.h for p in fr.parts) - y0
        px, fixed = np.zeros((h, w), np.uint8), []
        for pt in fr.parts:   # (back to front, as hodlib/sprites.Sprite.render)
            n = o.pages[pt.page][0].lower()
            page, _head = csrcol.read_csr(low[n if n.endswith(".csr") else n + ".csr"])
            idx = page[pt.v:pt.v + pt.h, pt.u:pt.u + pt.w]
            idx = idx[:, ::-1] if pt.flip & 2 else idx
            idx = idx[::-1, :] if pt.flip & 1 else idx
            if pt.pal:
                own = csrcol.rows_rgb(col, [pt.pal])[pt.pal]
                tab = [0]
                for c in own[1:]:
                    c = "%02x%02x%02x" % c[:3]
                    if c not in fixed and len(fixed) < 239:
                        fixed.append(c)
                    tab.append(16 + fixed.index(c) if c in fixed else 0)
                idx = np.asarray(tab, np.uint8)[idx]
            dst = px[pt.y - y0:pt.y - y0 + idx.shape[0], pt.x - x0:pt.x - x0 + idx.shape[1]]
            dst[idx > 0] = idx[idx > 0]
    except (hp.HostPartsError, csrcol.ArtError, KeyError, IndexError, ValueError) as e:
        raise BuildError("%s's body can't be drawn: %s" % (NAMES[donor], e)) from None
    return {"rows": rows, "w": w, "h": h, "px": base64.b64encode(px.tobytes()).decode(), "fixed": fixed}


def _plain(text, lines=False):
    """The text with a space for every control character (format 2 refuses them). lines: its line breaks stay."""
    text = re.sub(r"\r\n?", "\n", text)
    return re.sub(r"[\x00-\x09\x0b-\x1f]" if lines else r"[\x00-\x1f]", " ", text)


def _slug(name):
    """(the name as an id, the character's id). They differ for a name that is no good as a character's id; the mod's id
    is made from the first, so it stays what an older version gave it: the Mod Loader takes a rebuilt mod only under its
    old id."""
    from hodlib import hodmod2
    s = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:24] or "character"
    # "1999", "0x10": an id that reads as a number is refused. "con", "com1": no folder can have the name. "any": a
    # script's character filter takes it as every player.
    own = hodmod2.NUMBER_RE.match(s) or hodmod2._DEVICE.fullmatch(s) or s == "any"
    return s, "character-" + s if own else s


PORTRAIT_HEAD = (0.3375, 0.1, 0.6625, 0.3167)   # (where portrait() draws the head)


def _check_hud_icon(box, pic):
    """The part of the portrait that the HUD shows. The player marks it: it is never guessed."""
    if pic is None:   # (the placeholder's head is at a known place)
        return None
    if box is None:
        raise BuildError("portrait: mark the head in your picture (drag a square over it): the HUD shows that part")
    if not isinstance(box, (list, tuple)) or len(box) != 4 or \
            not all(isinstance(x, (int, float)) and not isinstance(x, bool) for x in box) or \
            not (0 <= box[0] < box[2] <= 1 and 0 <= box[1] < box[3] <= 1):
        raise BuildError("hud_icon: [left, top, right, bottom] as parts of the portrait from 0 to 1")
    return list(box)


def portrait(name):
    """A plain placeholder portrait (a figure and the name's first letter; its head: PORTRAIT_HEAD): PNG bytes."""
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

def _lua(mod_id, slug, p, voice=""):
    """The character's own script. slug: its local name. voice: charvoice.lua's lines."""
    return ("-- %s: %s, built from parts (frame %s, body %s, voice %s)\n"
            "hod.on(\"stage_start\", function() hod.log(\"info\", \"%s: frame %s, body %s\") end)\n" % (
                mod_id, re.sub(r"[\r\n]", " ", p["name"]), p["frame"], p["body"]["from"], p["voice"]["from"] or "none",
                mod_id, p["frame"], p["body"]["from"]) + _abilities_lua(p.get("abilities"), slug) + voice).encode()


def _title(name):
    return "%s (built from parts)" % name


class Renamed(Exception):
    """The Mod Loader has this character under another name (args[0]): the page asks if it is the same one."""


def _mod_id(p, mods, renamed):
    """The mod's id. The one it has in the Mod Loader stays, since the loader takes a rebuilt mod only under that. A new one
    is named by the character, and by its UUID too when the name gives no id of its own (one without a letter a-z or digit)
    or another mod has that id. mods: {id: (uuid, title)} of the mods there; renamed: the player said so."""
    mine = next((i for i, (u, _t) in mods.items() if u == p["uuids"][0]), None)
    if mine is not None:
        if mods[mine][1] != _title(p["name"]) and not renamed:
            raise Renamed(mods[mine][1].removesuffix(_title("")))
        return mine
    s = _slug(p["name"])[0]
    if s != "character" and "charparts-" + s not in mods:
        return "charparts-" + s
    return "charparts-%s-%s" % (s[:21].rstrip("-"), p["uuids"][0][:8])   # (an id has up to 40 characters)


def build(parts, read, rom=None, mods=None, renamed=False):
    """(manifest, {zip name: bytes}, notes) of the character the parts make; read: game_reader's (the player's files:
    the motion tables, the donor body's sha and animations). rom: the path of the player's DS ROM
    for a body with "rom" (its files' checksums and frame tables go in the recipe, none of its art). mods, renamed:
    _mod_id's (mods None: the id is the name's)."""
    from hodlib import hodmod2, hostparts as hp, identity, itemslots
    T = _T()
    p = check(parts)
    t = T.load(p["frame"])
    mod_uuid, char_uuid = p["uuids"][:2]
    name_id, slug = _slug(p["name"])
    mod_id = "charparts-" + name_id if mods is None else _mod_id(p, mods, renamed)
    script = "files/behaviour/%s/main.lua" % slug
    motions = "files/behaviour/%s/motions.json" % slug
    menu = "files/%s/menu/" % slug
    notes = []
    from charhost import charvoice, movelib
    from hodlib import moveart
    try:
        vo = charvoice.build(p, slug, read, _under(read))
    except charvoice.VoiceError as e:
        raise BuildError(str(e)) from None
    art = p["body"].get("art") or []
    moves = charvoice.with_cues(p["moves"], vo["name"])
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
        moves = [dict(m, anims={k: (moveart.anim_index(donor_anims, art, a[4:]) if isinstance(a, str) else a)
                                for k, a in m["anims"].items()}) if "custom" in m else m for m in moves]
    try:
        mv = movelib.make(slug, moves, p["frame"], motion_table(p["body"]["from"], read), slug)
    except movelib.MoveError as e:
        raise BuildError(str(e)) from None
    notes += mv["notes"]
    from charhost import mechanics
    mech, equips = p.get("mechanics") or [], p["equips"]
    mech_rows = mv.get("native_motions", {})
    if mech:
        try:
            mech_rows, mn = mechanics.motions(mech, motion_table(p["body"]["from"], read), mech_rows)
            equips = mechanics.equips(equips, mech)   # (the guardian souls, the shields)
        except mechanics.MechError as e:
            raise BuildError(str(e)) from None
        notes += mn + mechanics.notes(mech, p["frame"])
    native = {}   # (the motions the borrowed states' donor code plays: the frame's table must show them in this body)
    for m, (a, how) in sorted(mech_rows.items()):
        bp = p["body"]["pick"].get(str(m)) if p["body"]["from"] != p["frame"] else None
        if bp is not None and how == "picked" and bp != a:
            raise BuildError("motion %d: the Looks part picks animation %d and a %s %d: pick one" % (
                m, bp, "native move" if m in mv.get("native_motions", {}) else "mechanic", a))
        native[m] = bp if bp is not None else a
    fog = None   # (the index of Alucard's fog in this body, for the mist: the recipe puts it after every other animation)
    mist = mechanics.fog(mech, mech_rows, p["body"]["from"], motion_table(p["frame"], read),
                         p["body"]["pick"] if p["body"]["from"] != p["frame"] else None) if mech else None
    if mist:
        if mist == "add" and not p["body"].get("rom"):
            fog = native[mechanics.MIST_MOTION] = len(body_info(p["body"]["from"], read)[1]) + len(art)
        else:
            notes.append("Mist form: no cloud is drawn, the body itself is distorted for the time of the mist (%s)" % (
                "a body from a ROM can't take Alucard's fog" if p["body"].get("rom") else
                "the %s frame uses the mist's motion %d itself" % (NAMES[p["frame"]], mechanics.MIST_MOTION)))
    if mech:   # (a cast group's motion needs an animation of the body's own, long enough for the shot)
        final = {m: [native[m], "picked" if p["body"]["pick"].get(str(m)) is not None and p["body"]["from"] != p["frame"]
                     else how] for m, (_a, how) in mech_rows.items()}
        info = body_info(p["body"]["from"], read)
        try:
            notes += mechanics.cast_motions(mech, final, None if p["body"].get("rom") else anim_seconds(
                p["body"]["from"], read), info[1])
            notes += mechanics.strike_notes(mech, final, None if p["body"].get("rom") else info[2])
        except mechanics.MechError as e:
            raise BuildError(str(e)) from None
    from charhost import nativemoves
    for b in mv.get("borrow", []):
        e = nativemoves.TABLE[(b["from"], b["state"])]
        dlc = re.search(r"needs (.+'s DLC \(package \d+\))", T.load(b["from"])["module"].get("missing") or "")
        notes.append("%s runs %s's own code, borrowed (%s)%s" % (
            e["label"], NAMES[b["from"]], "tested in the game" if e["tested"] else "not tested in the game yet",
            "; every PC that plays this character needs %s" % dlc.group(1) if dlc else ""))
    cap = MAX_MOTIONS - len(mv["motions"])
    pl = plan(p["frame"], p["body"]["from"], read, p["body"]["pick"], cap, native, fog)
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
    from hodlib import behaviourmod
    if len(pl["remaps"]) + len(mv["motions"]) > behaviourmod.OLD_CHAR["motions"]:
        notes.append("it has %d motions: it needs an OpenHoD build with char-data-grow (an older one takes %d)" % (
            len(pl["remaps"]) + len(mv["motions"]), behaviourmod.OLD_CHAR["motions"]))
    if pl["dropped"]:
        notes.append("motions %s keep the frame's animation index (a motions file holds at most %d)" % (
            ", ".join(map(str, pl["dropped"])), MAX_MOTIONS) + (" with the moves' own" if mv["motions"] else ""))
    who = NAMES[p["frame"]]
    c = {"id": slug, "uuid": char_uuid, "name": p["name"], "host": _game_character(p["frame"]),
         "bio": p["bio"] or "Built from parts: %s's moves, %s's looks." % (who, NAMES[p["body"]["from"]]),
         "body": {"art": "body"}, "menu_art": menu,
         "hud_icon": {"portrait": p["hud_icon"] or list(PORTRAIT_HEAD)}, "scripts": [slug] + [s["id"] for s in mv["scripts"]]}
    if _num(t["def"]["fields"]["name_text"]["stock"]) == 0xFFFFFFFF:   # (Axe Armor's def names no text)
        notes.append("the %s frame's def has no name text: the character's name shows only where the Mod Loader "
                     "names it" % who)
    if p["stats"]:
        from hodlib import sharedchars
        c["stats"] = {k: p["stats"][f] for k, f in sharedchars.STAT_FIELDS.items() if f in p["stats"]}
    rec, gn = mechanics.growth(p["record"], mech, t)   # (the growth list its casts' power grows with)
    start, record, rn = record_keys(mechanics.record(rec, mech, t), t)   # (its fixed slots less those its
    c.update(record)                                                     #  mechanics use)
    notes += gn + rn
    items, e = [], T.equipment(t)
    if e is not None:   # (the frame's starting weapon as an item of its own, by the UUID that saves know it by)
        items = [dict({"id": "weapon", "uuid": identity.host_item(char_uuid, 0), "kind": "weapon",
                       "copy_of": item_name(itemslots.KINDS["weapon"].base + e["weapon"]["index"])}, **p["weapon"])]
        hands = ("main_hand", "off_hand") if "equip_1" in e["weapon"]["def_fields"] else ("main_hand",)
        start = dict({h: "weapon" for h in hands}, **start)
    if start:
        c["start"] = start
    if equips is not None:
        c["equips"] = dict({"like": "game:character/" + c["host"]} if equips["like"] else {}, **{
            k: v for k, v in (("kinds", list(equips["kinds"])), ("items", [item_name(x) for x in equips["items"]])) if v})
    body = {"from": p["body"]["from"], "host": p["frame"], "sha256": pl["sha256"]}
    opd = hp_body_name(p["body"]["from"])
    art_files = {}
    if art:   # (the mod carries the PNGs and their spec; the recipe merges them into the player's copy of the body)
        try:
            art_files = moveart.spec_files(art, hp.feet(p["frame"], _under(read)) if p["body"].get("art_feet") else 0)
        except (hp.HostPartsError, moveart.ArtError) as e:
            raise BuildError("own animations: %s" % e) from None
        body["files"] = {n: "files/%s/move_art/%s" % (slug, n) for n in sorted(art_files)}
    if p["costumes"]:   # (its own costume colours: the recipe writes them into the player's copy of the palette)
        body["costumes"] = p["costumes"]
    if fog is not None:
        body["mist"] = True
    try:
        up = hp.rise(p["frame"], p["body"]["from"], _under(read))
    except hp.HostPartsError as e:
        raise BuildError("the body: %s" % e) from None
    look_body = None
    if not p["body"].get("rom") and p.get("looks") and not (art or p["costumes"] or fog is not None):
        try:
            look_body = hp.changed_body(hp.body_files(p["body"]["from"], _under(read)), opd, pl["sha256"], up=up)[0]
        except hp.HostPartsError as e:
            raise BuildError("looks: %s" % e) from None
    if (art or p["costumes"] or fog is not None) and not p["body"].get("rom"):
        try:   # (here too, on the author's PC: the same step refuses what the player's would, and gives its notes)
            look_body, art_notes = hp.changed_body(hp.body_files(p["body"]["from"], _under(read)), opd, pl["sha256"],
                                                p["costumes"], art_files if art else None,
                                                hp.fog_files(p["frame"], _under(read)) if fog is not None else None, up)
        except hp.HostPartsError as e:
            raise BuildError("%s: %s" % (getattr(e, "part", None) or "the body", e)) from None
        notes += ["own animations: %s" % n for n in art_notes]
    rom_files = None
    if p["body"].get("rom"):
        params, rom_files, look_body = _rom_make(p, read, rom, hp.BODY_FOLDER, notes,
                                                 {n: (body["files"][n], b) for n, b in art_files.items()}, up)
        recipes = [{"id": "body", "kind": "rom-sprite", "params": params}]
    else:
        recipes = [{"id": "body", "kind": "host-body-art", "params": body}]
    recipes += vo["art"]
    c.update(vo["keys"])
    notes += vo["notes"]
    mo = {"m%d" % m: {"action": m, "anim": a} for m, a, _how in pl["remaps"]}
    mo.update(mv["motions"])
    data = dict(mv["data"])
    if p["move"]:
        c["move"] = p["move"]
    off = p["native_off"] + [g for g in mechanics.off_for_move(p, t) if g not in p["native_off"]]
    if off:
        c["native_off"] = off
    borrow = list(mv.get("borrow") or [])
    if mech:   # (its states after the native moves': the engine fills the script slots from the last one down)
        groups, states = mechanics.host_entry(mech, p["frame"])
        c["mechanics"] = _named_from(groups)
        borrow += states
    if borrow:
        c["borrow"] = _named_from(borrow)
    if p["slots"]:
        c["layout"] = {k: v for k, v in p["slots"].items() if v}
    files = {script: _lua(mod_id, slug, p, charvoice.lua(vo, slug, p["voice"].get("extra"))),
             menu + "portrait.png": bytes(p["portrait"] or portrait(p["name"]))}
    files.update({body["files"][n]: b for n, b in art_files.items()})
    files.update(vo["files"])
    if mo:
        c["motions"] = motions
        files[motions] = json.dumps(mo, indent=1).encode()
    files.update(mv["files"])
    lk, lk_files = looks_entries(p, slug)
    files.update(lk_files)
    m = {"format": "hodmod", "format_version": hodmod2.FORMAT_VERSION, "uuid": mod_uuid, "id": mod_id, "version": 1,
         "title": _title(p["name"]),
         "summary": "A custom character built from parts: %s's moves (frame), %s's body art%s%s. Made with HoD Tools' "
                    "Build a character; the art and voices are copied from your own game when the mod is turned on." % (
                        NAMES[p["frame"]], NAMES[p["body"]["from"]],
                        " from your own %s ROM" % _rom_title(p["body"]["rom"]) if p["body"].get("rom") else "",
                        ", %s's voice" % NAMES[p["voice"]["from"]] if p["voice"]["from"] else
                        ", its own voice lines" if vo["script"] else ", no voice"),
         "author": "HoD Tools character builder", "items": items, "characters": [c],
         "scripts": [{"id": slug, "lua": script}] + mv["scripts"], "data": data, "sounds": vo["sounds"], "art": recipes,
         "looks": lk, "charparts": _charparts(p)}
    m = {k: v for k, v in m.items() if v != [] and v != {}}
    if mech:   # (the reader asks for them too; here for _lacks)
        m["needs_features"] = mechanics.features(mech)
    if rom_files is not None:   # (the player's own ROM gives the body: as any mod with "Files from your own games")
        m["resources"] = rom_files
    who = mechanics._rb_move(p["moves"])
    if len(off) > len(p["native_off"]):
        notes.append("the move %s starts on RB, so %s's own %s is off: give the move another input to have both" % (
            who, NAMES[p["frame"]], ", ".join(off[len(p["native_off"]):])))
    on = [n for n, how in mechanics.own_actions(t) if how == "caps" and n not in off] if who else []
    if on:   # (the game's own code reads the same button: both would run)
        notes.append("the move %s starts on RB, which is also %s's own %s: turn that off in the Frame part if only the "
                     "move should run" % (who, NAMES[p["frame"]], ", ".join(on)))
    if (p["abilities"] or {}).get("kick") and p["frame"] in ("charlotte", "yoko"):
        notes.append("its dive kick plays the body's animations for motions 45 and 46; it hits only where those frames "
                     "have an attack box (pick them in the Body part)")
    if (p["record"] or {}).get("start"):
        notes.append("its starting equipment is put on once per save, the first time the character is played there "
                     "(a save that already played it keeps what it wears; fixed slots get their default back "
                     "when their item is gone)")
    others = {}   # (the mods whose items its record names: the character can't be on without them)
    for x in mod_items(p["record"]):
        others.setdefault(x["mod"]["uuid"], (x["mod"]["name"], []))[1].append(x["name"])
    if others:
        m["depends"] = [dict({"uuid": u}, **({"name": n} if n else {})) for u, (n, _i) in sorted(others.items())]
        notes += ["it needs the mod %s on too, for %s" % (n or u, ", ".join(sorted(i))) for u, (n, i) in
                  sorted(others.items())]
    mod = _readable(m, files)
    if p["portrait"]:   # (here too, on the author's PC: a picture the menus' pictures can't be made from is refused)
        from hodlib import sharedchars
        try:
            sharedchars.check_menu_art(mod.characters[0], files, read)
        except sharedchars.SharedCharError as e:
            raise BuildError("the portrait can't be used: %s" % str(e).replace(slug + ": ", "", 1)) from None
    if lk:
        from hodlib import looks
        opd = (_rom_opd(params) if p["body"].get("rom") else hp_body_name(p["body"]["from"])) if look_body else None
        _make_looks(m, files, looks.Body(opd, look_body) if opd else None, notes)
        notes.append("%d look%s in Character Select's colour picker; a player without this mod sees the base colour" % (
            len(lk), "" if len(lk) == 1 else "s"))
    return m, files, notes


def _rom_opd(params):
    return params["sprites"][0]["opd"]


def _game_character(name):
    """The name game:character/<name> of one of the 12 characters (Axe Armor's is axe-armor)."""
    from hodlib import gamenames, identity
    return gamenames.by_uuid(identity.official("character", _num(_T().load(name)["module"]["character_id"]))).name


def _named_from(entries):
    return [dict(b, **{"from": _game_character(b["from"])}) for b in entries]


def _readable(m, files):
    """Refuse here what the Mod Loader would refuse: the manifest, the script engine's limits, the scripts. -> the mod, read."""
    from hodlib import behaviourmod, hodmod, hodmod2, mod2check
    try:
        mod = hodmod2.parse(m, set(files))
        got = mod2check.shim(mod)
        if got["mod2_problem"]:
            raise BuildError("behaviour: %s" % got["mod2_problem"])
        behaviourmod.check_files(got["behaviour"], mod2check.lowered_files(mod, files))
        why = mod2check._scripts_differ(mod, files)
    except (hodmod2.Mod2Error, hodmod.PatchError, behaviourmod.BehaviourError) as e:
        raise BuildError(str(e)) from None
    if why:
        raise BuildError("its scripts: %s" % why)
    return mod


def _rom_make(p, read, path, folder, notes, own=None, up=0):
    """(rom-sprite params, the mod's "resources") of the body drawn from the player's DS ROM at
    path, with the character's own animations (own: romchar.builder_body); the run is made once here, so what can't be
    drawn is refused on the author's PC."""
    from charhost import romchar
    from hodlib import romart
    char = p["body"]["rom"]
    if not path or not os.path.isfile(path):
        raise BuildError("the body comes from your own %s ROM: choose it first" % _rom_title(char))

    def made():
        rom = romchar.open_rom(path, char)
        params, files, _opd = romchar.builder_body(rom, char, read, folder, p["uuids"][1], p["costumes"], own, up)
        more = []
        out = romart.run(romart.parse(params), rom.files, _under(read), {f: b for f, b in (own or {}).values()}, more)
        notes.extend("own animations: %s" % n for n in more)
        return params, rom.code, romchar.rom_source_entry(rom, files), {n.rpartition("/")[2]: b for n, b in out.items()}
    params, code, res, body = _romchar(made)
    notes.append("its body is drawn from %s: everyone who plays with this mod needs that ROM, chosen under the mod's "
                 "Files from your own games" % romart.ROMS[code]["name"])
    return params, res, body


def _charparts(p):
    """The checked parts as the manifest keeps them: no portrait or its head, and the own animations and recordings without their
    bytes (the mod carries those as files)."""
    out = {k: v for k, v in p.items() if k not in ("portrait", "hud_icon")}
    if out["body"].get("art"):
        out["body"] = dict(out["body"], art=[{k: v for k, v in a.items() if k != "png"} for a in out["body"]["art"]])
    if out["voice"].get("own"):
        out["voice"] = dict(out["voice"], own=[{"name": a["name"]} for a in out["voice"]["own"]])
    if out.get("looks"):   # (their pictures: the mod carries them in files/<slug>/looks/<uuid>/)
        out["looks"] = [dict(k, frames=sorted(k["frames"])) if k.get("frames") else k for k in out["looks"]]
    return out


def hp_body_name(donor):
    from hodlib import hostparts as hp
    return hp.body_path(donor).rpartition("/")[2]


def make(parts, read, rom=None, mods=None, renamed=False):
    """(.hodmod bytes, manifest, notes)."""
    from hodlib import hodmod
    m, files, notes = build(parts, read, rom, mods, renamed)
    try:
        return hodmod.build_patch(m, files), m, notes
    except (hodmod.PatchError, ValueError) as e:
        raise BuildError(str(e)) from None


# ------------------------------------------------------------------------------------- the Mod Loader's page
# GET  /charbuild, /charbuild.js           the page (tools/editor/static/charbuild.{html,js}, charbuild_*.js; charviewer.css)
# GET  /api/charbuild/frames               {frames: frames(), characters: [{key, name, voiced}]}
# GET  /api/charbuild/cues                 {names}: the game's own sounds, by name (hodlib/soundnames.py: from the game files)
# GET  /api/charbuild/items                {items: item_list(), mod_items: mod_item_list()} (needs the game)
# POST /api/charbuild/plan   {frame, donor, pick}   plan() with "up", hostparts.rise(), and "floor", hostparts.feet() (needs the game)
# POST /api/charbuild/costumes {body, rom, path}    costume_view() (needs the game; rom + path: a body from a DS ROM)
# POST /api/charbuild/rom {path}                    {game, characters}: the bodies that DS ROM holds
# POST /api/charbuild/rom_view {path, character}    rom_view(): that body for the preview (needs the game)
# POST /api/charbuild/voice {frame}                 charvoice.view(): the frame's voice lines and everyone's (needs the game)
# POST /api/charbuild/check  {parts}                {parts: check()'s, without the portrait}
# POST /api/charbuild/custom_check {custom, anims}  one move of your own checked and compiled: {states, motions, lua, model}
# POST /api/charbuild/make   {parts, portrait: base64 PNG or null, hud_icon: its head's box, rom: the DS ROM's path or null, renamed}
#                                                   built and added to the Mod Loader (add(bytes, name, rom)), which takes
#                                                   the ROM's files. {"renamed": the old name}: nothing built, the loader has
#                                                   this character under that name (again with renamed: true to rename it)
_READERS = {}


def _reader(cfg):
    exe = (cfg or {}).get("exe")
    if not exe:
        raise BuildError("choose the game in Settings first")
    from hodlib import gamepaths
    content = (cfg or {}).get("content_root")
    try:   # (DLC that came in place while the page is open counts at once)
        packages = tuple(sorted(os.listdir(os.path.join(content, "0000000000000000", gamepaths.TITLE_ID, "00000002")))) if content else ()
    except OSError:
        packages = ()
    key = (exe, content, packages)
    if key not in _READERS:
        _READERS.clear()
        _READERS[key] = game_reader(exe, content)
    return _READERS[key]


def _lacks(cfg, features):
    """The note for a character whose chosen game can't run it ([]: it can, or no game is chosen). features: the OpenHoD
    features the mod needs by name."""
    from hodlib import enemyproxy, gamepaths
    exe = (cfg or {}).get("exe")
    exe = exe and (gamepaths.game_exe(exe) or exe)
    if not exe:
        return []
    if not enemyproxy.fork_host(exe):
        return ["the game chosen in Settings isn't OpenHoD: the Mod Loader will keep the mod off until one is"]
    if not all(enemyproxy.fork_has_feature(exe, f) for f in features or ()):
        return ["the game chosen in Settings can't run this character's mechanics: the Mod Loader will keep the mod off. It "
                "needs a newer OpenHoD"]
    return []


def handle_get(h, url, q, patches=None):
    """True when the path is the builder's (the page and its frames list: no game files). patches: a function giving the
    Mod Loader's readable mods, for the items they add."""
    from hodlib import charviewer
    mv = charviewer._modview()
    pages = {"/charbuild": ("charbuild.html", "text/html; charset=utf-8"),
             "/charbuild.js": ("charbuild.js", "text/javascript; charset=utf-8"),
             "/charbuild_fields.js": ("charbuild_fields.js", "text/javascript; charset=utf-8"),
             "/charbuild_costumes.js": ("charbuild_costumes.js", "text/javascript; charset=utf-8"),
             "/charbuild_mechanics.js": ("charbuild_mechanics.js", "text/javascript; charset=utf-8"),
             "/charbuild_voice.js": ("charbuild_voice.js", "text/javascript; charset=utf-8")}
    if url.path in pages:
        mv._page_file(h, *pages[url.path])
        return True
    if url.path == "/api/charbuild/frames":
        from hodlib import hostparts as hp
        mv._json(h, {"frames": frames(), "schema": SCHEMA, "rom_bodies": rom_bodies(), "linked_roms": linked_roms(),
                     "characters": [{"key": k, "name": NAMES[k], "voiced": hp.voiced(k)} for k in CHARACTERS]})
        return True
    if url.path == "/api/charbuild/cues":
        from hodlib import gamesounds
        mv._json(h, {"names": [n for n in gamesounds.names() if n]})
        return True
    if url.path == "/api/charbuild/items":   # (the game's own items and the mods' for the pickers: needs the game's files)
        try:
            mv._json(h, {"items": item_list(), "mod_items": mod_item_list(patches() if patches else [])})
        except (OSError, ValueError, KeyError, IndexError, struct.error) as e:
            mv._json(h, {"error": "can't read the game's items: %s" % e}, 500)
        return True
    from charhost import movelib
    return movelib.handle_get(h, url, q)


def handle_post(path, req, cfg, add, mods=None):
    """The answer to a builder POST (a JSON-able dict; {"error"} for a refusal). add(bytes, file name, rom) adds a
    .hodmod to the Mod Loader (rom: the path its source "rom" is taken from, or None) and returns what the loader
    answers for it. mods() -> {id: (uuid, title)} of the mods there (_mod_id)."""
    import base64
    try:
        if not isinstance(req, dict) or not isinstance(req.get("pick") or {}, dict) or not isinstance(
                req.get("parts") or {}, dict):
            raise BuildError("not a builder request (parts and pick are JSON objects)")
        if path == "/api/charbuild/plan":
            from hodlib import hostparts as hp
            read, frame, donor = _reader(cfg), str(req.get("frame")), str(req.get("donor"))
            out = plan(frame, donor, read, req.get("pick") or {})
            try:   # (how much higher the build draws the body, and how far over the floor the frame's position is: for the
                #     move editor's preview)
                return dict(out, up=hp.rise(frame, donor, _under(read)), floor=hp.feet(frame, _under(read)))
            except hp.HostPartsError as e:
                raise BuildError("the body: %s" % e) from None
        if path == "/api/charbuild/costumes":   # (the body's 8 costume rows and its stand frame to recolour)
            rom = (str(req.get("path") or ""), str(req["rom"])) if req.get("rom") else None
            return costume_view(str(req.get("body")), _reader(cfg), rom)
        if path == "/api/charbuild/rom":   # (which bodies a chosen ROM holds)
            from charhost import romchar
            rom = str(req.get("path") or "")
            if not os.path.isfile(rom):
                raise BuildError("choose your own copy of the game (a file)")
            code = _romchar(romchar.rom_code, rom)
            return {"game": romchar.GAMES.get(code[:3], code), "characters": romchar.characters_for(code)}
        if path == "/api/charbuild/rom_view":
            return rom_view(str(req.get("path") or ""), str(req.get("character")), _reader(cfg))
        if path == "/api/charbuild/voice":   # (the voice lines to pick from)
            from charhost import charvoice
            rd = _reader(cfg)
            try:
                return charvoice.view(str(req.get("frame")), rd, _under(rd), CHARACTERS)
            except charvoice.VoiceError as e:
                raise BuildError(str(e)) from None
        if path == "/api/charbuild/custom_check":   # (the move editor: one custom move, hodlib/charmoves.py)
            from charhost import movelib
            return movelib.custom_check({k: req[k] for k in ("custom", "anims") if k in req})
        parts = dict(req.get("parts") or {})
        if path == "/api/charbuild/check":
            for k in ("portrait", "hud_icon"):
                parts.pop(k, None)
            c = check(parts)
            for k in ("portrait", "hud_icon"):
                c.pop(k, None)
            return {"parts": c}
        if path == "/api/charbuild/make":
            pic = req.get("portrait")
            parts["portrait"] = base64.b64decode(pic) if pic else None
            parts["hud_icon"] = req.get("hud_icon")
            rom = str(req.get("rom") or "") or None
            data, m, notes = make(parts, _reader(cfg), rom, mods() if mods else None, req.get("renamed") is True)
            notes += _lacks(cfg, m.get("needs_features"))
            c = dict(m["charparts"])
            added = add(data, m["id"] + ".hodmod", rom if c["body"].get("rom") else None)
            return {"ok": True, "hodmod": added, "id": m["id"], "title": m["title"], "notes": notes, "parts": c,
                    "bytes": len(data)}
    except Renamed as e:
        return {"renamed": e.args[0]}
    except BuildError as e:
        return {"error": str(e)}
    except (ValueError, TypeError, AttributeError, KeyError) as e:
        return {"error": "can't build it: %s" % e}
    return {"error": "no such builder call"}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("parts")
    from hodlib import gamefiles
    ap.add_argument("--exe", default=gamefiles.EXE)
    ap.add_argument("--rom", default=None, help="the DS ROM of a body with \"rom\"")
    ap.add_argument("--out", default=None, help="default work/charhost/<mod id>.hodmod")
    a = ap.parse_args(argv)
    with open(a.parts, encoding="utf-8") as f:
        parts = json.load(f)
    if isinstance(parts, dict) and isinstance(parts.get("portrait"), str):   # (as the page saves it)
        import base64
        parts["portrait"] = base64.b64decode(parts["portrait"])
    try:
        data, m, notes = make(parts, game_reader(a.exe), a.rom)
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
