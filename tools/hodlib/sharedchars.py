"""The characters of format 2 mods, made into what the Mod Loader's shared package holds (docs/research/
OPENHOD_100_CHAR_MODS.md section 5). One hodmod2.Character at a time, everything named by its UUID's tag.

Pure functions: no loader state, nothing installed. Numbers come in as plain arguments (shareditems.build makes them).

  check(c)                              what is wrong with the character whatever the player has (SharedCharError)
  parts(c, files, read, art)            what a cache can hold, since no number is in it: its body art, voice banks and menu
                                        art ({path in the package: bytes}) and the game files they were made from
  def_file(c, read, package, text_index, numbers, slots)  (path, bytes) of its .def: made at every start
  entry(c, owner, numbers)                             its "characters" entry of openhod_ids.json: made at every start

read("data/..." or "dlc:NN/data/..."): the game's own file or None (hodmod.Stack.original).
numbers: {item uuid: (kind, index, global id)} of the mods' items (shareditems.Built.numbers). The game's own items need
no entry: their Ref has the id.

Two characters with one tag would overwrite each other's files. That isn't seen here, one character at a time: the scan
refuses the second one's mod (charmodules.seatless_seats -> enable, the rule of tag_clashes), for both mod formats.

The folders a character names (an art recipe's outputs stand for a folder's files):
  body      one .opd with the pages (.csr) and palette (.col) it names. Left out: the host's body.
  voice     (false: no voice at all) .wav files named by line: "hurt" and "attack" (all the host's DAM / ATK lines), a line of its own ("atk2",
            "recover"), "select" (Character Select); the host's other lines stay. Or ready banks: one .xsb + .xwb for both
            languages, or two pairs, the Japanese one named VXJ_... or ..._ja. Left out: the host's voice.
  select_voice  the bank of a recipe (host-voice-lines) that has the cue VX_..._SELECT: in place of the voice's "select"
  menu_art  one .png portrait, or the four menu pictures chara_SEL, ui_chara, ui_face and g_face .dds. The portrait is
            cut by the character's menu_boxes.
  hud_icon  the head in the HUD, always defined by the mod: a .png, or a box of the portrait (the four pictures have it).
"""
import copy
import dataclasses
import functools
import hashlib
import re
import struct

from . import charmodules, hodmod2, itemslots

SEAT = 12                  # (the recipes' own form needs a seat: every name made for it is renamed to the tag)
NO_TEXT = 0xFFFFFFFF       # (Axe Armor's def: no text ids at all)
SLOT_AT = 0x30             # (slot n's default item: a u32 at 0x30 + 4n)
# The def's five stat bytes by name (docs/research/charhost/DEF_RECORD_FIELDS.md section 4).
STAT_FIELDS = {"hp": "hp", "mp": "mp", "str": "stat_0", "int": "stat_1", "con": "stat_2", "mnd": "stat_3", "lck": "stat_4"}
MENU_NAMES = ("chara_SEL", "ui_chara", "ui_face", "g_face")
MENU_LAYOUT = {"reference": "dlc:15", "slot": 9}   # (the character whose menu pictures a portrait's are laid out like: Simon)
HUD_LAYOUT = {"reference": "base", "slot": 2}   # (a head alone: the round frame of a base game character, so no DLC is needed)
SKILL_KINDS = hodmod2.SLOT_KINDS["skill"]        # (what a skill list may hold)
LINE_GROUPS = {"hurt": "DAM", "attack": "ATK"}   # (a name for all the host's lines of one sort)
_SEAT_CUE = re.compile(r"VXJ?_CH?1[2-5]([1-6]?)_(.+)\Z")                # (a bank made for a seat; [1-6]: the player's number)
_OWN_BANK = re.compile(r"VX_([A-Za-z0-9_]{1,36})\.xsb\Z")                  # (a bank named by its recipe; the engine takes 40)
_TAG_CUE = re.compile(r"VXJ?_(?:[A-Z0-9_]*?[A-Z])([1-6]?)_(.+)\Z")      # (any other bank in the game's form)


class SharedCharError(ValueError):
    pass


