"""Resource recipes: files the Mod Loader makes on the player's machine from a mod's resources (files taken once from
the player's own dump of another game: hodlib/resources.py) together with the player's own game files. A .hodmod only
names a kind, its parameters and the output it wants; every converter is the loader's own (hodlib/sotn_*.py), and
the mod holds none of the files it reads or makes. Capability "sotn-convert" (hodlib/hodmod.py).

Kinds (one run makes every output of the kind; an overlay or a feature's data file picks one by name):

  sotn-rod-sprite        {"sprite_id": 1..255, "package": NN}   the Shield Rod's weapon sprite (sotn_sprites.rod_sprite)
                         from the disc's BIN/WEAPON0.BIN and the game's Mace sprite: new files P_ARSW<id>.OPD,
                         T_ARSW<id>.CSR (and T_ARSW<id>B.CSR when the sprite uses a second page) inside official DLC
                         package NN, the one whose weapon table holds the rod's row (dlc:NN/data/opd/weapon/ar/...: the
                         game looks a DLC weapon's sprite up in the package that owns its row; its palette, the game's
                         C_ARSW03.COL, stays in the base folder). rom-weapon with the canned slot and template
                         rom_art/shield_rod_sprite.json and these two params
  rom-weapon             {rom, slot, animations, count, template, palette, page_header, sprite_id, package}   the
                         generic SotN weapon sprite kind (hodlib/romweapon.py, ROM_ART_RECIPES.md 11): any WEAPON0.BIN
                         slot by HoD's own club rules (sotn_sprites.convert_weapon), new files P_ARSW<id>.OPD and its
                         pages in data/opd/weapon/ar/ of official DLC package NN (or the base game). sotn-convert
  sotn-shield-spells     {}   the shield spells' art (sotn_sprites.shield_spells) and the HoD proxy's spell data
                         (sotn_shieldrod.shield_rod_data), from one run of the disc's spell code (sotn_trace) and the
                         same game files, so the frame numbers in the data file are the ones in the sprites (checked
                         here): data/opd/weapon/ar/P_ARSH<nn>.OPD and C_ARSH<nn>.COL (the game's own, changed),
                         T_SF<slot><cell>.CSR and T_SFNOTICE.CSR (new), and the feature data file shield-rod.dat
                         (feature shield-rod)
  sotn-shield-rod-bank   {}   the Shield Rod's sound bank (sotn_audio.shield_rod_bank) from the disc's DRA.BIN and
                         SLUS_000.67: new files data/sound/SE_SHIELDROD.xsb and .xwb (rom-sound with the canned params
                         rom_art/shield_rod_bank.json; sotn-familiar-bank likewise with familiar_bank.json)
  sotn-familiar-art      {}   the familiars' art (sotn_sprites.familiars) and the HoD proxy's familiars data
                         (sotn_familiars.familiars_data from the frame map of the same run, so the frame numbers in the
                         data file are the ones in the sprite: checked here), from the disc's SERVANT/TT_000-004.BIN,
                         FT_000-004.BIN and BIN/F_GAME.BIN and the game's P_ARU_00.OPD, T_ARU_00.CSR and C_X2BASE.COL:
                         data/opd/player/aru/P_ARU_00.OPD (the game's own, changed), C_ARFM.COL and T_ARFM<nn>.CSR (new),
                         and the feature data file familiars.dat (feature familiars). {"behaviour": true}: art.json (a
                         behaviour data file, ("data", "art.json"): the Lua Familiars' frame map from the same run,
                         sotn_familiars.art_json) in familiars.dat's place, the same sprites
  sotn-familiar-bank     {}   the familiars' sound bank (sotn_audio.familiar_bank) from the disc's DRA.BIN, SLUS_000.67
                         and SERVANT/SD_FAIRY, SD_DEVIL, SD_SWORD .VH/.VB: new files data/sound/SE_FAMILIAR.xsb and .xwb
                         (the familiars feature loads them at each stage)
  sotn-card-icon         {}   SotN's familiar-card icon (item_icons.sotn_card_icon) from the disc's DRA.BIN, in free cell
                         81 of the game's item sub sheet: data/gimmick/icon/icon00_sub.dds (the game's own, changed; the
                         familiar cards' soul rows name that cell). Run on a sheet that already has it, it changes
                         nothing; a cell another mod or the game took is refused (rom-icon with the canned params
                         rom_art/sotn_card_icon.json)
  rom-icon               {rom, sheet, icons}   the generic ROM icon kind (hodlib/item_icons.py, ROM_ART_RECIPES.md 9):
                         up to 8 icons into free cells of one base icon sheet, data/gimmick/icon/icon00_<sheet>.dds
                         (the game's own, changed; composes like item-icon-art): SLUS_00067, the SotN disc's 16x16 item
                         icons (by relic, or icon and palette number; sotn-convert, reads DRA.BIN); AAME, a Circle of
                         the Moon OAM frame (cotm-convert, the whole ROM); PC98-RUSTY, a frame of Rusty's .TBL sheets,
                         cropped and shrunk (pc98-convert, the files it names); RKS-STEAM, RKSF-STEAM, a rect of a
                         .bmp in an installed Rosenkreuzstilette's or Freudenstachel's archives, shrunk (rks-convert);
                         CSPLUS-STEAM, LAMULANA-STEAM, a rect of a .png in an installed Cave Story+ or La-Mulana,
                         shrunk (csplus-convert, lamulana-convert)
                         COTM-STEAM, COTM2-STEAM, GGDP-STEAM, GGSD-STEAM, a frame of an installed Curse of the Moon's
                         or Gal Guardians' sprite bank, cropped and shrunk (inti-convert); OOS-J2ME, a frame or rect of
                         a picture in Castlevania: Order of Shadows's .jar, shrunk (oos-convert)
  ooe-refectio-art       {Refectio's frame layout: ooe_glyphs.REFECTIO_LAYOUT}   the Refectio glyph's art
                         (hodlib/ooe_glyphs.py): from the player's Order of Ecclesia (USA) ROM when its source is ready,
                         else Dana's generated art; new files data/opd/skill/rfx/p_rfx00.opd, f_rfx00[_k].csr, c_rfx00.col
  ooe-arma-custos-art    {Arma Custos's frame layout: ooe_glyphs.ARMA_LAYOUT}   the Arma Custos glyph's art, from the ROM
                         only (no source: no outputs); new files data/opd/skill/acx/p_acx00.opd, f_acx00[_k].csr,
                         c_acx00.col
  (Both ooe- kinds refuse art whose frame layout is not the one their params name: the HoD proxy draws by those
  numbers, the feature settings of the same names. Capability "ooe-convert". From the ROM, both run rom-sprite with
  the canned params hodlib/rom_art/refectio.json, arma_custos.json; Refectio's generated art is still Dana's code.)
  rom-sprite             {rom, sources, template, sprites, pictures, settings, fallback}   the generic ROM art kind
                         (hodlib/romart.py, docs/research/ROM_ART_RECIPES.md): sprites (and pictures) made from frames
                         of the player's Order of Ecclesia (YR9E), Dawn of Sorrow (ACVE), Portrait of Ruin (ACBE) or
                         Circle of the Moon (AAME) ROM as the params say,
                         written into a game sprite used as the container; new game files ("file:data/opd|enemy/...")
                         or files of the mod's package ("package:data/..."). Its inputs, capability (the ROM's:
                         ooe-convert / dos-convert / por-convert / cotm-convert), fallback and carried files come from its params (rom_of,
                         capability, carried); the static KINDS entry has none of them.
  rom-picture            {rom, file, crop, clear, size}   one picture of the player's PC-98 disk as portrait.png
                         (hodlib/rompicture.py, ROM_ART_RECIPES.md 23), for a format 2 character's menu_art
  rom-sound              {rom, sounds, banks, rate, channels, trim, fade}   the generic ROM sound kind
                         (hodlib/romsound.py, ROM_ART_RECIPES.md 7): XACT banks (VX_... .xsb/.xwb, an optional VXJ_
                         twin) with named cues, made from m4a songs of the player's Circle of the Moon ROM or SDAT
                         streams / waves of their Order of Ecclesia ROM; data/sound/ of the game ("file:") or of the
                         mod's package ("package:"). cotm-nathan-bank and cotm-voice-banks run it with the canned
                         params hodlib/rom_art/nathan_bank.json, cotm_voices.json

Nathan (CVHDmods Nathan port, docs/research/NATHAN_PORT.md; his own package, numbered by the loader). Package kinds:
their outputs are files of the mod's own package ("package" outputs, which a package's "make" names, by file or by
folder: hodlib/modpackage.py), never game files. The ROM kinds read the player's whole Circle of the Moon (USA) ROM,
taken into raw/ as one {offset: 0, size: 8 MB} file (capability "cotm-convert"); the others read only the game's files
(official DLC 15, Simon (8-bit), as dlc:15/data/...) and the mod's own files ("files": {name: "files/..."}: the art
of the mod's author it carries, here Dana's).
  cotm-nathan-art        {"files": {"graves_down_spike.png", "graves_diagonal_spike.png": files/...}[, "weapon": "game"]}, or
                         {"kicks": "rom"}: the two dive kicks cut from the ROM's own frames (cotm_nathan.dive_kick_poses).
                         Nathan's body,
                         DSS art and invisible weapon sprites (cotm_nathan.body_sprite + cotm_dss_art.build, one run)
                         from the ROM, Simon's dlc:15 sprites and the base game's opd/skill/uy art: package files
                         data/opd/player/nathan/* and data/opd/weapon/wp/p_wpf0-2.opd, c_wpf0.col, f_wpf0.csr, and the
                         feature data file nathan-dss.dat (feature nathan-dss: nathan_dss_data.data_bytes of the same
                         run's report, so its frame numbers are the sprite's: checked here), and the generated
                         headers Nathan's module code includes (NATHAN_HEADERS: "headers" outputs, written for the
                         package's player module before it is installed, modpackage.write_headers). "weapon": "game"
                         (the host Nathan's run): the weapon files are new game files at the same paths instead (the
                         host's dss.lua loads p_wpf0 as a mod sprite for its palette_of, which finds game files only)
  cotm-nathan-bank       {}   Nathan's DSS/voice banks (cotm_nathan_audio.dss_sound_banks): package files
                         data/sound/VX_NATHN.xsb/.xwb and VXJ_NATHN.xsb/.xwb
  nathan-module          {}   his game module (xexclone.build) from dlc:15/data/player/dllSimon.dll (sha256 pinned by
                         xexclone): package file data/player/dllTest12.dll. Capability "packages"
  nathan-menu-art        {"files": {"nathan_menu_art.png": files/...}}   his menu textures (nathan_menu_art.build) from
                         the portrait, Simon's dlc:15/data/menu/*09.dds and the base game's ui_face00-02, 05, 06.dds:
                         package files data/menu/chara_SEL11, ui_chara11, ui_face11, g_face11.dds. Capability "packages".
                         Optional "seat": 12-15 (a character's seat): the names take NN = seat - 1, the pixels are the same.
                         Runs character-menu-art with Simon's reference and seat 12 by default. It cuts every
                         portrait where Nathan's face is in his: for another picture use character-menu-art
  character-menu-art     {"files": {"portrait.png": files/...}, "reference": "dlc:NN", "slot": n, "seat": 12-15,
                         "crops": {"select", "panel", "face": box}}   any character's menu textures from a portrait (nathan_menu_art.build), laid
                         out like the reference character's (official DLC NN's data/menu/*<slot>.dds; base game:
                         "base"): package files data/menu/chara_SEL, ui_chara, ui_face, g_face<seat - 1>.dds. The
                         HUD's face is the box "face", or a picture of its own: "files" names "hud.png" too, and
                         crops has no "face". The
                         face-panel frame is the recorded one for Simon's (dlc:15, slot 9), else Dana's rule over the
                         reference's panel and the base game's five. Without the reference's DLC: Simon's layout from
                         the base game's files (nathan_menu_art.base_layout). Capability "packages". (Audit A4)
  cotm-worm-art, cotm-cerberus-art, cotm-bomber-art   {}   the CotM enemies mod's (cotm-enemies, CATACOMBS_PORT.md
                         §5) art of one enemy each, from the ROM and the template sprites of official DLC 04 (8-bit Bat)
                         or 02 (Legion): package files data/enemy/<module>/ (the sprites its shot, soul and spell modules
                         draw) and kit outputs (its body sprite and portrait.png, for hodlib/cotmkit.py's enemy kit).
                         cotm-worm-art runs rom-sprite with the canned params hodlib/rom_art/cotm_worm.json
  cotm-voice-banks       {}   Cerberus's and the Skeleton Bomber's voice banks (cotm_enemy_audio): kit outputs only
  cotm-enemy-modules     {}   the three enemy modules (moduleclone.clone_module) from DLC 04/02's templates: kit outputs
  cotm-kit-modules       {}   the seven shot, soul and spell modules (moduleclone): package files dll/shot/dllshot*.dll
  module-clone           {template, name, slot, strings, set, what, art}: one clone of a DLC module (moduleclone.clone_spec, any
                         mod): an enemy template's in the enemy kit (<name>/module/<name>.dll), a shot template's in
                         the package (dll/shot/<name>.dll); "art": "template" also copies the template's sheets from
                         the player's DLC into the kit (<name>/sprites/<name>/; moduleclone.TEMPLATE_ART). Without a
                         slot (OpenHoD) the name is the mod's own and names the kit's folder only: the files have the
                         module's name on this PC, which the run's params get first (moduleclone.local_params)
                         (their host libraries are built on this PC beside the installed package: hodlib/cotmkit.py)
  card-icon-art          {"files": {"card_slot_icon_source.png": files/...}}   the Enchanted row's card icon
                         (card_icon_art.card_icon_from): the game's data/opd/menu/p_ui_equip0.opd and f_ui_equip1a.csr,
                         changed (overlays), and card-icon.json, the frames it added ({"card_frame", "card_dim_frame"}:
                         a "values" output, the computed settings of feature card-icon). Shared by Familiars and Nathan:
                         run on the files another mod already gave the icon, it finds it and changes nothing.
                         Capability "sprite-edit"
  debug-font-art         {}   a white 8x8 block (frame 0) and a 5x7 font (frames 32-126, the ASCII code) for flat
                         colour quads and short text tinted by the drawer (hodlib/debug_font_art.py; the Hitbox
                         overlay; a second sprite p_dbg01 holds a bold outlined font, frames 32-126): new files
                         data/opd/skill/dbg/p_dbg00.opd, f_dbg00.csr, c_dbg00.col and the same for dbg01 in the game's
                         effect sprite container (the player's data/opd/skill/rbc/ files). Capability "sprite-edit"
  item-icon-art          {"files": {"item_icon.png": files/...}, "sheet": "item" | "sub" | "armor" | "weapon",
                         "cell": n}   (up to 8 drawings: files "item_icon2.png" ... "item_icon8.png", in order, and
                         their cells "cell2" ... "cell8", each a different cell)
                         a mod's own 16x16 drawing (item_icons.with_drawing) in a free cell of the game's
                         icon sheet data/gimmick/icon/icon00_<sheet>.dds (the game's own, changed: an overlay); the
                         item's row names the cell (a consumable's icon word). Run on a sheet that already has it, it
                         changes nothing; a cell the game or another mod took is refused. Capability "sprite-edit"
  host-weapon-art        {"host": <character host template>}   a host character's weapon art
                         (CHARACTER_HOST_DESIGN.md §12g): the files its template's equipment weapon "art" lists
                         (charhost template.weapon_art: the starting weapon's p_wpNN.opd and the page and palette it
                         names), byte for byte from the player's own game after their sha256 check: package files
                         data/opd/weapon/wp/<name>. The game loads a DLC weapon row's sprite only from the package that
                         owns the row, and a host character's package owns its weapon row. Never shipped: the mod names
                         the kind, the loader copies. Capability "packages"
  host-body-art          {"from": <character>, "host": <frame template>, "sha256": <its body .opd's sha256>}
                         another base character's body art for a host character (hodlib/hostparts.py,
                         docs/research/charhost/CHARACTER_PARTS_DESIGN.md §3): its body .opd and the pages and palette
                         it names, byte for byte from the player's game, in data/opd/player/hostbody/ (the host package
                         takes them at its placeholder names). Optional "files" (own animations, hodlib/moveart.py) and
                         "costumes" ({"0"-"7": {"1"-"15": "rrggbb"}}: own colours in the palette's costume rows 0-7, in
                         a copy of the palette under a name of its own). Capability "packages"
  host-voice-bank        {"from": <voiced character>, "host": <frame template>, "seat": 12-15}   its VX_/VXJ_ banks with
                         the cues renamed to the frame's seat cue names and the banks to VX_CH<seat> (hostparts, §4):
                         data/sound/VX_CH.xsb/.xwb, VXJ_CH.xsb/.xwb. Optional "lines" ({"ATK1": source or null}: single
                         lines from another character or an own recording) and "files" ({"<name>.wav": "files/..."},
                         the recordings). Capability "packages"
  host-voice-lines       {"name": "K" + 8 hex digits, "cues": {"<NAME>": source}, "files" (recordings)}   a sound bank
                         of the character's own for its script and its select voice: cues VX_<name>_<NAME> (VXJ_ twin),
                         data/sound/VX_<name>.xsb/.xwb, VXJ_<name>.xsb/.xwb. Capability "packages"

Inputs: `disc`, anything with read_file(path) and sha256(path) over the disc files the kind reads (KINDS[kind]["disc"];
resources.Reader.dump gives one over the mod's raw/ files, never the disc itself), or for a ROM kind (KINDS[kind]["rom"])
the same over the ROM's files and ranges (ResourceFiles over the mod's raw/ files, RomFiles over the ROM itself on the
author's side), or None when the kind's source is optional and not given (KINDS[kind]["rom"]["fallback"]: the kind
makes what it can without it, perhaps nothing), and `read(game path)` -> bytes or
None, the game files as the mods above this one leave them (hodmod.Stack.get). made() runs a kind once per set of
inputs and keeps the result in memory and in the resources folder's out/ (local only, like the raw files): the next
check, or the next start of the tools, reuses it while the disc files and every game file the run read are the same.
"""
import hashlib
import json
import os
import re
import shutil
import sys
import threading
import time
import uuid

