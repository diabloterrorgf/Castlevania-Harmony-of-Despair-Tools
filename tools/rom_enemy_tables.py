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
  * names: CotM has no enemy list and no readable name text; hodlib/cotm_enemies.py holds our list of the commonly used
    names, each checked against its picture. Sounds: not in the enemies' data (each AI calls the sound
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

Harmony of Dissonance (ACHE, table "hodis") and Aria of Sorrow (A2CE, table "aos"; both source gba-sprite, one for each sheet an enemy and its shots are drawn from):
  * enemies: every row of the game's list that drew itself in the test room (hodlib/hodis_enemies.py, aos_enemies.py), with the game's own names.
  * which sheets, palettes and animations belong to an enemy stands only in its code: <table>_pictures.json keeps the places
    seen there (offsets only), and `--<table>-watch FOLDER` makes it anew from every enemy's reading (minutes: it runs them
    all). Its frames and the animations' steps are read from the ROM here.
  * sounds: any m4a song number, as for Circle of the Moon.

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
from hodlib import ooe_enemies, aos_enemies, castle_room, cotm_enemies, cotm_gfx as cg, dumps, enemy_parts, gba_art, hodis_enemies, nds_sseq, por_enemies, resrecipes, romart, romsound  # noqa: E402

REPO = os.path.dirname(HERE)
OUT = os.path.join(HERE, "hodlib", "rom_enemies")
COTM_ZIP = os.path.join(REPO, "Castlevania - Circle of the Moon (USA).zip")
HODIS_ZIP = os.path.join(REPO, "Castlevania - Harmony of Dissonance (USA).zip")
AOS_ZIP = os.path.join(REPO, "Castlevania - Aria of Sorrow (USA).zip")
OOE_ZIP = os.path.join(REPO, "Castlevania - Order of Ecclesia (USA) (En,Fr).zip")
POR_ZIP = os.path.join(REPO, "Castlevania - Portrait of Ruin (USA).zip")
OOS_JAR = os.path.join(REPO, "Castlevania-Order-of-Shadows_J2ME_EN_v108-Motorola-A1000.jar")

COTM_ROWS = (cg.GFX_TABLE - cg.SPRITE_TABLE) // 12          # 142 sprite rows before the graphics table
COTM_NOTE = "CotM keeps no enemy name text; the commonly used name, checked against the picture"
# Every enemy but the bosses (cotm_enemies.BOSSES: they load their pictures piece by piece); the names are
# cotm_enemies.NAMES, checked against the pictures (2026-12-27). An id stays what it was first called: enemies made with
# it name it.
COTM_OLD_IDS = {9: "skeleton_spear", 22: "fire_demon", 54: "lizard_man", 56: "red_minotaur", 88: "griffin"}
COTM_ENEMIES = [(i, COTM_OLD_IDS.get(i) or cotm_enemies.key_of(i).split(":")[1], cotm_enemies.NAMES[i], None)
                for i in range(cotm_enemies.ROWS) if i not in cotm_enemies.BOSSES]

PICTURES = os.path.join(HERE, "hodlib", "%s_pictures.json")
LOOKS = os.path.join(HERE, "hodlib", "enemy_looks.json")       # (what the ROMs' lists don't say of how an enemy looks: with_looks)
LOUDNESS = os.path.join(HERE, "hodlib", "%s_loudness.json")          # (how much softer its sounds are played, hodlib/loudness.py)
CASTLE_NOTE = "Name from the game's text"

