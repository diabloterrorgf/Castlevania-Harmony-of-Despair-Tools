"""The one package that holds every format 2 mod that is on (docs/research/OPENHOD_100_CHAR_MODS.md section 12): its files
made, kept between starts and put in the content folder.

What a mod gives is in two halves:
  a part      everything with no number in it: its characters' art, voices and menu pictures, its items' art and icons. Made
              once and kept in the part cache (Cache) until the mod, a game file it was made from or the tools change.
  the rest    tables, text banks, .def files, openhod_ids.json, openhod_items.json and the icon pages, where this start's
              numbers are. Made for every sync, in memory (compose).

  plan(wants, taken, read, package, cache, ...)   a Plan: every file the package should have, with size and sha256
  in_place(folder, plan)                          whether an installed package is exactly that
  install(plan, ...)                              puts it in the content folder, taking over the files that stay the same

Nothing here knows the Mod Loader: it gives the mods, the numbers that are taken and the folders.
A mod that can't be made is left out whole and said in Plan.failed: {mod uuid: why}.
"""
import dataclasses
import concurrent.futures
import functools
import hashlib
import json
import os
import re
import shutil
import struct
import tempfile
import time
import uuid

from . import (charmodules, chapterpack, identity, itemslots, mod2check, mod2enemies, modpackage, sharedchars, sharedicons,
               shareditems, toolcaps, version)
from . import saveio
from . import looks as looks_   # (a Cache method and a Want's field are called looks)

PART_VERSION = 2             # (part of every cache key: raise it when the files made here from the same mod change)
MAX_PACKAGE = chapterpack.NAMED_PACKAGES   # (its items' and characters' text ids; a game with "wide-text-banks" takes 99)
TITLE = "Mods"
UUID = str(uuid.uuid5(identity.NS_HOD, "shared-package"))
ITEMS_FILE = "openhod_items.json"
LOOKS_FILE = "openhod_looks.json"
WEAPON_ART = "data/opd/weapon/"
WEAPON_SPRITES = shareditems.WEAPON_ART[0]   # (a weapon row's sprite ids: 4 bytes for each character 1-16)
OTHER_ART = "data/opd/skill/oh/"
MAX_WEAPON_OPDS = sharedicons.MAX_WEAPON_FILES
FILES_AT_ONCE = 8            # (install: files put in the package at the same time)
KEEP_DAYS = 30               # (a cached part not used for this long is removed)
SEATED_KINDS = ("host-voice-bank", "character-menu-art", "nathan-menu-art")   # (recipes whose own form needs a seat: an
#                              author can't name one, and every name made for it is renamed to the character's tag)
MENU_SEAT_RE = re.compile(r"(chara_SEL|ui_chara|ui_face|g_face)(\d\d)(\.dds)", re.I)   # (a menu recipe's picture, by seat)
# (the code a part is made by, beside resrecipes.CODE_FILES: a change to any of it makes every part again)
PART_CODE = ("sharedpack.py", "sharedchars.py", "sharedicons.py", "modpackage.py", "charmodules.py", "sprites.py", "looks.py",
             "mod2enemies.py",
             "../charhost/charbuild.py", "../charhost/charvoice.py", "../charhost/template.py")
PART_CODE += ("sloticons.py", "opd.py")
PNG = b"\x89PNG\r\n\x1a\n"

from . import hodmod2, sloticons  # noqa: E402


class PackError(ValueError):
    pass


@dataclasses.dataclass(frozen=True)
class Want:
    """A mod that goes in. resources: its resources.Resources, or None; state: what the player's own files for it are
    (Resources.values); short_art: the build finds menu pictures by their short names (charmodules.ART_NAMES); looks: it shows
    looks (mod2check.LOOKS); records: ((enemy UUID, record name), ...) of the mods' enemies its drops name, in the installed levels; apart: UUIDs of
    format 1 characters whose files begin as an item's could (apart)."""
    mod: object              # (hodmod2.Mod)
    files: dict              # ({"files/...": bytes})
    sha256: str              # (of the .hodmod)
    resources: object = None
    state: tuple = ()
    short_art: bool = False
    looks: bool = False
    records: tuple = ()
    apart: tuple = ()


def apart(mods, characters):
    """The characters (UUIDs, of format 1 mods) whose tag one of these mods' items could have: they decide item tags, so the
    package is made again when they come or go (signature)."""
    if not characters:
        return ()
    have = {h[i:i + 8] for m in mods for h in [identity.compact(x.uuid).lower() for x in m.items] for i in range(0, 32, 8)}
    return tuple(sorted({u for u in characters if identity.compact(u).lower()[:8] in have}))


def needs_package(mod):
    """Whether a mod has anything that lies in the package (a mod with only text or scripts has not)."""
    return bool(mod.items or mod.characters or mod.character_changes or mod.chests or mod.drops or mod.sounds or mod.sprites or mod.looks or
                mod.enemies or mod.shots)   # (enemies: their kit is made beside the package its shots are in)


def signature(wants):
    """A quick look at which mods are to be in, in which order and version: what a page compares with mod.json's "want"
    to see that a sync is due. (Whether the files are right is in_place's answer.)"""
    return _sha(json.dumps([[w.mod.uuid, w.sha256, list(w.state), w.short_art] + ([True] if w.looks and w.mod.looks else []) +
                             ([w.records] if w.records else []) + ([{"apart": w.apart}] if w.apart else [])
                            for w in wants]).encode())


def others(wants, slots):
    """{item uuid: (kind, index, id, its "slot" or None)} of the format 1 mods' items that characters of these mods start with
    or learn. slots: the start's itemslots.Slots, or None. Those items are numbered outside of the package, and the package
    holds their numbers: it is made again when one changes (mod.json's "others", other_ids)."""
    mine, out = {i.uuid for w in wants for i in w.mod.items}, {}
    for w in wants if slots is not None else ():
        for c in w.mod.characters:
            for r in list(c.start.values()) + list(c.skill_list):
                if r.source == "mod" and r.uuid not in mine and r.uuid in slots.at:
                    n = slots.info(r.uuid)
                    out[r.uuid] = (n["kind"], n["index"], n["id"], (slots.items.get(r.uuid) or {}).get("slot"))
    return out


def other_ids(more):
    """others() as mod.json keeps it: {item uuid: its number}."""
    return {u: n[2] for u, n in sorted(more.items())}


def _sha(b):
    return hashlib.sha256(b).hexdigest()


# ------------------------------------------------------------------ the half with no number in it
class _Reads:
    """read (the game's own files), with the sha256 of each file asked for once a sync."""

    def __init__(self, read):
        self.read, self._sha = read, {}

    def sha(self, path):
        if path not in self._sha:
            b = self.read(path)
            self._sha[path] = None if b is None else _sha(b)
        return self._sha[path]


