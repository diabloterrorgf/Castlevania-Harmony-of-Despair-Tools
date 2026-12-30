"""The HoD proxy's Nathan DSS files (feature "nathan-dss"): nathan-dss.dat from the DSS art build's report["proxy"]
(hodlib/cotm_dss_art.build) and Dana's balance numbers, plus the settings file nathan-dss.txt.

The format is the one tools/hodproxy/nathan.h reads (its header comment and art_section(), art_check(), read_data()
and ready(): the source of truth; read_data() and parse_settings() below mirror them, and the writers refuse anything
they would refuse). Little-endian:
  char[8] "HODNTD1\\0"; u32 section count; per section: u32 id, u32 byte length, its bytes (unknown ids skipped; a
  second section 1 or 2 turns the feature off, a second art section 3..15 the art)
   1 pair menu MP     100 x u16, index a * 10 + b (a: 0 Mercury, 1..9 venus_item order; b: the Attribute card)
   2 Item Crash cost  7 x f32 in Dana's CrashFamily order (kCrashCost), each 0..999
   3 constants        14 x u32 (CONSTANTS order) then kSummonOpacity f32: 60 bytes
   4 kBodyTintable    kBaseFrames x u8          5 kBodyEffects  kBaseFrames x u32 (0xFFFFFFFF none)
   6 SalamanderBody   u32 n, n x u32
   7 pose lists       u32 count; per list u32 id (1..28, POSE_LISTS order), u32 n (1..4096), n x (u32 frame, u32 ticks)
   8 kAllPoses        n x (u32 frame, u32 ticks)
   9 kAllSequences    n x (u32 offset, u32 count, u32 ticks)
  10 kAllFx           rows x 16 u32           11 kAllBody   rows x 16 u32
  12 kWindSlashes[3][4][4] then kWindChargeFrames[4]: 52 u32
  13 kSummonEffects[10] then kMovingShieldFrames[3]: 13 u32
  14 kBlackDogAuraBounds  n x 4 i32 (the raw bounds: the runtime takes 1 off top and bottom itself)
  15 kSummonCores[10][448] x (u32 frame, i32 x, i32 y, u32 sx, u32 sy): 89600 bytes (frame 0: no core that tick)
Sections 3-15 are Dana's generated tables, read from report["proxy"] under his names. Sections 1-2 are his balance
data (not game data), kept here as constants (PAIR_MENU_MP, CRASH_COST) with where each comes from.

nathan-dss.txt is "key number" lines (decimal, "#" comments), keys as nathan.h kKeys with ready()'s ranges; every
key defaults to Dana's value except pair_text_first, whose high byte is the text bank of the package the Mod Loader
put the pair texts in (package x 4, as chapterpack.text_bank): give it, or make it with pair_text_first(package).
The other required keys (vtable, character, item ids, Martial Art) default to Dana's numbers; a loader that puts
things elsewhere passes its own.

Standard library only.
"""
import math
import struct

__all__ = ["NathanDssError", "data_bytes", "read_data", "settings_text", "parse_settings", "pair_text_first",
           "MAGIC", "CONSTANTS", "POSE_LISTS", "PAIR_MENU_MP", "CRASH_COST", "SETTINGS", "NONE", "CORE_ROWS",
           "CORE_TICKS", "MAX_FILE"]

MAGIC = b"HODNTD1\0"
NONE = 0xFFFFFFFF
CORE_ROWS, CORE_TICKS = 10, 448                   # nathan.h kSummonCoreRows, kSummonCoreTicks
MAX_FILE = 1 << 22                                # (read_data(): the file is read up to 4 MB)
MAX_LIST = 4096                                   # (art_section() case 7: a longer pose list is refused)
U32, I32 = (0, 0xFFFFFFFF), (-0x80000000, 0x7FFFFFFF)

# section 3's 14 u32, in nathan.h's enum order (kCBaseFrames .. kCSummonEffectFrames), under Dana's names
CONSTANTS = ("kBaseFrames", "kGoldPalette", "kWhitePalette", "kCostumePalette", "kGoldLevels", "kWhiteLevels",
             "kCastSlot", "kAllDssFirst", "kAllDssBodyFirst", "kAllDssEnd", "kSalamanderArtFirst", "kCardArtFirst",
             "kSummonBeamFrame", "kSummonEffectFrames")