OOE_TEXT_LIST, OOE_ENEMY_NAMES, OOE_FILES_LIST = 0x021FACC0, 0x2DA, 0x020F2814
OOE_SSAR = "SAR_SE_00"                 # (its one archive of sound effects)
OOE_SDAT = "data/sound_data.sdat"  # (its streams: the enemies' voices STRM_EN_*)
OOE_NOISES = ("STRM_GM_TREASURE_BOX",)       # (streams of the castle's things an enemy plays too, as loud as its effects: the Mimic opens like a chest)
# (Order of Ecclesia's enemies by the game's enemy id: all with one so/ sprite, pages in sc/ and a palette list in the arm9. Left out: those
# built of joints and the bosses. The Jiang Shi's colours are in the overlay of its own)
OOE_JOINTS = (0x11, 0x16, 0x1A, 0x1C, 0x1E, 0x24, 0x29, 0x35, 0x39, 0x3B, 0x52, 0x54, 0x55, 0x5A, 0x5B, 0x63, 0x64, 0x66, 0x68, 0x69, 0x6A, 0x6B)
OOE_ENEMIES = [e for e in range(0x6C) if e not in OOE_JOINTS]
OOE_OVERLAYS = {0x67: 29}
# {enemy id: (the palette it is drawn with, the animation it shows first)}, where that isn't 0, 0: several share one sheet and palette list with another
# enemy, and only their code tells them apart. As read by hodlib/ooe_enemies.py.
OOE_SHOWN = {14: (0, 1), 24: (0, 1), 25: (3, 0), 48: (3, 0), 49: (0, 4), 51: (0, 3), 54: (0, 2), 64: (0, 1), 65: (0, 5), 80: (1, 0), 95: (0, 1), 97: (2, 0), 101: (1, 0)}


# {enemy id: what it draws besides its own sheet: another enemy it brings (its id), or None: its own sheet in the colours all share (ink, a glow), or
# (the place of a sprite in the code, its overlay): its own pages and colours}
OOE_ALSO = {19: None, 62: 0x47, 66: 9, 88: None, 11: 1, 34: 0, 39: (0x022A6180, 22)}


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

def with_looks(table, enemies):
    """The enemies with what enemy_looks.json says of them, measured in the test room (numbers only; {table: {id: ...}}):
    palette    its row of the sheet's colours (sisters share a sheet, and only their code says which row and which animations are whose)
    palettes   {row: [pictures of its sheet, another source's as "part1:10", or a source's name: all of it]} of the pictures that are drawn in another row than the rest
    first      the animation that shows it as it stands or walks: the picker's picture, and what a new enemy does first
    stand      pictures (a number, or a frame of parts) of an animation "stand" put before the others: for those built of pieces, whose
               other animations show one piece, and those whose code picks its pictures
    pages      more pages of pictures its code loads, one by one, after the first (Harmony of Dissonance)
    whole      true: its code draws all parts of a picture in its one row, not each in its own
    drop       pictures that are no picture of it (empty ones, test tiles, somebody else's in wrong colours)
    name       where the game calls two enemies the same"""
    with open(LOOKS, encoding="utf-8") as f:
        looks = json.load(f)[table]
    _need(set(looks) <= {e["id"] for e in enemies}, "enemy_looks.json names an enemy the table %s has not" % table)
    for e in enemies:
        k = looks.get(e["id"], {})
        e["name"], e["palette"] = k.get("name", e["name"]).strip(), k.get("palette", e["palette"])
        if k.get("whole"):
            _need(e["sources"]["body"].pop("part_palettes", None), "%s: its parts have one colour as it is" % e["id"])
        frames, anims, row = e["frames"], e["anims"], {}
        for pal, which in k.get("palettes", {}).items():
            for w in which:
                row[w] = int(pal)
        for f in frames:
            pal = row.get(f["frame"] if f["src"] == "body" else "%s:%d" % (f["src"], f["frame"]), row.get(f["src"], e["palette"]))
            if pal != e["palette"]:
                f["palette"] = pal
        kept = [n for n, f in enumerate(frames) if f["src"] != "body" or f["frame"] not in k.get("drop", ())]
        _need(len(frames) - len(kept) == len(k.get("drop", ())), "%s: a picture to drop is not there" % e["id"])
        at = {n: i for i, n in enumerate(kept)}
        frames[:] = [frames[n] for n in kept]
        for a in anims:
            a["keys"] = [[at[n], t] for n, t in a["keys"] if n in at]
        anims[:] = [a for a in anims if a["keys"]]
        if "stand" in k:
            if len(anims) == 1 and anims[0]["name"] == "anim0" and anims[0]["keys"] == [[0, 8]]:      # (the one made up for an enemy without any)
                anims.clear()
            keys = []
            for x in k["stand"]:
                if isinstance(x, dict):
                    frames.append(x)
                    keys.append([len(frames) - 1, 8])
                else:
                    keys.append([next(i for i, f in enumerate(frames) if f.get("src") == "body" and f["frame"] == x), 8])
            anims.insert(0, {"name": "stand", "keys": keys, "loop": True})
        if "first" in k:
            _need(k["first"] in {a["name"] for a in anims}, "%s: no animation %s" % (e["id"], k["first"]))
            anims.sort(key=lambda a: a["name"] != k["first"])
    return enemies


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


