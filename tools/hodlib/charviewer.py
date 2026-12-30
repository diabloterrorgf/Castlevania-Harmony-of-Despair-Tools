"""The Character Viewer (/characters, served by the Mod Loader): a player character's states, the motions each state
plays, every animation's frames and key times, the body art's hurt / attack boxes, and its sounds; for the 12 base
characters and for custom (host) characters from installed .hodmods. Design: docs/research/CHARACTER_VIEWER_DESIGN.md.

Read-only. Nothing of the game is in the tools: the art, the player modules (motion and voice tables) and the sound
banks are read from the player's own install at run time (library.GAME_DATA, the DLC characters' content packages);
the tools carry only facts (charviewer_states.json: state ids, names, motion and voice ids from the RE docs).

GET  /characters                       the page (editor/static/charviewer.html)
GET  /api/charview/list                {characters: [{key, name, kind, host, mod, ok, why}]}
GET  /api/charview/data?key=           the character's data model (hod-charview/1, design section 5)
GET  /api/charview/sheet?key=          its body art's frames as one PNG (frames indexed as in the data)
GET  /api/charview/weapons?key=       {key, weapons: [{index, name, class, package, se, art, swing, note?}]} (design 9.1; a host character: its package row and opened rows)
GET  /api/charview/weapon?key=&index=&n=     sprite n of that weapon: {weapon, sprite, frames, anims} (box 0 role "weapon")
GET  /api/charview/weaponsheet?key=&index=&n=   its frames as one PNG
GET  /api/charview/sound?key=&bank=&cue=   one cue's first wave as WAV (bank "@voice": the module's voice bank, "@se": SE_Presets, or a mod's sound asset id)
"""
import collections
import json
import os
import posixpath
import re
import struct
import subprocess
import tempfile
import threading
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
STATIC = os.path.join(TOOLS, "editor", "static")
TEMPLATES = os.path.join(TOOLS, "charhost", "templates")
STATES_FILE = os.path.join(HERE, "charviewer_states.json")
SCHEMA = "hod-charview/1"
FPS = [30, 60, 90, 120, 144]   # (the older PC build's frame rate limits, its README; "unlocked" has no fixed rate)
MOTION_FIELD = 0x248           # (ctrl+584: the motion a state's enter writes, every template's `motion` field)
MAX_LUA = 1 << 20

# (template key, name, DLC package or None, sprite folder under data/opd/player, body opd); the order of the picker.
# Folders and opds as hodlib/aiscenarios.CHARACTERS and the charhost templates' stand-ins name them.
BASE = [
    ("soma", "Soma Cruz", None, "soma", "p_soma.opd"),
    ("alucard", "Alucard", None, "aru", "P_ARU_00.OPD"),
    ("jonathan", "Jonathan Morris", None, "tpm", "P_TPM.OPD"),
    ("charlotte", "Charlotte Aulin", None, "tpf", "p_tpf.opd"),
    ("shanoa", "Shanoa", None, "syanoa", "p_rplay.opd"),
    ("julius", "Julius Belmont", 11, "julius", "p_juli.opd"),
    ("maria", "Maria Renard", 12, "maria", "P_2P_0.OPD"),
    ("richter", "Richter Belmont", 13, "ric", "P_0S_RIC.OPD"),
    ("yoko", "Yoko Belnades", 14, "yoko", "p_yoko.opd"),
    ("simon", "Simon Belmont", 15, "simon", "p_simon.opd"),
    ("fuma", "Getsu Fuma", 16, "fuma", "p_fuma.opd"),
    ("axearmor", "Axe Armor", None, "axe_pl", "P_AXE_PL.OPD"),
]
BASE_KEYS = {b[0]: b for b in BASE}


class ViewError(Exception):
    pass


_LOCK = threading.Lock()
_CACHE = collections.OrderedDict()   # (kind, key, stamp) -> value; small LRU (images, sheets, sounds)


def _cached(k, make, keep=24):
    with _LOCK:
        if k in _CACHE:
            _CACHE.move_to_end(k)
            return _CACHE[k]
    v = make()
    with _LOCK:
        _CACHE[k] = v
        while len(_CACHE) > keep:
            _CACHE.popitem(last=False)
    return v


# ------------------------------------------------------------------ base data: templates, our state table, the install

def template(name):
    with open(os.path.join(TEMPLATES, name + ".json"), encoding="utf-8") as f:
        return json.load(f)


def states_table():
    with open(STATES_FILE, encoding="utf-8") as f:
        return json.load(f)


def _library():
    from hodlib import library
    return library


def _root(pack):
    """The folder holding data/ for the base game (pack None) or a DLC content package; None when not installed."""
    lib = _library()
    if pack is None:
        return lib.GAME_DATA if os.path.isdir(os.path.join(lib.GAME_DATA, "data")) else None
    from hodlib import customenemies
    return customenemies.package_folders(lib.CONTENT).get(pack)


def _find(folder, name):
    """folder/name, matched case-insensitively (the game's files mix cases), or None."""
    try:
        files = {f.lower(): f for f in os.listdir(folder)}
    except OSError:
        return None
    f = files.get(name.lower())
    return os.path.join(folder, f) if f else None


def _game_path(pack, rel):
    """A file of the install by its data path ("data/player_dll/dllSoma.dll"), case-insensitively; None if missing."""
    root = _root(pack)
    if not root:
        return None
    p = root
    for part in rel.split("/"):
        p = _find(p, part)
        if not p:
            return None
    return p if os.path.isfile(p) else None


def _module_where(t):
    """(pack or None, data path) of a template's player module."""
    m = re.match(r"^dlc:(\d+)/(.*)\Z", t["module"]["path"])
    return (int(m.group(1)), m.group(2)) if m else (None, t["module"]["path"])


def module_image(name):
    """(the template, the unpacked image of the player's own copy of its module, or None, why not)."""
    import hashlib
    t = template(name)
    pack, rel = _module_where(t)
    p = _game_path(pack, rel)
    if not p:
        return t, None, "the game's %s is not installed" % posixpath.basename(rel)
    st = os.stat(p)

    def make():
        with open(p, "rb") as f:
            data = f.read()
        if hashlib.sha256(data).hexdigest() != t["module"]["sha256"]:
            return None, "%s differs from the copy the tools were made for" % posixpath.basename(rel)
        from hodlib import xexclone
        try:
            return xexclone.unpack_bytes(data, posixpath.basename(rel)), None
        except xexclone.XexCloneError as e:
            return None, str(e)
    img, why = _cached(("img", p, st.st_size, st.st_mtime), make, keep=24)
    return t, img, why


def _hook(t, name):
    return next((h for h in t["hooks"] if h.get("name") == name), None)


def _num(v):
    return int(v, 0) if isinstance(v, str) else int(v)


def motion_table(t, image):
    """[(motion id, animation index or None, flag word)] of a module image's motion table (word 0 0xFF: no art; word 1
    2 = the motion loops, 0 = plays once: spec v0.29 H5-14/H5-15 amended)."""
    h = _hook(t, "motions")
    if not h or image is None:
        return []
    r, out = _num(h["rva"]), []
    for i in range(int(h["count"])):
        a, fl = struct.unpack_from(">II", image, r + 8 * i)
        out.append((i, None if a == 0xFF else a, fl))
    return out


def _cstr(image, rva, cap=64):
    if not 0 <= rva < len(image):
        return ""
    end = image.find(b"\0", rva, rva + cap)
    raw = image[rva:end if end >= 0 else rva + cap]
    return raw.decode("latin-1") if all(0x20 <= c < 0x7F for c in raw) else ""


def voice_table(t, image, info):
    """{voice id: cue name} of the module's voice table (ctrl entry 276: words pointing at cue names; info gives its rva
    and count, from charviewer_states.json)."""
    vt = (info or {}).get("voice_table")
    if image is None or not vt:
        return {}
    base, r, out = _num(t["module"]["image_base"]), _num(vt["rva"]), {}
    for i in range(int(vt["count"])):
        if r + 4 * i + 4 > len(image):
            break
        w = struct.unpack_from(">I", image, r + 4 * i)[0]
        if w:
            s = _cstr(image, w - base)
            if s:
                out[i] = s
    return out


def voice_bank_name(image):
    """The voice bank the module names (`\\data\\sound\\VX_SOMA` -> "VX_SOMA"), or None."""
    if image is None:
        return None
    m = re.search(rb"\\data\\sound\\(VX_[A-Za-z0-9_]{1,32})\0", image)
    return m.group(1).decode() if m else None