# section 7's lists: id = position + 1 (nathan.h kListJupiterFire = 1 .. kListBlackDogAura = 28)
POSE_LISTS = ("kJupiterFire", "kDianaFire", "kApolloBomb", "kApolloBlast", "kSaturnBat", "kSaturnBatAttack",
              "kSaturnFire", "kNeptuneFire", "kFireImpact", "kApolloBody", "kCrashBody", "kMarsBody0", "kMarsFire0",
              "kMarsBody1", "kMarsFire1", "kMarsBody2", "kMarsFire2", "kCrashKnife", "kCrashAxe", "kCrashCross",
              "kCrashBible", "kCrashJavelin", "kCrashHoly", "kCrashRock", "kSummonEnter", "kSummonFloat",
              "kSummonExit", "kBlackDogAura")

# Dana's kPairMenuMp (his generated nathan_dss_menu.h, which his repo does not hold): nathan_cards.py:216-231 takes
# each pair description's "n MP/unit" (lines 163-207: Mercury COSTS line 72, the venus tuple line 163, the i == 0 and
# special texts 177-187, Uranus 190, the per-action tuples 201-207), scales it by nathan_dss_balance.py:7-14
# (config/nathan_dss_balance.json "scale" 0.25: per-use costs max(1, ceil(v / 4)), per-second v / 4 unrounded) and
# shows max(1, floor(x + .5)), 0 for a text without one (Pluto + Salamander: the Item Crash cost instead; Pluto +
# Manticore). Rows: Mercury, Venus, Jupiter, Mars, Diana, Apollo, Neptune, Saturn, Uranus, Pluto; columns Salamander
# .. Black Dog. test_nathan_dss_data.py derives it again from his files.
PAIR_MENU_MP = (
    2, 1, 2, 2, 2, 2, 3, 3, 5, 10,         # Mercury (MP/swing)
    1, 1, 1, 4, 1, 1, 1, 4, 2, 2,          # Venus (MP/sec)
    1, 1, 4, 1, 2, 1, 1, 1, 2, 2,          # Jupiter (MP/sec)
    2, 1, 3, 1, 3, 2, 4, 4, 8, 8,          # Mars (MP/attack)
    8, 16, 24, 4, 4, 4, 32, 3, 12, 8,      # Diana (MP/use)
    5, 5, 10, 8, 15, 3, 15, 20, 20, 30,    # Apollo (MP/cast)
    1, 1, 1, 1, 1, 1, 1, 1, 1, 1,          # Neptune (MP/sec)
    1, 1, 1, 1, 2, 2, 2, 4, 8, 1,          # Saturn (MP/attack)
    40, 30, 25, 25, 50, 20, 25, 50, 25, 25,  # Uranus (MP/cast)
    0, 1, 1, 2, 2, 0, 1, 1, 5, 1,          # Pluto (MP/sec; Salamander: Item Crash, Manticore: none)
)
# Dana's kCrashCost (his generated nathan_dss_balance.h): nathan_dss_balance.py:25-27 writes cost(v) of
# config/nathan_dss_balance.json cotm_costs "Crash" (lines 85-93: 40, 60, 80, 100, 60, 80, 60) = max(1, ceil(v / 4)),
# in the list's order, which is his CrashFamily index (nathan_projectiles_guest.h:200 kCrashCost[family]).
CRASH_COST = (10.0, 15.0, 20.0, 25.0, 15.0, 20.0, 15.0)