# ------------------------------------------------------------------------------------------------ Harmony of Dissonance, Aria of Sorrow

CASTLES = {"hodis": ("ACHE", hodis_enemies), "aos": ("A2CE", aos_enemies)}      # table: (the ROM's code, what reads its enemies)


def _castle_rom(game, zip_path):
    code = CASTLES[game][0]
    d = dumps.open_dump(zip_path, "gba-rom")
    try:
        _need(d.game_code == code, "%s is %s, not %s" % (zip_path, d.game_code, gba_art.label(code)))
        rom = d.read_range(0, gba_art.ROM_SIZE)
    finally:
        d.close()
    _need(gba_art.release(rom, code)[1] == code, "%s is not the USA cartridge" % zip_path)
    return rom


MADE_OF_PARTS = {"hodis": (17, 29, 52, 53, 65, 81, 85, 95), "aos": ()}   # (the big armours; the others wait: enemy_parts.py)


def castle_parts(game, rom, row):
    """The entry of an enemy whose body is made of parts: its sheets only."""
    if row not in MADE_OF_PARTS[game]:
        return None
    raw = enemy_parts.record(CASTLES[game][1], rom, row)
    return {"sources": {enemy_parts.source(n): {k: "0x%X" % v for k, v in s.items()} for n, s in enumerate(raw["sheets"])},
            "palette": 0, "anims": [], "parts": True}


def castle_watched(game, rom, row):
    """One enemy's entry of <game>_pictures.json, from its reading."""
    out, sources = CASTLES[game][1].watched(rom, row, table={})
    if not sources:
        return castle_parts(game, rom, row)
    anims = []
    for a in out["anims"]:
        src = {out["frames"][f]["rom"]["src"] for f, _ in a["keys"]}
        if len(src) == 1 and a["number"] >= CASTLES[game][1].CODE_END:      # (below: frames its code picks, no animation of the ROM)
            anims.append([src.pop(), "0x%X" % a["number"], a["loop"]])
    first = next((f["palette"] for f in out["frames"] if f["rom"]["src"] == "body"), None)
    if first is None:                # (Legion: no frame of it can be drawn from its own pages)
        return None
    return {"sources": {k: {x: "0x%X" % v for x, v in s.items()} for k, s in sources.items()}, "palette": first, "anims": anims}