@dataclasses.dataclass(frozen=True)
class Part:
    """files: {path in the package: (size, sha256)}; looks: its openhod_looks.json entries (looks_part); icons: {item uuid: 512-byte cell}; art: {item uuid: [its .opd files
    under data/opd/weapon/]}; select: {character uuid: {"bank", "cue", "cue_ja"}}, the voices on Character Select; sounds:
    {sound id of the mod: its bank's path}."""
    folder: str
    files: dict
    icons: dict
    art: dict
    select: dict
    sounds: dict
    notes: tuple
    looks: tuple = ()

    def path(self, rel):
        return os.path.join(self.folder, "f", *rel.split("/"))


@functools.lru_cache(maxsize=64)
def _template_sha(name):
    from . import behaviourmod
    return _sha(json.dumps(behaviourmod.host_template(name), sort_keys=True, default=str).encode())


@functools.lru_cache(maxsize=None)
def code_key():
    """What the tools are: their version and, where the sources are (not in the compiled program), the files' contents."""
    h = hashlib.sha256(str(version.VERSION).encode())
    for name in PART_CODE:
        try:
            with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), *name.split("/")), "rb") as f:
                h.update(name.encode() + b"\0" + f.read())
        except OSError:
            h.update(name.encode() + b"\0none")
    return h.hexdigest()


def part_key(w, tags):
    from . import resrecipes
    hosts = sorted({mod2check.template_of(c.host) for c in w.mod.characters})
    return _sha(json.dumps([PART_VERSION, code_key(), resrecipes.code_hash(), w.mod.uuid, w.sha256, list(w.state),
                            w.short_art, [[h, _template_sha(h)] for h in hosts],
                            [tags[i.uuid] for i in w.mod.items + w.mod.sprites]]).encode())[:32]


def make_part(w, tags, read):
    """({path: bytes}, icons, art, select, sounds, notes, inputs) of a mod. inputs: {game file read: its sha256 or None}."""
    rd, mod = sharedchars._Reader(read), w.mod
    try:
        art = _recipes(w, rd)
        files, icons, weapon, select, sounds, notes = {}, {}, {}, {}, {}, []
        owner = {}   # ({path in small letters: whose file it is})

        def add(more, who):
            """Only a sound bank can have the name of another file: it keeps the one its recipe gives it (see _twice)."""
            for n, data in more.items():
                first, there, by = owner.setdefault(n.lower(), (n, data, who))
                if there != data:
                    raise PackError("%s: its %s is not the one of %s: one of the two needs another name" % (who, n, by))
                files[first] = data
        for c in mod.characters:
            p = sharedchars.parts(c, w.files, read, art, w.short_art)
            rd.inputs.update(p.inputs)
            add(p.files, "character " + c.id)
            notes += p.notes
            if p.select_voice:
                select[c.uuid] = p.select_voice
        for s in mod.sounds:
            b = sharedchars.sound_bank(art.get(s.art) or {}, "sounds: %s: the art recipe %s" % (s.id, s.art))
            add(b.files, "sounds: " + s.id)
            sounds[s.id] = b.path
        for c in mod.characters + mod.character_changes:
            for slot, a in c.slot_icons.items():   # (pictures only: each start draws them into the menu's sprite, hodmods.py)
                who = c.character if isinstance(c, hodmod2.CharacterChange) else c
                what = "%s: slot_icons: %s" % (getattr(who, "id", None) or who, slot)
                try:
                    add({sloticons.path(mod.uuid, who.uuid, slot): sloticons.picture(_png(a, what, w.files, art))}, what)
                except sloticons.SlotIconError as e:
                    raise PackError("%s: %s" % (what, e)) from None
        for i in mod.items:
            cell = _cell(i, w.files, art)
            if cell is not None:
                icons[i.uuid] = cell
            if i.art is not None and i.art.source != "game":
                got, opds = _item_art(i, tags[i.uuid], w.files, art, notes)
                add(got, i.id)
                if i.kind == "weapon":
                    weapon[i.uuid] = [o[len(WEAPON_ART):] for o in opds]
        for s in mod.sprites:
            got, _opds = _item_art(s, tags[s.uuid], w.files, art, notes, "sprites: " + s.id)
            add(got, "sprites: " + s.id)
        if mod.shots:
            for sid, got in mod2enemies.shot_art(mod, w.files, art).items():
                add(got, "shot " + sid)
        notes += _whip_notes(mod, weapon, files)
    except (sharedchars.SharedCharError, sharedicons.SharedIconError, sharedicons.ic.IconError,
            modpackage.ModPackageError) as e:
        raise PackError(str(e)) from None
    return files, icons, weapon, select, sounds, notes, rd.inputs


def _bare_hand_notes(mods, rows):
    """A weapon's row has one word of sprite ids per character of the game, and the weapon's art carries its attack boxes. A
    character of a mod draws with its host's word, so a game weapon (or a copy with no art of its own) that only others can
    draw shows nothing in its hands and hits nothing: the game's own answer, which the author should know. Not said of a
    weapon the host itself may use, of one of a class the host uses with no sprite (its body has the attack boxes: Alucard's
    punches with the Blue Knuckles), of any weapon for Yoko (her body hits too), nor of one that is a glyph in Shanoa's hands."""
    from . import behaviourmod, gamenames
    out = []
    own = {i.uuid: i for m in mods for i in m.items if i.kind == "weapon"}
    by_number = {g.number: g for g in gamenames.names()["weapon"].values()}

    def base(ref):   # (the game weapon whose sprites it draws with; None: art of its own, or no weapon)
        i = own.get(ref.uuid)
        if i is None:
            return ref if ref.source == "game" and ref.kind == "weapon" else None
        if i.art is not None:
            return i.art.ref if i.art.source == "game" else None
        return i.copy_of

    def word(index, at):
        return struct.unpack_from(">I", shareditems.source_row(rows, "weapon", index), at)[0]

    def bare(index, char):
        return word(index, WEAPON_SPRITES + 4 * (char - 1)) == 0xFFFFFFFF

    def may_use(index, char):
        return word(index, shareditems.KINDS["weapon"].mask) >> (char - 1) & 1

    for m in mods:
        for c in m.characters:
            host, char = sharedchars.template_name(c.host), c.host.number
            t = (behaviourmod.host_template(host).get("equipment") or {}).get("weapon")
            if t is None:   # (Axe Armor: no weapon of any kind)
                continue
            mine = by_number.get(int(t["item"], 0))
            at = itemslots.index_of_id(mine.number)[1]
            if at not in rows["weapon"] or bare(at, char):   # (no DLC of the host here; Yoko: no weapon of hers has a sprite, her body hits)
                continue
            no_sprite = {word(n, mod2check.CLASS_AT) for n in rows["weapon"] if may_use(n, char) and bare(n, char)}
            said = set()
            for ref in list(c.start.values()) + list(c.equips.items if c.equips else ()):
                g = base(ref)
                if g is None or ref.uuid in said or (host == "shanoa" and (
                        mod2check.is_glyph(own[ref.uuid]) if ref.uuid in own else g.name in mod2check.SHANOA_GLYPHS)):
                    continue
                said.add(ref.uuid)
                index = itemslots.index_of_id(g.number)[1]
                if index not in rows["weapon"]:
                    continue
                if bare(index, char) and not may_use(index, char) and word(index, mod2check.CLASS_AT) not in no_sprite:
                    out.append("%s: %s: %s: in this character's hands it shows nothing and hits nothing: the game has no art of "
                               "%s for %s. Give it art of its own (\"art\")%s" % (
                                   m.title, c.id, own[ref.uuid].id if ref.uuid in own else ref, g, c.host,
                                   ", or use %s" % mine.ref if mine.number != g.number else ""))
    return out