# nathan-dss.txt: (key, Dana's value, minimum, maximum, whole number, required, what, where Dana's value is), in
# nathan.h kKeys order with ready()'s ranges. Paths are Dana's mods/nathan/.
SETTINGS = (
    ("player_vtable", 0x836C28E8, 0x80000000, 0x9FFFFFFF, True, True, "Nathan's player vtable",
     "src/nathan_dss_state.h:10 kVtable"),
    ("character_id", 12, 1, 16, True, True, "his character number (save slots)",
     "src/nathan_dss_damage.cpp:493 save + 0x28 + 11 * 15 * 4 (character 12); mod.json:5"),
    ("whip_item", 0xC4, 1, 65535, True, True, "the Hunter Whip's item id", "src/nathan_dss_state.h:11 kWhip"),
    ("mercury_item", 0x6CD, 1, 65535, True, True, "the Mercury card's item id", "src/nathan_dss_state.h:11 kMercury"),
    ("venus_item", 0x6D9, 1, 65535, True, True,
     "the first of the nine other Action cards (Venus, Jupiter, Mars, Diana, Apollo, Neptune, Saturn, Uranus, Pluto)",
     "src/nathan_dss_state.h:11 kVenus"),
    ("salamander_item", 0x6CE, 1, 65535, True, True, "the first of the ten Attribute cards",
     "src/nathan_dss_state.h:11 kSalamander"),
    ("pair_text_first", 0x440E0000 + 20, 0, 0xFFFFFF9B, True, True,
     "the text id of pair (Mercury, Salamander)'s description; high byte = the package x 4",
     "src/nathan_dss_damage.cpp:497 0x440E0000u + 20 (package 17)"),
    ("martial_art", 11, 11, 63, True, True, "the Tackle's Martial Art index (item 0x8AD + it)",
     "tools/nathan_dss_balance.py:30 kTackleArt=11"),
    ("net_tag_a", 0x4E41, 0, 65535, True, False, "the online event tag a (\"NA\")", "src/nathan_dss_guest.h:84"),
    ("net_tag_b", 0x5448, 0, 65535, True, False, "the online event tag b (\"TH\")", "src/nathan_dss_guest.h:84"),
    ("bonus_at_max", 2.0, 1, 10, False, False, "a stat bonus's growth at pair level 9",
     "config/nathan_dss_balance.json:10"),
    ("mastery_bonus", 0.2, 0, 10, False, False, "Pluto + Mandragora's extra sub-weapon mastery",
     "src/nathan_dss_damage.cpp:736-737 (one fifth of each award)"),
    ("heart_mp_multiplier", 2.0, 1, 10, False, False, "Venus + Manticore's heart MP",
     "src/nathan_dss_damage.cpp:141 f1 *= 2"),
    ("whip_weapon", 0x91, 1, 65535, True, False, "the Hunter Whip's weapon row (weapon +0x88)",
     "src/nathan_dss_damage.cpp:152 0x91"),
    ("card_render_list", 6, 0, 10, True, False, "the Card Swap cards' render list (the game has 11)",
     "src/nathan_dss_damage.cpp:242 kCardList"),
    ("card_depth", 60000.0, 0, 1e6, False, False, "the Card Swap cards' depth", "src/nathan_dss_damage.cpp:241 kCardDepth"),
    ("healing_at_max", 2.0, 1, 10, False, False, "a DSS heal's growth at pair level 9",
     "config/nathan_dss_balance.json:9"),
)
REQUIRED = tuple(s[0] for s in SETTINGS if s[5])


class NathanDssError(ValueError):
    pass


def _need(cond, what):
    if not cond:
        raise NathanDssError(what)


def _is_int(v):
    return isinstance(v, int) and not isinstance(v, bool)


def _is_number(v):
    try:
        return (isinstance(v, (int, float)) and not isinstance(v, bool)) and math.isfinite(v)
    except OverflowError:   # (an int too large for a float)
        return False


def _f32(v):
    return struct.unpack("<f", struct.pack("<f", v))[0]


# ------------------------------------------------------------------------------------------------ settings

def pair_text_first(package, first=20):
    """The text id of pair (Mercury, Salamander)'s description: text bank (package x 4) << 24 | table 14 << 16 | its
    index (Dana's 20 card texts come first: nathan_cards.py TACKLE_DESCRIPTION_INDEX 120 = 20 + 100). Dana's package
    17 gives 0x440E0014. Above 63 the bank is chapterpack.wide_bank's (only on a game with "wide-text-banks")."""
    from . import chapterpack
    top = chapterpack.TEXT_PACKAGES
    _need(_is_int(package) and 0 <= package <= top, "package must be a whole number in 0..%d, not %r" % (top, package))
    _need(_is_int(first) and 0 <= first <= 0xFFFF - 99, "first must be a whole number in 0..65436")
    return chapterpack.wide_bank(package) | 0x0E << 16 | first


def _decimal(v):
    """A plain decimal glyphs.h parse_number() reads ([+-]digits[.digits], at most 18 digits, no exponent)."""
    if v == int(v):
        return str(int(v))
    return ("%.6f" % float(v)).rstrip("0").rstrip(".") or "0"


def _clash(v):
    """ready(): the whip, Mercury, the nine Action and the ten Attribute card ids must not overlap."""
    def inside(x, first, n):
        return first <= x < first + n
    return inside(v["mercury_item"], v["venus_item"], 9) or inside(v["mercury_item"], v["salamander_item"], 10) or \
        inside(v["whip_item"], v["venus_item"], 9) or inside(v["whip_item"], v["salamander_item"], 10) or \
        v["whip_item"] == v["mercury_item"] or inside(v["venus_item"], v["salamander_item"], 10) or \
        inside(v["salamander_item"], v["venus_item"], 9)


