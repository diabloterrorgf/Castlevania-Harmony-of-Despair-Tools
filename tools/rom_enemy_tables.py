"""Makes the Enemy Maker's "From a ROM..." picker tables (tools/hodlib/rom_enemies/<table>.json) from the author's own
ROMs (FROM_SCRATCH_ENEMY_DESIGN.md, "ROM art and sound for enemies made from scratch"). The tables hold offsets, file
paths, frame numbers, animation timings and sha256 only: no pixels, no sounds, no text but the enemies' names.

  python tools/rom_enemy_tables.py                 (every table, from the files at the checkout root)
  python tools/rom_enemy_tables.py --cotm ROM --ooe ROM --oos JAR --out DIR --check

Circle of the Moon (AAME, table "cotm", source cotm-enemy):
  * enemy i's rows: graphics 0x080CDAA8 + 16 i, sprite 0x080CD400 + 12 i (142 sprite rows: the graphics table follows
    them); hodlib/cotm_gfx.enemy_sprite reads them.
  * animations: the sprite row's script pointer is the first; the enemy's other animations follow it in the ROM, one
    after another, each (u16 ticks, u16 part index) steps ended by a word with 0x8000 set. A step names the frame by
    the index of its first part in the enemy's part list (not by frame number): frame k starts at the sum of the part
    counts of frames 0..k-1. Reading stops at the first script that does not fit (a part index that starts no frame,
    0 ticks) or at another row's data.
  * names: CotM has no enemy list and no readable name text; COTM_ENEMIES below gives the commonly used names, picked
    by looking at each sprite (curated, see its note). Sounds: not in the enemies' data (each AI calls the sound
    function with its own numbers), so none are listed.

Order of Ecclesia (YR9E, table "ooe", source ds-sprite):
  * names: the game's text list (RAM 0x021FACC0 in overlay 0, a u32 per string; a string is a 2-byte header then bytes
    + 0x20, ended by 0xEA), enemy names from string 0x2DA + enemy id (DSVEdit's TEXT_REGIONS, checked: they read).
  * files: the game's per-enemy load list (RAM 0x020F2814 + 4 id, in the arm9: a pointer to (u32 value, u32 type)
    records ended by 0xFFFFFFFF; type 1 a page file's asset index, 2 a sprite (so/) or skeleton asset index, 3 the
    palette list's RAM address). DSVEdit's ENEMY_FILES_TO_LOAD_LIST, checked on the ROM.
  * animations: the so/ file's own list (u32 steps, u32 first step; a step u16 frame, u16 ticks). The file names no
    animation and has no loop flag: they are anim<k>, loop true.
  * only enemies whose every part uses palette 0 of their list (one palette per frame in the Enemy Maker).
  * sounds: the enemy's sound ids are in its AI code, not in data the table can follow: none are listed.

Order of Shadows (J2ME, table "oos", source j2me-frames; hodlib/j2me.py, ROM_ART_RECIPES.md section 22):
  * enemies: the ones the rooms place (ssguile type 2 objects: value 0 the kind, value 3 its picture's resource
    number); names from the game's enemy name list (resource 259, line = kind). Frames: the picture cut as the game
    cuts it (metainfo.bin's frame width, the picture's full height).
  * animations: none. The game steps its enemies' frames in its code (and its "DAC" scripts), not in data the table
    can read: the author makes them in the Anims tab.
  * sounds: the .jar's MIDI files (the phone's music and effects), by resource number, rendered by the tools' synth.
  * accept: the game code and metainfo.bin's sha256 (the same in both v1.0.8 builds, the A1000 one and the generic one,
    whose data files are all the same), so either .jar or the .zip of both is taken.

Nothing from the ROMs is written but the table JSON; the ROMs are only read.
"""
import argparse
import hashlib
import json
import os
import re
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from hodlib import cotm_gfx as cg, dumps, resrecipes, romart, romsound  # noqa: E402