def _opd_counts(blob):
    """(frames, animations) of an .opd, read as the fork does (items/weapon_files.cpp DrawsAsWhip)."""
    if len(blob) < 76 or struct.unpack_from(">H", blob, 24)[0] < 5:
        return 0, 0
    at = [struct.unpack_from(">I", blob, 36 + 8 * k)[0] for k in (3, 4)]
    return tuple(struct.unpack_from(">H", blob, o)[0] if o + 2 <= len(blob) else 0 for o in at)


def _whip_notes(mod, weapon, files):
    """Julius's whip chain and swing draw the first sprite of the start weapon by fixed animation numbers. With too few
    of them the game keeps Julius's own art there, which the author should know."""
    from . import behaviourmod
    out = []
    for c in mod.characters:
        template, ref = mod2check.template_of(c.host), c.start.get("main_hand")
        if not ref or ref.uuid not in weapon:
            continue
        for p in behaviourmod.host_template(template).get("patches") or []:
            need = p.get("needs") if p.get("kind") == "weapon_art" else None
            if not need:
                continue
            frames, anims = _opd_counts(files[WEAPON_ART + weapon[ref.uuid][0]])
            if anims < need["anims"] or frames < need["frames"]:
                out.append("%s: the whip's chain and swing keep %s's own art: the first .opd of the start weapon needs %d "
                           "animations and %d frames for them (it has %d and %d)" % (
                               c.id, template.capitalize(), need["anims"], need["frames"], anims, frames))
    return out


def recipe_params(a):
    """An art recipe's params as its kind takes them (resrecipes.parse), with the numbers format 2 leaves out filled in.
    Raises PackError. (mod2check asks it before anything runs.)"""
    from . import resrecipes
    params = dict(a.params, **({"seat": sharedchars.SEAT} if a.kind in SEATED_KINDS else {}))
    if a.kind == "rom-weapon":   # (it names the files the recipe gives; _item_art names them for the item)
        params["sprite_id"] = 1
    if a.kind == "character-menu-art" and "slot" not in params:   # (format 2 names no menu number: the portrait is laid
        if "reference" in params:                                  #  out like a menu_art folder's, sharedchars.MENU_LAYOUT)
            raise PackError("art %s: character-menu-art: leave \"reference\" out: a format 2 portrait is laid out like "
                            "Simon's menu pictures, as a \"menu_art\" folder's portrait is" % a.id)
        params.update(sharedchars.MENU_LAYOUT)   # (a character's "menu_like" lays out a menu_art folder's portrait only)
    try:
        return resrecipes.parse(a.kind, params)
    except resrecipes.RecipeError as e:
        raise PackError("art %s: %s" % (a.id, e)) from None


def _palettes(opd, rd):
    """{file name: bytes} of the palettes one of the game's sprites names (they lie beside it)."""
    from . import hostparts
    return {n: rd.needed(opd.rpartition("/")[0] + "/" + n) for n in hostparts.opd_names(rd.needed(opd))[1]}


def _recipes(w, rd, only=None):
    """{art id: {name: bytes}}: what the mod's art recipes made (only: those with these ids)."""
    from . import resrecipes
    out = {}
    for a in w.mod.art:
        if only is not None and a.id not in only:
            continue
        params = recipe_params(a)
        made = modpackage._resource_run({"id": w.mod.id}, {"kind": a.kind, "params": params}, w.files, w.resources, rd)
        if a.kind == "rom-weapon":   # (its sprite keeps the palette of the game's one it is shaped like)
            made = dict(made, **_palettes(params["template"], rd))
        got = {}
        for n, b in made.items():
            if not isinstance(n, str):   # (a feature's data or settings: no art)
                continue
            # (a menu recipe names its pictures for the seat, chara_SEL11.dds, with or without data/menu/: sharedchars wants the
            #  kind's name alone, chara_SEL.dds, as a menu_art folder has them)
            m = MENU_SEAT_RE.fullmatch(n.rpartition(":")[2].rpartition("/")[2]) if a.kind in SEATED_KINDS else None
            got[m.group(1) + m.group(3) if m and m.group(2) == "%02d" % (sharedchars.SEAT - 1) else n] = b
        if a.output:
            got = _taken(a, got)
        out[a.id] = got
    return out


def _taken(a, made):
    """The files of `made` ({name: bytes}) that the art recipe's "output" names. An .opd brings the pages and palettes it
    names, as far as the recipe makes them, so that one sprite of a recipe with several can be used alone."""
    from . import hostparts
    by, out = {}, {}
    for n in made:
        by.setdefault(n.lower().rpartition("/")[2], n)
        by.setdefault(n.lower(), n)
    for want in a.output:
        n = by.get(want.lower())
        if n is None:
            raise PackError("art %s: %s makes no file named %s" % (a.id, a.kind, want))
        out[n] = made[n]
        if n.lower().endswith(".opd"):
            try:
                pages, palettes = hostparts.opd_names(made[n])
            except hostparts.HostPartsError:
                raise PackError("art %s: %s is not a sprite the game can read" % (a.id, want)) from None
            folder = n.lower().rpartition("/")[0]
            for x in palettes + [p if p.lower().endswith((".csr", ".col")) else p + ".csr" for p in pages]:
                f = by.get((folder + "/" if folder else "") + x.lower()) or by.get(x.lower())
                if f is not None:
                    out[f] = made[f]
    return out


def _png(asset, what, files, art):
    """The .png of an asset: the mod's file, or the one picture its art recipe gives."""
    if asset.source == "file":
        return files[asset.path]
    got = [x for x in (art.get(asset.art) or {}).values() if x[:8] == PNG]
    if len(got) != 1:
        raise PackError("%s: the art recipe %s must give one .png picture (it gives %d%s)" % (
            what, asset.art, len(got), ": name one with \"output\"" if got else ""))
    return got[0]