@dataclasses.dataclass(frozen=True)
class Bank:
    files: dict                # {path in the package: bytes}
    path: str                  # (of the English .xsb; the game finds the Japanese one by its name)
    cues: tuple                # (the English bank's cue names, the Japanese one's)


@dataclasses.dataclass(frozen=True)
class Parts:
    files: dict                # {path in the package: bytes}
    inputs: dict               # {game file read: its sha256, None when the game has none}
    select_voice: dict | None  # {"bank", "cue", "cue_ja"}: the voice on Character Select. "bank" is the path of the
    #                            .xsb in the package ("data/sound/VX_K....xsb"), not an id of a script block's
    #                            assets.sounds: the caller lists the bank there and puts that id in the block
    notes: tuple               # (messages for the mod's author)


# ------------------------------------------------------------------ the host
@functools.lru_cache(maxsize=None)
def _by_name(name):
    """A character host template, read and checked once (a few ms each, and 100 characters ask many times): never changed."""
    from . import behaviourmod
    return behaviourmod.host_template(name)


def template_name(host):
    """The character host template (a name of charmodules.TEMPLATES) of a Ref to one of the game's characters: found by
    its number, since game:character/axe-armor is the template "axearmor"."""
    for n in charmodules.TEMPLATES:
        if _by_name(n)["module"]["character_id"] == host.number:
            return n
    raise SharedCharError("%s can't be a host" % host)


def _template(c):
    return _by_name(template_name(c.host))


def _builder():
    from charhost import charbuild
    return charbuild


def host_name(c):
    return _builder().NAMES[template_name(c.host)]


def skill_limit(c):
    """How many skills the character can list: the room of its host's def record (0: no list at all)."""
    return _builder().record_room(_template(c))


def check(c):
    """Raises SharedCharError for a character no install can make."""
    room = skill_limit(c)
    if len(c.skill_list) > room:
        raise SharedCharError("%s: %s has %d %s, and a character made on %s has room for %s" % (
            c.id, "growth" if c.growth else "skill_list", len(c.skill_list), "items" if c.growth else "skills", host_name(c),
            room or "none"))
    if c.fixed_slots is not None and "permission_bits" not in _template(c)["def"]["fields"]:
        raise SharedCharError("%s: fixed_slots: a character made on %s has no such setting" % (c.id, host_name(c)))


def _mute(c):
    from . import hostparts
    return hostparts.cue_prefix(_template(c)) == (None, None, None)


# ------------------------------------------------------------------ the parts that hold no number
class _Reader:
    """read, noting each file's sha256. under(): the converters' form, paths under data/ or dlc:NN/data/..."""

    def __init__(self, read):
        self.read, self.inputs = read, {}

    def __call__(self, path):
        b = self.read(path)
        self.inputs[path.lower()] = None if b is None else hashlib.sha256(b).hexdigest()
        return b

    def under(self, rel):
        return self(rel if rel.lower().startswith("dlc:") else "data/" + rel)

    def needed(self, rel):
        b = self.under(rel)
        if b is None:
            raise SharedCharError("the game's %s is missing" % rel)
        return b


def _folder(c, key, files, art):
    """{file name: bytes} of the folder or art recipe the character's `key` names."""
    a = getattr(c, key)
    if a.source == "art":
        if a.art not in (art or {}):
            raise SharedCharError("%s: %s: the art recipe %s has made nothing" % (c.id, key, a.art))
        got = [(n.rpartition("/")[2], b) for n, b in art[a.art].items()]
    else:
        got = [(n[len(a.path):], b) for n, b in files.items() if n.startswith(a.path) and "/" not in n[len(a.path):]]
    out = {}
    for n, b in sorted(got):
        if n.lower() in {x.lower() for x in out}:
            raise SharedCharError("%s: %s has two files named %s" % (c.id, key, n))
        out[n] = b
    return out


def _with(files, *ends):
    return [n for n in files if n.lower().endswith(ends)]


def _spec(c, short_art=False):
    """The part of a seatless package's spec that modpackage's renaming steps read."""
    n = charmodules.names(c.uuid, template_name(c.host), short_art)
    return {"id": c.id, "seat": SEAT, "seatless": {"uuid": c.uuid, "tag": n["tag"], "template": template_name(c.host), "names": n}}