from . import gamepaths
from . import item_icons as _ii
from . import ooe_glyphs as _og
from . import romart as _ra
from . import romsound as _rs
from . import rompicture as _rp
from . import romweapon as _rw

VERSION = 3          # (part of every cache key: raise it when a converter's output changes; the code hash below reads
#                      source files, so a build without them keys by VERSION alone. 2: seat-aware outputs, 499a1fb;
#                      3: packed pages of Harmony of Dissonance and Aria of Sorrow without stripes)
AR = "data/opd/weapon/ar/"
ARU = "data/opd/player/aru/"
SOUND = "data/sound/"
OFFICIAL_PACKAGES = tuple(sorted(gamepaths.OFFICIAL_NAMES))
SOTN_USA = ("SLUS_000.67", "DRA.BIN", "BIN/WEAPON0.BIN", "BIN/F_GAME.BIN")
SERVANT_ART = ("BIN/F_GAME.BIN",) + tuple("SERVANT/%s_%03d.BIN" % (k, n) for n in range(5) for k in ("TT", "FT"))
SERVANT_SOUND = ("SLUS_000.67", "DRA.BIN") + tuple("SERVANT/SD_%s.%s" % (b, x) for b in ("FAIRY", "DEVIL", "SWORD")
                                                   for x in ("VH", "VB"))
# Nathan (the values are hodlib/cotm_nathan.py's, cotm_dss_art.py's, nathan_menu_art.py's and card_icon_art.py's, kept
# here so that this module does not import the converters; test_nathan_recipes.py checks they agree)
COTM_GAME_CODE = "AAME"
COTM_ROM = _og.range_key(0, 8 << 20)     # (the whole 8 MB ROM, taken into raw/ as one file)
DIVE_KICK_FILES = ("graves_down_spike.png", "graves_diagonal_spike.png")
MENU_PORTRAIT, CARD_DRAWING = "nathan_menu_art.png", "card_slot_icon_source.png"
MENU_ART = "portrait.png"   # (character-menu-art's carried portrait)
HUD_ART = "hud.png"          # (its HUD face as a picture of its own, when the mod has one)
FAMILIARS_ART = "art.json"   # (sotn-familiar-art {"behaviour": true}: the Lua Familiars' frame map, a behaviour data file)
MENU_REFERENCE_RE = re.compile(r"(dlc:[0-9][0-9]|base)\Z")
NATHAN_BODY, NATHAN_WEAPON = "data/opd/player/nathan/", "data/opd/weapon/wp/"
HOST_WEAPON = "data/opd/weapon/wp/"   # (host-weapon-art's package folder: every non-Alucard weapon's sprite folder)
MENU, EQUIP_MENU = "data/menu/", "data/opd/menu/"
ICONS = "data/gimmick/icon/"   # (the base item icon sheets: hodlib/item_icons.py)
ITEM_DRAWING2 = "item_icon2.png"   # (a second drawing, its cell "cell2": two items' icons in one overlay of the sheet)
ITEM_DRAWING = "item_icon.png"   # (item-icon-art's carried drawing; its sheets and their cells: item_icons.SHEETS)
MAX_ITEM_DRAWINGS = 8   # (item_icon.png + cell, then item_icon<k>.png + cell<k> for k = 2 to 8, as rom-icon's 8 icons)
ITEM_DRAWINGS = (ITEM_DRAWING,) + tuple("item_icon%d.png" % k for k in range(2, MAX_ITEM_DRAWINGS + 1))
ITEM_CELLS = ("cell",) + tuple("cell%d" % k for k in range(2, MAX_ITEM_DRAWINGS + 1))
ITEM_IDS = ("id",) + tuple("id%d" % k for k in range(2, MAX_ITEM_DRAWINGS + 1))   # (optional: the drawing may move to a
# free cell, and the mod's rows name it {"icon": id}: item_icons.place_icons)
ICON_SHEETS = _ii.SHEETS   # (their cells: item_icons.SHEET_CELLS)
SIMON_DATA = "dlc:15/data/"               # (Simon (8-bit)'s official DLC package, as hodmod.Stack reads it)
CARRIED_RE = re.compile(r"files/[A-Za-z0-9_\-./]{1,200}\Z")
# (the headers Nathan's module code includes, made by the art run: tools/nathanmodule ART_HEADERS, BODY_HEADERS; a
# "headers" output, written for the package's player module before it is installed: modpackage.write_headers)
NATHAN_HEADERS = ("nathan_dss_assets.h", "nathan_all_dss_assets.h", "nathan_salamander_assets.h",
                  "nathan_card_swap_assets.h", "nathan_uranus_assets.h", "nathan_tackle_assets.h")
# (cotm-nathan-art's behaviour data file for the host Nathan's dss.lua: the run's motion slots, ("data", name):
# nathan_dss_art_json)
NATHAN_DSS_ART = "dss_art.json"
# (dss_art.json "poses": the DSS script's names for the art run's pose lists)
_DSS_ART_POSES = {"diana": "kDianaFire", "jupiter": "kJupiterFire", "bomb": "kApolloBomb", "blast": "kApolloBlast",
                  "bat": "kSaturnBat", "bat_attack": "kSaturnBatAttack", "bat_fire": "kSaturnFire",
                  "impact": "kFireImpact", "crash_knife": "kCrashKnife", "crash_axe": "kCrashAxe",
                  "crash_holy": "kCrashHoly", "crash_cross": "kCrashCross", "crash_rock": "kCrashRock",
                  "crash_bible": "kCrashBible", "crash_javelin": "kCrashJavelin", "apollo_body": "kApolloBody",
                  "crash_body": "kCrashBody", "neptune_fire": "kNeptuneFire", "mars_body0": "kMarsBody0",
                  "mars_body1": "kMarsBody1", "mars_body2": "kMarsBody2", "mars_fire0": "kMarsFire0",
                  "mars_fire1": "kMarsFire1", "mars_fire2": "kMarsFire2"}


def nathan_dss_art_json(proxy):
    """dss_art.json from the art run's report["proxy"]: the whip's DSS slots per attribute (kMercurySlots[10][6],
    motions 187-192), Mars' (kAllMarsSlots[10][3]), the cast pose (kCastSlot, kCastSeconds) and the palette pulse's
    levels (kGoldLevels, kWhiteLevels): what proof-nathan-host/dss.lua reads as hod.data("dss-art")."""
    out = {"mercury_slots": [list(r) for r in proxy["kMercurySlots"]],
           "mars_slots": [list(r) for r in proxy["kAllMarsSlots"]],
           "cast_slot": proxy["kCastSlot"], "cast_seconds": proxy["kCastSeconds"],
           "gold_levels": proxy["kGoldLevels"], "white_levels": proxy["kWhiteLevels"]}
    # (step 4, the shots: frames of his body sprite. The named pose lists as [frame, ticks]; Dana's shared DSS art
    # kAllPoses / kAllSequences ([offset, count, ticks], an offset into all_poses) / kAllFx ([resource - 10][16]
    # phases -> a sequence) / kAllBounds (per frame from kAllDssFirst: left, top, right, bottom))
    out["poses"] = {k: [list(r) for r in proxy[v]] for k, v in _DSS_ART_POSES.items()}
    out["all"] = {"poses": [list(r) for r in proxy["kAllPoses"]], "sequences": [list(r) for r in proxy["kAllSequences"]],
                  "fx": [list(r) for r in proxy["kAllFx"]], "bounds": [list(r) for r in proxy["kAllBounds"]],
                  "first": proxy["kAllDssFirst"], "end": proxy["kAllDssEnd"]}
    # (step 5, Uranus: the summon body's pose lists, the effect timelines' first frames, the beam, the Black Dog aura
    # (poses, raw bounds), the cores [10][ticks] of [frame, x, y, sx, sy], the particles [id, left, top, right,
    # bottom] and ticks [10][ticks] of [first, count])
    out["summon"] = {"enter": proxy["kSummonEnter"], "float": proxy["kSummonFloat"], "exit": proxy["kSummonExit"],
                     "effects": list(proxy["kSummonEffects"]), "effect_frames": proxy["kSummonEffectFrames"],
                     "beam": proxy["kSummonBeamFrame"], "opacity": proxy["kSummonOpacity"],
                     "aura": proxy["kBlackDogAura"], "aura_bounds": proxy["kBlackDogAuraBounds"],
                     "cores": proxy["kSummonCores"], "particles": proxy["kSummonParticles"],
                     "ticks": proxy["kSummonTicks"]}
    # (step 6, the drawing: the base frames' tint flags (as the tintable frame numbers) and effect layers (0 = none),
    # the Salamander body frames, the all-DSS body range, the palette rows, kAllBody's rows (sequence numbers), the
    # moving shield's and the wind slash's frames, the first card picture)
    out["body"] = {"base_frames": proxy["kBaseFrames"],
                   "tintable": [i for i, f in enumerate(proxy["kBodyTintable"]) if f],
                   "effects": [0 if e == 0xFFFFFFFF else e for e in proxy["kBodyEffects"]],
                   "salamander": list(proxy["SalamanderBody"]), "all_body_first": proxy["kAllDssBodyFirst"],
                   "all_end": proxy["kAllDssEnd"], "gold": proxy["kGoldPalette"], "white": proxy["kWhitePalette"],
                   "costume": proxy["kCostumePalette"], "rows": proxy["kAllBody"],
                   "shield": list(proxy["kMovingShieldFrames"]), "wind": proxy["kWindSlashes"],
                   "wind_charge": list(proxy["kWindChargeFrames"]), "card_first": proxy["kCardArtFirst"]}
    if len(out["body"]["effects"]) != proxy["kBaseFrames"] or len(out["body"]["shield"]) != 3 or \
            len(out["body"]["wind_charge"]) != 4:
        raise RecipeError("cotm-nathan-art: the run's body tables don't match its base frames")
    if len(out["summon"]["ticks"]) != 10 or len(out["summon"]["cores"]) != 10 or len(out["summon"]["effects"]) != 10             or len(out["summon"]["aura"]) != 7 or len(out["summon"]["aura_bounds"]) != 7:
        raise RecipeError("cotm-nathan-art: the run's summon tables are not [10] rows and 7 aura poses")
    if len(out["all"]["bounds"]) != proxy["kAllDssEnd"] - proxy["kAllDssFirst"] or len(out["all"]["fx"]) != 91:
        raise RecipeError("cotm-nathan-art: the run's shared DSS art tables don't match their frame range")
    if len(out["mercury_slots"]) != 10 or any(len(r) != 6 for r in out["mercury_slots"]) or \
            len(out["mars_slots"]) != 10 or any(len(r) != 3 for r in out["mars_slots"]):
        raise RecipeError("cotm-nathan-art: the run's motion slots are not [10][6] and [10][3]")
    return (json.dumps(out, sort_keys=True, separators=(",", ":")) + "\n").encode("ascii")
