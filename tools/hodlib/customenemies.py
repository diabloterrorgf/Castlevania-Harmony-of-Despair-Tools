"""Custom enemy types: new enemies that borrow a DLC enemy's code and carry their own name, stats, drops, colours
and bestiary entry in the level's own package. How and why this works: docs/research/ENEMY_DLLS.md, section 5.

In short:
  * A placed enemy whose name contains "DLL_" makes the game load <package drive>:\\dll\\enemy\\<name>.dll from the
    package that owns that name's EnemyParam record. HarmonyRecomp finds the recompiled code of a DLL by its guest
    path, lower-cased, so "DLL_FCZombi" runs Origins' zombie code while the game treats it as its own type: its
    record (stats, drops) is found by the exact name (FNV-1 hash), so it is separate from the original's.
  * The DLL's sprites load from the drive of the package the DLL was first loaded from in that stage: a level whose
    custom zombies come first (no original R. Zombie in it) draws them with the sprite files in its own package.
  * A package's records get global indices 56 + (package - 1) * 10 + position. Official DLC records already use
    56-69, 76-79, 86-108 and 116-126, which leaves the packages in SAFE_PACKAGES (9, 10 and 17-99). The save keeps
    kill counts for indices 0-255 only (packages up to 20); the game skips the count above that (bounds checks at
    0x82247BBC, 0x822852FC), so an enemy of a package above 20 works but the Monster Compendium always shows it as
    never defeated (no name, stats or kill count: 0x823F7228).
  * A base-game class (BASE_GAME) can be a base too, data only: its record is copied from the game's own
    EnemyParam.dat under a name "<class>.<package><k>" (no DLL, no sprites). The game finds its class only through an
    entry the HoD proxy adds to the exe's class map at each stage start (hodlib/enemyproxy.py places the proxy).

A built package that is not installed yet (a .hodchapter, or the scratch build of one) carries the recipe in
data/enemy/custom_enemies.json and placeholder names "~CE<k>" in its set files; finalize() turns it into the real
files once the package number is known (Play, or the mod loader's install). The DLC's own files (code, sprites,
portrait) are copied from the player's installed DLC then, so a shared level never contains them.
"""
import colorsys
import io
import json
import math
import os
import re
import shutil
import struct
import time

import numpy as np

from . import dds, gamepaths, modulelib, officialdlc, ownfiles, pkgnum, saveio, txrc
from . import safejson  # (JSON from outside: depth-checked)
from . import ziputil  # (zips from other people: bounded reads)
from .stage import SetFile

PREFERRED_PACKAGES = (20, 19, 18, 17, 10, 9)   # (kill counts work: ordinary levels and packs take these last)
# In the order the mod loader tries them. The order fixes each package's place, which names its enemies
# (variant_name, clone_game_name): never reorder, only append.
SAFE_PACKAGES = PREFERRED_PACKAGES + tuple(range(21, 100))


LAST_ENEMY_PACKAGE = 3300   # (the sprite files of base-game copies have no more names of their own: sprite_code)


def can_hold(pkg):
    """Whether a package of this number can hold enemy records: SAFE_PACKAGES, and those from 100 on (only OpenHoD reads
    them, and it gives their records indexes of their own: fork src/hod/enemyrec.h)."""
    return pkg in SAFE_PACKAGES or 100 <= pkg <= LAST_ENEMY_PACKAGE


def _place(pkg):
    """The package's place in the order that names its enemies (SAFE_PACKAGES, then 100 and up)."""
    return SAFE_PACKAGES.index(pkg) if pkg < 100 else len(SAFE_PACKAGES) + pkg - 100


KILL_COUNT_PACKAGES = 20   # (packages above this: no kill count, never "defeated" in the Monster Compendium)
MAX_ENEMIES = 10      # records per package (the next package's indices start 10 later)
# On an OpenHoD build the fork loads any number of records per package (OPENHOD_LIMITS.md E1, fork src/hod/enemyrec.h):
# a record past the 10th gets an index of the run's own from 1046 (no fixed number), its portrait is
# enemy_<10000 + position>.dds and it counts in the Compendium by UUID. 99 keeps the tools' own numbers in range
# (two-digit slots, Compendium "No." under 10000). The older PC build and stock installs keep MAX_ENEMIES.
MAX_ENEMIES_OPENHOD = 99
PORTRAIT_OVERFLOW = 10000   # (enemyrec.h kPortraitOverflow)
PORTRAIT_OWN = 1000000      # (own_portrait_number: no OpenHoD build asks for it yet, B-tools-portrait-past-10th-enemy)
MAX_PER_BASE = 5      # custom enemies of one base per level (their names must stay unique across packages)
FIRST_INDEX = 56
RECORD = 0x60
RECIPE = "data/enemy/custom_enemies.json"
PLACEHOLDER = "~CE%d"
LANGS = ("de", "en", "es", "fr", "it", "ja")

# DLC enemies whose code can be borrowed: name -> (official package, sprite folders its DLL loads, its own first).
# (From the paths inside each DLL; the others are effects folders the package's enemies share.)
BASES = {
    "DLL_PSfishh": (2, ["DLL_PSfishh"]), "DLL_PSkillerf": (2, ["DLL_PSkillerf"]),
    "DLL_PSukobach": (2, ["DLL_PSukobach"]), "DLL_Region": (2, ["DLL_region"]),
    "DLL_PSanfauglir": (3, ["DLL_PSanfauglir"]), "DLL_PSberrigan": (3, ["DLL_PSberrigan"]),
    "DLL_PSgaibon": (3, ["DLL_PSgaibon"]), "DLL_PsBeel": (3, ["DLL_PsBeel"]),
    "DLL_FCzombi": (4, ["DLL_FCzombi", "DLL_FCcommon"]), "DLL_FClance": (4, ["DLL_FCarmor", "DLL_FCcommon"]),
    "DLL_FCaxe": (4, ["DLL_FCarmor", "DLL_FCcommon"]), "DLL_FCpanther": (4, ["DLL_FCpanther", "DLL_FCcommon"]),
    "DLL_FCghost": (4, ["DLL_FCghost", "DLL_FCcommon"]), "DLL_FCbat": (4, ["DLL_FCbat", "DLL_FCcommon"]),
    "DLL_FCbonep": (4, ["DLL_FCbonep", "DLL_FCcommon"]), "DLL_FCcrow": (4, ["DLL_FCcrow", "DLL_FCcommon"]),
    "DLL_FCredskl": (4, ["DLL_FCskl"]), "DLL_FCskl": (4, ["DLL_FCskl", "DLL_FCcommon"]),
    "DLL_FCwhitedra": (4, ["DLL_FCwhitedra", "DLL_FCcommon"]), "DLL_FCmeduhead": (4, ["DLL_FCmeduhead", "DLL_FCcommon"]),
    "DLL_FCfishman": (4, ["DLL_FCfishman", "DLL_FCcommon"]), "DLL_FCaltair": (4, ["DLL_FCnomi", "DLL_FCcommon"]),
    "DLL_FCnomi": (4, ["DLL_FCnomi", "DLL_FCcommon"]), "DLL_FCbigbat": (4, ["DLL_FCbigbat", "DLL_FCcommon"]),
    "DLL_FCmedusa": (4, ["DLL_FCmedusa", "DLL_FCcommon"]), "DLL_FCmummy": (4, ["DLL_FCmummy", "DLL_FCcommon"]),
    "DLL_FCfranc": (4, ["DLL_FCfranc", "DLL_FCcommon"]), "DLL_FCdeath": (4, ["DLL_FCdeath", "DLL_FCcommon"]),
    "DLL_FcDracula": (4, ["DLL_FcDracula", "DLL_FCcommon"]),
    "DLL_FuFugubara": (7, ["DLL_fuguba", "DLL_fumacom"]), "DLL_FuHisyouka": (7, ["DLL_hisyouka", "DLL_fumacom"]),
    "DLL_FuSimon": (7, ["DLL_sklsimon", "DLL_fumacom"]), "DLL_FuHannya": (7, ["DLL_hannya", "DLL_fumacom"]),
    "DLL_FuKetsugan": (7, ["DLL_ketsugan", "DLL_fumacom"]), "DLL_FuHiguruma": (7, ["DLL_higuru", "DLL_fumacom"]),
    "DLL_FuDokugan": (7, ["DLL_dokugan", "DLL_fumacom", "DLL_mbossoul"]),
    "DLL_FuKyokotsu": (7, ["DLL_kyokotsu", "DLL_fumacom", "DLL_mbossoul"]),
    "DLL_FuRyukibi": (7, ["DLL_ryukibi", "DLL_fumacom", "DLL_mbossoul"]),
    "DLL_Ryukotsu": (7, ["DLL_ryukotsu", "DLL_fumacom"]), "DLL_FuHbsr": (7, ["DLL_hibashira"]),
}
BOSSES = {"DLL_FcDracula", "DLL_PsBeel", "DLL_Region", "DLL_Ryukotsu"}   # one code address: one of them per stage, but dlccopies.together
OWN_BASE = "own"   # the "base" of an enemy made from scratch (hodlib/scratch/ownkind.py): no base enemy, no DLC
# "Mod enemies" (docs/research/CATACOMBS_PORT.md §3.3, steps L2/L4): an enemy a built-in game mod brings (the CotM
# enemies of the cotm-enemies mod), placed by a level with the base "mod:<mod id>/<module name>". The level holds only
# that name, a placement name and, optionally, stats of its own; everything else (its module, host library, sprites,
# portrait, voice bank, stats and text) comes from the mod's enemy kit on this PC (mod_kit_dir, read_mod_enemy), made
# by the mod's own build, and goes into the chapter's package on install (_finalize), never into a .hodchapter. Each is
# a variant of its module (variant_name: a case flip per package and per copy), counted in MAX_PER_BASE.
MOD_PREFIX = "mod:"
# A mod whose kit has no slots (cotmkit, OpenHoD only) names its enemies itself; the module's file has another name, this
# PC's own (all_kit_names): a level, a chapter and whatever else leaves this PC holds only the mod's name and UUIDs.
MOD_BASE_RE = re.compile(r"^mod:([a-z0-9][a-z0-9-]{0,39})/([A-Za-z0-9_-]{1,40})\Z")
FORMAT_MOD_ENEMIES = 9   # (the .hodchapter format a level with mod enemies needs: chapterpack.FORMATS must list it)
RECIPE_FORMAT_MOD = 2    # (the recipe's own format number when it holds mod enemies)
KIT_FILE = "enemy.json"
KIT_FORMAT = 1
KIT_PROFILES = ("harmonyrecomp", "hodfork")   # (host libraries a kit may hold: the older PC build's, and OpenHoD's where the Mod
# Loader built them for a fork game (cotmkit: hodmods/hodfork/); Dojutsu is dropped)
MOD_ENEMY_STORE = None    # (None: <tools root>/work/mod_enemies; the tests point it elsewhere)
BUILTIN_MODS_DIR = None   # (None: <tools root>/tools/modloader/mods, the mods that come with the tools)
# Base-game (exe) enemy classes that can be bases too: class name -> its record's index in the game's own
# data/enemy/EnemyParam.dat (docs/research/ENEMY_DLLS.md section 7). Data only: such an enemy looks and behaves like its
# base and gets its own name, stats, drops and bestiary entry. The game finds a class by the placed name's hash in the
# exe's class map, which only the HoD proxy can add our names to (at each stage start), so these need the proxy; without
# it the enemy is simply missing. Left out: classes without a base record, and "honeb" and "medusa", whose special
# handling is keyed to their own names (a copy would lose it). Astarte's record is DLC data (BASE_GAME_DLC: its value
# here is its global index there); Dracula's controller keeps the forms' records (BASE_GAME_BASE_STATS).
BASE_GAME = {
    "evil": 43, "majo": 26, "fu_sg": 35, "spec00": 42, "disk00": 36, "snip0": 30, "fm68": 8, "ya_skl": 2, "zombi": 0,
    "axe_am": 4, "halfh": 39, "nirus": 7, "sf_bor": 3, "minoHD": 11, "matan0": 14, "succ": 22, "grasha": 23,
    "sf_une": 12, "imp": 19, "pros": 16, "maze": 21, "cyupa": 24, "sakyu": 27, "YA_SK7": 40, "ent": 15, "final": 44,
    "dula00": 33, "syoku": 13, "frank": 32, "frdm": 28, "thdm": 41, "sedm": 37, "boosk": 9, "oferia": 17, "wdrag": 20,
    "amala": 6, "armc02": 1, "eye": 5, "fu_he": 18, "harpy": 34, "buer": 29, "troop": 31, "mimi00": 38,
    "fafni": 45, "puppet": 46, "last": 47, "brau": 48, "death": 49, "asyu": 56, "x1dr00": 50,
}
# Base-game classes whose record is not in the game's own EnemyParam.dat but in an official DLC's: class -> (package,
# record index in its EnemyParamNN.dat). Astarte's (asyu) is record 0 of the Pyramid Map Pack (package 1), global index
# 56; her art is the base game's (data/opd/boss/asyu), so her copies need that DLC only where the package is built or
# installed (the record is copied from it then)
BASE_GAME_DLC = {"asyu": (1, 0)}
# Base-game classes whose copies can't have values of their own: Dracula's placed x1dr00 is an invisible controller
# whose first update builds his three forms (DRA3, x1dr01 and the fighter) with their own records found by their fixed
# names (records 50-52), so a copy's record reaches only the controller. Its copies keep the base values (stats, drops,
# resistances), and no bestiary entry of their own (they would never be defeated: the forms count for base Dracula)
BASE_GAME_BASE_STATS = ("x1dr00",)
# The base-game bosses among them (docs/research/BOSS_STAGE_DEPENDENCIES.md): data only (no AI, colours or gravity of
# their own), with two settings the HoD proxy writes into the copy at its factory ("poke" lines, enemyproxy):
#  * "boss": False makes it a mini-boss (its boss byte +0xEC = 0: no intro, no stage clear, several per stage);
#  * "floor_break": False (Gergoth only) starts it with its fall done (+0xF3C1 = 1): no stomp through his tower and no
#    50 % HP clamp, so it can be beaten in any room.
# Another copy can be made a boss ("boss": True: +0xEC = 1, and +467 once it dies, which clears the stage when it is
# the stage's boss) only when its class is on the boss-byte list (hodlib/bossbyte.py, from tools/hodproxy/bossbyte.h:
# Dullahan today); for any other class the setting is kept but no poke is written (as a boss the base update would skip
# its pending damage: it would never lose HP; ANY_ENEMY_BOSS.md R1). Dracula (x1dr00) is the controller of his three forms: a mini-boss copy's forms still play the boss
# music, and the HoD proxy gives every copy its block of three net ids at its factory (enemyproxy writes a clone line
# for each copy).
BASE_GAME_BOSSES = ("fafni", "puppet", "last", "brau", "death", "asyu", "x1dr00")
BASE_GAME_BOSS_BYTE = 0xEC       # (the spawn 0x8224C478 reads it at 0x8224C87C, after the factory)
BASE_GAME_FALL_DONE = 0xF3C1     # (fafni: "fall done", stored 0 by his constructor 0x8228E608)
# What a base-game copy can have of its own, beyond the data (run by the HoD proxy, no module and no build: its factory
# gives the object a copy of the class's vtable whose think and first update are the proxy's; ENEMY_DLLS.md section 7.5):
#  * an AI (hodlib/enemyai.py): "extend" (beside the class's own think) for every class; "replace" (only its AI) for
#    the classes in BASE_GAME_REPLACE (their animations, loop flags and attack box were read in their code:
#    docs/research/ENEMY_AI.md 4.5); "walls", "gravity" and "jump" act only on classes with collision of their own
#    (not BASE_GAME_NO_COLLISION);
#  * own colours and repainted pages: its sprite folder copied from the game's data/opd/enemy/<folder> (the folder of
#    the class's constant name, BASE_GAME_SPRITES) into the package as data/opd/enemy/<class>_<package><k>, recoloured,
#    its files renamed to names of its own (rename_copy_sprites); the proxy loads that folder's main .opd from the
#    package's drive (packages installed before the renaming: p_<stem>.opd). Not for the classes left out of
#    BASE_GAME_SPRITES (no generic sprite path: Treant, Final Guard, Buer, Gurkha Master); for those in
#    BASE_GAME_SPRITES_PARTIAL some parts load from fixed paths and stay in the stock colours.
BASE_GAME_REPLACE = ("zombi", "ya_skl", "axe_am", "armc02", "imp", "matan0", "oferia", "amala", "frdm", "thdm", "sedm")
# Their animations' loop flags as their own code plays them (the proxy's kReplace loop tables, ENEMY_AI.md 4.5): with
# "only my AI", `anim N` plays N looped or once as listed; the AI preview's anim_done follows them (a looped one ends a
# cycle now and then, a one-shot ends once)
BASE_GAME_LOOPS = {"zombi": {0: 0, 1: 1, 2: 0}, "ya_skl": {0: 1, 1: 1, 2: 1},
                   "axe_am": {0: 1, 1: 0, 2: 0, 4: 0, 5: 1, 8: 1}, "armc02": {0: 1, 1: 1, 2: 1}, "imp": {0: 1, 1: 1},
                   "matan0": {i: 1 for i in range(10)}, "oferia": {0: 1, 1: 1, 2: 1, 3: 1, 4: 1},
                   "amala": {0: 1, 1: 1, 2: 1, 3: 1, 5: 1},
                   **{d: {0: 1, 1: 1, 2: 1, 3: 0, 4: 0, 6: 1, 7: 0, 8: 1, 9: 0, 10: 0} for d in ("frdm", "thdm", "sedm")}}
# (matan0, oferia, amala: docs/research/ai_copies/<class>_MODE2.md; oferia and amala also need the proxy's kStartWrite.
# frdm / thdm / sedm: their numbers are their jointed part's poses (0 hover, 1 climb, 2 close in, 3 wind-up, 4 dive,
# 6 death, 7-10 strike steps), which the proxy's dm_sync asks the part for; thdm_MODE2.md "Build")
# The gravity scale (+232; sub_82243EA8 multiplies its gravity by it, 1.0 from the base constructor) of the classes whose
# own code changes it: pros halves it in its first update (vt+8, 0x82342F7C), cyupa sets 0.7 (0x822FE254). The engine on exe
# objects reads the clone's own +232; the Enemy Maker's preview uses these
BASE_GAME_GRAVITY = {"pros": 0.5, "cyupa": 0.7}
# Of those, the ones whose value comes from their own think (cyupa's first state), which "only my AI" never runs: there
# the scale stays the base constructor's 1.0 (pros's comes from its first update, which runs in every mode). cyupa has
# no "only my AI" (not in BASE_GAME_REPLACE), so today this only matters should it get one
BASE_GAME_GRAVITY_IN_THINK = ("cyupa",)
# A custom enemy's own gravity ("gravity" in its data, the Enemy Maker's Gravity: a multiplier, absent = as its base):
# set through the game's own gravity scale +232, which sub_82243EA8 multiplies both its gravity terms by. On base-game
# clones the HoD proxy writes the clone object's +232 = the class's own value x this (pros 0.5 x it; cyupa's 0.7, set
# by its think's first state, x it), again after every think of the class that changes it (baseclones.txt's
# "gravity <name> <k>" line); on cloned DLC enemies the AI engine in the module writes the exe stand-in's +232 (the
# stand-in's own is the base constructor's 1.0) from the module's AI area (enemyclone.write_gravity). The game's own
# collision code then applies it; the AI's `jump H` is solved with the result, so it still rises H px. Only for enemies
# the game's gravity acts on: base-game classes with collision of their own (not BASE_GAME_NO_COLLISION) and cloned DLC
# enemies (a variant runs its base's shared code: nothing of its own can be set). ENEMY_AI.md 4.9
GRAVITY_MIN, GRAVITY_MAX = 0.25, 3.0
# Classes whose step (vt+0x74) is their own, without the game's cap of about 8 px a frame: frank's sub_82316CC8 (every
# other class has sub_82241F10). The proxy's kNoStepCap: its engine neither caps their speed nor solves their jump with
# the cap; the AI check's speed warning and the preview follow it
BASE_GAME_NO_STEP_CAP = ("frank",)
# Classes whose code registers no collision points or box of its own (flyers, turrets): the proxy's kNoCollision (the
# engine on exe objects turns only a class's own collision on and off; ENEMY_AI.md 4.5)
BASE_GAME_NO_COLLISION = ("majo", "spec00", "sf_bor", "imp", "maze", "frdm", "thdm", "sedm", "boosk", "oferia", "wdrag",
                          "amala", "armc02", "fu_he", "harpy")
# The base-game classes by the names the Enemy Maker shows (their wiki names): its enemies.js BG_NAMES, which a test keeps
# the same (said in the AI check's warnings)
BASE_GAME_TITLES = {
    "evil": "Malachi", "majo": "Witch", "fu_sg": "Skeleton Gunman", "spec00": "Specter", "disk00": "Disc Armor",
    "snip0": "Lerajie", "fm68": "Merman", "ya_skl": "Skeleton", "zombi": "Zombie", "axe_am": "Axe Knight",
    "halfh": "Dead Warrior", "nirus": "Fleaman", "sf_bor": "Ghost", "minoHD": "Minotaur", "matan0": "Moldy Corpse",
    "succ": "Yorick", "grasha": "Glasya Labolas", "sf_une": "Une", "imp": "Imp", "pros": "Persephone",
    "maze": "Aliorumnas", "cyupa": "Cave Troll", "sakyu": "Succubus", "YA_SK7": "Nova Skeleton", "ent": "Treant",
    "final": "Final Guard", "dula00": "Dullahan", "syoku": "Man-eating Plant", "frank": "The Creature",
    "frdm": "Fire Demon", "thdm": "Thunder Demon", "sedm": "Sea Demon", "boosk": "Spittle Bone", "oferia": "Frozen Shade",
    "wdrag": "White Dragon", "amala": "Amalaric Sniper", "armc02": "Bat", "eye": "Peeping Eye", "fu_he": "Ectoplasm",
    "harpy": "Harpy", "buer": "Buer", "troop": "Gurkha Master", "mimi00": "Mimic",
    "fafni": "Gergoth", "puppet": "Puppet Master", "last": "Menace", "brau": "Brauner", "death": "Death",
    "asyu": "Astarte", "x1dr00": "Dracula",
}
BASE_GAME_SPRITES = {b: b for b in BASE_GAME if b not in ("ent", "final", "buer", "troop") + BASE_GAME_BOSSES}
# Base-game classes whose code draws its sprite parts N palette rows above the rows their .opd names (matched against
# in-game captures 2026-11-16, the code that adds it not read yet): the Enemy Maker shows, recolours and previews those
# rows (tools/extract_sprites.py SPEC "paloff" holds the same numbers for the editor's pictures)
BASE_GAME_PAL_SHIFT = {"fu_he": 1, "troop": 3}
# Base-game classes whose sprite alternates between these palette rows as it moves: a colour set on one row is set on
# the other too (recolor_col(mirror=...)), so the picture does not flicker between the new and the stock colour
BASE_GAME_PAL_MIRROR = {"fu_he": (7, 8), "syoku": (7, 8)}
BASE_GAME_SPRITES.update(minoHD="mino_HD", frank="FRANK", frdm="frdm00", thdm="thdm00", sedm="sedm00", syoku="fu_he")
BASE_GAME_SPRITES_PARTIAL = {
    "cyupa": "one part loads from a fixed path and stays in the stock colours",
    "dula00": "its jointed body loads from a fixed path and stays in the stock colours",
    "frdm": "its jointed body loads from a fixed path and stays in the stock colours",
    "thdm": "its jointed body and an effect load from fixed paths and stay in the stock colours",
    "sedm": "its jointed body loads from a fixed path and stays in the stock colours",
    "frank": "its skill effect loads from a fixed path and stays in the stock colours",
    # axe_am left this list 2026-11-30: the HoD proxy (766d954) points a copy's thrown axe at the copy's own sprite
    # file, and the game check showed the copy's axe in its own colours.
    "fu_he": "its blob alternates between palette rows 7 and 8 as it moves: a colour set on one row is set on the other "
             "too (a copy's look in the game is owed; the alternation itself was seen 2026-11-16)",
    "syoku": "it draws with the Ectoplasm's sprites (its class does): its colours apply to those (not checked in the game yet)",
}
BASE_GAME_FOLDER_RE = re.compile(r"^data/opd/enemy/[A-Za-z0-9_]{1,6}_(?:[0-9]{2}|[1-9][0-9]{2,8}x)(?:[0-9]|[1-9][0-9]{1,9})(/|\Z)", re.I)   # (a copy's own folder)


def basegame_folder(game_name):
    """The package folder (under data/opd/enemy/) of a base-game copy's own sprites: its game name with _ for the dot
    (zombi.190 -> zombi_190; the proxy makes the same path from the record name)."""
    return game_name.replace(".", "_")


def basegame_main_opd(base):
    """The sprite file the HoD proxy loads from a base-game copy's own folder: p_<the class's constant name>.opd
    (BASE_GAME_SPRITES; hodproxy.cpp's path "<drive>:data/opd/enemy/<folder>/p_<stem>.opd")."""
    return "p_%s.opd" % BASE_GAME_SPRITES[base]


def basegame_has_main_opd(folder, base):
    """Whether `folder` holds basegame_main_opd(base) (without it the proxy's load fails and the copy is invisible)."""
    want = basegame_main_opd(base).lower()
    try:
        return any(f.lower() == want and os.path.isfile(os.path.join(folder, f)) for f in os.listdir(folder))
    except OSError:
        return False


# Per-copy sprite names (docs/research/ENEMY_DLLS.md "Per-copy sprite sets"): the game keys every file it loads by its
# bare name (sub_825B5568 hashes only the text after the last '/'; the parsed .opd is cached again by its stem,
# sub_823CD9E0, and a sprite finds it by that stem's hash, inner+8 -> sub_823D2520). A copy's folder with the stock
# names would share the stock enemy's sprites, whichever loaded first in the stage. So its main .opd, the .opd's
# _idx.dds / _uv.uvb (loaded as <opd stem>_idx.dds), its palette and its pages get names of the same length, all
# lower-case: the first two characters (p_ / c_ / f_ / t_) replaced by a code unique per (package, slot), and the names
# inside the .opd patched in place to match (same length: no offset moves). The class's extra parts load the same
# path (obj+0x34: sub_82242600 / sub_82242C88), so they follow; parts loaded from fixed paths stay the stock files.
SPRITE_CODE_CHARS = "0123456789abcdefghijklmnopqrstuvwxyz"   # (never '_', so no "_arc" and no sprite file's own
# "x_..." name can come out; checked against all 2106 bare file names in the game data, 2026-11-16: no clash)