def parts(c, files, read, art=None, short_art=False):
    """The Parts of a character. files: the mod's files {"files/...": bytes}; art: {art recipe id: {name: bytes}}, what
    the mod's recipes made (only those its body, voice and menu_art name are read); short_art: charmodules.names."""
    from . import hostparts, modpackage, nathan_menu_art, resrecipes
    check(c)
    rd, notes = _Reader(read), []
    try:
        out = _body(c, files, art, rd, notes)
        voice, select = _voice(c, files, art, rd, notes)
        out.update(voice)
        out.update(_menu_art(c, files, art, rd, notes, short_art))
    except (hostparts.HostPartsError, modpackage.ModPackageError, resrecipes.RecipeError,
            nathan_menu_art.NathanMenuArtError, _builder().BuildError) as e:
        raise SharedCharError("%s: %s" % (c.id, e)) from None
    return Parts(out, rd.inputs, select, tuple(notes))


def _body(c, files, art, rd, notes):
    from . import hostparts, modpackage
    if c.body is None:
        opd = hostparts.body_path(template_name(c.host)).rpartition("/")[2]
        got = hostparts.body_files(template_name(c.host), rd.under)
    else:
        mine = _folder(c, "body", files, art)
        opds = _with(mine, ".opd")
        if len(opds) != 1:
            raise SharedCharError("%s: body needs one .opd file (%d here)" % (c.id, len(opds)))
        opd = opds[0]
        got = {opd: mine[opd]}
        by = {n.lower(): n for n in mine}
        pages, palettes = hostparts.opd_names(mine[opd])
        for n in palettes + pages:
            f = n if n.lower().endswith((".col", ".csr")) else n + ".csr"
            if f.lower() not in by:
                raise SharedCharError("%s: body: %s names %s, which isn't in the folder" % (c.id, opd, f))
            got[f] = mine[by[f.lower()]]
        left = sorted(n for n in mine if n.lower() not in {x.lower() for x in got})
        if left:
            notes.append("%s: body: %s names none of these, so they are left out: %s" % (c.id, opd, ", ".join(left)))
    spec = _spec(c)
    names = spec["seatless"]["names"]
    return modpackage.seatless_body({names["body"] if n == opd else names["body_folder"] + n: b for n, b in got.items()},
                                    spec)