# The CotM enemies (cotm-enemies, CATACOMBS_PORT.md §5; the names are hodlib/moduleclone.py's, kept here so that this
# module does not import the converters: test_cotm_enemies_mod.py checks they agree). Each art kind makes one enemy's
# body sprite and Compendium picture (kit outputs: <module>/sprites/<module>/..., <module>/portrait.png) and the
# sprites its kit modules draw (package outputs, data/enemy/<module>/ of the mod's kit package). File stems are ours
# (Q6): the modules name p_<Stem>.opd, the shots p_<Stem>w / p_Cerbss / p_SBombs.opd, the worm's soul p_PWorms.opd.
COTM_ENEMIES = ("DLL_PWorm", "DLL_Cerbs", "DLL_SBomb")
COTM_KIT_MODULES = ("dllshotPWorm", "dllshotSoulPWorm", "dllshotCerbs", "dllshotSoulCerbs", "dllshotLearnCerbs",
                    "dllshotSBomb", "dllshotSoulSBomb")
COTM_ART = {"cotm-worm-art": "DLL_PWorm", "cotm-cerberus-art": "DLL_Cerbs", "cotm-bomber-art": "DLL_SBomb"}
COTM_STEMS = {"DLL_PWorm": ("PWorm", "PWrmw", "PWrms"),   # (body, shot page / palette, the soul's own page / palette)
              "DLL_Cerbs": ("Cerbs", "Cerbss", None), "DLL_SBomb": ("SBomb", "SBombs", None)}
COTM_SHOTS = {"DLL_PWorm": re.compile(r"p_PWorm[ws]\.opd|f_PWrm[ws]\.csr|c_PWrm[ws]\.col\Z"),
              "DLL_Cerbs": re.compile(r"p_Cerbss\.opd|c_Cerbss\.col|f_Cerbss_\d\d\.csr\Z"),
              "DLL_SBomb": re.compile(r"p_SBombs\.opd|c_SBombs\.col|f_SBombs_\d\d\.csr\Z")}
COTM_VOICES = {"DLL_Cerbs": ("cerberus", "ENEMY_CERBERUS"), "DLL_SBomb": ("skeleton_bomber", "ENEMY_SBOMBER")}
COTM_DLC = {"DLL_PWorm": 4, "DLL_Cerbs": 2, "DLL_SBomb": 4}   # (the official DLC whose sprite is the body's template)
KINDS = {
    "sotn-rod-sprite": {"disc": ("BIN/WEAPON0.BIN",)},
    "sotn-shield-spells": {"disc": SOTN_USA},
    "sotn-shield-rod-bank": {"disc": ("SLUS_000.67", "DRA.BIN")},
    "sotn-familiar-art": {"disc": SERVANT_ART},
    "sotn-familiar-bank": {"disc": SERVANT_SOUND},
    "sotn-card-icon": {"disc": ("DRA.BIN",)},
    # (ROM kinds: the source kind and game code, the ROM files and ranges ("@0x<offset>:<size>") read, and whether the
    # kind runs without the source (fallback: its outputs then differ, or there are none))
    "ooe-refectio-art": {"rom": {"kind": "nds-rom", "game_code": _og.OOE_GAME_CODE, "inputs": _og.REFECTIO_INPUTS,
                                 "fallback": True}},
    "ooe-arma-custos-art": {"rom": {"kind": "nds-rom", "game_code": _og.OOE_GAME_CODE, "inputs": _og.ARMA_INPUTS,
                                    "fallback": True}},
    # (Nathan: "carried" names the mod's own files a kind reads, "package" the package folders its outputs go in,
    # "game" a kind that reads no dump at all, only the game's files)
    "cotm-nathan-art": {"rom": {"kind": "gba-rom", "game_code": COTM_GAME_CODE, "inputs": (COTM_ROM,),
                                "fallback": False},
                        "carried": DIVE_KICK_FILES, "package": (NATHAN_BODY, NATHAN_WEAPON)},
    "cotm-nathan-bank": {"rom": {"kind": "gba-rom", "game_code": COTM_GAME_CODE, "inputs": (COTM_ROM,),
                                 "fallback": False}, "package": (SOUND,)},
    "nathan-module": {"game": True, "package": ("data/player/",)},
    "nathan-menu-art": {"game": True, "carried": (MENU_PORTRAIT,), "package": (MENU,)},
    "character-menu-art": {"game": True, "carried": (MENU_ART,), "package": (MENU,)},   # (generic, audit A4)
    "card-icon-art": {"game": True, "carried": (CARD_DRAWING,)},
    "item-icon-art": {"game": True, "carried": (ITEM_DRAWING,)},
    "debug-font-art": {"game": True},   # (generic: the debug-draw art, hodlib/debug_font_art.py)
    # (the CotM enemies, cotm-enemies: "kit" names a kind whose outputs, or some of them, go in the mod's enemy kit
    # on this PC, hodlib/cotmkit.py: never a game file, never in a package)
    "cotm-worm-art": {"rom": {"kind": "gba-rom", "game_code": COTM_GAME_CODE, "inputs": (COTM_ROM,), "fallback": False},
                      "package": ("data/enemy/DLL_PWorm/",), "kit": True},
    "cotm-cerberus-art": {"rom": {"kind": "gba-rom", "game_code": COTM_GAME_CODE, "inputs": (COTM_ROM,),
                                  "fallback": False}, "package": ("data/enemy/DLL_Cerbs/",), "kit": True},
    "cotm-bomber-art": {"rom": {"kind": "gba-rom", "game_code": COTM_GAME_CODE, "inputs": (COTM_ROM,),
                                "fallback": False}, "package": ("data/enemy/DLL_SBomb/",), "kit": True},
    "cotm-voice-banks": {"rom": {"kind": "gba-rom", "game_code": COTM_GAME_CODE, "inputs": (COTM_ROM,),
                                 "fallback": False}, "kit": True},
    "cotm-enemy-modules": {"game": True, "kit": True},
    "cotm-kit-modules": {"game": True, "package": ("dll/shot/",)},
    "module-clone": {"game": True, "kit": True, "package": ("dll/shot/",)},   # (generic, audit A2)
    # (a host character's weapon art, CHARACTER_HOST_DESIGN.md 12g: the game's own files, copied, never shipped)
    "host-weapon-art": {"game": True, "package": (HOST_WEAPON,)},
    # (a host character's body art and voices from another base character, hodlib/hostparts.py: copied, never shipped)
    "host-body-art": {"game": True, "package": ("data/opd/player/hostbody/",)},
    "host-voice-bank": {"game": True, "package": (SOUND,)},
    "host-voice-lines": {"game": True, "package": (SOUND,)},
    # (the generic ROM art kind: its ROM, inputs, fallback, carried files, capability and package folders are its
    # params', hodlib/romart.py; "package" here only lists it among the kinds a package's make may name)
    "rom-sprite": {"generic": True, "package": ()},
    "rom-sound": {"generic": True, "package": ()},   # (the generic ROM sound kind, hodlib/romsound.py)
    "rom-icon": {"generic": True},   # (the generic ROM icon kind, hodlib/item_icons.py: game files only, no package)
    "rom-weapon": {"generic": True},   # (the generic SotN weapon sprite kind, hodlib/romweapon.py: new game files)
    "rom-picture": {"generic": True},   # (one picture of a PC-98 disk as a .png, hodlib/rompicture.py: a portrait for "menu_art")
}
# (a kind's capability; rom-sprite's is its ROM's, capability(kind, params), so it is not in this table)
CAPABILITY = {k: ("ooe-convert" if v["rom"]["game_code"] == _og.OOE_GAME_CODE else "cotm-convert") if "rom" in v else
              "sotn-convert" if "disc" in v else "sprite-edit" if k in ("card-icon-art", "item-icon-art", "debug-font-art") else "packages"
              for k, v in KINDS.items() if not v.get("generic")}
GENERIC_KINDS = tuple(k for k, v in KINDS.items() if v.get("generic"))
OOE_KINDS = {"ooe-refectio-art": ("refectio", _og.REFECTIO_FOLDER, _og.REFECTIO_NAME),
             "ooe-arma-custos-art": ("arma-custos", _og.ARMA_FOLDER, _og.ARMA_NAME)}
# (kinds whose outputs are files of the mod's own package: only a package's "make" uses them)
PACKAGE_KINDS = tuple(k for k, v in KINDS.items() if "package" in v)


def _generic(kind, p):
    """rom-sprite's or rom-sound's parsed params (RecipeError without them)."""
    if not isinstance(p, dict) or "rom" not in p:
        raise RecipeError("%s: its ROM, inputs and outputs are its params'" % kind)
    return p


def _gen(kind):
    """The module of a generic kind (romart for rom-sprite, romsound for rom-sound, item_icons for rom-icon, romweapon
    for rom-weapon, rompicture for rom-picture)."""
    return {"rom-sound": _rs, "rom-icon": _ii, "rom-weapon": _rw, "rom-picture": _rp}.get(kind, _ra)


def rom_of(kind, p=None):
    """{kind (dump kind), game_code, inputs, fallback} of a ROM kind (rom-sprite's from its parsed params), None for a
    kind that reads no ROM."""
    if KINDS[kind].get("generic"):
        return _gen(kind).rom_spec(_generic(kind, p))
    return KINDS[kind].get("rom")


def capability(kind, p=None):
    """The capability a mod names to use the kind (rom-sprite: its ROM's, ooe-convert or cotm-convert)."""
    if KINDS[kind].get("generic"):
        return _gen(kind).rom_spec(_generic(kind, p))["capability"]
    return CAPABILITY[kind]


def inputs(kind, p=None):
    """The source files (and ROM ranges) a kind reads (none for a kind that reads only the game's files)."""
    k = KINDS[kind]
    if k.get("generic"):
        return rom_of(kind, p)["inputs"]
    return k["disc"] if "disc" in k else k["rom"]["inputs"] if "rom" in k else ()


def source_kind(kind, p=None):
    """The kind of dump a kind's inputs come from (resources.KINDS), None for a kind that reads none."""
    k = KINDS[kind]
    if k.get("generic"):
        return rom_of(kind, p)["kind"]
    return "ps1-disc" if "disc" in k else k["rom"]["kind"] if "rom" in k else None


def is_game(kind):
    """Whether the kind reads no dump at all (only the game's files and the mod's own)."""
    return bool(KINDS[kind].get("game"))


def fallback(kind, p=None):
    """Whether the kind runs without its source (an optional one not given)."""
    rom = rom_of(kind, p)
    return bool(rom and rom.get("fallback"))


def carried(kind, p):
    """{name the converter knows: the mod's file (files/...)} for the mod's own files a kind reads (its params;
    rom-sprite: the pages its fallback reads, by their own names)."""
    if KINDS[kind].get("generic"):
        return _gen(kind).carried(_generic(kind, p))
    if kind in HOST_FILES:   # (own animations' spec and PNGs, own recordings, when the character has any)
        return dict(p.get("files") or {})
    return dict(p.get("files", {})) if KINDS[kind].get("carried") else {}


def fallback_note(kind, p):
    """What the kind's no-source art is, in the mod's words (rom-sprite's fallback "note"), None without one: the
    Mod Loader's description of a mod tells the player what they get without the ROM (audit A8)."""
    if kind == "rom-sprite":
        return _ra.fallback_note(_generic(kind, p))
    return None


def package_folders(kind, p=None):
    """The folders of the mod's package the kind's package outputs go in (a package's make may name each)."""
    if KINDS[kind].get("generic"):
        return _gen(kind).package_folders(_generic(kind, p))
    return tuple(KINDS[kind].get("package", ()))


