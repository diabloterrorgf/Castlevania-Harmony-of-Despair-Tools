"""The HoD proxy's Familiars data file (feature "familiars"): familiars.dat from the player's SotN disc and HoD files,
plus its settings file familiars.txt.

The format is the one tools/hodproxy/familiars.h reads (its header comment and parse_art(), the source of truth):
  char magic[8] "HODFMD1\\0"; u32 version = 1;
  u32 ghost_first, ghost_orb, bat_first, demon_first, sword_first, sword_upgraded, sword_trail   (P_ARU_00 frames)
  u16 faerie_part_frame[126]   (the Faerie's frame of each SotN part; 0 = none)
  u16 faerie_anim_start[46]    (where each animation's steps start; 0xFFFF = not extracted)
  u32 step_count; step_count x {i16 ticks; i16 part}   (ticks 0 = loop, -1 = hold, -2 = go to animation `part`)
little-endian and packed. It is DanaCrysalis's generated alucard_familiar_art.h (CVHDmods mods/familiars/tools/
familiar_art.py:210-338, read from their source, never run) as binary: kGhostFirstFrame .. kSwordTrailFrame,
kFaeriePartFrame, kFaerieAnimStart, kFaerieSteps.

Every number comes from hodlib/sotn_sprites.familiars(): the frame numbers are where that converter appends the
familiars' frames to the player's P_ARU_00.OPD (so they depend on the player's HoD file), the Faerie's parts and
animations are read from the disc's SERVANT/TT_002.BIN. The .dat must therefore be made in the same run, from the same
HoD files, as the P_ARU_00.OPD the Mod Loader serves: familiars_data() takes the frame map of that run (frame_map=)
or makes it itself.

Standard library only.
"""
import hashlib
import math
import struct
import time

from . import sotn_sprites as _ss

__all__ = ["FamiliarsError", "familiars_data", "art_from_frame_map", "pack", "parse_data", "check_art",
           "settings_text", "parse_settings", "art_json", "SETTINGS", "FRAMES", "MAGIC", "VERSION", "HEAD_SIZE",
           "NEEDED_ANIMS", "DANA_DAT_SHA256", "TU2_FRAMES"]

MAGIC = b"HODFMD1\0"
VERSION = 1
PARTS, ANIMS = 126, 46
HEAD_SIZE = 8 + 4 + 7 * 4 + PARTS * 2 + ANIMS * 2 + 4     # 388: then the steps, 4 bytes each
MAX_STEPS = 100000                                       # (familiars.h: more is refused)
MAX_FILE = 4 << 20                                       # (read_art(): a file over 4 MB is refused)
NO_ANIM = 0xFFFF
NEEDED_ANIMS = (4, 14, 18)                               # the Faerie's wings, her hover, her use pose

# the seven frame numbers, in the file's order: (file name, sotn_sprites.familiars() frame map key)
FRAMES = (
    ("ghost_first", "GhostFirstFrame"),
    ("ghost_orb", "GhostOrbFrame"),
    ("bat_first", "BatFirstFrame"),
    ("demon_first", "DemonFirstFrame"),
    ("sword_first", "SwordFirstFrame"),
    ("sword_upgraded", "SwordUpgradedFrame"),
    ("sword_trail", "SwordTrailFrame"),
)

# Dana's numbers for the TU2 P_ARU_00.OPD (HarmonyRecomp v0.6.0, the file their package was made from): another game
# version's P_ARU_00 gives others. And the sha256 of the familiars.dat their alucard_familiar_art.h packs to.
TU2_FRAMES = {"ghost_first": 284, "ghost_orb": 304, "bat_first": 305, "demon_first": 315, "sword_first": 332,
              "sword_upgraded": 333, "sword_trail": 334}
DANA_DAT_SHA256 = "ab00955628cbd0954b0bbb67f3a1e7e94e43c195e155cf8f7ba515019c812fd8"   # (692 bytes, 76 steps)