def _voice(c, files, art, rd, notes):
    """({path: bytes}, select_voice)."""
    from charhost import charvoice
    from . import hostparts, modpackage
    spec, mute = _spec(c), _mute(c)
    names = spec["seatless"]["names"]
    mine = _folder(c, "voice", files, art) if c.voice is not None else {}
    wavs, banks = _with(mine, ".wav"), _with(mine, ".xsb", ".xwb")
    if c.select_voice is not None:
        wavs = [n for n in wavs if n.lower() != "select.wav"]
    if c.voice is not None and bool(wavs) == bool(banks) and (wavs or c.select_voice is None or not mine):
        raise SharedCharError("%s: voice needs .wav files named by their line, or ready .xsb and .xwb banks (not both)" % c.id)
    out, select, recordings, lines = {}, None, {}, {}
    for n in wavs:
        line = n[:-4].lower()
        if not hostparts.OWN_RE.match(line):
            raise SharedCharError("%s: voice: %s is not a voice line's name (letters, digits and _)" % (c.id, n))
        recordings[line] = mine[n]
    if mute and (banks or set(recordings) - {"select"}):
        raise SharedCharError("%s: a character made on %s plays no voices (only select.wav, for Character Select)" % (
            c.id, host_name(c)))
    if set(recordings) - {"select"}:
        asked = charvoice.frame_lines(template_name(c.host), rd)
        for line in sorted(set(recordings) - {"select"}, key=lambda x: x not in LINE_GROUPS):   # (a line by its own
            hit = _lines(line, asked)                                                           #  name over a group)
            if not hit:
                raise SharedCharError("%s: voice: %s.wav: a character made on %s has no such line (it has %s)" % (
                    c.id, line, host_name(c), ", ".join(_line_names(asked))))
            lines.update({x: {"own": line} for x in hit})
    if banks:
        out = _ready_banks(c, mine, rd, names)
    elif not mute and not c.no_voice:
        used = hostparts.own_names(lines)
        made = hostparts.voice_banks(dict({"from": template_name(c.host), "host": template_name(c.host), "seat": SEAT},
                                          **({"lines": lines} if lines else {})), rd.under,
                                     {n + ".wav": recordings[n] for n in used})
        out = {(names["bank_ja"] if n.startswith("VXJ") else names["bank_en"]) + n[-4:]: b for n, b in made.items()}
        unused = sorted(set(recordings) - set(used) - {"select"})
        if unused:
            notes.append("%s: voice: every line has a recording of its own, so these are not heard: %s" % (
                c.id, ", ".join(unused)))
    out = modpackage.seatless_voice(out, spec)
    if c.select_voice is not None:
        b = sound_bank((art or {}).get(c.select_voice.art) or {}, "%s: select_voice: the art recipe %s" % (c.id, c.select_voice.art))
        out.update(b.files)
        stem = b.path.rpartition("/")[2].rpartition(".")[0]   # (VX_<x>: its own VX_<x>_SELECT, before a line VX_<x>_A_SELECT)
        en, ja = ([n for n in cues if n == own] or [n for n in cues if n.endswith("_SELECT")]
                  for cues, own in zip(b.cues, (stem + "_SELECT", "VXJ_" + stem[3:] + "_SELECT")))
        if c.select_cue:   # (a line by the name the bank gives it, in the bank of either language)
            en, ja = [c.select_cue["cue"]], [c.select_cue["cue_ja"]] if "cue_ja" in c.select_cue else []
            lost = next((n for n, cues in zip(en + ja, b.cues) if n not in cues), None)
            if lost:
                raise SharedCharError("%s: select_voice: the bank of the art recipe %s has no cue %s (it has %s)" % (
                    c.id, c.select_voice.art, lost, ", ".join(b.cues[0]) or "none"))
        if len(en) != 1 or len(ja) > 1:
            raise SharedCharError("%s: select_voice: the bank of the art recipe %s needs one cue named SELECT (it has %s)" % (
                c.id, c.select_voice.art, ", ".join(b.cues[0]) or "none"))
        select = dict({"bank": b.path, "cue": en[0]}, **({"cue_ja": ja[0]} if ja else {}))
    elif "select" in recordings:   # (a small bank of its own: the menus don't load the character's)
        p = {"name": charvoice.bank(c.uuid), "cues": {"SELECT": {"own": "select"}}}
        out.update({hostparts.SOUND + n: b for n, b in hostparts.voice_lines_bank(
            p, rd.under, {"select.wav": recordings["select"]}).items()})
        select = {"bank": hostparts.SOUND + "VX_%s.xsb" % p["name"], "cue": "VX_%s_SELECT" % p["name"],
                  "cue_ja": "VXJ_%s_SELECT" % p["name"]}
    elif banks:
        from . import xact
        cues = [{x.name for x in xact.read_soundbank(out[names[k] + ".xsb"], check_crc=False).cues} for k in ("bank_en", "bank_ja")]
        tag = names["tag"]
        if "VX_C%s_SELECT" % tag in cues[0]:
            select = {"bank": names["bank_en"] + ".xsb", "cue": "VX_C%s_SELECT" % tag}
            if "VXJ_C%s_SELECT" % tag in cues[1]:
                select["cue_ja"] = "VXJ_C%s_SELECT" % tag
    return out, select