def enter_motions(image, rva, words):
    """The motion ids a function writes to ctrl+584 as constants (li rS,imm ... stw rS,0x248(rA)), in order: the scan
    the RE docs did by hand (SOMA_TEMPLATE_RE.md 4.5), run on a state's enter function."""
    out, regs = [], {}
    for i in range(int(words)):
        o = rva + 4 * i
        if o + 4 > len(image):
            break
        w = struct.unpack_from(">I", image, o)[0]
        op, rd, ra, imm = w >> 26, (w >> 21) & 31, (w >> 16) & 31, w & 0xFFFF
        if op == 14 and ra == 0:                      # li rD, simm
            regs[rd] = imm - 0x10000 if imm & 0x8000 else imm
        elif op == 36 and imm == MOTION_FIELD:        # stw rS, 0x248(rA)
            v = regs.get(rd)
            if v is not None and v >= 0 and v not in out:
                out.append(v)
        elif op == 18 or (op == 19 and (w >> 1) & 0x3FF in (16, 528)):   # (a call or branch: registers unknown after)
            regs = {}
        elif op in (14, 15, 24, 25, 28, 31, 32, 21) and rd in regs:      # (rD written by something else)
            regs.pop(rd, None)
    return out


# ------------------------------------------------------------------ the data model

def _box_role(i):
    return ("hurt", "attack")[i] if i < 2 else "other"


def _sheet_data(sp, anims):
    """(PNG bytes, frames, anims) through the shared sheet maker (hodlib/sprites.sheet), every frame of every
    animation (no frame limit: a player's art is about 450 frames)."""
    from hodlib import sprites
    img, frames, out, order = sprites.sheet(sp, anims)
    from hodlib.modview import _png
    return _png(img), [{"x": f[0], "y": f[1], "w": f[2], "h": f[3], "ox": f[4], "oy": f[5], "opd": order[i],
                        "boxes": [{"role": _box_role(j), "x": b[0], "y": b[1], "w": b[2], "h": b[3]}
                                  for j, b in enumerate(f[6])]} for i, f in enumerate(frames)], out


def _anim_name(a):
    """An animation's name as text (the authoring tool wrote Shift-JIS for some)."""
    raw = a.name.encode("latin-1", "replace")
    try:
        return raw.decode("cp932").strip()
    except UnicodeDecodeError:
        return a.name.strip()


def art_model(sp):
    """({"frames", "anims"}, sheet PNG) of a body sprite: the art half of a character's page data."""
    anims = [(i, a) for i, a in enumerate(sp.opd.anims)]
    png, frames, sheet_anims = _sheet_data(sp, anims)
    out_anims = []
    for i, a in anims:
        s = sheet_anims.get(str(i))
        out_anims.append({"index": i, "name": _anim_name(a), "keys": s["keys"] if s else [],
                          "ticks": s["len"] if s else 0})
    return {"frames": frames, "anims": out_anims}, png


def _model(char, sp, motions, states, voices, bank, notes):
    """The page's data for one character (design section 5) and its sheet PNG."""
    art, png = art_model(sp)
    data = {"schema": SCHEMA, "character": char, "fps": FPS, "frames": art["frames"], "anims": art["anims"],
            "motions": motions, "states": states, "voice_bank": bank, "voices": voices, "notes": notes,
            "se": _player_se()}
    return data, png


def default_box(key):
    """The host's default body box (docs/research/PLAYER_DEFAULT_HURTBOX.md): the box the exe uses when the current
    frame lacks one, {stand, crouch: [L, T, R, B] from the feet, crouch_states: [ids] or None (not read)}; None when
    not read for that character."""
    b = (states_table()["characters"].get(key) or {}).get("default_box")
    if not isinstance(b, dict):
        return None
    out = {}
    for k in ("stand", "crouch"):
        v = b.get(k)
        if not (isinstance(v, list) and len(v) == 4 and all(type(n) is int for n in v)):
            return None
        out[k] = {"x": v[0], "y": v[1], "w": v[2] - v[0], "h": v[3] - v[1]}
    cs = b.get("crouch_states")
    out["crouch_states"] = [n for n in cs if type(n) is int] if isinstance(cs, list) else None
    return out


def _player_se():
    """The player sound effects' cue names (SE_Presets.xsb's SE_PL_ cues; empty without the game's files)."""
    from hodlib import gamesounds
    return sorted({c["name"] for c in gamesounds.catalog() if c["group"] == "player"})


# ------------------------------------------------------------------ weapons (docs/research/CHARACTER_VIEWER_DESIGN.md 9.1)

# The character id entry 144 answers (the templates' id stubs, charhost/*_TEMPLATE_RE.md R1): a weapon row's mask bit
# (1 << (id - 1)) and its sprite word (record +0x50 + 4 x (id - 1)).
BASE_IDS = {"soma": 1, "alucard": 2, "jonathan": 3, "julius": 4, "richter": 5, "shanoa": 6, "charlotte": 7, "yoko": 8,
            "maria": 9, "simon": 10, "fuma": 11, "axearmor": 16}
# WEPN record (the exe's 8246D8E8: table data + 0x14 + 150 x (index - first)) fields read by the exe [code]
W_HEAD, W_SIZE = 0x14, 150
W_CLASS = 0x04     # u32 (8246C700; ctrl+320 for the attack states' class switch)
W_SE = 0x2E        # u16 sound id of the swing (8246C9C0, played by 82450FA8 when the attack starts)
W_MASK = 0x34      # u32 character bits (823C98B0 canUse; HOST_CARDS_RE G-a)
W_SPRITES = 0x50   # 16 u32 words, one per character id, low byte first, 0xFF = none (8246E108)
SHIELD_CLASS = 14


def weapon_art_path(cid, cls, sprite):
    """The weapon sprite's data path for character id cid (exe 8246CA28; ALUCARD_TEMPLATE_RE.md 8.2)."""
    if cid == 2:
        return "data/opd/weapon/ar/P_AR%s%02X.OPD" % ("SH" if cls == SHIELD_CLASS else "SW", sprite)
    if cid == 6:
        return "data/opd/weapon/wp/p_rap%02x.opd" % sprite
    return "data/opd/weapon/wp/p_wp%02x.opd" % sprite


def _weapon_tables():
    """[(pack or None, first index or None, table bytes)]: the base weaponset, then each installed official package's
    (first index from its header as hodlib/items reads it; None = its rows follow the ones before)."""
    out = []
    p = _game_path(None, "data/player/weaponset.dat")
    if p:
        with open(p, "rb") as f:
            out.append((None, 0, f.read()))
    from hodlib import customenemies, items
    for pack in sorted(customenemies.package_folders(_library().CONTENT)):
        q = _game_path(pack, "data/item/weaponset_dlc%02d.dat" % pack)
        if q:
            with open(q, "rb") as f:
                b = f.read()
            if len(b) >= 0x14:
                out.append((pack, items._first(q, "weaponset"), b))
    return out


def _weapon_names():
    try:
        from hodlib import items
        return {c["index"]: c["name"] for c in items.catalog() if c["type"] == 3}
    except (OSError, ValueError, KeyError, IndexError, struct.error):
        return {}


def swing_picks(wm, index, cls, left=False):
    """What an attack state's enter starts for weapon `index` of class `cls` (the scan's weapon_motions: the
    index's own case first, else the class's; left: in the second hand, the "left" rule where the scan has one):
    [{motion, recovery?, then?}] (several: one of), or []."""
    if left and (wm or {}).get("left"):
        wm = wm["left"]
    for classes, picks in (wm or {}).get("index", {}).get(str(index), []):
        if cls in classes:
            return picks
    return (wm or {}).get("class", {}).get(str(cls), [])