def castle_table(game, zip_path):
    code, reader = CASTLES[game]
    rom = _castle_rom(game, zip_path)
    whole = sha(rom)
    with open(PICTURES % game, encoding="utf-8") as f:
        pictures = json.load(f)
    files = [{"name": "raw/rom/rom.bin", "from": "rom", "get": {"offset": 0, "size": len(rom)}, "sha256": whole}]
    label = romart.ROMS[code]["name"]
    hr, enemies, done = reader.Rom(rom), [], set()
    with open(LOOKS, encoding="utf-8") as f:
        looks = json.load(f)[game]
    for row, key in enumerate(reader.keys(hr)):
        eid = key.split(":")[1]
        if eid not in pictures:
            continue
        p, sources, frames, at = pictures[eid], {}, [], {}
        for k, s in p["sources"].items():
            g = int(s["gfx"], 16)
            more = looks.get(eid, {}).get("pages", []) if k == "body" else []          # (pages its code loads one by one)
            sources[k] = {"format": "gba-sprite", "sprite": s["sprite"], "palettes": s["palettes"],
                          **({"pages": [s["gfx"]] + more} if rom[g] < 2 else {"gfx_list": s["gfx"]})}
            sprite = gba_art.Sprite(rom, game, int(s["sprite"], 16), eid)
            pages = 1 + len(more) if rom[g] < 2 else len(gba_art.gfx_list(rom, g, eid))
            for n, parts in enumerate(sprite.frames):
                if parts and all(q[6] < pages for q in parts):
                    at[k, n] = len(frames)
                    frames.append({"src": k, "frame": n})
        done.add(eid)
        if not frames:                   # (Legion: its parts lie on pages other actors load)
            continue
        anims = []
        for src, where, loop in p["anims"]:
            keys = [[at[src, f], min(max(t, 1), 0x7FFF)] for f, t, _, _ in reader.animation(hr, int(where, 16)) if (src, f) in at]
            if keys:
                anims.append({"name": "anim_" + where[2:].lower(), "keys": keys, "loop": loop})
        if not anims:                    # (its code picks its frames)
            anims.append({"name": "anim0", "keys": [[0, 8]], "loop": True})
        enemies.append({"id": eid, "name": reader.name(hr, row), "note": CASTLE_NOTE, "files": files, "sources": sources,
                        "frames": frames, "palette": p["palette"], "anims": anims,
                        **({"parts": True} if p.get("parts") else {})})
    _need(done == set(pictures), "%s_pictures.json names an enemy the game has not" % game)
    from hodlib import gba_m4a
    return {"game": code, "table": game, "label": label + " ROM", "kind": "gba-rom",
            "accept": [{"id": "usa", "label": label, "game_code": code, "files": {}, "sha256": whole}],
            "sounds": {"format": "m4a-song", "songs": gba_m4a.find_engine(rom).songs, "files": []}, "enemies": with_looks(game, enemies)}


def hodis_table(zip_path):
    return castle_table("hodis", zip_path)


def aos_table(zip_path):
    return castle_table("aos", zip_path)


def castle_watch(game, zip_path, folder):
    """Reads every enemy (each into a file of `folder`, so several can share the work; an empty one was stopped: delete it), then writes
    <game>_pictures.json."""
    reader = CASTLES[game][1]
    rom = reader.Rom(_castle_rom(game, zip_path))
    os.makedirs(folder, exist_ok=True)
    out = {}
    for row, key in enumerate(reader.keys(rom)):
        path = os.path.join(folder, "%d.json" % row)
        try:
            open(path, "x").close()
        except FileExistsError:
            continue
        got = castle_watched(game, rom, row)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(got, f)
        print("read", key, flush=True)
    for row, key in enumerate(reader.keys(rom)):
        with open(os.path.join(folder, "%d.json" % row), encoding="utf-8") as f:
            text = f.read()
        if not text:
            print("another run still reads %s: start again when it is done" % key)
            return 1
        if json.loads(text):
            out[key.split(":")[1]] = json.loads(text)
    write(PICTURES % game, out)
    print("wrote %s (%d enemies)" % (PICTURES % game, len(out)))
    return 0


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


def ds_entry(files, name, note, src, rows, before):
    """The picker's entry of one DS enemy: its ds-sprite source, and how many palettes its list has. before: the entries there are."""
    sp = romart._DsSprite(romart._ds_source(src, name, 0x7FFFFFFF), files)
    used, at = set(), {}
    for n in range(sp.nframes):                  # (some frames lie on pages or in colours that something else loads)
        own = set(sp.part_palettes(n))
        if own and max(own) < rows and all(q[6] in sp.page_of for q in sp.parts(n)):
            sp.image(n)
            at[n] = len(at)
            used |= own
    _need(at, "%s: no frame can be drawn" % name)
    if used != {0}:                              # (each part in its own palette; older tools don't know it and refuse)
        src["part_palettes"] = True
    spec, anims = romart._ds_source(src, name, 0x7FFFFFFF), []
    for a in range(sp.nanims if sp.anims_at else 0):          # (the Great Armor's file names one and has no list)
        count, start = sp.src.unpack("<II", sp.anims_at + 8 * a)
        keys = [list(sp.src.unpack("<HH", sp.steps_at + start + 8 * k)) for k in range(count)]
        _need(all(f < sp.nframes for f, _ in keys), "%s anim %d: a frame past the sprite's" % (name, a))
        keys = [[at[f], min(max(t, 1), 0x7FFF)] for f, t in keys if f in at]
        if keys:
            anims.append({"name": "anim%d" % a, "keys": keys, "loop": True})
    if not anims:                                # (its code picks its frames)
        anims.append({"name": "anim0", "keys": [[0, 8]], "loop": True})
    eid = slug(name)
    return {"id": eid + "_2" if any(x["id"] == eid for x in before) else eid, "name": name, "note": note,
            "files": [_file_entry(files, k) for k in romart._ds_inputs(spec)],
            "sources": {"body": src}, "frames": [{"src": "body", "frame": n} for n in at], "palette": 0, "anims": anims}


