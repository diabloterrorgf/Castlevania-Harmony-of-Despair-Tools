"""Characters from a ROM: a body drawn with the sprites of the player's own DS ROM (docs/research/ROM_CHARACTER.md).
Build a character (charbuild.py) offers these as body art: builder_body(). The rest of this file is the older
one-click maker (the Mod Loader's button until 2026-12-15, now this command line only): a host character with every
animation of the host drawn with the ROM character's poses. Mods it made keep working.

What the one-click maker makes is an ordinary .hodmod that carries only recipes: a rom-sprite make for the body (the ROM's frames, the
host's own animation steps, ticks and hurt/attack boxes), the host's def clone, weapon row, equipment bits and menu
art, and the behaviour entry that puts the character on the host. Nothing of the ROM or the game is inside: the
Mod Loader makes the body from the player's ROM when the mod is turned on, as for any ROM art mod.

The mapping (facts, ROM_CHARACTER.md 2):
- HoD's DS-era bodies are the DS sprites' animations index for index (the same steps and ticks): a character on its
  own host ("twin") takes ROM animation i for host animation i, step for step, and keeps the host's boxes.
- The DS players of romchar_roles.json "core_hosts" (all but Alucard) share the engine's first 13 animations (0 stand, 1 walk loop, 2 walk start, 3 turn, 4 stop,
  5 crouch start, 6 crouch, 7 stand up, 8 jump, 9 jump forward, 10 double jump, 11 jump up, 12 landing): on a DS host
  they map index to index between those characters (frozen: their hosts' crouch is animation 6, stand 0).
- Past those, a host animation's role comes from the states that play it (romchar_roles.json, frozen from the
  Character Viewer's state table with --freeze): an attack plays the character's attack, a hurt its hurt, and so on,
  each ROM animation sampled onto the host's own steps (its timing and boxes stay the host's). Roles the character
  has no animation for fall back (romchar_roles.json "fallback"), finally to standing.

  python tools/charhost/romchar.py --list
  python tools/charhost/romchar.py <rom.nds> <character> [--host <template>] [--out <file.hodmod>] [--exe <exe>]
  python tools/charhost/romchar.py --freeze          (rewrites romchar_roles.json from the game's modules)
"""
import argparse
import hashlib
import json
import os
import struct
import sys
import uuid

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
REPO = os.path.dirname(TOOLS)
if TOOLS not in sys.path:
    sys.path.insert(0, TOOLS)

ROLES_FILE = os.path.join(HERE, "romchar_roles.json")
NAMESPACE = uuid.UUID("5e0c3a52-8f4b-4d77-a1c2-726f6d636872")   # (uuid5 namespace of these mods: "romchr")
SPRITE = "rmchr"   # (p_rmchr.opd with f_rmchr*.csr, c_rmchr.col beside it: the col name fits the 11-character slot)
CORE = 13          # (the DS engine's shared first animations)

# the characters: id -> what the ROM holds (ds_sprite_info's player names) and the host it was made from
CHARACTERS = {
    "soma-dos": {"name": "Soma Cruz", "game": "ACV", "player": "soma", "twin": "soma"},
    "julius-dos": {"name": "Julius Belmont", "game": "ACV", "player": "julius", "twin": "julius"},
    "yoko-dos": {"name": "Yoko Belnades", "game": "ACV", "player": "yoko", "twin": "yoko"},
    "alucard-dos": {"name": "Alucard", "game": "ACV", "player": "alucard", "twin": "alucard"},
    "jonathan-por": {"name": "Jonathan Morris", "game": "ACB", "player": "jonathan", "twin": "jonathan"},
    "charlotte-por": {"name": "Charlotte Aulin", "game": "ACB", "player": "charlotte", "twin": "charlotte"},
    "maria-por": {"name": "Maria Renard", "game": "ACB", "player": "maria", "twin": "maria"},
    "shanoa-ooe": {"name": "Shanoa", "game": "YR9", "player": "shanoa", "twin": "shanoa"},
}
GAMES = {"ACV": "Castlevania: Dawn of Sorrow", "ACB": "Castlevania: Portrait of Ruin",
         "YR9": "Castlevania: Order of Ecclesia"}
DS_HOSTS = frozenset(c["twin"] for c in CHARACTERS.values())


