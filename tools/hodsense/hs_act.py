"""hodsense part 14: actions. Chests, items, what attacks are usable, Dual Crush, casting, and predictive strikes.
Pad and reads only (never writes guest memory, never takes window focus). Moves with part 13 (hs_nav).

  hodsense.py act chests                       every treasure chest: tag, x/y, state, opened, opener, boss chest
  hodsense.py act open [SEL] [--timeout S]     go to chest SEL (C<handle index>, "nearest"), press RT: PASS when the
                                               chest opened for this player, with the save diff (inventory, gold) and
                                               any new drops; FAIL with the reason
  hodsense.py act items                        the equipped consumable (count, effect) and the consumables owned
  hodsense.py act use [ITEM] [--force]         use the equipped consumable (hold LT, press RT): PASS when the count
                                               went down, with HP/MP before and after. ITEM must be the equipped one
  hodsense.py act heal [--hp | --mp] [--below PCT] [--force]   use the equipped consumable when it restores that
                                               resource and the resource is below PCT % (default 100) of the max
  hodsense.py act goto (--xy X Y | --room N | --enemy SEL) --heal-below PCT [--mp-below PCT]   nav goto with
                                               auto-heal: the equipped consumable is used when HP (MP) drops below
  hodsense.py act attacks                      what is usable now: each slot's item, button, MP cost and whether the
                                               MP covers it; MP and max MP; Dual Crush available or why not
  hodsense.py act dualcrush --answer [--timeout S]   the guest's instance of a two-PC crush: waits for the host's prompt, answers
  hodsense.py act dualcrush [--check] [--partner N] [--timeout S]   --check: the conditions one by one; else walk
                                               next to the partner, press the prompt button and watch states 34-36
  hodsense.py act cast (NAME | --slot N) [--dir U|D|F|N] [--charge [--hold S]] [--at SEL | --face L|R] [--watch S]   fire a slot through the
                                               character's own input (B + direction, X, Y, RB held, LT+RT); PASS when
                                               the MP went down by the cost (or the attack state/box showed for X/Y,
                                               the guardian object or summon state 38/39 showed for RB); --at faces SEL
                                               first, reports a hit; --face turns away and back so the throw
                                               goes that way (a B press only fired right after a turn, 2026-12-05).
                                               The line ends with the flight: the throw's own box, last frame seen,
                                               and the collision cell under it and ahead (C-em-247 why a knife stops)
  hodsense.py act hold [X|Y|B] [--hold S]      hold a plain attack button S seconds (1.5); PASS on state 23-25 or an
                                               attack box
  hodsense.py act strike SEL --predict [--move M]   as `strike`, aimed where SEL will be when the swing lands
  hodsense.py act intercept SEL [--move M] [--no-jump] [--no-dive]   plan a ground strike, a jump strike or a dive
                                               kick against SEL's predicted path, drive it, PASS on an HP drop
  hodsense.py act predict SEL [--seconds S] [--ahead S]   track SEL and print the prediction against what happened
  hodsense.py --selftest act                   offline: synthetic chests, items, Dual Crush, casts, walker / jumper /
                                               sine flyer / patrol tracks and simulated intercepts

Facts (tags: [code] read in the recompiled code or the exe image work/re/default_image.bin, [data] read in the game's
files, [game] measured in the game, [docs] from a note not re-read here, [guess]; addresses HarmonyRecomp v0.6.0):
- Treasure chest: vtable 0x821E7700 (the string "treasureBox" sits right before it; its slots are set-up 823A87A0,
  open 823A8CD0, give 823A8F78, net replay 823A9B20, message handler 823A9A50) [code]. Fields [code]: +228 state,
  +232/+236 x/y (the open sound's position, 823A9C20), +240 style (4 = the boss chest), +296 opened, +297 given, +360
  opener handle, +0xFC/+0x100 pools (CHEST_POOLS.md), +364 shown (boss chest after message 533). Player message 521
  opens it (823A9C20 stores the sender as opener, sets +296, plays sound 36). The opener's machine gives the item;
  chest consumables go to the inventory (ITEM_EVENTS_RE §3.2) [code]. RT opens a chest at its prompt [game, HoD 360
  controls, memory no-mnk-mode-use-vigem].
- Items: the equipment object *(entity+0x9C8): 15 u32 words (the slots), +76 the consumable count, +104 the owner
  [code 82448F08 / 8245B100]. The item button uses word 14 (+56) only, type 13, count > 0, local player only; message
  261 sets entity+0xB24 bit 4 and the use follows a frame later [code]. Use = hold LT, press RT [game]. A use that
  applies nothing consumes nothing (a potion at full HP) [code]. There is no equipment screen in a stage [user], so
  only the equipped consumable can be used.
- useset rows (58 bytes, from the file's row start): +16 kind (0 HP, 1 MP, 2 both, 3 cure), +18 amount (s16; HP and MP
  both read it), +20 > 0 makes the MP part a gradual one, +28 cure mask (0x400 poison, 0x200 curse, 0x800 stone),
  +30..+38 five s16 timed stat boosts (82454070 k 0-4; which stat is which: owed) [code 8246EF98 / 8246F000 / 8245B100
  + data]; +24 their duration (300/480/600 in the files: frames [guess]).
- Attack input [code 82450860 / 82450C88]: X pressed 0x20 -> slot 0, Y 0x40 -> slot 1 (no MP); B pressed 0x80 with the
  held direction bits picks a slot: 0x4 -> slot 9, 0x8 -> 11, 0x3 -> 10, none -> 8 (the first non-empty in that order);
  it needs MP >= the item's cost (823CA298) and then takes it. Which stick direction is which bit: [guess] 0x4 Up, 0x8
  Down, 0x3 left/right (--dir overrides). RB held 0x100 -> slot 12 guardian soul (MP >= its cost to start, then a
  drain; entity+0xA80 holds the object) [code 824501D0]; RB [guess from the "rb" move]. Slot 13 passive (Enchanted),
  slot 14 the consumable. No cooldown field in the cast path: only the MP check and the character's own permission
  (vt+352, vt+448) [code]. Jonathan's RB skill needs MP >= ctrl+764 (states 41/42) [code JONATHAN_TEMPLATE_RE].
- MP costs [code 823CA298 + data]: subweapon row +16, soul +42 (8246EC00), dark magic / spell / glyph / spirit /
  beast +36, martial art +34 (u16, rows read from the game's sets in package order, as hodlib.items). Max MP =
  body+0x14 + body+0x20 [docs BEHAVIOUR_API_SPEC "confirmed"; same pair layout as max HP].
- Dual Crush [code 8244F608 / 8244FBC0 / 8244FA98, exe constants 828FDF34/38, 821BFA40]: another player who passes
  82449450 within |dx| <= 24 and |dy| <= 8 px; the local player's timer entity+0xA6C (2668) counts while one is near
  and must reach 0.05 s; both players' MP >= the crush row's cost; not when GameData+4024 == 2 (a mode, [guess]
  meaning). The row: id = table 0x821C9FB8[starter char][answerer char] (chars 1-9, else id 8), row = *(*(*(0x8291D9A0)
  +4)+16) + 20 + 36 * id, MP u16 +20, +26 x 1/60 s. The answerer is the one whose partner is already in state 34 with
  partner+0xA70 == its handle and partner+0xA68 set. A press is message 272 (entity+0xB24 bit 0x2000) from the prompt
  object (entity+0xB98), refused while LT (held 0x800) is down; then entity+0xA70 = partner, +0xA68 = starter, and
  ctrl entry 129 sets ctrl+0x28E, which the module turns into state 34 -> 35 -> 36 [code]. The prompt's button: RT
  [guess: the same prompt object as the item, LT excluded]. Character id = entity+0x918 [code 8244FD40].
- Prediction: each tick the target's x/y is sampled; x is a least-squares line over the last 0.3 s, y a line or (when
  the curvature looks like gravity) a parabola; walkers turn at walls and ledges, patrols at the bounds already seen,
  periodic motion (a sine flyer) repeats its last period [guess: models fit to the samples, not the enemies' code].
  The enemy's own velocity +0x80/+0x84 is printed beside the fit [docs].
- The Bat (armc02) climbs to the first ceiling above its spot and wakes when a player passes below it [game:
  CH1_RECREATION.md, 2026-11-13]; live 2026-12-06 AC9a it roosted at y=16 and a player standing 114 px to its side
  for 30 s did not wake it [game]. How close "below" must be, and whether standing still counts, are not known: the
  32 px of travel's "straight under" goal is a choice, not a fact.
"""
import json
import math
import os
import struct
import time
from collections import deque

import hodsense as hs
import hs_save
import hs_status

ACT_FILE = os.path.join(hs.NOTES, "act.json")   # (learned attack start-up times)
TICK = 1 / 60.0
ROOSTS = {"armc02"}   # (enemies that roost still and wake for a player in a zone [code: WATER_ARMC02_LEDGES.md 2.6])
AHEAD = 150.0   # (px ahead of a roosting bat to wake it from: its zone reaches 200 ahead, WATER_ARMC02_LEDGES.md 2.6)
JUMP_OVERLAP_PX = 6.0   # (px of planned vertical overlap a jump swing needs with the hurt box (at most a quarter of its
#                         height): the learned reach is the union of every box seen, so a plan touching the box's
#                         edge by 4.7 px missed each time [GTC 4 RYU_OWN 2026-12-09: lift 41.9, learned down -14.6,
#                         his box 704..736])
AIR_PRESS = 0.1   # (s into a jump before the swing press: pressed 2 ticks after the jump, Simon's whip left no attack box
#                   at all, the ground swing just before it did [guess: dropped at the take-off; game: act_gamecheck
#                   2026-12-06 23:43 AC9a, "seen -"])
# Guards, touch boxes and the swing's own frames in jump plans (GTC 4 batch 25 RYU_OWN, Ryukotsuki form 3: about 30
# jump swings a run, 0 damage). Proven: his only hurt record sits 88-120 px over his feet; he has two 0x40020011
# records a frame (0x10 = a guard: HITBOX_OVERLAY_DESIGN, SHOT_MODULE_CONTRACT "kind 2 ... a guard -> s16") and one
# 0x40020001 (census); most jumps took off 27 px beside his x and were cut by hurt states (8/9/19/28), and 151 of 153
# hits on the player were "contact" (no attack record on the player's body) within 35 px of him. [guess] a swing that
# touches a guard record is blocked; the guard's 0x1 (body bit, WASM_LOADTIME_COMPILE 15.2) deals that contact damage;
# a swing's union box ("seen") hides that its live frames came before or after the overlap.
SIDE_KEEP_S = 0.5      # (s of guard / touch boxes Track keeps: animation frames swap the records)
TOUCH_NEAR_PX = 96.0   # (touch boxes count only within this of the target's x: its shots fly off and are not its body)
BODY_W, BODY_H = 8.0, 40.0   # (the player's body column for take-off checks: x +- 8, 40 px tall [guess: Soma's box])
AIR_DRIFT = True       # (jump plans may also hold the facing direction: the body drifts at the walk speed in the air
#                        [data: the air trace's planned arc, 2.9 px a 1/30 s with R held, ryu_own_play_air.jsonl])
JUMP_S_STEPS = (0, 1, 2, 3, 4, 5, 6, -1, -2, -3)   # (take-off spots tried, 8 px apart: + farther from the box)


def guard_boxes(ent):
    """Records with 0x10 (role "guard"): a swing that touches one does no damage [guess, see above]."""
    return [r["box"] for r in ent.get("boxes", ()) if r.get("role") == "guard" and r.get("box")]


def touch_boxes(ent, near=TOUCH_NEAR_PX):
    """Records of ent that hurt a player touching them, without its hurt records (a high hurt record is what the
    swing aims at): its attack records and its guard / body records with 0x1, within near px of its x."""
    x = ent.get("x")
    out = []
    for r in ent.get("boxes", ()):
        b, fl, role = r.get("box"), r.get("flags", 0), r.get("role")
        if not b or not (role == "attack" or (role in ("guard", "body") and fl & 1)):
            continue
        if isinstance(x, (int, float)) and hs.fin(float(x)) and abs((b[0] + b[2]) / 2.0 - x) > near:
            continue
        out.append(b)
    return out


def rel_box(b, x, y, d):
    """Box b relative to (x, y), x mirrored so + is ahead for facing d."""
    xa, xb = (b[0] - x) * d, (b[2] - x) * d
    return (round(min(xa, xb), 1), round(b[1] - y, 1), round(max(xa, xb), 1), round(b[3] - y, 1))


def abs_box(r, x, y, d):
    """rel_box's inverse."""
    xa, xb = x + d * r[0], x + d * r[2]
    return (min(xa, xb), y + r[1], max(xa, xb), y + r[3])


def union(bs):
    bs = [b for b in bs if b]
    return (min(b[0] for b in bs), min(b[1] for b in bs), max(b[2] for b in bs), max(b[3] for b in bs)) if bs else None


def frames_of(act, rkey):
    """This run's live frames of a swing ([(s after the press, box relative to the player, + ahead)]): the last clean
    watched swing (intercept), or None."""
    return (getattr(act, "swing_frames", None) or {}).get(rkey)


def learn_frames(act, rkey, frames, log=None):
    """Keep a watched swing's frames for jump plans (this run only: another weapon swings other frames)."""
    if len(frames) < 1:
        return
    act.__dict__.setdefault("swing_frames", {})[rkey] = [tuple(f) for f in frames]
    if log:
        log("  swing frames learned for %s: %d, +%.2f..+%.2f s" % (rkey, len(frames), frames[0][0], frames[-1][0]))


TRACE_SWING = None   # (path: intercept and cast append one JSON line per watched swing / throw: every frame's own
#                      attack boxes next to the target's hurt, guard and touch boxes; hs_play sets it beside --report)
TRACE_MAX = 120


def trace_swing(rec):
    global TRACE_MAX
    if not TRACE_SWING or TRACE_MAX <= 0:
        return
    TRACE_MAX -= 1
    try:
        with open(TRACE_SWING, "a", encoding="utf8") as f:
            f.write(json.dumps(rec) + chr(10))
    except (OSError, TypeError, ValueError):
        pass


def fmt_times(ts):
    if not ts:
        return "none"
    return "+%.2f..+%.2f s (%d)" % (ts[0], ts[-1], len(ts))

# ---- addresses and offsets (see the docstring for the tags)
CHEST_VT = 0x821E7700
CH_STATE, CH_X, CH_Y, CH_STYLE, CH_OPENED, CH_GIVEN, CH_OPENER, CH_SHOWN = 228, 232, 236, 240, 296, 297, 360, 364
CH_POOLS = (0xFC, 0x100)
E_CHAR = 0x918
E_LOCAL = 0x930
E_EQUIP = 0x9C8
EQ_COUNT = 76
E_DC_STARTER, E_DC_TIME, E_DC_PARTNER = 0xA68, 0xA6C, 0xA70
E_GUARDIAN = 0xA80
E_MSGFLAGS = 0xB24
B_MP, B_MPMAX = 8, (0x14, 0x20)
C_JON_COST = 764
MODE = hs.GAME_STATE + 4024
DC_ROWS = 0x8291D9A0
DC_IDS_AT = 0x821C9FB8
DC_IDS = [   # [code] exe image 0x821C9FB8: id by [starter char 1-9][answerer char 1-9] (read live when it is mapped)
    [8, 2, 1, 1, 1, 6, 7, 5, 8], [2, 8, 1, 1, 1, 6, 7, 5, 8], [1, 1, 0, 0, 0, 4, 3, 4, 8], [1, 1, 0, 0, 0, 4, 4, 4, 8],
    [1, 1, 0, 0, 0, 4, 4, 4, 8], [6, 6, 6, 6, 6, 6, 6, 6, 6], [7, 7, 3, 7, 7, 7, 7, 7, 7], [5, 5, 5, 5, 5, 5, 5, 5, 5],
    [8, 8, 8, 8, 8, 6, 7, 5, 8]]
DC_DX, DC_DY, DC_TIME = 24.0, 8.0, 0.05
DC_STATES = (34, 35, 36)
ATTACK_STATES = (23, 24, 25)
SUMMON_STATES = (38, 39)   # RB's own states: Maria's beast (ground / air), Soma's guardian poses [RE MARIA/SOMA]
CHARS = {1: "Soma", 2: "Alucard", 3: "Jonathan", 4: "Julius", 5: "Richter", 6: "Shanoa", 7: "Charlotte", 8: "Yoko",
         9: "Maria", 10: "Simon", 11: "Fuma", 16: "Axe Armor"}

# slot -> (what, pad buttons, the code fact); B slots carry the direction mask the exe tests
SLOTS = {
    0: ("weapon X", ["X"], "pressed 0x20 -> kind 0 [code 82450860]"),
    1: ("weapon Y", ["Y"], "pressed 0x40 -> kind 1 [code 82450860]"),
    8: ("B", ["B"], "pressed 0x80, no direction -> kind 2 [code 82450C88]"),
    9: ("B + dir 0x4", ["B"], "pressed 0x80 + held 0x4 -> kind 3 [code]; 0x4 = Up [guess]"),
    10: ("B + dir 0x3", ["B"], "pressed 0x80 + held 0x1|0x2 -> kind 4 [code]; left/right [guess]"),
    11: ("B + dir 0x8", ["B"], "pressed 0x80 + held 0x8 -> kind 5 [code]; 0x8 = Down [guess]"),
    12: ("RB held", ["RB"], "held 0x100 -> guardian soul [code 824501D0]; RB [guess]"),
    13: ("passive", [], "Enchanted slot (word 13) [docs HOST_CARDS_RE]"),
    14: ("item", ["LT", "RT"], "item button = input bit 0x800 (LT held), equipment word 14 [code 82448F08]; hold LT + RT [game]"),
}
B_DIR = {8: "N", 9: "U", 10: "F", 11: "D"}   # [guess] stick direction per B slot (see SLOTS)
COST_AT = {5: 16, 6: 42, 7: 36, 8: 36, 9: 36, 10: 36, 11: 36, 12: 34}   # [code 823CA298 + data] u16 per item type
CURES = ((0x400, "poison"), (0x200, "curse"), (0x800, "stone"))
ROWS_OVERRIDE = {}   # {type: [row bytes]} (selftest)
_rows = {}


def rows(t):
    """The item set rows of type t (base, then each installed package in order), as hodlib.items reads them."""
    if t in ROWS_OVERRIDE:
        return ROWS_OVERRIDE[t]
    if t not in _rows:
        out = []
        try:
            import sys
            sys.path.insert(0, os.path.join(hs.REPO, "tools"))
            from hodlib import items, library
            setname = items.TYPES[t][1]
            srcs = [(0, os.path.join(library.GAME_DATA, "data", "player", setname + ".dat"))]
            for pkg, folder in sorted((library.package_number(f), f) for f in library.official_folders()):
                p = os.path.join(folder, "data", "item", "%s_dlc%02d.dat" % (setname, pkg))
                if os.path.exists(p):
                    srcs.append((pkg, p))
            for pkg, path in srcs:
                first = items._first(path, setname) if pkg else None
                if first is not None:
                    out.extend([None] * max(0, first - len(out)))
                    del out[first:]
                out.extend(items._records(path))
        except Exception:  # noqa: BLE001  (no game data: costs print as "?")
            out = []
        _rows[t] = out
    return _rows[t]


def row_of(gid):
    k = hs_save.kind_of(gid) if gid else None
    if not k:
        return None, None, None
    rs = rows(k[0]) if k[0] in COST_AT or k[0] == 13 else []
    r = rs[k[1]] if 0 <= k[1] < len(rs) else None
    return k[0], k[1], r


def cost_of(gid):
    """The item's MP cost (u16), 0 for kinds without one, None when the row is not known."""
    t, _, r = row_of(gid)
    if t is None:
        return None
    if t not in COST_AT:
        return 0
    off = COST_AT[t]
    return struct.unpack_from(">H", r, off)[0] if r and len(r) >= off + 2 else None


def effect_of(gid):
    """A consumable's effect: {kind, amount, gradual, cures, boost} from its useset row, or None."""
    t, _, r = row_of(gid)
    if t != 13 or not r or len(r) < 30:
        return None
    kind, amount, slow = struct.unpack_from(">HhH", r, 16)
    mask = struct.unpack_from(">H", r, 28)[0]
    stats = list(struct.unpack_from(">5h", r, 30)) if len(r) >= 40 else [0] * 5
    return dict(kind=kind, amount=amount, gradual=slow > 0, cures=[n for b, n in CURES if mask & b],
                stats=stats, boost=struct.unpack_from(">H", r, 24)[0] if any(v > 0 for v in stats) else 0,
                hp=kind in (0, 2), mp=kind in (1, 2))