def sprite_code(pkg, k):
    """The code of the copy in place k of package pkg, unique per (package, place), lower-case letters and digits. The
    first 10 places: 2 characters, base 36 of pkg x MAX_ENEMIES + k (at most 999, so it begins with 0 to r). Later ones
    (FORK_COPIES_FEATURE): 3 characters that begin with s to z, so no name with a 2-character code can be one of theirs.
    Packages from 100 on: 4 characters, then 5, that begin with 3 no place of a package below 100 has."""
    pkg, k = int(pkg), int(k)
    c = SPRITE_CODE_CHARS
    if pkg >= 100:
        first = 99 * MAX_ENEMIES_OPENHOD + MAX_ENEMIES_OPENHOD - MAX_ENEMIES + c.index("s") * 36 * 36   # (one past the last below)
        heads, n = 36 ** 3 - first, (pkg - 100) * MAX_ENEMIES_OPENHOD + k
        if not can_hold(pkg) or not 0 <= k < MAX_ENEMIES_OPENHOD:
            raise CustomEnemyError("no sprite code for package %s slot %s" % (pkg, k))
        # (the 4-character codes have half of the heads, so that none of them begins a 5-character one)
        half = heads // 2
        if n < half * 36:
            h, tail = first + n // 36, c[n % 36]
        else:
            n -= half * 36
            h, tail = first + half + n // 1296, c[n // 36 % 36] + c[n % 36]
        if h >= 36 ** 3:
            raise CustomEnemyError("no sprite code for package %s slot %s" % (pkg, k))
        return c[h // 1296] + c[h // 36 % 36] + c[h % 36] + tail
    n = pkg * MAX_ENEMIES + k
    if 0 <= k < MAX_ENEMIES and 0 <= n < len(c) ** 2:
        return c[n // 36] + c[n % 36]
    n = pkg * MAX_ENEMIES_OPENHOD + k - MAX_ENEMIES + c.index("s") * 36 * 36
    if pkg < 0 or k < MAX_ENEMIES or k >= MAX_ENEMIES_OPENHOD or n >= len(c) ** 3:
        raise CustomEnemyError("no sprite code for package %s slot %s" % (pkg, k))
    return c[n // 1296] + c[n // 36 % 36] + c[n % 36]


def copy_sprite_name(name, code):
    """A file name of a copy's folder (or a name inside its .opd) under the copy's code: same length, lower-case."""
    out = (code + name[len(code):]).lower()
    if len(name) <= len(code) or len(out) != len(name) or "_arc" in out or "." in name[:len(code)]:
        raise CustomEnemyError("the sprite file %s cannot be given a name of its own" % name)
    return out


def copy_main_opd(base, code):
    """The main .opd of a renamed copy folder (what the proxy's "opd" line names)."""
    return copy_sprite_name(basegame_main_opd(base), code)


def rename_copy_sprites(folder, base, code):
    """Give a base-game copy's sprite folder (finalize: copied from the game, recoloured) names of its own, as above.
    Renames the main .opd, its _idx.dds / _uv.uvb, the palette and the pages it names; patches those names inside the
    .opd. Other files (an unused .col, a jointed body .jnt2 the class loads from its fixed path) stay as they are.
    Returns the new main .opd name. Raises CustomEnemyError when a name the .opd holds has no file."""
    return rename_sprite_set(folder, basegame_main_opd(base), lambda n: copy_sprite_name(n, code), base)


def rename_sprite_set(folder, main_name, rename, label, need_palette=True):
    """Rename the sprite set of `folder` whose main .opd is `main_name` with rename(old name) -> new name of the same
    length: the .opd, its _idx.dds / _uv.uvb, the palette and the pages it names, those names patched inside the .opd
    (rename_copy_sprites; a clone's own folder: clone_sprite_name). Returns the new main .opd name. Raises
    CustomEnemyError when a name the .opd holds has no file, or two new names would be the same."""
    from .sprites import Opd
    files = {f.lower(): f for f in os.listdir(folder) if os.path.isfile(os.path.join(folder, f))}
    main = files.get(main_name.lower())
    if not main:
        raise CustomEnemyError("the sprite folder for %s has no %s" % (label, main_name))
    path = os.path.join(folder, main)
    try:
        opd = Opd(path)
    except (OSError, ValueError, struct.error, IndexError) as ex:
        raise CustomEnemyError("the sprite file %s cannot be read (%s)" % (main, ex))
    with open(path, "rb") as f:
        data = bytearray(f.read())
    stem = main.rsplit(".", 1)[0]
    plan = {main: rename(main)}   # current file name -> new
    for ext in ("_idx.dds", "_uv.uvb"):
        f = files.get((stem + ext).lower())
        if f:
            plan[f] = rename(f)
    kinds = set()
    for at, kind, text in opd.name_fields:
        if kind == "label":   # (the authoring label: kept matching the file when it was the opd's own stem)
            if text.lower() == stem.lower():
                data[at + 1:at + 1 + len(text)] = rename(main)[:len(text)].encode("ascii")   # (it is the stem of main)
            continue
        low = text.lower()
        f = files.get(low) or (files.get(low + ".csr") if kind == "page" and "." not in low else None)
        if not f:
            raise CustomEnemyError("the sprite file %s names %s, which its folder lacks" % (main, text))
        plan[f] = rename(f)
        data[at + 1:at + 1 + len(text)] = rename(text).encode("ascii")
        kinds.add(kind)
    if "palette" not in kinds and need_palette:   # (a clone: an .opd naming no palette is renamed all the same)
        raise CustomEnemyError("the sprite file %s names no palette" % main)
    new = list(plan.values())
    kept = {f.lower() for f in files.values() if f not in plan}
    if len(set(new)) != len(new) or kept & set(new):
        raise CustomEnemyError("the sprite folder for %s cannot be given names of its own (two would be the same)" % label)
    with open(path, "wb") as f:
        f.write(bytes(data))
    for old, nw in plan.items():
        if old != nw:
            os.replace(os.path.join(folder, old), os.path.join(folder, nw))
    return plan[main]


def basegame_modes(base):
    """The AI modes (enemyai.MODES) a copy of base-game class `base` can have."""
    if base in BASE_GAME_BOSSES:   # (data only)
        return ("original",)
    return ("original", "extend", "replace") if base in BASE_GAME_REPLACE else ("original", "extend")


def basegame_art_dir(base, game_data=None):
    """The game's own sprite folder of a base-game class (None when it has no generic sprites: BASE_GAME_SPRITES)."""
    from . import library
    if base not in BASE_GAME_SPRITES:
        return None
    return os.path.join(game_data or library.GAME_DATA, "data", "opd", "enemy", BASE_GAME_SPRITES[base])


# The exe's 56 classes (its table at 0x821DDC40): a custom name's hash may not equal any of them.
CLASS_NAMES = (
    "LastBomb", "evil", "majo", "fu_sg", "spec00", "disk00", "snip0", "fm68", "ya_skl", "zombi", "axe_am", "halfh",
    "nirus", "sf_bor", "minoHD", "matan0", "succ", "grasha", "death", "last", "sf_une", "imp", "pros", "maze", "cyupa",
    "sakyu", "fafni", "YA_SK7", "ent", "final", "dula00", "mum", "syoku", "frank", "honeb", "frdm", "thdm", "sedm",
    "boosk", "oferia", "wdrag", "brau", "amala", "armc02", "eye", "fu_he", "harpy", "medusa", "asyu", "x1dr00", "x1dr01",
    "DRA3", "puppet", "buer", "troop", "mimi00",
)
# <class>.<package><place>: zombi.190, zombi.1912; from package 100 on with an x between the two: zombi.101x0 (without it
# that would read as package 10's; fork src/hod/clones.h CopyName)
BASE_GAME_NAME_RE = re.compile(r"^(?=.{1,16}\Z)([A-Za-z0-9_]{1,6})\.([0-9]{2}(?!x)|[1-9][0-9]{2,8}(?=x))x?([0-9]|[1-9][0-9]+)\Z")
# Voice banks a DLL loads from its own package (data/sound/VX_<name> and the Japanese VXJ_<name>, .xsb and .xwb).
VOICES = {"DLL_FcDracula": "ENEMY_FC_DRACULA", "DLL_PsBeel": "ENEMY_BEELZEBUB", "DLL_PSanfauglir": "ENEMY_ANFAUGLIR"}

# Record fields the editor sets (the rest is kept from the base enemy's record).
FIELDS = {
    "hp": (0x04, ">I"), "attack": (0x0C, ">I"), "defense": (0x10, ">I"), "defense2": (0x14, ">I"),
    "points": (0x18, ">I"), "common": (0x1C, ">I"), "rare": (0x20, ">I"), "soul": (0x24, ">I"),
    "soul_chance": (0x2C, ">H"), "common_chance": (0x46, ">H"), "rare_chance": (0x48, ">H"),
}
RESIST = (0x30, 11)   # s16 each: slash, strike, pierce, fire, ice, lightning, holy, dark, curse, stone, poison (B-em-resist-status-labels: the game tests 0x2000 vs +0x40, 0x8000 vs +0x42, 0x4000 vs +0x44)
ELEMENTS = ("Slash", "Strike", "Pierce", "Fire", "Ice", "Lightning", "Holy", "Dark", "Curse", "Stone", "Poison")
LIMITS = {"hp": (1, 999999), "attack": (0, 9999), "defense": (0, 999), "defense2": (0, 999), "points": (0, 999999),
          "common": (0, 0xFFFFFFFF), "rare": (0, 0xFFFFFFFF), "soul": (0, 0xFFFFFFFF), "soul_chance": (0, 1000),
          "common_chance": (0, 1000), "rare_chance": (0, 1000)}


class CustomEnemyError(ValueError):
    pass


def _ownkind():
    """The from-scratch enemy support (hodlib/scratch, shipped since 0.3.0-ALPHA): a clear message if it is missing."""
    try:
        from .scratch import ownkind
    except ImportError:
        raise CustomEnemyError("this level has an enemy made from scratch, which this version of HoD Editor can't build yet")
    return ownkind


# ------------------------------------------------------------------------------------------------ names and records
def fnv1(name):
    """The game's name hash (sub_825BFF28): FNV-1, 32 bits, over the name's bytes."""
    h = 0x811C9DC5
    for c in name.encode("ascii"):
        h = (h * 0x01000193) & 0xFFFFFFFF
        h ^= c
    return h


def _by_number(pkg):
    return sorted(SAFE_PACKAGES).index(pkg) if pkg < 100 else len(SAFE_PACKAGES) + pkg - 100


def compendium_number(pkg, k):
    """The "No." the Monster Compendium shows for a custom enemy: after the official DLC's 52-92, in package order;
    an OpenHoD package's records past the 10th from 1000 (1000 + place * 100 + k)."""
    if k >= MAX_ENEMIES:   # (16 bits hold it: far packages share numbers, which are only shown)
        return 1000 + _by_number(pkg) * 100 + k if pkg < 100 else 10000 + ((pkg - 100) * 100 + k) % 50000
    return 93 + _by_number(pkg) * MAX_ENEMIES + k


def global_index(pkg, k):
    return FIRST_INDEX + (pkg - 1) * MAX_ENEMIES + k


def record_index(pkg, k):
    """The game's record index of package pkg's k-th record, or None past the 10th and from package 100 on (OpenHoD only: the fork gives it the
    next free index of the run, so the tools key it by its UUID and name only and never write a number for it)."""
    return global_index(pkg, k) if 0 <= k < MAX_ENEMIES and pkg < 100 else None


def portrait_number(pkg, k):
    """The number in the record's Compendium picture name enemy_%03d.dds: its index for the first 10, else
    PORTRAIT_OVERFLOW + its position in the package; from package 100 on own_portrait_number (what the fork's loader asks for,
    enemyrec::PortraitNumber)."""
    if pkg >= 100:
        return own_portrait_number(pkg, k)
    return global_index(pkg, k) if 0 <= k < MAX_ENEMIES else PORTRAIT_OVERFLOW + k


def own_portrait_number(pkg, k):
    """The number of a second copy of the picture of a record past the 10th: no other package's has it, while portrait_number's
    does not say the package, and the game keeps pictures by the bare file name. For an OpenHoD build that asks for this name."""
    return PORTRAIT_OWN + pkg * 1000 + k


def _write_portrait(dst, pkg, k, blob):
    """The Compendium picture of package pkg's k-th record, under each name an OpenHoD build may ask for."""
    folder = os.path.join(dst, "data", "enemy", "dictionary")
    os.makedirs(folder, exist_ok=True)
    for n in [portrait_number(pkg, k)] + ([own_portrait_number(pkg, k)] if k >= MAX_ENEMIES and pkg < 100 else []):
        with open(os.path.join(folder, "enemy_%03d.dds" % n), "wb") as f:
            f.write(blob)


def max_enemies(openhod=None):
    """Custom enemies one level (one package) can hold for the game the tools are set to: MAX_ENEMIES_OPENHOD on an
    OpenHoD build, else MAX_ENEMIES. `openhod` given: for that target instead."""
    return MAX_ENEMIES_OPENHOD if (target_is_openhod() if openhod is None else openhod) else MAX_ENEMIES


def copies_anywhere():
    """Whether the game the tools are set to takes a copy of a base-game enemy at any of a package's records, and any
    number of them (an OpenHoD build whose stamp lists FORK_COPIES_FEATURE)."""
    from . import enemyproxy, toolcaps
    return toolcaps.has_feature(enemyproxy.FORK_COPIES_FEATURE)


def any_names():
    """Whether the game the tools are set to runs a DLC-style enemy whose record has any name (an OpenHoD build whose
    stamp lists FORK_RUNS_FEATURE: a "runs" line says which module): no case flips, so no limit on the copies of one
    enemy in a level and no package a name doesn't fit."""
    from . import enemyproxy, toolcaps
    return toolcaps.has_feature(enemyproxy.FORK_RUNS_FEATURE)


def any_name(pkg, eid, taken):
    """The record name of the level's enemy `eid` (its id in the level) in package `pkg` where any name runs (any_names):
    DLL_ and 11 characters of a hash of the two, so the same on every PC; the next of the row while a name of `taken`
    ({fnv1 hash: name}) has its hash."""
    import hashlib
    n = 0
    while True:
        h = hashlib.sha256(("%d/%s/%d" % (pkg, eid, n)).encode("utf-8")).digest()
        name = "DLL_" + "".join(LOCAL_NAME_CHARS[b % len(LOCAL_NAME_CHARS)] for b in h[:11])
        if fnv1(name) not in taken:
            return name
        n += 1


def record_name_for(label, pkg, eid, module, flipped, taken):
    """The name of a DLC-style enemy's record in package `pkg`: (name, what its installed entry says of it besides).
    flipped(): the case flip of its module's name (variant_name, clone_game_name), which raises where there is none.
    A game without any_names() gets that one. With it: any_name(), and the entry says the `module` the record runs
    ("runs", enemyproxy's line; the package holds dll/enemy/<module>.dll) and, where there is one, the case flip ("flip"):
    the name every other PC and older tools know it by (shared_files, forkids.derive: its uuid comes from it).
    Raises CustomEnemyError."""
    free = any_names()
    try:
        flip = flipped()
    except CustomEnemyError:
        if not free:
            raise
        flip = None
    if free:
        return any_name(pkg, eid, taken), dict({"runs": module}, **({"flip": flip} if flip else {}))
    if fnv1(flip) in taken:
        raise CustomEnemyError("%s: its game name %s clashes with %s (pick another package)" % (label, flip, taken[fnv1(flip)]))
    return flip, {}


def shared_name(o, k, pkg):
    """The record name of the installed entry `o` (the k-th) as it is on every PC: its own, unless that or its module's
    name is this PC's or this game's own: then the case flip it has (a renamed clone's: of its author's name), else its
    place in the level (PLACEHOLDER), which an install takes (_finalize)."""
    if o.get("enemy"):
        return PLACEHOLDER % k
    if o.get("own_name"):
        try:
            return clone_game_name(o["own_name"], pkg)
        except CustomEnemyError:   # (too few letters for this package: any_names)
            return PLACEHOLDER % k
    if o.get("runs") or o.get("script"):
        return o.get("flip") or PLACEHOLDER % k
    return o["game_name"]


def needs_stock_slot(e, art=None):
    """Whether a checked custom enemy must be one of its package's first 10 records: a base-game copy and a recoloured
    DLC variant on an OpenHoD build without FORK_COPIES_FEATURE (it reads a copy's place as one digit of its name)."""
    base = e.get("base")
    if e.get("own") or e.get("clone") or is_mod_base(base) or copies_anywhere():
        return False
    if base in BASE_GAME:
        return True
    return bool(base in BASES and (art or {}).get(BASES[base][1][0]))


def slot_order(enemies, art=None):
    """A level's checked custom enemies in record order: as listed for up to MAX_ENEMIES; for more (OpenHoD), the ones
    that need one of the first 10 places (needs_stock_slot) first, each group in list order. Raises CustomEnemyError
    when more than MAX_ENEMIES need those places."""
    if len(enemies) <= MAX_ENEMIES:
        return list(enemies)
    first = [e for e in enemies if needs_stock_slot(e, art)]
    if len(first) > MAX_ENEMIES:
        raise CustomEnemyError("a level can have at most %d custom enemies made from base-game enemies or recoloured "
                               "DLC enemies (it has %d)" % (MAX_ENEMIES, len(first)))
    return first + [e for e in enemies if not needs_stock_slot(e, art)]


def packages_text():
    """The package numbers that can hold custom enemies, for messages: "9, 10 and 17-99"."""
    ns, runs = sorted(SAFE_PACKAGES), []
    for n in ns:
        if runs and n == runs[-1][1] + 1:
            runs[-1][1] = n
        else:
            runs.append([n, n])
    parts = ["%d-%d" % (a, b) if b > a + 1 else "%d, %d" % (a, b) if b > a else "%d" % a for a, b in runs]
    return ", ".join(parts[:-1]) + " and " + parts[-1] if len(parts) > 1 else parts[0]


def _unsafe(pkg):
    return CustomEnemyError("custom enemies need package %s (package %s cannot hold enemy records)"
                            % (packages_text(), pkg))


def _variant_number(pkg, j):
    """The case-flip number of the j-th copy of one base in package pkg, unique per (package, j). The first six
    packages keep their numbers 1-30 (installed levels keep their names); later ones count package first, so a
    base with few letters still fits many packages when a level has one copy of it."""
    p = _place(pkg)
    old = len(PREFERRED_PACKAGES)
    if p < old:
        return p * MAX_PER_BASE + j + 1
    return old * MAX_PER_BASE + 1 + (p - old) + j * (len(SAFE_PACKAGES) - old)


def variant_name(base, pkg, j):
    """The game name of the j-th custom enemy made from `base` in package `pkg`: the base's name with the case of
    its letters after "DLL_" flipped by the bits of a number unique to (package, j). The runtime lower-cases the DLL's
    path, so it runs the base's code; the game hashes the name as it is, so it is a type of its own."""
    if not can_hold(pkg):
        raise _unsafe(pkg)
    if not 0 <= j < MAX_PER_BASE:
        raise CustomEnemyError("at most %d custom enemies of one kind per level" % MAX_PER_BASE)
    n = _variant_number(pkg, j)
    letters = [i for i, c in enumerate(base) if i >= 4 and c.isalpha()]
    if n >= 1 << len(letters):
        raise CustomEnemyError("%s has too few letters for another custom copy in package %d" % (base, pkg))
    out = list(base)
    for b, i in enumerate(letters):
        if n >> b & 1:
            out[i] = out[i].swapcase()
    return "".join(out)


def basegame_name(base, pkg, k):
    """The game name of a custom enemy made from the base-game class `base`, k-th in package `pkg`'s records:
    "<class>.<package, 2 digits><k>" (zombi.190, zombi.1912), from package 100 on "<class>.<package>x<k>". The package in the name keeps it unique across installed levels;
    the HoD proxy reads the class back from the text before the dot and checks the rest against the record's index."""
    if base not in BASE_GAME:
        raise CustomEnemyError("%s cannot be used as a base" % base)
    if not can_hold(pkg):
        raise _unsafe(pkg)
    if not 0 <= k < MAX_ENEMIES_OPENHOD:
        raise CustomEnemyError("at most %d custom enemies per level" % MAX_ENEMIES_OPENHOD)
    return "%s.%02d%s%d" % (base, pkg, "x" if pkg > 99 else "", k)   # (k past 9: FORK_COPIES_FEATURE, needs_stock_slot)


def basegame_parts(name):
    """(class, package, k) of a base-game custom enemy's game name, or None when it does not have that shape."""
    m = BASE_GAME_NAME_RE.match(name if isinstance(name, str) else "")
    if not m or m.group(1) not in BASE_GAME:
        return None
    return m.group(1), int(m.group(2)), int(m.group(3))


def basegame_record(base, game_data=None, folders=None):
    """(record of the base-game class `base`, its index in the game's EnemyParam.dat = its bestiary picture number).
    game_data: the game's own data folder (default: the one the tools found; the Mod Loader passes its own). A class in
    BASE_GAME_DLC: its record from that DLC's folder in `folders` (package_folders), its index the global one."""
    from . import library
    if base not in BASE_GAME:
        raise CustomEnemyError("%s cannot be used as a base" % base)
    if base in BASE_GAME_DLC:
        pkg, k = BASE_GAME_DLC[base]
        folder = basegame_dlc_folder(base, folders)
        recs = read_records(os.path.join(folder, "data", "enemy", "EnemyParam%02d.dat" % pkg))
        if k < len(recs) and record_name(recs[k]) == base:
            return recs[k], global_index(pkg, k)
        raise CustomEnemyError("%s is not where expected in EnemyParam%02d.dat" % (base, pkg))
    path = os.path.join(game_data or library.GAME_DATA, "data", "enemy", "EnemyParam.dat")
    if not os.path.exists(path):
        raise CustomEnemyError("%s needs the game's own data/enemy/EnemyParam.dat, which was not found" % base)
    recs = read_records(path)
    i = BASE_GAME[base]
    if i < len(recs) and record_name(recs[i]) == base:
        return recs[i], i
    raise CustomEnemyError("%s is not where expected in the game's EnemyParam.dat" % base)


def basegame_dlc_folder(base, folders):
    """The installed DLC folder that holds the record of a class in BASE_GAME_DLC (raises when it is missing)."""
    pkg = BASE_GAME_DLC[base][0]
    folder = (folders or {}).get(pkg)
    if not folder or not os.path.exists(os.path.join(folder, "data", "enemy", "EnemyParam%02d.dat" % pkg)):
        from .gamepaths import OFFICIAL_NAMES
        raise CustomEnemyError("%s needs the %s DLC to be made, which is not installed"
                               % (BASE_GAME_TITLES.get(base, base), OFFICIAL_NAMES.get(pkg, "package %d" % pkg)))
    return folder


def basegame_portrait(index, game_data=None, base=None, folders=None):
    """The game's own bestiary picture of base record `index` (in the game data, not in a package; game_data: the
    game's own data folder, default the one the tools found). A class `base` in BASE_GAME_DLC: its DLC's picture."""
    from . import library
    if base in BASE_GAME_DLC:
        return os.path.join(basegame_dlc_folder(base, folders), "data", "enemy", "dictionary", "enemy_%03d.dds" % index)
    return os.path.join(game_data or library.GAME_DATA, "data", "opd", "enemy", "dictionary", "enemy_%03d.dds" % index)


def read_records(path):
    b = open(path, "rb").read()
    if b[:4] != b"ENEM":
        raise CustomEnemyError("%s is not an enemy table" % os.path.basename(path))
    n = struct.unpack_from(">I", b, 8)[0]
    return [bytearray(b[12 + RECORD * i:12 + RECORD * (i + 1)]) for i in range(n) if 12 + RECORD * (i + 1) <= len(b)]


def write_records(path, records):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(struct.pack(">4sII", b"ENEM", 1, len(records)) + b"".join(bytes(r) for r in records))


def record_name(r):
    return bytes(r[0x50:0x60]).split(b"\0")[0].decode("ascii", "replace")


def record_values(r):
    """The editor's view of a record."""
    v = {k: struct.unpack_from(f, r, o)[0] for k, (o, f) in FIELDS.items()}
    v["resist"] = list(struct.unpack_from(">%dh" % RESIST[1], r, RESIST[0]))
    v["bestiary"] = bool(struct.unpack_from(">H", r, 0x4C)[0])
    return v


def package_folders(content_dir):
    """{package number: folder} of every content package in content_dir (the 000info/packageNN.dat it carries)."""
    out = {}
    try:
        names = os.listdir(content_dir)
    except OSError:
        return out
    spare = officialdlc.spares(content_dir)   # (an official DLC that is there twice: the folder the game uses)
    for name in sorted(names):
        info = os.path.join(content_dir, name, "000info")
        if name.endswith((".old", ".tmp")) or name in spare or not os.path.isdir(info):
            continue
        for f in os.listdir(info):
            n = pkgnum.of_file(f)
            if n:
                out.setdefault(n, os.path.join(content_dir, name))
    return out


def base_record(base, folders):
    """(record of the base enemy, its DLC folder); raises when the DLC is not installed."""
    r, folder, _ = base_record_at(base, folders)
    return r, folder


def base_record_at(base, folders):
    """(record, DLC folder, its global index = the number of its bestiary picture, enemy_<index>.dds)."""
    if base not in BASES:
        raise CustomEnemyError("%s cannot be used as a base (only the DLC's own enemy types can)" % base)
    pkg = BASES[base][0]
    folder = folders.get(pkg)
    path = folder and os.path.join(folder, "data", "enemy", "EnemyParam%02d.dat" % pkg)
    if not path or not os.path.exists(path):
        from .gamepaths import OFFICIAL_NAMES
        raise CustomEnemyError("%s needs the %s DLC, which is not installed" % (base, OFFICIAL_NAMES.get(pkg, "package %d" % pkg)))
    for k, r in enumerate(read_records(path)):
        if record_name(r) == base:
            return r, folder, global_index(pkg, k)
    raise CustomEnemyError("%s is not in %s" % (base, os.path.basename(path)))


def bases(content_dir, basegame=False):
    """Every base for the editor: name, DLC, installed or not, the base's own values, its sprite folder. With
    basegame=True also the base-game classes (BASE_GAME: "basegame" and "proxy" set, package 0, dlc "Base game")."""
    from .gamepaths import OFFICIAL_NAMES
    folders = package_folders(content_dir)
    out, bg = [], []
    if basegame:
        for name in BASE_GAME:
            e = {"name": name, "package": 0, "dlc": "Base game", "art": name, "boss": name in BASE_GAME_BOSSES, "installed": False,
                 "basegame": True, "proxy": True}
            try:
                r, i = basegame_record(name, folders=folders)
                e.update(installed=True, values=record_values(r), index=i,
                         picture=os.path.exists(basegame_portrait(i, base=name, folders=folders)))
                if name in BASE_GAME_DLC:
                    e["dlc"] = "Base game (record from %s)" % OFFICIAL_NAMES.get(BASE_GAME_DLC[name][0], "")
            except (CustomEnemyError, OSError):
                pass
            bg.append(e)
    for name, (pkg, art) in BASES.items():
        e = {"name": name, "package": pkg, "dlc": OFFICIAL_NAMES.get(pkg, ""), "art": art[0], "boss": name in BOSSES,
             "installed": False}
        try:
            r, dlc, gi = base_record_at(name, folders)
            e.update(installed=True, values=record_values(r), index=gi,
                     picture=os.path.exists(os.path.join(dlc, "data", "enemy", "dictionary", "enemy_%03d.dds" % gi)))
        except CustomEnemyError:
            pass
        out.append(e)
    return out + bg   # (the DLC's first, as before)


# ------------------------------------------------------------------------------------------------ mod enemies
# The enemy kit of a built-in game mod (the contract its build fills; CATACOMBS_MOD_ENEMIES.md in the shared notes):
#
#   <tools root>/work/mod_enemies/<mod id>/<module name>/      (mod_kit_dir; local to this PC, never shared)
#       enemy.json      {"format": 1, "mod": "<mod id>", "name": "<module name>", "title": "Poison Worm",
#                        "desc": "...", "boss": false, "template": "DLL_FCbat" (a BASES enemy: its row is the start),
#                        "image_base": "0x87600000" (the module's clone slot), "stats": {FIELDS keys, "resist": [11]},
#                        "sprites": ["DLL_PWorm", ...] (folders under sprites/, its own name's among them),
#                        "portrait": "portrait.png" (optional), "voice": "ENEMY_CERBERUS" (optional),
#                        "mod_version": 1 (optional), "kit_shots": [...] (optional, what it fires: said only)}
#       module/<name>.dll                    the module's XEX in the clone layout at image_base, its own name inside
#                                            (moduleclone.clone_module; installed as dll/enemy/<case flip>.dll)
#       hodmods/<profile>/<name>.<profile>.json, harmonyrecomp_<name>.dll   its host library (enemymodule.build)
#       sprites/<folder>/...                 installed as data/enemy/<folder>/
#       portrait.png                         the Compendium picture (384x272 RGBA, any size is fitted)
#       sound/VX_<voice>.xsb/.xwb (+ VXJ_)   its voice bank
# The tools' own mods (BUILTIN_MODS_DIR/<mod id>.hodmod) and the mods players add in the Mod Loader (ADDED_MODS_DIR)
# can have enemies: any whose manifest has an enemy_kit block (kit_mods). An added mod's kit is module-clone recipes
# and art files it carries; levels name its enemies by UUID (levelrefs), and a chapter that places them needs the mod
# by UUID (added_mod_refs). docs/HODMOD_REFERENCE_FOR_AI.md 9.0-9.0a; example: examples/mod_enemies.
def mod_base_parts(base):
    """(mod id, module name) of a mod enemy's base "mod:<mod id>/<module name>", or None."""
    m = MOD_BASE_RE.match(base) if isinstance(base, str) else None
    return (m.group(1), m.group(2)) if m else None


def is_mod_base(base):
    return mod_base_parts(base) is not None


def mod_store(store=None):
    from . import library
    return store or MOD_ENEMY_STORE or os.path.join(library.ROOT, "work", "mod_enemies")


def builtin_mod_ids(builtin_dir=None):
    """Ids of the game mods that come with the tools (their .hodmod files' names)."""
    from . import library
    d = builtin_dir or BUILTIN_MODS_DIR or os.path.join(library.ROOT, "tools", "modloader", "mods")
    try:
        return sorted(f[:-7] for f in os.listdir(d) if f.endswith(".hodmod") and re.fullmatch(
            r"[a-z0-9][a-z0-9-]{0,39}", f[:-7]) and os.path.isfile(os.path.join(d, f)))
    except OSError:
        return []


MOD_STATE_FILE = None   # (None: the Mod Loader's own <tools>/modloader/loader_data/hodmods.json; the tests point it
#                          elsewhere)


def mod_turned_on(mod_id):
    """Whether the game mod is on in the Mod Loader's Game mods: True, False (off, or never turned on), or None when the
    Mod Loader's state can't be read (no claim is made then)."""
    from . import library
    path = MOD_STATE_FILE or os.path.join(gamepaths.loader_data(), "hodmods.json")
    try:
        with open(path, encoding="utf-8") as f:
            s = safejson.load(f)
    except (OSError, ValueError, RecursionError):
        return None
    if not isinstance(s, dict):
        return None
    v = s.get(mod_id)
    return bool(isinstance(v, dict) and v.get("enabled"))


def mod_kit_dir(mod_id, name, store=None):
    return os.path.join(mod_store(store), mod_id, name)


def mod_ids(enemies):
    """The game mods that come with the tools which a list of custom enemies (a project's or a recipe's) needs, sorted
    (for needs_hodmods; the mods players added are matched by UUID: added_mod_refs)."""
    out = set()
    added = {i for i, k in kit_mods().items() if not k["builtin"]}
    for e in enemies or []:
        p = mod_base_parts(e.get("base")) if isinstance(e, dict) else None
        if p and p[0] not in added:
            out.add(p[0])
    return sorted(out)


def added_mod_refs(enemies):
    """[{"uuid", "name"}] of the game mods players added whose enemies a list of custom enemies uses (needs_mods, with
    "added": the Mod Loader matches those by UUID at Start)."""
    kits, out = kit_mods(), {}
    for e in enemies or []:
        p = mod_base_parts(e.get("base")) if isinstance(e, dict) else None
        k = kits.get(p[0]) if p else None
        if k and not k["builtin"] and k["uuid"]:
            out[k["uuid"]] = {"uuid": k["uuid"], "name": k["title"]}
    return [out[u] for u in sorted(out)]


def _kit_stats(label, s):
    """A kit's stats checked as a level's are (LIMITS, resist) -> {key: value}."""
    if s is None:
        return {}
    if not isinstance(s, dict) or set(s) - set(LIMITS) - {"resist"}:
        raise CustomEnemyError("%s: its stats are {%s, resist}" % (label, ", ".join(LIMITS)))
    out = {}
    for k, v in s.items():
        if k == "resist":
            if not (isinstance(v, list) and len(v) == RESIST[1] and all(
                    isinstance(x, int) and not isinstance(x, bool) and -100 <= x <= 100 for x in v)):
                raise CustomEnemyError("%s: resist is %d whole numbers from -100 to 100" % (label, RESIST[1]))
            out[k] = list(v)
            continue
        lo, hi = LIMITS[k]
        if isinstance(v, bool) or not isinstance(v, int) or not lo <= v <= hi:
            raise CustomEnemyError("%s: %s must be %d-%d" % (label, k, lo, hi))
        if k in ("common", "rare", "soul") and not _item_ok(k, v):
            raise CustomEnemyError("%s: %s is not an item the game has (0x%x)" % (label, k, v))
        out[k] = v
    return out


def _kit_profiles(d, name, image_base):
    """{profile: folder} of a kit's host libraries built for its module (its description fits: name, address, layout).
    image_base None: libraries that run at any address, built from the very module file there."""
    from .enemyclone import LAYOUT
    from .relocmodule import runs_anywhere
    out = {}
    for prof in KIT_PROFILES:
        pd = os.path.join(d, "hodmods", prof)
        jp, lib = os.path.join(pd, "%s.%s.json" % (name, prof)), os.path.join(pd, modulelib.module_file(name))
        if not (os.path.isfile(jp) and os.path.isfile(lib)):
            continue
        try:
            with open(jp, encoding="utf-8") as f:
                info = safejson.load(f)
            if image_base is None:
                ok = isinstance(info, dict) and info.get("name") == name and runs_anywhere(dict(info, profile=prof)) and \
                    info.get("kit_xex_sha256") == _file_sha(os.path.join(d, "module", name + ".dll"))
            else:
                ok = isinstance(info, dict) and info.get("name") == name and info.get("layout") == LAYOUT and \
                    int(str(info.get("image_base", "")), 16) == image_base
        except (OSError, ValueError, TypeError, RecursionError):
            ok = False
        if ok:
            out[prof] = pd
    return out


def toolcaps_exe():
    from . import toolcaps
    return toolcaps.tool_exe()


def read_mod_enemy(base, store=None, builtin_dir=None, need_module=True, need_on=False, mod_uuid=None):
    """The enemy kit of the mod enemy `base`, checked: {"base", "mod", "name", "title", "desc", "boss", "template",
    "image_base", "stats", "sprites": {folder: path}, "portrait": path or None, "voice": name or None, "voice_files":
    [paths], "module": path, "profiles": {profile: folder}, "dir", "local": its module's name in files and records here
    (the enemy's own in a kit with slots), "enemy": its UUID when its module runs at any address, else None (its
    image_base says where the file is stored, never where it runs)}. Raises CustomEnemyError when the mod is not one
    that comes with the tools, its kit is missing (the mod not built on this PC yet) or anything in it is off.
    need_module=False: the module and host libraries may be missing still (the editor's list). need_on: also refused
    while the mod is turned off in the Mod Loader (mod_turned_on False: its kit stays on this PC, but a level with
    the enemy can't be played until it is on again)."""
    from .enemyclone import is_slot, image_base as xex_base, layout_ok
    from . import levelrefs, relocmodule
    parts = mod_base_parts(base)
    if not parts:
        raise CustomEnemyError("%s is not an enemy from a game mod" % (base,))
    mod, name = parts
    kits = kit_mods(builtin_dir)
    if mod not in kits and mod not in builtin_mod_ids(builtin_dir):
        raise CustomEnemyError("%s: %s is not a game mod with enemies here: add it in the Mod Loader's Game mods" % (name, mod))
    if name.lower() not in fixed_module_names() | {n.lower() for n in (kits.get(mod) or {}).get("names") or ()} or (
            mod in kits and name not in kits[mod]["names"] and own_names(kits[mod])):
        raise CustomEnemyError("%s is not an enemy module of the game mod %s" % (name, mod))
    d = mod_kit_dir(mod, name, store)
    jp = os.path.join(d, KIT_FILE)
    if not os.path.isfile(jp):
        raise CustomEnemyError("%s needs the game mod %s made on this PC: turn it on in the Mod Loader (its files from "
                               "your own games, then its build)" % (name, mod))
    try:
        with open(jp, encoding="utf-8") as f:
            k = safejson.load(f)
    except (OSError, ValueError, RecursionError) as ex:
        raise CustomEnemyError("%s: the game mod %s's enemy kit is damaged (%s)" % (name, mod, ex))
    label = "%s (game mod %s)" % (name, mod)
    if not isinstance(k, dict) or k.get("format") != KIT_FORMAT or k.get("mod") != mod or k.get("name") != name:
        raise CustomEnemyError("%s: its enemy kit is for another enemy or format: turn the mod off and on again" % label)
    added = mod in kits and not kits[mod]["builtin"]
    if added and (k.get("mod_uuid") is None or k.get("mod_uuid") != kits[mod]["uuid"] or
                  (mod_uuid is not None and mod_uuid != k.get("mod_uuid"))):
        raise CustomEnemyError("%s: its enemy kit is left from another game mod of this id: turn the mod off and on "
                               "again in the Mod Loader" % label)
    if k.get("script") is True:   # (made from scratch: no module, its .hodenemy is the kit)
        from . import scriptenemies
        if need_module and toolcaps_exe() and not scriptenemies.supported():
            raise CustomEnemyError(scriptenemies.NEEDS_GAME % label)
        if need_on and mod_turned_on(mod) is False:
            raise CustomEnemyError("%s: the game mod %s is turned off: turn it on in the Mod Loader's Game mods to play a level with it" % (label, mod))
        return scriptenemies.read_kit(base, label, k, d, kits.get(mod) or {})
    anywhere = "module" in k
    if mod in kits and anywhere != kits[mod]["any_address"]:
        raise CustomEnemyError("%s: its enemy kit is from another version of the mod: press Start or Apply in the Mod "
                               "Loader, which makes it again" % label)
    local = k["module"] if anywhere else name
    uid = (kits.get(mod) or {}).get("uuid") or k.get("mod_uuid")
    if not isinstance(local, str) or (anywhere and not (clone_letters_ok(local) and uid)):
        raise CustomEnemyError("%s: bad module name %r" % (label, str(local)[:30]))
    title = _clean_text(k.get("title"), 40) or name
    desc = _clean_text(k.get("desc"), 120)
    tpl = k.get("template")
    if tpl not in BASES:
        raise CustomEnemyError("%s: its template %r is not a DLC enemy" % (label, tpl))
    ib = k.get("image_base")
    ib = int(ib, 16) if isinstance(ib, str) and re.fullmatch(r"0x[0-9A-Fa-f]{1,8}", ib) else None
    if anywhere:
        ib = relocmodule.BASE
    if ib is None or not is_slot(ib):
        raise CustomEnemyError("%s: bad guest address for its module" % label)
    stats = _kit_stats(label, k.get("stats"))
    sprites = {}
    for folder in k.get("sprites") or []:
        if not isinstance(folder, str) or not re.fullmatch(r"DLL_[A-Za-z0-9_]{1,24}", folder):
            raise CustomEnemyError("%s: bad sprite folder %r" % (label, str(folder)[:30]))
        p = os.path.join(d, "sprites", folder)
        if not os.path.isdir(p):
            raise CustomEnemyError("%s: its sprite folder %s is missing" % (label, folder))
        sprites[folder] = p
    official = k.get("official") is True   # (it runs on the official module: hodlib/dlccopies.py)
    sheet = k.get("sprite")
    if official and sheet is not None and not (isinstance(sheet, str) and re.fullmatch(r"[A-Za-z0-9_]{1,36}\.opd", sheet)):
        raise CustomEnemyError("%s: bad sprite file %r" % (label, str(sheet)[:40]))
    if local.lower() not in {f.lower() for f in sprites} and not (official and sheet is None):
        raise CustomEnemyError("%s: its own sprite folder %s is missing (its module draws from it)" % (label, local))
    portrait = None
    if k.get("portrait") is not None:
        pic = str(k["portrait"])
        portrait = os.path.join(d, pic)
        if not PICTURE_RE.match(pic) or not pic.lower().endswith(".png") or not os.path.isfile(portrait):
            raise CustomEnemyError("%s: its Compendium picture %r is missing" % (label, pic[:64]))
    voice, voice_files = k.get("voice"), []
    if voice is not None:
        if not isinstance(voice, str) or not re.fullmatch(r"ENEMY_[A-Z0-9_]{1,24}", voice):
            raise CustomEnemyError("%s: bad voice bank name %r" % (label, str(voice)[:30]))
        for pre in ("VX_", "VXJ_"):
            for ext in (".xsb", ".xwb"):
                p = os.path.join(d, "sound", pre + voice + ext)
                if os.path.isfile(p):
                    voice_files.append(p)
                elif pre == "VX_":
                    raise CustomEnemyError("%s: its voice bank %s%s is missing" % (label, pre + voice, ext))
    module = os.path.join(d, "module", local + ".dll")
    profiles = _kit_profiles(d, local, None if anywhere else ib)
    if need_module and anywhere:   # (a level with it is for a game that finds it: said here, before the level is installed
        from . import cotmkit, toolcaps   # or listed as ready; the Mod Loader's start says it for an installed one)
        why = cotmkit.any_address_problem((kits.get(mod) or {}).get("shots"), toolcaps.has_feature, toolcaps.is_openhod()) \
            if toolcaps.tool_exe() else ""
        if why:
            raise CustomEnemyError("%s: %s" % (label, why))
    if need_module and official:
        from . import dlccopies
        if toolcaps_exe() and not dlccopies.supported():
            raise CustomEnemyError("%s: it needs a newer OpenHoD, which runs copies of DLC enemies without a build of their own" % label)
    elif need_module:
        try:
            with open(module, "rb") as f:
                at = xex_base(f.read())
        except Exception:  # noqa: BLE001  (missing or damaged: said below)
            at = None
        if at != ib or not layout_ok(module):
            raise CustomEnemyError("%s: its module is missing or damaged: turn the mod off and on again" % label)
        if not profiles:
            raise CustomEnemyError("%s: its module has no host library built on this PC yet (the Mod Loader builds it "
                                   "when the mod is turned on)" % label)
    if need_on and mod_turned_on(mod) is False:
        raise CustomEnemyError("%s: the game mod %s is turned off (its enemy kit is still on this PC): turn it on in "
                               "the Mod Loader's Game mods to play a level with it" % (label, mod))
    return {"base": base, "mod": mod, "name": name, "title": title, "desc": desc, "boss": bool(k.get("boss")),
            "template": tpl, "image_base": ib, "stats": stats, "sprites": sprites, "portrait": portrait,
            "voice": voice, "voice_files": voice_files, "module": None if official else module, "profiles": {} if official else profiles, "dir": d,
            "official": official, "sheet": sheet if official else None,
            "kit_shots": [s for s in k.get("kit_shots") or [] if isinstance(s, str)][:None if anywhere else 16],
            "local": local, "enemy": levelrefs.kit_enemy_uuid(uid, name, (kits.get(mod) or {}).get("uuids")) if anywhere
            else None,
            "mod_version": k.get("mod_version") if isinstance(k.get("mod_version"), int) else None,
            "mod_uuid": kits[mod]["uuid"] if mod in kits else None, "added": added}


def mod_enemies(content_dir=None, store=None, builtin_dir=None):
    """Every mod enemy whose kit is on this PC, for the editor's enemy palette: [{"base" ("mod:<mod>/<name>", what a
    level's custom enemy names), "mod", "name", "title", "desc", "boss", "template", "dlc" (the template's DLC),
    "values" (its row's values as bases() gives them: the template's own with the kit's stats, when the DLC is in
    content_dir; else the kit's stats alone), "picture" (its portrait's path or None), "sprites" ({folder: path}),
    "ready" (module and host library there and the mod on in the Mod Loader: it can be installed and played), "why"
    (None, or what is missing)}], sorted. An enemy a mod's enemy_kit names whose kit is not made on this PC yet (the
    mod added but never turned on, or its build failed) is listed too, by its manifest title, with only "base",
    "mod", "name", "title", "boss", "ready" False and "why" (what to do): the editor shows it as not usable."""
    from . import scriptenemies
    from .gamepaths import OFFICIAL_NAMES
    folders = package_folders(content_dir) if content_dir else {}
    out = []
    root = mod_store(store)
    kits = kit_mods(builtin_dir)
    for mod in sorted(set(builtin_mod_ids(builtin_dir)) | set(kits)):
        md = os.path.join(root, mod)
        for name in sorted(os.listdir(md)) if os.path.isdir(md) else []:
            if mod in kits and own_names(kits[mod]) and name not in kits[mod]["names"]:
                continue   # (an added or format 2 mod's folder holds only the enemies its manifest names)
            base = "%s%s/%s" % (MOD_PREFIX, mod, name)
            if not MOD_BASE_RE.match(base):
                continue
            try:
                k = read_mod_enemy(base, store, builtin_dir, need_module=False)
            except CustomEnemyError as ex:
                out.append({"base": base, "mod": mod, "name": name, "title": name, "ready": False, "why": str(ex),
                            "mod_uuid": (kits.get(mod) or {}).get("uuid"), "added": not (kits.get(mod) or {}).get("builtin", True)})
                continue
            values = dict(k["stats"])
            try:
                if k["template"] is None:   # (made from scratch: its values are all its own)
                    raise CustomEnemyError("no template")
                r, _, _ = base_record_at(k["template"], folders)
                v = record_values(r)
                v.update(k["stats"])
                values = v
            except CustomEnemyError:
                pass
            try:
                read_mod_enemy(base, store, builtin_dir, need_on=True)
                why = None
            except CustomEnemyError as ex:
                why = str(ex)
            out.append({"base": base, "mod": mod, "name": name, "title": k["title"], "desc": k["desc"],
                        "boss": k["boss"], "template": k["template"],
                        "dlc": OFFICIAL_NAMES.get(BASES[k["template"]][0], "") if k["template"] else "", "values": values,
                        "picture": k["portrait"], "sprites": k["sprites"], "ready": why is None, "why": why,
                        "mod_uuid": k["mod_uuid"], "added": k["added"],
                        **({"lets_go": [{"name": n, "enemy": u} for n, u in rows]} if (rows := scriptenemies.let_go_of({"base": base})) else {})})
        made = {n.lower() for n in os.listdir(md)} if os.path.isdir(md) else set()
        km = kits.get(mod) or {}
        for name in sorted(km.get("names") or {}):   # (named by the manifest, no kit made here yet)
            base = "%s%s/%s" % (MOD_PREFIX, mod, name)
            if name.lower() in made or not MOD_BASE_RE.match(base):
                continue
            inf = (km.get("info") or {}).get(name) or {}
            out.append({"base": base, "mod": mod, "name": name, "title": inf.get("title") or name,
                        "boss": bool(inf.get("boss")), "ready": False,
                        "why": "%s (%s) needs the game mod %s made on this PC: turn it on in the Mod Loader's Game mods "
                               "(it makes the enemy from your own games' files, then builds it; if it can't be turned "
                               "on, the Mod Loader says why)" % (inf.get("title") or name, name, km.get("title") or mod),
                        "mod_uuid": km.get("uuid"), "added": not km.get("builtin", True)})
    return out


# ------------------------------------------------------------------------------------------------ colours
def _tint_of(art):
    """(tint hue, tint saturation, share 0..1) of the art's tint ("tint": "#rrggbb", "tint_amount": percent, 50 when
    absent), or None when it has none."""
    t = art.get("tint")
    amount = float(art.get("tint_amount", 50))
    if not t or amount <= 0:
        return None
    c = str(t).lstrip("#")
    th, _, ts = colorsys.rgb_to_hls(*(int(c[i:i + 2], 16) / 255.0 for i in (0, 2, 4)))
    return th, ts, min(amount, 100.0) / 100.0


def _hls_shift(rgb, art):
    """rgb float array (..., 3) in 0..1 -> recoloured by the art's hue (degrees), saturation and light (percent), then
    its tint (quick variants: each colour moved toward the tint's hue and saturation at its own lightness, by
    tint_amount percent, so the shading stays)."""
    hue, sat, light = float(art.get("hue") or 0), float(art.get("sat", 100)), float(art.get("light", 100))
    tint = _tint_of(art)
    if not hue and sat == 100 and light == 100 and not tint:
        return rgb
    flat = rgb.reshape(-1, 3)
    out = np.empty_like(flat)
    for i, (r, g, b) in enumerate(flat):
        h, l, s = colorsys.rgb_to_hls(r, g, b)
        h = (h + hue / 360.0) % 1.0
        s = min(1.0, max(0.0, s * sat / 100.0))
        l = min(1.0, max(0.0, l * light / 100.0))
        o = colorsys.hls_to_rgb(h, l, s)
        if tint:
            tc = colorsys.hls_to_rgb(tint[0], l, tint[1])
            o = tuple(a + (b2 - a) * tint[2] for a, b2 in zip(o, tc))
        out[i] = o
    return out.reshape(rgb.shape)


def _hex5(c, top=31):
    """'#rrggbb' -> (r, g, b) in the bank's steps (0..31, or 0..63 for a 6-bit bank)."""
    c = c.lstrip("#")
    if not re.fullmatch(r"[0-9a-fA-F]{6}", c):
        raise CustomEnemyError("bad colour %r" % c)
    return tuple((int(c[i:i + 2], 16) * top + 127) // 255 for i in (0, 2, 4))   # (rounded both ways: they undo each other)


def bank_top(data):
    """The largest channel value of a palette bank: its header byte 0x1F says the depth (2: 5 bits, 31; 1: 6 bits, 63,
    as Legend of Fuma's fire pillar; 0: 8 bits, 255). Without one, the largest value it uses decides."""
    if len(data) > 0x1F and data[0x1F] in (0, 1, 2):
        return {2: 31, 1: 63, 0: 255}[data[0x1F]]
    n = (len(data) - 0x20) // 4
    raw = np.frombuffer(bytes(data[0x20:0x20 + 4 * n]), np.uint8).reshape(n, 4)[:, :3]
    return 63 if raw.size and int(raw.max()) > 31 else 31


def mirror_rows(colors, rows):
    """{"row:index": colour} with a colour set on one of the two `rows` copied to the other (one the player set on both
    rows is kept as set)."""
    out = dict(colors or {})
    a, b = rows
    for key, c in list((colors or {}).items()):
        try:
            row, idx = (int(x) for x in str(key).split(":"))
        except ValueError:
            continue
        if row in rows:
            out.setdefault("%d:%d" % (b if row == a else a, idx), c)
    return out


def swap_rows(swap, mirror=None):
    """[(row, from row)] of an art's palette-row swaps ({"row": from row}), with a swap of one of the `mirror` rows
    made on the other as well (one set on both is kept as set)."""
    out = {}
    for k, v in sorted((swap or {}).items()):
        try:
            out[int(k)] = int(v)
        except (TypeError, ValueError):
            continue
    if mirror:
        a, b = mirror
        for row, src in list(out.items()):
            if row in mirror:
                out.setdefault(b if row == a else a, src)
    return sorted(out.items())


def recolor_col(data, art, overrides=True, mirror=None):
    """A palette bank (c_*.col bytes: 0x20 header, then B, G, R, 0 in 5 bits per colour, 16 per palette) with the
    art's palette-row swaps ({"row": from row}: colours 1-15 of that row drawn with the other row's), colour shift and
    tint, and single-colour overrides ({"row:index": "#rrggbb"}) applied, in that order. The swaps and overrides
    belong to the folder's main palette file (main_col), the one the editor shows: overrides=False for any other.
    `mirror`: a pair of rows the sprite alternates between (BASE_GAME_PAL_MIRROR): an override or swap on one is
    applied to the other as well."""
    if not art:
        return data
    if mirror and overrides and art.get("colors"):
        art = dict(art, colors=mirror_rows(art["colors"], mirror))
    d = bytearray(data)
    n = (len(d) - 0x20) // 4
    if overrides and art.get("swap"):
        src = bytes(d)
        for row, frm in swap_rows(art["swap"], mirror):
            for idx in range(1, 16):
                i, j = row * 16 + idx, frm * 16 + idx
                if i < n and j < n:
                    d[0x20 + 4 * i:0x20 + 4 * i + 3] = src[0x20 + 4 * j:0x20 + 4 * j + 3]
    top = bank_top(d)
    raw = np.frombuffer(bytes(d[0x20:0x20 + 4 * n]), np.uint8).reshape(n, 4).astype(np.float64)
    rgb = raw[:, [2, 1, 0]] / top
    new = np.clip(np.floor(_hls_shift(rgb, art) * top + 0.5), 0, top).astype(np.uint8)   # (halves up, as the editor)
    for i in range(n):
        o = 0x20 + 4 * i
        d[o], d[o + 1], d[o + 2] = int(new[i, 2]), int(new[i, 1]), int(new[i, 0])
    for key, c in (art.get("colors") or {}).items() if overrides else ():
        row, idx = (int(x) for x in str(key).split(":"))
        i = row * 16 + idx
        if 0 <= i < n and 0 < idx < 16:
            r, g, b = _hex5(c, top)
            o = 0x20 + 4 * i
            d[o], d[o + 1], d[o + 2] = b, g, r
    return bytes(d)


def recolor_rgba(img, art):
    """An RGBA picture (the bestiary portrait) with the art's colour shift (single-colour overrides do not apply)."""
    if not art:
        return img
    out = img.copy()
    rgb = out[..., :3].astype(np.float64) / 255.0
    # (the portrait has few distinct colours compared with its pixels: shift each once)
    flat = rgb.reshape(-1, 3)
    uniq, inv = np.unique(np.round(flat, 4), axis=0, return_inverse=True)
    shifted = _hls_shift(uniq, art)
    out[..., :3] = np.clip(np.rint(shifted[inv.reshape(-1)].reshape(rgb.shape) * 255), 0, 255).astype(np.uint8)
    return out


def main_col(folder):
    """The palette file the folder's sprite is drawn with (as hodlib.sprites.Sprite picks it), else the first."""
    from .sprites import Sprite
    for f in sorted(os.listdir(folder)) if os.path.isdir(folder) else []:
        if f.lower().endswith(".opd"):
            try:
                cp = Sprite(os.path.join(folder, f)).col_path
            except (OSError, ValueError, struct.error, IndexError):
                continue
            if cp:
                return os.path.basename(cp)
    cols = own_cols(folder)
    return cols[0] if cols else None


def own_cols(folder):
    """The palette banks in a sprite folder."""
    try:
        return sorted(f for f in os.listdir(folder) if f.lower().endswith(".col"))
    except OSError:
        return []


# ------------------------------------------------------------------------------------------------ the recipe
def _clean_text(s, n=64):
    s = re.sub(r"[\x00-\x09\x0b-\x1f]", "", str(s or "")).strip()
    return s[:n]


def check_project(project):
    """Validate the level's custom enemies -> ([enemy], {art folder: art}). Raises CustomEnemyError (also for values
    of the wrong type, as a crafted level or chapter package could carry)."""
    try:
        return _check_project(project)
    except CustomEnemyError:
        raise
    except (TypeError, ValueError, AttributeError, KeyError, OverflowError) as e:
        raise CustomEnemyError("damaged custom enemy data (%s)" % e)


PICTURE_RE = re.compile(r"^(?!(?:CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9]) *(?:\.|\Z))[A-Za-z0-9_\- .]{1,64}\.(png|jpg|jpeg)\Z",
                        re.I)   # (as share packs' ASSET_RE, Windows' reserved device names refused)


def _item_ok(key, v):
    """An item reference the game can look up: 0 (none) or type << 16 | index with a known type (hodlib/items.py);
    souls are type 6."""
    if not v:
        return True
    from .items import TYPES
    return (v >> 16) == 6 if key == "soul" else (v >> 16) in TYPES


def _check_project(project):
    enemies = project.get("custom_enemies") or []
    if not isinstance(enemies, list):
        raise CustomEnemyError("custom enemies must be a list")
    if len(enemies) > MAX_ENEMIES:   # (the target is asked only past the stock count)
        cap = max_enemies()
        if len(enemies) > cap:
            raise CustomEnemyError("a level can have at most %d custom enemies%s (it has %d)" % (
                cap, "" if cap > MAX_ENEMIES else " (more on an OpenHoD build)", len(enemies)))
    seen, per_base, out = set(), {}, []

    def count(base, title):   # (a game without any_names(): asked only past the limit)
        per_base[base] = per_base.get(base, 0) + 1
        if per_base[base] == MAX_PER_BASE + 1 and not any_names():
            raise CustomEnemyError("at most %d custom enemies made from %s per level (the newest OpenHoD has no such limit)"
                                   % (MAX_PER_BASE, title))
    for e in enemies:
        if not isinstance(e, dict) or not re.fullmatch(r"[A-Za-z0-9]{1,12}", str(e.get("id", ""))):
            raise CustomEnemyError("a custom enemy has no id")
        if e["id"].lower() in seen:
            raise CustomEnemyError("two custom enemies share the id %s" % e["id"])
        seen.add(e["id"].lower())
        base = e.get("base")
        own_kind = base == OWN_BASE   # (made from scratch, no base: hodlib/scratch/ownkind.py)
        mod = mod_base_parts(base)   # (an enemy a built-in game mod brings: "mod:<mod id>/<module name>")
        if not isinstance(base, str) or (base not in BASES and base not in BASE_GAME and not own_kind and not mod):
            raise CustomEnemyError("%s: %s cannot be used as a base" % (e.get("name") or e["id"], base))
        c = {"id": e["id"], "base": base, "name": _clean_text(e.get("name"), 40) or (mod[1] if mod else base),
             "desc": _clean_text(e.get("desc"), 120), "bestiary": bool(e.get("bestiary", True))}
        if e.get("sounds") not in (None, []):   # its own sounds (hodlib/enemysounds.py): `sound "NAME"` in its AI
            if mod or not (own_kind or base in BASE_GAME or e.get("clone")) or base in BASE_GAME_BOSSES:
                raise CustomEnemyError("%s: only enemies with a module of their own, made from scratch or made from "
                                       "base-game enemies (not bosses) can have sounds of their own" % c["name"])
            from . import enemysounds
            try:
                snd = enemysounds.clean_sounds(c["name"], e["sounds"], rom=own_kind)   # (own: from its ROM too)
            except enemysounds.SoundError as ex:
                raise CustomEnemyError(str(ex))
            if snd:
                c["sounds"] = snd
        if mod:   # (everything but its name, stats and picture is the mod's: no module, AI, colours or gravity here)
            for key, what in (("clone", "a module"), ("own", "parts made from scratch"), ("ai", "an AI"),
                              ("art", "colours"), ("gravity", "a gravity")):
                if e.get(key) not in (None, {}, ""):
                    raise CustomEnemyError("%s: an enemy from the game mod %s can't have %s of its own"
                                           % (c["name"], mod[0], what))
            count(base, mod[1])
        elif own_kind:   # (its own code, art and records; no AI, colours or gravity settings of a base)
            ownkind = _ownkind()
            c["own"] = ownkind.clean(c["name"], e.get("own"), [x["name"] for x in c.get("sounds") or ()])
            if e.get("ai"):   # (M3: its AI, compiled into its own XEX when it is built; checked: no projectiles)
                try:
                    ai = ownkind.check_ai(c["name"], e["ai"], ownkind.own_shots(c["own"].get("shots"), c["own"]),
                                          [x["name"] for x in c.get("sounds") or ()])
                except CustomEnemyError:
                    if not c["own"].get("def"):
                        raise
                    ai = None   # (its script says what it does: hodlib/scriptenemies.py; only a build needs this one)
                if ai:
                    c["ai"] = ai
        elif base in BASE_GAME:   # (no module; an AI and colours of its own through the HoD proxy; its name is unique per slot)
            if e.get("clone"):
                raise CustomEnemyError("%s: an enemy made from a base-game enemy cannot have a module of its own" % c["name"])
            if base in BASE_GAME_BOSSES and isinstance(e.get("ai"), dict) and e["ai"].get("mode", "original") != "original":
                raise CustomEnemyError("%s: a copy of %s can't have an AI of its own (data only)" % (c["name"], base))
            if isinstance(e.get("boss"), bool) and e["boss"] != (base in BASE_GAME_BOSSES):   # (unlike its base: the
                c["boss"] = e["boss"]   # proxy's "poke" line; true is kept for any class, but the poke is written only
                #                         for a class on the boss-byte list, hodlib/bossbyte.py, enemyproxy)
            if base == "fafni" and e.get("floor_break") is False:   # (its fall done from the start: no tower needed)
                c["floor_break"] = False
            if e.get("ai"):
                _check_ai(c, e, basegame_modes(base))
            g = clean_gravity(c["name"], e.get("gravity"))
            if g is not None and base in BASE_GAME_NO_COLLISION:
                raise CustomEnemyError("%s: %s has no collision of its own, so the game's gravity never acts on it: "
                                       "gravity can't be set" % (c["name"], base))
            if g is not None and base in BASE_GAME_BOSSES:
                raise CustomEnemyError("%s: a copy of %s can't have a gravity of its own (data only)" % (c["name"], base))
            if g is not None:
                c["gravity"] = g
            if e.get("art"):
                if not isinstance(e["art"], dict):
                    raise CustomEnemyError("%s: its colours must be an object" % c["name"])
                own = clean_art(c["name"], e["art"], base=base)
                if own and base not in BASE_GAME_SPRITES:
                    raise CustomEnemyError("%s: colours of its own are not available for %s yet" % (c["name"], base))
                if own:
                    c["art"] = own
        elif e.get("clone"):   # an enemy module of its own (hodlib/enemyclone.py): no case-flipped name, own colours
            from .enemyclone import is_slot
            cl = e["clone"]
            if not isinstance(cl, dict):
                raise CustomEnemyError("%s: damaged clone data" % c["name"])
            name = str(cl.get("name", ""))
            ib = cl.get("image_base")
            ib = int(ib, 16) if isinstance(ib, str) and re.fullmatch(r"0x[0-9A-Fa-f]{1,8}", ib) else ib
            if not clone_letters_ok(name) or len(name) > clone_name_limit(base):
                raise CustomEnemyError("%s: bad game name %r for a clone of %s" % (c["name"], name[:20], base))
            if name.lower() in fixed_module_names():   # (the built-in mods' enemy modules: their names are taken; the
                # names of a kit without slots give way instead: local_name, cotmkit.pick_all)
                raise CustomEnemyError("%s: the game name %s is a game mod's enemy's: pick another" % (c["name"], name))
            if ib is not None and not is_slot(ib):   # (none: made for OpenHoD, clone_base)
                raise CustomEnemyError("%s: bad guest address for its module" % c["name"])
            c["clone"] = {"name": name} if ib is None else {"name": name, "image_base": ib}
            if isinstance(cl.get("boss"), bool) and cl["boss"] != (base in BOSSES):   # (boss or not, unlike its base:
                c["clone"]["boss"] = cl["boss"]                                     # enemyclone.clone_fixes)
            if e.get("ai"):   # its AI (hodlib/enemyai.py): must compile before the level can be built
                _check_ai(c, e)
            g = clean_gravity(c["name"], e.get("gravity"))
            if g is not None:
                c["gravity"] = g
            if e.get("art"):
                if not isinstance(e["art"], dict):
                    raise CustomEnemyError("%s: its colours must be an object" % c["name"])
                own = clean_art(c["name"], e["art"], base=base)
                if own:
                    c["art"] = own
        else:
            if isinstance(e.get("ai"), dict) and e["ai"].get("mode", "original") != "original":
                raise CustomEnemyError("%s: an AI needs a module of its own (a clone of %s); a plain copy runs the "
                                       "official module" % (c["name"], base))
            if clean_gravity(c["name"], e.get("gravity")) is not None:
                raise CustomEnemyError("%s: only enemies with a module of their own or made from base-game enemies can "
                                       "have a gravity of their own" % c["name"])
            count(base, base)
        if isinstance(e.get("library"), dict) and re.fullmatch(r"[a-z0-9]{1,16}", str(e["library"].get("id", ""))):
            c["library"] = {"id": str(e["library"]["id"]), "version": int(e["library"].get("version") or 0)}
            from . import identity
            if identity.is_uuid(e["library"].get("uuid")):   # (what it is on every PC: local_name)
                c["library"]["uuid"] = identity.parse(e["library"]["uuid"])
        if e.get("same_as") is not None:   # (the same enemy as another level's: identity.same_as)
            from . import identity
            same = identity.same_as(e)
            if not same:
                raise CustomEnemyError("%s: the enemy of another level it is the same as can't be read: choose it again" % c["name"])
            for o in enemies:   # (one level can't hold one enemy twice: the game would take the first only)
                if o is e or not isinstance(o, dict) or not isinstance(o.get("id"), str):
                    continue
                if same == (identity.level_enemy_uuid(project["uuid"], o) if identity.is_uuid(project.get("uuid")) else identity.same_as(o)):
                    raise CustomEnemyError("%s and %s of this level would be one enemy to the game: choose another \"Counts as\" for "
                                           "one of them" % (c["name"], _clean_text(o.get("name"), 40) or o["id"]))
            c["same_as"] = {"uuid": same, "name": _clean_text(e["same_as"].get("name"), 80) if isinstance(e["same_as"], dict) else ""}
        if e.get("can_grab") is not None:   # (OpenHoD's enemy grab, hodlib/enemygrab.py: "yes" | "no"; absent = the default)
            from . import enemygrab
            if enemygrab.clean_choice(c["name"], e["can_grab"]):
                c["can_grab"] = e["can_grab"]
        for k, (lo, hi) in LIMITS.items():
            if e.get(k) is not None:
                try:
                    v = int(e[k])
                except (TypeError, ValueError):
                    raise CustomEnemyError("%s: %s must be a number" % (c["name"], k))
                if not lo <= v <= hi:
                    raise CustomEnemyError("%s: %s must be %d-%d" % (c["name"], k, lo, hi))
                if k in ("common", "rare", "soul") and not _item_ok(k, v):
                    raise CustomEnemyError("%s: %s is not an item the game has (0x%x)" % (c["name"], k, v))
                c[k] = v
        if e.get("resist") is not None:
            r = e["resist"]
            if not (isinstance(r, list) and len(r) == RESIST[1] and all(isinstance(x, (int, float)) and -100 <= x <= 100 for x in r)):
                raise CustomEnemyError("%s: resistances must be %d numbers from -100 to 100 (as the game's own)" % (c["name"], RESIST[1]))
            c["resist"] = [int(x) for x in r]
        if e.get("portrait"):
            pic = str(e["portrait"])
            if not PICTURE_RE.match(pic):
                raise CustomEnemyError("%s: bad bestiary picture name %r" % (c["name"], pic[:64]))
            c["portrait"] = pic
        out.append(c)
    art = {}
    arts = project.get("enemy_art") or {}
    if not isinstance(arts, dict):
        raise CustomEnemyError("custom enemy colours must be an object")
    for folder, a in arts.items():
        if not isinstance(a, dict) or not re.fullmatch(r"DLL_[A-Za-z0-9_]{1,24}", str(folder)):
            continue
        clean = clean_art(folder, a)
        if clean.get("scale"):   # (a DLC variant's art: it runs the official module and draws its sprites)
            raise CustomEnemyError("size of %s: a variant of a DLC enemy draws with the official DLC's sprites, so its "
                                   "size can't change: make it as an own module (clone)" % folder)
        if clean:
            art[folder] = clean
    clones = [c for c in out if c.get("clone")]
    for k in ("name", "image_base"):
        vals = [str(c["clone"][k]).lower() for c in clones if k in c["clone"]]
        if len(set(vals)) != len(vals):
            raise CustomEnemyError("two cloned enemies share their %s" % ("game name" if k == "name" else "guest address"))
    mods = [c["clone"] for c in clones] + [c["own"] for c in out if c.get("own")]   # (enemies made from scratch too)
    for k in ("name", "image_base"):
        vals = [str(m[k]).lower() for m in mods if k in m]
        if len(set(vals)) != len(vals):
            raise CustomEnemyError("two enemies with modules of their own share their %s" % ("game name" if k == "name" else "guest address"))
    from .survivalarena import PLACEMENT_MODES
    for diff in PLACEMENT_MODES:   # (each mode's placements, when the project carries them: the editor's level; one
        # mode's set file is loaded at a time, and only placed custom enemies are built; finalize checks the set files)
        d = project.get(diff)
        names = [e["name"] for e in ((d.get("enemies") or []) + (d.get("spawners") or []) if isinstance(d, dict) else [])
                 if isinstance(e, dict) and isinstance(e.get("name"), str)]
        used = {n[1:].lower() for n in names if n.startswith("@")}
        _stock_beside_variant([c for c in out if c["id"].lower() in used],
                              [n for n in names if not n.startswith(("@", "~CE"))], "this level's %s mode" % diff)
    return out, art


# A stock DLC enemy beside a plain copy of it (B-em-dlc-stock-beside-variant, GTC 12 2026-12-13): the copy's module is
# a byte copy of the official one at the same fixed guest address, loaded from the level's package (another drive),
# so HarmonyRecomp v0.6.0's runtime does not reuse the loaded module: it decompresses the copy over the live one (resetting
# its globals) before refusing the duplicate, and the stock enemy crashes the game. A clone (its own module at its own
# address) has no such clash. A HoD proxy with the feature dlc-module-reuse (hodproxy/dlcreuse.h, docs/research/
# proxy_notes/DLC_MODULE_REUSE_DESIGN.md) points the second drive's load at the loaded module, so the level is allowed
# when the tools' proxy (the one they install, enemyproxy.PROXY) has it; refused otherwise.
REUSE_MARK = b"dlc-module-reuse\0"   # (the feature's id as linked: features.h's kSpecs rows)


def proxy_reuses_dlc_modules(proxy=None):
    """Whether the HoD proxy the tools install (or `proxy`) has dlc-module-reuse: the feature hub and the id."""
    if proxy is None:
        from . import enemyproxy
        proxy = enemyproxy.PROXY
    try:
        with open(proxy, "rb") as f:
            b = f.read()
    except OSError:
        return False
    return REUSE_MARK in b and b"HOD_FEATURES" in b


FORK_REUSE_FEATURE = "dlc-module-reuse"   # (openhod.json "features": the fork's SDK LoadUserModule shares the module)


def target_is_openhod():
    """Whether the game the tools are set to (toolcaps.tool_exe) is an OpenHoD build: no HoD proxy runs there, so the
    guard asks the build itself (fork_reuses_dlc_modules)."""
    from . import toolcaps
    return toolcaps.is_openhod()


def fork_reuses_dlc_modules():
    """Whether the OpenHoD build the tools are set to lists FORK_REUSE_FEATURE in its stamp (T-recomp-fork-dlc-module-
    reuse: its SDK hands a second drive's load of an official module the loaded module). Older builds do not."""
    try:
        from . import enemyproxy, gamepaths, toolcaps
        exe = toolcaps.tool_exe()
        return bool(exe) and bool(enemyproxy.fork_has_feature(gamepaths.game_exe(exe) or exe, FORK_REUSE_FEATURE))
    except Exception:   # (no exe or no stamp: an older build, refused)
        return False


FORK_VARIANT_NAMES_FEATURE = "dlc-variant-names"   # (openhod.json "features": it reads the "dlcopd" lines, dlc_sprite_set)
DLC_NO_OWN_SPRITES = {"DLL_PsBeel"}   # (dlc_sprite_set: None, the module names no main .opd; test_quick_variants reads them all)


def variant_names():
    """Whether the game the tools are set to draws a recoloured DLC variant from sprite files of its own names (an
    OpenHoD build whose stamp lists FORK_VARIANT_NAMES_FEATURE), whatever loaded the official files first."""
    from . import toolcaps
    return toolcaps.has_feature(FORK_VARIANT_NAMES_FEATURE)


def variant_colours_refused(base, names=None):
    """Why a variant (no module of its own) of the DLC enemy `base` can't have colours in the game the tools are set to, or
    None (B-em-dlc-variant-colours, T-em-quick-variant-dlc-colours). `names`: variant_names(), when known."""
    if base in DLC_NO_OWN_SPRITES:
        return "its module names no sprite file that could be its own, so it draws with the official DLC's sprites"
    if not (variant_names() if names is None else names):
        return "it draws with the official DLC's sprites in this game (OpenHoD gives it its own)"
    return None


def plain_copy_bases(enemies):
    """{lower-cased base DLL name: base} of the checked custom enemies that run the official module (plain copies)."""
    return {e["base"].lower(): e["base"] for e in enemies
            if isinstance(e.get("base"), str) and e["base"] in BASES and not e.get("clone")}


def _stock_beside_variant(enemies, names, where="this level"):
    """Raise CustomEnemyError when one of `names` (placed official enemy names) is the base of a plain copy, unless the
    tools' HoD proxy reuses the module (proxy_reuses_dlc_modules) and the target game is not OpenHoD, or the target is an
    OpenHoD build that shares the module itself (fork_reuses_dlc_modules)."""
    plain = plain_copy_bases(enemies)
    if not plain or not any(str(n).lower() in plain for n in names):
        return
    fork = target_is_openhod()
    if fork_reuses_dlc_modules() if fork else proxy_reuses_dlc_modules():
        return
    for n in names:
        base = plain.get(str(n).lower())
        if base:
            who = next(e["name"] for e in enemies if e.get("base") == base and not e.get("clone"))
            raise CustomEnemyError(
                "%s places the official %s and %s, a plain copy of it: the game would load the same enemy module "
                "twice and crash%s. Make %s a clone (its own module), or take the official %s out%s"
                % (where, base, who, " (this OpenHoD build does not share the module)" if fork else "", who, base,
                   ", or update OpenHoD (newer builds share the module)" if fork
                   else ", or update the tools (their HoD proxy shares the module)"))


def clean_gravity(label, v):
    """A custom enemy's own gravity checked (GRAVITY_MIN..GRAVITY_MAX, kept to 2 decimals) -> float, or None for "as
    its base" (absent, null or 1). Raises CustomEnemyError for anything else (text, NaN, out of range)."""
    if v is None:
        return None
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        raise CustomEnemyError("%s: gravity must be a number" % label)
    g = round(float(v), 2)
    if not (math.isfinite(g) and GRAVITY_MIN <= g <= GRAVITY_MAX):
        raise CustomEnemyError("%s: gravity must be %g-%g (1 = as its base)" % (label, GRAVITY_MIN, GRAVITY_MAX))
    return None if g == 1.0 else g


def effective_gravity(base, gravity=None, mode=None):
    """The gravity scale the game applies to a custom enemy (+232): the base class's own (BASE_GAME_GRAVITY: pros 0.5,
    cyupa 0.7; 1 for the rest and every DLC stand-in) times its own gravity (None: 1). What the AI preview and its
    checks use, so `jump H` rises H px as in the game. mode: the AI's mode; with "replace" a class whose own value is
    set by its own think (BASE_GAME_GRAVITY_IN_THINK) keeps the base constructor's 1.0."""
    try:
        g = clean_gravity(base, gravity)
    except CustomEnemyError:
        g = None
    own = 1.0 if mode == "replace" and base in BASE_GAME_GRAVITY_IN_THINK else BASE_GAME_GRAVITY.get(base, 1.0)
    return own * (g if g is not None else 1.0)


def _check_ai(c, e, modes=None):
    """A custom enemy's AI (hodlib/enemyai.py) checked into c["ai"] (and c["ai_note"]): it must compile before the
    level can be built; modes: the modes its base allows (a base-game class: basegame_modes)."""
    from . import enemyai, enemysounds
    names = enemysounds.names(c.get("sounds"))   # (its own sounds, checked before: `sound "NAME"`)
    try:
        ai = enemyai.check(e["ai"], e.get("base"), names)[0]
    except enemyai.ScriptError as ex:
        stripped, dropped = enemyai.strip_spawn(e["ai"])   # (an AI from before spawn was refused)
        try:
            if not dropped:
                raise ex
            ai = enemyai.check(stripped, e.get("base"), names)[0]
        except enemyai.ScriptError as ex2:
            raise CustomEnemyError("%s: its AI has a problem (%s): fix it in the Enemy Maker" % (c["name"], ex2))
        c["ai_note"] = "%s: %s" % (c["name"], enemyai.SPAWN_NOTE)
    if modes is not None and ai.get("mode") not in modes:
        raise CustomEnemyError("%s: \"only my AI\" is not available for %s yet (pick \"its base's AI plus mine\")"
                               % (c["name"], e.get("base")))
    if ai.get("mode") != "original":
        c["ai"] = ai


PAGE_RE = re.compile(r"^[A-Za-z0-9_]{1,40}\.csr\Z", re.I)

# A size of its own (art.scale, T-em-variant-scale; docs/research/ENEMY_AI.md 4.10.1): finalize rewrites the enemy's own
# main sprite set at that size (hodlib/spritescale: boxes, parts and pages about the pivot). What its base's code holds
# as constants stays at the base's size, so a base whose body box does not come from its opd is refused: Slogra's
# constant rectangle, Dracula's feet point, and the 688 bases whose box code is not read yet (risk R2: only the zombie,
# the Panther, the Higuruma and the Kyokotsu are seen to send their hitbox 0). Base-game classes: none audited yet.
SCALES = (0.5, 0.75, 1.25, 1.5, 2.0, 2.5, 3.0)   # (spritescale.SCALES; 1.0 = no rewrite)
_NOT_READ = "its body box code is not read yet, so its box might stay at its base's size"
SCALE_REFUSED = {
    "DLL_PSberrigan": "Slogra's body box is a constant in his code, so it would stay at his base's size",
    "DLL_FcDracula": "Dracula's feet point is a constant in his code, so it would stay at his base's size",
    "DLL_FCaxe": _NOT_READ, "DLL_FCbonep": _NOT_READ, "DLL_FCfishman": _NOT_READ, "DLL_FCfranc": _NOT_READ,
    "DLL_FClance": _NOT_READ, "DLL_FCmummy": _NOT_READ, "DLL_FCnomi": _NOT_READ, "DLL_FCskl": _NOT_READ,
    "DLL_FuFugubara": _NOT_READ, "DLL_FuHbsr": _NOT_READ, "DLL_FuHisyouka": _NOT_READ, "DLL_FuSimon": _NOT_READ,
    "DLL_PSkillerf": "its sprite files have names too short to get names of their own, so a size would clash with the stock Killer Fish",
}


def scale_refused(base):
    """Why an enemy of `base` can't have a size of its own, or None (SCALE_REFUSED; base-game classes until each is
    audited; their BASE_GAME_SPRITES_PARTIAL reason first)."""
    if base in SCALE_REFUSED:
        return SCALE_REFUSED[base]
    if base in BASE_GAME_SPRITES_PARTIAL:
        return BASE_GAME_SPRITES_PARTIAL[base] + ", so it can't be scaled"
    if base in BASE_GAME:
        return "base-game enemies can't have a size of their own yet (their body box code is not audited)"
    if base == OWN_BASE or is_mod_base(str(base or "")):
        return "only clones of DLC enemies can have a size of their own"
    return None


def clean_art(label, a, base=None):
    """A colour set ({hue, sat, light, tint, tint_amount, swap, colors, pages, scale}) checked; raises CustomEnemyError.
    `pages`: repainted sprite pages, {csr file name: picture name (projects/assets, or data/enemy/custom/pages in a built
    package)}. `scale`: its size (SCALES; 1.0 is dropped); refused for a `base` that can't be scaled (scale_refused)."""
    clean = {}
    if a.get("scale") is not None:
        v = a["scale"]
        if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) or (v != 1 and float(v) not in SCALES):
            raise CustomEnemyError("size of %s: %r is not one of %s" % (label, str(v)[:12], ", ".join(
                "%d %%" % round(x * 100) for x in (0.5, 0.75, 1.0) + SCALES[2:])))
        if v != 1:
            why = scale_refused(base) if base is not None else None
            if why:
                raise CustomEnemyError("size of %s: %s" % (label, why))
            clean["scale"] = float(v)
    for k, (lo, hi) in (("hue", (-360, 360)), ("sat", (0, 300)), ("light", (0, 300))):
        if a.get(k) is not None:
            v = float(a[k])
            if not lo <= v <= hi:
                raise CustomEnemyError("colours of %s: %s must be %d-%d" % (label, k, lo, hi))
            clean[k] = v
    if a.get("tint"):   # (quick variants: every colour moved toward this one, tint_amount percent; _hls_shift)
        _hex5(str(a["tint"]))
        clean["tint"] = "#" + str(a["tint"]).lstrip("#").lower()
        if a.get("tint_amount") is not None:
            v = float(a["tint_amount"])
            if not (math.isfinite(v) and 0 <= v <= 100):
                raise CustomEnemyError("colours of %s: tint_amount must be 0-100" % label)
            clean["tint_amount"] = v
    swap = a.get("swap") or {}   # (palette-row swaps: {"row": from row}, rows of its main palette; recolor_col)
    if not isinstance(swap, dict):
        raise CustomEnemyError("colours of %s: palette swaps must be an object" % label)
    sw = {}
    for row, frm in swap.items():
        if not re.fullmatch(r"\d{1,3}", str(row)) or isinstance(frm, bool) or not isinstance(frm, int) \
                or not 0 <= frm < 256 or int(row) > 255:
            raise CustomEnemyError("colours of %s: bad palette swap %r" % (label, str(row)[:8]))
        if int(row) != frm:
            sw[str(int(row))] = frm
    if sw:
        clean["swap"] = sw
    cols = {}
    colors = a.get("colors") or {}
    if not isinstance(colors, dict):
        raise CustomEnemyError("colours of %s: single colours must be an object" % label)
    for key, c in colors.items():
        if re.fullmatch(r"\d{1,3}:\d{1,2}", str(key)):
            _hex5(str(c))
            cols[str(key)] = "#" + str(c).lstrip("#").lower()
    if cols:
        clean["colors"] = cols
    pages = a.get("pages") or {}
    if not isinstance(pages, dict):
        raise CustomEnemyError("art of %s: repainted pages must be an object" % label)
    pg = {}
    for csr, pic in pages.items():
        if not PAGE_RE.match(str(csr)) or not PICTURE_RE.match(str(pic)) or not str(pic).lower().endswith(".png"):
            raise CustomEnemyError("art of %s: bad repainted page %r" % (label, str(csr)[:40]))
        pg[str(csr)] = str(pic)
    if pg:
        clean["pages"] = pg
    return clean


def scale_own_set(folder, main, scale):
    """An enemy's own main sprite set (already recoloured and renamed) rewritten at its size (hodlib/spritescale).
    Raises CustomEnemyError (finalize puts the enemy's name in front)."""
    from . import spritescale
    try:
        spritescale.scale_sprite_set(folder, main, scale)
    except spritescale.ScaleError as ex:
        raise CustomEnemyError("its size could not be applied (%s)" % ex)


NO_ADDRESS = "it was made for OpenHoD and has no guest address, so it can't be built for this game"


def clone_base(part):
    """The image base the module file of an enemy is stored at (an int): the address its "clone" or "own" part names,
    else relocmodule.BASE (made for OpenHoD, where a module gets its address each time it loads)."""
    from .relocmodule import BASE
    ib = part.get("image_base")
    if ib is None:
        return BASE
    return ib if isinstance(ib, int) else int(str(ib), 16)


def clone_image(base, game_name, image_base, src_dll, label=None, boss=None):
    """The XEX of a cloned enemy: the base's DLL (src_dll, from the player's DLC) moved to image_base, with its own
    name and its sprite folder renamed to game_name (hodlib/enemyclone.py), and its boss setting (True / False: the stage's
    boss or not, unlike its base; None: as its base; enemyclone.clone_fixes). Raises CustomEnemyError."""
    from . import enemyclone
    folder0 = BASES[base][1][0]
    renames = {base: game_name}
    if folder0 != base:
        renames[folder0] = game_name
    try:
        xex = open(src_dll, "rb").read()
        img = bytearray(enemyclone.unpack(src_dll))
        main = clone_main_opd(img, folder0)   # (its sprite set under names of its own: clone_sprite_name)
        if main and clone_sprite_name(main, game_name):
            renames["/" + main] = "/" + clone_sprite_name(main, game_name)
        enemyclone.clone_fixes(base, img, enemyclone.image_base(xex), boss)
        return enemyclone.clone(xex, bytes(img), image_base, dict(sorted(renames.items(), key=lambda kv: -len(kv[0]))),
                                new_pe_name=game_name + ".dll")[0]
    except (enemyclone.CloneError, OSError) as ex:
        raise CustomEnemyError("%s: its module image could not be made (%s)" % (label or game_name, ex))


CLONE_NAME_RE = re.compile(r"^DLL_[A-Za-z0-9]{5}\Z")


# A clone's own sprite names (C-em-quick-variants, 2026-12-12): its folder is its own (data/enemy/<clone name>), but
# the game keys every sprite file by its bare name (ENEMY_DLLS.md "Per-copy sprite sets"), so with the stock names a
# clone and its source (or two clones of one base) share whichever palette loaded first in the stage: a recoloured
# clone placed after its plain source drew plain. So the main .opd the DLL names, its palette and its pages get names
# of the same length made from the clone's name (lower-case, unique per clone and the same in every package; never a
# '_' second character, so never a stock "x_..." name nor a base-game copy's code + stock name), and the DLL's path
# string names the new .opd (clone_image). The guest data comes from the package's DLL, so built modules stay valid.
def clone_main_opd(img, folder):
    """The main .opd file name a DLC DLL's image loads from data/enemy/<folder>/, or None."""
    m = re.search(rb"data/enemy/" + re.escape(folder.encode("ascii")) + rb"/([A-Za-z0-9_]+\.opd)\0", bytes(img))
    return m.group(1).decode("ascii") if m else None


def clone_sprite_name(name, game_name):
    """A sprite file name (or a name inside the .opd) of a clone's own folder: its first character, the clone's five
    letters, then the rest from the seventh character on, lower-case (same length). None when the name's stem is
    shorter than six characters (the set then keeps the stock names)."""
    stem = name.rsplit(".", 1)[0] if "." in name else name
    code = game_name[4:].lower()
    if not CLONE_NAME_RE.match(game_name) or len(stem) < 6 or not name[:1].isalnum():
        return None
    out = (name[0] + code + name[6:]).lower()
    return out if len(out) == len(name) and "_arc" not in out else None


def rename_clone_sprites(folder, game_name, main):
    """A clone's own sprite folder (finalize) under its own names (clone_sprite_name): the .opd `main` the clone's DLL
    names in its stock name, and the files it names. A name inside the .opd too short to rename keeps its stock name.
    Returns the new .opd name, or None when `main` keeps its stock name (clone_image left the DLL's path alone)."""
    if not clone_sprite_name(main, game_name):
        return None
    return rename_sprite_set(folder, main, lambda n: clone_sprite_name(n, game_name) or n, game_name, need_palette=False)


# A recoloured DLC variant's own sprite names (B-em-dlc-variant-colours, 2026-12-13): a variant runs the official
# module under a case flip of its name and loads its sprites from its own package (the stand-in prefixes the package's
# mount), but under the stock file names; the game keys every sprite file by its bare name, so whatever loads that name
# first in a stage wins: an official soul shot (a player's equipped soul loads its enemy's sprites from the official
# package before any enemy spawns) or a stock copy placed in the same stage, and the level's colours never show. So the
# recoloured folder also holds its main set under names of the same length made from the package and slot
# (copy_sprite_name), and hodmods/baseclones.txt says which (enemyproxy "dlcopd" lines): the HoD proxy swaps the main
# .opd's name in the variant's own loads (hodproxy/dlcspr.h). The stock-named recoloured files stay, so without the
# proxy (or with one from before it) the variant draws as before.
def dlc_sprite_set(folder_dir, dll, folder, code, label, made):
    """In a DLC variant's recoloured sprite folder `folder_dir` (data/enemy/<folder>), a copy of the main set the
    official module `dll` loads from it under names of its own (copy_sprite_name with `code`). made: {stock main .opd
    (lower case): the result} of this package's sets so far (two bases sharing a folder and main set: one copy).
    Returns (stock main .opd, own main .opd), or None when the set keeps the stock names only (no main .opd in the
    DLL, a name too short to rename). Raises CustomEnemyError when the files can't be written."""
    import tempfile
    from . import enemyclone
    try:
        main = clone_main_opd(enemyclone.unpack(dll), folder)
    except (enemyclone.CloneError, OSError):
        return None
    if not main:
        return None
    if main.lower() in made:
        return made[main.lower()]
    made[main.lower()] = None
    tmp = tempfile.mkdtemp(prefix="dlcspr")   # (never inside the package: a crash leaves nothing there)
    try:
        work = os.path.join(tmp, "set")
        shutil.copytree(folder_dir, work)
        try:
            own = rename_sprite_set(work, main, lambda n: copy_sprite_name(n, code), label, need_palette=False)
        except (CustomEnemyError, UnicodeError):
            return None   # (a name too short or clashing: the stock names only, as before)
        have = {f.lower() for f in os.listdir(folder_dir)}
        new = [f for f in os.listdir(work) if f.lower() not in have]
        for f in new:
            shutil.move(os.path.join(work, f), os.path.join(folder_dir, f))
    except OSError as ex:
        raise CustomEnemyError("%s: its own sprite names could not be written (%s)" % (label, ex))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    made[main.lower()] = (main, own)
    return made[main.lower()]


OFFICIAL_SHORT = ("dll_fcaxe", "dll_fcbat", "dll_fcskl")   # (official enemy DLLs with 5-character names)


def clone_letters_ok(name):
    """A clone's name: DLL_ and 5 letters or digits, 3 of them letters (each package gets its own case flip of it,
    clone_game_name), and never an official DLL's name (the runtime would run the official module for it)."""
    return bool(CLONE_NAME_RE.match(name)) and sum(c.isalpha() for c in name[4:]) >= 3 and name.lower() not in OFFICIAL_SHORT


def letters_needed(pkg):
    """How many letters after DLL_ a clone's name needs for its case flip in package `pkg` (clone_game_name)."""
    return (_place(pkg) + 1).bit_length()


def clone_game_name(name, pkg):
    """The name a clone has in package `pkg`'s records and set files: its name with the case of its letters after
    DLL_ flipped by the bits of the package's place in SAFE_PACKAGES (1 and up), so the same clone can be in several
    installed levels (and in Play's copy) at once, each with its own record. The runtime lower-cases the DLL's path,
    so every flip runs the same module; the DLL's sprite path names the clone's own folder in that package. A name
    with n letters fits the first 2^n - 1 places (3 letters: packages 20, 19, 18, 17, 10, 9 and 21)."""
    if not can_hold(pkg):
        raise _unsafe(pkg)
    n = _place(pkg) + 1
    letters = [i for i, c in enumerate(name) if i >= 4 and c.isalpha()]
    if len(letters) < letters_needed(pkg):
        raise CustomEnemyError("%s has too few letters for package %d" % (name, pkg))
    out = list(name)
    for b, i in enumerate(letters):
        if n >> b & 1:
            out[i] = out[i].swapcase()
    return "".join(out)


def _flip_name(base):
    """The name whose letters tell which packages a base fits (packages_for): the base's, a mod enemy's module's; for a
    module whose name is each PC's own, one with as many letters as those have (cotmkit.name_candidates)."""
    parts = mod_base_parts(base)
    if not parts:
        return base
    any_address = (kit_mods().get(parts[0]) or {}).get("any_address")
    return "DLL_AAAAA" if any_address or not CLONE_NAME_RE.match(parts[1]) else parts[1]


def packages_for(enemies, flips=False):
    """The packages of SAFE_PACKAGES (in its order) where every one of a level's custom enemies (a project's or a
    recipe's list) gets its game name: all of them for a game that takes any name (any_names). Else, and always with
    `flips` (what a chapter says of itself, for any game), a case flip needs enough letters for the package's place, so
    a short name fits only the first places. Base-game copies fit every package."""
    if not flips and any_names():
        return list(SAFE_PACKAGES)
    out, flip = [], {}   # (flip: base -> _flip_name, which reads the game mods)
    for pkg in SAFE_PACKAGES:
        per_base = {}
        try:
            for e in enemies or []:
                if not isinstance(e, dict):
                    continue
                own, clone, base = e.get("own"), e.get("clone"), str(e.get("base"))
                if isinstance(own, dict):
                    clone_game_name(str(own.get("name")), pkg)
                elif isinstance(clone, dict) and not is_mod_base(base):
                    clone_game_name(str(clone.get("name")), pkg)
                elif base not in BASE_GAME:
                    j = per_base.get(base, 0)
                    per_base[base] = j + 1
                    if base not in flip:
                        flip[base] = _flip_name(base)
                    variant_name(flip[base], pkg, j)
        except CustomEnemyError:
            continue
        out.append(pkg)
    return out


def clone_name_limit(base):
    """The longest game name a clone of `base` can have: its name and its sprite folder are renamed in place inside
    the DLL (hodlib/enemyclone.py), so the new name may not be longer than either."""
    return min(len(base), len(BASES[base][1][0]))


def direct_ids(project):
    """Ids of the custom enemies placed (or spawned) in either difficulty (or the Survival layer), or that a `--@spawn` line of
    the level script names. These may let others go; one that was let go lets nobody go."""
    from .survivalarena import PLACEMENT_MODES
    ids = set()
    for mode in PLACEMENT_MODES:
        q = project.get(mode) or {}
        for e in list(q.get("enemies") or []) + list(q.get("spawners") or []):
            n = str(e.get("name", ""))
            if n.startswith("@"):
                ids.add(n[1:])
    return ids | script_spawned_ids(project)


def placed_ids(project):
    """Ids of the custom enemies that reach the game: direct_ids, and those that one of them lets go."""
    from . import scriptenemies
    ids = direct_ids(project)
    ces = [e for e in project.get("custom_enemies") or [] if isinstance(e, dict)]
    go = {u for e in ces if isinstance(e.get("id"), str) and e["id"] in ids for _, u in scriptenemies.let_go_of(e)}   # (one step only: what was let go lets nobody go)
    return ids | {e["id"] for e in ces if go and isinstance(e.get("id"), str) and scriptenemies._uuid_of(e) in go}


def script_spawned_ids(project):
    """Ids of the level's custom enemies its level script spawns: the ones a `--@spawn <UUID>` line names, by the uuid the
    enemy has or its level gives it (forkids.derive tells the game the same). Not by a record name: the install picks that."""
    from . import identity, levelscript
    try:
        kinds = levelscript.spawn_kinds(levelscript.project_script(project))[0]
    except levelscript.LevelScriptError:   # (the build says it)
        return set()
    named = {identity.parse(k) for k in kinds if identity.is_uuid(k)}
    ids = set()
    for c in (project.get("custom_enemies") or []) if named else []:
        if not isinstance(c, dict) or not isinstance(c.get("id"), str):
            continue
        if identity.same_as(c):
            u = identity.same_as(c)
        elif identity.is_uuid(c.get("uuid")):
            u = identity.parse(c["uuid"])
        elif identity.is_uuid(project.get("uuid")):
            u = identity._v5(project["uuid"], ["enemy", c["id"]], "custom enemy")
        else:
            continue
        if u in named:
            ids.add(c["id"])
    return ids


def placeholders(project):
    """(project copy whose placed custom enemies use placeholder names, recipe) for build_package."""
    used = placed_ids(project)
    if not used:   # (custom enemies that are not placed never reach the game: nothing to check or build)
        return project, None
    enemies, art = check_project(project)
    enemies = [e for e in enemies if e["id"] in used]   # (only placed ones get records, files and bestiary entries)
    enemies = slot_order(enemies, art)   # (record order: past 10 (OpenHoD), the ones that need a stock place first)
    k_of = {e["id"]: k for k, e in enumerate(enemies)}
    p = dict(project)
    from .survivalarena import PLACEMENT_MODES
    for mode in PLACEMENT_MODES:   # (the Survival layer's too: its set files are the package's as well)
        if not project.get(mode):
            continue
        q = dict(project[mode])
        for key in ("enemies", "spawners"):
            lst = []
            for e in q.get(key) or []:
                n = str(e.get("name", ""))
                if n.startswith("@"):
                    if n[1:] not in k_of:
                        raise CustomEnemyError("a placed enemy uses the custom enemy %s, which the level does not have" % n[1:])
                    e = dict(e, name=PLACEHOLDER % k_of[n[1:]])
                lst.append(e)
            q[key] = lst
        p[mode] = q
    recipe = {"format": RECIPE_FORMAT_MOD if mod_ids(enemies) else 1, "enemies": enemies, "art": art}
    return p, (recipe if used else None)


PAGES_DIR = "data/enemy/custom/pages"      # repainted sprite pages in a built package
SOUNDS_DIR = "data/enemy/custom/sounds"    # custom enemies' own sounds (WAV) in a built package: their banks at install
MODULES_DIR = "hodmods"                    # a built package's enemy modules: hodmods/<profile>/ (hodlib/enemyproxy.py)


def module_store(root=None):
    """Where the editor keeps built enemy modules: projects/enemymods/<game name>/<profile>/."""
    from . import library
    return os.path.join(root or library.ROOT, "projects", "enemymods")


def module_layout_ok(json_path):
    """Whether a built module's description says it fits the clones written now (relocmodule.layout_ok)."""
    from .relocmodule import layout_ok
    try:
        with open(json_path, encoding="utf-8") as f:
            return layout_ok(safejson.load(f))
    except (OSError, ValueError, RecursionError):
        return False


def _module_from_here(json_path):
    """Whether a stored module was built on this PC: its description has enemymodule.build's mark, or it is OpenHoD's (no file
    ever carried one of those). Another game's without the mark may come out of a file that older tools imported."""
    try:
        with open(json_path, encoding="utf-8") as f:
            d = safejson.load(f)
        return d.get("built_here") is True or str(d.get("profile")).partition("-")[0] == "hodfork"
    except (OSError, ValueError, AttributeError, RecursionError):
        return False


def module_profiles(name, store=None, any_origin=False):
    """{profile: folder} of the modules of the clone `name` built on this PC. They never leave it: no shared file carries
    one, and none is taken from one (hodlib/levelmodules.py). any_origin: also those older tools took out of a file (their
    guest addresses are still in use)."""
    base = os.path.join(store or module_store(), name)
    out = {}
    for prof in sorted(os.listdir(base)) if os.path.isdir(base) else []:
        d = os.path.join(base, prof)
        if os.path.exists(os.path.join(d, "%s.%s.json" % (name, prof))) and os.path.exists(os.path.join(d, modulelib.module_file(name))) \
                and module_layout_ok(os.path.join(d, "%s.%s.json" % (name, prof))) \
                and (any_origin or _module_from_here(os.path.join(d, "%s.%s.json" % (name, prof)))):
            out[prof] = d
    return out


def pack_lacking_modules(path, prof, exe=None):
    """Names of the enemies in a .hodchapter that have code of their own (clones, enemies made from scratch) and no library
    for the game `prof` on this PC, or none for their projectiles: their stage would stop that game. [] for a file that
    can't be read (read_manifest says it). exe: the game, whose runtime the libraries must fit."""
    from . import levelmodules
    return [i["label"] for i, _ in levelmodules.missing(levelmodules.of_pack(path), prof, exe=exe)]


def _copy_pages(dst, label, art, assets_dir):
    """Copy an art set's repainted pages into the package; returns the art with the packaged names."""
    if not art or not art.get("pages"):
        return art
    os.makedirs(os.path.join(dst, *PAGES_DIR.split("/")), exist_ok=True)
    pages = {}
    for csr, pic in art["pages"].items():
        src = os.path.join(assets_dir or "", os.path.basename(pic))
        if not os.path.exists(src):
            raise CustomEnemyError("%s: its repainted page %s is missing" % (label, pic))
        name = "%s_%s.png" % (re.sub(r"[^A-Za-z0-9_]", "_", label)[:40], os.path.splitext(csr)[0])
        shutil.copyfile(src, os.path.join(dst, *PAGES_DIR.split("/"), name))
        pages[csr] = name
    return dict(art, pages=pages)


def _stage_own(dst, e, assets_dir, modules, shared, notes):
    """write_recipe's part for an enemy made from scratch: as data and script (hodlib/scriptenemies.py) wherever the game runs
    those, and in every file for others: so its author's own install and a friend's from the file are the same chapter, with one
    set code. A game that can't: this PC's build of it. So does an enemy that has no description, on every game."""
    from . import scriptenemies
    ownkind, old = _ownkind(), dict(e, own={k: v for k, v in e["own"].items() if k != "def"})
    if not scriptenemies.def_of(e):
        why = scriptenemies.why_not(e) if scriptenemies.supported() else ""   # (what keeps it from running on its script)
        try:
            own = ownkind.stage(dst, old, modules)
        except CustomEnemyError as ex:
            raise CustomEnemyError(why or str(ex))
        if why and notes is not None:
            notes.append("%s. This level gets the last build of it" % why)
        return own
    if not shared and not scriptenemies.supported():
        for _, text in scriptenemies.needs(e["own"]["def"]["own"]):   # (its build knows none of it: a shot would fly straight, at the enemy's strength)
            raise CustomEnemyError(text % e["name"])
        return ownkind.stage(dst, old, modules)
    return scriptenemies.stage(dst, e, assets_dir)


def write_recipe(dst, recipe, assets_dir=None, modules=None, shared=False, notes=None):
    """Put the recipe (and the custom portraits, repainted pages and clone modules it names) into a built package. shared: it is
    for other people (_stage_own). notes (a list): gets what the author should know."""
    path = os.path.join(dst, *RECIPE.split("/"))
    os.makedirs(os.path.dirname(path), exist_ok=True)
    from . import scriptenemies
    recipe = dict(recipe, enemies=[dict(e) for e in recipe["enemies"]])
    from . import dlccopies
    official = dlccopies.supported()   # (copies of DLC enemies run on the official modules: nothing is built)
    for e in recipe["enemies"]:
        if e.get("portrait"):
            src = os.path.join(assets_dir or "", e["portrait"])
            if not os.path.exists(src):
                raise CustomEnemyError("%s: its bestiary picture %s is missing" % (e["name"], e["portrait"]))
            os.makedirs(os.path.join(dst, "data", "enemy", "custom"), exist_ok=True)
            e["portrait"] = "ce_" + e["id"].lower() + (".jpg" if e["portrait"].lower().endswith((".jpg", ".jpeg")) else ".png")
            shutil.copyfile(src, os.path.join(dst, "data", "enemy", "custom", e["portrait"]))
        if e.get("sounds"):   # (its own sounds' WAV files: data/enemy/custom/sounds, the bank is made at install)
            os.makedirs(os.path.join(dst, *SOUNDS_DIR.split("/")), exist_ok=True)
            packed = []
            for i, snd in enumerate(e["sounds"]):
                if snd.get("rom") is not None:   # (from the player's ROM: decoded at install on each PC, never packed)
                    packed.append(dict(snd))
                    continue
                src = os.path.join(assets_dir or "", os.path.basename(snd["file"]))
                if not os.path.isfile(src):
                    raise CustomEnemyError("%s: its sound %s (%s) is missing" % (e["name"], snd["name"], snd["file"]))
                f = "ce_%s_%02d.wav" % (e["id"].lower(), i)
                shutil.copyfile(src, os.path.join(dst, *SOUNDS_DIR.split("/"), f))
                packed.append(dict(snd, file=f))   # (its "heard" stays)
            e["sounds"] = packed
        if e.get("base") in BASE_GAME and e.get("art"):   # (a base-game copy's repainted pages: its own sprite folder)
            e["art"] = _copy_pages(dst, "bg_" + e["id"].lower(), e["art"], assets_dir)
        if e.get("own"):   # (made from scratch: its built files and host libraries, hodlib/scratch/ownkind.py)
            e["own"] = _stage_own(dst, e, assets_dir, modules, shared, notes)
            if scriptenemies.def_of(e):   # (its script is in there: the old form of its AI has no use)
                e.pop("ai", None)
        if e.get("clone"):
            name = e["clone"]["name"]
            e["art"] = _copy_pages(dst, name, e.get("art"), assets_dir)
            built = module_profiles(name, modules)
            why = dlccopies.why_own(e, recipe["enemies"], dlccopies.placed_in(dst)) if official else ""
            if official and not why:
                built = {}
            elif not built:
                raise CustomEnemyError("%s has no built enemy module yet: build it in the Enemy Maker%s" % (e["name"], " (%s)" % why if why else ""))
            for prof, d in built.items():
                try:   # (a build in the store for another guest address would stop the game at the clone's first call)
                    info = safejson.load(open(os.path.join(d, "%s.%s.json" % (name, prof)), encoding="utf-8"))
                    fits = int(str(info.get("image_base", "")), 16) == clone_base(e["clone"])
                    as_now = info.get("boss") == e["clone"].get("boss")   # (its boss setting as it is now; absent: its base's)
                    sized = float(info.get("scale") or 1.0) == float((e.get("art") or {}).get("scale") or 1.0)
                except (OSError, ValueError, TypeError, AttributeError, RecursionError):
                    fits = False
                if fits and not as_now:
                    raise CustomEnemyError("%s: its enemy module for %s was built with another \"counts as the stage's "
                                           "boss\" setting: build its modules again in the Enemy Maker" % (e["name"], prof))
                if fits and not sized:   # (its engine's body boxes: art.scale, enemymodule.build)
                    raise CustomEnemyError("%s: its enemy module for %s was built for another size: build its modules "
                                           "again in the Enemy Maker" % (e["name"], prof))
                if not fits:
                    raise CustomEnemyError("%s: its enemy module for %s was built for another guest address: build its "
                                           "modules again in the Enemy Maker" % (e["name"], prof))
                t = os.path.join(dst, MODULES_DIR, prof)
                os.makedirs(t, exist_ok=True)
                for f in (modulelib.module_file(name), "%s.%s.json" % (name, prof)):
                    shutil.copyfile(os.path.join(d, f), os.path.join(t, f))
            e["clone"] = dict(e["clone"], profiles=sorted(built))
    recipe["art"] = {k: _copy_pages(dst, k, a, assets_dir) for k, a in (recipe.get("art") or {}).items()}
    with open(path, "w", encoding="utf-8") as f:
        json.dump(recipe, f, indent=1, ensure_ascii=False)


def generated(rel, mod_modules=None):
    """Whether a package file (path relative to the package, with /) is made by finalize() from the player's DLC:
    such files are left out of a .hodchapter (the recipe makes them again on install). mod_modules:
    package_mod_modules() of its package, where it is one on this PC."""
    rel = rel.replace("\\", "/")
    return bool(re.match(r"(dll/enemy/|data/enemy/(DLL_[^/]+/|dictionary/|EnemyParam" + pkgnum.NUM + r"\.dat$)|data/sound/VXJ?_ENEMY_|openhod_enemies\.json$)", rel, re.I)
                or BASE_GAME_FOLDER_RE.match(rel)   # (a base-game copy's sprites: copied from the player's game)
                or _mod_module_file(rel, mod_modules))   # (a mod enemy's host library: built on each PC, never shared)


def _installed_enemies(package_dir):
    """The "installed" entries of a package's recipe (_finalize's), [] without one."""
    try:
        with open(os.path.join(package_dir, *RECIPE.split("/")), encoding="utf-8") as f:
            inst = safejson.load(f).get("installed")
        return [o for o in (inst.get("enemies") if isinstance(inst, dict) else None) or [] if isinstance(o, dict)]
    except (OSError, ValueError, AttributeError, TypeError, RecursionError):
        return []


def package_mod_modules(package_dir):
    """The lower-case names a module of a game mod's enemy can have in the package `package_dir`: the ones its recipe says
    it was installed with (whatever the mod is now), and the names no level's own clone has (fixed_module_names)."""
    return fixed_module_names() | {o["module"].lower() for o in _installed_enemies(package_dir)
                                   if o.get("mod") and isinstance(o.get("module"), str)}


def _authors_ids(package_dir, names):
    """The bytes of an author's own openhod_ids.json (ownfiles: not the tools' one) with the record names in `names` ({old: new})
    changed and every other byte as it was, or None when there is none or it names none of them."""
    names = {k: v for k, v in names.items() if isinstance(k, str) and isinstance(v, str)}   # (a damaged recipe)
    if not names or ownfiles.marked(package_dir):
        return None
    try:
        with open(os.path.join(package_dir, ownfiles.IDS), "rb") as f:
            data = f.read()
    except OSError:
        return None
    new = re.sub(b'"(%s)"' % b"|".join(re.escape(n.encode("utf-8")) for n in sorted(names)),
                 lambda m: b'"%s"' % names[m.group(1).decode("utf-8")].encode("utf-8"), data)
    return new if new != data else None


def shared_files(package_dir):
    """What of an installed level's files holds a module name that is this PC's own (local_name, a mod's all_kit_names), as
    it is on every PC: {path in the package: (its path, its bytes)}; {} for a level without such a name. The chapters and
    hashes other PCs get are made from these (chapterpack._write_pack, modlist). A renamed clone has its author's name
    again, as where it kept it; a game mod's enemy its place in the level (PLACEHOLDER), which an install takes
    (_finalize). Records with a name of their own (any_names) have their case flip again, so a chapter and its set code
    are the same whichever game it was installed for (shared_name)."""
    from . import enemyproxy
    try:
        with open(os.path.join(package_dir, *RECIPE.split("/")), encoding="utf-8") as f:
            recipe = safejson.load(f)
        pkg, inst = recipe["installed"]["package"], list(recipe["installed"]["enemies"])
        local = [(k, o) for k, o in enumerate(inst) if isinstance(o, dict) and (
            o.get("enemy") or o.get("own_name") or o.get("runs") or o.get("script"))]
        clones = {e["id"]: e["clone"]["name"] for e in recipe["enemies"] if isinstance(e.get("clone"), dict)}
    except (OSError, ValueError, KeyError, TypeError, AttributeError, RecursionError):
        return {}
    if not local:
        return {}

    def text(v):   # (as _finalize and rename_module write them)
        return json.dumps(v, indent=1, ensure_ascii=False).replace("\n", os.linesep).encode("utf-8")
    owns = []
    names, modules = {}, {}   # ({record name here: the shared one}, {a clone's module name here: its author's})
    for k, o in local:
        if o.get("own_name") and o.get("own"):   # (made from scratch: the recipe has its author's name already)
            owns.append(o)
        elif o.get("own_name"):
            modules[clones[o["id"]]] = o["own_name"]
        names[o["game_name"]] = shared_name(o, k, pkg)
        gone = ("runs", "flip", "own_name") + (("module",) if o.get("enemy") or o.get("own") else ())   # (a mod enemy at a fixed address: its
        inst[k] = dict({a: b for a, b in o.items() if a not in gone}, game_name=names[o["game_name"]])   # module is everyone's)
    out = {RECIPE: (RECIPE, text(dict(recipe, installed=dict(recipe["installed"], enemies=inst), enemies=[
        dict(e, clone=dict(e["clone"], name=modules[clones[e["id"]]])) if clones.get(e["id"]) in modules else e
        for e in recipe["enemies"]])))}
    stage = os.path.join(package_dir, "data", "stage")
    for f in sorted(os.listdir(stage)) if os.path.isdir(stage) else []:
        if re.search(r"_set(_hard)?\.dat$", f):
            with open(os.path.join(stage, f), "rb") as h:
                sf = SetFile.parse(h.read())
            hit = [e for e in list(sf.enemies) + list(sf.spawners) if e.name in names]
            for e in hit:
                e.name = names[e.name]
            if hit:
                out["data/stage/" + f] = ("data/stage/" + f, sf.serialize())
    ids = _authors_ids(package_dir, names)   # (an author's own declarations: the record names again)
    if ids is not None:
        out[ownfiles.IDS] = (ownfiles.IDS, ids)
    mods = os.path.join(package_dir, MODULES_DIR)
    for prof in sorted(os.listdir(mods)) if modules and os.path.isdir(mods) else []:
        for mine, theirs in modules.items():
            info = module_description(package_dir, mine, prof)
            if info is None:
                continue
            at, (gp, pe, lib) = "%s/%s/" % (MODULES_DIR, prof), enemyproxy.module_paths(theirs)
            out["%s%s.%s.json" % (at, mine, prof)] = ("%s%s.%s.json" % (at, theirs, prof), json.dumps(
                dict(info, name=theirs, guest_path=gp, pe_name=pe, library=lib), indent=1).replace(
                    "\n", os.linesep).encode("utf-8"))
            src = modulelib.module_file(mine)
            if os.path.isfile(os.path.join(mods, prof, src)):
                with open(os.path.join(mods, prof, src), "rb") as f:
                    out[at + src] = (at + lib, f.read())
    for o in owns:
        if _ownkind().renamed(o):
            out.update(_ownkind().shared_modules(package_dir, o))
    return out


def _mod_module_file(rel, mod_modules=None):
    """Whether rel is a host library (or its description) of a built-in mod's enemy module in hodmods/<profile>/:
    finalize copies them from the mod's kit; a chapter never carries them (native code only from the tools' mods)."""
    m = re.fullmatch(r"hodmods/[a-z]+/(?:(?:lib)?harmonyrecomp_(DLL_[A-Za-z0-9]{5})\.(?:dll|so)|(DLL_[A-Za-z0-9]{5})\.[a-z]+\.json)", rel, re.I)
    if not m:
        return False
    return (m.group(1) or m.group(2)).lower() in (fixed_module_names() if mod_modules is None else mod_modules)


ADDED_MODS_DIR = None   # (None: <tools root>/tools/modloader/loader_data/hodmods, the mods players add in the Mod Loader)
_KIT_CACHE = {}   # (a .hodmod path -> ((size, mtime), its enemy_kit facts or None))


def own_names(k):
    """Whether a kit_mods entry's enemies are only the ones its manifest names: an added mod's, and a format 2 mod's
    even when it counts as the tools' own ("former": its names are its own, never the format 1 enemy modules')."""
    return not k["builtin"] or k.get("mod2") is True


def _manifest2_kit(m, path=None):
    """_manifest_kit of a format 2 manifest (from the .hodmod at path), None for one without enemies. (Its shots have no
    module: mod2enemies.shots_doc.)"""
    from . import identity, mod2check
    mid, ens = m.get("id"), {}
    if not isinstance(mid, str) or not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,39}", mid):
        return None
    for e in m.get("enemies") if isinstance(m.get("enemies"), list) else ():
        if isinstance(e, dict) and isinstance(e.get("id"), str):
            ens[e["id"]] = e
    if not ens:
        return None
    uuids = {}
    try:
        u = identity.parse(m["uuid"])
        for n, e in ens.items():
            uuids[n] = identity.parse(e["uuid"])
    except (KeyError, identity.IdentityError):   # (hodmod2 refuses it)
        return None

    def text(v):
        return v.get("en") if isinstance(v, dict) else v
    from . import shippedmods
    former = False
    if path and shippedmods.is_former(mid, u):   # (an added format 2 copy of one of Dana's mods, her id and uuid: the
        try:                                     # tools' own mods' rules as the Mod Loader gives them, as format 1)
            from . import hodmod
            former = shippedmods.former_problem(hodmod.Patch(path).m) is None
        except Exception:  # noqa: BLE001  (a file the Mod Loader can't read either)
            former = False
    return {"id": mid, "uuid": u, "title": str(text(m.get("title")) or mid)[:80], "names": dict.fromkeys(ens),
            "shots": {}, "package": mod2check.SHARED_PACKAGE, "former": former, "any_address": True, "mod2": True,
            "info": {n: {"title": _clean_text(text(e.get("name")), 40) or n, "boss": e.get("boss") is True}
                     for n, e in ens.items()}, "uuids": uuids}


def kit_enemy_bases(builtin_dir=None):
    """{UUID: "mod:<mod id>/<enemy>"} of every enemy of kit_mods."""
    from . import levelrefs
    return {levelrefs.kit_enemy_uuid(k["uuid"], n, k["uuids"]): "%s%s/%s" % (MOD_PREFIX, mid, n)
            for mid, k in kit_mods(builtin_dir).items() if k["uuid"] for n in k["names"]}


def _manifest_kit(path):
    """{"id", "uuid", "title", "names": {name: slot}} of the enemy_kit block of a .hodmod's manifest, or None (no block, a
    damaged or half-written file). The block is read as written: hodmod._enemy_kit checks it when the Mod Loader reads
    the mod; here only what a level needs (a name, a slot). "any_address": a kit without slots, its enemies' and shots'
    None (the names are the mod's own: all_kit_names has the files'). "uuids": {enemy: the UUID its manifest gives it}. A
    format 2 mod's "enemies" give the same, as a kit without slots in the mods' shared package."""
    import zipfile
    from . import identity
    try:
        st = os.stat(path)
        key = (st.st_size, st.st_mtime_ns)
        if _KIT_CACHE.get(path, (None,))[0] != key:
            with ziputil.SafeZip(path) as z, z.open("hodmod.json") as f:
                m = json.loads(f.read(4 << 20).decode("utf-8"))
            val = None
            if isinstance(m, dict) and m.get("format_version") == 2:
                val, m = _manifest2_kit(m, path), None
            kit = m.get("enemy_kit") if isinstance(m, dict) else None
            en = kit.get("enemies") if isinstance(kit, dict) else None
            mid = m.get("id") if isinstance(m, dict) else None
            if isinstance(en, dict) and isinstance(mid, str) and re.fullmatch(r"[a-z0-9][a-z0-9-]{0,39}", mid):
                try:
                    u = identity.parse(m["uuid"]) if m.get("uuid") is not None else identity.migrate_hodmod(
                        mid, m.get("author"))
                except Exception:  # noqa: BLE001  (no uuid once legacy names are off)
                    u = None
                names, info = {}, {}
                for nm, e in en.items():
                    if isinstance(nm, str) and isinstance(e, dict):
                        s = e.get("slot")
                        s = int(s, 16) if isinstance(s, str) and re.fullmatch(r"(0[xX])?[0-9A-Fa-f]{1,8}", s) else s
                        names[nm] = s if isinstance(s, int) and not isinstance(s, bool) else None
                        info[nm] = {"title": _clean_text(e.get("title"), 40) or nm, "boss": e.get("boss") is True}
                anywhere = bool(en) and not any(isinstance(e, dict) and "slot" in e for e in en.values()) and (
                    isinstance(kit.get("shots"), list) or not kit.get("shots"))   # (hodmod._kit_form refuses a mix)
                shots = {nm: None for nm in kit.get("shots") or () if isinstance(nm, str)} if anywhere else {}
                for nm, s in (kit.get("shots") if isinstance(kit.get("shots"), dict) else {}).items():
                    s = int(s, 16) if isinstance(s, str) and re.fullmatch(r"(0[xX])?[0-9A-Fa-f]{1,8}", s) else s
                    if isinstance(nm, str) and isinstance(s, int) and not isinstance(s, bool):
                        shots[nm] = s
                from . import shippedmods
                former = False
                if shippedmods.is_former(mid, u):   # (an added copy of one of Dana's mods the tools no longer ship gets
                    try:                            # the tools' own mods' rules only as the Mod Loader gives them:
                        from . import hodmod        # nothing privileged its last shipped version lacked)
                        former = shippedmods.former_problem(hodmod.Patch(path).m) is None
                    except Exception:  # noqa: BLE001  (a file the Mod Loader can't read either)
                        former = False
                val = {"id": mid, "uuid": u, "title": str(m.get("title") or mid)[:80], "names": names, "shots": shots,
                       "package": kit.get("package") if isinstance(kit.get("package"), str) else None,
                       "info": info, "former": former, "any_address": anywhere, "uuids": {}}
            if len(_KIT_CACHE) > 200:   # (the files that are gone, never one in use, however many mods there are)
                for p in [p for p in _KIT_CACHE if not os.path.exists(p)]:
                    del _KIT_CACHE[p]
            _KIT_CACHE[path] = (key, val)
        return _KIT_CACHE[path][1]
    except (OSError, ValueError, KeyError, zipfile.BadZipFile, RecursionError):
        return None


def kit_mods(builtin_dir=None):
    """{mod id: {"uuid", "title", "builtin", "former", "names": {module name: slot}, "info": {module name: {"title",
    "boss"}}, "shots", "package"}} of every game mod whose manifest has an enemy_kit block: the tools' own
    (builtin_mod_ids) and the ones players added (ADDED_MODS_DIR). A built-in id wins over an added mod of the same id.
    "builtin" is also set for an added copy of one of Dana's mods within shippedmods.FORMER ("former")."""
    from . import library
    d = builtin_dir or BUILTIN_MODS_DIR or os.path.join(library.ROOT, "tools", "modloader", "mods")
    a = ADDED_MODS_DIR or os.path.join(gamepaths.loader_data(), "hodmods")
    out = {}
    for folder, builtin in ((d, True), (a, False)):
        try:
            files = sorted(f for f in os.listdir(folder) if f.lower().endswith(".hodmod"))
        except OSError:
            continue
        ours = set(builtin_mod_ids(builtin_dir)) if builtin else ()
        for f in files:
            if builtin and f[:-7] not in ours:
                continue
            k = _manifest_kit(os.path.join(folder, f))
            if k and k["id"] not in out:   # (an added copy of one of Dana's mods the tools no longer ship keeps the
                out[k["id"]] = dict(k, builtin=builtin or k["former"])   # tools' own mods' rules, as the Mod Loader
                #                                                        gives it: shippedmods.FORMER, former_problem)
    return out


def kit_slots(builtin_dir=None):
    """Every kit's module slots (the built-in and the added mods'): {slot}, for the clone slots no level may take."""
    return {s for k in kit_mods(builtin_dir).values() for s in list(k["names"].values()) + list(k["shots"].values())
            if isinstance(s, int)}


def fixed_module_names():
    """The lower-case names of the game mods' enemy modules that have a slot (hodlib/moduleclone.py ENEMIES, and the enemies
    of the enemy_kit blocks of the built-in and the added mods): the same on every PC, so no level's own clone may take
    one."""
    from .moduleclone import ENEMIES
    return {n.lower() for n in ENEMIES} | {n.lower() for k in kit_mods().values() if not k["any_address"]
                                           for n in k["names"]}


def mod_module_names():
    """fixed_module_names() and the names the modules of the kits without slots have on this PC: no other enemy gets one
    here."""
    return fixed_module_names() | {n.lower() for _u, names in all_kit_names().values() for n in names.values()}


_NAMES_CACHE = {}   # (a kit's modules.json -> ((size, mtime), (the mod's uuid, {its own name: the local one}) or None))


def all_kit_names(store=None):
    """{mod id: (the mod's uuid, {a module's own name: its file's name on this PC})} of every kit without slots made on this
    PC (its modules.json, cotmkit.NAMES_FILE), of mods since removed too."""
    from .cotmkit import NAMES_FILE
    root, out = mod_store(store), {}
    try:
        ids = sorted(os.listdir(root))
    except OSError:
        return out
    for mid in ids:
        path = os.path.join(root, mid, NAMES_FILE)
        try:
            st = os.stat(path)
            key = (st.st_size, st.st_mtime_ns)
            if _NAMES_CACHE.get(path, (None,))[0] != key:
                with open(path, encoding="utf-8") as f:
                    k = safejson.load(f)
                got = k.get("modules") if isinstance(k, dict) else None
                _NAMES_CACHE[path] = (key, None if not isinstance(got, dict) else (
                    k.get("mod_uuid"), {a: b for a, b in got.items() if isinstance(b, str)}))
        except (OSError, ValueError, RecursionError):
            continue
        if _NAMES_CACHE[path][1]:
            out[mid] = _NAMES_CACHE[path][1]
    return out


def installed_module_names(content_dir):
    """{lower-case name: {who has it}} of the enemy and shot modules in the installed packages, the official DLC's too
    (Play's copy left out: a test). Who: the UUID of a game mod's enemy whose module runs at any address, ("mod", mod id)
    for a game mod's own package, None for any other."""
    from . import enemyproxy, modpackage
    out = {}
    try:
        folders = sorted(os.listdir(content_dir)) if content_dir else []
    except OSError:
        return out
    for d in folders:
        folder, have = os.path.join(content_dir, d), []
        for sub in ("enemy", "shot"):
            try:
                have += [f[:-4].lower() for f in os.listdir(os.path.join(folder, "dll", sub)) if f.lower().endswith(".dll")]
            except OSError:
                continue
        if not have or d.endswith((".old", ".tmp")) or enemyproxy.is_play_copy(folder):
            continue
        who, mod = {}, None
        if modpackage.FOLDER_RE.match(d):
            try:
                with open(os.path.join(folder, "mod.json"), encoding="utf-8") as f:
                    info = safejson.load(f)
                mod = ("mod", info.get("hodmod"))
            except (OSError, ValueError, AttributeError, RecursionError, TypeError, LookupError):
                pass
        else:
            who = {str(o.get("module")).lower(): o["enemy"] for o in _installed_enemies(folder) if o.get("enemy")}
        for n in have:
            out.setdefault(n, set()).add(who.get(n, mod))
    return out


def chapter_needs(package_dir):
    """What a built package's mod enemies ask of its .hodchapter: {"format": FORMAT_MOD_ENEMIES or None,
    "needs_hodmods": [mod ids]} (from its recipe; chapterpack's manifest takes both)."""
    try:
        with open(os.path.join(package_dir, *RECIPE.split("/")), encoding="utf-8") as f:
            recipe = safejson.load(f)
        ens = recipe.get("enemies") if isinstance(recipe, dict) else None
        mods, added = mod_ids(ens), added_mod_refs(ens)
    except (OSError, ValueError, AttributeError, TypeError, RecursionError):
        mods, added = [], []
    return {"format": FORMAT_MOD_ENEMIES if mods or added else None, "needs_hodmods": mods,
            "needs_mods_added": added}


def missing_dlc(bases_used, content_dir):
    """Names of the official DLC that the given bases need and that are not installed in content_dir."""
    from .gamepaths import OFFICIAL_NAMES
    folders = package_folders(content_dir)
    out = []
    for b in bases_used:
        if is_mod_base(b):   # (a mod enemy's row comes from its template's DLC: known from the kit on this PC)
            try:
                b = read_mod_enemy(b, need_module=False)["template"]
            except CustomEnemyError:
                continue
        pkg = BASES.get(b, BASE_GAME_DLC.get(b, (None,)))[0]
        if pkg and not os.path.exists(os.path.join(folders.get(pkg, ""), "data", "enemy", "EnemyParam%02d.dat" % pkg)):
            name = OFFICIAL_NAMES.get(pkg, "package %d" % pkg)
            if name not in out:
                out.append(name)
    return out


def has_recipe(dst):
    return os.path.exists(os.path.join(dst, *RECIPE.split("/")))


def recipe_count(dst):
    try:
        return len(safejson.load(open(os.path.join(dst, *RECIPE.split("/")), encoding="utf-8")).get("enemies") or [])
    except (OSError, ValueError, AttributeError, TypeError, RecursionError):
        return 0


# ------------------------------------------------------------------------------------------------ finalize
def _portrait(src_dds, art, custom_png):
    from PIL import Image
    if custom_png:
        try:
            with Image.open(custom_png) as im:
                if im.width * im.height > 4096 * 4096:
                    raise CustomEnemyError("a bestiary picture is too large (%dx%d)" % (im.width, im.height))
                img = im.convert("RGBA")
        except CustomEnemyError:
            raise
        except Exception as e:  # noqa: BLE001  (not a picture PIL can read, or a decompression bomb)
            raise CustomEnemyError("a bestiary picture cannot be read (%s)" % e)
        w, h = 384, 272   # (the game's portrait size)
        img.thumbnail((w, h), Image.LANCZOS)
        canvas = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        canvas.paste(img, ((w - img.width) // 2, (h - img.height) // 2), img)
        return dds.encode_argb(np.asarray(canvas), mips=1)   # (32-bit with alpha: the picture's own transparency)
    blob = open(src_dds, "rb").read()
    if not art or (not art.get("hue") and art.get("sat", 100) == 100 and art.get("light", 100) == 100
                   and not _tint_of(art)):   # (a tint alone recolours it too; row swaps have no rows here)
        return blob
    return dds.encode_argb(recolor_rgba(dds.decode(blob), art), mips=1)


def _no_constant(c):
    raise ValueError("%s is not a number a recipe can hold" % c)


def finalize(dst, pkg, content_dir, game_data=None):
    """See _finalize; any failure on bad data is a CustomEnemyError (the mod loader reports it as such). game_data:
    the game's own data folder (base-game enemies' records and pictures; default: the one the tools found)."""
    try:
        return _finalize(dst, pkg, content_dir, game_data)
    except CustomEnemyError:
        raise
    except (TypeError, ValueError, AttributeError, KeyError, OverflowError, IndexError, struct.error) as e:
        raise CustomEnemyError("damaged custom enemy data (%s)" % e)
    except OSError as e:
        if isinstance(e, (FileNotFoundError, IsADirectoryError, NotADirectoryError)):
            raise CustomEnemyError("a custom enemy file is missing or damaged (%s)" % e)
        raise


def module_description(dst, name, prof):
    """The description of the module `name` for `prof` that the package `dst` brings, or None (none, or not readable)."""
    try:
        with open(os.path.join(dst, MODULES_DIR, prof, "%s.%s.json" % (name, prof)), encoding="utf-8") as f:
            info = safejson.load(f)
        return info if isinstance(info, dict) else None
    except (OSError, ValueError, RecursionError):
        return None


def clash_profiles(dst, name):
    """[(profile, whether the package `dst`'s module `name` for it runs at any address)] of the games whose installed
    modules it is checked against: all of them; only OpenHoD where that is the target and the module runs at any address
    there (its libraries for the other games, at fixed addresses, never load in it)."""
    from .relocmodule import runs_anywhere
    anywhere = runs_anywhere(module_description(dst, name, "hodfork"))
    if anywhere and target_is_openhod():
        return [("hodfork", True)]
    return [("dojutsu", False), ("harmonyrecomp", False), ("hodfork", anywhere)]


def _recipe_enemy(folder, name):
    """(uuid, base) of the enemy whose module is `name` in an installed package's recipe; None for what it doesn't say."""
    from . import identity
    try:
        with open(os.path.join(folder, *RECIPE.split("/")), encoding="utf-8") as f:
            enemies = safejson.load(f).get("enemies")
    except (OSError, ValueError, AttributeError, RecursionError):
        enemies = None
    for e in enemies if isinstance(enemies, list) else []:
        part = (e.get("clone") or e.get("own")) if isinstance(e, dict) else None
        if isinstance(part, dict) and str(part.get("name", "")).lower() == name.lower():
            u = (e.get("library") or {}).get("uuid") if isinstance(e.get("library"), dict) else None
            return (identity.parse(u) if identity.is_uuid(u) else None), e.get("base")
    return None, None


def same_enemy(a, b, name):
    """Whether the installed packages `a` and `b` have the same enemy under the module name `name`, whatever its build: the
    same base, and the same uuid where both say it. False when a recipe doesn't tell."""
    (ua, ba), (ub, bb) = _recipe_enemy(a, name), _recipe_enemy(b, name)
    return ba is not None and ba == bb and not (ua and ub and ua != ub)


LOCAL_NAME_CHARS = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"


def local_names(seed):
    """The module names to try for an enemy whose own is taken by another one on this PC: DLL_ and 5 characters of a hash
    of `seed` (its uuid), without end and in the same order on every PC."""
    import hashlib
    n = 0
    while True:
        h = hashlib.sha256(("%s/%d" % (seed, n)).encode("utf-8")).digest()
        name = "DLL_" + "".join(LOCAL_NAME_CHARS[b % len(LOCAL_NAME_CHARS)] for b in h[:5])
        if clone_letters_ok(name):
            yield name
        n += 1


def local_name(e, pkg, dst, content_dir, folders, names, taken):
    """The name the module of the cloned enemy `e` gets on this PC: its own, unless it runs at any address and another
    installed package has a module of that name which is another enemy or another build (the game loads one module per
    name): then the first of local_names() that no other enemy has. The same enemy from the same build keeps one name
    in every package. names: the lower-case module names of this package's other enemies; taken: _finalize's. Raises
    CustomEnemyError where no name of 5 characters has letters enough for the package."""
    from . import enemyproxy
    name = e["clone"]["name"]
    if ("hodfork", True) not in clash_profiles(dst, name):
        return name
    here = {os.path.normcase(os.path.abspath(f)) for f in (dst, folders.get(pkg)) if f}   # (and the one it replaces)
    others = {}
    for folder, info, lib in enemyproxy.package_modules(content_dir, "hodfork"):
        if os.path.normcase(os.path.abspath(folder)) not in here and not enemyproxy.is_play_copy(folder):
            others.setdefault(info["name"].lower(), []).append((folder, info, lib))
    mine = _file_sha(os.path.join(dst, MODULES_DIR, "hodfork", modulelib.module_file(name)))
    uid, base = (e.get("library") or {}).get("uuid"), e["base"]

    def same(folder, info, lib):
        u, b = _recipe_enemy(folder, info["name"])
        if uid and u and uid != u or b not in (None, base):
            return False
        return bool(info.get("relocatable")) and _file_sha(lib) == mine

    def free(n):
        return all(same(*o) for o in others.get(n.lower(), ()))
    if free(name) and name.lower() not in mod_module_names():
        return name
    need = 0 if any_names() else letters_needed(pkg)
    if need > len(name) - 4:
        raise CustomEnemyError("%s has too few letters for package %d" % (name, pkg))
    for n in local_names(uid or "%s/%s/%s" % (name, base, mine)):
        if sum(c.isalpha() for c in n[4:]) < need or n.lower() in names or n.lower() in mod_module_names() or n in BASES or not free(n):
            continue
        if not need or fnv1(clone_game_name(n, pkg)) not in taken:   # (any_names: the record's name isn't made from it)
            return n


def rename_module(dst, old, new):
    """The module `old` of the package `dst` under the name `new`: its host libraries and their descriptions (the libraries
    name no module: the description and the guest file do)."""
    from . import enemyproxy
    mods = os.path.join(dst, MODULES_DIR)
    for prof in sorted(os.listdir(mods)) if os.path.isdir(mods) else []:
        info = module_description(dst, old, prof)
        if info is None:
            continue
        gp, pe, lib = enemyproxy.module_paths(new)
        os.replace(os.path.join(mods, prof, modulelib.module_file(old)), os.path.join(mods, prof, lib))
        with open(os.path.join(mods, prof, "%s.%s.json" % (new, prof)), "w", encoding="utf-8") as f:
            json.dump(dict(info, name=new, guest_path=gp, pe_name=pe, library=lib), f, indent=1)
        os.remove(os.path.join(mods, prof, "%s.%s.json" % (old, prof)))
    shutil.rmtree(os.path.join(dst, "data", "enemy", old), ignore_errors=True)   # (an earlier install's sprites)


def _module_clash(label, name, image_base, dst, content_dir):
    """Raise CustomEnemyError when another installed package's module takes the guest address of the module `name`
    (another name there), or has the same name at another address (only one module per guest path loads). A module that
    runs at any address takes none (its name: local_name)."""
    from . import enemyproxy
    for prof, anywhere in clash_profiles(dst, name):
        for folder, info, _ in enemyproxy.package_modules(content_dir, prof):
            if os.path.normcase(os.path.abspath(folder)) == os.path.normcase(os.path.abspath(dst)):
                continue
            if enemyproxy.is_play_copy(folder):   # (a test: it loses the clash, Play refuses next time)
                continue
            if info["image_base"] == image_base and info["name"].lower() != name.lower() and \
                    not (anywhere or info.get("relocatable")):
                raise CustomEnemyError("%s needs the guest address 0x%08X, which %s in %s uses: take that level "
                                       "out first, or make this enemy again (it gets another address)"
                                       % (label, image_base, info["name"], os.path.basename(folder)))
            if info["name"].lower() == name.lower() and info.get("relocatable") and not anywhere:
                raise CustomEnemyError("%s is also in %s, from a newer build: build its modules again in the Enemy Maker "
                                       "first" % (label, os.path.basename(folder)))
            if info["name"].lower() == name.lower() and info["image_base"] != image_base:
                raise CustomEnemyError("%s is also in %s, built for another guest address (0x%08X, this one "
                                       "0x%08X): only one module per enemy can load, so take that level out "
                                       "first, or install both from the same build"
                                       % (label, os.path.basename(folder), info["image_base"], image_base))


def _modules_named(name, dst, content_dir):
    """enemyproxy.package_modules' entries of the other installed packages (no Play copy) whose module is called `name`."""
    from . import enemyproxy
    return [m for m in enemyproxy.package_modules(content_dir, "hodfork") if m[1]["name"].lower() == name.lower() and
            os.path.normcase(os.path.abspath(m[0])) != os.path.normcase(os.path.abspath(dst)) and
            not enemyproxy.is_play_copy(m[0])]


def _is_mod_enemy(folder, name, enemy):
    """Whether the module `name` of an installed package is the game mod enemy with the UUID `enemy`."""
    return any(str(o.get("module")).lower() == name.lower() and o.get("enemy") == enemy
               for o in _installed_enemies(folder))


def _official_art(dst, kit, name, dlc):
    """The sprite files of a mod's copy that runs on the official module, in the package `dst`: its own (kit["sheet"], in its
    folder already), or the official enemy's; the sheets it shares with others of its DLC (effects) are the DLC's. -> its paths
    (dlccopies.paths_of)."""
    from . import dlccopies
    tpl = kit["template"]
    own, common = BASES[tpl][1][0], BASES[tpl][1][1:]
    stock = dlccopies.OPDS[tpl][0][1]
    if kit["sheet"]:
        paths = [[stock, "data/enemy/%s/%s" % (name, kit["sheet"])]]
        if tpl == "DLL_FCbat":   # (as its module had it: a worm has no use for the bat's effects sheet, and no file has this name)
            from . import mod2enemies
            return paths + [[p, "data/enemy/%s/%s" % (name, mod2enemies.NO_SPRITE)] for _at, p in dlccopies.OPDS[tpl][1:]]
    else:
        t = os.path.join(dst, "data", "enemy", name)
        shutil.rmtree(t, ignore_errors=True)
        shutil.copytree(os.path.join(dlc, "data", "enemy", own), t)
        paths = dlccopies.paths_of(tpl, name, dst)
    for f in common:
        shutil.copytree(os.path.join(dlc, "data", "enemy", f), os.path.join(dst, "data", "enemy", f), dirs_exist_ok=True)
    return paths


def _finalize_mod(dst, pkg, k, e, j, folders, taken, content_dir, game_data=None):
    """A mod enemy made real for package `pkg` (slot k, its j-th copy of that module in the level): its row (the
    template's from the player's DLC, the kit's stats, then the level's own), its case-flipped name, its module and
    host library, sprites, portrait and voice bank from the mod's kit. -> (record, out entry, name, description)."""
    kit = read_mod_enemy(e["base"])
    if kit.get("script"):   # (made from scratch: hodlib/scriptenemies.py)
        from . import scriptenemies
        return scriptenemies.finalize_mod(dst, pkg, k, e, kit, taken, content_dir)
    name = kit["local"]
    if kit["enemy"]:   # (its name was picked so that nothing here has it: an enemy installed since may)
        who = [m[0] for m in _modules_named(name, dst, content_dir) if not _is_mod_enemy(m[0], name, kit["enemy"])]
        if who:
            raise CustomEnemyError("%s: %s has an enemy module of the same name (%s): press Apply in the Mod Loader, "
                                   "which gives this one another, then install the level again" % (
                                       e["name"], os.path.basename(who[0]), name))
    else:
        _module_clash(e["name"], name, kit["image_base"], dst, content_dir)
    # (a case flip per package and copy, or any name: the same module runs each)
    game_name, runs = record_name_for(e["name"], pkg, e["id"], name, lambda: variant_name(name, pkg, j), taken)
    r, _dlc, _ = base_record_at(kit["template"], folders)   # (the template's row: what the module was cloned from)
    taken[fnv1(game_name)] = game_name
    r = bytearray(r)
    gi = record_index(pkg, k)   # (None past the 10th: OpenHoD numbers it itself)
    stats = dict(kit["stats"])
    stats.update({key: e[key] for key in list(FIELDS) + ["resist"] if key in e})   # (the level's own win)
    for key, (o, fmt) in FIELDS.items():
        if key in stats:
            struct.pack_into(fmt, r, o, stats[key])
    if "resist" in stats:
        struct.pack_into(">%dh" % RESIST[1], r, RESIST[0], *stats["resist"])
    struct.pack_into(">H", r, 0x2A, k)
    struct.pack_into(">H", r, 0x4E, compendium_number(pkg, k))
    r[0x50:0x60] = game_name.encode("ascii").ljust(16, b"\0")
    # its module (the kit's XEX, its own name inside, as a clone's) and its host library (enemyproxy registers it)
    os.makedirs(os.path.join(dst, "dll", "enemy"), exist_ok=True)
    if not kit["official"]:
        shutil.copyfile(kit["module"], os.path.join(dst, "dll", "enemy", runs.get("runs", game_name) + ".dll"))
    for prof, pd in kit["profiles"].items():
        t = os.path.join(dst, MODULES_DIR, prof)
        os.makedirs(t, exist_ok=True)
        for f in (modulelib.module_file(name), "%s.%s.json" % (name, prof)):
            shutil.copyfile(os.path.join(pd, f), os.path.join(t, f))
    for folder, src in kit["sprites"].items():
        t = os.path.join(dst, "data", "enemy", folder)
        shutil.rmtree(t, ignore_errors=True)
        shutil.copytree(src, t)
    same_name, cues = _same_sprite_names(os.path.join(dst, "data", "enemy"), set(kit["sprites"])), []
    if kit["official"]:
        paths = _official_art(dst, kit, name, _dlc)
    if kit["voice_files"]:
        os.makedirs(os.path.join(dst, "data", "sound"), exist_ok=True)
        for p in kit["voice_files"]:
            to = os.path.join(dst, "data", "sound", os.path.basename(p))
            if os.path.isfile(to) and _file_sha(to) != _file_sha(p):   # (an enemy before it: finalize took older ones away)
                same_name.append(os.path.basename(p))
                continue
            shutil.copyfile(p, to)
        cues = voice_clashes(os.path.join(dst, "data", "sound"), kit["voice_files"], official_sounds(folders, game_data))
    pictured = False
    if e["bestiary"]:
        custom = e.get("portrait") and os.path.join(dst, "data", "enemy", "custom", e["portrait"])
        pic = custom if custom and os.path.exists(custom) else kit["portrait"]
        if pic:
            _write_portrait(dst, pkg, k, _portrait(None, None, pic))
            pictured = True
    struct.pack_into(">H", r, 0x4C, 1 if pictured else 0)
    title = kit["title"] if e["name"] == kit["name"] else e["name"]   # (no name of its own: the mod's)
    desc = e["desc"] or kit["desc"]
    o = {"id": e["id"], "name": title, "game_name": game_name, "index": gi, "base": e["base"], "clone": True,
         "mod": kit["mod"], "module": name, **({"enemy": kit["enemy"]} if kit["enemy"] else {}), **runs,
         **({"official": True, "template": kit["template"], "paths": paths, **({"boss": True} if kit["boss"] else {})} if kit["official"] else {})}   # (enemy: its
    # module runs at any address and "module" is this PC's own name for it: shared_files, refresh_mod_hosts)
    _overflow_entry(o, pkg, k)
    if same_name:
        o["note"] = ("%s: another enemy of this level has other files of the same name (%s). The game tells them apart by the name only, "
                     "so one of the two looks or sounds like the other: their mods' authors have to rename them" % (
                         title, ", ".join(sorted(set(same_name), key=str.lower)[:4])))
    if cues:
        o["note"] = "\n".join(([o["note"]] if o.get("note") else []) + ["%s: %s" % (title, t) for t in cues])
    return r, o, title, desc


def official_sounds(folders, game_data=None):
    """{small-letter name: path} of the enemies' voice banks of the game and its official DLC."""
    from .gamepaths import OFFICIAL_NAMES
    out = {}
    for d in ([os.path.join(game_data, "data", "sound")] if game_data else []) + [os.path.join(f, "data", "sound") for n, f in sorted(folders.items()) if n in OFFICIAL_NAMES]:
        for f in sorted(os.listdir(d)) if os.path.isdir(d) else []:
            if re.match(r"VXJ?_ENEMY_.*\.xsb$", f, re.I):
                out.setdefault(f.lower(), os.path.join(d, f))
    return out


def _cues(path):
    """The small-letter cue names of a sound bank; none of one that can't be read."""
    from . import xact
    try:
        with open(path, "rb") as f:
            return {c.name.lower() for c in xact.read_soundbank(f.read(), check_crc=False).cues}
    except Exception:  # noqa: BLE001  (a bank from outside, damaged: the game says nothing with it, nor do we)
        return set()


def voice_clashes(sound_dir, mine, official):
    """[text] of what a mod enemy's voice bank files `mine` share with the banks that play beside them: those of the level's
    other enemies (sound_dir) and the game's own (`official`: official_sounds). The game finds a bank by its name and a cue by
    its name in every loaded bank, the first one's (B-tools-enemy-voice-bank-same-name)."""
    out, own, told = [], {os.path.basename(p).lower() for p in mine}, set()   # (told: once for a bank and its Japanese twin)

    def say(key, text):
        if key not in told:
            told.add(key)
            out.append(text)
    for p in sorted(mine, key=lambda p: os.path.basename(p).upper().startswith("VXJ_")):
        name = os.path.basename(p)
        if not name.lower().endswith(".xsb"):
            continue
        game = official.get(name.lower())
        if game and _file_sha(game) != _file_sha(p):
            say(("name", name.lower().replace("vxj_", "vx_", 1)), "its voice bank %s has the name of one of the game's own, so one of the two enemies may have the other's voice or none: "
                       "the mod's author has to rename it" % name[:-4])
        cues, ja = _cues(p), name.upper().startswith("VXJ_")
        others = {f.lower(): os.path.join(sound_dir, f) for f in (sorted(os.listdir(sound_dir)) if os.path.isdir(sound_dir) else [])}
        for f, q in sorted(dict(official, **others).items()):
            if f in own or not re.match(r"vxj?_enemy_.*\.xsb$", f) or f.startswith("vxj_") != ja:   # (the two languages are never loaded together)
                continue
            both = sorted(cues & _cues(q))
            if both:
                say(tuple(x.replace("vxj_", "vx_", 1) for x in (name.lower(), f)), "its voice bank %s and %s both have a sound called %s: where both enemies are in a stage the game plays only one bank's. "
                           "The mod's author has to rename its sounds" % (name[:-4], os.path.basename(q)[:-4], both[0].upper()))
    return out[:3]


def _same_sprite_names(enemy_dir, mine):
    """The sprite files in the folders `mine` of a level's data/enemy that another folder there has with other bytes: the game
    keeps sprites, pages and palettes by the bare file name (B-tools-format1-sprite-names)."""
    here, out = {}, []
    for own in (False, True):
        for d in sorted(os.listdir(enemy_dir)):
            if (d in mine) != own or not re.match(r"DLL_", d, re.I) or not os.path.isdir(os.path.join(enemy_dir, d)):
                continue
            for f in sorted(os.listdir(os.path.join(enemy_dir, d))):
                p = os.path.join(enemy_dir, d, f)
                if not f.lower().endswith((".opd", ".csr", ".col")):
                    continue
                if not own:
                    here.setdefault(f.lower(), p)
                elif f.lower() in here and _file_sha(here[f.lower()]) != _file_sha(p):
                    out.append(f)
    return out


def _overflow_entry(o, pkg, k):
    """An installed entry of a record past the package's 10th: no index (the fork gives it one per run; identity.json
    numbers and save remaps skip it), its slot and its picture's number instead."""
    if k >= MAX_ENEMIES:
        o.pop("index", None)
        o["slot"] = k
        o["portrait_number"] = portrait_number(pkg, k)
        o["portrait_own"] = own_portrait_number(pkg, k)
    return o


def entry_portrait_numbers(o):
    """The picture numbers (enemy_%03d.dds) of an installed entry: its index, or past the 10th its portrait_number and
    portrait_own (none in a level installed before there was one)."""
    return [n for n in (o.get("portrait_number", o.get("index")), o.get("portrait_own"))
            if isinstance(n, int) and not isinstance(n, bool)]


def _file_sha(path):
    import hashlib
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _swap(tmp, p, tries=20):
    """os.replace, retried for a moment (as enemyproxy._atomic_text): on Windows a file a virus scanner, the indexer or
    OneDrive holds open for a moment can't be replaced until it lets go."""
    for i in range(tries):
        try:
            return os.replace(tmp, p)
        except PermissionError:
            if i == tries - 1:
                raise
            time.sleep(0.05)


def _refresh_mod_art(dst, name, kit, pictures, late, others=()):
    """An installed level's copies of a mod enemy's art (its sprite folders, voice bank files and the Compendium
    pictures that are the kit's own) made the kit's again where they differ (by SHA-256), each through a temp name
    (_swap). Files the kit's sprite folders no longer have go in `late`: the level's old module may name them, so
    refresh_mod_hosts removes them once the new one is in. Art carries no code, so nothing needs letting
    in. A level installed before a mod's art was fixed (the Skeleton Bomber drawn into the floor, 2026-11-25) then shows
    the fix without a reinstall. -> (whether anything changed, whether every sprite file is the kit's now). A file that
    can't be replaced this moment stays old until the next look tries again."""
    jobs, sprites_in = [], True   # (bytes or source path, destination)
    for folder, src in sorted(kit["sprites"].items()):
        t = os.path.join(dst, "data", "enemy", folder)
        try:   # (a folder the kit added since the install: _finalize_mod copies every kit folder, so it's made here;
            #     only the last level, so a level folder being installed or removed is never made again)
            if not os.path.isdir(t):
                os.mkdir(t)
            want = {f for f in os.listdir(src) if os.path.isfile(os.path.join(src, f))}
            for f in sorted(want):
                p = os.path.join(t, f)
                if not os.path.isfile(p) or _file_sha(p) != _file_sha(os.path.join(src, f)):
                    jobs.append((os.path.join(src, f), p))
            keep = {os.path.normcase(f) for f in want}   # (Windows names ignore case, as cotmkit.write_kit compares)
            for f in sorted(os.listdir(t)):   # (art the kit dropped)
                if os.path.normcase(f) not in keep and os.path.isfile(os.path.join(t, f)):
                    late.append(os.path.join(t, f))
        except OSError:
            sprites_in = False
            continue
    sprite_jobs = len(jobs)
    for src in kit["voice_files"] or []:
        if os.path.basename(src).lower() in others:   # (an enemy before it in the level has a bank of this name: _finalize_mod)
            continue
        p = os.path.join(dst, "data", "sound", os.path.basename(src))
        try:
            if not os.path.isdir(os.path.dirname(p)):
                os.mkdir(os.path.dirname(p))   # (data/ itself exists in a live level: its recipe is under it)
            if not os.path.isfile(p) or _file_sha(p) != _file_sha(src):
                jobs.append((src, p))
        except OSError:
            continue
    if pictures and kit["portrait"]:
        try:
            pic = _portrait(None, None, kit["portrait"])
        except (OSError, CustomEnemyError, ValueError):
            pic = None
        for gi in pictures:
            p = os.path.join(dst, "data", "enemy", "dictionary", "enemy_%03d.dds" % gi)
            try:
                if pic is not None and os.path.isfile(p):
                    with open(p, "rb") as f:
                        if f.read() != pic:
                            jobs.append((pic, p))
            except OSError:
                continue
    changed = False
    for i, (src, p) in enumerate(jobs):
        try:
            tmp = "%s.%s.tmp" % (p, os.urandom(4).hex())
            try:
                if isinstance(src, bytes):
                    with open(tmp, "wb") as f:
                        f.write(src)
                else:
                    shutil.copyfile(src, tmp)
                _swap(tmp, p)
            finally:
                if os.path.exists(tmp):
                    try:
                        os.remove(tmp)
                    except OSError:
                        pass
            changed = True
        except OSError:   # (the next look tries again)
            sprites_in = sprites_in and i >= sprite_jobs
    return changed, sprites_in


def refresh_mod_hosts(content_dir, store=None, builtin_dir=None, failed=None, stale=None):
    """Installed levels' copies of their mod enemies' files brought up to date with the kit on this PC (a level keeps
    copies: _finalize_mod): after the mod's build makes a module's host library again (a new mod version, module code or
    game runtime), a level installed before would keep running the old one. For every package in content_dir whose
    installed recipe lists mod enemies, each module whose kit reads (read_mod_enemy) at the guest address of the
    level's copy: the host library and its description (hodmods/<profile>/) and the module under each of its game
    names (dll/enemy/<game name>.dll) copied from the kit where they differ, and its art (_refresh_mod_art: sprite
    folders, voice files, the kit's Compendium pictures) likewise (by SHA-256; libraries and modules through
    temp names, the description last, as cotmkit.place; each swap retried for a moment). A new library is let in
    (enemyproxy.approve_files) only in place of one that was, before it replaces it. A description lost (an interrupted refresh) is written again when the library is the kit's;
    module copies are retried while a library here is the kit's. A kit that doesn't read, or was made for another
    address, leaves the level as it is (its Play or a reinstall says why). For a module that runs at any address the
    enemy's UUID and the module's name here decide instead of the address, and the enemy is found by that UUID, whatever
    its mod calls it now: `stale` (a list) gets (package folder, the
    enemy's title) of each copy from before the kit had that form (or since it lost it), or under a name the module no
    longer has here, or of an enemy its mod no longer has: its level has to be installed again (until then it runs as it
    was, without the mod's script).
    -> [(package folder, module name)] refreshed; `failed` (a list) gets (package folder, module name, why) for each
    level whose files were left half swapped (the module and its host library may not match: not to be played until
    a refresh ends). The game must not be running (the caller checks)."""
    from . import enemyproxy, levelrefs
    out, kits, bases = [], kit_mods(builtin_dir), kit_enemy_bases(builtin_dir)
    try:
        names = sorted(os.listdir(content_dir))
    except OSError:
        return out
    for d in names:
        dst = os.path.join(content_dir, d)
        if d.endswith((".old", ".tmp")) or not os.path.isfile(os.path.join(dst, *RECIPE.split("/"))):
            continue
        try:
            with open(os.path.join(dst, *RECIPE.split("/")), encoding="utf-8") as f:
                rec = safejson.load(f)
            inst = (rec.get("installed") or {}).get("enemies") or []
            own = {e["id"]: e for e in (rec.get("enemies") if isinstance(rec.get("enemies"), list) else [])
                   if isinstance(e, dict) and isinstance(e.get("id"), str)}
        except (OSError, ValueError, AttributeError, TypeError, RecursionError):
            continue
        def base_of(o):
            """The base of an installed entry's enemy here: by its UUID (an entry from before the kit had no slots: its
            enemy's reference in the recipe), else as the level was installed; None: its mod has no such enemy."""
            e = own.get(o["id"]) if isinstance(o.get("id"), str) else None
            ref = e.get("enemy") if e else None
            eu = o.get("enemy") or (ref.get("uuid") if isinstance(ref, dict) else None)
            if isinstance(eu, str) and eu in bases:
                return bases[eu]
            mod_id, name = mod_base_parts(o["base"])
            mod = kits.get(mod_id)
            if not (mod and mod["uuid"] and own_names(mod)):
                return o["base"]
            if not isinstance(eu, str):   # (named by its mod's id only: the name may be one the mod had before)
                return o["base"] if name in mod["names"] else levelrefs.moved_enemy(o["base"], kits)
            return None
        old_art = []   # (module name, the kit's module, the level's game names for it, sprite files the kit no longer has)
        games = {}   # module name -> (its kit base, the level's game names for it, the enemy's UUID as installed)
        pics = {}    # kit base -> [Compendium index of each copy that shows the kit's picture]
        for o in inst if isinstance(inst, list) else []:
            if isinstance(o, dict) and is_mod_base(o.get("base")) and entry_portrait_numbers(o):
                e = own.get(o["id"]) if isinstance(o.get("id"), str) else None
                if e is not None and e.get("bestiary", True) and not e.get("portrait"):   # (no entry: left alone)   # (a level's own picture stays its own)
                    pics.setdefault(base_of(o), []).extend(entry_portrait_numbers(o))
        for o in inst if isinstance(inst, list) else []:
            if not isinstance(o, dict) or not is_mod_base(o.get("base")) or not isinstance(o.get("game_name"), str):
                continue
            name = o["module"] if o.get("enemy") and isinstance(o.get("module"), str) else mod_base_parts(o["base"])[1]
            at = o["runs"] if isinstance(o.get("runs"), str) else o["game_name"]   # (its module's file in dll/enemy)
            base = base_of(o)
            if base is None:
                if stale is not None:
                    title = str((own.get(o.get("id")) or {}).get("name") or mod_base_parts(o["base"])[1])
                    if (dst, title) not in stale:
                        stale.append((dst, title))
                continue
            if o.get("script"):   # (made from scratch: the level holds it as its mod had it when the level was installed)
                try:
                    now = read_mod_enemy(base, store, builtin_dir, need_module=False)
                except CustomEnemyError:
                    continue
                if stale is not None and now.get("sha") != o.get("kit_sha"):
                    stale.append((dst, now["title"]))
                continue
            if at.lower() != name.lower() or not re.fullmatch(r"DLL_[A-Za-z0-9]{5}", at):
                continue   # (a case flip of the module's own name, nothing else)
            files = games.setdefault(name, (base, [], o.get("enemy")))[1]
            if at not in files:   # (any_names: one file for all the copies)
                files.append(at)
        voice_of = {}   # ({a voice bank file: the first module of the level that brings it})
        for name, (base, _names, _enemy) in games.items():
            try:
                for p in read_mod_enemy(base, store, builtin_dir)["voice_files"] or []:
                    voice_of.setdefault(os.path.basename(p).lower(), name)
            except CustomEnemyError:
                continue
        for name, (base, game_names, enemy) in sorted(games.items()):
            try:
                kit = read_mod_enemy(base, store, builtin_dir)
            except CustomEnemyError:
                continue
            if enemy != kit["enemy"] or name != kit["local"]:
                if stale is not None:
                    stale.append((dst, kit["title"]))
                continue
            late = []
            art, sprites_in = _refresh_mod_art(dst, name, kit, pics.get(base, []), late, {f for f, n in voice_of.items() if n != name})   # (sprites, voice, picture: no code)
            if art:
                out.append((dst, name))
            if not sprites_in:   # (a new module could name a sprite that isn't there: the level stays as it was)
                continue
            if kit["official"]:   # (no code of its own: a level from before keeps its module, which nothing runs)
                continue
            old_art.append((name, kit["module"], game_names, late))
            libs, descs, current, foreign = [], [], False, False   # (library copies, descriptions, as below)
            for prof, pd in sorted(kit["profiles"].items()):
                t = os.path.join(dst, MODULES_DIR, prof)
                jp, lib = os.path.join(t, "%s.%s.json" % (name, prof)), os.path.join(t, modulelib.module_file(name))
                kjp, klib = os.path.join(pd, "%s.%s.json" % (name, prof)), os.path.join(pd, modulelib.module_file(name))
                try:
                    ksha = _file_sha(klib)
                    if not os.path.exists(jp):   # (an interrupted refresh: the library is the kit's, its description lost)
                        if os.path.isfile(kjp) and os.path.isfile(lib) and _file_sha(lib) == ksha:
                            descs.append((kjp, jp))
                            current = True
                        continue
                    with open(jp, encoding="utf-8") as f:
                        if int(str(safejson.load(f).get("image_base", "")), 16) != kit["image_base"]:
                            foreign = True
                            continue   # (installed for another address: only a reinstall can move it)
                    old = _file_sha(lib)
                    current = True
                    if old == ksha:
                        if _file_sha(jp) != _file_sha(kjp):
                            descs.append((kjp, jp))
                        continue
                except (OSError, ValueError, TypeError, AttributeError, RecursionError):
                    continue   # (no copy for this profile, or a damaged one: the level's install made none)
                libs.append((klib, lib, old in enemyproxy.approved()))
                descs.append((kjp, jp))
            mods = []   # (the module under each game name, once a library here is the kit's: also when only it differs)
            if current and not foreign:
                for g in game_names:
                    gp = os.path.join(dst, "dll", "enemy", g + ".dll")
                    try:
                        if os.path.isfile(gp) and _file_sha(gp) != _file_sha(kit["module"]):
                            mods.append(gp)
                    except OSError:
                        continue
            if not (libs or descs or mods):
                continue
            # libraries and modules copied to temp names first, then swapped in and let in; the descriptions last
            # (never a new description paired with an old library; a copy that fails replaces nothing)
            staged = []
            try:
                try:
                    for src, p in [(k, lp) for k, lp, _ in libs] + [(kit["module"], gp) for gp in mods] + descs:
                        tmp = "%s.%s.tmp" % (p, os.urandom(4).hex())
                        staged.append((tmp, p))
                        shutil.copyfile(src, tmp)
                    # the new libraries let in before they replace ones that were (the staged bytes, under the
                    # library's own name): an approval that fails replaces nothing, so the next refresh asks again
                    let_in = [(tmp, p) for (tmp, p), (_, _, was_in) in zip(staged, libs) if was_in]
                    if let_in:
                        enemyproxy.approve_files([t for t, _ in let_in], names=[os.path.basename(p) for _, p in let_in])
                except OSError:
                    continue   # (nothing replaced: the level keeps its copies, the next refresh tries again)
                try:
                    for tmp, p in staged:   # (libraries, modules, then the descriptions last)
                        _swap(tmp, p)
                except OSError as e:   # (some swapped, some not: the level is half old, half new until a refresh ends)
                    if failed is not None:
                        failed.append((dst, name, "%s could not be replaced (%s)" % (os.path.basename(p), e)))
                    continue   # (the rest still refresh; the next look tries again)
            finally:
                for tmp, _ in staged:
                    if os.path.exists(tmp):
                        try:
                            os.remove(tmp)
                        except OSError:
                            pass
            out.append((dst, name))
        for name, module, game_names, late in old_art:   # (only once no module here is an older one, which may name them)
            try:
                mine = [os.path.join(dst, "dll", "enemy", g + ".dll") for g in game_names] if late else []
                if any(os.path.isfile(p) and _file_sha(p) != _file_sha(module) for p in mine):
                    continue
                for p in late:
                    os.remove(p)
                    out.append((dst, name))
            except OSError:
                continue   # (the next look tries again)
    return list(dict.fromkeys(out))   # (a module whose art and code both changed, once)


def _finalize(dst, pkg, content_dir, game_data=None):
    """Make a built package's custom enemies real for package `pkg`: their records, the base DLLs under their names,
    the sprite folders (recoloured), bestiary portraits and names, and their names in the set files. Returns
    [{id, name, game_name, index}] (empty when the package has no custom enemies)."""
    path = os.path.join(dst, *RECIPE.split("/"))
    if not os.path.exists(path):
        return []
    try:   # (Infinity / NaN are not numbers a recipe can hold)
        with open(path, encoding="utf-8") as f:   # (closed at once: an error must not keep the folder busy on Windows)
            try:
                recipe = safejson.check_depth(json.load(f, parse_constant=_no_constant))
            except RecursionError:
                raise ValueError("nested too deep to read")
    except ValueError as e:
        raise CustomEnemyError("damaged custom enemy data (%s)" % e)
    if not isinstance(recipe, dict):
        raise CustomEnemyError("damaged custom enemy data (the recipe is not an object)")
    enemies, art = check_project({"custom_enemies": recipe.get("enemies"), "enemy_art": recipe.get("art")})
    from . import levelrefs
    levelrefs.resolve_mod_enemies({"custom_enemies": enemies}, strict=False)   # (a file from before its mod gave its enemies other names)
    if not can_hold(pkg):
        raise CustomEnemyError("this level has custom enemies, which only packages %s can hold (not %d)"
                               % (packages_text(), pkg))
    # (a package installed before, repacked and installed again: its earlier files go, its earlier names map back)
    inst = recipe.get("installed") if isinstance(recipe.get("installed"), dict) else {}
    earlier = {str(o.get("game_name")): k for k, o in enumerate(inst.get("enemies") or []) if isinstance(o, dict)}
    for sub in (("dll", "enemy"), ("data", "enemy", "dictionary")):
        shutil.rmtree(os.path.join(dst, *sub), ignore_errors=True)
    from . import scriptenemies
    if os.path.exists(os.path.join(dst, scriptenemies.FILE)):   # (made again: what an install of its enemies says of them)
        os.remove(os.path.join(dst, scriptenemies.FILE))
    if isinstance(inst.get("enemies"), list) and any(isinstance(o, dict) and o.get("own_name") and o.get("own") for o in inst["enemies"]):
        _ownkind().restore_names(dst, inst["enemies"])   # (an own enemy's name of this PC's own: picked again below)
    opd_dir = os.path.join(dst, "data", "opd", "enemy")
    for f in os.listdir(opd_dir) if os.path.isdir(opd_dir) else []:   # (base-game copies' sprite folders: made again)
        if BASE_GAME_FOLDER_RE.match("data/opd/enemy/" + f):
            shutil.rmtree(os.path.join(opd_dir, f), ignore_errors=True)
    sound_dir = os.path.join(dst, "data", "sound")
    for f in os.listdir(sound_dir) if os.path.isdir(sound_dir) else []:
        if generated("data/sound/" + f):
            os.remove(os.path.join(sound_dir, f))
    mods_dir, mod_modules = os.path.join(dst, MODULES_DIR), package_mod_modules(dst)
    for prof in os.listdir(mods_dir) if os.path.isdir(mods_dir) else []:   # (mod enemies' host libraries: made again)
        pd = os.path.join(mods_dir, prof)
        for f in os.listdir(pd) if os.path.isdir(pd) else []:
            if _mod_module_file("%s/%s/%s" % (MODULES_DIR, prof, f), mod_modules):
                os.remove(os.path.join(pd, f))
    enemy_dir = os.path.join(dst, "data", "enemy")
    for f in os.listdir(enemy_dir) if os.path.isdir(enemy_dir) else []:
        if re.match(r"EnemyParam%s\.dat$" % pkgnum.NUM, f, re.I):
            os.remove(os.path.join(enemy_dir, f))
        elif os.path.isdir(os.path.join(enemy_dir, f)) and generated("data/enemy/%s/x" % f):   # (copied again below; an old
            shutil.rmtree(os.path.join(enemy_dir, f), ignore_errors=True)   # one would count as another enemy's sprites)
    if not enemies:
        return []
    folders = package_folders(content_dir)
    taken = {}   # name hashes of every other package's enemies: a clash would hand our type to theirs
    from . import library
    for n, folder in folders.items():   # (the package this one replaces, at the same number, does not count)
        if n == pkg or os.path.normcase(os.path.abspath(folder)) == os.path.normcase(os.path.abspath(dst)):
            continue
        p = os.path.join(folder, "data", "enemy", "EnemyParam%02d.dat" % n)
        if os.path.exists(p):
            for r in read_records(p):
                taken[fnv1(record_name(r))] = record_name(r)
    base_params = os.path.join(game_data or library.GAME_DATA, "data", "enemy", "EnemyParam.dat")
    if os.path.exists(base_params):
        for r in read_records(base_params):
            taken[fnv1(record_name(r))] = record_name(r)
    for n in CLASS_NAMES:   # (the exe's classes: the game finds a type by the name's hash there first)
        taken.setdefault(fnv1(n), n)
    records, out, per_base, copied, voiced = [], [], {}, set(), set()
    from . import dlccopies
    stock = dlccopies.placed_in(dst)   # (the official DLC enemies its stages place)
    both = dlccopies.clash(enemies, stock)
    if both:
        raise CustomEnemyError("a level can't have two different ones of these big DLC bosses, copies in game mods counted (the game loads them at one "
                               "address): %s. Take one out" % " and ".join(both))
    dlc_bases, dlc_sets = {}, {}   # (base: dlc_sprite_set's (stock main .opd, own main .opd) or None; its made sets)
    names, descs = [], []
    pages_dir = os.path.join(dst, *PAGES_DIR.split("/"))
    if len(enemies) > MAX_ENEMIES:   # (past 10 only on OpenHoD; placeholders() put the stock-place ones first)
        cap = max_enemies()
        if len(enemies) > cap:
            raise CustomEnemyError("this level has %d custom enemies: a package holds %d on this game%s" % (
                len(enemies), cap, " (more on an OpenHoD build)" if cap == MAX_ENEMIES else ""))
        late = [e["name"] for e in enemies[MAX_ENEMIES:] if needs_stock_slot(e, art)]
        if late:
            raise CustomEnemyError("%s must be among the level's first %d custom enemies (made from a base-game enemy "
                                   "or a recoloured DLC enemy): build the level again" % (late[0], MAX_ENEMIES))
    names_here = {(e.get("clone") or e.get("own"))["name"].lower() for e in enemies if e.get("clone") or e.get("own")}
    for k, e in enumerate(enemies):
        if e.get("own"):   # made from scratch: every file is the package's own (hodlib/scratch/ownkind.py)
            ownkind = _ownkind()
            if scriptenemies.def_of(e):   # (as data and script: hodlib/scriptenemies.py)
                r, o = scriptenemies.finalize_one(dst, pkg, k, e, taken, content_dir, game_data)
            else:
                r, o = ownkind.finalize_one(dst, pkg, k, e, taken, content_dir, game_data,
                                        names_here - {e["own"]["name"].lower()})
            names_here.add(str(o.get("module") or e["own"]["name"]).lower())
            records.append(r)
            names.append(e["name"])
            descs.append(e["desc"])
            out.append(o)
            continue
        if is_mod_base(e["base"]):   # an enemy a built-in game mod brings: from the mod's kit on this PC
            j = per_base.get(e["base"], 0)
            per_base[e["base"]] = j + 1
            r, o, title, desc = _finalize_mod(dst, pkg, k, e, j, folders, taken, content_dir, game_data or library.GAME_DATA)
            records.append(r)
            names.append(title)
            descs.append(desc)
            out.append(o)
            continue
        base = e["base"]
        clone = e.get("clone")
        bg = base in BASE_GAME   # (a base-game class: data only, run by the HoD proxy's class-map entry)
        runs = {}
        if bg:
            game_name = basegame_name(base, pkg, k)
            if fnv1(game_name) in taken:
                raise CustomEnemyError("%s: its game name %s clashes with %s (pick another package)" % (
                    e["name"], game_name, taken[fnv1(game_name)]))
        elif clone:   # its own module: a case flip of its own name per package (the module is the same for all flips)
            direct = dlccopies.supported() and dlccopies.on_official(e, enemies, stock)   # (it runs on the official module)
            for prof in ("dojutsu", "harmonyrecomp", "hodfork"):   # (this package's own modules: built for this clone's address)
                jp = os.path.join(dst, MODULES_DIR, prof, "%s.%s.json" % (clone["name"], prof))
                if os.path.exists(jp):
                    try:
                        mine = safejson.load(open(jp, encoding="utf-8"))
                        ok = int(str(mine.get("image_base", "")), 16) == clone_base(clone)
                        sized = float(mine.get("scale") or 1.0) == float((e.get("art") or {}).get("scale") or 1.0)
                    except (OSError, ValueError, TypeError, AttributeError, RecursionError):
                        ok = sized = False
                    if ok and not sized:   # (its engine's body boxes were built for another size)
                        raise CustomEnemyError("%s: its enemy module for %s was built for another size: its author "
                                               "must build it again" % (e["name"], prof))
                    if not ok:
                        raise CustomEnemyError("%s: its enemy module for %s was built for another guest address: "
                                               "its author must build it again" % (e["name"], prof))
            own_name = local_name(e, pkg, dst, content_dir, folders, names_here - {clone["name"].lower()}, taken)
            renamed = clone["name"] if own_name != clone["name"] else None
            if renamed:   # (its module's name is this PC's own: saves and the Compendium go by uuid)
                rename_module(dst, clone["name"], own_name)
                names_here.add(own_name.lower())
                for x in recipe["enemies"]:
                    if isinstance(x, dict) and x.get("id") == e["id"]:
                        x["clone"] = dict(x["clone"], name=own_name)
                clone = e["clone"] = dict(clone, name=own_name)
            # (another installed level's module at the same guest address: one would not load)
            if not direct:
                _module_clash(e["name"], clone["name"], clone_base(clone), dst, content_dir)
            game_name, runs = record_name_for(e["name"], pkg, e["id"], clone["name"],
                                              lambda: clone_game_name(clone["name"], pkg), taken)
        else:
            j = per_base.get(base, 0)
            per_base[base] = j + 1
            game_name, runs = record_name_for(e["name"], pkg, e["id"], base, lambda: variant_name(base, pkg, j), taken)
        module_file = runs.get("runs", game_name) + ".dll"   # (any_names: the module once, under its own name)
        # (its sound bank's: as every game has it; a clone without a case flip, from its record's name)
        tag_name = runs.get("flip") or game_name[:9] if clone else game_name
        if bg:   # (the game's own record; no DLC folder)
            r, base_index = basegame_record(base, game_data, folders)
            dlc = None
        else:
            r, dlc, base_index = base_record_at(base, folders)
        taken[fnv1(game_name)] = game_name   # (two of this package's own names may not clash either)
        r = bytearray(r)
        gi = record_index(pkg, k)   # (None past the 10th: OpenHoD numbers it itself)
        own_values = base not in BASE_GAME_BASE_STATS   # (Dracula's copies: the base's values, which the forms keep)
        for key, (o, fmt) in FIELDS.items():
            if key in e and own_values:
                struct.pack_into(fmt, r, o, e[key])
        if "resist" in e and own_values:
            struct.pack_into(">%dh" % RESIST[1], r, RESIST[0], *e["resist"])
        # +0 (an enemy id, dense: Legend of Fuma uses 109-119) stays the base's: nothing found reads it, and a number
        # past the official ones could overrun a table sized for them. +0x4E is only the "No." the Monster Compendium
        # prints (sub_823F82A0 is its one reader): numbers after the official 52-92, one per package slot.
        struct.pack_into(">H", r, 0x2A, k)                       # its bestiary text: entry k of this package's text
        struct.pack_into(">H", r, 0x4E, compendium_number(pkg, k))
        r[0x50:0x60] = game_name.encode("ascii").ljust(16, b"\0")
        records.append(r)
        sprites = None
        if bg and e.get("art"):   # its own sprite folder: the class's from the player's game, recoloured (the proxy draws it)
            src = basegame_art_dir(base, game_data)
            if not src or not os.path.isdir(src):
                raise CustomEnemyError("%s: the game's sprite folder for %s is missing" % (e["name"], base))
            sprites = basegame_folder(game_name)
            t = os.path.join(dst, "data", "opd", "enemy", sprites)
            shutil.rmtree(t, ignore_errors=True)
            shutil.copytree(src, t)
            if not basegame_has_main_opd(t, base):   # (the proxy loads only this file: without it the copy is invisible)
                shutil.rmtree(t, ignore_errors=True)
                raise CustomEnemyError("%s: the game's sprite folder for %s has no %s" % (e["name"], base, basegame_main_opd(base)))
            a = e["art"]
            main = main_col(t)
            for f in own_cols(t):
                p = os.path.join(t, f)
                data = open(p, "rb").read()
                saveio.write_new(p, recolor_col(data, a, overrides=f == main, mirror=BASE_GAME_PAL_MIRROR.get(base)))
            if a.get("pages"):
                from . import spritepages
                try:
                    spritepages.apply_pages(t, a["pages"], pages_dir)
                except (spritepages.PageError, OSError) as ex:
                    raise CustomEnemyError("%s: a repainted page could not be used (%s)" % (e["name"], ex))
            try:   # its files under names of its own: the game keys sprites by bare file name (rename_copy_sprites)
                sprite_opd = rename_copy_sprites(t, base, sprite_code(pkg, k))
                if a.get("scale"):   # its size: the renamed main set rewritten (after the colours and the renaming)
                    scale_own_set(t, sprite_opd, a["scale"])
            except (CustomEnemyError, OSError, UnicodeError) as ex:   # (a locked file, a non-ASCII name: the half-renamed folder goes, never installed)
                shutil.rmtree(t, ignore_errors=True)
                raise CustomEnemyError("%s: its sprite files could not be renamed (%s)" % (e["name"], ex)
                                       if isinstance(ex, OSError) else "%s: %s" % (e["name"], ex))
        if not bg:   # (a base-game copy brings no code or voice: the exe's class runs it)
            # its code: the base's DLL under the new name (the runtime runs the base's recompiled code for it)
            src = os.path.join(dlc, "dll", "enemy", base + ".dll")
            if not os.path.exists(src):
                raise CustomEnemyError("%s: the DLC file %s is missing" % (e["name"], os.path.relpath(src, content_dir)))
            os.makedirs(os.path.join(dst, "dll", "enemy"), exist_ok=True)
            if clone and direct:   # (no code: the game runs the official module for it, hodlib/dlccopies.py; an AI must run there)
                from . import enemyai
                try:
                    dlccopies.describe(base, clone["name"], ai=e.get("ai"), sounds=[x["name"] for x in e.get("sounds") or []])
                except enemyai.ScriptError as ex:
                    raise CustomEnemyError("%s: its AI could not be put in (%s)" % (e["name"], ex))
            elif clone:   # the base's DLL moved to the clone's guest address, its name and sprite folder renamed
                xex = clone_image(base, clone["name"], clone_base(clone), src, e["name"], clone.get("boss"))
                if e.get("ai"):   # its own AI, compiled into the clone's AI area (the engine in its module runs it)
                    from . import enemyai, enemyclone
                    try:
                        _, _, blob = enemyai.check(e["ai"], base, [x["name"] for x in e.get("sounds") or []])
                        xex = enemyclone.write_ai(xex, e["ai"]["mode"], blob)
                    except (enemyai.ScriptError, enemyclone.CloneError) as ex:
                        raise CustomEnemyError("%s: its AI could not be put in (%s)" % (e["name"], ex))
                if e.get("gravity"):   # its own gravity, beside the AI in the AI area (the engine sets the stand-in's +232)
                    from . import enemyclone
                    try:
                        xex = enemyclone.write_gravity(xex, e["gravity"])
                    except enemyclone.CloneError as ex:
                        raise CustomEnemyError("%s: its gravity could not be put in (%s)" % (e["name"], ex))
                if e.get("sounds"):   # its own sounds: the bank's tag in the AI area (its module loads and plays them)
                    from . import enemyclone, enemysounds
                    try:
                        xex = enemyclone.write_sounds(xex, enemysounds.clone_tag(tag_name), len(e["sounds"]))
                    except (enemyclone.CloneError, enemysounds.SoundError) as ex:
                        raise CustomEnemyError("%s: its sounds could not be put in (%s)" % (e["name"], ex))
                saveio.write_new(os.path.join(dst, "dll", "enemy", module_file), xex)
            else:
                shutil.copyfile(src, os.path.join(dst, "dll", "enemy", module_file))
            # its sprites: the folders the DLL loads, its own recoloured (a clone's own folder is its own copy)
            for i, folder in enumerate(BASES[base][1]):
                own = clone and i == 0
                if folder in copied and not own:
                    continue
                s = os.path.join(dlc, "data", "enemy", folder)
                t = os.path.join(dst, "data", "enemy", clone["name"] if own else folder)   # (the path inside the clone's DLL)
                if not os.path.isdir(s):
                    raise CustomEnemyError("%s: the DLC folder %s is missing" % (e["name"], os.path.relpath(s, content_dir)))
                if own or i == 0:   # (a variant's folder: an earlier install's own-named set goes, dlc_sprite_set)
                    shutil.rmtree(t, ignore_errors=True)
                shutil.copytree(s, t, dirs_exist_ok=True)
                a = (e.get("art") if own else art.get(folder)) if i == 0 else None
                if a:
                    main = main_col(t)
                    for f in own_cols(t):
                        p = os.path.join(t, f)
                        data = open(p, "rb").read()
                        saveio.write_new(p, recolor_col(data, a, overrides=f == main))
                    if a.get("pages"):
                        from . import spritepages
                        try:
                            spritepages.apply_pages(t, a["pages"], pages_dir)
                        except (spritepages.PageError, OSError) as ex:
                            raise CustomEnemyError("%s: a repainted page could not be used (%s)" % (e["name"], ex))
                if own:   # (its files under the names its DLL now loads: clone_image, clone_sprite_name)
                    try:
                        from . import enemyclone
                        main = dlccopies.main_path(base)[1] if direct else clone_main_opd(enemyclone.unpack(src), folder)
                        own_main = rename_clone_sprites(t, clone["name"], main) if main else None
                        if (e.get("art") or {}).get("scale"):   # its size: the renamed main set rewritten
                            if not own_main:   # (stock names: the scaled set would share them with the stock enemy)
                                raise CustomEnemyError("its sprite files keep their stock names, so it can't have a size "
                                                       "of its own")
                            scale_own_set(t, own_main, e["art"]["scale"])
                    except (CustomEnemyError, OSError, UnicodeError, enemyclone.CloneError) as ex:
                        shutil.rmtree(t, ignore_errors=True)
                        raise CustomEnemyError("%s: its sprite files could not be renamed (%s)" % (e["name"], ex)
                                               if not isinstance(ex, CustomEnemyError) else "%s: %s" % (e["name"], ex))
                else:
                    copied.add(folder)
            folder0 = BASES[base][1][0]
            if not clone and art.get(folder0):   # a recoloured DLC variant: its main set under names of its own too
                if base not in dlc_bases:
                    dlc_bases[base] = dlc_sprite_set(os.path.join(dst, "data", "enemy", folder0), src, folder0,
                                                     sprite_code(pkg, k), e["name"], dlc_sets)
                dlc_set = dlc_bases[base]
            else:
                dlc_set = None
            # its voice (three bosses load their banks from their own package's data/sound)
            if base in VOICES and base not in voiced:
                for pre in ("VX_", "VXJ_"):
                    for ext in (".xsb", ".xwb"):
                        s = os.path.join(dlc, "data", "sound", pre + VOICES[base] + ext)
                        if os.path.exists(s):
                            os.makedirs(os.path.join(dst, "data", "sound"), exist_ok=True)
                            shutil.copyfile(s, os.path.join(dst, "data", "sound", pre + VOICES[base] + ext))
                voiced.add(base)
        sound_tag = None
        if e.get("sounds") and (bg or clone):   # its own sounds: its voice bank in data/sound (both languages)
            from . import enemysounds
            try:
                sound_tag = enemysounds.copy_tag(game_name) if bg else enemysounds.clone_tag(tag_name)
                files = enemysounds.bank_from_assets(sound_tag, e["sounds"], os.path.join(dst, *SOUNDS_DIR.split("/")))
            except enemysounds.SoundError as ex:
                raise CustomEnemyError("%s: its sounds could not be made into a bank (%s)" % (e["name"], ex))
            os.makedirs(os.path.join(dst, "data", "sound"), exist_ok=True)
            for f, blob in files.items():
                saveio.write_new(os.path.join(dst, "data", "sound", f), blob)
        # its bestiary portrait (the compendium lists records with +0x4C set and loads enemy_<index>.dds for them)
        pictured = False
        if e["bestiary"] and own_values:
            custom = e.get("portrait") and os.path.join(dst, "data", "enemy", "custom", e["portrait"])
            src_dds = basegame_portrait(base_index, game_data, base, folders) if bg else os.path.join(dlc, "data", "enemy", "dictionary", "enemy_%03d.dds" % base_index)
            if (custom and os.path.exists(custom)) or os.path.exists(src_dds):
                look = e.get("art") if bg or clone else art.get(BASES[base][1][0])
                _write_portrait(dst, pkg, k, _portrait(src_dds, look, custom if custom and os.path.exists(custom) else None))
                pictured = True
        struct.pack_into(">H", r, 0x4C, 1 if pictured else 0)
        names.append(e["name"])
        descs.append(e["desc"])
        out.append(_overflow_entry({"id": e["id"], "name": e["name"], "game_name": game_name, "index": gi,
                                    "base": base, "clone": bool(clone),
                                    **({"can_grab": e["can_grab"]} if e.get("can_grab") else {}),   # (enemygrab.py's type row)
                                    **({"own_name": renamed} if clone and renamed else {}), **runs}, pkg, k))   # (shared_files)
        if clone and direct:   # (its line in hodmods/baseclones.txt: hodlib/dlccopies.py)
            out[-1].update(official=True, paths=dlccopies.paths_of(base, clone["name"], dst), **({"tag": sound_tag} if sound_tag else {}))
        if bg:   # (enemyproxy places the HoD proxy for it, and writes its AI and sprites into hodmods/baseclones.txt)
            out[-1]["basegame"] = True
            if e.get("ai"):
                out[-1]["ai"] = e["ai"]["mode"]
            if sprites:
                out[-1]["sprites"] = sprites
                out[-1]["opd"] = sprite_opd   # (its main .opd's own name: the proxy's "opd" line)
            if e.get("gravity"):   # (its own gravity: a "gravity" line in hodmods/baseclones.txt)
                out[-1]["gravity"] = e["gravity"]
            for k in ("boss", "floor_break"):   # (its boss settings: "poke" lines in hodmods/baseclones.txt)
                if k in e:
                    out[-1][k] = e[k]
            if sound_tag:   # (its own sounds: a "sound" line in hodmods/baseclones.txt; the bank is in data/sound)
                out[-1]["sounds"] = len(e["sounds"])
        if not bg and dlc_set:   # (enemyproxy writes a "dlcopd" line for it into hodmods/baseclones.txt)
            out[-1].update(dlc_folder=BASES[base][1][0], dlc_main=dlc_set[0], dlc_opd=dlc_set[1])
        if e.get("ai_note"):   # (said to the person installing it: hodlib/enemyai.py strip_spawn)
            out[-1]["note"] = e["ai_note"]
    for o, e in zip(out, enemies):
        if e.get("same_as"):   # (the same enemy as another level's: forkids.derive tells the game)
            o["same_as"] = e["same_as"]["uuid"]
    write_records(os.path.join(dst, "data", "enemy", "EnemyParam%02d.dat" % pkg), records)
    # bestiary names and descriptions: text groups 9 and 10 of the package's text, entry k
    text_dir = os.path.join(dst, "data", "text")
    for lang in LANGS:
        p = os.path.join(text_dir, "textres%02d_%s.txrc" % (pkg, lang))
        if not os.path.exists(p):
            continue
        key, files = txrc.read(open(p, "rb").read())
        while len(files[0]) < 17:
            files[0].append([])
        files[0][9] = list(names)
        files[0][10] = list(descs)
        saveio.write_new(p, txrc.write(files, key=key))
    # the placed enemies' names
    by_placeholder = {PLACEHOLDER % k: o["game_name"] for k, o in enumerate(out)}
    by_placeholder.update({old: out[k]["game_name"] for old, k in earlier.items() if k < len(out)})
    ids = _authors_ids(dst, dict({shared_name(o, k, pkg): o["game_name"] for k, o in enumerate(out)}, **by_placeholder))
    if ids is not None:   # (an author's own UUID declarations name the enemies as the level does; shared_files undoes it)
        with open(os.path.join(dst, ownfiles.IDS), "wb") as h:
            h.write(ids)
    stage_dir = os.path.join(dst, "data", "stage")
    for f in os.listdir(stage_dir) if os.path.isdir(stage_dir) else []:
        if not re.search(r"_set(_hard)?\.dat$", f):
            continue
        p = os.path.join(stage_dir, f)
        sf = SetFile.parse(open(p, "rb").read())
        changed = False
        ours = {o.get("game_name") for o in out} | set(earlier)   # (our own case flips are not the official name)
        names = [e.name for e in list(sf.enemies) + list(sf.spawners)]
        ks = {earlier[n] if n in earlier else int(n[3:]) for n in names
              if n in earlier or re.fullmatch(r"~CE\d+", n)}   # (only the copies this set file places)
        _stock_beside_variant([enemies[k] for k in sorted(ks) if k < len(enemies)],
                              [n for n in names if not n.startswith("~CE") and n not in ours], f)
        for e in list(sf.enemies) + list(sf.spawners):
            if e.name.startswith("~CE") or e.name in earlier:
                if e.name not in by_placeholder:
                    raise CustomEnemyError("%s names a custom enemy the level does not have" % f)
                e.name = by_placeholder[e.name]
                changed = True
        changed = scriptenemies.lift_off_thin_floors(dst, f, sf) or changed   # (on a platform the game would let them fall through)
        if changed:
            saveio.write_new(p, sf.serialize())
    with open(path, "w", encoding="utf-8") as f:
        json.dump(dict(recipe, installed={"package": pkg, "enemies": [{k: v for k, v in o.items() if k != "note"} for o in out]}),
                  f, indent=1, ensure_ascii=False)   # (a note is told, never saved)
    scriptenemies.name_children(dst, enemies, out)
    return out


# ------------------------------------------------------------------------------------------------ editor helpers
def art_info(base, folders):
    """The sprite folder of a base and the colours its frames use: {folder, col, rows: {row: [16 '#rrggbb']}}."""
    from .sprites import Opd
    if base in BASE_GAME:   # (a base-game class: its folder in the game's own data)
        path = basegame_art_dir(base)
        if not path:
            raise CustomEnemyError("colours of its own are not available for %s yet" % base)
        folder = BASE_GAME_SPRITES[base]
    else:
        _, dlc = base_record(base, folders)
        folder = BASES[base][1][0]
        path = os.path.join(dlc, "data", "enemy", folder)
    col = main_col(path)
    if not col:
        raise CustomEnemyError("%s has no palette file" % folder)
    opds = [f for f in os.listdir(path) if f.lower().endswith(".opd")]
    rows = set()
    for f in opds:
        try:
            for fr in Opd(os.path.join(path, f)).frames:
                rows.update(pt.pal + BASE_GAME_PAL_SHIFT.get(base, 0) for pt in fr.parts)
        except (OSError, ValueError, struct.error, IndexError):
            continue
    data = open(os.path.join(path, col), "rb").read()
    top = bank_top(data)
    n = (len(data) - 0x20) // 64
    out = {}
    for row in sorted(x for x in rows if 0 <= x < n):
        o = 0x20 + row * 64
        out[str(row)] = ["#%02x%02x%02x" % tuple((v * 255 + top // 2) // top for v in (data[o + 4 * i + 2], data[o + 4 * i + 1], data[o + 4 * i]))
                         for i in range(16)]
    return {"folder": folder, "col": col, "rows": out, "steps": top}