def _cell(item, files, art):
    """The item's own icon as a 512-byte cell, or None (it has none, or a game item's)."""
    a = item.icon
    if a is None or a.source in ("game", "cell"):
        return None
    b = _png(a, item.id + ": icon", files, art)
    try:
        return sharedicons.png_to_cell(b)
    except sharedicons.ic.IconError as e:
        raise PackError("%s: icon: %s" % (item.id, e)) from None


def _item_art(item, tag, files, art, notes, who=None):
    """({path: bytes}, [its .opd paths]) of an item's own art (or a hodmod2.Sprite's: who names it), every page and palette named <tag> + a number (the game
    keeps pages by their bare name, so two mods' pages must never share one)."""
    mine = sharedchars._folder(item, "art", files, art)
    opds = [n for n in mine if n.lower().endswith(".opd")]
    who, weapon = who or item.id, getattr(item, "kind", None) == "weapon"
    most = MAX_WEAPON_OPDS if weapon else 1
    if not 1 <= len(opds) <= most:
        raise PackError("%s: art needs %s .opd file (%d here)%s" % (
            who, "1 to %d" % most if most > 1 else "one", len(opds),
            ": name the one it is with the recipe's \"output\"" if len(opds) > most and item.art.source == "art" else ""))
    if weapon and item.hit_boxes:
        mine = _boxed(item, mine, opds, files[item.hit_boxes])
    folder = WEAPON_ART + "wp/" if weapon else OTHER_ART
    out, paths, used = named_sprites("%s: art" % who, mine, opds, tag, folder)
    left = sorted(set(mine) - used - set(opds))
    if left:
        notes.append("%s: art: no sprite names these, so they are left out: %s" % (who, ", ".join(left)))
    return out, paths


def hit_boxes(raw):
    """{frame number: [[x, y, w, h], ...]} of a "hit_boxes" file. ValueError with what is wrong."""
    v = json.loads(raw.decode("utf-8-sig"))
    if not isinstance(v, dict) or not v:
        raise ValueError('an object: {"<frame, from 0>": [[x, y, width, height], ...]}')
    out = {}
    for k, boxes in v.items():
        if not re.fullmatch(r"0|[1-9][0-9]{0,4}", k):
            raise ValueError("%r is no frame number" % k[:40])
        if not isinstance(boxes, list) or len(boxes) > 255 or not all(   # (the sprite file counts a frame's boxes in a byte)
                isinstance(b, list) and len(b) == 4 and all(type(x) is int and -0x8000 <= x <= 0x7FFF for x in b) for b in boxes):
            raise ValueError("frame %s: a list of up to 255 boxes [x, y, width, height] in whole numbers" % k)
        out[int(k)] = boxes
    return out


def _boxed(item, mine, opds, raw):
    """An item's art with the hit boxes of its "hit_boxes" file, the same ones in each of its sprites."""
    from . import opd
    try:
        boxes = hit_boxes(raw)
    except (ValueError, RecursionError) as e:
        raise PackError("%s: hit_boxes: %s: %s" % (item.id, item.hit_boxes, e)) from None
    out = dict(mine)
    for n in opds:
        try:
            out[n] = opd.with_boxes(mine[n], boxes)
        except (ValueError, IndexError, struct.error) as e:
            raise PackError("%s: hit_boxes: %s: %s" % (item.id, n, e)) from None
    return out


def named_sprites(who, mine, opds, tag, folder, name=None):
    """({path: bytes}, [the .opd files' paths], {the files of mine their pages and palettes are}) of the sprites `opds` of
    mine ({file name: bytes}), put in `folder` with every page and palette named <tag> + a number. name: the .opd's file
    name there (of one sprite)."""
    from . import hostparts
    by = {n.lower(): n for n in mine}
    given, out, paths, used = {}, {}, [], set()

    def rename(nm):
        key = nm.lower()
        if key not in given:
            given[key] = "%s%03X%s" % (tag, len(given), nm[-4:] if key.endswith((".col", ".csr")) else "")
        return given[key]
    for k, n in enumerate(opds):
        try:
            pages, palettes = hostparts.opd_names(mine[n])
        except hostparts.HostPartsError:
            raise PackError("%s: %s is not a sprite the game can read" % (who, n)) from None
        need = {x.lower() for x in pages + palettes}
        blob, names = modpackage._opd_with_names(mine[n], rename)
        paths.append(folder + (name or "p_%s%s.opd" % (tag, "_%d" % k if k else "")))
        out[paths[-1]] = blob
        for old, new in names.items():
            ext = "" if old.lower().endswith((".col", ".csr")) else ".csr"
            f = by.get((old + ext).lower())
            if f is None:
                if old.lower() in need:
                    raise PackError("%s: %s names %s, which isn't in the folder" % (who, n, old + ext))
                continue   # (a left-over name of the tool that made the sprite: the game never loads it)
            out[folder + new + ext] = mine[f]
            used.add(f)
    return out, paths, used