class RomCharError(ValueError):
    pass


def _need(cond, what):
    if not cond:
        raise RomCharError(what)


def roles():
    with open(ROLES_FILE, encoding="utf-8") as f:
        return json.load(f)


def hosts():
    """The host templates a character can go on (make_test_character's: their body stand-in is known)."""
    from charhost import make_test_character as MT
    return sorted(MT.MODS)


def rom_code(path):
    """The game code of a DS ROM (a .nds or a .zip of one), without reading its code. A collection's game.exe is
    refused: it doesn't hold the games' program files, where the character tables are."""
    from hodlib import dumps
    try:
        code = getattr(dumps.open_dump(path, "nds-rom"), "game_code", None)
    except dumps.DumpError as e:
        raise RomCharError("that isn't a DS ROM this reads (%s)" % e) from None
    _need(code, "a Castlevania collection's game.exe can't be used here (it doesn't hold the games' program files): "
          "choose the DS ROM itself (a .nds or a .zip of one)")
    return code


def characters_for(code):
    """The character ids a ROM of this game code holds."""
    return [k for k, c in CHARACTERS.items() if c["game"] == code[:3]]


# ------------------------------------------------------------------------------------------------ roles

def norm_role(name):
    """A state name of the Character Viewer's table as a role ("attack (ground)" -> "attack_ground")."""
    n = (name or "").strip().lower()
    for pre, r in (("attack (ground", "attack_ground"), ("attack (crouch", "attack_crouch"),
                   ("attack (air", "attack_air"), ("hurt (launch", "hurt_launch"), ("hurt", "hurt"),
                   ("death", "death"), ("backdash", "backdash"), ("jump kick", "jump_kick"),
                   ("whip hold", "whip_hold"), ("double jump", "double_jump"), ("stand up", "stand_up"),
                   ("landing", "landing"), ("crouch", "crouch"), ("jump", "jump"), ("walk", "walk"),
                   ("turn", "turn"), ("stand", "stand"), ("command special", "special"),
                   ("command move", "special"), ("mp skill", "special")):
        if n.startswith(pre):
            return r
    return None


def resolve(role, have, fallback):
    """The ROM animation for a role: the character's own, or its fallbacks' in turn, finally standing."""
    seen = set()
    while role and role not in seen:
        seen.add(role)
        if role in have:
            return have[role]
        role = fallback.get(role)
    return have.get("stand", 0)


def plan(host, char, host_ticks, rom_ticks, table=None):
    """[(host animation, ROM animation, how)] for every host animation. host_ticks / rom_ticks: each animation's
    step ticks, in order (the host's body, the ROM sprite)."""
    t = table or roles()
    c = CHARACTERS[char]
    twin = c["twin"] == host
    labels = {int(k): v for k, v in t["hosts"].get(host, {}).items()}
    have = {r: a for r, a in t["characters"][char].items() if a < len(rom_ticks)}   # (HoD-only animations: not ROM's)
    out = []
    for i, ht in enumerate(host_ticks):
        if twin and i < len(rom_ticks) and rom_ticks[i] == ht:
            out.append((i, i, "twin"))
        elif host in t["core_hosts"] and c["twin"] in t["core_hosts"] and i < CORE and i < len(rom_ticks):
            out.append((i, i, "core"))
        else:
            role = labels.get(i)
            out.append((i, resolve(role, have, t["fallback"]), role or "stand"))
    return out


def sample(host_steps, rom_steps, same):
    """The ROM step index for each host step: step for step when the animations match, else by time (the host
    step's start over the host animation's length, on the ROM animation's); a one-step host animation takes the
    ROM animation's last step."""
    if same:
        return list(range(len(host_steps)))
    if len(host_steps) == 1:   # (a held pose, crouch or death: the ROM animation's settled last frame)
        return [len(rom_steps) - 1]
    rs = [r or 1 for r in rom_steps]
    hs = [h or 1 for h in host_steps]
    ht, rt = sum(hs), sum(rs)
    out, at = [], 0
    for d in hs:
        want = at * rt / ht   # (the host step's start, on the ROM animation's time: first poses first)
        acc, k = 0, 0
        for k, r in enumerate(rs):
            if acc + r > want:
                break
            acc += r
        out.append(k)
        at += d
    return out