def _code_key(dump_kind):
    """The key of a resources accept entry that holds a dump's game code: a PS1 disc's volume id (a generic kind's
    "rom" for a disc is that id, romsound.ROMS), an NDS or GBA ROM's game code."""
    return "volume_id" if dump_kind == "ps1-disc" else "game_code"


def rom_codes(rom):
    """The game codes a ROM kind's run reads (rom_of's): its own, and the releases that keep its offsets (a generic
    kind's game_codes, hodlib/gba_art.codes: Circle of the Moon and Harmony of Dissonance's European ROMs run the USA
    code's recipes)."""
    return tuple(rom.get("game_codes") or (rom["game_code"],))


def source_of(spec, kind, p=None):
    """The id of the source of a parsed resources block (resources.Resources.spec) that a ROM or disc kind reads:
    the first one of its dump kind (accepting its game code, for a ROM) that is required, or optional when the kind
    runs without it, and whose taken files hold every input; None when there is none or the kind reads no dump."""
    if is_game(kind):
        return None
    rom = rom_of(kind, p)
    for s in spec["sources"]:
        if s["kind"] != source_kind(kind, p) or (not s.get("required", True) and not fallback(kind, p)):
            continue
        if rom is not None and not any(a.get(_code_key(s["kind"])) in rom_codes(rom) for a in s["accept"]):
            continue
        have = {f["get"]["path"] if "path" in f["get"] else _og.range_key(f["get"]["offset"], f["get"]["size"])
                for f in spec["files"] if f["from"] == s["id"]}
        if all(x in have for x in inputs(kind, p)):
            return s["id"]
    return None
# (feature data files a kind makes: feature id -> file names; hodmod.FEATURE_DATA lists what each feature reads)
FEATURE_FILES = {"sotn-shield-spells": {"shield-rod": ("shield-rod.dat",)},
                 "sotn-familiar-art": {"familiars": ("familiars.dat",)},
                 "cotm-nathan-art": {"nathan-dss": ("nathan-dss.dat",)}}
# (computed settings a kind makes: feature id -> the output that holds them, JSON {key: whole number}; the loader puts
# them into that feature's settings file, hodmod.hub_settings_text)
VALUES_FILES = {"card-icon-art": {"card-icon": "card-icon.json"}}
MAX_KEPT = 3         # (cached runs kept per kind and disc, in memory and in out/)
MAX_KEPT_KIND = 4    # (cached runs kept per kind in out/, whatever the disc, params or converter: _prune_kind; at least
#                      2, a fallback kind's runs with and without its optional source)
# (the converters' own code: its hash is part of every cache key too, so an update of the tools never serves outputs
# an older converter made, even when VERSION was not raised)
CODE_FILES = ("resrecipes.py", "sotn_sprites.py", "sotn_trace.py", "sotn_shieldrod.py", "sotn_familiars.py", "sotn_audio.py",
              "ps1audio.py", "r3000.py", "ooe_glyphs.py",
              "cotm_nathan.py", "cotm_dss_art.py", "cotm_trace.py", "arm7.py", "nathan_dss_data.py",
              "cotm_nathan_audio.py", "gba_m4a.py", "xexclone.py", "enemyclone.py", "nathan_menu_art.py", "dds.py",
              "card_icon_art.py", "cotm_gfx.py", "cotm_enemy_art.py", "cotm_cerberus_art.py", "cotm_bomber_art.py",
              "gba_art.py",   # (the GBA releases and readers: romart, item_icons and romsound run on it)
              "cotm_enemy_audio.py", "moduleclone.py", "relocmodule.py", "gamepaths.py",   # (gamepaths: nathan_menu_art imports it)
              "item_icons.py", "romart.py", "rom_art/refectio.json", "rom_art/arma_custos.json", "rom_art/cotm_worm.json",
              "romsound.py", "pc98.py", "dxlib.py", "pcgames.py", "fsb5vorbis.py", "fsb5/vorbis_headers.bin", "cavestory_lamulana.py", "j2me.py", "inti.py", "nes_gfx.py", "nes_sound.py", "nes_cpu.py", "rom_art/nathan_bank.json", "rom_art/cotm_voices.json", "xact.py",
              "rom_art/shield_rod_bank.json", "rom_art/familiar_bank.json", "rom_art/sotn_card_icon.json",
              "romweapon.py", "rompicture.py", "rom_art/nathan_kicks.json", "rom_art/shield_rod_sprite.json", "debug_font_art.py",
              "debug_font_bold.py")
CODE_FILES += ("hostparts.py", "moveart.py", "scratch/artpack.py", "scratch/opdfile.py", "scratch/csrcol.py")
#              (host-body-art, host-voice-bank; moveart and the scratch packer: host-body-art's own animations)
CODE_FILES += ("nds_sseq.py",)   # (rom-sound sdat-seq: romsound plays a DS game's short sequences with it)
CODE_FILES += ("../import_music.py",)   # (its built-in MIDI synthesizer renders rom-sound j2me-midi: hodlib/j2me.py)
# (the old kinds that run rom-sprite, or rom-sound, with canned params: kind -> its file in rom_art/)
CANNED = {"ooe-refectio-art": "refectio.json", "ooe-arma-custos-art": "arma_custos.json",
          "cotm-worm-art": "cotm_worm.json", "cotm-nathan-bank": "nathan_bank.json",
          "cotm-voice-banks": "cotm_voices.json", "sotn-shield-rod-bank": "shield_rod_bank.json",
          "sotn-familiar-bank": "familiar_bank.json"}
# (their canned params are rom-sound's; the sotn- ones run from the SotN disc, its banks in the "cvhd" layout)
CANNED_SOUND = ("cotm-nathan-bank", "cotm-voice-banks", "sotn-shield-rod-bank", "sotn-familiar-bank")
CANNED["sotn-card-icon"] = "sotn_card_icon.json"   # (rom-icon's canned params: relic 18's icon in cell 81 of sub)
CANNED_ICON = ("sotn-card-icon",)
CANNED_WEAPON = {"sotn-rod-sprite": "shield_rod_sprite.json"}   # (rom-weapon's canned params without sprite_id and
_CANNED = {}                                                    # package: those stay the old kind's own params)


def _canned_raw(kind):
    """The JSON of an old kind's partial canned params (CANNED_WEAPON: completed by the kind's own params)."""
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "rom_art", CANNED_WEAPON[kind])
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError) as e:
        raise RecipeError("%s: its recipe %s can't be read (%s)" % (kind, CANNED_WEAPON[kind], e)) from None


def canned(kind):
    """The parsed rom-sprite (or rom-sound) params an old kind runs with (hodlib/rom_art/<file>, read once per
    start)."""
    if kind not in _CANNED:
        path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "rom_art", CANNED[kind])
        try:
            with open(path, encoding="utf-8") as f:
                _CANNED[kind] = (_rs if kind in CANNED_SOUND else _ii if kind in CANNED_ICON else _ra).parse(
                    json.load(f))
        except (OSError, ValueError) as e:   # (a broken install, or a recipe file that isn't valid)
            raise RecipeError("%s: its recipe %s can't be read (%s)" % (kind, CANNED[kind], e)) from None
    return _CANNED[kind]
NAME_RE = re.compile(r"[A-Za-z0-9_.-]{1,64}\Z")   # (an output's name: a plain file name, in out/ and in the index)
_CODE_HASH = None


def source_code_hash(here=None):
    """-> (the sha256 of the converters' source files (CODE_FILES, beside this one), whether every file was there)."""
    h = hashlib.sha256()
    here = here or os.path.dirname(os.path.abspath(__file__))
    complete = True
    for name in CODE_FILES:
        h.update(name.encode() + b"\0")
        try:
            with open(os.path.join(here, name), "rb") as f:
                h.update(f.read())
        except OSError:   # (a file missing from a broken install: a key of its own, and the run fails anyway)
            h.update(b"missing")
            complete = False
        h.update(b"\0")
    return h.hexdigest(), complete


CODE_HASH_FILE = "code_hash.txt"


def _stamped_code_hash():
    """The code hash the compiled program was built with (tools/build_exe.py writes it to code_hash.txt next to
    hodtools.exe, and make_package ships it: the converters' .py files are compiled into the exe there), or None."""
    for d in {os.path.dirname(os.path.abspath(x)) for x in (sys.executable, sys.argv[0] if sys.argv else "") if x}:
        try:
            with open(os.path.join(d, CODE_HASH_FILE), encoding="ascii") as f:
                v = f.read().strip()
        except (OSError, ValueError):
            continue
        if re.fullmatch(r"[0-9a-f]{64}", v):
            return v
    return None


def code_hash():
    """The sha256 of the converters' source files (CODE_FILES, beside this one), read once per start. In the compiled
    program, which has no .py files, the hash of the sources it was built from (code_hash.txt): the cache key then
    changes with every build whose converters changed, not only when VERSION is raised."""
    global _CODE_HASH
    if _CODE_HASH is None:
        h, complete = source_code_hash()
        _CODE_HASH = h if complete else (_stamped_code_hash() or h)
    return _CODE_HASH


STOP = None   # (the phone's app: a function that says whether the player pressed Stop; asked at each file a run reads)


class Stopped(BaseException):
    """The player stopped the run. No Exception: a mod whose files were not made is no mod that can't be made."""


def stopped():
    if STOP and STOP():
        raise Stopped()


class RecipeError(ValueError):
    """A resource recipe whose parameters are not valid, or whose inputs are not what it can convert."""


class MissingFile(RecipeError):
    """A file of the game that a kind reads is not there (made())."""


def _whole(v, lo, hi):
    return isinstance(v, int) and not isinstance(v, bool) and lo <= v <= hi