class Cache:
    """The parts kept between starts: <root>/<key>/part.json and its files under f/."""

    def __init__(self, root):
        self.root = root

    def get(self, w, tags, reads):
        """The mod's Part, made when it isn't kept. Raises PackError."""
        key = part_key(w, tags)
        folder = os.path.join(self.root, key)
        hit = self._load(folder, reads)
        if hit:
            return hit
        files, icons, art, select, sounds, notes, inputs = make_part(w, tags, reads.read)
        return self._keep(folder, files, {"mod": w.mod.id, "inputs": inputs, "icons": {u: c.hex() for u, c in icons.items()},
                                          "art": art, "select": select, "sounds": sounds, "notes": list(notes)})

    def looks(self, w, character, body):
        """The Part with a mod's looks of one character, made when it isn't kept. body: a looks_.Body."""
        folder = os.path.join(self.root, looks_key(w, character, body))
        hit = self._load(folder, None)
        if hit:
            return hit
        files, entries, notes = make_looks(w, character, body)
        return self._keep(folder, files, {"mod": w.mod.id, "inputs": {}, "icons": {}, "art": {}, "select": {}, "sounds": {},
                                          "notes": notes, "looks": entries})

    def _keep(self, folder, files, doc):
        os.makedirs(self.root, exist_ok=True)
        tmp = tempfile.mkdtemp(prefix="tmp-", dir=self.root)
        try:
            for rel, b in files.items():
                p = os.path.join(tmp, "f", *rel.split("/"))
                os.makedirs(os.path.dirname(p), exist_ok=True)
                with open(p, "wb") as f:
                    f.write(b)
            doc = dict(doc, files={r: [len(b), _sha(b)] for r, b in files.items()})
            with open(os.path.join(tmp, "part.json"), "w", encoding="utf-8") as f:
                json.dump(doc, f)
            self.drop(folder)
            chapterpack.retry(os.rename, tmp, folder)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
        return self._part(folder, doc)

    @staticmethod
    def _part(folder, d):
        return Part(folder, {r: tuple(v) for r, v in d["files"].items()}, {u: bytes.fromhex(c) for u, c in d["icons"].items()},
                    d["art"], d["select"], d["sounds"], tuple(d["notes"]), tuple(d.get("looks") or ()))

    def _load(self, folder, reads):
        p = os.path.join(folder, "part.json")
        try:
            with open(p, encoding="utf-8") as f:
                d = json.load(f)
            if any(reads.sha(path) != sha for path, sha in d["inputs"].items()):
                return None
            part = self._part(folder, d)
            if any(os.path.getsize(part.path(r)) != size for r, (size, _s) in part.files.items()):
                return None
            os.utime(p)   # (used: sweep keeps it)
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            return None
        return part

    @staticmethod
    def drop(folder):
        shutil.rmtree(folder, ignore_errors=True)

    def sweep(self, now=None):
        """Remove the parts not used for KEEP_DAYS, and what a stopped run left."""
        now = time.time() if now is None else now
        for d in os.listdir(self.root) if os.path.isdir(self.root) else []:
            folder = os.path.join(self.root, d)
            try:
                old = now - os.path.getmtime(folder if d.startswith("tmp-") else os.path.join(folder, "part.json"))
            except OSError:
                old = KEEP_DAYS * 86400 + 1 if not d.startswith("tmp-") else 0
            if old > (3600 if d.startswith("tmp-") else KEEP_DAYS * 86400):
                self.drop(folder)


# ------------------------------------------------------------------ the whole package
@dataclasses.dataclass
class Plan:
    package: int
    made: dict               # {path: bytes}: the files with numbers in them
    parts: dict              # {path: Part}: where each of the others comes from
    listing: dict            # {path: [size, sha256]} of all of them
    mods: list               # ([uuid, id, version] of the mods in it, in load order)
    numbers: dict            # {item uuid: (kind, index, id)}
    templates: tuple         # (the character templates whose module images the package needs)
    select: dict             # {character uuid: its voice on Character Select}
    sounds: dict             # {mod uuid: {sound id: its bank's path}}
    want: str                # (signature of the mods asked for)
    others: dict             # {item uuid: number} of the format 1 mods' items in it (other_ids)
    failed: dict             # {mod uuid: why it is not in}
    notes: list
    look_files: dict = dataclasses.field(default_factory=dict)   # ({game file a look was made from: look_state})

    @property
    def set(self):
        return _sha(json.dumps([PART_VERSION, self.package, sorted(self.listing.items())]).encode())


def tags_of(mods, characters=()):
    """{item uuid: the tag its files are named by}, as the scan gives them (mod2check.Start.tags). characters: the UUIDs of the
    format 1 mods' characters (Want.apart is enough of them)."""
    return mod2check.item_tags([i.uuid for m in mods for i in m.items + m.sprites], [c.uuid for m in mods for c in m.characters] + list(characters))


def plan(wants, taken, read, package, cache, ext=True, loot=None, more=None, look_read=None, installed=None):
    """The Plan of the package for these mods (Want, in load order). taken: mod2check.Start.taken_now. read: the game's own
    files (hodmod.Stack.original). loot(mods) -> (chests, drops, problems), as sharedloot.entries, or None: no loot.
    more: the format 1 mods' items their characters name (others). look_read: the game's files as the mods leave them
    (hodmod.Stack.get), which looks are made from; None: read. installed(path): a file of the format 1 mods' packages, or None."""
    more = more or {}
    reads, failed, parts = _Reads(read), {}, {}
    tags = tags_of([w.mod for w in wants], [u for w in wants for u in w.apart])
    for w in wants:
        try:
            parts[w.mod.uuid] = cache.get(w, tags, reads)
        except PackError as e:
            failed[w.mod.uuid] = str(e)
    _twice([w for w in wants if w.mod.uuid in parts], parts, failed)
    rows = shareditems.rowsource(read)
    text = {lang: read(itemslots.bank_target(itemslots.BASE, lang)) for lang in itemslots.LANGS}
    martial = read(itemslots.table_target("martial", itemslots.BASE))
    while True:   # (a mod that can't be made takes no number: the others are numbered again without it)
        left = [w for w in wants if w.mod.uuid not in failed]
        bad, got = _compose(left, parts, taken, read, package, rows, text, martial, ext, loot, more)
        if not bad:
            break
        failed.update(bad)
    made, built, notes = got
    listing = {r: [len(b), _sha(b)] for r, b in made.items()}
    source = {}
    for w in left:
        p = parts[w.mod.uuid]
        for rel, (size, sha) in p.files.items():
            listing[rel], source[rel] = [size, sha], p
        notes += ["%s: %s" % (w.mod.title, n) for n in p.notes]
    entries, look_files = _looks(left, parts, look_read or read, installed, cache, listing, source, notes)
    if entries:
        made[LOOKS_FILE] = _json({"version": 1, "looks": entries})
        listing[LOOKS_FILE] = [len(made[LOOKS_FILE]), _sha(made[LOOKS_FILE])]
    return Plan(package, made, source, listing, [[w.mod.uuid, w.mod.id, w.mod.version] for w in left], built.numbers,
                tuple(sorted({mod2check.template_of(c.host) for w in left for c in w.mod.characters})),
                {u: v for w in left for u, v in parts[w.mod.uuid].select.items()},
                {w.mod.uuid: dict(parts[w.mod.uuid].sounds) for w in left if parts[w.mod.uuid].sounds}, signature(wants), other_ids(more), failed, notes, look_files)


# ------------------------------------------------------------------ looks (hodlib/looks.py)
def looks_key(w, character, body):
    return _sha(json.dumps([PART_VERSION, code_key(), w.mod.uuid, w.sha256, character, body.opd,
                            sorted([n, _sha(b)] for n, b in body.files.items()),
                            [[e.opd, e.rows, sorted([n, _sha(b)] for n, b in e.files.items())] for e in body.effects]]).encode())[:32]


def make_looks(w, character, body):
    """({path: bytes}, [entry of openhod_looks.json], notes) of a mod's looks of one character."""
    files, entries, notes = {}, [], []
    for k in w.mod.looks:
        if k.character.uuid != character:
            continue
        try:
            m = looks_.make(k, body, w.files)
        except looks_.LookError as e:
            notes.append("its look %s is left out: %s" % (k.name.get("en"), e))
            continue
        notes += ["its look %s: %s" % (k.name.get("en"), n) for n in m.notes]
        files.update({looks_.FOLDER + n: b for n, b in m.files.items()})
        more = {"effects": [{"art": a, "body": looks_.FOLDER + n} for a, n in m.effects]} if m.effects else {}
        entries.append({"uuid": k.uuid, "character": character, "name": dict(k.name.langs), "base": k.base,
                        "body": looks_.FOLDER + m.opd, "files": [looks_.FOLDER + n for n in m.files], "kind": m.kind, "owner": w.mod.uuid, **more})
    return files, entries, notes