def ooe_loudness(zip_path):
    """Measures every enemy's voice and effect of the game and writes ooe_loudness.json: the gains that make them as loud as HoD's own."""
    from hodlib import loudness
    import ds_sprite_info as dsi
    r = dsi.Rom(zip_path)
    try:
        data = r.files.read_file(OOE_SDAT)
        sdat, seqs = romsound.Sdat(data), nds_sseq.Sdat(data)
        voices, effects = {}, {}
        at, n = sdat._record(sdat.symb, romsound.SDAT_TYPES["strm"])
        for i in range(n):
            q = struct.unpack_from("<I", sdat.d, at + 4 + 4 * i)[0]
            name = sdat.d[sdat.symb + q:sdat.d.index(b"\0", sdat.symb + q)].decode("ascii") if q else ""
            if name.startswith("STRM_EN_") or name in OOE_NOISES:
                rate, ch, s = romsound.strm(sdat.file("strm", name), 48000 * 10)
                voices[name] = loudness.level(romsound.resample(s, ch, rate, loudness.RATE, 1))
        for i in range(seqs.archive(OOE_SSAR)[2]):
            if (seqs.effect_name(0, i) or "").startswith("SAR_EN_"):
                try:
                    effects[str(i)] = loudness.level(nds_sseq.render_effect(seqs, OOE_SSAR, i, loudness.RATE)[0])
                except nds_sseq.SseqError:                   # (one that plays no note)
                    pass
        noises = {k: voices.pop(k) for k in OOE_NOISES}
        got = loudness.gains({"voice": {k: v for k, v in voices.items() if v is not None}, "effect": {k: v for k, v in effects.items() if v is not None}})
        for k, at in noises.items():                         # (a stream gets the voices' gain: the rest of the way to that of an effect, or to HoD's loudest)
            got["more"][k] = round(min(got["effect"], loudness.HOD["effect"]["loudest"] - loudness.BANK_DB - at) - got["voice"], 1)
        write(LOUDNESS % "ooe", got)
        print("wrote %s: %d voices, %d effects, %s" % (LOUDNESS % "ooe", len(voices), len(effects), got))
    finally:
        r.dump.close()
    return 0


def loud(table, sounds):
    """A table's "sounds" with its gains, where they are known."""
    p = LOUDNESS % table
    if os.path.isfile(p):
        with open(p, encoding="utf-8") as f:
            sounds["gain_db"] = json.load(f)
    return sounds


