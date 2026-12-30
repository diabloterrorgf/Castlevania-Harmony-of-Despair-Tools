"""Cloned enemy modules: a DLC enemy DLL copied to a free guest address under a new name, so the game loads it as a
module of its own (own code once recompiled, own globals, own sprite folder) next to the original.

Why: HarmonyRecomp runs only recompiled code, looked up by the DLL's guest path in a table the exe fills at start
(KernelState::RegisterRecompiledModule). The HoD proxy (tools/hodproxy, a dxgi.dll next to the exe) adds entries to
that table, so a new DLL name can have its own recompiled host library. That library is made from the clone this
module writes (rexglue codegen + a build against each recomp's SDK: hodlib/enemymodule.py).

The DLC DLLs have no relocation data left in their XEX (the .reloc section header remains, its pages do not), so the
clone is rebased by what the image itself says:
  * code: every `lis`/`addis` whose 16-bit immediate is a high half of an address inside the image (the low halves
    stay right because the image moves by a multiple of 0x10000);
  * data (.rdata, .pdata, .data): every aligned 32-bit word that is an address inside the image (vtables, function
    tables, string pointers, the .pdata function starts). As floats such words are ~ -5e-34 and as integers about
    -2 billion, so a constant is never mistaken for one;
  * the XEX header and the image's export table: image base, entry point, load address, export table address and
    its base field, resource address, import thunk addresses.
Strings are renamed in place (same length or shorter): the DLL's own name (it finds its EnemyParam record by it), its
sprite folders, and optionally its voice bank names.
"""
import os
import re
import struct
import subprocess

from . import library

HODXEX = os.path.join(library.ROOT, "tools", "bin", "hodxex.exe" if os.name == "nt" else "hodxex")
SLOT_SIZE = 0x100000         # image (up to 0x80000), the AI area, then the indirect-call table (code size x 2)
# 64 clone slots in two runs of 32 (docs/research/ENEMY_DLLS.md §6.4). Slots 0-31 stay where they always were,
# 0x86000000-0x87F00000 (after the player pool, before the first DLC enemy 0x88080000), so every clone, library entry
# and mod that names one keeps working. Slots 32-63 are 0x89F00000-0x8BE00000: the top 32 MB of the free gap between
# the last DLC enemy (0x89380000) and the DLC bosses (0x8BF00000), leaving 0x89380000-0x89F00000 to modules other
# mods place there (Dana's CVHDmods count up from 0x89380000).
SLOT_RUNS = ((0x86000000, 32), (0x89F00000, 32))
SLOTS = tuple(b + i * SLOT_SIZE for b, n in SLOT_RUNS for i in range(n))
SLOT_COUNT = len(SLOTS)
SLOT_FIRST = SLOTS[0]        # (slot 0)
SLOT_LAST = 0x87F00000       # (slot 31, the end of the first run only: test a base with is_slot(), never a range)
_SLOT_INDEX = {b: i for i, b in enumerate(SLOTS)}


def is_slot(base):
    """True when `base` (an int) is one of the 64 clone slots' image bases."""
    return isinstance(base, int) and not isinstance(base, bool) and base in _SLOT_INDEX


def slot_index(base):
    """The 0-based index (0-63) of clone slot `base`, else None."""
    return _SLOT_INDEX.get(base) if is_slot(base) else None


def slot_of(addr):
    """The clone slot whose 1 MB holds guest address `addr`, else None."""
    if isinstance(addr, int) and not isinstance(addr, bool):
        b = addr - addr % SLOT_SIZE
        return b if is_slot(b) else None
    return None


def slot_text():
    """The slots as people read them in a message."""
    return "0x86000000-0x87F00000 or 0x89F00000-0x8BE00000, 1 MB steps"
MAX_IMAGE = 0x80000
AI_OFFSET = 0x80000          # the AI area (the enemy's compiled AI, written at install: tools/enemyai/hodai_engine.cpp)
AI_SIZE = 0x10000
TABLE_OFFSET = 0xA0000       # its indirect-call table (hodlib/enemymodule.py), up to the end of the slot

# Each DLC enemy's per-frame think (vtable slot 7, +28) in its own DLL: the AI engine takes it over in the clone
# (docs/research/ENEMY_AI.md). Same layout in all 42 enemy DLLs.
# Which bases ask the game for collision in their own code (activation or think), and how: 688 = a box from the
# rectangle they write at +668, 687 = a box from their sprite (+664), 686 = one feet point only (Dracula: physics, so
# gravity works on him, but no walls and no head point; the engine still treats him as a flyer until that is checked in
# the game). The others never ask: the game gives them no physics (no collision, no gravity), so they fly (bats, ghosts,
# Medusa heads, Death...) until the AI says "walls on", when the engine asks for a box from FLY_BOX for them; the game
# still answers their wall and floor probes. From a scan of the 40 DLC enemy DLLs for stores to +684..+689 outside the
# shared library code (docs/research/ENEMY_AI.md). COLLISION_IN_THINK: those that ask only from their think, which
# mode 2 does not run.
COLLISION = {
    "DLL_FCaxe": 688, "DLL_FCbonep": 688, "DLL_FCfishman": 688, "DLL_FCfranc": 688, "DLL_FClance": 688,
    "DLL_FCmummy": 688, "DLL_FCnomi": 688, "DLL_FCpanther": 688, "DLL_FCskl": 688, "DLL_FCzombi": 688,
"DLL_FuFugubara": 688, "DLL_FuHbsr": 688, "DLL_FuHiguruma": 688, "DLL_FuHisyouka": 688,
    "DLL_FuKyokotsu": 688, "DLL_FuSimon": 688, "DLL_PSberrigan": 688,
    "DLL_FcDracula": 686,
    "DLL_FCredskl": 687, "DLL_PSanfauglir": 687, "DLL_PSfishh": 687, "DLL_Ryukotsu": 687,
}
COLLISION_IN_THINK = {"DLL_FCfishman", "DLL_PSfishh"}


def flies_alone(base, mode="replace"):
    """True when a clone of `base` flies by default with this AI mode: no box of its own (no physics, or Dracula's
    single feet point), or (with "only my AI", which skips its think) a box it only asks for in its think. Such an
    enemy gets the FLY_BOX body box when its AI says "walls on"."""
    return COLLISION.get(base, 0) in (0, 686) or (mode == "replace" and base in COLLISION_IN_THINK)