def settings_text(pair_text_first, **values):
    """nathan-dss.txt ("key number" lines, "#" comments, decimal point): pair_text_first (required: see
    pair_text_first()) and every other key at Dana's value unless given. Ranges and whole-number rules are
    nathan.h ready()'s; overlapping card/whip ids are refused as ready() refuses them. A number the 6-decimal text
    does not hold exactly (1e-7 would be "0", 1.0000004 "1") is refused rather than rounded, and the range is checked
    again on the text as the proxy reads it (glyphs.h parse_number())."""
    known = {k for k, *_ in SETTINGS}
    _need(not set(values) - known, "unknown settings: %s" % sorted(set(values) - known))
    values = dict(values, pair_text_first=pair_text_first)
    out = {}
    lines = ["# Nathan's DSS (HoD proxy feature nathan-dss): written by the Mod Loader"]
    for key, dana, lo, hi, whole, required, what, _where in SETTINGS:
        v = values.get(key, dana)
        _need(_is_number(v) and lo <= v <= hi, "%s must be a %s in %s..%s, not %r" % (
            key, "whole number" if whole else "number", _decimal(lo), _decimal(hi), v))
        _need(not whole or v == int(v), "%s must be a whole number" % key)
        text = _decimal(v)
        _need(float(text) == v, "%s is %r, which the file's 6 decimals would write as %s: give a number they hold"
              % (key, v, text))
        read = _parse_number(text)
        _need(read is not None and not read[1] and lo <= read[0] <= hi,
              "%s written as %s is not in %s..%s as the proxy reads it" % (key, text, _decimal(lo), _decimal(hi)))
        out[key] = read[0]
        lines.append("# %s%s (Dana: %s)" % (what, ", required" if required else "", _decimal(dana)))
        lines.append("%s %s" % (key, text))
    _need(not _clash(out), "the whip, Mercury, the Action and the Attribute card ids overlap (the proxy tells them "
          "apart by id alone)")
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


_C_SPACE = " \t\n\v\f\r"   # (C isspace() in the "C" locale: what sscanf's %s and " " skip)
LINE_BYTES = 512            # (glyphs.h read_settings(): char line[512] for fgets)


def _fgets(data):
    """glyphs.h read_settings()'s fgets(line, 512, f) loop over the file's bytes: pieces of at most 511 bytes, each
    ending after an LF or where the 511 run out (a longer line is read as several), cut at a NUL as C strings are."""
    at = 0
    while at < len(data):
        lf = data.find(b"\n", at, at + LINE_BYTES - 1)
        end = lf + 1 if lf >= 0 else min(at + LINE_BYTES - 1, len(data))
        yield data[at:end].split(b"\0", 1)[0]
        at = end


def _key_and_rest(p):
    """sscanf(p, "%63s %n", key, &n) == 1 && n > 0 (glyphs.h read_settings()): (key, the text at n) or None. %s skips
    leading C whitespace then takes at most 63 other characters; " " then skips any C whitespace."""
    i = 0
    while i < len(p) and p[i] in _C_SPACE:
        i += 1
    j = i
    while j < len(p) and j - i < 63 and p[j] not in _C_SPACE:
        j += 1
    if j == i:
        return None   # (sscanf returns EOF: no key)
    k = j
    while k < len(p) and p[k] in _C_SPACE:
        k += 1
    return p[i:j], p[k:]


def parse_settings(text):
    """nathan.h ready() over glyphs.h read_settings()/need()/opt(): ({key: value used}, [log lines]). A missing or
    bad required key, or overlapping ids, raises NathanDssError (the proxy turns the feature off); a bad optional key
    falls back to Dana's value with a log line, as the proxy does. Bytes are the file; a str is taken as its UTF-8.
    Lines are read as glyphs.h:144-158 reads them: 512-byte fgets pieces (_fgets), a UTF-8 BOM skipped on the first,
    leading spaces/tabs skipped, "#", empty and CR/LF-only pieces skipped, sscanf "%63s %n" (_key_and_rest), then
    parse_number() and only spaces, tabs, CR and LF after it. Values are as the proxy keeps them: the whole-number
    keys as read, the fractional keys (bonus_at_max, mastery_bonus, heart_mp_multiplier, card_depth, healing_at_max;
    nathan.h ready() casts them to float) rounded to f32, Dana's defaults included (mastery_bonus 0.2 is
    0.20000000298023224)."""
    _need(isinstance(text, (str, bytes, bytearray)), "nathan-dss.txt must be text or bytes, not %s"
          % type(text).__name__)
    try:
        data = bytes(text) if isinstance(text, (bytes, bytearray)) else text.encode("utf-8")
    except UnicodeEncodeError as e:   # (a lone surrogate has no UTF-8)
        raise NathanDssError("nathan-dss.txt is not valid text (%s)" % e) from None
    keys = [k for k, *_ in SETTINGS]
    have, log = {}, []
    for n, piece in enumerate(_fgets(data)):
        if n == 0 and piece.startswith(b"\xef\xbb\xbf"):   # (memcmp on the first piece's bytes)
            piece = piece[3:]
        p = piece.decode("latin-1").lstrip(" \t")
        if not p or p[0] in "#\r\n":
            continue
        kr = _key_and_rest(p)
        got = _parse_number(kr[1]) if kr else None
        if got is None or got[1].lstrip(" \t\r\n"):
            log.append("settings line %r is not \"key number\" (ignored)" % p[:40])
            continue
        key = kr[0]
        if key in keys:
            have[key] = got[0]
        else:
            log.append("settings key %s is not known here (ignored)" % key)
    out = {}
    for key, dana, lo, hi, whole, required, _what, _where in SETTINGS:
        v = have.get(key)
        ok = v is not None and lo <= v <= hi and (not whole or v == math.floor(v))
        if required:
            _need(ok, "settings key %s is missing or not %s in %s..%s: the feature does nothing"
                  % (key, "a whole number" if whole else "a number", _decimal(lo), _decimal(hi)))
            out[key] = v
        else:
            if v is not None and not ok:   # (glyphs.h opt(): its log line, %g as C prints it)
                log.append("settings key %s is not %s in %g..%g: its default is used"
                           % (key, "a whole number" if whole else "a number", lo, hi))
            v = v if ok else dana
            out[key] = v if whole else _f32(v)
    _need(not _clash(out), "settings: the whip, Mercury, the Action and the Attribute card ids overlap: the feature "
          "does nothing")
    return out, log


