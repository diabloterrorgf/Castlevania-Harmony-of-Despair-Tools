"""hodsense: game-test sense, map, overlay and act from guest memory, so a test never judges positions, collision or
hits from screenshots. One tool; it reuses ctrlmem.py (process reads, snapshots, the player list), winshot.py
(PrintWindow capture) and paddaemon.py (one ViGEm pad on 127.0.0.1:47615).

HOW TO (py -3.12 -I tools/hodsense/hodsense.py ...; the game running, paddaemon.py started for act commands):
  hodsense.py sense [--hz 30] [--seconds 5] [--all] [--jsonl out.jsonl]   every live player/enemy: x/y, facing, HP,
                                                                          state, hurt and attack boxes (changes only)
  hodsense.py census [--seconds 5]          every distinct collision record kind (owner, side, flags): who is which box
  hodsense.py map [--level JSON]            the room grid: size, rooms, camera, view; --cells X0 Y0 X1 Y1 prints codes
  hodsense.py conv --world X Y | --screen SX SY | --cell CX CY   converts between world px, cells and screen px
  hodsense.py overlay NAME [--win N] [--scale 0.5]   PrintWindow capture + boxes, positions, cells -> shots/NAME.png
  hodsense.py burst NAME [--n 12] [--every-ms 100] [--delay-ms 0] [--scale 1] [--bg]   a plain frame sequence
                                            (PrintWindow) -> shots/NAME_KK_II.png; KK counts firings (no overwrite)
  hodsense.py walk --to X | --enemy SEL [--range PX]   walk there; jumps steps <= --max-step cells, stops at walls
  hodsense.py face SEL                      turn toward enemy SEL (E<handle index>, a name part, or "nearest")
  hodsense.py strike SEL --move M           approach, face, fire M when its attack box will reach SEL's hurt box,
                                            confirm the hit by an HP drop; last line PASS/FAIL (exit 0/1)
                                            (a swing whose box fell short is swung again nearer, 3 at most)
  hodsense.py press BTN [--hold MS]         one menu press, at least 1.0 s after the previous one (any invocation)
  hodsense.py calib-jump                    one jump: apex height in px and cells (sets --max-step for walk)
  hodsense.py offsets                       every address/offset used, tagged [code] [data] [proxy] [docs] [guess]
  hodsense.py --selftest [PART]             offline: synthetic memory image + the real test level JSON; PART = sense,
                                            menu, scene, save, status, hits, multi, sound or all (default)
Parts 5-11 (modules hs_*.py beside this file; each module's docstring has the facts and tags):
  hodsense.py ui [learn] [--watch S]        screen, menu page, cursor and row names (5); learn finds a page's cursor
  hodsense.py compendium [--last|--index N|--pos P]   Monster Compendium: read page 25/26, or open an entry (hs_comp.py)
  hodsense.py goto SCREEN                   title/main/single/character/stage or a page number, re-reading each press
  hodsense.py select NAME [--row N]         move the cursor to the row named NAME and press A (presses >= 1 s apart)
  hodsense.py back [--times N | --to PAGE]    B up menu levels, each press checked (gear sub-pages, item lists)
  hodsense.py lobby create|quick [--mode coop|survival]   from the title: Create a Team to the lobby (host) / Quick Match (guest)
  hodsense.py lobby check                   offline: the online start's pages and rows against data/menus.json
  hodsense.py lobby start                   team lobby (page 14): row 1 until the stage loads (Finalize, Ready, Start the Game)
  hodsense.py scene [tree] [--watch S]      title/menu/loading/stage, clock, frozen, room, result (6)
  hodsense.py wait COND [--timeout S]       stage | loading | title | menu | page:N | presence:N | room-settled |
                                            running | frozen | result | result-or-lobby (online: time-up goes
                                            straight to the lobby) | msgbox | no-msgbox | expr:PYTHON
  hodsense.py save [--char N] [--items NAME ..] [--out F] | save --diff BEFORE [AFTER]   equipment by name (7)
  hodsense.py status [--watch S] | drops | pickup [SEL]   HP/MP, hit lock, death; drops on the floor (8)
  hodsense.py hits [--seconds S] [--sound] [--jsonl F]   hit/damage/kill timeline with the sound meter (9, 11)
  hodsense.py instances | multi [--pids ..]  per-instance reads; one desync snapshot across instances (10)
  hodsense.py sound [--list] [--seconds S]  per-process audio peak (11)
  hodsense.py run KIT.json --lock-ok | --plan | --check | --coverage   a kit file end to end: set-up, launch, steps,
                                            checks, PASS/FAIL rows into game-test-results.md + TEST_STATUS_INDEX (12)
  hodsense.py nav goto|plan|map|dodge|block|calibrate|model   routes to an X/Y, a room or an enemy; dodge, block (13)
  hodsense.py act chests|open|items|use|heal|goto|attacks|dualcrush|cast|strike|intercept|predict   actions (14)
  hodsense.py play [--until clear|boss|boss_dead|explored|room:N] | play --stage | play --sim   play the
                                            stage to its end by itself: explore, fight, heal, boss (15)
  hodsense.py record [--window T | --pid N] [--seconds S] [--out F.mp4]   video of one game window with only its
                                            own sound, encoded live (hs_record.py; kits: "record": true)
Common: --pid N | --exe PATH (default: the running OpenHoD.exe), --snapshot FILE (offline, ctrlmem format),
--save FILE (keep what was read), --level JSON (grid from a level instead of memory), --player N (default 1),
--pad HOST:PORT (paddaemon; default 127.0.0.1:47615).
Moves: x, y, b, up-x (simon), rb (charlotte), axe (forward twice), or --seq "U+X:120,_:40,X:100" (buttons:ms).

Rules kept: never takes window focus (PrintWindow, background ViGEm pad); never grabs the full screen; menu presses
>= 1.0 s apart; reads only, except: the kit steps end_stage, boss_hp, remove_enemy and poison_kill (hs_run.py);
`lobby char` (the lobby character bytes); `lobby create/quick --difficulty hard` (the save's Hard unlock byte, set only
when locked and put back to 0 on failure, quick's on return, create's by `lobby start --difficulty hard`).
Game launches stay the user's call and need the test lock.
"""
import argparse
import json
import math
import os
import socket
import struct
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
if "__compiled__" in globals():   # (compiled into hodtools: the modules sit in tools/, this folder holds the data)
    HERE = os.path.join(HERE, "hodsense")
REPO = os.path.abspath(os.path.join(HERE, "..", ".."))   # (the checkout or "HoD Editor Files": tools/ inside)
sys.path.insert(0, HERE)
import hs_slots  # noqa: E402  (two runs at once: slots, locks, merged files)
import ctrlmem as cm  # noqa: E402  (Live, Image, Recorder, players, entity_of)

NOTES = os.path.join(HERE, "data")   # (learned menus.json / reach.json; the item-name cache)
SHOTS = os.path.join(HERE, "shots")
DEFAULT_SHOTS = SHOTS    # (--shots-dir DIR sets SHOTS: a kit run puts every picture in its own run folder, so a later
#                           run's shot of the same name can never overwrite it; the default folder keeps a copy)


def mirror_shot(path):
    """A copy of a picture saved in a run's shots folder into the default folder (where older tools and notes look for
    it). Never an error: the run folder's file is the record."""
    try:
        if os.path.normcase(os.path.abspath(os.path.dirname(path))) != os.path.normcase(os.path.abspath(DEFAULT_SHOTS)):
            import shutil
            os.makedirs(DEFAULT_SHOTS, exist_ok=True)
            shutil.copy2(path, os.path.join(DEFAULT_SHOTS, os.path.basename(path)))
    except OSError:
        pass


def game_pid(exe=None):
    """The process of the game: of this exe (a full path or a name), else of any that runs under one of the game's names."""
    sys.path.insert(0, os.path.join(REPO, "tools"))
    from hodlib import procs
    return next((p for p in map(procs.find_pid, [exe] if exe else hs_slots.game_names()) if p), None)


PAD_ADDR = ("127.0.0.1", 47615)
PAD_BUTTONS = {"A", "B", "X", "Y", "RB", "LB", "R", "L", "D", "U", "START", "BACK", "LS", "RS", "LT", "RT", "LSU"}  # paddaemon
GAME_STATE = 0x82933588   # GameData; +0xFC1 the local player's character id [proxy roster.h kGdCharId]
REACH_CAP = 160.0         # (px: a learned reach box beyond this from the feet is not the body's swing)
REACH_FRONT_X = 2.0       # (a learned front is capped at this times the move's default front (MOVES): one box wrongly
#                           taken for Soma's swing stored front 157.5 for x/char1 (HEAD 60) and the planner stood ~16 px
#                           short; 65 swings "attack box seen, no overlap", 0 damage [game 2026-12-07 BRC-M])
# Run-only reach cuts (short_front / short_up, from swings that missed) have a floor and recover: one odd box once cut
# the up reach to a few px, every ground target then read as above the swing (hs_play air_target) and only jump attacks
# followed, all missing, and only a hit could undo the cut [GTC 4 batches 17-21 RYU_OWN, 911eb6e0: 42 of 45 swings
# 0 damage; other runs logged "swing reached 14 px up, planned 93: planning with 14"]. A missing swing whose box
# reached over the cut value raises it again.
FRONT_TRIM_MIN = 16.0     # (px: a missing swing's front under this is a partial box, never a cut)
UP_TRIM_MIN = 20.0        # (px: the same for the up reach)
BACK_EDGE_PX = 8.0        # (px the near hurt edge stays inside the front when a strike stands farther: stand_gap)
MISS_STEP_MIN_GAP = 10.0  # (px: a strike stepped closer after misses still stands this far from the near hurt edge)
TELEPORT_PX = 96.0        # (strike: a target x jump of more than this between two reads is a teleport: re-aim)
TELEPORT_RENEW = 3        # (re-aims per strike; each gives the walk its whole timeout again from the teleport,
TELEPORT_CAP = 2.0        #  within TELEPORT_CAP x the timeout in all [GTC 4 batch 11 OS_COUNT: 11 of 15 strikes
#                           "approach E2: timeout after 4 s", the Count teleporting x 928 -> 2768 -> 895])
CLOSE_IN_PX, CLOSE_IN_TRIES = 12.0, 3   # (strike: after a swing whose attack box fell short, swing again nearer;
#                                          at most CLOSE_IN_TRIES swings for it)
JUMP_HOLD = 0.3           # (s A is held for a jump, by walk and calib-jump alike)

# ---- addresses and offsets (HarmonyRecomp v0.6.0). Tags: [code] read in the recompiled code; [proxy] used by the proxy's
# game-tested helpers; [data] used in earlier game-test scripts and seen right; [docs] FIELD_CATALOGUE / ENEMY_AI
# notes, not checked by these scripts; [guess] inferred, confirm in LIVE_CHECK.md.
ENTITY_MANAGER = cm.ENTITY_MANAGER   # 0x8291D9F0: +0xAC table begin, +0xB0 end; 16-byte entries (handle, object)
STAGE = 0x8291D918                   # stage/collision world: +4/+8 per-area list vector, +16 map header, +20 cells, +24 overlay
CAMERA = 0x8291D9B8                  # camera object: +664 zoom, +736/+740 scroll, +744/+748 shake
BUF_W, BUF_H = 0x8291CFB8, 0x8291CFAC  # back buffer size (s32)
OFFSETS = [
    ("entity table", "*(0x8291D9F0)+0xAC .. +0xB0, entry = handle, object", "[code] sub_82233228; ctrlmem"),
    ("entity kind", "object+8: 0x2 player, 0x4 enemy", "[code] colview_owner / 823C4EC8 owner tests"),
    ("handle free list", "0x1000 rows; head row *(mgr+0xB8), tail +0xBC, next row+0xC; rows 1..4095 usable",
     "[code] 825BE978 / 825BEAE8 / 825BE380 (hs_limits)"),
    ("file records", "*(0x8291D9E8): +0 count (0x800), +8 0x34-byte records, free head index +0x78, next rec+0x2C",
     "[code] 825B45E0 / 825B5568 (hs_limits)"),
    ("player list", "*(*(0x8291D968)+0x14) 6 handles; number object+0x938", "[code]+[proxy] ctrlmem"),
    ("player ctrl/body", "ctrl = object+0x924, body = ctrl+0x58", "[proxy] gc::player_of"),
    ("player x/y (feet)", "object+0x8D4 / +0x8D8 + box bottom +0x98C + 1", "[code] 8244A450 box builder, 82455AD0 floor probe"),
    ("player x (alt)", "body+328", "[data] strike.py/drv15 xnow"),
    ("player default hurt box", "x + object+0x980/+0x988, y + +0x984/+0x98C", "[code]+[data] PLAYER_DEFAULT_HURTBOX"),
    ("player state", "ctrl+572 (prev +576, next +580)", "[proxy] charhost kStateAt"),
    ("player facing", "ctrl+0x250 == 1 left", "[proxy] FIELD_CATALOGUE"),
    ("player HP / MP", "body+4 / body+8 (f32)", "[proxy] gc::alive / set_mp"),
    ("enemy x/y (feet)", "object+0x58 / +0x5C", "[data] drv15 wpos, strike.py; [docs] ENEMY_AI 4.1"),
    ("enemy velocity", "object+0x80 / +0x84", "[data] drv15 pin writes; [docs]"),
    ("enemy facing", "object+0x78 f32, > 0 right", "[docs] ENEMY_AI 4.1 (not checked)"),
    ("enemy HP / max", "object+0x98 / +0x9C (f32)", "[code] ENEMY_AI 5.2 stand-in+152/156; [data] strike.py"),
    ("enemy kind name", "*(object+0xC0)+0x50 C string", "[data] strike.py/drv15"),
    ("enemy dead / dying", "u8 object+0x17 / u8 object+0x1D2", "[docs] FIELD_CATALOGUE / ENEMY_AI 5.2"),
    ("enemy handle", "object+4 (attack owner = stand-in+4)", "[code] ENEMY_AI 5.1"),
    ("collision lists", "L = (*(*(0x8291D918)+4))[area byte]", "[code] sub_823C4C40"),
    ("list count", "(*(stage+8) - *(stage+4)) / 4", "[guess] vector end beside begin"),
    ("list vectors by side", "L+36..+40 side 0x80000000, L+52..+56 side 0x40000000, L+68..+72 side 0",
     "[code] 823C4C40 / 823C4E00"),
    ("record (44 B)", "+0 id, +4 flags, +8 area, +12 shape copy, +16 source, +20 owner", "[code] 823C4C40"),
    ("shape", "+4 kind: 1 rect (+8..+20 corners), 2 circle (r +8, centre +16/+20), 3 quad (+8..+36)",
     "[proxy] gc::shape_bounds"),
    ("box role", "flags 0x2 attack, 0x10 guard, 0x8 hurt, else body", "[proxy] familiars filter; [guess] for players"),
    ("box deals damage", "flags 0x1 (with 0x8 too = contact damage)",
     "[live 12-06] Soma's axe swing = one 0x80020021 record sweeping the arc; zombie touch = its 0x40000009 hurt box"),
    ("records lifetime", "cleared and re-registered each frame (823C4BA8 empties a vector)",
     "[code] clear; [guess] a read can land between clear and refill: best of 3 reads"),
    ("map header", "*(stage+16): u16 +4 width cells, +6 height cells", "[code]+[proxy] stage_size"),
    ("cells", "u16 at *(stage+20) row-major: low byte code, high byte room; u8 overlay *(stage+24) wins if non-zero",
     "[code] sub_823C31D8, collshapes.h cell_raw"),
    ("camera", "sx = x*zoom - [+736], sy = y*zoom + [+740] (back buffer px)", "[code] 824731F0; not game-checked"),
    ("cell size", "16 px; off-map reads 0x03", "[code]"),
    ("walls", "non-slope code with 0x02, except 0x2x top halves (wall probes miss them)", "[code]+game-tested memory"),
    ("jump height", "--max-step 3 cells default", "[guess] calib-jump measures it"),
    # parts 5-11 (details and the rest in each hs_*.py docstring)
    ("menu book", "*(*(0x8291D954)); +832 slot, page = *(+800 + 8*slot); +916 state", "[data]+[code] 82417A60"),
    ("menu page", "+128 type, +136 next, +153 done, +156 data; vtable+12 = update thunk", "[code] 82417A60"),
    ("menu cursor", "page data + offset per update handler (hs_menu.HANDLERS)", "[code] scan; [guess] most types"),
    ("presence", "u8 GameData+0x1013: 0 title 2 main 3 SP 4/5 stage 6 chapter 7 lobby", "[code]+[data]"),
    ("message box", "*(0x8291D8EC)+40 == -2 while open", "[code]+[proxy]"),
    ("stage manager", "*(0x8291D9C8): +4 state, +0x50 elapsed, +0x64 limit, +0x4C result", "[game] TIME_LIMIT"),
    ("save model", "0x829345A0: equip +0x28+(id-1)*60 (15 u32), inventory +0x3E8+id", "[docs]+[data]"),
    ("gold", "u32 GameData+13452", "[docs] SHOP_RE"),
    ("player max HP", "body+0x10 + body+0x1C", "[proxy] Dana mods"),
    ("player hit lock", "u8 entity+0x9A0 (a reaction hit's i-frames)", "[code] 8244BF10"),
    ("player invulnerability", "u32 entity+0xB38", "[code] spec 8244A450"),
    ("field item (drop)", "vtable 0x821E57A0; +64 id, +68 type, +129 armed, +130 done, x/y +0x58", "[code] 82373940"),
    ("enemy net id / pending", "u16 +552 / f32 +576 incoming damage", "[code] sub_8224B5F0"),
    ("session object", "*(0x829034E0+32) (host test is virtual on it)", "[code] 82441B00"),
    ("sound", "Core Audio session peak per pid", "[docs] MS Core Audio"),
]


def is_ptr(a):
    return 0x10000 <= a < 0xFFFF0000


class Mem:
    """Typed reads over a ctrlmem reader (Live, Image or Recorder); None/0 when unreadable."""

    def __init__(self, m):
        self.m = m

    def raw(self, a, n):
        return self.m.read(a, n) if a and n > 0 else None

    def u32(self, a):
        d = self.raw(a, 4)
        return struct.unpack(">I", d)[0] if d else 0

    def s32(self, a):
        d = self.raw(a, 4)
        return struct.unpack(">i", d)[0] if d else 0

    def f32(self, a):
        d = self.raw(a, 4)
        v = struct.unpack(">f", d)[0] if d else float("nan")
        return v

    def u8(self, a):
        d = self.raw(a, 1)
        return d[0] if d else 0

    def cstr(self, a, n=16):
        d = self.raw(a, n)
        return d.split(b"\0")[0].decode("latin-1") if d else ""


def vector(mem, a, stride=4):
    """The bytes of the game's vector whose begin / end pointers are at a / a + 4: b"" when it is empty, None when it
    isn't sane (no pointers, a size that is no multiple of stride, memory that isn't there). No cap on the count: it
    is read a page at a time, so a wrong end stops where the memory does."""
    b, e = mem.u32(a), mem.u32(a + 4)
    if not 0 < b <= e or (e - b) % stride:
        return None
    out = []
    while b < e:
        d = mem.raw(b, min(e - b, 4096 - b % 4096))
        if not d:
            return None
        out.append(d)
        b += len(d)
    return b"".join(out)


def fin(*v):
    """Every value is a finite number. Whole numbers too: the game API writes 1172.0 as 1172, which JSON reads as an int."""
    return all(isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x) for x in v)


# ---------------------------------------------------------------------------------------------------------- sense
ROLE_NAMES = {"attack", "guard", "hurt", "body"}


def role_of(flags):
    """0x1 without 0x8 = a weapon's attack box [live 12-06: Soma's axe swing 0x80020021]; 0x1 with 0x8 = a hurt box
    that also deals contact damage (zombie 0x40000009), kept as "hurt" (attack_boxes adds it)."""
    return ("attack" if flags & 2 or (flags & 1 and not flags & 0x18) else "guard" if flags & 0x10 else
            "hurt" if flags & 8 else "body")


def read_shape(mem, shape):
    """(kind, x0, y0, x1, y1, points) of a collision shape, or None."""
    d = mem.raw(shape, 40) if is_ptr(shape) else None
    if not d:
        return None
    kind = struct.unpack_from(">I", d, 4)[0]
    f = struct.unpack_from(">8f", d, 8)
    if kind == 1:
        ax, ay, bx, by = f[:4]
        pts = [(ax, ay), (bx, by)]
        box = (min(ax, bx), min(ay, by), max(ax, bx), max(ay, by))
    elif kind == 2:
        r, cx, cy = f[0], f[2], f[3]
        if not (r > 0):
            return None
        pts = [(cx, cy, r)]
        box = (cx - r, cy - r, cx + r, cy + r)
    elif kind == 3:
        pts = [(f[2 * i], f[2 * i + 1]) for i in range(4)]
        box = (min(p[0] for p in pts), min(p[1] for p in pts), max(p[0] for p in pts), max(p[1] for p in pts))
    else:
        return None
    if not fin(*[float(v) for v in box]) or box[2] - box[0] > 4096 or box[3] - box[1] > 4096:
        return None
    return (kind,) + box + (pts,)


