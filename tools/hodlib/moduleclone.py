"""The `module-clone` step of the Catacombs port (docs/research/CATACOMBS_PORT.md §2.3, §5, step C2): each of the ten
CotM modules (3 enemies, 3 enemy shots, 3 soul shots, 1 spell shot) made from a template module of the player's own
official DLC: rebased into a clone slot (enemyclone.clone: the clone layout, so hodlib/enemymodule.py builds its host
library like any clone's), its strings renamed in place to our names (Q6), then Dana's word patches, each checked
against the original bytes (xexclone.apply_patches).

Templates (sha256 pinned; never carried, read from the player's DLC):
  DLL_FCbat            dlc:04/dll/enemy/DLL_FCbat.dll            8-bit Bat         -> Poison Worm, Skeleton Bomber
  DLL_Region           dlc:02/dll/enemy/DLL_Region.dll           Legion            -> Cerberus
  dllshotRegionHuman   dlc:02/dll/shot/dllshotRegionHuman.dll    Legion's body     -> the three enemy shots
  dllshotSoulFCzombi   dlc:04/dll/shot/dllshotSoulFCzombi.dll    R. Zombie soul    -> the three souls, the spell

Our names (Q6) and slots. The enemies pass the Enemy Maker's clone rule (DLL_ + 5 letters or digits, 3 of them
letters: customenemies.clone_letters_ok), so an installed chapter can give each its own case flip (game_name). The
kit modules (shots, souls, spell) keep one name: they are installed once, in the mod's kit package. Every module has
a fixed clone slot, the last ten (0x87600000-0x87F00000), so the host libraries never move (RESERVED_SLOTS: the
Enemy Maker's random pick must skip them, step L4). Dana's names and bases are kept for reference (his C++ uses
them: an address there moves by slot - Dana's base, `from_dana`).

  ours               Dana's              template              slot        word patches
  DLL_PWorm          DLL_Cm050           DLL_FCbat             0x87600000  -
  dllshotPWorm       dllshotCm050w       dllshotRegionHuman    0x87700000  shot ID 0x4050, attributes 0x404A
  dllshotSoulPWorm   dllshotSoulCm050    dllshotSoulFCzombi    0x87800000  soul 116, attributes 0x2042
  DLL_Cerbs          DLL_Cm068           DLL_Region            0x87900000  vtable slot 103 -> 0x8BF13F90 (moved)
  dllshotCerbs       dllshotCm068        dllshotRegionHuman    0x87A00000  shot ID 0x4068
  dllshotSoulCerbs   dllshotSoulCm068    dllshotSoulFCzombi    0x87B00000  soul 117, attributes 0x402
  dllshotLearnCerbs  dllshotLearnCm068   dllshotSoulFCzombi    0x87C00000  category 8, learningset 26, attr 0x402
  DLL_SBomb          DLL_Cm007           DLL_FCbat             0x87D00000  -
  dllshotSBomb       dllshotCm007        dllshotRegionHuman    0x87E00000  shot ID 0x4007
  dllshotSoulSBomb   dllshotSoulCm007    dllshotSoulFCzombi    0x87F00000  soul 118, attributes 0x102

Strings (Dana's list, our names; each new one no longer than the old: enemyclone renames in place):
  * the enemies' sprite path data/enemy/<name>/p_<Stem>.opd and own name (the record the game finds it by); the
    8-bit ones' shared effects sheet DLL_FCcommon/p_FCcommon.opd -> a missing path of their own (the R. Fireball
    lesson, CATACOMBS_NOTES.md:563);
  * Cerberus: Legion's unused PDB path becomes the voice bank name VX_ENEMY_CERBERUS (at image + 0x2D4C, Dana's
    kBankName), read through vtable slot 103 (the word patch);
  * the kit modules: their sprite paths (kit sprites p_PWormw / p_PWorms / p_Cerbss / p_SBombs.opd in the enemy's
    folder of the kit package), the souls' and spell's FCcommon redirect; their original PE name.
Word patches are given at template addresses (Dana's, all four templates' bases are Dana's TEMPLATE_BASEs); code words
stay as they are, a pointer word (Cerberus's vtable entry) moves with the image (old and new both).

A generic clone (clone_spec) without a "slot" is the form for OpenHoD (T-recomp-fork-enemy-slots step 6): its name is the
mod's own (OWN_NAME_RE), its module file's name is this PC's (LOCAL, local_params), it is stored at relocmodule.BASE and
its library runs at any address; a shot's number is always NO_ID (the engine finds it by its file).

Unpacking writes two temporary files to a private folder in the system temp directory (xexclone.unpack_bytes); the
result is returned as bytes, nothing else is written.
"""
import hashlib
import os
import re
import struct

from . import enemyclone, modulelib, pkgnum, relocmodule, xexclone


class ModuleCloneError(ValueError):
    pass


def sha256(b):
    return hashlib.sha256(b).hexdigest()