def fmt_effect(ef):
    if not ef:
        return "effect unknown"
    parts = []
    if ef["hp"]:
        parts.append("HP %+d" % ef["amount"])
    if ef["mp"]:
        parts.append("MP %+d%s" % (ef["amount"], " over time" if ef["gradual"] else ""))
    if ef["cures"]:
        parts.append("cures " + "/".join(ef["cures"]))
    if ef["boost"]:
        parts.append("stat boost %s for %d frames" % ("/".join("%+d" % v for v in ef["stats"]), ef["boost"]))
    return ", ".join(parts) or "no HP/MP/cure"


# ----------------------------------------------------------------------------------------------------- reads
def player(sn, slot):
    """{slot, e, ctrl, body, handle, char, hp, hpmax, mp, mpmax, state, x, y (feet), pos_y, local} or None."""
    if hasattr(sn, "api") and sn.api_newest() >= 19:   # (OpenHoD, game API 19: one read; no object addresses)
        q = sn.player_row(slot)
        if not q:
            return None
        import hs_api
        n = hs_api._num
        return dict(slot=slot, e=None, ctrl=None, body=None, handle=hs_api.handle_u32(q["h"]), char=q.get("character"),
                    hp=n(q.get("hp")), hpmax=n(q.get("hp_max")), mp=n(q.get("mp")), mpmax=n(q.get("mp_max")),
                    state=-1 if q.get("state") is None else int(q["state"]), x=n(q.get("x")), y=hs_api.feet(q),
                    pos_y=n(q.get("y")),
                    local=1 if q.get("local") else 2, h=q["h"], row=q)
    if hasattr(sn, "api"):   # (an older OpenHoD: what frame() has; no object addresses and no max values)
        e = next((p for p in sn.entities() if p["kind"] == "P" and p["slot"] == slot), None)
        return e and dict(slot=slot, e=None, ctrl=None, body=None, handle=e["handle"], char=sn.char_id(), hp=e["hp"],
                          hpmax=float("nan"), mp=e["mp"], mpmax=float("nan"), state=e["state"], x=e["x"], y=e["y"],
                          pos_y=e["pos_y"],
                          local=None)
    mem = sn.mem
    p = hs.cm.players(sn.m).get(slot)
    if not p:
        return None
    e, ctrl, body = p
    return dict(slot=slot, e=e, ctrl=ctrl, body=body, handle=mem.u32(e + 4), char=mem.s32(e + E_CHAR),
                hp=mem.f32(body + 4), hpmax=mem.f32(body + 0x10) + mem.f32(body + 0x1C), mp=mem.f32(body + B_MP),
                mpmax=mem.f32(body + B_MPMAX[0]) + mem.f32(body + B_MPMAX[1]), state=mem.s32(ctrl + 572),
                x=mem.f32(e + 0x8D4), y=hs.player_feet(mem, e), pos_y=mem.f32(e + 0x8D8),
                local=mem.s32(e + E_LOCAL))


def players(sn):
    if hasattr(sn, "api"):
        return [p for p in (player(sn, e["slot"]) for e in sn.entities() if e["kind"] == "P" and e["slot"]) if p]
    return [p for p in (player(sn, s) for s in sorted(hs.cm.players(sn.m))) if p]


def equipment(sn, p):
    """(15 slot words, consumable count) of player p's (player()) live equipment object, or (None, 0)."""
    if hasattr(sn, "api"):   # (OpenHoD: player.loadout, and the count stage.players gave with p)
        lo = sn._one("player.loadout", {"h": p["h"]}) if p.get("h") else None
        return ([int(v or 0) for v in lo["slots"]], int(p["row"].get("item_count") or 0)) if lo else (None, 0)
    mem = sn.mem
    eq = mem.u32(p["e"] + E_EQUIP)
    if not hs.is_ptr(eq):
        return None, 0
    d = mem.raw(eq, 60)
    return (list(struct.unpack(">15I", d)) if d else None), mem.u32(eq + EQ_COUNT)


def chests(sn):
    if hasattr(sn, "api"):   # (OpenHoD: items.chests)
        return sn.chests()
    mem = sn.mem
    out = []
    for h, o in sn.table():
        if mem.u32(o) != CHEST_VT:
            continue
        out.append(dict(tag="C%d" % (h & 0xFFFF), handle=h, obj=o, state=mem.s32(o + CH_STATE),
                        x=mem.f32(o + CH_X), y=mem.f32(o + CH_Y), style=mem.s32(o + CH_STYLE),
                        opened=mem.u8(o + CH_OPENED), given=mem.u8(o + CH_GIVEN), opener=mem.u32(o + CH_OPENER),
                        pools=(mem.s32(o + CH_POOLS[0]), mem.s32(o + CH_POOLS[1])), shown=mem.u8(o + CH_SHOWN)))
    return out


def fmt_chest(c, who=None):
    op = ""
    if c["opened"]:
        op = " OPENED by %s" % ((who or {}).get(c["opener"]) or "handle %08X" % c["opener"])
    g = c.get("gave")
    if g:
        import hs_api
        op += ", gave item %s: %s" % (g["item"], hs_api.ApiSense.item_text(g["item"], g.get("uuid")))
    return "%-6s x=%7.1f y=%7.1f state %d%s%s%s" % (
        c["tag"], c["x"], c["y"], c["state"], " BOSS chest%s" % ("" if c["shown"] else " (not shown yet)")
        if c["style"] == 4 else "", " pools %d/%d" % c["pools"] if c["pools"] else "", op)


def pick_chest(cs, sel, me=None, closed=True):
    live = [c for c in cs if hs.fin(c["x"], c["y"]) and (not closed or not c["opened"])]
    if not live:
        return None
    if sel in (None, "", "nearest"):
        return min(live, key=lambda c: abs(c["x"] - me["x"]) + abs(c["y"] - me["y"])) if me else live[0]
    for c in live:
        if c["tag"].lower() == str(sel).lower() or (str(sel).lower() == "boss" and c["style"] == 4):
            return c
    return None


# ------------------------------------------------------------------------------------------------- attacks
def guardian_out(sn, p):
    """Whether player p's guardian soul is out (OpenHoD: stage.players' guardian_out)."""
    return bool(p["row"].get("guardian_out")) if p.get("row") else bool(sn.mem.u32(p["e"] + E_GUARDIAN))


def attacks(sn, slot=1):
    """[{slot, what, buttons, item, name, cost, usable, why}] for the player, plus the player dict."""
    p = player(sn, slot)
    if not p:
        return None, []
    words, count = equipment(sn, p)
    out = []
    for s, (what, btns, code) in sorted(SLOTS.items()):
        gid = words[s] if words else 0
        row = dict(slot=s, what=what, buttons=btns, code=code, item=gid, name=hs_save.item_name(gid), cost=None,
                   usable=False, why="")
        if not gid:
            row["why"] = "empty"
        elif s == 13:
            row["why"] = "passive"
        elif s == 14:
            ef = effect_of(gid)
            row["count"], row["effect"] = count, ef
            row["usable"] = count > 0 and p["local"] == 1
            row["why"] = "%d left, %s" % (count, fmt_effect(ef)) if count else "none left"
        else:
            c = cost_of(gid)
            row["cost"] = c
            if c is None:
                row["usable"], row["why"] = True, "MP cost not known (no game data)"
            elif c and hs.fin(p["mp"]) and p["mp"] < c:
                row["why"] = "MP %.0f < cost %d" % (p["mp"], c)
            else:
                row["usable"], row["why"] = True, ("MP %d" % c) if c else "no MP"
        if hs.fin(p["hp"]) and p["hp"] <= 0:
            row["usable"], row["why"] = False, "dead"
        out.append(row)
    if p["char"] == 3:
        c = int(p["row"].get("skill_cost") or 0) if p.get("row") else sn.mem.u32(p["ctrl"] + C_JON_COST)
        out.append(dict(slot="RB", what="RB skill (states 41/42)", buttons=["RB"], item=0, name="Jonathan's MP skill",
                        cost=c, usable=hs.fin(p["mp"]) and p["mp"] >= c, code="[code] TryMpSkill, ctrl+764",
                        why="MP %d" % c))
    return p, out


def dc_rows(mem):
    """(row address, count) of the Dual Crush table (8246EF10), or (0, 0)."""
    a = mem.u32(DC_ROWS)
    b = mem.u32(a + 4) if hs.is_ptr(a) else 0
    x = mem.u32(b + 16) if hs.is_ptr(b) else 0
    n = mem.u32(x + 8) if hs.is_ptr(x) else 0
    return (x + 20, n) if hs.is_ptr(x) and 0 < n < 1000 else (0, 0)


def dc_id(mem, starter, answerer):
    if not (1 <= starter <= 9 and 1 <= answerer <= 9):
        return 8
    v = mem.raw(DC_IDS_AT + 4 * ((starter - 1) * 9 + answerer - 1), 4)
    if v and 0 <= struct.unpack(">i", v)[0] < 64:
        return struct.unpack(">i", v)[0]
    return DC_IDS[starter - 1][answerer - 1]


def dualcrush_status(sn, slot=1, partner=None):
    """{ok, reasons, lines, partner, starter, id, cost, time}: every condition of 8244F608 checked from memory."""
    mem = sn.mem
    me = player(sn, slot)
    if not me:
        return dict(ok=False, reasons=["player %d not found" % slot], lines=[], partner=None)
    lines, reasons = [], []
    mode = mem.u32(MODE)
    lines.append("mode GameData+4024 = %d%s" % (mode, " (Dual Crush off in this mode)" if mode == 2 else ""))
    if mode == 2:
        reasons.append("GameData+4024 == 2")
    if hs.fin(me["hp"]) and me["hp"] <= 0:
        reasons.append("dead")
    if me["local"] != 1:
        reasons.append("player %d is not local (+0x930 = %d)" % (slot, me["local"]))
    others = [p for p in players(sn) if p["slot"] != slot and (partner is None or p["slot"] == partner)]
    near = []
    for p in others:
        dx, dy = p["x"] - me["x"], p["pos_y"] - me["pos_y"]   # (the game compares positions, not feet)
        ok = abs(dx) <= DC_DX and abs(dy) <= DC_DY and not (hs.fin(p["hp"]) and p["hp"] <= 0)
        lines.append("P%d %s dx %+.1f dy %+.1f%s" % (p["slot"], CHARS.get(p["char"], "char%d" % p["char"]), dx, dy,
                                                    " near" if ok else " (needs |dx| <= 24, |dy| <= 8, alive)"))
        if ok:
            near.append((abs(dx) + abs(dy), p))
    if not others:
        reasons.append("no other player (Dual Crush needs two)")
    elif not near:
        reasons.append("no partner within 24 x 8 px")
    pt = min(near, key=lambda v: v[0])[1] if near else (min(others, key=lambda p: abs(p["x"] - me["x"]))
                                                         if others else None)
    out = dict(ok=False, reasons=reasons, lines=lines, partner=pt, starter=True, id=None, cost=None)
    if pt:
        answering = (pt["state"] == 34 and mem.u32(pt["e"] + E_DC_PARTNER) == me["handle"] and
                     mem.u32(pt["e"] + E_DC_STARTER) != 0)
        out["starter"] = not answering
        s, a = (me["char"], pt["char"]) if not answering else (pt["char"], me["char"])
        out["id"] = dc_id(mem, s, a)
        ra, n = dc_rows(mem)
        if ra and out["id"] < n:
            row = ra + 36 * out["id"]
            out["cost"] = mem.raw(row + 20, 2) and struct.unpack(">H", mem.raw(row + 20, 2))[0]
            t = mem.raw(row + 26, 2)
            out["time"] = struct.unpack(">H", t)[0] / 59.94 if t else None
        lines.append("%s with P%d: crush id %d, MP cost %s" % ("answering" if answering else "starting", pt["slot"],
                                                             out["id"], out["cost"] if out["cost"] is not None
                                                             else "? (table not mapped)"))
        if out["cost"] is not None:
            for p in (me, pt):
                if not (hs.fin(p["mp"]) and p["mp"] >= out["cost"]):
                    reasons.append("P%d MP %.0f < %d" % (p["slot"], p["mp"], out["cost"]))
    tm = mem.f32(me["e"] + E_DC_TIME)
    lines.append("near timer %.3f s (needs %.2f)" % (tm, DC_TIME) if hs.fin(tm) else "near timer unreadable")
    if near and hs.fin(tm) and tm < DC_TIME:
        reasons.append("not near long enough yet (%.3f < %.2f s)" % (tm, DC_TIME))
    out["ok"] = not reasons
    return out


# ------------------------------------------------------------------------------------------------ pad helpers
class Hands:
    """Pad steps on an hodsense.Actor's pad/sleep/now."""

    def __init__(self, act):
        self.a = act

    def tap(self, btns, s=0.1, after=0.0):
        self.a.pad.hold(btns)
        self.a.sleep(s)
        self.a.pad.hold([])
        if after:
            self.a.sleep(after)

    def chord(self, hold, press, lead=0.12, s=0.1):
        """Hold `hold`, then press `press` on top (LT then RT for the item), release all."""
        self.a.pad.hold(hold)
        self.a.sleep(lead)
        self.a.pad.hold(hold + press)
        self.a.sleep(s)
        self.a.pad.hold(hold)
        self.a.sleep(0.05)
        self.a.pad.hold([])

    def face(self, d):
        me = self.a.me()
        if me and me["face"] != d:
            self.tap(["R" if d > 0 else "L"], 0.025, 0.06)


def watch(act, sec, fn):
    """Call fn(frame) every tick for sec seconds; stop early when it returns a true value (returned)."""
    t0 = act.now()
    while act.now() - t0 < sec:
        v = fn(act.sn.frame(tries=1))
        if v:
            return v
        act.sleep(TICK)
    return None


def nav_for(act, sn, grid, args, heal=None):
    import hs_nav
    m = hs_nav.Model(act.char_id())
    nm = hs_nav.NavMap(grid, m)
    cls = HealNav if heal else hs_nav.Nav
    nav = cls(act, nm, react=not getattr(args, "no_react", False), hits_fail=False, log=act.log)
    if heal:
        nav.heal = heal
    return nav


def go_near(act, sn, grid, args, x, y, rng=12.0, what="", timeout=30.0):
    """Walk with nav to a stand spot within rng px of x and 24 px of the feet y; then line up with a plain walk."""
    nav = nav_for(act, sn, grid, args)
    ok, why = nav.goto(lambda n: abs(n["x"] - x) <= max(rng, 16.0) and abs(n["y"] - y) <= 24 and not n["low"],
                       what or "x=%.0f y=%.0f" % (x, y), (x, y), timeout=timeout)
    if not ok:
        return False, why
    ok2, why2 = act.walk(lambda f: x, tol=min(rng, 6.0), timeout=4.0)
    return ok2, why + "; " + why2


# ------------------------------------------------------------------------------------------------- chests
CHEST_GIVE_S = 10.0   # (OpenHoD: from the open to the item, the lid's animation between)
CHEST_SHOW_S = 20.0   # (`act open boss`: from the boss's fall to its chest)


def chest_coming(c):
    """The boss chest is shown but not standing yet: it fades in where the set file has it, often in the air (state 3, 2 s),
    falls (4) and lands (5) [code 823A8F78]. Until then its y is no place to walk to."""
    return c["style"] == 4 and bool(c["shown"]) and not c["opened"] and c["state"] in (2, 3, 4)


def open_chest(act, sn, grid, args, sel="nearest", timeout=30.0):
    me = act.me()
    if not me:
        return False, "player %d not found" % act.player
    cs = chests(sn)
    c = pick_chest(cs, sel, me)
    t0 = act.now()
    while (str(sel).lower() == "boss" and not (c and c["shown"]) or c and chest_coming(c)) and act.now() - t0 < CHEST_SHOW_S:
        act.sleep(0.5)
        cs = chests(sn)
        c = pick_chest(cs, sel, me)
    if not c:
        return False, "no closed chest %r (chests: %s)" % (sel, ", ".join(
            "%s%s" % (x["tag"], " opened" if x["opened"] else "") for x in cs) or "none")
    if c["style"] == 4 and not c["shown"]:
        return False, "%s is the boss chest and has not appeared yet (message 533 shows it)" % c["tag"]
    before = hs_save.snapshot(sn.mem)
    seq = sn.gives()[0] if hasattr(sn, "api") else 0
    drops0 = {d["handle"] for d in hs_status.drops(sn)}
    ok, why = go_near(act, sn, grid, args, c["x"], c["y"], 10.0, "chest %s" % c["tag"], timeout)
    if not ok:
        return False, "could not reach chest %s: %s" % (c["tag"], why)
    h = Hands(act)
    me = act.me()
    pl = player(sn, act.player)
    for attempt in range(3):
        h.tap(["RT"], 0.12)
        got = watch(act, 1.5, lambda f: next((x for x in chests(sn) if x["handle"] == c["handle"] and x["opened"]),
                                             None))
        if got:
            break
        act.sleep(1.0)   # (a press faster than about 1 s apart can be dropped)
    else:
        return False, "%s did not open after 3 RT presses at x=%.0f (chest x=%.0f; prompt not shown?)" % (
            c["tag"], me["x"], c["x"])
    if pl and got["opener"] != pl["handle"]:
        return False, "%s opened, but by handle %08X, not player %d (%08X)" % (c["tag"], got["opener"], act.player,
                                                                            pl["handle"])
    gave = ""
    if hasattr(sn, "api"):   # (OpenHoD: the game says what the chest gave this player)
        g = sn.give_from(act, c["h"], seq, CHEST_GIVE_S)
        if not g:
            return False, "%s opened by player %d, but gave this player nothing within %.0f s" % (c["tag"], act.player,
                                                                                               CHEST_GIVE_S)
        gave = " gave item %s: %s;" % (g["item"], sn.item_text(g["item"], g.get("uuid")))
    act.sleep(1.5)   # (the give runs from the open state; the popup follows)
    after = hs_save.snapshot(sn.mem)
    changes = hs_save.diff(before, after)
    new = [d for d in hs_status.drops(sn) if d["handle"] not in drops0]
    return True, "%s opened by player %d;%s save: %s%s" % (c["tag"], act.player, gave, "; ".join(changes),
                                                          ("; new drops: " + ", ".join(
                                                              d["name"] for d in new)) if new else "")


# -------------------------------------------------------------------------------------------------- items
def item_state(sn, slot):
    p = player(sn, slot)
    if not p:
        return None, None, 0
    words, count = equipment(sn, p)
    return p, (words[14] if words else 0), count


# hurt 26-30, death 31, revive/petrify 32 in every character's state table [code: charviewer_states.json]
HURT_STATES = (26, 27, 28, 29, 30, 31, 32)