def weapons(key):
    """[{index, name, class, package, se: {id, cue}, art: [{sprite, path, ok, src}], swing: {state: picks}}] of the
    weapons base character `key` may equip (the record's mask has its bit), from the base table and the installed
    packages' tables; swing: what states 23-25 start for it (swing_picks); swing_left: the same in the second hand,
    for a character whose scan has a left-hand rule. A "mod:" key: the host character's own (custom_weapons)."""
    if str(key).startswith("mod:"):
        return custom_weapons(custom_record(key))
    cid = BASE_IDS.get(key)
    if not cid:
        return []
    from hodlib import gamesounds
    names, out, nxt = _weapon_names(), [], 0
    info = states_table()["characters"].get(key) or {}
    rule = ((info.get("scan") or {}).get("swing_se")) or {}   # ({}: not read: plays)
    wms = {str(s["id"]): s["scan"]["weapon_motions"] for s in info.get("states", [])
           if (s.get("scan") or {}).get("weapon_motions")}
    for pack, first, b in _weapon_tables():
        n = struct.unpack_from(">I", b, 8)[0]
        base = nxt if first is None else first
        nxt = base + n
        for i in range(n):
            idx = base + i
            r = W_HEAD + W_SIZE * i
            if r + W_SIZE > len(b):
                break
            if not struct.unpack_from(">I", b, r + W_MASK)[0] >> (cid - 1) & 1:
                continue
            cls = struct.unpack_from(">I", b, r + W_CLASS)[0]
            word = struct.unpack_from(">I", b, r + W_SPRITES + 4 * (cid - 1))[0]
            sprites = _sprite_ids(word)
            se = struct.unpack_from(">H", b, r + W_SE)[0]
            plays = rule.get("plays") in ("all", None) or (rule.get("plays") == "except" and idx not in rule.get("except", []))
            art = []
            for sp in sprites:
                rel = weapon_art_path(cid, cls, sp)
                art.append({"sprite": sp, "path": rel, "ok": bool(_game_path(pack, rel)), "src": {"game": [pack, rel]}})
            out.append({"index": idx, "name": names.get(idx, "weapon #%d" % idx), "class": cls, "package": pack or 0,
                        "se": {"id": se, "cue": gamesounds.name_of(se) if se else "", "plays": bool(se and plays)},
                        "art": art, "swing": {sid: swing_picks(wm, idx, cls) for sid, wm in wms.items()}})
            if any(wm.get("left") for wm in wms.values()):
                out[-1]["swing_left"] = {sid: swing_picks(wm, idx, cls, True) for sid, wm in wms.items()}
    return out


def _wms(host):
    """{state id: weapon_motions} of a base character's attack states (the module scan's)."""
    info = states_table()["characters"].get(host) or {}
    return {str(s["id"]): s["scan"]["weapon_motions"] for s in info.get("states", [])
            if (s.get("scan") or {}).get("weapon_motions")}


def _num_of(v):
    return int(v, 0) if isinstance(v, str) else int(v)


def _sprite_ids(word):
    """A weapon row's sprite word as sprite ids, low byte first, 0xFF (none) left out, each id once."""
    out = []
    for s in (0, 8, 16, 24):
        v = (word >> s) & 0xFF
        if v != 0xFF and v not in out:
            out.append(v)
    return out


def _dlc_path(path):
    """(pack or None, data path) of a template's or overlay's "[dlc:NN/]data/..." path."""
    m = re.match(r"^dlc:(\d+)/(.*)\Z", path)
    return (int(m.group(1)), m.group(2)) if m else (None, path)


def _game_string(group, index, lang="en"):
    """The game's own string (data/text/textres_<lang>.txrc group/index), or None."""
    from hodlib import items
    text = _cached(("gametext", lang), lambda: items._text(os.path.join(_library().GAME_DATA, "data", "text",
                                                                         "textres_%s.txrc" % lang)), keep=48)
    try:
        v = text[group][index]
    except (TypeError, IndexError):
        return None
    return v.replace("\n", " ") if v and v != "NO_DATA" else None


def _package_text(pkg, k):
    """Weapon text index k's name in a package's own English text bank (its text-bank recipe: group 0's strings in
    order), or None."""
    for path, e in sorted(((pkg.get("make") or {}) if isinstance(pkg.get("make"), dict) else {}).items()):
        if not (isinstance(e, dict) and e.get("kind") == "text-bank" and (e.get("params") or {}).get("lang") == "en"):
            continue
        strings = e["params"].get("strings")
        g0 = [x[1] for x in (strings if isinstance(strings, list) else [])
              if isinstance(x, list) and len(x) == 2 and x[0] == 0 and isinstance(x[1], dict)]
        if k < len(g0):
            src = g0[k]
            if isinstance(src.get("text"), str):
                return src["text"].replace("\n", " ")
            if isinstance(src.get("game"), list) and len(src["game"]) == 2:
                return _game_string(*src["game"])
    return None


def _table_record(pack, rel, row):
    """The raw WEPN record `row` (W_SIZE bytes, offsets as W_*) of an installed weapon table, or None."""
    p = _game_path(pack, rel)
    if not p:
        return None
    with open(p, "rb") as f:
        b = f.read()
    r = W_HEAD + W_SIZE * row
    return b[r:r + W_SIZE] if r + W_SIZE <= len(b) else None


def _seat_art(mod, pkg, seat, cls, sprites, host_art, pack):
    """[{sprite, path, ok, src, from}] of a host seat's weapon sprites in package `pkg` (pack: its number): the path the
    exe asks a host seat for (weapon_art_path; design 9.1) and where its file comes from: the mod's carried files
    (files/packages/<id>/...), else the package's host-weapon-art copy of the template's art ({published name: (pack,
    game path)}), else not there."""
    names = set(_mod_names(mod["src"]))
    out = []
    for sp in sprites:
        rel = weapon_art_path(seat, cls, sp)
        carried = "files/packages/%s/%s" % (pkg.get("id"), rel)
        hit = next((n for n in names if n.lower() == carried.lower()), None)
        if hit:
            out.append({"sprite": sp, "path": rel, "ok": True, "src": {"mod": hit}, "from": "the mod's own file"})
            continue
        g = host_art.get(posixpath.basename(rel).lower())
        if g:
            ok = bool(_game_path(*g))
            out.append({"sprite": sp, "path": rel, "ok": ok, "src": {"game": list(g)},
                        "from": "the game's %s%s (host-weapon-art)" % ("dlc:%02d/" % g[0] if g[0] else "", g[1])})
            continue
        out.append({"sprite": sp, "path": rel, "ok": False, "src": None,
                    "from": "not in package %d (neither carried nor copied)" % pack})
    return out