class Sense:
    def __init__(self, m):
        self.mem = Mem(m)
        self.m = m

    # -- entities
    def table(self):
        """[(handle, object)] of the entity table's live entries."""
        mem = self.mem
        mgr = mem.u32(ENTITY_MANAGER)
        if not is_ptr(mgr):
            return []
        t, e = mem.u32(mgr + 0xAC), mem.u32(mgr + 0xB0)
        if not is_ptr(t) or e < t or e - t > 0x100000 or (e - t) % 16:
            return []
        raw = mem.raw(t, e - t) or b""
        out = []
        for i in range(len(raw) // 16):
            h, o = struct.unpack_from(">II", raw, i * 16)
            if h and is_ptr(o):
                out.append((h, o))
        return out

    def entities(self, everything=False):
        mem = self.mem
        slots = {v[0]: (k, v[1], v[2]) for k, v in cm.players(self.m).items()}
        out = []
        for h, o in self.table():
            fl = mem.u32(o + 8)
            if o in slots or fl & 2:
                slot, ctrl, body = slots.get(o, (0, mem.u32(o + 0x924), 0))
                body = body or (mem.u32(ctrl + 0x58) if is_ptr(ctrl) else 0)
                x, y = mem.f32(o + 0x8D4), mem.f32(o + 0x8D8)
                d = mem.raw(o + 0x980, 16)
                dbox = struct.unpack(">4f", d) if d else None
                ent = dict(tag="P%d" % slot if slot else "P?%X" % (h & 0xFFFF), kind="P", handle=h, obj=o,
                           slot=slot, name="player%d" % slot, x=x, pos_y=y,
                           y=cm.feet_y(y, dbox[3] if dbox else None),
                           face=-1 if (is_ptr(ctrl) and mem.s32(ctrl + 0x250) == 1) else 1,
                           hp=mem.f32(body + 4) if is_ptr(body) else float("nan"), hpmax=float("nan"),
                           state=mem.s32(ctrl + 572) if is_ptr(ctrl) else -1,
                           x_body=mem.f32(body + 328) if is_ptr(body) else float("nan"), ctrl=ctrl, body=body,
                           dead=0, boxes=[])
                if dbox and fin(x, y, *dbox):
                    ent["default_hurt"] = (x + dbox[0], y + dbox[1], x + dbox[2], y + dbox[3])
                out.append(ent)
            elif fl & 4:
                rec = mem.u32(o + 0xC0)
                out.append(dict(tag="E%d" % (h & 0xFFFF), kind="E", handle=h, obj=o, slot=0,
                                name=mem.cstr(rec + 0x50) if is_ptr(rec) else "?",
                                x=mem.f32(o + 0x58), y=mem.f32(o + 0x5C), vx=mem.f32(o + 0x80), vy=mem.f32(o + 0x84),
                                face=1 if mem.f32(o + 0x78) > 0 else -1, hp=mem.f32(o + 0x98),
                                hpmax=mem.f32(o + 0x9C), state=-1, dead=mem.u8(o + 0x17) | (mem.u8(o + 0x1D2) << 1),
                                boxes=[]))
            elif everything:
                out.append(dict(tag="O%d" % (h & 0xFFFF), kind="O", handle=h, obj=o, slot=0, name="flags=%X" % fl,
                                x=float("nan"), y=float("nan"), face=0, hp=float("nan"), hpmax=float("nan"),
                                state=-1, dead=0, boxes=[]))
        return out

    # -- collision records
    def records_once(self):
        mem = self.mem
        st = mem.u32(STAGE)
        if not is_ptr(st):
            return []
        lb, le = mem.u32(st + 4), mem.u32(st + 8)
        n = (le - lb) // 4 if is_ptr(lb) and le >= lb and (le - lb) % 4 == 0 and le - lb <= 4096 else 0
        lists = mem.raw(lb, 4 * n) if n else None
        out = []
        for k in range(n if lists else 0):
            L = struct.unpack_from(">I", lists, 4 * k)[0]
            if not is_ptr(L):
                continue
            for off, side in ((32, 0x80000000), (48, 0x40000000), (64, 0)):
                b, e = mem.u32(L + off + 4), mem.u32(L + off + 8)
                if not is_ptr(b) or e < b or (e - b) % 4 or e - b > 8192:
                    continue
                ptrs = mem.raw(b, e - b) or b""
                for i in range(len(ptrs) // 4):
                    r = struct.unpack_from(">I", ptrs, 4 * i)[0]
                    d = mem.raw(r, 24) if is_ptr(r) else None
                    if not d:
                        continue
                    rid, flags, area, shape, src, own = struct.unpack(">IIBxxxIII", d)
                    sh = read_shape(mem, shape)
                    if not sh:
                        continue
                    out.append(dict(list=k, side=side, flags=flags, area=area, src=src, owner=own,
                                    role=role_of(flags), shape=sh[0], box=sh[1:5], pts=sh[5]))
        return out

    def records(self, tries=3):
        """The fullest of a few reads (the game empties and refills the lists every frame)."""
        best = []
        for i in range(tries):
            r = self.records_once()
            if len(r) > len(best):
                best = r
            if i + 1 < tries and isinstance(self.m, (cm.Live, cm.Recorder)):
                time.sleep(0.003)
        return best

    def frame(self, everything=False, tries=3):
        ents = self.entities(everything)
        recs = self.records(tries)
        byh = {e["handle"]: e for e in ents}
        for r in recs:
            e = byh.get(r["owner"]) or byh.get(r["src"])
            r["who"] = e["tag"] if e else "-"
            if e:
                e["boxes"].append(r)
        return dict(t=time.time(), entities=ents, records=recs)


def hurt_box(ent):
    """The entity's hurt box: union of its registered hurt records, else the player default box, else a guess."""
    hs = [r["box"] for r in ent["boxes"] if r["role"] == "hurt"]
    if hs:
        return (min(b[0] for b in hs), min(b[1] for b in hs), max(b[2] for b in hs), max(b[3] for b in hs)), "list"
    if ent.get("default_hurt"):
        return ent["default_hurt"], "default"
    if fin(ent["x"], ent["y"]):
        return (ent["x"] - 8, ent["y"] - 32, ent["x"] + 8, ent["y"]), "guess"
    return None, "none"


# Strike aim with several hurt records (GTC 4 batch 12, Ryukotsuki form 3: 26 jump attacks planned on the union of his
# hurt records, which reached ~48 px in front of his own 16 px box, all missed). HIT_RECORDS: entity name -> the
# horizontal extent (relative to x, by facing) of the hurt record a hit landed on in this run.
HIT_RECORDS = {}
HIT_MATCH_PX = 6.0        # (px each edge of a record may differ from the remembered one and still be it)
BODY_TOL_PX = 4.0         # (px a record may miss the body's x and still count as over it)


def _rel_x(ent, b):
    """(left, right) of box b relative to the entity's x, as if it faced right."""
    x, d = ent["x"], -1 if ent.get("face", 1) < 0 else 1
    a, c = (b[0] - x) * d, (b[2] - x) * d
    return (min(a, c), max(a, c))


def strike_box(ent):
    """(box, source) a strike aims at when no part is given. One hurt record (or none): hurt_box(ent). Several: the
    record a hit of this run landed on ("hit", HIT_RECORDS), else the union of the records over the body's x ("body":
    a head and a body stay one box, a record off to one side, such as an attack part, is dropped), else the record
    nearest the body's x. hurt_box's union of all records put the stand spot ~40 px short of a 16 px body."""
    recs = [r["box"] for r in ent["boxes"] if r["role"] == "hurt"]
    if len(recs) < 2 or not isinstance(ent.get("x"), (int, float)) or not fin(ent["x"]):
        return hurt_box(ent)
    want = HIT_RECORDS.get(ent.get("name"))
    if want:
        best = min(recs, key=lambda b: max(abs(v - w) for v, w in zip(_rel_x(ent, b), want)))
        if max(abs(v - w) for v, w in zip(_rel_x(ent, best), want)) <= HIT_MATCH_PX:
            return best, "hit"
    x = ent["x"]
    over = [b for b in recs if b[0] - BODY_TOL_PX <= x <= b[2] + BODY_TOL_PX]
    if not over:
        over = [min(recs, key=lambda b: abs((b[0] + b[2]) / 2.0 - x))]
    return (min(b[0] for b in over), min(b[1] for b in over), max(b[2] for b in over), max(b[3] for b in over)), "body"


def note_hit(ent, atk):
    """After a hit read as an HP drop: remember which of the entity's hurt records the player's attack boxes atk
    overlapped (the narrowest), so strike_box aims at it next time. Only for entities with several hurt records."""
    recs = [r["box"] for r in ent["boxes"] if r["role"] == "hurt"] if ent else []
    if len(recs) < 2 or not isinstance(ent.get("x"), (int, float)) or not fin(ent["x"]) or not ent.get("name"):
        return None
    hit = [b for b in recs if any(overlaps(a, b) for a in atk)]
    if not hit:
        return None
    b = min(hit, key=lambda b: b[2] - b[0])
    HIT_RECORDS[ent["name"]] = _rel_x(ent, b)
    return b


def aimed_box(ent, aim=None):
    """(box, source) a strike aims at: aim(ent) when given and it finds a box (one hurt part of a boss whose parts take
    different damage, T-sense-boss-weak-points: "part"), else strike_box(ent)."""
    b = aim(ent) if aim else None
    return (b, "part") if b else strike_box(ent)


def attack_boxes(ent):
    """Boxes that deal damage: attack records, plus hurt records with 0x1 (contact damage, e.g. a zombie's body)."""
    return [r["box"] for r in ent["boxes"] if r["role"] == "attack" or (r["role"] == "hurt" and r.get("flags", 0) & 1)]


def overlaps(a, b):
    return a and b and a[0] <= b[2] and b[0] <= a[2] and a[1] <= b[3] and b[1] <= a[3]


def fmt_box(b):
    return "[%d,%d,%d,%d]" % tuple(round(v) for v in b) if b else "-"


def fmt_ent(e):
    hb, src = hurt_box(e)
    atk = attack_boxes(e)
    hp = ("%.0f/%.0f" % (e["hp"], e["hpmax"])) if fin(e["hpmax"]) else "%.0f" % e["hp"] if fin(e["hp"]) else "?"
    s = "%-6s %-10s x=%7.1f y=%7.1f face=%s hp=%s" % (e["tag"], e["name"][:10], e["x"], e["y"],
                                                       "L" if e["face"] < 0 else "R", hp)
    if e["kind"] == "P":
        s += " st=%d" % e["state"]
    if e["dead"]:
        s += " dead=%d" % e["dead"]
    s += " hurt=%s(%s)" % (fmt_box(hb), src)
    if atk:
        s += " atk=" + ",".join(fmt_box(b) for b in atk)
    g = [r["box"] for r in e["boxes"] if r["role"] == "guard"]
    if g:
        s += " guard=" + ",".join(fmt_box(b) for b in g)
    return s


# ------------------------------------------------------------------------------------------------------------ map
def code_class(c):
    """Class of a collision code (game-collision-bits; HITBOX_OVERLAY_DESIGN §3)."""
    if c == 0:
        return "empty"
    if c & 0xC0:
        return "slope"
    if c & 0x08:
        return "water"
    if c & 0x04 and (c >> 4) & 3 in (0, 1):   # (the player's hazard check 8244BB88: pieces 0 and 1 only)
        return "hazard"
    if c & 0x04 and c & 1:   # (0x25 / 0x35: full-cell ledges like 0x01 [code game-collision-bits])
        return "platform"
    if c & 0x30 == 0x20 and c & 3:
        return "half_top"
    if c & 0x30 == 0x30 and c & 3:
        return "half_bottom"
    if c & 3 == 3 or c == 0xFF:
        return "solid"
    if c & 1:
        return "platform"
    if c & 2:
        return "ceiling"
    return "other"


def is_wall(c):
    """Stops a walk from the side: a non-slope code with 0x02, except top halves 0x2x (the wall probes miss them)."""
    return bool(c and not (c & 0xC0) and c & 2 and (c & 0x30) != 0x20)


class Grid:
    def __init__(self, w, h, codes, rooms, src):
        self.w, self.h, self.codes, self.rooms, self.src = w, h, codes, rooms, src
        self.shapes = 0   # (cells hs_shapes swapped for stand-ins)

    @staticmethod
    def from_memory(mem):
        st = mem.u32(STAGE)
        hd = mem.u32(st + 16) if is_ptr(st) else 0
        if not is_ptr(hd):
            return None
        d = mem.raw(hd + 4, 4)
        if not d:
            return None
        w, h = struct.unpack(">HH", d)
        if not (0 < w <= 4096 and 0 < h <= 4096):
            return None
        cells, lay = mem.u32(st + 20), mem.u32(st + 24)
        main = mem.raw(cells, 2 * w * h) if is_ptr(cells) else None
        over = mem.raw(lay, w * h) if is_ptr(lay) else None
        codes, rooms = bytearray(w * h), bytearray(w * h)
        for i in range(w * h):
            v = struct.unpack_from(">H", main, 2 * i)[0] if main else 3
            o = over[i] if over else 0
            codes[i] = o if o else v & 0xFF
            rooms[i] = (v >> 8) & 0xFF if main else 0
        g = Grid(w, h, codes, rooms, "memory")
        try:   # (codes 0x10-0x1F: the start's collision shapes as stock stand-ins, not raw 0x14 "hazards": hs_shapes)
            import hs_shapes
            hs_shapes.apply_live(g, mem)
        except Exception:   # noqa: BLE001  (unreadable table: the codes stay raw)
            pass
        return g

    @staticmethod
    def from_level(path):
        import base64
        p = json.load(open(path, encoding="utf-8"))
        w, h = p["width"], p["height"]
        if p.get("hit32"):   # a level with a room above 255: the game's ids (hodlib/roomids.py), as the export gives them
            tools = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
            if tools not in sys.path:
                sys.path.insert(0, tools)
            from hodlib import build_package, roomids
            game, shape_src, _asg = build_package.apply_room_ids(p, roomids.project_hit(p, w * h), w, h)
            hit = game.astype("<u2").tobytes()
            p = dict(p, collision_shapes=shape_src.get("collision_shapes"))
        else:
            hit = base64.b64decode(p["hit"])
        g = Grid(w, h, bytearray(hit[0::2]), bytearray(hit[1::2]), os.path.basename(path))
        import hs_shapes   # (the level's collision shapes as stock stand-ins: hs_shapes.level_table)
        hs_shapes.apply_level(g, p)
        return g

    def code(self, cx, cy):
        if 0 <= cx < self.w and 0 <= cy < self.h:
            return self.codes[cy * self.w + cx]
        return 3

    def room(self, cx, cy):
        return self.rooms[cy * self.w + cx] if 0 <= cx < self.w and 0 <= cy < self.h else 0

    def room_bounds(self, r):
        xs = [i % self.w for i in range(self.w * self.h) if self.rooms[i] == r]
        ys = [i // self.w for i in range(self.w * self.h) if self.rooms[i] == r]
        if not xs:
            return None
        return (min(xs) * 16, min(ys) * 16, (max(xs) + 1) * 16, (max(ys) + 1) * 16)

    def wall_ahead(self, x, y, d, look=12.0, half=4.0):
        """(cells of wall stacked from the feet row in the column just ahead, wall x edge, hazard ahead)."""
        cx = cell(x + d * (half + look))
        row = cell(y - 1)
        h = 0
        while h < 16 and is_wall(self.code(cx, row - h)):
            h += 1
        hz = code_class(self.code(cx, row)) == "hazard"
        return h, (cx * 16 if d > 0 else cx * 16 + 16), hz

    def floor_below(self, x, y):
        """y of the first floor surface at or under feet y (cell top; +8 for 0x31/0x33 halves), or None."""
        cx, row = cell(x), cell(y)
        for r in range(row, min(self.h, row + 64)):
            c = self.code(cx, r)
            if c & 0xC0:
                return r * 16   # (a slope: its cell top as an estimate)
            if c & 1 or c & 3 == 3:
                return r * 16 + (8 if c & 0x30 == 0x30 else 0)
        return None


def cell(v):
    return int(math.floor(v / 16.0))


class Camera:
    def __init__(self, zoom, sx, sy, bw, bh, src):
        self.zoom, self.sx, self.sy, self.bw, self.bh, self.src = zoom, sx, sy, bw, bh, src

    @staticmethod
    def from_memory(mem):
        cam = mem.u32(CAMERA)
        if not is_ptr(cam):
            return None
        z, sx, sy = mem.f32(cam + 664), mem.f32(cam + 736), mem.f32(cam + 740)
        bw, bh = mem.s32(BUF_W), mem.s32(BUF_H)
        if not (fin(z, sx, sy) and 1e-3 < z < 1e3 and 0 < bw < 16384 and 0 < bh < 16384):
            return None
        return Camera(z, sx, sy, bw, bh, "memory")

    @staticmethod
    def centred(x, y, bw=1280, bh=720, zoom=1.0):
        """A made-up view centred on (x, y), for the offline checks only: never drawn on a game's picture."""
        return Camera(zoom, x * zoom - bw / 2, bh / 2 - y * zoom, bw, bh, "made-up")

    def to_screen(self, x, y):
        return x * self.zoom - self.sx, y * self.zoom + self.sy

    def to_world(self, sx, sy):
        return (sx + self.sx) / self.zoom, (sy - self.sy) / self.zoom

    def view(self):
        x0, y0 = self.to_world(0, 0)
        x1, y1 = self.to_world(self.bw, self.bh)
        return x0, y0, x1, y1


# -------------------------------------------------------------------------------------------------------- overlay
COLORS = {"attackP": (255, 128, 0), "attackE": (255, 32, 32), "hurt": (48, 255, 96), "guard": (255, 224, 64),
          "body": (192, 192, 192), "default": (48, 200, 255),
          "solid": (48, 112, 255), "platform": (64, 224, 255), "ceiling": (160, 96, 255), "half_top": (128, 168, 255),
          "half_bottom": (128, 168, 255), "slope": (32, 192, 160), "hazard": (255, 48, 192), "water": (32, 64, 192),
          "other": (255, 255, 255)}


def overlay(fr, grid, cam, base=None, scale=0.5, title=""):
    """An RGB PIL image: base (a capture, any size) or black, at `scale` of the back buffer, with cells, boxes and
    entity markers drawn in screen space. No camera (cam None): nothing is drawn but the words "camera unknown"."""
    from PIL import Image, ImageDraw
    bw, bh = (cam.bw, cam.bh) if cam else (1280, 720)
    W, H = max(1, int(bw * scale)), max(1, int(bh * scale))
    im = base.resize((W, H)).convert("RGBA") if base is not None else Image.new("RGBA", (W, H), (0, 0, 0, 255))
    lay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    dr = ImageDraw.Draw(lay)
    if not cam:
        dr.text((3, 3), (title + " camera unknown").strip(), fill=(255, 255, 255, 255))
        return Image.alpha_composite(im, lay).convert("RGB")

    def S(x, y):
        sx, sy = cam.to_screen(x, y)
        return sx * scale, sy * scale

    if grid and S(16, 0)[0] - S(0, 0)[0] >= 1:   # (a large level seen whole: cells under a pixel can't be drawn, and there are millions)
        x0, y0, x1, y1 = cam.view()
        for cy in range(max(0, cell(y0)), min(grid.h, cell(y1) + 1)):
            for cx in range(max(0, cell(x0)), min(grid.w, cell(x1) + 1)):
                k = code_class(grid.code(cx, cy))
                if k == "empty":
                    continue
                a, b = S(cx * 16, cy * 16 + (8 if k == "half_bottom" else 0))
                c, d = S(cx * 16 + 16, cy * 16 + (8 if k == "half_top" else 16))
                col = COLORS.get(k, COLORS["other"])
                dr.rectangle([a, b, max(a, c - 1), max(b, d - 1)], fill=col + (70,), outline=col + (160,))
    for r in fr["records"]:
        who = r.get("who", "-")
        key = ("attack" + ("P" if who.startswith("P") else "E")) if r["role"] == "attack" else r["role"]
        col = COLORS[key]
        if r["shape"] == 3:
            dr.polygon([S(*p) for p in r["pts"]], outline=col + (255,), fill=col + (50,))
        elif r["shape"] == 2:
            cx, cy, rad = r["pts"][0]
            a, b = S(cx - rad, cy - rad)
            c, d = S(cx + rad, cy + rad)
            dr.ellipse([a, b, c, d], outline=col + (255,), fill=col + (50,))
        else:
            a, b = S(r["box"][0], r["box"][1])
            c, d = S(r["box"][2], r["box"][3])
            dr.rectangle([a, b, c, d], outline=col + (255,), fill=col + (50,))
    for e in fr["entities"]:
        if not fin(e["x"], e["y"]):
            continue
        if e.get("default_hurt") and not any(r["role"] == "hurt" for r in e["boxes"]):
            a, b = S(*e["default_hurt"][:2])
            c, d = S(*e["default_hurt"][2:])
            dr.rectangle([a, b, c, d], outline=COLORS["default"] + (255,))
        px, py = S(e["x"], e["y"])
        col = (255, 255, 0) if e["kind"] == "P" else (255, 80, 80)
        dr.line([px - 4, py, px + 4, py], fill=col + (255,))
        dr.line([px, py - 4, px, py + 4], fill=col + (255,))
        dr.line([px, py - 6, px + 6 * e["face"], py - 6], fill=col + (255,))
        # (PIL's default bitmap font draws a space only a pixel or two wide at the shot's scale, so "DLL_aBBA 999920"
        # read as one word: " | hp " between name and value keeps them apart)
        lab = "%s %s%s" % (e["tag"], e["name"][:8], " | hp %.0f" % e["hp"] if fin(e["hp"]) else "")
        dr.text((px + 3, py + 2), lab, fill=col + (255,))
    dr.text((3, 3), (title + " cam=%s" % cam.src).strip(), fill=(255, 255, 255, 255))
    return Image.alpha_composite(im, lay).convert("RGB")


def window_of_pid(pid):
    """The largest visible top-level window of a process (no focus change)."""
    import ctypes
    import ctypes.wintypes as wt
    u = ctypes.windll.user32
    best = [None, 0]

    @ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)
    def cb(h, _):
        p = wt.DWORD()
        u.GetWindowThreadProcessId(h, ctypes.byref(p))
        if p.value == pid and u.IsWindowVisible(h) and not u.GetWindow(h, 4):
            r = wt.RECT()
            u.GetClientRect(h, ctypes.byref(r))
            if r.right * r.bottom > best[1]:
                best[:] = [h, r.right * r.bottom]
        return True
    u.EnumWindows(cb, 0)
    return best[0]


# The fork's test keys (HarmonyRecomp src/hod/test_keys.h, HOD_TEST_KEYS=1 in the game's env): a message posted to
# the game window becomes the SDL key event a real press makes, so F6/F2/F7/F11 reach a covered window. SDL itself
# drops key messages for a window without focus, and kits never bring the game to the front. Scripts' hod.key and the
# debug panel's CTRL+INSERT see every key below (the names of hod.key); installs before the test-keys build (no
# test_keystate.h) know F1-F12 and Escape only and log "dropped (not a test key)" for the others.
TEST_KEY_MSG = 0x8000 + 0x0D6B
TEST_KEYS = dict({"F%d" % i: 0x6F + i for i in range(1, 25)}, ESCAPE=0x1B, ESC=0x1B, SHIFT=0x10, CTRL=0x11, ALT=0x12,
                 SPACE=0x20, TAB=0x09, ENTER=0x0D, BACKSPACE=0x08, INSERT=0x2D, DELETE=0x2E, HOME=0x24, END=0x23,
                 PAGEUP=0x21, PAGEDOWN=0x22, UP=0x26, DOWN=0x28, LEFT=0x25, RIGHT=0x27)
TEST_KEYS.update({c: ord(c) for c in "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789"})
TEST_KEYS.update({"NUM%d" % i: 0x60 + i for i in range(10)})


def test_key_codes(press):
    """The virtual-key codes of one press, in the order they go down: "F6", "PAGEUP", "CTRL+INSERT". ValueError when a
    name is unknown or given twice."""
    names = press.upper().split("+")
    bad = [n or "(empty)" for n in names if n not in TEST_KEYS]
    if bad:
        raise ValueError("%s is no test key (F1-F24, A-Z, 0-9, NUM0-NUM9, %s)" % (
            ", ".join(bad), ", ".join(sorted(n for n in TEST_KEYS if len(n) > 2 and n[-1] not in "0123456789"))))
    codes = [TEST_KEYS[n] for n in names]
    if len(set(codes)) != len(codes):
        raise ValueError("%s names a key twice" % press)
    return codes


def cmd_api(args):
    """One game API call -> one JSON line {"ok", "value", "text"}; rc 0 when ok (box_hs api, a kit's api step in the box).
    With --ml-port the box's own Mod Loader (started with --test-api-access) writes the access file of its game first."""
    import hs_api
    import hs_run
    sys.path.insert(0, os.path.join(REPO, "tools"))
    from hodlib import openhodapi as oa
    try:
        a = json.loads(args.api_args or "{}")
        if not isinstance(a, dict):
            raise ValueError("--args is a JSON object")
        if args.ml_port:
            import urllib.error
            import urllib.request
            body = {"file": os.path.abspath(args.access), "levels": [x for x in args.levels.split(",") if x]}
            rq = urllib.request.Request("http://127.0.0.1:%d/api/test/api_access" % args.ml_port,
                                        data=json.dumps(body).encode("utf-8"),
                                        headers={"Content-Type": "application/json", "X-HoD-Loader": "1"})
            try:
                urllib.request.urlopen(rq, timeout=30).read()
            except urllib.error.HTTPError as e:
                raise ValueError("the Mod Loader wrote no access file (%d): %s"
                                 % (e.code, e.read().decode("utf-8", "replace")[:300])) from None
        sense = hs_api.open_sense(args.access)
        try:
            val, ok, text = hs_run.api_step(sense, args.name, a, args.expect_error)
        finally:
            sense.close()
    except (ValueError, OSError, oa.ApiError) as e:
        val, ok, text = None, False, "api %s: %s" % (args.name, e)
    print(json.dumps({"ok": ok, "value": val, "text": text}))
    return 0 if ok else 1


def cmd_key(args):
    """key F6 [CTRL+INSERT ...]: each press down (a combination's keys in order), --hold ms, up (the other way round),
    --gap ms before the next. Posts only, never focus."""
    import ctypes
    import ctypes.wintypes as wt
    names = [k.upper() for k in args.keys]
    try:
        presses = [test_key_codes(k) for k in names]
    except ValueError as e:
        print("FAIL key: %s" % e)
        return 1
    if not args.pid:
        sys.path.insert(0, os.path.join(REPO, "tools"))
        from hodlib import procs
        args.pid = game_pid(args.exe)
    hwnd = window_of_pid(args.pid) if args.pid else None
    if not hwnd:
        print("FAIL key: no game window (pid %s)" % args.pid)
        return 1
    post = ctypes.windll.user32.PostMessageW
    post.argtypes = [wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM]
    post.restype = wt.BOOL
    for i, (k, codes) in enumerate(zip(names, presses)):
        if i:
            time.sleep(args.gap / 1000.0)
        down, why = [], ""
        for c in codes:
            if not post(hwnd, TEST_KEY_MSG, c, 1):
                why = "down failed (error %d)" % ctypes.GetLastError()
                break
            down.append(c)
        if not why:
            time.sleep(args.hold / 1000.0)
        for c in reversed(down):   # (whatever went down goes up again, also after a failure)
            if not post(hwnd, TEST_KEY_MSG, c, 0) and not why:
                why = "up failed (error %d)" % ctypes.GetLastError()
        if why:
            print("FAIL key %s: PostMessage %s" % (k, why))
            return 1
    print("PASS key %s (posted to pid %s; the game logs \"[hod] test key\" only with HOD_TEST_KEYS=1)" %
          (" ".join(names), args.pid))
    return 0


MSGBOX_CLASS = "#32770"   # (the class of every native dialog / MessageBox: the fork's "Game data not found" box)


def msgbox_windows(pid):
    """The visible native message boxes (class #32770) of a process, owned or not, as dicts hwnd/title/text. No
    focus, no input: only enumeration and GetWindowText."""
    import ctypes
    import ctypes.wintypes as wt
    u = ctypes.windll.user32
    found = []

    def text_of(h):
        n = u.GetWindowTextLengthW(h)
        b = ctypes.create_unicode_buffer(n + 1)
        u.GetWindowTextW(h, b, n + 1)
        return b.value

    def cls_of(h):
        b = ctypes.create_unicode_buffer(64)
        u.GetClassNameW(h, b, 64)
        return b.value

    @ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)
    def kid(h, _):
        if cls_of(h) == "Static" and text_of(h):
            found[-1]["statics"].append(text_of(h))
        return True

    @ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)
    def top(h, _):
        p = wt.DWORD()
        u.GetWindowThreadProcessId(h, ctypes.byref(p))
        if p.value == pid and u.IsWindowVisible(h) and cls_of(h) == MSGBOX_CLASS:
            found.append({"hwnd": h, "title": text_of(h), "statics": []})
            u.EnumChildWindows(h, kid, 0)
        return True
    u.EnumWindows(top, 0)
    return [{"hwnd": f["hwnd"], "title": f["title"], "text": " | ".join(f["statics"])} for f in found]