def parse(kind, p):
    """The params checked and normalised; raises RecipeError."""
    if kind not in KINDS:
        raise RecipeError("resource recipe kind is one of %s" % ", ".join(KINDS))
    if not isinstance(p, dict):
        raise RecipeError("%s: params are an object" % kind)
    if kind == "sotn-rod-sprite":
        sid, pkg = p.get("sprite_id"), p.get("package")
        if set(p) != {"sprite_id", "package"} or not _whole(sid, 1, 255) or not _whole(pkg, 1, 99) or \
                pkg not in OFFICIAL_PACKAGES:
            raise RecipeError("sotn-rod-sprite: params are {sprite_id: 1 to 255, package: the official DLC package "
                              "that holds the rod's weapon row}")
        return {"sprite_id": sid, "package": pkg}
    if kind in OOE_KINDS:   # (the frame layout the HoD proxy draws by: run() refuses art that is laid out otherwise)
        keys = _og.LAYOUTS[OOE_KINDS[kind][0]]
        if set(p) != set(keys) or not all(_whole(p[k], 1 if k.endswith(("_frames", "_bands")) else 0, 255) for k in keys):
            raise RecipeError("%s: params are the frame layout {%s}, whole numbers (frame counts from 1)" % (
                kind, ", ".join(keys)))
        return {k: p[k] for k in keys}
    if kind == "item-icon-art":   # (the drawing, and the sheet and free cell it goes in)
        fl, sheet = p.get("files"), p.get("sheet")
        n = len(fl) if isinstance(fl, dict) else 0   # (drawings 1 to n: item_icon.png, item_icon2.png, ... in order,
        names, cells = ITEM_DRAWINGS[:n], ITEM_CELLS[:n]   # each with its own cell, cell2, ...)
        ids = [k for k in ITEM_IDS[:n] if k in p]
        try:
            for k in ids:
                _ii.check_id(p[k], "item-icon-art %s" % k)
        except _ii.IconError as e:
            raise RecipeError(str(e)) from None
        if len({p[k] for k in ids}) != len(ids):
            raise RecipeError("item-icon-art: an icon id is used twice")
        if not 1 <= n <= MAX_ITEM_DRAWINGS or set(fl) != set(names) or \
                set(p) != {"files", "sheet"} | set(cells) | set(ids) or \
                sheet not in ICON_SHEETS or not all(_whole(p[c], 0, _ii.SHEET_CELLS[sheet] - 1) for c in cells) or \
                len({p[c] for c in cells}) != n or \
                not all(isinstance(fl[d], str) and CARRIED_RE.match(fl[d]) and
                        not any(x in ("", ".", "..") for x in fl[d].split("/")) for d in names):
            raise RecipeError("item-icon-art: params are {files: {%s: the mod's file, files/...}, sheet: %s, cell: %s} "
                              "and optionally id (up to %d drawings: %s ... %s with cell2 ... cell%d and id2 ... "
                              "id%d, every cell different)" % (
                                  ITEM_DRAWING, " | ".join(ICON_SHEETS), _ii.SHEET_CELLS_TEXT, MAX_ITEM_DRAWINGS,
                                  ITEM_DRAWING2, ITEM_DRAWINGS[-1], MAX_ITEM_DRAWINGS, MAX_ITEM_DRAWINGS))
        return {"files": {d: fl[d] for d in names}, "sheet": sheet, **{c: p[c] for c in cells},
                **{k: p[k] for k in ids}}
    if kind == "rom-sprite":   # (the generic ROM art kind: hodlib/romart.py checks and normalises its params)
        try:
            return _ra.parse(p)
        except _ra.RomArtError as e:
            raise RecipeError("rom-sprite: %s" % e) from None
        except (TypeError, KeyError, AttributeError, OverflowError) as e:   # (a value of the wrong type somewhere in the params)
            raise RecipeError("rom-sprite: a value of the wrong type in the params (%s)" % e) from None
    if kind == "rom-sound":   # (the generic ROM sound kind: hodlib/romsound.py checks and normalises its params)
        try:
            return _rs.parse(p)
        except _rs.RomSoundError as e:
            raise RecipeError("rom-sound: %s" % e) from None
        except (TypeError, KeyError, AttributeError, OverflowError) as e:
            raise RecipeError("rom-sound: a value of the wrong type in the params (%s)" % e) from None
    if kind == "sotn-familiar-art":   # ({}: the compiled feature's familiars.dat; {"behaviour": true}: the Lua
        if p and (set(p) != {"behaviour"} or p["behaviour"] is not True):   # Familiars' art.json (a behaviour data
            raise RecipeError("sotn-familiar-art: params are {} (familiars.dat for the familiars feature) or "   # file,
                              "{\"behaviour\": true} (art.json for a behaviour block's data)")       # audit C3) instead
        return {"behaviour": True} if p else {}
    if kind == "rom-weapon":   # (the generic SotN weapon sprite kind: hodlib/romweapon.py checks its params)
        try:
            return _rw.parse(p)
        except _rw.RomWeaponError as e:
            raise RecipeError("rom-weapon: %s" % e) from None
        except (TypeError, KeyError, AttributeError, OverflowError, ValueError) as e:
            raise RecipeError("rom-weapon: a value of the wrong type in the params (%s)" % e) from None
    if kind == "rom-icon":   # (the generic ROM icon kind: hodlib/item_icons.py checks and normalises its params)
        try:
            return _ii.parse(p)
        except _ii.IconError as e:
            raise RecipeError("rom-icon: %s" % e) from None
        except (TypeError, KeyError, AttributeError, OverflowError) as e:
            raise RecipeError("rom-icon: a value of the wrong type in the params (%s)" % e) from None
    if kind == "rom-picture":   # (hodlib/rompicture.py checks its params)
        try:
            return _rp.parse(p)
        except _rp.RomPictureError as e:
            raise RecipeError("rom-picture: %s" % e) from None
    if kind == "module-clone":   # (a DLC module's clone: moduleclone.clone_spec checks it; slot "0x..." or a number)
        from . import moduleclone
        try:
            if moduleclone.LOCAL in p:
                raise moduleclone.ModuleCloneError("module-clone: unknown key %s" % moduleclone.LOCAL)
            slot = moduleclone.clone_spec(p, "module-clone")["slot"]
        except moduleclone.ModuleCloneError as e:
            raise RecipeError(str(e)) from None
        return dict({k: p[k] for k in ("template", "name", "strings", "set", "what", "art") if k in p},
                    **({} if slot is None else {"slot": slot}))   # (no slot: made for any address)
    if kind == "character-menu-art":   # (any character's menu textures from a portrait, audit A4)
        fl, ref, slot, seat = p.get("files"), p.get("reference"), p.get("slot"), p.get("seat")
        if not set(p) <= {"files", "reference", "slot", "seat", "crops"} or not isinstance(fl, dict) or \
                not {MENU_ART} <= set(fl) <= {MENU_ART, HUD_ART} or \
                not all(isinstance(v, str) and CARRIED_RE.match(v) and not any(x in ("", ".", "..") for x in v.split("/"))
                        for v in fl.values()) or \
                not isinstance(ref, str) or not MENU_REFERENCE_RE.match(ref) or \
                (ref != "base" and int(ref[4:]) not in OFFICIAL_PACKAGES) or not _whole(slot, 0, 15) or \
                not _whole(seat, 12, 15):
            raise RecipeError("character-menu-art: params are {files: {%s: the mod's file, files/...}, reference: "
                              "\"dlc:NN\" (an official DLC package) or \"base\", slot: the reference character's "
                              "menu number 0 to 15, seat: 12 to 15, crops: {select, panel, face: [left, top, right, "
                              "bottom] as parts of the portrait}}" % MENU_ART)
        if "crops" not in p:
            raise RecipeError("character-menu-art: crops is missing: which parts of the portrait are the HUD's face (\"face\"), "
                              "the face panel (\"panel\") and the select picture (\"select\"), each [left, top, right, bottom] "
                              "from 0 to 1")
        from . import nathan_menu_art as nm
        try:
            nm._check_crops(p["crops"], HUD_ART in fl)
        except (nm.NathanMenuArtError, TypeError, ValueError, AttributeError) as e:
            raise RecipeError("character-menu-art: crops: %s" % e) from None
        return {"files": dict(fl), "reference": ref, "slot": slot, "seat": seat,
                "crops": {k: list(v) for k, v in p["crops"].items()}}
    if kind == "host-weapon-art":   # (the character host template whose weapon art the package copies)
        if set(p) != {"host"} or not _host_art(p["host"]):
            raise RecipeError("host-weapon-art: params are {host: a character host template whose equipment weapon "
                              "lists its art}")
        return {"host": p["host"]}
    if kind in HOST_FILES:   # (hodlib/hostparts.py)
        return _host_parts_params(kind, p)
    seat = None
    if kind == "nathan-menu-art" and "seat" in p:   # (the character's seat 12-15: names the textures, NN = seat - 1)
        seat = p["seat"]
        if not _whole(seat, 12, 15):
            raise RecipeError("nathan-menu-art: seat is a character seat, 12 to 15")
        p = {k: v for k, v in p.items() if k != "seat"}
    weapon = None
    if kind == "cotm-nathan-art" and "weapon" in p:   # ("game": the weapon sprite files are game files, NATHAN_WEAPON_GAME)
        weapon = p["weapon"]
        if weapon != "game":
            raise RecipeError("cotm-nathan-art: weapon is \"game\" (the weapon sprite files as game files) or left out")
        p = {k: v for k, v in p.items() if k != "weapon"}
    if kind == "cotm-nathan-art" and "kicks" in p:   # (the two dive kicks cut from the ROM: no file of the mod's)
        if p != {"kicks": "rom"}:
            raise RecipeError("cotm-nathan-art: kicks is \"rom\", without files")
        return {"kicks": "rom", **({"weapon": weapon} if weapon is not None else {})}
    roles = KINDS[kind].get("carried")
    if roles:   # (the mod's own files the converter reads: each named once, by the name the converter knows)
        fl = p.get("files")
        if set(p) != {"files"} or not isinstance(fl, dict) or set(fl) != set(roles) or \
                not all(isinstance(v, str) and CARRIED_RE.match(v) and not any(x in ("", ".", "..") for x in v.split("/"))
                        for v in fl.values()):
            raise RecipeError("%s: params are {files: {%s: the mod's file, files/...}}" % (kind, ", ".join(roles)))
        return {"files": {r: fl[r] for r in roles}, **({"seat": seat} if seat is not None else {}),
                **({"weapon": weapon} if weapon is not None else {})}
    if p:
        raise RecipeError("%s: takes no params" % kind)
    return {}


def output(kind, p, name):
    """Where an output of the kind goes: ("file", game path as the game names it, new) or ("feature", feature id);
    RecipeError for a name this kind never makes."""
    if not isinstance(name, str):
        raise RecipeError("%s: output is a file name" % kind)
    if kind == "sotn-rod-sprite":
        s = p["sprite_id"]
        if name in ("P_ARSW%02X.OPD" % s, "T_ARSW%02X.CSR" % s, "T_ARSW%02XB.CSR" % s):
            return ("file", "dlc:%02d/%s%s" % (p["package"], AR, name), True)
    elif kind in OOE_KINDS:
        _glyph, folder, stem = OOE_KINDS[kind]
        if re.fullmatch(r"p_%s\.opd|c_%s\.col|f_%s(_[1-9])?\.csr" % (stem, stem, stem), name):
            return ("file", folder + name, True)
    elif kind == "sotn-shield-spells":
        if re.fullmatch(r"P_ARSH[0-9A-F]{2}\.OPD|C_ARSH[0-9A-F]{2}\.COL", name):
            return ("file", AR + name, False)
        if re.fullmatch(r"T_SF[0-9A-F]{2}[0-3]\.CSR|T_SFNOTICE\.CSR", name):
            return ("file", AR + name, True)
        for fid, names in FEATURE_FILES[kind].items():
            if name in names:
                return ("feature", fid)
    elif kind == "sotn-shield-rod-bank":
        if name in ("SE_SHIELDROD.xsb", "SE_SHIELDROD.xwb"):
            return ("file", SOUND + name, True)
    elif kind == "sotn-familiar-art":
        if name == "P_ARU_00.OPD":
            return ("file", ARU + name, False)
        if re.fullmatch(r"C_ARFM\.COL|T_ARFM0[1-6]\.CSR", name):
            return ("file", ARU + name, True)
        if p.get("behaviour"):   # (("data", name): a behaviour data file, no game path: hodmod.BEHAVIOUR_OUTPUTS)
            if name == FAMILIARS_ART:
                return ("data", name)
        else:
            for fid, names in FEATURE_FILES[kind].items():
                if name in names:
                    return ("feature", fid)
    elif kind == "sotn-familiar-bank":
        if name in ("SE_FAMILIAR.xsb", "SE_FAMILIAR.xwb"):
            return ("file", SOUND + name, True)
    elif kind == "sotn-card-icon":
        if name == "icon00_sub.dds":
            return ("file", ICONS + name, False)
    elif kind == "item-icon-art":
        if name == "icon00_%s.dds" % p["sheet"]:
            return ("file", ICONS + name, False)
        if name == _ii.cells_name(p["sheet"]) and any(k in p for k in ITEM_IDS):   # (where its icons with an id went)
            return ("cells", p["sheet"])
    elif kind == "cotm-nathan-art":   # (("package", path in the mod's package): never a game file)
        if re.fullmatch(r"p_nathan\.opd|c_nath\.col|f_nathan\d\d\.csr|f_ndss\d{1,3}\.csr", name):
            return ("package", NATHAN_BODY + name)
        if re.fullmatch(r"p_wpf[0-2]\.opd|c_wpf0\.col|f_wpf0\.csr", name):   # (weapon "game": new game files)
            return ("file", NATHAN_WEAPON + name, True) if p.get("weapon") == "game" else ("package", NATHAN_WEAPON + name)
        if name in NATHAN_HEADERS:
            return ("headers", name)
        if name == NATHAN_DSS_ART:
            return ("data", name)
        for fid, names in FEATURE_FILES[kind].items():
            if name in names:
                return ("feature", fid)
    elif kind == "cotm-nathan-bank":
        if re.fullmatch(r"VXJ?_NATHN\.xsb|VXJ?_NATHN\.xwb", name):
            return ("package", SOUND + name)
    elif kind == "nathan-module":
        if name == "dllTest12.dll":
            return ("package", "data/player/" + name)
    elif kind in ("nathan-menu-art", "character-menu-art"):
        if re.fullmatch(r"(chara_SEL|ui_chara|ui_face|g_face)%02d\.dds" % (p.get("seat", 12) - 1), name):
            return ("package", MENU + name)
    elif kind == "debug-font-art":
        from . import debug_font_art as dfa
        if name in dfa.OUTPUTS:
            return ("file", dfa.FOLDER + name, True)
    elif kind == "card-icon-art":
        if name in ("p_ui_equip0.opd", "f_ui_equip1a.csr"):
            return ("file", EQUIP_MENU + name, False)
        for fid, n in VALUES_FILES[kind].items():
            if name == n:
                return ("values", fid)
    elif kind in COTM_ART:   # (("kit", path in the mod's enemy kit folder): hodlib/cotmkit.py writes it)
        enemy = COTM_ART[kind]
        stem = COTM_STEMS[enemy][0]
        if name == enemy + ".png":
            return ("kit", "%s/portrait.png" % enemy)
        if re.fullmatch(r"p_%s\.opd|c_%s\.col|f_%s(_\d\d)?\.csr" % (stem, stem, stem), name):
            return ("kit", "%s/sprites/%s/%s" % (enemy, enemy, name))
        if COTM_SHOTS[enemy].fullmatch(name):
            return ("package", "data/enemy/%s/%s" % (enemy, name))
    elif kind == "cotm-voice-banks":
        for enemy, (_key, bank) in COTM_VOICES.items():
            if re.fullmatch(r"VXJ?_%s\.(xsb|xwb)" % bank, name):
                return ("kit", "%s/sound/%s" % (enemy, name))
    elif kind == "cotm-enemy-modules":
        if name[:-4] in COTM_ENEMIES and name.endswith(".dll"):
            return ("kit", "%s/module/%s" % (name[:-4], name))
    elif kind == "cotm-kit-modules":
        if name[:-4] in COTM_KIT_MODULES and name.endswith(".dll"):
            return ("package", "dll/shot/" + name)
    elif kind == "module-clone":
        from . import moduleclone
        module = moduleclone.module_name(p)   # (without a slot: this PC's name; the kit's folder keeps the mod's own)
        if module is not None and name == module + ".dll":
            if moduleclone.template_kind(p["template"]) == "enemy":
                return ("kit", "%s/module/%s" % (p["name"], name))
            return ("package", "dll/shot/" + name)
        if module is not None and name in {n for _src, n in moduleclone.art_files(p)}:   # (art: the template's sheets, kit sprites)
            return ("kit", "%s/sprites/%s/%s" % (p["name"], module, name))
    elif kind == "host-weapon-art":
        if name in {n for _path, n, _sha in _host_art(p["host"])}:
            return ("package", HOST_WEAPON + name)
    elif kind == "host-body-art":
        from . import hostparts as hp
        if hp.PAGE_RE.match(name) or (hp.BODY_RE.match(name) and name == hp.body_path(p["from"]).rpartition("/")[2]):
            return ("package", hp.BODY_FOLDER + name)
    elif kind == "host-voice-bank":
        from . import hostparts as hp
        if name in hp.VOICE_OUTPUTS:
            return ("package", SOUND + name)
    elif kind == "host-voice-lines":
        from . import hostparts as hp
        if name in hp.voice_lines_outputs(p):
            return ("package", SOUND + name)
    elif kind in GENERIC_KINDS:
        dst = _gen(kind).outputs(_generic(kind, p)).get(name)
        if dst:
            return dst
    raise RecipeError("%s does not make %r" % (kind, name))