# (package, path in the package, sha256 of the retail file, its image base)
TEMPLATES = {
    "DLL_FCbat": (4, "dll/enemy/DLL_FCbat.dll",
                  "7f6b97f5544b4b3519d6db7ff1828f2b3b9a8c56372afd499793cd1f6bcfdf9c", 0x88300000),
    "DLL_Region": (2, "dll/enemy/DLL_Region.dll",
                   "74cf082123eb47dac18de664290f6785d2f0a1244767ebdcc566fac741d8917e", 0x8BF00000),
    "dllshotRegionHuman": (2, "dll/shot/dllshotRegionHuman.dll",
                           "5e70b3244b5a462c5b19b2d8cc768607b7b2b6826e47864971f2927f2689be87", 0x83880000),
    "dllshotSoulFCzombi": (4, "dll/shot/dllshotSoulFCzombi.dll",
                           "593969fbfbe62449385e7ca64372e813ddd81250beb576f2526e0c5338d80e3b", 0x84200000),
}

FC_COMMON = "data/enemy/DLL_FCcommon/p_FCcommon.opd"
# The redirects' targets (data/enemy/DLL_PWorm/p_PWormc.opd, .../DLL_Cerbs/p_Cerbsc.opd, .../DLL_SBomb/p_SBombc.opd) are
# missing on purpose, in every package: the game resolves a sheet in the package of the module that asks for it first
# and then reuses that lookup, so a module of ours asking for the real DLL_FCcommon path from the kit package (which
# lacks it) left Charlotte's R. Fireball (dllshotFCfireball, drawn only from that sheet) without its sprite in every
# chapter (Dana, CATACOMBS_NOTES.md:563-564, logs harmonyrecomp_073/074). The missing file is harmless: the lookup just
# fails (the game logs it and goes on), and nothing the ports draw comes from the 8-bit DLC's shared sheet: the
# enemies, their shots, souls and spell draw from their own kit sprites and puppet rows (cotmmodule), their deaths are
# CotM's own. Dana's test 074 played them with the path missing. Shipping a copy of p_FCcommon.opd there would only
# bring back 8-bit template effects the ports never show, so none is made (CATACOMBS_PORT.md §2.6 item 5).
FCBAT_SPRITE = "data/enemy/DLL_FCbat/p_FCbat.opd"
REGION_SPRITE = "data/enemy/DLL_region/p_region.opd"
ZOMBI_SPRITE = "data/enemy/DLL_FCzombi/p_FCzombi.opd"
REGION_PDB = r"D:\usr10033146\dcHD\Alucard\dllEnemy\dllRegion\xenon\Master\DLL_Region.pdb"
CERBERUS_BANK = "VX_ENEMY_CERBERUS"
CERBERUS_BANK_OFFSET = 0x2D4C   # (image offset of the bank name: Legion's PDB path's place)

# Dana's info-block words (template addresses): dllshotRegionHuman's info function (vtable +0x60, 0x838919C0) and
# dllshotSoulFCzombi's (0x842119D0)
SHOT_ID = 0x838919E0           # li r7,0x65
SHOT_ATTR = 0x838919E8         # ori r8,r8,0x4A
SOUL_CATEGORY = 0x842119DC     # li r10,0 (category, and the learnable byte)
SOUL_ID = 0x842119E0           # li r11,73 (shot ID = soul or learning index)
SOUL_ATTR = 0x842119EC         # li r8,0x42


def _li(reg, imm):
    return 0x38000000 | reg << 21 | (imm & 0xFFFF)