def custom_weapons(mod):
    """The weapons a custom host character may equip, as weapons() lists them (design 9.1): its package's own weapon
    row (a table-row recipe from {"host": template}: recipes._host_table_row's copy of the template's starting weapon,
    the seat's bit, the sprites in the seat's slot) and its utility rows, then the official rows a weapon-table
    table-bits overlay opens for its seat (the template character's rows, with that character's sprite ids copied into
    the seat's slot when the overlay has "copy"). class and swing SE are the template row's; swing: the host's
    weapon_motions (the seat runs a copy of the host's module), for the package row by the template weapon's index
    where the template's own_weapon patches point the module's index compares at the package's row."""
    from hodlib import gamesounds
    m, host = mod["manifest"], mod["host"]
    uuid = str(mod["entry"].get("character", "")).lower()
    me = next((c for c in m.get("characters") or [] if isinstance(c, dict) and str(c.get("uuid", "")).lower() == uuid),
              {})
    seat = me.get("seat") if type(me.get("seat")) is int else None
    try:
        t = template(host)
    except OSError:
        return []
    tw = (t.get("equipment") or {}).get("weapon")
    if not seat or not tw:
        return []
    t_index, t_row = _num_of(tw["index"]), _num_of(tw["row"])
    own_weapon = any(p.get("value") == "package_weapon_index" for p in t.get("patches") or [])
    wms = _wms(host)
    two = any(wm.get("left") for wm in wms.values())
    rule = ((states_table()["characters"].get(host) or {}).get("scan") or {}).get("swing_se") or {}
    names = _weapon_names()

    def code_index(idx):
        """The index the module's compares see for weapon idx: with own_weapon patches, the package row's index
        stands where the template weapon's stood (and the template weapon's own index matches nothing)."""
        if own_weapon:
            return t_index if idx == pkg_first else (-1 if idx == t_index else idx)
        return idx

    def swing_of(idx, cls, left=False):
        return {sid: swing_picks(wm, code_index(idx), cls, left) for sid, wm in wms.items()}

    def row_of(idx, rec, name, package, art, note):
        cls = struct.unpack_from(">I", rec, W_CLASS)[0]
        se = struct.unpack_from(">H", rec, W_SE)[0]
        plays = rule.get("plays") in ("all", None) or (rule.get("plays") == "except" and code_index(idx) not in
                                                       rule.get("except", []))
        w = {"index": idx, "name": name, "class": cls, "package": package or 0,
             "se": {"id": se, "cue": gamesounds.name_of(se) if se else "", "plays": bool(se and plays)},
             "art": art(cls), "swing": swing_of(idx, cls), "note": note}
        if code_index(idx) != idx:
            w["code_index"] = code_index(idx)
        if two:
            w["swing_left"] = swing_of(idx, cls, True)
        return w

    out, pkg_first = [], None
    t_pack, t_rel = _dlc_path(tw["from"])
    t_rec = _table_record(t_pack, t_rel, t_row)
    for pkg in m.get("packages") or []:
        make = pkg.get("make") if isinstance(pkg, dict) else None
        if not isinstance(make, dict):
            continue
        host_art = {}
        for path, e in make.items():
            if isinstance(e, dict) and e.get("kind") == "host-weapon-art" and \
                    (e.get("params") or {}).get("host") == host and (tw.get("art") or {}).get("files"):
                a = tw["art"]
                pub = a.get("publish") or {}
                renamed = {v.lower() for v in pub.values()}
                fp, folder = _dlc_path(a["folder"])
                for n in a["files"]:
                    if n.lower() not in renamed:
                        host_art[n.lower()] = (fp, folder + n)
                for n, g in pub.items():
                    host_art[n.lower()] = (fp, folder + g)
        for path, e in sorted(make.items()):
            pm = re.match(r"^data/item/weaponset_dlc(\d+)\.dat\Z", path, re.I)
            prm = e.get("params") if isinstance(e, dict) else None
            if not (pm and isinstance(prm, dict) and e.get("kind") == "table-row" and
                    (prm.get("from") or {}).get("host") == host and type(prm.get("first")) is int):
                continue
            pack, first = int(pm.group(1)), prm["first"]
            pkg_first = first
            if t_rec is None:
                out.append({"index": first, "name": "weapon #%d" % first, "class": None, "package": pack,
                            "se": {"id": 0, "cue": "", "plays": False}, "art": [], "swing": {},
                            "note": "the template's weapon table %s is not installed" % tw["from"]})
                continue
            word = prm["sprites"] if type(prm.get("sprites")) is int else \
                _num_of(tw.get("seat_sprites", tw["sprites"]))
            name = _package_text(pkg, 0) or names.get(t_index) or "weapon #%d" % first
            out.append(row_of(first, t_rec, name, pack,
                              lambda cls, w=word, pk=pkg, pa=pack, ha=host_art: _seat_art(mod, pk, seat, cls,
                                                                                          _sprite_ids(w), ha, pa),
                              "the mod's own row: a copy of %s's starting weapon (%s, index %d)" % (
                                  host, names.get(t_index, "weapon #%d" % t_index), t_index)))
            for k in range(1, min(prm["utility"], 31) + 1 if type(prm.get("utility")) is int else 1):
                idx = first + k
                out.append({"index": idx, "name": _package_text(pkg, k) or "weapon #%d" % idx, "class": None,
                            "package": pack, "se": {"id": 0, "cue": "", "plays": False}, "art": [], "swing": {},
                            "note": "a utility row (no attack, stats or sprites)"})
    # the official rows the seat's weapon-table overlays open (equipment.bits_overlays)
    opened = []
    for o in m.get("overlays") or []:
        b = (o or {}).get("build") if isinstance(o, dict) else None
        prm = (b or {}).get("params") if isinstance(b, dict) else None
        if not (isinstance(prm, dict) and b.get("kind") == "table-bits" and prm.get("magic") == "WEPN" and
                str((prm.get("set") or {}).get("character", "")).lower() == uuid and type(prm.get("test")) is int):
            continue
        opened.append((_dlc_path(o.get("target", "")), prm))
    if opened:
        for pack, first, tb in _weapon_tables():
            rel = "data/player/weaponset.dat" if pack is None else "data/item/weaponset_dlc%02d.dat" % pack
            prm = next((q for (pk, rl), q in opened if pk == pack and rl.lower() == rel), None)
            if prm is None:
                continue
            mask_at = _num_of(prm.get("offset", 56)) - 4   # (recipes count a row from 16 + k x size, W_* from 0x14)
            cp = prm.get("copy") if isinstance(prm.get("copy"), dict) else None
            skip = {k for k in prm.get("skip") or () if type(k) is int}   # (rows the overlay leaves closed, §12l)
            n = struct.unpack_from(">I", tb, 8)[0]
            for i in range(n):
                r = W_HEAD + W_SIZE * i
                if r + W_SIZE > len(tb):
                    break
                rec = tb[r:r + W_SIZE]
                if i in skip or not struct.unpack_from(">I", rec, mask_at)[0] & prm["test"]:
                    continue
                idx = (first or 0) + i
                word = struct.unpack_from(">I", rec, _num_of(cp["from"]) - 4)[0] if cp else \
                    struct.unpack_from(">I", rec, W_SPRITES + 4 * (seat - 1))[0]

                def art(cls, w=word, pk=pack):
                    out_a = []
                    for sp in _sprite_ids(w):
                        rp = weapon_art_path(seat, cls, sp)
                        out_a.append({"sprite": sp, "path": rp, "ok": bool(_game_path(pk, rp)),
                                      "src": {"game": [pk, rp]}, "from": "the game's own files"})
                    return out_a
                out.append(row_of(idx, rec, names.get(idx, "weapon #%d" % idx), pack, art,
                                  "%s's row, opened for the seat by the mod's overlay%s" % (
                                      host, "" if cp else " (sprite ids: the seat's slot as the table has it)")))
    return out


def weapon_data(key, index, n):
    """(data, sheet PNG) of sprite n of weapon `index` as base character `key` draws it: its frames (box 0 = the hit
    clip the exe's 82469D18 tests, others "other"), animations (0 = the swing) and the row's facts."""
    w = next((x for x in weapons(key) if x["index"] == index), None)
    if w is None or not 0 <= n < len(w["art"]):
        raise ViewError("no such weapon for this character")
    a = w["art"][n]
    src = a.get("src") or {}
    if "mod" in src:   # (a host character's carried weapon art)
        mod = custom_record(key)
        stamp, p = mod["stamp"], None
    else:
        pk, rel = src.get("game") or [w["package"] or None, a["path"]]
        p = _game_path(pk, rel)
        if not p:
            raise ViewError("the weapon's art %s is not in the game's files" % rel)
        stamp = os.stat(p).st_mtime

    def make():
        if p is None:
            sp, _missing = _modview()._sprite(mod["src"], src["mod"])
        else:
            from hodlib.sprites import Sprite
            sp = Sprite(p)
        anims = [(i, x) for i, x in enumerate(sp.opd.anims)]
        png, frames, sheet_anims = _sheet_data(sp, anims)
        for f in frames:
            for j, bx in enumerate(f["boxes"]):
                bx["role"] = "weapon" if j == 0 else "other"
        out_anims = [{"index": i, "name": _anim_name(x), "keys": sheet_anims[str(i)]["keys"] if str(i) in sheet_anims
                      else [], "ticks": sheet_anims[str(i)]["len"] if str(i) in sheet_anims else 0} for i, x in anims]
        return {"weapon": w, "sprite": a, "frames": frames, "anims": out_anims}, png
    return _cached(("weapon", key, index, n, stamp), make, keep=12)


def _sound_choices(ids, cue_of):
    return [{"id": i, "cue": cue_of(i)} for i in ids]


def code_sounds(scan, voices):
    """The page's form of a state's scanned sounds (charviewer_states.json "scan"): [{kind, bank, when ("enter" or
    "during"), choices: [{id, cue, params? (by), note? (cases)}], pick?, by?, chance?, computed?, via?}]."""
    from hodlib import gamesounds
    out = []
    for x in (scan or {}).get("sounds", []):
        se = x.get("kind") == "se"
        cue_of = (lambda i: gamesounds.name_of(i)) if se else (lambda i: voices.get(i, ""))
        s = {"kind": x.get("kind"), "bank": "@se" if se else "@voice",
             "when": "during" if x.get("in") == "update" else "enter"}
        if "id" in x:
            s["choices"] = _sound_choices([x["id"]], cue_of)
        elif "ids" in x:
            s["choices"], s["pick"] = _sound_choices(x["ids"], cue_of), x.get("pick")
        elif "by" in x:
            s["choices"] = [dict(c, params=x["by"][str(c["id"])]) for c in _sound_choices(
                sorted(int(v) for v in x["by"]), cue_of)]
            s["by"] = "the soul, spell or item id of the attack"
        elif "cases" in x:   # (one id per condition the code reads; scan_charview._partner_voice and field lists)
            s["choices"] = [dict(c, note=w) for c, (i, w) in zip(_sound_choices([i for i, w in x["cases"]], cue_of),
                                                                  x["cases"])]
            s["by"] = x.get("cases_by", "the module's state")
        else:
            s["choices"], s["computed"] = [], x.get("computed", "the module's code")
        for k in ("chance", "via"):
            if k in x:
                s[k] = x[k]
        out.append(s)
    return out