REPO = os.path.dirname(HERE)
OUT = os.path.join(HERE, "hodlib", "rom_enemies")
COTM_ZIP = os.path.join(REPO, "Castlevania - Circle of the Moon (USA).zip")
OOE_ZIP = os.path.join(REPO, "Castlevania - Order of Ecclesia (USA) (En,Fr).zip")
OOS_JAR = os.path.join(REPO, "Castlevania-Order-of-Shadows_J2ME_EN_v108-Motorola-A1000.jar")

COTM_ROWS = (cg.GFX_TABLE - cg.SPRITE_TABLE) // 12          # 142 sprite rows before the graphics table
COTM_NOTE = "Name by look: CotM keeps no enemy name text; the commonly used name"
# (index, id, name, extra note): the sprite rows identified by drawing them (2026-12-05). Rows 105-141 repeat earlier
# rows (palette swaps or the same sprite) and are left out; rows whose enemy could not be named with confidence too.
COTM_ENEMIES = [
    (6, "skeleton", "Skeleton", None),
    (7, "skeleton_bomber", "Skeleton Bomber", "row confirmed by the CotM ports (cotm_bomber_art)"),
    (9, "skeleton_spear", "Skeleton (spear)", "a skeleton with a spear; its CotM name is not certain"),
    (20, "axe_armor", "Axe Armor", None),
    (21, "flame_armor", "Flame Armor", None),
    (22, "fire_demon", "Fire Demon", None),
    (23, "ice_armor", "Ice Armor", None),
    (24, "thunder_armor", "Thunder Armor", None),
    (30, "ice_demon", "Ice Demon", None),
    (32, "thunder_demon", "Thunder Demon", None),
    (34, "wind_demon", "Wind Demon", None),
    (37, "earth_demon", "Earth Demon", None),
    (39, "man_eater", "Man Eater", "a man-eating plant; its CotM name is not certain"),
    (50, "poison_worm", "Poison Worm", "row confirmed by the CotM ports (cotm_enemy_art)"),
    (54, "lizard_man", "Lizard Man", None),
    (55, "minotaur", "Minotaur", None),
    (56, "red_minotaur", "Red Minotaur", None),
    (86, "witch", "Witch", None),
    (88, "griffin", "Griffin", None),
    (90, "arachne", "Arachne", None),
]

OOE_TEXT_LIST, OOE_ENEMY_NAMES, OOE_FILES_LIST = 0x021FACC0, 0x2DA, 0x020F2814
OOE_SDAT = "data/sound_data.sdat"   # (its streams: the enemies' voices STRM_EN_*)
# (common enemies of Order of Ecclesia, by the game's enemy id; each checked: one so/ sprite, pages in sc/, a palette
# list in the arm9, every part on palette 0)
OOE_ENEMIES = [0x00, 0x01, 0x02, 0x05, 0x0C, 0x0D, 0x1B, 0x26, 0x3A, 0x48, 0x4B, 0x60]


class TableError(ValueError):
    pass


def _need(cond, what):
    if not cond:
        raise TableError(what)


def slug(name):
    return re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_")


def sha(b):
    return hashlib.sha256(b).hexdigest()


# ------------------------------------------------------------------------------------------------ Circle of the Moon

def cotm_anims(rom, sp, stop):
    """The enemy's animations: [[(frame, ticks)], ...] read from its row's script on (see the module doc)."""
    starts, c = {}, 0
    for k, f in enumerate(sp.frames):
        starts[c] = k
        c += len(f)
    off, out = sp.offsets["script"], []
    while off + 4 <= len(rom) and (not out or off not in stop):
        steps, at = [], off
        while True:
            if at + 4 > len(rom):
                steps = None
                break
            ticks, part = struct.unpack_from("<HH", rom, at)
            at += 4
            if ticks & 0x8000:
                break
            if ticks == 0 or part not in starts or len(steps) >= romart.MAX_STEPS:
                steps = None
                break
            steps.append((starts[part], ticks))
        if not steps:
            break
        out.append(steps)
        off = at
    return out