# Each module: kind ("enemy" / "shot"), template, slot, renames [(old, new)] ("{name}" = the enemy's game name),
# expected string hits (enemyclone's count), word patches [(template address, old word, new word, what, pointer)],
# Dana's (name, base), what it is.
MODULES = {
    "DLL_PWorm": {
        "kind": "enemy", "template": "DLL_FCbat", "slot": 0x87600000,
        "renames": [(FC_COMMON, "data/enemy/{name}/p_PWormc.opd"), (FCBAT_SPRITE, "data/enemy/{name}/p_PWorm.opd"),
                    ("DLL_FCbat", "{name}")],
        "strings": 4, "words": [], "dana": ("DLL_Cm050", 0x89380000), "what": "Poison Worm (M1)"},
    "dllshotPWorm": {
        "kind": "shot", "template": "dllshotRegionHuman", "slot": 0x87700000,
        "renames": [(REGION_SPRITE, "data/enemy/DLL_PWorm/p_PWormw.opd")], "strings": 1,
        "words": [(SHOT_ID, _li(7, 0x65), _li(7, 0x4050), "shot ID 0x4050", False),
                  (SHOT_ATTR, 0x6108004A, 0x6108404A, "attack attributes 0x404A (+ player-side poison)", False)],
        "dana": ("dllshotCm050w", 0x85780000), "what": "small worms (M2)"},
    "dllshotSoulPWorm": {
        "kind": "shot", "template": "dllshotSoulFCzombi", "slot": 0x87800000,
        "renames": [(FC_COMMON, "data/enemy/DLL_PWorm/p_PWormc.opd"), (ZOMBI_SPRITE, "data/enemy/DLL_PWorm/p_PWorms.opd")],
        "strings": 2,
        "words": [(SOUL_ID, _li(11, 73), _li(11, 116), "soul 116", False),
                  (SOUL_ATTR, _li(8, 0x42), _li(8, 0x2042), "attack attributes 0x2042 (+ poison)", False)],
        "dana": ("dllshotSoulCm050", 0x85700000), "what": "Poison Worm soul (M3)"},
    "DLL_Cerbs": {
        "kind": "enemy", "template": "DLL_Region", "slot": 0x87900000,
        "renames": [(REGION_PDB, CERBERUS_BANK), (REGION_SPRITE, "data/enemy/{name}/p_Cerbs.opd"),
                    ("DLL_region", "{name}")],
        "strings": 3,
        "words": [(0x8BF01FFC, 0x8BF10478, 0x8BF13F90, "vtable slot 103 (voice bank name) -> 0x8BF13F90", True)],
        # (the scripted mod, cotmkit.SCRIPTED: no compiled code at 0x13F90, where a plain clone has Legion's attack
        # state; s103 is read only by the stand-in's init 822510C8 after the constructor, where the behaviour engine's
        # bank option answers it: the patch is left out, COTM_ENEMIES_BEHAVIOUR_PLAN gap L1)
        "scripted_drop": (0x8BF01FFC,),
        "dana": ("DLL_Cm068", 0x8BF00000), "what": "Cerberus (M4)"},
    "dllshotCerbs": {
        "kind": "shot", "template": "dllshotRegionHuman", "slot": 0x87A00000,
        "renames": [(REGION_SPRITE, "data/enemy/DLL_Cerbs/p_Cerbss.opd")], "strings": 1,
        "words": [(SHOT_ID, _li(7, 0x65), _li(7, 0x4068), "shot ID 0x4068", False)],
        "dana": ("dllshotCm068", 0x85800000), "what": "Cerberus's beam, orbs and bolts (M5)"},
    "dllshotSoulCerbs": {
        "kind": "shot", "template": "dllshotSoulFCzombi", "slot": 0x87B00000,
        "renames": [(FC_COMMON, "data/enemy/DLL_Cerbs/p_Cerbsc.opd"), (ZOMBI_SPRITE, "data/enemy/DLL_Cerbs/p_Cerbss.opd")],
        "strings": 2,
        "words": [(SOUL_ID, _li(11, 73), _li(11, 117), "soul 117", False),
                  (SOUL_ATTR, _li(8, 0x42), _li(8, 0x402), "attack attributes 0x402 (lightning)", False)],
        "dana": ("dllshotSoulCm068", 0x85880000), "what": "Cerberus soul (M6)"},
    "dllshotLearnCerbs": {
        "kind": "shot", "template": "dllshotSoulFCzombi", "slot": 0x87C00000,
        "renames": [(FC_COMMON, "data/enemy/DLL_Cerbs/p_Cerbsc.opd"), (ZOMBI_SPRITE, "data/enemy/DLL_Cerbs/p_Cerbss.opd")],
        "strings": 2,
        "words": [(SOUL_CATEGORY, _li(10, 0), _li(10, 8), "category 8 (spell; also the learnable byte)", False),
                  (SOUL_ID, _li(11, 73), _li(11, 26), "learningset 26", False),
                  (SOUL_ATTR, _li(8, 0x42), _li(8, 0x402), "attack attributes 0x402 (lightning)", False)],
        "dana": ("dllshotLearnCm068", 0x85900000), "what": "Lightning Orb spell (M7)"},
    "DLL_SBomb": {
        "kind": "enemy", "template": "DLL_FCbat", "slot": 0x87D00000,
        "renames": [(FC_COMMON, "data/enemy/{name}/p_SBombc.opd"), (FCBAT_SPRITE, "data/enemy/{name}/p_SBomb.opd"),
                    ("DLL_FCbat", "{name}")],
        "strings": 4, "words": [], "dana": ("DLL_Cm007", 0x89400000), "what": "Skeleton Bomber (M8)"},
    "dllshotSBomb": {
        "kind": "shot", "template": "dllshotRegionHuman", "slot": 0x87E00000,
        "renames": [(REGION_SPRITE, "data/enemy/DLL_SBomb/p_SBombs.opd")], "strings": 1,
        "words": [(SHOT_ID, _li(7, 0x65), _li(7, 0x4007), "shot ID 0x4007", False)],
        "dana": ("dllshotCm007", 0x85980000), "what": "Skeleton Bomber's bombs (M9)"},
    "dllshotSoulSBomb": {
        "kind": "shot", "template": "dllshotSoulFCzombi", "slot": 0x87F00000,
        "renames": [(FC_COMMON, "data/enemy/DLL_SBomb/p_SBombc.opd"), (ZOMBI_SPRITE, "data/enemy/DLL_SBomb/p_SBombs.opd")],
        "strings": 2,
        "words": [(SOUL_ID, _li(11, 73), _li(11, 118), "soul 118", False),
                  (SOUL_ATTR, _li(8, 0x42), _li(8, 0x102), "attack attributes 0x102 (fire)", False)],
        "dana": ("dllshotSoulCm007", 0x85A00000), "what": "Skeleton Bomber soul (M10)"},
}
RESERVED_SLOTS = tuple(sorted(m["slot"] for m in MODULES.values()))

