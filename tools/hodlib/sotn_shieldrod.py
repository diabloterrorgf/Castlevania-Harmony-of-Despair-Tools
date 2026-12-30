"""The HoD proxy's Shield Rod data file (feature "shield-rod"): shield-rod.dat from the player's SotN disc, plus the
defaults of its settings file shield-rod.txt.

The format is the one tools/hodproxy/shieldrod.h reads (its header comment and parse_data(), the source of truth):
"HODSRD1\\0", u32 version 1, u32 count[11], then eleven packed little-endian tables. Each table is the array
DanaCrysalis's CVHDmods generators emit as C++ (read from their source, never run):
  0 shields, 1 axe knight    shield_rod.py write_header()        (shield_rod_balance.h: kShields, kAxe*)
  2 notices .. 10 art        build_shield_sotn.py main()          (shield_rod_sotn_trace.h: kSotnNoticeFrames, kSotnQuads,
                                                                   kSotnTicks, kSotnClips, kSotnEvents, kSotnChildren,
                                                                   kSotnSounds, kSotnSoundTracks, kSotnArt)
Inputs:
  * the disc (an opened hodlib.dumps.Ps1Disc, or anything with read_file(path)): DRA.BIN's equipment table (each
    shield's spell row: MP, power, element), WEAPON0.BIN (the shield slots' spell code, run by hodlib/sotn_trace.py;
    the tick/quad/clip/child/sound tables are what that code draws and plays), F_GAME.BIN (the notice widths).
  * HoD numbers: the shields' item ids and Alucard sprite ids (player/weaponset.dat + text/textres_en.txrc), and of
    each P_ARSH sprite its frame count, frame 61's palette and the pivots of frames 61+ (the spell art frames are
    appended after them, so every frame number in the file depends on them), and the Axe Knight frames' hitboxes.
    hod_read (a callable rel -> bytes over the game's data/ folder, hodlib.sotn_sprites.folder_reader) reads them
    from the player's files; without it the TU2 numbers (HarmonyRecomp v0.6.0, the files Dana's package was made from)
    below are used. The art frame numbers are those hodlib/sotn_sprites.shield_spells() gives the P_ARSH outputs of
    the same inputs, so the .dat must be built from the same HoD files as the sprites the Mod Loader serves.

Not in the file (the proxy's own or computed): Dana's kShieldSounds (the cue is "SE_SR_%04X" of each id),
kGoddessMessageFrame (= notices[Goddess][5]), kSkullLaserSoundTick (unused by the proxy) and kShieldArt (Dana's runtime
draws with kSotnArt only).

Standard library only.
"""
import hashlib
import math
import struct
import time

from . import sotn_sprites as _ss

__all__ = ["ShieldRodError", "shield_rod_data", "tables", "pack", "parse_data", "settings_text", "hod_facts",
           "spell_rows", "SETTINGS",
           "SPELLS", "RECORD", "TU2"]

MAGIC = b"HODSRD1\0"
VERSION = 1
HEADER_SIZE = 8 + 4 + 44

SPELLS = ("Leather", "Knight", "Iron", "Axe Knight", "Herald", "Dark", "Goddess", "Shaman", "Medusa", "Skull", "Fire",
          "Alucard", "Alucart")
SHIELD_NAMES = _ss.SPELL_SHIELDS            # the HoD English names, same order
SLOTS = _ss.SPELL_SLOTS                     # their SotN WEAPON0 slots
SKULL_SLOT, MEDUSA_SLOT = 28, 27            # (role 1 quads: the Skull laser strip; "move" only for the Medusa Shield)
FIRST_ART_FRAME = 61                        # HoD's shield sprites: frame 61 on are spell art