# familiars.txt: (key, Dana's value, minimum, maximum, whole number, required, what), in familiars.h's kKeys order with
# its kRanges (Dana's values: config/alucard_familiars.json, = their alucard_familiar_balance.h)
SETTINGS = (
    ("ghost_item", 0x6E3, 1, 65535, True, True, "the Ghost Card's item id (its appended soul row)"),
    ("bat_item", 0x6E2, 1, 65535, True, True, "the Bat Card's item id"),
    ("faerie_item", 0x6E4, 1, 65535, True, True, "the Faerie Card's item id"),
    ("demon_item", 0x6E5, 1, 65535, True, True, "the Demon Card's item id"),
    ("sword_item", 0x6E6, 1, 65535, True, True, "the Sword Card's item id"),
    ("max_copies", 9, 1, 99, True, False, "cards that count"),
    ("search_x", 240, 1, 5000, False, False, "how far from Alucard a target may be (x, px)"),
    ("search_y", 144, 1, 5000, False, False, "... and y"),
    ("ghost_power_l1", 10, 0, 9999, False, False, "Ghost power at 1 card"),
    ("ghost_power_max", 40, 0, 9999, False, False, "... at max cards"),
    ("ghost_steal_from", 7, 0, 98, True, False, "soul steal from this many cards - 1"),
    ("ghost_steal_max", 8, 0, 999, False, False, "HP a stolen soul heals at most"),
    ("ghost_delay_scale", 0.5, 0.05, 10, False, False, "times SotN's Ghost attack delays"),
    ("ghost_min_delay", 42, 1, 10000, True, False, "fastest Ghost attack in ticks"),
    ("ghost_approach_divisor", 24, 1, 1000, False, False, "flying at a target: the gap / this a tick"),
    ("ghost_approach_max", 2.5, 0.1, 100, False, False, "... at most this many px a tick"),
    ("ghost_cling_share", 0.12, 0.01, 1, False, False, "clinging: this share of the gap a tick"),
    ("ghost_cling_catch_up", 3.5, 0.1, 100, False, False, "... at most this many px a tick"),
    ("ghost_cling_hold", 16, 0, 1000, False, False, "the attack count runs within this many px of the enemy"),
    ("ghost_cling_release", 64, 0, 1000, False, False, "the Ghost lets go past this many px"),
    ("ghost_lost_grace", 60, 0, 10000, True, False, "ticks a hidden hurt box is waited for"),
    ("ghost_face_dead_zone", 6, 0, 100, False, False, "the Ghost turns only past this many px"),
    ("bat_power_l1", 8, 0, 9999, False, False, "Bat power at 1 card"),
    ("bat_power_max", 30, 0, 9999, False, False, "... at max cards"),
    ("bat_cooldown", 50, 1, 10000, True, False, "Bat cooldown in ticks"),
    ("demon_power_l1", 14, 0, 9999, False, False, "Demon power at 1 card"),
    ("demon_power_max", 48, 0, 9999, False, False, "... at max cards"),
    ("demon_cooldown", 86, 1, 10000, True, False, "Demon cooldown in ticks"),
    ("sword_power_l1", 12, 0, 9999, False, False, "Sword power at 1 card"),
    ("sword_power_max", 44, 0, 9999, False, False, "... at max cards"),
    ("sword_cooldown", 66, 1, 10000, True, False, "Sword cooldown in ticks"),
    ("brothers_mp", 30, 0, 999, False, False, "Sword Brothers MP"),
    ("brothers_power_l1", 20, 0, 9999, False, False, "Sword Brothers power at 1 card"),
    ("brothers_power_max", 60, 0, 9999, False, False, "... at max cards"),
    ("brothers_radius", 800, 1, 10000, False, False, "Sword Brothers reach in px"),
    ("faerie_cure_cooldown_1", 12, 0.1, 3600, False, False, "Faerie cure cooldown in seconds at 1 card"),
    ("faerie_cure_cooldown_max", 4, 0.1, 3600, False, False, "... at max cards"),
    ("faerie_heal_cooldown_1", 45, 0.1, 3600, False, False, "Faerie heal cooldown in seconds at 1 card"),
    ("faerie_heal_cooldown_max", 20, 0.1, 3600, False, False, "... at max cards"),
    ("faerie_heal_below", 0.33, 0.01, 0.99, False, False, "the Faerie heals below this share of max HP"),
    ("faerie_heal_kind", 8, 0, 255, True, False, "the skill she heals with: kind (Charlotte's Heal: 8)"),
    ("faerie_heal_index", 2, 0, 255, True, False, "... and index (Charlotte's Heal: 2)"),
    ("faerie_cure_sound", 0x885, 0, 65535, True, False, "the cure voice line's SotN sound id (healing)"),
    ("faerie_heal_sound", 0x887, 0, 65535, True, False, "the heal voice line's SotN sound id (regeneration)"),
)
REQUIRED = tuple(k for k, _d, _lo, _hi, _w, req, _t in SETTINGS if req)


class FamiliarsError(ValueError):
    pass


def _need(cond, what):
    if not cond:
        raise FamiliarsError(what)


# ------------------------------------------------------------------------------------------------ settings