def sound_bank(made, what):
    """The Bank of an art recipe's outputs {name: bytes}: VX_<name>.xsb and .xwb, and VXJ_<name>.xsb and .xwb when it has Japanese
    voices. Its files keep their names: the cues carry them, and the game looks for the Japanese bank by the name."""
    from . import hostparts, xact
    by = {n.rpartition("/")[2]: b for n, b in made.items()}
    heads = [m for m in map(_OWN_BANK.match, by) if m]
    if len(heads) != 1:
        raise SharedCharError("%s must make one sound bank, VX_<name>.xsb with a name of letters, digits and _ (it makes %s)" % (
            what, ", ".join(sorted(by)) or "nothing"))
    out, cues = {}, []
    for stem in ("VX_" + heads[0].group(1), "VXJ_" + heads[0].group(1)):
        pair = [stem + ".xsb", stem + ".xwb"]
        have = [n for n in pair if n in by]
        if len(have) == 1:
            raise SharedCharError("%s makes %s alone: a bank is an .xsb and an .xwb" % (what, have[0]))
        if have:
            try:
                cues.append(tuple(x.name for x in xact.read_soundbank(by[pair[0]], check_crc=False).cues))
            except (ValueError, struct.error, LookupError) as e:
                raise SharedCharError("%s: %s can't be read: %s" % (what, pair[0], e)) from None
            out.update({hostparts.SOUND + n: by[n] for n in pair})
        else:
            cues.append(())
    return Bank(out, hostparts.SOUND + "VX_%s.xsb" % heads[0].group(1), tuple(cues))


def _lines(name, asked):
    """The host's lines (of `asked`) that a file or cue name stands for."""
    g = LINE_GROUPS.get(name.lower())
    return [x for x in asked if re.fullmatch(g + r"\d*", x)] if g else [x for x in asked if x == name.upper()]


def _line_names(asked):
    return [n for n, g in LINE_GROUPS.items() if _lines(n, asked)] + [x.lower() for x in asked]


def _ready_banks(c, mine, rd, names):
    """A mod's own banks at the character's bank names, their cues in the seat form modpackage.seatless_voice renames."""
    from charhost import charvoice
    from . import hostparts, xact
    by = {n.lower(): n for n in mine}
    pairs = sorted({n[:-4] for n in by if n.endswith((".xsb", ".xwb"))})
    for s in pairs:
        for e in (".xsb", ".xwb"):
            if s + e not in by:
                raise SharedCharError("%s: voice: %s%s is missing (a bank is an .xsb and an .xwb)" % (c.id, s, e))
    ja = [s for s in pairs if s.startswith("vxj_") or s.endswith("_ja")]
    en = [s for s in pairs if s not in ja]
    if len(en) != 1 or len(ja) > 1:
        raise SharedCharError("%s: voice takes one bank, or an English and a Japanese one (VXJ_... or ..._ja)" % c.id)
    asked, out = None, {}
    for lang, stem in (("en", en[0]), ("ja", (ja or en)[0])):
        try:
            sb = xact.read_soundbank(mine[by[stem + ".xsb"]], check_crc=False)
        except (ValueError, struct.error, LookupError) as e:
            raise SharedCharError("%s: voice: %s.xsb can't be read: %s" % (c.id, stem, e)) from None
        if len(sb.wavebank_names) != 1:
            raise SharedCharError("%s: voice: %s.xsb plays from %d wave banks (one expected)" % (
                c.id, stem, len(sb.wavebank_names)))
        head, cues = "VXJ_" if lang == "ja" else "VX_", []
        # (a bank that host-voice-bank made has cues of a seat: the others keep their names, as Simon's own VX_CIM_ATK, which
        #  his code asks for by that name)
        forms = (_SEAT_CUE,) if any(_SEAT_CUE.match(x.name) for x in sb.cues) else (_TAG_CUE,)
        for cue in sb.cues:
            m = next((g for g in (f.match(cue.name) for f in forms) if g), None)
            if m:
                cue.name = "%sC%d%s_%s" % (head, SEAT, m.group(1), m.group(2))
                cues.append(cue)
                continue
            if cue.name.lower() == "select":   # (Character Select's: no stage asks for it with a player's number)
                want = [("%sC%d_SELECT" % (head, SEAT), None)]
            else:   # (a cue named by its line: the 7 cues a stage and the menus ask for)
                if asked is None:
                    asked = charvoice.frame_lines(template_name(c.host), rd)
                want = [x for line in _lines(cue.name, asked)
                        for x in hostparts.frame_cues(_template(c), SEAT, lang == "ja", line)]
            if not want:   # (not a voice line of the host: a script's own cue, kept)
                cues.append(cue)
            for name, category in want:
                new = copy.copy(cue)
                new.name = name
                if cue.sound is not None and category is not None:
                    sound = copy.copy(sb.sounds[cue.sound])
                    sound.category = category
                    sb.sounds.append(sound)
                    new.sound = len(sb.sounds) - 1
                cues.append(new)
        twice = {x.name for x in cues if [y.name for y in cues].count(x.name) > 1}
        if twice:
            raise SharedCharError("%s: voice: %s.xsb has two cues for %s" % (c.id, stem, min(twice)))
        sb.cues = [x for x in cues if x.simple] + [x for x in cues if not x.simple]
        if c.voice.source != "art":   # (a finished bank of the mod's: SOUND_DISTANCE_DESIGN.md; a recipe did it already)
            hostparts._place_lines(sb)
        xact.forget_hash(sb)
        k = names["bank_ja" if lang == "ja" else "bank_en"]
        out[k + ".xsb"], out[k + ".xwb"] = xact.write_soundbank(sb), mine[by[stem + ".xwb"]]
    return out