# The body box the AI engine asks the game for when a base that flies by default gets "walls on" (built into its
# module as HODAI_BOX_L/T/R/B): l, t, r, b in px from the sprite pivot, y down, as the game's box request (+668). The
# game builds 1 head point, 3 feet points and 1-11 wall points from it, symmetric about the pivot, at most 25 px to
# each side. Made by tools/enemyai/gen_fly_box.py from each base's sprite (hand-picked frames where its first frame
# is not its body): l, t, r from a hitbox; b = its lowest visible row + 2 (the bat: lowest visible row 7, b = 9),
# so the feet points (b - 1) are on the row just below the sprite, as the walkers' own boxes (hitbox bottom
# 0 at the feet, b = 1). Checked in the game on 2026-11-13 with the bat (it stands on the floor); the other boxes are
# not checked in the game yet. The game freezes an enemy that starts with a point of its box 16 px or more inside a
# floor, ceiling or wall, so the engine checks the head, the feet and the wall points before it asks for the box, and
# holds the enemy still meanwhile (not a base that moves itself in its own code beside the AI, mode 1). Known limit:
# "walls on" inside a space tighter than the box (a corridor lower than the box, beside a pillar thinner than the box)
# can still leave it stuck until the AI says "walls off": turn walls on in the open. Not tried in the game yet
# either. Bases not listed get FLY_BOX_DEFAULT.
FLY_BOX = {
    "DLL_FCbat": (-8, -6, 8, 9), "DLL_FCbigbat": (-16, -12, 16, 10), "DLL_FCcrow": (-7, -2, 7, 9),
    "DLL_FCdeath": (-13, -23, 13, 26), "DLL_FCfishman": (-6, -30, 6, 1), "DLL_FCghost": (-7, -6, 7, 9),
    "DLL_FCmeduhead": (-7, -6, 7, 9), "DLL_FCmedusa": (-13, -16, 13, 14), "DLL_FCwhitedra": (-15, -5, 15, 9),
    "DLL_FcDracula": (-10, -60, 10, 1), "DLL_FuDokugan": (-8, -8, 8, 9), "DLL_FuHannya": (-9, -8, 9, 17),
    "DLL_FuKetsugan": (-12, -14, 12, 15), "DLL_FuRyukibi": (-6, -32, 6, 1), "DLL_PSfishh": (-15, -11, 15, 16),
    "DLL_PSgaibon": (-15, -31, 15, 41), "DLL_PSkillerf": (-16, -6, 16, 24), "DLL_PSukobach": (-10, -14, 10, 14),
    "DLL_PsBeel": (-20, -47, 20, 27), "DLL_Region": (-24, -24, 24, 28),
}
FLY_BOX_DEFAULT = (-8, -8, 8, 8)


def fly_box(base, scale=1.0):
    """(l, t, r, b) of the body box the engine asks for when `base` gets "walls on" (FLY_BOX, else the default); scale:
    a scaled clone's size (art.scale, spritescale.scale_box; 1.0 gives the table's value)."""
    from .spritescale import scale_box
    return tuple(scale_box(*FLY_BOX.get(base, FLY_BOX_DEFAULT), s=scale)) if scale != 1 else FLY_BOX.get(base, FLY_BOX_DEFAULT)


# A walker's box (the bases with a box of their own, COLLISION 688 / 687), built into its module as HODAI_WALK_L/T/R/B:
# what the engine's wall_ahead / ledge_ahead and shots come from (the game's points from that box, hodai_game.h) when
# it can't read the box the base sent: always for the 687 bases (the game makes their box from a sprite frame, which
# the module can't read), and for a 688 base whose rectangle (+668..+680) is not believable at that moment (the engine
# reads it live otherwise). From the art (review round 38): hitbox 0 of the first key frame that has one, as the
# zombie's code makes its box from it ({l, t + 1, r, b + 1}); Slogra: the constant its own code sends
# (sub_88D118E8); Ryukotsu: its widest walking frames (5: hitbox l -9, t -46, r 10), so it turns before it touches.
# The game clamps the points to 25 px a side (the Warg: 25). Bases not listed: the engine's old fixed walker probes.
WALK_BOX = {
    "DLL_FCaxe": (-6, -27, 5, 1), "DLL_FCbonep": (-7, -31, 7, 1), "DLL_FCfishman": (-5, -30, 6, 1),
    "DLL_FCfranc": (-6, -44, 7, 1), "DLL_FClance": (-6, -27, 5, 1), "DLL_FCmummy": (-5, -35, 6, 1),
    "DLL_FCnomi": (-7, -12, 7, 1), "DLL_FCpanther": (-11, -10, 11, 1), "DLL_FCredskl": (-8, -31, 8, 1),
    "DLL_FCskl": (-8, -31, 8, 1), "DLL_FCzombi": (-7, -26, 7, 1), "DLL_FuFugubara": (-5, -28, 4, 1),
    "DLL_FuHbsr": (-8, -23, 8, 1), "DLL_FuHiguruma": (-11, -24, 11, 1), "DLL_FuHisyouka": (-6, -29, 6, 1),
    "DLL_FuKyokotsu": (-12, -59, 12, 1), "DLL_FuSimon": (-2, -31, 7, 1), "DLL_PSanfauglir": (-20, -55, 36, 1),
    "DLL_PSberrigan": (-27, -25, 12, 32), "DLL_PSfishh": (-23, -10, 7, 15), "DLL_Ryukotsu": (-9, -45, 10, 1),
}


def walk_box(base, scale=1.0):
    """(l, t, r, b) of a walker base's box (WALK_BOX), or None; scale: a scaled clone's size (as fly_box)."""
    from .spritescale import scale_box
    box = WALK_BOX.get(base)
    return tuple(scale_box(*box, s=scale)) if box and scale != 1 else box