# ------------------------------------------------------------------------------------------------ the ROM side

def rom_source(rom, player):
    """(ds-sprite source, reader, resources files, first path file) of a DS player, as ds_sprite_info --player."""
    import ds_sprite_info as D
    from hodlib import romart
    entry = rom.game["players"][player]
    gfx, sprite, palette = rom.u32(entry), rom.u32(entry + 4), rom.u32(entry + 8)
    if sprite not in rom.assets and rom.where(sprite) is None:
        _need(not rom.code.startswith("ACV"), "%s: the sprite is filled at run time" % player)
        sprite = rom.asset_list[struct.unpack("<H", rom.mem.read(entry + 0x12, 2))[0]]
    src = D.source(rom, sprite, palette, rom.pages(gfx))
    spec = romart._ds_source(src, "src", 0x7FFFFFFF)
    reader = romart._DsSprite(spec, rom.files)
    files = [{"name": "raw/rom/" + k.replace("@", "range_").replace(":", "_"), "from": "rom",
              "get": ({"offset": romart._range_of(k)[0], "size": romart._range_of(k)[1]} if k.startswith("@") else
                      {"path": k}),
              "sha256": hashlib.sha256(rom.files.read_file(k)).hexdigest()} for k in romart._ds_inputs(spec)]
    return src, reader, files


def rom_anims(reader):
    """[[(frame, ticks)]] of every animation of a DS sprite."""
    out = []
    for a in range(reader.nanims):
        count, start = reader.src.unpack("<II", reader.anims_at + 8 * a)
        base = reader.steps_at + start
        out.append([reader.src.unpack("<HH", base + 8 * k) for k in range(count)])
    return out


# ------------------------------------------------------------------------------------------------ the host side

def host_body(host):
    """(template paths for romart {opd, csr, col}, the body's package path) of a host: its body stand-in, the
    first page and palette beside it (the names its body gives)."""
    from charhost import make_test_character as MT
    st = MT.MODS[host]["stand_ins"]
    src = next(s for s, d in st.items() if d.endswith("/p_body.opd"))
    return src, st[src]


def _rom_path(game_path):
    """romart's template path: dlc paths as they are, base game paths without data/ (ROM_ART_RECIPES.md 12)."""
    return game_path if game_path.startswith("dlc:") else game_path[len("data/"):]


def host_template(host, read):
    """(romart template, body package path, OpdDoc) of a host's body, read from the game."""
    from hodlib import sotn_sprites as ss
    src, dst = host_body(host)
    data = read(src)
    _need(data is not None, "the %s host's body %s is not in the game's files" % (host, src))
    doc = ss.OpdDoc(data)
    folder = src.rsplit("/", 1)[0] + "/"
    tex = doc.texture_names()
    _need(tex, "the %s host's body names no page" % host)
    tpl = {"opd": _rom_path(src), "csr": _rom_path(folder + tex[0]), "col": _rom_path(folder + doc.palette)}
    for k in ("csr", "col"):
        p = tpl[k] if tpl[k].startswith("dlc:") else "data/" + tpl[k]
        if read(p) is None:   # (the names keep their case in the opd; the files may not)
            alt = [folder + n for n in (tex[0].lower(), tex[0].upper(), doc.palette.lower(), doc.palette.upper())]
            hit = next((a for a in alt if read(a) is not None and a.lower().endswith(k)), None)
            _need(hit is not None, "the %s host's %s %s is not in the game's files" % (host, k, p))
            tpl[k] = _rom_path(hit)
    return tpl, dst, doc


def host_anims(doc):
    """[[(frame, ticks)]] of the host body's animations."""
    from hodlib import sotn_sprites as ss
    return [[(f, t) for f, t, _ in ss.anim_steps(rec)] for rec in doc.anims]


def host_boxes(doc, i):
    """The boxes of the host body's frame i, as [x, y, w, h] lists (box 0 hurt, 1 attack: the exe reads them so)."""
    rec = doc.frames[i]
    n = struct.unpack_from(">H", rec, 39)[0]
    (x0, y0), (x1, y1) = (struct.unpack_from(">hh", r, 33) for r in (doc.frames[0], rec))
    dx, dy = x0 - x1, y0 - y1   # (stored from the frame's own origin; every made frame has the first one's)
    out = [struct.unpack_from(">hhhh", rec, 45 + 8 * k) for k in range(n)]
    return [[x + dx, y + dy, w, h] for x, y, w, h in out]