def _png_size(b, what):
    if b[:8] != b"\x89PNG\r\n\x1a\n" or len(b) < 24:
        raise SharedCharError("%s is not a .png picture" % what)
    w, h = struct.unpack_from(">II", b, 16)
    if not w or not h:
        raise SharedCharError("%s is an empty picture" % what)
    return w, h


def _around(box, size):
    """The face panel's box when the mod gives none: twice as wide as the HUD's box, in the panel's shape (4:3), around the
    same middle, moved and made smaller to lie in the portrait."""
    w, h = size
    wide = min(2 * (box[2] - box[0]) * w, w, h * 4 / 3)
    bw, bh = wide / w, wide * 3 / 4 / h
    x, y = (min(max((box[i] + box[i + 2] - s) / 2, 0), 1 - s) for i, s in ((0, bw), (1, bh)))
    return (x, y, min(x + bw, 1), min(y + bh, 1))


def menu_layout(ref):
    """Where the menu pictures of one of the game's characters are, as character-menu-art's "reference" and "slot": the
    game numbers them by its character ids, from 0."""
    t = _by_name(template_name(ref))["module"]
    return {"reference": "dlc:%02d" % t["package"] if t["package"] else "base", "slot": t["character_id"] - 1}


def _menu_art(c, files, art, rd, notes, short_art):
    from . import modpackage, resrecipes
    icon = c.hud_icon
    own = {resrecipes.HUD_ART: files[icon]} if isinstance(icon, str) else {}

    def made(pictures, crops=None):
        layout = (menu_layout(c.menu_like) if c.menu_like else MENU_LAYOUT) if crops else HUD_LAYOUT
        got = resrecipes.run("character-menu-art", dict(layout, files={n: "files/" + n for n in pictures}, seat=SEAT,
                                                        **({} if crops is None else {"crops": crops})), None,
                            lambda rel: rd.under(rel) if rel.lower().startswith("dlc:") else rd.needed(rel), pictures)   # (a layout's DLC may be missing)
        return modpackage.seatless_art({"data/menu/" + n.rpartition("/")[2]: b for n, b in got.items()}, _spec(c, short_art))
    if own:
        _png_size(files[icon], "%s: hud_icon: %s" % (c.id, icon))
    if c.menu_art is None:
        if not own:
            raise SharedCharError("%s: hud_icon is missing. Write %s" % (c.id, hodmod2.HUD_ICON_HOW))
        notes.append("%s: no menu_art, so Character Select and the menus show no picture of it" % c.id)
        return made(own)
    mine = _folder(c, "menu_art", files, art)
    png, pics = _with(mine, ".png"), {n.lower(): n for n in _with(mine, ".dds")}
    if own and c.menu_art.source != "art" and len(png) > 1:   # (the HUD's head may lie beside the portrait)
        png = [n for n in png if c.menu_art.path + n != icon]
    if len(png) == 1 and not pics:
        if icon is None:
            raise SharedCharError("%s: hud_icon is missing. Write %s" % (c.id, hodmod2.HUD_ICON_HOW))
        size = _png_size(mine[png[0]], "%s: menu_art: %s" % (c.id, png[0]))
        whole = (0, 0, 1, 1)
        crops = {"select": whole, "panel": whole if own else _around(icon, size), **c.menu_boxes, **({} if own else {"face": icon})}
        return made(dict(own, **{resrecipes.MENU_ART: mine[png[0]]}), crops)
    want = {(n + ".dds").lower(): n + ".dds" for n in MENU_NAMES}
    if png or set(pics) != set(want):
        raise SharedCharError("%s: menu_art needs one .png portrait, or exactly %s" % (
            c.id, ", ".join(want[n] for n in want)))
    if isinstance(icon, tuple):
        raise SharedCharError("%s: hud_icon is a part of the portrait, and menu_art has the four finished pictures and no portrait: "
                              "leave hud_icon out (g_face.dds is the head in the HUD)" % c.id)
    for k in ("menu_boxes", "menu_like"):
        if getattr(c, k):
            notes.append("%s: %s is not used: menu_art has the four finished pictures" % (c.id, k))
    bad = [n for n in pics.values() if mine[n][:4] != b"DDS "]
    if bad:
        raise SharedCharError("%s: menu_art: %s is not a .dds picture" % (c.id, bad[0]))
    return {**{charmodules.names(c.uuid, short_art=short_art)["menu_art"] + want[low]: mine[n] for low, n in pics.items()},
            **(made(own) if own else {})}   # (a hud_icon beside them: in place of their g_face)