THINK = {
    "DLL_PSfishh": 0x88691A30, "DLL_PSkillerf": 0x88711848, "DLL_PSukobach": 0x88791A28, "DLL_Region": 0x8BF12548,
    "DLL_PSanfauglir": 0x88E11790, "DLL_PSberrigan": 0x88D119F0, "DLL_PSgaibon": 0x88D91850, "DLL_PsBeel": 0x8BF12620,
    "DLL_FCzombi": 0x88411A00, "DLL_FClance": 0x88211930, "DLL_FCaxe": 0x88091A10, "DLL_FCpanther": 0x88291960,
    "DLL_FCghost": 0x88191798, "DLL_FCbat": 0x883117E8, "DLL_FCbonep": 0x881119C8, "DLL_FCcrow": 0x884917C0,
    "DLL_FCredskl": 0x885917B0, "DLL_FCskl": 0x88511A70, "DLL_FCwhitedra": 0x88611B38, "DLL_FCmeduhead": 0x88811848,
    "DLL_FCfishman": 0x88911828, "DLL_FCaltair": 0x889917A8, "DLL_FCnomi": 0x88891E18, "DLL_FCbigbat": 0x88A91AB0,
    "DLL_FCmedusa": 0x88B11A08, "DLL_FCmummy": 0x88B91BA8, "DLL_FCfranc": 0x88A11B60, "DLL_FCdeath": 0x88391A30,
    "DLL_FcDracula": 0x8BF12800, "DLL_FuFugubara": 0x88E91880, "DLL_FuHisyouka": 0x88F91920,
    "DLL_FuSimon": 0x88F11828, "DLL_FuHannya": 0x890116E0, "DLL_FuKetsugan": 0x89091750, "DLL_FuHiguruma": 0x891118B8,
    "DLL_FuDokugan": 0x89191B68, "DLL_FuKyokotsu": 0x89211E18, "DLL_FuRyukibi": 0x89291AD0,
    "DLL_Ryukotsu": 0x8BF11FF8, "DLL_FuHbsr": 0x893119A0,
}
# Each DLC base's own turn function, which the AI engine calls on the clone to turn it (hodai_engine.cpp Lib::turn;
# docs/research/ENEMY_DLLS.md 6.6). From a read of every base's own code for stores to a part's flip (+48) and calls of
# the library's s186 (vt+744): these 16 have a function of their own that does only the turn (side in f1, compared with
# 0.0: part flips, its own side float set to -1.0 / 1.0, most also their floor probe), called from their states; the
# other 24 turn inline inside their state functions (or never), and the engine turns those with the library's s186.
# Kind 2: Dracula's (r4 = 1 facing right, r5 = which parts: 3 = his form now, as his think calls it). Each entry:
# (address in the base, kind, words, signature (FNV-1a over the words with every lis/addis immediate masked: a clone's
# image is the base's moved by whole 64 KB steps), the side float's offset, the parts of the first list (+696) it
# writes, how many parts of the second list (+712) it writes). The engine checks the signature in the clone before its
# first call, and calls it only when the object has those parts (it writes them unchecked); else its fallback turn
# makes the same stores (the side float, those parts by these rules). The parts, one letter each from part 0 (read
# from each function, scratchpad r42drev_high turn.out): S that side's flip, O the other side's (Kyokotsu's part 1),
# V that side's plus the vertical flip 1 while its float +17620 is <= 0.0 (Ryukibi's part 0). The Warg, Gaibon, Ukobach
# and Ryukotsu write theirs through s186 (the Warg and Ryukotsu also s178 / s228 on part 0). Dracula's depend on his
# form +17624 (0 / 1: parts 1, 2; 2: part 0; 4: all three): "SSS", the most, here, and the engine reads his form.
# Ryukibi's second list: its part 0 gets part 0's flip.
TURN = {
    "DLL_FCzombi": (0x88411F78, 1, 27, 0x9A9BCEF9AFB9A8AD, 17608, "S", 0),
    "DLL_FClance": (0x88211E78, 1, 27, 0xA593349110BD9B36, 17608, "S", 0),
    "DLL_FCmummy": (0x88B92BF0, 1, 27, 0x96EDE837710F5751, 17612, "S", 0),
    "DLL_FCpanther": (0x88291F90, 1, 27, 0xD5D869D945D02E7D, 17612, "S", 0),
    "DLL_FCredskl": (0x88591D68, 1, 31, 0xEDE54EC42638A35A, 17616, "SS", 0),
    "DLL_FuDokugan": (0x891932B0, 1, 25, 0xD1F5F215D763DE2F, 17612, "SSS", 0),
    "DLL_FuFugubara": (0x88E91CE8, 1, 26, 0x99B967AF09030B11, 17608, "S", 0),
    "DLL_FuHiguruma": (0x89111FC8, 1, 24, 0x02DDE833C5B83419, 17612, "S", 0),
    "DLL_FuSimon": (0x88F12040, 1, 24, 0xFEED545CAA077F0D, 17608, "S", 0),
    "DLL_FuKyokotsu": (0x89213608, 1, 37, 0x9EF496E0B4D871E4, 17612, "SOS", 0),
    "DLL_FuRyukibi": (0x89293940, 1, 43, 0xF05AFA858A38FB4B, 17612, "VSO", 1),
    "DLL_PSanfauglir": (0x88E11890, 1, 36, 0x03392EA9F9031608, 17608, "S", 0),
    "DLL_PSgaibon": (0x88D91A08, 1, 22, 0x6FA2E469ECE16240, 17616, "S", 0),
    "DLL_PSukobach": (0x88791B28, 1, 55, 0xD3B0C4E9148492D5, 17608, "SSS", 0),
    "DLL_Ryukotsu": (0x8BF12550, 1, 48, 0x1D0CC662F9337B6E, 17640, "S", 0),
    "DLL_FcDracula": (0x8BF14FA8, 2, 30, 0x4A662E92514F44A3, 17704, "SSS", 0),
}


# What each turn function of TURN stores beside its side float and parts (read from each function, simulated for
# both sides: scratchpad r45 tsim.py; ENEMY_DLLS.md 6.6), so the engine's fallback turn makes the same stores when the
# function's words checked out but it can't be called (built in as HODAI_TURN_PROBE / _S178 / _FLIP0_*):
# its floor probe, +568 = side * x, +572 = y, +616 = 1 (the zombie 88411FC0..88411FDC, Kyokotsu 89213678..89213694):
TURN_PROBE = {
    "DLL_FCzombi": (4, 6), "DLL_FClance": (4, 12), "DLL_FCmummy": (4, 15), "DLL_FCpanther": (18, 6),
    "DLL_FCredskl": (4, 12), "DLL_FuFugubara": (4, 6), "DLL_FuHiguruma": (18, 6), "DLL_FuSimon": (10, 4),
    "DLL_FuKyokotsu": (4, 6),
}
# s178 on part 0 (part +104 = -1) after its flip: the Warg (88E11900) and Ryukotsu (8BF125EC)
TURN_S178 = {"DLL_PSanfauglir", "DLL_Ryukotsu"}
# flip 0 on part 0 while part 0 plays these animations (lo, hi): Ryukotsu (s228 on part 0, 4 <= anim <= 10:
# 8BF125B0..8BF125C0)
TURN_FLIP0 = {"DLL_Ryukotsu": (4, 10)}


def turn_parts(base):
    """(first-list part count, mask of the parts flipped the other way, mask of the parts with the vertical bit,
    second-list part count) of the base's own turn function (TURN): the engine's HODAI_TURN_PARTS / _OPP / _VBIT /
    _PARTS2. None without one."""
    t = TURN.get(base)
    if not t:
        return None
    rule = t[5]
    return (len(rule), sum(1 << i for i, c in enumerate(rule) if c == "O"),
            sum(1 << i for i, c in enumerate(rule) if c == "V"), t[6])