def is_kit(kind):
    """Whether some of a kind's outputs go in a mod's enemy kit (hodlib/cotmkit.py)."""
    return bool(KINDS[kind].get("kit"))


def kit_outputs(kind, p, outputs):
    """{path in the mod's enemy kit folder (<module>/...): bytes} of a run's kit outputs."""
    out = {}
    for name, b in outputs.items():
        dst = output(kind, p, name)
        if dst[0] == "kit":
            out[dst[1]] = b
    return out


def values(kind, p, outputs):
    """{feature id: {key: number}}: the computed settings in a run's "values" outputs (VALUES_FILES)."""
    out = {}
    for fid, name in VALUES_FILES.get(kind, {}).items():
        if name in outputs:
            v = json.loads(outputs[name].decode("utf-8"))
            if not isinstance(v, dict) or not all(isinstance(k, str) and isinstance(x, int) and not isinstance(x, bool)
                                                  for k, x in v.items()):
                raise RecipeError("%s: %s is not {key: whole number}" % (kind, name))
            out[fid] = v
    return out


def header_outputs(kind, p, outputs):
    """{header name: text} of a run's "headers" outputs (the generated headers a package's module code includes)."""
    return {n: b.decode("utf-8") for n, b in outputs.items() if output(kind, p, n)[0] == "headers"}


def package_outputs(kind, p, outputs):
    """{path in the mod's package: bytes} of a run's package outputs."""
    out = {}
    for name, b in outputs.items():
        dst = output(kind, p, name)
        if dst[0] == "package":
            out[dst[1]] = b
    return out


def _agree_nathan(out, dat):
    """nathan-dss.dat names the frames of the p_nathan.opd of the same run (the proxy draws by these numbers): the
    proxy's own checks pass on it (every frame below kAllDssEnd), kAllDssEnd is that sprite's frame count, the card
    art's 40 frames and the base frames are inside it, and the DSS pages are f_ndss0.csr on, one after another."""
    from . import nathan_dss_data as nd
    from . import sotn_sprites as ss
    got = nd.read_data(dat)
    if got["art"] is None:
        raise RecipeError("nathan-dss.dat: the HoD proxy would draw no DSS art (%s)" % got["art_why"])
    c = dict(zip(nd.CONSTANTS, got["art"]["c"]))
    n = len(ss.OpdDoc(out["p_nathan.opd"]).frames)
    if c["kAllDssEnd"] != n:
        raise RecipeError("nathan-dss.dat and p_nathan.opd disagree: kAllDssEnd %d, the sprite has %d frames" % (
            c["kAllDssEnd"], n))
    if not c["kBaseFrames"] <= c["kCardArtFirst"] < c["kCardArtFirst"] + 40 <= n:
        raise RecipeError("nathan-dss.dat's card art frames %d.. are not in p_nathan.opd (%d frames)" % (
            c["kCardArtFirst"], n))
    pages = sorted((k for k in out if re.fullmatch(r"f_ndss\d+\.csr", k)), key=lambda k: int(k[6:-4]))
    if not pages or pages != ["f_ndss%d.csr" % i for i in range(len(pages))]:
        raise RecipeError("the DSS pages are not f_ndss0.csr on, one after another (%s)" % pages[:4])


def _flat(kind, p, files):
    """{output name: bytes} from a converter's {path: bytes}, each path the one output() gives its name."""
    out = {}
    for path, b in files.items():
        name = path.rpartition("/")[2]
        dst = output(kind, p, name)
        if dst[1] != path or name in out:
            raise RecipeError("%s made %s, which is not where its %s goes" % (kind, path, name))
        out[name] = bytes(b)
    return out


def _agree(out, frame_map, dat):
    """The spell data names the frames the sprites of the same run have (the proxy draws by these numbers)."""
    from . import sotn_shieldrod as sr
    from . import sotn_sprites as ss
    d = sr.parse_data(dat)
    counts = {}
    for i, name in enumerate(ss.SPELL_SHIELDS):
        fm = frame_map[name]
        if d["shields"][i][1] != fm["sprite"] or list(d["notices"][i]) != list(fm["notice_frames"]):
            raise RecipeError("shield-rod.dat and the shield sprites disagree about %s" % name)
    for row in d["art"]:
        sprite, frame = row[0], row[1]
        key = "P_ARSH%02X.OPD" % sprite
        if key not in counts:
            if key not in out:
                raise RecipeError("shield-rod.dat draws from %s, which the conversion did not make" % key)
            counts[key] = len(ss.OpdDoc(out[key]).frames)
        if frame >= counts[key]:
            raise RecipeError("shield-rod.dat draws frame %d of %s, which has %d" % (frame, key, counts[key]))


def _agree_familiars(out, dat):
    """familiars.dat names the frames of the P_ARU_00.OPD of the same run (the proxy draws by these numbers): each
    familiar's first frame is its own frame there, each Faerie part frame that part's, and none is past the last."""
    from . import sotn_familiars as sf
    from . import sotn_sprites as ss
    art = sf.parse_data(dat)
    body = ss.OpdDoc(out["P_ARU_00.OPD"])
    n = len(body.frames)

    def name(i):
        if not 0 <= i < n:
            raise RecipeError("familiars.dat draws frame %d of P_ARU_00.OPD, which has %d" % (i, n))
        h = body.frame_head(i)
        return h[1:1 + h[0]].decode("ascii", "replace")
    want = {"ghost_first": "ARFM01_01", "ghost_orb": "ARFM01_ORB", "bat_first": "ARFM_BAT_01",
            "demon_first": "ARFM_DEMON_01", "sword_first": "ARFM_SWORD_01", "sword_upgraded": "ARFM_SWORD_02",
            "sword_trail": "ARFM_SWORD_TRAIL"}
    for key, label in want.items():
        if name(art["frames"][key]) != label:
            raise RecipeError("familiars.dat and P_ARU_00.OPD disagree about %s" % key)
    for part, frame in enumerate(art["part_frame"]):
        if frame and name(frame) != "ARFM02_%03d" % part:
            raise RecipeError("familiars.dat and P_ARU_00.OPD disagree about the Faerie's part %d" % part)
    pages = sorted(k for k in out if k.startswith("T_ARFM"))
    if not pages or pages != ["T_ARFM%02d.CSR" % i for i in range(1, len(pages) + 1)]:
        raise RecipeError("the familiars' pages are not T_ARFM01.CSR on, one after another (%s)" % pages)


def _png(canvas):
    """A (w, h, RGBA bytes) canvas as a PNG (the enemy kit's portrait.png: customenemies writes it as the game's 32-bit
    ARGB .dds on install, the very file the converters' compendium_picture makes)."""
    import io
    from PIL import Image
    w, h, rgba = canvas
    buf = io.BytesIO()
    Image.frombytes("RGBA", (w, h), bytes(rgba)).save(buf, "PNG")
    return buf.getvalue()


def _cotm_enemies(kind, p, disc, read):
    """The cotm-enemies kinds (hodlib/cotm_enemy_art.py, cotm_cerberus_art.py, cotm_bomber_art.py, cotm_enemy_audio.py,
    moduleclone.py) with our names. read(path): dlc:NN/data/... or dlc:NN/dll/... (an official DLC's file)."""
    def dlc(n):
        return lambda rel: read("dlc:%02d/data/%s" % (n, rel))
    if kind in CANNED:   # (rom-sprite / rom-sound with the canned params: the same files, by the names output() gives)
        out = (_rs if kind in CANNED_SOUND else _ra).run(canned(kind), disc, read)
        for name in out:
            output(kind, p, name)
        return out
    if kind in COTM_ART:
        rom = disc.read_file(COTM_ROM)
        enemy = COTM_ART[kind]
        stem, shot, soul = COTM_STEMS[enemy]
        if kind == "cotm-worm-art":
            from . import cotm_enemy_art as art
            b = art.build(rom, dlc(4), stem=stem, shot_stem=shot)
            out = dict(b["sprites"])
            # the soul's sprite (Dana's p_Cm050s.opd draws from the body's page and palette, which are in the chapter's
            # package here): the same sprite on its own copies of them, so the kit package holds all it draws
            own = art.soul_sprite(rom, dlc(4), stem=soul)
            out["p_%ss.opd" % stem] = own.pop("p_%ss.opd" % soul)
            out["f_%s.csr" % soul], out["c_%s.col" % soul] = out["f_%s.csr" % stem], out["c_%s.col" % stem]
            canvas = art.compendium_canvas(rom)
        elif kind == "cotm-cerberus-art":
            from . import cotm_cerberus_art as art
            out = dict(art.build(rom, dlc(2), stem=stem, shot_name=shot)["sprites"])
            canvas = art.compendium_canvas(rom)
        else:
            from . import cotm_bomber_art as art
            out = dict(art.build(rom, dlc(4), dlc(2), stem=stem, shot_stem=shot)["sprites"])
            canvas = art.compendium_canvas(rom)
        out[enemy + ".png"] = _png(canvas)
        for name in out:
            output(kind, p, name)   # (every file one this kind says it makes)
        return out
    from . import cotmkit, moduleclone
    names = COTM_ENEMIES if kind == "cotm-enemy-modules" else COTM_KIT_MODULES
    made = moduleclone.clone_all(read, names=names, scripted=cotmkit.SCRIPTED)   # (gap L1: Cerberus's s103 word)
    return {name + ".dll": made[name][0] for name in names}