def _is_number(v):
    try:
        return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)
    except OverflowError:   # (an int too large for a float)
        return False


def _decimal(v):
    """A plain decimal the proxy's parse_number() reads ([+-]digits[.digits], at most 18 digits, no exponent)."""
    if v == int(v):
        return str(int(v))
    return ("%.6f" % float(v)).rstrip("0").rstrip(".") or "0"


def settings_text(ghost_item, bat_item, faerie_item, demon_item, sword_item, **values):
    """familiars.txt ("key number" lines, "#" comments, decimal point): the five card item ids (required) and every
    other key at Dana's value unless given. Ranges and whole-number rules are familiars.h's kRanges."""
    known = {k for k, *_ in SETTINGS}
    _need(not set(values) - known, "unknown settings: %s" % sorted(set(values) - known))
    values = dict(values, ghost_item=ghost_item, bat_item=bat_item, faerie_item=faerie_item, demon_item=demon_item,
                  sword_item=sword_item)
    for key in REQUIRED:   # (each id a number first: "five different" is only said of five numbers)
        _need(_is_number(values[key]), "%s must be a whole number in 1..65535 (an item id), not %r" % (key, values[key]))
    ids = [ghost_item, bat_item, faerie_item, demon_item, sword_item]
    _need(len(set(ids)) == 5, "the five familiar cards need five different item ids")   # (the proxy tells the cards
    # apart by them)
    lines = ["# Familiars (HoD proxy feature familiars): written by the Mod Loader"]
    for key, dana, lo, hi, whole, required, what in SETTINGS:
        v = values.get(key, dana)
        _need(_is_number(v) and lo <= v <= hi, "%s must be a number in %s..%s" % (key, _decimal(lo), _decimal(hi)))
        _need(not whole or v == int(v), "%s must be a whole number" % key)
        text = _decimal(v)
        _need(lo <= float(text) <= hi, "%s does not keep its range at 6 decimals" % key)
        lines.append("# %s%s (Dana: %s)" % (what, ", required" if required else "", _decimal(dana)))
        lines.append("%s %s" % (key, text))
    return "\n".join(lines) + "\n"


def _parse_number(s):
    """glyphs.h parse_number(): (value, rest) or None."""
    i, neg = 0, s[:1] == "-"
    if s[:1] in ("+", "-"):
        i = 1
    v, scale, digits = 0.0, 1.0, 0
    while i < len(s) and "0" <= s[i] <= "9" and digits < 18:
        v, i, digits = v * 10 + (ord(s[i]) - 48), i + 1, digits + 1
    if i < len(s) and s[i] == ".":
        i += 1
        while i < len(s) and "0" <= s[i] <= "9" and digits < 18:
            scale /= 10
            v, i, digits = v + (ord(s[i]) - 48) * scale, i + 1, digits + 1
    if not digits or (i < len(s) and "0" <= s[i] <= "9"):
        return None
    return (-v if neg else v), s[i:]


def parse_settings(text):
    """familiars.h's ready() over glyphs.h's read_settings()/need()/opt(): ({key: value used}, [log lines]). A
    missing or bad required key raises FamiliarsError (the proxy turns the feature off); a bad optional key falls
    back to its default with a log line, as the proxy does."""
    if isinstance(text, (bytes, bytearray)):
        text = bytes(text).decode("latin-1")
    keys = [k for k, *_ in SETTINGS]
    have, log = {}, []
    for n, line in enumerate(text.split("\n")):           # (fgets: lines end at LF only)
        p = line
        for bom in ("\ufeff", "\xef\xbb\xbf"):            # (a UTF-8 BOM, decoded or not)
            if n == 0 and p.startswith(bom):
                p = p[len(bom):]
        p = p.lstrip(" \t")
        if not p or p[0] in "#\r":
            continue
        key = p.split(None, 1)[0][:63]                   # (sscanf "%63s %n")
        rest = p[len(key):].lstrip(" \t\r\n\v\f")
        got = _parse_number(rest)
        if got is None or got[1].strip(" \t\r\n"):
            log.append("settings line %r is not \"key number\" (ignored)" % p[:40])
            continue
        if key in keys:
            have[key] = got[0]
        else:
            log.append("settings key %s is not known here (ignored)" % key)
    out = {}
    for key, dana, lo, hi, whole, required, _what in SETTINGS:
        v = have.get(key)
        ok = v is not None and lo <= v <= hi and (not whole or v == math.floor(v))
        if required:
            _need(ok, "settings key %s is missing or not %s in %s..%s: the feature does nothing"
                  % (key, "a whole number" if whole else "a number", _decimal(lo), _decimal(hi)))
            out[key] = v
        elif v is None:
            out[key] = dana
        elif ok:
            out[key] = v
        else:
            log.append("settings key %s is not in range: its default is used" % key)
            out[key] = dana
    return out, log


