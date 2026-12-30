"""Selftest of hodlib/sotn_familiars.py: familiars.dat (the proxy's old familiar feature data; the frame map of the Lua Familiars'
art.json comes from the same recipe) and familiars.txt (the compiled feature's settings file).

  .venv/Scripts/python.exe -I tools/hodlib/test_sotn_familiars.py

Synthetic tests always run: packing and every check of the proxy's parse_art() (mirrored check for check), the
builder's own stricter checks and the settings text and its read-back through a copy of the proxy's settings reader
(the compiled familiars.h was deleted in K7, so the layout/range check against its source is gone). If the player's own
"Castlevania - Symphony of the Night (USA).chd" is in the repository root and the dev game's data folder exists
(recomps/gamefiles/assets/data or HOD_GAME_DATA), the disc tests build the file twice (deterministic), check it
against the frame map hodlib/sotn_sprites.familiars() gives, and, when the game's input files are the TU2 ones, against
the sha256 of Dana's alucard_familiar_art.h packed. HOD_FAMILIARS_DANA (Dana's installer resources
SOURCE_AND_LICENSES.zip, or a folder holding alucard_familiar_art.h / alucard_familiar_balance.h) additionally compares
every value with Dana's generated headers. Nothing is written anywhere. The synthetic numbers are made up.
"""
import hashlib
import os
import re
import struct
import sys
import time
import zipfile

TOOLS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REPO = os.path.dirname(TOOLS)
sys.path.insert(0, TOOLS)
from hodlib import sotn_familiars as sf  # noqa: E402
from hodlib import gamefiles  # noqa: E402
from hodlib import sotn_sprites as ss  # noqa: E402

DISC = os.path.join(REPO, "Castlevania - Symphony of the Night (USA).chd")
GAME_DATA = os.environ.get("HOD_GAME_DATA") or gamefiles.DATA
DANA = os.environ.get("HOD_FAMILIARS_DANA")
ITEMS = (0x6E3, 0x6E2, 0x6E4, 0x6E5, 0x6E6)
FAILS = []


def check(cond, what):
    print(("ok   " if cond else "FAIL ") + what)
    if not cond:
        FAILS.append(what)


def raises(fn, exc, what, words=None):
    try:
        fn()
    except exc as e:
        check(words is None or words in str(e), "%s (%s)" % (what, e))
        return
    check(False, what + " (no error)")


# ------------------------------------------------------------------------------------------------ synthetic art

def small_map():
    """A made-up frame map in sotn_sprites.familiars()'s shape: animations 4, 14, 18 and 20 (20 goes to 4)."""
    part_frame = [0] * 126
    for k, part in enumerate((2, 3, 7, 50, 125)):
        part_frame[part] = 900 + k
    steps = [[3, 2], [3, 3], [0, 0],          # 4: loop
             [5, 7], [1, 1], [-1, 0],         # 14: hold (part 1 is blank: no frame needed)
             [2, 50], [-2, 20],               # 18: go to 20
             [4, 125], [-2, 4]]               # 20: go to 4
    starts = [0xFFFF] * 46
    starts[4], starts[14], starts[18], starts[20] = 0, 3, 6, 8
    return {"GhostFirstFrame": 700, "GhostOrbFrame": 720, "BatFirstFrame": 721, "DemonFirstFrame": 731,
            "SwordFirstFrame": 748, "SwordUpgradedFrame": 749, "SwordTrailFrame": 750, "FaeriePartFrame": part_frame,
            "FaerieSteps": steps, "FaerieAnimStart": starts, "Pages": 4, "Frames": [700, 904]}


def small_art():
    return sf.art_from_frame_map(small_map())


def patched(blob, at, fmt, value):
    b = bytearray(blob)
    struct.pack_into(fmt, b, at, value)
    return bytes(b)