# Generic clones (the resource recipe kind module-clone, any mod: audit A2). What a clone may change in a template is
# template data, by name, never an address: its own text ("strings": sprite paths it loads, its module name, Legion's
# unused PDB path, which Cerberus's clone reuses as its voice bank's name) and one-number code words ("words": a
# `li rD,imm` or `ori rS,rS,imm` whose template value is checked before the patch: {name: (template address, register,
# op, the template's value)}). A clone of these is a plain one: no compiled code of its own (MODULES' Dana addresses
# and pointer words are the tools' own compiled port's).
TEMPLATE_STRINGS = {
    "DLL_FCbat": {"common_sprite": FC_COMMON, "sprite": FCBAT_SPRITE, "module_name": "DLL_FCbat"},
    "DLL_Region": {"pdb_path": REGION_PDB, "sprite": REGION_SPRITE, "module_name": "DLL_region"},
    "dllshotRegionHuman": {"sprite": REGION_SPRITE},
    "dllshotSoulFCzombi": {"common_sprite": FC_COMMON, "sprite": ZOMBI_SPRITE},
}
TEMPLATE_WORDS = {
    "dllshotRegionHuman": {"shot_id": (SHOT_ID, 7, "li", 0x65), "attack": (SHOT_ATTR, 8, "ori", 0x4A)},
    "dllshotSoulFCzombi": {"category": (SOUL_CATEGORY, 10, "li", 0), "soul_id": (SOUL_ID, 11, "li", 73),
                           "attack": (SOUL_ATTR, 8, "li", 0x42)},
}
SLOT_SIZE = enemyclone.SLOT_SIZE   # (clone slots: enemyclone.SLOTS, is_slot; bh_enemies.h)
NAME_RE = re.compile(r"^(DLL_[A-Za-z0-9]{5}|dllshot[A-Za-z0-9]{1,24})\Z")
TEXT_RE = re.compile(r"^[A-Za-z0-9_./{}\\:\-]{1,200}\Z")
CLONE_KEYS = {"template", "name", "slot", "strings", "set", "what", "art"}
# A clone without a "slot":
OWN_NAME_RE = re.compile(r"^(?!(?:con|prn|aux|nul|com\d|lpt\d)\Z)[A-Za-z0-9_-]{1,40}\Z", re.I | re.ASCII)   # (a folder's name in the kit
#                                                                                            store: no device names)
OWN_NAME_TEXT = "1-40 letters, digits, - or _"
LOCAL = "module"   # (a run's params only, never a manifest's: the file name the module has on this PC, local_params)
LOCAL_SAMPLE = {"enemy": "DLL_" + "x" * 5, "shot": "dllshot" + "x" * 13}   # (as long as a local name can be)
NO_ID = -1         # (the shot number of such a module: no mod picks one, the engine asks for the file)
ID_WORDS = {"dllshotRegionHuman": "shot_id", "dllshotSoulFCzombi": "soul_id"}
# "art": "template" (an enemy clone with no art of its own): the recipe also copies the template's sprite files byte for
# byte from the player's DLC into the clone's kit sprite folder (data/enemy/<name>/ in the kit package). The game looks
# a module's sheets up in that module's own package, so a clone left on the template's path finds nothing there (no
# body, no hit box: runner 26, 2026-12-03). The sheet names its page and palette files, so they keep their names; the
# clone's "sprite" string must be the copy's path. {template: (its DLC package, folder, files)}
TEMPLATE_ART = {"DLL_FCbat": (4, "data/enemy/DLL_FCbat/", ("p_FCbat.opd", "c_FCbat.col", "f_FCbat.csr"))}
ART_SPRITE = "data/enemy/{name}/"   # (+ the template's sheet: the "sprite" string an art clone must have)


def _word(op, reg, value):
    if op == "li":
        return _li(reg, value)
    return 0x60000000 | reg << 21 | reg << 16 | (value & 0xFFFF)   # (ori rS,rS,imm)


def template_kind(template):
    """"enemy" (dll/enemy/) or "shot" (dll/shot/): a template's module kind."""
    return "enemy" if TEMPLATES[template][1].startswith("dll/enemy/") else "shot"


def module_name_ok(name, kind):
    """Whether `name` is one a module file of that kind ("enemy", "shot") can have: DLL_ + 5 or dllshot + 1-24."""
    return isinstance(name, str) and bool(NAME_RE.match(name)) and (kind == "enemy") == name.startswith("DLL_")


def local_params(params, module):
    """The params of a clone without a slot for a run on this PC: `module`, its module file's name here. A clone with a
    slot has the same name everywhere: its params as they are."""
    return params if "slot" in params else dict(params, **{LOCAL: module})


def module_name(params):
    """The module file's name a clone's run makes: a slot clone's own; without a slot this PC's (local_params), else the
    mod's own when a file can have it, else None."""
    if "slot" in params:
        return params["name"]
    if params.get(LOCAL) is not None:
        return params[LOCAL]
    return params["name"] if module_name_ok(params["name"], template_kind(params["template"])) else None