# Body parts (TURN's) that are effects its own code shows only at one moment, not its body's look: a mask, the engine's
# HODAI_EFFECT_PARTS. A reveal (a `show` with no `hide` before it, a start-hidden copy's first `opacity`, an own state's
# end) leaves them as they are; the picture actions and a hide / show pair still reach them (B-em-ai-show-hidden-parts,
# code read 2026-12-09 for T-em-multipart-parts-states: every store to their shown byte and every s187 call):
# R. Red Skeleton's part 1 is its death animation (shown only on entering its state 4, think 0x885917B0); the trio's
# parts 1 / 2 are the partners' heads (shown only when a head's state goes 3 -> 4 after a partner died: 0x89193C10,
# 0x892136C0, 0x89293A10). Each hides them in its Init / setup and its death.
EFFECT_PARTS = {"DLL_FCredskl": 0b010, "DLL_FuDokugan": 0b110, "DLL_FuKyokotsu": 0b110, "DLL_FuRyukibi": 0b110}


# Each DLC base's PushEffect(this, &request): the library's push_back for the 60-byte request vector +456 (with its
# grow through the factory's allocator), linked into 22 of the 40 bases (the axe's 88093C60, found in the others by
# tools/enemyai/map_library.py); the engine pushes a shot request through it (Lib::push_effect), else through its own
# push. (address in the base, words, signature as TURN's)
PUSH_EFFECT = {
    "DLL_FCaxe": (0x88093C60, 38, 0xD1CC4763A4E490D1), "DLL_FCbigbat": (0x88A94A28, 38, 0x0AB9CA944AA97BF1),
    "DLL_FCbonep": (0x88113BB8, 38, 0xC3C59945A6510B29), "DLL_FCdeath": (0x88394E50, 38, 0x6F2D653463B57939),
    "DLL_FCfishman": (0x88914820, 38, 0xFC083A9F471CD210), "DLL_FCmedusa": (0x88B14818, 38, 0x0AB9CA944AA97BF1),
    "DLL_FCmummy": (0x88B94860, 38, 0x69601CF3D4735D26), "DLL_FCnomi": (0x88895978, 38, 0x96A002C0E1E059AB),
    "DLL_FCskl": (0x88514038, 38, 0x12897E35A4413989), "DLL_FCwhitedra": (0x88613C70, 38, 0x4EA4E134AD039A77),
    "DLL_FcDracula": (0x8BF17460, 38, 0x9864F0B30D3150BE), "DLL_FuDokugan": (0x89196388, 38, 0xF520DCD7B2025BB2),
    "DLL_FuFugubara": (0x88E93AA0, 38, 0x4848360DA4E8FE90), "DLL_FuKyokotsu": (0x89216518, 38, 0x5C44A0A141038EA3),
    "DLL_FuRyukibi": (0x89296110, 38, 0x3F34A352C4957056), "DLL_PSberrigan": (0x88D13FD0, 38, 0xF718FAD519431743),
    "DLL_PSfishh": (0x88693A18, 38, 0xC7B8698048A0D9B5), "DLL_PSgaibon": (0x88D93970, 38, 0xF5B5D45ADCB827A8),
    "DLL_PSukobach": (0x88793600, 38, 0x5017644141AB4D87), "DLL_PsBeel": (0x8BF164A8, 38, 0x26EE3AA9C69E8301),
    "DLL_Region": (0x8BF16C48, 38, 0xA85342F0951F2A53), "DLL_Ryukotsu": (0x8BF17128, 38, 0x02745AFA7A5BFC8B),
}
# Each DLC base's flip convention: (the part flip +48 its own code stores facing left, facing right), built into its
# module as HODAI_FLIP_LEFT / HODAI_FLIP_RIGHT (the engine's facing reads it, and its s186 turns store it). From a scan
# of every base's own code (scratchpad r43 flipconv.py; ENEMY_DLLS.md 6.6): in each basic block, the flip stored
# beside its side float (-1.0 / 1.0), and the flip stored after its exe facing +188 is compared with 0.0; the 16 turn
# functions of TURN read by hand. Six bases have art that faces right (flip 2 = facing left): the Bone Pillar, Death,
# the Ghost, the Medusa Head, the Fleaman and Hisyouka. The Big Bat, Medusa, Hbsr, Ketsugan, Beelzebub and Legion
# store no flip in their own code at all (they never turn their body): the default (0, 2) for them, not proven, and
# not used (they are NO_FLIP, below).
FLIP_DEFAULT = (0, 2)
FLIP = {
    "DLL_FCaltair": (0, 2), "DLL_FCaxe": (0, 2), "DLL_FCbat": (0, 2), "DLL_FCbigbat": (0, 2), "DLL_FCbonep": (2, 0),
    "DLL_FCcrow": (0, 2), "DLL_FCdeath": (2, 0), "DLL_FCfishman": (0, 2), "DLL_FCfranc": (0, 2), "DLL_FCghost": (2, 0),
    "DLL_FClance": (0, 2), "DLL_FCmeduhead": (2, 0), "DLL_FCmedusa": (0, 2), "DLL_FCmummy": (0, 2), "DLL_FCnomi": (2, 0),
    "DLL_FCpanther": (0, 2), "DLL_FCredskl": (0, 2), "DLL_FCskl": (0, 2), "DLL_FCwhitedra": (0, 2), "DLL_FCzombi": (0, 2),
    "DLL_FcDracula": (0, 2), "DLL_FuDokugan": (0, 2), "DLL_FuFugubara": (0, 2), "DLL_FuHannya": (0, 2),
    "DLL_FuHbsr": (0, 2), "DLL_FuHiguruma": (0, 2), "DLL_FuHisyouka": (2, 0), "DLL_FuKetsugan": (0, 2),
    "DLL_FuKyokotsu": (0, 2), "DLL_FuRyukibi": (0, 2), "DLL_FuSimon": (0, 2), "DLL_PSanfauglir": (0, 2),
    "DLL_PSberrigan": (0, 2), "DLL_PSfishh": (0, 2), "DLL_PSgaibon": (0, 2), "DLL_PSkillerf": (0, 2),
    "DLL_PSukobach": (0, 2), "DLL_PsBeel": (0, 2), "DLL_Region": (0, 2), "DLL_Ryukotsu": (0, 2),
}