def run(kind, p, disc, read, carried_files=None):
    """{output name: bytes}: the kind made once from the disc and the game files (read(rel under data/) -> bytes; a
    "dlc:NN/data/..." path is an official DLC package's file); carried_files: {name: bytes} of the mod's own files the
    kind reads (carried(), by the names the converter knows)."""
    mine = dict(carried_files or {})
    want = set(_gen(kind).carried(_generic(kind, p))) if kind in GENERIC_KINDS else \
        set(KINDS.get(kind, {}).get("carried", ()))
    if kind in ("item-icon-art", "character-menu-art") or kind in HOST_FILES:
        # (their params' files: drawings, a HUD face, own animations, recordings)
        want = set(p.get("files") or ())
    if kind == "cotm-nathan-art" and p.get("kicks"):
        want = set()
    if set(mine) != want:
        raise RecipeError("%s: the mod's own files it reads are %s" % (kind, ", ".join(sorted(want)) or "none"))
    try:
        if kind == "rom-sprite":
            return _ra.run(p, disc, read, mine)
        if kind == "rom-sound":
            return _rs.run(p, disc, read, mine)
        if kind == "rom-icon":
            return _ii.run(p, disc, read, mine)
        if kind == "rom-weapon":
            return _rw.run(p, disc, read, mine)
        if kind == "rom-picture":
            return _rp.run(p, disc, read, mine)
        if kind == "cotm-nathan-art":
            from . import cotm_dss_art as da
            from . import cotm_nathan as cn
            from . import cotm_trace as ct
            from . import nathan_dss_data as nd
            lib = cn.Library(disc.read_file(COTM_ROM))
            if p.get("kicks"):
                mine = cn.dive_kick_poses(lib)

            def simon(rel):   # (cotm_nathan reads Simon's package data/ folder by paths under it)
                return read(SIMON_DATA + rel)
            body, body_report = cn.body_sprite(lib, simon, mine)
            art, report = da.build(lib, simon, read, mine, traces=ct.all_traces(lib.rom), body=body)
            out = _flat(kind, p, art)
            dat = nd.data_bytes(report["proxy"])   # (the same run's numbers: _agree_nathan checks them on its sprite)
            _agree_nathan(out, dat)
            out["nathan-dss.dat"] = dat
            out[NATHAN_DSS_ART] = nathan_dss_art_json(report["proxy"])
            for name, text in list(report["headers"].items()) + list(body_report["headers"].items()):
                if output(kind, p, name)[0] == "headers":   # (the module's generated headers, from the same run)
                    out[name] = text.encode("utf-8")
            if not all(n in out for n in NATHAN_HEADERS):
                raise RecipeError("the art run gave no %s" % ", ".join(n for n in NATHAN_HEADERS if n not in out))
            return out
        if kind == "cotm-nathan-bank":   # (rom-sound with the canned params, the same bytes as dss_sound_banks)
            return _cotm_enemies(kind, p, disc, read)
        if kind == "nathan-module":
            from . import xexclone
            dll, _report = xexclone.build(read(SIMON_DATA + "player/" + xexclone.SOURCE_NAME))
            return _flat(kind, p, {xexclone.OUTPUT_PATH: dll})
        if kind == "nathan-menu-art":   # (character-menu-art with Simon's reference: the same bytes)
            return _menu_art(kind, p, read, mine[MENU_PORTRAIT],
                             {"reference": SIMON_DATA[:6], "slot": 9, "seat": p.get("seat", 12)})
        if kind == "character-menu-art":
            return _menu_art(kind, p, read, mine.get(MENU_ART), p, mine.get(HUD_ART))
        if kind in COTM_ART or kind in ("cotm-voice-banks", "cotm-enemy-modules", "cotm-kit-modules"):
            return _cotm_enemies(kind, p, disc, read)
        if kind == "host-weapon-art":
            return _host_weapon_art(p, read)
        if kind in HOST_FILES:
            from . import hostparts as hp
            try:
                return {"host-body-art": hp.body_art, "host-voice-bank": hp.voice_banks,
                        "host-voice-lines": hp.voice_lines_bank}[kind](p, read, mine)
            except hp.HostPartsError as e:
                raise RecipeError("%s: %s" % (kind, e)) from None
        if kind == "module-clone":
            from . import moduleclone
            spec, module = moduleclone.clone_spec(p, kind), moduleclone.module_name(p)
            if module is None:
                raise RecipeError("module-clone %s: its module has no file name on this PC yet" % p["name"])
            made = moduleclone.clone_module(module, read(moduleclone.template_source(p["template"])), spec=spec)
            out = {module + ".dll": made[0]}
            for src, n in moduleclone.art_files(p):   # (art "template": the player's own DLC sheets, byte for byte)
                raw = read(src)
                if raw is None:
                    raise RecipeError("module-clone %s: the game's %s is missing (art from the template)" % (
                        p["name"], src))
                out[n] = raw
            return out
        if kind == "sotn-card-icon":   # (rom-icon with the canned params: the bytes item_icons.with_card_icon made)
            try:
                out = _ii.run(canned(kind), disc, read)
            except _ii.IconError as e:
                raise RecipeError("sotn-card-icon: %s" % e) from None
            for name in out:
                output(kind, p, name)
            return out
        if kind == "item-icon-art":
            from . import item_icons as ii
            name = "icon00_%s.dds" % p["sheet"]
            try:
                sheet = read(ICONS[5:] + name)
                sheet, got = ii.place_icons(sheet, [(p[c], ii.png_icon(mine[d]), p.get(k)) for d, c, k in
                                                    zip(ITEM_DRAWINGS, ITEM_CELLS, ITEM_IDS) if d in mine], p["sheet"])
            except ii.IconError as e:
                raise RecipeError("item-icon-art: %s" % e) from None
            if any(k in p for k in ITEM_IDS):
                return {name: sheet, ii.cells_name(p["sheet"]): json.dumps(got, sort_keys=True).encode("utf-8")}
            return {name: sheet}
        if kind == "debug-font-art":
            from . import debug_font_art as dfa
            try:
                out = dfa.files(read)
            except dfa.DebugFontError as e:
                raise RecipeError("debug-font-art: %s" % e) from None
            for name in out:
                output(kind, p, name)
            return out
        if kind == "card-icon-art":
            from . import card_icon_art as ci
            r = ci.card_icon_from(read, mine[CARD_DRAWING])
            out = _flat(kind, p, {"data/" + rel: b for rel, b in r["files"].items()})
            out[VALUES_FILES[kind]["card-icon"]] = json.dumps(
                {"card_frame": r["card_frame"], "card_dim_frame": r["card_dim_frame"]}, sort_keys=True).encode()
            return out
        if kind == "sotn-rod-sprite":   # (rom-weapon with the canned slot and template and this kind's sprite id and
            out = _rw.run(_rw.parse(dict(_canned_raw(kind), **p)), disc, read)   # package: sotn_sprites.rod_sprite's
            for name in out:                                                    # bytes)
                output(kind, p, name)
            return out
        if kind in ("sotn-shield-rod-bank", "sotn-familiar-bank"):   # (rom-sound with the canned params: the bytes
            out = _rs.run(canned(kind), disc, read)                    # of sotn_audio.shield_rod_bank / familiar_bank)
            for name in out:
                output(kind, p, name)
            return out
        if kind == "sotn-shield-spells":
            from . import sotn_shieldrod as sr
            from . import sotn_sprites as ss
            from . import sotn_trace
            ss.unconverted_shields(read)
            traces = ss.Traces.from_dicts(*sotn_trace.all_traces(disc, progress=lambda _what: stopped()))   # (once: the sprites and the data share it)
            out, frame_map = ss.shield_spells(disc, read, traces)
            dat, _report = sr.shield_rod_data(disc, read, traces)
            _agree(out, frame_map, dat)
            out = dict(out)
            out["shield-rod.dat"] = dat
            return out
        if kind == "sotn-familiar-art":
            from . import sotn_familiars as sf
            from . import sotn_sprites as ss
            out, frame_map = ss.familiars(disc, read)   # (once: the sprite and the data share its frame map)
            dat, _report = sf.familiars_data(None, None, frame_map=frame_map)
            out = dict(out)
            _agree_familiars(out, dat)
            if p.get("behaviour"):   # (the same numbers as the Lua Familiars' hod.data("art"): checked as familiars.dat)
                out[FAMILIARS_ART] = sf.art_json(dat)
            else:
                out["familiars.dat"] = dat
            return out
        if kind in OOE_KINDS:   # (from the ROM: rom-sprite with the canned params; Refectio without it: Dana's
            glyph = OOE_KINDS[kind][0]   # generated art, still his code for one more release)
            if p != _og.LAYOUTS[glyph]:
                raise RecipeError("%s: the recipe's frame layout %s is not this converter's %s" % (
                    kind, p, _og.LAYOUTS[glyph]))
            if disc is None:
                return _og.refectio_files(None, read, p) if kind == "ooe-refectio-art" else {}
            out = _ra.run(canned(kind), disc, read)
            for name in out:
                output(kind, p, name)
            return out
    except RecipeError:
        raise
    except Exception as e:  # noqa: BLE001  (a converter's own error, or a damaged input: one type for the loader)
        raise RecipeError("%s: %s" % (kind, e)) from None
    raise RecipeError("resource recipe kind is one of %s" % ", ".join(KINDS))


def _menu_art(kind, p, read, portrait, spec, hud=None):
    """character-menu-art (nathan_menu_art.build): the reference character's four menu textures, the base game's
    five face panels, the recorded frame for Simon's panel (dlc:15 slot 9) and Dana's rule over these panels else. When the
    reference character is a DLC's that isn't in the game: Simon's layout from the base game's files (nm.base_layout), so
    no portrait needs a DLC."""
    from . import nathan_menu_art as nm
    folder = "menu/" if spec["reference"] == "base" else spec["reference"] + "/data/menu/"
    reference = {}
    for n in nm.NAMES:
        try:
            b = read(folder + "%s%02d.dds" % (n, spec["slot"]))
        except MissingFile:
            if (spec["reference"], spec["slot"]) not in nm.DLC_LAYOUTS:
                raise
            b = None
        if b is None and (spec["reference"], spec["slot"]) in nm.DLC_LAYOUTS:
            reference = None
            break
        if b is None:
            raise RecipeError("%s: %s%s%02d.dds is not in the game (the reference character's menu textures)" % (
                kind, folder, n, spec["slot"]))
        reference[n] = b
    base = {s: read("menu/ui_face%02d.dds" % s) for s in nm.BASE_SLOTS}
    if any(b is None for b in base.values()):
        raise RecipeError("%s: the base game's face panels ui_face00-02, 05, 06.dds are not all there" % kind)
    slot, stand_in = spec["slot"], reference is None
    if stand_in:
        textures = {n: read("menu/%s%02d.dds" % (n, s)) for n, s in nm.LAYOUT_SLOTS.items()}
        if any(b is None for b in textures.values()):
            raise RecipeError("%s: the base game's menu textures %s are not all there" % (
                kind, ", ".join("%s%02d.dds" % x for x in nm.LAYOUT_SLOTS.items())))
        reference, slot = nm.base_layout(textures), nm.REFERENCE_SLOT
    frame = "stored" if stand_in else "recorded" if (spec["reference"], spec["slot"]) == (SIMON_DATA[:6], nm.REFERENCE_SLOT) else "shared"
    crops = {k: tuple(v) for k, v in spec["crops"].items()} if "crops" in spec else None   # (None: nathan-menu-art)
    files, _report = nm.build(portrait, reference, base, crops=crops, seat=spec["seat"], reference_slot=slot,
                              frame=frame, **({} if hud is None else {"hud": hud}))
    return _flat(kind, p, files)


def _host_art(name):
    """[(game path, file name, sha256)] of character host template `name`'s weapon art (charhost template.weapon_art),
    [] for a template that lists none or isn't one."""
    from . import behaviourmod   # (the templates' one loader)
    try:
        t = behaviourmod.host_template(name)
    except behaviourmod.BehaviourError:
        return []
    return behaviourmod.charhost_template().weapon_art(t)


HOST_CHARACTERS = ("simon", "soma", "maria", "charlotte", "shanoa", "julius", "jonathan", "alucard", "yoko", "richter",
                   "fuma", "axearmor")   # (the 12 base characters, by their host template's name)


HOST_PARTS = {"host-body-art": "a body", "host-voice-bank": "a voice", "host-voice-lines": "voice lines", "host-weapon-art": "a weapon sprite"}


def host_parts_of(kind, p):
    """The game's characters (host template names) whose own files a HOST_PARTS recipe copies, sorted: each one's DLC is needed.
    Not theirs: every character's select voice (SELECT) and some DLC characters' weapon sprites are the base game's."""
    if kind not in HOST_PARTS or not isinstance(p, dict):
        return []
    lines = [s for k in ("lines", "cues") for s in (p[k].values() if isinstance(p.get(k), dict) else ())]
    names = [p.get("from")] + [s.get("from") for s in lines if isinstance(s, dict) and s.get("line") != "SELECT"]
    if kind == "host-weapon-art" and any(path.startswith("dlc:") for path, _name, _sha in _host_art(p.get("host"))):
        names = [p["host"]]
    return sorted({n for n in names if n in HOST_CHARACTERS})


HOST_FILES = ("host-body-art", "host-voice-bank", "host-voice-lines")   # (hodlib/hostparts.py; optional carried files)


def _voice_files(kind, p, lines):
    """A voice kind's "files" checked: {"<name>.wav": the mod's file} of exactly the recordings its lines use."""
    from . import hostparts as hp
    own, fl = hp.own_names(lines), p.get("files", {})
    if not isinstance(fl, dict) or sorted(fl) != [n + ".wav" for n in own] or len(own) > hp.OWN_MAX or \
            ("files" in p and not fl) or not all(
                isinstance(v, str) and CARRIED_RE.match(v) and not any(x in ("", ".", "..") for x in v.split("/"))
                for v in fl.values()):
        raise RecipeError("%s: files is {\"<recording>.wav\": files/...} for the own recordings its lines use (%s)" % (
            kind, ", ".join(own) or "none: leave it out"))
    return {"files": dict(fl)} if fl else {}


def _host_parts_params(kind, p):
    """host-body-art / host-voice-bank / host-voice-lines params checked (hodlib/hostparts.py)."""
    from . import hostparts as hp
    if kind == "host-voice-lines":
        if not isinstance(p, dict) or set(p) - {"files"} != {"name", "cues"} or not isinstance(p["name"], str) or \
                not hp.BANK_RE.match(p["name"]) or not p["cues"]:
            raise RecipeError("host-voice-lines: params are {name: K and 8 hex digits (0-9 A-F), cues: {NAME: source}, "
                              "files}")
        try:
            cues = hp.check_lines(p["cues"], "cues", silence=False)
        except hp.HostPartsError as e:
            raise RecipeError("host-voice-lines: %s" % e) from None
        return dict({"name": p["name"], "cues": cues}, **_voice_files(kind, p, cues))
    keys = {"from", "host", "sha256"} if kind == "host-body-art" else {"from", "host", "seat"}
    if kind == "host-body-art" and isinstance(p, dict):
        keys = keys | ({"files", "costumes", "mist"} & set(p))
    if kind == "host-voice-bank" and isinstance(p, dict):
        keys = keys | ({"lines", "files"} & set(p))
    if not isinstance(p, dict) or set(p) != keys or p.get("from") not in HOST_CHARACTERS or \
            p.get("host") not in HOST_CHARACTERS:
        raise RecipeError("%s: params are {%s}: from and host each one of %s" % (
            kind, ", ".join(sorted(keys)), ", ".join(HOST_CHARACTERS)))
    if kind == "host-body-art":
        if not isinstance(p["sha256"], str) or not re.fullmatch(r"[0-9a-f]{64}", p["sha256"]):
            raise RecipeError("host-body-art: sha256 is the donor body .opd's sha256 (64 lower-case hex digits)")
        out = {"from": p["from"], "host": p["host"], "sha256": p["sha256"]}
        if "files" in p:   # (own animations, hodlib/moveart.py: the spec and one PNG per animation, the mod's files)
            from . import moveart
            fl = p["files"]
            if not isinstance(fl, dict) or moveart.SPEC not in fl or len(fl) > moveart.MAX_ANIMS + 1 or not all(
                    (n == moveart.SPEC or (n.endswith(".png") and moveart.NAME_RE.match(n[:-4]))) and
                    isinstance(v, str) and CARRIED_RE.match(v) and not any(x in ("", ".", "..") for x in v.split("/"))
                    for n, v in fl.items()):
                raise RecipeError("host-body-art: files is {%s: files/..., <animation name>.png: files/..., ...}" %
                                  moveart.SPEC)
            out["files"] = dict(fl)
        if "costumes" in p:   # (own costume colours: the palette's rows 0-7)
            try:
                cs = hp.check_costumes(p["costumes"])
            except hp.HostPartsError as e:
                raise RecipeError("host-body-art: %s" % e) from None
            if cs is None:
                raise RecipeError("host-body-art: costumes names no colour (leave it out)")
            out["costumes"] = cs
        if "mist" in p:   # (Alucard's fog in another character's body)
            if p["mist"] is not True or p["from"] == "alucard":
                raise RecipeError("host-body-art: mist is true, for a body that isn't Alucard's (leave it out)")
            out["mist"] = True
        return out
    if not _whole(p["seat"], 12, 15):
        raise RecipeError("host-voice-bank: seat is a character seat, 12 to 15")
    try:
        if not hp.voiced(p["from"]):
            raise RecipeError("host-voice-bank: %s has no voice banks" % p["from"])
        if hp.cue_prefix(hp._template(p["host"])) == (None, None, None):
            raise RecipeError("host-voice-bank: the %s frame plays no voices" % p["host"])
    except hp.HostPartsError as e:
        raise RecipeError("host-voice-bank: %s" % e) from None
    out = {"from": p["from"], "host": p["host"], "seat": p["seat"]}
    lines = {}
    if "lines" in p:
        try:
            lines = hp.check_lines(p["lines"])
        except hp.HostPartsError as e:
            raise RecipeError("host-voice-bank: %s" % e) from None
        if not lines:
            raise RecipeError("host-voice-bank: lines names no line (leave it out)")
        out["lines"] = lines
    return dict(out, **_voice_files(kind, p, lines))