# ------------------------------------------------------------------------------------------------ the frame map

def art_from_frame_map(fmap):
    """{"frames": {name: number}, "part_frame": [126], "anim_start": [46], "steps": [(ticks, part)]} of a
    hodlib.sotn_sprites.familiars() frame map."""
    try:
        frames = {name: fmap[key] for name, key in FRAMES}
        art = {"frames": frames, "part_frame": list(fmap["FaeriePartFrame"]),
               "anim_start": list(fmap["FaerieAnimStart"]), "steps": [tuple(s) for s in fmap["FaerieSteps"]]}
    except (KeyError, TypeError) as e:
        raise FamiliarsError("not a familiars frame map (%s)" % e) from None
    if "Frames" in fmap:
        try:
            art["last_frame"] = fmap["Frames"][1]
        except (IndexError, KeyError, TypeError) as e:
            raise FamiliarsError("not a familiars frame map (Frames: %s)" % e) from None
    return art


def check_art(art):
    if not isinstance(art, dict) or not {"frames", "part_frame", "anim_start", "steps"} <= set(art):
        raise FamiliarsError("not a familiars art table")
    return _check_art(art)


def _check_art(art):
    """The builder's own checks, stricter than the proxy's: everything fits its field, the three animations the
    Faerie needs are there, every start is inside the steps and starts where the previous animation ended (one run of
    whole animations, each ending on a ticks <= 0 step), every drawn part (ticks > 0, part > 1) has a frame, every
    "go to" names an extracted animation, and (when known) no frame is past the sprite's last frame."""
    fr, pf, st, steps = art["frames"], art["part_frame"], art["anim_start"], art["steps"]
    _need(set(fr) == {n for n, _k in FRAMES}, "the seven frame numbers expected")
    _need(len(pf) == PARTS and len(st) == ANIMS, "126 part frames and 46 animation starts expected")
    _need(all(isinstance(v, int) and 0 < v <= 0xFFFFFFFF for v in fr.values()), "a frame number is not a u32 above 0")
    _need(all(isinstance(v, int) and 0 <= v <= 0xFFFF for v in pf + st), "a part frame or start is not a u16")
    _need(len(steps) <= MAX_STEPS, "more than %d steps" % MAX_STEPS)
    _need(all(len(s) == 2 and all(isinstance(v, int) and -0x8000 <= v <= 0x7FFF for v in s) for s in steps),
          "a step is not two i16")
    n = len(steps)
    for k in NEEDED_ANIMS:
        _need(st[k] != NO_ANIM, "the Faerie's animation %d is missing" % k)
    starts = sorted((s, k) for k, s in enumerate(st) if s != NO_ANIM)
    _need(all(s < n for s, _k in starts), "an animation starts past the steps")
    _need(starts and starts[0][0] == 0, "the first animation does not start at step 0")
    for (s, k), nxt in zip(starts, starts[1:] + [(n, None)]):
        _need(nxt[0] > s, "animations %d and %s start at the same step" % (k, nxt[1]))
        run = steps[s:nxt[0]]
        _need(run[-1][0] <= 0 and all(t > 0 for t, _p in run[:-1]),
              "animation %d does not end exactly before the next one" % k)
        _need(run[0][0] > 0, "animation %d starts with a step of %d ticks (the proxy plays an animation from a step "
                             "that lasts: one of ticks > 0)" % (k, run[0][0]))
        if run[-1][0] <= -2:
            _need(0 <= run[-1][1] < ANIMS and st[run[-1][1]] != NO_ANIM,
                  "animation %d goes to animation %d, not extracted" % (k, run[-1][1]))
    for t, p in steps:
        if t > 0 and p > 1:
            _need(p < PARTS and pf[p], "part %d is drawn but has no frame" % p)
    last = art.get("last_frame")
    if last is not None:
        _need(max(fr.values()) <= last and max(pf) <= last, "a frame number is past the sprite's last frame %d" % last)
    return art


def pack(art):
    """The familiars.dat bytes of an art dict (art_from_frame_map() output)."""
    check_art(art)
    out = bytearray(MAGIC) + struct.pack("<I", VERSION)
    out += struct.pack("<7I", *(art["frames"][name] for name, _k in FRAMES))
    out += struct.pack("<126H", *art["part_frame"]) + struct.pack("<46H", *art["anim_start"])
    out += struct.pack("<I", len(art["steps"]))
    for s in art["steps"]:
        out += struct.pack("<hh", *s)
    return bytes(out)