# ------------------------------------------------------------------------------------------------ the recipe

def body_params(rom, char, host, read, table=None):
    """(rom-sprite params, resources files, the plan, the body package path) of a character on a host."""
    c = CHARACTERS[char]
    src, reader, files = rom_source(rom, c["player"])
    ranims = rom_anims(reader)
    tpl, dst, doc = host_template(host, read)
    hanims = host_anims(doc)
    pl = plan(host, char, [[t for _, t in a] for a in hanims], [[t for _, t in a] for a in ranims], table)
    _, _, n, _, off = reader.src.unpack("<HBBII", reader.frames_at + 12 * ranims[0][0][0])
    pal = reader.src.unpack("<hhHHHHBBBB", reader.parts_at + off)[8] if n else 0
    frames, index, sets = [], {}, {}
    for hi, ri, how in pl:
        hs, rs = hanims[hi], ranims[ri]
        if not rs:
            rs = ranims[0]
        pick = sample([t for _, t in hs], [t for _, t in rs], how == "twin")
        steps = []
        for (hf, ticks), k in zip(hs, pick):
            rf = rs[k][0]
            boxes = host_boxes(doc, hf) if hf < len(doc.frames) else []
            key = (rf, json.dumps(boxes))
            if key not in index:
                index[key] = len(frames)
                frames.append({"src": "rom", "frame": rf, "boxes": boxes})
            steps.append([index[key], ticks])
        if not steps:   # (a host animation without steps keeps one standing frame)
            steps = [[index.setdefault((ranims[0][0][0], "[]"), len(frames)), 1]]
            if steps[0][0] == len(frames):
                frames.append({"src": "rom", "frame": ranims[0][0][0], "boxes": []})
        sets[str(hi)] = steps
    params = {"rom": rom.code, "sources": {"rom": src}, "template": tpl, "sprites": [{
        "opd": "p_%s.opd" % SPRITE, "pages": "f_%s" % SPRITE, "col": "c_%s.col" % SPRITE,
        "to": "package:%s/" % dst.rsplit("/", 1)[0], "pack": "rows", "share": True, "pages_max": 64,
        "origin": "template",   # (Alucard's and Maria's frames have one of their own: (32, 31) and (16, 26))
        "palettes": [{"src": "rom", "index": pal}], "frames": frames,
        "anims": {"count": len(hanims), "set": sets, "head": "own", "tail": 0}}]}
    return params, files, pl, dst


def _effect_rows(reader, used, col):
    """{"n": HoD row}: the rows of the twin's palette file that hold the ROM sprite's other palettes (the effect
    colours HoD keeps in rows 8 up: PoR's 1 is Jonathan's row 10, Maria's 2 her row 32), matched by their colours."""
    from hodlib import romart
    rows = [[c[:3] for c in romart._template_row(col, k)] for k in range(64)]
    out = {}
    for n in sorted(used):
        try:
            pal = reader.palette(n)
        except romart.RomArtError:   # (a number past the ROM's list: drawn in the main colours)
            continue
        same, row = max((sum(a == b for a, b in zip(pal[2:], rows[k][2:])), -k) for k in range(8, 64))
        if same >= 12 and len(set(pal[2:])) > 2:
            out[str(n)] = -row
    return out