def use_item(act, sn, want=None, force=False, need=None):
    """Use the equipped consumable. want: a name/id that must be the equipped one. need: 'hp'/'mp' to check first."""
    p, gid, count = item_state(sn, act.player)
    if not p:
        return False, "player %d not found" % act.player
    if not gid:
        return False, "no consumable equipped (slot 14 empty); there is no equip screen in a stage"
    if want is not None:
        w = hs_save.find_item(want)
        if w != gid:
            return False, "%s is not the equipped consumable (%s, %d left): only slot 14 can be used in a stage" % (
                hs_save.item_name(w), hs_save.item_name(gid), count)
    if count <= 0:
        return False, "%s: none left" % hs_save.item_name(gid)
    if p["local"] != 1:
        return False, "player %d is not local: the item button runs only on the owner's machine" % act.player
    if hs.fin(p["hp"]) and p["hp"] <= 0:
        return False, "player %d is dead" % act.player
    ef = effect_of(gid)
    if ef and not force:
        full_hp = hs.fin(p["hp"], p["hpmax"]) and p["hpmax"] > 0 and p["hp"] >= p["hpmax"]
        full_mp = hs.fin(p["mp"], p["mpmax"]) and p["mpmax"] > 0 and p["mp"] >= p["mpmax"]
        if ef["kind"] in (0, 1, 2) and not ef["cures"] and not ef["boost"] and ef["amount"] > 0 and \
                (not ef["hp"] or full_hp) and (not ef["mp"] or full_mp):
            return False, ("%s would apply nothing (%s at full): the game then consumes nothing; --force to press "
                           "anyway" % (hs_save.item_name(gid), "/".join(k for k in ("HP", "MP") if ef[k.lower()])))
    if need and ef and not ef[need]:
        return False, "%s does not restore %s (%s)" % (hs_save.item_name(gid), need.upper(), fmt_effect(ef))
    inv0 = save_copies(sn, gid)

    def moved(f):
        """Which sign of a use shows: the equipment count, the save's copies, or HP/MP rising by the item's amount
        (not the gradual MP kind: the natural MP regen looks the same)."""
        q_ = player(sn, act.player)
        c_ = live_count(sn, act.player, gid)
        if c_ is not None and c_ < count:   # (a good read of the same item only: a failed read is None)
            return "count"
        inv_now = save_copies(sn, gid)
        if inv0 and inv_now is not None and inv_now < inv0:
            return "save copies"
        if q_ and ef and ef["amount"] > 0:
            # (a rise of at least half what the item can add, and 5: the natural MP regen gave +6 in one use's
            # watch, live 2026-12-06 AC4a, and looked like a Mind Up)
            for k in ("hp", "mp"):
                if not ef[k] or (k == "mp" and ef["gradual"]) or not hs.fin(q_[k], p[k], p[k + "max"]):
                    continue
                need = max(5.0, 0.5 * min(ef["amount"], p[k + "max"] - p[k]))
                if q_[k] - p[k] >= need:
                    return k.upper()
        return None
    # (live 2026-12-06 AC3/AC4: LT+RT right after a walk or a B cast used nothing, HP/MP/save count all unchanged;
    # it worked on 11-30 (runner 5 U1) with the pad idle first. Pad presses closer than about 1 s get dropped
    # [CLAUDE.local.md]: idle first, a longer chord, and one more try after a full second.)
    got, tries, other, gates, tz = None, 0, set(), [], [None]

    def gate():
        """The use's gates in 82448F08 [code]: +2380 must be < 1 for the item HUD (+2968 its handle, -1 none) to be
        made; message 261 then sets +2852 bit 4 and the next frame with LT held (input bit 0x800) uses the item.
        +2852 is cleared every frame (recomp.20:28669) and the HUD's delay is 0.0 (0x821030C4), so bit 4 is rarely
        caught; each change is stamped with ms since the chord began (the HUD at 0 ms: LT is 0x800; at 200: RT)."""
        e = p["e"]
        if hasattr(sn, "api"):   # (OpenHoD: the same three by name; the HUD as 1 up, all ones none, 0 unread)
            r_ = sn.player_row(act.player) or {}
            g = (r_.get("item_lock") or 0, int(bool(r_.get("item_message"))),
                 {True: 1, False: 0xFFFFFFFF}.get(r_.get("use_prompt"), 0))
        else:
            g = (sn.mem.s32(e + 2380), (sn.mem.u32(e + 2852) or 0) >> 2 & 1, sn.mem.u32(e + 2968))   # (raw: 0 =
            #                                                                 a failed read, never taken for a HUD)
        if not gates or gates[-1][0] != g:
            gates.append((g, None if tz[0] is None else int(round(1000 * (act.now() - tz[0])))))

    def seen(f):
        gate()
        q_ = player(sn, act.player)
        if q_ and q_["state"] not in (1, 2):
            other.add(q_["state"])
        return moved(f)

    def chord():
        """Hold LT (the item bit 0x800: the HUD comes 31-47 ms after LT alone, live 2026-12-06 20:29), wait for the
        item HUD and 0.3 s more, then tap RT with LT still held; one more RT tap if no use shows within 0.6 s and the
        HUD is still up. The HUD widget takes its confirm button only once its 0.2 s appear animation is done (base
        update 825A0B90: vt+16 = 825A00C0 is true when *(widget+12)+128 == 0.2 [0x82103D38]; then the press edge
        8259ECA0(widget record +96, pad +2356)): RT at 200 ms after LT came 30-50 ms too early and counted only now
        and then [code + game]. LT is let go at once on a sign; gates read every tick."""
        tz[0] = act.now()
        act.pad.hold(["LT"])
        t1 = act.now()
        while act.now() - t1 < 0.6:   # (the HUD appears: +2968 not -1; a failed read (0) counts, then time decides)
            gate()
            if gates and gates[-1][0][2] != 0xFFFFFFFF:
                break
            act.sleep(TICK)
        watch(act, 0.3, lambda f: gate())
        for tap in (1, 2):
            act.pad.hold(["LT", "RT"])
            watch(act, 0.12, lambda f: gate())
            act.pad.hold(["LT"])
            t2, sign = act.now(), None
            while act.now() - t2 < 0.6:
                gate()
                sign = moved(None)
                if sign:
                    break
                act.sleep(TICK)
            if sign or (gates and gates[-1][0][2] == 0xFFFFFFFF):   # (HUD gone: another tap would make a new one)
                break
        act.pad.hold([])
    for gap in (0.3, 1.1):
        if tries and (other or moved(None)):   # (no second press when the first may have worked: a late sign, or
            got = moved(None)                  # the player left stand/walk (a use pose?): never two items used)
            break
        tries += 1
        act.pad.hold([])
        t0 = act.now()
        while act.now() - t0 < gap + 3.0:   # (idle at least `gap` s, standing or walking (1/2): AC3 pressed in the
            q0 = player(sn, act.player)     # unnamed state 3 and nothing was used; then press anyway, never hurt)
            if act.now() - t0 >= gap and (not q0 or q0["state"] in (1, 2) or
                                          (act.now() - t0 >= gap + 1.2 and q0["state"] not in HURT_STATES)):
                break
            act.sleep(TICK)
        q0 = player(sn, act.player)
        if q0 and q0["state"] in HURT_STATES:   # (the game refuses items while hurt: vt+156/168 [code 82448F08])
            act.pad.hold([])
            return False, "%s not used: the player stayed in hurt state %d for %.1f s (no press)" % (
                hs_save.item_name(gid), q0["state"], act.now() - t0)
        if tries > 1:
            got = moved(None)   # (a late sign during the idle wait: no second press)
            if got:
                break
        gate()
        chord()
        got = watch(act, 1.5, seen)
        if got:
            break
    q, gid2, _ = item_state(sn, act.player)
    if not q:
        return False, "player %d gone after the press" % act.player
    c2 = live_count(sn, act.player, gid)
    act.sleep(0.2)
    q = player(sn, act.player) or q
    inv1 = save_copies(sn, gid)
    c3 = live_count(sn, act.player, gid)   # (again after the wait: a heal can land a frame before the count drops)
    if c3 is not None and (c2 is None or c3 < c2):
        c2 = c3
    info = "%s: count %d -> %s, save copies %s -> %s, HP %.0f -> %.0f/%.0f, MP %.0f -> %.0f/%.0f (%s); %d press%s" % (
        hs_save.item_name(gid), count, "?" if c2 is None else c2, inv0, inv1, p["hp"], q["hp"], q["hpmax"], p["mp"], q["mp"], q["mpmax"],
        fmt_effect(ef), tries, "" if tries == 1 else "es") + (
        "; states other than stand/walk after the press: %s (not pressed again)" % sorted(other) if other and not got
        else "") + (
        "; gates (+2380, +2852 bit 4, HUD +2968) seen: %s" % " -> ".join(
            "(%s, %s, %s)%s" % (a, b, "none" if c == 0xFFFFFFFF else "%X" % c if c else c,
                                "" if t is None else "@%dms" % t) for (a, b, c), t in gates[:16])
        if not got and gates else "")
    if got and c2 is not None and c2 < count:
        return True, "used " + info
    if got in ("HP", "MP") and c2 is not None and c2 >= count and inv1 is not None and inv0 and inv1 >= inv0:
        return False, ("nothing used after LT+RT: %s rose, but the equipment count and the save copies both read "
                       "unchanged (a regen, not the item): " % got) + info
    if got:
        return True, "used (seen as %s; the equipment count read did not move: that read is suspect) %s" % (got, info)
    return False, "nothing used after LT+RT (count, save copies and HP/MP all unchanged): " + info


def live_count(sn, slot, gid):
    """The equipped consumable's count when slot 14 still holds gid (the item may empty the slot at 0: then 0), or
    None when a read fails: a failed read must never look like a use."""
    p = player(sn, slot)
    if hasattr(sn, "api"):
        w, c = (p["row"].get("item"), p["row"].get("item_count")) if p and p.get("row") else (None, None)
        return None if w is None or c is None else c if w == gid else 0 if w == 0 and c == 0 else None
    eq = sn.mem.u32(p["e"] + E_EQUIP) if p else 0
    if not hs.is_ptr(eq):
        return None
    w, c = sn.mem.raw(eq + 56, 4), sn.mem.raw(eq + EQ_COUNT, 4)
    if not w or not c:
        return None
    w, c = struct.unpack(">I", w)[0], struct.unpack(">I", c)[0]
    return c if w == gid else 0 if w == 0 and c == 0 else None


def save_copies(sn, gid):
    """Copies of item gid in the save's inventory (u8 at +0x3E8 + id, high nibble) [docs, hs_save]; None when the
    byte can't be read (a failed read must not look like a drop)."""
    if not 0 < gid < hs_save.INV_SIZE:
        return None
    if hasattr(sn, "api"):   # (OpenHoD: save.inventory, the same bytes)
        inv = sn._one("save.inventory", None)
        return int(inv[gid]) >> 4 if inv and gid < len(inv) else None
    d = sn.mem.raw(hs_save.INVENTORY + gid, 1)
    return d[0] >> 4 if d else None


class AutoHeal:
    """Uses the equipped consumable when HP (MP) falls below a share of the max; at most once per `gap` s."""

    def __init__(self, act, sn, hp_below=None, mp_below=None, gap=2.0, log=print):
        self.act, self.sn, self.hp_below, self.mp_below, self.gap, self.log = act, sn, hp_below, mp_below, gap, log
        self.last, self.used, self.busy = -1e9, [], False

    def need(self):
        p = player(self.sn, self.act.player)
        if not p:
            return None
        for k, lim in (("hp", self.hp_below), ("mp", self.mp_below)):
            if lim is not None and hs.fin(p[k], p[k + "max"]) and p[k + "max"] > 0 and \
                    100.0 * p[k] / p[k + "max"] < lim:
                return k
        return None

    def check(self):
        if self.busy or self.act.now() - self.last < self.gap:
            return None
        k = self.need()
        if not k:
            return None
        self.busy, self.last = True, self.act.now()
        try:
            ok, why = use_item(self.act, self.sn, need=k)
        finally:
            self.busy = False
        self.used.append((ok, why))
        self.log("  auto-heal (%s low): %s %s" % (k.upper(), "PASS" if ok else "FAIL", why))
        return ok


def _heal_nav():
    import hs_nav

    class _HealNav(hs_nav.Nav):
        """hs_nav.Nav whose every tick first gives the auto-heal a chance (hs_nav.py itself is unchanged)."""
        heal = None

        def tick(self, btns, react=None):
            if self.heal is not None:
                self.heal.check()
            return hs_nav.Nav.tick(self, btns, react)
    return _HealNav


class _Lazy:
    def __call__(self, *a, **kw):
        return _heal_nav()(*a, **kw)


HealNav = _Lazy()


# ------------------------------------------------------------------------------------------------- casting
def find_slot(rows_, name):
    s = str(name).lower()
    hits = [r for r in rows_ if r["item"] and isinstance(r["slot"], int) and s in r["name"].lower()]
    if not hits:
        raise SystemExit("cast %r: no equipped item matches (equipped: %s)" % (name, ", ".join(
            "%s:%s" % (r["slot"], r["name"]) for r in rows_ if r["item"])))
    return hits[0]


def cast_buttons(slot, d, dirkey=None):
    """[(buttons, seconds)] for a slot; d = facing (+1/-1) for a 'F' direction."""
    what, btns, _ = SLOTS[slot]
    if slot in B_DIR:
        k = (dirkey or B_DIR[slot]).upper()
        held = {"U": ["U"], "D": ["D"], "F": ["R" if d > 0 else "L"], "N": []}[k]
        return [(held, 0.05), (held + ["B"], 0.1)]
    return [(btns, 0.1)]


def arc_key(r, char):
    return "%s/char%s" % (r.get("item"), char)


def arc_of(act, key):
    """This run's thrown arc of a B-slot item ([(s after the throw began, box relative to the throw spot, + ahead)]),
    or None: cast learns it from the player's own attack boxes while the throw is watched."""
    return (getattr(act, "arcs", None) or {}).get(key)


def arc_note(arc):
    """'arc N frames, top U px up at F px out, out to X px': what the thrown sub-weapon / soul reached."""
    if not arc:
        return "no arc seen"
    top = min(arc, key=lambda f: f[2])
    return "arc %d frames +%.2f..+%.2f s, top %.0f px up at %.0f..%.0f px out, out to %.0f px" % (
        len(arc), arc[0][0], arc[-1][0], -top[2], top[1], top[3], max(f[3] for f in arc))