def msgbox_wait(pid, timeout, find=msgbox_windows, sleep=time.sleep, now=time.monotonic):
    """The first native message box of the process, polled until timeout (None when none showed)."""
    t0 = now()
    while True:
        w = find(pid)
        if w:
            return w[0]
        if now() - t0 >= timeout:
            return None
        sleep(0.2)


def cmd_msgbox(args):
    """msgbox [NAME] [--close]: waits (--timeout s) for a native message box (class #32770) of the game's
    process, prints its title and text, saves its picture (PrintWindow, no focus) to shots/NAME.png when NAME is given, and with
    --close posts WM_CLOSE to it and waits until it is gone. For a launch with no game data (setup data none): the
    exe's own error box, which no game memory reads can see."""
    import ctypes
    import ctypes.wintypes as wt
    if not args.pid:
        sys.path.insert(0, os.path.join(REPO, "tools"))
        from hodlib import procs
        args.pid = game_pid(args.exe)
    if not args.pid:
        print("FAIL msgbox: no game process")
        return 1
    box = msgbox_wait(args.pid, args.timeout)
    if not box:
        print("FAIL msgbox: pid %s showed no native message box within %.0f s" % (args.pid, args.timeout))
        return 1
    print("PASS msgbox: pid %s title %s text %s" % (args.pid, json.dumps(box["title"]), json.dumps(box["text"])))
    if args.name:
        import winshot
        os.makedirs(SHOTS, exist_ok=True)
        p = os.path.join(SHOTS, args.name + ".png")
        im = winshot.grab(box["hwnd"])
        if args.scale != 1.0:
            im = im.resize((max(1, round(im.width * args.scale)), max(1, round(im.height * args.scale))))
        im.save(p)
        mirror_shot(p)
        print(p)
    if args.close:
        u = ctypes.windll.user32
        u.PostMessageW.argtypes = [wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM]
        u.PostMessageW.restype = wt.BOOL
        if not u.PostMessageW(box["hwnd"], 0x0010, 0, 0):   # WM_CLOSE
            print("FAIL msgbox: PostMessage WM_CLOSE failed (error %d)" % ctypes.GetLastError())
            return 1
        t0 = time.monotonic()
        while any(w["hwnd"] == box["hwnd"] for w in msgbox_windows(args.pid)):
            if time.monotonic() - t0 > 10:
                print("FAIL msgbox: the box is still there 10 s after WM_CLOSE")
                return 1
            time.sleep(0.1)
        print("PASS msgbox: closed by WM_CLOSE")
    return 0


def cmd_close(args):
    """close: WM_CLOSE posted to the game window (its own close path: the game's shutdown saves its settings), then
    wait until the process ends. Never focus; never a kill (FAIL when it is still running after --timeout s)."""
    import ctypes
    import ctypes.wintypes as wt
    if not args.pid:
        sys.path.insert(0, os.path.join(REPO, "tools"))
        from hodlib import procs
        args.pid = game_pid(args.exe)
    hwnd = window_of_pid(args.pid) if args.pid else None
    if not hwnd:
        print("FAIL close: no game window (pid %s)" % args.pid)
        return 1
    k = ctypes.windll.kernel32
    k.OpenProcess.restype = wt.HANDLE
    h = k.OpenProcess(0x00100000, False, args.pid)   # SYNCHRONIZE
    if not h:
        print("FAIL close: can't open pid %s (error %d)" % (args.pid, ctypes.GetLastError()))
        return 1
    try:
        post = ctypes.windll.user32.PostMessageW
        post.argtypes = [wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM]
        post.restype = wt.BOOL
        if not post(hwnd, 0x0010, 0, 0):   # WM_CLOSE
            print("FAIL close: PostMessage WM_CLOSE failed (error %d)" % ctypes.GetLastError())
            return 1
        k.WaitForSingleObject.argtypes = [wt.HANDLE, wt.DWORD]
        if k.WaitForSingleObject(h, int(args.timeout * 1000)) != 0:
            print("FAIL close: pid %s still running %.0f s after WM_CLOSE" % (args.pid, args.timeout))
            return 1
    finally:
        k.CloseHandle.argtypes = [wt.HANDLE]
        k.CloseHandle(h)
    print("PASS close: pid %s ended after WM_CLOSE" % args.pid)
    return 0


# ------------------------------------------------------------------------------------------------------------ act
class Pad:
    """paddaemon.py client: 'set A,R' holds those buttons until the next line; 'reset' releases all."""

    def __init__(self, addr=PAD_ADDR):
        try:
            self.s = socket.create_connection(addr, timeout=3)
        except OSError as e:
            raise SystemExit("FAIL pad: paddaemon not reachable at %s:%d (%s); start tools/hodsense/paddaemon.py" %
                             (addr + (e,)))
        self.f = self.s.makefile("rw")
        self.now = None

    def send(self, line):
        self.f.write(line + "\n")
        self.f.flush()
        self.f.readline()

    def hold(self, btns):
        btns = [b.upper() for b in btns]
        bad = [b for b in btns if b not in PAD_BUTTONS]
        if bad:
            raise SystemExit("FAIL pad: unknown button %s (known: %s)" % (",".join(bad), " ".join(sorted(PAD_BUTTONS))))
        key = ",".join(sorted(btns))
        if key != self.now:
            self.send("set " + key if key else "reset")
            self.now = key

    def close(self):
        try:
            self.hold([])
        except OSError:
            pass
        for x in (self.f, self.s):   # (the makefile stream too: until it closes, the socket stays connected and
            try:                     # the one-connection daemon serves nobody else [live 2026-12-06])
                x.close()
            except OSError:
                pass


STAMP = os.path.join(NOTES, ".last_menu_press")   # (+ hs_slots.suffix(): a run beside another paces its own game)


def menu_press(pad, btn, hold_ms=100, gap=1.0, sleep=time.sleep, now=time.time):
    """One menu press, at least `gap` s after the last one (any process: the stamp file)."""
    try:
        last = float(open(STAMP + hs_slots.suffix()).read())
    except (OSError, ValueError):
        last = 0.0
    wait = last + gap - now()
    if wait > 0:
        sleep(wait)
    pad.hold([btn])
    sleep(hold_ms / 1000.0)
    pad.hold([])
    try:
        os.makedirs(NOTES, exist_ok=True)
        open(STAMP + hs_slots.suffix(), "w").write("%.3f" % now())
    except OSError:
        pass


# moves: steps of (buttons, ms); "F" = toward the target. reach (front, back, up, down) in px from the feet point,
# facing frame [guess until learned: reach.json keeps the widest attack box seen per move]
MOVES = {
    "x": ([("X", 100)], (40, -8, 48, 0)),
    "y": ([("Y", 100)], (40, -8, 48, 0)),
    "b": ([("B", 100)], (40, -8, 48, 0)),
    "rb": ([("RB", 100)], (32, -8, 40, 0)),
    "up-x": ([("U+X", 120)], (40, -8, 56, 0)),
    "simon": ([("U+X", 120)], (40, -8, 56, 0)),
    "charlotte": ([("RB", 100)], (32, -8, 40, 0)),
    "axe": ([("F", 60), ("_", 60), ("F", 60)], (40, -8, 56, 0)),
}
REACH_FILE = os.path.join(NOTES, "reach.json")


def parse_seq(s):
    out = []
    for part in s.split(","):
        b, _, ms = part.partition(":")
        out.append((b.strip(), int(ms or 100)))
    return out


def load_reach():
    try:
        return json.load(open(REACH_FILE))
    except (OSError, ValueError):
        return {}


def reach_rel(me, b, front_cap=None):
    """An attack box b as the player's reach (front, back, up, down) from the feet by its facing, or None when it is
    beyond REACH_CAP (a projectile or another object's box, not this move's swing) or its front beyond front_cap."""
    rel = sorted(((b[0] - me["x"]) * me["face"], (b[2] - me["x"]) * me["face"]))
    w = (rel[1], rel[0], me["y"] - b[1], me["y"] - b[3])
    cap = REACH_CAP if front_cap is None else min(REACH_CAP, front_cap)
    return w if (-REACH_CAP <= w[1] and w[0] <= cap and abs(w[2]) <= REACH_CAP) else None


def widen(a, b):
    """The union of two reaches (front, back, up, down); either may be None."""
    if not a or not b:
        return a or b
    return (max(a[0], b[0]), min(a[1], b[1]), max(a[2], b[2]), min(a[3], b[3]))


def reach_front_cap(rkey):
    """The largest front a learned reach may have for rkey ("move/charN"): REACH_FRONT_X times the move's default
    front (MOVES; a seq key uses the plain attack's)."""
    move = str(rkey).split("/")[0]
    return REACH_FRONT_X * float((MOVES[move] if move in MOVES else MOVES["x"])[1][0])


def clamp_reach(rkey, r):
    """A reach (front, back, up, down) with its front clamped to reach_front_cap(rkey); None stays None."""
    if not r:
        return None
    r = tuple(float(v) for v in r)
    return (min(r[0], reach_front_cap(rkey)),) + r[1:]


def learned_reach(rkey):
    """The learned reach for rkey from reach.json, front clamped (a bad stored value never moves the stand spot)."""
    return clamp_reach(rkey, load_reach().get(rkey))


def own_attack_boxes(me):
    """The player's own swing boxes: attack records whose owner is this player entity (not records merely attached by
    their source handle, e.g. a shot it fired, and not contact-hurt bodies)."""
    h = me.get("handle")
    return [r["box"] for r in me.get("boxes", ()) if r.get("role") == "attack" and h is not None and
            r.get("owner") == h]


def swing_reach(me, rkey, seen=None):
    """seen widened by the player's own swing boxes this frame, each within reach_front_cap(rkey)."""
    cap = reach_front_cap(rkey)
    for b in own_attack_boxes(me):
        seen = widen(seen, reach_rel(me, b, cap))
    return seen


def learn_reach(rkey, widest):
    """Join a seen reach into reach.json under rkey ("move/charN"). A seen front beyond reach_front_cap(rkey) is not
    stored (not this move's swing); a stored front beyond it is clamped. True when stored."""
    if not widest or widest[0] > reach_front_cap(rkey):
        return False
    def join(r):
        r[rkey] = [round(v, 1) for v in widen(clamp_reach(rkey, r.get(rkey)), tuple(widest))]
    try:
        os.makedirs(NOTES, exist_ok=True)
        hs_slots.merge_json(REACH_FILE, join)   # (another run may learn at the same moment)
        return True
    except OSError:
        return False


def stand_gap(front, closer=0.0):
    """px between the player's feet and the target's near hurt edge for a strike: 2/3 of the front (at least 4), less
    closer (the miss step), but never under MISS_STEP_MIN_GAP because of it (nor more than the plain gap). A negative
    closer stands farther (the step back after misses on top of the target): base - closer, but the near edge stays
    BACK_EDGE_PX inside the front (never nearer than the plain gap)."""
    base = max(4.0, front * 0.66)
    if closer < 0:
        return max(base, min(base - closer, front - BACK_EDGE_PX))
    if closer == 0:
        return base
    return min(base, max(MISS_STEP_MIN_GAP, base - closer))


CLEAR_NEED_PX = 2.0   # (px a guard-clear ground swing must reach into the aimed box: clear_stand)


def swing_box(x, y, d, reach):
    """The ground swing's box (front, back, up, down reach) for a player at feet (x, y) facing d (Actor.strike_once's
    predicted box)."""
    front, back, up, down = reach
    xa, xb = x + d * back, x + d * front
    return (min(xa, xb), y - up, max(xa, xb), y - down)


SHAPE_MAX = 64   # (distinct sub-boxes an Actor keeps per swing key: swing_shapes)


def swing_boxes(x, y, d, reach, shape=None):
    """The swing's boxes for a player at feet (x, y) facing d: one per sub-box of shape (each a reach tuple, the
    player's own attack records seen in its watched swings: Actor.swing_shapes), else the union box (swing_box).
    (The union hides the arc: char1's "x" sweeps down from overhead, its high frames reach 25-35 px out and its far
    ones (32-56 px out) only 53 px up, so the union's top-front corner (60 px out, 74 up) is never swung [GTC 4 batch
    28 RYU_OWN, ryu_own_play_swings.jsonl: 75 ledge swings at 81-129 px in front, the union over his box, 0 overlaps].)"""
    if not shape:
        return [swing_box(x, y, d, reach)]
    return [swing_box(x, y, d, r) for r in shape]


def swing_touches(x, y, d, reach, box, shape=None):
    """True when the swing from feet (x, y) facing d touches box (swing_boxes)."""
    return any(overlaps(b, box) for b in swing_boxes(x, y, d, reach, shape))


def add_shape(shape, rels, cap=SHAPE_MAX):
    """shape (a list of reach tuples) joined with rels (reach tuples seen in one swing, rounded to 1 px), boxes inside
    another dropped, at most cap kept (the largest first)."""
    allr = {tuple(round(float(v)) for v in r) for r in list(shape or ()) + list(rels or ())}

    def inside(a, b):   # (a's box within b's: front, back, up, down)
        return a != b and a[0] <= b[0] and a[1] >= b[1] and a[2] <= b[2] and a[3] >= b[3]
    keep = [r for r in allr if not any(inside(r, o) for o in allr)]
    keep.sort(key=lambda r: -((r[0] - r[1]) * (r[2] - r[3])))
    return keep[:cap]


def clear_stand(hb, guards, y, d, reach, x0, lo=None, hi=None, need=CLEAR_NEED_PX, shape=None):
    """A stand x (feet height y, facing d toward the box hb) from which the ground swing's box (swing_box) reaches
    need px or more into hb and touches no guard box: the middle of the run of such x (1 px steps, within lo..hi)
    nearest x0, so a walk that stops a few px off still stands clear. None when there is none, or when the swing's
    height misses hb. (Ryukotsuki form 3: his only hurt record [16,-120,48,-88] sits half inside his body guard
    [-32,-112,32,0]; a swing that touches a guard deals no damage [guess: hs_act "Guards, touch boxes" note].)
    shape (Actor.swing_shapes: the swing's own sub-boxes): one sub-box must reach need px into hb across and up, and
    none may touch a guard (any frame: their timing is not kept); without it the union box as before."""
    try:   # (the simulator's ints too)
        hb, y, x0 = tuple(float(v) for v in hb), float(y), float(x0)
        front, back, up, down = (float(v) for v in reach)
        shape = [tuple(float(v) for v in r) for r in shape] if shape else None
    except (TypeError, ValueError):
        return None
    reach = (front, back, up, down)
    if not (fin(*hb) and fin(y, x0, *reach)) or (shape and not all(fin(*r) for r in shape)):
        return None
    if shape:
        if not any(min(y - r[3], hb[3]) - max(y - r[2], hb[1]) >= need for r in shape):
            return None   # (no sub-box at the box's height)
    elif not (y - up < hb[3] and hb[1] < y - down):
        return None
    cx = (hb[0] + hb[2]) / 2.0
    span = max([abs(front) + abs(back)] + [abs(r[0]) + abs(r[1]) for r in shape or ()]) + 16.0
    runs, cur = [], None
    x = math.floor(min(hb[0], hb[2]) - span)

    def reaches(box):
        return min(box[2], hb[2]) - max(box[0], hb[0]) >= need and (
            not shape or min(box[3], hb[3]) - max(box[1], hb[1]) >= need)
    while x <= max(hb[0], hb[2]) + span:
        boxes = swing_boxes(x, y, d, reach, shape)
        good = ((cx - x) * d > 0 and (lo is None or x >= lo) and (hi is None or x <= hi) and
                any(reaches(b) for b in boxes) and not any(overlaps(b, g) for b in boxes for g in guards))
        if good:
            cur = [x, x] if cur is None else [cur[0], x]
        elif cur is not None:
            runs.append(cur)
            cur = None
        x += 1.0
    if cur is not None:
        runs.append(cur)
    if not runs:
        return None
    r = min(runs, key=lambda r: 0.0 if r[0] <= x0 <= r[1] else min(abs(r[0] - x0), abs(r[1] - x0)))
    return (r[0] + r[1]) / 2.0


def player_feet(mem, e):
    """The feet y (cm.feet_y) of the player object at e."""
    return cm.feet_y(mem.f32(e + 0x8D8), mem.f32(e + 0x98C))