def builder_body(rom, char, read, folder, key, costumes=None, own=None, up=0):
    """The body part "from your own ROM" of Build a character (charbuild.py): (rom-sprite params, resources files,
    .opd name). It is the twin's HoD body with the ROM's poses: the twin's animations by their own numbers (its
    ticks, hurt and attack boxes), so the Builder treats it as the twin's body. Costume 1 is the ROM's palette, 2-8
    and the effect rows the twin's own (both draw with the same colour numbers); costumes: the character's own
    colours (hostparts.check_costumes). folder: the package folder it goes to ("data/opd/player/chost/"). key: what
    makes the file names its own (the game keeps pages and palettes by file stem, so two characters need two). own:
    the character's own animations, {name: (the mod's files/... path, bytes)} (moveart.spec_files), merged in after the
    body's; their contents are part of what names the files. up: hostparts.rise() of the character's frame and the twin."""
    from hodlib import romart
    host = CHARACTERS[char]["twin"]
    params, files, _pl, _dst = body_params(rom, char, host, read)
    sp = params["sprites"][0]
    reader = romart._DsSprite(romart._ds_source(params["sources"]["rom"], "src", 0x7FFFFFFF), rom.files)
    _doc, _csr, col = romart._template_files(params["template"], lambda p: read(p if p.startswith("dlc:") else
                                                                                "data/" + p))
    main = sp["palettes"][0]["index"]
    pals = {f["frame"]: set(reader.part_palettes(f["frame"])) - {main} for f in sp["frames"]}
    rows = _effect_rows(reader, set().union(*pals.values()), col)
    for f in sp["frames"]:
        mine = {str(n): rows[str(n)] for n in sorted(pals[f["frame"]]) if str(n) in rows}
        if mine:
            f["part_palettes"] = mine
    colours = costumes or {}
    sp["palettes"] = [dict({"src": "rom", "index": main} if k == 0 else {"template": k},
                           **({"set": colours[str(k)]} if colours.get(str(k)) else {})) for k in range(8)]
    sp["rest"] = "template"
    if up:
        sp["up"] = up
    what = [key, params]
    if own:
        sp["own"] = {n: path for n, (path, _b) in own.items()}
        what.append(sorted((n, hashlib.sha256(b).hexdigest()) for n, (_path, b) in own.items()))
    stem = "r" + hashlib.sha256(json.dumps(what, sort_keys=True).encode()).hexdigest()[:4]
    sp.update(opd="p_%s.opd" % stem, pages="f_%s" % stem, col="c_%s.col" % stem, to="package:" + folder)
    return params, files, sp["opd"]


def rom_source_entry(rom, files):
    """The .hodmod's "resources" block of a body made from this ROM (the source is named "rom")."""
    from hodlib import romart
    first = next(f for f in files if "path" in f["get"])
    name = romart.ROMS[rom.code]["name"]
    return {"sources": [{"id": "rom", "kind": "nds-rom", "label": name + " ROM",
                         "accept": [{"id": rom.code.lower(), "label": name, "game_code": rom.code,
                                     "files": {first["get"]["path"]: first["sha256"]}}]}],
            "files": files}


def open_rom(path, char):
    """The ROM at path, read for this character (RomCharError when it isn't the character's game)."""
    import ds_sprite_info as D
    _need(char in CHARACTERS, "no such character: %s (%s)" % (char, ", ".join(sorted(CHARACTERS))))
    rom_code(path)
    try:
        rom = D.Rom(path)
    except SystemExit as e:
        raise RomCharError(str(e)) from None
    _need(rom.code[:3] == CHARACTERS[char]["game"], "%s is in %s, and this ROM is %s (%s)" % (
        CHARACTERS[char]["name"], GAMES[CHARACTERS[char]["game"]], rom.code, ", ".join(characters_for(rom.code)) or
        "no character of it is known"))
    return rom