def test_format():
    art = small_art()
    blob = sf.pack(art)
    check(len(blob) == 388 + 4 * 10 and sf.HEAD_SIZE == 388, "pack: 388-byte head + 4 bytes a step (%d)" % len(blob))
    check(blob[:8] == b"HODFMD1\0" and struct.unpack_from("<I", blob, 8)[0] == 1, "pack: magic and version 1")
    check(struct.unpack_from("<7I", blob, 12) == (700, 720, 721, 731, 748, 749, 750),
          "pack: the seven frame numbers at +12 in familiars.h's order")
    check(struct.unpack_from("<H", blob, 40 + 2 * 125)[0] == 904 and struct.unpack_from("<H", blob, 292 + 2 * 18)[0] == 6
          and struct.unpack_from("<I", blob, 384)[0] == 10 and struct.unpack_from("<hh", blob, 388 + 4 * 7) == (-2, 20),
          "pack: part frames at +40, starts at +292, step count at +384, steps at +388 (i16 signed)")
    back = sf.parse_data(blob)
    check(back["frames"] == art["frames"] and back["part_frame"] == art["part_frame"] and
          back["anim_start"] == art["anim_start"] and back["steps"] == art["steps"], "parse_data reads back every value")
    check(sf.pack(back) == blob, "parse_data output packs to the same bytes")

    # the proxy's checks, in its order and words
    raises(lambda: sf.parse_data(blob[:387]), sf.FamiliarsError, "proxy: shorter than the head refused", "magic")
    raises(lambda: sf.parse_data(b"HODFMD2\0" + blob[8:]), sf.FamiliarsError, "proxy: wrong magic refused", "magic")
    raises(lambda: sf.parse_data(patched(blob, 8, "<I", 2)), sf.FamiliarsError, "proxy: version 2 refused", "version")
    raises(lambda: sf.parse_data(blob + b"\0"), sf.FamiliarsError, "proxy: a byte too many refused", "step count")
    raises(lambda: sf.parse_data(blob[:-1]), sf.FamiliarsError, "proxy: a byte short refused", "step count")
    raises(lambda: sf.parse_data(patched(blob, 384, "<I", 11)), sf.FamiliarsError, "proxy: count past the file refused",
           "step count")
    big = patched(blob[:388], 384, "<I", 100001) + bytes(4 * 100001)
    raises(lambda: sf.parse_data(big), sf.FamiliarsError, "proxy: more than 100000 steps refused", "step count")
    raises(lambda: sf.parse_data(blob + bytes((4 << 20) + 4 - len(blob))), sf.FamiliarsError,
           "proxy: a file over 4 MB refused", "4 MB")
    raises(lambda: sf.parse_data(patched(blob, 292 + 2 * 30, "<H", 10)), sf.FamiliarsError,
           "proxy: a start at step_count refused", "past the steps")
    check(sf.parse_data(patched(blob, 292 + 2 * 30, "<H", 9))["anim_start"][30] == 9,
          "proxy: a start at the last step accepted (the proxy checks no more)")
    for k in (4, 14, 18):
        raises(lambda: sf.parse_data(patched(blob, 292 + 2 * k, "<H", 0xFFFF)), sf.FamiliarsError,
               "proxy: animation %d missing refused" % k, "animation %d is missing" % k)
    check(sf.parse_data(patched(blob, 292 + 2 * 20, "<H", 0xFFFF)) is not None,
          "proxy: another animation missing is not its business (the builder refuses the dangling go-to)")

    # the builder's own checks
    def bad(change, words, what):
        m = small_map()
        change(m)
        raises(lambda: sf.pack(sf.art_from_frame_map(m)), sf.FamiliarsError, "builder: " + what, words)
    bad(lambda m: m["FaerieAnimStart"].__setitem__(14, 0xFFFF), "animation 14 is missing", "animation 14 missing")
    bad(lambda m: m.pop("BatFirstFrame"), "frame map", "a frame map key missing")
    bad(lambda m: m.__setitem__("SwordTrailFrame", 0), "u32", "frame 0 refused")
    bad(lambda m: m.__setitem__("SwordTrailFrame", 1 << 32), "u32", "a frame past u32 refused")
    bad(lambda m: m["FaeriePartFrame"].__setitem__(3, 0x10000), "u16", "a part frame past u16 refused")
    bad(lambda m: m["FaerieSteps"].__setitem__(0, [0x8000, 2]), "i16", "a tick count past i16 refused")
    bad(lambda m: m["FaeriePartFrame"].__setitem__(50, 0), "part 50", "a drawn part without a frame refused")
    bad(lambda m: m["FaerieSteps"].__setitem__(7, [-2, 21]), "animation 21", "a go-to to a missing animation refused")
    bad(lambda m: m["FaerieAnimStart"].__setitem__(20, 7), "does not end", "a start inside another animation refused")
    bad(lambda m: m["FaerieAnimStart"].__setitem__(20, 6), "same step", "two animations at one step refused")
    bad(lambda m: m["FaerieAnimStart"].__setitem__(4, 1), "step 0", "no animation at step 0 refused")
    bad(lambda m: m["FaerieSteps"].append([1, 2]), "does not end", "steps after the last animation's end refused")
    bad(lambda m: m.__setitem__("Frames", [700, 903]), "last frame", "a frame past the sprite's last refused")
    bad(lambda m: m.__setitem__("FaeriePartFrame", [0] * 125), "126", "125 part frames refused")
    m = small_map()
    del m["Frames"]
    check(sf.pack(sf.art_from_frame_map(m)) == blob, "builder: the last-frame check is optional (no Frames key)")
    # (an animation must start with a step that lasts: the proxy's set_anim() plays from its ticks)
    bad(lambda m: (m["FaerieSteps"].__setitem__(8, [0, 125]), m["FaerieSteps"].pop(9)), "starts with a step of 0 ticks",
        "an animation whose first step is a loop (ticks 0) refused")
    bad(lambda m: (m["FaerieSteps"].__setitem__(8, [-2, 4]), m["FaerieSteps"].pop(9)), "starts with a step of -2",
        "an animation that is only a go-to refused")
    # (ticks below -2 are go-tos too, as the proxy's step_anim() reads them)
    bad(lambda m: m["FaerieSteps"].__setitem__(9, [-3, 21]), "animation 21", "a ticks -3 go-to a missing animation refused")
    m = small_map()
    m["FaerieSteps"][9] = [-3, 4]
    check(sf.parse_data(sf.pack(sf.art_from_frame_map(m)))["steps"][9] == (-3, 4),
          "builder: a ticks -3 go-to an extracted animation accepted (the proxy goes to it)")
    # a bad Frames entry and an incomplete art dict
    for frames in ([700], None, 5, {}):
        m = small_map()
        m["Frames"] = frames
        raises(lambda: sf.art_from_frame_map(m), sf.FamiliarsError, "builder: Frames %r refused" % (frames,), "Frames")
    for key in ("frames", "part_frame", "anim_start", "steps"):
        a = small_art()
        del a[key]
        raises(lambda: sf.check_art(a), sf.FamiliarsError, "check_art: an art dict without %s refused" % key,
               "not a familiars art table")
        raises(lambda: sf.pack(a), sf.FamiliarsError, "pack: an art dict without %s refused" % key)
    raises(lambda: sf.check_art([1, 2]), sf.FamiliarsError, "check_art: not a dict refused", "not a familiars art table")

    # the whole builder on a given frame map (no disc needed)
    out, rep = sf.familiars_data(None, None, frame_map=small_map())
    check(out == blob and rep["size"] == len(blob) and rep["sha256"] == hashlib.sha256(blob).hexdigest() and
          rep["faerie_steps"] == 10 and rep["faerie_anims"] == [4, 14, 18, 20] and rep["faerie_parts"] == 5 and
          not rep["as_dana"] and not rep["frames_as_tu2"], "familiars_data(frame_map=): the bytes and the report")
    raises(lambda: sf.familiars_data(None, None), sf.FamiliarsError, "familiars_data: no disc and no map refused")

    class Broken:
        def read_file(self, path):
            raise OSError("disc unreadable")
    raises(lambda: sf.familiars_data(Broken(), lambda rel: b""), sf.FamiliarsError,
           "familiars_data: another error comes back as FamiliarsError", "could not be made")