def ooe_table(zip_path):
    import ds_sprite_info as dsi
    r = dsi.Rom(zip_path)
    try:
        _need(r.code == "YR9E", "%s is %s, not Order of Ecclesia (USA)" % (zip_path, r.code))
        ov0 = romart._DsMemory([0], r.files)
        shared = [_file_entry(r.files, k) for k in romart._ds_inputs(romart._ds_source(ooe_enemies.GAME_.death_["sources"]["effect"], "the shared sheet", 0x7FFFFFFF))]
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
            over = OOE_OVERLAYS.get(e)
            if over is None:
                where, rows = r.where(pals[0]), r.mem.unpack("<4B", pals[0])[2]
                _need(where == "arm9", "%s: palette list 0x%08X not in the arm9" % (name, pals[0]))
            else:
                rows = romart._DsMemory([over], r.files).unpack("<4B", pals[0])[2]
            src = {"format": "ds-sprite", "sprite": so[0], "pages": pages, "palettes": {"ram": "0x%08X" % pals[0]},
                   "code": ["arm9" if over is None else over]}
            enemies.append(ds_entry(r.files, name, "Enemy id 0x%02X; name from the game's text" % e, src, rows, enemies))
            entry = enemies[-1]
            entry["palette"], first = OOE_SHOWN.get(e, (0, 0))
            entry["anims"].sort(key=lambda a: a["name"] != "anim%d" % first)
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
                if (nm.startswith("STRM_EN_") or nm in OOE_NOISES) and romsound.SYMBOL_RE.match(nm):
                    names.append(nm)
        _need(names, "no STRM_EN_ streams in %s" % OOE_SDAT)
        by_id = dict(zip(OOE_ENEMIES, enemies))

        def add_source(entry, src):
            entry["sources"]["part%d" % len(entry["sources"])] = src
            files = [_file_entry(r.files, k) for k in romart._ds_inputs(romart._ds_source(src, entry["name"], 0x7FFFFFFF))]
            entry["files"] += [f for f in files if f not in entry["files"]]
        for e, (so, pages, at) in ooe_enemies.GAME_.cast.items():
            src = {"format": "ds-sprite", "sprite": so, "pages": list(pages), "palettes": {"ram": "0x%08X" % at}, "code": ["arm9"]}
            sp = romart._DsSprite(romart._ds_source(src, by_id[e]["name"], 0x7FFFFFFF), r.files)
            if {q for n in range(sp.nframes) for q in sp.part_palettes(n)} != {0}:
                src["part_palettes"] = True
            add_source(by_id[e], src)
        for e, other in OOE_ALSO.items():
            entry = by_id[e]
            coded = isinstance(other, tuple)                                             # (else its own: another enemy's sheet, or its own in other colours)
            src = dict(by_id[e if other is None or coded else other]["sources"]["body"])
            if coded:
                src.update(sprite={"ram": "0x%08X" % other[0]}, code=src["code"] + [other[1]], part_palettes=True)
            if other is None:
                src.update(palettes=ooe_enemies.GAME_.death_["sources"]["effect"]["palettes"])
            add_source(entry, src)
        return {"game": "YR9E", "table": "ooe", "label": label + " ROM", "kind": "nds-rom",
                "accept": [{"id": "usa", "label": label, "game_code": "YR9E",
                            "files": {"ftc/arm9.bin": r.files.sha256("ftc/arm9.bin")}}],
                "sounds": loud("ooe", {"format": "sdat-strm", "sdat": OOE_SDAT, "strm": sorted(names),
                           # (the effects, which a sound's number of the game's names by its lowest bits: ownrom.sound_spec)
                           "ssar": {"name": OOE_SSAR, "count": nds_sseq.Sdat(r.files.read_file(OOE_SDAT)).archive(OOE_SSAR)[2]},
                           "files": [_file_entry(r.files, OOE_SDAT)]}),
                # (the sheet of flames, dust and puffs all enemies share: how one dies needs it, hodlib/ds_death.py; ownrom.enemy_rom gives it to those that do)
                "shared": {"files": shared, "sources": ooe_enemies.GAME_.death_["sources"]},
                # (what reading an enemy whole needs of the game's code, hodlib/ooe_enemies.py: Enemy Import has only the files a table names)
                "code": {"files": [_file_entry(r.files, k) for k in ooe_enemies.GAME_.code_files()]},
                "enemies": enemies}
    finally:
        r.dump.close()


# ------------------------------------------------------------------------------------------------ Portrait of Ruin