def look_state(b):
    return None if b is None else _sha(b)


def _body_in(get, u):
    """The looks_.Body of a mod's character: the files of its package (get(path) -> bytes or None), None without one."""
    from . import hostparts
    n = charmodules.names(u)
    blob = get(n["body"])
    if blob is None:
        if get(n["def"]) is not None:
            raise hostparts.HostPartsError("its package has no body %s" % n["body"])
        return None
    opd = n["body"].rpartition("/")[2]
    files = {opd: blob}
    pages, palettes = hostparts.opd_names(blob)
    for x in palettes + [p if p.lower().endswith(".csr") else p + ".csr" for p in pages]:
        b = get(n["body_folder"] + x) if hostparts.PAGE_RE.match(x) else None
        if b is None:
            raise hostparts.HostPartsError("its body's %s is missing" % x)
        files[x] = b
    return looks_.Body(opd, files)


def _effects_of(host, body, under):
    """The looks_.Effects of a body on a character host template (None: not known). under(path): a file of the game. A weapon
    whose files aren't all there is left out."""
    from . import hostparts
    if host not in looks_.EFFECTS or body is None:
        return ()
    pages = {_sha(b) for n, b in body.files.items() if n.lower().endswith(".csr")}
    if not pages & {_sha(b) for n, b in hostparts.body_files(host, under).items() if n.lower().endswith(".csr")}:
        return ()   # (other pictures than the host's, as Alucard's on Soma's moves: their numbers mean other colors)
    out = []
    rows, weapons = looks_.EFFECTS[host]
    for n in weapons:
        at = looks_.EFFECT_FOLDER[len("data/"):]
        blob = under(at + n + ".opd")
        if blob is None:
            continue
        pics, palettes = hostparts.opd_names(blob)
        files = {x: under(at + x.lower()) for x in palettes + [p if p.lower().endswith(".csr") else p + ".csr" for p in pics]}
        if palettes and all(files.values()):
            out.append(looks_.Effect(n + ".opd", {n + ".opd": blob, **files}, rows))
    return tuple(out)


def look_body(ref, mods, parts, read, installed, paths):
    """The looks_.Body of the character a look is for, None for one that isn't on. The game files it is are put in the list
    paths, also when it can't be made (a missing one that turns up makes the looks due). Raises hostparts.HostPartsError."""
    from . import hostparts, sharedchars

    def under(rel):
        paths.append(rel if rel.lower().startswith("dlc:") else "data/" + rel)
        return read(paths[-1])

    def whole(body, host):
        return body and dataclasses.replace(body, effects=_effects_of(host, body, under))
    if ref.source == "game":
        name = sharedchars.template_name(ref)
        files = hostparts.body_files(name, under)
        return whole(looks_.Body(hostparts.body_path(name).rpartition("/")[2], files), name)
    owner = next((m for m in mods if any(c.uuid == ref.uuid for c in m.characters)), None)
    if owner is None:
        rec = installed(charmodules.names(ref.uuid)["def"]) if installed else None
        module = (rec or b"")[0x6C:0x7C].split(b"\0")[0].decode("latin-1")   # (H<template>, or C<TAG> for a module of its own)
        return whole(_body_in(installed, ref.uuid), module[1:] if module[:1] == "H" else None) if installed else None
    part = parts[owner.uuid]
    by = {r.lower(): r for r in part.files}

    def get(rel):
        if rel.lower() not in by:
            return None
        with open(part.path(by[rel.lower()]), "rb") as f:
            return f.read()
    return whole(_body_in(get, ref.uuid), sharedchars.template_name(next(c.host for c in owner.characters if c.uuid == ref.uuid)))


def _looks(wants, parts, read, installed, cache, listing, source, notes):
    """([entry of openhod_looks.json], {game file: look_state}) of the mods' looks, their files put in listing and source. A
    look that can't be made is left out with a note: the rest of its mod works."""
    from . import hostparts, sharedchars
    mods, bodies, entries, used, first = [w.mod for w in wants], {}, [], {}, {}
    there = {r.lower(): v[1] for r, v in listing.items()}
    for w in wants:
        if not (w.looks and w.mod.looks):
            continue
        got, title = {}, w.mod.title
        for ref in {k.character.uuid: k.character for k in w.mod.looks}.values():
            u, count = ref.uuid, sum(k.character.uuid == ref.uuid for k in w.mod.looks)
            if u not in bodies:
                paths = []
                try:
                    bodies[u] = look_body(ref, mods, parts, read, installed, paths)
                except (hostparts.HostPartsError, sharedchars.SharedCharError) as e:
                    bodies[u] = e
                used.update({p: look_state(read(p)) for p in paths})
            body = bodies[u]
            if not isinstance(body, looks_.Body):
                notes.append("%s: its %d look%s of %s %s" % (title, count, "" if count == 1 else "s", ref, (
                    "wait: that character isn't on" if body is None else "can't be made: %s" % body)))
                continue
            part = cache.looks(w, u, body)
            notes += ["%s: %s" % (title, n) for n in part.notes]
            clash = next((r for r, (_size, sha) in part.files.items() if there.get(r.lower(), sha) != sha), None)
            if clash:
                notes.append("%s: its looks of %s are left out: another character has another %s" % (title, ref, clash))
                continue
            for r, (size, sha) in part.files.items():
                if r.lower() not in there:
                    there[r.lower()], listing[r], source[r] = sha, [size, sha], part
            got.update({e["uuid"]: e for e in part.looks})
        for k in w.mod.looks:
            if k.uuid in got and k.uuid in first:
                notes.append("%s: its look %s is in %s too, which is above it" % (title, k.name.get("en"), first[k.uuid]))
            elif k.uuid in got:
                first[k.uuid] = title
                entries.append(got[k.uuid])
    return entries, used


def looks_stale(info, stack):
    """Whether a game file the installed package's looks were made from has changed since (a mod that changes a character's
    own pictures went on, off or got another version). stack: the scan's hodmod.Stack."""
    had = info.get("look_files") or {}
    return any(look_state(stack.get(p)) != sha for p, sha in had.items())