# ------------------------------------------------------------------------------------------------ settings

def values_of(text):
    return dict(ln.split() for ln in text.splitlines() if ln and not ln.startswith("#"))


def test_settings():
    text = sf.settings_text(*ITEMS)
    keys = [ln.split()[0] for ln in text.splitlines() if ln and not ln.startswith("#")]
    check(keys == [k for k, *_ in sf.SETTINGS] and len(keys) == 44, "settings: all 44 keys once, in kKeys order")
    v = values_of(text)
    check((v["ghost_item"], v["bat_item"], v["faerie_item"], v["demon_item"], v["sword_item"]) ==
          ("1763", "1762", "1764", "1765", "1766"), "settings: the item ids as plain decimals")
    check(v["ghost_delay_scale"] == "0.5" and v["faerie_heal_below"] == "0.33" and v["faerie_cure_sound"] == "2181" and
          v["faerie_heal_sound"] == "2183" and v["brothers_radius"] == "800" and v["max_copies"] == "9",
          "settings: Dana's values by default, plain decimals (no hex)")
    check(text.endswith("\n") and "\r" not in text and all(ord(c) < 128 for c in text), "settings: ASCII, LF line ends")
    check(all(re.fullmatch(r"\w+ -?\d+(\.\d+)?", ln) for ln in text.splitlines() if ln and not ln.startswith("#")),
          "settings: every line is \"key number\" the proxy's parse_number() reads")
    check(values_of(sf.settings_text(*ITEMS, ghost_approach_max=12.25))["ghost_approach_max"] == "12.25",
          "settings: a fraction keeps its decimal point")
    check(values_of(sf.settings_text(*ITEMS, search_x=300.0))["search_x"] == "300", "settings: 300.0 written as 300")
    raises(lambda: sf.settings_text(0, *ITEMS[1:]), sf.FamiliarsError, "settings: item id 0 refused", "1..65535")
    raises(lambda: sf.settings_text(*ITEMS[:4], 65536), sf.FamiliarsError, "settings: item id past 65535 refused")
    raises(lambda: sf.settings_text(1.5, *ITEMS[1:]), sf.FamiliarsError, "settings: a fractional item id refused",
           "whole")
    raises(lambda: sf.settings_text(*ITEMS, max_copies=100), sf.FamiliarsError, "settings: max_copies 100 refused")
    raises(lambda: sf.settings_text(*ITEMS, ghost_min_delay=40.5), sf.FamiliarsError, "settings: a fraction refused",
           "whole")
    raises(lambda: sf.settings_text(*ITEMS, faerie_heal_below=0.995), sf.FamiliarsError,
           "settings: faerie_heal_below 0.995 refused")
    raises(lambda: sf.settings_text(*ITEMS, ghost_delay_scale=0.04), sf.FamiliarsError,
           "settings: ghost_delay_scale 0.04 refused")
    raises(lambda: sf.settings_text(*ITEMS, search_y=float("nan")), sf.FamiliarsError, "settings: NaN refused")
    raises(lambda: sf.settings_text(*ITEMS, bat_cooldown=True), sf.FamiliarsError, "settings: a bool refused")
    raises(lambda: sf.settings_text(*ITEMS, colour=3), sf.FamiliarsError, "settings: an unknown key refused", "unknown")
    raises(lambda: sf.settings_text(*ITEMS[:4], ITEMS[0]), sf.FamiliarsError, "settings: one item id for two cards refused",
           "different")
    raises(lambda: sf.settings_text(*ITEMS, search_x=10 ** 400), sf.FamiliarsError, "settings: a huge int refused")
    for bad_id in ("1762", None, True, float("nan")):
        raises(lambda: sf.settings_text(*ITEMS[:2], bad_id, *ITEMS[3:]), sf.FamiliarsError,
               "settings: a non-number item id (%r) is named as such, not as 'five different'" % (bad_id,),
               "faerie_item must be a whole number")

    # read back through the copy of the proxy's reader
    got, log = sf.parse_settings(text)
    check(not log and all(abs(got[k] - d) < 1e-9 for k, d, *_ in sf.SETTINGS) and len(got) == 44,
          "settings read back: Dana's values (to the proxy's digit-by-digit precision), no log line")
    for edge in (0, 1):
        vals = {k: (lo, hi)[edge] for k, _d, lo, hi, _w, _r, _t in sf.SETTINGS}
        for i, k in enumerate(sf.REQUIRED):   # (the five card ids must differ: lo+i / hi-i)
            vals[k] = vals[k] + i if edge == 0 else vals[k] - i
        t = sf.settings_text(*(vals[k] for k in sf.REQUIRED), **{k: x for k, x in vals.items() if k not in sf.REQUIRED})
        got, log = sf.parse_settings(t)
        check(not log and all(abs(got[k] - vals[k]) < 1e-9 for k in vals),
              "settings read back: every key at its %s accepted" % ("minimum", "maximum")[edge])
    got, log = sf.parse_settings("\ufeffghost_item 7\n" + "\n".join("%s %d" % (k, i + 8) for i, k in
                                                                    enumerate(sf.REQUIRED[1:])) +
                                 "\n  # comment\n\tmax_copies 120\nsearch_x 1e3\nsearch_y 99 px\nwho 3\n"
                                 "ghost_power_l1 -0\nbrothers_mp +12.5\r\n")
    check(got["ghost_item"] == 7 and got["sword_item"] == 11, "settings reader: a BOM on the first line is skipped")
    check(got["max_copies"] == 9 and got["search_x"] == 240 and got["search_y"] == 144 and len(log) == 4,
          "settings reader: out of range, an exponent, text after the number and an unknown key fall back (4 log lines)")
    check(got["ghost_power_l1"] == 0 and got["brothers_mp"] == 12.5, "settings reader: signs and CR LF accepted")
    raises(lambda: sf.parse_settings("\n".join("%s 5" % k for k in sf.REQUIRED[:4])), sf.FamiliarsError,
           "settings reader: a missing item id turns the feature off", "sword_item")
    raises(lambda: sf.parse_settings(text.replace("bat_item 1762", "bat_item 0")), sf.FamiliarsError,
           "settings reader: item id 0 turns the feature off", "bat_item")