# ------------------------------------------------------------------------------------------------ the data file

def _ints(v, what, lo_hi=U32, n=None):
    """A list of whole numbers in a range (n entries when given) -> list."""
    _need(isinstance(v, (list, tuple)), "%s is not a list" % what)
    _need(n is None or len(v) == n, "%s has %d entries, not %s" % (what, len(v), n))
    lo, hi = lo_hi
    for k, x in enumerate(v):
        _need(_is_int(x) and lo <= x <= hi, "%s[%d] is %r, not a whole number in %d..%d" % (what, k, x, lo, hi))
    return list(v)


def _rows(v, what, width, lo_hi=U32, n=None):
    _need(isinstance(v, (list, tuple)), "%s is not a list" % what)
    _need(n is None or len(v) == n, "%s has %d rows, not %s" % (what, len(v), n))
    return [_ints(r, "%s[%d]" % (what, k), lo_hi, width) for k, r in enumerate(v)]


def _get(proxy, name):
    _need(name in proxy, "report[\"proxy\"] has no %s" % name)
    return proxy[name]


def _art_sections(proxy):
    """report["proxy"] -> {section id: bytes} for 3-15, every shape and range checked."""
    _need(isinstance(proxy, dict), "report[\"proxy\"] is not a dict")
    c = {}
    for name in CONSTANTS:
        v = _get(proxy, name)
        _need(_is_int(v) and 0 <= v <= U32[1], "%s is %r, not a whole number in 0..4294967295" % (name, v))
        c[name] = v
    opacity = _get(proxy, "kSummonOpacity")
    _need(_is_number(opacity) and 0 <= opacity <= 1, "kSummonOpacity is %r, not a number in 0..1" % (opacity,))
    s = {3: struct.pack("<14I", *(c[n] for n in CONSTANTS)) + struct.pack("<f", opacity)}
    tint = _get(proxy, "kBodyTintable")
    _need(isinstance(tint, (list, tuple)) and all(isinstance(x, (bool, int)) and x in (0, 1) for x in tint),
          "kBodyTintable is not a list of true/false")
    s[4] = bytes(int(x) for x in tint)
    effects = _ints(_get(proxy, "kBodyEffects"), "kBodyEffects")
    s[5] = struct.pack("<%dI" % len(effects), *effects)
    sal = _ints(_get(proxy, "SalamanderBody"), "SalamanderBody")
    s[6] = struct.pack("<I%dI" % len(sal), len(sal), *sal)
    lists = bytearray(struct.pack("<I", len(POSE_LISTS)))
    for i, name in enumerate(POSE_LISTS):
        poses = _rows(_get(proxy, name), name, 2)
        _need(1 <= len(poses) <= MAX_LIST, "%s has %d poses (1..%d)" % (name, len(poses), MAX_LIST))
        lists += struct.pack("<II", i + 1, len(poses)) + b"".join(struct.pack("<II", *p) for p in poses)
    s[7] = bytes(lists)
    s[8] = b"".join(struct.pack("<II", *p) for p in _rows(_get(proxy, "kAllPoses"), "kAllPoses", 2))
    s[9] = b"".join(struct.pack("<III", *q) for q in _rows(_get(proxy, "kAllSequences"), "kAllSequences", 3))
    for sid, name in ((10, "kAllFx"), (11, "kAllBody")):
        s[sid] = b"".join(struct.pack("<16I", *r) for r in _rows(_get(proxy, name), name, 16))
    wind = _get(proxy, "kWindSlashes")
    _need(isinstance(wind, (list, tuple)) and len(wind) == 3, "kWindSlashes is not [3][4][4]")
    wind = [x for k, w in enumerate(wind) for r in _rows(w, "kWindSlashes[%d]" % k, 4, n=4) for x in r]
    s[12] = struct.pack("<52I", *wind, *_ints(_get(proxy, "kWindChargeFrames"), "kWindChargeFrames", n=4))
    s[13] = struct.pack("<13I", *_ints(_get(proxy, "kSummonEffects"), "kSummonEffects", n=10),
                        *_ints(_get(proxy, "kMovingShieldFrames"), "kMovingShieldFrames", n=3))
    s[14] = b"".join(struct.pack("<4i", *b) for b in _rows(_get(proxy, "kBlackDogAuraBounds"), "kBlackDogAuraBounds",
                                                           4, I32))
    cores = _get(proxy, "kSummonCores")
    _need(isinstance(cores, (list, tuple)) and len(cores) == CORE_ROWS, "kSummonCores is not [10][448]")
    out = bytearray()
    for i, row in enumerate(cores):
        _need(isinstance(row, (list, tuple)) and len(row) == CORE_TICKS, "kSummonCores[%d] is not 448 ticks" % i)
        for t, core in enumerate(row):
            what = "kSummonCores[%d][%d]" % (i, t)
            _need(isinstance(core, (list, tuple)) and len(core) == 5, "%s is not (frame, x, y, sx, sy)" % what)
            _ints(core[:1], what + " frame")
            _ints(core[1:3], what + " x/y", I32)
            _ints(core[3:], what + " sx/sy")
            out += struct.pack("<IiiII", *core)
    s[15] = bytes(out)
    return s