def _base_states(key, t, image, mtab, voices):
    """The states of a base module: our table (charviewer_states.json) plus, for states whose enter the template names,
    the motions the enter writes (scanned), and the module scan's motions, sounds and weapon-class motions (the
    table's "scan", tools/charhost/scan_charview.py; design section 9); motion ids without art are kept (the page
    says "no art")."""
    info = states_table()["characters"].get(key) or {}
    nat = (t.get("states") or {}).get("native") or {}
    by_id = {}
    for s in info.get("states", []):
        by_id[int(s["id"])] = {"id": int(s["id"]), "name": s.get("name", ""), "kind": "native",
                               "motions": list(s.get("motions", [])), "tag": s.get("tag", "code"),
                               "note": s.get("note", ""), "voices": list(s.get("voices", [])), "sounds": [], "boxes": []}
        sc = s.get("scan") or {}
        st = by_id[int(s["id"])]
        new = [m for m in sc.get("motions", []) if m not in st["motions"] and m < len(mtab)]
        if new:
            st["motions"] += new
            st["scanned"] = new
        st["code_sounds"] = code_sounds(sc, voices)
        if sc.get("weapon_motions"):
            st["weapon_motions"] = sc["weapon_motions"]
    for sid, n in nat.items():
        sid = int(sid)
        st = by_id.setdefault(sid, {"id": sid, "name": n.get("name", ""), "kind": "native", "motions": [],
                                    "tag": n.get("tag", "code"), "note": "", "voices": [], "sounds": [], "boxes": []})
        if not st["name"]:
            st["name"] = n.get("name", "")
        en = n.get("enter") or {}
        if image is not None and en.get("rva") and en.get("words"):
            got = [m for m in enter_motions(image, _num(en["rva"]), en["words"]) if m < len(mtab)]
            new = [m for m in got if m not in st["motions"]]
            if new:
                st["motions"] += new
                st["scanned"] = st.get("scanned", []) + new
    out = []
    for sid in sorted(by_id):
        st = by_id[sid]
        st["voices"] = [{"id": v, "cue": voices.get(v, "")} for v in st["voices"]]
        out.append(st)
    return out, info


def _motion_rows(mtab):
    return [{"id": i, "anim": a, "flag": fl, "loop": fl == 2, "speed": 1, "source": "module"} for i, a, fl in mtab]


def base_data(key):
    """(data, sheet PNG) of a base character; raises ViewError when its files are not installed."""
    if key not in BASE_KEYS:
        raise ViewError("no such character")
    _, name, pack, folder, opd = BASE_KEYS[key]
    root = _root(pack)
    if not root:
        raise ViewError("%s's character pack (DLC %d) is not installed" % (name, pack) if pack else
                        "the game's files are not set up")
    base_dir = root
    for part in ("data", "opd", "player", folder):
        base_dir = _find(base_dir, part) if base_dir else None
    op = _find(base_dir, opd) if base_dir else None
    if not op:
        raise ViewError("%s's body art is missing in the game's files" % name)
    st = os.stat(op)
    mod_path = _game_path(*_module_where(template(key)))
    mod_stamp = os.path.getmtime(mod_path) if mod_path else 0

    def make():
        from hodlib.sprites import Sprite
        t, image, why = module_image(key)
        notes = []
        if image is None:
            notes.append("motions and voices not read: %s" % why)
        mtab = motion_table(t, image)
        voices = voice_table(t, image, (states_table()["characters"].get(key) or {}))
        states, info = _base_states(key, t, image, mtab, voices)
        if info.get("note"):
            notes.append(info["note"])
        bank = voice_bank_name(image)
        bank_info = None
        if bank:
            sb = _soundbank(_game_path(pack, "data/sound/%s.xsb" % bank) or _game_path(None, "data/sound/%s.xsb" % bank))
            bank_info = {"name": bank, "cues": [c.name for c in sb.cues] if sb else []}
            if not sb:
                notes.append("voice bank %s not found in the game's files" % bank)
        char = {"key": key, "name": name, "kind": "base", "host": key, "mod": None,
                "art": "data/opd/player/%s/%s" % (folder, opd), "names_inferred": info.get("name_tag") == "inferred",
                "default_box": default_box(key)}
        return _model(char, Sprite(op), _motion_rows(mtab), states, {str(k): v for k, v in voices.items()},
                      bank_info, notes)
    return _cached(("base", key, st.st_mtime, mod_stamp, os.path.getmtime(STATES_FILE)), make, keep=6)


# ------------------------------------------------------------------ sounds

def _soundbank(path_or_blob):
    if not path_or_blob:
        return None
    from hodlib import xact
    try:
        if isinstance(path_or_blob, (bytes, bytearray)):
            blob = path_or_blob
        else:
            with open(path_or_blob, "rb") as f:
                blob = f.read()
        return xact.read_soundbank(blob, check_crc=False)
    except (OSError, ValueError, struct.error, LookupError):
        return None