# ------------------------------------------------------------------------------------------------ Dana's headers

def dana_file(name):
    if zipfile.is_zipfile(DANA):
        z = zipfile.ZipFile(DANA)
        hit = [n for n in z.namelist() if n.endswith("/" + name) or n == name]
        return z.read(hit[0]).decode("utf-8") if hit else None
    p = os.path.join(DANA, name)
    return open(p, encoding="utf-8").read() if os.path.isfile(p) else None


def dana_art(text):
    g = {k: int(v) for k, v in re.findall(r"uint32_t k(\w+Frame) = (\d+);", text)}

    def arr(name):
        body = re.search(name + r"\[\d*\] = \{([^;]*)\};", text).group(1)
        return [int(x) for x in re.sub(r"[{}]", "", body).split(",")]
    flat = arr("kFaerieSteps")
    return {"frames": {n: g[k] for n, k in sf.FRAMES}, "part_frame": arr("kFaeriePartFrame"),
            "anim_start": arr("kFaerieAnimStart"), "steps": [tuple(flat[i:i + 2]) for i in range(0, len(flat), 2)]}


def compare_with_dana(art, blob):
    text = dana_file("alucard_familiar_art.h")
    if not text:
        print("skip Dana comparison (no alucard_familiar_art.h in %s)" % DANA)
        return
    theirs = dana_art(text)
    for key in ("frames", "part_frame", "anim_start", "steps"):
        a, b = art[key], theirs[key]
        if isinstance(a, dict):
            bad = [k for k in b if a.get(k) != b[k]]
        else:
            bad = [i for i in range(min(len(a), len(b))) if tuple(a[i]) != tuple(b[i])] if key == "steps" else \
                [i for i in range(min(len(a), len(b))) if a[i] != b[i]]
        check(len(a) == len(b) and not bad, "Dana %s: %d values, value for value%s" % (key, len(b), "" if not bad else
                                                                                    " (differ at %s)" % bad[:5]))
    check(sf.pack(theirs) == blob, "Dana's header packs to exactly our familiars.dat")
    bal = dana_file("alucard_familiar_balance.h")
    if bal:
        hexes = dict(re.findall(r"k(\w+)Item = 0x([0-9A-Fa-f]+);", bal))
        items = tuple(int(hexes[n], 16) for n in ("Ghost", "Bat", "Faerie", "Demon", "Sword"))
        got, _log = sf.parse_settings(sf.settings_text(*items))
        f = {k: float(v) for k, v in re.findall(r"k(\w+?) = (-?[\d.]+)f?[,;]", bal)}
        pairs = {"max_copies": f["MaxFamiliarCopies"], "ghost_power_l1": f["GhostPowerL1"],
                 "ghost_power_max": f["GhostPowerMax"], "ghost_steal_from": f["GhostStealFromIndex"],
                 "ghost_steal_max": f["GhostStealMax"], "search_x": f["SearchHorizontal"],
                 "search_y": f["SearchVertical"], "ghost_delay_scale": f["GhostDelayScale"],
                 "ghost_min_delay": f["GhostMinDelay"], "ghost_approach_divisor": f["GhostApproachDivisor"],
                 "ghost_approach_max": f["GhostApproachMax"], "ghost_cling_share": f["GhostClingShare"],
                 "ghost_cling_catch_up": f["GhostClingCatchUp"], "ghost_cling_hold": f["GhostClingHold"],
                 "ghost_cling_release": f["GhostClingRelease"], "bat_power_l1": f["BatPowerL1"],
                 "bat_power_max": f["BatPowerMax"], "bat_cooldown": f["BatCooldown"],
                 "demon_power_l1": f["DemonPowerL1"], "demon_power_max": f["DemonPowerMax"],
                 "demon_cooldown": f["DemonCooldown"], "sword_power_l1": f["SwordPowerL1"],
                 "sword_power_max": f["SwordPowerMax"], "sword_cooldown": f["SwordCooldown"],
                 "brothers_mp": f["BrothersMp"], "brothers_power_l1": f["BrothersPowerL1"],
                 "brothers_power_max": f["BrothersPowerMax"], "brothers_radius": f["BrothersRadius"],
                 "faerie_heal_below": f["FaerieHealBelow"], "faerie_heal_kind": f["FaerieHealKind"],
                 "faerie_heal_index": f["FaerieHealIndex"], "ghost_lost_grace": f["GhostLostGrace"],
                 "ghost_face_dead_zone": f["GhostFaceDeadZone"]}
        cd = re.search(r"kFaerieCureCooldown\[2\] = \{([\d.]+)f, ([\d.]+)f\}", bal)
        hd = re.search(r"kFaerieHealCooldown\[2\] = \{([\d.]+)f, ([\d.]+)f\}", bal)
        pairs.update(faerie_cure_cooldown_1=float(cd.group(1)), faerie_cure_cooldown_max=float(cd.group(2)),
                     faerie_heal_cooldown_1=float(hd.group(1)), faerie_heal_cooldown_max=float(hd.group(2)))
        bad = [k for k, x in pairs.items() if abs(got[k] - x) > 1e-9]
        check(items == ITEMS and not bad, "Dana's balance header: the item ids and %d constants are the settings "
                                          "defaults%s" % (len(pairs), (" - differ: %s" % bad) if bad else ""))