# ------------------------------------------------------------------------------------------------ the proxy's reader

def parse_data(b):
    """familiars.h's read_art() + parse_art(), check for check: the art dict or FamiliarsError with the proxy's own
    words."""
    n = len(b)
    if n > MAX_FILE:
        raise FamiliarsError("over 4 MB")
    if n < HEAD_SIZE or bytes(b[:8]) != MAGIC:
        raise FamiliarsError("not a familiars.dat (magic)")
    if struct.unpack_from("<I", b, 8)[0] != 1:
        raise FamiliarsError("version is not 1")
    frames = struct.unpack_from("<7I", b, 12)
    part_frame = list(struct.unpack_from("<126H", b, 40))
    anim_start = list(struct.unpack_from("<46H", b, 292))
    count = struct.unpack_from("<I", b, 384)[0]
    if count > MAX_STEPS or n != HEAD_SIZE + count * 4:
        raise FamiliarsError("its size is not what its step count says")
    steps = [struct.unpack_from("<hh", b, HEAD_SIZE + 4 * i) for i in range(count)]
    for s in anim_start:
        if s != NO_ANIM and s >= count:
            raise FamiliarsError("an animation starts past the steps")
    for need in NEEDED_ANIMS:
        if anim_start[need] == NO_ANIM:
            raise FamiliarsError("the Faerie's animation %d is missing" % need)
    return {"frames": {name: v for (name, _k), v in zip(FRAMES, frames)}, "part_frame": part_frame,
            "anim_start": anim_start, "steps": steps}


def art_json(dat):
    """The Lua Familiars' art.json (proof-familiars' hod.data("art"): offline/make_art_json.py's layout) from the
    familiars.dat bytes of the same run: the seven frame numbers, part_frame, anim_start and steps [[ticks, part]],
    compact JSON and a newline. FamiliarsError for a .dat the proxy would refuse."""
    import json
    art = parse_data(dat)
    doc = dict(art["frames"], part_frame=list(art["part_frame"]), anim_start=list(art["anim_start"]),
               steps=[[t, q] for t, q in art["steps"]])
    return (json.dumps(doc, separators=(",", ":")) + "\n").encode()


# ------------------------------------------------------------------------------------------------ the builder

def familiars_data(disc, hod_read, frame_map=None):
    """(familiars.dat bytes, report dict). disc: an opened hodlib.dumps.Ps1Disc (or anything with read_file(path));
    hod_read: a callable rel -> bytes over the game's data/ folder (hodlib.sotn_sprites.folder_reader). frame_map: the
    frame map of the sotn_sprites.familiars() run whose P_ARU_00.OPD is served (made here from disc and hod_read when
    None). The bytes pass the proxy's reader (checked here). Every error is a FamiliarsError."""
    try:
        return _familiars_data(disc, hod_read, frame_map)
    except FamiliarsError:
        raise
    except Exception as e:  # noqa: BLE001  (a disc or sprite error: one type for the caller)
        raise FamiliarsError("familiars.dat could not be made (%s: %s)" % (type(e).__name__, e)) from e


def _familiars_data(disc, hod_read, frame_map):
    t0 = time.time()
    if frame_map is None:
        _need(disc is not None and hod_read is not None, "the disc and the game's data folder are both needed")
        _files, frame_map = _ss.familiars(disc, hod_read)
    art = art_from_frame_map(frame_map)
    blob = pack(art)
    back = parse_data(blob)
    _need({k: back[k] for k in ("frames", "part_frame", "anim_start")} ==
          {k: art[k] for k in ("frames", "part_frame", "anim_start")} and back["steps"] == art["steps"],
          "familiars.dat does not read back as written")
    sha = hashlib.sha256(blob).hexdigest()
    report = {
        "size": len(blob),
        "sha256": sha,
        "seconds": round(time.time() - t0, 2),
        "frames": dict(art["frames"]),
        "frames_as_tu2": art["frames"] == TU2_FRAMES,
        "last_frame": art.get("last_frame"),
        "faerie_parts": sum(1 for f in art["part_frame"] if f),
        "faerie_steps": len(art["steps"]),
        "faerie_anims": [k for k, s in enumerate(art["anim_start"]) if s != NO_ANIM],
        "as_dana": sha == DANA_DAT_SHA256,
        "settings_defaults": {k: v for k, v, *_ in SETTINGS},
    }
    return blob, report