def _slot_of(params, name, t, what):
    """clone_spec's "slot" as a number, checked: a clone slot, and the CotM port's own only for that module itself."""
    slot = params["slot"]
    if isinstance(slot, str) and re.fullmatch(r"0x[0-9A-Fa-f]{8}", slot):
        slot = int(slot, 16)
    if not enemyclone.is_slot(slot):
        raise ModuleCloneError("%s: slot is a clone slot, %s" % (what, enemyclone.slot_text()))
    port = {n.lower(): n for n in MODULES}.get(name.lower())
    at = next((n for n, m in MODULES.items() if m["slot"] == slot), None)
    if (port or at) and not (port == at == name and MODULES[name]["template"] == t):
        raise ModuleCloneError("%s: %s belongs to the CotM enemies' module %s (its name and slot 0x%08X)" % (
            what, "the name %s" % name if port else "slot 0x%08X" % slot, port or at, MODULES[port or at]["slot"]))
    return slot


def _any_words(t, sets, what):
    """A clone without a slot: its "set" with a kind's name for the category, and the number that is always NO_ID."""
    bad = ID_WORDS.get(t)
    if bad in sets:
        raise ModuleCloneError("%s: set.%s belongs to a module with a slot: without one no number is picked (scripts name "
                               "the shot, an item's binding names the module)" % (what, bad))
    out = dict(sets)
    if "category" in sets and "category" in TEMPLATE_WORDS.get(t, {}):
        from .itemslots import SHOT_TYPE
        if not isinstance(sets["category"], str) or sets["category"] not in SHOT_TYPE:
            raise ModuleCloneError("%s: set.category is a kind's name (%s)" % (what, ", ".join(SHOT_TYPE)))
        out["category"] = SHOT_TYPE[sets["category"]]
    if bad:
        out[bad] = NO_ID
    return out


def clone_spec(params, what="module-clone"):
    """A generic clone's params ({"template", "name", "slot" (a number or "0x" + 8 hex digits), "strings": {name: new
    text}, "set": {name: n}, "what", "art"}) -> the spec clone_module takes (as a MODULES entry, no Dana base, strings counted
    on the template). A name or slot of the tools' compiled CotM port (MODULES, RESERVED_SLOTS) is only for that
    module itself (same name, template and slot: its generic re-make). Without a "slot" the name is the mod's own, "slot"
    is None in the spec and its module is made for any address; params may then hold LOCAL (local_params). Raises
    ModuleCloneError."""
    if not isinstance(params, dict):
        raise ModuleCloneError("%s: an object" % what)
    anywhere = "slot" not in params
    extra = sorted(set(params) - CLONE_KEYS - ({LOCAL} if anywhere else set()))
    if extra:
        raise ModuleCloneError("%s: unknown key %s (%s)" % (what, extra[0], ", ".join(sorted(CLONE_KEYS))))
    t = params.get("template")
    if t not in TEMPLATES:
        raise ModuleCloneError("%s: template is one of %s" % (what, ", ".join(TEMPLATES)))
    kind = template_kind(t)
    name = params.get("name")
    if anywhere:
        if not isinstance(name, str) or not OWN_NAME_RE.match(name):
            raise ModuleCloneError("%s: name is the mod's own name for it, %s" % (what, OWN_NAME_TEXT))
        module = params.get(LOCAL)
        if module is not None and (not module_name_ok(module, kind) or module.lower() in {n.lower() for n in TEMPLATES}):
            raise ModuleCloneError("%s: %r is no name for its module's file" % (what, module))
        name, own = module or LOCAL_SAMPLE[kind], name
    elif not module_name_ok(name, kind):
        raise ModuleCloneError("%s: name is %s" % (what, "DLL_ + 5 letters or digits" if kind == "enemy" else
                                                   "dllshot + 1-24 letters or digits"))
    if name.lower() in {n.lower() for n in TEMPLATES}:
        raise ModuleCloneError("%s: %s is the template's own name" % (what, name))
    slot = None if anywhere else _slot_of(params, name, t, what)
    strings, known = params.get("strings") or {}, TEMPLATE_STRINGS[t]
    if not isinstance(strings, dict):
        raise ModuleCloneError("%s: strings is an object {name: text}" % what)
    renames = []
    for k, v in sorted(strings.items()):
        if k not in known:
            raise ModuleCloneError("%s: %s has no string %r (%s)" % (what, t, k, ", ".join(known) or "none"))
        if not isinstance(v, str) or not TEXT_RE.match(v):
            raise ModuleCloneError("%s: strings.%s is a path or name (letters, digits, _ . / - : \\ {name})" % (what, k))
        if len(v.replace("{name}", name)) > len(known[k]):
            raise ModuleCloneError("%s: strings.%s is longer than the template's %d characters" % (what, k, len(known[k])))
        renames.append((known[k], v))
    if anywhere and kind == "enemy":   # (a folder or name written out would be another PC's)
        if strings.get("module_name", "{name}") != "{name}" or \
                not strings.get("sprite", ART_SPRITE).startswith(ART_SPRITE):
            raise ModuleCloneError("%s: without a slot, strings.module_name is {name} and strings.sprite begins with %s "
                                   "(the module's name is picked on each PC)" % (what, ART_SPRITE))
    for k in strings:   # (a string inside another of the template's would rename that one's text too)
        inside = [k2 for k2, t2 in known.items() if k2 != k and known[k] in t2 and k2 not in strings]
        if inside:
            raise ModuleCloneError("%s: strings.%s is part of the template's %s: rename %s too" % (
                what, k, inside[0], inside[0]))
    sets, kw = params.get("set") or {}, TEMPLATE_WORDS.get(t, {})
    if not isinstance(sets, dict):
        raise ModuleCloneError("%s: set is an object {name: number}" % what)
    if anywhere:
        sets = _any_words(t, sets, what)
    words = []
    for k, v in sorted(sets.items()):
        if k not in kw:
            raise ModuleCloneError("%s: %s has no number %r (%s)" % (what, t, k, ", ".join(kw) or "none"))
        addr, reg, op, old = kw[k]
        lo, hi = (-0x8000, 0x7FFF) if op == "li" else (0, 0xFFFF)
        if isinstance(v, bool) or not isinstance(v, int) or not lo <= v <= hi:
            raise ModuleCloneError("%s: set.%s is a whole number %d..%d" % (what, k, lo, hi))
        words.append((addr, _word(op, reg, old), _word(op, reg, v), "%s %d" % (k, v), False))
    words.sort()
    w = params.get("what", own if anywhere else name)
    if not isinstance(w, str) or len(w) > 200:
        raise ModuleCloneError("%s: what is a short text" % what)
    art = params.get("art")
    if art is not None:
        if art != "template" or t not in TEMPLATE_ART:
            raise ModuleCloneError("%s: art is \"template\" (a clone of %s)" % (what, " or ".join(TEMPLATE_ART)))
        want = ART_SPRITE + TEMPLATE_ART[t][2][0]
        if strings.get("sprite") != want:
            raise ModuleCloneError("%s: with art, strings.sprite is %s (the copied sheet)" % (what, want))
    return {"kind": kind, "template": t, "slot": slot, "renames": renames, "strings": None, "words": words,
            "dana": None, "what": w, "art": art}