def _host_weapon_art(p, read):
    """host-weapon-art: the template's weapon art files, byte for byte from the player's game (the version the template
    names: its sha256), under their own names (CHARACTER_HOST_DESIGN.md 12g: a DLC weapon row's sprite, its page and
    palette load only from the package that owns the row, so a host character's package carries its own copy)."""
    from . import behaviourmod
    out = {}
    for path, name, sha in _host_art(p["host"]):
        try:   # (the converters read under data/: a base file by its path there, a DLC's as dlc:NN/data/...)
            b = read(path[5:] if path.startswith("data/") else path)
        except RecipeError:
            b = None
        if b is None:
            t = behaviourmod.host_template(p["host"])
            raise RecipeError("host-weapon-art: the game's %s is missing (%s)" % (
                path, t["module"].get("missing") or "character host %s's weapon art" % p["host"]))
        if _sha(b) != sha:
            raise RecipeError("host-weapon-art: the game's %s is another version than character host %s's template "
                              "names" % (path, p["host"]))
        out[name] = b
    return out


# ------------------------------------------------------------------------------------------------ runs, cached
_LOCK = threading.Lock()   # (guards _MEM and _KEY_LOCKS; a run holds only its own key's lock, so a long conversion
_MEM = {}                  # never holds up another kind's check)
_KEY_LOCKS = {}            # base key -> lock held while that key's run is looked up or made


def _sha(b):
    return hashlib.sha256(b).hexdigest()


def _base_key(kind, p, disc, mine=None):
    raw = sorted((n, disc.sha256(n) if disc is not None else "absent") for n in inputs(kind, p))
    key = [VERSION, code_hash(), kind, p, raw]
    if kind == "host-weapon-art":   # (the template's file list: another list is another run)
        key.append(_host_art(p["host"]))
    if mine:   # (the mod's own files the kind reads, by content: another version of the mod's art is another run)
        key.append(sorted((n, _sha(b)) for n, b in mine.items()))
    return _sha(json.dumps(key, sort_keys=True).encode())


def _carried(kind, p, files):
    """{name the converter knows: bytes} of the mod's own files a kind reads, from files (the .hodmod's files: a
    {files/... : bytes} mapping, or a callable that gives one's bytes)."""
    out = {}
    for name, path in carried(kind, p).items():
        try:
            b = files(path) if callable(files) else (files or {}).get(path)
        except (OSError, KeyError):
            b = None
        if not isinstance(b, (bytes, bytearray)):
            raise RecipeError("%s: the mod carries no %s (its %s)" % (kind, path, name))
        out[name] = bytes(b)
    return out


def _current(inputs, read):
    """Whether every game file a run read is still the same (an OSError reading one is raised: unknown, not stale)."""
    for path, h in inputs.items():
        b = read(path)
        if (None if b is None else _sha(b)) != h:
            return False
    return True


def _from_disk(cache_dir, base, read):
    if not cache_dir or not os.path.isdir(cache_dir):
        return None
    for d in sorted(os.listdir(cache_dir)):
        if not d.startswith(base[:16] + "-"):
            continue
        folder = os.path.join(cache_dir, d)
        if ".tmp-" in d:   # (another check's entry being written)
            continue
        try:
            with open(os.path.join(folder, "index.json"), encoding="utf-8") as f:
                idx = json.load(f)
            if idx.get("base") != base or not isinstance(idx.get("inputs"), dict) or not isinstance(idx.get("outputs"), dict):
                continue
        except FileNotFoundError:   # (no index: damaged, made again)
            shutil.rmtree(folder, ignore_errors=True)
            continue
        except OSError:   # (held by another program or a scanner this moment: says nothing about the entry)
            continue
        except (ValueError, TypeError, AttributeError):
            shutil.rmtree(folder, ignore_errors=True)   # (damaged: made again)
            continue
        try:   # (the game's files as they are now: a file that can't be read this moment says nothing about the entry)
            if not _current(idx["inputs"], read):
                continue
        except OSError:
            continue
        try:
            outs = {}
            for name, h in idx["outputs"].items():
                if not isinstance(name, str) or not NAME_RE.match(name):
                    raise ValueError(name)
                with open(os.path.join(folder, "files", name), "rb") as f:
                    b = f.read()
                if _sha(b) != h:
                    raise ValueError(name)
                outs[name] = b
            return idx["inputs"], outs
        except FileNotFoundError:   # (an output gone: damaged, made again)
            shutil.rmtree(folder, ignore_errors=True)
        except OSError:   # (an output that can't be read this moment: the entry stays, this check makes its own)
            continue
        except (ValueError, TypeError, AttributeError):
            shutil.rmtree(folder, ignore_errors=True)   # (damaged: made again)
    return None


def _to_disk(cache_dir, base, kind, p, inputs, outputs, source=None):
    if not cache_dir or any(not isinstance(n, str) or not NAME_RE.match(n) for n in outputs):
        return   # (a name that is not a plain file name never becomes a path: that run is kept in memory only)
    ih = _sha(json.dumps(inputs, sort_keys=True).encode())
    folder = os.path.join(cache_dir, "%s-%s" % (base[:16], ih[:16]))
    tmp = folder + ".tmp-" + uuid.uuid4().hex[:6]
    try:
        os.makedirs(os.path.join(tmp, "files"))
        for name, b in outputs.items():
            with open(os.path.join(tmp, "files", name), "wb") as f:
                f.write(b)
        with open(os.path.join(tmp, "index.json"), "w", encoding="utf-8", newline="\n") as f:
            json.dump({"base": base, "kind": kind, "params": p, "source": source, "inputs": inputs,
                       "outputs": {n: _sha(b) for n, b in outputs.items()},
                       "when": time.strftime("%Y-%m-%d %H:%M:%S")}, f, indent=1)
        shutil.rmtree(folder, ignore_errors=True)
        os.replace(tmp, folder)
        mine = [os.path.join(cache_dir, d) for d in os.listdir(cache_dir) if d.startswith(base[:16] + "-") and
                ".tmp-" not in d]
        for old in sorted(mine, key=os.path.getmtime, reverse=True)[MAX_KEPT:]:
            shutil.rmtree(old, ignore_errors=True)
        _prune_kind(cache_dir, kind, folder)
    except OSError:   # (no room, or the folder is read-only: the run is kept in memory only)
        shutil.rmtree(tmp, ignore_errors=True)


def _prune_kind(cache_dir, kind, keep):
    """Keep only the newest MAX_KEPT_KIND entries of one kind in cache_dir, whatever their base key: runs left by an
    older converter (another code hash or VERSION) or other params are never looked up again, and a shield-rod.dat run
    is megabytes. keep (the entry just written) always stays; entries being written, and ones whose index can't be read
    this moment, are left alone."""
    found = []
    for d in os.listdir(cache_dir):
        folder = os.path.join(cache_dir, d)
        if ".tmp-" in d or not os.path.isdir(folder):
            continue
        try:
            with open(os.path.join(folder, "index.json"), encoding="utf-8") as f:
                k = json.load(f).get("kind")
            t = os.path.getmtime(folder)
        except (OSError, ValueError, AttributeError):
            continue
        if k == kind:
            found.append((folder == keep, t, folder))
    for _mine, _t, old in sorted(found, reverse=True)[MAX_KEPT_KIND:]:
        shutil.rmtree(old, ignore_errors=True)


def made(kind, p, disc, read, cache_dir=None, files=None):
    """(outputs {name: bytes}, inputs {game path: sha256 or None}) of one run of the kind. read(game path, "data/..."
    or "dlc:NN/data/...", lower case) -> bytes or None. disc.source, when it has one, is recorded in out/
    (resources.forget_source drops the runs made from a source it forgets). files: the .hodmod's files ({files/...:
    bytes}), for a kind that reads the mod's own (carried). Raises RecipeError."""
    if KINDS.get(kind, {}).get("game") and disc is not None:
        raise RecipeError("%s reads no dump" % kind)
    mine = _carried(kind, p, files) if kind in KINDS else {}
    base = _base_key(kind, p, disc, mine)
    with _LOCK:
        lock = _KEY_LOCKS.setdefault(base, threading.Lock())
    with lock:
        with _LOCK:
            kept = list(_MEM.get(base, []))
        for inputs, outputs in kept:
            try:
                if _current(inputs, read):
                    return outputs, inputs
            except OSError:
                pass
        hit = _from_disk(cache_dir, base, read)
        if hit is None:
            rec = {}

            def hod_read(rel):   # (the converters read paths under data/, or an official DLC's file, dlc:NN/data/...)
                stopped()
                rel = rel.replace("\\", "/").lower()
                path = rel if re.match(r"dlc:\d\d/(data|dll)/", rel) else "data/" + rel
                b = read(path)
                rec[path] = None if b is None else _sha(b)
                if b is None:
                    raise MissingFile("the game's %s is missing" % path)
                return b
            outputs = run(kind, p, disc, hod_read, mine) if mine else run(kind, p, disc, hod_read)
            hit = (rec, outputs)
            _to_disk(cache_dir, base, kind, p, rec, outputs, getattr(disc, "source", None))
        with _LOCK:
            _MEM[base] = ([hit] + [x for x in _MEM.get(base, []) if x[0] != hit[0]])[:MAX_KEPT]
        return hit[1], hit[0]


def forget(cache_dir, source):
    """Drop the runs kept in cache_dir (out/) that were made from the files of one source (and any entry that can't
    say which source it came from), and every run in memory: the source's files are gone. -> entries removed."""
    n = 0
    with _LOCK:
        _MEM.clear()
    if not cache_dir or not os.path.isdir(cache_dir):
        return 0
    for d in os.listdir(cache_dir):
        folder = os.path.join(cache_dir, d)
        if not os.path.isdir(folder) or ".tmp-" in d:   # (another check's entry being written: it has no index yet,
            continue                                      # and its writer removes it if it fails)
        try:
            with open(os.path.join(folder, "index.json"), encoding="utf-8") as f:
                src = json.load(f).get("source")
        except (OSError, ValueError, AttributeError):
            src = None
        if src in (source, None):
            shutil.rmtree(folder, ignore_errors=True)
            n += 1
    return n


class DiscFiles:
    """A disc for the converters over a dumps.Ps1Disc (or anything with read_file): the author's side, which reads the
    disc itself (the Mod Loader reads the mod's raw/ files instead: resources.Reader.dump)."""

    def __init__(self, disc):
        self.disc, self._sha = disc, {}

    def read_file(self, path):
        return self.disc.read_file(path)

    def program_shas(self):
        f = getattr(self.disc, "program_shas", None)
        return f() if callable(f) else []

    def sha256(self, path):
        if path not in self._sha:
            self._sha[path] = _sha(self.disc.read_file(path))
        return self._sha[path]


def _range(key):
    """(offset, size) of a ROM range input key ("@0x<offset>:<size>"), or None for a file path."""
    m = re.fullmatch(r"@0x([0-9A-F]{1,8}):(\d{1,9})", key)
    return (int(m.group(1), 16), int(m.group(2))) if m else None


class RomFiles:
    """A ROM for the converters over a dumps.NdsRom (or anything with read_file and read_range): the author's side.
    read_file(key) takes a file path or a range key ("@0x<offset>:<size>", ooe_glyphs.range_key)."""

    def __init__(self, rom):
        self.rom, self._sha = rom, {}

    def read_file(self, key):
        r = _range(key)
        return self.rom.read_range(*r) if r else self.rom.read_file(key)

    def program_shas(self):
        f = getattr(self.rom, "program_shas", None)
        return f() if callable(f) else []

    def sha256(self, key):
        if key not in self._sha:
            self._sha[key] = _sha(self.read_file(key))
        return self._sha[key]


class ResourceFiles:
    """The files a mod took from one source (a resources.Reader's raw/ files), by the keys the converters use: a file
    path in the dump, or a ROM range key for a file taken by {offset, size}."""

    def __init__(self, reader, sid):
        self.reader, self.source = reader, sid
        self.names = {}
        for f in reader.res.spec["files"]:
            if f["from"] != sid:
                continue
            g = f["get"]
            self.names[g["path"] if "path" in g else _og.range_key(g["offset"], g["size"])] = f["name"]

    def _name(self, key):
        if key not in self.names:
            raise RecipeError("this mod takes no %s from that dump" % key)
        return self.names[key]

    def read_file(self, key):
        stopped()
        return self.reader.read(self._name(key))

    def program_shas(self):
        """The sha256s the recorded variant of the source accepts its files by (an inti-game's program: the keys kept
        for it hold Gal Guardians' sound codec tables, inti.sound_tables)."""
        r = self.reader.res.record().get("sources", {}).get(self.source)
        v = r.get("variant") if isinstance(r, dict) else None
        for s in self.reader.res.spec["sources"]:
            if s["id"] == self.source:
                for a in s["accept"]:
                    if a["id"] == v:
                        return [x for x in (a.get("files") or {}).values() if isinstance(x, str)]
        return []

    def sha256(self, key):
        return self.reader.sha256(self._name(key))
