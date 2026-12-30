"""Selftest of hodlib/sotn_shieldrod.py: the HoD proxy's shield-rod.dat (tools/hodproxy/shieldrod.h) and shield-rod.txt.

  .venv/Scripts/python.exe -I tools/hodlib/test_sotn_shieldrod.py

Synthetic tests always run: packing and every check of the proxy's parse_data() (mirrored check for check), the
settings text, the spell-row lookup, and the whole table builder on a synthetic disc and synthetic traces. If the
player's own "Castlevania - Symphony of the Night (USA).chd" is in the repository root, the disc tests trace the spell
code, build the file twice (deterministic), with the built-in TU2 numbers and (when the dev game's data folder exists:
recomps/gamefiles/assets/data or HOD_GAME_DATA) from the HoD files, check the frame numbers against the sprite
outputs hodlib/sotn_sprites.py makes, and time it. HOD_SHIELD_ROD_DANA (Dana's installer resources
SOURCE_AND_LICENSES.zip, or a folder holding shield_rod_sotn_trace.h and shield_rod_balance.h) additionally compares
every table value by value with Dana's generated headers. Nothing is written anywhere.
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
from hodlib import sotn_shieldrod as sr  # noqa: E402
from hodlib import gamefiles  # noqa: E402
from hodlib import sotn_sprites as ss  # noqa: E402

DISC = os.path.join(REPO, "Castlevania - Symphony of the Night (USA).chd")
GAME_DATA = os.environ.get("HOD_GAME_DATA") or gamefiles.DATA
DANA = os.environ.get("HOD_SHIELD_ROD_DANA")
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


# ------------------------------------------------------------------------------------------------ synthetic tables

def small_tables():
    """A minimal valid table set: 2 quads, 3 ticks, 26 clips, 1 event, 1 child, 2 sounds, 27 tracks, 1 art."""
    q = (61, 0x75, 250, *range(8), *range(8), *([0xFFFFFFFF] * 4), 128, 128, 0)
    t = (0, 0, 256, 0, 1, 0, 2, 0, 256, 0, 0, 0, 0, 0, 0, 0)
    return {
        "shields": [(0x90 + i, i, i, 10.0, 20, 0) for i in range(13)],
        "axe": [(61, 62, 63, 64, 65, 66, 67, 56, 24, 16, 48, 64, 8, 40, 64)],
        "notices": [tuple(range(66, 72))] * 13,
        "quads": [q, q],
        "ticks": [t, t[:5] + (2, 0) + t[7:], t],
        "clips": [(0, 2, 0, 1)] + [(0, 1, 1, 0)] * 25,
        "events": [(162, 0x80037)],
        "children": [(2, 1, 0, 9, 106, 1, 2)],
        "sounds": [(0, 0x641), (46, 0x6B1)],
        "tracks": [(0, 2)] + [(2, 0)] * 25 + [(1, 1)],
        "art": [(1, 61, 32, 31, 32, 31)],
    }


def patched(blob, at, fmt, value):
    b = bytearray(blob)
    struct.pack_into(fmt, b, at, value)
    return bytes(b)


def section_at(t, name):
    at = sr.HEADER_SIZE
    for n, _f, size, _c in sr.RECORD:
        if n == name:
            return at
        at += size * len(t[n])


def test_format():
    t = small_tables()
    blob = sr.pack(t)
    sizes = [24, 60, 12, 59, 37, 12, 6, 12, 4, 6, 24]       # shieldrod.h kRec
    check([r[2] for r in sr.RECORD] == sizes, "record sizes are shieldrod.h's kRec")
    check(len(blob) == 56 + sum(len(t[r[0]]) * r[2] for r in sr.RECORD), "size = 56 + counts x record sizes")
    check(blob[:8] == b"HODSRD1\0" and struct.unpack_from("<I", blob, 8)[0] == 1, "magic and version 1")
    check(list(struct.unpack_from("<11I", blob, 12)) == [len(t[r[0]]) for r in sr.RECORD], "the eleven counts")
    d = sr.parse_data(blob)
    check(all([tuple(x) for x in d[n]] == [tuple(x) for x in t[n]] for n, *_ in sr.RECORD), "parse gives the tables back")
    # field positions: the first quad's role byte, the first tick's angle, a child's count, the art's origin_y
    q0 = section_at(t, "quads")
    check(blob[q0 + 58] == 0 and struct.unpack_from("<H", blob, q0)[0] == 61, "quad: frame first, role byte last")
    t0 = section_at(t, "ticks")
    check(struct.unpack_from("<h", blob, t0 + 35)[0] == 0 and blob[t0 + 12] == 1 and
          struct.unpack_from("<I", blob, t0 + 13)[0] == 0 and struct.unpack_from("<H", blob, t0 + 17)[0] == 2,
          "tick: visible at +12 (u8), first at +13, count at +17, angle at +35")
    c0 = section_at(t, "children")
    check(blob[c0:c0 + 4] == bytes([2, 1, 0, 9]) and struct.unpack_from("<HIH", blob, c0 + 4) == (106, 1, 2),
          "child: four bytes, start, first, count")

    # every refusal of the proxy's reader
    raises(lambda: sr.parse_data(b"HODSRD2\0" + blob[8:]), sr.ShieldRodError, "a wrong magic is refused", "magic")
    raises(lambda: sr.parse_data(blob[:40]), sr.ShieldRodError, "a short file is refused", "magic")
    raises(lambda: sr.parse_data(patched(blob, 8, "<I", 2)), sr.ShieldRodError, "version 2 is refused", "version")
    raises(lambda: sr.parse_data(blob + b"\0"), sr.ShieldRodError, "a byte too many is refused", "size")
    raises(lambda: sr.parse_data(blob[:-1]), sr.ShieldRodError, "a byte too few is refused", "size")
    for name, cut in (("shields", 1), ("notices", 1), ("clips", 1)):
        t2 = small_tables()
        t2[name] = t2[name][:-cut]
        if name == "clips":
            t2["tracks"] = t2["tracks"][1:]
        raises(lambda: sr.parse_data(sr.pack(t2)), sr.ShieldRodError, "%s short of its count is refused" % name,
               "fixed table")
    t2 = small_tables()
    t2["tracks"] = t2["tracks"][:-1]
    raises(lambda: sr.parse_data(sr.pack(t2)), sr.ShieldRodError, "tracks != clips + children is refused", "fixed")
    t2 = small_tables()
    t2["axe"] = t2["axe"] * 2
    raises(lambda: sr.parse_data(sr.pack(t2)), sr.ShieldRodError, "two axe rows are refused", "fixed")
    for i, (field, value) in enumerate(((2, 5), (3, -1.0), (3, 10000.0), (4, -1), (4, 100001), (1, 0x100))):
        t2 = small_tables()
        row = list(t2["shields"][4])
        row[field] = value
        t2["shields"][4] = tuple(row)
        raises(lambda: sr.parse_data(sr.pack(t2)), sr.ShieldRodError, "shield row field %d = %r refused" % (field, value),
               "shield row 4")
    t2 = small_tables()
    t2["axe"] = [t2["axe"][0][:14] + (1025,)]
    raises(lambda: sr.parse_data(sr.pack(t2)), sr.ShieldRodError, "an axe box past 1024 is refused", "axe")
    t2 = small_tables()
    t2["ticks"][1] = t2["ticks"][1][:5] + (1, 2) + t2["ticks"][1][7:]
    raises(lambda: sr.parse_data(sr.pack(t2)), sr.ShieldRodError, "a tick's quads past the table are refused", "quads")
    for bad in ((0, 0, 0, 0), (2, 2, 0, 0), (0, 1, 1, 1)):
        t2 = small_tables()
        t2["clips"][7] = bad
        raises(lambda: sr.parse_data(sr.pack(t2)), sr.ShieldRodError, "clip %r is refused" % (bad,), "clip")
    for bad in ((13, 0, 0, 9, 0, 0, 1), (0, 2, 0, 9, 0, 0, 1), (0, 0, 0, 9, 0, 0, 0), (0, 0, 0, 9, 0, 2, 2)):
        t2 = small_tables()
        t2["children"][0] = bad
        raises(lambda: sr.parse_data(sr.pack(t2)), sr.ShieldRodError, "child %r is refused" % (bad,), "child")
    t2 = small_tables()
    t2["tracks"][26] = (1, 2)
    raises(lambda: sr.parse_data(sr.pack(t2)), sr.ShieldRodError, "a track past the sounds is refused", "track")
    t2 = small_tables()
    t2["clips"][0] = (0, 2, 0, 1)
    t2["tracks"][3] = (2, 0)            # (an empty track at the end is fine)
    check(sr.parse_data(sr.pack(t2)) is not None, "an empty track at the table's end is accepted")
    t2 = small_tables()
    t2["quads"][0] = t2["quads"][0][:3] + (40000,) + t2["quads"][0][4:]
    raises(lambda: sr.pack(t2), sr.ShieldRodError, "a value that does not fit its field is refused when packing", "fit")


def test_settings():
    text = sr.settings_text(0xD3, 0xA0)
    keys = [ln.split()[0] for ln in text.splitlines() if ln and not ln.startswith("#")]
    check(keys == [k for k, *_ in sr.SETTINGS], "settings: every key once, in shieldrod.h's kKeys order")
    vals = dict(ln.split() for ln in text.splitlines() if ln and not ln.startswith("#"))
    check(vals["rod_item"] == "211" and vals["rod_weapon"] == "160" and vals["buff_frames"] == "4096" and
          vals["share_y"] == "240" and vals["leech_power"] == "30", "settings: Dana's values by default")
    check(text.endswith("\n") and "\r" not in text, "settings: LF line ends")
    check("buff_amount 12.5" in sr.settings_text(1, 2, buff_amount=12.5), "settings: a fraction keeps its decimal point")
    raises(lambda: sr.settings_text(1, 2, buff_frames=59), sr.ShieldRodError, "settings: buff_frames below 60 refused")
    raises(lambda: sr.settings_text(1, 2, leech_invulnerable=1.5), sr.ShieldRodError, "settings: a fraction refused",
           "whole")
    raises(lambda: sr.settings_text(70000, 2), sr.ShieldRodError, "settings: rod_item past 65535 refused")
    raises(lambda: sr.settings_text(1, 2, colour=3), sr.ShieldRodError, "settings: an unknown key refused", "unknown")


# ------------------------------------------------------------------------------------------------ synthetic disc

def synthetic_dra():
    dra = bytearray(sr.EQUIP_AT + sr.EQUIP_COUNT * sr.EQUIP_SIZE)

    def put(i, attack=0, element=0, sub=0, main=0, mp=0):
        at = sr.EQUIP_AT + i * sr.EQUIP_SIZE
        struct.pack_into("<hhH", dra, at + 8, attack, 0, element)
        struct.pack_into("<II", dra, at + 0x1C, sub, main)
        struct.pack_into("<H", dra, at + 0x24, mp)
    put(sr.SHIELD_ROD_ROW, main=0x1FFF)
    for k, row in enumerate(sr.SHIELD_ROWS):
        put(row, sub=1 << k)
        put(0xCB + k, attack=10 * k, element=0x8000 if k == 10 else 0, sub=1 << k, mp=5 + k)
    put(0xAA, sub=1 << 20, mp=99)          # a combo row of another weapon
    return bytes(dra)


def test_spell_rows():
    rows = sr.spell_rows(synthetic_dra())
    check(rows[0] == (5, 0, 0) and rows[10] == (15, 100, 0x8000) and rows[12] == (17, 120, 0),
          "spell rows: matched by combo bits (MP, power, element)")
    raises(lambda: sr.spell_rows(bytes(100)), sr.ShieldRodError, "spell rows: a short DRA.BIN refused")
    raises(lambda: sr.spell_rows(bytes(len(synthetic_dra()))), sr.ShieldRodError, "spell rows: no match refused")


def prim(xy, uv, clut=0x110, tpage=0x10, mode=0x71, rgb=(0x40, 0x80, 0xA0), priority=250):
    b = bytearray(52)
    for k in range(4):
        struct.pack_into("<hh", b, 8 + 12 * k, *xy[k])
        b[12 + 12 * k], b[13 + 12 * k] = uv[k]
        b[4 + 12 * k:7 + 12 * k] = bytes(rgb)
    struct.pack_into("<H", b, 14, clut)
    struct.pack_into("<H", b, 26, tpage)
    struct.pack_into("<H", b, 38, priority)
    struct.pack_into("<H", b, 50, mode)
    return b.hex()


def entity(x=161, y=158, frame=3, visible=1, phase=2, flags=0, angle=0):
    e = bytearray(0xBC)
    struct.pack_into("<ii", e, 0, x << 16, y << 16)
    e[25] = flags
    struct.pack_into("<hhh", e, 26, 512, 384, 100)
    struct.pack_into("<H", e, 44, phase)
    struct.pack_into("<hh", e, 16, -3, 4)
    e[70], e[71] = 6, 7
    struct.pack_into("<H", e, 84, visible)
    struct.pack_into("<H", e, 86, frame)
    struct.pack_into("<h", e, 0x86, angle)
    return e.hex()


SQ = [(150, 150), (170, 150), (150, 170), (170, 170)]


def synthetic_traces(weapon0):
    parents, children = {}, {}
    for slot in sr.SLOTS:
        sha = hashlib.sha256(weapon0[slot * 0x7000 + 0x4000:(slot + 1) * 0x7000]).hexdigest()
        for facing in (0, 1):
            frames = [{"entity": entity(flags=7 if slot == 27 else 0, angle=1024 if slot == 27 else 0),
                       "prims": [prim(SQ, [(0, 0), (16, 0), (0, 16), (16, 16)]),
                                 prim(SQ, [(0, 0)] * 4, mode=0x7D),                    # mode bit 8: not drawn
                                 prim([(0, 0)] * 4, [(0, 0)] * 4),                     # one corner: not drawn
                                 prim(SQ, [(130, 0), (140, 0), (130, 9), (140, 9)], clut=0x111),
                                 prim(SQ, [(0, 0)] * 4, clut=0x190),
                                 prim(SQ, [(80, 56), (111, 56), (80, 63), (111, 63)], clut=0x19F)]},
                      {"entity": entity(x=171, y=158, frame=0),
                       "prims": [prim(SQ, [(0, 0)] * 4, clut=0, tpage=0, mode=0x71)]}]
            events = [{"frame": 0, "sound": 0x641}, {"frame": 1, "factory": 0x80037}]
            parents[slot, facing] = {"slot": slot, "facing": facing, "code_sha256": sha, "events": events,
                                     "frames": frames}
        if slot == 9:
            children[slot] = [("09_1_0", {"slot": 9, "facing": 1, "variant": 0, "function": 9, "start": 1,
                                          "code_sha256": sha, "events": [{"frame": 3, "sound": 0x6B1}],
                                          "frames": [{"entity": entity(), "prims": [
                                              prim(SQ, [(0, 0)] * 4, clut=0x15F)]}] * 2})]
    return ss.Traces.from_dicts(parents, children)


class FakeDisc:
    def __init__(self, files):
        self.files = files

    def read_file(self, path):
        return self.files[path]


def test_tables():
    weapon0 = bytes((i * 7) & 0xFF for i in range(59 * 0x7000))
    dra = synthetic_dra()
    f_game = bytes(0x50000)
    disc = FakeDisc({"BIN/WEAPON0.BIN": weapon0, "DRA.BIN": dra, "BIN/F_GAME.BIN": f_game})
    real_check, real_checked = ss.check_disc, ss.Traces.checked
    ss.check_disc = lambda d, names=None: {n: d.read_file(n) for n in names if n in d.files}     # (synthetic files: no SHA-1 check)
    def lenient(self, slot, code):   # (synthetic children are not the disc's child jobs: the code hash is still checked)
        parents = [self.parent(slot, 0), self.parent(slot, 1)]
        if any(p.get("code_sha256") != code for p in parents):
            raise ss.SotnSpriteError("spell trace %02d is not of this disc's code" % slot)
        return parents, self.children(slot)
    ss.Traces.checked = lenient
    try:
        t = sr.tables(disc, traces=synthetic_traces(weapon0))
        blob = sr.pack(t)
        d = sr.parse_data(blob)
        check(d is not None, "synthetic disc: the tables pass the proxy's reader")
        # Leather (sprite 1, 63 frames): patch frames 63 (clut 110), 64 (clut 111, right cell), 65 (0x190),
        # 66 (0x19F), 67 (clut 0); the notices then 68..73 (per pass: the same patches again for Knight's sprite 2)
        lq = t["quads"][:5]
        check([q[0] for q in lq] == [63, 64, 65, 66, 63] or [q[0] for q in lq][:4] == [63, 64, 65, 66],
              "patch frames numbered after the sprite's own frames, first use first (%s)" % [q[0] for q in lq])
        check(t["notices"][0] == (68, 69, 70, 71, 72, 73), "Leather's notices follow its patch frames")
        check(t["notices"][11] == (79, 80, 81, 82, 83, 84) and t["notices"][12] == (90, 91, 92, 93, 94, 95),
              "Alucard and Alucart share sprite 0: Alucart's frames come after Alucard's (%s)" % (t["notices"][12],))
        q = t["quads"][0]
        check(q[1:3] == (0x71, 250) and q[3:11] == (-10, -10, 10, -10, -10, 10, 10, 10), "quad corners minus 160")
        check(q[11:19] == (0, 0, round(16 * 65535 / 127), 0, 0, round(16 * 65535 / 127), round(16 * 65535 / 127),
                           round(16 * 65535 / 127)), "quad uv scaled to 0..65535 over 127")
        check(q[19:23] == (0xFFFFFFFF,) * 4, "a textured quad without colour blending: white")
        q4 = t["quads"][4]
        check(q4[19] == 0xFF000000 | 0x80 << 16 | 0xFF << 8 | 0xFF and q4[23:] == (128, 128, 0),
              "an untextured quad: vertex colours doubled and clamped")
        check(t["quads"][1][11:19] == tuple(round(v * 65535 / 127) for v in (2, 0, 12, 0, 2, 9, 12, 9)),
              "uv inside the 128 cell")
        check(t["quads"][2][11:19] == tuple(round(v * 65535 / 127) for v in (112, 0, 119, 0, 112, 7, 119, 7)),
              "clut 0x190: the 8x8 patch at (240, 128)")
        skull = [x for x in t["quads"] if x[-1] == 1]
        check(len(skull) == 2, "role 1 only for the Skull Shield's laser strip (both facings)")
        tk = t["ticks"][0]
        check(tk[:9] == (1 << 16, -2 << 16, 256, 2, 1, 0, 4, 2, 256) and tk[9:15] == (0, -3, 4, 6, 7, 0),
              "tick fields from the entity (scale 256 without flag bits)")
        check(t["ticks"][1][3:7] == (0, 0, 4, 1), "a tick with frame 0: frame 0, not visible")
        medusa = t["ticks"][t["clips"][16][0]:t["clips"][16][0] + 2]
        check(medusa[0][2] == 512 and medusa[0][8] == 384 and medusa[0][9] == 100 and medusa[0][15] == 1024,
              "flag bits 1/2/4: scale, scale_y, rotation; the angle")
        check(medusa[0][14] == 0 and medusa[1][14] == 10 << 16 and t["ticks"][1][14] == 0,
              "move: the step along the tick's angle, Medusa Shield (slot 27) only")
        check(t["clips"][0] == (0, 2, 0, 1) and t["clips"][1] == (2, 2, 1, 1) and len(t["clips"]) == 26,
              "clips: spell x 2 + facing, ticks and events")
        check(t["events"][0] == (1, 0x80037), "events: factory calls with their tick")
        check(t["children"] == [(1, 1, 0, 9, 1, 8, 2)], "child: spell, facing, variant, function, start, ticks")
        check(len(t["tracks"]) == 27 and t["tracks"][26] == (26, 1) and t["sounds"][26] == (2, 0x6B1),
              "sound tracks: 26 parents then the child (its ticks from its start)")
        sprite1 = [a for a in t["art"] if a[0] == 1]
        check([a[1] for a in sprite1] == list(range(61, 74)) and sprite1[0][2:] == (32, 31, 32, 31) and
              sprite1[2][2:] == (0, 0, 0, 0) and sprite1[-1][2] == sprite1[-1][4] > 0 and sprite1[-1][3] == 0, "art: the sprite's frames 61+ then the added ones, in order")
        check(t["art"][0][0] == 1 and [a[0] for a in t["art"]][-1] == 0, "art: sprites in first-use order")
        check(t["shields"][10] == (0x96, 0x0B, 10, 15.0, 100, 0x8000), "shield row: TU2 item and sprite, disc MP/power")
        check(t["axe"] == [(61, 62, 63, 64, 65, 66, 67, 56, 24, 16, 48, 64, 8, 40, 64)], "axe row: frames and boxes")
        blob2 = sr.pack(sr.tables(disc, traces=synthetic_traces(weapon0)))
        check(blob == blob2, "synthetic disc: the same bytes twice")
        bad = synthetic_traces(weapon0)
        bad.files["spell/08_0"] = dict(bad.files["spell/08_0"], code_sha256="0" * 64)
        raises(lambda: sr.shield_rod_data(disc, traces=bad), sr.ShieldRodError, "a trace of other code is refused", "not of")
    finally:
        ss.check_disc, ss.Traces.checked = real_check, real_checked


# ------------------------------------------------------------------------------------------------ Dana's headers

def dana_file(name):
    if zipfile.is_zipfile(DANA):
        z = zipfile.ZipFile(DANA)
        hit = [n for n in z.namelist() if n.endswith("/" + name) or n == name]
        return z.read(hit[0]).decode("utf-8") if hit else None
    p = os.path.join(DANA, name)
    return open(p, encoding="utf-8").read() if os.path.isfile(p) else None


NUM = re.compile(r"-?0x[0-9a-fA-F]+|-?\d+\.\d+|-?\d+")


def nums(s):
    return [float(x) if "." in x else int(x, 16) if "0x" in x.lower() else int(x) for x in NUM.findall(s)]


def dana_arrays(text):
    """{array name: [row numbers]} of a generated header (rows one per line; nested one-line arrays split by '},{')."""
    out = {}
    for m in re.finditer(r"constexpr\s+\w+\s+(k\w+)\[[^\]]*\](?:\[\d+\])?\s*=\s*\{", text):
        name, at = m.group(1), m.end()
        end = text.index("};", at)
        body = text[at:end]
        rows = [ln.strip().rstrip(",") for ln in body.splitlines() if ln.strip()]
        if len(rows) == 1 and rows[0].startswith("{"):
            rows = re.findall(r"\{[^{}]*\}", rows[0])
        out[name] = [nums(re.sub(r"Spell::\w+", "", r)) for r in rows]
    return out


def compare_with_dana(t):
    trace_h, balance_h = dana_file("shield_rod_sotn_trace.h"), dana_file("shield_rod_balance.h")
    if not trace_h:
        print("skip Dana comparison (no shield_rod_sotn_trace.h in %s)" % DANA)
        return
    print("     trace header sha256 %s" % hashlib.sha256(trace_h.encode("utf-8")).hexdigest())
    arr = dana_arrays(trace_h)
    pairs = (("notices", "kSotnNoticeFrames"), ("quads", "kSotnQuads"), ("ticks", "kSotnTicks"),
             ("clips", "kSotnClips"), ("events", "kSotnEvents"), ("children", "kSotnChildren"),
             ("sounds", "kSotnSounds"), ("tracks", "kSotnSoundTracks"), ("art", "kSotnArt"))
    for ours, theirs in pairs:
        a, b = [list(r) for r in t[ours]], arr.get(theirs, [])
        bad = [i for i in range(min(len(a), len(b))) if a[i] != b[i]]
        check(len(a) == len(b) and not bad, "Dana %s: %d rows, value for value%s" % (
            theirs, len(b), "" if not bad else " (%d differ, first %d: ours %s theirs %s)" % (
                len(bad), bad[0], a[bad[0]], b[bad[0]])))
    m = re.search(r"kGoddessMessageFrame=(\d+)", trace_h)
    check(m and int(m.group(1)) == t["notices"][6][5], "Dana kGoddessMessageFrame = notices[Goddess][5]")
    if balance_h:
        bal = dana_arrays(balance_h)
        rows = [list(r) for r in t["shields"]]
        theirs = [r[:2] + [i] + r[2:] for i, r in enumerate(bal["kShields"])]   # (Spell:: removed: put the index back)
        check(rows == theirs, "Dana kShields: item, sprite, spell, MP, power, element")
        g = {k: nums(v) for k, v in re.findall(r"(kAxe\w+)(?:\[4\])?=(\{[^}]*\}|\d+)", balance_h)}
        axe = [g["kAxeShieldFrame"] + g["kAxeWalkFrames"] + g["kAxeSwingFrame"] + g["kAxeAfterFrame"] +
               g["kAxeWalkBox"] + g["kAxeSwingBox"]]
        check([list(t["axe"][0])] == axe, "Dana kAxe*: frames and boxes")
        rod = re.search(r"kRodItem=0x([0-9A-Fa-f]+), kRodWeapon=0x([0-9A-Fa-f]+)", balance_h)
        vals = dict(ln.split() for ln in sr.settings_text(int(rod.group(1), 16), int(rod.group(2), 16)).splitlines()
                    if ln and not ln.startswith("#"))
        check(vals["rod_item"] == "211" and vals["rod_weapon"] == "160" and
              "kBuffFrames=0x1000" in balance_h and "kBuffAmount=20.0f" in balance_h and
              "kRodAttackWithShield=5.0f" in balance_h, "Dana's balance constants are the settings defaults")
    audio = dana_file("shield_rod_audio.h")
    if audio:
        ids = sorted(int(x) for x in re.findall(r"\{(\d+),\"SE_SR_", audio))
        need = sorted({s[1] for s in t["sounds"]} | {0x634, 0x64B})
        check(ids == need, "Dana kShieldSounds = the sounds table's ids + 0x634, 0x64B")


# ------------------------------------------------------------------------------------------------ the disc

def test_disc():
    if not os.path.isfile(DISC):
        print("skip disc tests (no %s)" % os.path.basename(DISC))
        return
    from hodlib import dumps, sotn_trace
    disc = dumps.open_dump(DISC, "ps1-disc")
    try:
        t0 = time.time()
        traces = ss.Traces.from_dicts(*sotn_trace.all_traces(disc))
        trace_s = time.time() - t0
        t0 = time.time()
        blob, rep = sr.shield_rod_data(disc, None, traces)
        build_s = time.time() - t0
        check(sr.parse_data(blob) is not None, "disc: the file passes the proxy's reader (%d bytes)" % len(blob))
        print("     size %d bytes (%.1f MB), sha256 %s; tracing %.1f s, building %.1f s" % (
            len(blob), len(blob) / 1048576, rep["sha256"], trace_s, build_s))
        print("     counts %s" % rep["counts"])
        blob2, _ = sr.shield_rod_data(disc, None, ss.Traces.from_dicts(*sotn_trace.all_traces(disc)))
        check(blob == blob2, "disc: deterministic (a second trace and build give the same bytes)")
        check(rep["counts"]["clips"] == 26 and rep["counts"]["tracks"] == 26 + rep["counts"]["children"],
              "disc: 26 clips, tracks = clips + children")
        check(rep["sound_ids"] and all(0x600 <= i < 0x700 for i in rep["sound_ids"]), "disc: sound ids %s" %
              ["%X" % i for i in rep["sound_ids"]])
        t = sr.tables(disc, None, traces)
        check(t["notices"][6][5] == rep["goddess_message_frame"], "disc: the Goddess message frame is in the notices")
        art = {(a[0], a[1]) for a in t["art"]}
        bad = 0
        for spell in range(13):
            sid = t["shields"][spell][1]
            spans = [t["clips"][2 * spell][:2], t["clips"][2 * spell + 1][:2]] + \
                [(c[5], c[6]) for c in t["children"] if c[0] == spell]
            for first, count in spans:
                for tk in t["ticks"][first:first + count]:
                    bad += sum((sid, q[0]) not in art for q in t["quads"][tk[5]:tk[5] + tk[6]])
        check(bad == 0, "disc: every quad's frame has an art row of its spell's sprite")
        if os.path.isdir(GAME_DATA):
            read = ss.folder_reader(GAME_DATA)
            tu2 = all(v for v in ss.check_inputs(read).values())
            blob3, rep3 = sr.shield_rod_data(disc, read, traces)
            check(rep3["hod_numbers_differ_from_tu2"] == [] if tu2 else True,
                  "disc: the game's HoD numbers %s TU2's" % ("are" if tu2 else "need not be"))
            check(blob3 == blob if tu2 else sr.parse_data(blob3) is not None,
                  "disc: built from the HoD files: %s" % ("the same bytes" if tu2 else "a valid file"))
            # the frame numbers are the ones the sprite outputs get
            _files, fmap = ss.shield_spells(disc, read, traces)
            th = sr.tables(disc, read, traces)
            ok = True
            for spell, name in enumerate(sr.SHIELD_NAMES):
                used = set()
                for c in (2 * spell, 2 * spell + 1):
                    first, count = th["clips"][c][:2]
                    for tk in th["ticks"][first:first + count]:
                        used |= {q[0] for q in th["quads"][tk[5]:tk[5] + tk[6]]}
                for ch in th["children"]:
                    if ch[0] == spell:
                        for tk in th["ticks"][ch[5]:ch[5] + ch[6]]:
                            used |= {q[0] for q in th["quads"][tk[5]:tk[5] + tk[6]]}
                ok = ok and used == set(fmap[name]["patch_frames"]) and \
                    list(th["notices"][spell]) == fmap[name]["notice_frames"]
            check(ok, "disc: patch and notice frames = hodlib/sotn_sprites.shield_spells()'s frame map")
            art = {(a[0], a[1]) for a in th["art"]}
            check(all((th["shields"][s][1], f) in art for s, row in enumerate(th["notices"]) for f in row),
                  "disc: every notice frame has an art row")
        else:
            print("skip HoD-file build (no %s)" % GAME_DATA)
        if DANA:
            compare_with_dana(t)
        else:
            print("skip Dana comparison (HOD_SHIELD_ROD_DANA not set)")
    finally:
        disc.close()


def main():
    test_format()
    test_settings()
    test_spell_rows()
    test_tables()
    test_disc()
    print("\n%s" % ("ALL PASSED" if not FAILS else "%d FAILED:\n  " % len(FAILS) + "\n  ".join(FAILS)))
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