# the sections: (name, struct format, record size, fixed count or None)
RECORD = (
    ("shields", "<IIIfiI", 24, 13),
    ("axe", "<7I8i", 60, 1),
    ("notices", "<6H", 12, 13),
    ("quads", "<3H8h8H4I2HB", 59, None),
    ("ticks", "<iihHBIHHhhhhBBih", 37, None),
    ("clips", "<IHIH", 12, 26),
    ("events", "<HI", 6, None),
    ("children", "<BBBBHIH", 12, None),
    ("sounds", "<HH", 4, None),
    ("tracks", "<IH", 6, None),                 # (exactly clips + children)
    ("art", "<II4i", 24, None),
)
for _n, _f, _s, _c in RECORD:
    assert struct.calcsize(_f) == _s, _n

# Dana's Axe Knight frames (shield_rod.py AXE_KNIGHT_FRAMES, HoD numbering) and its MP scale (absent = 1.0)
AXE_FRAMES = {"shield": 61, "walk": (62, 63, 64, 65), "swing": 66, "after": 67}
MP_SCALE = 1.0

# SotN's equipment table in DRA.BIN (US): 0x34-byte rows at +0x4B04, 0xD9 of them; the Shield Rod is row 4, the
# shields' rows below, the spell rows are the hidden combo rows 0xAA..0xD8 (Dana's sotn_disc.py).
EQUIP_AT, EQUIP_SIZE, EQUIP_COUNT = 0x4B04, 0x34, 0xD9
SHIELD_ROD_ROW = 0x04
SHIELD_ROWS = (0x05, 0x06, 0x07, 0x08, 0x09, 0x0A, 0x0B, 0x0C, 0x0D, 0x0E, 0x0F, 0x10, 0xA7)   # by spell
COMBO_FIRST, COMBO_END = 0xAA, 0xD9

# HoD TU2 (HarmonyRecomp v0.6.0 data, sha256s in sotn_sprites.DANA_INPUT_SHA256): used when no hod_read is given.
TU2 = {
    # by spell: (item id, Alucard sprite id ar/P_ARSH%02X)
    "shields": ((0x9A, 0x01), (0x98, 0x02), (0x97, 0x03), (0x94, 0x04), (0x90, 0x05), (0x95, 0x06), (0x91, 0x07),
                (0x92, 0x08), (0x99, 0x09), (0x93, 0x0A), (0x96, 0x0B), (0x8F, 0x00), (0x9B, 0x00)),
    # sprite id: (frame count, frame 61's palette, pivots of frames 61..count-1)
    "sprites": {
        0x01: (63, 0, ((32, 31), (0, 0))),
        0x02: (63, 2, ((32, 31), (0, 0))),
        0x03: (71, 4, ((32, 31),) + ((43, 27),) * 6 + ((0, 0),) * 3),
        0x04: (69, 8, ((32, 31),) + ((64, 47),) * 6 + ((0, 0),)),
        0x05: (68, 10, ((32, 31),) + ((44, 31),) * 5 + ((0, 0),)),
        0x06: (66, 14, ((32, 31),) + ((0, 0),) * 4),
        0x07: (64, 31, ((32, 31), (0, 0), (0, 0))),
        0x08: (64, 34, ((32, 31), (0, 0), (0, 0))),
        0x09: (78, 37, ((32, 31),) * 11 + ((16, 15),) * 6),
        0x0A: (64, 39, ((32, 31), (0, 0), (0, 0))),
        0x0B: (68, 46, ((32, 31),) + ((19, 19),) * 4 + ((0, 0),) * 2),
        0x00: (74, 0, ((32, 31),) + ((0, 0),) * 12),
    },
    "axe_walk_box": (56, 24, 16, 48),
    "axe_swing_box": (64, 8, 40, 64),
}