def cue_wav(sb, read_wavebank, cue_name):
    """WAV bytes of a cue's first wave. read_wavebank(name) -> the .xwb's bytes or None."""
    from hodlib import gamesounds, ffmpegtools
    from hodlib.modview import _bank_entry_audio, ViewError as MV
    cue = next((c for c in sb.cues if c.name == cue_name), None)
    if cue is None:
        raise ViewError("no such sound")
    w = gamesounds._first_wave(sb, cue)
    if not w:
        raise ViewError("that sound plays no wave")
    blob = read_wavebank(w[0])
    if not blob:
        raise ViewError("the wave bank %s is missing" % w[0])
    try:
        kind, data = _bank_entry_audio(blob, w[1])
    except MV as e:
        raise ViewError(str(e))
    if kind == "pcm":
        return data
    exe = ffmpegtools.path()
    if not exe:
        raise ViewError("ffmpeg is not set up (the Music tab can fetch it), so the game's sounds can't be played")
    with tempfile.TemporaryDirectory(prefix="hodcv_") as d:
        inp, out = os.path.join(d, "in.wav"), os.path.join(d, "out.wav")
        with open(inp, "wb") as f:
            f.write(data)
        try:
            r = subprocess.run([exe, "-v", "error", "-y", "-i", inp, "-t", "30", "-f", "wav", out], capture_output=True,
                               timeout=60, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        except (OSError, subprocess.TimeoutExpired):
            raise ViewError("ffmpeg could not convert that sound")
        if r.returncode or not os.path.isfile(out):
            raise ViewError("ffmpeg can't read that sound")
        with open(out, "rb") as f:
            return f.read()


SAFE_CUE = re.compile(r"^[\w .\-]{1,64}\Z")


def sound_wav(key, bank, cue):
    """WAV of a cue: bank "@voice" (the character's voice bank; a custom character's host's), "@se" (SE_Presets) or, for a
    custom character, one of
    its mod's sound asset ids."""
    if not SAFE_CUE.match(cue or ""):
        raise ViewError("bad sound name")
    if key.startswith("mod:") and bank == "@voice":   # (a host state's voice: the host module's own bank)
        key = custom_record(key)["host"]
    if key in BASE_KEYS or bank == "@se":
        pack = BASE_KEYS[key][2] if key in BASE_KEYS else None
        if bank == "@se":
            name, pack = "SE_Presets", None
        elif bank == "@voice":
            _, image, why = module_image(key)
            name = voice_bank_name(image)
            if not name:
                raise ViewError("no voice bank: %s" % (why or "the module names none"))
        else:
            raise ViewError("no such bank")

        def path(n, ext):
            return _game_path(pack, "data/sound/%s.%s" % (n, ext)) or _game_path(None, "data/sound/%s.%s" % (n, ext))
        xsb = path(name, "xsb")
        if not xsb:
            raise ViewError("the sound bank %s is not in the game's files" % name)
        st = os.stat(xsb)

        def make():
            sb = _soundbank(xsb)
            if not sb:
                raise ViewError("can't read the sound bank %s" % name)

            def read_wb(n):
                p = path(n, "xwb")
                if not p:
                    return None
                with open(p, "rb") as f:
                    return f.read()
            return cue_wav(sb, read_wb, cue)
        return _cached(("snd", key, bank, cue, st.st_mtime), make, keep=48)
    mod = custom_record(key)
    return _cached(("snd", key, bank, cue, mod["stamp"]), lambda: _mod_sound(mod, bank, cue), keep=48)


# ------------------------------------------------------------------ custom (host) characters from installed mods

def _modview():
    from hodlib import modview
    return modview


def _mod_names(src):
    """The file names in a mod (its zip's), or [] when it can't be opened."""
    try:
        return _modview()._open(src).namelist()
    except Exception:   # (an unreadable or unlisted mod: nothing carried)
        return []


def _mod_targets(m, names=()):
    """{game data path (lower case): the mod file that puts it there} of a manifest: each package's own files
    (files/packages/<id>/<path>, modpackage.assemble; names: the mod's file names) and the older list form of "make"
    ([{path, from}]). The dict form of "make" (recipes that build files from the game's) carries no mod file."""
    out = {}
    for pkg in m.get("packages") or []:
        if not isinstance(pkg, dict):
            continue
        if isinstance(pkg.get("id"), str):
            prefix = "files/packages/%s/" % pkg["id"]
            for n in names:
                if n.startswith(prefix) and not n.endswith("/") and len(n) > len(prefix):
                    out.setdefault(n[len(prefix):].lower(), n)
        make = pkg.get("make")
        for e in make if isinstance(make, list) else []:
            if isinstance(e, dict) and isinstance(e.get("path"), str) and isinstance(e.get("from"), str):
                out[e["path"].lower()] = e["from"]
    return out


def _data_files(b):
    """{data name: file in the mod} of a behaviour block's "data"."""
    out = {}
    for k, v in (b.get("data") or {}).items() if isinstance(b.get("data"), dict) else []:
        if isinstance(v, str):
            out[k] = v
        elif isinstance(v, dict) and isinstance(v.get("path"), str):
            out[k] = v["path"]
    return out


def _scripts(b):
    """{script id: (kind "lua" / "wasm", file in the mod)}."""
    out = {}
    for s in b.get("scripts") or []:
        if isinstance(s, dict) and isinstance(s.get("id"), str):
            for kind in ("lua", "wasm"):
                if isinstance(s.get(kind), str):
                    out[s["id"]] = (kind, s[kind])
    return out


def _custom_rows():
    """[(key, src, manifest, local name, host entry)] of every host character in the mods the tools list."""
    mv, rows = _modview(), []
    for row in mv.listing():
        if row.get("broken"):
            continue
        try:
            z = mv._open(row["src"])
            m = mv._manifest(z)
        except (mv.ViewError, OSError, zipfile.BadZipFile):
            continue
        b = (m or {}).get("behaviour")
        chars = (b or {}).get("characters") if isinstance(b, dict) else None
        if not isinstance(chars, dict):
            continue
        for local, r in chars.items():
            if isinstance(r, dict) and isinstance(r.get("host"), str) and r["host"] in BASE_KEYS:
                rows.append(("mod:%s:%s" % (row["src"], local), row["src"], m, local, r))
    return rows


def _char_name(m, r, local):
    for c in m.get("characters") or []:
        if isinstance(c, dict) and str(c.get("uuid", "")).lower() == str(r.get("character", "")).lower():
            return str(c.get("name") or local)
    return str(r.get("name") or local)


def characters():
    """The picker's list: the 12 base characters (ok: their files are installed) and every installed host character."""
    out = []
    for key, name, pack, folder, opd in BASE:
        ok = _root(pack) is not None
        out.append({"key": key, "name": name, "kind": "base", "host": key, "mod": None, "ok": ok,
                    "why": "" if ok else ("character pack (DLC %d) not installed" % pack if pack else "game files not set up")})
    for key, src, m, local, r in _custom_rows():
        out.append({"key": key, "name": _char_name(m, r, local), "kind": "custom", "host": r["host"],
                    "mod": {"src": src, "id": str(m.get("id", "")), "title": str(m.get("title") or m.get("id") or src[2:])},
                    "ok": True, "why": ""})
    return out


def custom_record(key):
    """The pieces of one custom character: {src, manifest, local, entry, host, stamp}."""
    for k, src, m, local, r in _custom_rows():
        if k == key:
            mv = _modview()
            p = mv._path_of(src) if src[:2] in ("b:", "u:") else None
            stamp = os.path.getmtime(p) if p else 0
            return {"key": key, "src": src, "manifest": m, "local": local, "entry": r, "host": r["host"], "stamp": stamp}
    raise ViewError("that character's mod is not installed any more")


def _read_mod(src, name, cap=MAX_LUA):
    mv = _modview()
    try:
        data, cut = mv._read(mv._open(src), name, cap)
    except mv.ViewError as e:
        raise ViewError("%s: %s" % (name, e))
    if cut:
        raise ViewError("%s is too large" % name)
    return data


def _mod_sound(mod, bank_id, cue):
    """WAV of a cue from a mod's sound asset (behaviour.assets.sounds [{id, bank}]: the bank's .xsb/.xwb as the mod's
    packages put them)."""
    b = mod["manifest"].get("behaviour") or {}
    snd = next((s for s in ((b.get("assets") or {}).get("sounds") or []) if isinstance(s, dict) and s.get("id") == bank_id), None)
    if not snd or not isinstance(snd.get("bank"), str):
        raise ViewError("no such sound bank in the mod")
    targets = _mod_targets(mod["manifest"], _mod_names(mod["src"]))
    xsb_path = snd["bank"] if snd["bank"].lower().endswith(".xsb") else snd["bank"].rsplit(".", 1)[0] + ".xsb"
    f = targets.get(xsb_path.lower())
    if not f:
        raise ViewError("the mod doesn't carry the bank %s" % xsb_path)
    sb = _soundbank(_read_mod(mod["src"], f, 64 << 20))
    if not sb:
        raise ViewError("can't read the mod's sound bank")

    def read_wb(n):
        for tp, fr in targets.items():
            if posixpath.basename(tp) == n.lower() + ".xwb":
                return _read_mod(mod["src"], fr, 64 << 20)
        return None
    return cue_wav(sb, read_wb, cue)


def custom_data(key):
    """(data, sheet PNG) of a custom host character."""
    mod = custom_record(key)
    return _cached(("custom", key, mod["stamp"], os.path.getmtime(STATES_FILE)), lambda: _custom_model(mod), keep=6)


def _custom_model(mod):
    from hodlib import behaviourmod
    m, r, host = mod["manifest"], mod["entry"], mod["host"]
    b = m.get("behaviour") or {}
    notes = []
    t, image, why = module_image(host)
    if image is None:
        notes.append("the host's motions not read: %s" % why)
    mtab = motion_table(t, image)
    host_voices = voice_table(t, image, states_table()["characters"].get(host) or {})
    states, _ = _base_states(host, t, image, mtab, host_voices)
    for s in states:
        s["host"] = True
    motions = _motion_rows(mtab)
    # the mod's motions file: remaps over the host's table, named motions on the template's free ids
    data_files = _data_files(b)
    named = {}
    if isinstance(r.get("motions"), str) and r["motions"] in data_files:
        try:
            mo = json.loads(_read_mod(mod["src"], data_files[r["motions"]]).decode("utf-8-sig"))
        except (ValueError, UnicodeDecodeError, ViewError) as e:
            mo = None
            notes.append("motions file not read: %s" % e)
        free = list((_hook(t, "motions") or {}).get("free") or [])
        if isinstance(mo, dict):
            for name, e in mo.items():
                if not isinstance(e, dict) or type(e.get("anim")) is not int:
                    continue
                if "action" in e:
                    if type(e["action"]) is int and 0 <= e["action"] < len(motions):
                        row = motions[e["action"]]   # (a remap keeps speed 1.0, v0.26; without "loop" word 1, v0.29)
                        row.update(anim=e["anim"], source="remap", name=name)
                        if isinstance(e.get("loop"), bool):
                            row.update(loop=e["loop"], flag=2 if e["loop"] else 0)
                        named[name] = e["action"]   # (scripts name remaps too: held.motion, play_motion)
                    else:
                        notes.append("motion %s: remaps motion %r, not in the host's table as read" % (name, e["action"]))
                elif free:
                    mid = free.pop(0)
                    loop = e.get("loop") is True   # (a new motion without "loop" plays once: v0.29)
                    row = {"id": mid, "anim": e["anim"], "flag": 2 if loop else 0, "source": "named", "name": name,
                           "speed": min(8, max(0.01, e["speed"])) if isinstance(e.get("speed"), (int, float)) and
                           not isinstance(e.get("speed"), bool) else 1, "loop": loop}
                    if mid < len(motions):
                        motions[mid] = row
                    else:
                        motions.append(row)
                    named[name] = mid
                else:
                    notes.append("motion %s: no free motion id left on host %s" % (name, host))
    # script states: the entry's "states" ids, read from the scripts
    scripts = _scripts(b)
    found = {}
    for sid in r.get("scripts") or []:
        kind, f = scripts.get(sid, (None, None))
        if not f:
            continue
        try:
            src = _read_mod(mod["src"], f)
        except ViewError as e:
            notes.append("script %s not read: %s" % (sid, e))
            continue
        try:
            got = lua_states(src.decode("utf-8", "replace")) if kind == "lua" else wasm_states(src)
        except Exception as e:   # noqa: BLE001  (a scanner slip never takes the character down: said in the notes)
            got = []
            notes.append("script %s could not be read (%s)" % (sid, type(e).__name__))
        for s in got:
            found.setdefault(s["id"], s)
        if kind == "wasm":
            notes.append("script %s is WASM: its states' sounds and boxes can't be read without running it" % sid)
    slots = list((t.get("states") or {}).get("slots") or [])
    for i, sid in enumerate(r.get("states") or []):
        s = found.get(sid, {})
        mot = [named[n] for n in s.get("motions", []) if n in named]
        unknown = [n for n in s.get("motions", []) if n not in named]
        st = {"id": sid, "slot": slots[i] if i < len(slots) else None, "name": sid, "kind": "script",
              "motions": mot, "motion_names": s.get("motions", []), "tag": "script", "voices": [],
              "sounds": s.get("sounds", []), "boxes": s.get("boxes", []),
              "note": ("motions not in the mod's motions file: %s" % ", ".join(unknown)) if unknown else
              ("" if s else "not found in the scripts (declared only)")}
        states.append(st)
    char = {"key": mod["key"], "name": _char_name(m, r, mod["local"]), "kind": "custom", "host": host,
            "mod": {"src": mod["src"], "id": str(m.get("id", "")), "local": mod["local"]}, "art": "",
            "default_box": default_box(host)}
    sp, art = _custom_art(mod, host)
    char["art"] = art
    if sp is None:
        raise ViewError("neither the mod's body art nor the host's is available")
    sounds = [s.get("id") for s in ((b.get("assets") or {}).get("sounds") or []) if isinstance(s, dict)]
    data, png = _model(char, sp, motions, states, {str(k): v for k, v in host_voices.items()}, None, notes)
    data["mod_banks"] = [s for s in sounds if isinstance(s, str)]
    return data, png


def _custom_art(mod, host):
    """(Sprite, where) of a custom character's body art: the opd a package recipe puts under data/opd/player/, drawn
    with the mod's pages (the game's as a fallback, modview._sprite); else the host's own body art."""
    for path, f in sorted(_mod_targets(mod["manifest"], _mod_names(mod["src"])).items()):
        if path.startswith("data/opd/player/") and path.endswith(".opd"):
            try:
                sp, missing = _modview()._sprite(mod["src"], f)
                return sp, f + (" (missing: %s)" % ", ".join(missing) if missing else "")
            except Exception:   # (a broken carried opd: fall back to the host's art, said in "art")
                pass
    _, _, pack, folder, opd = BASE_KEYS[host]
    d = _root(pack)
    for part in ("data", "opd", "player", folder):
        d = _find(d, part) if d else None
    op = _find(d, opd) if d else None
    if not op:
        return None, ""
    from hodlib.sprites import Sprite
    return Sprite(op), "the host's own art (data/opd/player/%s/%s)" % (folder, opd)


# ------------------------------------------------------------------ static readers of a custom character's scripts

_LUA_TOKEN = re.compile(r"""
    (?P<comment>--\[(?P<ceq>=*)\[.*?\](?P=ceq)\]|--[^\n]*)
  | (?P<lstr>\[(?P<seq>=*)\[.*?\](?P=seq)\])
  | (?P<str>"(?:\\.|[^"\\\n])*"|'(?:\\.|[^'\\\n])*')
  | (?P<num>0[xX][0-9a-fA-F]+|\d+(?:\.\d*)?(?:[eE][+-]?\d+)?)
  | (?P<name>[A-Za-z_][A-Za-z0-9_]*)
  | (?P<op>==|~=|<=|>=|\.\.\.|\.\.|::|[-+*/%^#<>=(){}\[\];:,.])
  | (?P<ws>\s+)
""", re.S | re.X)


def lua_tokens(text):
    """[(kind, value, line)] of Lua source, comments and blanks dropped; strings as their text."""
    out, line, pos = [], 1, 0
    while pos < len(text):
        m = _LUA_TOKEN.match(text, pos)
        if not m:
            pos += 1
            continue
        kind = m.lastgroup if m.lastgroup not in ("ceq", "seq") else ("comment" if m.group("comment") else "lstr")
        val = m.group(0)
        if kind in ("str", "lstr"):
            out.append(("str", _lua_str(val), line))
        elif kind == "num":
            out.append(("num", int(val, 16) if val[:2].lower() == "0x" else float(val), line))
        elif kind in ("name", "op"):
            out.append((kind, val, line))
        line += val.count("\n")
        pos = m.end()
    return out


def _lua_str(v):
    if v[0] == "[":
        body = v[v.index("[", 1) + 1:-(v.index("[", 1) + 1)]
        return body[1:] if body.startswith("\n") else body
    return re.sub(r"\\(.)", lambda m: {"n": "\n", "t": "\t"}.get(m.group(1), m.group(1)), v[1:-1])


def _skip_balanced(toks, i):
    """Index after the bracket group starting at toks[i] ( "(" "{" or "[" )."""
    pairs = {"(": ")", "{": "}", "[": "]"}
    depth = []
    while i < len(toks):
        k, v, _ = toks[i]
        if k == "op" and v in pairs:
            depth.append(pairs[v])
        elif k == "op" and depth and v == depth[-1]:
            depth.pop()
            if not depth:
                return i + 1
        i += 1
    return i


def _skip_function(toks, i):
    """Index after a `function ... end` starting at toks[i] (the `function` token)."""
    depth = 0
    while i < len(toks):
        k, v, _ = toks[i]
        if k == "name" and v in ("function", "if", "do"):
            depth += 1
        elif k == "name" and v == "end":
            depth -= 1
            if depth == 0:
                return i + 1
        i += 1
    return i


def _table_fields(toks, i):
    """{field: (kind, value)} of a table constructor at toks[i] ("{"): string/number/name values kept, anything else
    as ("expr", None); a `function` value as ("func", (start, end))."""
    out, j, end = {}, i + 1, _skip_balanced(toks, i)
    while j < end - 1:
        k, v, _ = toks[j]
        if k == "name" and j + 1 < end and toks[j + 1][:2] == ("op", "="):
            field, j = v, j + 2
            vk, vv, _ = toks[j]
            start = j
            if vk == "name" and vv == "function":
                j = _skip_function(toks, j)
                out[field] = ("func", (start, j))
            elif vk == "op" and vv in "({[":
                j = _skip_balanced(toks, j)
                out[field] = ("table", (start, j)) if vv == "{" else ("expr", None)
            else:
                j += 1
                while j < end - 1 and toks[j][:2] not in (("op", ","), ("op", ";")):
                    if toks[j][0] == "op" and toks[j][1] in "({[":
                        j = _skip_balanced(toks, j)
                    else:
                        j += 1
                out[field] = (vk, vv) if j == start + 1 else ("expr", None)
        else:
            j = _skip_balanced(toks, j) if k == "op" and v in "({[" else j + 1
        if j < end and toks[j][:2] in (("op", ","), ("op", ";")):
            j += 1
    return out


def _functions(toks):
    """{name: (start, end)} of the named functions (`function a.b(...)`, `local function f`, `f = function`)."""
    out = {}
    for i, (k, v, _) in enumerate(toks):
        if k == "name" and v == "function":
            if i + 1 < len(toks) and toks[i + 1][0] == "name":    # function name(...) / function a.b:c(...)
                j, name = i + 1, toks[i + 1][1]
                while j + 2 < len(toks) and toks[j + 1][:2] in (("op", "."), ("op", ":")) and toks[j + 2][0] == "name":
                    name, j = toks[j + 2][1], j + 2
                out.setdefault(name, (i, _skip_function(toks, i)))
            elif i >= 2 and toks[i - 1][:2] == ("op", "=") and toks[i - 2][0] == "name":   # name = function(...)
                out.setdefault(toks[i - 2][1], (i, _skip_function(toks, i)))
    return out


def _calls(toks, a, b, fname):
    """[(first-line, [literal args or None])] of hod.<fname>(...) calls in toks[a:b]."""
    out, i = [], a
    while i < b - 3:
        if toks[i][:2] == ("name", "hod") and toks[i + 1][:2] == ("op", ".") and toks[i + 2][:2] == ("name", fname) \
                and toks[i + 3][:2] == ("op", "{"):   # (Lua's f{...}: one table argument)
            end = _skip_balanced(toks, i + 3)
            out.append((toks[i][2], [("table", (i + 3, end))]))
            i = end
            continue
        if toks[i][:2] == ("name", "hod") and toks[i + 1][:2] == ("op", ".") and toks[i + 2][:2] == ("name", fname) \
                and toks[i + 3][:2] == ("op", "("):
            end = _skip_balanced(toks, i + 3)
            args, cur, j = [], [], i + 4
            while j < end - 1:
                k, v, _ = toks[j]
                if k == "op" and v in "({[":
                    nj = _skip_balanced(toks, j)
                    cur.append(("table", (j, nj)) if v == "{" else ("expr", None))
                    j = nj
                    continue
                if (k, v) == ("op", ","):
                    args.append(cur[0] if len(cur) == 1 else ("expr", None))
                    cur = []
                else:
                    cur.append((k, v))
                j += 1
            if cur:
                args.append(cur[0] if len(cur) == 1 else ("expr", None))
            out.append((toks[i][2], args))
            i = end
        else:
            i += 1
    return out


def _frame_guard(toks, a, line):
    """N when the line holding a call also says `frame ... == N` (a literal frame test), else None."""
    row = [t for t in toks[a:] if t[2] == line][:40]
    for j in range(len(row) - 2):
        if row[j][0] == "name" and "frame" in row[j][1].lower():
            for k in range(j + 1, min(j + 8, len(row) - 1)):
                if row[k][:2] == ("op", "==") and row[k + 1][0] == "num":
                    return int(row[k + 1][1])
    return None


def _literal_box(toks, rng):
    """[x, y, w, h] of a table constructor holding four numbers ({x, y, w, h} or {x=, y=, w=, h=}), else None."""
    a, b = rng
    nums, keyed = [], {}
    j = a + 1
    while j < b - 1:
        k, v, _ = toks[j]
        if k == "name" and toks[j + 1][:2] == ("op", "=") and toks[j + 2][0] == "num":
            keyed[v] = toks[j + 2][1]
            j += 3
            continue
        if k == "name" and toks[j + 1][:2] == ("op", "=") and toks[j + 2][:2] == ("op", "-") and toks[j + 3][0] == "num":
            keyed[v] = -toks[j + 3][1]
            j += 4
            continue
        if k == "op" and v == "-" and toks[j + 1][0] == "num":
            nums.append(-toks[j + 1][1])
            j += 2
            continue
        if k == "num":
            nums.append(v)
        elif k not in ("op",) or v not in (",", ";"):
            return None
        j += 1
    if all(c in keyed for c in "xywh"):
        return [int(keyed[c]) for c in "xywh"]
    return [int(n) for n in nums] if len(nums) == 4 else None


def lua_states(text):
    """The script states a Lua script declares with hod.state{...}: [{"id", "motions": [names], "sounds": [{"bank",
    "cue", "when"}], "boxes": [{x, y, w, h, "role": "script"}], "computed_boxes": n}]. Only literal values are read;
    the handlers named in the table (or written in it) are searched for hod.play_motion, hod.sound and hod.strike."""
    toks = lua_tokens(text[:MAX_LUA])
    funcs = _functions(toks)
    out = []
    for i in range(len(toks) - 3):
        if toks[i][:2] != ("name", "hod") or toks[i + 1][:2] != ("op", ".") or toks[i + 2][:2] != ("name", "state"):
            continue
        j = i + 3
        if toks[j][:2] == ("op", "(") and j + 1 < len(toks) and toks[j + 1][:2] == ("op", "{"):
            j += 1
        if toks[j][:2] != ("op", "{"):
            continue
        try:
            st = _lua_state(toks, j, funcs)
        except (IndexError, OverflowError, ValueError, RecursionError):   # (a cut or odd script: that state unread)
            st = None
        if st:
            out.append(st)
    return out


def _lua_state(toks, j, funcs):
    """One hod.state{...} at toks[j] ("{"), or None when its id is not a literal string."""
    f = _table_fields(toks, j)
    if f.get("id", (None,))[0] != "str":
        return None
    st = {"id": f["id"][1], "motions": [], "sounds": [], "boxes": [], "computed_boxes": 0}
    if f.get("motion", (None,))[0] == "str":
        st["motions"].append(f["motion"][1])
    for part in ("enter", "update", "exit", "display"):
        kind, val = f.get(part, (None, None))
        rng = val if kind == "func" else funcs.get(val) if kind == "name" else None
        if not rng:
            continue
        a, b = rng
        for _, args in _calls(toks, a, b, "play_motion"):
            if len(args) >= 2 and args[1][0] == "str" and args[1][1] not in st["motions"]:
                st["motions"].append(args[1][1])
        for line, args in _calls(toks, a, b, "sound"):
            if len(args) >= 2 and args[0][0] == "str" and args[1][0] in ("str", "num"):
                fr = _frame_guard(toks, a, line)
                cue = args[1][1] if args[1][0] == "str" else int(args[1][1])
                st["sounds"].append({"bank": args[0][1], "cue": cue,
                                     "when": fr if fr is not None else ("enter" if part == "enter" else "during")})
        for _, args in _calls(toks, a, b, "strike"):
            box = None
            if args and args[0][0] == "table":
                sf = _table_fields(toks, args[0][1][0])
                if sf.get("box", (None,))[0] == "table":
                    box = _literal_box(toks, sf["box"][1])
            if box:
                st["boxes"].append({"x": box[0], "y": box[1], "w": box[2], "h": box[3], "role": "script",
                                    "when": "enter" if part == "enter" else "during"})
            else:
                st["computed_boxes"] += 1
    return st


def wasm_states(blob):
    """The script states a WASM module declares (hod_state's options are JSON in its data): [{"id", "motions"}]."""
    out, seen = [], set()
    for m in re.finditer(rb'\{[^{}\x00]{0,400}"id"\s*:\s*"([a-z0-9_\-]{1,40})"[^{}\x00]{0,400}\}', blob[:16 << 20]):
        try:
            o = json.loads(m.group(0).decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            continue
        sid = o.get("id")
        if isinstance(sid, str) and sid not in seen:
            seen.add(sid)
            out.append({"id": sid, "motions": [o["motion"]] if isinstance(o.get("motion"), str) else [],
                        "sounds": [], "boxes": [], "computed_boxes": 0})
    return out


# ------------------------------------------------------------------ HTTP

def data_for(key):
    """(data, sheet PNG) of any character key."""
    if key in BASE_KEYS:
        return base_data(key)
    if key.startswith("mod:"):
        return custom_data(key)
    raise ViewError("no such character")


def handle_get(h, url, q):
    """True when the path is the viewer's."""
    mv = _modview()
    p = url.path
    g = lambda k: (q.get(k) or [""])[0]   # noqa: E731
    pages = {"/characters": ("charviewer.html", "text/html; charset=utf-8"),
             "/charviewer.js": ("charviewer.js", "text/javascript; charset=utf-8"),
             "/spriteanim.js": ("spriteanim.js", "text/javascript; charset=utf-8"),
             "/charviewer.css": ("charviewer.css", "text/css")}
    if p in pages:
        mv._page_file(h, *pages[p])
        return True
    if not p.startswith("/api/charview/"):
        return False
    try:
        if p == "/api/charview/list":
            mv._json(h, {"characters": characters(), "fps": FPS})
        elif p == "/api/charview/data":
            data, png = data_for(g("key"))
            mv._json(h, data)
        elif p == "/api/charview/sheet":
            data, png = data_for(g("key"))
            mv._send(h, 200, "image/png", png, "no-cache")
        elif p == "/api/charview/weapons":
            mv._json(h, {"key": g("key"), "weapons": weapons(g("key"))})
        elif p in ("/api/charview/weapon", "/api/charview/weaponsheet"):
            try:
                index, n = int(g("index")), int(g("n") or 0)
            except ValueError:
                raise ViewError("no such weapon")
            data, png = weapon_data(g("key"), index, n)
            if p.endswith("sheet"):
                mv._send(h, 200, "image/png", png, "no-cache")
            else:
                mv._json(h, data)
        elif p == "/api/charview/sound":
            mv._send(h, 200, "audio/wav", sound_wav(g("key"), g("bank"), g("cue")))
        else:
            h.send_error(404)
    except (ViewError, mv.ViewError) as e:
        mv._json(h, {"error": str(e)}, 404)
    except (OSError, ValueError, KeyError, IndexError, OverflowError, MemoryError, struct.error, zipfile.BadZipFile) as e:
        mv._json(h, {"error": "can't read that: %s" % e}, 400)
    return True