class Actor:
    """Walks, faces and strikes with pad commands, reading the game each tick. sleep/now are injectable (selftest)."""

    def __init__(self, sense, pad, grid, player=1, sleep=time.sleep, now=time.monotonic, log=print, max_step=3,
                 tick=1 / 60.0):
        self.sn, self.pad, self.grid, self.player = sense, pad, grid, player
        self.sleep, self.now, self.log, self.max_step, self.tick = sleep, now, log, max_step, tick
        self.short_front, self.shortened = {}, False   # (rkey -> the front a missing swing really had [strike_once])
        self.short_up = {}   # (rkey -> the up reach a missing swing really had: hs_act.note_up / reach_run)
        self.swing_shapes = {}   # (rkey -> the swing's own sub-boxes as reach tuples, this run: strike_once, add_shape)

    def char_id(self):
        if hasattr(self.sn, "api"):   # (OpenHoD: save.characters)
            return self.sn.char_id()
        return self.sn.mem.u8(GAME_STATE + 0xFC1)

    def me(self, fr=None):
        fr = fr or self.sn.frame(tries=1)
        for e in fr["entities"]:
            if e["kind"] == "P" and e["slot"] == self.player:
                return e
        return None

    def target(self, sel, fr=None):
        fr = fr or self.sn.frame(tries=1)
        return pick_enemy(fr, sel, self.me(fr))

    def press(self, steps, d):
        for b, ms in steps:
            btns = [] if b == "_" else [("R" if d > 0 else "L") if t == "F" else t for t in b.split("+")]
            self.pad.hold(btns)
            self.sleep(ms / 1000.0)
        self.pad.hold([])

    def walk(self, goal_fn, tol=4.0, timeout=15.0, keep=False, until=None):
        """Walk until goal_fn() (an x, or None when the goal is gone) is within tol. Returns (ok, why).
        until: fn() -> the time (self.now) the walk gives up at, read each tick (a strike moves it on a teleport);
        timeout otherwise."""
        t0 = self.now()
        last_x, last_t, jumped, jump_hold, jump_end = None, t0, False, 0.0, 0.0
        try:
            while self.now() < (until() if until else t0 + timeout):
                fr = self.sn.frame(tries=1)
                me = self.me(fr)
                if not me or not fin(me["x"], me["y"]):
                    return False, "player %d not found" % self.player
                goal = goal_fn(fr)
                if goal is None:
                    return False, "goal gone"
                dx = goal - me["x"]
                if abs(dx) <= tol:
                    if not keep:
                        self.pad.hold([])
                    y, same, t1 = me["y"], 0, self.now()   # (settle: y unchanged for 3 reads, at most 1.5 s)
                    while same < 3 and self.now() - t1 < 1.5:
                        self.sleep(self.tick)
                        me = self.me() or me
                        same, y = (same + 1, y) if abs(me["y"] - y) < 0.25 else (0, me["y"])
                    return True, "at x=%.1f y=%.1f (goal %.1f)" % (me["x"], me["y"], goal)
                d = 1 if dx > 0 else -1
                btn = "R" if d > 0 else "L"
                now = self.now()
                if self.grid:
                    h, edge, hz = self.grid.wall_ahead(me["x"], me["y"], d)
                    if hz and abs(edge - me["x"]) < abs(dx):
                        return False, "hazard ahead at x=%d" % edge
                    if h > self.max_step and abs(edge - me["x"]) <= abs(dx) + 4:
                        return False, "wall %d cells high at x=%d (max step %d)" % (h, edge, self.max_step)
                    if 0 < h <= self.max_step and now >= jump_end:   # (A held 0.3 s: a full jump; 0.4 s rest)
                        jump_hold, jump_end = now + JUMP_HOLD, now + JUMP_HOLD + 0.4
                if last_x is None or abs(me["x"] - last_x) > 1.0:
                    last_x, last_t = me["x"], now
                elif now - last_t > 1.0 and now >= jump_end:
                    if jumped:
                        return False, "stuck at x=%.1f" % me["x"]
                    jumped, jump_hold, jump_end, last_t = True, now + JUMP_HOLD, now + JUMP_HOLD + 0.4, now
                self.pad.hold([btn, "A"] if now < jump_hold else [btn])
                self.sleep(self.tick)
            return False, "timeout after %.0f s" % (self.now() - t0)
        finally:
            if not keep:
                self.pad.hold([])

    def face(self, sel):
        fr = self.sn.frame(tries=1)
        me, t = self.me(fr), self.target(sel, fr)
        if not me or not t:
            return False, "no player or no target %s" % sel
        d = 1 if t["x"] >= me["x"] else -1
        if me["face"] == d:
            return True, "already facing %s" % ("R" if d > 0 else "L")
        self.pad.hold(["R" if d > 0 else "L"])
        self.sleep(0.025)
        self.pad.hold([])
        self.sleep(0.1)
        me = self.me()
        return (me and me["face"] == d), "facing %s" % ("R" if me and me["face"] > 0 else "L")

    def strike(self, sel, move, seq=None, timeout=20.0, watch=0.8, closer=0.0, tries=1, close_in=False, aim=None,
               clamp=None, guards=None):
        """aim: fn(target entity) -> the box to aim at (one hurt part), None for the whole hurt box (aimed_box);
        clamp: (x0, x1) the stand x stays within (the platform the player strikes from: never walks off it);
        guards: fn(target entity) -> its guard boxes: the stand x is one whose swing reaches the box without touching a
        guard (clear_stand), when there is one, and the swing waits until the player stands clear.
        closer: px to stand nearer than the planned 2/3 of the reach (after swings that missed), never nearer than
        MISS_STEP_MIN_GAP to the target's near hurt edge. tries: after a swing that missed (no HP drop, target still
        there), re-approach and swing again, at most tries swings in all, while timeout lasts (one swing by default:
        hs_play counts its own misses) [a rising zombie next to the player took no hit from one swing: drop_pickup DP2
        2026-12-07].
        Close in: a swing whose attack box was shorter than the planned reach is swung again from the measured reach (at
        most CLOSE_IN_TRIES swings, whatever tries says): reach.json is keyed by character number, so a short weapon on
        a seat that learned a longer one stood too far every time [host_owed_folded HAX1 2026-12-07: 67 px]. close_in
        (the strike command): also step CLOSE_IN_PX nearer after any "seen, no overlap" miss."""
        t0, n, most = self.now(), 0, tries
        while True:
            n += 1
            self.shortened = False
            ok, why = self.strike_once(sel, move, seq, max(1.0, timeout - (self.now() - t0)), watch, closer, aim, clamp,
                                       guards)
            missed = not ok and " move=" in why and "(then gone)" not in why   # (a swing ran and hit nothing)
            short = missed and (self.shortened or (close_in and "seen, no overlap" in why))
            if short:
                most = max(most, CLOSE_IN_TRIES)
            if ok or not missed or n >= (most if short else tries) or self.now() - t0 >= timeout:
                return ok, why + (" (swing %d of at most %d)" % (n, most) if most > 1 else "")
            if short and not self.shortened:   # (the reach was right as far as read: just stand nearer)
                closer += CLOSE_IN_PX
            self.sleep(0.3)   # (let the swing end before the next approach)

    def strike_once(self, sel, move, seq=None, timeout=20.0, watch=0.8, closer=0.0, aim=None, clamp=None, guards=None):
        """One approach and one swing (strike)."""
        steps, reach = (parse_seq(seq), MOVES["x"][1]) if seq else MOVES[move]
        rkey = "%s/char%d" % (seq or move, self.char_id())
        learned = learned_reach(rkey)
        if learned:
            reach = learned
        front, back, up, down = reach
        front = min(front, self.short_front.get(rkey, front))   # (what a missing swing really reached, this run)
        up = min(up, self.short_up.get(rkey, up))
        shape = self.swing_shapes.get(rkey) if guards else None   # (the swing's own sub-boxes: clear stands only)
        fr = self.sn.frame()
        t = self.target(sel, fr)
        if not t:
            return False, "no live enemy %s" % sel
        handle, tname = t["handle"], "%s(%s)" % (t["tag"], t["name"])
        t0 = self.now()
        tp = {"x": t["x"], "n": 0, "end": t0 + timeout}   # (teleport re-aims: last target x, count, give-up time)

        def predicted(me):
            d = me["face"]
            xa, xb = me["x"] + d * back, me["x"] + d * front
            return (min(xa, xb), me["y"] - up, max(xa, xb), me["y"] - down)

        def tgt(f):
            for e in f["entities"]:
                if e["handle"] == handle and fin(e["hp"]) and e["hp"] > 0:
                    return e
            return None

        def stand_x(f):   # where the player stands so the target's near hurt edge sits at 2/3 of the reach
            e, me = tgt(f), self.me(f)
            if not e or not me:
                return None
            if fin(e["x"]):
                if fin(tp["x"]) and abs(e["x"] - tp["x"]) > TELEPORT_PX and tp["n"] < TELEPORT_RENEW:
                    tp["n"] += 1   # (it teleported: walk to where it is now, with the whole timeout again)
                    tp["end"] = min(t0 + TELEPORT_CAP * timeout, max(tp["end"], self.now() + timeout))
                    self.log("strike %s: teleported x=%.0f -> %.0f: re-aimed (%d of %d)" % (
                        tname, tp["x"], e["x"], tp["n"], TELEPORT_RENEW))
                tp["x"] = e["x"]
            hb, _ = aimed_box(e, aim)
            if hb is None:
                return None
            c = (hb[0] + hb[2]) / 2.0 if aim else e["x"]   # (a part: its side, not the body's)
            d = 1 if c >= me["x"] else -1
            edge = hb[0] if d > 0 else hb[2]
            x = edge - d * stand_gap(front, closer)
            x = min(max(x, clamp[0]), clamp[1]) if clamp else x
            gs = guards(e) if guards else ()
            if gs and not clean(x, me["y"], d, hb, gs):
                # (the plain stand's swing touches a guard, or its sub-boxes miss the box: a stand clear of them on
                #  the clamp, when there is one)
                gx = clear_stand(hb, gs, me["y"], d, (front, back, up, down), x, *(clamp if clamp else (None, None)),
                                 shape=shape)
                if gx is not None:
                    return gx
            return x

        def clean(x, y, d, hb, gs):
            """The swing from feet (x, y) facing d touches no guard in gs, and (with the swing's sub-boxes known)
            one of them reaches into hb."""
            r = (front, back, up, down)
            if any(swing_touches(x, y, d, r, g, shape) for g in gs):
                return False
            return not shape or any(overlaps(b, hb) for b in swing_boxes(x, y, d, r, shape))

        def guarded(f, me, e, hb):
            """None: swing. "walk": the swing from here touches a guard and the walk's stand (stand_x: a clear one
            when the plain stand touches a guard) is more than tol away. "none": it touches a guard and no stand on
            the clamp is clear (he moved: the caller re-plans rather than swing into his guard). At the walk's stand
            already (a clear run narrower than the walk's stop) the swing goes."""
            if not guards or hb is None:
                return None
            gs = guards(e)
            if not gs or clean(me["x"], me["y"], me["face"], hb, gs):
                return None
            if clear_stand(hb, gs, me["y"], me["face"], (front, back, up, down), me["x"],
                           *(clamp if clamp else (None, None)), shape=shape) is None:
                return "none"
            sx = stand_x(f)
            return "walk" if sx is not None and abs(sx - me["x"]) > tol else None
        tol = 3.0 if guards else max(3.0, front * 0.2) if closer == 0 else 4.0
        while self.now() < tp["end"]:
            ok, why = self.walk(stand_x, tol=tol, timeout=max(1.0, tp["end"] - self.now()),
                                until=lambda: tp["end"])
            if not ok:
                return False, "approach %s: %s%s" % (tname, why, (" (re-aimed %d time%s after teleports)" % (
                    tp["n"], "" if tp["n"] == 1 else "s")) if tp["n"] else "")
            fr = self.sn.frame(tries=1)
            me, e = self.me(fr), tgt(fr)
            if not e or not me:
                return False, ("%s gone before the move" % tname) if me else "player %d gone" % self.player
            ab, _ = aimed_box(e, aim)
            d = 1 if ((ab[0] + ab[2]) / 2.0 if aim and ab else e["x"]) >= me["x"] else -1
            if me["face"] != d:
                self.pad.hold(["R" if d > 0 else "L"])
                self.sleep(0.025)
                self.pad.hold([])
                self.sleep(0.05)
                fr = self.sn.frame(tries=1)
                me, e = self.me(fr), tgt(fr)
                if not e or not me:
                    return False, ("%s gone before the move" % tname) if me else "player %d gone" % self.player
            hb, hsrc = aimed_box(e, aim)
            if hb is not None and overlaps(predicted(me), hb):
                gd = guarded(fr, me, e, hb)
                if gd == "none":
                    return False, "approach %s: no stand on this ledge (x %s) swings into its box clear of its guards " \
                                  "now (it moved): re-plan" % (tname, "%.0f-%.0f" % tuple(clamp) if clamp else "any")
                if gd is None:
                    break
            self.sleep(self.tick)
        else:
            return False, "%s never came into reach in %.0f s" % (tname, timeout)
        hp0, dx0 = e["hp"], e["x"] - me["x"]
        self.press(steps, d)
        t1, hp_min, seen_st, hit_t, widest, missing, gone = self.now(), hp0, set(), None, None, 0, False
        seen_box, seen_front, rels = False, None, set()
        cap = reach_front_cap(rkey)
        while self.now() - t1 < watch:
            fr = self.sn.frame(tries=1)
            me, e = self.me(fr), None
            for x in fr["entities"]:
                if x["handle"] == handle:
                    e = x
            if me:
                seen_st.add(me["state"])
                for b in attack_boxes(me):
                    rel = reach_rel(me, b)
                    if rel is None:
                        continue   # (a projectile or another object's box, far from the body: not this move's reach)
                    seen_box, seen_front = True, rel[0] if seen_front is None else max(seen_front, rel[0])
                    if e and hit_t is None and overlaps(b, aimed_box(e, aim)[0]):
                        hit_t = self.now() - t1
                if e and fin(e["hp"]) and e["hp"] < hp_min and not aim:   # (the record the HP drop came from)
                    note_hit(e, attack_boxes(me))
                widest = swing_reach(me, rkey, widest)   # (only the player's own swing boxes, front capped)
                for b in own_attack_boxes(me):   # (each sub-box, for clear stands: swing_shapes)
                    rel = reach_rel(me, b, cap)
                    if rel is not None:
                        rels.add(rel)
            if e is None:
                missing += 1
                if missing >= 5:
                    gone = True
                    break
            else:
                missing = 0
                if fin(e["hp"]):
                    hp_min = min(hp_min, e["hp"])
            self.sleep(0.008)
        if widest and hit_t is not None:   # (learn only from a swing whose box reached the target)
            learn_reach(rkey, widest)
        real = widest[0] if widest else seen_front   # (the player's own boxes first)
        missed = hit_t is None and hp_min >= hp0 and not gone and real is not None
        if missed and FRONT_TRIM_MIN <= real < front - 2:
            self.short_front[rkey], self.shortened = real, True
            self.log("strike %s: attack box reached %.0f px, planned %.0f: standing for %.0f" % (rkey, real, front, real))
        elif missed and rkey in self.short_front and real > self.short_front[rkey] + 2:
            self.log("strike %s: attack box reached %.0f px, over the cut %.0f: planning with %.0f" % (
                rkey, real, self.short_front[rkey], real))
            self.short_front[rkey] = real   # (the cut came from a partial box; reach_run still caps it at the learned)
        elif hit_t is not None and widest and widest[0] > self.short_front.get(rkey, widest[0]) + 2:
            del self.short_front[rkey]   # (a longer box hit: the short weapon is gone)
        import hs_act
        if not gone and (hit_t is not None or hp_min >= hp0) and not seen_st & set(hs_act.HURT_STATES):
            # (the up reach likewise, T-sense-up-reach-trim; not from a swing cut by a hurt state: a partial box)
            hs_act.note_up(self, rkey, up, widest, hit_t is not None, self.log)
        if rels and not seen_st & set(hs_act.HURT_STATES):   # (any swing not cut by a hurt state: its sub-boxes)
            n0 = len(self.swing_shapes.get(rkey) or ())
            self.swing_shapes[rkey] = add_shape(self.swing_shapes.get(rkey), rels)
            if not n0:
                self.log("strike %s: swing sub-boxes learned (%d) for clear stands" % (rkey, len(self.swing_shapes[rkey])))
        info = "%s move=%s dx=%.0f hp %.0f -> %.0f%s, hurt box from %s, attack box %s, player states %s" % (
            tname, seq or move, dx0, hp0, hp_min, " (then gone)" if gone else "", hsrc,
            ("overlapped at +%.2f s" % hit_t) if hit_t is not None else ("seen, no overlap" if widest or seen_box else "not seen"),
            sorted(seen_st)) + (" (stood %.0f px closer after misses)" % closer if closer > 0 else
                                " (stood %.0f px farther after close misses)" % -closer if closer < 0 else "")
        if hp_min < hp0:
            return True, info
        if gone and hit_t is not None:   # (vanished right after an overlap, no lower HP read: say so, still FAIL)
            return False, info + "; enemy gone after the overlap, no HP drop read (unconfirmed kill)"
        return False, info


def pick_enemy(fr, sel, me=None):
    live = [e for e in fr["entities"] if e["kind"] == "E" and fin(e["hp"]) and e["hp"] > 0]   # (dead bytes are [docs]: not trusted yet)
    if not live:
        return None
    if sel in (None, "", "nearest"):
        if not me:
            return live[0]
        return min(live, key=lambda e: abs(e["x"] - me["x"]) + abs(e["y"] - me["y"]))
    for e in live:
        if e["tag"].lower() == str(sel).lower():
            return e
    m = [e for e in live if str(sel).lower() in e["name"].lower()]
    if m and me:
        return min(m, key=lambda e: abs(e["x"] - me["x"]))
    return m[0] if m else None


# ----------------------------------------------------------------------------------------------------- selftest
class MemImage(cm.Image):
    """A writable synthetic guest image (blocks dict)."""

    def put(self, a, fmt, *v):
        self.write(a, struct.pack(fmt, *v))

    def write(self, a, data):
        for start, blk in self.blocks.items():
            if start <= a and a + len(data) <= start + len(blk):
                b = bytearray(blk)
                b[a - start:a - start + len(data)] = data
                self.blocks[start] = bytes(b)
                return
        self.blocks[a] = bytes(data)


def synth():
    """A guest image laid out the way the code reads it: one player (number 0) standing on row 46 of a 64x48 map,
    a zombie at x 744, three collision records (player hurt, zombie hurt, zombie attack), a camera, a 1-cell step at
    col 30 and a 5-cell wall at col 60."""
    m = MemImage({})
    mgr, table, lst, hs = 0x40000000, 0x40100000, 0x40200000, 0x40200100
    P, PC, PB, Z, ZR = 0x41000000, 0x42000000, 0x43000000, 0x41002000, 0x44000000
    st, hd, cells, lists, L = 0x45000000, 0x45001000, 0x45100000, 0x45002000, 0x45003000
    W, H = 64, 48
    m.blocks[table] = bytes(0x100 * 16)
    for a in (P, Z):
        m.blocks[a] = bytes(0x1000)
    m.blocks[PC], m.blocks[PB], m.blocks[ZR] = bytes(0x400), bytes(0x400), bytes(0x100)
    m.put(ENTITY_MANAGER, ">I", mgr)
    m.put(mgr + 0xAC, ">II", table, table + 0x100 * 16)
    m.put(cm.PLAYER_LIST, ">I", lst)
    m.put(lst + 0x14, ">I", hs)
    m.put(hs, ">6I", 0x00030005, 0, 0, 0, 0, 0)
    m.put(table + 5 * 16, ">II", 0x00030005, P)
    m.put(table + 9 * 16, ">II", 0x00070009, Z)
    m.put(P + 8, ">I", 2)
    m.put(P + 0x924, ">I", PC)
    m.put(P + 0x938, ">i", 0)
    m.put(P + 0x8D4, ">ff", 300.0, 736.0)
    m.put(P + 0x980, ">4f", -4.0, -40.0, 4.0, -1.0)
    m.put(PC + 0x58, ">I", PB)
    m.put(PC + 572, ">i", 1)
    m.put(PC + 0x250, ">i", 0)
    m.put(PB + 4, ">ff", 320.0, 60.0)
    m.put(PB + 328, ">f", 300.0)
    m.put(Z + 4, ">I", 0x00070009)
    m.put(Z + 8, ">I", 4)
    m.put(Z + 0x58, ">ff", 744.0, 736.0)
    m.put(Z + 0x78, ">f", -1.0)
    m.put(Z + 0x98, ">ff", 50.0, 50.0)
    m.put(Z + 0xC0, ">I", ZR)
    m.write(ZR + 0x50, b"zombi\0")
    # stage: header, cells (floor row 46, step col 30 row 45, wall col 60 rows 41-45, room 1 left / 2 right), lists
    m.blocks[st] = bytes(0x40)
    m.put(STAGE, ">I", st)
    m.put(st + 4, ">II", lists, lists + 8)
    m.put(st + 16, ">III", hd, cells, 0)
    m.put(hd + 4, ">HH", W, H)
    g = bytearray(2 * W * H)
    for y in range(H):
        for x in range(W):
            c = 3 if (y == 46 or y == 47 or (x == 30 and y == 45) or (x == 60 and 41 <= y <= 45)) else 0
            g[2 * (y * W + x)] = 1 if x < 32 else 2
            g[2 * (y * W + x) + 1] = c
    m.blocks[cells] = bytes(g)
    m.blocks[lists] = struct.pack(">II", L, 0)
    m.blocks[L] = bytes(0x60)
    vec_hi, vec_lo, recs = 0x45004000, 0x45005000, 0x45006000
    m.put(L + 36, ">II", vec_hi, vec_hi + 4)          # side 0x80000000: the player's hurt box
    m.put(L + 52, ">II", vec_lo, vec_lo + 8)          # side 0x40000000: the zombie's hurt and attack boxes
    m.blocks[vec_hi] = struct.pack(">I", recs)
    m.blocks[vec_lo] = struct.pack(">II", recs + 0x100, recs + 0x200)
    m.blocks[recs] = bytes(0x400)
    for r, fl, src, own, shp, geo in (
            (recs, 0x80000008, 0x00030005, 0x00030005, 1, (296.0, 696.0, 304.0, 735.0)),
            (recs + 0x100, 0x40000008, 0x00070009, 0x00070009, 1, (736.0, 704.0, 752.0, 736.0)),
            (recs + 0x200, 0x4000000A, 0x00070009, 0x00070009, 3, (700, 710, 736, 710, 736, 730, 700, 730))):
        m.put(r, ">IIB", 0xFFFFFFFF, fl, 1)
        m.put(r + 12, ">III", r + 0x40, src, own)
        m.put(r + 0x40 + 4, ">I", shp)
        m.put(r + 0x40 + 8, ">%df" % len(geo), *[float(v) for v in geo])
    cam = 0x46000000
    m.blocks[cam] = bytes(0x300)
    m.put(CAMERA, ">I", cam)
    m.put(cam + 664, ">f", 1.0)
    m.put(cam + 736, ">ff", 0.0, -416.0)    # view x 0..1280, y 416..1136
    m.put(BUF_W, ">i", 1280)
    m.put(BUF_H, ">i", 720)
    return m, dict(P=P, PB=PB, Z=Z)