def _menu_sections(menu_mp, crash_cost):
    mp = _ints(menu_mp, "the pair menu MP", (0, 0xFFFF), 100)
    _need(isinstance(crash_cost, (list, tuple)) and len(crash_cost) == 7, "the Item Crash costs are not 7 numbers")
    for k, v in enumerate(crash_cost):
        # (a cost past f32 would not pack: the range on the number itself first, then at the f32 the proxy reads)
        _need(_is_number(v) and -1 < v < 1000 and 0 <= _f32(v) <= 999,
              "Item Crash cost %d is %r, not a number in 0..999" % (k, v))
    return {1: struct.pack("<100H", *mp), 2: struct.pack("<7f", *crash_cost)}


def data_bytes(proxy, menu_mp=PAIR_MENU_MP, crash_cost=CRASH_COST):
    """nathan-dss.dat: sections 1-15 in id order from report["proxy"] (cotm_dss_art.build) and the balance numbers.
    Everything nathan.h read_data()/art_check() would refuse is refused here (NathanDssError), and the bytes are read
    back with read_data() and compared before they are returned."""
    sections = _menu_sections(menu_mp, crash_cost)
    sections.update(_art_sections(proxy))
    out = bytearray(MAGIC + struct.pack("<I", len(sections)))
    for sid in sorted(sections):
        out += struct.pack("<II", sid, len(sections[sid])) + sections[sid]
    _need(len(out) <= MAX_FILE, "nathan-dss.dat would be %d bytes (the proxy reads 4 MB at most)" % len(out))
    got = read_data(bytes(out))
    _need(got["art"] is not None, "the proxy would draw no DSS art: %s" % got["art_why"])
    a, p = got["art"], proxy
    wrote = {"menu_mp": list(menu_mp), "crash_cost": [_f32(v) for v in crash_cost],
             "c": [p[n] for n in CONSTANTS], "summon_opacity": _f32(p["kSummonOpacity"]),
             "tintable": [int(x) for x in p["kBodyTintable"]], "effects": p["kBodyEffects"],
             "salamander": sorted(p["SalamanderBody"]),
             "lists": {i + 1: p[n] for i, n in enumerate(POSE_LISTS)}, "all_poses": p["kAllPoses"],
             "seqs": p["kAllSequences"], "fx": p["kAllFx"], "body": p["kAllBody"],
             "wind": [x for w in p["kWindSlashes"] for r in w for x in r], "wind_charge": p["kWindChargeFrames"],
             "summon_effects": p["kSummonEffects"], "shield": p["kMovingShieldFrames"],
             "aura_bounds": p["kBlackDogAuraBounds"], "cores": [c for row in p["kSummonCores"] for c in row]}
    back = dict({k: v for k, v in a.items() if k != "have"}, menu_mp=got["menu_mp"], crash_cost=got["crash_cost"])
    differ = sorted(k for k in set(wrote) | set(back) if _plain(wrote.get(k)) != _plain(back.get(k)))
    _need(not differ and a["have"] == set(range(3, 16)),
          "nathan-dss.dat does not read back as written (%s)" % ", ".join(differ or ["sections"]))
    return bytes(out)