def art_files(params):
    """An art clone's copied files: [(the source as the mod's readers name it, dlc:NN/..., file name)]; [] for others."""
    if (params or {}).get("art") != "template" or params.get("template") not in TEMPLATE_ART:
        return []
    pkg, folder, names = TEMPLATE_ART[params["template"]]
    return [("dlc:%02d/%s%s" % (pkg, folder, n), n) for n in names]
ENEMIES = tuple(n for n, m in MODULES.items() if m["kind"] == "enemy")
KIT = tuple(n for n, m in MODULES.items() if m["kind"] == "shot")


def template_source(template):
    """The template's file as the mod's readers name it: dlc:NN/<path in the package>."""
    pkg, rel = TEMPLATES[template][:2]
    return "dlc:%02d/%s" % (pkg, rel)


def guest_path(name, spec=None):
    """The module's guest path (the runtime's lower-case key; the HoD proxy's modules.txt line)."""
    m = _spec(name, spec)
    return "%s/%s.dll" % ("dll/enemy" if m["kind"] == "enemy" else "dll/shot", name.lower())


def guest_dir(name, spec=None):
    return guest_path(name, spec).rsplit("/", 1)[0]


def modules_line(name):
    """The hodmods\\modules.txt line the HoD proxy would get for the module's host library (P1 for dll/shot)."""
    return "module %s|%s|%s" % (guest_path(name), name.lower() + ".dll", modulelib.list_path(modulelib.module_file(name)))


def from_dana(name, address):
    """An address of Dana's C++ (his module at his base) in our clone: module-relative, moved to our slot."""
    m = _spec(name)
    dbase = m["dana"][1]
    if not dbase <= address < dbase + enemyclone.MAX_IMAGE:
        raise ModuleCloneError("0x%08X is not in Dana's %s (0x%08X)" % (address, m["dana"][0], dbase))
    return address - dbase + m["slot"]


def _spec(name, spec=None):
    if spec is not None:
        return spec
    m = MODULES.get(name)
    if not m:
        raise ModuleCloneError("no CotM module %r (one of %s)" % (name, ", ".join(MODULES)))
    return m


def _game_name(name, game_name, spec=None):
    m = _spec(name, spec)
    if game_name is None:
        return name
    if m["kind"] != "enemy":
        raise ModuleCloneError("%s is a kit module: it has one name (no case flip)" % name)
    if not isinstance(game_name, str) or game_name.lower() != name.lower() or not game_name.startswith("DLL_"):
        raise ModuleCloneError("%r is not a case flip of %s" % (game_name, name))
    return game_name