class SimPad:
    """Moves the synthetic player: R/L 90 px/s, A jumps (rises 60 px, lands on the grid's floor), X hits the zombie
    for 12 when its hurt box is within 36 px in front."""

    def __init__(self, m, a, grid):
        self.m, self.a, self.grid, self.held, self.t, self.vy, self.log = m, a, grid, [], 0.0, 0.0, []

    def hold(self, btns):
        if btns != self.held:
            self.log.append(list(btns))
            if "X" in btns and "X" not in self.held:
                self.hit()
        self.held = list(btns)

    def hit(self):
        mem = Mem(self.m)
        x, face = mem.f32(self.a["P"] + 0x8D4), -1 if mem.s32(0x42000000 + 0x250) == 1 else 1
        zx = mem.f32(self.a["Z"] + 0x58)
        near = (zx - 8 - x) if face > 0 else (x - (zx + 8))
        if 0 <= near <= 36:
            self.m.put(self.a["Z"] + 0x98, ">f", mem.f32(self.a["Z"] + 0x98) - 12)

    def step(self, dt):
        mem = Mem(self.m)
        P = self.a["P"]
        x, y = mem.f32(P + 0x8D4), mem.f32(P + 0x8D8)
        d = 1 if "R" in self.held else -1 if "L" in self.held else 0
        if d:
            self.m.put(0x42000000 + 0x250, ">i", 1 if d < 0 else 0)
        floor = self.grid.floor_below(x, y)
        on = floor is not None and abs(y - floor) < 0.5
        if "A" in self.held and on:
            self.vy = -300.0
        if self.vy or not on:
            self.vy += 900.0 * dt
            y += self.vy * dt
            f = self.grid.floor_below(x, y - 20)
            if f is not None and y >= f and self.vy > 0:
                y, self.vy = float(f), 0.0
        nx = x + d * 90.0 * dt
        if d:
            c = self.grid.code(cell(nx + d * 4), cell(y - 1))
            if is_wall(c):
                nx = x
        self.m.put(P + 0x8D4, ">ff", nx, y)

    def sleep(self, s):
        n = max(1, int(round(s / (1 / 120.0))))
        for _ in range(n):
            self.t += s / n
            self.step(s / n)

    def now(self):
        return self.t


def reach_learning_checks():
    """Learned reach: only the player's own swing boxes count, the front is capped at REACH_FRONT_X x the default
    (BRC-M 2026-12-07: a stray box stored front 157.5 for x/char1), and the miss step's stand gap."""
    global REACH_FILE
    me = dict(handle=0x30005, x=300.0, y=736.0, face=1, boxes=[
        dict(role="attack", owner=0x30005, src=0x30005, box=(300.0, 700.0, 355.0, 730.0)),   # (its own swing, 55 px)
        dict(role="attack", owner=0x70009, src=0x30005, box=(300.0, 700.0, 450.0, 730.0)),   # (a shot it fired)
        dict(role="hurt", flags=1, owner=0x30005, src=0x30005, box=(290.0, 690.0, 310.0, 736.0))])   # (its body)
    assert own_attack_boxes(me) == [(300.0, 700.0, 355.0, 730.0)], own_attack_boxes(me)
    assert reach_front_cap("x/char1") == 80.0 and reach_front_cap("F:60,_:60/char1") == 80.0
    w = swing_reach(me, "x/char1")
    assert w == (55.0, 0.0, 36.0, 6.0), w
    me["boxes"][0]["box"] = (300.0, 700.0, 457.5, 730.0)   # (an own box far past the cap: not this move's swing)
    assert swing_reach(me, "x/char1") is None
    assert clamp_reach("x/char1", [157.5, -30.1, 75.0, -13.0]) == (80.0, -30.1, 75.0, -13.0)
    assert clamp_reach("x/char1", None) is None
    keep, REACH_FILE = REACH_FILE, os.path.join(os.environ.get("TEMP", "."), "hodsense_selftest_reach.json")
    try:
        json.dump({"x/char1": [157.5, -30.1, 75.0, -13.0]}, open(REACH_FILE, "w"))
        assert learned_reach("x/char1") == (80.0, -30.1, 75.0, -13.0)   # (a bad stored front never moves the plan)
        assert not learn_reach("x/char1", (157.5, -29.0, 72.0, -5.0))   # (too wide: not stored)
        assert load_reach()["x/char1"][0] == 157.5
        assert learn_reach("x/char1", (60.0, -29.0, 72.0, -5.0))      # (a good swing heals the stored front)
        assert load_reach()["x/char1"] == [80.0, -30.1, 75.0, -13.0], load_reach()
        json.dump({}, open(REACH_FILE, "w"))
        assert learn_reach("x/char1", (60.0, -29.0, 72.0, -5.0)) and load_reach()["x/char1"][0] == 60.0
    finally:
        try:
            os.remove(REACH_FILE)
        except OSError:
            pass
        REACH_FILE = keep
    assert abs(stand_gap(60.0) - 39.6) < 1e-9 and abs(stand_gap(60.0, 12.0) - 27.6) < 1e-9
    assert stand_gap(60.0, 100.0) == MISS_STEP_MIN_GAP and stand_gap(6.0, 12.0) == 4.0   # (never farther than plain)
    assert abs(stand_gap(60.0, -10.0) - 49.6) < 1e-9 and stand_gap(60.0, -40.0) == 60.0 - BACK_EDGE_PX   # (step back)
    assert abs(stand_gap(10.0, -16.0) - 6.6) < 1e-9   # (a front too short to step back in: the plain gap)
    print("reach learning: own boxes, cap %.0f, miss-step gap: ok" % reach_front_cap("x/char1"))


def teleport_checks(act, pad, m, a):
    """A target that teleports mid-approach: the strike re-aims (its whole timeout again from the teleport) and lands;
    with no teleport the same far target is a timeout. The zombie's box follows its x here (the synthetic records
    stay put), so aimed_box is the guess box for these checks."""
    g = globals()
    real_aim, real_sleep = g["aimed_box"], act.sleep
    g["aimed_box"] = lambda e, aim=None: ((e["x"] - 8, e["y"] - 32, e["x"] + 8, e["y"]), "guess")
    zx0, hp0 = Mem(m).f32(a["Z"] + 0x58), Mem(m).f32(a["Z"] + 0x98)
    logs, real_log = [], act.log
    act.log = logs.append
    try:
        m.put(a["Z"] + 0x58, ">f", 300.0)
        ok, why = act.strike("zombi", "x", timeout=2.0)
        assert not ok and "timeout after 2 s" in why and "re-aimed" not in why, why
        me = act.me()
        m.put(a["Z"] + 0x58, ">f", 200.0)
        t0, moved = pad.t, []

        def tele_sleep(s_):
            real_sleep(s_)
            if not moved and pad.t - t0 >= 1.5:   # (1.5 s into the walk left: it appears 150 px to the right)
                moved.append(act.me()["x"])
                m.put(a["Z"] + 0x58, ">f", moved[0] + 150.0)
        act.sleep = tele_sleep
        ok, why = act.strike("zombi", "x", timeout=2.0)
        assert ok and moved and pad.t - t0 > 2.0, (why, moved, pad.t - t0)
        assert any("teleported" in x and "re-aimed (1 of" in x for x in logs), logs
        assert me["x"] - moved[0] > 100, (me, moved)
    finally:
        g["aimed_box"], act.sleep, act.log = real_aim, real_sleep, real_log
        m.put(a["Z"] + 0x58, ">f", zx0)
        m.put(a["Z"] + 0x98, ">f", hp0)


def aim_selftest():
    """strike_box: one record as hurt_box; a side record (an attack part ~40 px ahead) dropped; head + body kept as
    one box; the record a hit landed on (note_hit) preferred, mirrored when the entity turns."""
    keep = dict(HIT_RECORDS)
    HIT_RECORDS.clear()
    try:
        def ent(boxes, x=1124.0, face=-1, name="ryukotsu"):
            return {"x": x, "y": 700.0, "face": face, "name": name, "hp": 50.0,
                    "boxes": [{"role": "hurt", "box": b} for b in boxes]}
        one = ent([(1116.0, 668.0, 1132.0, 700.0)])
        assert strike_box(one) == hurt_box(one) == ((1116.0, 668.0, 1132.0, 700.0), "list"), strike_box(one)
        side = ent([(1116.0, 668.0, 1132.0, 700.0), (1068.0, 650.0, 1100.0, 690.0)])
        assert hurt_box(side)[0][0] == 1068.0
        assert strike_box(side) == ((1116.0, 668.0, 1132.0, 700.0), "body"), strike_box(side)
        assert aimed_box(side) == strike_box(side) and aimed_box(side, lambda e: (1, 2, 3, 4)) == ((1, 2, 3, 4), "part")
        tall = ent([(1110.0, 640.0, 1138.0, 700.0), (1118.0, 610.0, 1130.0, 640.0)])
        assert strike_box(tall) == ((1110.0, 610.0, 1138.0, 700.0), "body"), strike_box(tall)
        off = ent([(1060.0, 650.0, 1080.0, 690.0), (1150.0, 650.0, 1200.0, 690.0)])   # (none over x: the nearest)
        assert strike_box(off) == ((1150.0, 650.0, 1200.0, 690.0), "body"), strike_box(off)
        # a hit on the side record (it does take damage): aimed at from then on, also when he turns
        assert note_hit(side, [(1060.0, 660.0, 1090.0, 680.0)]) == (1068.0, 650.0, 1100.0, 690.0)
        assert strike_box(side) == ((1068.0, 650.0, 1100.0, 690.0), "hit"), strike_box(side)
        turned = ent([(1116.0, 668.0, 1132.0, 700.0), (1148.0, 650.0, 1180.0, 690.0)], face=1)
        assert strike_box(turned) == ((1148.0, 650.0, 1180.0, 690.0), "hit"), strike_box(turned)
        other = ent([(1116.0, 668.0, 1132.0, 700.0), (1068.0, 650.0, 1100.0, 690.0)], name="other")
        assert strike_box(other)[1] == "body"
        assert note_hit(one, [(1100.0, 660.0, 1140.0, 700.0)]) is None and note_hit(side, [(0, 0, 1, 1)]) is None
    finally:
        HIT_RECORDS.clear()
        HIT_RECORDS.update(keep)


def burst_selftest():
    """burst_frames on a window that closes after its first grab: no 1x1 frames, an error per empty grab, stopped after
    BURST_EMPTY_STOP; burst_wait returns at once when idle and names a busy burst at its timeout."""
    from PIL import Image
    n_grab = [0]

    def grab(_):
        n_grab[0] += 1
        return Image.new("RGB", (64, 48) if n_grab[0] == 1 else (0, 0))
    fr = burst_frames(1, 8, 0.0, 0.0, grab, 0.5)
    ims = [im for _, im, _ in fr if im is not None]
    assert len(ims) == 1 and ims[0].size == (32, 24), fr
    errs = [e for _, im, e in fr if im is None]
    assert len(errs) == BURST_EMPTY_STOP + 1 and "0x0" in errs[0] and "stopped after" in errs[-1], errs
    assert n_grab[0] == 1 + BURST_EMPTY_STOP, n_grab
    assert burst_wait(5.0) == []
    clock = [0.0]
    with BURST_STATE["lock"]:
        BURST_STATE["busy"].add("selftest_busy")
    try:
        left = burst_wait(1.0, sleep=lambda s: clock.__setitem__(0, clock[0] + s), now=lambda: clock[0])
    finally:
        with BURST_STATE["lock"]:
            BURST_STATE["busy"].discard("selftest_busy")
    assert left == ["selftest_busy"] and clock[0] >= 1.0, (left, clock)
    # a run's pictures go to its own folder (--shots-dir), with a copy in the default folder
    import tempfile
    with tempfile.TemporaryDirectory() as td:
        line = burst_save("zz_selftest_run", 1, [(0.0, Image.new("RGB", (8, 8), (200, 0, 0)), None)], td)
        mine, copy = os.path.join(td, "zz_selftest_run_01_00.png"), os.path.join(DEFAULT_SHOTS, "zz_selftest_run_01_00.png")
        try:
            assert os.path.isfile(mine) and os.path.isfile(copy) and "1 frames" in line, (line, os.listdir(td))
        finally:
            if os.path.isfile(copy):
                os.remove(copy)
        mirror_shot(os.path.join(DEFAULT_SHOTS, "no_such.png"))   # (never an error)
    # closed loop: --when-ctrl waits for the state, --at-ms times count from the moment it held
    assert parse_when("state=28, motion!=0") == [("state", "=", 28.0), ("motion", "!=", 0.0)]
    assert parse_when("hp=0x10") == [("hp", "=", 16.0)]
    for bad in ("state", "=3", "state~3", "state>x"):
        try:
            parse_when(bad)
            raise AssertionError(bad)
        except ValueError:
            pass
    rng = parse_when("state>=37, state<=52")
    assert rng == [("state", ">=", 37.0), ("state", "<=", 52.0)] and when_holds(rng, {"state": 37}) and \
        when_holds(rng, {"state": 52}) and not when_holds(rng, {"state": 36}) and not when_holds(rng, {"state": 53})
    assert when_holds(parse_when("hp>0"), {"hp": 1}) and not when_holds(parse_when("hp<1"), {"hp": 1})
    conds = parse_when("state=28,motion!=0")
    assert when_holds(conds, {"state": 28, "motion": 3}) and not when_holds(conds, {"state": 28, "motion": 0})
    assert not when_holds(conds, {"state": None, "motion": 3}) and not when_holds(conds, {})
    clock, seq = [0.0], []
    def rd():
        seq.append(1)
        return {"state": 28 if len(seq) >= 4 else 1, "motion": 5}
    ok, took, got = wait_when(rd, conds, 1.0, sleep=lambda d: clock.__setitem__(0, clock[0] + d), now=lambda: clock[0])
    assert ok and len(seq) == 4 and 0.011 < took < 0.013 and got["state"] == 28, (ok, took, seq)
    clock[0] = 0.0
    ok, took, got = wait_when(lambda: {"state": 1, "motion": 5}, conds, 0.05, sleep=lambda d: clock.__setitem__(0, clock[0] + d), now=lambda: clock[0])
    assert not ok and got["state"] == 1 and took >= 0.05
    fr = burst_frames(1, 99, 9.0, 0.0, lambda _: Image.new("RGB", (4, 4)), 1.0, times=[0.0, 0.02, 0.05])
    assert len(fr) == 3 and all(im is not None for _, im, _ in fr) and fr[2][0] >= 0.05 and fr[2][0] < 0.5, fr


def selftest():
    m, a = synth()
    sn = Sense(m)
    fr = sn.frame()
    tags = {e["tag"]: e for e in fr["entities"]}
    assert set(tags) == {"P1", "E9"}, tags.keys()
    p, z = tags["P1"], tags["E9"]
    assert (p["x"], p["y"], p["hp"], p["state"], p["face"]) == (300.0, 736.0, 320.0, 1, 1), p
    assert (z["name"], z["x"], z["hp"], z["hpmax"], z["face"]) == ("zombi", 744.0, 50.0, 50.0, -1), z
    assert p["default_hurt"] == (296.0, 696.0, 304.0, 735.0), p["default_hurt"]
    roles = sorted((r["who"], r["role"], hex(r["side"])) for r in fr["records"])
    assert roles == [("E9", "attack", "0x40000000"), ("E9", "hurt", "0x40000000"), ("P1", "hurt", "0x80000000")], roles
    assert hurt_box(z) == ((736.0, 704.0, 752.0, 736.0), "list"), hurt_box(z)
    assert attack_boxes(z) == [(700.0, 710.0, 736.0, 730.0)], attack_boxes(z)
    assert overlaps(attack_boxes(z)[0], (690, 700, 701, 720)) and not overlaps(attack_boxes(z)[0], (737, 0, 800, 800))
    print(fmt_ent(p))
    print(fmt_ent(z))
    # map + camera
    grid = Grid.from_memory(sn.mem)
    assert (grid.w, grid.h, grid.code(10, 46), grid.code(10, 45), grid.room(10, 5), grid.room(40, 5)) == \
        (64, 48, 3, 0, 1, 2), grid
    assert grid.room_bounds(1) == (0, 0, 512, 768) and grid.room_bounds(2) == (512, 0, 1024, 768)
    assert grid.wall_ahead(470, 736, 1)[0] == 1 and grid.wall_ahead(950, 736, 1)[0] == 5
    assert grid.wall_ahead(400, 736, 1)[0] == 0 and grid.floor_below(300, 700) == 736
    cam = Camera.from_memory(sn.mem)
    assert cam and cam.to_screen(300, 736) == (300.0, 320.0) and cam.to_world(300, 320) == (300.0, 736.0)
    assert cam.view() == (0.0, 416.0, 1280.0, 1136.0), cam.view()
    for c, k in ((0x03, "solid"), (0x01, "platform"), (0x21, "half_top"), (0x31, "half_bottom"), (0x02, "ceiling"),
                 (0x04, "hazard"), (0x08, "water"), (0x45, "slope"), (0x00, "empty"), (0x05, "hazard"),
                 (0x25, "platform"), (0x35, "platform")):
        assert code_class(c) == k, (hex(c), code_class(c), k)
    assert is_wall(3) and is_wall(0x33) and not is_wall(0x23) and not is_wall(1) and not is_wall(0x45)
    # overlay (offline: a black canvas)
    im = overlay(fr, grid, cam, None, 0.5, "selftest")
    assert im.size == (640, 360)
    sp = Camera.centred(300, 736).to_screen(300, 736)
    assert sp == (640.0, 360.0), sp
    out = os.path.join(NOTES, "selftest_overlay.png")
    os.makedirs(NOTES, exist_ok=True)
    im.save(out)
    # act on the simulated game: walk over the 1-cell step, strike the zombie, stop at the 5-cell wall
    pad = SimPad(m, a, grid)
    act = Actor(sn, pad, grid, sleep=pad.sleep, now=pad.now, max_step=3)
    ok, why = act.walk(lambda f: 520.0, timeout=10)
    assert ok, why
    assert any("A" in h for h in pad.log), pad.log     # (jumped the step at col 30)
    me = act.me()
    assert abs(me["x"] - 520) <= 4 and me["y"] == 736.0, me
    ok, why = act.strike("zombi", "x", timeout=15)
    print("strike:", ok, why)
    assert ok and "hp 50 -> 38" in why, why
    # guard-clear stands (Ryukotsuki form 3, facing left at x 2000, feet 736.7: hurt [16,-120,48,-88] in front, body
    # guard [-32,-112,32,0], head guard [-8,-152,40,-112]); the player on a ledge, feet 704, swing 60/-30/74/15
    hb, gs, rr = (1952.0, 616.7, 1984.0, 648.7), [(1968.0, 624.7, 2032.0, 736.7), (1960.0, 584.7, 2008.0, 624.7)], \
        (60.0, -30.0, 74.0, 15.0)
    gx = clear_stand(hb, gs, 704.0, 1, rr, 1880.0)
    assert gx is not None and 1894.0 <= gx <= 1908.0, gx   # (far edge 2+ px into the box, short of the body guard)
    assert not any(overlaps(swing_box(gx, 704.0, 1, rr), g) for g in gs) and overlaps(swing_box(gx, 704.0, 1, rr), hb)
    assert clear_stand(hb, gs, 704.0, -1, rr, 2100.0) is None   # (from behind him every swing crosses his body guard)
    assert clear_stand(hb, gs, 736.7, 1, rr, 1880.0) is None    # (from his floor the swing is under the box)
    assert clear_stand(hb, gs, 704.0, 1, rr, 1880.0, 1800.0, 1890.0) is None   # (the ledge ends short of a clear stand)
    assert clear_stand(hb, [], 704.0, 1, rr, 1880.0) is not None
    # the swing's own sub-boxes (char1's "x" arc, GTC 4 batch 28): its far box (32..56 out) reaches 53 px up only, so
    # from feet 704 nothing reaches his box (614..650) clear of the guards; from feet 688 it does, 90-102 px in front
    arc = add_shape(None, [(25, 9, 74, 58), (35, 11, 70, 46), (56, 32, 53, 5), (60, 44, 15, -1), (59, 44, 14, -1),
                           (-12, -28, 41, 25), (9, -15, 65, 41)])
    assert (59, 44, 14, -1) not in arc and len(arc) == 6, arc   # (a box inside another dropped)
    rb = (2000.0 - 48, 614.0, 2000.0 - 12, 650.0)
    rg = [(1970.0, 626.0, 2030.0, 736.0), (1960.0, 586.0, 2010.0, 626.0)]
    r28 = (60.0, -30.4, 74.3, -14.6)
    assert clear_stand(rb, rg, 704.0, 1, r28, 1900.0, shape=arc) is None   # (the old ledge: 1 px short)
    ux = clear_stand(rb, rg, 704.0, 1, r28, 1900.0)   # (the union box alone claimed a stand there)
    assert ux is not None and not any(overlaps(b, rb) for b in swing_boxes(ux, 704.0, 1, r28, arc)), ux
    sx = clear_stand(rb, rg, 688.0, 1, r28, 1900.0, shape=arc)
    assert sx is not None and 1898.0 <= sx <= 1910.0, sx
    sb = swing_boxes(sx, 688.0, 1, r28, arc)
    assert any(min(b[2], rb[2]) - max(b[0], rb[0]) >= 2 and min(b[3], rb[3]) - max(b[1], rb[1]) >= 2 for b in sb) and \
        not any(overlaps(b, g) for b in sb for g in rg), sb
    assert swing_touches(1904.0, 688.0, 1, r28, rg[1]) and not swing_touches(1904.0, 688.0, 1, r28, rg[1], arc)
    ok, why = act.strike("zombi", "x", timeout=15, guards=lambda e: [])
    assert ok and "hp 38 -> 26" in why, why   # (no guards: the plain strike)
    # a target that vanishes without an HP drop read is not a PASS
    zhp = Mem(m).f32(a["Z"] + 0x98)
    saved = m.read(0x40100000 + 9 * 16, 8)
    real_press = act.press
    act.press = lambda steps, d: (real_press(steps, d), m.write(0x40100000 + 9 * 16, bytes(8)))
    m.put(a["Z"] + 0x98, ">f", 50.0)
    ok, why = act.strike("zombi", "b", timeout=5)
    assert not ok and "then gone" in why, why
    act.press = real_press
    m.write(0x40100000 + 9 * 16, saved)
    m.put(a["Z"] + 0x98, ">f", zhp)
    # tries: a missed swing is swung again; an approach failure is not; one try by default
    real_once, calls = act.strike_once, []
    miss = "E1(z) move=x dx=39 hp 4 -> 4, hurt box from list, attack box seen, no overlap, player states [23]"
    act.strike_once = lambda *x: (calls.append(1), (len(calls) >= 2, miss if len(calls) < 2 else "E1(z) move=x hp 4 -> -6"))[1]
    ok, why = act.strike("zombi", "x", timeout=60, tries=5)
    assert ok and len(calls) == 2 and why.endswith("(swing 2 of at most 5)"), (why, calls)
    del calls[:]
    ok, why = act.strike("zombi", "x", timeout=60)
    assert not ok and len(calls) == 1 and why == miss, (why, calls)
    del calls[:]
    act.strike_once = lambda *x: (calls.append(1), (False, "approach E1(z): stuck at x=3"))[1]
    ok, why = act.strike("zombi", "x", timeout=60, tries=5)
    assert not ok and len(calls) == 1, (why, calls)
    # close in: a reach shown too long is swung again even with one try; the strike command also steps nearer
    got = []
    def short_once(*x):
        got.append(x[5])
        act.shortened = len(got) == 1
        return len(got) >= 2, miss if len(got) < 2 else "E1(z) move=x hp 4 -> -6"
    act.strike_once = short_once
    ok, why = act.strike("zombi", "x", timeout=60)
    assert ok and got == [0.0, 0.0] and why.endswith("(swing 2 of at most 3)"), (why, got)
    del got[:]
    act.strike_once = lambda *x: (got.append(x[5]), (False, miss))[1]
    ok, why = act.strike("zombi", "x", timeout=60, close_in=True)
    assert not ok and got == [0.0, CLOSE_IN_PX, 2 * CLOSE_IN_PX], (why, got)
    act.strike_once = real_once
    act.shortened = False
    teleport_checks(act, pad, m, a)
    ok, why = act.walk(lambda f: 1000.0, timeout=20)
    assert not ok and "wall 5 cells" in why, why
    reach_learning_checks()
    ok, why = act.face("E9")
    assert ok, why
    # the menu press spacing (fake clock)
    clock = [1000.0]
    fp = type("FP", (), {"hold": lambda self, b: None})()
    try:
        os.remove(STAMP)
    except OSError:
        pass
    menu_press(fp, "A", sleep=lambda s: clock.__setitem__(0, clock[0] + s), now=lambda: clock[0])
    t1 = clock[0]
    menu_press(fp, "A", sleep=lambda s: clock.__setitem__(0, clock[0] + s), now=lambda: clock[0])
    assert clock[0] - t1 >= 1.0 - 1e-6, clock[0] - t1
    os.remove(STAMP)
    # snapshot round trip
    rec = cm.Recorder(m)
    f1 = Sense(rec).frame(tries=1)
    path = os.path.join(NOTES, "selftest_snapshot.bin")
    rec.save(path)
    f2 = Sense(cm.Image.load(path)).frame(tries=1)
    assert [fmt_ent(e) for e in f1["entities"]] == [fmt_ent(e) for e in f2["entities"]]
    os.remove(path)
    burst_selftest()
    aim_selftest()
    clock = [0.0]
    assert msgbox_wait(1, 5, find=lambda pid: [], sleep=lambda d: clock.__setitem__(0, clock[0] + d), now=lambda: clock[0]) is None
    clock[0] = 0.0
    seen = []
    got = msgbox_wait(7, 5, find=lambda pid: seen.append(pid) or ([{"hwnd": 9, "title": "t", "text": "x"}] if len(seen) > 3 else []),
                      sleep=lambda d: clock.__setitem__(0, clock[0] + d), now=lambda: clock[0])
    assert got and got["hwnd"] == 9 and seen[0] == 7 and msgbox_windows(0x7FFFFFF0) == [], got   # (msgbox: waits, finds; no such pid = none)
    print("msgbox: ok (waits for the box, none for a pid without one)")
    print("synthetic: ok (%s)" % out)
    level_math()
    print("selftest ok")