def _plain(v):
    """Tuples as lists, all the way down (for comparing what was written with what reads back)."""
    if isinstance(v, (list, tuple)):
        return [_plain(x) for x in v]
    if isinstance(v, dict):
        return {k: _plain(x) for k, x in v.items()}
    return int(v) if isinstance(v, bool) else v


def _u32(d, o):
    return struct.unpack_from("<I", d, o)[0]


def _art_section(a, sid, p):
    """nathan.h art_section(): one art section into a -> None, or why it is refused."""
    n = len(p)
    if 3 <= sid <= 15 and sid in a["have"]:   # (nathan.h:177: a second copy of one read whole turns the art off)
        return "an art section is there twice"
    if sid == 3:
        if n != 60:
            return "section 3 is not 60 bytes"
        a["c"] = list(struct.unpack_from("<14I", p))
        a["summon_opacity"] = struct.unpack_from("<f", p, 56)[0]
    elif sid == 4:
        a["tintable"] = list(p)
    elif sid == 5:
        if n % 4:
            return "section 5 is not whole u32s"
        a["effects"] = list(struct.unpack("<%dI" % (n // 4), p))
    elif sid == 6:
        if not (n >= 4 and (n - 4) % 4 == 0 and _u32(p, 0) == (n - 4) // 4):
            return "section 6's count does not fit"
        a["salamander"] = sorted(struct.unpack_from("<%dI" % _u32(p, 0), p, 4))
    elif sid == 7:
        if n < 4:
            return "section 7 is empty"
        at = 4
        for _ in range(_u32(p, 0)):
            if at + 8 > n:
                return "section 7 ends inside a list header"
            lid, count = _u32(p, at), _u32(p, at + 4)
            at += 8
            if not (1 <= lid < 29 and 1 <= count <= MAX_LIST and count * 8 <= n - at):
                return "section 7 has a bad list"
            a["lists"][lid] = [struct.unpack_from("<II", p, at + 8 * k) for k in range(count)]
            at += 8 * count
    elif sid == 8:
        if n % 8:
            return "section 8 is not whole poses"
        a["all_poses"] = [struct.unpack_from("<II", p, 8 * k) for k in range(n // 8)]
    elif sid == 9:
        if n % 12:
            return "section 9 is not whole sequences"
        a["seqs"] = [struct.unpack_from("<III", p, 12 * k) for k in range(n // 12)]
    elif sid in (10, 11):
        if n % 64:
            return "section 10/11 is not whole rows of 16"
        a["fx" if sid == 10 else "body"] = [list(struct.unpack_from("<16I", p, 64 * k)) for k in range(n // 64)]
    elif sid == 12:
        if n != 52 * 4:
            return "section 12 is not 52 u32s"
        v = struct.unpack("<52I", p)
        a["wind"], a["wind_charge"] = list(v[:48]), list(v[48:])
    elif sid == 13:
        if n != 13 * 4:
            return "section 13 is not 13 u32s"
        v = struct.unpack("<13I", p)
        a["summon_effects"], a["shield"] = list(v[:10]), list(v[10:])
    elif sid == 14:
        if n % 16:
            return "section 14 is not whole bounds"
        a["aura_bounds"] = [struct.unpack_from("<4i", p, 16 * k) for k in range(n // 16)]
    elif sid == 15:
        if n != CORE_ROWS * CORE_TICKS * 20:
            return "section 15 is not 10 x 448 cores"
        a["cores"] = [struct.unpack_from("<IiiII", p, 20 * k) for k in range(CORE_ROWS * CORE_TICKS)]
    else:
        return None
    a["have"].add(sid)
    return None


def _art_check(a):
    """nathan.h art_check() -> None, or why the proxy draws no DSS art."""
    if any(s not in a["have"] for s in range(3, 16)):
        return "an art section is missing"
    c = dict(zip(CONSTANTS, a["c"]))
    end = c["kAllDssEnd"]

    def frame_ok(f):
        return f < end   # (the proxy's sums are 64-bit, nathan.h:271-278/303: they never wrap, nor here)
    gold_top, white_top = c["kGoldPalette"] + c["kGoldLevels"], c["kWhitePalette"] + c["kWhiteLevels"]
    op = a["summon_opacity"]
    if not (0 < end < 65536 and c["kBaseFrames"] and c["kBaseFrames"] <= end and
            c["kAllDssFirst"] <= c["kAllDssBodyFirst"] <= end and 1 <= c["kGoldLevels"] <= 255 and
            1 <= c["kWhiteLevels"] <= 255 and gold_top <= 256 and white_top <= 256 and
            c["kCostumePalette"] + max(gold_top, white_top) <= 256 and
            1 <= c["kSummonEffectFrames"] <= CORE_TICKS and frame_ok(c["kSummonBeamFrame"]) and
            frame_ok(c["kCardArtFirst"] + 39) and math.isfinite(op) and 0 <= op <= 1):
        return "section 3's numbers are out of range"
    if len(a["tintable"]) != c["kBaseFrames"] or len(a["effects"]) != c["kBaseFrames"]:
        return "sections 4/5 are not kBaseFrames long"
    if any(f != NONE and not frame_ok(f) for f in a["effects"]):
        return "a body effect frame is outside the sprite"
    if not all(frame_ok(f) for f in a["salamander"]):
        return "a Salamander body frame is outside the sprite"
    for lid in range(1, 29):
        if not a["lists"].get(lid):
            return "a pose list is missing"
        if not all(frame_ok(f) for f, _t in a["lists"][lid]):
            return "a pose list frame is outside the sprite"
    if not all(frame_ok(f) for f, _t in a["all_poses"]):
        return "a kAllPoses frame is outside the sprite"
    if any(cnt and off + cnt > len(a["all_poses"]) for off, cnt, _t in a["seqs"]):
        return "a sequence runs past kAllPoses"
    if not all(frame_ok(f) for f in a["wind"]):
        return "a wind frame is outside the sprite"
    if not all(frame_ok(f) for f in a["wind_charge"]):
        return "a wind charge frame is outside the sprite"
    if not all(frame_ok(f + c["kSummonEffectFrames"] - 1) for f in a["summon_effects"]):
        return "a summon effect runs outside the sprite"
    if not all(frame_ok(f) for f in a["shield"]):
        return "a moving shield frame is outside the sprite"
    if len(a["aura_bounds"]) < len(a["lists"][28]) or len(a["lists"][28]) < 7:
        return "the Black Dog aura needs 7 poses and their bounds"
    if any(f and not frame_ok(f) for f, *_ in a["cores"]):
        return "a summon core frame is outside the sprite"
    return None


def read_data(b):
    """nathan.h read_data() on nathan-dss.dat bytes -> {"menu_mp", "crash_cost", "art" (None when the proxy would
    draw no DSS art), "art_why"}. What makes the proxy turn the whole feature off raises NathanDssError."""
    _need(isinstance(b, (bytes, bytearray, memoryview)), "nathan-dss.dat must be bytes, not %s" % type(b).__name__)
    d = bytes(b)[:MAX_FILE]
    _need(len(d) >= 12 and d[:8] == MAGIC, "nathan-dss.dat is not a HODNTD1 file: the feature does nothing")
    at, cfg, art_bad = 12, {}, None
    a = {"have": set(), "lists": {}}
    for _ in range(_u32(d, 8)):
        _need(at + 8 <= len(d), "nathan-dss.dat ends inside its section table: the feature does nothing")
        sid, n = _u32(d, at), _u32(d, at + 4)
        at += 8
        _need(n <= len(d) - at, "nathan-dss.dat section %d runs past the file: the feature does nothing" % sid)
        p = d[at:at + n]
        # (nathan.h:334-335: a second section 1 or 2 turns the whole feature off)
        _need(not (sid == 1 and "menu_mp" in cfg) and not (sid == 2 and "crash_cost" in cfg),
              "nathan-dss.dat has section %d twice: the feature does nothing" % sid)
        if sid == 1:
            _need(n == 200, "nathan-dss.dat section 1 is %d bytes, not 200" % n)
            cfg["menu_mp"] = list(struct.unpack("<100H", p))
        elif sid == 2:
            _need(n == 28, "nathan-dss.dat section 2 is %d bytes, not 28" % n)
            costs = list(struct.unpack("<7f", p))
            for k, v in enumerate(costs):
                _need(math.isfinite(v) and 0 <= v <= 999, "nathan-dss.dat crash cost %d is not in 0..999" % k)
            cfg["crash_cost"] = costs
        elif 3 <= sid <= 15:
            why = _art_section(a, sid, p)
            if why:
                art_bad = why
        at += n
    _need("menu_mp" in cfg and "crash_cost" in cfg, "nathan-dss.dat lacks section %d: the feature does nothing"
          % (2 if "menu_mp" in cfg else 1))
    if not art_bad:
        art_bad = _art_check(a)
    return dict(cfg, art=None if art_bad else a, art_why=art_bad)