def manifest(rom, char, host, read, table=None, version=1):
    """(manifest, carried files, info) of the character's .hodmod: the host's test-character manifest (its def
    clone, weapon row, equipment bits, menu art and behaviour entry) with this character's names, and the body made
    from the ROM. Nothing of the game or the ROM is carried."""
    from charhost import make_test_character as MT
    from hodlib import romart
    c = CHARACTERS[char]
    params, files, pl, dst = body_params(rom, char, host, read, table)
    made = romart.run(romart.parse(params), rom.files, lambda p: read(p if p.startswith("dlc:") else "data/" + p))
    m, carried = MT.manifest(True, host, read)
    key = "%s:%s" % (char, host)
    mid = mod_id(char, host)
    uu = [str(uuid.uuid5(NAMESPACE, key + ":" + part)) for part in ("mod", "character", "package")]
    game = GAMES[c["game"]]
    m.update(uuid=uu[0], id=mid, version=version,
             title="%s from %s (%s host)" % (c["name"], game.replace("Castlevania: ", ""), MT.MODS[host]["title"]),
             summary="%s, drawn from your own %s ROM (every pose of the %s host's animations, its timing and hit "
                     "boxes kept), playing as the %s host on seat 13. Made by the Mod Loader's Character from a "
                     "ROM; nothing of the ROM is in this file." % (c["name"], game, MT.MODS[host]["title"],
                                                                     MT.MODS[host]["title"]))
    m["characters"][0].update(uuid=uu[1], name=c["name"])
    pkg = m["packages"][0]
    pkg.update(uuid=uu[2], title=c["name"])
    m["behaviour"]["characters"]["test13"]["character"] = uu[1]
    for ov in m.get("overlays", []):   # (the equipment bits name the character by its UUID)
        _swap_uuid(ov, MT.MODS[host]["uuids"][1], uu[1])
    cap = romart.ROMS[rom.code]["capability"]
    m["needs"] = sorted(set(m["needs"]) | {"resources", cap})
    m["resources"] = rom_source_entry(rom, files)
    # the run's body folder, taken whole (its pages and palette by their own names), and its .opd taken by name at the
    # host's placeholder (one run: the same kind and params): seat_names puts the folder at the seat's (chost13/) and
    # the .opd at the seat's body name (chost13/p_ch13.opd), the name the seat's clone loads (game check 2026-12-05:
    # a folder take alone left it as chost13/p_body.opd, and the body didn't draw)
    body_dir = dst.rsplit("/", 1)[0] + "/"
    pkg["make"][dst] = {"kind": "rom-sprite", "params": params, "take": "p_%s.opd" % SPRITE}
    pkg["make"][body_dir] = {"kind": "rom-sprite", "params": params, "take": body_dir}
    carried = {k: v for k, v in carried.items() if not k.startswith("files/packages/")}
    carried[MT.SCRIPT] = (b'-- %s: %s on the %s host (no moves of its own: the host plays as it is)\n'
                          b'hod.on("stage_start", function() hod.log("info", "%s on the %s host") end)\n' % (
                              mid.encode(), c["name"].encode(), host.encode(), mid.encode(), host.encode()))
    carried[MT.PORTRAIT] = portrait(c["name"])
    info = {"character": char, "host": host, "rom": rom.code, "frames": len(params["sprites"][0]["frames"]),
            "pages": sum(1 for n in made if n.lower().endswith(".csr")),
            "plan": {"twin": sum(1 for p in pl if p[2] == "twin"), "core": sum(1 for p in pl if p[2] == "core"),
                     "role": sum(1 for p in pl if p[2] not in ("twin", "core"))}}
    return m, carried, info


def _swap_uuid(obj, old, new):
    if isinstance(obj, dict):
        for k, v in obj.items():
            if v == old:
                obj[k] = new
            else:
                _swap_uuid(v, old, new)
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            if v == old:
                obj[i] = new
            else:
                _swap_uuid(v, old, new)


def portrait(name):
    """A plain placeholder portrait with the character's name (no ROM pixels: the mod carries none)."""
    import io
    from PIL import Image, ImageDraw
    im = Image.new("RGBA", (400, 600), (20, 30, 60, 255))
    d = ImageDraw.Draw(im)
    d.ellipse((140, 60, 260, 190), fill=(190, 190, 200, 255))
    d.rectangle((120, 190, 280, 470), fill=(150, 150, 165, 255))
    d.rectangle((130, 470, 190, 590), fill=(120, 120, 135, 255))
    d.rectangle((210, 470, 270, 590), fill=(120, 120, 135, 255))
    d.text((20, 20), name[:40], fill=(255, 220, 60, 255))
    b = io.BytesIO()
    im.save(b, "PNG")
    return b.getvalue()


def mod_id(char, host):
    return "romchar-%s-%s" % (char, host)


def build(rom_path, char, host=None, exe=None, read=None, version=1):
    """(.hodmod bytes, info) of a character from the ROM at rom_path on a host (default: its twin). version: the
    mod's (a build again is a higher version of the same mod, which the loader takes in the old one's place)."""
    import make_hodmods
    from hodlib import gamefiles, hodmod
    _need(char in CHARACTERS, "no such character: %s (%s)" % (char, ", ".join(sorted(CHARACTERS))))
    host = host or CHARACTERS[char]["twin"]
    _need(host in hosts(), "no such host: %s (%s)" % (host, ", ".join(hosts())))
    rom = open_rom(rom_path, char)
    try:
        if read is None:
            read, _stack = make_hodmods.glyph_reader(exe or gamefiles.EXE)
        m, carried, info = manifest(rom, char, host, read, version=version)
    except SystemExit as e:   # (the game's data not found)
        raise RomCharError(str(e)) from None
    return hodmod.build_patch(m, carried), info