# shield-rod.txt: (key, Dana's value, minimum, maximum, whole number, required, what) as shieldrod.h documents them
SETTINGS = (
    ("rod_item", 0xD3, 1, 65535, True, True, "the rod's item id (where the Mod Loader appended its row)"),
    ("rod_weapon", 0xA0, 1, 65535, True, True, "its global weapon index (the WEPN row)"),
    ("rod_attack_with_shield", 5, 0, 999, False, False, "ATK the rod adds while the other hand holds a shield"),
    ("buff_frames", 4096, 60, 100000, True, False, "buff length in frames"),
    ("buff_amount", 20, 0, 999, False, False, "ATK/DEF/INT a buff adds"),
    ("share_x", 320, 0, 10000, False, False, "buffs reach players within this many px of the caster (x)"),
    ("share_y", 240, 0, 10000, False, False, "... and y"),
    ("leech_hp", 8, 0, 999, False, False, "HP the Alucard Shield's contact heals"),
    ("leech_mp", 1, 0, 999, False, False, "MP (hearts) it gives"),
    ("leech_invulnerable", 96, 0, 10000, True, False, "frames of invulnerability after a contact"),
    ("leech_drain_every", 8, 1, 10000, True, False, "frames per MP drained while guarding with it"),
    ("leech_power", 30, 0, 9999, False, False, "its contact area's spell power"),
)


class ShieldRodError(ValueError):
    pass


def _need(cond, what):
    if not cond:
        raise ShieldRodError(what)


# ------------------------------------------------------------------------------------------------ settings

def settings_text(rod_item, rod_weapon, **values):
    """shield-rod.txt ("key number" lines, "#" comments, decimal point): rod_item / rod_weapon (required) and every
    other key at Dana's value unless given."""
    known = {k for k, *_ in SETTINGS}
    _need(not set(values) - known, "unknown settings: %s" % sorted(set(values) - known))
    values = dict(values, rod_item=rod_item, rod_weapon=rod_weapon)
    lines = ["# Shield Rod (HoD proxy feature shield-rod): written by the Mod Loader"]
    for key, dana, lo, hi, whole, required, what in SETTINGS:
        v = values.get(key, dana)
        _need(isinstance(v, (int, float)) and not isinstance(v, bool) and lo <= v <= hi,
              "%s must be %s..%s" % (key, lo, hi))
        _need(not whole or v == int(v), "%s must be a whole number" % key)
        text = str(int(v)) if v == int(v) else (("%.6f" % float(v)).rstrip("0").rstrip(".") or "0")
        lines.append("# %s%s (Dana: %s)" % (what, ", required" if required else "", dana))
        lines.append("%s %s" % (key, text))
    return "\n".join(lines) + "\n"


# ------------------------------------------------------------------------------------------------ the disc side

def spell_rows(dra):
    """[(mp, power, element)] by spell, from DRA.BIN's equipment table. A row holds two sets of combo bits, +0x20 for
    the item as the first of the pair (here the rod) and +0x1C as the second (the shield). A bit both have is their
    combo, and the hidden rows from COMBO_FIRST on carry it at +0x1C too; the first such row is the spell."""
    _need(len(dra) >= EQUIP_AT + EQUIP_COUNT * EQUIP_SIZE, "DRA.BIN is too short")
    at = [EQUIP_AT + i * EQUIP_SIZE for i in range(EQUIP_COUNT)]
    second_bits = [struct.unpack_from("<I", dra, o + 0x1C)[0] for o in at]
    rod_bits = struct.unpack_from("<I", dra, at[SHIELD_ROD_ROW] + 0x20)[0]
    out = []
    for shield in SHIELD_ROWS:
        combo = rod_bits & second_bits[shield]
        spell = next((o for o, bits in zip(at[COMBO_FIRST:COMBO_END], second_bits[COMBO_FIRST:COMBO_END])
                      if bits & combo), None)
        _need(spell is not None, "no Shield Rod spell row for equipment row %#x" % shield)
        power, element, mp = struct.unpack_from("<h2xH22xH", dra, spell + 8)      # (+8, +0xC, +0x24)
        out.append((mp, power, element))
    return out


# ------------------------------------------------------------------------------------------------ the HoD side