def por_colours(rom, row):
    """The address of the palette list an enemy is drawn with, seen in the test room (it stands only in its code); None: it never drew itself."""
    for player in (60, 130, 230):
        st = por_enemies.Stage(rom, row, player=player)
        st.stand_in(True)
        for _ in range(400):
            st.tick()
            for a in st.look():
                if a["sheet"] and a["colours"] and not a["hidden"]:
                    return a["colours"][0] - por_enemies.GAME_.BASE
    return None


def por_table(zip_path):
    d = dumps.open_dump(zip_path, "nds-rom")
    try:
        files = resrecipes.RomFiles(d)
        rom, enemies, label = por_enemies.Rom(files), [], romart.ROMS["ACBE"]["name"]
        for row in range(por_enemies.ROWS):
            own = [(k, rom.assets[v][1]) for k, v in rom.lists(row)]
            so, pages = [p for k, p in own if k == 2], [p for k, p in own if k == 1]
            if len(so) != 1 or not so[0].startswith("so") or not pages:              # (3D models, or more than one sprite)
                continue
            try:
                at = por_colours(rom, row)
            except castle_room.RoomError as e:                                       # (POR_ENEMIES_FROM_ROM.md)
                print("por: %s left out, it doesn't run in the test room: %s" % (por_enemies.name(rom, row), str(e)[:90]))
                continue
            code = at and next((o for o in ("arm9",) + por_enemies.GAME_.overlays + rom.own_overlay(row) if rom.holds(o, at)), None)
            if code is None:
                continue
            name = por_enemies.name(rom, row)
            src = {"format": "ds-sprite", "sprite": so[0], "pages": pages, "palettes": {"ram": "0x%08X" % at}, "code": [code]}
            try:
                enemies.append(ds_entry(files, name, "Enemy id 0x%02X; name from the game's text" % row, src, rom.code(at, 4, rom.own_overlay(row))[2],
                                        enemies))
            except (romart.RomArtError, TableError) as e:                            # (pages of 256 colours: the Devil Wheel)
                print("por: %s left out: %s" % (name, e))
        ids = [x["id"] for x in enemies]
        _need(len(set(ids)) == len(ids), "two enemies with one id")
        return {"game": "ACBE", "table": "por", "label": label + " ROM", "kind": "nds-rom",
                "accept": [{"id": "usa", "label": label, "game_code": "ACBE", "files": {"ftc/arm9.bin": files.sha256("ftc/arm9.bin")}}],
                "sounds": None, "enemies": with_looks("por", enemies)}
    finally:
        d.close()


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
    ap.add_argument("--hodis", default=HODIS_ZIP, help="Harmony of Dissonance (USA): .gba or a .zip holding one")
    ap.add_argument("--aos", default=AOS_ZIP, help="Aria of Sorrow (USA): .gba or a .zip holding one")
    for game in CASTLES:
        ap.add_argument("--%s-watch" % game, metavar="FOLDER", help="read every enemy of it again and write %s_pictures.json, nothing else" % game)
    ap.add_argument("--ooe", default=OOE_ZIP, help="Order of Ecclesia (USA): .nds or a .zip holding one")
    ap.add_argument("--por", default=POR_ZIP, help="Portrait of Ruin (USA): .nds or a .zip holding one")
    ap.add_argument("--oos", default=OOS_JAR, help="Order of Shadows (J2ME): its .jar, or the .zip holding the two")
    ap.add_argument("--out", default=OUT)
    ap.add_argument("--check", action="store_true", help="compare with the tables there instead of writing")
    ap.add_argument("--ooe-loudness", action="store_true", help="measure Order of Ecclesia's sounds again and write ooe_loudness.json, nothing else")
    a = ap.parse_args(argv)
    if a.ooe_loudness:
        return ooe_loudness(a.ooe)
    for game in CASTLES:
        if getattr(a, game + "_watch"):
            return castle_watch(game, getattr(a, game), getattr(a, game + "_watch"))
    bad = 0
    for name, make, rom in (("cotm", cotm_table, a.cotm), ("hodis", hodis_table, a.hodis), ("aos", aos_table, a.aos),
                            ("ooe", ooe_table, a.ooe), ("por", por_table, a.por), ("oos", oos_table, a.oos)):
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