def level_math():
    """The math on the real plain test level (work/mp_sandbox/run/mp_level.json: floor row 46, pen walls at cols 40
    and 52, 3 cells high)."""
    path = os.path.join(REPO, "work", "mp_sandbox", "run", "mp_level.json")
    if not os.path.exists(path):
        print("level math: skipped (%s missing)" % path)
        return
    g = Grid.from_level(path)
    assert (g.w, g.h) == (176, 48), (g.w, g.h)
    assert code_class(g.code(20, 46)) == "solid" and g.code(20, 45) == 0
    assert [g.code(40, r) for r in (42, 43, 44, 45)] == [0, 3, 3, 3]
    assert g.floor_below(300, 735) == 736
    h, edge, _ = g.wall_ahead(630, 736, 1)
    assert (h, edge) == (3, 640), (h, edge)
    assert g.wall_ahead(620, 736, 1)[0] == 0      # (16 px look-ahead: the wall is not ahead yet)
    h, edge, _ = g.wall_ahead(860, 736, -1)
    assert (h, edge) == (3, 848), (h, edge)
    assert g.wall_ahead(700, 736, 1)[0] == 0
    rb = g.room_bounds(g.room(20, 40))
    cam = Camera.centred(744, 735)
    sx, sy = cam.to_screen(744, 735)
    assert cam.to_world(sx, sy) == (744.0, 735.0)
    print("level math: ok (%s %dx%d, pen walls 3 cells at x 640 and 848, room %d bounds %s)" %
          (os.path.basename(path), g.w, g.h, g.room(20, 40), rb))


# ------------------------------------------------------------------------------------------------------------ cli
def _jsonable(v):
    if isinstance(v, (bytes, bytearray)):
        return v.hex()
    if isinstance(v, (set, frozenset)):
        return sorted(v)
    return str(v)


def cmd_windows(args, sn):
    import hs_menu
    ws = hs_menu.windows(sn.mem)
    for w in ws:
        print("%08X vt %08X %s\n    %s" % (w["addr"], w["vt"], w["cls"], " ".join(
            "+%02X=%X" % (4 * i, v) for i, v in enumerate(w["words"][1:max(2, args.words)], 1))))
    print("%d window objects" % len(ws))
    return 0


def cmd_pixels(args, sn):
    """`pixels`: colour counts in the game window's PrintWindow picture over several grabs (hs_pixels.py)."""
    import hs_pixels
    import winshot
    return hs_pixels.run(args, winshot.grab, window_of_pid)


def cmd_read(args, sn):
    """`read KIND --step JSON`: the runner's read step, printed as one JSON line (exit 1 when unreadable)."""
    import hs_run
    st = json.loads(args.step)
    st["read"] = args.kind
    v = hs_run.read_state(sn, st, st.get("player", args.player))
    print(json.dumps(v, default=_jsonable))
    return 0 if v is not None else 1


def open_reader(args):
    if getattr(args, "api_access", None):   # (OpenHoD: never the game's memory, not even as a fallback)
        raise SystemExit("FAIL %s: this command reads the game's memory and has no game API route yet "
                         "(T-sense-openhod-api)" % getattr(args, "cmd", "?"))
    if args.snapshot:
        return cm.Image.load(args.snapshot)
    if args.pid:
        pid = args.pid
    else:
        sys.path.insert(0, os.path.join(REPO, "tools"))
        from hodlib import procs
        pid = game_pid(args.exe)
        if pid is None:
            raise SystemExit("game not running (%s)" % (args.exe or "OpenHoD.exe"))
    args.pid = pid
    m = cm.Live(pid, int(args.base, 16) if args.base else None)
    try:
        m.find()   # (no base in a game that runs: said here, before any command)
    except cm.BaseNotFound as e:
        raise SystemExit("FAIL: %s" % e) from e
    return cm.Recorder(m) if args.save else m


def open_game(args):
    """The Sense of the running game: the game API with --api-access (OpenHoD, hs_api.ApiSense), else its memory."""
    if not getattr(args, "api_access", None):
        return Sense(open_reader(args))
    import hs_api
    try:
        return hs_api.open_sense(args.api_access)
    except OSError as e:   # (ConnectionError, TimeoutError)
        raise SystemExit("FAIL %s: the game API is not there (%s)" % (getattr(args, "cmd", "?"), e))


def close_game(sn):
    """Gives an open_game sense back (the API's pipe; a memory sense has nothing to close)."""
    if hasattr(sn, "api"):
        sn.close()


def live_camera(sn):
    """The Camera: camera.get on OpenHoD, else the game's memory; None when there is none."""
    if not hasattr(sn, "api"):
        return Camera.from_memory(sn.mem)
    c = sn._one("camera.get", None) or {}
    v = [c.get(k) for k in ("zoom", "scroll_x", "scroll_y", "back_w", "back_h")]
    if None in v or not fin(*v[:3]) or not 1e-3 < v[0] < 1e3 or not all(0 < b < 16384 for b in v[3:]):
        return None
    return Camera(*v, "game API")


def get_grid(args, sn):
    if args.level:
        return Grid.from_level(args.level)
    return live_grid(sn)


def live_grid(sn):
    """The running stage's Grid: the game API on OpenHoD (stage.cells, the start's collision shapes applied), else the
    game's memory."""
    if not hasattr(sn, "api"):
        return Grid.from_memory(sn.mem)
    g = sn.grid()
    if g is not None:
        import hs_shapes
        hs_shapes.apply_api(g, sn)
    return g


def cmd_sense(args, sn):
    end, every, last = time.time() + args.seconds, 1.0 / args.hz, None
    out = open(args.jsonl, "a", encoding="utf-8") if args.jsonl else None
    while True:
        fr = sn.frame(args.all)
        now = "\n".join(fmt_ent(e) for e in fr["entities"]) or "no entities (not in a stage?)"
        if now != last:
            print("%.3f\n%s" % (fr["t"] % 1000, now), flush=True)
            last = now
        if out:
            out.write(json.dumps({"t": fr["t"], "entities": [{k: v for k, v in e.items() if k != "boxes"} | {
                "boxes": [{k: r[k] for k in ("role", "side", "flags", "box")} for r in e["boxes"]]}
                for e in fr["entities"]]}, default=str) + "\n")
        if args.seconds <= 0 or time.time() >= end:
            break
        time.sleep(every)


def cmd_census(args, sn):
    seen, end = {}, time.time() + args.seconds
    while True:
        fr = sn.frame(not hasattr(sn, "api"), tries=1)   # (OpenHoD: players and enemies; other owners show as "?")
        kinds = {e["handle"]: e["kind"] + ":" + e["name"] for e in fr["entities"]}
        for r in fr["records"]:
            k = (kinds.get(r["owner"], kinds.get(r["src"], "?")), hex(r["side"]), "%08X" % r["flags"], r["shape"])
            seen[k] = seen.get(k, 0) + 1
        if time.time() >= end:
            break
        time.sleep(1 / 60.0)
    print("owner, side, flags, shape(1 rect 2 circle 3 quad), samples, role guess")
    for k, n in sorted(seen.items()):
        print("%-20s %-11s %s %d %5d %s" % (k + (n, role_of(int(k[2], 16)))))


def cmd_map(args, sn):
    g = get_grid(args, sn)
    if not g:
        raise SystemExit("no stage map (not in a stage?)")
    cam = live_camera(sn) if not args.level else None
    rooms = sorted(set(g.rooms))
    print("grid %dx%d cells (%dx%d px) from %s; rooms %s" % (g.w, g.h, g.w * 16, g.h * 16, g.src, rooms))
    for r in rooms:
        print("  room %d: %s" % (r, g.room_bounds(r)))
    if cam:
        print("camera zoom %.3f scroll %.1f,%.1f buffer %dx%d view %s" % (cam.zoom, cam.sx, cam.sy, cam.bw, cam.bh,
                                                                         tuple(round(v) for v in cam.view())))
    if args.cells:
        x0, y0, x1, y1 = args.cells
        for cy in range(y0, y1 + 1):
            print("%3d " % cy + " ".join("%02X" % g.code(cx, cy) for cx in range(x0, x1 + 1)))


def cmd_conv(args, sn):
    g = get_grid(args, sn)
    cam = live_camera(sn)
    if args.world:
        x, y = args.world
    elif args.cell:
        x, y = args.cell[0] * 16 + 8, args.cell[1] * 16 + 8
    else:
        if not cam:
            raise SystemExit("no camera to convert screen px")
        x, y = cam.to_world(*args.screen)
    cx, cy = cell(x), cell(y)
    s = "world %.1f,%.1f  cell %d,%d" % (x, y, cx, cy)
    if g:
        s += " code %02X %s room %d" % (g.code(cx, cy), code_class(g.code(cx, cy)), g.room(cx, cy))
    if cam:
        s += "  screen %.1f,%.1f (buffer %dx%d)" % (cam.to_screen(x, y) + (cam.bw, cam.bh))
    print(s)


def plain_shot(base, scale):
    """The window capture alone (no debug layer) at `scale` of its own size, RGB; black 1280x720 * scale when there
    is no capture."""
    from PIL import Image
    if base is None:
        return Image.new("RGB", (max(1, int(1280 * scale)), max(1, int(720 * scale))), (0, 0, 0))
    im = base.convert("RGB")
    if scale != 1.0:
        im = im.resize((max(1, int(im.width * scale)), max(1, int(im.height * scale))), Image.BILINEAR)
    return im


def cmd_overlay(args, sn):
    fr = sn.frame()
    g = get_grid(args, sn)
    cam = live_camera(sn)
    if not cam:   # (never a guessed view: cells and boxes drawn with one look like a fault of the game)
        print("camera unknown: no cells, boxes or entity marks drawn")
    base = None
    if not args.no_capture and args.pid:
        import winshot
        hwnd = window_of_pid(args.pid) if args.win is None else None
        if args.win is not None:
            sys.path.insert(0, os.path.join(REPO, "work", "gameport_check"))   # (game_mi instances: dev only)
            import mictl
            hwnd = mictl.instance_windows()[args.win]
        if hwnd:
            base = winshot.grab(hwnd)
    im = overlay(fr, g, cam, base, args.scale, args.name)
    os.makedirs(SHOTS, exist_ok=True)
    p = os.path.join(SHOTS, args.name + ".png")
    if args.plain:   # (a LOOK shot: NAME.png is the game's own picture; the debug layer goes to NAME_dbg.png)
        dbg = os.path.join(SHOTS, args.name + "_dbg.png")
        im.save(dbg)
        mirror_shot(dbg)
        plain_shot(base, args.scale).save(p)
        if base is None:
            print("plain shot: no window capture (black picture)")
    else:
        im.save(p)
    mirror_shot(p)
    print(p)
    for e in fr["entities"]:
        print(fmt_ent(e))


BURST_MAX_N = 99          # (frames one burst may take: names are NAME_KK_II.png)
BURST_MAX_S = 60.0        # (seconds one burst may span: a background burst stays bounded)
# (per process: the lock, each name's firing count and the names now capturing)
BURST_STATE = {"lock": __import__("threading").Lock(), "fired": {}, "busy": set()}
BURST_EMPTY_STOP = 3      # (empty grabs in a row (the window closed) that end a burst)


def burst_wait(timeout=BURST_MAX_S + 10.0, sleep=time.sleep, now=time.monotonic):
    """Waits until no background burst of this process is capturing (the runner calls it before it stops the game, so
    a run's last `burst --bg` gets all its frames). Returns the names still capturing at the timeout ([] = all done)."""
    t0 = now()
    while True:
        with BURST_STATE["lock"]:
            busy = sorted(BURST_STATE["busy"])
        if not busy or now() - t0 >= timeout:
            return busy
        sleep(0.1)


def burst_frames(hwnd, n, every_s, delay_s, grab, scale=1.0, times=None):
    """n plain PrintWindow frames, every_s apart after delay_s, scaled and held in memory: [(t, image or None, error)].
    times (seconds after the start, ascending) replaces n/every_s: frame i is due at times[i] (the closed-loop burst:
    the start is the moment its --when-ctrl condition held). Stops at BURST_MAX_S + 5 s after the first frame even when
    grabs run slow (the cut-off is an error entry)."""
    from PIL import Image
    if delay_s > 0:
        time.sleep(delay_s)
    if times:
        n = len(times)
    t0, frames, empty = time.time(), [], 0
    for i in range(n):
        if time.time() - t0 > BURST_MAX_S + 5:
            frames.append((time.time() - t0, None, "cut off after %d frames (grabs too slow)" % i))
            break
        due = t0 + (times[i] if times else i * every_s)
        if due > time.time():
            time.sleep(due - time.time())
        try:
            im = grab(hwnd)
            if im.width < 2 or im.height < 2:   # (a closed or minimised window has a 0x0 client area: no frame, not a
                #   1x1 black one [GTC 4 batch 8: every run's last --bg burst kept frame 0, the game closed under it])
                frames.append((time.time() - t0, None, "window gone or minimised (%dx%d client area)" % im.size))
                empty += 1
                if empty >= BURST_EMPTY_STOP:
                    frames.append((time.time() - t0, None, "stopped after %d empty grabs" % empty))
                    break
                continue
            empty = 0
            if scale != 1.0:   # (scaled at once: n full frames would hold up to ~1 GB)
                im = im.resize((max(1, int(im.width * scale)), max(1, int(im.height * scale))), Image.BILINEAR)
            frames.append((time.time() - t0, im, None))
        except Exception as e:  # noqa: BLE001  (a minimised or closed window: that frame's error, not the burst's)
            frames.append((time.time() - t0, None, "%s: %s" % (type(e).__name__, e)))
    return frames


def burst_save(name, k, frames, shots=None):
    """Saves frames as shots/NAME_KK_II.png (in `shots`, the folder this burst started with); one summary line (frame
    count, black ones, errors, the span)."""
    shots = shots or SHOTS
    os.makedirs(shots, exist_ok=True)
    saved, black, errs = 0, 0, []
    for i, (t, im, err) in enumerate(frames):
        if im is None:
            errs.append("%02d %s" % (i, err))
            continue
        if im.convert("L").getextrema()[1] < 16:
            black += 1
        im.save(os.path.join(shots, "%s_%02d_%02d.png" % (name, k, i)))
        mirror_shot(os.path.join(shots, "%s_%02d_%02d.png" % (name, k, i)))
        saved += 1
    span = "%.2f-%.2f s" % (frames[0][0], frames[-1][0]) if frames else "-"
    return "burst %s #%d: %d frames -> shots/%s_%02d_00..%02d.png (%s; black %d%s)" % (
        name, k, saved, name, k, max(0, len(frames) - 1), span, black,
        "; errors: " + "; ".join(errs[:3]) if errs else "")


WHEN_OPS = ("!=", ">=", "<=", "=", ">", "<")   # (two-character ones first)


def parse_when(text):
    """--when-ctrl "state=5,motion!=0,state>=37": [(field, op, number)] (ops = != >= <= > <; comma = and; fields as
    `read ctrl` takes them)."""
    out = []
    for part in text.split(","):
        part = part.strip()
        op = next((o for o in WHEN_OPS if o in part), None)
        if not op or not part.split(op)[0].strip():
            raise ValueError("--when-ctrl %r: FIELD OP VALUE (OP: %s), comma separated" % (part, " ".join(WHEN_OPS)))
        f, v = [x.strip() for x in part.split(op, 1)]
        try:
            n = float(int(v, 0)) if v.lower().lstrip("-").startswith("0x") or v.lstrip("-").isdigit() else float(v)
        except ValueError:
            raise ValueError("--when-ctrl %r: %r is not a number" % (part, v)) from None
        out.append((f, op, n))
    return out


def when_holds(conds, got):
    """True when every (field, op, number) holds in got ({field: value or None}; a missing value never holds)."""
    ops = {"=": lambda x, v: x == v, "!=": lambda x, v: x != v, ">=": lambda x, v: x >= v, "<=": lambda x, v: x <= v,
           ">": lambda x, v: x > v, "<": lambda x, v: x < v}
    for f, op, v in conds:
        x = got.get(f)
        if x is None or not ops[op](x, v):
            return False
    return True


def wait_when(read, conds, timeout, sleep=time.sleep, now=time.monotonic, step=0.004):
    """Polls read() (a {field: value} dict or None) every `step` s until conds hold: (True, seconds, got) or (False,
    seconds, last got) at the timeout."""
    t0, got = now(), None
    while True:
        got = read()
        if got and when_holds(conds, got):
            return True, now() - t0, got
        if now() - t0 >= timeout:
            return False, now() - t0, got
        sleep(step)