def hod_facts(hod_read=None):
    """{"shields": ((item, sprite) by spell), "sprites": {sprite: (frame count, frame 61 palette, pivots 61+)},
    "axe_walk_box", "axe_swing_box"} from the player's HoD files, or TU2's without hod_read."""
    if hod_read is None:
        import copy
        return copy.deepcopy(TU2)
    items = _ss.shield_items(hod_read)
    shields = tuple(items[n] for n in SHIELD_NAMES)
    sprites, axe = {}, None
    docs = {}
    for name, (_item, sid) in zip(SHIELD_NAMES, shields):
        if sid in sprites:
            if name == "Axe Knight Shield":
                axe = docs[sid]
            continue
        rel = _ss.AR + "P_ARSH%02X.OPD" % sid
        doc = docs[sid] = _ss.OpdDoc(hod_read(rel))
        _ss.refuse_converted(doc, rel, ("T_SF",))   # (the frame numbers here assume the game's own sprite)
        n = len(doc.frames)
        _need(n > FIRST_ART_FRAME and doc.frame_parts(FIRST_ART_FRAME), "P_ARSH%02X has no frame 61" % sid)
        pivots = tuple(struct.unpack_from(">hh", doc.frame_head(i), 33) for i in range(FIRST_ART_FRAME, n))
        sprites[sid] = (n, doc.frame_parts(FIRST_ART_FRAME)[0][7] >> 8, pivots)
        if name == "Axe Knight Shield":
            axe = doc
    _need(axe is not None, "no Axe Knight Shield sprite")

    def boxes(i):
        rec = axe.frames[i]
        return [struct.unpack_from(">hhhh", rec, 45 + 8 * k) for k in range(struct.unpack_from(">H", rec, 39)[0])]
    f = AXE_FRAMES
    _need(len(axe.frames) > f["after"], "the Axe Knight Shield sprite has no frame %d" % f["after"])
    _need(axe.frame_parts(f["shield"]) and not boxes(f["shield"]), "Axe Knight frame 61 is not the shield art")
    for i in (*f["walk"], f["swing"]):
        _need(axe.frame_parts(i) and len(boxes(i)) == 1, "Axe Knight frame %d has no single hitbox" % i)
    return {"shields": shields, "sprites": sprites, "axe_walk_box": boxes(f["walk"][0])[0],
            "axe_swing_box": boxes(f["swing"])[0]}


# ------------------------------------------------------------------------------------------------ the tables

def _patch(raw, base_palette):
    """(key (cell, palette), us, vs) of a drawn primitive: Dana's patch() (build_shield_sotn.py:75-98), its corners'
    u/v inside the 128 cell."""
    clut, tpage = struct.unpack_from("<H", raw, 14)[0], struct.unpack_from("<H", raw, 26)[0]
    us = [raw[i] for i in (12, 24, 36, 48)]
    vs = [raw[i] for i in (13, 25, 37, 49)]
    key = _ss.prim_patch(raw, base_palette)
    if clut in (0x19F, 0x15F):
        pass
    elif clut == 0x190:
        us, vs = [240, 247, 240, 247], [128, 128, 135, 135]
    elif clut == 0 or tpage == 0:
        us, vs = [255] * 4, [255] * 4
    return key, [u % 128 for u in us], [v % 128 for v in vs]