def flip_of(base):
    """(flip facing left, flip facing right) of a DLC base's parts (FLIP, else the default)."""
    return FLIP.get(base, FLIP_DEFAULT)


# The bases whose own code never turns their body: no part flip store (+48, through +696 or +712) and no s186 call
# anywhere outside the shared library code (scratchpad r42dfix noflip.py; ENEMY_DLLS.md 6.6). Legion also has no parts
# in its first list at all. Built in as HODAI_NO_FLIP: the engine flips nothing on them (their art stays as their own
# code draws it: a flip they never make could show it mirrored) and keeps the side the AI chose itself; patrol,
# forward, shots and the wall and ledge probes go by that side. With their names, for the Enemy Maker's AI check
# (enemyai.turn_warnings).
NO_FLIP = {
    "DLL_FCbigbat": "R. Phantom Bat", "DLL_FCmedusa": "R. Queen Medusa", "DLL_FuHbsr": "the Fire Pillar",
    "DLL_FuKetsugan": "Peepilliary", "DLL_PsBeel": "Beelzebub", "DLL_Region": "Legion",
}
# The Fuma trio (Oxocutioner, Chimyriad, Decapiclops): their setup looks for the other two at fixed points of the Fuma
# stage and waits for them without end anywhere else. Built in as HODAI_FUMA (the kind): when their own think runs
# ("its own AI" and "plus mine"), the engine finds their partners anywhere in the level, or lets them fight alone
# (hodai_engine.cpp fuma_link; docs/research/ai_copies/FUMA_TRIO_LINK.md).
FUMA_TRIO = {"DLL_FuKyokotsu": 0, "DLL_FuRyukibi": 1, "DLL_FuDokugan": 2}
# Bases whose own code looks for a partner by its stock name with the exe's findNamedAt, which a clone of that partner
# never answers (its name is its own, customenemies.clone_image). Built in as HODAI_PARTNER (the kind: its own state and
# fields are hodai_engine.cpp's kPartner) with the partner's stock image, the address of its name there, and its think
# (address, words, signature as TURN's): when their own think runs, the engine asks the same findNamedAt at the same
# point for each live clone of that partner (hodai_engine.cpp partner_link). Kind 0: R. Hunchback in Igor mode (flags
# 16; state 7, 0x88892C98) asks for "DLL_FCfranc" at its x, y + 24 and stays in state 7 without one.
PARTNER_LINK = {"DLL_FCnomi": (0, "DLL_FCfranc", 0x88A00000, 0x88A01D88, 0x88A11B60, 38, 0x2F2D7871F0800573)}
# Bases whose own AI compares with fixed x of their stock stage (docs/research/BOSS_STAGE_DEPENDENCIES.md §6): built in
# as HODAI_ROOM_X (the kind; the words and the stock room are hodai_engine.cpp's kRoomX): for the length of each clone's
# think its image's words follow the room it stands in, so a clone anywhere vanishes, steps and drops rocks in its own
# room. Ryukotsuki: vanish spots 3724 + n x 62.29, form 3's 4055 line, steps turning outside 3880-4170, rocks only at
# 3710-4180 (stock room x 3664-4288).
ROOM_X = {"DLL_Ryukotsu": 0}
NO_PARTS = {"DLL_Region"}   # (no parts the engine can turn or animate: anim and attack's animation show nothing)
# Bases whose own code keeps the body hidden and harmless until the fight starts (their own intro shows them): in
# "Only my AI" the engine (HODAI_START_HIDDEN) leaves such a copy hidden, with its touch box off, until a player is in
# its room or its AI has used show / hide / opacity (docs/research/AI_ENGINE_SHARED_RULES.md §4). R. The Count: his
# Init zeroes his three faders (0x8BF11550) and only his rise (state 1, 0x8BF12EA0) shows him. The others (read
# 2026-12-08, every DLC module's Init / activation / think: §4's table): R. Ghost (activation 0x88191650 hides parts 0
# and 1; 0x88191CB8 wakes it), R. Zombie (0x88411678; rise 0x88411C80), R. Grim Reaper (0x88391920; appear 0x88391D90),
# R. Merman (its state 0 0x889119B0 hides it; leap 0x88911B58) and R. Medusa Head (0x88811650; its own timer shows it,
# not a player). Their own triggers are stricter than "a player in its room" (distance boxes): their presets keep them.
START_HIDDEN = {"DLL_FcDracula", "DLL_FCghost", "DLL_FCzombi", "DLL_FCdeath", "DLL_FCfishman", "DLL_FCmeduhead"}
# The attack-rectangle record a base's own code pushes into its vector +396 (`hitbox`, HODAI_HIT_FLAGS / HODAI_HIT_PT,
# docs/research/AI_ENGINE_SHARED_RULES.md §7): (flags at +24, the point at +16 / +20) as that base writes them. Others:
# its attack flags +476 (what the exe takes for 0 too) and no point (-1, -1).
# Bases whose own states the AI can start (`own state N`, docs/research/AI_ENGINE_SHARED_RULES.md §8): base -> the
# engine's kind (HODAI_OWN_STATE: its state, run flag, decider gate and per-state inputs are hodai_engine.cpp's
# kOwn* for that kind). 1: R. The Count (docs/research/ai_copies/DLL_FcDracula_OWN_STATE.md). Each other base needs
# its own read first (no shared offsets); the states the AI check allows are enemyai.OWN_STATES.
# 2: Chimyriad (DLL_FuRyukibi_OWN_STATE.md), 3: R. Queen Medusa (DLL_FCmedusa_OWN_STATE.md), 4: Ryukotsuki
# (DLL_Ryukotsu_OWN_STATE.md; its replace start also blanks his HP gates); 2026-12-09
OWN_STATE = {"DLL_FcDracula": 1, "DLL_FuRyukibi": 2, "DLL_FCmedusa": 3, "DLL_Ryukotsu": 4}
# Beside its own AI: the bases with states of an attack or leap that end only where they get to, so the AI's moves wait there
# (hodai_game.h kDlcTrips has the states; the first number is its kind, HODAI_OWN_TRIPS), what they are (said in the
# Enemy Maker), and whether only up and down is their own there. Every module read, 2026-12-24
OWN_TRIPS = {
    "DLL_FuHannya": (1, "its changes of height and its dive", False), "DLL_FuRyukibi": (2, "its glide, its charge and its stream", False),
    "DLL_FcDracula": (3, "his dash, hops, leap, back jump and charge", False), "DLL_FCdeath": (4, "his hop", False),
    "DLL_FuHisyouka": (5, "its hop", True), "DLL_FCfishman": (6, "its leap out of the water", True),
    "DLL_PSanfauglir": (7, "its lunge", False), "DLL_FuKetsugan": (8, "its way back after an attack", False),
    "DLL_FCpanther": (9, "its leaps", True), "DLL_FuHiguruma": (10, "its hop", True), "DLL_FCskl": (11, "its hop", True),
    "DLL_FCnomi": (12, "its hops", True), "DLL_Ryukotsu": (13, "its leap", False),
}
HIT_RECORD = {"DLL_FuSimon": (0x400000C1, -1),     # Hellmont's swing 0x88F11D74
              "DLL_FuKetsugan": (0x40000081, -1),  # Peepilliary's attack 0x8909210C
              "DLL_FuHbsr": (None, 0)}             # the Fire Pillar's flame 0x89311A98 (flags: its +476, vt+592)