def content_reader(content_dir):
    """A reader of dlc:NN/<path> from the player's installed official DLC in content_dir (the content packages folder):
    returns bytes, or None when that package or file is not there. A folder that is not official (the Mod Loader's,
    the editor's) never counts; the same DLC twice, under two names, is the folder the game uses; two others claiming one
    package: refused."""
    from . import gamepaths, officialdlc
    claims = {}
    try:
        names = sorted(os.listdir(content_dir))
    except OSError:
        names = []
    spare = officialdlc.spares(content_dir)
    for d in names:
        info = os.path.join(content_dir, d, "000info")
        if not gamepaths.is_official(d) or d in spare or not os.path.isdir(info):
            continue
        for f in os.listdir(info):
            number = pkgnum.of_file(f)
            if number:
                claims.setdefault(number, []).append(os.path.join(content_dir, d))

    def read(src):
        mm = re.fullmatch(r"dlc:(%s)/((?:dll|data)/[A-Za-z0-9_./]+)" % pkgnum.NUM, str(src))
        if not mm or ".." in mm.group(2).split("/"):
            raise ModuleCloneError("bad DLC path %r" % (src,))
        folders = claims.get(int(mm.group(1))) or []
        if len(folders) > 1:
            raise ModuleCloneError("two installed folders say they are DLC package %s" % mm.group(1))
        if not folders:
            return None
        p = os.path.join(folders[0], *mm.group(2).split("/"))
        if not os.path.isfile(p):
            return None
        with open(p, "rb") as f:
            return f.read()
    return read


def clone_module(name, source, unpack=None, game_name=None, scripted=False, spec=None, base=None):
    """The module `name` (MODULES) from its template's retail bytes `source` (the player's own DLC file: a reader's
    result for template_source). game_name: an enemy's case flip for the package it is installed in (customenemies.
    clone_game_name), else its own name. Returns (XEX bytes in the clone layout at its slot, report). Raises
    ModuleCloneError when the source is not the pinned file, a string or word is not where the template has it, or
    any step refuses. `unpack` (bytes -> flat image) exists for the tests; the default runs tools/bin/hodxex.exe.
    scripted: the clone for the scripted mod (cotmkit.SCRIPTED): the module's "scripted_drop" word patches are left
    out. spec: a generic clone's (clone_spec) instead of MODULES[name]; one without a slot is made at `base`, by default
    relocmodule.BASE, where its file is stored (build_module's reloc: the same at relocmodule.other_base)."""
    m = _spec(name, spec)
    anywhere = m["slot"] is None
    if anywhere:
        m = dict(m, slot=relocmodule.BASE if base is None else base)
    elif base is not None:
        raise ModuleCloneError("%s has a slot: it is made there only" % name)
    if scripted and m.get("scripted_drop"):
        m = dict(m, words=[w for w in m["words"] if w[0] not in m["scripted_drop"]])
    gname = _game_name(name, game_name, spec)
    tname = m["template"]
    pkg, rel, pinned, tbase = TEMPLATES[tname]
    fname = rel.rsplit("/", 1)[-1]
    if source is None:
        raise ModuleCloneError("%s needs %s from the official DLC package %d (%s), which is not installed"
                               % (name, fname, pkg, template_source(tname)))
    if not isinstance(source, (bytes, bytearray)):
        raise ModuleCloneError("the template must be bytes")
    source = bytes(source)
    got = sha256(source)
    if got != pinned:
        raise ModuleCloneError("%s is not the expected template from DLC package %d (sha256 %s..., expected %s...)"
                               % (fname, pkg, got[:8], pinned[:8]))
    try:
        if source[:4] != b"XEX2":
            raise ModuleCloneError("%s is not an XEX2 module" % fname)
        at = enemyclone.image_base(source)
        pe_off = enemyclone._be32(source, 8)
        sec = enemyclone._be32(source, 0x10)
        size_field = enemyclone._be32(source, sec + 4)
    except (enemyclone.CloneError, struct.error, IndexError, KeyError) as e:
        raise ModuleCloneError("%s: the module's headers are not as expected (%s)" % (fname, e))
    if at != tbase:
        raise ModuleCloneError("%s is at 0x%08X, not the template's 0x%08X" % (fname, at, tbase))
    try:
        image = (unpack or (lambda x: xexclone.unpack_bytes(x, name=fname)))(source)
    except xexclone.XexCloneError as e:
        raise ModuleCloneError(str(e))
    if not isinstance(image, (bytes, bytearray)) or len(image) != size_field or len(image) > enemyclone.MAX_IMAGE:
        raise ModuleCloneError("%s: the image is not the module's own size (0x%X)" % (fname, size_field))
    image = bytes(image)
    # the template's own words where Dana's patches go, before anything moves
    for addr, old, _new, what, _ptr in m["words"]:
        o = addr - tbase
        if not 0 <= o <= len(image) - 4:
            raise ModuleCloneError("%s: word patch at 0x%08X (%s) is outside the image" % (name, addr, what))
        have = enemyclone._be32(image, o)
        if have != old:
            raise ModuleCloneError("%s: the template's word at 0x%08X (%s) is 0x%08X, not 0x%08X"
                                   % (name, addr, what, have, old))
    renames = [(a, b.replace("{name}", gname)) for a, b in m["renames"]]
    for a, b in renames:
        if len(b) > len(a):
            raise ModuleCloneError("%s: %r is longer than %r" % (name, b, a))
    # (the longest first: a name inside a path is renamed with the path)
    order = dict(sorted(renames, key=lambda kv: -len(kv[0])))
    expect = m["strings"]
    if expect is None:   # (a generic clone: each string where the template has it, counted after the longer ones)
        text, expect = image, 0
        for a in order:
            n = text.count(a.encode("ascii"))
            if not n:
                raise ModuleCloneError("%s: the template has no %r left to rename" % (name, a))
            expect += n
            text = text.replace(a.encode("ascii"), b"\0" * len(a))
    try:
        xex, rep = enemyclone.clone(source, image, m["slot"], order, new_pe_name=gname + ".dll")
    except enemyclone.CloneError as e:
        raise ModuleCloneError("%s: %s" % (name, e))
    except (struct.error, IndexError, KeyError, UnicodeDecodeError) as e:
        raise ModuleCloneError("%s: the module's headers are not as expected (%s)" % (name, e))
    if rep["strings"] != expect:
        raise ModuleCloneError("%s: %d strings renamed, expected %d (the template's strings differ)"
                               % (name, rep["strings"], expect))
    img_out = xex[pe_off:pe_off + len(image)]
    left = [a for a, _ in renames if a.encode("ascii") in img_out]
    if left:
        raise ModuleCloneError("%s: %s is still in the clone" % (name, left[0]))
    delta = m["slot"] - tbase
    patches = []
    for addr, old, new, what, ptr in m["words"]:
        if ptr:   # (an address inside the image: the rebase moved the old one, the new one moves too)
            old, new = old + delta, new + delta
        patches.append((pe_off + addr - tbase, sha256(struct.pack(">I", old & 0xFFFFFFFF)),
                        "%08x" % (new & 0xFFFFFFFF), what))
    try:
        out, rows = xexclone.apply_patches(xex, tuple(patches))
    except xexclone.XexCloneError as e:
        raise ModuleCloneError("%s: %s" % (name, e))
    if len(out) != pe_off + enemyclone.AI_OFFSET + enemyclone.AI_SIZE:
        raise ModuleCloneError("%s: the clone is not in the clone layout" % name)
    report = {
        "name": name, "game_name": gname, "kind": m["kind"], "what": m["what"], "template": tname,
        "template_source": template_source(tname), "source_sha256": pinned, "from": rep["from"], "to": rep["to"],
        "lis": rep["lis"], "words": rep["words"], "strings": rep["strings"],
        "renames": [{"old": a, "new": b} for a, b in renames], "patches": rows, "guest_path": guest_path(name, spec),
        "pe_name": gname.lower() + ".dll", "image_base": "0x%08X" % m["slot"],
        "layout": relocmodule.LAYOUT if anywhere else enemyclone.LAYOUT,
        "size": len(out), "result_sha256": sha256(out),
        "dana": {"name": m["dana"][0], "base": "0x%08X" % m["dana"][1]} if m.get("dana") else None,
        "scripted": bool(scripted),
    }
    if anywhere:
        report["relocatable"] = True
    if name == "DLL_Cerbs":
        report["bank_name"] = "0x%08X" % (m["slot"] + CERBERUS_BANK_OFFSET)
    return out, report