def tables(disc, hod_read=None, traces=None, facts=None):
    """{section name: [record tuples]} in the proxy's order, plus "facts" (the HoD numbers used). traces: a
    hodlib.sotn_sprites.Traces (Dana's or ours), or None to trace the disc's spell code now (hodlib/sotn_trace.py)."""
    files = _ss.check_disc(disc, ["SLUS_000.67", "BIN/WEAPON0.BIN", "DRA.BIN", "BIN/F_GAME.BIN"])
    if traces is None:
        from . import sotn_trace
        traces = _ss.Traces.from_dicts(*sotn_trace.all_traces(disc))
    weapon0 = files["BIN/WEAPON0.BIN"]
    widths = [len(rows[0]) for rows in _ss.notice_messages(files["BIN/F_GAME.BIN"])]
    facts = facts or hod_facts(hod_read)
    _need(len(facts["shields"]) == len(SPELLS), "13 shields expected")

    spells = spell_rows(files["DRA.BIN"])
    shields = []
    for i, ((item, sprite), (mp, power, element)) in enumerate(zip(facts["shields"], spells)):
        shields.append((item, sprite, i, float(mp * MP_SCALE), power, element))
    f = AXE_FRAMES
    axe = [(f["shield"], *f["walk"], f["swing"], f["after"], *facts["axe_walk_box"], *facts["axe_swing_box"])]

    quads, ticks, clips, events, children, notices = [], [], [], [], [], []
    parent_sounds, child_sounds = [], []
    frame_count = {sid: n for sid, (n, _p, _v) in facts["sprites"].items()}
    added = {sid: [] for sid in facts["sprites"]}           # (frame, pivot) appended to each sprite, in order
    for spell, ((_item, sid), slotno) in enumerate(zip(facts["shields"], SLOTS)):
        _need(sid in facts["sprites"], "no frame facts for P_ARSH%02X" % sid)
        base_palette = facts["sprites"][sid][1]
        patch_ids = {}

        def export(trace):
            previous = None
            for fr in trace["frames"]:
                ent = bytes.fromhex(fr["entity"]) if isinstance(fr["entity"], str) else bytes(fr["entity"])
                first_quad = len(quads)
                for p in fr["prims"]:
                    raw = bytes.fromhex(p) if isinstance(p, str) else bytes(p)
                    mode = struct.unpack_from("<H", raw, 50)[0]
                    if mode & 8:
                        continue
                    xy = [struct.unpack_from("<hh", raw, i) for i in (8, 20, 32, 44)]
                    if len(set(xy)) < 3:
                        continue
                    key, us, vs = _patch(raw, base_palette)
                    if key not in patch_ids:
                        patch_ids[key] = frame_count[sid]
                        added[sid].append((frame_count[sid], (0, 0)))
                        frame_count[sid] += 1
                    xy = [c - 160 for pt in xy for c in pt]
                    uv = []
                    for k in range(4):
                        uv += [round(us[k] * 65535 / 127), round(vs[k] * 65535 / 127)]
                    clut, tpage = struct.unpack_from("<H", raw, 14)[0], struct.unpack_from("<H", raw, 26)[0]
                    if mode & 4 or not clut or not tpage:
                        colors = [0xFF000000 | min(255, raw[i] * 2) << 16 | min(255, raw[i + 1] * 2) << 8 |
                                  min(255, raw[i + 2] * 2) for i in (4, 16, 28, 40)]
                    else:
                        colors = [0xFFFFFFFF] * 4
                    priority = struct.unpack_from("<H", raw, 38)[0]
                    role = int(slotno == SKULL_SLOT and min(us) == 80 and max(us) == 111 and min(vs) == 56 and
                               max(vs) == 63)
                    quads.append((patch_ids[key], mode, priority, *xy, *uv, *colors, 128, 128, role))
                x, y = struct.unpack_from("<ii", ent, 0)
                scale = struct.unpack_from("<h", ent, 26)[0] if ent[25] & 1 else 256
                scale_y = struct.unpack_from("<h", ent, 28)[0] if ent[25] & 2 else 256
                frame = struct.unpack_from("<H", ent, 86)[0]
                angle_raw = struct.unpack_from("<h", ent, 0x86)[0]
                move = 0
                if slotno == MEDUSA_SLOT and previous is not None:
                    angle = angle_raw * 2 * math.pi / 4096
                    move = round((x - previous[0]) * math.cos(angle) - (y - previous[1]) * math.sin(angle))
                previous = (x, y)
                visible = int(frame != 0 and struct.unpack_from("<H", ent, 84)[0] != 0)
                ticks.append((x - 160 * 65536, y - 160 * 65536, scale, max(0, frame - 1), visible, first_quad,
                              len(quads) - first_quad, struct.unpack_from("<H", ent, 44)[0], scale_y,
                              struct.unpack_from("<h", ent, 30)[0] if ent[25] & 4 else 0,
                              *struct.unpack_from("<hh", ent, 16), ent[70], ent[71], move, angle_raw))

        code_sha = hashlib.sha256(weapon0[slotno * 0x7000 + 0x4000:(slotno + 1) * 0x7000]).hexdigest()
        parents, kids = traces.checked(slotno, code_sha)   # (both spell traces and every child, of this code)
        for facing in (0, 1):
            data = parents[facing]
            first_tick, first_event = len(ticks), len(events)
            events += [(e["frame"], e["factory"]) for e in data["events"] if "factory" in e]
            parent_sounds.append([(e["frame"], e["sound"]) for e in data["events"] if "sound" in e])
            export(data)
            _need(data["frames"], "spell trace %02d_%d has no ticks" % (slotno, facing))
            clips.append((first_tick, len(data["frames"]), first_event, len(events) - first_event))
        for data in kids:
            first = len(ticks)
            export(data)
            _need(data["frames"], "a child trace of slot %d has no ticks" % slotno)
            child_sounds.append([(e["frame"] - data["start"], e["sound"]) for e in data["events"] if "sound" in e])
            children.append((spell, data["facing"], data["variant"], data.get("function", 9), data["start"], first,
                             len(data["frames"])))
        row = []
        for width in widths:
            row.append(frame_count[sid])
            added[sid].append((frame_count[sid], (width // 2, 0)))
            frame_count[sid] += 1
        notices.append(tuple(row))

    sounds, tracks = [], []
    for track in parent_sounds + child_sounds:
        tracks.append((len(sounds), len(track)))
        sounds += track
    art = []
    for sid in dict.fromkeys(s for _i, s in facts["shields"]):     # (sprites in first-use order, as Dana's dict)
        n, _pal, pivots = facts["sprites"][sid]
        _need(len(pivots) == n - FIRST_ART_FRAME, "P_ARSH%02X: pivots for frames 61..%d expected" % (sid, n - 1))
        rows = [(FIRST_ART_FRAME + k, pv) for k, pv in enumerate(pivots)] + added[sid]
        art += [(sid, frame, px, py, px, py) for frame, (px, py) in rows]
    return {"shields": shields, "axe": axe, "notices": notices, "quads": quads, "ticks": ticks, "clips": clips,
            "events": events, "children": children, "sounds": sounds, "tracks": tracks, "art": art, "facts": facts}


def pack(t):
    """The shield-rod.dat bytes of tables() output."""
    out = bytearray(MAGIC) + struct.pack("<I", VERSION)
    out += struct.pack("<11I", *(len(t[name]) for name, *_ in RECORD))
    for name, fmt, _size, _fixed in RECORD:
        s = struct.Struct(fmt)
        for rec in t[name]:
            try:
                out += s.pack(*rec)
            except struct.error as e:
                raise ShieldRodError("%s record %r does not fit: %s" % (name, rec, e)) from None
    return bytes(out)


# ------------------------------------------------------------------------------------------------ the proxy's reader

def parse_data(b):
    """shieldrod.h's parse_data(), check for check: {section: [records]} or ShieldRodError naming the first failure
    with the proxy's own words."""
    n = len(b)
    if n < HEADER_SIZE or b[:8] != MAGIC:
        raise ShieldRodError("not a shield-rod.dat (magic)")
    if struct.unpack_from("<I", b, 8)[0] != 1:
        raise ShieldRodError("version is not 1")
    count = struct.unpack_from("<11I", b, 12)
    need = HEADER_SIZE + sum(c * r[2] for c, r in zip(count, RECORD))
    if need != n:
        raise ShieldRodError("its size is not what its counts say (%d, file %d)" % (need, n))
    if count[0] != 13 or count[1] != 1 or count[2] != 13 or count[5] != 26 or count[9] != count[5] + count[7]:
        raise ShieldRodError("a fixed table has the wrong count")
    d, at = {}, HEADER_SIZE
    for (name, fmt, size, _fixed), c in zip(RECORD, count):
        d[name] = [struct.unpack_from(fmt, b, at + size * i) for i in range(c)]
        at += size * c
    for i, (item, sprite, spell, mp, power, element) in enumerate(d["shields"]):
        if spell != i or not (0 <= mp < 10000) or power < 0 or power > 100000 or sprite > 0xFF:
            raise ShieldRodError("shield row %d is not valid" % i)
    if any(not -1024 <= v <= 1024 for v in d["axe"][0][7:15]):
        raise ShieldRodError("the axe knight's boxes are not valid")
    nq, nt, ne, ns = len(d["quads"]), len(d["ticks"]), len(d["events"]), len(d["sounds"])
    for t in d["ticks"]:
        if t[5] + t[6] > nq:
            raise ShieldRodError("a tick's quads are outside the table")
    for first, cnt, ef, ec in d["clips"]:
        if not cnt or first + cnt > nt or ef + ec > ne:
            raise ShieldRodError("a clip's ticks or events are outside the tables")
    for spell, facing, _v, _f, _start, first, cnt in d["children"]:
        if spell >= 13 or facing > 1 or not cnt or first + cnt > nt:
            raise ShieldRodError("a child is not valid")
    for first, cnt in d["tracks"]:
        if first + cnt > ns:
            raise ShieldRodError("a sound track is outside the table")
    return d


# ------------------------------------------------------------------------------------------------ the builder

def shield_rod_data(disc, hod_read=None, traces=None):
    """(shield-rod.dat bytes, report dict). The bytes pass the proxy's parse_data() (checked here). Every error is a
    ShieldRodError."""
    try:
        return _shield_rod_data(disc, hod_read, traces)
    except ShieldRodError:
        raise
    except Exception as e:  # noqa: BLE001  (a disc, sprite or trace error: one type for the caller)
        raise ShieldRodError("shield-rod.dat could not be made (%s: %s)" % (type(e).__name__, e)) from e


def _shield_rod_data(disc, hod_read, traces):
    t0 = time.time()
    t = tables(disc, hod_read, traces)
    blob = pack(t)
    parse_data(blob)
    sound_ids = sorted({s[1] for s in t["sounds"]})
    facts = t["facts"]
    tu2_diff = [k for k in ("shields", "sprites", "axe_walk_box", "axe_swing_box")
                if _norm(facts[k]) != _norm(TU2[k])]
    report = {
        "size": len(blob),
        "sha256": hashlib.sha256(blob).hexdigest(),
        "seconds": round(time.time() - t0, 2),
        "counts": {name: len(t[name]) for name, *_ in RECORD},
        "hod_numbers": "built-in TU2" if hod_read is None else "player's files",
        "hod_numbers_differ_from_tu2": tu2_diff,
        "shields": [{"spell": SPELLS[i], "item": s[0], "sprite": s[1], "mp": s[3], "power": s[4], "element": s[5]}
                    for i, s in enumerate(t["shields"])],
        "notice_frames": [list(r) for r in t["notices"]],
        "goddess_message_frame": t["notices"][6][5],
        "sound_ids": sound_ids,
        "bank_cues_needed": ["SE_SR_%04X" % i for i in sorted(set(sound_ids) | {0x634, 0x64B})],
        "settings_defaults": {k: v for k, v, *_ in SETTINGS},
    }
    return blob, report


def _norm(v):
    if isinstance(v, dict):
        return {k: _norm(x) for k, x in v.items()}
    if isinstance(v, (list, tuple)):
        return tuple(_norm(x) for x in v)
    return v