# The attack flags +476 a base's own states set before its body hurts, where its start leaves flags that don't: "Only my AI"
# never runs those states, so the engine sets them when it shows the enemy (HODAI_TOUCH_FLAGS). R. Grim Reaper: activation
# 0x88391920 stores 0x40000008, his appear state 0x88391D90 0x40001009. The other bases start with flags that hurt, or 0.
TOUCH_FLAGS = {"DLL_FCdeath": 0x40001009}

AI_MODES = {"extend": 1, "replace": 2}
# The clone layout a module is built for (image padded to its AI area, call table at TABLE_OFFSET). A module built for
# another layout does not fit the clone the install writes: the runtime refuses it or the game stops in its stage.
LAYOUT = 2


def write_ai(xex, mode, blob):
    """The clone XEX (plain, as clone() writes it) with an AI in its AI area: "HAIM", mode (1 extend, 2 replace),
    3 bytes 0, u32 length, the bytecode (hodlib/enemyai.py). blob None clears it (the enemy's own AI runs)."""
    x = bytearray(xex)
    at = _be32(x, 8) + AI_OFFSET
    if len(x) < at + AI_SIZE:
        raise CloneError("this clone has no AI area (build its modules again)")
    x[at:at + AI_SIZE] = bytes(AI_SIZE)
    if blob:
        if len(blob) > AI_SIZE - 12 - GRAVITY_SIZE - SOUNDS_SIZE:   # (the gravity and sounds records at the end stay free)
            raise CloneError("the AI is too large (%d bytes)" % len(blob))
        x[at:at + 12 + len(blob)] = b"HAIM" + bytes([AI_MODES[mode], 0, 0, 0]) + struct.pack(">I", len(blob)) + blob
    return bytes(x)


# The enemy's own gravity (customenemies.GRAVITY_MIN..GRAVITY_MAX; the Enemy Maker's Gravity), in the last 8 bytes of
# the AI area: "HAIG", the multiplier as a big-endian float. The engine in the module (hodai_engine.cpp) reads it each
# think, with or without an AI, and writes the exe stand-in's gravity scale +232 with it (fail closed: another value,
# or a stand-in it can't find through the game's own handle lookup, changes nothing). Written after write_ai (which
# clears the whole area); an old module ignores it (and is flagged for a rebuild: its engine number differs).
GRAVITY_SIZE = 8
GRAVITY_AT = AI_SIZE - GRAVITY_SIZE


def write_gravity(xex, k):
    """The clone XEX with its own gravity k in its AI area's gravity record (k None or 1: the record cleared)."""
    x = bytearray(xex)
    at = _be32(x, 8) + AI_OFFSET + GRAVITY_AT
    if len(x) < at + GRAVITY_SIZE:
        raise CloneError("this clone has no AI area (build its modules again)")
    x[at:at + GRAVITY_SIZE] = bytes(GRAVITY_SIZE)
    if k is not None and float(k) != 1.0:
        k = float(k)
        if not (0.25 <= k <= 3.0):   # (customenemies.GRAVITY_MIN / GRAVITY_MAX, as the engine checks it)
            raise CloneError("gravity %r is out of range" % k)
        x[at:at + GRAVITY_SIZE] = b"HAIG" + struct.pack(">f", k)
    return bytes(x)


# The enemy's own sounds (hodlib/enemysounds.py), just before the gravity record: "HAIS", the count (u8), 3 bytes 0, its
# tag (ASCII, NUL-padded to 32: its bank VX_ENEMY_<tag> in its package's data/sound, cues VX_<tag>_S00..). The engine in
# the module (hodai_engine.cpp) loads the bank once a stage and plays own_sound N as cue N. Written after write_ai.
SOUNDS_SIZE = 40
SOUNDS_AT = GRAVITY_AT - SOUNDS_SIZE


def write_sounds(xex, tag, count):
    """The clone XEX with its own sounds' record (tag None or count 0: the record cleared)."""
    x = bytearray(xex)
    at = _be32(x, 8) + AI_OFFSET + SOUNDS_AT
    if len(x) < at + SOUNDS_SIZE:
        raise CloneError("this clone has no AI area (build its modules again)")
    x[at:at + SOUNDS_SIZE] = bytes(SOUNDS_SIZE)
    if tag and count:
        if not (re.fullmatch(r"[A-Za-z0-9_]{1,24}", str(tag)) and isinstance(count, int) and 1 <= count <= 16):
            raise CloneError("bad sounds record (%r, %r)" % (str(tag)[:30], count))
        x[at:at + SOUNDS_SIZE] = b"HAIS" + bytes([count, 0, 0, 0]) + str(tag).encode("ascii").ljust(32, b"\0")
    return bytes(x)


def layout_ok(path):
    """True when the clone XEX at `path` has this layout's size (header + AI area end): modules of LAYOUT read it."""
    try:
        with open(path, "rb") as f:
            head = f.read(12)
            f.seek(0, 2)
            size = f.tell()
    except OSError:
        return False
    return len(head) == 12 and head[:4] == b"XEX2" and size == _be32(head, 8) + AI_OFFSET + AI_SIZE


class CloneError(ValueError):
    pass


def _be32(b, o):
    return struct.unpack_from(">I", b, o)[0]


def _put32(b, o, v):
    struct.pack_into(">I", b, o, v & 0xFFFFFFFF)