# ------------------------------------------------------------------------------------------------ the disc

def test_disc():
    if not os.path.isfile(DISC):
        print("skip disc tests (no %s)" % os.path.basename(DISC))
        return
    if not os.path.isdir(GAME_DATA):
        print("skip disc tests (no %s)" % GAME_DATA)
        return
    from hodlib import dumps
    disc = dumps.open_dump(DISC, "ps1-disc")
    try:
        read = ss.folder_reader(GAME_DATA)
        t0 = time.time()
        blob, rep = sf.familiars_data(disc, read)
        build_s = time.time() - t0
        print("     size %d bytes, sha256 %s, %.1f s; frames %s; %d Faerie parts, %d steps, animations %s"
              % (rep["size"], rep["sha256"], build_s, rep["frames"], rep["faerie_parts"], rep["faerie_steps"],
                 rep["faerie_anims"]))
        art = sf.parse_data(blob)
        check(art is not None, "disc: the file passes the proxy's reader")
        blob2, _ = sf.familiars_data(disc, read)
        check(blob2 == blob, "disc: a second build is byte for byte the same (deterministic)")
        files, fmap = ss.familiars(disc, read)
        blob3, rep3 = sf.familiars_data(None, None, frame_map=fmap)
        check(blob3 == blob, "disc: built from the frame map of the sprite run serving P_ARU_00.OPD, the same bytes")
        body = ss.OpdDoc(files["P_ARU_00.OPD"])
        n = len(body.frames)
        names = [body.frame_head(i)[1:1 + body.frame_head(i)[0]].decode("ascii") for i in range(n)]
        fr = art["frames"]
        check(names[fr["ghost_first"]] == "ARFM01_01" and names[fr["ghost_orb"]] == "ARFM01_ORB" and
              names[fr["bat_first"]] == "ARFM_BAT_01" and names[fr["demon_first"]] == "ARFM_DEMON_01" and
              names[fr["sword_first"]] == "ARFM_SWORD_01" and names[fr["sword_upgraded"]] == "ARFM_SWORD_02" and
              names[fr["sword_trail"]] == "ARFM_SWORD_TRAIL", "disc: each frame number names its frame in P_ARU_00.OPD")
        check(all(names[f] == "ARFM02_%03d" % p for p, f in enumerate(art["part_frame"]) if f) and
              max(art["part_frame"]) == n - 1, "disc: each Faerie part frame is that part's frame, the last one last")
        inputs = ss.check_inputs(read)
        as_dana = all(inputs.values())
        print("     game inputs %s Dana's" % ("are" if as_dana else "differ from"))
        if as_dana:
            check(rep["as_dana"] and rep["frames_as_tu2"] and fr == sf.TU2_FRAMES,
                  "disc: TU2 inputs give exactly Dana's alucard_familiar_art.h (sha256 of it packed, frames 284-334)")
        if DANA:
            compare_with_dana(art, blob)
        else:
            print("skip Dana comparison (HOD_FAMILIARS_DANA not set)")
    finally:
        disc.close()


def main():
    test_format()
    test_settings()
    test_disc()
    print("\n%s" % ("ALL PASSED" if not FAILS else "%d FAILED:\n  " % len(FAILS) + "\n  ".join(FAILS)))
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