def check_menu_art(c, files, read):
    """Raise SharedCharError when the menus' pictures can't be made from the mod's own (parts() makes them the same way)."""
    from . import modpackage, nathan_menu_art, resrecipes
    try:
        _menu_art(c, files, {}, _Reader(read), [], True)
    except (modpackage.ModPackageError, resrecipes.RecipeError, nathan_menu_art.NathanMenuArtError, _builder().BuildError) as e:
        raise SharedCharError("%s: %s" % (c.id, e)) from None


# ------------------------------------------------------------------ what has a number in it
def _number(c, ref, numbers, where):
    """(kind, index, global id) of an item a character names."""
    if ref.source == "game":
        return itemslots.index_of_id(ref.number) + (ref.number,)
    if ref.uuid not in (numbers or {}):
        raise SharedCharError("%s: %s: %s is from a mod that isn't on" % (c.id, where, ref))
    return tuple(numbers[ref.uuid])


def _start(c, slot, numbers, slots):
    """The global id of slot's start item. hodmod2 checks this mod's and the game's items against the slot; another mod's
    has no kind until its number is known."""
    ref = c.start[slot]
    kind, _index, n = _number(c, ref, numbers, "start." + slot)
    if ref.source == "mod":
        own = (slots or {}).get(ref.uuid)
        if own and slot not in hodmod2.DECLARED_SLOT[own]:
            raise SharedCharError("%s: start.%s: %s goes in %s (its \"slot\" is %s)" % (
                c.id, slot, ref, " or ".join(hodmod2.DECLARED_SLOT[own]), own))
        if not own and kind not in hodmod2.SLOT_KINDS[slot]:
            raise SharedCharError("%s: start.%s: %s is a %s, and this slot takes %s" % (
                c.id, slot, ref, kind, " or ".join(hodmod2.SLOT_KINDS[slot])))
    return n


def _skills(c, numbers):
    """[(kind, index, global id)] of the skill list, or of the growth list."""
    out, kinds = [], {None: SKILL_KINDS, "mastery": hodmod2.GROWTH_KINDS}.get(c.growth)
    for i, ref in enumerate(c.skill_list):
        where = "%s[%d]" % ("growth.items" if c.growth else "skill_list", i)
        got = _number(c, ref, numbers, where)
        if kinds and got[0] not in kinds:   # (another mod's item: its kind is known only now)
            raise SharedCharError("%s: %s: %s is a %s, and %s takes %s" % (
                c.id, where, ref, got[0], "growth by mastery" if c.growth else "a skill list", " or ".join(kinds)))
        out.append(got)
    return out