def cotm_table(zip_path):
    d = dumps.open_dump(zip_path, "gba-rom")
    try:
        _need(d.game_code == cg.GAME_CODE, "%s is %s, not Circle of the Moon (USA)" % (zip_path, d.game_code))
        rom = d.read_range(0, cg.ROM_SIZE)
    finally:
        d.close()
    cg.check_rom(rom)
    whole = sha(rom)
    stop = set()        # (every row's data: an animation list never runs into one)
    for i in range(COTM_ROWS):
        for k in range(4):
            stop.add(struct.unpack_from("<I", rom, cg.GFX_TABLE + 16 * i + 4 * k)[0] - cg.BASE)
        for k in range(2):
            stop.add(struct.unpack_from("<I", rom, cg.SPRITE_TABLE + 12 * i + 4 * k)[0] - cg.BASE)
    files = [{"name": "raw/rom/rom.bin", "from": "rom", "get": {"offset": 0, "size": cg.ROM_SIZE}, "sha256": whole}]
    label = romart.ROMS["AAME"]["name"]
    enemies = []
    for index, eid, name, extra in COTM_ENEMIES:
        _need(0 <= index < COTM_ROWS, "row %d" % index)
        sp = cg.enemy_sprite(rom, index)
        _need(len(sp.banks()) == 1, "%s: parts on %d palettes" % (name, len(sp.banks())))
        anims = cotm_anims(rom, sp, stop)
        _need(anims, "%s: no animation read" % name)
        enemies.append({
            "id": eid, "name": name, "note": COTM_NOTE + ("; " + extra if extra else ""),
            "files": files, "sources": {"body": {"format": "cotm-enemy", "enemy": index}},
            "frames": [{"src": "body", "frame": n} for n in range(len(sp.frames))],
            "palette": 0,
            "anims": [{"name": "anim%d" % k, "keys": [[f, t] for f, t in a], "loop": True}
                      for k, a in enumerate(anims)]})
    from hodlib import gba_m4a
    songs = gba_m4a.find_engine(rom).songs
    return {"game": "AAME", "table": "cotm", "label": label + " ROM", "kind": "gba-rom",
            "accept": [{"id": "usa", "label": label, "game_code": "AAME", "files": {}, "sha256": whole}],
            # (sounds an author may add: any m4a song number; none is tied to an enemy here, its AI code plays them;
            # the whole ROM is every enemy's file already)
            "sounds": {"format": "m4a-song", "songs": songs, "files": []},
            "enemies": enemies}


# ------------------------------------------------------------------------------------------------ Order of Ecclesia

def _file_entry(rom, key):
    r = romart._range_of(key) if key.startswith("@") else None
    return {"name": "raw/rom/" + key.replace("@", "range_").replace(":", "_"), "from": "rom",
            "get": {"offset": r[0], "size": r[1]} if r else {"path": key}, "sha256": rom.sha256(key)}


def ooe_text(mem, ov0, n):
    def read(at, size):
        for m in (mem, ov0):
            try:
                return m.read(at, size)
            except romart.RomArtError:
                pass
        raise TableError("text %d: RAM 0x%08X is in no code read" % (n, at))
    p = struct.unpack("<I", read(OOE_TEXT_LIST + 4 * n, 4))[0]
    raw = read(p + 2, 64)
    _need(0xEA in raw, "text %d: no end" % n)
    s = raw[:raw.index(0xEA)]
    _need(all(c < 0x5F for c in s), "text %d: not plain letters" % n)
    return "".join(chr(c + 0x20) for c in s)