def unpack(xex_path, out_path=None):
    """The flat image of a retail XEX (hodxex.exe decrypts and decompresses it)."""
    if not os.path.exists(HODXEX):
        raise CloneError("tools/bin/hodxex.exe is missing (build it with tools/hodxex/build.cmd)" if os.name == "nt" else
                         "tools/bin/hodxex is missing (build it with tools/build_linux_helpers.sh)")
    import tempfile
    fd, tmp = tempfile.mkstemp(suffix=".image") if not out_path else (None, out_path)   # (never next to the DLC's file)
    if fd is not None:
        os.close(fd)
    try:
        try:
            r = subprocess.run([HODXEX, xex_path, tmp], capture_output=True, text=True, errors="replace", timeout=60,
                               creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        except subprocess.TimeoutExpired:
            raise CloneError("%s: unpacking took too long" % os.path.basename(xex_path))
        if r.returncode:
            raise CloneError("%s: %s" % (os.path.basename(xex_path), (r.stderr or r.stdout).strip()))
        return open(tmp, "rb").read()
    finally:
        if not out_path and os.path.exists(tmp):
            os.remove(tmp)


def headers(xex):
    """{key: value or offset} of a XEX2's optional headers, plus the security info offset."""
    if xex[:4] != b"XEX2":
        raise CloneError("not an XEX2 file")
    out = {}
    for i in range(_be32(xex, 0x14)):
        out[_be32(xex, 0x18 + 8 * i)] = (0x18 + 8 * i + 4, _be32(xex, 0x1C + 8 * i))
    return out, _be32(xex, 0x10)


def pe_sections(img):
    """[(name, rva, virtual size)] from the image's PE header (little-endian fields)."""
    if img[:2] != b"MZ":
        raise CloneError("the image has no PE header")
    pe = struct.unpack_from("<I", img, 0x3C)[0]
    if img[pe:pe + 4] != b"PE\0\0":
        raise CloneError("bad PE header")
    n = struct.unpack_from("<H", img, pe + 6)[0]
    opt = struct.unpack_from("<H", img, pe + 20)[0]
    out = []
    for i in range(n):
        o = pe + 24 + opt + 40 * i
        name = img[o:o + 8].rstrip(b"\0").decode("latin-1")
        vsize, rva = struct.unpack_from("<II", img, o + 8)
        out.append((name, rva, vsize))
    return out, pe


def image_base(xex):
    h, sec = headers(xex)
    return h[0x10201][1] if 0x10201 in h else _be32(xex, sec + 0x110)


def find_strings(img, names):
    """{name: [offsets]} of NUL-terminated occurrences (whole strings or path parts) of each name."""
    out = {}
    for n in names:
        out[n] = [m.start() for m in re.finditer(re.escape(n.encode("ascii")), img)]
    return out


def clone(xex, img, new_base, renames, new_pe_name=None, max_image=MAX_IMAGE):
    """A plain (unencrypted, uncompressed) XEX2 of `img` moved to `new_base`, with the strings in `renames`
    ({old: new}, new no longer than old) replaced. Returns (xex bytes, report dict). `max_image`: the largest image
    taken (an enemy clone slot's by default; None: no limit, for callers that check their own slot, as
    xexclone.rebase's player modules do through playermodule.placement)."""
    old = image_base(xex)
    size = len(img)
    if new_base & 0xFFFF or old & 0xFFFF:
        raise CloneError("image bases must be multiples of 0x10000")
    if max_image is not None and size > max_image:
        raise CloneError("image too large for a clone slot (%X)" % size)
    delta = (new_base - old) & 0xFFFFFFFF
    dhi = (delta >> 16) & 0xFFFF
    lo, hi = old >> 16, (old + size + 0x8000) >> 16
    im = bytearray(img)
    sections, pe = pe_sections(im)
    rep = {"from": old, "to": new_base, "lis": 0, "words": 0, "strings": 0}
    h, sec = headers(xex)
    res_lo = res_hi = None
    if 0x2FF in h:   # resource info: name[8], address, size (the XDBF blob; data, no pointers)
        ro = h[0x2FF][1]
        res_lo, res_hi = _be32(xex, ro + 12) - old, _be32(xex, ro + 12) - old + _be32(xex, ro + 16)
    for name, rva, vsize in sections:
        if rva + vsize > size or name in (".reloc", ".XBLD"):
            continue
        if res_lo is not None and rva < res_hi and rva + vsize > res_lo:
            continue   # (the resource blob lies where the PE header still lists .edata/.idata)
        if name == ".text":
            for o in range(rva, rva + vsize - 3, 4):
                w = _be32(im, o)
                if (w >> 26) == 15 and lo <= (w & 0xFFFF) <= hi:   # addis / lis rD, high half
                    _put32(im, o, (w & 0xFFFF0000) | (((w & 0xFFFF) + dhi) & 0xFFFF))
                    rep["lis"] += 1
        else:
            for o in range(rva, rva + vsize - 3, 4):
                v = _be32(im, o)
                if old <= v < old + size:
                    _put32(im, o, v + delta)
                    rep["words"] += 1
    struct.pack_into("<I", im, pe + 24 + 28, new_base)   # PE ImageBase (informational)
    # the image's export table (security info export_table): its imagebaseaddr field is base >> 16
    et = _be32(xex, sec + 0x160)
    if et:
        eo = et - old
        if 0 <= eo < size - 0x30 and _be32(im, eo + 0x20) == old >> 16:
            _put32(im, eo + 0x20, new_base >> 16)
        else:
            raise CloneError("unexpected export table layout")
    for a, b in renames.items():
        if len(b) > len(a):
            raise CloneError("%s is longer than %s" % (b, a))
        ab, bb = a.encode("ascii"), b.encode("ascii")
        for m in list(re.finditer(re.escape(ab), bytes(im))):
            o = m.start()
            if res_lo is not None and res_lo <= o < res_hi:
                continue
            end = o + len(ab)
            tail_end = end
            while tail_end < size and im[tail_end] != 0:
                tail_end += 1
            tail = bytes(im[end:tail_end])
            im[o:tail_end] = (bb + tail).ljust(tail_end - o, b"\0")
            rep["strings"] += 1
    # the XEX: plain format, moved addresses
    x = bytearray(xex[:_be32(xex, 8)])
    ffi = h[0x3FF][1]
    struct.pack_into(">HH", x, ffi + 4, 0, 0)   # encryption none, compression none
    for key in (0x10100, 0x10201):
        if key in h:
            slot, v = h[key]
            _put32(x, slot, v + delta)
    if 0x2FF in h:
        _put32(x, h[0x2FF][1] + 12, _be32(x, h[0x2FF][1] + 12) + delta)
    _put32(x, sec + 0x110, _be32(x, sec + 0x110) + delta)   # load address
    if et:
        _put32(x, sec + 0x160, et + delta)
    if 0x103FF in h:   # import libraries: string table, then records {size, digest[20], id, ver, ver_min, name, count, addr[count]}
        o = h[0x103FF][1]
        total, strsize, nlib = _be32(x, o), _be32(x, o + 4), _be32(x, o + 8)
        p = o + 12 + strsize
        for _ in range(nlib):
            lsize = _be32(x, p)
            count = struct.unpack_from(">H", x, p + 38)[0]
            for k in range(count):
                q = p + 40 + 4 * k
                v = _be32(x, q)
                if old <= v < old + size:
                    _put32(x, q, v + delta)
            p += lsize
        if p > o + total:
            raise CloneError("bad import library table")
    if new_pe_name and 0x183FF in h:   # original PE name
        o = h[0x183FF][1]
        n = _be32(x, o)
        name = new_pe_name.encode("ascii")[:n - 5] + b"\0"
        x[o + 4:o + n] = name.ljust(n - 4, b"\0")
    im = im.ljust(AI_OFFSET + AI_SIZE, b"\0")   # (the image padded to its AI area: same size for every clone)
    _put32(x, sec + 4, len(im))
    return bytes(x) + bytes(im), rep


# Legion's part break (docs/research/BOSS_STAGE_DEPENDENCIES.md): its think 0x8BF12548 starts with its own
# 0x8BF13308(this, i) for parts i = 0..8, which plays a broken part's break (sound, corpse layers hidden, the falling
# bodies) and opens the core when the front part goes. "Only my AI" replaces that think, so the parts' boxes went but
# nothing fell and the core never opened (game-tested 2026-11-29): the engine calls it itself in that mode.
# {base: (address, words, signature as TURN's, parts)}
PART_BREAK = {"DLL_Region": (0x8BF13308, 292, 0x12CB485B8D04A413, 9)}

# Wide stages (B-online-wide-map-host-points, ONLINE_SYNC_AND_DESYNC.md §1.7.1): the DLC bosses whose own code unpacks a
# point the online host packed (u16 tenths of a pixel: past 6553.6 px, 409.6 tiles, it arrives wrapped). The clone's
# engine overrides each listed function (enemymodule.own_function_defines, hodai_engine.cpp) to unwrap the point to the
# period nearest the boss's own position; at most one "spot" and one "move" a base. ("spot", fn): fn gets the point in
# r4 (x the high word, y the low one, float bits), r3 the object: the Grim Reaper's sickle shot request, called from his
# sickle fire 0x88392C98 with the spot it unpacked from his queue. ("move", fn, at): fn (or a function it calls) writes
# the point unpacked to at (x) / at + 4 (y) of its object: the Grim Reaper's decide state 0x883923E8 (a guest's
# received hop: the copied message's +17720 / +17722 read as halfwords into +17768 / +17772, where his pause then puts
# him; game run 2026-12-12 15:55, GTC 9: without it the guest's clone stood 6553.6 px left and fell), Decapiclops's wait
# state 0x89192C68 (a received move, and his host's own move through its send 0x89193070, which unpacks its packed
# target the same way). Read in the older PC build generated code, 2026-12-12.
# The official modules of the same bosses are unwrapped by the proxy's late hub hooks instead: the same sites and kinds
# are listed in wmap::kModSites (tools/hodproxy/features.h, made by tools/hodproxy/gen_modsites.py from this table and
# checked against it by test_modsites.py), so a change here needs that table regenerated.
WIDE_POINTS = {"DLL_FCdeath": [("spot", 0x88393018), ("move", 0x883923E8, 17768)],
               "DLL_FuDokugan": [("move", 0x89192C68, 17896)],
               # the same guest-only hop as the Grim Reaper's (the host sends its own +164/+168 packed, a guest's decide
               # state reads it as two halfwords x 0.1 into a target pair, its pause state puts it there); Wide-maps
               # sweep 2026-12-12 (Opus, static reading of the generated code, not game-tested):
               "DLL_FCbigbat": [("move", 0x88A922B0, 17728)],
               "DLL_FCmedusa": [("move", 0x88B12088, 17712)],
               "DLL_FCmummy": [("move", 0x88B922F0, 17708)],
               "DLL_FCnomi": [("move", 0x888933D0, 17744)],
               "DLL_FCfranc": [("move", 0x88A12350, 17704)],
               # Ryukotsuki: 0x8BF11800 unpacks a queued record straight into his own +164/+168 on a guest
               "DLL_Ryukotsu": [("move", 0x8BF11800, 164)]}


# Boss or not (the user's "non-boss variants" and "cloned enemies can be bosses", 2026-11-29): every DLC enemy module's
# s12 getter (vt+48: lbz r3,61(r3); blr) is the only code that reads +61, its boss flag (all 42 official modules, read
# in their generated code). The stand-in copies its answer at creation into +236, which the enemy manager's spawn
# 0x8224C478 reads to pick the stage's one boss (the stage-start intro and Boss tag go to it, and its defeat clears the
# stage). A clone's own copy of that getter answers 0 (a boss made a normal enemy: a mini-boss) or 1 (any enemy made a
# boss: its engine then also sends the boss events, HODAI_MADE_BOSS).
BOSS_GETTER = (0x8863003D, 0x4E800020)   # lbz r3,61(r3); blr
BOSS_ANSWER = {False: 0x38600000, True: 0x38600001}   # li r3,0 / li r3,1


def boss_getter(img):
    """The offset in the flat image of its one boss-flag getter (BOSS_GETTER), or None when there is not exactly one."""
    pat = struct.pack(">II", *BOSS_GETTER)
    hits, o = [], img.find(pat)
    while o >= 0 and len(hits) < 2:
        if o % 4 == 0:
            hits.append(o)
        o = img.find(pat, o + 4)
    return hits[0] if len(hits) == 1 else None


def clone_fixes(base, img, img_base, boss=None):
    """A clone's boss setting in the bytearray img (the official module's flat image at img_base): boss True or False
    makes its boss-flag getter answer 1 or 0 (None: as its base). Returns the fixes applied; raises CloneError when the
    image has not exactly one such getter (a module these tools don't know)."""
    if boss is None:
        return []
    if not isinstance(boss, bool):
        raise CloneError("the boss setting must be true, false or absent")
    o = boss_getter(bytes(img))
    if o is None:
        raise CloneError("%s: its boss flag can't be set (its module is not the one these tools know)" % base)
    struct.pack_into(">I", img, o, BOSS_ANSWER[boss])
    return ["the stage's boss" if boss else "not the stage's boss"]


def slot_base(index):
    """Image base of clone slot `index` (0-based)."""
    if isinstance(index, bool) or not isinstance(index, int) or not 0 <= index < SLOT_COUNT:
        raise CloneError("no clone slot %r (at most %d cloned enemies)" % (index, SLOT_COUNT))
    return SLOTS[index]