# ------------------------------------------------------------------------------------------------ the frozen table

def freeze():
    """romchar_roles.json from the game's modules (the Character Viewer's state table and each module's motions)."""
    from hodlib import charviewer as cv
    from charhost import make_test_character as MT
    old = roles() if os.path.exists(ROLES_FILE) else {}
    out = {"schema": "hod-romchar-roles/1",
           "note": "host animation -> role (from the states that play it: tools/hodlib/charviewer_states.json and "
                   "each module's motion table, frozen by romchar.py --freeze); character -> role -> its ROM "
                   "animation (its twin host's roles, plus the DS engine's shared first 13); fallback: role -> the "
                   "role to try next. docs/research/ROM_CHARACTER.md 2.",
           "fallback": old.get("fallback") or {
               "attack_crouch": "attack_ground", "attack_air": "attack_ground", "jump_kick": "attack_air",
               "whip_hold": "attack_ground", "special": "attack_ground", "hurt_launch": "hurt", "death": "hurt",
               "double_jump": "jump", "landing": "stand", "stand_up": "crouch", "backdash": "stand",
               "turn": "stand", "walk": "stand", "crouch": "stand", "jump": "stand"},
           "core_hosts": [], "hosts": {}, "characters": {}}
    core = {"stand": 0, "walk": 1, "turn": 3, "crouch": 6, "stand_up": 7, "jump": 8, "double_jump": 10, "landing": 12}
    for host in sorted(MT.MODS):
        d, _ = cv.base_data(host)
        mot = {mm["id"]: mm["anim"] for mm in d["motions"]}
        lab = {}
        for s in d["states"]:
            r = norm_role(s["name"])
            for mo in s["motions"]:
                a = mot.get(mo)
                if r and a is not None and a < len(d["anims"]):
                    lab.setdefault(str(a), r)
        out["hosts"][host] = dict(sorted(lab.items(), key=lambda kv: int(kv[0])))
    out["core_hosts"] = sorted(h for h in DS_HOSTS if out["hosts"][h].get("0") == "stand" and
                               out["hosts"][h].get("6") == "crouch")
    for char, c in sorted(CHARACTERS.items()):
        shared = c["twin"] in out["core_hosts"]
        have = dict(core) if shared else {}
        for a, r in out["hosts"][c["twin"]].items():
            if int(a) >= CORE or not shared:
                have.setdefault(r, int(a))
        if c["twin"] not in out["core_hosts"]:
            have.setdefault("stand", 0)
        out["characters"][char] = dict(sorted(have.items()))
    with open(ROLES_FILE, "w", encoding="utf-8", newline="\n") as f:
        json.dump(out, f, indent=1)
        f.write("\n")
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("rom", nargs="?")
    ap.add_argument("character", nargs="?")
    ap.add_argument("--host", default=None)
    ap.add_argument("--out", default=None)
    ap.add_argument("--exe", default=None)
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--freeze", action="store_true")
    a = ap.parse_args(argv)
    if a.freeze:
        t = freeze()
        print("%s: %d hosts, %d characters" % (ROLES_FILE, len(t["hosts"]), len(t["characters"])))
        return 0
    if a.list or not (a.rom and a.character):
        for k, c in CHARACTERS.items():
            print("%-14s %-16s %s (host %s)" % (k, c["name"], GAMES[c["game"]], c["twin"]))
        print("hosts:", ", ".join(hosts()))
        return 0
    try:
        data, info = build(a.rom, a.character, a.host, a.exe)
    except RomCharError as e:
        raise SystemExit(str(e))
    out = a.out or os.path.join(REPO, "work", "romchar", "romchar-%s-%s.hodmod" % (a.character, info["host"]))
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    with open(out, "wb") as f:
        f.write(data)
    print("%s (%d bytes): %s" % (out, len(data), json.dumps(info)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