def ooe_table(zip_path):
    import ds_sprite_info as dsi
    r = dsi.Rom(zip_path)
    try:
        _need(r.code == "YR9E", "%s is %s, not Order of Ecclesia (USA)" % (zip_path, r.code))
        ov0 = romart._DsMemory([0], r.files)
        label = romart.ROMS["YR9E"]["name"]
        enemies = []
        for e in OOE_ENEMIES:
            name = ooe_text(r.mem, ov0, OOE_ENEMY_NAMES + e)
            at, pages, sprites, pals = r.u32(OOE_FILES_LIST + 4 * e), [], [], []
            for _ in range(64):
                v, t = r.mem.unpack("<II", at)
                at += 8
                if v == 0xFFFFFFFF or t == 0xFFFFFFFF:
                    break
                if t == 1:
                    pages.append(r.asset_list[v])
                elif t == 2:
                    sprites.append(r.asset_list[v])
                elif t == 3:
                    pals.append(v)
                else:
                    raise TableError("%s: load list type %d" % (name, t))
            so = [s for s in sprites if re.match(r"so2?/.+\.dat\Z", s)]
            _need(len(so) == 1 and pages and len(pals) == 1, "%s: sprites %s, pages %s, palettes %d" % (
                name, sprites, pages, len(pals)))
            where = r.where(pals[0])
            _need(where == "arm9", "%s: palette list 0x%08X not in the arm9" % (name, pals[0]))
            src = {"format": "ds-sprite", "sprite": so[0], "pages": pages, "palettes": {"ram": "0x%08X" % pals[0]},
                   "code": ["arm9"]}
            spec = romart._ds_source(src, name, 0x7FFFFFFF)
            sp = romart._DsSprite(spec, r.files)
            used = set()
            for n in range(sp.nframes):
                _, _, cnt, _, off = sp.src.unpack("<HBBII", sp.frames_at + 12 * n)
                for k in range(cnt):
                    used.add(sp.src.unpack("<hhHHHHBBBB", sp.parts_at + off + 16 * k)[8])
                sp.image(n)
            _need(used <= {0}, "%s: parts on palettes %s" % (name, sorted(used)))
            anims = []
            for a in range(sp.nanims):
                count, start = sp.src.unpack("<II", sp.anims_at + 8 * a)
                keys = [list(sp.src.unpack("<HH", sp.steps_at + start + 8 * k)) for k in range(count)]
                _need(all(f < sp.nframes for f, _ in keys), "%s anim %d: a frame past the sprite's" % (name, a))
                if keys:
                    anims.append({"name": "anim%d" % a, "keys": keys, "loop": True})
            _need(anims, "%s: no animation" % name)
            enemies.append({
                "id": slug(name), "name": name, "note": "Enemy id 0x%02X; name from the game's text" % e,
                "files": [_file_entry(r.files, k) for k in romart._ds_inputs(spec)],
                "sources": {"body": src},
                "frames": [{"src": "body", "frame": n} for n in range(sp.nframes)],
                "palette": 0, "anims": anims})
        ids = [x["id"] for x in enemies]
        _need(len(set(ids)) == len(ids), "two enemies with one id")
        # (sounds an author may add: the sdat's enemy streams STRM_EN_*, by name; which one an enemy plays is in its
        # AI code, so none is tied to an enemy here)
        sdat = romsound.Sdat(r.files.read_file(OOE_SDAT))
        at, n = sdat._record(sdat.symb, romsound.SDAT_TYPES["strm"])
        names = []
        for i in range(n):
            q = struct.unpack_from("<I", sdat.d, at + 4 + 4 * i)[0]
            if q:
                nm = sdat.d[sdat.symb + q:sdat.d.index(b"\0", sdat.symb + q)].decode("ascii")
                if nm.startswith("STRM_EN_") and romsound.SYMBOL_RE.match(nm):
                    names.append(nm)
        _need(names, "no STRM_EN_ streams in %s" % OOE_SDAT)
        return {"game": "YR9E", "table": "ooe", "label": label + " ROM", "kind": "nds-rom",
                "accept": [{"id": "usa", "label": label, "game_code": "YR9E",
                            "files": {"ftc/arm9.bin": r.files.sha256("ftc/arm9.bin")}}],
                "sounds": {"format": "sdat-strm", "sdat": OOE_SDAT, "strm": sorted(names),
                           "files": [_file_entry(r.files, OOE_SDAT)]},
                "enemies": enemies}
    finally:
        r.dump.close()