def flight_note(path, d, grid, watch_end=None, spot=None):
    """', flight N frames, last at +T s x A..B y C..D, under (col,row)=0xCC room R, ahead (col,row)=0xCC room R, ended
    early / still flying': where the thrown box was on its last watched frame and the collision cells there. path =
    [(s after the throw began, absolute box)]; the cell under is the one at the box centre, the one ahead 8 px past
    its leading edge (d = facing); grid may be None (no cells). watch_end: the last watched second: a last frame
    well before it means the box ended (a wall, an enemy, its own life), else it was still flying. spot: the (x, y)
    the throw began from. parse_flight reads the note back."""
    if not path:
        return ""
    t, b = path[-1]
    cx, cy = (b[0] + b[2]) / 2.0, (b[1] + b[3]) / 2.0
    lead = b[2] if d > 0 else b[0]
    out = ", flight %d frames%s, last at +%.2f s x %.0f..%.0f y %.0f..%.0f" % (
        len(path), (" from x %.0f y %.0f facing %s" % (spot[0], spot[1], "right" if d > 0 else "left")) if spot else "",
        t, b[0], b[2], b[1], b[3])
    if grid is not None:
        for what, x in (("under", cx), ("ahead", lead + 8.0 * d)):
            c, r = int(x // 16), int(cy // 16)
            try:
                out += ", %s (%d,%d)=0x%02X room %d" % (what, c, r, grid.code(c, r), grid.room(c, r))
            except Exception:  # noqa: BLE001  (off the grid)
                out += ", %s (%d,%d)=off the map" % (what, c, r)
    if watch_end is not None:
        out += ", ended early" if t < watch_end - 0.15 else ", still flying"
    return out


def parse_flight(line):
    """flight_note's text back as numbers (a kit expect's helper): {n, t, x0, x1, y0, y1, from_x, from_y, face (1 / -1 /
    None), under / ahead: (col, row, code, room) or None, ended: True (ended early) / False (still flying) / None}, or
    None when the line has no flight."""
    import re
    m = re.search(r"flight (\d+) frames(?: from x (-?\d+) y (-?\d+) facing (right|left))?, last at \+([\d.]+) s "
                  r"x (-?\d+)\.\.(-?\d+) y (-?\d+)\.\.(-?\d+)", line or "")
    if not m:
        return None

    def cell(w):
        c = re.search(r", %s \((-?\d+),(-?\d+)\)=0x([0-9A-F]{2}) room (\d+)" % w, line)
        return (int(c.group(1)), int(c.group(2)), int(c.group(3), 16), int(c.group(4))) if c else None
    return {"n": int(m.group(1)), "from_x": int(m.group(2)) if m.group(2) else None,
            "from_y": int(m.group(3)) if m.group(3) else None,
            "face": {"right": 1, "left": -1}.get(m.group(4)), "t": float(m.group(5)), "x0": int(m.group(6)),
            "x1": int(m.group(7)), "y0": int(m.group(8)), "y1": int(m.group(9)), "under": cell("under"),
            "ahead": cell("ahead"), "ended": True if "ended early" in line else False if "still flying" in line else None}


def cast_spot(arc, me, hb, guards=(), touch=(), max_walk=160.0, step=4.0):
    """(stand x, facing, s after the throw to the frame on the box) from which the learned arc passes through the hurt
    box hb before it touches a guard, the stand spot out of the touch boxes, on the player's side of the box and
    within max_walk px of it; the nearest such spot, or None. The target is taken as standing still [guess: fine for a
    boss that stands to attack, as Ryukotsuki in form 3 (vx 0 in most reads), not for a flyer]."""
    if not arc or not hb:
        return None
    y = me["y"]
    d = 1 if (hb[0] + hb[2]) / 2.0 >= me["x"] else -1
    mx, my = min(JUMP_OVERLAP_PX, (hb[2] - hb[0]) / 4.0), min(JUMP_OVERLAP_PX, (hb[3] - hb[1]) / 4.0)
    hb = (hb[0] + mx, hb[1] + my, hb[2] - mx, hb[3] - my)   # (into the box, not its edge: the walk stops +-3 px off)
    best = None
    k = 0.0
    while k <= max_walk:
        for S in ((me["x"] + k, me["x"] - k) if k else (me["x"],)):
            if (S - (hb[0] + hb[2]) / 2.0) * d > 0:   # (past the box's middle: the far side is a walk through it)
                continue
            if any(hs.overlaps((S - BODY_W, y - BODY_H, S + BODY_W, y), b) for b in touch):
                continue
            for f in arc:
                box = abs_box(f[1:], S, y, d)
                if any(hs.overlaps(box, b) for b in guards):
                    break
                if hs.overlaps(box, hb):
                    best = (S, d, f[0])
                    break
            if best:
                return best
        k += step
    return None


def aimed_cast(act, sn, tag, slot, timeout=4.0, log=print):
    """Walk to cast_spot for this run's learned arc of the B slot's item and throw it there, facing the box: an arcing
    sub-weapon or soul reaches a box above the sword (user 2026-12-09: "He also has his sub attacks that can arc and
    hit enemies in the air too"). (None, why) when no arc is known or no spot reaches; else cast's (ok, info)."""
    p, rows_ = attacks(sn, act.player)
    r = next((x for x in rows_ if x["slot"] == slot), None) if p else None
    if not r or not r["item"]:
        return None, "slot %s empty" % slot
    arc = arc_of(act, arc_key(r, act.char_id()))
    if not arc:
        return None, "no arc learned yet for %s" % r["name"]
    fr = sn.frame(tries=1)
    me, t = act.me(fr), hs.pick_enemy(fr, tag, act.me(fr))
    if not me or not t:
        return None, "no live enemy %s" % tag
    if any(isinstance(t.get(k), float) and hs.fin(t[k]) and abs(t[k]) >= 15.0 for k in ("vx", "vy")):
        return None, "%s moves (cast_spot takes it as still)" % tag
    hb, _ = hs.aimed_box(t)
    spot = cast_spot(arc, me, hb, guard_boxes(t), touch_boxes(t))
    if not spot:
        return None, "no spot where the %s (%s) passes through the box %s" % (r["name"], arc_note(arc), hs.fmt_box(hb))
    S, d, ta = spot
    t0 = act.now()
    try:
        while act.now() - t0 < timeout:
            m = act.me()
            if not m:
                return None, "player gone"
            if abs(m["x"] - S) <= 3:
                break
            act.pad.hold(["R" if S > m["x"] else "L"])
            act.sleep(TICK)
        else:
            return None, "walk to the throw spot x=%.0f timed out at x=%.0f" % (S, act.me()["x"] if act.me() else -1)
    finally:
        act.pad.hold([])
    ok, info = cast(act, sn, slot=slot, at=tag, face=d)
    return ok, "aimed from x=%.0f (box %s, arc frame +%.2f s): %s" % (S, hs.fmt_box(hb), ta, info)


def cast(act, sn, name=None, slot=None, dirkey=None, charge=False, hold=1.5, at=None, watch_s=1.2, face=None,
         rearm=False):
    p, rows_ = attacks(sn, act.player)
    if not p:
        return False, "player %d not found" % act.player
    if slot is None:
        r = find_slot(rows_, name)
    else:
        r = next((x for x in rows_ if x["slot"] == slot), None)
        if not r or not r["item"]:
            return False, "slot %s is empty" % slot
    if r["slot"] in (13, 14):
        return False, "slot %s is %s: use `act use` for the consumable" % (r["slot"], r["what"])
    if not r["usable"]:
        return False, "%s (slot %s) not usable now: %s" % (r["name"], r["slot"], r["why"])
    fr = sn.frame(tries=1)
    me = act.me(fr)
    if not me:
        return False, "player %s not found" % act.player
    tgt = None
    d = me["face"]
    if at:
        tgt = hs.pick_enemy(fr, at, me)
        if not tgt:
            return False, "no live enemy %s" % at
        d = 1 if tgt["x"] >= me["x"] else -1
    if face in (-1, 1):
        d = face
    if rearm and face in (-1, 1):   # (a B press fired only right after a turn: turn away, then back to d)
        Hands(act).tap(["L" if d > 0 else "R"], 0.025, 0.12)
        Hands(act).tap(["R" if d > 0 else "L"], 0.025, 0.12)
    elif at or face in (-1, 1):
        Hands(act).face(d)
    hp0 = tgt["hp"] if tgt else None
    mp0, st0, g0 = p["mp"], p["state"], guardian_out(sn, p)
    s = r["slot"]
    steps = [(SLOTS[12][1], hold if charge else 0.6)] if s == 12 else cast_buttons(s, d, dirkey)
    if charge and s != 12:
        steps[-1] = (steps[-1][0], hold)
    seen = {"states": set(), "box": False, "guard": False, "mp": mp0, "hit": None, "arc": [], "on_hurt": [],
            "on_guard": [], "rows": [], "path": []}
    x0, y0, tc = me["x"], me["y"], act.now()   # (the throw spot and time: the arc is learned relative to them)

    def look(f):
        q = player(sn, act.player)
        m = act.me(f)
        now = act.now()
        if q:
            seen["states"].add(q["state"])
            seen["mp"] = min(seen["mp"], q["mp"]) if hs.fin(q["mp"]) else seen["mp"]
            if guardian_out(sn, q) and not g0:
                seen["guard"] = True
        own = hs.attack_boxes(m) if m else []
        e = next((x for x in f["entities"] if x["handle"] == tgt["handle"]), None) if tgt else None
        if own:
            seen["box"] = True
            if s != 12:   # (the thrown thing's own boxes, frame by frame: its arc from the throw spot)
                fdt = round(now - tc, 3)
                seen["arc"].append((fdt,) + rel_box(union(own), x0, y0, d))
                seen["path"].append((fdt, union(own)))
                if e is not None:
                    if any(hs.overlaps(a, b) for a in own for b in [r_["box"] for r_ in e.get("boxes", ())
                                                                    if r_.get("role") == "hurt" and r_.get("box")]):
                        seen["on_hurt"].append(fdt)
                    if any(hs.overlaps(a, b) for a in own for b in guard_boxes(e)):
                        seen["on_guard"].append(fdt)
        if TRACE_SWING and tgt and len(seen["rows"]) < 120:
            seen["rows"].append(dict(
                t=round(now - tc, 3), me=[round(m["x"], 1), round(m["y"], 1), m.get("state")] if m else None,
                own=[[round(v, 1) for v in a] for a in own],
                tgt=[round(e["x"], 1), round(e["y"], 1), e.get("face"), e.get("hp")] if e else None,
                recs=[[r_.get("role"), "%x" % r_.get("flags", 0), [round(v, 1) for v in r_["box"]]]
                      for r_ in (e.get("boxes", ()) if e else ()) if r_.get("box")]))
        if e and hs.fin(e["hp"]) and e["hp"] < hp0:
            seen["hit"] = e["hp"]
        return None
    for btns, sec in steps:   # (watched while held: a short summon state may begin and end inside the hold)
        act.pad.hold(btns)
        watch(act, sec, look)
    if s == 12:
        watch(act, 0.3, look)
        act.pad.hold([])
    else:
        act.pad.hold([])
    watch(act, watch_s, look)
    cost = r["cost"] or 0
    spent = mp0 - seen["mp"] if hs.fin(mp0, seen["mp"]) else float("nan")
    info = "%s slot %s (%s) cost %s: MP %.0f -> %.0f, states %s%s%s%s" % (
        r["name"], s, " ".join(b for st in steps for b in st[0]) or "-", r["cost"], mp0, seen["mp"],
        sorted(seen["states"]), ", attack box seen" if seen["box"] else "",
        ", guardian object made" if seen["guard"] else "",
        (", %s hp %.0f -> %.0f" % (tgt["tag"], hp0, seen["hit"])) if seen["hit"] is not None else
        (", %s not hit" % tgt["tag"] if tgt else ""))
    if s != 12 and seen["path"]:
        info += flight_note(seen["path"], d, act.grid, round(act.now() - tc, 3) - 0.1, (x0, y0))
    if s != 12 and seen["arc"]:
        # (where the throw went: its arc from the throw spot, and when it touched the target's hurt box and guards;
        # whether the Skeleton bone ever rose to Ryukotsuki's box 88-120 px up was unchecked [RYU_OWN batch 25])
        info += ", %s%s" % (arc_note(seen["arc"]), (", on hurt box %s, on guard %s" % (
            fmt_times(seen["on_hurt"]), fmt_times(seen["on_guard"]))) if tgt else "")
        arcs = act.__dict__.setdefault("arcs", {})
        k = arc_key(r, act.char_id())
        if len(seen["arc"]) >= len(arcs.get(k) or ()):   # (the longest seen: a throw that hit ends early)
            arcs[k] = seen["arc"]
    trace_swing(dict(at=round(act.now(), 2), what="cast", item=r["name"], slot=s, face=d, spot=[round(x0, 1), round(y0, 1)],
                     target=tgt["tag"] if tgt else None, hit=seen["hit"], arc=seen["arc"], on_hurt=seen["on_hurt"],
                     on_guard=seen["on_guard"], rows=seen["rows"]))
    if s == 12:   # (a host beast of cost 0 makes no guardian object: the summon state is the proof)
        ok = seen["guard"] or (cost and hs.fin(spent) and spent >= 0.5) or bool(
            seen["states"] & set(SUMMON_STATES) - {st0})
    elif cost:
        ok = hs.fin(spent) and spent >= cost - 0.5
    else:
        ok = seen["box"] or bool(seen["states"] & set(ATTACK_STATES))
    return bool(ok), info


def hold_attack(act, sn, btn="X", sec=1.5, after=0.6):
    """Hold a plain attack button for sec seconds. PASS when an attack state (23-25) or an attack box is seen."""
    if not player(sn, act.player):
        return False, "player %d not found" % act.player
    states, box = [], [False]

    def look(f):
        q = player(sn, act.player)
        m = act.me(f)
        if q and (not states or states[-1] != q["state"]):
            states.append(q["state"])
        if m and hs.attack_boxes(m):
            box[0] = True
        return None
    try:
        act.pad.hold([btn])
        watch(act, sec, look)
    finally:
        act.pad.hold([])
    watch(act, after, look)
    info = "%s held %.2f s: states %s%s" % (btn, sec, " ".join(str(x) for x in states),
                                           ", attack box seen" if box[0] else "")
    return bool(box[0] or set(states) & set(ATTACK_STATES)), info


# ------------------------------------------------------------------------------------------------ dual crush
def dualcrush(act, sn, grid, args, partner=None, timeout=20.0):
    st = dualcrush_status(sn, act.player, partner)
    pt = st["partner"]
    if not pt:
        return False, "; ".join(st["reasons"]) or "no partner"
    blocking = [r for r in st["reasons"] if not r.startswith(("no partner within", "not near long"))]
    if blocking:
        return False, "Dual Crush not possible: " + "; ".join(blocking)
    me = player(sn, act.player)
    if abs(pt["x"] - me["x"]) > DC_DX - 6 or abs(pt["pos_y"] - me["pos_y"]) > DC_DY:
        ok, why = go_near(act, sn, grid, args, pt["x"], pt["y"], DC_DX - 8, "partner P%d" % pt["slot"],
                          max(5.0, timeout - 5))
        if not ok:
            return False, "could not reach P%d: %s" % (pt["slot"], why)
    act.sleep(0.15)
    st = dualcrush_status(sn, act.player, partner)
    if not st["ok"]:
        return False, "next to P%d, but: %s" % (pt["slot"], "; ".join(st["reasons"]))
    q0 = player(sn, act.player)
    mp0 = q0["mp"]
    seen = []
    for attempt in range(2):
        Hands(act).tap(["RT"], 0.12)

        def look(f):
            q = player(sn, act.player)
            if q and (not seen or seen[-1] != q["state"]):
                seen.append(q["state"])
            return q and q["state"] == DC_STATES[-1]
        if watch(act, 3.0, look) or any(s in DC_STATES for s in seen):
            break
        act.sleep(1.0)
    q = player(sn, act.player)
    info = "%s P%d, crush id %s cost %s: states %s, MP %.0f -> %.0f" % (
        "with" if st["starter"] else "answering", pt["slot"], st["id"], st["cost"], seen, mp0, q["mp"] if q else
        float("nan"))
    ok = all(s in seen for s in DC_STATES)
    return ok, info if ok else "states 34-36 not all seen: " + info


def dualcrush_answer(act, sn, timeout=30.0, partner=None):
    """The guest instance's side of a two-PC Dual Crush: wait until the partner has started the crush on us (their state
    34 with their partner word = our handle), then press the prompt button, once more after 0.7 s if our own state did not
    go to 34-36. Uses this game's local player (+0x930 = 1), whatever its slot. PASS when states 34-36 were all seen."""
    end = act.now() + timeout
    me, seen, tapped = None, [], 0
    while act.now() < end:
        loc = [p for p in players(sn) if p["local"] == 1]
        me = loc[0] if loc else None
        if me:
            act.player = me["slot"]
            q = player(sn, me["slot"])
            if q and (not seen or seen[-1] != q["state"]):
                seen.append(q["state"])
            if all(x in seen for x in DC_STATES):
                break
            st = dualcrush_status(sn, me["slot"], partner)
            if not st["starter"] and tapped < 2:      # (the partner's prompt is up: answer)
                Hands(act).tap(["RT"], 0.12)
                tapped += 1
                t1 = act.now()
                while act.now() - t1 < 0.7:      # (look at our own state meanwhile: the crush's states are short)
                    q = player(sn, me["slot"])
                    if q and (not seen or seen[-1] != q["state"]):
                        seen.append(q["state"])
                    act.sleep(0.03)
                continue
        act.sleep(0.05)
    if not me:
        return False, "no local player found in %.0f s" % timeout
    ok = all(x in seen for x in DC_STATES)
    info = "answered with %d tap(s), P%d states %s" % (tapped, me["slot"], seen)
    return ok, info if ok else ("no partner prompt in %.0f s: " % timeout if not tapped else "states 34-36 not all seen: ") + info


# ------------------------------------------------------------------------------------------------ prediction
class Track:
    """Samples of one target (t, x, y) and the motion model fitted to them."""

    def __init__(self, grid=None, keep=6.0):
        self.grid, self.keep = grid, keep
        self.s = deque()
        self.box = None   # (hurt box relative to x/y)
        self.bh = deque()   # (t, box top, box bottom relative to y): the box's own bob, see bob()
        self._bob = (None, None)
        self.vmem = (float("nan"), float("nan"))
        self.guards = deque()   # (t, [guard boxes relative to x/y]): where a swing is blocked (plan's clear pass)
        self.touch = deque()    # (t, [touch boxes relative to x/y]): where a player's body takes contact damage

    def add(self, t, x, y, box=None, vx=float("nan"), vy=float("nan"), guards=None, touch=None):
        if not hs.fin(float(x), float(y)):
            return
        if self.s and t <= self.s[-1][0]:
            return
        if self.s and t - self.s[-1][0] < 0.1 and abs(float(x) - self.s[-1][1]) > 64:
            self.s.clear()   # (a jump of 64+ px in one read is a teleport, not motion: the Medusa Head's respawn puts
            self.bh.clear()  #  it at its box's other edge (DLL_FCmeduhead.md state 3); the old path fits nothing)
            self.guards.clear()
            self.touch.clear()
        self.s.append((t, float(x), float(y)))
        while self.s and t - self.s[0][0] > self.keep:
            self.s.popleft()
        if box:
            self.box = (box[0] - x, box[1] - y, box[2] - x, box[3] - y)
            self.bh.append((t, self.box[1], self.box[3]))
            while self.bh and t - self.bh[0][0] > self.keep:
                self.bh.popleft()
        for q, bs in ((self.guards, guards), (self.touch, touch)):
            if bs is not None:
                q.append((t, [(b[0] - x, b[1] - y, b[2] - x, b[3] - y) for b in bs]))
            while q and t - q[0][0] > SIDE_KEEP_S:
                q.popleft()
        self.vmem = (vx, vy)

    def side_boxes(self, which, x, y):
        """The guard ("guards") or touch ("touch") boxes of the last SIDE_KEEP_S s of samples, put at (x, y): their
        records come and go by animation frame, so one read alone can miss the one in the way."""
        q = self.guards if which == "guards" else self.touch
        out = []
        for _t, bs in q:
            for b in bs:
                a = (x + b[0], y + b[1], x + b[2], y + b[3])
                if a not in out:
                    out.append(a)
        return out

    def bob(self):
        """The period (s) of the hurt box's own up-and-down motion against a body y that stays put, or None. The
        Medusa Head weaves its drawn part 0 by (0, 48 sin(2 pi phase / P)), P 2.0 s (1.5 Hard), and its body never
        moves up or down (docs/research/ai_copies/DLL_FCmeduhead.md "Weave"); a flying DLL_FCbat bobs its part by
        16 sin(...), P 1.0 s (DLL_FCbat.md state 2). Track.model's periodic fit reads the body y only, so a plan
        against the last box alone could be up to 96 px off [inferred: the hurt box is the part's frame box]."""
        if not self.bh or self._bob[0] == (len(self.bh), self.bh[-1][0]):
            return self._bob[1]
        tops = [p[1] for p in self.bh]
        P = None
        if len(tops) >= 8 and max(tops) - min(tops) >= 6.0:
            rev, last_d, prev = [], 0, None
            for p in self.bh:
                if prev is not None:
                    dv = p[1] - prev[1]
                    d = 1 if dv > 0.6 else -1 if dv < -0.6 else 0
                    if d and last_d and d != last_d:
                        rev.append(prev[0])
                    if d:
                        last_d = d
                prev = p
            if len(rev) >= 3:
                half = [rev[i + 1] - rev[i] for i in range(len(rev) - 1)][-4:]
                P = 2 * sum(half) / len(half)
                P = P if P > 0.1 else None
        self._bob = ((len(self.bh), self.bh[-1][0]), P)
        return P

    def _box_rel(self, t):
        """(top, bottom) relative to y at time t from the box history (linear between samples), or None."""
        h = self.bh
        if not h or t < h[0][0] or t > h[-1][0]:
            return None
        lo, hi = 0, len(h) - 1
        while hi - lo > 1:
            mid = (lo + hi) // 2
            if h[mid][0] <= t:
                lo = mid
            else:
                hi = mid
        a, b = h[lo], h[hi]
        f = 0.0 if b[0] - a[0] < 1e-9 else (t - a[0]) / (b[0] - a[0])
        return a[1] + (b[1] - a[1]) * f, a[2] + (b[2] - a[2]) * f

    # -- fits
    @staticmethod
    def _line(pts):
        n = len(pts)
        if n < 2:
            return (pts[0][1] if pts else 0.0), 0.0
        mt = sum(p[0] for p in pts) / n
        mv = sum(p[1] for p in pts) / n
        den = sum((p[0] - mt) ** 2 for p in pts)
        b = sum((p[0] - mt) * (p[1] - mv) for p in pts) / den if den > 1e-9 else 0.0
        return mv - b * mt, b

    @staticmethod
    def _quad(pts):
        """y = a + b t + c t^2 least squares (normal equations, 3x3)."""
        S = [sum(p[0] ** k for p in pts) for k in range(5)]
        T = [sum(p[1] * p[0] ** k for p in pts) for k in range(3)]
        M = [[S[0], S[1], S[2], T[0]], [S[1], S[2], S[3], T[1]], [S[2], S[3], S[4], T[2]]]
        for i in range(3):
            piv = max(range(i, 3), key=lambda r: abs(M[r][i]))
            if abs(M[piv][i]) < 1e-12:
                return None
            M[i], M[piv] = M[piv], M[i]
            for r in range(3):
                if r != i:
                    f = M[r][i] / M[i][i]
                    M[r] = [M[r][k] - f * M[i][k] for k in range(4)]
        return tuple(M[i][3] / M[i][i] for i in range(3))

    def recent(self, span=0.3):
        if not self.s:
            return []
        t1 = self.s[-1][0]
        return [p for p in self.s if t1 - p[0] <= span + 1e-9]

    def reversals(self, axis, eps=0.6):
        """Times where the motion along axis (1 x, 2 y) turned around, from the full history."""
        out, last_d, prev = [], 0, None
        for p in self.s:
            if prev is not None:
                dv = p[axis] - prev[axis]
                d = 1 if dv > eps else -1 if dv < -eps else 0
                if d and last_d and d != last_d:
                    out.append((prev[0], prev[axis]))
                if d:
                    last_d = d
            prev = p
        return out

    def model(self):
        """{kind, ...}: 'still', 'line', 'ballistic', 'periodic' (y), with 'patrol' bounds for x when seen."""
        r = self.recent(0.3)
        if len(r) < 3:
            return dict(kind="still" if self.s else "none")
        t0 = r[-1][0]
        rel = [(p[0] - t0, p[1], p[2]) for p in r]
        ax, bx = self._line([(p[0], p[1]) for p in rel])
        ay, by = self._line([(p[0], p[2]) for p in rel])
        m = dict(kind="line", t0=t0, x=ax, vx=bx, y=ay, vy=by, g=0.0)
        ry = self.reversals(2)
        q = self._quad([(p[0], p[2]) for p in rel]) if len(rel) >= 5 and len(ry) < 3 else None
        if q:
            g = 2 * q[2]
            res_l = sum((p[2] - (ay + by * p[0])) ** 2 for p in rel)
            res_q = sum((p[2] - (q[0] + q[1] * p[0] + q[2] * p[0] ** 2)) ** 2 for p in rel)
            if g > 150 and res_q < 0.5 * res_l and res_l > 0.5:
                m.update(kind="ballistic", y=q[0], vy=q[1], g=g)
        if len(ry) >= 3:
            half = [ry[i + 1][0] - ry[i][0] for i in range(len(ry) - 1)]
            m.update(kind="periodic", period=2 * sum(half[-4:]) / len(half[-4:]))
        rx = self.reversals(1)
        if len(rx) >= 2:
            xs = [p[1] for p in self.s]
            m["patrol"] = (min(xs), max(xs))
        if abs(m["vx"]) < 2.0 and abs(m["vy"]) < 2.0 and m["kind"] == "line":
            m["kind"] = "still"
        return m

    def _hist_y(self, t):
        """y at time t from the history (linear between samples), or None."""
        s = self.s
        if not s or t < s[0][0] or t > s[-1][0]:
            return None
        lo, hi = 0, len(s) - 1
        while hi - lo > 1:
            mid = (lo + hi) // 2
            if s[mid][0] <= t:
                lo = mid
            else:
                hi = mid
        a, b = s[lo], s[hi]
        if b[0] - a[0] < 1e-9:
            return a[2]
        return a[2] + (b[2] - a[2]) * (t - a[0]) / (b[0] - a[0])

    def predict(self, dt, m=None):
        """(x, y) dt seconds after the last sample."""
        m = m or self.model()
        if m["kind"] == "none":
            return None
        if m["kind"] == "still" and "x" not in m:
            return self.s[-1][1], self.s[-1][2]
        x, vx = m["x"], m["vx"]
        y = m["y"] + m["vy"] * dt + 0.5 * m.get("g", 0.0) * dt * dt
        if m["kind"] == "periodic":
            P, t = m["period"], m["t0"] + dt
            while t > m["t0"] and P > 0.05:
                t -= P
            hy = self._hist_y(t) if P > 0.05 else None
            y = hy if hy is not None else m["y"]
        # x: walk forward in steps, turning at patrol bounds, walls and ledges
        step, t, lo_hi = 1 / 30.0, 0.0, m.get("patrol")
        grounded = (m["kind"] in ("line", "still") and abs(m["vy"]) < 20 and self.grid is not None
                    and bool(self.grid.code(int(x // 16), int((m["y"] + 1) // 16)) & 0x01))
        while t < dt - 1e-9:
            h = min(step, dt - t)
            nx = x + vx * h
            turn = False
            if lo_hi and (nx < lo_hi[0] - 1 or nx > lo_hi[1] + 1):
                turn = True
            elif self.grid and vx:
                d = 1 if vx > 0 else -1
                edge = nx + d * (self.box[2] if d > 0 else -self.box[0]) if self.box else nx + d * 8
                body = y - 8
                if hs.is_wall(self.grid.code(int(edge // 16), int(body // 16))):
                    turn = True
                elif grounded and not (self.grid.code(int(edge // 16), int((y + 1) // 16)) & 0x01):
                    turn = True   # (a walker turns at a ledge [guess])
            if turn:
                vx = -vx
                nx = x + vx * h
            x, t = nx, t + h
        if m["kind"] == "ballistic" and self.grid:
            fy = self.floor_below(x, m["y"])
            if fy is not None and y > fy:
                y = fy
        return x, y

    def floor_below(self, x, y):
        if not self.grid:
            return None
        cx = int(x // 16)
        for cy in range(max(0, int(y // 16)), self.grid.h):
            if self.grid.code(cx, cy) & 0x01:
                return cy * 16.0
        return None

    def box_at(self, x, y, dt=None):
        """The hurt box at (x, y); dt s after the last sample, a bobbing box (bob()) is put where it was whole periods
        earlier."""
        b = self.box or (-8.0, -32.0, 8.0, 0.0)
        P = self.bob() if dt is not None and self.box else None
        if P:
            t = self.bh[-1][0] + dt
            while t > self.bh[-1][0]:
                t -= P
            r = self._box_rel(t)
            if r:
                b = (b[0], r[0], b[2], r[1])
        return (x + b[0], y + b[1], x + b[2], y + b[3])


LEARN = True   # (False in the selftest: no reads or writes of the learned files)


def load_act():
    if not LEARN:
        return {}
    try:
        return json.load(open(ACT_FILE))
    except (OSError, ValueError):
        return {}


def startup_of(move, char):
    v = load_act().get("startup", {}).get("%s/char%d" % (move, char))
    return (v, "[live learned]") if v else (0.12, "[guess] 0.12 s until the swing box shows (learned on a hit)")


def learn_startup(move, char, sec):
    if not LEARN:
        return

    def join(d):
        st = d.setdefault("startup", {})
        k = "%s/char%d" % (move, char)
        st[k] = round(sec if k not in st else 0.5 * (st[k] + sec), 3)
    try:
        os.makedirs(hs.NOTES, exist_ok=True)
        hs.hs_slots.merge_json(ACT_FILE, join)
    except OSError:
        pass


def reach_of(move, char):
    learned = hs.learned_reach("%s/char%d" % (move, char)) if LEARN else None   # (front capped)
    return learned if learned else hs.MOVES[move][1]


def reach_run(act, move, char):
    """reach_of with its front and up cut to what a missing swing really reached this run (act.short_front,
    act.short_up: Actor.strike_once and intercept set them). The learned file only widens: a box once seen higher
    kept the up reach at 84 px while Soma's swing showed 58, so ground plans "reached" Dracula's head 69-79 px up and
    missed (BA7 2026-12-07 23:44, T-sense-up-reach-trim)."""
    r = reach_of(move, char)
    k = "%s/char%d" % (move, char)
    sf, su = getattr(act, "short_front", None) or {}, getattr(act, "short_up", None) or {}
    return (min(r[0], sf.get(k, r[0])), r[1], min(r[2], su.get(k, r[2])), r[3])


def note_up(act, rkey, planned, seen, hit, log=None):
    """After a watched swing (not a dive): a miss whose own box reached under the planned up reach (by over 2 px, and
    at least hs.UP_TRIM_MIN: lower is a partial box) sets act.short_up[rkey] to it; a miss whose box reached over the
    short one by over 2 px raises it again; a hit whose box reached over the short one clears it (the short weapon is
    gone)."""
    if not seen:
        return
    shorts = act.__dict__.setdefault("short_up", {})
    real = seen[2]
    if not hit and hs.UP_TRIM_MIN <= real < planned - 2:
        shorts[rkey] = real
        if log:
            log("  swing reached %.0f px up, planned %.0f: planning with %.0f" % (real, planned, real))
    elif not hit and rkey in shorts and real > shorts[rkey] + 2:
        if log:
            log("  swing reached %.0f px up, over the cut %.0f: planning with %.0f" % (real, shorts[rkey], real))
        shorts[rkey] = real   # (reach_run still caps it at the learned up)
    elif hit and real > shorts.get(rkey, real) + 2:
        shorts.pop(rkey, None)


def attack_box(x, y, d, reach, lift=0.0):
    front, back, up, down = reach
    xa, xb = x + d * back, x + d * front
    return (min(xa, xb), y - lift - up, max(xa, xb), y - lift - down)


def jump_options(me, hb, guards, touch, d, S0, reach, startup, mdl, frames=None, dt=1 / 30.0):
    """Jump swings that reach the box hb and touch no guard on the way: [(S, drift, press delay, s to the hit, lift)],
    best first (the take-off spots of JUMP_S_STEPS, standing jumps before drifting ones), one per spot and drift.
    A take-off spot whose body column stands in a touch box is skipped, and so is a jump whose body passes through one
    before the hit. frames (frames_of): each live frame of the swing at its own time and lift (a hit frame touching a
    guard, or a guard touched in an earlier frame, rejects the jump); without them the learned union reach at the
    first box frame (startup after the press), as before."""
    g, v0 = mdl.gravity, mdl.v0
    air = 2 * v0 / g
    y = me["y"]
    mj = min(JUMP_OVERLAP_PX, (hb[3] - hb[1]) / 4.0)
    hbj = (hb[0], hb[1] + mj, hb[2], hb[3] - mj)   # (a jump swing must reach mj px into the box)
    seq = [(f[0], f[1:]) for f in frames] if frames else [(startup, None)]
    out = []
    side = bool(guards or touch)   # (nothing in the way: the first spot standing, as before, and cheap for flyers)
    for drift in ((False, True) if AIR_DRIFT and side else (False,)):
        vx = d * mdl.walk if drift else 0.0
        for k in (JUMP_S_STEPS if side else (0,)):
            S = S0 - d * 8.0 * k
            if any(hs.overlaps((S - BODY_W, y - BODY_H, S + BODY_W, y), b) for b in touch):
                continue   # (the take-off spot is inside its body: hurt before the jump [batch 25: 27 px beside him])
            pd = AIR_PRESS
            while pd <= air:
                hit = None
                for fdt, rb in seq:
                    ta = pd + fdt
                    if ta > air:
                        break
                    lift = v0 * ta - 0.5 * g * ta * ta
                    x = S + vx * ta
                    if touch and any(hs.overlaps((x - BODY_W, y - lift - BODY_H, x + BODY_W, y - lift), b) for b in touch):
                        break
                    box = abs_box(rb, x, y - lift, d) if rb else attack_box(x, y, d, reach, lift)
                    if any(hs.overlaps(box, b) for b in guards):
                        break
                    if hs.overlaps(box, hbj):
                        hit = (ta, lift)
                        break
                if hit:
                    out.append((S, drift, pd, hit[0], round(hit[1], 1)))
                    break
                pd += dt
    return out


def plan(me, tr, mdl, reach, startup, kinds=("ground", "jump", "dive"), horizon=3.0, walls=None, dt=1 / 30.0,
         frames=None):
    """The earliest plan to hit the tracked target: {kind, T, S, d, wait, ...} or None.
    ground: walk to S, face d, press at T - startup. jump: walk to S, jump at T - startup - tj, press at tj into the
    rise. dive: walk to S, jump, air jump at the apex, Down+A, the kick (vx +-260, vy +450) meets the target at T.
    Jump plans first need a clear swing (jump_options: no guard touched, no take-off in a touch box, frames = the
    swing's live frames when known); only when no clear plan exists in the horizon the old plan (the first spot, the
    union reach, guards ignored) is returned, marked clear=False."""
    m = tr.model()
    if m["kind"] == "none":
        return None
    if "jump" in kinds:
        p = _plan(me, tr, m, mdl, reach, startup, kinds, horizon, walls, dt, frames, True)
        if p or not (frames or any(bs for _t, bs in tr.guards) or any(bs for _t, bs in tr.touch)):
            return p
    return _plan(me, tr, m, mdl, reach, startup, kinds, horizon, walls, dt, frames, False)


def _plan(me, tr, m, mdl, reach, startup, kinds, horizon, walls, dt, frames, clear):
    walk = mdl.walk
    g, v0 = mdl.gravity, mdl.v0
    v1 = getattr(mdl, "v1", v0)
    cache = {}
    t = startup
    while t <= horizon:
        p = tr.predict(t, m)
        if not p:
            return None
        hb = tr.box_at(p[0], p[1], t)
        d = 1 if (hb[0] + hb[2]) / 2 >= me["x"] else -1
        edge = hb[0] if d > 0 else hb[2]
        front = reach[0]
        S = edge - d * max(4.0, front * 0.66)
        if walls and walls(me["x"], S, me["y"]):
            S = None
        if S is not None:
            mj = min(JUMP_OVERLAP_PX, (hb[3] - hb[1]) / 4.0)
            hbj = (hb[0], hb[1] + mj, hb[2], hb[3] - mj)   # (a jump swing must reach mj px into the box)
            w = abs(S - me["x"]) / walk if abs(S - me["x"]) > 3 else 0.0
            if "ground" in kinds and w + startup <= t + 1e-6 and hs.overlaps(attack_box(S, me["y"], d, reach), hb):
                return dict(kind="ground", T=t, S=S, d=d, press=t - startup, walk=w, at=p)
        if clear and "jump" in kinds:
            # (the target's box, guards and touch boxes where the prediction puts it; the options move with its x, so
            # a walker or a still target keeps one key and they are worked out once a plan call)
            key = (d, tuple(round(v - o) for v, o in zip(hb, (p[0], p[1], p[0], p[1]))), round(p[1]))
            if key not in cache:
                cache[key] = [(o[0] - p[0],) + o[1:] for o in jump_options(
                    me, hb, tr.side_boxes("guards", p[0], p[1]), tr.side_boxes("touch", p[0], p[1]), d,
                    edge - d * max(4.0, reach[0] * 0.66), reach, startup, mdl, frames, dt)]
            for rS, drift, pd, ta, lift in cache[key]:
                S2 = p[0] + rS
                if walls and walls(me["x"], S2, me["y"]):
                    continue
                w = abs(S2 - me["x"]) / walk if abs(S2 - me["x"]) > 3 else 0.0
                if w + ta <= t + 1e-6:
                    return dict(kind="jump", T=t, S=S2, d=d, jump=t - ta, press=t - ta + pd, walk=w, at=p,
                                lift=lift, drift=drift, clear=True)
        elif S is not None:
            if "jump" in kinds:
                # the box shows tau s after the jump (tau >= startup: the press comes tau - startup into the jump);
                # the lift then is v0 tau - g tau^2 / 2 (one jump, no air jump)
                tau = startup + AIR_PRESS
                while tau <= 2 * v0 / g:
                    lift = v0 * tau - 0.5 * g * tau * tau
                    if w + tau <= t + 1e-6 and hs.overlaps(attack_box(S, me["y"], d, reach, lift), hbj):
                        return dict(kind="jump", T=t, S=S, d=d, jump=t - tau, press=t - startup, walk=w, at=p,
                                    lift=round(lift, 1), clear=False)
                    tau += dt
        if "dive" in kinds and getattr(mdl, "dive", None):
            ta, tb = v0 / g, v1 / g
            ya = me["y"] - mdl.rise - getattr(mdl, "rise2", 0.0)
            yt = (hb[1] + hb[3]) / 2
            s = (yt - ya) / 450.0
            if s > 0.05:
                for dd in (d,):
                    xa = (hb[0] + hb[2]) / 2 - dd * 260.0 * s
                    w = abs(xa - me["x"]) / walk if abs(xa - me["x"]) > 3 else 0.0
                    if not (walls and walls(me["x"], xa, me["y"])) and abs(w + ta + tb + s - t) < dt:
                        return dict(kind="dive", T=t, S=xa, d=dd, jump=w, press=w + ta + tb, walk=w, at=p,
                                    kick_s=round(s, 3))
        t += dt
    return None


def wall_between(grid, max_step=3):
    if not grid:
        return None

    def f(x0, x1, y):
        d = 1 if x1 > x0 else -1
        x = x0
        while (x1 - x) * d > 8:
            x += d * 8
            h = 0
            cx = int(x // 16)
            for r in range(int((y - 1) // 16), max(-1, int((y - 1) // 16) - 8), -1):
                if hs.is_wall(grid.code(cx, r)):
                    h += 1
                else:
                    break
            if h > max_step:
                return True
        return False
    return f


def intercept(act, sn, sel, move="x", kinds=("ground", "jump", "dive"), timeout=20.0, log=print, mdl=None,
              max_travels=3):
    """max_travels: nav trips toward the target (each within the time left); 0 = strike from around here only
    (autoplay's air strikes: its own nav dodges, this one does not)."""
    import hs_nav
    char = act.char_id()
    mdl = mdl or hs_nav.Model(char)
    rkey = "%s/char%d" % (move, char)
    shorts = act.__dict__.setdefault("short_front", {})   # (shared with Actor.strike_once: this run's real front)

    def reach_now():
        """The learned reach, its front cut to what a missing swing really reached this run (Actor.short_front). The
        learned file only widens, so a longer box once seen (another weapon, a shot) kept the stand spot 53 px off
        the near edge for a swing that reaches 60 [game: act_gamecheck 2026-12-07 22:01 AC8d, 'reach planned
        80/-30/84/-15, seen 60/-29/72/-5', then misses on a 92 px/s Medusa Head]."""
        return reach_run(act, move, char)   # (its up cut too: short_up)
    reach = reach_now()
    startup, stag = startup_of(move, char)
    steps = hs.MOVES[move][0]
    fr = sn.frame()
    me = act.me(fr)
    t = hs.pick_enemy(fr, sel, me)
    if not t or not me:
        return False, "no live enemy %s" % sel if me else "player %d not found" % act.player
    handle, tname = t["handle"], "%s(%s)" % (t["tag"], t["name"])
    tr = Track(act.grid)
    walls = wall_between(act.grid, act.max_step)
    t0 = act.now()
    h = Hands(act)
    last_plan, swung, travels, under_since, hist = None, None, 0, None, deque(maxlen=40)
    gone_by, hurt_logged = None, False
    notes = deque(maxlen=4)   # (the last swings' frame summary: the final "no hit" line carries them to the report)

    def travel(e, me0, vx):
        """nav goto a stand spot within 120 px of the target's x, on a floor at or below it (a flyer: under it)."""
        if not act.grid:
            return False, "no grid"
        nv = hs_nav.Nav(act, hs_nav.NavMap(act.grid, mdl), react=False, log=log)
        ex, ey = e["x"], e["y"]
        # Goals in turn, each straight under first (within 32 px), then within 120: a floor 8-160 px under it (a ground
        # target on a platform above too), then any floor under it. A roosting bat (armc02) wakes only for a player
        # 0-160 px below it, 32 px behind to 200 ahead by its facing (WATER_ARMC02_LEDGES.md 2 [code]); live
        # 2026-12-06 AC9a: 120 px off and 720 px under, it never woke.
        # A still flyer high up (a roosting bat) is woken from ahead of it first, AHEAD px along its facing: woken from
        # straight under, it passed the player within a second, before the track had its path, and then flew off
        # faster than the walk (it never turns back) [game: act_gamecheck 2026-12-06 21:26 AC8c, AC9a].
        roost = e["name"] in ROOSTS and e["y"] < me0["y"] - 96 and abs(vx) < 15 and e.get("face") in (-1, 1)
        log("  travel toward %s at x=%.0f y=%.0f%s" % (tname, ex, ey, (" (to wake it from %.0f px ahead)" % AHEAD)
                                                     if roost else ""))
        ok, why = False, "no route"
        goals = ((160, 32), (160, 120), (None, 32), (None, 120))
        if roost:
            goals = (("ahead", 24),) + goals
        for band, dx in goals:
            if ok or "no route" not in why:
                break
            gx = ex + e["face"] * AHEAD if band == "ahead" else ex
            bb = 160 if band == "ahead" else band
            ok, why = nv.goto(lambda n, b=bb, d=dx, x=gx: abs(n["x"] - x) <= d and n["y"] - ey >= -8 and
                              (b is None or n["y"] - ey <= b) and not n["low"],
                              ("ahead of %s" if band == "ahead" else "near %s" if band else "under %s") % tname,
                              (gx, ey), timeout=min(25.0, max(2.0, timeout - (act.now() - t0))))
        if ok and roost:
            h.face(-e["face"])   # (toward it: the swing is ready when it comes)
        return ok, why

    def tgt(f):
        return next((e for e in f["entities"] if e["handle"] == handle and hs.fin(e["hp"]) and e["hp"] > 0), None)

    def sample(f):
        e = tgt(f)
        if e:
            hb, _ = hs.aimed_box(e)   # (with several hurt records: the one hits land on / over the body, hs.strike_box)
            tr.add(act.now(), e["x"], e["y"], hb, e.get("vx", float("nan")), e.get("vy", float("nan")),
                   guards=guard_boxes(e), touch=touch_boxes(e))
        return e
    # 0.35 s of samples first (the fit needs them)
    while act.now() - t0 < 0.35:
        if not sample(sn.frame(tries=1)):
            return False, "%s gone" % tname
        act.sleep(TICK)
    try:
        while act.now() - t0 < timeout:
            f = sn.frame(tries=1)
            e, me = sample(f), act.me(f)
            if not e:
                raw = next((x for x in f["entities"] if x["handle"] == handle), None)
                if swung is not None and raw and hs.fin(raw["hp"]) and raw["hp"] <= 0:
                    return True, "%s; hp %.0f -> %.0f (killed: read after the swing)" % (swung[1], swung[0],
                                                                                         raw["hp"])
                if gone_by and raw is None:   # (it flew past and then left the entity list: not a target lost before any move
                    #            [game: act_gamecheck 2026-12-06 23:43 AC9a, read "gone before the move"])
                    return False, "%s, then left the entity list%s" % (gone_by, (" (after: %s)" % swung[1])
                                                                       if swung else "")
                return False, "%s gone before the move%s" % (tname, "" if raw is None else " (HP %s)" % raw["hp"])
            if not me:
                return False, "player %d gone" % act.player
            hist.append((act.now(), e["x"], e["y"]))
            old = next((h_ for h_ in hist if act.now() - h_[0] <= 0.3), None)
            vx = (e["x"] - old[1]) / (act.now() - old[0]) if old and act.now() - old[0] > 0.1 else 0.0
            # (flying at the player: let it come, never travel toward it [game: a woken armc02 flies toward the
            # player's side at 60-120 px/s, WATER_ARMC02_LEDGES.md 2 [code]; live 2026-12-06 21:04 AC8c/AC9a three
            # travels chased it back and forth through the nirus pen and no swing came])
            coming = abs(vx) > 15 and vx * (me["x"] - e["x"]) > 0 and abs(e["x"] - me["x"]) < 600
            # (high up but already under it: wait 3 s here for a plan, a roosting flyer comes down when woken; then
            # travel as before, e.g. to a ground target on a platform above)
            high, under = abs(e["y"] - me["y"]) > 96, abs(e["x"] - me["x"]) <= AHEAD + 24
            if not (high and under):
                under_since = None
            elif under_since is None:
                under_since = act.now()
            far = abs(e["x"] - me["x"]) > 200 or (high and (not under or act.now() - under_since > 3.0))
            left = timeout - (act.now() - t0)
            # (flying away faster than the walk: a woken bat never turns back; chasing it only loses the next one)
            leaving = e["name"] in ROOSTS and abs(vx) > 0.8 * mdl.walk and vx * (e["x"] - me["x"]) > 0 and not high
            if leaving and not gone_by:
                gone_by = "%s flew past at %.0f px/s (faster than the walk), x=%.0f" % (tname, vx, e["x"])
                log("  " + gone_by + ": not chased")
            # (once it flew past, never again: its sine bob dips the speed under the line, and a travel after it
            # walked into the nirus pen [game: act_gamecheck 2026-12-06 22:39 AC9a])
            if far and not coming and not leaving and not gone_by and travel is not None and travels < max_travels and left > 3.0 and (act.now() - t0 > 1.0 or
                                                                 abs(e["x"] - me["x"]) > 400):
                travels += 1   # (out of reach from here: nav to a floor spot near it first [game: act_gamecheck
                #                 AC8b/AC9, bat/medusa/nirus 1000+ px off: "no plan found" for 30 s])
                ok_t, why_t = travel(e, me, vx)
                log("  travel toward %s: %s" % (tname, why_t))
                under_since = None
                tr = Track(act.grid)
                t1 = act.now()
                while act.now() - t1 < 0.35:
                    if not sample(sn.frame(tries=1)):
                        break
                    act.sleep(TICK)
                continue
            pl = plan(me, tr, mdl, reach, startup, kinds, frames=frames_of(act, rkey))
            if not pl:
                act.pad.hold([])
                act.sleep(TICK)
                continue
            last_plan = pl
            dx = pl["S"] - me["x"]
            first = pl["jump"] if pl["kind"] in ("jump", "dive") else pl["press"]
            if abs(dx) > 3 and pl["walk"] > 0:
                act.pad.hold(["R" if dx > 0 else "L"])
                act.sleep(TICK)
                continue
            if first > TICK * 1.5:
                act.pad.hold([])
                act.sleep(TICK)
                continue
            # (in a hurt state the game takes no swing: a press there shows no attack box and only burns the plan.
            # A flyer that crosses the player hits it on the way through [game: act_gamecheck 2026-12-07 22:01 AC8d,
            # 3 of 4 swings "seen -", each right after the Medusa Head passed through the player, HP 303 -> 231];
            # wait the state out and plan anew)
            if me.get("state") in HURT_STATES:
                if not hurt_logged:
                    log("  hurt state %d at x=%.0f: the swing waits until it ends" % (me["state"], me["x"]))
                    hurt_logged = True
                act.pad.hold([])
                act.sleep(TICK)
                continue
            hurt_logged = False
            # execute
            hp0 = e["hp"]
            h.face(pl["d"])
            dirk = "R" if pl["d"] > 0 else "L"
            drift = [dirk] if pl.get("drift") else []   # (held through the jump to the hit frame: the body drifts in)
            release_at = None
            if pl["kind"] == "jump":
                tj = act.now()
                act.pad.hold(["A"] + drift)   # (A stays held through the swing: a released A can cut the rise)
                act.sleep(max(2 * TICK, pl["press"] - pl["jump"]))
                tps = act.now()   # (the press starts: swing frames are timed from here, as jump_options uses them)
                for b, ms in steps:
                    btns = [] if b == "_" else [dirk if x == "F" else x for x in b.split("+")]
                    act.pad.hold(list(dict.fromkeys(btns + ["A"] + drift)))
                    act.sleep(ms / 1000.0)
                if drift:
                    act.pad.hold(["A"] + drift)
                    release_at = tj + (pl["T"] - pl["jump"]) + TICK
                else:
                    act.pad.hold([])
            elif pl["kind"] == "dive":
                g, v0 = mdl.gravity, mdl.v0
                v1 = getattr(mdl, "v1", v0)
                h.tap(["A"], hs.JUMP_HOLD)
                act.sleep(max(0.0, v0 / g - hs.JUMP_HOLD))
                h.tap(["A"], 0.1)
                act.sleep(max(0.0, v1 / g - 0.1))
                act.pad.hold(["D", "R" if pl["d"] > 0 else "L"])
                act.sleep(0.03)
                act.pad.hold(["D", "A", "R" if pl["d"] > 0 else "L"])
                act.sleep(0.08)
                act.pad.hold([])
            else:
                tp0 = act.now()   # (startup is counted from the start of the press, as plan() uses it)
                tps = tp0
                act.press(steps, pl["d"])
            if pl["kind"] == "dive":
                tps = act.now()
            tp = act.now()
            res = {"hit": None, "box": None, "reach": None, "top": me["y"], "st": [], "frames": [], "on_hurt": [],
                   "on_guard": [], "rows": []}

            def look(f2):
                nonlocal release_at
                now2 = act.now()
                if release_at is not None and now2 >= release_at:
                    act.pad.hold([])   # (a drifting jump: the direction is let go after the planned hit frame)
                    release_at = None
                m2 = act.me(f2)
                if m2:   # (the rise and the states seen: an air swing that shows no box says whether it jumped)
                    res["top"] = min(res["top"], m2["y"])
                    if m2.get("state") is not None and m2["state"] not in res["st"]:
                        res["st"].append(m2["state"])
                e2 = next((x for x in f2["entities"] if x["handle"] == handle), None)   # (dead or alive: a one-hit
                if m2 and res["box"] is None and hs.attack_boxes(m2):                    # kill reads HP 0 [game:
                    res["box"] = act.now() - tp                                           # act_gamecheck AC8a, 8 HP])
                if m2 and pl["kind"] != "dive":   # (the swing's own box: the reach this move really has; only boxes
                    #                              the player owns, front capped [game 2026-12-07 BRC-M])
                    res["reach"] = hs.swing_reach(m2, "%s/char%d" % (move, char), res["reach"])
                own = hs.attack_boxes(m2) if m2 else []
                if own:   # (the swing's live frames: when its box overlapped his hurt box and his guards)
                    fdt = round(now2 - tps, 3)
                    res["frames"].append((fdt,) + rel_box(union(own), m2["x"], m2["y"], pl["d"]))
                    if e2 is not None:
                        hurt2 = [r["box"] for r in e2.get("boxes", ()) if r.get("role") == "hurt"]
                        if any(hs.overlaps(a, b) for a in own for b in hurt2):
                            res["on_hurt"].append(fdt)
                        if any(hs.overlaps(a, b) for a in own for b in guard_boxes(e2)):
                            res["on_guard"].append(fdt)
                if TRACE_SWING and (m2 or e2) and len(res["rows"]) < 90:
                    res["rows"].append(dict(
                        t=round(now2 - tps, 3), me=[round(m2["x"], 1), round(m2["y"], 1), m2.get("state")] if m2 else None,
                        own=[[round(v, 1) for v in a] for a in own],
                        tgt=[round(e2["x"], 1), round(e2["y"], 1), e2.get("face"), e2.get("hp")] if e2 else None,
                        recs=[[r.get("role"), "%x" % r.get("flags", 0), [round(v, 1) for v in r["box"]]]
                              for r in (e2.get("boxes", ()) if e2 else ()) if r.get("box")]))
                if e2 is None:
                    return "gone" if res["box"] is not None else None
                if hs.fin(e2["hp"]) and e2["hp"] < hp0:
                    res["hit"] = e2["hp"]
                    if m2:
                        hs.note_hit(e2, hs.attack_boxes(m2))   # (the record it landed on: the next aim, hs.strike_box)
                    return "hit"
                return None
            r = watch(act, 1.2 if pl["kind"] != "ground" else 0.8, look)
            if release_at is not None:
                act.pad.hold([])
                release_at = None
            info = "%s %s plan T=%.2f s at x=%.0f y=%.0f (model %s), stood x=%.0f, startup %.2f s %s" % (
                tname, pl["kind"], pl["T"], pl["at"][0], pl["at"][1], tr.model()["kind"], pl["S"], startup, stag)
            info += ", reach planned %s, seen %s" % ("/".join("%.0f" % v for v in reach),
                                                     "/".join("%.0f" % v for v in res["reach"]) if res["reach"] else "-")
            if pl["kind"] != "ground":
                info += ", rose %.0f px, states %s" % (me["y"] - res["top"], res["st"])
            else:
                info += ", states %s" % res["st"]
            hurt_cut = bool(set(res["st"]) & set(HURT_STATES))
            if pl["kind"] == "jump":
                # (which live frames of the swing overlapped his hurt box and his guards: guard first, timing or reach
                # [RYU_OWN batch 25: one clean overlap of the union box did no damage])
                info += ", %s plan%s, live frames %s, on hurt box %s, on guard %s" % (
                    "clear" if pl.get("clear", True) else "no clear (guard or touch box in the way)",
                    " drifting" if pl.get("drift") else "", fmt_times([f[0] for f in res["frames"]]),
                    fmt_times(res["on_hurt"]), fmt_times(res["on_guard"]))
                notes.append("S=%.0f%s lift %s: hurt %d f, guard %d f%s%s" % (
                    pl["S"], " drift" if pl.get("drift") else "", pl.get("lift"), len(res["on_hurt"]),
                    len(res["on_guard"]), "" if pl.get("clear", True) else " (no clear plan)",
                    " (hurt state)" if hurt_cut else ""))
            if pl["kind"] != "dive" and res["frames"] and r is None and not hurt_cut:
                learn_frames(act, rkey, res["frames"], log)   # (a full watched miss: every live frame seen)
            trace_swing(dict(at=round(act.now(), 2), what="swing", target=tname, kind=pl["kind"], result=r,
                             plan={k: (round(v, 3) if isinstance(v, float) else v) for k, v in pl.items()
                                   if k != "at"}, predicted=[round(v, 1) for v in pl["at"]],
                             reach=[round(v, 1) for v in reach], frames=res["frames"], on_hurt=res["on_hurt"],
                             on_guard=res["on_guard"], rows=res["rows"]))
            swung = (hp0, info)
            if res["reach"] and LEARN:   # (learned from every watched swing, hit or miss: the next plan uses it
                # [game: act_gamecheck 2026-12-06 22:39 AC9a, Simon's whip planned with the default box missed twice])
                hs.learn_reach(rkey, res["reach"])
            if pl["kind"] == "ground" and res["reach"]:   # (a ground swing's own box: the front it really has)
                real = res["reach"][0]
                if r != "hit" and hs.FRONT_TRIM_MIN <= real < reach[0] - 2:
                    shorts[rkey] = real
                    log("  swing reached %.0f px, planned %.0f: planning with %.0f" % (real, reach[0], real))
                elif r not in ("hit", "gone") and rkey in shorts and real > shorts[rkey] + 2:
                    log("  swing reached %.0f px, over the cut %.0f: planning with %.0f" % (real, shorts[rkey], real))
                    shorts[rkey] = real   # (the cut came from a partial box)
                elif r == "hit" and real > shorts.get(rkey, real) + 2:
                    shorts.pop(rkey, None)   # (a longer box hit: the short weapon is gone)
            if pl["kind"] != "dive" and r != "gone" and not set(res["st"]) & set(HURT_STATES):
                #   (the box's top above the feet, ground and jump swings alike, body-relative; not after "gone" or a
                #   hurt state: the swing was cut and only part of its box was seen)
                note_up(act, rkey, reach[2], res["reach"], r == "hit", log)
            reach = reach_now()
            if res["box"] is not None and pl["kind"] == "ground" and r == "hit":
                learn_startup(move, char, res["box"] + (tp - tp0))
            if r == "hit":
                return True, info + "; hp %.0f -> %.0f" % (hp0, res["hit"])
            if r == "gone":
                return False, info + "; target gone after the swing, no HP drop read (unconfirmed kill)"
            log("  miss: " + info)
            act.sleep(0.3)
        last = ("; %s last at x=%.0f y=%.0f (vx %.0f px/s), player at x=%.0f y=%.0f" % (
            tname, hist[-1][1], hist[-1][2], vx, me["x"], me["y"])) if hist and me else ""
        return False, "no hit in %.0f s%s%s%s%s" % (timeout, (" (last plan %s at T=%.2f%s)" % (
            last_plan["kind"], last_plan["T"], "" if last_plan.get("clear", True) else ", no clear plan"))
            if last_plan else " (no plan found: target out of reach)", last,
            ("; " + gone_by) if gone_by else "", ("; swings: " + "; ".join(notes)) if notes else "")
    finally:
        act.pad.hold([])


def predict_report(act, sn, sel, seconds=4.0, ahead=0.5, log=print):
    fr = sn.frame()
    t = hs.pick_enemy(fr, sel, act.me(fr))
    if not t:
        return False, "no live enemy %s" % sel
    tr = Track(act.grid)
    pend, errs = [], []
    t0 = act.now()
    while act.now() - t0 < seconds:
        f = sn.frame(tries=1)
        e = next((x for x in f["entities"] if x["handle"] == t["handle"]), None)
        now = act.now()
        if e:
            hb, _ = hs.hurt_box(e)
            tr.add(now, e["x"], e["y"], hb, e.get("vx", float("nan")), e.get("vy", float("nan")))
            for p in [p for p in pend if p[0] <= now]:
                errs.append(math.hypot(p[1] - e["x"], p[2] - e["y"]))
                pend.remove(p)
            m = tr.model()
            if m["kind"] != "none" and len(tr.s) > 10:
                q = tr.predict(ahead, m)
                if q:
                    pend.append((now + ahead, q[0], q[1]))
        act.sleep(TICK)
    m = tr.model()
    log("  model %s vx=%.1f vy=%.1f g=%.0f%s; memory velocity %.1f/%.1f" % (
        m.get("kind"), m.get("vx", 0), m.get("vy", 0), m.get("g", 0),
        (" period %.2f s" % m["period"]) if "period" in m else "", tr.vmem[0], tr.vmem[1]))
    if not errs:
        return False, "too few samples to score"
    errs.sort()
    return True, "%d predictions %.1f s ahead: median error %.1f px, 90%% %.1f px" % (
        len(errs), ahead, errs[len(errs) // 2], errs[int(len(errs) * 0.9)])


# ----------------------------------------------------------------------------------------------------- CLI
def add_parser(sub):
    s = sub.add_parser("act", help="actions: chests, items, heal, attacks, dualcrush, cast, predictive strikes (14)")
    s.add_argument("what", choices=["chests", "open", "items", "use", "heal", "goto", "attacks", "dualcrush", "cast",
                                    "hold", "strike", "intercept", "predict"])
    s.add_argument("sel", nargs="?", help="chest (its tag, nearest, or boss: waits for it to appear) / enemy selector, an item name (use), a cast name or a button X/Y/B (hold)")
    s.add_argument("--force", action="store_true")
    s.add_argument("--hp", action="store_true")
    s.add_argument("--mp", action="store_true")
    s.add_argument("--below", type=float, default=100.0)
    s.add_argument("--heal-below", type=float)
    s.add_argument("--mp-below", type=float)
    s.add_argument("--xy", type=float, nargs=2)
    s.add_argument("--room", type=int)
    s.add_argument("--enemy")
    s.add_argument("--range", type=float, default=32.0)
    s.add_argument("--tol", type=float, default=24.0)
    s.add_argument("--check", action="store_true", help="dualcrush: conditions only")
    s.add_argument("--answer", action="store_true", help="dualcrush: the guest instance answers the host's prompt (waits for it)")
    s.add_argument("--partner", type=int)
    s.add_argument("--slot", type=int)
    s.add_argument("--dir", choices=["U", "D", "F", "N"])
    s.add_argument("--charge", action="store_true")
    s.add_argument("--hold", type=float, default=1.5)
    s.add_argument("--at")
    s.add_argument("--watch", type=float, default=1.2, help="cast: seconds the throw is watched after the press (a slow axe: 4)")
    s.add_argument("--face", choices=["L", "R"], help="cast: throw left or right (turns away and back first)")
    s.add_argument("--predict", action="store_true")
    s.add_argument("--move", default="x", choices=sorted(hs.MOVES))
    s.add_argument("--no-jump", action="store_true")
    s.add_argument("--no-dive", action="store_true")
    s.add_argument("--no-react", action="store_true")
    s.add_argument("--seconds", type=float, default=4.0)
    s.add_argument("--ahead", type=float, default=0.5)
    s.add_argument("--timeout", type=float, default=30.0)
    s.add_argument("--max-step", type=int, default=3)


def cmd(args):
    sn = hs.open_game(args)
    try:
        return run_cmd(args, sn)
    finally:
        hs.close_game(sn)


def run_cmd(args, sn):
    w = args.what
    if w == "chests":
        cs = chests(sn)
        who = {p["handle"]: "P%d" % p["slot"] for p in players(sn)}
        print("\n".join(fmt_chest(c, who) for c in cs) or "no chests in this stage")
        return 0
    if w == "items":
        p, gid, count = item_state(sn, args.player)
        if not p:
            print("FAIL act items: player %d not found" % args.player)
            return 1
        print("equipped consumable (slot 14): %s x%d, %s" % (hs_save.item_name(gid), count, fmt_effect(
            effect_of(gid)) if gid else "-"))
        owned = hs_save.snapshot(sn.mem)["owned"]
        own = [(i, n) for i, (n, _) in sorted(owned.items()) if n and hs_save.BASES[13] <= i < hs_save.BASES[14]]
        print("owned consumables: " + (", ".join("%s x%d (%s)" % (hs_save.item_name(i), n, fmt_effect(effect_of(i)))
                                                 for i, n in own) or "none"))
        print("HP %.0f/%.0f  MP %.0f/%.0f" % (p["hp"], p["hpmax"], p["mp"], p["mpmax"]))
        return 0
    if w == "attacks":
        p, rs = attacks(sn, args.player)
        if not p:
            print("FAIL act attacks: player %d not found" % args.player)
            return 1
        print("P%d %s  HP %.0f/%.0f  MP %.0f/%.0f  state %d" % (p["slot"], CHARS.get(p["char"], "char%d" % p["char"]),
                                                              p["hp"], p["hpmax"], p["mp"], p["mpmax"], p["state"]))
        for r in rs:
            if r["item"] or not isinstance(r["slot"], int):
                print("  slot %-3s %-12s %-10s %-34s %s %s" % (r["slot"], r["what"], "+".join(r["buttons"]) or "-",
                                                              r["name"][:34], "USABLE" if r["usable"] else "no",
                                                              r["why"]))
        print("  cooldowns: none in the cast path (only MP and the character's own permission) [code 82450C88]")
        if hasattr(sn, "api"):
            print("  Dual Crush: not read (no game API read for its table and timer yet)")
            return 0
        st = dualcrush_status(sn, args.player, args.partner)
        print("  Dual Crush: %s" % ("AVAILABLE" if st["ok"] else "no: " + "; ".join(st["reasons"])))
        for ln in st["lines"]:
            print("    " + ln)
        return 0
    if w == "dualcrush" and args.check:
        st = dualcrush_status(sn, args.player, args.partner)
        for ln in st["lines"]:
            print("  " + ln)
        print(("PASS" if st["ok"] else "FAIL") + " act dualcrush --check: " + (
            "available" if st["ok"] else "; ".join(st["reasons"])))
        return 0 if st["ok"] else 1
    grid = hs.get_grid(args, sn)
    pad = hs.Pad(hs.pad_addr(args))
    ok, why = False, ""
    try:
        act = hs.Actor(sn, pad, grid, args.player, max_step=args.max_step)
        if w == "open":
            if grid is None:
                why = "no collision grid (not in a stage?)"
            else:
                ok, why = open_chest(act, sn, grid, args, args.sel or "nearest", args.timeout)
        elif w == "use":
            ok, why = use_item(act, sn, args.sel, args.force)
        elif w == "heal":
            k = "mp" if args.mp else "hp"
            p = player(sn, args.player)
            if p and hs.fin(p[k], p[k + "max"]) and p[k + "max"] > 0 and \
                    100.0 * p[k] / p[k + "max"] >= args.below and not args.force:
                ok, why = True, "%s %.0f/%.0f is not below %.0f%%: nothing to do" % (k.upper(), p[k], p[k + "max"],
                                                                                   args.below)
            else:
                ok, why = use_item(act, sn, None, args.force, need=k)
        elif w == "goto":
            if grid is None:
                why = "no collision grid (not in a stage?)"
            else:
                ok, why = cmd_goto(act, sn, grid, args)
        elif w == "dualcrush":
            if args.answer:
                ok, why = dualcrush_answer(act, sn, args.timeout, args.partner)
            else:
                ok, why = dualcrush(act, sn, grid, args, args.partner, args.timeout) if grid else (False, "no grid")
        elif w == "cast":
            if not args.sel and args.slot is None:
                raise SystemExit("act cast needs NAME or --slot N")
            ok, why = cast(act, sn, args.sel, args.slot, args.dir, args.charge, args.hold, args.at,
                           watch_s=args.watch, face={"L": -1, "R": 1}.get(args.face), rearm=bool(args.face))
        elif w == "hold":
            btn = (args.sel or "X").upper()
            if btn not in ("X", "Y", "B"):
                raise SystemExit("act hold takes X, Y or B")
            ok, why = hold_attack(act, sn, btn, args.hold)
        elif w in ("strike", "intercept"):
            if w == "strike" and not args.predict:
                ok, why = act.strike(args.sel or "nearest", args.move, None, args.timeout)
            else:
                kinds = ("ground",) if w == "strike" else tuple(
                    k for k in ("ground", "jump", "dive") if not (k == "jump" and args.no_jump or
                                                                  k == "dive" and args.no_dive))
                ok, why = intercept(act, sn, args.sel or "nearest", args.move, kinds, args.timeout)
        elif w == "predict":
            ok, why = predict_report(act, sn, args.sel or "nearest", args.seconds, args.ahead)
    finally:
        pad.close()
    print(("PASS" if ok else "FAIL") + " act %s: %s" % (w, why), flush=True)
    return 0 if ok else 1


def cmd_goto(act, sn, grid, args):
    import hs_nav
    heal = AutoHeal(act, sn, args.heal_below, args.mp_below) if (args.heal_below or args.mp_below) else None
    nav = nav_for(act, sn, grid, args, heal)
    if args.enemy:
        def retarget():
            fr = sn.frame(tries=1)
            p = act.me(fr)
            e = hs.pick_enemy(fr, args.enemy, p)
            if not e or not p:
                return None, None, "no live enemy %s" % args.enemy
            ex, ey, rng = e["x"], e["y"], args.range
            return ((lambda n: abs(n["x"] - ex) <= rng and abs(n["y"] - ey) <= 24 and not n["low"]),
                    (ex, ey), "%s within %.0f px" % (e["tag"], rng))
        ok, why = nav.goto(None, "", timeout=args.timeout, retarget=retarget)
    else:
        goal, target, what = hs_nav.goal_for(args, nav.nm)
        ok, why = nav.goto(goal, what, target, timeout=args.timeout)
    if heal and heal.used:
        why += "; auto-heal: " + "; ".join(("PASS " if o else "FAIL ") + y for o, y in heal.used)
    return ok, why


# ------------------------------------------------------------------------------------------------------ selftest
def _sim_rows():
    sub = bytearray(70)
    struct.pack_into(">H", sub, 16, 12)            # (Axe-like cost 12)
    soul = bytearray(60)
    struct.pack_into(">H", soul, 42, 20)
    use = []
    for kind, amt, slow, cure in ((0, 60, 0, 0), (0, 25, 0, 0), (1, 20, 0, 0), (3, 0, 0, 0x600)):
        r = bytearray(58)
        struct.pack_into(">HhH", r, 16, kind, amt, slow)
        struct.pack_into(">H", r, 28, cure)
        use.append(bytes(r))
    return {5: [bytes(sub)] * 3, 6: [bytes(soul)] * 3, 13: use}


def _sim():
    """A standalone simulated game in a hodsense synthetic image (flat floors only): the player walks (R/L at the
    model's walk speed) and jumps (A, the model's v0 and gravity); a moving enemy (path(t) -> (x, y)); the X swing
    (attack box 0.1-0.25 s after the press, 12 damage once per swing); B costs 12 MP and swings; RB held makes the
    guardian object; equipment; the item chord (LT then RT); chests opened by RT; a partner and states 34-36."""

    class ActSim:
        def __init__(self, grid, model, x, y, path=None, char=1):
            m, a = hs.synth()
            self.mm, self.a, self.g, self.md = m, a, grid, model
            mem = hs.Mem(m)
            st = mem.u32(hs.STAGE)
            hd, cells = mem.u32(st + 16), mem.u32(st + 20)
            m.put(hd + 4, ">HH", grid.w, grid.h)
            raw = bytearray(2 * grid.w * grid.h)
            for i in range(grid.w * grid.h):
                raw[2 * i], raw[2 * i + 1] = grid.rooms[i], grid.codes[i]
            m.blocks[cells] = bytes(raw)
            m.blocks[hs.GAME_STATE] = bytes(16000)
            m.put(hs.GAME_STATE + 0xFC1, ">B", char)
            self.recs = 0x45006000
            m.put(0x45003000 + 36, ">II", 0x45004000, 0x45004008)
            m.blocks[0x45004000] = bytes(8)
            m.put(0x45004000, ">II", self.recs, self.recs + 0x300)
            m.put(self.recs + 0x300, ">IIB", 0xFFFFFFFF, 0x80000010, 1)
            m.put(self.recs + 0x300 + 12, ">III", self.recs + 0x340, 0x00030005, 0x00030005)
            m.put(self.recs + 0x340 + 4, ">I", 1)
            self.path = path or (lambda t: (-4000.0, y))
            self.x, self.y, self.vy, self.air, self.face = float(x), float(y), 0.0, False, 1
            self.floor = float(y)
            self.hp, self.mp, self.held, self.prev, self.t = 320.0, 60.0, [], [], 0.0
            self.zhp, self.swing_t, self.hit_this, self.dc, self.state = 50.0, None, False, None, 1
            self.chest = self.partner = None
            self.drop_items = 0   # (item chords the game drops, as live 2026-12-06 AC3/AC4)
            self.hurt = 0.0       # (seconds left in hurt state 26: the game refuses items and swings then)
            self.front = 40.0     # (the X swing's front; a shorter weapon than the learned reach: AC8d)
            self.eq = 0x47000000
            m.blocks[self.eq] = bytes(0x80)
            m.put(a["P"] + E_EQUIP, ">I", self.eq)
            m.put(a["P"] + E_CHAR, ">i", char)
            m.put(a["P"] + E_LOCAL, ">i", 1)
            m.put(a["P"] + 4, ">I", 0x00030005)
            m.put(a["PB"] + 0x10, ">ff", 300.0, 80.0)
            m.put(a["PB"] + 0x1C, ">ff", 20.0, 20.0)
            self.zx, self.zy = self.path(0.0)
            self.write()

        def u32(self, a):
            return struct.unpack(">I", self.mm.read(a, 4))[0]

        def add_chest(self, x, y, give):
            o, h = 0x41004000, 0x000B000C
            m = self.mm
            m.blocks[o] = bytes(0x200)
            m.put(o, ">I", CHEST_VT)
            m.put(o + CH_STATE, ">i", 1)
            m.put(o + CH_X, ">ff", x, y)
            m.put(o + CH_POOLS[0], ">ii", -1, 3)
            m.put(0x40100000 + 12 * 16, ">II", h, o)
            self.chest = dict(o=o, x=x, y=y, give=give)

        def add_partner(self, dx, char=2, mp=60.0):
            P2, C2, B2, h = 0x41006000, 0x42001000, 0x43001000, 0x000D000E
            m = self.mm
            m.blocks[P2], m.blocks[C2], m.blocks[B2] = bytes(0x1000), bytes(0x400), bytes(0x400)
            m.put(0x40100000 + 14 * 16, ">II", h, P2)
            m.put(0x40200100 + 4, ">I", h)
            m.put(P2 + 4, ">I", h)
            m.put(P2 + 8, ">I", 2)
            m.put(P2 + 0x924, ">I", C2)
            m.put(P2 + 0x938, ">i", 1)
            m.put(P2 + E_CHAR, ">i", char)
            m.put(P2 + E_LOCAL, ">i", 2)
            m.put(C2 + 0x58, ">I", B2)
            m.put(C2 + 572, ">i", 1)
            m.put(B2 + 4, ">ff", 300.0, mp)
            self.partner = dict(e=P2, c=C2, b=B2, dx=dx)
            base = 0x48000000   # the crush table: *(*(*(DC_ROWS)+4)+16) -> 36-byte rows from +20; every id costs 40
            m.blocks[base] = bytes(0x400)
            m.put(DC_ROWS, ">I", base)
            m.put(base + 4, ">I", base + 0x40)
            m.put(base + 0x40 + 16, ">I", base + 0x80)
            m.put(base + 0x80 + 8, ">I", 9)
            for i in range(9):
                m.put(base + 0x80 + 20 + 36 * i + 20, ">HxxxxH", 40, 120)
            self.write()

        # pad side
        def hold(self, btns):
            self.held = list(btns)

        def sleep(self, s):
            n = max(1, int(round(s / (1 / 120.0))))
            for _ in range(n):
                self.step(s / n)

        def now(self):
            return self.t

        def step(self, dt):
            md, m, a = self.md, self.mm, self.a
            self.t += dt
            held, prev = set(self.held), set(self.prev)
            edge = lambda b: b in held and b not in prev
            d = 1 if "R" in held else -1 if "L" in held else 0
            if d:
                self.face = d
            if not self.air and edge("A"):
                self.air, self.vy = True, -md.v0
            if d:
                nx = self.x + d * md.walk * dt
                if not hs.is_wall(self.g.code(int((nx + d * 4) // 16), int((self.y - 8) // 16))):
                    self.x = nx
            if self.air:
                self.vy = min(self.vy + md.gravity * dt, md.fall_max)
                self.y += self.vy * dt
                if self.y >= self.floor:
                    self.y, self.vy, self.air = self.floor, 0.0, False
            self.zx, self.zy = self.path(self.t)
            if edge("X") and self.hurt <= 0:   # (no swing in a hurt state, as the game)
                self.swing_t, self.hit_this = self.t, False
            if edge("B") and self.mp >= 12:
                self.mp -= 12
                self.swing_t, self.hit_this = self.t, False
            if "RB" in held and self.mp >= 20:
                m.put(a["P"] + E_GUARDIAN, ">I", 0x49000000)
            eq = self.eq
            if edge("RT") and "LT" in held and self.drop_items > 0:
                self.drop_items -= 1
            elif edge("RT") and "LT" in held and self.hurt <= 0:
                gid, cnt = self.u32(eq + 56), self.u32(eq + EQ_COUNT)
                ef = effect_of(gid)
                if gid and cnt and ef:
                    applied = bool(ef["cures"])
                    if ef["hp"] and self.hp < 320.0:
                        self.hp, applied = min(320.0, self.hp + ef["amount"]), True
                    if ef["mp"] and self.mp < 100.0:
                        self.mp, applied = min(100.0, self.mp + ef["amount"]), True
                    if applied:
                        m.put(eq + EQ_COUNT, ">I", cnt - 1)
            elif edge("RT") and self.chest and abs(self.x - self.chest["x"]) <= 16:
                c = self.chest
                if not m.read(c["o"] + CH_OPENED, 1)[0]:
                    m.put(c["o"] + CH_OPENED, ">B", 1)
                    m.put(c["o"] + CH_OPENER, ">I", 0x00030005)
                    inv = hs_save.INVENTORY + c["give"]
                    m.put(inv, ">B", min(0xF0, (m.read(inv, 1)[0] & 0xF0) + 0x10) | 0x03)
            elif edge("RT") and self.partner:
                st = dualcrush_status(hs.Sense(m), 1)
                if st["ok"]:
                    self.dc = self.t
                    self.mp -= st["cost"]
            if self.partner:
                p = self.partner
                m.put(p["e"] + 0x8D4, ">ff", self.x + p["dx"], self.y)
                tm = struct.unpack(">f", m.read(a["P"] + E_DC_TIME, 4))[0]
                m.put(a["P"] + E_DC_TIME, ">f", min(0.05, tm + dt) if abs(p["dx"]) <= DC_DX else 0.0)
            self.state = 11 if self.air else 2 if d else 1
            if self.hurt > 0:
                self.hurt, self.state = self.hurt - dt, 26
            if self.dc is not None:
                k = int((self.t - self.dc) / 0.3)
                self.state = DC_STATES[min(k, 2)] if k < 4 else 1
            self.prev = list(self.held)
            self.write()

        def write(self):
            m, a, md = self.mm, self.a, self.md
            H = md.height
            m.put(a["P"] + 0x8D4, ">ff", self.x, self.y)
            m.put(a["P"] + 0x980, ">4f", -md.half_w, -H, md.half_w, -1.0)
            m.put(0x42000000 + 0x250, ">i", 1 if self.face < 0 else 0)
            m.put(0x42000000 + 572, ">i", self.state)
            m.put(a["PB"] + 4, ">ff", self.hp, self.mp)
            r = self.recs
            m.put(r + 0x40 + 8, ">4f", self.x - md.half_w, self.y - H, self.x + md.half_w, self.y - 1)
            m.put(a["Z"] + 0x58, ">ff", self.zx, self.zy)
            if getattr(self, "zface", None):   # (its facing, +0x78 > 0 = right)
                m.put(a["Z"] + 0x78, ">f", float(self.zface))
            m.put(r + 0x100 + 0x40 + 8, ">4f", self.zx - 8, self.zy - 32, self.zx + 8, self.zy)
            m.put(r + 0x200 + 0x40 + 8, ">4f", -9000.0, -9000.0, -8990.0, -8990.0)
            sw = self.swing_t
            if sw is not None and 0.1 <= self.t - sw <= 0.25:
                b = (self.x - self.face * 8, self.y - H - 8, self.x + self.face * self.front, self.y)
                b = (min(b[0], b[2]), b[1], max(b[0], b[2]), b[3])
                m.put(r + 0x300 + 4, ">I", 0x80000003)
                m.put(r + 0x340 + 8, ">4f", *b)
                if hs.overlaps(b, (self.zx - 8, self.zy - 32, self.zx + 8, self.zy)) and not self.hit_this:
                    self.zhp, self.hit_this = self.zhp - 12, True
            else:
                m.put(r + 0x300 + 4, ">I", 0x80000010)
                m.put(r + 0x340 + 8, ">4f", -9000.0, -9000.0, -8990.0, -8990.0)
            m.put(a["Z"] + 0x98, ">f", self.zhp)
    return ActSim


def selftest():
    import hs_nav
    global LEARN
    ROWS_OVERRIDE.update(_sim_rows())
    LEARN = False
    nocal = os.path.join(hs.NOTES, "no-such-nav-file.json")
    gidp = hs_save.BASES[13] + 1        # a 25 HP potion
    gid_sub = hs_save.BASES[5] + 1      # cost 12
    gid_soul = hs_save.BASES[6] + 2     # cost 20
    try:
        assert cost_of(gid_sub) == 12 and cost_of(gid_soul) == 20 and cost_of(hs_save.BASES[3] + 4) == 0
        ef = effect_of(gidp)
        assert ef["hp"] and not ef["mp"] and ef["amount"] == 25, ef
        assert effect_of(hs_save.BASES[13] + 3)["cures"] == ["poison", "curse"]
        # -- track models on synthetic paths
        g = hs_nav.ascii_grid(hs_nav.rows_of(hs_nav.course(60)))   # floor row 16 (y 256), walls at cols 0 and 59
        tr = Track(g)
        for i in range(40):   # a walker at 60 px/s heading for the right wall (inner face x 944)
            tr.add(i / 60.0, 880 + 60 * i / 60.0, 256.0, (872 + i, 224, 888 + i, 256))
        m = tr.model()
        assert m["kind"] == "line" and abs(m["vx"] - 60) < 1, m
        x1, _ = tr.predict(1.0)
        assert x1 < 936, x1   # (turned at the wall instead of walking through it)
        tr = Track(g)
        for i in range(40):   # a flyer at constant height (y 180, floor at 256) moving at -40 px/s
            tr.add(i / 60.0, 600 - 40 * i / 60.0, 180.0)
        x0 = 600 - 40 * 39 / 60.0
        x1, _ = tr.predict(1.0)
        assert abs(x1 - (x0 - 40)) < 2, x1   # (no ledge turns in the air)
        tr = Track(g)
        for i in range(30):   # a jumper: vy0 -300, g 580
            t = i / 60.0
            tr.add(t, 300.0, 256.0 - 300 * t + 290 * t * t)
        m = tr.model()
        assert m["kind"] == "ballistic" and abs(m["g"] - 580) < 30, m
        t = 29 / 60.0 + 0.3
        _, y = tr.predict(0.3)
        assert abs(y - (256.0 - 300 * t + 290 * t * t)) < 3, y
        tr = Track(None)
        for i in range(200):  # a sine flyer: period 2 s, amplitude 30, vx 20
            t = i / 60.0
            tr.add(t, 100 + 20 * t, 150 + 30 * math.sin(math.pi * t))
        m = tr.model()
        assert m["kind"] == "periodic" and abs(m["period"] - 2.0) < 0.15, m
        t = 199 / 60.0 + 0.5
        x, y = tr.predict(0.5)
        assert abs(y - (150 + 30 * math.sin(math.pi * t))) < 4 and abs(x - (100 + 20 * t)) < 2, (x, y)
        tr = Track(None)
        for i in range(400):  # a patrol between 200 and 260 at 40 px/s
            t = i / 60.0
            ph = (40 * t) % 120
            tr.add(t, 200 + (ph if ph <= 60 else 120 - ph), 256.0)
        m = tr.model()
        assert "patrol" in m and abs(m["patrol"][0] - 200) < 2 and abs(m["patrol"][1] - 260) < 2, m
        x, _ = tr.predict(1.5)
        assert 199 <= x <= 261, x
        # -- the Medusa Head (T-sense-act-flyer-reach, DLL_FCmeduhead.md): body y fixed at 700, the hurt box weaves
        # 48 sin(2 pi t / 2.0) with its drawn part, x at -90 px/s; then a respawn teleport to its box's other edge
        wv = lambda t: 48 * math.sin(math.pi * t)
        tr = Track(None)
        for i in range(150):
            t = i / 30.0
            x = 900 - 90 * t
            tr.add(t, x, 700.0, (x - 12, 688 + wv(t), x + 12, 712 + wv(t)))
        assert tr.model()["kind"] in ("line", "still") and tr.bob() and abs(tr.bob() - 2.0) < 0.15, (tr.model(), tr.bob())
        tl = 149 / 30.0
        for dt in (0.3, 0.7, 1.2):
            px, py = tr.predict(dt)
            bx = tr.box_at(px, py, dt)
            assert abs(bx[1] - (688 + wv(tl + dt))) < 4 and abs(bx[3] - (712 + wv(tl + dt))) < 4, (dt, bx)
        assert tr.box_at(px, py)[1] == 688 + wv(tl), tr.box_at(px, py)   # (no dt: the last box, as before)
        tr2 = Track(None)
        for i in range(60):   # a still box (a walker): no bob, the last box at any dt
            tr2.add(i / 30.0, 300.0, 256.0, (292, 224, 308, 256))
        assert tr2.bob() is None and tr2.box_at(300.0, 256.0, 0.8) == (292, 224, 308, 256)
        tr.add(tl + 1 / 30.0, 1300.0, 700.0, (1288, 688, 1312, 712))   # (respawn at the box's other edge)
        assert len(tr.s) == 1 and len(tr.bh) == 1, (len(tr.s), len(tr.bh))
        # a ground plan against the weave: the swing lands where the box will be, not where it was
        tr = Track(None)
        for i in range(150):
            t = i / 30.0
            x = 900 - 90 * t
            tr.add(t, x, 700.0, (x - 12, 688 + wv(t), x + 12, 712 + wv(t)))
        reach_lo = (40, -8, 30, 0)   # (a short swing: only reaches 30 px over the feet)
        mev = dict(x=300.0, y=736.0, face=1)
        p = plan(mev, tr, hs_nav.Model(1, path=nocal), reach_lo, 0.12, ("ground",))
        assert p, "no ground plan against the low half of the weave"
        tw = tl + p["T"]
        assert 712 + wv(tw) >= 736 - 30 - 1, (p, 712 + wv(tw))   # (the box is truly low at T)
        # -- planner: a walker coming at a standing player -> ground; a high slow flyer -> jump
        md = hs_nav.Model(1, path=nocal)
        me = dict(x=300.0, y=256.0, face=1)
        tr = Track(g)
        for i in range(20):
            tr.add(i / 60.0, 420 - 30 * i / 60.0, 256.0, (412 - 0.5 * i, 224, 428 - 0.5 * i, 256))
        p = plan(me, tr, md, hs.MOVES["x"][1], 0.12, ("ground",))
        assert p and p["kind"] == "ground" and p["d"] == 1, p
        tr = Track(g)
        for i in range(20):
            tr.add(i / 60.0, 360.0, 180.0, (352, 160, 368, 180))
        p = plan(me, tr, md, hs.MOVES["x"][1], 0.12, ("ground", "jump"))
        assert p and p["kind"] == "jump" and p["lift"] > 20, p
        assert plan(me, tr, md, hs.MOVES["x"][1], 0.12, ("ground",)) is None
        dmd = hs_nav.Model(1, path=nocal, extra={"dive": "D+A"})
        tr = Track(g)
        for i in range(20):
            tr.add(i / 60.0, 520.0, 256.0, (512, 224, 528, 256))
        p = plan(me, tr, dmd, hs.MOVES["x"][1], 0.12, ("dive",))
        assert p and p["kind"] == "dive" and p["kick_s"] > 0.05, p
        # -- simulated game: chest, item, cast, Dual Crush, intercept
        ActSim = _sim()
        rows_ = hs_nav.rows_of(hs_nav.course(60))
        grid = hs_nav.ascii_grid(rows_)

        def mk(path=None, x=300.0, **kw):
            game = ActSim(grid, md, x, 256.0, path=path, **kw)
            sn = hs.Sense(game.mm)
            logs = []
            act = hs.Actor(sn, game, grid, 1, sleep=game.sleep, now=game.now, log=logs.append)
            return game, sn, act, logs

        class A:
            no_react = True
        game, sn, act, logs = mk()
        game.add_chest(420.0, 256.0, hs_save.BASES[13] + 2)
        cs = chests(sn)
        assert len(cs) == 1 and cs[0]["tag"] == "C12" and not cs[0]["opened"] and cs[0]["pools"] == (-1, 3), cs
        ok, why = open_chest(act, sn, grid, A, "nearest", 30.0)
        assert ok and "C12 opened by player 1" in why and "-> 1" in why, why
        ok, why = open_chest(act, sn, grid, A, "nearest", 5.0)
        assert not ok and "no closed chest" in why, why
        # item: potion x2 equipped, HP 200/320
        game, sn, act, logs = mk()
        game.mm.put(game.eq + 56, ">I", gidp)
        game.mm.put(game.eq + EQ_COUNT, ">I", 2)
        game.hp = 200.0
        game.write()
        ok, why = use_item(act, sn, None)
        assert ok and "count 2 -> 1" in why and "HP 200 -> 225" in why, why
        ok, why = use_item(act, sn, hs_save.BASES[13] + 0)
        assert not ok and "not the equipped" in why, why
        game.hp = 320.0
        game.write()
        ok, why = use_item(act, sn, None)
        assert not ok and "would apply nothing" in why, why
        game.hp = 100.0
        game.write()
        game.hp, game.drop_items = 200.0, 1   # (the first chord dropped: one more press a second later)
        game.write()
        ok, why = use_item(act, sn, None)
        assert ok and game.drop_items == 0 and game.hp == 225.0 and "count 1 -> 0" in why, why   # (the second RT
        #                                                     tap of the same chord confirms: one item, not two)
        game.mm.put(game.eq + EQ_COUNT, ">I", 2)
        game.hp, game.hurt = 100.0, 30.0   # (hurt the whole time: no press, a clear reason)
        game.write()
        ok, why = use_item(act, sn, None)
        assert not ok and "hurt state 26" in why and game.hp == 100.0, why
        game.hurt = 1.0                    # (hurt for a second: waited out, then used)
        game.write()
        ok, why = use_item(act, sn, None)
        assert ok and game.hp == 125.0 and game.hurt <= 0, why
        game.mm.put(game.eq + EQ_COUNT, ">I", 1)
        game.hp = 100.0
        game.write()
        heal = AutoHeal(act, sn, hp_below=50, log=logs.append)
        assert heal.check() is True and game.hp == 125.0 and heal.check() is None   # (gap)
        game.mm.put(game.eq + EQ_COUNT, ">I", 0)
        ok, why = use_item(act, sn, None)
        assert not ok and "none left" in why, why
        # attacks and cast: sub-weapon (cost 12) in slot 8, guardian soul in 12, MP 60
        game, sn, act, logs = mk()
        game.mm.put(game.eq + 32, ">I", gid_sub)
        game.mm.put(game.eq + 48, ">I", gid_soul)
        game.mm.put(game.eq + 0, ">I", hs_save.BASES[3] + 4)
        p, rs = attacks(sn, 1)
        by = {r["slot"]: r for r in rs}
        assert p["mpmax"] == 100.0 and by[8]["cost"] == 12 and by[8]["usable"] and by[12]["cost"] == 20, by[8]
        assert by[0]["cost"] == 0 and by[0]["usable"] and by[9]["why"] == "empty"
        ok, why = cast(act, sn, slot=8)
        assert ok and "MP 60 -> 48" in why, why
        ok, why = cast(act, sn, slot=12)
        assert ok and "guardian object made" in why, why
        ok, why = hold_attack(act, sn, "X", 0.5)
        assert ok and "X held 0.50 s" in why, why
        game.mp = 5.0
        game.write()
        ok, why = cast(act, sn, slot=8)
        assert not ok and "MP 5 < cost 12" in why, why
        # (the user 2026-12-09: sub attacks arc up to a box the sword misses) a throw from 120 px off misses and shows
        # its arc; aimed_cast then walks to a spot where that arc passes through the box and hits
        game, sn, act, logs = mk(path=lambda t: (420.0, 256.0))
        game.mm.put(game.eq + 32, ">I", gid_sub)
        ok, why = cast(act, sn, slot=8, at="nearest")
        ak = arc_key({"item": gid_sub}, act.char_id())
        assert "not hit" in why and "arc " in why and arc_of(act, ak), why
        # (C-em-247) the flight note: the last box, the cells under and ahead of it, and whether it ended early
        fn = flight_note([(0.1, (100.0, 700.0, 116.0, 708.0)), (0.3, (192.0, 700.0, 208.0, 708.0))], -1, grid, 1.0)
        assert fn.startswith(", flight 2 frames, last at +0.30 s x 192..208 y 700..708") and "under (12,44)=0x" in fn             and "ahead (11,44)=0x" in fn and fn.endswith("ended early"), fn
        assert flight_note([(0.95, (100.0, 700.0, 116.0, 708.0))], 1, None, 1.0).endswith("still flying")
        assert flight_note([], 1, grid, 1.0) == ""
        pf = parse_flight("PASS act cast: Knife" + flight_note([(0.3, (192.0, 700.0, 208.0, 708.0))], -1, grid, 1.0,
                                                                (232.0, 736.0)) + ", arc 3 frames")
        assert pf and pf["from_x"] == 232 and pf["face"] == -1 and pf["x0"] == 192 and pf["under"][:2] == (12, 44)             and pf["ahead"][:3] == (11, 44, 3) and pf["ended"] is True and pf["t"] == 0.3, pf
        assert parse_flight("no flight here") is None
        ok, why = aimed_cast(act, sn, "nearest", 8, log=logs.append)
        assert ok and "aimed from x=" in why and "hp 50 -> 38" in why and abs(game.x - (412.0 + 4.0 - 40.0)) <= 4, \
            (why, game.x)
        # Dual Crush: alone -> why not; partner at dx 10 -> states 34-36; partner far -> reason
        game, sn, act, logs = mk()
        st = dualcrush_status(sn, 1)
        assert not st["ok"] and "no other player" in st["reasons"][0], st
        game.add_partner(10.0)
        for _ in range(10):
            game.step(1 / 60.0)
        st = dualcrush_status(sn, 1)
        assert st["ok"] and st["id"] == 2 and st["cost"] == 40 and st["starter"], st
        ok, why = dualcrush(act, sn, grid, A, None, 10.0)
        assert ok and "34, 35, 36" in why, why
        game, sn, act, logs = mk()
        game.add_partner(10.0, mp=10.0)
        game.step(1 / 60.0)
        st = dualcrush_status(sn, 1)
        assert not st["ok"] and any("MP 10 < 40" in r for r in st["reasons"]), st
        # the guest instance's `dualcrush --answer`: no prompt -> waits and fails; the partner's prompt up (state 34, partner
        # word = our handle, starter byte set) -> one RT, states 34-36
        game, sn, act, logs = mk()
        game.add_partner(10.0)
        for _ in range(10):
            game.step(1 / 60.0)
        ok, why = dualcrush_answer(act, sn, 1.0)
        assert not ok and "no partner prompt" in why, why
        game.mm.put(game.partner["c"] + 572, ">i", 34)
        game.mm.put(game.partner["e"] + E_DC_PARTNER, ">I", game.mm.u32(game.a["P"] + 4) if hasattr(game.mm, "u32")
                    else struct.unpack(">I", game.mm.read(game.a["P"] + 4, 4))[0])
        game.mm.put(game.partner["e"] + E_DC_STARTER, ">I", 1)
        ok, why = dualcrush_answer(act, sn, 5.0)
        assert ok and "1 tap" in why and "34, 35, 36" in why, why
        # intercept: a walker approaching from the right; a walker going away; a high slow flyer (jump)
        game, sn, act, logs = mk(path=lambda t: (520.0 - 40 * t, 256.0))
        ok, why = intercept(act, sn, "nearest", "x", ("ground",), 15.0, logs.append, md)
        assert ok and "ground" in why and "hp 50 -> 38" in why, (why, logs[-5:])
        game, sn, act, logs = mk(path=lambda t: (360.0 + 25 * t, 256.0))
        ok, why = intercept(act, sn, "nearest", "x", ("ground",), 15.0, logs.append, md)
        assert ok and "hp 50 -> 38" in why, (why, logs[-5:])
        game, sn, act, logs = mk(path=lambda t: (360.0 + 25 * t, 256.0))
        game.zhp = 10.0   # (one hit kills: HP reads <= 0, then the target is no longer "live" [live AC8a])
        ok, why = intercept(act, sn, "nearest", "x", ("ground",), 15.0, logs.append, md)
        assert ok and ("killed" in why or "-> -2" in why), (why, logs[-5:])
        # (live AC8d 2026-12-07: the learned reach said 80, the swing reached 60, the stand spot left 7 px; and 3 of 4
        # presses came in the hurt state after the Medusa Head flew through the player, "seen -")
        game, sn, act, logs = mk(path=lambda t: (520.0 - 40 * t, 256.0))
        game.front = 20.0   # (a swing shorter than the planned 40: the first plan misses, the next stands for 20)
        ok, why = intercept(act, sn, "nearest", "x", ("ground",), 15.0, logs.append, md)
        assert ok and "hp 50 -> 38" in why and any("reached 20 px, planned 40: planning with 20" in ln
                                                   for ln in logs) and act.short_front.get("x/char1") == 20.0, \
            (why, logs[-6:])
        assert "x/char1" not in getattr(act, "short_up", {}), act.short_up   # (its box's up was as planned)
        # T-sense-up-reach-trim (BA7 23:44: planned 84 px up, every swing seen 58): a miss cuts the up reach this run,
        # a hit whose box reached higher restores it; reach_run plans with it
        class _UA:
            pass
        ua, ul = _UA(), []
        full = reach_of("x", 1)
        note_up(ua, "x/char1", full[2], (60.0, 0.0, full[2] - 26.0, -2.0), False, ul.append)
        assert ua.short_up == {"x/char1": full[2] - 26.0} and "planning with" in ul[0], (ua.short_up, ul)
        assert reach_run(ua, "x", 1)[2] == full[2] - 26.0 and reach_run(ua, "x", 1)[0] == full[0], reach_run(ua, "x", 1)
        note_up(ua, "x/char1", full[2] - 26.0, (60.0, 0.0, full[2] - 27.0, -2.0), True)
        assert ua.short_up == {"x/char1": full[2] - 26.0}, ua.short_up   # (a hit with the same short box: kept)
        note_up(ua, "x/char1", full[2] - 26.0, (60.0, 0.0, full[2] - 1.0, -2.0), True)
        assert ua.short_up == {} and reach_run(ua, "x", 1) == tuple(full), ua.short_up   # (a higher box hit)
        note_up(ua, "x/char1", full[2], (60.0, 0.0, full[2] - 1.0, -2.0), False)
        assert ua.short_up == {}, ua.short_up   # (within 2 px of the plan: not short)
        note_up(ua, "x/char1", full[2], None, False)
        assert ua.short_up == {}, ua.short_up   # (no box seen: nothing learned)
        # (GTC 4 RYU_OWN: a box 14 px up is a partial one, never a cut; a cut is raised by a miss that reached higher,
        # so a ground boss never stays "above the swing" for the rest of the run)
        note_up(ua, "x/char1", full[2], (60.0, 0.0, hs.UP_TRIM_MIN - 6.0, -2.0), False)
        assert ua.short_up == {}, ua.short_up
        note_up(ua, "x/char1", full[2], (60.0, 0.0, hs.UP_TRIM_MIN + 4.0, -2.0), False)
        assert ua.short_up == {"x/char1": hs.UP_TRIM_MIN + 4.0}, ua.short_up
        ul2 = []
        note_up(ua, "x/char1", hs.UP_TRIM_MIN + 4.0, (60.0, 0.0, full[2] - 10.0, -2.0), False, ul2.append)
        assert ua.short_up == {"x/char1": full[2] - 10.0} and "over the cut" in ul2[0], (ua.short_up, ul2)
        ua.short_up = {}
        # a jump plan reaches JUMP_OVERLAP_PX into the box, not its edge (RYU_OWN: lift 41.9 touched 704..736 by 4.7)
        trj = Track(None)
        for i in range(30):
            trj.add(i / 30.0, 1204.0, 736.0, (1196.0, 704.0, 1212.0, 736.0), 0.0, 0.0)
        rj = (80.0, -30.1, 93.0, -14.6)
        pj = plan({"x": 1118.0, "y": 736.0}, trj, hs_nav.Model(1), rj, 0.205, ("jump",))
        bj = attack_box(pj["S"], 736.0, pj["d"], rj, pj["lift"])
        assert pj["kind"] == "jump" and bj[3] >= 704.0 + JUMP_OVERLAP_PX - 1e-6 and bj[1] <= 736.0, (pj, bj)
        assert pj.get("clear") and not pj.get("drift"), pj   # (nothing in the way: the first spot, standing)
        # RYU_OWN batch 25: his only hurt box 88-120 px up and 16-48 px to the side away from the player, a guard and a
        # touch box over his body. The clear plan takes off outside the touch box, and no live frame of the swing (nor
        # the union box without frames) touches the guard before the hurt box.
        md1 = hs_nav.Model(1)
        hr = (2255.0, 616.0, 2287.0, 648.0)   # (x 2303 facing left: [16,-120,48,-88])
        guard, body = (2290.0, 690.0, 2320.0, 736.0), (2287.0, 680.0, 2325.0, 736.0)   # (low: only a lifted swing clears it)
        trg = Track(None)
        for i in range(30):
            trg.add(i / 30.0, 2303.0, 736.0, hr, 0.0, 0.0, guards=[guard], touch=[body])
        assert trg.side_boxes("guards", 2303.0, 736.0) == [guard], trg.side_boxes("guards", 2303.0, 736.0)
        rr = (60.0, -30.0, 74.0, -15.0)
        mg = {"x": 2400.0, "y": 736.0}
        pg = plan(mg, trg, md1, rr, 0.205, ("jump",))
        assert pg and pg["kind"] == "jump" and pg["clear"], pg
        lift = pg["lift"]
        xs = pg["S"] + (pg["d"] * md1.walk * (pg["T"] - pg["jump"]) if pg.get("drift") else 0.0)
        sw = attack_box(xs, 736.0, pg["d"], rr, lift)
        assert hs.overlaps(sw, hr) and not hs.overlaps(sw, guard), (pg, sw)
        assert not hs.overlaps((pg["S"] - BODY_W, 736.0 - BODY_H, pg["S"] + BODY_W, 736.0), body), pg
        # (live frames: a swing that sweeps down from overhead; its first frame is over the guard when standing close)
        fr3 = [(0.15, -10.0, -70.0, 10.0, -40.0), (0.2, 0.0, -45.0, 60.0, -25.0), (0.25, 20.0, -25.0, 70.0, -5.0)]
        pf = plan(mg, trg, md1, rr, 0.205, ("jump",), frames=fr3)
        assert pf and pf["clear"], pf
        hitf = None
        for f in fr3:   # (the planned jump, frame by frame: the guard never before the hurt box)
            ta = pf["press"] - pf["jump"] + f[0]
            lf = md1.v0 * ta - 0.5 * md1.gravity * ta * ta
            x = pf["S"] + (pf["d"] * md1.walk * ta if pf.get("drift") else 0.0)
            bx = abs_box(f[1:], x, 736.0 - lf, pf["d"])
            assert not hs.overlaps(bx, guard), (pf, f, bx)
            if hs.overlaps(bx, hr):
                hitf = f
                break
        assert hitf is not None and abs(pf["T"] - pf["jump"] - (pf["press"] - pf["jump"] + hitf[0])) < 1e-6, (pf, hitf)
        # (a guard all over the box: no clear plan, the old plan comes back marked clear=False)
        trb = Track(None)
        for i in range(30):
            trb.add(i / 30.0, 2303.0, 736.0, hr, 0.0, 0.0, guards=[(2200.0, 560.0, 2400.0, 736.0)], touch=[])
        pb = plan(mg, trb, md1, rr, 0.205, ("jump",))
        assert pb and pb["kind"] == "jump" and pb["clear"] is False, pb
        # cast_spot: an arc that rises 100 px over 80 px forward reaches the box from a spot on the player's side,
        # never from past the box, and not one whose arc touches the guard first
        arc = [(0.1 * i, 10.0 * i - 6, -12.5 * i - 6, 10.0 * i + 6, -12.5 * i + 6) for i in range(1, 12)]
        sp = cast_spot(arc, {"x": 2400.0, "y": 736.0}, hr, [guard], [body])
        assert sp, sp
        S, dd, ta = sp
        assert dd == -1 and S > 2271.0 and not hs.overlaps((S - BODY_W, 736.0 - BODY_H, S + BODY_W, 736.0), body), sp
        for f in arc:
            bx = abs_box(f[1:], S, 736.0, dd)
            assert not hs.overlaps(bx, guard), (sp, f)
            if hs.overlaps(bx, hr):
                break
        else:
            raise AssertionError(("arc never on the box", sp))
        assert cast_spot(arc, {"x": 2400.0, "y": 736.0}, (2255.0, 300.0, 2287.0, 330.0)) is None   # (too high)
        assert "top 144 px up at 104..116 px out" in arc_note(arc), arc_note(arc)
        game, sn, act, logs = mk(path=lambda t: (520.0 - 40 * t, 256.0))
        game.hurt = 2.0     # (hurt while the plan comes due: no press until it ends, then one swing hits)
        game.write()
        ok, why = intercept(act, sn, "nearest", "x", ("ground",), 15.0, logs.append, md)
        assert ok and "hp 50 -> 38" in why and any("the swing waits" in ln for ln in logs) and \
            not any("miss:" in ln for ln in logs), (why, logs[-6:])
        game, sn, act, logs = mk(path=lambda t: (860.0, 256.0))   # (560 px off: travel first [live AC8b/AC9])
        ok, why = intercept(act, sn, "nearest", "x", ("ground",), 30.0, logs.append, md)
        assert ok and any("travel toward" in ln for ln in logs), (why, logs[-6:])
        # (a roosting flyer far up and 500 px off: travel under it, wait, hit it once it comes down [live AC8c/AC9a])
        game, sn, act, logs = mk(path=lambda t: (860.0, 16.0) if t < 8.0 else (860.0, 250.0))
        ok, why = intercept(act, sn, "nearest", "x", ("ground",), 30.0, logs.append, md)
        assert ok and not any("no route" in ln for ln in logs) and \
            any("travel toward" in ln and "y=16" in ln for ln in logs), (why, logs[-8:])
        # (a roosting bat facing left wakes for a player 32 px behind to 200 px ahead and 0-160 px below, then flies
        # at the player's side and never turns [code: WATER_ARMC02_LEDGES.md 2.6]; woken from under it, it passed
        # before the track had it [live 2026-12-06 21:26 AC8c/AC9a]: wake it from ahead, strike as it comes)
        class Bat:
            def __init__(self, x0=860.0, y0=106.0, v=90.0):
                self.g, self.wake, self.x0, self.y0, self.v = None, None, x0, y0, v

            def __call__(self, t):
                g = self.g
                if self.wake is None and g is not None and -200 <= g.x - self.x0 <= 32 and 0 <= g.y - self.y0 <= 160:
                    self.wake = t
                if self.wake is None or t < self.wake + 0.6:
                    return self.x0, self.y0
                return self.x0 - self.v * (t - self.wake - 0.6), 226.0
        ROOSTS.add("zombi")   # (the sim's one enemy plays the bat)
        bat = Bat()
        game, sn, act, logs = mk(path=bat)
        bat.g, game.zface = game, -1
        game.write()
        ok, why = intercept(act, sn, "nearest", "x", ("ground", "jump"), 30.0, logs.append, md)
        assert ok and any("ahead of" in ln or "from 150 px ahead" in ln for ln in logs) and bat.wake is not None, \
            (why, logs[-8:])
        bat = Bat(v=150.0)   # (missed and gone: never chased)
        game, sn, act, logs = mk(path=bat, x=700.0)
        bat.g, game.zface, game.zhp = game, -1, 50.0
        game.write()
        ok, why = intercept(act, sn, "nearest", "x", (), 8.0, logs.append, md)
        assert not ok and "flew past" in why and not any("travel" in ln for ln in logs), (why, logs[-8:])
        ROOSTS.discard("zombi")
        game, sn, act, logs = mk(path=lambda t: (360.0, 196.0))
        ok, why = intercept(act, sn, "nearest", "x", ("ground",), 3.0, logs.append, md)
        assert not ok and "no plan found" in why, why
        game, sn, act, logs = mk(path=lambda t: (360.0, 196.0))
        ok, why = intercept(act, sn, "nearest", "x", ("ground", "jump"), 10.0, logs.append, md)
        assert ok and "jump" in why, (why, logs[-5:])
        # (RYU_OWN batch 25: each jump swing says which live frames touched the hurt box and the guards)
        assert "clear plan, live frames +" in why and "on hurt box +" in why and "on guard none" in why, why
        ok, why = predict_report(act, sn, "nearest", 2.0, 0.3, logs.append)
        assert ok and "median error 0.0" in why, why
    finally:
        ROWS_OVERRIDE.clear()
        LEARN = True
    print("act selftest ok (costs, effects, walker/jumper/sine/patrol tracks, ground/jump/dive plans, chest, item, "
          "auto-heal, attacks, cast, Dual Crush, intercepts)")