def package_reader(dlc_root):
    """installed(path) for plan: a file of the packages of the content folder, the shared one left out."""
    folders = []
    for d in sorted(os.listdir(dlc_root)) if dlc_root and os.path.isdir(dlc_root) else []:
        f = os.path.join(dlc_root, d)
        if os.path.isdir(os.path.join(f, "data", "opd", "player", "c")) and not d.endswith(".old") and \
                not d.startswith("hodmod_") and not read_info(f):
            folders.append(f)

    def installed(rel):
        for f in folders:
            p = os.path.join(f, *rel.split("/"))
            if os.path.isfile(p):
                with open(p, "rb") as x:
                    return x.read()
        return None
    return installed


def _twice(wants, parts, failed):
    """Refuse a mod with another file of the name a mod above it has. Only a sound bank can do that: it keeps the name its recipe
    gives it, which its cues carry too. Everything else is named by a UUID."""
    first = {}
    for w in wants:
        mine = parts[w.mod.uuid].files
        hit = next((r for r, (_size, sha) in mine.items() if first.get(r.lower(), (sha,))[0] != sha), None)
        if hit:
            failed[w.mod.uuid] = "its %s is not the one of %s, which is above it: one of the two needs another name" % (
                hit, first[hit.lower()][1])
            continue
        for r, (_size, sha) in mine.items():
            first.setdefault(r.lower(), (sha, w.mod.title))


def _compose(wants, parts, taken, read, package, rows, text, martial, ext, loot, more):
    """({mod uuid: why it can't be made}, ({path: bytes}, shareditems.Built, notes) or None)."""
    mods = [w.mod for w in wants]
    b = shareditems.build(mods, taken, rows, text, martial, ext)
    if b.refused:
        return dict(zip(b.refused, b.problems)), None
    files, bad, characters = {"000info/package%02d.dat" % package: b"PackageInfo\r\n"}, {}, []
    for kind, data in b.tables.items():
        files[_in_package(itemslots.table_target(kind, package))] = data
    for lang, data in b.banks.items():
        files[_in_package(itemslots.bank_target(package, lang))] = data
    slots = dict({u: n[3] for u, n in more.items() if n[3]}, **{i.uuid: i.slot for m in mods for i in m.items if i.slot})
    numbers = dict({u: n[:3] for u, n in more.items()}, **b.numbers)
    glyphs = {i.uuid for m in mods for i in m.items if i.kind == "weapon" and mod2check.is_glyph(i)}
    for m in mods:
        try:
            for c in m.characters:
                path, data = sharedchars.def_file(c, read, package, b.char_text[c.uuid], numbers, slots)
                files[path] = data
                characters.append(sharedchars.entry(c, m.uuid, numbers, glyphs, m.title))
        except sharedchars.SharedCharError as e:
            bad[m.uuid] = str(e)
    if bad:
        return bad, None
    shots = mod2enemies.shots_doc(mods)
    if shots:
        files[mod2enemies.SHOTS_FILE] = _json(shots)
    files[mod2check.IDS_FILE] = _json(ids_doc(mods, b.numbers, characters))
    chests, drops, problems = loot(mods) if loot else ((), (), ())
    notes = list(problems) + _bare_hand_notes(mods, rows)
    pages, doc = items_doc(mods, parts, chests, drops)
    files.update(pages)
    files[ITEMS_FILE] = sharedicons.dumps(doc).encode()
    return {}, (files, b, notes)


def _in_package(target):
    return target[len("dlc:00/"):] if target.startswith("dlc:") else target


def _json(doc):
    return (json.dumps(doc, ensure_ascii=False, separators=(",", ":")) + "\n").encode("utf-8")


def ids_doc(mods, numbers, characters):
    """openhod_ids.json: every item and character of the mods, and what they change on the game's characters."""
    items = [{"id": numbers[i.uuid][2], "uuid": i.uuid, "name": i.name.get("en"), "owner": m.uuid} for m in mods for i in m.items]
    doc = {"version": 1, "package": {"uuid": UUID, "name": TITLE}, "items": items, "characters": characters}
    game = {}   # (all the mods' changes to one character added together)
    for m in mods:
        for ch in m.character_changes:
            if ch.equips is None:
                continue
            e = game.setdefault(ch.character.uuid, {"items": {}, "kinds": {}, "rows": {}})
            e["items"].update(dict.fromkeys(r.uuid for r in ch.equips.items))
            e["kinds"].update(dict.fromkeys(ch.equips.kinds))
            e["rows"].update(dict.fromkeys(ch.equips.rows))
    if game:
        doc["game_characters"] = [{"uuid": u, "equips": {k: list(v) for k, v in e.items()}} for u, e in game.items()]
    return doc


def items_doc(mods, parts, chests=(), drops=()):
    """({icon page path: bytes}, openhod_items.json's dict)."""
    items = [i for m in mods for i in m.items]
    cells = {u: c for m in mods for u, c in parts[m.uuid].icons.items()}
    own = [i.uuid for i in items if i.uuid in cells]
    pages, where = sharedicons.pack_pages([cells[u] for u in own])
    at = dict(zip(own, where))
    files = {u: f for m in mods for u, f in parts[m.uuid].art.items()}
    out = []
    for i in items:
        e = {"uuid": i.uuid}
        if i.uuid in at:
            e["icon"] = {"page": at[i.uuid][0], "cell": at[i.uuid][1]}
        elif i.icon is not None and i.icon.source == "game":
            e["icon"] = {"like": i.icon.ref.uuid}
        if i.uuid in files:
            e["weapon_art"] = {"files": files[i.uuid]}
        elif i.kind == "weapon" and (i.art is not None or i.copy_of is not None):
            # (a copied row names the game's art by number, and the game looks for that in the package of the row: so the
            # fork is told whose art it is)
            e["weapon_art"] = {"like": (i.art.ref if i.art is not None else i.copy_of).uuid}
        out.append(e)
    return dict(pages), sharedicons.items_json([n for n, _b in pages], out, chests, drops)


# ------------------------------------------------------------------ in the content folder
def read_info(folder):
    """The mod.json of an installed shared package, {} when it can't be read."""
    try:
        with open(os.path.join(folder, "mod.json"), encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) and d.get("hodmod") == mod2check.SHARED_ID else {}
    except (OSError, ValueError):
        return {}


def _there(folder, listing):
    for rel, (size, _sha256) in listing.items():
        try:
            if os.path.getsize(os.path.join(folder, *rel.split("/"))) != size:
                return False
        except OSError:
            return False
    return True


def in_place(folder, p, headers_dir):
    """Whether the package in `folder` is exactly the Plan."""
    info = read_info(folder)
    return info.get("set") == p.set and info.get("installed_package") == p.package and info.get("want") == p.want and \
        (info.get("others") or {}) == p.others and (info.get("look_files") or {}) == p.look_files and \
        chapterpack.header_whole(headers_dir, os.path.basename(folder)) and _there(folder, p.listing)