def def_file(c, read, package, text_index, numbers, slots=None):
    """(path in the package, bytes) of the character's .def. package: the shared package's number. text_index: the k of
    its strings in the package's bank (group 6 the full name, 7 the biography, 8 the short name). slots: {item uuid: its
    "slot"} of the mods' items that declare one: it decides where another mod's item may go, as hodmod2 does within a mod."""
    from . import modpackage, recipes
    check(c)
    f = _template(c)["def"]["fields"]
    num = _builder()._num
    fields = {STAT_FIELDS[k]: v for k, v in c.stats.items()}
    if c.fixed_slots is not None or c.equips is not None and c.equips.rows:
        fields["permission_bits"] = num(f["permission_bits"]["stock"]) if c.fixed_slots is None else \
            sum(1 << n for n, s in enumerate(hodmod2.SLOTS) if s not in c.fixed_slots)
        for s in c.equips.rows if c.equips else ():
            fields["permission_bits"] |= 1 << hodmod2.SLOTS.index(s)
    if c.skill_list or c.growth and "collection_mode" in f:
        got = _skills(c, numbers)
        cb = _builder()
        # (any index and extension ids grow on OpenHoD, in both modes: DEF_RECORD_FIELDS.md section 3)
        fields["collection_mode"] = cb.GROWTH[c.growth or (
            "mastery" if all(k in cb.GROWTH_KINDS for k, _i, _n in got) else "owned")]
        fields["collection_count"] = len(got)
        fields.update({"collection_%d" % i: n for i, (_k, _i, n) in enumerate(got)})
    params = {"from": {"host": template_name(c.host)}, "seat": SEAT, "fields": fields,
              "set": [[SLOT_AT + 4 * hodmod2.SLOTS.index(s), "u32", _start(c, s, numbers, slots)] for s in c.start]
              + [[SLOT_AT + 4 * hodmod2.SLOTS.index(s), "u32", 0] for s in c.empty]}
    if num(f["name_text"]["stock"]) != NO_TEXT:
        fields.update({k: v | text_index for k, v in _builder().NAME_TEXT.items()})
        params["text_ids"] = _builder().TEXT_IDS
    try:
        # (the seat's names to the tag's, as the Mod Loader does for a format 1 character's package)
        spec = modpackage.seatless({"id": c.id, "seat": SEAT, "own": [], "add": {}, "make": {
            "data/player/player_test%d.def" % SEAT: {"kind": "def-clone", "params": recipes.parse("def-clone", params)}}},
            c.uuid, template_name(c.host))
        (path, r), = spec["make"].items()
        for src, sha in recipes.sources("def-clone", r["params"]):
            b = read(src)
            if b is not None and hashlib.sha256(b).hexdigest() != sha:
                raise SharedCharError("%s: your %s is another version than the one these tools know" % (c.id, src))
        return path, recipes.run("def-clone", r["params"], read, pkg=package)
    except (recipes.RecipeError, modpackage.ModPackageError) as e:
        raise SharedCharError("%s: %s" % (c.id, e)) from None


def entry(c, owner, numbers=None, glyphs=(), title=""):
    """The character's entry in openhod_ids.json's "characters". owner: its mod's uuid. title: its mod's, which online a player
    without the mod is told (the package's own title says nothing about it). glyphs: the uuids of the mods' weapons
    that are glyphs in Shanoa's hands (mod2check.is_glyph): as "weapon_index", which her states take for her rapier's, such a
    weapon would thrust and cast nothing."""
    eq = c.equips or hodmod2.Equips(like=c.host)
    out = {"def": charmodules.names(c.uuid, template_name(c.host))["def"], "uuid": c.uuid, "name": c.name.get("en"),
           "hidden": c.hidden, "owner": owner,
           "equips": dict({"like": eq.like.uuid} if eq.like else {},
                          items=sorted({r.uuid for r in (*eq.items, *c.start.values(), *c.skill_list)}),
                          kinds=list(eq.kinds)),
           "weapon_sprites": {"like": c.host.uuid}, "module": charmodules.module_decl(template_name(c.host)),
           "tag": charmodules.tag(c.uuid)}
    if title:
        out["mod_title"] = title
    hand = c.start.get("main_hand")
    if hand is not None and hand.source != "game" and not (template_name(c.host) == "shanoa" and hand.uuid in glyphs) and any(
            p.get("kind") == "imm16" and p.get("value") == "package_weapon_index" for p in _template(c)["patches"]):
        out["host_values"] = charmodules.host_values_decl(
            {"weapon_index": _number(c, hand, numbers, "start.main_hand")[1]})
    return out