def cmd_burst(args, sn=None):
    """`burst NAME`: a frame sequence of the game window (PrintWindow by its process id: no focus change, never the
    full screen), held in memory, then saved as shots/NAME_KK_II.png (KK: this name's firing in this process, so a
    play hook firing again never overwrites; II: the frame). The first firing of a name in a process removes that
    name's frames from earlier runs. --bg returns at once and captures in a thread (a play hook or a kit step then
    goes on: the frames show what happens next, e.g. a cast or a swing); its summary goes to shots/bursts.log."""
    import re
    import threading
    import winshot
    if args.snapshot:
        print("FAIL burst: needs the live game (--pid), not a snapshot")
        return 1
    times = None
    if args.at_ms:
        try:
            times = [float(x) / 1000.0 for x in args.at_ms.split(",")]
        except ValueError:
            times = []
        if not times or times != sorted(times) or times[0] < 0 or len(times) > BURST_MAX_N:
            print("FAIL burst: --at-ms is ascending milliseconds after the start, e.g. 50,180,330 (1-%d of them)" %
                  BURST_MAX_N)
            return 1
        args.n = len(times)
    conds = None
    if args.when_ctrl:
        try:
            conds = parse_when(args.when_ctrl)
        except ValueError as e:
            print("FAIL burst: %s" % e)
            return 1
        if sn is None:
            print("FAIL burst: --when-ctrl reads the live game (--pid)")
            return 1
        for f, _, _ in conds:
            cm.parse_field(f)     # (an unknown field is a SystemExit here, not a silent end of the --bg thread)
        if hasattr(sn, "api"):
            import hs_api
            hs_api.ctrl_api_fields([f for f, _, _ in conds])   # (the same for a field the game API has no read for)
    if not 1 <= args.n <= BURST_MAX_N or args.every_ms < 1 or args.delay_ms < 0 or not 0.05 <= args.scale <= 1.0:
        print("FAIL burst: --n 1-%d, --every-ms >= 1, --delay-ms >= 0, --scale 0.05-1.0" % BURST_MAX_N)
        return 1
    if ((times[-1] * 1000.0 if times else (args.n - 1) * args.every_ms) + args.delay_ms) / 1000.0 > BURST_MAX_S:
        print("FAIL burst: --delay-ms + the frame span (--at-ms last, or (--n - 1) * --every-ms) is over %d s" % BURST_MAX_S)
        return 1
    if not re.fullmatch(r"[A-Za-z0-9_.-]+", args.name):
        print("FAIL burst: NAME is letters, digits, _ . - only")
        return 1
    if not args.pid:
        sys.path.insert(0, os.path.join(REPO, "tools"))
        from hodlib import procs
        args.pid = game_pid(args.exe)
    hwnd = window_of_pid(args.pid) if args.pid else None
    if not hwnd:
        print("FAIL burst %s: no game window (pid %s)" % (args.name, args.pid))
        return 1
    with BURST_STATE["lock"]:
        if args.name in BURST_STATE["busy"]:   # (rc 1: a kit step that expected new frames sees it; a hook logs it)
            print("FAIL burst %s: the previous one is still capturing (give each burst of a step its own name)" % args.name)
            return 1
        k = BURST_STATE["fired"].get(args.name, 0) + 1
        if k > 99:
            print("SKIP burst %s: 99 firings already" % args.name)
            return 0
        BURST_STATE["fired"][args.name] = k
        BURST_STATE["busy"].add(args.name)

    shots_dir = SHOTS     # (a background burst saves where it started, whatever a later command's --shots-dir says)

    def job():
        try:
            if k == 1 and os.path.isdir(shots_dir):   # (frames of earlier runs under this name would mix with this run's)
                for f in os.listdir(shots_dir):
                    if re.fullmatch(re.escape(args.name) + r"_\d\d_\d\d\.png", f):
                        try:
                            os.remove(os.path.join(shots_dir, f))
                        except OSError:
                            pass   # (open in a viewer: this run's frame of that number overwrites it, or it stays)
            note = ""
            if conds:     # (closed loop: the frame times count from the moment the condition held)
                import hs_run
                fields = [f for f, _, _ in conds]
                ok, took, got = wait_when(lambda: hs_run.Runner.ctrl(sn, fields, args.player), conds,
                                          args.when_timeout)
                if not ok:
                    return "burst %s #%d failed: --when-ctrl %s never held in %.1f s (last %s)" % (
                        args.name, k, args.when_ctrl, took, got)
                note = " [after --when-ctrl %s held, %.3f s wait]" % (args.when_ctrl, took)
            frames = burst_frames(hwnd, args.n, args.every_ms / 1000.0, args.delay_ms / 1000.0, winshot.grab,
                                  args.scale, times)
            line = burst_save(args.name, k, frames, shots_dir) + note
        except Exception as e:  # noqa: BLE001
            line = "burst %s #%d failed: %s: %s" % (args.name, k, type(e).__name__, e)
        finally:
            with BURST_STATE["lock"]:
                BURST_STATE["busy"].discard(args.name)
        return line
    if args.bg:
        args.bg_started = True   # (main leaves the sense open: the thread closes it)

        def bg():
            try:
                line = job()
            finally:
                close_game(sn)
            with BURST_STATE["lock"]:
                os.makedirs(shots_dir, exist_ok=True)
                with open(os.path.join(shots_dir, "bursts.log"), "a", encoding="utf-8") as f:
                    f.write(time.strftime("%H:%M:%S ") + line + "\n")
        threading.Thread(target=bg, name="burst-" + args.name).start()   # (not a daemon: the process waits for it)
        print("PASS burst %s #%d started in the background (%d frames, %d ms apart)" % (args.name, k, args.n,
                                                                                       args.every_ms))
        return 0
    line = job()
    print(("FAIL " if " failed: " in line or " 0 frames " in line else "PASS ") + line)
    return 1 if " failed: " in line or " 0 frames " in line else 0


def pad_addr(args):
    host, _, port = args.pad.rpartition(":")
    return host or "127.0.0.1", int(port)


def run_act(args, sn, fn):
    grid = get_grid(args, sn)
    pad = Pad(pad_addr(args))
    try:
        act = Actor(sn, pad, grid, args.player, max_step=args.max_step)
        ok, why = fn(act)
    finally:
        pad.close()
    print(("PASS " if ok else "FAIL ") + args.cmd + ": " + why, flush=True)
    return 0 if ok else 1


def cmd_walk(args, sn):
    if args.to is not None:
        return run_act(args, sn, lambda a: a.walk(lambda f: args.to, tol=args.tol, timeout=args.timeout))

    def goal(f, a=None):
        me = next((e for e in f["entities"] if e["kind"] == "P" and e["slot"] == args.player), None)
        t = pick_enemy(f, args.enemy, me)
        if not t or not me:
            return None
        d = 1 if t["x"] >= me["x"] else -1
        return t["x"] - d * args.range
    return run_act(args, sn, lambda a: a.walk(goal, tol=args.tol, timeout=args.timeout))