def image_files(folder, templates):
    """The package's files of these templates' module images (playerhost.place_image puts them there)."""
    names = {charmodules.template_guest(t).rpartition("/")[2][:-4].lower() for t in templates}
    out = []
    for base in ("data/player", "hodmods"):
        for d, _s, fs in os.walk(os.path.join(folder, *base.split("/"))):
            for f in fs:
                m = re.match(r"(?:harmonyrecomp_)?(dllh[a-z0-9]+)\.", f.lower())
                if m and m.group(1) in names:
                    out.append(os.path.relpath(os.path.join(d, f), folder).replace(os.sep, "/"))
    return out


def _each(pairs, put, touch):
    """put(path, want) for every file, FILES_AT_ONCE at a time (each open waits for the disk and the virus scanner, and a
    package of 100 mods has over a thousand files), touch() every 200. The first one that fails, in the list's order, is
    raised once none is running any more: whoever cleans up then sees every file that was put there."""
    pairs = list(pairs)
    if len({rel.lower() for rel, _want in pairs}) != len(pairs):   # (one file on the disk twice: the last one stays, as listed)
        for rel, want in pairs:
            put(rel, want)
        return
    with concurrent.futures.ThreadPoolExecutor(FILES_AT_ONCE) as pool:
        jobs = [pool.submit(put, rel, want) for rel, want in pairs]
        try:
            for n, job in enumerate(jobs):
                if n % 200 == 0:
                    touch()
                job.result()
        except BaseException:
            for job in jobs:
                job.cancel()
            raise   # (leaving the pool waits for the ones that run)


def install(p, content_dir, headers_dir, header_template, old=None):
    """Put the Plan in the content folder -> its folder. old: the shared package's folder there now, or None. Files that
    stay the same, and the module images still needed, are moved over from it; its mod.json goes first, so a run that is
    stopped leaves a folder the next sync takes out and makes new. Raises PackError."""
    top = toolcaps.top_number()
    if not 1 <= p.package <= top:
        raise PackError("the mods' package needs a number from 1 to %d" % top)
    content_id = "%s%02d" % (modpackage.PREFIX, p.package)
    final = os.path.join(content_dir, content_id)
    if os.path.exists(final) and (old is None or os.path.normcase(os.path.abspath(old)) != os.path.normcase(os.path.abspath(final))):
        raise PackError("the package number %d is taken" % p.package)
    with open(header_template, "rb") as f:
        header = modpackage.make_header(f.read(), content_id, TITLE)
    os.makedirs(content_dir, exist_ok=True)
    os.makedirs(headers_dir, exist_ok=True)
    chapterpack.sweep_leftovers(content_dir)
    modpackage.sweep_old(content_dir)
    had = (read_info(old).get("files") or {}) if old else {}
    info_path = os.path.join(old, "mod.json") if old else None
    info_bytes = None
    work = tempfile.mkdtemp(prefix="hodmod_", dir=content_dir)   # (the loader's sweep knows hodmod_ folders)
    dst, moved, done = os.path.join(work, content_id), [], False
    header_path, header_old, header_new = os.path.join(headers_dir, content_id + ".header"), None, False

    def out(rel):
        path = os.path.join(dst, *rel.split("/"))
        os.makedirs(os.path.dirname(path), exist_ok=True)
        return path

    def move(rel):
        src = os.path.join(old, *rel.split("/"))
        chapterpack.retry(os.rename, src, out(rel))
        moved.append(rel)
    try:
        if info_path and os.path.isfile(info_path):
            with open(info_path, "rb") as f:
                info_bytes = f.read()
            chapterpack.retry(os.remove, info_path)
        damaged = []

        def put(rel, want):
            if had.get(rel) == want and _there(old, {rel: want}):
                move(rel)
                return
            b = p.made.get(rel)
            if b is None:
                part = p.parts[rel]
                with open(part.path(rel), "rb") as f:
                    b = f.read()
                if _sha(b) != want[1]:
                    damaged.append(part.folder)
                    raise PackError("a kept file was damaged (%s): try again" % rel)
            with open(out(rel), "wb") as f:
                f.write(b)
        try:
            _each(p.listing.items(), put, lambda: os.utime(work))   # (a sweep takes hodmod_ folders not touched for two minutes)
        finally:
            for folder in damaged:   # (once nobody reads from it: the next sync makes it again)
                Cache.drop(folder)
        for rel in image_files(old, p.templates) if old else ():
            move(rel)
        with open(os.path.join(dst, "mod.json"), "w", encoding="utf-8") as f:
            json.dump({"kind": "hodmod", "hodmod": mod2check.SHARED_ID, "package_id": mod2check.SHARED_PACKAGE, "title": TITLE,
                       "uuid": UUID, "installed_package": p.package, "content_sha256": p.set, "set": p.set, "want": p.want,
                       "installed": time.strftime("%Y-%m-%d %H:%M:%S"), "mods": p.mods, "select_voice": p.select,
                       "sounds": p.sounds, "others": p.others, "look_files": p.look_files, "files": p.listing},
                      f, ensure_ascii=False)
        try:   # (the header before the swap: one that can't be written leaves the package as it was)
            with open(header_path, "rb") as f:
                header_old = f.read()
        except FileNotFoundError:
            pass
        saveio.write_whole(header_path, header)
        header_new = True
        gone = None
        if old:
            gone = "%s.%s.old" % (old, uuid.uuid4().hex[:6])
            chapterpack.retry(os.rename, old, gone)
        try:
            chapterpack.retry(os.rename, dst, final)
        except OSError:
            if gone:
                chapterpack.retry(os.rename, gone, old)
            raise
        done = True
        if gone:
            shutil.rmtree(gone, ignore_errors=True)
            if os.path.basename(old) != content_id:
                _remove(os.path.join(headers_dir, os.path.basename(old) + ".header"))
        return final
    except OSError as e:
        raise PackError("the mods' package can't be written (is the game running?): %s" % e) from None
    finally:
        if header_new and not done:
            chapterpack._put_back(header_path, header_old)
        if not done and old and os.path.isdir(old):   # (as it was: the files back, its mod.json last)
            _put_back(dst, old, moved, info_path, info_bytes)
        shutil.rmtree(work, ignore_errors=True)


def _put_back(dst, old, moved, info_path, info_bytes):
    try:
        for rel in moved:
            chapterpack.retry(os.rename, os.path.join(dst, *rel.split("/")), os.path.join(old, *rel.split("/")))
        if info_bytes is not None:
            saveio.write_whole(info_path, info_bytes)
    except OSError:   # (no mod.json then: the next sync takes the folder out and makes it new)
        pass


def _remove(path):
    try:
        os.remove(path)
    except OSError:
        pass