# ------------------------------------------------------------------------------------------------ Order of Shadows

def _jar_file(jar, key, name):
    return {"name": "raw/rom/" + name, "from": "rom", "get": {"path": key}, "sha256": sha(jar.read_file(key))}


def oos_table(jar_path):
    from hodlib import j2me
    d = dumps.open_dump(jar_path, "j2me-jar")
    try:
        _need(d.game_code == j2me.GAME_CODE, "%s is not Castlevania: Order of Shadows" % jar_path)
        props = j2me.metainfo(d.read_file(j2me.META))
        meta = _jar_file(d, j2me.META, "metainfo.bin")
        label = j2me.GAME_NAME
        enemies = []
        for rid, (kind, name) in j2me.enemy_sheets(d).items():
            png = d.read_file(str(rid))
            n = len(j2me.frame_rects(png, props, rid))
            src = {"format": "j2me-frames", "file": str(rid)}
            romart._source("body", src, j2me.GAME_CODE, False)
            title = name.title()
            enemies.append({
                "id": slug(name), "name": title,
                "note": "Resource %d; name from the game's enemy list (line %d); the game animates it in code: "
                        "make its animations in the Anims tab" % (rid, kind),
                "files": [_jar_file(d, str(rid), "res_%d.png" % rid), meta], "sources": {"body": src},
                "frames": [{"src": "body", "frame": k} for k in range(n)], "palette": 0, "anims": []})
        ids = [x["id"] for x in enemies]
        _need(enemies and len(set(ids)) == len(ids), "enemies: %s" % ids)
        midi = sorted((int(k) for k in d.listing() if k.isdigit() and j2me.is_midi(d.read_file(k))))
        _need(midi, "no MIDI files in %s" % jar_path)
        return {"game": j2me.GAME_CODE, "table": "oos", "label": label, "kind": "j2me-jar",
                "accept": [{"id": "v108", "label": label + " v1.0.8", "game_code": j2me.GAME_CODE,
                            "files": {j2me.META: meta["sha256"]}}],
                # (sounds an author may add: the MIDI files by resource number; which one an enemy plays is in the
                # game's code, so none is tied to an enemy here)
                "sounds": {"format": "j2me-midi", "midi": [str(k) for k in midi],
                           "files": [_jar_file(d, str(k), "res_%d.mid" % k) for k in midi]},
                "enemies": enemies}
    finally:
        d.close()


def write(path, table):
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(table, f, indent=1)
        f.write("\n")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--cotm", default=COTM_ZIP, help="Circle of the Moon (USA): .gba or a .zip holding one")
    ap.add_argument("--ooe", default=OOE_ZIP, help="Order of Ecclesia (USA): .nds or a .zip holding one")
    ap.add_argument("--oos", default=OOS_JAR, help="Order of Shadows (J2ME): its .jar, or the .zip holding the two")
    ap.add_argument("--out", default=OUT)
    ap.add_argument("--check", action="store_true", help="compare with the tables there instead of writing")
    a = ap.parse_args(argv)
    bad = 0
    for name, make, rom in (("cotm", cotm_table, a.cotm), ("ooe", ooe_table, a.ooe), ("oos", oos_table, a.oos)):
        if not os.path.isfile(rom):
            print("skip %s: no ROM at %s" % (name, rom))
            continue
        t = make(rom)
        path = os.path.join(a.out, name + ".json")
        if a.check:
            with open(path, encoding="utf-8") as f:
                same = json.load(f) == t
            print("%s: %s" % (path, "same" if same else "DIFFERS"))
            bad += not same
        else:
            os.makedirs(a.out, exist_ok=True)
            write(path, t)
            print("wrote %s (%d enemies)" % (path, len(t["enemies"])))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