def clone_all(read, unpack=None, names=None, scripted=False):
    """{name: (bytes, report)} of the modules `names` (all ten by default), each template read once through
    `read(dlc path) -> bytes or None` (content_reader) and unpacked once; scripted: clone_module's."""
    images, out = {}, {}
    for name in names or MODULES:
        t = _spec(name)["template"]
        if t not in images:
            src = read(template_source(t))
            img = None
            if isinstance(src, (bytes, bytearray)) and sha256(bytes(src)) == TEMPLATES[t][2]:
                try:
                    img = (unpack or (lambda x: xexclone.unpack_bytes(x, name=TEMPLATES[t][1].rsplit("/", 1)[-1])))(src)
                except xexclone.XexCloneError as e:
                    raise ModuleCloneError(str(e))
            images[t] = (src, img)
        src, img = images[t]
        out[name] = clone_module(name, src, unpack=(lambda x, i=img: i) if img is not None else unpack,
                                 scripted=scripted)
    return out


def build_module(profile, name, xex_path, out_dir, extra=None, log=print, spec=None, reloc=None):
    """The host library of a cloned module (enemymodule.build at its slot, in its guest folder, with its extra
    sources). No AI engine and no base overrides: the module's own code (Dana's, ported: step C3+) is its extra.
    reloc: for a module without a slot, the same module made at relocmodule.other_base(relocmodule.BASE)
    (clone_module's base): the library then runs at any address."""
    from . import enemymodule
    m = _spec(name, spec)   # (spec: {"kind", "slot"} of a module that is not one of MODULES: a mod's enemy kit)
    if (m["slot"] is None) != (reloc is not None):
        raise ModuleCloneError("%s: a module is made at its slot, or for any address from two images" % name)
    return enemymodule.build(profile, xex_path, name, relocmodule.BASE if reloc is not None else m["slot"], out_dir,
                             base=None, base_image=None, log=log, extra=extra, guest_dir=guest_dir(name, spec),
                             **({} if reloc is None else {"reloc": reloc}))