def cmd_calib_jump(args, sn):
    pad = Pad(pad_addr(args))
    try:
        fr = sn.frame(tries=1)
        me = next((e for e in fr["entities"] if e["kind"] == "P" and e["slot"] == args.player), None)
        if not me:
            print("FAIL calib-jump: player %d not found" % args.player)
            return 1
        ys = []
        for _ in range(4):   # (grounded: feet y unchanged over 4 reads)
            f = sn.frame(tries=1)
            e = next((e for e in f["entities"] if e["handle"] == me["handle"]), None)
            ys.append(e["y"] if e else float("nan"))
            time.sleep(0.02)
        if not fin(*ys) or max(ys) - min(ys) > 0.25:
            print("FAIL calib-jump: player not standing still on a floor (feet y %s)" % [round(v, 1) for v in ys])
            return 1
        y0, top, t0 = ys[-1], ys[-1], time.time()
        pad.hold(["A"])
        while time.time() - t0 < 1.5:
            f = sn.frame(tries=1)
            e = next((e for e in f["entities"] if e["handle"] == me["handle"]), None)
            if e and fin(e["y"]):
                top = min(top, e["y"])
            if time.time() - t0 > JUMP_HOLD:
                pad.hold([])
            time.sleep(0.005)
    finally:
        pad.close()
    rise = y0 - top
    if rise < 4:
        print("FAIL calib-jump: rise %.1f px (no jump: pad not reaching the game, player not in control, or "
              "airborne at the start)" % rise)
        return 1
    print("PASS calib-jump: rise %.1f px = %.2f cells, A held %.1f s (use --max-step %d)" % (
        rise, rise / 16, JUMP_HOLD, max(0, int((rise - 4) // 16))))
    return 0


PARTS = {"menu": "hs_menu", "scene": "hs_scene", "save": "hs_save", "status": "hs_status", "hits": "hs_hits",
         "multi": "hs_multi", "sound": "hs_sound", "run": "hs_run", "nav": "hs_nav", "act": "hs_act", "audio": "hs_audio",
         "ride": "hs_ride", "limits": "hs_limits"}
PARTS["play"] = "hs_play"   # (part 15: autoplay; hs_stage is tested by it)
PARTS["setup"] = "hs_setup"   # (clean-up: logs kept, files in use retried)
PARTS["shots"] = "hs_shots"   # (play's key-moment screenshots)
PARTS["comp"] = "hs_comp"   # (the Monster Compendium reader)
PARTS["record"] = "hs_record"   # (video + the game's sound to MP4; builds its helper with the repo's MSVC)
PARTS["shapes"] = "hs_shapes"   # (collision-shape codes 0x10-0x1F as stock stand-ins: R2 C7's quarter blocks)
SELFTEST_ALIAS = {"ui": "menu", "goto": "menu", "select": "menu", "back": "menu", "lobby": "menu", "wait": "scene", "drops": "status",
                  "pickup": "status", "instances": "multi", "compendium": "comp"}


def run_selftests(which):
    import importlib
    import traceback
    import unittest
    which = SELFTEST_ALIAS.get(which, which)
    if which not in PARTS and which not in ("sense", "all"):
        raise SystemExit("--selftest PART: sense, %s or all" % ", ".join(PARTS))
    todo = [("sense", None)] if which in ("sense", "all") else []
    todo += [(part, mod) for part, mod in PARTS.items() if which in (part, "all")]
    rows = []
    for part, mod in todo:   # (each part PASS, SKIP (needs a tool or module this PC or the package lacks) or FAIL)
        try:
            selftest() if mod is None else importlib.import_module(mod).selftest()
            rows.append((part, "PASS", ""))
        except unittest.SkipTest as e:
            rows.append((part, "SKIP", str(e)))
        except ModuleNotFoundError as e:
            top = (e.name or "").split(".")[0]
            own = (os.path.isfile(os.path.join(HERE, top + ".py")) or top.startswith("hs_")
                   or top in ("ctrlmem", "winshot", "paddaemon", "levelkit", "hodsense", "hodlib"))
            if top and not own:   # (a third-party module: numpy, PIL, ...; a missing Game-sense module is a FAIL)
                rows.append((part, "SKIP", "needs the Python module %s (not installed)" % top))
            else:
                traceback.print_exc()
                rows.append((part, "FAIL", "%s: %s" % (type(e).__name__, e)))
        except KeyboardInterrupt:
            raise
        except SystemExit as e:
            if e.code in (None, 0):
                rows.append((part, "PASS", ""))
            else:
                rows.append((part, "FAIL", "exit %s" % (e.code,)))
        except BaseException as e:   # (an assert or any error: this part fails, the others still run)
            traceback.print_exc()
            rows.append((part, "FAIL", ("%s: %s" % (type(e).__name__, e)).splitlines()[0][:200]))
    print("selftest summary:")
    for part, res, why in rows:
        print("  %-7s %s%s" % (part, res, "  (" + why + ")" if why else ""))
    return 1 if any(r == "FAIL" for _, r, _ in rows) else 0


# The commands that read nothing of the game's state (its window, pad, sound session or files only): they also run when
# the game is gone. On an OpenHoD run every other command reads through the game API (--api-access), never its memory.
NO_STATE_CMDS = ("key", "msgbox", "close", "stacks", "press", "offsets", "pixels", "record", "run", "api", "sound", "listen")


def api_argv(argv):
    """Whether hodsense argv (its --options before the command allowed) reads the game's state, so that an OpenHoD run
    adds --api-access (hs_run's hs steps, play's --at hooks)."""
    argv = list(argv or ())
    while argv and argv[0].startswith("--"):   # (every option before the command takes one value)
        argv = argv[1 if "=" in argv[0] else 2:]
    if not argv or argv[0] in NO_STATE_CMDS or argv[:2] == ["lobby", "check"] \
            or argv[:2] == ["pictures", "compare"]:
        return False
    return argv[0] != "burst" or any(a.split("=")[0] == "--when-ctrl" for a in argv)   # (else: pictures only)


def menu_driver(args, sn, pad):
    import hs_menu
    return hs_menu.Driver(sn.mem, lambda b: menu_press(pad, b, args.hold), sense=sn if hasattr(sn, "api") else None)


def cmd_ui(args, sn):
    import hs_menu
    if args.what == "learn":
        pad = Pad(pad_addr(args))
        try:
            ok, why = menu_driver(args, sn, pad).learn(args.force)
        finally:
            pad.close()
        print(("PASS" if ok else "FAIL") + " ui learn: " + why)
        return 0 if ok else 1
    if args.what == "explore":
        pad = Pad(pad_addr(args))
        try:
            rows = [int(r) for r in args.rows.split(",")] if args.rows else None
            shot = None
            if getattr(args, "pid", None):
                def shot(name):
                    import winshot
                    hwnd = window_of_pid(args.pid)
                    if not hwnd:
                        raise RuntimeError("no window for pid %s" % args.pid)
                    im = winshot.grab(hwnd)
                    im = im.resize((max(1, im.width // 2), max(1, im.height // 2)))
                    os.makedirs(SHOTS, exist_ok=True)
                    p = os.path.join(SHOTS, name + ".png")
                    im.save(p)
                    return p
            ok, rep = menu_driver(args, sn, pad).explore(rows, args.depth, log=print, shot=shot)
        finally:
            pad.close()
        print(("PASS" if ok else "FAIL") + " ui explore: %d lines (edges saved in data/menus.json)" % len(rep))
        return 0 if ok else 1
    if args.what == "learn-chat":
        pad = Pad(pad_addr(args))
        try:
            ok, why = menu_driver(args, sn, pad).learn_chat()
        finally:
            pad.close()
        print(("PASS" if ok else "FAIL") + " ui learn-chat: " + why)
        return 0 if ok else 1
    end, last = time.time() + args.watch, None
    while True:
        line = hs_menu.fmt_screen(hs_menu.api_screen(sn) if hasattr(sn, "api") else hs_menu.screen(sn.mem))
        if line != last:
            print(line, flush=True)
            last = line
        if time.time() >= end:
            return 0
        time.sleep(0.05)


def cmd_replay(args, sn):
    """OpenHoD replays (hs_replay.py; T-sense-replay-menu): save from the results page, open the Replay list, load a
    slot and play it, by the game API's reads (API 17)."""
    import hs_replay
    if args.what == "state":
        return hs_replay.run(args, sn, None)
    pad = Pad(pad_addr(args))
    try:
        return hs_replay.run(args, sn, lambda b: menu_press(pad, b, args.hold))
    finally:
        pad.close()


def cmd_goto(args, sn):
    pad = Pad(pad_addr(args))
    try:
        ok, why = menu_driver(args, sn, pad).goto(args.screen)
    finally:
        pad.close()
    print(("PASS" if ok else "FAIL") + " goto %s: %s" % (args.screen, why))
    return 0 if ok else 1


def cmd_compendium(args, sn):
    import hs_comp
    import hs_menu
    sel = [args.last, args.index is not None, args.pos is not None]
    if not any(sel):
        st = hs_comp.read(sn.mem)
        print(json.dumps(st))
        return 1 if "error" in st else 0
    if sum(sel) > 1:
        raise SystemExit("compendium: one of --last, --index N, --pos P")
    pad = Pad(pad_addr(args))
    try:
        ok, why, en = hs_comp.open_entry(menu_driver(args, sn, pad), args.index, args.last, args.pos)
    finally:
        pad.close()
    print(("PASS" if ok else "FAIL") + " compendium: " + why)
    print("entry: " + json.dumps(en))
    return 0 if ok else 1


def select_options(s):
    """The options of `select` on the parser s (a kit's check parses its select steps with them too: select_error)."""
    s.add_argument("name", nargs="?")
    s.add_argument("--row", type=int)
    s.add_argument("--retry", action="store_true", help="press A again once if nothing changed in 4 s")
    s.add_argument("--char-id", type=int, help="Character Select: the row of this character id (seat 12 = 12)")
    s.add_argument("--uuid", default=None, help="Character Select on OpenHoD (--api-access): the row of this character "
                   "UUID (menu.char_select's rows)")
    s.add_argument("--colour", type=int, help="Character Select on OpenHoD: in this colour, 0-7")
    s.add_argument("--look", help="Character Select on OpenHoD (API 29): with this look, by its UUID (looks.list)")
    s.add_argument("--move", action="store_true", help="only move the cursor onto the row (no A); exit code 3 and "
                   "SKIPPED when the cursor jumps over it, 1 for any failure (cursor unknown, presses dropped)")
    s.add_argument("--hold", type=int, default=100)


def select_error(args):
    """What is wrong with a `select` whatever the menu shows ("" when nothing): asked before a press, and by `run --check`."""
    row = args.row is not None or args.char_id is not None or bool(getattr(args, "uuid", None))
    if args.name is None and not row:
        return "select needs NAME, --row N or --char-id N"
    if args.move and (getattr(args, "colour", None) is not None or getattr(args, "look", None)):
        return "select takes --colour 0-7 or --look UUID, on an OpenHoD run (--api-access), without --move"
    if args.move and not row:
        return "select --move needs --row N or --char-id N"
    return ""


def cmd_select(args, sn):
    if select_error(args):
        raise SystemExit(select_error(args))
    if hasattr(sn, "api") and (args.char_id is not None or args.uuid):   # (OpenHoD: menu.char_select's rows)
        import hs_menu
        sel = hs_menu.api_screen(sn).get("select")
        if not sel:
            print("FAIL select: not on Character Select (menu.char_select has no rows)")
            return 1
        want = (lambda r: str(r.get("uuid") or "").lower() == args.uuid.lower()) if args.uuid else \
            (lambda r: r.get("run") == args.char_id)
        hit = [i for i, r in enumerate(sel) if want(r)]
        if not hit:
            print("FAIL select: %s is not a Character Select row (%d rows)" % (args.uuid or "id %s" % args.char_id,
                                                                              len(sel)))
            return 1
        args.row, args.char_id = hit[0], None
    elif args.uuid:
        raise SystemExit("select --uuid needs --api-access (an OpenHoD run)")
    if args.char_id is not None:   # (Character Select: the row of that character id, as `lobby chars --id` finds it)
        import hs_menu
        ids = [c for _, c in hs_menu.char_rows(sn.mem)]
        if args.char_id not in ids:
            print("FAIL select: character id %s is not in the game's table %s" % (args.char_id, ids))
            return 1
        args.row = ids.index(args.char_id)
    colour, look = getattr(args, "colour", None), getattr(args, "look", None)
    if (colour is not None or look) and (args.move or not hasattr(sn, "api") or
                                         (colour is not None and (look or not 0 <= colour <= 7))):
        raise SystemExit("select takes --colour 0-7 or --look UUID, on an OpenHoD run (--api-access), without --move")
    pad = Pad(pad_addr(args))
    try:
        d = menu_driver(args, sn, pad)
        if args.move:   # (the cursor only, no A: e.g. onto a roster seat before its swap button RB)
            ok, why = d.move_to(args.row)
            ok = ok and d.read().get("cursor") == args.row
            if not ok and why.startswith("skipped"):   # (the game's doing, not a failed read or press: a code of its own)
                print("SKIPPED select %s: %s" % (args.row, why))
                return 3
        else:
            ok, why = d.select(args.name, args.row, args.retry, colour=colour, look=look)
    finally:
        pad.close()
    print(("PASS" if ok else "FAIL") + " select %s: %s" % (args.name if args.row is None else args.row, why))
    return 0 if ok else 1


def cmd_back(args, sn):
    pad = Pad(pad_addr(args))
    try:
        ok, why = menu_driver(args, sn, pad).back(args.times, args.to)
    finally:
        pad.close()
    print(("PASS" if ok else "FAIL") + " back: %s" % why)
    return 0 if ok else 1


def cmd_lobby_char(args, sn):
    """`lobby char --id N`: the lobby character before a room is made (title/menus, never in a stage): GameData+0xFC0 =
    the character's POSITION in the game's list, +0xFC1 = its id, +0x42E0 = its id [tools/dev_unlock_lib.set_character,
    the same three bytes play_chapter --character writes; proxy roster.h reads +0xFC1 as this PC's character]. Read back."""
    import hs_menu
    if args.id is None:
        raise SystemExit("lobby char needs --id N (the character id: seat 13 = 13)")
    if cm.players(sn.m):
        print("FAIL lobby char: a stage is running (players present): set the character from the menus")
        return 1
    ids = [c for _, c in hs_menu.char_rows(sn.mem)]
    if args.id not in ids:
        print("FAIL lobby char: character id %s is not in the game's table %s" % (args.id, ids))
        return 1
    pos = ids.index(args.id)
    if pos > 255 or args.id > 255:   # (the lobby's bytes hold no more: a mod character's id on OpenHoD is 0x120 and up)
        print("FAIL lobby char: id %d at list position %d does not fit the lobby's bytes: pick it on Character Select "
              "(select --uuid) or start its stage with the game API's stage.play" % (args.id, pos))
        return 1
    ok = sn.m.write(GAME_STATE + 0xFC0, bytes([pos, args.id])) and sn.m.write(GAME_STATE + 0x42E0, bytes([args.id]))
    got = (sn.mem.u8(GAME_STATE + 0xFC0), sn.mem.u8(GAME_STATE + 0xFC1), sn.mem.u8(GAME_STATE + 0x42E0))
    good = ok and got == (pos, args.id, args.id)
    print(("PASS" if good else "FAIL") + " lobby char: id %d at list position %d; bytes read back %s" % (args.id, pos, got))
    return 0 if good else 1


# ({"pid": N}: `lobby create --difficulty hard` set the save's Hard unlock byte from 0 in that game; `lobby start
# --difficulty hard` locks it again. In %TEMP%: nothing is written next to the tools.)
HARD_NOTE = os.path.join(os.environ.get("TEMP") or os.environ.get("TMP") or NOTES, "hodsense_hard_relock.json")


def _game_pid(args, sn):
    return getattr(args, "pid", None) or getattr(sn.m, "pid", None)   # (open_reader sets args.pid for a live game)


def _hard_note(pid, made):
    """Keep (made=True) or drop the note that this game's Hard unlock byte was 0 before `lobby create` set it."""
    try:
        if made:
            with open(HARD_NOTE + hs_slots.suffix(), "w") as f:
                json.dump({"pid": pid}, f)
        elif os.path.exists(HARD_NOTE + hs_slots.suffix()):
            os.remove(HARD_NOTE + hs_slots.suffix())
    except OSError:
        pass


def _hard_relock(d, pid_now):
    """`lobby start --difficulty hard` reached the stage: put the Hard unlock byte back to 0 only when `lobby create`
    noted it set the byte in this same game (a player's earned unlock is never touched). Returns a report suffix."""
    if d.sense is not None:   # (OpenHoD: lobby create never sets it there)
        return " | Hard unlock byte not touched (game API)"
    try:
        with open(HARD_NOTE + hs_slots.suffix()) as f:
            pid = json.load(f).get("pid")
    except (OSError, ValueError, AttributeError):
        return " | Hard unlock byte left as it was (not set by lobby create)"
    if pid is None or pid != pid_now:
        return " | Hard unlock byte left as it was (lobby create set it in another game)"
    ok = d.mem.m.write(d.HARD_UNLOCK, b"\x00")
    if ok:
        _hard_note(pid_now, False)
    return " | Hard unlock byte put back to 0" if ok else " | could not put the Hard unlock byte back to 0"


def cmd_lobby(args, sn):
    if args.what == "char":
        return cmd_lobby_char(args, sn)
    pad = Pad(pad_addr(args))
    try:
        d = menu_driver(args, sn, pad)
        if args.what == "start":
            ok, why = d.lobby_start(args.presses, args.timeout)
            if ok and args.difficulty == "hard":     # (the stage is up: lock Hard again only if `lobby create` set it)
                why += _hard_relock(d, _game_pid(args, sn))
        elif args.what == "ready":
            ok, why = d.lobby_ready(args.timeout)
        elif args.what == "chars":
            ok, why = d.lobby_chars(args.id, args.pick, args.timeout, uuid=args.uuid, colour=args.colour, look=args.look)
        else:
            ok, why = d.online_start("create" if args.what == "create" else "quick", args.mode, args.timeout,
                                     chapter=args.chapter if args.what == "create" else None,
                                     difficulty=args.difficulty)
            if ok and args.what == "create" and getattr(d, "hard_unlock_old", None) == 0:
                _hard_note(_game_pid(args, sn), True)
    finally:
        pad.close()
    print(("PASS" if ok else "FAIL") + " lobby %s: %s" % (args.what, why))
    return 0 if ok else 1


def cmd_scene(args, sn):
    import hs_scene
    return hs_scene.cmd(args, sn)


def cmd_save(args, sn):
    import hs_save
    return hs_save.cmd(args, sn)


def cmd_status(args, sn):
    import hs_status
    return hs_status.cmd_status(args, sn)


def cmd_drops(args, sn):
    import hs_status
    return hs_status.cmd_drops(args, sn)


def cmd_pickup(args, sn):
    import hs_status
    return run_act(args, sn, lambda act: hs_status.pickup(act, sn, args.sel, args.timeout))


def cmd_hits(args, sn):
    import hs_hits
    return hs_hits.cmd(args, sn)


VG_PROBE = "import importlib.util, sys; sys.exit(0 if importlib.util.find_spec('vgamepad') else 3)"


def pad_python_check(exe=None):
    """Refuse a game run at once when the pad daemon's Python can't import vgamepad [2026-12-07 22:47 and 2026-12-08
    00:09: runs started under py -3 (3.15, no vgamepad) made a copy, then wrote an ERROR block]. The daemon runs
    sys.executable without -I (vgamepad sits in the user site-packages), so the probe does too; it only looks the
    module up, nothing is imported or installed. A packaged hodtools build has its own pad command: no check."""
    import subprocess
    import hs_setup
    if exe is None:
        if hs_setup.PADD_CMD[:1] != [sys.executable]:
            return
        import socket
        sk = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:   # (a daemon already listens: the run reuses it, this Python needs no pad. A bind test, never a connect:
            #     the daemon releases all buttons when a connection ends, which would disturb another session's test)
            if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
                sk.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
            sk.bind(("127.0.0.1", 47615))
        except OSError:
            return
        finally:
            sk.close()
        exe = sys.executable
    try:
        rc = subprocess.run([exe, "-c", VG_PROBE], capture_output=True, timeout=60).returncode
    except (OSError, subprocess.TimeoutExpired) as e:
        rc = "not run (%s)" % e
    if rc != 0:
        raise SystemExit("hodsense run: vgamepad is not importable by this Python (%s, %s; probe %s), and the virtual "
                         "pad needs it. Nothing was launched or recorded. Run hodsense.py with a Python that has "
                         "vgamepad (`py -0p` lists the installed ones); nothing installs it for you." % (
                             exe, sys.version.split()[0], rc))


def main(argv):
    """The command line; a read the OpenHoD game API has no answer for (hs_api.ApiGap), and a game whose
    memory base can't be found (ctrlmem.BaseNotFound), is a FAIL line."""
    try:
        return run_command(argv)
    except RuntimeError as e:
        import hs_api
        if not isinstance(e, (hs_api.ApiGap, cm.BaseNotFound)):
            raise
        raise SystemExit("FAIL: %s" % e) from e


def run_command(argv):
    if "--selftest" in argv:
        rest = [a for a in argv if not a.startswith("-")]
        return run_selftests(rest[0] if rest else "all")
    return run_parsed(command_parser().parse_args(argv))


def command_parser():
    """Every command's options (also what `run --check` reads a kit's commands with: hs_lint)."""
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--shots-dir", default=None, help="folder for this command's pictures (default: tools/hodsense/shots; a copy always goes there too)")
    ap.add_argument("--pid", type=int)
    ap.add_argument("--exe")
    ap.add_argument("--base", help="the game memory's base, hex (default: found in the process)")
    ap.add_argument("--snapshot")
    ap.add_argument("--api-access", default=None, help="OpenHoD: the game API access file (setup.api_access); every "
                    "command then reads through the game API, never game memory")
    ap.add_argument("--save")
    ap.add_argument("--level")
    ap.add_argument("--player", type=int, default=1)
    ap.add_argument("--pad", default=os.environ.get("HODSENSE_PAD") or "127.0.0.1:47615", help="paddaemon HOST:PORT")
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("sense")
    s.add_argument("--hz", type=float, default=30)
    s.add_argument("--seconds", type=float, default=0)
    s.add_argument("--all", action="store_true")
    s.add_argument("--jsonl")
    s = sub.add_parser("census")
    s.add_argument("--seconds", type=float, default=5)
    s = sub.add_parser("map")
    s.add_argument("--cells", type=int, nargs=4, metavar=("CX0", "CY0", "CX1", "CY1"))
    s = sub.add_parser("conv")
    gx = s.add_mutually_exclusive_group(required=True)
    gx.add_argument("--world", type=float, nargs=2)
    gx.add_argument("--screen", type=float, nargs=2)
    gx.add_argument("--cell", type=int, nargs=2)
    s = sub.add_parser("overlay")
    s.add_argument("name")
    s.add_argument("--win", type=int)
    s.add_argument("--scale", type=float, default=0.5)
    s.add_argument("--no-capture", action="store_true")
    s.add_argument("--plain", action="store_true", help="NAME.png = the window capture alone (a LOOK shot); the debug "
                   "layer (cells, boxes, labels) goes to NAME_dbg.png")
    s = sub.add_parser("burst", help="a frame sequence of the game window (PrintWindow) -> shots/NAME_KK_II.png")
    s.add_argument("name")
    s.add_argument("--n", type=int, default=12, help="frames (1-99)")
    s.add_argument("--every-ms", type=int, default=100, help="ms between frames")
    s.add_argument("--delay-ms", type=int, default=0, help="ms before the first frame")
    s.add_argument("--scale", type=float, default=1.0, help="saved size (1.0: the full window)")
    s.add_argument("--bg", action="store_true", help="capture in a thread and return at once (log: shots/bursts.log)")
    s.add_argument("--when-ctrl", default=None, metavar="F=V[,F!=V]", help="closed loop: wait until the player's control fields hold (FIELD OP VALUE, OP = != >= <= > <; comma = and; e.g. state>=37,state<=52), then count the frame times from that moment")
    s.add_argument("--when-timeout", type=float, default=10.0, help="seconds --when-ctrl may wait (FAIL after)")
    s.add_argument("--at-ms", default=None, metavar="T1,T2,..", help="frame times in ms after the start (after --when-ctrl held, else the burst's start; replaces --n/--every-ms)")
    for name in ("walk", "face", "strike", "calib-jump"):
        s = sub.add_parser(name)
        s.add_argument("--max-step", type=int, default=3)
        s.add_argument("--timeout", type=float, default=20)
        if name == "walk":
            s.add_argument("--to", type=float)
            s.add_argument("--enemy")
            s.add_argument("--range", type=float, default=24)
            s.add_argument("--tol", type=float, default=4)
        if name in ("face", "strike"):
            s.add_argument("sel", nargs="?", default="nearest")
        if name == "strike":
            s.add_argument("--move", default="x", choices=sorted(MOVES))
            s.add_argument("--seq")
            s.add_argument("--tries", type=int, default=1, help="swings at most, re-approaching after a miss")
    s = sub.add_parser("key", help="fork test keys (HOD_TEST_KEYS=1): F6, HOME, CTRL+INSERT ... (hod.key's names) posted to the game window, no focus")
    s.add_argument("keys", nargs="+")
    s.add_argument("--hold", type=int, default=120, help="ms between down and up")
    s.add_argument("--gap", type=int, default=600, help="ms between keys")
    s = sub.add_parser("msgbox", help="the game process's native message box (#32770): title, text, [NAME] = its picture, --close (WM_CLOSE)")
    s.add_argument("--timeout", type=float, default=15.0)
    s.add_argument("name", nargs="?", default=None, help="save the box's picture as shots/NAME.png")
    s.add_argument("--scale", type=float, default=1.0)
    s.add_argument("--close", action="store_true")
    s = sub.add_parser("stacks", help="where each game thread is (a hang): sampled pointers and stacks named from the build's .map (hs_stacks.py)")
    s.add_argument("--samples", type=int, default=5)
    s.add_argument("--gap", type=float, default=0.3, help="s between samples")
    s.add_argument("--frames", type=int, default=24, help="named return addresses kept per thread")
    s.add_argument("--out", default=None, help="the samples as JSON")
    s = sub.add_parser("close", help="WM_CLOSE to the game window (a normal exit that saves settings), wait for the end")
    s.add_argument("--timeout", type=float, default=30.0)
    s = sub.add_parser("press")
    s.add_argument("btn")
    s.add_argument("--hold", type=int, default=100)
    sub.add_parser("offsets")
    s = sub.add_parser("pixels", help="count pixels of given colours in the game window over several grabs, with min/max limits")
    s.add_argument("--color", action="append", required=True, metavar="NAME=RRGGBB")
    s.add_argument("--frames", type=int, default=1)
    s.add_argument("--gap", type=float, default=0.1)
    s.add_argument("--tol", type=int, default=60)
    s.add_argument("--box", type=int, nargs=4, metavar=("X0", "Y0", "X1", "Y1"))
    s.add_argument("--shrink", type=int, default=4)
    s.add_argument("--min", action="append", metavar="NAME=N")
    s.add_argument("--max", action="append", metavar="NAME=N")
    import hs_pictures
    hs_pictures.add_args(sub)
    s = sub.add_parser("windows", help="every live object of a known window class (heap scan) and its first words")
    s.add_argument("--words", type=int, default=8)
    s = sub.add_parser("ui")
    s.add_argument("what", nargs="?", choices=["learn", "learn-chat", "explore"])
    s.add_argument("--rows", help="explore: rows of the open page to follow (comma list; default all)")
    s.add_argument("--depth", type=int, default=2, help="explore: pages deep (default 2)")
    s.add_argument("--watch", type=float, default=0)
    s.add_argument("--force", action="store_true", help="learn: save even over a code-read cursor")
    s.add_argument("--hold", type=int, default=100)
    s = sub.add_parser("goto")
    s.add_argument("screen")
    s.add_argument("--hold", type=int, default=100)
    s = sub.add_parser("compendium", help="read the Monster Compendium page; --last/--index/--pos opens an entry")
    s.add_argument("--last", action="store_true", help="the last list entry (custom enemies are listed after the official ones)")
    s.add_argument("--index", type=int, help="the entry with this record index")
    s.add_argument("--pos", type=int, help="the entry at this list position")
    s.add_argument("--hold", type=int, default=100)
    select_options(sub.add_parser("select"))
    s = sub.add_parser("back", help="B up one menu level (or --times N, or --to PAGE), each press checked")
    s.add_argument("--times", type=int, default=1)
    s.add_argument("--to", help="go back until this page (type number or name such as gear, main)")
    s.add_argument("--hold", type=int, default=100)
    s = sub.add_parser("lobby")
    s.add_argument("what", choices=["start", "create", "quick", "check", "ready", "chars", "char"])
    s.add_argument("--id", type=int, help="chars: lobby -> Character Select, cursor on this character id; char: set the lobby character to this id (memory)")
    s.add_argument("--uuid", help="chars (OpenHoD run): the cursor on the row of the character with this UUID (menu.char_select)")
    s.add_argument("--pick", action="store_true", help="chars: and take it")
    s.add_argument("--colour", type=int, help="chars --pick (OpenHoD run): in this colour, 0-7 (two players on one character need two)")
    s.add_argument("--look", help="chars --pick (OpenHoD run, API 29): with this look, by its UUID (looks.list), instead of a colour")
    s.add_argument("--mode", choices=["coop", "survival"], default="coop", help="create / quick: Multiplayer row 0 or 1")
    s.add_argument("--chapter", type=int, help="create: pick this chapter on the Create Team form first (read back; FAIL if not reached); in Survival a level with a Survival layout, OpenHoD with survival-chapters")
    s.add_argument("--difficulty", choices=["normal", "hard"], help="create: Hard on the form's Difficulty row; quick: set the guest up for a Hard search; start: lock Hard again once the stage is up")
    s.add_argument("--presses", type=int, default=6, help="start: at most this many presses of row 1 (default 6)")
    s.add_argument("--timeout", type=float, default=30.0, help="start: seconds to wait for the stage after the last press, without the time it loads; quick: seconds for a team")
    s.add_argument("--hold", type=int, default=100)
    s = sub.add_parser("scene")
    s.add_argument("what", nargs="?", choices=["tree"])
    s.add_argument("--watch", type=float, default=0)
    s = sub.add_parser("wait")
    s.add_argument("cond")
    s.add_argument("--timeout", type=float, default=30)
    s = sub.add_parser("save")
    s.add_argument("--char", type=int)
    s.add_argument("--items", nargs="+")
    s.add_argument("--out")
    s.add_argument("--diff")
    s.add_argument("after", nargs="?")
    s = sub.add_parser("status")
    s.add_argument("--watch", type=float, default=0)
    sub.add_parser("drops")
    s = sub.add_parser("pickup")
    s.add_argument("sel", nargs="?", default="nearest")
    s.add_argument("--max-step", type=int, default=3)
    s.add_argument("--timeout", type=float, default=15)
    s = sub.add_parser("hits")
    s.add_argument("--seconds", type=float, default=10)
    s.add_argument("--hz", type=float, default=60)
    s.add_argument("--jsonl")
    s.add_argument("--sound", action="store_true")
    s.add_argument("--quiet-samples", action="store_true", help="--jsonl keeps only samples with events")
    for name in ("instances", "multi"):
        s = sub.add_parser(name)
        s.add_argument("--pids", type=int, nargs="+")
        s.add_argument("--tol", type=float, default=16)
        s.add_argument("--save", dest="multi_save")
    s = sub.add_parser("read", help="one kit read step's value as one JSON line (what a box-side read uses)")
    s.add_argument("kind", choices=["status", "save", "ctrl", "scene", "ui", "drops", "frame", "mem", "banks", "music",
                                      "text", "handles", "files", "dlc", "shots", "enemies", "spawners", "start"])
    s.add_argument("--step", default="{}", help='the rest of the read step as JSON: {"fields": [..], "addr": ..}')
    s = sub.add_parser("api", help="one OpenHoD game API call as one JSON line (what a box-side api step uses)")
    s.add_argument("name", help="the game API function (player.equip, players, save.owned, ...)")
    s.add_argument("--args", dest="api_args", default="{}", help="its arguments as JSON (\"@local_player\" works)")
    s.add_argument("--access", required=True, help="the access file; with --ml-port the Mod Loader writes it first")
    s.add_argument("--ml-port", type=int, help="the local Mod Loader started with --test-api-access: it writes "
                   "--access for the game it started (T-sense-fork-api-items-lobby)")
    s.add_argument("--levels", default="read,control", help="the token levels the file gets (with --ml-port)")
    s.add_argument("--expect-error", help="the error name the call must answer")
    s = sub.add_parser("sound")
    s.add_argument("--seconds", type=float, default=5)
    s.add_argument("--hz", type=float, default=20)
    s.add_argument("--list", action="store_true")
    s.add_argument("--all", action="store_true")
    import hs_run
    hs_run.add_parser(sub)
    import hs_nav
    hs_nav.add_parser(sub)
    import hs_act
    hs_act.add_parser(sub)
    import hs_audio
    hs_audio.add_parser(sub)
    import hs_play
    hs_play.add_parser(sub)
    import hs_record
    hs_record.add_args(sub.add_parser("record", help="an MP4 of one game window with its own sound (WGC + process loopback)"))
    import hs_replay
    hs_replay.add_parser(sub)
    return ap


def run_parsed(args):
    global SHOTS
    import hs_act
    import hs_audio
    import hs_nav
    import hs_play
    import hs_record
    import hs_run
    SHOTS = os.path.abspath(args.shots_dir) if args.shots_dir else DEFAULT_SHOTS
    if args.cmd == "record":
        return hs_record.run(args)
    if args.cmd == "slots":
        return hs_run.slots_cmd(args)
    if args.pid is None and not args.exe and args.cmd != "run":   # (a kit's script beside another run: its own game)
        args.exe = hs_slots.today(os.environ.get("HODSENSE_EXE")) or None
    if args.cmd == "run":
        return hs_run.cmd(args)
    if args.cmd == "nav":
        return hs_nav.cmd(args)
    if args.cmd == "act":
        return hs_act.cmd(args)
    if args.cmd == "play":
        return hs_play.cmd(args)
    if args.cmd == "listen":
        return hs_audio.cmd(args)
    if args.cmd in ("instances", "multi"):
        if args.api_access:
            raise SystemExit("FAIL %s: reads every instance's memory; no game API route yet (T-sense-openhod-api)" % args.cmd)
        import hs_multi
        args.save = args.multi_save
        if args.pids is None and args.pid:
            args.pids = [args.pid]
        return hs_multi.cmd(args)
    if args.cmd == "sound":
        import hs_sound
        if not args.pid and not args.list and not args.all:
            sys.path.insert(0, os.path.join(REPO, "tools"))
            from hodlib import procs
            args.pid = game_pid(args.exe)
            if args.pid is None:
                raise SystemExit("game not running: pass --pid, --all or --list")
        return hs_sound.cmd(args)
    if args.cmd == "offsets":
        for n, where, tag in OFFSETS:
            print("%-26s %-70s %s" % (n, where, tag))
        return 0
    if args.cmd == "select" and select_error(args):   # (its own words first, whether a game runs or not)
        raise SystemExit(select_error(args))
    if args.cmd == "api":
        return cmd_api(args)
    if args.cmd == "pictures":   # (files, and the game API of its own: no memory)
        import hs_api
        import hs_pictures
        sys.path.insert(0, os.path.join(REPO, "tools"))
        return hs_pictures.run(args, SHOTS, hs_api.open_sense)
    if args.cmd == "key":
        return cmd_key(args)
    if args.cmd == "msgbox":
        return cmd_msgbox(args)
    if args.cmd == "close":
        return cmd_close(args)
    if args.cmd == "stacks":
        import hs_stacks
        if not args.pid:
            sys.path.insert(0, os.path.join(REPO, "tools"))
            from hodlib import procs
            args.pid = game_pid(args.exe)
        return hs_stacks.run(args.pid, args.samples, args.gap, args.frames, args.out)
    if args.cmd == "press":
        pad = Pad(pad_addr(args))
        try:
            menu_press(pad, args.btn, args.hold)
        finally:
            pad.close()
        print("PASS press %s" % args.btn)
        return 0
    if args.cmd == "lobby" and args.what == "check":     # (offline: the online start's pages and rows vs menus.json)
        import hs_menu
        ok, lines = hs_menu.online_check()
        print("\n".join(lines))
        print(("PASS" if ok else "FAIL") + " lobby check")
        return 0 if ok else 1
    if args.cmd == "walk" and args.to is None and args.enemy is None:
        raise SystemExit("walk needs --to X or --enemy SEL")
    if args.cmd == "burst" and not args.when_ctrl:     # (frames only: no memory reads)
        return cmd_burst(args)
    if args.cmd == "replay" and not args.api_access:   # (OpenHoD only: replay.state / menu.replays: no memory route)
        raise SystemExit("replay needs --api-access (an OpenHoD start with game API 17)")
    if args.cmd == "pixels" and args.pid:   # (the window's picture only)
        return cmd_pixels(args, None) or 0
    sn = open_game(args)   # (a memory sense sets args.pid: the game's own audio session for `hits --sound`)
    if args.cmd == "burst":
        try:
            return cmd_burst(args, sn)
        finally:
            if not getattr(args, "bg_started", False):
                close_game(sn)
    try:
        rc = {"sense": cmd_sense, "census": cmd_census, "map": cmd_map, "conv": cmd_conv, "overlay": cmd_overlay,
              "walk": cmd_walk, "calib-jump": cmd_calib_jump,
              "face": lambda a, s: run_act(a, s, lambda act: act.face(a.sel)),
              "strike": lambda a, s: run_act(a, s, lambda act: act.strike(a.sel, a.move, a.seq, a.timeout, tries=a.tries,
                                                                 close_in=True)),
              "ui": cmd_ui, "compendium": cmd_compendium, "goto": cmd_goto, "select": cmd_select, "back": cmd_back, "lobby": cmd_lobby, "scene": cmd_scene, "wait": cmd_scene,
              "save": cmd_save, "status": cmd_status, "drops": cmd_drops, "pickup": cmd_pickup, "hits": cmd_hits,
              "read": cmd_read, "windows": cmd_windows, "pixels": cmd_pixels, "replay": cmd_replay}[args.cmd](args, sn)
    finally:
        close_game(sn)
        if args.save and isinstance(sn.m, cm.Recorder):
            sn.m.save(args.save)
            print("saved %d blocks to %s" % (len(sn.m.blocks), args.save))
    return rc or 0


if __name__ == "__main__":
    sys.modules.setdefault("hodsense", sys.modules["__main__"])   # (the hs_*.py parts import this same module)
    sys.exit(main(sys.argv[1:]))
