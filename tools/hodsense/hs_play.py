"""hodsense part 15: autoplay. A generic agent that plays a stage to its end by itself: explore, find the boss area,
travel there fighting or avoiding enemies, heal, recover from deaths and stuck spots, fight the boss, stop with a
report. Nothing in it is about one stage or one boss (design: work/hodsense_1206/AUTOPLAY_DESIGN.md).

  hodsense.py play [--until clear|boss|boss_dead|explored|room:N] [--minutes M] [--deaths N] [--heal-below PCT]
                   [--report FILE] [--no-learn] [--data DIR]      play from where the player stands
                   [--snap EVENT] [--at EVENT=COMMAND]   folded feature checks (KITS.md "Folded kits"): a snapshot or
                   one hodsense command at start | room[:N] | boss | boss_dead | kill[:NAME] | death | every:S | end
  hodsense.py play --stage [--data DIR]     what it knows of this stage: rooms, links, boss area and why, learned data
  hodsense.py play --sim [--until ..]       the same agent in the built-in room simulator (offline demo)
  hodsense.py --selftest play               offline tests (stage knowledge, agent, combat, boss learning, timer)
  Kit step: {"hs": "play --until clear --minutes 25 --deaths 3 --report play.json"}
  Exit: 0 = the --until condition was met (PASS), 1 = FAIL (stage over, not in a stage), 2 = gave up inside its limits
  (time, deaths, nothing reachable left); the report says why and what was tried.

Each decision (one bounded action, 0.5-10 s) re-checks, in order: the --until condition; stage over; a death
(recover: wait for a respawn, learn what a death does); healing (the equipped consumable, hs_act.use_item); the boss
(when it is in sight or the player is in the boss area); an enemy worth killing (combat policy); travel one room
along the route to the boss area (timer-aware route); else explore the nearest unvisited reachable room; else give
up. Travel is hs_nav's planner and driver (its dodge, block, hop, warps and walls), with a per-tick hook that can
interrupt it for an enemy, the boss, a heal or a death. Stuck: no progress on a room link twice -> back-dash and jump,
then the link is blocked for this run (and remembered).

Learning (hs_stage.Memory, data/stages.json): enemy contact damage and damage dealt per swing (per enemy name), kill
times, link travel times, blocked links, death spots and what a death did, boss danger maps and fight times (per boss
name). Boss danger maps: every tick of a fight the boss side's attack boxes are binned (16 px) relative to the boss
and its facing; hits taken add weight where the player stood. A fight picks a strike spot in reach of the boss with
the lowest learned danger (plus hazard cells of the room), or retreats to the safest spot while the danger is high.
Optional per-boss notes (data/bosses/<name>.json: {"avoid": [[dx0, dx1]], "prefer": [dx]}, dx in px in front of the
boss) are read if present, never needed.

Facts and guesses: [code] the boss byte +0xEC (hs_stage); [game] HP/MP, the stage clock, enemy HP and boxes (parts
1-6); [guess] what a death does in single player (respawn, skeleton or stage over: the agent waits and records
which), the clock's penalty field, base-game boss bytes (falls back to placement names)."""
import json
import math
import os
import re
import tempfile
import time

import hodsense as hs
import hs_stage

BOSS_AI_READS = {"fafni": (0xF3A4, 0xF3B0),   # (base name: (state word, mode word) [code BOSS_STAGE_DEPENDENCIES.md §4])
                 "last": (0xF3A4, 0xF4E8),    # Menace: think 8229F598 switches on +0xF3A4 (0..22); +0xF4E8 = his last move choice (decision 822A67D0)
                 "dra3": (0xF3A4, 0xF3B0),    # Dracula 3rd form: state +0xF3A4 (3 trap, 6 grab, 7/8 big attacks, 10 pillar), ai_copies/x1dr00.md
                 "brau": (0xF3A4, 0xF3A8)}    # Brauner: think 8226A990 switches on +0xF3A4 (0..7); +0xF3A8 sub-step ((0, 2) = intro waiting for the player)
# A boss's further words, kept per frame in its enemy dict ("extra") and printed in folded snapshots (`snap ...` lines):
# base name: ((label, offset, type u8|s32|f32), ...). Types from the guest code's own loads/stores.
BOSS_EXTRA_READS = {"last": (   # Menace (work/live_checks_1206/menace_analysis/NOTES.md; recomp .4/.5 accesses)
    ("intro", 0xF760, "u8"),    # 1 once his intro finished (stb/lbz)
    ("step", 0xF770, "s32"),    # intro step 0..5 (stw/lwz)
    ("state", 0xF3A4, "s32"),   # the think's move switch (8229F598); +0xF4A4 was a wrong guess (BRC-M run 4)
    ("tx", 0xF414, "f32"),      # target point x, y (lfs/stfs)
    ("ty", 0xF418, "f32"),
    ("deft", 0xF76C, "s32"),    # 1 while the intro sets the default target (stw)
    ("floor", 0xF762, "u8"),    # player inside his floor band rect (stb/lbz)
    ("ledge", 0xF763, "u8"),    # player inside the left ledge rect (stb/lbz)
    ("pick", 0xF4E8, "s32"))}   # his move choice (stw; also ai[1])


def boss_extra(mem, obj, base):
    """A boss's BOSS_EXTRA_READS words as {label: value} (None for a boss with none)."""
    rd = BOSS_EXTRA_READS.get(base)
    if not rd:
        return None
    return {lb: getattr(mem, ty)(obj + off) for lb, off, ty in rd}
SWITCH_KINDS = ("switch", "attackSwitch", "footSwitch", "searchSwitch")   # (GIMMICK_NAV.md "Switches")

UNTIL = ("clear", "boss", "boss_dead", "explored", "time")
BLOCKED_RUNS = 5   # (runs a learned blocked room link stays blocked before it is tried again)
_NAV_VER = []


def nav_version():
    """A short hash of the nav code (hs_nav.py, hs_ride.py): a learned blocked link from other nav code is tried again
    [GD 2026-12-08 00:10: link 42 -> 41 stayed blocked from earlier runs after f924a5a0 made it plannable]."""
    if not _NAV_VER:
        import hashlib
        h = hashlib.md5()
        for n in ("hs_nav.py", "hs_ride.py"):
            try:
                with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), n), "rb") as f:
                    h.update(f.read())
            except OSError:
                h.update(n.encode())
        _NAV_VER.append(h.hexdigest()[:8])
    return _NAV_VER[0]


def learned_blocked(bl, runs, ver):
    """The learned blocked links still in force: [a, b, nav version, run no.] entries made by this nav version within
    the last BLOCKED_RUNS runs. Older [a, b] entries carry no version, so they are tried again."""
    out = set()
    for e in bl:
        if isinstance(e, list) and len(e) >= 4 and e[2] == ver and isinstance(e[3], int) and 0 <= runs - e[3] < BLOCKED_RUNS:
            out.add((e[0], e[1]))
    return out
BOSS_EST = 90.0          # (s a boss fight is assumed to take before one was timed)
WALK = 90.0              # (px/s: walk speed for room-to-room estimates [code+game, hs_nav MODEL])
TRAVEL_SLACK = 1.4       # (route length over straight distance, before travel times are learned)
BODY_TRACK_S = 0.5      # (s of boss x samples its walking speed is measured over)
NO_SWING = ("gone", "no plan found", "stalled", "stuck", "timeout", "died", "no live enemy",
            "clear of its guards now")   # (strike results
#                                         with no swing at the boss: not logged as a miss in swing_log)
MISS_STEP_N = 4          # (boss swings in a row with "attack box seen, no overlap" and 0 damage before the strike
MISS_STEP_PX = 12.0      #  stands closer: MISS_STEP_PX more per miss from the Nth on, until any damage; hs.stand_gap
#                           keeps MISS_STEP_MIN_GAP to the hurt edge [game 2026-12-07 BRC-M: a bad learned reach left
#                           Soma ~16 px short of a dormant Menace for all 65 swings])
MISS_STEP_MAX = 60.0     # (px: the most the miss step stands closer [BA7 2026-12-07 22:15: 42 misses under Dracula's head,
#                           out of every ground swing, grew it to 468 px; standing closer never reaches a head up high])
CLOSE_MISS_DX = 24.0     # (px: a no-overlap 0-damage swing from this near the boss's x is a close miss: the player
CLOSE_MISS_N = 2         #  stands on top of it, its narrow box behind the weapon box's near edge. CLOSE_MISS_N in a
BACK_STEP_PX = 16.0      #  row: the next strikes stand BACK_STEP_PX farther (hs.stand_gap, closer < 0) until damage or
#                           a miss from farther off [GTC 4 batch 11 RYU_OWN: 12 such misses at dx -23..+18 while the
#                           miss step stood 12-60 px closer; Ryukotsuki's hurt box is 16 px wide])
AIR_READS, AIR_READ_GAP = 5, 3 / 60.0   # (LiveBody.air_target: reads, s apart (~0.2 s in all), in which every hurt
#                                         record must be up high; a ground read ends it at once)
BOXES_PER_FLAGS = 4   # (boxes_seen: keys of one record kind kept past its 60-key cap)
NO_OVERLAP = "seen, no overlap"   # (Actor.strike's "attack box seen, no overlap": the swing showed, short of the box)
BODY_VX_MAX = 200.0     # (px/s: a faster x change in the window is a jump or dash, not a walk)
BODY_AHEAD_S = (0.3, 0.6, 1.0)   # (s ahead its contact boxes are moved to, as dangers where it walks next)
DEF_CONTACT = 8.0        # (% of max HP an unknown enemy takes per contact)
DEF_DEALT = 10.0         # (HP an unknown enemy loses per swing, before it was learned)
SWING_S = 0.5
CHEST_TRIES = 3          # (--until clear: tries to open a shown boss chest before it is given up)
RESULT_WAIT_S = 30.0     # (--until clear after a clear: the result book can read "menu" while it opens: AB4 live 2026-12-07)
VIA_TRIES = 3            # (--via: travel tries to one waypoint before it is given up)
HUNT_TIME = False       # (play --hunt: --until time also hunts the enemies left once nothing is left to explore; set by cmd)
HUNT_TRIES = 4           # (--until clear with no boss: failed kill tries before an enemy left is given up)
HUNT_BUDGET = 30.0       # (s of striking per hunt try: a hunted enemy is fought at any cost, unlike engage's)
HUNT_AIR_TRIES = 4       # (misses of body.hunt_air in one hunt try, within HUNT_BUDGET: a high flyer [AB4 2026-12-06])
HUNT_END_WAIT = 30.0     # (s held once no enemy is left, for the stage's end [guess: as the boss's 20 s])
# Respawning enemies (user 2026-12-08: "deprioritize killing respawning enemies"): an enemy first seen within
# RESPAWN_NEAR px of where one of its name was killed in the same room came back, and so will the next one. It is
# fought only when it closes in on the player within RESPAWN_FIGHT_DX (a standing one is passed: travel hops it),
# never hunted for --until clear (--until time --hunt still hunts it),
# and its spot is kept in the stage memory (stages.json "respawns") for later runs (not with --no-learn).
RESPAWN_NEAR = 96.0
RESPAWN_FIGHT_DX = 48.0
RESPAWN_FIGHT_AFTER_FAIL = 30.0   # (s after a failed or stalled travel in which respawning enemies are fought as any
#                                   other: one nav can't hop must not block the link [review 2026-12-08])
NAN = float("nan")
# Crowds and low HP away from a boss (T-sense-hunt-crowd; live limits_folded 2026-12-07: among 100 stacked
# DLL_FCfranc each swing took 2-16 HP off several Creatures while E1, the target, read 498 -> 498, so 8 "misses" left it;
# contact hits went on (303 -> 215 -> 39 HP at 10 / 20 s) and the player died at 22 s, never backing off).
CROWD_N, CROWD_PX = 3, 48.0  # (enemies within CROWD_PX of the player (x; 64 px in y): inside a crowd)
CROWD_RETREAT_PCT = 60.0     # (HP % under which a fight inside a crowd is left: back off to a spot away from it)
RETREAT_PCT = 35.0           # (HP % under which, with no heal to use, no fight in a crowd is started: back off or wait)
LOW_HOLD_S = 20.0            # (s of that avoiding per low spell; then it fights on: HP does not come back by waiting)
BACKOFF_GAP = 120.0          # (px a back-off spot keeps from every enemy on its floor band)
BACKOFF_MAX = 480.0          # (px from the player a back-off spot may be)


def fin(*v):
    """Finite numbers (ints too), as hs.fin."""
    return all(isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x) for x in v)


def pct(a, b):
    return 100.0 * a / b if fin(a, b) and b > 0 else float("nan")


def miss_step_px(run, n=MISS_STEP_N, px=MISS_STEP_PX):
    """px a boss strike stands closer after run swings in a row that showed the attack box short of the boss (0
    damage): none before n, then px more per miss (the strike keeps hs.MISS_STEP_MIN_GAP to the hurt edge)."""
    return 0.0 if run < n else min(MISS_STEP_MAX, px * (run - n + 1))


def boxes_overlap(a, b):
    return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]


def body_box(x, y, hw=8.0, h=40.0):
    return (x - hw, y - h, x + hw, y)


# Weak points (T-sense-boss-weak-points; user 2026-12-07: on a flat floor Soma only does 1 damage to Menace, his left
# knee, heart and face are hit from platforms; game 2026-12-07 brc_m1: ~20 hurt records 0x40020009/0x40020008 spread
# over ~370 x 300 px, 3 of 17 swings dealt 1, the rest 0). A boss with PART_MIN or more hurt parts is struck one part at
# a time: parts are keyed by their centre relative to the boss (x mirrored to its facing, PART_BIN px bins); each part
# is tried PART_TRY swings (from a stand spot whose ground swing reaches that part's height, e.g. a platform), then the
# part with the most damage per swing is kept (learned per boss in stages.json "parts": {key: [swings, dealt]}).
# Which part takes more damage is learned from the HP read, not known from the code [guess: per-part damage factors].
PART_BIN = 48.0
PART_MIN = 2
PART_TRY = 2
PART_WEAK = 2.0          # (a part dealing this many times the least damage per swing (and > 1.5 HP) ends exploring)
PART_EXPLORE = 40        # (boss swings in one fight after which no further part is tried: the best one is kept)
PART_NEAR = 96.0       # (px: a part key matched to the nearest hurt record centre within this, as parts animate)
SWING_BAND = (48.0, 0.0)   # (ground swing's (up, down) above the feet before reach_of is read: MOVES["x"])
HIGH_SPOT_PX = 16.0        # (Agent.high_part: ledge spots within this of the guard-clear stand x are its strike spots)
HIGH_AVOID_GROW = (16.0, 4.0)   # (px x / y the boss's touch boxes grow for the walk to the ledge: Agent.body_avoid)
HIGH_WALK_S = 14.0         # (s for that walk: over his head on a high ledge and down on his front takes ~7 s)
HIGH_FAILS, HIGH_PAUSE = 3, 3   # (walks to a ledge failed in a row -> rounds of the air rules before the ledge again)
TOUCH_NEAR_PX = 96.0       # (attack records nearer his x than this are his body's: hs_act.TOUCH_NEAR_PX)


def part_rel(face, bx, by, box):
    """A box's centre relative to the boss at (bx, by), x mirrored to its facing."""
    return (((box[0] + box[2]) / 2.0 - bx) * (face or 1), (box[1] + box[3]) / 2.0 - by)


def part_key(face, bx, by, box):
    cx, cy = part_rel(face, bx, by, box)
    return "%d,%d" % (int(math.floor(cx / PART_BIN)), int(math.floor(cy / PART_BIN)))


def boss_parts(boss):
    """{key: absolute box} of a boss's hurt records (snap_of "recs"); boxes with one key are joined."""
    out = {}
    for role, _fl, b in boss.get("recs") or ():
        if role != "hurt" or not b:
            continue
        k = part_key(boss.get("face"), boss["x"], boss["y"], b)
        o = out.get(k)
        out[k] = tuple(b) if o is None else (min(o[0], b[0]), min(o[1], b[1]), max(o[2], b[2]), max(o[3], b[3]))
    return out


def part_aim(key):
    """fn(entity) -> the entity's hurt record box nearest the part key's bin centre (within PART_NEAR), or None: what
    hs.Actor.strike aims at (hs.aimed_box)."""
    i, j = (int(v) for v in key.split(","))
    want = ((i + 0.5) * PART_BIN, (j + 0.5) * PART_BIN)

    def aim(e):
        best = None
        for r in e.get("boxes") or ():
            if r.get("role") != "hurt" or not r.get("box"):
                continue
            cx, cy = part_rel(e.get("face"), e["x"], e["y"], r["box"])
            d = math.hypot(cx - want[0], cy - want[1])
            if d <= PART_NEAR and (best is None or d < best[0]):
                best = (d, tuple(r["box"]))
        return best[1] if best else None
    return aim


def part_spot(s, part, reach, band):
    """A stand spot from which the ground swing reaches part: its band (feet - up .. feet - down) meets the part's
    height, and the part's near side is 2 .. max(8, 0.8 reach) px away (not standing under it)."""
    up, down = band
    if not (part[3] >= s[1] - up + 4 and part[1] - 4 < s[1] - down):   # (as LiveBody.air_target: not above the swing)
        return False
    gap = part[0] - s[0] if s[0] < part[0] else s[0] - part[2] if s[0] > part[2] else -1.0
    return 2.0 <= gap <= max(8.0, reach * 0.8)


# ------------------------------------------------------------------------------------------------- boss learning
class BossLearner:
    """Where the boss's attacks land, relative to the boss (x mirrored so + is in front of it), from boxes and hits."""

    BIN = 16.0

    def __init__(self, rec, enabled=True, notes=None):
        self.rec, self.on, self.notes = rec, enabled, notes or {}
        self.bins = rec["bins"]

    def rel(self, b, x, y):
        return ((x - b["x"]) * (b.get("face") or 1), y - b["y"])

    def _keys(self, b, box):
        f = b.get("face") or 1
        xs = sorted(((box[0] - b["x"]) * f, (box[2] - b["x"]) * f))
        y0, y1 = box[1] - b["y"], box[3] - b["y"]
        out = []
        for i in range(int(math.floor(xs[0] / self.BIN)), int(math.floor((xs[1] - 0.01) / self.BIN)) + 1):
            for j in range(int(math.floor(y0 / self.BIN)), int(math.floor((y1 - 0.01) / self.BIN)) + 1):
                out.append("%d,%d" % (i, j))
        return out

    def observe(self, b, attacks):
        if not self.on:
            return
        self.rec["ticks"] += 1
        seen = set()
        for a in attacks:
            bx = a["box"]
            if abs((bx[0] + bx[2]) / 2 - b["x"]) > 480 or (a.get("kind") == "contact" and a.get("who") != b.get("tag")):
                continue
            seen.update(self._keys(b, bx))
        for k in seen:
            self.bins[k] = self.bins.get(k, 0) + 1

    def hit(self, b, me, dmg):
        if self.on:
            dx, dy = self.rel(b, me["x"], me["y"])
            hs_stage.keep(self.rec["hits"], [round(dx), round(dy), round(dmg, 1)], 60)

    def danger(self, b, x, y, now_boxes=()):
        """Learned chance per tick that an attack covers the body at (x, y), plus hits taken near there, plus any
        attack box covering it right now (5)."""
        d = 0.0
        box = body_box(x, y)
        if self.on and self.rec["ticks"]:
            for k in self._keys(b, box):
                d = max(d, self.bins.get(k, 0) / float(self.rec["ticks"]))
            dx, dy = self.rel(b, x, y)
            near = sum(1 for h in self.rec["hits"] if abs(h[0] - dx) <= 20 and abs(h[1] - dy) <= 32)
            d += min(1.5, 0.25 * near)
        dx = (x - b["x"]) * (b.get("face") or 1)
        for a0, a1 in self.notes.get("avoid", []):
            if a0 <= dx <= a1:
                d += 1.0
        if any(boxes_overlap(box, a["box"]) for a in now_boxes):
            d += 5.0
        return d

    def one_hit(self):
        """The learned damage of one boss hit (the mean of the hits taken), or nan when none was taken yet."""
        d = [h[2] for h in self.rec["hits"] if len(h) > 2 and fin(h[2]) and h[2] > 0]
        return sum(d) / len(d) if d else float("nan")

    def path_danger(self, b, x0, s, now_boxes=(), stalls=(), careful=False):
        """5 when an attack box live now covers the way from x0 to the spot s (16 px samples at the spot's height,
        the spot itself left out), plus 5 for each place where a walk stalled this fight between them [game
        2026-12-06 PL3: a static Astarte box between the player and the spot kept nav dodging "stop" until the boss
        killed the player]. Learned zones on the way count only when careful (one more hit ends the run): walking
        through one is brief, and counting them always kept the agent from closing in (selftest: twice the hits)."""
        if x0 is None or not fin(x0) or abs(s[0] - x0) < 16:
            return 0.0
        d, step = 0.0, 16.0 if s[0] > x0 else -16.0
        x = x0 + step
        ahead = [a for a in now_boxes if not boxes_overlap(body_box(x0, s[1]), a["box"])]   # (a box on the player
        while abs(s[0] - x) >= 16 and d < 5.0:                                             # now is left, not in the way)
            if any(boxes_overlap(body_box(x, s[1]), a["box"]) for a in ahead):
                d = 5.0
            elif careful:
                d = max(d, self.danger(b, x, s[1]))
            x += step
        sg = 1.0 if s[0] > x0 else -1.0   # (only stalls ahead of the player toward the spot: walking away is free)
        return d + sum(5.0 for sx in stalls if 0 < (sx - x0) * sg <= abs(s[0] - x0) + 8)

    def pick(self, b, spots, reach, hazards=(), now_boxes=(), hw=None, me=None, stalls=(), limit=0.25,
             careful=False, part=None, band=SWING_BAND, fit=None):
        """-> (spot, danger, "strike"|"retreat"). spots: [(x, y)] in the arena; me: the player (the path to a spot
        counts); stalls: x where a walk to a spot stalled this fight; careful: learned zones on the way count too;
        part: one hurt part's box: strike spots are those whose ground swing (band) reaches it (part_spot);
        fit: fn(spot) -> bool, the strike spots instead (Agent.high_part's ledge spots)."""
        if not spots:
            return None, 0.0, "strike"
        hw = hw if hw is not None else b.get("hw", 16.0)
        x0 = me["x"] if me else None

        def cost(s):
            hz = sum(1.0 for h in hazards if abs(h[0] - s[0]) < 16 and abs(h[1] - s[1]) < 40)
            return max(self.danger(b, s[0], s[1], now_boxes), self.path_danger(b, x0, s, now_boxes, stalls, careful)) + hz

        def pref(s):
            dx = (s[0] - b["x"]) * (b.get("face") or 1)
            return 0 if not self.notes.get("prefer") else min(abs(dx - p) for p in self.notes["prefer"]) / 200.0
        strike = [s for s in spots if fit(s)] if fit else \
            [s for s in spots if part_spot(s, part, reach, band)] if part else [
            s for s in spots if hw + 2 <= abs(s[0] - b["x"]) <= hw + max(8.0, reach * 0.8) and abs(s[1] - b["y"]) <= 96]
        self.best_strike = None
        if strike:
            s = min(strike, key=lambda s: (round(cost(s) + pref(s), 2), abs(s[0] - b["x"])))
            c = cost(s)
            self.best_strike = s   # (a forced strike goes here, not straight at the boss)
            if any("ahead" in a for a in now_boxes):   # (by the boxes live now: a walking boss's body ahead covers
                real = [a for a in now_boxes if "ahead" not in a]   # every strike spot [review 2026-12-06])
                self.best_strike = min(strike, key=lambda s: (round(max(
                    self.danger(b, s[0], s[1], real), self.path_danger(b, x0, s, real, stalls, careful)) + pref(s), 2),
                    -abs(s[0] - b["x"])))
            if c < limit:
                return s, c, "strike"
        safe = min(spots, key=lambda s: (round(cost(s), 2), abs(abs(s[0] - b["x"]) - hw - reach)))
        return safe, cost(safe), "retreat"


# ------------------------------------------------------------------------------------------------- the agent
HOOK_EVENTS = ("start", "room", "boss", "boss_dead", "kill", "death", "every", "end")
HOOK_NOT = ("play", "run")   # (hook commands that may not nest in a play run)
HOOK_NOW = ("status", "music", "ctrl", "mem", "banks", "scene")   # (`read` kinds cheap enough to run on the event's tick)
# (not kill / death / boss_dead: what follows them, like a boss music fade, may not have begun on that tick)
HOOK_NOW_ON = ("start", "room", "boss", "every")


def hook_now(name, argv):
    """Whether a hook command runs on the event's tick (else it waits for the next decision boundary): a cheap `read`,
    and at a room entry a picture (`overlay`, `burst --bg`; no pad), which would otherwise show a later room."""
    if argv[0] == "read":
        return name in HOOK_NOW_ON and len(argv) > 1 and argv[1] in HOOK_NOW
    return name == "room" and (argv[0] == "overlay" or (argv[0] == "burst" and "--bg" in argv))


HOOK_MAX = 40                # (hook commands one run may start: a `kill` hook on a busy stage stays bounded)
# Committing to a target (T-sense-hunt-commit, live AB-2 2026-12-07: two stock Skeletons that hop back and throw bones
# from range; every kill try left after 2 misses in ~2.2 s, the 8 s cool-down sent the agent to the other one and
# back, 0 of 2 killed in 130 s, "avoided 23"): a kill or hunt keeps striking the same target until it dies, its budget
# ends, or it is out of reach (COMMIT_UNREACH strike results in a row), not after 2 misses.
COMMIT_S = 20.0              # (s a cheap enemy engage picked is fought for, when the timer does not press)
COMMIT_MISSES = 8            # (missed ground swings before a committed kill try leaves)
COMMIT_UNREACH = 2           # (strike results in a row saying the target cannot be reached: leave at once)
OUT_OF_REACH = ("wall ", "hazard ahead", "never came into reach", "no live enemy", "no route", "no room at")
# A boss whose hurt box is only a guess (T-sense-flying-boss-strike, live AB-4 2026-12-07: a bat boss at y=650 over a
# floor at 736; 3 min of "strike from x=200 ... hurt box from guess, attack box seen, no overlap", 0 damage): after
# GUESS_MISSES such swings in a row the next round re-plans (body.hunt_air: under its current x, the jump plan, a
# reach hop, the B slot), and every strike spot that drew one is left out (by its dx to the boss) so the strike varies.
GUESS_MISSES = 2
# The air try's danger gate (T-sense-boss-air-gate, live BA7 2026-12-07 22:15: 111 ground swings under Dracula form 1, his
# head out of every ground swing, and the re-plan ran twice: the danger was read only right under him, where his own body
# box 40000001 covers the floor, and the learned danger there stayed >= 1.0). The danger is the least of under it and
# AIR_SIDE_PX either side (hunt_air stands within 48 px of its x; intercept picks its own take-off), and from GUESS_FORCE
# guess misses in a row the air try runs whatever the danger. An air miss at a boss still above the ground swing keeps the
# count at GUESS_MISSES - 1: one ground swing from another spot, then the air again.
AIR_SIDE_PX = 48.0
GUESS_FORCE = 4
STALL_PUSH = 2   # (boss walks stalled by stop dodges in a row with no hit taken since: the next round strikes, the
#                  strike walking in without nav's dodges [game 2026-12-07 MB8: 294 rounds of "walk to x=1112 stalled
#                  at x=1075" before a 2-HP Puppet Master copy, dodge predicting a hit that never came; 0 swings])
GUESS_SPOT_PX = 12.0         # (a strike spot within this of a guess-miss spot's dx to the boss is left out)
GUESS_TXT = ("hurt box from guess", "no overlap")
# A boss that vanished without dying (T-sense-ab4-bat-inert, live AB-4 2026-12-07: DLL_FCbat left its home room, hid itself
# and stopped; its object stayed, no hurt record, x/y fixed for 3 min of swings at the guessed box): INERT_SWINGS strikes in
# a row at a guessed hurt box, 0 damage, the boss not moved more than INERT_PX over at least INERT_S s -> the run ends
# GAVE UP "boss inert (vanished)" instead of swinging until the time limit. A boss that has shown no hurt record yet this
# fight may be in an intro (T-sense-dracula-intro-not-inert, live BRC-D 2026-12-07: Dracula seated, 6 swings in 9 s):
# it gets INERT_UNSEEN_S instead (his intro is about 8 s [x1dr00.md, not timed live]).
INERT_S = 2.0
INERT_UNSEEN_S = 30.0
INERT_SWINGS = 6
INERT_PX = 4.0


class MeterRec:
    """`play --meter HZ` (T-sense-hook-meter): the game's sound meter sampled in a thread for the whole run, printed at
    the end as one line `  meter {"hz":H,"t":[s..],"p":[peak..]}` (t = seconds from the start of the run); hs_run's
    meter_series(lines) returns it as the {t, p} a `meter` step gives, for bursts(). sample() -> peak (0..1)."""

    def __init__(self, hz, sample=None, pid=None, clock=time.time):
        self.hz, self.pid, self.clock, self.sample = float(hz), pid, clock, sample
        self.t, self.p, self._stop, self._th, self._ref = [], [], False, None, 0.0

    def _loop(self):
        sample = self.sample
        meter = None
        if sample is None:   # (the COM meter is made in this thread: CoInitializeEx is per thread)
            import hs_sound
            meter = hs_sound.Meter()

            def sample():
                p = meter.peak(self.pid)
                if p == 0.0 and self.clock() - self._ref >= 1.0:   # (a session that appeared later; at most 1 a second)
                    meter.refresh()
                    self._ref = self.clock()
                return p
        t0 = self.clock()
        while not self._stop:
            try:
                p = float(sample())
            except Exception:
                p = 0.0
            self.t.append(round(self.clock() - t0, 3))
            self.p.append(round(p, 4))
            time.sleep(1.0 / self.hz)

    def start(self):
        import threading
        self._th = threading.Thread(target=self._loop, daemon=True)
        self._th.start()
        return self

    def stop(self):
        self._stop = True
        if self._th:
            self._th.join(2.0)
        return dict(hz=self.hz, t=self.t, p=self.p)

    @staticmethod
    def line(d):
        return "  meter " + json.dumps(d, separators=(",", ":"))


def parse_event(spec):
    """'room:3' -> ('room', '3'). start | room[:N] | boss | boss_dead | kill[:NAME] | death | every:S | end."""
    name, _, arg = str(spec).partition(":")
    if name not in HOOK_EVENTS:
        raise SystemExit("play hook event %r: one of %s (room:N, kill:NAME, every:S)" % (spec, ", ".join(HOOK_EVENTS)))
    if name == "every":
        try:
            if float(arg) < 1.0:
                raise ValueError
        except ValueError:
            raise SystemExit("play hook event %r: every:S needs S >= 1 (seconds)" % spec)
    elif name == "room" and arg and not arg.isdigit():
        raise SystemExit("play hook event %r: room:N with a room number" % spec)
    elif arg and name not in ("room", "kill"):
        raise SystemExit("play hook event %r: %s takes no argument" % (spec, name))
    return name, arg


def parse_at(spec):
    """'EVENT=hodsense command' -> ((name, arg), argv)."""
    import shlex
    ev, sep, c = str(spec).partition("=")
    argv = shlex.split(c) if sep else []
    if not argv:
        raise SystemExit("play --at %r: EVENT=COMMAND (a hodsense command line)" % spec)
    if argv[0] in HOOK_NOT:
        raise SystemExit("play --at %r: %s cannot run inside a play run" % (spec, argv[0]))
    return parse_event(ev.strip()), argv


def snap_dict(ev, t, s):
    """A compact snapshot of one frame for a folded check's expects (KITS.md "Folded kits")."""
    me = s.get("me") or {}
    r = lambda v: round(v, 1) if isinstance(v, float) and fin(v) else (None if isinstance(v, float) else v)
    en = lambda e: dict({k: r(e.get(k)) for k in ("tag", "name", "hp", "hpmax", "boss", "room", "x", "y")},
                        **({"extra": {k: r(v) for k, v in e["extra"].items()}} if e.get("extra") else {}))
    return dict(event=ev, t=round(t, 1), wall=round(time.time(), 2), kind=s.get("kind"), room=me.get("room"),
                me={k: r(me.get(k)) for k in ("x", "y", "hp", "hpmax", "mp", "mpmax")} if me else None,
                enemies=[en(e) for e in s.get("enemies", [])][:24],
                clock=[r(s.get("elapsed")), r(s.get("limit"))])


class Hooks:
    """Feature checks folded into a play run: at an event, a snapshot (`--snap EVENT`) and/or one hodsense command
    (`--at EVENT=COMMAND`, e.g. `overlay ab2_boss --scale 0.5`, `act use-item potion`, `read status`). Snapshots are
    taken on the tick the event is seen (cheap, from the frame already read), and so is a `read KIND` of HOOK_NOW (a
    memory read; no pad) at a HOOK_NOW_ON event and an `overlay` / `burst --bg` at a room entry (hook_now); other commands
    (and any listed after one of them for the same event) are queued and run between two decisions, never inside travel
    or a swing, with the pad released first. Each event fires once per occurrence: a
    room on its first entry, a boss on its first sight, a kill and a death each time, every:S every S seconds, start
    and end once. Every result is printed (`  snap EV {json}`, `  hook EV: cmd -> rc N: last line`) and kept in the
    report (`snaps`, `hooks`); hs_run's expects read the lines with snaps(r, ev) / snap(r, ev) / hook_out(r, ev)."""

    def __init__(self, snaps=(), ats=(), run_cmd=None, log=print):
        self.snaps = [parse_event(x) for x in snaps]
        self.ats = [parse_at(x) for x in ats]
        self.run_cmd, self.log = run_cmd, log
        self.queue, self.taken, self.ran = [], [], []
        self.every = {}   # (S: the next time every:S fires)
        self.started = 0

    def __bool__(self):
        return bool(self.snaps or self.ats)

    @staticmethod
    def match(spec, name, arg):
        return spec[0] == name and (not spec[1] or spec[1] == arg)   # (every:S always names its S)

    def fire(self, name, arg, s, t):
        ev = "%s:%s" % (name, arg) if arg else name
        if any(self.match(sp, name, arg) for sp in self.snaps):
            d = snap_dict(ev, t, s)
            self.taken.append(d)
            self.log("  snap %s %s" % (ev, json.dumps(d, separators=(",", ":"))))
        queued = False
        for sp, argv in self.ats:
            if self.match(sp, name, arg):
                if not queued and hook_now(name, argv):
                    self._run(ev, argv, t)
                else:
                    queued = True
                    if name == "every" and (ev, argv) in self.queue:
                        # (an every:S run still waiting for a decision boundary absorbs the later firings: one run per
                        # instant, never a burst of identical held-back reads when a long hunt or travel ends; GTC 4
                        # batch 9: 8 reads of one moment looked like samples over time)
                        continue
                    self.queue.append((ev, argv))

    def tick(self, s, t):
        """every:S events (called on decision boundaries and ticks)."""
        for sp in self.snaps + [a[0] for a in self.ats]:
            if sp[0] == "every":
                p = float(sp[1])
                nxt = self.every.setdefault(sp[1], p)
                if t >= nxt:
                    self.every[sp[1]] = t + p
                    self.fire("every", sp[1], s, t)

    def drain(self, t, release=None):
        """Run the queued commands (between decisions). True when one ran (the caller reads the stage again)."""
        ran = False
        while self.queue:
            ev, argv = self.queue.pop(0)
            ran = self._run(ev, argv, t, release) or ran
        return ran

    def _run(self, ev, argv, t, release=None):
        """One hook command: run it, keep and print its result. False when over HOOK_MAX."""
        if self.started >= HOOK_MAX and ev != "end":   # (the end hook always runs)
            self.ran.append(dict(event=ev, cmd=" ".join(argv), t=round(t, 1), rc=None, out=["over HOOK_MAX"]))
            self.log("  hook %s: %s -> skipped (more than %d hook commands)" % (ev, " ".join(argv), HOOK_MAX))
            return False
        self.started += 1
        if self.run_cmd is None:
            rc, out = None, ["not run (no game)"]
        else:
            try:
                if release:
                    release()
                rc, out = self.run_cmd(argv)
            except Exception as e:   # (a hook command's crash is its own result, never the play run's)
                rc, out = 1, ["%s: %s" % (type(e).__name__, e)]
        self.ran.append(dict(event=ev, cmd=" ".join(argv), t=round(t, 1), rc=rc, out=out[-12:]))
        self.log("  hook %s: %s -> rc %s: %s" % (ev, " ".join(argv), rc, out[-1] if out else ""))
        return True


GONE_REASON = "game memory unreadable"   # (the verdict's words for a gone game; hs_run reads them)
GONE_S = 3.0   # (unreadable this long: the game closed or crashed)

class Agent:
    """The goal loop over a Body (LiveBody in the game, SimBody offline)."""

    def __init__(self, body, stage, memory, until="clear", minutes=30.0, deaths=3, heal_below=40.0, learn=True,
                 log=print, boss_notes=None, hooks=None, shots=None, via=None, no_fight=False):
        # (no_fight, `play --no-fight`: never strike and never pick a fight - no kill, hunt or boss goal, no engage or
        # boss interrupt, no back-off; the route only, with stuck recovery as always. The live body walks with no
        # dodges as well (LiveBody.no_fight): hits are taken (setup keep_alive keeps the player alive) and carry it on)
        self.no_fight = bool(no_fight)
        self.hooks = hooks if hooks is not None else Hooks()
        self.chest_tries, self.chest_at = {}, -1e9   # (--until clear's boss chest: tries a tag, last look)
        self.dropped = set()   # (boss-flagged tags left over once the boss chest shows: Dracula's inert controller)
        self.chest_ok = False   # (a boss chest the clear made appear was opened: the stage's end follows)
        self.chest_seen = False   # (a boss chest was shown: the game's own clear, whoever beat the boss or opens it)
        self.via, self.via_tries = list(via or []), 0   # (--via waypoints [(x, y)] still to pass, in order)
        self.shots = shots   # (hs_shots.Shots: key-moment screenshots, or None)
        self.t0 = None
        self.b, self.st, self.mem = body, stage, memory
        self.until, self.minutes, self.max_deaths = until, minutes, deaths
        self.heal_below, self.learn, self.log = heal_below, learn, log
        self.srec = memory.stage(stage.key)
        self.srec["runs"] += 1
        self.boss_notes = boss_notes or {}
        self.visited, self.unreach = set(), set()
        self.blocked = learned_blocked(self.srec["blocked"], self.srec["runs"], nav_version())
        self.fails, self.cool, self.seen = {}, {}, {}
        self.deaths, self.kills, self.avoided, self.heals, self.unsticks = 0, 0, 0, 0, 0
        self.timeline, self.fights = [], {}
        self.last_hp, self.dead, self.heal_off, self.heal_next = None, False, False, 0.0
        self.boss_tags, self.boss_dead, self.learners = {}, False, {}
        self.bhp0 = {}   # (boss tag: its HP when first seen)
        self.mode = "idle"   # (what the per-tick hook may interrupt: travel | fight | idle)
        self.route_dir, self.retreats = 0, 0
        self.btrack = {}   # (boss tag: [(t, x)] over the last BODY_TRACK_S: its walking speed, for body_ahead)
        self.dtrack = {}   # (a danger box's key (src, w, h): [(t, centre x)] over BODY_TRACK_S, for moving_ahead)
        self.pressed = False
        self.hpmax = float("nan")
        self.hold_since, self.held = None, set()
        self.stalled = {}
        self.sw_tried = set()
        self.escapes, self.esc_fails, self.esc_pause = 0, 0, 0.0
        self.hunted, self.hunt_fails = 0, {}   # (--until clear with no boss: enemies hunted down; failed tries a tag)
        self.clear_since = None                # (when no enemy was left: the wait for the stage's end)
        self.backoffs = 0                      # (back-offs from a crowd or at low HP: T-sense-hunt-crowd)
        self.low_since = None                  # (when HP fell under RETREAT_PCT with no heal: low_avoid)
        self.srec.setdefault("respawns", [])   # ([room, name, x, y]: spots where a killed enemy came back)
        self.first_seen = {}                   # ((tag, name): (room, x, y) where this enemy was first seen)
        self.respawning = set()                # ((tag, name) seen at a respawn spot: low priority)
        self.respawn_skips = 0                 # (engage picks passed over because the enemy respawns)
        self.respawn_fight_until = 0.0         # (until then respawning enemies are fought: a travel just failed)
        self.kill_spots = []                   # ([room, name, x, y]: this run's kills, at their first sighting)

    # -- per tick
    def boss_of(self, s):
        ens = [e for e in s["enemies"] if e["tag"] not in getattr(self, "dropped", ())]
        bs = [e for e in ens if e.get("boss")]
        if not bs:   # (no boss byte read: a placed base-game boss by name)
            bs = [e for e in ens if e["name"].lower() in hs_stage.BASE_BOSSES]
        # (a form parked at or above the map top, room 0, can't be reached: Dracula's x1dr01 before its turn; fight what is there)
        bs = [e for e in bs if not (e.get("room") == 0 and fin(e.get("y")) and e["y"] <= 0)] or bs
        bs = [e for e in bs if not (fin(e.get("hp")) and e["hp"] <= 0)] or bs   # (a dying form: the next one)
        for e in bs:
            self.bhp0.setdefault(e["tag"], e["hp"])
        # (equal max HP: the one that has lost HP, else the later tag. Dracula's invisible controller stands where form 1
        #  is with the same 800 and never loses any: game 2026-12-07 BA7, 14 min of swings scored on the controller)
        hit = lambda e: fin(e["hp"]) and fin(self.bhp0[e["tag"]]) and e["hp"] < self.bhp0[e["tag"]]
        num = lambda e: int(e["tag"][1:]) if e["tag"][1:].isdigit() else 0
        return max(bs, key=lambda e: (e["hpmax"] if fin(e["hpmax"]) else 0, hit(e), num(e))) if bs else None

    def learner(self, name):
        if name not in self.learners:
            self.learners[name] = BossLearner(self.mem.boss(name), self.learn, self.boss_notes.get(name))
        return self.learners[name]

    def ev(self, name, arg, s):
        if name in ("boss", "boss_dead", "death"):
            self.shot(name)
        if self.hooks and self.t0 is not None:
            self.hooks.fire(name, arg, s, self.b.now() - self.t0)

    def shot(self, reason, note=""):
        """A key-moment screenshot (--shots): hit, stuck, death, boss, boss_dead."""
        if self.shots is not None and self.t0 is not None:
            self.shots.take(self.b.now() - self.t0, reason, note)

    def events(self, s):
        """The hooks' room and boss events (a room's first entry, each boss's first sight) and every:S."""
        if (not self.hooks and self.shots is None) or self.t0 is None:
            return
        me = s.get("me")
        if me and me.get("room") and me["room"] not in self.visited:
            self.visited.add(me["room"])
            self.ev("room", str(me["room"]), s)
        for e in s.get("enemies", []):
            if (e.get("boss") or str(e["name"]).lower() in hs_stage.BASE_BOSSES) and e["tag"] not in self.boss_tags:
                self.boss_tags[e["tag"]] = e["name"]
                self.ev("boss", "", s)
        if self.hooks:
            self.hooks.tick(s, self.b.now() - self.t0)

    def observe(self, s):
        """Every tick of every action: learning, and an interrupt reason for travel (or None)."""
        self.events(s)
        sy = getattr(self.b, "sync_traps", None)
        if sy:
            sy()   # (iron maidens and other trap gimmicks: hurt areas of the nav map, throttled)
        me = s.get("me")
        if not me:
            return "player gone" if self.mode == "travel" else None
        if me.get("room"):
            self.visited.add(me["room"])
        if fin(me.get("hpmax", float("nan"))):
            self.hpmax = me["hpmax"]
        for e in s["enemies"]:
            self.seen[e["tag"]] = dict(e, t=self.b.now())
            if e.get("boss") or e["name"].lower() in hs_stage.BASE_BOSSES:
                self.boss_tags[e["tag"]] = e["name"]
            else:
                self.note_sighting(e)
        boss = self.boss_of(s)
        if boss:
            tr = self.btrack.setdefault(boss["tag"], [])
            tr.append((self.b.now(), boss["x"]))
            del tr[:-200]
            while tr and tr[-1][0] - tr[0][0] > BODY_TRACK_S:
                tr.pop(0)
            self.track_dangers(s["attacks"], boss)
            fb = self.fights.get(boss["name"])
            if fb is not None:   # (0 all fight: its moving dangers share one source object and are never tracked)
                fb["moving_tracked_max"] = max(fb.get("moving_tracked_max", 0),
                                               sum(1 for tr in self.dtrack.values() if len(tr) >= 3))
            self.learner(boss["name"]).observe(boss, s["attacks"])
            f = self.fights.get(boss["name"])
            if f is not None and boss.get("ai"):
                for k, v in zip(("ai_states", "ai_modes"), boss["ai"]):
                    d = f.setdefault(k, {})
                    d[str(v)] = d.get(str(v), 0) + 1   # (frames seen in each)
            if f is not None and boss.get("recs"):
                # (each record kind it shows, its box relative to it (x mirrored to its facing, 8 px steps): frames
                # seen. Swings "overlapped" the union hurt box and did 0 damage [game 2026-12-06 GX: 73 swings, 17
                # hits]: which part takes damage, which is a guard or contact-only [Gergoth damage 2026-12-06])
                bs, fc = f.setdefault("boxes_seen", {}), boss.get("face") or 1
                for role, fl, b in boss["recs"]:
                    xs = sorted(((b[0] - boss["x"]) * fc, (b[2] - boss["x"]) * fc))
                    k = "%s %x [%d,%d,%d,%d]" % (role, fl, *(8 * round(v / 8.0) for v in (
                        xs[0], b[1] - boss["y"], xs[1], b[3] - boss["y"])))
                    # (hurt and guard keys always, and the first BOXES_PER_FLAGS keys of every record kind: few,
                    # and the cause readers need [RYU_OWN batch 22: attack keys filled the 60 before form 3's hurt
                    # boxes; batch 25: its 0x40020011 guards and 0x40020001 never got in])
                    if k in bs or len(bs) < 60 or role in ("hurt", "guard") or \
                            sum(1 for kk in bs if kk.split(" ", 2)[1] == "%x" % fl) < BOXES_PER_FLAGS:
                        bs[k] = bs.get(k, 0) + 1
            if f is not None and s.get("loose"):
                ls = f.setdefault("loose_seen", {})   # (role, flags, size of records with no entity within 320 px)
                for role, fl, b in s["loose"]:
                    if abs((b[0] + b[2]) / 2.0 - boss["x"]) <= 320:
                        k = "%s %x %dx%d" % (role, fl, round(b[2] - b[0]), round(b[3] - b[1]))
                        if k in ls or len(ls) < 40:
                            ls[k] = ls.get(k, 0) + 1
            if boss.get("room") and boss["room"] not in self.st.boss_area:   # (seen: the boss area from now on)
                self.st.boss_area.add(boss["room"])
                self.st.sources.append(("seen", {boss["room"]}, "%s seen in room %d" % (boss["name"], boss["room"])))
        if fin(me["hp"]) and self.last_hp is not None and me["hp"] < self.last_hp - 0.01 and self.last_hp > 0:
            self.got_hit(s, me, self.last_hp - max(0.0, me["hp"]), boss)
        self.last_hp = me["hp"] if fin(me["hp"]) else self.last_hp
        if fin(me["hp"]) and me["hp"] <= 0:
            return "died"
        if self.mode != "travel":
            return None
        if boss and not self.no_fight and abs(boss["x"] - me["x"]) < 320 and abs(boss["y"] - me["y"]) < 200:
            return "boss %s" % boss["tag"]
        if self.need_heal(me):
            return "heal"
        e = self.engage(s, me)
        return ("engage %s" % e["tag"]) if e else None

    def got_hit(self, s, me, dmg, boss):
        if self.shots is not None:
            import hs_shots
            mx = me["hpmax"] if fin(me.get("hpmax", float("nan"))) else self.hpmax
            p = pct(dmg, mx)
            if not fin(p) or p >= hs_shots.SHOT_HIT_PCT:
                self.shot("hit", "-%.0f HP at x=%.0f y=%.0f" % (dmg, me["x"], me["y"]))
        hb = body_box(me["x"], me["y"])
        src, kind = None, "contact"
        on = [a for a in s["attacks"] if boxes_overlap(hb, a["box"])]
        for a in sorted(on, key=lambda a: a.get("kind") == "contact"):   # (an attack box first: a hit inside the
            src = next((e for e in s["enemies"] if e["tag"] == a.get("who")), None)   # body box may be an attack's)
            if src:
                kind = "contact box" if a.get("kind") == "contact" else "attack box"
                break
        if not src:
            near = [e for e in s["enemies"] if abs(e["x"] - me["x"]) < 80 and abs(e["y"] - me["y"]) < 96]
            src = min(near, key=lambda e: abs(e["x"] - me["x"])) if near else None
        if src is None:
            # (nothing to blame: a hurt cell or a trap; repeated at one spot it becomes a hazard area the plans avoid
            # [game 2026-12-06 GC3: 20 hits of 30 HP at one ledge take-off, none attributed])
            nh = getattr(self.b.nm, "note_hit", None)
            if nh and nh(me["x"], me["y"]):
                self.log("  hazard area learned at x=%.0f y=%.0f (hits with no source)" % (me["x"], me["y"]))
            return
        if boss and src["tag"] == boss["tag"] or (boss and src is not boss and abs(src["x"] - boss["x"]) < 200 and
                                                  not self.mem.d["enemies"].get(src["name"])):
            self.learner(boss["name"]).hit(boss, me, dmg)
            f = self.fights.get(boss["name"])
            if f:
                f["hits"] += 1
                f["taken"] += dmg
                # (which of its states and what kind of hit: the report's "hits by its state" line, to see which
                # attacks the dodging misses [coordinator 2026-12-06: Gergoth damage taken])
                st = str(boss["ai"][0]) if boss.get("ai") else "?"
                hs_ = f.setdefault("hit_states", {})
                n, d = hs_.get(st, (0, 0.0))
                hs_[st] = (n + 1, round(d + dmg, 1))
                hk = f.setdefault("hit_kinds", {})
                hk[kind] = hk.get(kind, 0) + 1
                lg = f.setdefault("hit_log", [])
                if len(lg) < 60:
                    lg.append(dict(t=round(self.b.now(), 1), dmg=round(dmg, 1), state=st, kind=kind,
                                   dx=round(boss["x"] - me["x"]), dy=round(boss["y"] - me["y"]),
                                   pstate=me.get("state"), act=getattr(self, "doing", None)))
        elif self.learn:
            p = pct(dmg, me["hpmax"] if fin(me.get("hpmax", float("nan"))) else self.hpmax)
            if fin(p):
                hs_stage.keep(self.mem.enemy(src["name"])["contact"], round(p, 2))

    # -- policy
    def need_heal(self, me):
        mx = me["hpmax"] if fin(me.get("hpmax", float("nan"))) else self.hpmax   # (per-tick reads carry no max)
        return (not self.heal_off and self.b.now() >= self.heal_next and fin(me["hp"], mx) and
                me["hp"] > 0 and pct(me["hp"], mx) < self.heal_below)

    # -- crowds and low HP (T-sense-hunt-crowd: see CROWD_N)
    def max_hp(self, me):
        return me["hpmax"] if fin(me.get("hpmax", float("nan"))) else self.hpmax

    @staticmethod
    def foes(s, me, dx, dy=64.0):
        """Live non-boss enemies within dx (x) and dy (y) of the player."""
        return [e for e in s["enemies"] if not e.get("boss") and fin(e["hp"], e["x"], e["y"]) and e["hp"] > 0 and
                abs(e["x"] - me["x"]) <= dx and abs(e["y"] - me["y"]) <= dy]

    def in_crowd(self, s, me):
        return len(self.foes(s, me, CROWD_PX)) >= CROWD_N

    def low_hp(self, me):
        """Under RETREAT_PCT with no heal to use now (need_heal would have healed)."""
        return fin(me["hp"]) and me["hp"] > 0 and pct(me["hp"], self.max_hp(me)) < RETREAT_PCT and \
            not self.need_heal(me)

    def avoid_window(self, me):
        """True for LOW_HOLD_S from when HP first fell under CROWD_RETREAT_PCT with no heal to use; then False until
        HP is back over it: HP never comes back by waiting, so after that the agent fights on (review 2026-12-07: a
        hold forever only ran out the clock)."""
        if not (fin(me["hp"]) and me["hp"] > 0 and pct(me["hp"], self.max_hp(me)) < CROWD_RETREAT_PCT and
                not self.need_heal(me)):
            self.low_since = None
            return False
        if self.low_since is None:
            self.low_since = self.b.now()
        return self.b.now() - self.low_since < LOW_HOLD_S

    def low_avoid(self, me):
        """low_hp, within avoid_window."""
        return self.low_hp(me) and self.avoid_window(me)

    @staticmethod
    def crowded(e, s):
        """e stands with CROWD_N - 1 or more other live enemies within CROWD_PX of it."""
        return sum(1 for o in s["enemies"] if o is not e and o["tag"] != e["tag"] and fin(o["hp"], o["x"], o["y"])
                   and o["hp"] > 0 and abs(o["x"] - e["x"]) <= CROWD_PX and abs(o["y"] - e["y"]) <= 64) >= CROWD_N - 1

    def backoff_spot(self, s):
        """(x, y): a stand spot (this room and its neighbours) on the player's floor band, at most BACKOFF_MAX away,
        that keeps BACKOFF_GAP from every enemy on its band and is not across the enemies near the player; the one
        farthest from them (then the nearest). None when there is none (cornered: fight on)."""
        me = s["me"]
        here = me.get("room")
        rooms = [here] + sorted(self.st.links.get(here, ())) if here else []
        spots = [p for r in rooms if r for p in (self.b.stand_spots(r) if hasattr(self.b, "stand_spots") else ())]
        near = self.foes(s, me, 160.0)
        cx = sum(e["x"] for e in near) / len(near) if near else me["x"]
        best = None
        for x, y in spots:
            if abs(y - me["y"]) > 48 or abs(x - me["x"]) > BACKOFF_MAX:
                continue
            if near and (x - me["x"]) * (me["x"] - cx) < 0 and abs(x - me["x"]) > 24:
                continue   # (the way there goes through them)
            band = [e for e in s["enemies"] if not e.get("boss") and fin(e["hp"], e["x"], e["y"]) and e["hp"] > 0
                    and abs(e["y"] - y) <= 64]
            gap = min((abs(e["x"] - x) for e in band), default=1e9)
            if gap < BACKOFF_GAP:
                continue
            k = (-min(gap, 2 * BACKOFF_MAX), abs(x - me["x"]))
            if best is None or k < best[0]:
                best = (k, (x, y))
        return best[1] if best else None

    def back_off(self, s):
        """Walk to backoff_spot (no engage on the way: only a death interrupts). (ok, why)."""
        sp = self.backoff_spot(s)
        if not sp:
            return False, "no spot %d px clear of the enemies" % BACKOFF_GAP
        self.backoffs += 1
        x0 = s["me"]["x"]

        def hook(s2):
            self.events(s2)
            me2 = s2.get("me")
            return "died" if me2 and fin(me2["hp"]) and me2["hp"] <= 0 else None
        # (escape_xy: no dodges on the way out, see LiveBody.escape_xy; a body without it walks as travel_xy)
        go = getattr(self.b, "escape_xy", None) or self.b.travel_xy
        mode, self.mode = self.mode, "travel"
        try:
            ok, why = go(sp[0], sp[1], tol=16.0, timeout=8.0, hook=hook)
        finally:
            self.mode = mode
        me2 = (self.b.read().get("me") or {})
        out = ok or (fin(me2.get("x", float("nan"))) and abs(me2["x"] - x0) > 48)
        where = "x=%.0f -> %s (spot x=%.0f): %s" % (x0, ("%.0f" % me2["x"]) if me2.get("x") is not None else "?",
                                                    sp[0], why or "ok")
        return out, ("backed off " if out else "back-off failed, ") + where

    def note_sighting(self, e):
        """An enemy's first sighting (spawn spot): respawning when a respawn spot of its name in its room is near."""
        k = (e["tag"], e["name"])
        if k in self.first_seen or not (fin(e.get("x", NAN), e.get("y", NAN), e.get("hp", NAN)) and e["hp"] > 0):
            return
        room = e.get("room")
        self.first_seen[k] = (room, e["x"], e["y"])
        if any(r == room and n == e["name"] and abs(x - e["x"]) <= RESPAWN_NEAR and abs(y - e["y"]) <= RESPAWN_NEAR
               for r, n, x, y in self.srec["respawns"] + self.kill_spots):
            if k not in self.respawning:
                self.respawning.add(k)
                if self.learn and not any(r == room and n == e["name"] and abs(x - e["x"]) <= RESPAWN_NEAR and
                           abs(y - e["y"]) <= RESPAWN_NEAR for r, n, x, y in self.srec["respawns"]):
                    self.srec["respawns"].append([room, e["name"], round(e["x"]), round(e["y"])])
                    self.log("  %s(%s) came back in room %s at x=%.0f y=%.0f: a respawning enemy, fought only when "
                             "it blocks the way" % (e["tag"], e["name"], room, e["x"], e["y"]))

    def note_kill(self, e):
        """A kill: its spawn spot (first sighting) may bring the same enemy back; the tag may be reused for it."""
        k = (e["tag"], e["name"])
        spot = self.first_seen.pop(k, None)
        if spot is None and fin(e.get("x", NAN), e.get("y", NAN)):
            spot = (e.get("room"), e["x"], e["y"])
        if spot is not None:
            self.kill_spots.append([spot[0], e["name"], spot[1], spot[2]])
        self.respawning.discard(k)

    def respawns(self, e):
        return (e["tag"], e["name"]) in self.respawning

    def enemy_cost(self, e):
        rec = self.mem.d["enemies"].get(e["name"]) or {}
        contact = hs_stage.avg(rec.get("contact", []), DEF_CONTACT)
        dealt = hs_stage.avg(rec.get("dealt", []), DEF_DEALT)
        hp = e["hp"] if fin(e["hp"]) and e["hp"] > 0 else DEF_DEALT
        return contact, math.ceil(hp / max(0.1, dealt)) * SWING_S

    def engage(self, s, me):
        """The enemy worth killing now, or None: in the way (same floor band, ahead on the route, near) or closing
        in, and cheap enough (kill time under 10 s relaxed, 4 s when the timer presses). None with --no-fight."""
        if self.no_fight:
            return None
        best = None
        for e in s["enemies"]:
            if e.get("boss") or e["tag"] in self.boss_tags or not (fin(e["hp"]) and e["hp"] > 0):
                continue
            if self.cool.get(e["tag"], 0) > self.b.now():
                continue
            dx, dy = e["x"] - me["x"], e["y"] - me["y"]
            if abs(dy) > 48 or abs(dx) > 140:
                continue
            contact, kill_s = self.enemy_cost(e)
            ahead = self.route_dir == 0 or (dx > 0) == (self.route_dir > 0)
            vx = e.get("vx", 0.0) if fin(e.get("vx", float("nan"))) else 0.0
            closing = abs(dx) < 100 and vx * dx < 0
            if not (ahead and abs(dx) < 110 or closing):
                continue
            if self.respawns(e) and not (closing and abs(dx) <= RESPAWN_FIGHT_DX) and \
                    self.b.now() >= self.respawn_fight_until:
                # (it comes back: passed (travel hops a standing one) unless it closes in on the player up close)
                if self.cool.get(("respawn", e["tag"]), 0) <= self.b.now():
                    self.respawn_skips += 1
                    self.cool[("respawn", e["tag"])] = self.b.now() + 10
                continue
            if kill_s > (4.0 if self.pressed else 10.0):
                if self.cool.get(("avoid", e["tag"]), 0) <= self.b.now():
                    self.avoided += 1
                    self.cool[("avoid", e["tag"])] = self.b.now() + 10
                continue
            if best is None or abs(dx) < abs(best["x"] - me["x"]):
                best = e
        return best

    def time_left(self, s):
        el, lim = s.get("elapsed"), s.get("limit")
        return (lim - el) if el is not None and lim and fin(el, lim) and lim > 0 else None

    def boss_est(self):
        names = set(self.boss_tags.values()) or set(self.mem.d["bosses"]) & set(hs_stage.BASE_BOSSES)
        ts = [t for n in names for t in self.mem.d["bosses"].get(n, {}).get("fight_s", [])]
        return hs_stage.avg(ts, BOSS_EST)

    def hop_cost(self, a, b):
        t = self.srec["travel"].get("%s>%s" % (a, b))
        base = hs_stage.avg(t, None) if t else None
        if base is None:
            base = 1.0 + self.st.room_dist(a, b) * TRAVEL_SLACK / WALK
        risk = 0.0
        if not self.pressed:   # (relaxed: a room with known enemies costs their expected damage, 0.5 s per HP %)
            for e in self.seen.values():
                if e.get("room") == b and fin(e["hp"]) and e["hp"] > 0 and not e.get("boss") and \
                        self.b.now() - e["t"] < 120:
                    risk += 0.5 * self.enemy_cost(e)[0]
        return base + risk

    def route(self, start, targets, reach):
        """Room route (Dijkstra over the room links minus blocked links, inside the reachable rooms)."""
        import heapq
        if start in targets:
            return [start]
        q, cost, prev = [(0.0, start)], {start: 0.0}, {}
        while q:
            c, r = heapq.heappop(q)
            if c > cost.get(r, 1e18):
                continue
            if r in targets:
                path = [r]
                while path[-1] != start:
                    path.append(prev[path[-1]])
                return path[::-1]
            for o in sorted(self.st.links.get(r, ())):
                if (r, o) in self.blocked or (reach and o not in reach):
                    continue
                nc = c + self.hop_cost(r, o)
                if nc < cost.get(o, 1e18):
                    cost[o], prev[o] = nc, r
                    heapq.heappush(q, (nc, o))
        return None

    def choose(self, s):
        me = s["me"]
        here = me.get("room")
        if self.need_heal(me):
            return ("heal", "hp")
        if self.until == "clear" and (self.boss_dead or self.fights):
            c = self.chest_up()   # (the boss chest is the game's own clear: any boss-flagged one left is no goal)
            if c:
                left = self.live_bosses(s)
                self.dropped.update(left)
                return ("chest", c, None, "the boss chest is shown%s" % (
                    "; dropped %s" % ", ".join(left) if left else ""))
        # (no boss alive in this read and his chest shown: he fell before the play began or to another player. A boss seen
        #  earlier and gone since is beaten then: only the game's own clear shows the chest)
        chest = self.chest_up() if self.until == "clear" and not self.live_bosses(s) else None
        boss = None if chest else self.boss_of(s)
        if boss and not self.no_fight and (here in self.st.boss_area or here == boss.get("room") or
                                           (abs(boss["x"] - me["x"]) < 400 and abs(boss["y"] - me["y"]) < 240)):
            return ("boss", boss)
        self.route_dir = 0
        if not boss and not self.no_fight and self.low_avoid(me) and len(self.foes(s, me, 160.0)) >= CROWD_N:
            if self.backoff_spot(s):
                return ("backoff", here, None, "low HP (%.0f%%), no heal: away from %d enemies" % (
                    pct(me["hp"], self.max_hp(me)), len(self.foes(s, me, 160.0))))
        e = self.engage(s, me)
        if e:
            return ("kill", e)
        if self.via:
            return ("via", self.via[0], None, "waypoint x=%.0f y=%.0f" % self.via[0])
        if chest:   # (whatever else is alive: an endless spawner's enemies never run out)
            return ("chest", chest, None, "the boss chest the clear made appear")
        reach = self.b.reach_rooms()
        targets, why = None, ""
        if self.until.startswith("room:"):
            targets, why = {int(self.until[5:])}, "the --until room"
        elif self.until != "explored" and self.st.boss_area and not (
                self.until == "clear" and self.boss_dead and set(self.st.boss_area) <= self.held and
                not self.boss_alive(s)):   # (a boss fell, every area room was held without another showing)
            targets, why = set(self.st.boss_area), "the boss area"
        left = self.time_left(s)
        if targets:
            ok_t = {t for t in targets if not reach or t in reach} - self.unreach
            if ok_t:
                rs = [reach[t] for t in ok_t if reach and t in reach]
                need = (min(rs) if rs else 0.0) + self.boss_est() + 20.0
                self.pressed = left is not None and left < need * 1.5
                path = self.route(here, ok_t, reach)
                if path and len(path) > 1:
                    return ("travel", path[1], path[-1], why)
                if path:   # (in the area, no boss in sight: wait for it to show, then look in the area's other rooms)
                    if self.hold_since is None:
                        self.hold_since = self.b.now()
                    if self.b.now() - self.hold_since < (90.0 if self.boss_dead else 45.0):
                        return ("hold", here, None, why + ": no boss in sight yet")
                    self.held.add(here)
                    self.hold_since = None
                    rest = self.route(here, ok_t - self.held, reach) if ok_t - self.held else None
                    if rest and len(rest) > 1:
                        return ("travel", rest[1], rest[-1], why + " (another room of it)")
                if reach and ok_t & set(reach):   # (the room graph has no route but nav found one: go straight)
                    return ("travel", min(ok_t & set(reach), key=lambda r: reach[r]), None, why + " (direct)")
        if left is not None:
            self.pressed = left < self.boss_est() + 60.0
        front = [r for r in (reach or self.st.hops(here)) if r not in self.visited and r not in self.unreach and r]
        if front:
            if self.pressed and self.st.marker:
                key = lambda r: (self.st.room_dist(r, self.st.marker), (reach or {}).get(r, 0))
            else:
                key = lambda r: ((reach or self.st.hops(here)).get(r, 1e9), r)
            r = min(front, key=key)
            path = self.route(here, {r}, reach)
            if path and len(path) > 1:
                return ("explore", path[1], r, "nearest unvisited room")
            return ("explore", r, None, "nearest unvisited room (direct)")
        sw = self.pick_switch(reach, here)
        if sw:
            return ("switch", sw)
        return self.hunt(s, me, reach)

    def chest_up(self):
        """--until clear: a boss chest the clear made appear and nobody opened (the stage ends only when a player opens
        it: AB-2 live 2026-12-07), not given up after CHEST_TRIES; None otherwise. Looked up every 1.5 s."""
        if self.until != "clear" or not hasattr(self.b, "shown_chest") or self.b.now() - self.chest_at < 1.5:
            return getattr(self, "_chest", None) if self.b.now() - self.chest_at < 1.5 else None
        self.chest_at = self.b.now()
        c = self.b.shown_chest()
        self.chest_seen = self.chest_seen or bool(c)
        self._chest = c if c and self.chest_tries.get(c["tag"], 0) < CHEST_TRIES else None
        return self._chest

    def live_bosses(self, s):
        """The tags of the bosses in this read (boss byte, seen as one, or a base boss name) not at HP 0 or dropped.
        A tag seen as a boss counts with its name only: a spawned enemy may get a fallen boss's tag."""
        return [e["tag"] for e in s["enemies"] if (e.get("boss") or self.boss_tags.get(e["tag"]) == e["name"] or
                str(e["name"]).lower() in hs_stage.BASE_BOSSES) and e["tag"] not in self.dropped and
                not (fin(e["hp"]) and e["hp"] <= 0)]

    def boss_alive(self, s):
        """A boss not beaten: one in this read (boss byte or a base boss name) or seen earlier, at HP > 0 or HP
        unread (a boss listed at HP 0 is beaten)."""
        cur = {e["tag"]: e for e in s["enemies"]}
        for t in set(self.boss_tags) | {e["tag"] for e in s["enemies"] if e.get("boss") or
                                         str(e["name"]).lower() in hs_stage.BASE_BOSSES}:
            if t in self.dropped:
                continue
            if t in cur:
                if not (fin(cur[t]["hp"]) and cur[t]["hp"] <= 0):
                    return True
                continue
            f = self.fights.get(self.boss_tags.get(t))   # (out of the read: beaten if its fight was won, else alive)
            last = self.seen.get(t)
            if not (f and f["won"]) and not (last and fin(last["hp"]) and last["hp"] <= 0):
                return True
        return False

    def hunt_left(self, s):
        """The live non-boss enemies the hunt still goes after (not given up after HUNT_TRIES). Respawning enemies
        are left out for --until clear only (one can't be cleared: hunting it never ends); --until time --hunt goes
        after them too (fork_r1_own 2026-12-12: a guest's learned respawn spots kept it from the zombies)."""
        return [e for e in s["enemies"] if not e.get("boss") and e["tag"] not in self.boss_tags and
                fin(e["hp"]) and e["hp"] > 0 and self.hunt_fails.get(e["tag"], 0) < HUNT_TRIES and
                not (self.until == "clear" and self.respawns(e))]

    def hunt(self, s, me, reach):
        """--until clear (or --until time: the two-PC kit's pen skeleton, 2026-12-10) with no boss to beat (none placed, or it fell and no result screen came) and nothing left
        to explore or switch: the stage may end only when its enemies are gone, so go after the ones left, nearest
        first and at any cost, before giving up. None when there is a boss to beat or nobody left."""
        if self.no_fight or not (self.until == "clear" or (self.until == "time" and HUNT_TIME)) or (self.st.boss_area and not self.boss_dead) or self.boss_alive(s):
            return None
        here = me.get("room")
        live = self.hunt_left(s)
        if not live:
            if any(not e.get("boss") and fin(e["hp"]) and e["hp"] > 0 for e in s["enemies"]):
                return None   # (only given-up ones left)
            if self.clear_since is None:
                self.clear_since = self.b.now()
            if self.b.now() - self.clear_since < HUNT_END_WAIT:   # (every enemy down: the stage's end may follow)
                return ("hold", here, None, "hunt: no enemy left, waiting for the stage's end")
            return None
        self.clear_since = None
        ready = [e for e in live if self.cool.get(e["tag"], 0) <= self.b.now()]
        if self.low_avoid(me):   # (low, no heal: no fight inside a crowd for up to LOW_HOLD_S; lone enemies still)
            alone = [e for e in ready if not self.crowded(e, s)]
            if not alone and ready:
                return ("hold", here, None, "hunt: low HP (%.0f%%), no heal: the enemies left are in a crowd" % pct(
                    me["hp"], self.max_hp(me)))
            ready = alone
        if not ready:
            return ("hold", here, None, "hunt: the enemies left are on a short cool-down")
        e = min(ready, key=lambda e: (e.get("room") not in (None, here), abs(e["x"] - me["x"]) + abs(e["y"] - me["y"])))
        if e.get("room") not in (None, here):
            path = self.route(here, {e["room"]}, reach)
            if path and len(path) > 1:
                return ("travel", path[1], path[-1], "hunt: %s(%s) in room %s" % (e["tag"], e["name"], e["room"]))
        return ("hunt", e)   # (same room, or no room route: strike walks to it [the game swings across doors])

    def pick_switch(self, reach, here):
        """The nearest untried switch in a reachable room (nothing else is left to try: a gate may be shut)."""
        sws = [w for w in (self.b.switches() if hasattr(self.b, "switches") else ())
               if w["i"] not in self.sw_tried and w["room"] and (w["room"] == here or w["room"] in (reach or {}))]
        if not sws:
            return None
        return min(sws, key=lambda w: ((reach or {}).get(w["room"], 0.0), w["i"]))

    # -- actions
    def act(self, goal, s):
        k = goal[0]
        me = s["me"]
        if k == "heal":
            ok, why = self.b.heal(goal[1])
            self.heals += ok
            self.heal_next = self.b.now() + 3.0
            if not ok and any(w in why for w in ("none left", "no consumable", "not local", "does not restore")):
                self.heal_off = True
            return ok, why
        if k == "chest":
            c = goal[1]
            self.mode = "travel"
            try:
                ok, why = self.b.open_chest(c)
            finally:
                self.mode = "idle"
            self.chest_tries[c["tag"]] = self.chest_tries.get(c["tag"], 0) + 1
            self.chest_at = -1e9
            self.chest_ok = self.chest_ok or bool(ok)
            return ok, "chest %s: %s" % (c["tag"], why)
        if k == "via":
            x, y = goal[1]
            self.mode = "travel"
            try:
                ok, why = self.b.travel_xy(x, y, tol=24.0, timeout=25.0, hook=self.observe)
            finally:
                self.mode = "idle"
            # (an interruption - a hit, an engage, a dodge, a death - is not a failure to reach the point; the cap
            # VIA_TRIES * 4 on all acts keeps a waypoint among enemies from looping)
            self.via_acts = getattr(self, "via_acts", 0) + 1
            if not re.search(r"hit|engage|dodg|died|death|event", str(why), re.I):
                self.via_tries += 1
            if ok or self.via_tries >= VIA_TRIES or self.via_acts >= VIA_TRIES * 4:
                self.via_acts = 0
                self.via.pop(0)
                self.via_tries = 0
                why = ("passed: " if ok else "given up after %d tries: " % VIA_TRIES) + why
            return ok, "via x=%.0f y=%.0f: %s" % (x, y, why)
        if k == "hold":
            self.b.wait(1.0, hook=self.observe)
            return True, "waiting in room %s (%.0f s)" % (goal[1], self.b.now() - (self.hold_since or self.b.now()))
        if k == "backoff":
            ok, why = self.back_off(s)
            return ok, "%s: %s" % (goal[3], why)
        self.hold_since = None
        if k == "kill":
            return self.kill(goal[1])
        if k == "hunt":
            e = goal[1]
            ok, why = self.kill(e, budget=HUNT_BUDGET, hunt=True)
            if ok:
                self.hunted += 1
            elif why != "died":   # (a death is not the enemy's fault: no try used up)
                self.hunt_fails[e["tag"]] = self.hunt_fails.get(e["tag"], 0) + 1
            return ok, "hunt: " + why
        if k == "boss":
            ok, why = self.boss_round(goal[1], s)
            self.guess_note(goal[1], why)
            return ok, why
        if k == "switch":
            sw = goal[1]
            self.sw_tried.add(sw["i"])
            self.mode = "travel"
            try:
                ok, why = self.b.use_switch(sw, hook=self.observe)
            finally:
                self.mode = "idle"
            if ok:   # (the map changed: rooms set aside may be open now)
                self.unreach.clear()
                self.blocked.clear()
                self.fails.clear()
            return ok, why
        _, hop, final, why = goal
        here = me.get("room")
        c = self.st.centre(hop)
        self.route_dir = (1 if c and c[0] > me["x"] else -1) if c else 0
        est = self.hop_cost(here, hop) if here else 10.0
        t0, x0, y0 = self.b.now(), me["x"], me["y"]
        self.mode = "travel"
        try:
            ok, res = self.b.travel_room(hop, timeout=max(8.0, min(45.0, est * 3)), hook=self.observe)
        finally:
            self.mode = "idle"
        s2 = self.b.read()
        me2 = s2.get("me")
        if ok:
            if self.learn and here and hop != here:
                hs_stage.keep(self.srec["travel"].setdefault("%s>%s" % (here, hop), []),
                              round(self.b.now() - t0, 2))
            self.fails.pop((here, hop), None)
            return True, res
        if res.split(" ")[0] in ("engage", "boss", "heal", "died", "dodged", "stage", "player") or "died" in res:
            return True, res   # (an interrupt: the loop takes it from here)
        self.respawn_fight_until = self.b.now() + RESPAWN_FIGHT_AFTER_FAIL   # (a respawning enemy nav can't hop: fought)
        if res.startswith("stalled"):   # (a shot or box in the way: wait for it a few times before it counts)
            self.stalled[(here, hop)] = self.stalled.get((here, hop), 0) + 1
            if self.stalled[(here, hop)] < 4:
                self.b.wait(0.6, hook=self.observe)
                return True, res
        moved = me2 and math.hypot(me2["x"] - x0, me2["y"] - y0) > 24
        n = self.fails[(here, hop)] = self.fails.get((here, hop), 0) + 1
        if not moved:
            self.b.unstick()
            self.unsticks += 1
        if n >= 2:
            if final is None or hop == final:
                self.unreach.add(hop)
            self.blocked.add((here, hop))
            if self.learn:
                bl = self.srec["blocked"]   # (stamped: nav_version and this run's number; see learned_blocked)
                bl[:] = [e for e in bl if not (isinstance(e, list) and e[:2] == [here, hop])]
                hs_stage.keep(bl, [here, hop, nav_version(), self.srec["runs"]], 200)
            return False, "room %s -> %s blocked after %d tries (%s)" % (here, hop, n, res)
        return False, res

    def kill(self, e, budget=None, hunt=False):
        """Strike until it dies, 2 misses or the budget. hunt (--until clear's hunt): a target above the ground swing
        (body.air_target) goes to body.hunt_air instead (under it, the jump plan, a reach hop, the B slot), retried
        up to HUNT_AIR_TRIES misses within the budget (T-sense-hunt-flyer-high). Ground targets: committed (a hunt,
        or engage's cheap pick while the timer does not press) strike on through COMMIT_MISSES misses within COMMIT_S
        (or the hunt budget), leaving early only when COMMIT_UNREACH results in a row say it is out of reach
        (T-sense-hunt-commit); else 2 misses."""
        contact, kill_s = self.enemy_cost(e)
        commit = hunt or not self.pressed
        budget = budget or (max(COMMIT_S, min(12.0, kill_s * 2 + 3.0)) if commit else min(12.0, kill_s * 2 + 3.0))
        t0, misses, unreach, last_why = self.b.now(), 0, 0, ""
        last_air = None
        crowd, moved = 0, []   # (swings that hit other enemies but not the target; the targets moved to)
        self.mode = "fight"
        try:
            while self.b.now() - t0 < budget:
                s = self.b.read()
                if s.get("kind") == "unreadable":   # (a gone game has no enemies: not a kill)
                    return False, GONE_REASON
                cur = next((x for x in s["enemies"] if x["tag"] == e["tag"]), None)
                if not cur or not fin(cur["hp"]) or cur["hp"] <= 0:
                    self.kills += 1
                    self.note_kill(dict(e, **{k: v for k, v in (cur or {}).items() if k in ("x", "y", "room")}))
                    self.ev("kill", str(e["name"]), s)
                    rec = self.mem.enemy(e["name"])
                    rec["kills"] += 1
                    if self.learn:
                        hs_stage.keep(rec["kill_s"], round(self.b.now() - t0, 2))
                    self.seen.pop(e["tag"], None)
                    return True, "killed %s(%s) in %.1f s%s%s" % (
                        e["tag"], e["name"], self.b.now() - t0, " (air hunt: %s)" % last_air if last_air else "",
                        " (crowd hits %d, retargeted %s)" % (crowd, "/".join(moved)) if crowd else "")
                if not s.get("me") or s["me"]["hp"] <= 0:
                    if crowd:   # (the crowd hits this fight made: the death return carries no text)
                        self.log("  died fighting %s(%s) (crowd hits %d, retargeted %s)" % (
                            e["tag"], e["name"], crowd, "/".join(moved) or "-"))
                    return False, "died"
                if self.need_heal(s["me"]):   # (low in the middle of a fight)
                    ok, why = self.act(("heal", "hp"), s)
                    self.note(("heal",), ok, why)
                    s = self.b.read()
                    cur = next((x for x in s["enemies"] if x["tag"] == e["tag"]), cur)
                if s.get("me") and self.in_crowd(s, s["me"]) and self.avoid_window(s["me"]):
                    # (T-sense-hunt-crowd: out of the crowd under CROWD_RETREAT_PCT before its contact hits kill)
                    okb, whyb = self.back_off(s)
                    if not okb:   # (it fights on: say why the way out failed [HC 2026-12-07: 3 silent tries])
                        self.log("  %s at %.0f%% HP: fighting on" % (whyb, pct(s["me"]["hp"], self.max_hp(s["me"]))))
                    if okb:
                        self.cool[e["tag"]] = self.b.now() + 8.0
                        return False, "backed off from %s(%s) inside a crowd at %.0f%% HP: %s%s" % (
                            e["tag"], e["name"], pct(s["me"]["hp"], self.max_hp(s["me"])), whyb,
                            " (crowd hits %d, retargeted %s)" % (crowd, "/".join(moved) or "-") if crowd else "")
                hp0 = cur["hp"]
                hps = {x["tag"]: x["hp"] for x in s["enemies"] if fin(x["hp"])}   # (every enemy's HP before the swing)
                air = hunt and hasattr(self.b, "hunt_air") and self.b.air_target(e["tag"])
                if air:
                    tn = self.b.now()
                    ok, why = self.b.hunt_air(e["tag"], timeout=max(4.0, budget - (tn - t0)), hook=self.observe)
                    last_air = why
                    if self.b.now() - tn < 0.5:   # (returned at once, e.g. no target read: never spin on it)
                        misses = HUNT_AIR_TRIES
                else:
                    ok, why = self.b.strike(e["tag"], timeout=6.0, hook=self.observe)
                s2 = self.b.read()
                c2 = next((x for x in s2["enemies"] if x["tag"] == e["tag"]), None)
                hp1 = c2["hp"] if c2 and fin(c2["hp"]) else 0.0
                if hp1 < hp0 - 0.01 and self.learn:
                    hs_stage.keep(self.mem.enemy(e["name"])["dealt"], round(hp0 - max(0.0, hp1), 2))
                # (a swing that took HP off other enemies but not the target hit the crowd: not a miss; fight on at the
                # most worn of them, so the damage adds up on one [game limits_folded 2026-12-07, see CROWD_N])
                hurt = [x for x in s2["enemies"] if x["tag"] != e["tag"] and x["tag"] in hps and fin(x["hp"]) and
                        x["hp"] < hps[x["tag"]] - 0.01 and not x.get("boss") and x["tag"] not in self.boss_tags]
                if not ok and hurt and hp1 >= hp0 - 0.01:
                    crowd += 1
                    nxt = min(hurt, key=lambda x: (x["hp"], abs(x["x"] - (s2.get("me") or s["me"])["x"])))
                    if nxt["hp"] < hp1:
                        moved.append(nxt["tag"])
                        e = dict(nxt)
                    continue
                if not ok:
                    misses += 1
                    last_why = why
                    unreach = unreach + 1 if any(w in why for w in OUT_OF_REACH) else 0
                    if not air and unreach >= COMMIT_UNREACH:
                        break
                    if misses >= (HUNT_AIR_TRIES if air else COMMIT_MISSES if commit else 2):
                        break
                else:
                    unreach = 0
        finally:
            self.mode = "idle"
        self.cool[e["tag"]] = self.b.now() + 8.0
        self.avoided += 1
        return False, "left %s(%s) after %.1f s (budget %.1f s, %d misses%s)%s" % (
            e["tag"], e["name"], self.b.now() - t0, budget, misses,
            (", out of reach: %s" % last_why) if unreach >= COMMIT_UNREACH else
            (", last: %s" % last_why) if last_why and not last_air else "",
            (" (air hunt, last: %s)" % last_air) if last_air else "") + (
            " (crowd hits %d, retargeted %s)" % (crowd, "/".join(moved) or "-") if crowd else "")

    def boss_vx(self, tag):
        """The boss's walking speed in px/s from its x over the last BODY_TRACK_S (0 with too few samples)."""
        tr = self.btrack.get(tag) or []
        if len(tr) < 3 or tr[-1][0] - tr[0][0] < 0.15:
            return 0.0
        v = (tr[-1][1] - tr[0][1]) / (tr[-1][0] - tr[0][0])
        return max(-BODY_VX_MAX, min(BODY_VX_MAX, v))   # (a jump or dash in the window: not a walk)

    def body_ahead(self, boss, attacks):
        """The boss's own contact boxes moved where its walk takes them in BODY_AHEAD_S: dangers now, so a waiting
        player steps away before the body arrives [game 2026-12-06 GX: all 17 Gergoth hits (303 HP) were his body's
        contact box, in his walk states, the player waiting at spots of danger 0.00]."""
        vx = self.boss_vx(boss["tag"])
        if abs(vx) < 10.0:
            return []
        out = []
        for a in attacks:
            if a.get("kind") == "contact" and a.get("who") == boss["tag"]:
                b = a["box"]
                out += [dict(a, box=(b[0] + vx * t, b[1], b[2] + vx * t, b[3]), ahead=t) for t in BODY_AHEAD_S]
        return out

    @staticmethod
    def dkey(a):
        b = a["box"]
        return (a.get("src"), a.get("kind"), round(b[2] - b[0]), round(b[3] - b[1]))

    @staticmethod
    def dtracked(a, boss):
        """A danger box moving_ahead may track: one with a source object, not the boss's own body (body_ahead)."""
        return bool(a.get("src")) and not (a.get("kind") == "contact" and a.get("who") == boss["tag"])

    def track_dangers(self, attacks, boss):
        """Each danger box near the boss (not the boss's own body: body_ahead) with a source object, by (src, kind,
        size): its centre x over BODY_TRACK_S. A key with two boxes in one frame is ambiguous: its track is dropped. A
        jump faster than BODY_VX_MAX between two samples (another object under the key, a record missing a frame)
        starts the track again [review 2026-12-06: two same-size boxes alternating read as 200 px/s]."""
        now, seen = self.b.now(), {}
        for a in attacks:
            if not self.dtracked(a, boss):
                continue
            if abs((a["box"][0] + a["box"][2]) / 2.0 - boss["x"]) > 480:
                continue
            k = self.dkey(a)
            seen[k] = None if k in seen else (a["box"][0] + a["box"][2]) / 2.0
        for k, cx in seen.items():
            if cx is None:
                self.dtrack.pop(k, None)
                continue
            tr = self.dtrack.setdefault(k, [])
            if tr and abs(cx - tr[-1][1]) > BODY_VX_MAX * max(0.0, now - tr[-1][0]) + 16.0:
                del tr[:]
            tr.append((now, cx))
            del tr[:-200]
        for k in list(self.dtrack):
            tr = self.dtrack[k]
            while tr and now - tr[0][0] > BODY_TRACK_S:
                tr.pop(0)
            if not tr:
                del self.dtrack[k]

    def moving_ahead(self, attacks, boss):
        """Danger boxes that move (a walking corpse shot, a projectile) moved where they go in BODY_AHEAD_S, from
        their tracked speed: dangers now, so the player steps out of their lane before they arrive [game 2026-12-06
        em_folded LEG: all 9 hits (303 HP) were Legion's walking corpse shots (attack 0x40000042, 16x32 px) in lanes
        120-160 px either side of him, where his strike spots are; the player waited there]."""
        out = []
        for a in attacks:
            tr = self.dtrack.get(self.dkey(a)) if self.dtracked(a, boss) else None
            if not tr or len(tr) < 3 or tr[-1][0] - tr[0][0] < 0.15:
                continue
            vx = max(-BODY_VX_MAX, min(BODY_VX_MAX, (tr[-1][1] - tr[0][1]) / (tr[-1][0] - tr[0][0])))
            if abs(vx) >= 10.0:
                b = a["box"]
                out += [dict(a, box=(b[0] + vx * t, b[1], b[2] + vx * t, b[3]), ahead=t) for t in BODY_AHEAD_S]
        return out

    def boss_round(self, boss, s):
        name = boss["name"]
        f = self.fights.setdefault(name, dict(t0=self.b.now(), hits=0, taken=0.0, swings=0, rounds=0,
                                              hp0=boss["hp"], won=False))
        f["rounds"] += 1
        ln = self.learner(name)
        me = s["me"]
        # (this fight's own hits first: a weak test copy may share the base boss's name and learned record)
        one = f["taken"] / f["hits"] if f["hits"] else ln.one_hit()
        last_hit = fin(one, me["hp"]) and me["hp"] <= one * 1.05   # (one more learned hit would end the run)
        if f.get("stall_run", 0) and (f["hits"] != f.get("stall_hits") or
                                      (fin(me["hp"], f.get("stall_hp")) and me["hp"] < f["stall_hp"])):
            f["stall_run"] = 0   # (a hit taken since the stalls began, the boss's or an unowned shot's: the dodges were
            #                      right; checked before a heal round, which would hide the HP lost)
        if self.need_heal(me) or (last_hit and not self.heal_off and self.b.now() >= self.heal_next):
            return self.act(("heal", "hp"), s)
        room = boss.get("room") or me.get("room")
        spots = self.guess_spots(boss, f, self.b.stand_spots(room))
        hz = self.st.hazards.get(room, [])
        now = self.b.now()
        f.setdefault("stalls", [])
        f["stalls"] = [st for st in f["stalls"] if now - st[1] < 6.0]
        now_boxes = list(s["attacks"]) + self.body_ahead(boss, s["attacks"]) + self.moving_ahead(s["attacks"], boss)
        band = self.b.reach_v() if hasattr(self.b, "reach_v") else SWING_BAND
        pk, pb = self.choose_part(boss, f, ln, spots, band, me)   # (None, None: the whole hurt box, as before)
        fit = None
        if pk is None:   # (one hurt box above every floor swing: a ledge spot whose swing reaches it clear of guards)
            pk, pb, fit = self.high_part(boss, f, spots, band)
        spot, d, mode = ln.pick(boss, spots, self.b.reach(), hz, now_boxes, boss.get("hw"), me=me,
                                stalls=[st[0] for st in f["stalls"]], careful=last_hit, part=pb, band=band, fit=fit)
        if mode == "strike" and last_hit and d > 0.05:
            # (no heal left and one hit kills: strike only where nothing was ever seen landing)
            spot, d, mode = ln.pick(boss, spots, self.b.reach(), hz, now_boxes, boss.get("hw"), me=me,
                                    stalls=[st[0] for st in f["stalls"]], limit=0.05, careful=True, part=pb, band=band,
                                    fit=fit)
        if mode == "retreat" and getattr(ln, "best_strike", None) is None and pk is None and not last_hit and \
                hasattr(self.b, "hunt_air") and self.b.air_target(boss["tag"]):
            r = self.air_round(boss, f, me, now_boxes, ln)
            if r:
                self.retreats = 0
                return r
        if mode == "retreat":
            self.retreats += 1
            if self.retreats > (8 if last_hit else 3):   # (never stall: strike from the best spot anyway)
                mode, self.retreats = "strike", 0
                spot = getattr(ln, "best_strike", None)
        else:
            self.retreats = 0
        if mode == "strike" and f.get("gmiss", 0) >= GUESS_MISSES and hasattr(self.b, "hunt_air") and not last_hit:   # (no air try-out when one more learned hit ends the run)
            r = self.guess_replan(boss, f, me, now_boxes, ln)
            if r:
                return r
        push = f.get("stall_run", 0) >= STALL_PUSH and not last_hit
        if push:   # (the dodges predict hits that never come: swing from here, walking in without nav's dodges)
            mode, spot = "strike", (me["x"], me["y"])
            f["pushes"] = f.get("pushes", 0) + 1
        self.mode = "fight"
        try:
            # (high_part's ledge spot: climb to it even from the floor right under it)
            if spot and (abs(spot[0] - me["x"]) > 10 or (fit and abs(spot[1] - me["y"]) > 12)):
                self.doing = "walk"
                if fit and mode == "strike":   # (to a ledge in front of him: a route around his body, never through)
                    av = [b for b in self.body_avoid(boss) if not boxes_overlap(b, body_box(spot[0], spot[1]))]
                    ok, why = self.b.travel_xy(spot[0], spot[1], tol=8.0, timeout=HIGH_WALK_S, hook=self.observe,
                                               avoid=av)   # (a box over the spot itself, e.g. a shot: not sealed)
                    if not ok:
                        f["high_fail"] = f.get("high_fail", 0) + 1
                        if f["high_fail"] >= HIGH_FAILS:   # (a few rounds of the air rules, then the ledge again)
                            f["high_fail"], f["high_pause"] = 0, f["rounds"] + HIGH_PAUSE + 1
                        self.b.wait(0.3, hook=self.observe)
                        return False, "boss %s: no way to the ledge spot x=%.0f y=%.0f around his body: %s" % (
                            name, spot[0], spot[1], why)
                    f["high_fail"] = 0
                else:
                    ok, why = self.b.travel_xy(spot[0], spot[1], tol=8.0, timeout=5.0, hook=self.observe)
                if not ok and why.startswith("stalled"):
                    # (blocked on the way: remember where for a few seconds, so the next pick goes elsewhere)
                    m2 = self.b.read().get("me") or me
                    f["stalls"].append((m2["x"] + (8 if spot[0] > m2["x"] else -8), self.b.now()))
                    if not f.get("stall_run"):
                        f["stall_hits"], f["stall_hp"] = f["hits"], me["hp"]
                    f["stall_run"] = f.get("stall_run", 0) + 1
                    self.b.wait(0.3, hook=self.observe)
                    return True, "boss %s: walk to x=%.0f %s; another spot next" % (name, spot[0], why)
            if mode == "strike":
                if push:
                    self.log("  boss %s: %d stalled walks in a row and no hit taken: strike from here (x=%.0f), "
                             "walking in without dodges" % (name, f["stall_run"], me["x"]))
                f["stall_run"] = 0
                self.doing = "strike"
                run0 = f.get("miss_run", 0)
                closer = -BACK_STEP_PX if f.get("back") else miss_step_px(run0)
                ok, why = self.b.strike(boss["tag"], timeout=4.0, hook=self.observe,
                                        **dict(dict(closer=closer) if closer != 0 else {}, **(dict(aim=pk) if pk else {}),
                                               **(dict(clear=True) if fit else {})))
                f["swings"] += 1
                if fit and "clear of its guards now" in why:   # (he moved off the ledge's clear stands: counts as a
                    f["high_fail"] = f.get("high_fail", 0) + 1   # failed ledge walk, so a stuck plan pauses too)
                    if f["high_fail"] >= HIGH_FAILS:
                        f["high_fail"], f["high_pause"] = 0, f["rounds"] + HIGH_PAUSE + 1
                # (each swing: where from, its state, what it dealt; live "hp A -> B", the simulator "hp -D")
                m_ = re.search(r"hp ([-\d.]+) -> ([-\d.]+)", why)
                m2_ = None if m_ else re.search(r"hp -([\d.]+)", why)
                dealt = float(m_.group(1)) - float(m_.group(2)) if m_ else float(m2_.group(1)) if m2_ else (
                    None if any(w in why for w in NO_SWING) else 0.0)   # (live "no hit in N s", sim "missed": 0)
                s2 = self.b.read()   # (where it swung from: the strike walks in first)
                me2 = s2.get("me") or me
                bo2 = next((e for e in s2.get("enemies", []) if e["tag"] == boss["tag"]), boss)
                sl = f.setdefault("swing_log", [])
                if dealt is not None and len(sl) < 80:
                    sl.append(dict(t=round(self.b.now(), 1), dx=round((me2["x"] - bo2["x"]) * (bo2.get("face") or 1)),
                                   dy=round(me2["y"] - bo2["y"]), state=str(bo2["ai"][0]) if bo2.get("ai") else "?",
                                   dealt=round(dealt, 1), **(dict(part=pk) if pk else {})))
                if pk and dealt is not None:   # (what a swing at this part dealt: the next choose_part prefers the best)
                    for st_ in (self.part_stats(ln, f), f.setdefault("part_log", {})):
                        v = st_.setdefault(pk, [0, 0.0])
                        v[0], v[1] = v[0] + 1, round(v[1] + dealt, 1)
                # (the miss step: reset on any damage; other outcomes, e.g. an overlap the boss shrugged off, keep it)
                if dealt is not None and dealt > 0:
                    f["miss_run"], f["close_miss"], f["back"] = 0, 0, False
                elif dealt == 0 and NO_OVERLAP in why:
                    # (the step back: misses on top of the boss stand farther; a miss from farther off ends it)
                    near = fin(me2["x"], bo2["x"]) and abs(me2["x"] - bo2["x"]) < CLOSE_MISS_DX
                    f["close_miss"] = f.get("close_miss", 0) + 1 if near else 0
                    if not near and f.get("back"):
                        f["back"] = False
                    if near and f["close_miss"] >= CLOSE_MISS_N and not f.get("back"):
                        f["back"], f["miss_run"] = True, 0
                        self.log("  boss %s: %d swings in a row from within %.0f px of it saw the attack box, no "
                                 "overlap, 0 damage: stepping back (%.0f px farther) until damage or a miss from "
                                 "farther off" % (name, CLOSE_MISS_N, CLOSE_MISS_DX, BACK_STEP_PX))
                    elif not f.get("back"):
                        f["miss_run"] = f.get("miss_run", 0) + 1
                    if f["miss_run"] == MISS_STEP_N and not f.get("back"):
                        self.log("  boss %s: %d swings in a row saw the attack box, no overlap, 0 damage: stepping "
                                 "closer (%.0f px, +%.0f per further miss, down to %.0f px from the hurt box)" % (
                                     name, MISS_STEP_N, miss_step_px(MISS_STEP_N), MISS_STEP_PX,
                                     hs.MISS_STEP_MIN_GAP))
                if closer > 0:
                    why += "; stood %.0f px closer after %d misses" % (closer, run0)
                if not ok and "stuck" in why:   # (blocked on the way in, e.g. by the boss's body: avoid it a while)
                    f["back"] = False   # (a step back into a wall: no farther stand spot there)
                    m2 = self.b.read().get("me") or me
                    d2 = 1 if boss["x"] > m2["x"] else -1
                    f["stalls"].append((m2["x"] + 8 * d2, self.b.now()))
                return ok, "boss %s: strike from x=%.0f (danger %.2f): %s" % (name, spot[0] if spot else -1, d, why)
            self.doing = "wait"
            self.b.wait(0.6, hook=self.observe)
            return True, "boss %s: wait at x=%.0f (danger %.2f)" % (name, spot[0] if spot else -1, d)
        finally:
            self.mode, self.doing = "idle", None

    def guess_note(self, boss, why):
        """After a boss round: a strike that swung at a guessed hurt box (or at any hurt box above the ground swing:
        body.air_target) with no overlap and 0 damage counts toward
        the re-plan (f["gmiss"], in a row) and leaves its spot's dx to the boss out of the next picks (f["guess_dx"]);
        any damage dealt resets the count (T-sense-flying-boss-strike)."""
        f = self.fights.get(boss["name"])
        m = re.search(r"strike from x=([-\d.]+)", why)
        if f is None or not m:
            return
        hp = re.search(r"hp ([-\d.]+) -> ([-\d.]+)", why)
        hp2 = None if hp else re.search(r"hp -([\d.]+)", why)
        dealt = float(hp.group(1)) - float(hp.group(2)) if hp else float(hp2.group(1)) if hp2 else 0.0
        if dealt > 0:
            f["gmiss"] = 0
            f.pop("inert", None)
            return
        self.inert_note(boss, f, why)
        # (a listed hurt box above every ground swing misses the same way: Dracula's head, BA7 2026-12-07 22:15, where
        # 89 of 111 misses said "hurt box from list" and never counted; T-sense-boss-air-gate)
        high = "no overlap" in why and hasattr(self.b, "air_target") and self.b.air_target(boss["tag"])
        if all(w in why for w in GUESS_TXT) or high:
            f["gmiss"] = f.get("gmiss", 0) + 1
            f["guess_misses"] = f.get("guess_misses", 0) + 1
            gd = f.setdefault("guess_dx", [])
            gd.append(round(float(m.group(1)) - boss["x"]))
            del gd[:-8]

    def inert_note(self, boss, f, why):
        """A strike at a guessed hurt box (no collision record) that dealt nothing, at a boss that has not moved:
        INERT_SWINGS of them over INERT_S s (INERT_UNSEEN_S while it has shown no hurt record this fight) set self.inert
        (the main loop ends the run). Damage, a real hurt box or a boss that moved clears the count."""
        if "hurt box from guess" not in why:
            f.pop("inert", None)
            return
        now = self.b.now()
        i = f.get("inert")
        hp = boss.get("hp")
        if i is None or abs(boss["x"] - i["x"]) > INERT_PX or abs(boss["y"] - i["y"]) > INERT_PX or                 (fin(hp, i["hp"]) and abs(hp - i["hp"]) > 0.01):   # (any HP change, from a re-plan hit too, restarts it)
            i = f["inert"] = dict(t=now, x=boss["x"], y=boss["y"], hp=hp, n=0)
        i["n"] += 1
        seen = any(k.startswith("hurt ") for k in f.get("boxes_seen", {}))
        if i["n"] >= INERT_SWINGS and now - i["t"] >= (INERT_S if seen else INERT_UNSEEN_S):
            self.inert = "boss inert (%s): %s %d strikes over %.0f s at a guessed hurt box (no collision record), 0 damage, " \
                         "not moved from x=%.0f y=%.0f" % ("vanished" if seen else "never showed a hurt box", boss["name"],
                                                          i["n"], now - i["t"], i["x"], i["y"])

    def air_round(self, boss, f, me, now_boxes, ln):
        """No stand spot's ground swing reaches the boss and it is above the ground swing (a floater with no platform
        in reach: Legion ~150 px up, live LEG 2026-12-07, user: "Soma needs to jump attack Legion"): body.hunt_air at
        once (under it, its jump plan, a reach hop, the B slot) instead of 3 retreat rounds and then a ground strike
        from where the player stands. None (the usual round) while a live or learned danger covers the spot under it
        and both AIR_SIDE_PX either side (air_danger), or while the player is not in its room yet (the usual round
        walks there)."""
        if boss.get("room") is not None and me.get("room") is not None and boss["room"] != me["room"]:
            return None
        d, _ = self.air_danger(boss, f, me, now_boxes, ln)
        if d >= 1.0:
            return None
        self.mode, self.doing = "fight", "air"
        try:
            ok, why = self.b.hunt_air(boss["tag"], timeout=8.0, hook=self.observe)
        finally:
            self.mode, self.doing = "idle", None
        f["air_rounds"] = f.get("air_rounds", 0) + 1
        f["air_hits"] = f.get("air_hits", 0) + bool(ok)
        return ok, "boss %s: no stand spot reaches it, above the ground swing: air hunt at x=%.0f y=%.0f (danger %.2f): %s" % (
            boss["name"], boss["x"], boss["y"], d, why)

    def part_stats(self, ln, f):
        """{part key: [swings, dealt]}: learned per boss (stages.json) when learning is on, else this fight's."""
        return ln.rec.setdefault("parts", {}) if ln.on else f.setdefault("parts_off", {})

    def choose_part(self, boss, f, ln, spots, band, me=None):
        """(key, box) of the hurt part to strike, or (None, None) for the whole hurt box (fewer than PART_MIN parts, or
        no stand spot reaches any). A part is held for PART_TRY swings; then: parts not tried PART_TRY times are tried
        (nearest first) until one deals over 1.5 HP a swing and PART_WEAK times the least a damaging part dealt (or
        every part was tried, or PART_EXPLORE swings went by this fight); then the most damage per swing."""
        parts = boss_parts(boss)
        if len(parts) < PART_MIN:
            return None, None
        reach = self.b.reach()
        ok = {k: b for k, b in parts.items() if any(part_spot(s, b, reach, band) for s in spots)}
        if not ok:
            f["part_unreached"] = f.get("part_unreached", 0) + 1
            return None, None
        st = self.part_stats(ln, f)
        n = lambda k: st.get(k, [0, 0.0])[0]
        held = f.get("part")   # ([key, its swings when chosen, round chosen]: rounds with no swing, e.g. a stalled walk,
        if held and held[0] in ok and n(held[0]) - held[1] < PART_TRY and f.get("rounds", 0) - held[2] < 3 * PART_TRY + 2:
            return held[0], ok[held[0]]                         # let it go after a few rounds too)
        mean = {k: v[1] / v[0] for k, v in st.items() if v[0] >= PART_TRY}
        pos = [v for v in mean.values() if v > 0]
        weak = bool(pos) and max(pos) > 1.5 and len(pos) >= 2 and max(pos) >= PART_WEAK * min(pos)
        untried = [k for k in ok if n(k) < PART_TRY]
        x0 = (me or {}).get("x", boss["x"])
        near = lambda k: abs((ok[k][0] + ok[k][2]) / 2.0 - x0)
        if untried and not weak and f.get("swings", 0) < PART_EXPLORE:
            k, why = min(untried, key=lambda k: (n(k), near(k))), "trying"
        else:
            known = [k for k in ok if k in mean]
            k, why = (max(known, key=lambda k: (mean[k], -near(k))), "best") if known else (
                min(ok, key=near), "nearest")
        f["part"] = [k, n(k), f.get("rounds", 0)]
        self.log("  boss %s: aiming at part %s (%s; %s)" % (boss["name"], k, why, ", ".join(
            "%s %d/%.0f" % (q, v[0], v[1]) for q, v in sorted(st.items())) or "nothing learned"))
        return k, ok[k]

    def high_part(self, boss, f, spots, band):
        """(key, box, fit) for a boss whose one hurt box is above every ground swing from its own floor (Ryukotsuki
        form 3: [16,-120,48,-88] over his feet, the swing ~60-77 px up; user 2026-12-09: "Might need a platform at his
        hitbox height") when a ledge row (stand spots above his feet) has a stand x from which the ground swing reaches
        the box without touching his guard boxes (hs.clear_stand, within the row's nodes as ledge_span clamps it):
        fit(spot) is true for that row's spot(s) within HIGH_SPOT_PX of the stand x (the strike walks to it: aim=key,
        hs.Actor.strike guards; with the swing's own sub-boxes once seen, LiveBody.swing_shape, not its union box).
        (None, None, None) otherwise: more parts (choose_part), a box the floor reaches, or no
        such ledge (the air rules as before: 22660e3f's air_target, 94b4bdf0's jump plans)."""
        parts = boss_parts(boss)
        if len(parts) != 1 or not spots or not fin(boss.get("x"), boss.get("y")) or \
                f.get("high_pause", 0) > f.get("rounds", 0):   # (paused after HIGH_FAILS failed walks to a ledge)
            return None, None, None
        (key, hb), = parts.items()
        by = boss["y"]
        if hb[3] >= by - band[0] + 4:   # (a swing from his floor reaches it: the usual strike)
            return None, None, None
        reach = self.b.swing_reach() if hasattr(self.b, "swing_reach") else (self.b.reach(), 0.0, band[0], band[1])
        shape = self.b.swing_shape() if hasattr(self.b, "swing_shape") else None   # (the arc's own boxes, when seen)
        guards = [b for role, _fl, b in boss.get("recs") or () if role == "guard" and b]
        cx = (hb[0] + hb[2]) / 2.0
        rows = {}
        for s in spots:
            if s[1] < by - 8:
                rows.setdefault(s[1], []).append(s[0])
        fits, where = set(), []
        for y, xs in rows.items():
            if hb[3] < y - reach[2] + 4:   # (still above the swing from this row: LiveBody.air_target's test)
                continue
            xs.sort()
            step = min([b - a for a, b in zip(xs, xs[1:]) if b > a] or [16.0])
            runs, r0 = [], xs[0]
            for a, b in zip(xs, xs[1:] + [None]):
                if b is None or b - a > 1.5 * step:
                    runs.append((r0, a))
                    r0 = b
            for lo, hi in runs:
                for d in (1, -1):
                    lo2, hi2 = (lo, min(hi, cx - 1.0)) if d > 0 else (max(lo, cx + 1.0), hi)
                    if lo2 > hi2:
                        continue
                    gx = hs.clear_stand(hb, guards, y, d, reach, hi2 if d > 0 else lo2, lo2, hi2, shape=shape)
                    if gx is None:
                        continue
                    near = [x for x in xs if lo <= x <= hi and abs(x - gx) <= HIGH_SPOT_PX]
                    fits.update((x, y) for x in near)
                    if near:
                        where.append("x=%.0f y=%.0f" % (gx, y))
        if not fits:
            f["high_unreached"] = f.get("high_unreached", 0) + 1
            return None, None, None
        k = part_key(boss.get("face"), boss["x"], by, hb)
        if f.get("high_where") != where[:3]:
            f["high_where"] = where[:3]
            self.log("  boss %s: its hurt box %s is above the floor swing: striking it from a ledge, clear of %d guard "
                     "box(es), at %s (%s)" % (boss["name"], [round(v) for v in hb], len(guards), ", ".join(where[:3]),
                                             "%d swing sub-boxes" % len(shape) if shape else "the swing's union box"))
        f["high_rounds"] = f.get("high_rounds", 0) + 1
        return k, hb, (lambda s, ok=frozenset(fits): (s[0], s[1]) in ok)

    def body_avoid(self, boss):
        """The boxes a walk to high_part's ledge spot keeps out of: the boss's records that hurt on touch (guard / body /
        hurt records with 0x1, its attack records within TOUCH_NEAR_PX of its x), grown HIGH_AVOID_GROW (x, y) px, x
        for his drift during the walk [batch 26-27: ~6 px/s in form 3]."""
        gx_, gy_ = HIGH_AVOID_GROW
        out = []
        for role, fl, b in boss.get("recs") or ():
            if not b or not (role == "attack" or (role in ("guard", "body", "hurt") and fl & 1)):
                continue
            if role == "attack" and abs((b[0] + b[2]) / 2.0 - boss["x"]) > TOUCH_NEAR_PX:
                continue   # (a shot flying off: not his body)
            out.append((b[0] - gx_, b[1] - gy_, b[2] + gx_, b[3] + gy_))
        return out

    def guess_spots(self, boss, f, spots):
        """The stand spots minus those near a guess-miss spot (by dx to the boss now), while a strike spot is left;
        none left: the list starts over (f["guess_dx"] cleared)."""
        gd = f.get("guess_dx")
        if not gd or not spots:
            return spots
        keep = [p for p in spots if all(abs((p[0] - boss["x"]) - dx) > GUESS_SPOT_PX for dx in gd)]
        hw, reach = boss.get("hw", 16.0), self.b.reach()
        if any(hw + 2 <= abs(p[0] - boss["x"]) <= hw + max(8.0, reach * 0.8) and abs(p[1] - boss["y"]) <= 96
               for p in keep):
            return keep
        del gd[:]
        return spots

    def guess_replan(self, boss, f, me, now_boxes, ln):
        """GUESS_MISSES guess-box misses in a row: body.hunt_air at the boss (under its current x, the jump plan, a
        reach hop, the B slot) instead of the same ground strike. A hit keeps the count (the air try again next
        round); a miss clears it (strikes again, from spots not tried), or keeps GUESS_MISSES - 1 while the boss is
        still above the ground swing (one more ground swing, then the air again). None (strike as usual) while a live
        or learned danger covers the spot under it and both sides (air_danger), until GUESS_FORCE misses in a row."""
        d, forced = self.air_danger(boss, f, me, now_boxes, ln)
        if d >= 1.0 and not forced:
            return None
        n = f["gmiss"]
        if forced:
            f["replans_forced"] = f.get("replans_forced", 0) + 1
        self.mode, self.doing = "fight", "replan"
        try:
            ok, why = self.b.hunt_air(boss["tag"], timeout=8.0, hook=self.observe)
        finally:
            self.mode, self.doing = "idle", None
        f["replans"] = f.get("replans", 0) + 1
        if ok:
            f.pop("inert", None)
        f["replan_hits"] = f.get("replan_hits", 0) + bool(ok)
        f["gmiss"] = GUESS_MISSES if ok else GUESS_MISSES - 1 if self.b.air_target(boss["tag"]) else 0
        return ok, "boss %s: re-plan after %d guess-box misses (no overlap): at it, x=%.0f y=%.0f (danger %.2f%s): %s" % (
            boss["name"], n, boss["x"], boss["y"], d, ", ignored after %d misses" % n if forced else "", why)

    def air_danger(self, boss, f, me, now_boxes, ln):
        """(danger, forced) for an air try at the boss: the least danger of under it and AIR_SIDE_PX either side (a
        grounded boss's own body box covers the floor right under it: Dracula BA7); forced when that is >= 1.0 and
        GUESS_FORCE guess misses in a row went by (the air try runs anyway)."""
        d = min(ln.danger(boss, boss["x"] + o, me["y"], now_boxes) for o in (0.0, -AIR_SIDE_PX, AIR_SIDE_PX))
        return d, d >= 1.0 and f.get("gmiss", 0) >= GUESS_FORCE

    def recover(self, s):
        """A death: wait for a respawn (HP back), the stage's end, or a timeout; learn what a death does."""
        me = s.get("me")
        self.deaths += 1
        where = (round(me["x"]), round(me["y"]), me.get("room")) if me else None
        if self.learn and where:
            hs_stage.keep(self.srec["deaths"], list(where), 50)
        self.log("  death %d at %s" % (self.deaths, where))
        t0 = self.b.now()
        moved_dead = 0.0
        while self.b.now() - t0 < 25.0:
            self.b.wait(0.5)
            s2 = self.b.read()
            if s2["kind"] != "stage":
                self.srec["death_kind"] = "stage over" if s2["kind"] in ("title", "menu") else self.srec["death_kind"]
                return s2["kind"]
            m2 = s2.get("me")
            if m2 and fin(m2["hp"]) and m2["hp"] > 0:
                self.srec["death_kind"] = "respawn"
                self.last_hp = m2["hp"]
                return "respawn"
            if m2 and me and math.hypot(m2["x"] - me["x"], m2["y"] - me["y"]) > 40:
                moved_dead += 1
                if moved_dead >= 2:
                    self.srec["death_kind"] = "skeleton"
                    self.heal_off = True
                    return "skeleton"
        return "timeout"

    # -- the loop
    def until_met(self, s):
        u = self.until
        me = s.get("me")
        if self.via and s["kind"] == "stage":
            return None   # (--via: the waypoints first, then the goal)
        if s["kind"] == "unreadable":   # (a gone game meets no goal, whatever happened before)
            return None
        if s["kind"] == "result":
            return u in ("clear", "boss_dead") or None
        if u == "boss_dead":
            return self.boss_dead or None
        if u == "boss" and me and me.get("room") in self.st.boss_area:
            return True
        if u.startswith("room:") and me and me.get("room") == int(u[5:]):
            return True
        return None

    def note(self, goal, ok, why):
        g = goal[0] if goal else "-"
        if goal and goal[0] in ("travel", "explore"):
            g += " room %s" % goal[1]
        elif goal and goal[0] == "chest":
            g += " %s" % goal[1]["tag"]
        elif goal and goal[0] in ("kill", "boss", "hunt"):
            g += " %s(%s)" % (goal[1]["tag"], goal[1]["name"])
        t = round(self.b.now() - self.t0, 1)
        if self.shots is not None and any(w in str(why) for w in ("stalled", "stuck")):
            self.shot("stuck", "%s: %s" % (g, str(why)[:120]))
        self.timeline.append([t, g, "ok" if ok else "no", why])
        del self.timeline[:-300]
        self.log("  %6.1f %-28s %s %s" % (t, g, "ok" if ok else "--", why))

    def run(self):
        self.t0 = self.b.now()
        rc, reason, goal, same = 2, "", None, 0
        last_key = None
        s = self.b.read()
        if s["kind"] != "stage" or not s.get("me"):
            return self.finish(1, "not in a stage (screen: %s)" % s["kind"], s)
        self.ev("start", "", s)
        gone = None   # (since when the game's memory has been unreadable)
        while True:
            if self.b.now() - self.t0 > self.minutes * 60:
                rc, reason = 2, "time limit: %.0f min" % self.minutes
                if self.until == "time":
                    rc, reason = 0, "--until time met: %g min played" % self.minutes
                break
            s = self.b.read()
            if s["kind"] == "unreadable":   # (closed or crashed: end now, not at the time limit)
                gone = self.b.now() if gone is None else gone
                if self.b.now() - gone >= GONE_S:
                    rc, reason = 2, "%s for %.0f s (game closed or crashed?)" % (GONE_REASON, GONE_S)
                    break
                self.b.wait(0.5)
                continue
            gone = None
            self.events(s)
            if self.hooks.drain(self.b.now() - self.t0, getattr(self.b, "release", None)):
                s = self.b.read()   # (a hook command took time: the stage as it is now)
            if s.get("me") and fin(s["me"].get("hpmax", float("nan"))):
                self.hpmax = s["me"]["hpmax"]   # (the live per-tick reads carry no max HP: keep the full read's)
            for t, e in list(self.boss_tags.items()):
                cur = next((x for x in s["enemies"] if x["tag"] == t), None)
                f = self.fights.get(e)
                if f and s["kind"] == "stage" and (cur is None or (fin(cur["hp"]) and cur["hp"] <= 0)):
                    if not self.boss_dead:
                        self.boss_dead_t = self.b.now()
                        self.ev("boss_dead", "", s)
                    self.boss_dead = True   # (gone or HP 0 after a fight started; a far boss can unload [guess])
                    if not f["won"]:
                        f["won"] = True
                        self.boss_done(e, f, True)
            m = self.until_met(s)
            if m:
                rc, reason = 0, "--until %s met" % self.until
                break
            if s["kind"] == "result":
                rc, reason = 1, "stage ended (result screen) before --until %s" % self.until
                break
            if s["kind"] == "menu" and self.after_clear(s):
                s, rc, reason = self.await_result(s)
                break
            if s["kind"] in ("title", "menu"):
                rc, reason = 1, "stage over (%s screen)%s" % (s["kind"], " after a death" if self.deaths else "")
                break
            me = s.get("me")
            if s["kind"] != "stage" or not me:
                self.b.wait(0.5)
                continue
            if self.boss_dead and self.until == "clear" and self.b.now() - self.boss_dead_t < 60.0 and                     not self.chest_up():
                self.b.wait(0.5, hook=self.observe)   # (the boss fell: the stage's end follows [guess: within 20 s])
                continue
            if fin(me["hp"]) and me["hp"] <= 0:
                if not self.dead:   # (a new death; a skeleton that plays on stays dead and is not counted again)
                    self.dead = True
                    self.ev("death", "", s)
                    if self.deaths >= self.max_deaths:
                        self.deaths += 1
                        rc, reason = 2, "death limit: death %d with --deaths %d" % (self.deaths, self.max_deaths)
                        break
                    what = self.recover(s)
                    self.note(("recover",), what in ("respawn", "skeleton"), "after a death: %s" % what)
                    if what == "timeout":
                        rc, reason = 2, "no respawn within 25 s after a death"
                        break
                    continue
            else:
                self.dead = False
            if me.get("room"):
                self.visited.add(me["room"])
            if getattr(self.b, "in_hazard", None) and self.b.now() >= self.esc_pause and self.b.in_hazard():
                ok, why = self.b.escape_hazard()   # (first: out of the spikes)
                self.escapes += 1
                self.esc_fails = 0 if ok else self.esc_fails + 1
                if self.esc_fails >= 3:   # (no way out found 3 times: a spot the map lacks, not a pit; 20 s off)
                    self.esc_pause, self.esc_fails = self.b.now() + 20.0, 0
                self.note(("escape",), ok, why)
                continue
            goal = self.choose(s)
            if goal is None and self.until == "time":   # (nothing to do: stand until the time is up)
                self.b.wait(0.5, hook=self.observe)
                continue
            if goal is None:
                if self.until == "explored":
                    rc, reason = 0, "--until explored met: every reachable room visited"
                else:
                    rc, reason = 2, ("nothing left to try: %s from room %s; rooms reached %s" % (
                        "the boss fell" if self.boss_dead else
                        ("boss area %s not reachable" % sorted(self.st.boss_area)) if self.st.boss_area else
                        "no boss found in the reachable rooms", me.get("room"), sorted(self.visited)))
                    if self.until == "clear" and (self.hunted or self.hunt_fails):
                        alive = [e for e in s["enemies"] if not e.get("boss") and e["tag"] not in self.boss_tags and
                                 fin(e["hp"]) and e["hp"] > 0]
                        reason += "; hunt: %d enemies killed, %d left alive%s" % (
                            self.hunted, len(alive), (" (given up after %d tries: %s)" % (HUNT_TRIES, ", ".join(
                                "%s(%s)" % (e["tag"], e["name"]) for e in alive[:6]))) if alive else
                            ", no stage end came")
                break
            key = (goal[0], (goal[1].get("tag") or goal[1].get("i")) if isinstance(goal[1], dict) else goal[1],
                   me.get("room"))
            same = same + 1 if key == last_key else 0
            last_key = key
            if same >= 12 and goal[0] not in ("boss", "hold", "via"):
                if goal[0] in ("travel", "explore"):
                    self.unreach.add(goal[1])
                elif goal[0] in ("kill", "hunt"):
                    self.cool[goal[1]["tag"]] = self.b.now() + 20
                self.note(goal, False, "same goal 12 times without progress: set aside")
                same = 0
                continue
            t_act = self.b.now()
            ok, why = self.act(goal, s)
            self.note(goal, ok, why)
            if getattr(self, "inert", None):
                if self.until == "time" or (self.until == "clear" and self.chest_up()):
                    self.inert = None   # (--until time plays on; a shown chest: choose() drops the inert one)
                    continue
                rc, reason = 2, self.inert
                break
            if self.b.now() - t_act < 0.05:   # (an action that took no time: let the game move on)
                self.b.wait(0.25, hook=self.observe)
        # A fresh read for the end: the time-limit, inert and recover exits hold a read from before the last action
        # (or recover), so a game that closed during it would end as "stage" with a plain verdict and pass hs_run's
        # dead-game checks. An unreadable end read is re-read for up to GONE_S (as in the loop) before it counts; an
        # exit inside a short unreadable gap (the time limit) gets the same test, so verdict and snapshot agree.
        if GONE_REASON not in reason:
            last, t_un = self.b.read(), self.b.now()
            while last["kind"] == "unreadable" and self.b.now() - t_un < GONE_S:
                self.b.wait(0.5)
                last = self.b.read()
            if last["kind"] == "unreadable":
                s, rc, reason = last, 2, "%s at the end (game closed or crashed?); %s" % (GONE_REASON, reason)
            elif s["kind"] == "unreadable":
                s = last   # (a short gap at the end and the game read again: not gone)
        return self.finish(rc, reason, s)

    def after_clear(self, s):
        """--until clear / boss_dead: a menu screen that may be the result book still opening (AB4 live 2026-12-07:
        the boss chest opened at 60.5 s, the next read 'menu' with the clock frozen, the result book on screen). Only
        after a clear sign (the boss fell, or a boss chest was shown, also when another player opened it), with the player not dead and no time-up
        (stage manager result -1); a stage over after a death or the time limit still fails at once."""
        return (self.until in ("clear", "boss_dead") and (self.chest_ok or self.chest_seen or self.boss_dead) and not self.dead
                and s.get("result") != -1)

    def await_result(self, s):
        """(s, rc, reason): wait up to RESULT_WAIT_S for the result screen after a clear; any other screen fails."""
        t0 = self.b.now()
        while self.b.now() - t0 < RESULT_WAIT_S:
            if s["kind"] == "result" or self.until_met(s):
                return s, 0, "--until %s met (the result screen came %.1f s after a menu screen)" % (
                    self.until, self.b.now() - t0)
            if s["kind"] not in ("menu", "loading", "stage") or s.get("result") == -1:
                break
            self.b.wait(0.5)
            s = self.b.read()
        return s, 1, "stage over (%s screen): no result screen within %.0f s after the clear" % (s["kind"], RESULT_WAIT_S)

    def boss_done(self, name, f, won):
        rec = self.mem.boss(name)
        rec["fights"] += 1
        if won:
            rec["won"] += 1
            if self.learn:
                hs_stage.keep(rec["fight_s"], round(self.b.now() - f["t0"], 1))

    def finish(self, rc, reason, s):
        if self.t0 is None:
            self.t0 = self.b.now()
        self.ev("end", "", s)
        self.hooks.drain(self.b.now() - self.t0, getattr(self.b, "release", None))
        for name, f in self.fights.items():
            if not f["won"]:
                self.boss_done(name, f, False)
        if rc == 0 and self.until == "clear":
            self.srec["clears"] += 1
        self.srec["boss_area"] = sorted(self.st.boss_area)
        saved = self.mem.save()
        rep = dict(result={0: "PASS", 1: "FAIL", 2: "GAVE UP"}[rc], rc=rc, reason=reason, until=self.until,
                   stage=self.st.name, seconds=round(self.b.now() - self.t0, 1),
                   game_clock=[s.get("elapsed"), s.get("limit")], deaths=self.deaths, kills=self.kills,
                   avoided=self.avoided, heals=self.heals, unsticks=self.unsticks, escapes=self.escapes,
                   hunted=self.hunted, backoffs=self.backoffs, dropped=sorted(self.dropped),
                   traps=getattr(self.b, "trap_report", lambda: None)(),
                   respawn_skips=self.respawn_skips, respawns=[list(x) for x in self.srec["respawns"]],
                   rooms_visited=sorted(self.visited), boss_area=sorted(self.st.boss_area),
                   boss_sources=[[a, sorted(b), c] for a, b, c in self.st.sources],
                   blocked=sorted([list(x) for x in self.blocked]),
                   fights={n: dict((k, round(v, 1) if isinstance(v, float) else v) for k, v in f.items()
                                   if k not in ("t0", "stalls")) for n, f in self.fights.items()},
                   death_kind=self.srec["death_kind"], learned_saved=saved, timeline=self.timeline[-60:],
                   no_fight=self.no_fight)
        if self.hooks:
            rep.update(snaps=self.hooks.taken, hooks=self.hooks.ran)
        if self.shots is not None:
            rep.update(shots=self.shots.taken, shots_dir=self.shots.folder)
        return rc, rep


def fmt_report(rep):
    out = ["%s play --until %s: %s" % (rep["result"], rep["until"], rep["reason"]),
           "  stage %s, %.0f s, game clock %s, deaths %d, kills %d (hunted %d), avoided %d, heals %d, unsticks %d, "
           "hazard escapes %d, back-offs %d, respawning enemies passed %d (%d spots known)" % (
               rep["stage"] or "?", rep["seconds"], "%s/%s" % tuple(
                   ("%.0f" % v) if isinstance(v, (int, float)) else "?" for v in rep["game_clock"]),
               rep["deaths"], rep["kills"], rep.get("hunted", 0), rep["avoided"], rep["heals"], rep["unsticks"],
               rep.get("escapes", 0), rep.get("backoffs", 0), rep.get("respawn_skips", 0),
               len(rep.get("respawns", []))),
           "  rooms visited %s; boss area %s" % (rep["rooms_visited"], rep["boss_area"])]
    tp = rep.get("traps")
    if tp:
        out.append("  traps (iron maidens): up to %d planned around, boxes %s; states per poll %s; %d of %d ticks with "
                   "the player caught, %d in a trap's box; grabs own %d / boss %d, ticks own %d / boss %d / other %d"
                   % (tp["max"], tp["boxes"], tp["states"], tp["trapped"], tp["ticks"], tp["in_box"],
                      tp.get("grabs_own", 0), tp.get("grabs_boss", 0), tp.get("trapped_own", 0),
                      tp.get("trapped_boss", 0), tp.get("trapped_other", 0)))
    if rep.get("no_fight"):
        out.append("  --no-fight: walked the route only (no strikes, fights or dodges)")
    for n, f in rep["fights"].items():
        out.append("  boss %s: %s, %d rounds, %d swings, %d hits taken (%.0f HP)" % (
            n, "beaten" if f["won"] else "not beaten", f["rounds"], f["swings"], f["hits"], f["taken"]))
        if f.get("ai_states"):
            out.append("    its states seen (frames): %s; modes: %s" % (
                ", ".join("%s:%d" % kv for kv in sorted(f["ai_states"].items(), key=lambda kv: int(kv[0]))),
                ", ".join("%s:%d" % kv for kv in sorted(f.get("ai_modes", {}).items(), key=lambda kv: int(kv[0])))))
        if f.get("swing_log"):
            sl = f["swing_log"]
            out.append("    swings logged %d: %d dealt damage (%.0f HP)" % (
                len(sl), sum(1 for w in sl if w["dealt"] > 0), sum(max(0.0, w["dealt"]) for w in sl)))
        if f.get("part_log"):   # (T-sense-boss-weak-points: what each hurt part took, this fight)
            out.append("    parts struck (swings/HP): %s" % ", ".join(
                "%s %d/%.0f" % (k, v[0], v[1]) for k, v in sorted(f["part_log"].items(), key=lambda kv: -kv[1][1])))
        if f.get("hit_states"):
            out.append("    hits taken by its state (hits/HP): %s; by kind: %s" % (
                ", ".join("%s:%d/%.0f" % (k, v[0], v[1]) for k, v in sorted(
                    f["hit_states"].items(), key=lambda kv: (not kv[0].isdigit(), int(kv[0]) if kv[0].isdigit() else 0))),
                ", ".join("%s %d" % kv for kv in sorted(f.get("hit_kinds", {}).items()))))
    if rep["blocked"]:
        out.append("  blocked links: %s" % rep["blocked"])
    if rep["death_kind"]:
        out.append("  a death here: %s" % rep["death_kind"])
    return out


# ------------------------------------------------------------------------------------------------- live body
def open_sense(args):
    """The sense play reads through: the game API with --api-access (OpenHoD), else the game's memory."""
    if not getattr(args, "api_access", None):
        return ObservingSense(hs.open_reader(args))
    import hs_api

    class ObservingApiSense(hs_api.ApiSense):
        """hs_api.ApiSense whose every frame() also goes to the callback (as ObservingSense)."""

        cb = None

        def frame(self, everything=False, tries=3):
            fr = hs_api.ApiSense.frame(self, everything, tries)
            if self.cb:
                self.cb(fr)
            return fr
    sn = hs_api.open_sense(args.api_access, cls=ObservingApiSense)
    try:
        sn.need_play("play")   # (said once, before the pad or the stage is touched)
    except hs_api.ApiGap as e:
        sn.close()
        raise SystemExit("FAIL play: %s" % e)
    return sn


class ObservingSense(hs.Sense):
    """hs.Sense whose every frame() also goes to a callback (the agent's per-tick hook), whoever reads it."""

    def __init__(self, m, cb=None):
        hs.Sense.__init__(self, m)
        self.cb = cb

    def frame(self, everything=False, tries=3):
        fr = hs.Sense.frame(self, everything, tries)
        if self.cb:
            self.cb(fr)
        return fr


class StallWatch:
    """Stand-still dodges ("stop", "go", "crouch", "guard") in a row with the player within 12 px: after N the walk
    is stalled [game 2026-12-06 PL3: 11 "stop" dodges at x=2174 in front of a static boss box, then death]. A dodge
    that moves the player (jump, backdash, ...) or a step away resets it."""

    STILL = ("stop", "go", "crouch", "guard")

    def __init__(self, n=3, px=12.0):
        self.n, self.px, self.x0, self.count = n, px, None, 0

    def add(self, opt, x):
        if opt not in self.STILL or self.x0 is None or abs(x - self.x0) > self.px:
            self.x0, self.count = x, (1 if opt in self.STILL else 0)
            return None
        self.count += 1
        if self.count >= self.n:
            self.x0, self.count = None, 0
            return "stalled at x=%.0f: %d %s dodges in a row" % (x, self.n, opt)
        return None


class LiveBody:
    """The game: reads through ObservingSense, moves with hs_nav.Nav (a subclass whose tick can be interrupted),
    strikes with hs.Actor.strike, heals with hs_act.use_item."""

    def __init__(self, sn, act, grid, nm, stage, log=print, files=None, make_map=None):
        import hs_nav
        import hs_ride
        self.sn, self.a, self.g, self.nm, self.st, self.log = sn, act, grid, nm, stage, log
        self.files, self.make_map = files, make_map   # (stage-file gimmicks; make_map() reads the stage anew)
        self.rules = hs_stage.RuleBosses((files or {}).get("rules"))   # (boss-rules placements: bosses, boss byte or not)
        self.hook, self.pending, self._reach = None, None, (None, 0.0, {})
        self.no_fight = False   # (play --no-fight: travel walks with no dodges, see _go)
        sn.cb = self._on_frame
        body = self

        class PlayNav(hs_ride.RideNav, hs_nav.Nav):   # (ride moves when the map is an hs_ride.RideMap)
            def dodge(self, opt, me, threats, t_hit, d=0):
                if not hasattr(self, "stall"):
                    self.stall = StallWatch()
                why = self.stall.add(opt, me["x"])
                if why:
                    raise hs_nav.Nav.Event(why)
                return hs_nav.Nav.dodge(self, opt, me, threats, t_hit, d)

            def tick(self, btns, react=None):
                me = hs_nav.Nav.tick(self, btns, False if getattr(self, "no_dodge", False) else react)
                r = body.pending
                if r and str(r).startswith("engage") and getattr(self, "airborne", False):
                    r = None   # (an engage waits for the landing: it cut GC3's x2 climbs short [air trace 2026-12-07])
                if r:
                    body.pending = None
                    raise hs_nav.Nav.Event(r)
                return me
        self.Nav = PlayNav

    def now(self):
        return self.a.now()

    def release(self):
        """Every button up (before a hook command drives the game)."""
        self.a.pad.hold([])

    def snap_of(self, fr):
        api = hasattr(self.sn, "api")
        mem, me, ens, atk = None if api else self.sn.mem, None, [], []
        rules = getattr(self, "rules", None)
        if rules is not None and rules.rules:   # (the enemies first seen this frame share the rows, nearest first)
            rules.see([(e.get("handle", e["tag"]), e["name"], e["x"], e["y"]) for e in fr["entities"] if e["kind"] == "E" and
                       fin(e["x"], e["y"], e["hp"]) and e["hp"] > 0 and not hs_stage.is_boss(self.sn, e)])
        for e in fr["entities"]:
            if e["kind"] == "P" and e["slot"] == self.a.player and fin(e["x"], e["y"]):
                me = dict(x=e["x"], y=e["y"], hp=e["hp"], hpmax=float("nan"), mp=float("nan"), mpmax=float("nan"),
                          face=e["face"], state=e.get("state"),
                          room=self.g.room(hs.cell(e["x"]), hs.cell(e["y"] - 1)))
            elif e["kind"] == "E" and fin(e["x"], e["y"], e["hp"]) and e["hp"] > 0:
                hb, _ = hs.hurt_box(e)
                ens.append(dict(tag=e["tag"], name=e["name"], x=e["x"], y=e["y"], hp=e["hp"], hpmax=e["hpmax"],
                                vx=e.get("vx", 0.0), face=e["face"],
                                boss=hs_stage.is_boss(self.sn, e) or (rules is not None and
                                                                                   rules.is_boss(e.get("handle", e["tag"]), e["name"])),
                                room=self.g.room(hs.cell(e["x"]), hs.cell(e["y"] - 1)),
                                hw=(hb[2] - hb[0]) / 2.0 if hb else 16.0))
                rd = BOSS_AI_READS.get(str(e["name"]).split(".")[0].lower())
                if api:   # (OpenHoD: the same words by name, stage.enemies)
                    import hs_api_play
                    ai, ex = hs_api_play.boss_words(e)
                    if ai:
                        ens[-1]["ai"] = ai
                else:
                    if rd:   # (its own state and mode words: which attacks it really starts)
                        ens[-1]["ai"] = (mem.s32(e["obj"] + rd[0]), mem.s32(e["obj"] + rd[1]))
                    ex = boss_extra(mem, e["obj"], str(e["name"]).split(".")[0].lower())
                if ex is not None:
                    ens[-1]["extra"] = ex
                if rd or ens[-1]["boss"]:   # (a boss's own records, each apart: which part a swing can damage)
                    ens[-1]["recs"] = [(r["role"], r.get("flags", 0), r["box"]) for r in e.get("boxes", [])
                                       if r.get("box")]
        # What hurts the player: attack records, and hurt records with 0x1 (contact damage), as hs.attack_boxes and
        # nav's threats count them [Gergoth damage 2026-12-06: most learned fafni hits were 18 HP with the player
        # within 45 px of his centre; his body was no danger here, so strike spots sat where nav stop-dodged].
        for r in fr["records"]:
            if str(r.get("who", "")).startswith("P"):
                continue
            if r["role"] == "attack":
                atk.append(dict(box=r["box"], who=r.get("who"), kind="attack", src=r.get("src")))
            elif r["role"] == "hurt" and r.get("flags", 0) & 1:
                atk.append(dict(box=r["box"], who=r.get("who"), kind="contact", src=r.get("src")))
        # (records with no entity behind them (a shot's own boxes): kept for the boss fight's log, to see whether
        # a boss's shots have a hurt box a swing can break [game 2026-12-06 LEG: Legion's walking corpses])
        loose = [(r["role"], r.get("flags", 0), r["box"]) for r in fr["records"]
                 if r.get("who", "-") == "-" and r.get("box")][:200]
        return dict(kind="stage", me=me, enemies=ens, attacks=atk, loose=loose)

    def _on_frame(self, fr):
        if self.hook:
            r = self.hook(self.snap_of(fr))
            if r and not self.pending:
                self.pending = r

    def read(self):
        import hs_act
        import hs_scene
        hook, self.hook = self.hook, None
        try:
            s = self.snap_of(self.sn.frame(tries=1))
        finally:
            self.hook = hook
        st = hs_scene.state(self.sn, self.g)
        s.update(kind=st["kind"], elapsed=st["elapsed"], limit=st["limit"], result=st["result"])
        p = hs_act.player(self.sn, self.a.player)
        if p and s["me"]:
            s["me"].update(hp=p["hp"], hpmax=p["hpmax"], mp=p["mp"], mpmax=p["mpmax"])
        return s

    def reach_rooms(self):
        me = self.a.me()
        n = self.nm.node_at(me["x"], me["y"]) if me else None
        if not n:
            return {}
        key, t, val = self._reach
        if key == n["key"] and self.now() - t < 15.0:
            return val
        costs = self.nm.reach(n["key"], limit=60000)
        out = {}
        for k, c in costs.items():
            r = self.nm.nodes[k]["room"]
            if r and c < out.get(r, 1e18):
                out[r] = c
        self._reach = (n["key"], self.now(), out)
        return out

    def _nav(self, react=True):
        nav = self.Nav(self.a, self.nm, react=react, hits_fail=False, log=self.log)
        nav.no_dodge = not react   # (goto's settle asks for dodges itself: PlayNav.tick turns them all off)
        nav.push_through = self.no_fight   # (--no-fight: an enemy no jump clears is walked through, Nav.push_through)
        return nav

    def _go(self, goal, what, target, timeout, hook, react=True):
        self.hook, self.pending = hook, None
        try:   # (--no-fight: no dodges either; a stop/guard dodge stalls the walk, and keep_alive takes the hits)
            return self._nav(react and not self.no_fight).goto(goal, what, target, timeout=timeout)
        finally:
            self.hook, self.pending = None, None

    def escape_xy(self, x, y, tol=8.0, timeout=10.0, hook=None):
        """travel_xy with no dodges: a walk out of a crowd (Agent.back_off). Inside one every step predicts a contact
        hit, the dodge is "stop", and three stops end the walk as stalled where it stands [game: sense_hunt HC
        2026-12-07 22:00, 20 Creatures: 3 back-offs, none left the crowd, "dodge: stop" x2 each, death at t 29.6]."""
        return self._go(lambda n: abs(n["x"] - x) <= max(tol, 8.0) and abs(n["y"] - y) <= 24 and not n["low"],
                        "x=%.0f y=%.0f" % (x, y), (x, y), timeout, hook, react=False)

    def travel_room(self, room, timeout=30.0, hook=None):
        return self._go(lambda n: n["room"] == room and not n["low"], "room %d" % room, None, timeout, hook)

    def travel_xy(self, x, y, tol=8.0, timeout=10.0, hook=None, avoid=None):
        """avoid: boxes the route may not pass through (planned as hurt areas for this walk only: Agent.high_part's
        boss body, which a route to the ledge in front of him otherwise crosses [GTC 4 batch 27 RYU_OWN: every route
        from behind him went over the ledge he stood under, "jump L release 64 px", into his contact boxes])."""
        goal = lambda n: abs(n["x"] - x) <= max(tol, 8.0) and abs(n["y"] - y) <= 24 and not n["low"]  # noqa: E731
        if not avoid or not hasattr(self.nm, "learned_hurt"):
            return self._go(goal, "x=%.0f y=%.0f" % (x, y), (x, y), timeout, hook)
        keep, av = list(self.nm.learned_hurt), [tuple(b) for b in avoid]
        tr = set(getattr(self.nm, "trap_hurt", []))
        self._set_hurt(keep + av)
        try:
            return self._go(goal, "x=%.0f y=%.0f around %d box(es)" % (x, y, len(av)), (x, y), timeout, hook)
        finally:   # (areas learned during the walk stay; the boss boxes go; a trap area that sync_traps dropped meanwhile too)
            now_tr = getattr(self.nm, "trap_hurt", [])
            k2 = [b for b in keep if b not in tr or b in now_tr]
            self._set_hurt(k2 + [b for b in self.nm.learned_hurt if b not in k2 and tuple(b) not in av])

    def _set_hurt(self, boxes):
        """nm.learned_hurt = boxes, with the plan cache and node dangers cleared (as NavMap.note_hit does)."""
        self.nm.learned_hurt = list(boxes)
        self.nm.cache.clear()
        for nd in self.nm.nodes.values():
            nd.pop("danger", None)

    def air_target(self, tag, aim=None):
        """aim: one hurt part (hs.aimed_box) instead of the whole hurt box. True when the target's whole hurt box is above a ground swing's box (hs_act.attack_box: y - up .. y - down
        of the learned reach): a flyer, or a tall body's only hurt part up high. Then only a jump or a thrown
        sub-weapon/soul reaches it (user 2026-12-06: "jump and attack enemies in mid air"; "sub weapons like the bone
        that can help hit enemies in the air")."""
        import hs_act
        up = hs_act.reach_run(self.a, "x", self.a.char_id())[2]   # (cut to a missing swing's real up: short_up)
        for i in range(AIR_READS):
            # (air only when every hurt record is above the swing in AIR_READS reads: a record off the body for a
            # few frames (a form-3 move's hurt box ~70 px up and in front) sent a ground boss to jump attacks that
            # never landed [GTC 4 batch 22 RYU_OWN: 28 of 30 swings "jump attack: no hit", Ryukotsuki at y 737])
            if i:
                getattr(self.a, "sleep", lambda s: None)(AIR_READ_GAP)
            me, t = self.a.me(), self.a.target(tag)
            if not me or not t:
                return False
            boxes = [] if aim else [r["box"] for r in t.get("boxes", ()) if r.get("role") == "hurt"]
            if not boxes:
                hb, _ = hs.aimed_box(t, aim)
                boxes = [hb] if hb else []
            if not boxes or any(not (b[3] < me["y"] - up + 4.0) for b in boxes):   # (a NaN read: not air)
                return False
        return True

    def air_strike(self, tag, timeout):
        """A jump (or dive) attack planned on the target's track (hs_act.intercept); when it finds no plan or misses,
        the first usable B slot (sub-weapon or soul, needs MP) thrown at it (hs_act.cast). No ground plan: the target
        is already above the ground swing (air_target), and a ground plan there only misses (Dracula's head, BA7)."""
        import hs_act
        aimed = self.aim_note(tag)
        # (a throw whose arc this run passes through the box goes first: the sub attacks arc up to a box the sword
        # misses (user 2026-12-09); with no arc learned yet it is skipped, and the throw after the jump learns it)
        pre = self._aimed_throw(tag)
        if pre and pre[0]:
            return True, "aimed throw%s: %s" % (aimed, pre[1])
        ok, why = hs_act.intercept(self.a, self.sn, tag, "x", ("jump", "dive"), timeout=min(timeout, 8.0),
                                   log=self.log, max_travels=0)   # (no nav of its own: autoplay's travel dodges)
        if ok:   # (intercept is ok only on a read HP drop)
            return True, "jump attack%s: %s" % (aimed, why)
        return self._throw(tag, ok, "%sjump attack%s: %s" % (("aimed throw first: %s; " % pre[1]) if pre else "",
                                                           aimed, why))

    def aim_note(self, tag):
        """' (at box [..] from SRC; hurt records [..])': the target's aimed box and hurt records relative to its x/y
        (x by its facing) when the air strike starts, so a run's log says what the jump plan aimed at."""
        t, me = self.a.target(tag), self.a.me()
        if not t or not fin(t.get("x"), t.get("y")):
            return ""
        fc = -1 if (t.get("face") or 1) < 0 else 1

        def rel(b):
            if not fin(*b):
                return "[?]"
            xs = sorted(((b[0] - t["x"]) * fc, (b[2] - t["x"]) * fc))
            return "[%d,%d,%d,%d]" % (round(xs[0]), round(b[1] - t["y"]), round(xs[1]), round(b[3] - t["y"]))
        import hs_act
        hb, src = hs.aimed_box(t)
        recs = [rel(r["box"]) for r in t.get("boxes", ()) if r.get("role") == "hurt"]
        # (its guards and touch boxes too: where a swing is blocked, and where the take-off is hurt [RYU_OWN batch 25:
        # boxes_seen's cap was full before the guards came])
        gs, ts = [rel(b) for b in hs_act.guard_boxes(t)], [rel(b) for b in hs_act.touch_boxes(t)]
        return " (at box %s from %s; hurt records %s; guards %s; touch %s; player y-%s)" % (
            rel(hb) if hb else "-", src, ",".join(recs) or "none", ",".join(gs) or "none", ",".join(ts) or "none",
            "%.0f" % (me["y"] - t["y"]) if me and fin(me.get("y")) else "?")

    def _b_slot(self):
        import hs_act
        _, rows_ = hs_act.attacks(self.sn, self.a.player)
        return next((x for x in rows_ if x["slot"] in (8, 9, 10, 11) and x["item"] and x["usable"]), None)

    def _aimed_throw(self, tag):
        """hs_act.aimed_cast with the first usable B slot: (ok, why) when it threw, None when there was nothing to
        aim with (no usable slot, no arc learned this run, or no spot from which the arc passes through the box)."""
        import hs_act
        r = self._b_slot()
        if not r or not hs_act.arc_of(self.a, hs_act.arc_key(r, self.a.char_id())):
            return None   # (no arc yet: the plain throw learns it)
        ok2, why2 = hs_act.aimed_cast(self.a, self.sn, tag, r["slot"], log=self.log)
        if ok2 is None:
            self.log("  aimed throw: %s" % why2)
            return None
        return (ok2 and " hp " in why2 and " not hit" not in why2), "threw %s" % why2

    def _throw(self, tag, ok, why):
        """The first usable B slot (sub-weapon or soul, needs MP) thrown at the target: from a spot where this run's
        learned arc passes through its box (hs_act.aimed_cast), else straight at it from here (hs_act.cast, which
        learns the arc)."""
        import hs_act
        r = self._b_slot()
        if not r:
            return ok, "%s (no usable sub-weapon or soul to throw)" % why
        pre = self._aimed_throw(tag)
        if pre:
            return pre[0] or ok, "%s; then %s" % (why, pre[1])
        ok2, why2 = hs_act.cast(self.a, self.sn, slot=r["slot"], at=tag)
        hit = ok2 and " hp " in why2 and " not hit" not in why2
        return hit or ok, "%s; then threw %s" % (why, why2)

    def hunt_air(self, tag, timeout=12.0, hook=None):
        """--until clear's hunt of a target above the ground swing (air_target: a flyer hovering high). The live AB4
        run 2026-12-06 23:58 (DLL_FCbat at y=500, the player on the floor at y=736, 286 px to the side) gave up after
        4 x 15 s: each strike was air_strike's 6 s intercept with no travel of its own (max_travels 0), so the player
        never left x=264 and no plan was ever found. Here, within the time given: (1) walk to a floor spot under it
        (within 48 px of its x, at or below it); (2) hs_act.intercept with its jump plan first and its own travel
        (max_travels 2: under a flyer, ahead of a roosting one); (3) no plan (higher than a jump's swing reaches): a
        reach hop under it, a full jump, the air jump and the swing near the top (hits a low enough one; it may also
        wake a hanging one whose zone is below it [guess: DLL_FCbat's wake zone is not read from its code yet]);
        (4) the B slot as air_strike. (ok, why); ok only on a read HP drop."""
        import hs_act
        self.hook = hook
        try:
            t0, notes = self.now(), []
            me, t = self.a.me(), self.a.target(tag)
            if not me or not t:
                return False, "no live enemy %s" % tag
            if abs(t["x"] - me["x"]) > 48:
                tx, ty = t["x"], t["y"]
                ok, why = self._go(lambda n, x=tx, y=ty: abs(n["x"] - x) <= 48 and n["y"] - y >= -8 and not n["low"],
                                   "under %s" % tag, (tx, ty), min(10.0, max(2.0, timeout / 3.0)), hook)
                notes.append("under it: %s" % why)
            left = timeout - (self.now() - t0)
            if left < 2.0:
                return False, "air hunt: " + "; ".join(notes + ["no time left for a jump plan"])
            far = self.above_every_swing(tag)
            if far:   # (a hanging DLL_FCbat 236 px up never wakes from the floor nor a hop: only a throw reaches it)
                return self._throw(tag, False, "air hunt: " + "; ".join(notes + [far]))
            # (no ground plan, as air_strike: every caller picked the air try after ground swings missed. The planned
            # up reach is the learned one, which only widens (84 px), so a ground plan "reached" Dracula's head 69-79
            # px up while the real swing showed 58 px up: every BA7 2026-12-07 23:44 plan was a ground miss. Neither
            # can air_target gate it: the same 84 px puts that head (bottom y 667, feet 736) under the air line 656.
            # A jump plan still reaches a low target late in the jump, as the lift falls back to 0)
            ok, why = hs_act.intercept(self.a, self.sn, tag, "x", ("jump", "dive"),
                                       timeout=min(left - 1.0, 12.0), log=self.log, max_travels=2)
            notes.append("jump plan: " + why)
            if ok:
                return True, "air hunt: " + "; ".join(notes)
            if "no plan found" in why and self.a.target(tag):
                ok, why = self.reach_hop(tag)
                notes.append(why)
                if ok:
                    return True, "air hunt: " + "; ".join(notes)
            return self._throw(tag, False, "air hunt: " + "; ".join(notes))
        finally:
            self.hook, self.pending = None, None

    def above_every_swing(self, tag):
        """A reason string when the target hangs still (|vx|, |vy| < 15) with its whole hurt box above the reach hop's
        swing (the feet - rise to the apex - air jump rise - the swing's learned up reach, less 4 px), else None. Then
        neither the jump plan nor the hop can hit it, and a DLL_FCbat there never comes down: it wakes only for a
        player in its room at -27 < player y - its y < 96 and |dx| < 160 (docs/research/ai_copies/DLL_FCbat.md state
        0), which from a floor 236 px under it (AB4 2026-12-06 23:58, y 500) even the hop's 119 px never makes."""
        import hs_act
        import hs_nav
        me, t = self.a.me(), self.a.target(tag)
        if not me or not t:
            return None
        hb, _ = hs.hurt_box(t)
        if not hb or abs(t.get("vx") or 0.0) >= 15 or abs(t.get("vy") or 0.0) >= 15:
            return None
        m = hs_nav.Model(self.a.char_id())
        lift = max(m.rise, getattr(m, "rise_full", m.rise)) + m.rise2 + hs_act.reach_run(self.a, "x", self.a.char_id())[2]
        top = me["y"] - lift
        if hb[3] >= top - 4.0:
            return None
        # (any stand spot (a ledge, a platform) near it from which the hop reaches it: intercept's own travel climbs
        # there; only with none is the throw the one way left [review 2026-12-07: an enemy on a high ledge])
        cx = (hb[0] + hb[2]) / 2.0
        nodes = getattr(getattr(self, "nm", None), "nodes", None) or {}
        for n in nodes.values():
            if not n.get("low") and abs(n["x"] - cx) <= 160 and n["y"] >= hb[1] and hb[3] >= n["y"] - lift - 4.0:
                return None
        return "out of every swing's reach: its hurt box ends at y=%.0f, over the reach hop's top y=%.0f, and no " \
               "stand spot within 160 px gets a swing to it (hanging still; no jump plan, no hop)" % (hb[3], top)

    def reach_hop(self, tag):
        """The highest swing there is: face the target, a full jump (A held), the air jump at its top and the X move
        at the second rise's top (lift about rise + rise2 = 108 px with Soma's model; Simon's reach adds up 28 px
        [game AC9a: seen 59/-24/28/4]). (ok, why); ok only on a read HP drop."""
        import hs_nav
        a = self.a
        me, t = a.me(), a.target(tag)
        if not me or not t:
            return False, "reach hop: %s gone" % tag
        m = hs_nav.Model(a.char_id())
        d = 1 if t["x"] >= me["x"] else -1
        hp0, y0 = t.get("hp"), me["y"]
        a.press([("F", 25), ("_", 30)], d)
        a.pad.hold(["A"])
        a.sleep(max(0.1, m.v0 / m.gravity))   # (A held to the top of the first rise)
        a.pad.hold([])
        a.sleep(0.05)
        a.pad.hold(["A"])
        a.sleep(max(0.1, m.v1 / m.gravity * 0.6))
        for b, ms in hs.MOVES["x"][0]:
            a.pad.hold([] if b == "_" else [("R" if d > 0 else "L") if x == "F" else x for x in b.split("+")] + ["A"])
            a.sleep(ms / 1000.0)
        a.pad.hold([])
        top = y0
        t1 = self.now()
        while self.now() - t1 < 1.0:
            m2 = a.me()
            if m2:
                top = min(top, m2["y"])
            a.sleep(1 / 30.0)
        t2 = a.target(tag)
        hp1 = t2.get("hp") if t2 else None
        rose = "rose %.0f px" % (y0 - top)
        if t2 is None:
            return False, "reach hop: %s, %s gone after it (no HP drop read)" % (rose, tag)
        if fin(hp0) and fin(hp1) and hp1 < hp0:
            return True, "reach hop: %s, hp %.0f -> %.0f" % (rose, hp0, hp1)
        return False, "reach hop: %s, no hit (%s at x=%.0f y=%.0f)" % (rose, tag, t["x"], t["y"])

    def strike(self, tag, timeout=6.0, hook=None, closer=0.0, aim=None, clear=False):
        """aim: a part key (choose_part, Agent.high_part): the swing aims at that hurt part, from the platform the
        player stands on (its stand x kept on it: ledge_span); clear (high_part's aims only): standing where the swing
        reaches it without touching the target's guard boxes when there is such a spot (hs.clear_stand)."""
        import hs_act
        self.hook = hook
        try:
            fn = part_aim(aim) if aim else None
            if self.air_target(tag, fn):
                return self.air_strike(tag, timeout)
            span = self.ledge_span() if fn else None   # (guards only on a ledge: a clear stand never walks off it)
            ok, why = self.a.strike(tag, "x", timeout=timeout, closer=closer,
                                    **(dict(aim=fn, clamp=span, **(dict(guards=hs_act.guard_boxes)
                                                                   if clear and span else {})) if fn else {}))
            if not ok and "stuck" in why:   # (pushed against the target's body, short of the planned stand x
                #                               [game 2026-12-06 PL3 rerun: "approach E3(asyu.200): stuck at x=2446"]:
                #                               swing from here when the target is within reach of the body)
                me, e = self.a.me(), self.a.target(tag)
                if me and e and abs(e["x"] - me["x"]) <= self.reach() + 64:
                    d = 1 if e["x"] >= me["x"] else -1
                    self.a.press([("F", 25), ("_", 30)] + list(hs.MOVES["x"][0]), d)   # (face it, then the move)
                    self.a.sleep(0.4)
                    return False, why + "; swung from there"
            return ok, why
        finally:
            self.hook, self.pending = None, None

    def switches(self):
        """The stage file's switches: [{i, kind, x, y, room}] (SWITCH_KINDS)."""
        out = []
        for i, (n, x, y, _p) in enumerate((self.files or {}).get("gimmicks") or ()):
            k = n.lstrip("+")
            if k in SWITCH_KINDS and (x or y):
                out.append(dict(i=i, kind=k, x=float(x), y=float(y), room=hs_stage.room_at(self.g, x, y - 8)))
        return out

    def solids_now(self):
        import hs_nav
        return {s["obj"]: s for s in hs_nav.live_solids(self.sn)}

    def shown_chest(self):
        """The boss chest that is shown and still closed (hs_act.chests), or None."""
        import hs_act
        try:
            return next((c for c in hs_act.chests(self.sn) if c["style"] == 4 and c["shown"] and not c["opened"] and
                         hs.fin(c["x"], c["y"])), None)
        except Exception:
            return None

    def open_chest(self, c):
        import types
        import hs_act
        return hs_act.open_chest(self.a, self.sn, self.g, types.SimpleNamespace(no_react=False), c["tag"], 40.0)

    def use_switch(self, sw, hook=None):
        """Go to a switch and use it once: stand on it (footSwitch); a lever (switch) is used at its button prompt: the
        player's point inside its w3/w4 box (x +-w3, y-w4..y) makes the prompt, RT confirms it after its 0.2 s appear
        animation; attacks do nothing to it [code 823A7D70, 823A8158; GIMMICK_NAV.md "Switches"; game 2026-12-06
        GS3: hit + Up at x 1145 did nothing]. Then a hit and Up as fallbacks (other switch kinds). A change = a
        collision object appeared, went or moved over 4 px, or the override cells changed; then the map is rebuilt
        (make_map). (ok, why)."""
        ok, res = self.travel_xy(sw["x"], sw["y"], tol=20.0, timeout=30.0, hook=hook)
        if not ok:
            return False, "switch #%d (%s): not reached (%s)" % (sw["i"], sw["kind"], res)
        b0 = self.solids_now()
        self.wait(0.5, hook=hook)
        before, cells0 = self.solids_now(), self._cells()
        busy = {o for o in before if o in b0 and before[o]["box"] and b0[o]["box"] and
                max(abs(u - v) for u, v in zip(before[o]["box"], b0[o]["box"])) > 0.5}   # (moving floors: not a sign)
        tries = [("stand", [])] if sw["kind"] == "footSwitch" else (
            [("RT at its prompt", "prompt")] if sw["kind"] == "switch" else []) + [("hit", None)] + (
            [("up", [("U", 400), ("_", 200)])] if sw["kind"] in ("switch", "searchSwitch") else [])
        notes = []
        for what, steps in tries:
            me = self.a.me()
            d = (1 if sw["x"] >= me["x"] else -1) if me and abs(sw["x"] - me["x"]) > 2 else (me or {}).get("face", 1)
            if steps == "prompt":
                notes.append(self._prompt_rt())
                steps = []
            if steps is None:
                steps = [("F", 25), ("_", 30)] + list(hs.MOVES["x"][0])   # (face it, then the plain attack)
            if steps:
                self.a.press(steps, d)
            self.wait(1.5, hook=hook)
            after = self.solids_now()
            moved = [o for o in (set(before) | set(after)) - busy if o not in before or o not in after or not (
                before[o]["box"] and after[o]["box"]) or before[o]["on"] != after[o]["on"] or
                max(abs(u - v) for u, v in zip(before[o]["box"], after[o]["box"])) > 4.0]
            if moved or self._cells() != cells0:
                self.wait(1.0, hook=hook)   # (let a gate finish opening before it is read as still)
                self._settle_water(hook)
                self.rebuild_map()
                return True, "switch #%d (%s) used by %s: %d objects changed" % (sw["i"], sw["kind"], what,
                                                                                 len(moved))
        return False, "switch #%d (%s): nothing changed after %s (%s%s)" % (
            sw["i"], sw["kind"], " + ".join(w for w, _ in tries), "".join(n + "; " for n in notes),
            self._near_records(sw))

    def _settle_water(self, hook=None, limit=20.0):
        """While a water collider moves (Chapter 1's sluice: pool A drains, pool B fills over the waterfall's start
        animation + 5 s [code 823B5B60]), wait until it has been still for 1 s (up to limit s): the map is then rebuilt
        with the full pool as water cells (hs_nav.SolidGrid)."""
        import hs_nav

        def boxes():
            return {s["obj"]: s["box"] for s in hs_nav.live_solids(self.sn) if s.get("water") and s["box"]}
        t0, prev, still = self.a.now(), boxes(), 0
        while self.a.now() - t0 < limit and prev:
            self.wait(0.5, hook=hook)
            cur = boxes()
            same = set(cur) == set(prev) and all(
                max(abs(u - v) for u, v in zip(cur[o], prev[o])) <= 0.5 for o in cur)
            still = still + 1 if same else 0
            if still >= 2:
                break
            prev = cur

    def _prompt_rt(self):
        """Wait for the use prompt (player +2968 = 0xB98, the prompt widget's handle, -1 none; up to 1 s), 0.3 s for
        its appear animation, then tap RT [code 82460B38 -> 825A0E88; RT as for mirrors and items: hs_nav MOVE_KEYS
        "warp"]. Returns what was seen, for the log."""
        import hs_act
        p = hs_act.player(self.sn, self.a.player)
        if not p:
            return "prompt: no player read"
        t1, seen = self.a.now(), False
        while self.a.now() - t1 < 1.0:
            if hasattr(self.sn, "api"):   # (OpenHoD: stage.players' use_prompt)
                seen = bool((self.sn.player_row(self.a.player) or {}).get("use_prompt"))
            else:
                seen = self.sn.mem.u32(p["e"] + 2968) not in (None, 0, 0xFFFFFFFF)
            if seen:
                break
            self.a.sleep(0.05)
        self.a.sleep(0.3)
        self.a.press([("RT", 120), ("_", 100)], 1)
        return "prompt %s, RT pressed" % ("seen" if seen else "not seen (+2968 stayed -1)")

    def _near_records(self, sw, r=64.0):
        """Evidence for a switch that did nothing: where the player stands and the hit records within r px of the
        switch (role, flags, owner), so a run shows whether it has a box a swing can touch [game 2026-12-06 GS3: the
        lever at x 1152 did nothing after hit + up]."""
        try:
            me = self.a.me()
            seen = {}
            for _ in range(3):
                for rc in self.sn.records():
                    b = rc["box"]
                    if b and b[0] - r <= sw["x"] <= b[2] + r and b[1] - r <= sw["y"] <= b[3] + r:
                        k = "%s/%x/%x [%d,%d,%d,%d]" % (rc["role"], rc["flags"], rc["owner"], *[round(v) for v in b])
                        seen[k] = 1
                self.wait(0.05)
            return "player at x=%s y=%s; records near it: %s" % (
                round(me["x"]) if me else "?", round(me["y"]) if me else "?", "; ".join(sorted(seen)) or "none")
        except Exception as e:  # noqa: BLE001
            return "records not read: %s" % e

    def _cells(self):
        g = hs.live_grid(self.sn)   # (cells gimmicks write: attackBreakWall, bossDoor, cell, fafniFloor)
        return bytes(g.codes) if g is not None else b""

    def rebuild_map(self):
        if self.make_map:
            fails = getattr(self.nm, "fails", None)
            lh, hs_pts = getattr(self.nm, "learned_hurt", []), getattr(self.nm, "hit_spots", [])
            th = getattr(self.nm, "trap_hurt", [])
            self.g, self.nm = self.make_map()
            if fails and hasattr(self.nm, "fails"):   # (moves that kept failing stay out after a switch)
                self.nm.fails.update(fails)
            if hasattr(self.nm, "learned_hurt"):   # (hazard areas learned from unexplained hits stay too)
                self.nm.learned_hurt, self.nm.hit_spots = lh, hs_pts
                self.nm.trap_hurt = th   # (the trap areas inside lh: set_traps still replaces them)
            self.a.grid = self.g   # (Actor walks and strikes check walls on it: a gate opened in the cells)
            self._reach = (None, 0.0, {})

    def heal(self, need):
        import hs_act
        return hs_act.use_item(self.a, self.sn, need=need)

    def unstick(self):
        me = self.a.me()
        d = me["face"] if me else 1
        self.a.press([("LB", 150), ("_", 200), ("A", 300), ("_", 300)], d)

    TRAP_POLL_S, TRAP_SCAN_S = 0.4, 12.0   # (s between re-reads of the known traps / full heap scans for new ones)

    def sync_traps(self, force=False):
        """Trap gimmicks (hs_nav.TRAP_TYPES: iron maidens) as hurt areas of the nav map, so no route, dodge spot or
        approach stands in their box [user 2026-12-10 puppet_maidens: "game sense needs to learn to avoid the iron
        maidens"]. The known objects are re-read every TRAP_POLL_S (their addresses stay), a full heap scan for new
        ones runs every TRAP_SCAN_S and on a forced call. Returns the number of trap boxes planned around."""
        import hs_nav
        nm, now = self.nm, self.now()
        if not hasattr(nm, "set_traps") or not hasattr(self.sn, "mem"):
            return 0
        api = hasattr(self.sn, "api")   # (OpenHoD: the maidens by name, stage.gimmicks; no object addresses)
        st = self.__dict__.setdefault("_traps", dict(objs={}, scan=-1e9, poll=-1e9, raw=[], pe=0, ph=0, held=0, stats=dict(
            max=0, boxes=[], polls=0, states={}, ticks=0, trapped=0, in_box=0, trapped_own=0, trapped_boss=0,
            trapped_other=0, grabs_own=0, grabs_boss=0)))
        mem, ts = None if api else self.sn.mem, st["stats"]
        if api:
            return LiveBody._sync_traps_api(self, st, ts, now, force)
        if st["pe"]:   # (every call: frames with the player caught [+0x97C: 82449328] or standing in a trap's raw box)
            ts["ticks"] += 1
            held = mem.u32(st["pe"] + 0x97C)
            ts["trapped"] += 1 if held else 0
            if held:   # (which maiden holds the player [+0x114 = the player's handle] and why: its +0x118, 1 boss-fired or net, 0 own contact)
                boss = None
                for a in st["objs"]:
                    if st["ph"] and mem.u32(a + 0x114) == st["ph"]:
                        boss = 1 if mem.u32(a + 0x118) else 0
                        break
                k = "other" if boss is None else "boss" if boss else "own"
                ts["trapped_" + k] += 1
                if not st["held"] and boss is not None or st["held"] == 1 and boss is not None:
                    ts["grabs_" + k] += 1   # (once per hold, on the first tick whose maiden is known)
                    st["held"] = 2
                elif not st["held"]:
                    st["held"] = 1
            else:
                st["held"] = 0
            px, py = mem.f32(st["pe"] + 0x8D4), mem.f32(st["pe"] + 0x8D8)
            ts["in_box"] += 1 if any(b[0] <= px <= b[2] and b[1] <= py <= b[3] for b in st["raw"]) else 0
        if not force and now - st["poll"] < self.TRAP_POLL_S:
            return len(getattr(nm, "trap_hurt", []))
        st["poll"] = now
        try:
            st["pe"] = (hs.cm.players(self.sn.m).get(self.a.player) or (0,))[0]
            st["ph"] = mem.u32(st["pe"] + 4) if st["pe"] else 0   # (the player's handle: what a maiden's +0x114 holds)
        except Exception:
            st["pe"] = st["ph"] = 0
        if force or now - st["scan"] >= self.TRAP_SCAN_S:
            st["scan"] = now
            try:
                import hs_menu
                st["objs"] = {a: vt for a, vt in hs_menu.scan_vtables(mem.m if hasattr(mem, "m") else mem,
                                                                      list(hs_nav.TRAP_TYPES))}
            except Exception as e:   # (no scan possible: no traps known; not fatal for a walk)
                st["objs"] = {}
                self.log("  trap scan failed: %s" % e)
        boxes = []
        for a, vt in list(st["objs"].items()):
            if mem.u32(a) != vt:   # (freed, room changed)
                st["objs"].pop(a)
                continue
            r = hs_nav.trap_box(mem, a, hs_nav.TRAP_TYPES[vt])
            if r:
                boxes.append(r[0])
                k = str(r[1])
                ts["states"][k] = ts["states"].get(k, 0) + 1
        return LiveBody._plan_traps(self, st, ts, boxes)

    def _sync_traps_api(self, st, ts, now, force):
        """sync_traps on OpenHoD: whether a trap holds the player comes with each frame; the maidens are asked for every
        TRAP_POLL_S (no heap scan: stage.gimmicks knows every one)."""
        import hs_nav
        me = self.sn.last_player(self.a.player)
        if me:
            ts["ticks"] += 1
            ts["trapped"] += 1 if me["held"] else 0
            if me["held"]:
                m = next((m for m in self.sn.maidens() if m["holds"] == me["handle"]), None)
                k = "other" if m is None else "boss" if m["fired"] else "own"
                ts["trapped_" + k] += 1
                if m is not None and st["held"] != 2:   # (once per hold, on the first tick whose maiden is known)
                    ts["grabs_" + k] += 1
                st["held"] = 2 if m is not None else st["held"] or 1
            else:
                st["held"] = 0
            ts["in_box"] += 1 if any(b[0] <= me["x"] <= b[2] and b[1] <= me["pos_y"] <= b[3] for b in st["raw"]) else 0
        if not force and now - st["poll"] < self.TRAP_POLL_S:
            return len(getattr(self.nm, "trap_hurt", []))
        st["poll"] = now
        d = next(t["default"] for t in hs_nav.TRAP_TYPES.values() if t["name"] == "ironMaiden")
        boxes = []
        for m in self.sn.maidens():
            b = hs_nav.trap_area(m["x"], m["y"], m["box"], d)
            if b:
                boxes.append(b)
                ts["states"][str(m["state"])] = ts["states"].get(str(m["state"]), 0) + 1
        return LiveBody._plan_traps(self, st, ts, boxes)

    def _plan_traps(self, st, ts, boxes):
        import hs_nav
        nm = self.nm
        st["raw"] = boxes
        ts["polls"] += 1
        ts["max"] = max(ts["max"], len(boxes))
        for b in boxes:
            bb = [round(v, 1) for v in b]
            if bb not in ts["boxes"] and len(ts["boxes"]) < 12:
                ts["boxes"].append(bb)
        if nm.set_traps(hs_nav.traps_hurt(boxes)):
            self.log("  trap areas planned around: %d (%s)" % (len(boxes), ", ".join(
                "x=%.0f..%.0f y=%.0f..%.0f" % (b[0], b[2], b[1], b[3]) for b in boxes[:4])))
        return len(boxes)

    def trap_report(self):
        """The run's trap numbers for the report (None when no trap was ever read): the most trap boxes planned around
        at once, those boxes, the maiden states seen per poll, and ticks with the player caught (+0x97C != 0) or in a
        trap's own box (the check that autoplay kept out of it)."""
        ts = (self.__dict__.get("_traps") or {}).get("stats")
        return dict(ts) if ts and ts["polls"] else None

    def in_hazard(self):
        """Standing in or on a hazard (spikes) with no stand spot of the map under the feet: a missed jump or ride
        put the body in a pit [game 2026-12-06 G3: GS3 fell into the moveFloor's spike pit and GC3 started on room 48's
        spikes; play replanned from "no stand spot" until the spikes killed it (user: "Soma died because game-sense
        wouldn't escape the spiked traps")]."""
        import hs_nav
        me = self.a.me()
        if not me:
            return False
        cx, cy = hs.cell(me["x"]), hs.cell(me["y"] - 1)
        hz = any(hs_nav.hurts(self.g.code(cx + dx, cy + dy)) for dx in (-1, 0, 1) for dy in (0, 1, 2))
        if not hz or self.nm.node_at(me["x"], me["y"]):
            return False
        # (feet on a live collision object's top, e.g. a moving floor over the pit, are safe: a jump there would
        # fall into the spikes [game 2026-12-06 G3 GS3: riding the moveFloor over its pit counted as "in" it])
        for s in hs_nav.live_solids(self.sn):
            b = s.get("box")
            if s.get("on") and s.get("floor") and b and b[0] - 2 <= me["x"] <= b[2] + 2 and \
                    abs(me["y"] - b[1]) <= 6.0:   # (an enabled floor: a disabled one's stale box hides nothing)
                return False
        return True

    def escape_hazard(self, tries=4):
        """Jump out: toward the nearest safe stand spots (up to 12 cells to the side, 10 up), a jump with an air jump
        held toward it, each try toward the next spot (both sides in turn). (ok, why)."""
        me = self.a.me()
        if not me:
            return False, "player gone"
        x0, y0 = me["x"], me["y"]
        spots = sorted((n for n in self.nm.nodes.values() if not n["low"] and abs(n["x"] - x0) <= 192 and
                        -160 <= n["y"] - y0 <= 8), key=lambda n: abs(n["x"] - x0) + abs(n["y"] - y0))
        sides = [n for n in spots if n["x"] < x0][:2], [n for n in spots if n["x"] >= x0][:2]
        order = [n for pair in zip(sides[0] + [None, None], sides[1] + [None, None]) for n in pair if n]
        order.sort(key=lambda n: abs(n["x"] - x0) + abs(n["y"] - y0))
        if not order:
            order = [dict(x=x0 + 64 * me["face"], y=y0 - 48)]
        tried = []
        for k in range(tries):
            n = order[k % len(order)]
            d = 1 if n["x"] >= x0 else -1
            self.a.press([("F", 40), ("F+A", 260), ("F", 60), ("F+A", 260), ("F", 450), ("_", 120)], d)
            me = self.a.me()
            tried.append("%s (%.0f,%.0f)" % ("R" if d > 0 else "L", n["x"], n["y"]))
            if me and not self.in_hazard():
                return True, "jumped out of the hazard to x=%.0f y=%.0f (%s)" % (me["x"], me["y"], ", ".join(tried))
        return False, "still in the hazard after %d jumps (%s)" % (tries, ", ".join(tried))

    def hop_wheel(self):
        """On a wheel floor (hs_nav.carry: it drags toward the wall spikes): jump instead of standing, and toward the
        floor's open end once past its middle (the user's hint for Chapter 1's wheel rooms: never stop moving). True
        when it hopped."""
        import hs_nav
        me = self.a.me()
        ok = me and hs.fin(me["x"], me["y"]) and not me.get("hp", 1) <= 0
        push = self.nm.carry_at(me["x"], me["y"]) if ok else 0
        if not push:
            return False
        row = self.nm.ground(me["x"], me["y"], 2.0, 2.0)[1]
        ends = [hs.cell(me["x"])] * 2
        for i, step in enumerate((-1, 1)):
            while hs_nav.carry(self.g.code(ends[i] + step, row)) == push:
                ends[i] += step
        mid = (ends[0] + ends[1] + 1) * hs_nav.CELL / 2.0
        self.a.press([("F+A", 250), ("F", 100)] if (me["x"] - mid) * push > 0 else [("A", 250), ("_", 100)], -push)
        return True

    def wait(self, s, hook=None):
        self.hook = hook
        try:
            t0 = self.now()
            while self.now() - t0 < s:
                if not self.hop_wheel():
                    self.a.sleep(self.a.tick * 4)
                self.sn.frame(tries=1)
        finally:
            self.hook, self.pending = None, None

    def stand_spots(self, room):
        out = sorted((n["x"], n["y"]) for n in self.nm.nodes.values() if n["room"] == room and not n["low"])
        return out[::2] if len(out) > 400 else out

    def reach(self):
        r = hs.learned_reach("x/char%d" % self.a.char_id())   # (front capped)
        return float(r[0]) if r else float(hs.MOVES["x"][1][0])

    def reach_v(self):
        """The ground swing's (up, down) above the feet (hs_act.reach_run: its up cut to what a missing swing reached)."""
        import hs_act
        r = hs_act.reach_run(self.a, "x", self.a.char_id())
        return float(r[2]), float(r[3])

    def swing_reach(self):
        """The ground swing's (front, back, up, down) as Actor.strike_once plans it (learned reach, cut to this run's
        short front and up)."""
        import hs_act
        return tuple(float(v) for v in hs_act.reach_run(self.a, "x", self.a.char_id()))

    def swing_shape(self):
        """The ground swing's own sub-boxes (reach tuples) seen this run (hs.Actor.swing_shapes), or None."""
        return getattr(self.a, "swing_shapes", {}).get("x/char%d" % self.a.char_id()) or None

    def ledge_span(self):
        """(x0, x1) of the stand nodes in a row with the player's (same row, no gap): where a strike from here may
        stand without walking off; None when the player is on no node."""
        me = self.a.me()
        n = self.nm.node_at(me["x"], me["y"]) if me else None
        if not n:
            return None
        cx, r = n["key"]
        lo = hi = cx
        while (lo - 1, r) in self.nm.nodes and not self.nm.nodes[(lo - 1, r)]["low"]:
            lo -= 1
        while (hi + 1, r) in self.nm.nodes and not self.nm.nodes[(hi + 1, r)]["low"]:
            hi += 1
        return self.nm.nodes[(lo, r)]["x"], self.nm.nodes[(hi, r)]["x"]


# ------------------------------------------------------------------------------------------------- the simulator
class PlayWorld:
    """A room-level game for offline tests: rooms are floor segments joined by doors; enemies walk, chase and hurt
    on contact; a boss with a fixed attack pattern; a clock; a death respawns, or ends the stage."""

    def __init__(self, rooms, links, start, enemies=(), boss=None, limit=600.0, death="respawn", hp=100.0,
                 heal_items=0, stuck_links=(), dmg=10.0, stops=False, gates=None, switches=(), clear_all=False,
                 chest=None):
        self.chest = dict(x=chest[0], y=chest[1], room=chest[2], shown=False, opened=False) if chest else None
        self.clear_all = clear_all               # (no boss: the result screen comes when every enemy is dead)
        self.rooms = rooms                       # {r: (x0, x1, floor y)}
        self.links = links                       # {(a, b): (door x in a, door x in b)} both ways
        self.stuck = set(stuck_links)            # (links nav "has" but the body can't pass)
        self.gates = dict(gates or {})           # {(a, b): switch i}: shut until that switch is used
        self.switches = [dict(w) for w in switches]   # [{i, kind, x, y, room}]
        self.opened = set()
        self.room, self.x = start
        self.start = start
        self.y = rooms[self.room][2]
        self.hp = self.hpmax = hp
        self.face, self.t, self.elapsed, self.limit = 1, 0.0, 0.0, limit
        self.ens = [dict(e) for e in enemies]
        for i, e in enumerate(self.ens):
            e.setdefault("tag", "E%d" % (i + 1))
            e.setdefault("hpmax", e["hp"])
            e.setdefault("speed", 30.0)
            e.setdefault("vx", 0.0)
            e.setdefault("x0", e["x"])   # (respawn: s after a kill it comes back here at full HP, same tag)
        self.boss = dict(boss) if boss else None
        if self.boss:
            self.boss.update(tag="E99", hpmax=self.boss["hp"], vx=0.0)
        self.death, self.kind, self.inv, self.dead_t, self.end_t = death, "stage", 0.0, None, None
        self.items, self.dmg = heal_items, dmg
        self.hits_taken, self.boss_hits = 0, 0
        self.stops = stops   # (the body stops in front of a live boss box as nav's "stop" dodge does, and stalls)

    def other(self, a, b):
        """(door x in a, door x in b) of the link a-b."""
        if (a, b) in self.links:
            return self.links[(a, b)]
        xb, xa = self.links[(b, a)]
        return xa, xb

    def nbrs(self, r):
        out = set()
        for a, b in self.links:
            if self.gates.get((a, b), self.gates.get((b, a))) not in (None,) + tuple(self.opened):
                continue
            if a == r:
                out.add(b)
            if b == r:
                out.add(a)
        return out

    def boss_boxes(self):
        b = self.boss
        if not b or b["hp"] <= 0 or self.kind != "stage" or self.t < b.get("appear", 0.0):
            return []
        out = []
        for per, start, end, x0, x1 in b["pattern"]:
            ph = self.t % per
            if start <= ph < end:
                xa, xb = b["x"] + b["face"] * x0, b["x"] + b["face"] * x1
                out.append((min(xa, xb), b["y"] - 60, max(xa, xb), b["y"]))
        return out

    def step(self, dt):
        self.t += dt
        if self.kind != "stage":
            return
        self.elapsed += dt
        if self.elapsed >= self.limit:
            self.kind = "title"
            return
        if self.boss and self.boss["hp"] <= 0:
            self.end_t = self.end_t if self.end_t is not None else self.t + self.boss.get("result_delay", 1.5)
            if self.t >= self.end_t:
                self.kind = "result"
            return
        alive = any(e["hp"] > 0 for e in self.ens)
        if self.chest and not self.boss and (self.chest["shown"] or not alive):
            self.chest["shown"] = True   # (a boss chest appears; the stage ends when it is opened)
            if self.chest["opened"]:
                self.end_t = self.end_t if self.end_t is not None else self.t + 1.5
                if self.t >= self.end_t:
                    self.kind = "result"
            if self.chest["opened"] or not alive:
                return
        if self.clear_all and not self.boss and all(e["hp"] <= 0 for e in self.ens):
            self.end_t = self.end_t if self.end_t is not None else self.t + 1.5
            if self.t >= self.end_t:
                self.kind = "result"
            return
        if self.hp <= 0:
            if self.death == "over":
                if self.t - self.dead_t > 2.0:
                    self.kind = "title"
            elif self.t - self.dead_t > 3.0:
                self.room, self.x = self.start
                self.y = self.rooms[self.room][2]
                self.hp, self.dead_t = self.hpmax, None
            return
        self.inv = max(0.0, self.inv - dt)
        for e in self.ens:
            if e["hp"] <= 0 and e.get("respawn"):
                if self.t - e.setdefault("dead_at", self.t) >= e["respawn"]:
                    e.update(hp=e["hpmax"], x=e["x0"])
                    e.pop("dead_at")
            if e["hp"] <= 0 or e["room"] != self.room:
                e["vx"] = 0.0
                continue
            d = self.x - e["x"]
            e["vx"] = (e["speed"] if d > 0 else -e["speed"]) if e.get("chase") and abs(d) > 4 else 0.0
            e["x"] += e["vx"] * dt
            if e.get("hops") and abs(d) > 60:   # (a hopper walks back to its post while the player is not on it)
                h = e.setdefault("home", e["x"])
                e["x"] += max(-e["speed"] * dt, min(e["speed"] * dt, h - e["x"]))
            if abs(d) < 14 and self.inv <= 0:
                self.hurt(e["dmg"])
        pb = body_box(self.x, self.y)
        if self.boss and self.boss["room"] == self.room and self.inv <= 0:
            if any(boxes_overlap(pb, b) for b in self.boss_boxes()):
                self.boss_hits += 1
                self.hurt(self.boss["dmg"])

    def hurt(self, d):
        self.hp -= d
        self.inv = 1.0
        self.hits_taken += 1
        if self.hp <= 0:
            self.hp, self.dead_t = 0.0, self.t

    def snap(self):
        me = dict(x=self.x, y=self.y, hp=self.hp, hpmax=self.hpmax, mp=50.0, mpmax=50.0, face=self.face,
                  room=self.room) if self.kind == "stage" else None
        ens = [dict(tag=e["tag"], name=e["name"], x=e["x"], y=self.rooms[e["room"]][2] - e.get("alt", 0.0), hp=e["hp"],
                    hpmax=e["hpmax"],
                    vx=e["vx"], face=1, boss=False, room=e["room"], hw=8.0) for e in self.ens if e["hp"] > 0]
        atk = []
        if self.boss and self.boss["hp"] > 0 and self.t >= self.boss.get("appear", 0.0):   # (spawns late: hidden)
            b = self.boss
            ens.append(dict(tag=b["tag"], name=b["name"], x=b["x"], y=self.rooms[b["room"]][2] - b.get("alt", 0.0),
                            hp=b["hp"],
                            hpmax=b["hpmax"], vx=0.0, face=b["face"], boss=True, room=b["room"], hw=20.0))
            atk = [dict(box=bx, who=b["tag"]) for bx in self.boss_boxes()]
        return dict(kind=self.kind, me=me, enemies=ens, attacks=atk, elapsed=self.elapsed, limit=self.limit)


class SimBody:
    """The Body interface over a PlayWorld (dt 1/30 s)."""

    DT = 1 / 30.0

    def __init__(self, world):
        self.w = world

    def now(self):
        return self.w.t

    def read(self):
        return self.w.snap()

    def _tick(self, hook):
        self.w.step(self.DT)
        if hook and self.w.kind == "stage":
            return hook(self.w.snap())
        return None if self.w.kind == "stage" else "stage %s" % self.w.kind

    def _walk_to(self, x, t_end, hook):
        w = self.w
        still = 0.0
        while abs(w.x - x) > 1.5:
            if w.hp <= 0 or w.kind != "stage":
                return False, "died at x=%.0f" % w.x
            if self.now() > t_end:
                return False, "timeout"
            d = 1 if x > w.x else -1
            w.face = d
            if w.stops and w.boss and w.boss["room"] == w.room:
                ahead, here = body_box(w.x + d * 12, w.y), body_box(w.x, w.y)
                live = w.boss_boxes()
                if any(boxes_overlap(ahead, b) for b in live) and not any(boxes_overlap(here, b) for b in live):
                    still += self.DT
                    if still >= 0.75:   # (as StallWatch: three 0.25 s "stop" dodges on the spot)
                        return False, "stalled at x=%.0f: 3 stop dodges in a row" % w.x
                    r = self._tick(hook)
                    if r:
                        return False, r
                    continue
            still = 0.0
            w.x += d * min(WALK * self.DT, abs(x - w.x))
            r = self._tick(hook)
            if r:
                return False, r
        return True, ""

    def _path(self, room):
        prev, q = {self.w.room: None}, [self.w.room]
        while q:
            r = q.pop(0)
            for o in sorted(self.w.nbrs(r)):
                if o not in prev:
                    prev[o] = r
                    q.append(o)
        if room not in prev:
            return None
        p = [room]
        while prev[p[-1]] is not None:
            p.append(prev[p[-1]])
        return p[::-1]

    def reach_rooms(self):
        p = {self.w.room: 0.0}
        q = [self.w.room]
        while q:
            r = q.pop(0)
            for o in self.w.nbrs(r):
                if o not in p:
                    p[o] = p[r] + abs(self.w.rooms[o][0] - self.w.rooms[r][0]) / WALK + 1.0
                    q.append(o)
        return p

    def travel_room(self, room, timeout=30.0, hook=None):
        t_end = self.now() + timeout
        path = self._path(room)
        if not path:
            return False, "no route to room %d" % room
        for nxt in path[1:]:
            xa, xb = self.w.other(self.w.room, nxt)
            ok, why = self._walk_to(xa, t_end, hook)
            if not ok:
                return False, why
            if (self.w.room, nxt) in self.w.stuck or (nxt, self.w.room) in self.w.stuck:
                while self.now() < t_end:   # (pushes against an invisible step: no progress)
                    r = self._tick(hook)
                    if r:
                        return False, r
                return False, "timeout (stuck at x=%.0f)" % self.w.x
            self.w.room, self.w.x, self.w.y = nxt, float(xb), self.w.rooms[nxt][2]
            r = self._tick(hook)
            if r:
                return False, r
        return True, "in room %d" % room

    def switches(self):
        return [dict(w) for w in self.w.switches]

    def shown_chest(self):
        c = self.w.chest
        return dict(tag="C1", x=c["x"], y=c["y"], style=4, shown=1, opened=0) if c and c["shown"] and not c["opened"]             else None

    def open_chest(self, c):
        ok, why = self.travel_xy(c["x"], c["y"], tol=10.0, timeout=30.0)
        if not ok:
            return False, "could not reach (%s)" % why
        self.w.chest["opened"] = True
        return True, "opened"

    def use_switch(self, sw, hook=None):
        ok, why = self.travel_xy(sw["x"], sw["y"], timeout=30.0, hook=hook)
        if not ok:
            return False, "switch #%d: not reached (%s)" % (sw["i"], why)
        self.w.opened.add(sw["i"])
        return True, "switch #%d (%s) used by hit: 1 objects changed" % (sw["i"], sw["kind"])

    def travel_xy(self, x, y, tol=8.0, timeout=10.0, hook=None, avoid=None):
        r0 = self.w.rooms[self.w.room]
        if not r0[0] <= x <= r0[1]:   # (a spot in another room: that room first)
            r = next((k for k, v in sorted(self.w.rooms.items()) if v[0] <= x <= v[1] and abs(v[2] - y) < 40), None)
            if r is None:
                return False, "no room at x=%.0f y=%.0f" % (x, y)
            t0 = self.now()
            ok, why = self.travel_room(r, timeout, hook)
            if not ok:
                return False, why
            timeout = max(1.0, timeout - (self.now() - t0))
            r0 = self.w.rooms[self.w.room]
        x = min(max(x, r0[0] + 4), r0[1] - 4)
        return self._walk_to(x, self.now() + timeout, hook)

    def target(self, tag):
        if self.w.boss and self.w.boss["tag"] == tag and self.w.boss["hp"] > 0:
            return self.w.boss, 20.0
        e = next((e for e in self.w.ens if e["tag"] == tag and e["hp"] > 0), None)
        return e, 8.0

    def strike(self, tag, timeout=6.0, hook=None, closer=0.0):
        self.closers = getattr(self, "closers", []) + [closer]   # (the miss step asked for: the selftest reads it)
        e, hw = self.target(tag)
        if e and e["room"] != self.w.room and e["room"] in self.w.nbrs(self.w.room):
            self.travel_room(e["room"], timeout, hook)   # (across a door: rooms don't stop a swing in the game)
        if not e or e["room"] != self.w.room:
            return False, "no live enemy %s here" % tag
        side = 1 if self.w.x >= e["x"] else -1
        ok, why = self._walk_to(e["x"] + side * (hw + 14), self.now() + timeout, hook)
        if not ok:
            return False, why
        self.w.face = -side
        t1 = self.now() + 0.4
        while self.now() < t1:
            r = self._tick(hook)
            if self.w.hp <= 0:
                return False, "died"
        e2, _ = self.target(tag)
        if e2 is not None and e2.get("hops") and abs(self.w.x - e2["x"]) <= hw + 40:
            # (a hopper (AB-2's Skeletons): hops back from a swing in reach until a wall stops it)
            x0, x1, _y = self.w.rooms[e2["room"]]
            nx = min(max(e2["x"] - side * e2["hops"], x0 + 8.0), x1 - 8.0)
            if abs(nx - e2["x"]) > 4.0:
                e2["x"] = nx
                return False, "missed (it hopped back to x=%.0f)" % nx
        if e2 is not None and e2.get("shield") and abs(self.w.x - e2["x"]) <= hw + 40:
            # (a stacked crowd (limits_folded 2026-12-07): the swing takes HP off the others in reach, not the target)
            for o in self.w.ens:
                if o is not e2 and o["hp"] > 0 and o["room"] == self.w.room and abs(o["x"] - self.w.x) <= hw + 40:
                    o["hp"] -= self.w.dmg
            return False, "%s(%s) move=x hp %.0f -> %.0f, attack box overlapped" % (tag, e2["name"], e2["hp"], e2["hp"])
        if e2 is not None and e2.get("guess") and e2.get("alt", 0.0) > self.SWING_UP:
            # (a flyer with no hurt record (AB-4's bat boss): the live strike's line for a swing under it)
            return False, "%s(%s) move=x dx=%.0f hp %.0f -> %.0f, hurt box from guess, attack box seen, no overlap" % (
                tag, e2["name"], e2["x"] - self.w.x, e2["hp"], e2["hp"])
        if e2 is not None and abs(self.w.x - e2["x"]) <= hw + 40 and e2.get("alt", 0.0) <= self.SWING_UP:
            e2["hp"] -= self.w.dmg
            return True, "hp -%.0f" % self.w.dmg
        return False, "missed"

    SWING_UP = 40.0    # (px above the floor a ground swing reaches; an enemy's "alt" lifts it off the floor: a flyer)
    JUMP_UP = 140.0    # (px a jump plan's swing reaches)

    def air_target(self, tag):
        e, _ = self.target(tag)
        return bool(e) and e.get("alt", 0.0) > self.SWING_UP

    def hunt_air(self, tag, timeout=12.0, hook=None):
        """As LiveBody.hunt_air: under it, the jump plan (hits up to JUMP_UP), else a reach hop (an enemy with
        "wakes" comes down to alt 60 after it) and a miss. Calls are logged in self.air_calls."""
        self.air_calls = getattr(self, "air_calls", [])
        e, hw = self.target(tag)
        if not e or e["room"] != self.w.room:
            return False, "no live enemy %s here" % tag
        ok, why = self._walk_to(e["x"], self.now() + min(10.0, timeout), hook)
        if not ok:
            return False, why
        self.air_calls.append(("jump plan", e.get("alt", 0.0)))
        t1 = self.now() + 0.8
        while self.now() < t1:
            self._tick(hook)
            if self.w.hp <= 0:
                return False, "died"
        if e.get("alt", 0.0) <= self.JUMP_UP:
            e["hp"] -= self.w.dmg
            return True, "air hunt: jump plan: hp -%.0f" % self.w.dmg
        self.air_calls.append(("reach hop", e.get("alt", 0.0)))
        if e.get("wakes"):
            e["alt"] = 60.0
        return False, "air hunt: jump plan: no hit (no plan found: target out of reach); reach hop: no hit"

    def heal(self, need):
        if self.w.items <= 0:
            return False, "Potion: none left"
        if self.w.hp >= self.w.hpmax:
            return False, "would apply nothing"
        self.w.items -= 1
        self.w.hp = min(self.w.hpmax, self.w.hp + 40)
        self._tick(None)
        return True, "used Potion"

    def unstick(self):
        for _ in range(10):
            self._tick(None)

    def wait(self, s, hook=None):
        t1 = self.now() + s
        while self.now() < t1:
            if self._tick(hook) and self.w.kind != "stage":
                return

    def stand_spots(self, room):
        x0, x1, y = self.w.rooms[room]
        return [(float(x), float(y)) for x in range(int(x0) + 16, int(x1) - 15, 8)]

    def reach(self):
        return 40.0


def sim_stage(world, boss_area=None, marker=None):
    rooms = {r: dict(box=(x0, y - 64, x1, y), cells=1, cx=(x0 + x1) / 2.0, cy=y - 32.0, open=1)
             for r, (x0, x1, y) in world.rooms.items()}
    links = {}
    for a, b in world.links:
        links.setdefault(a, set()).add(b)
        links.setdefault(b, set()).add(a)
    src = [("level", set(boss_area), "sim")] if boss_area else []
    return hs_stage.Stage("sim", "sim#0", rooms, links, boss_area or (), src, (), {}, marker)


def demo_world(**kw):
    """Five rooms in a row (1..5) plus a detour 2-6-4; the boss in room 5; walkers in 2 and 3."""
    rooms = {1: (0, 320, 400), 2: (320, 640, 400), 3: (640, 960, 400), 4: (960, 1280, 400), 5: (1280, 1600, 400),
             6: (500, 1100, 200)}
    links = {(1, 2): (318, 322), (2, 3): (638, 642), (3, 4): (958, 962), (4, 5): (1278, 1282),
             (2, 6): (600, 520), (6, 4): (1080, 1000)}
    ens = kw.pop("enemies", [dict(name="zombi", room=2, x=500, hp=20, dmg=10, chase=True),
                             dict(name="axe_am", room=3, x=800, hp=30, dmg=12)])
    boss = kw.pop("boss", dict(name="gergoth", room=5, x=1440, y=400, face=-1, hp=120, dmg=25,
                               pattern=[(3.0, 1.0, 1.6, 0, 90), (6.0, 4.0, 4.4, -24, 24)]))
    return PlayWorld(rooms, links, (1, 60.0), ens, boss, **kw)


# ------------------------------------------------------------------------------------------------- CLI
def add_parser(sub):
    s = sub.add_parser("play", help="autoplay: play the stage to its end by itself (15)")
    s.add_argument("--until", default="clear", help="clear | boss | boss_dead | explored | room:N | time (play, or "
                                                    "stand when nothing is left, for --minutes: PASS)")
    s.add_argument("--minutes", type=float, default=30.0)
    s.add_argument("--deaths", type=int, default=3)
    s.add_argument("--heal-below", type=float, default=40.0)
    s.add_argument("--report")
    s.add_argument("--shots", help="key-moment screenshots (hit, stuck, death, boss, boss_dead) into this folder, "
                                   "with shots.log (default with --report: <report>_shots; 'off' for none)")
    s.add_argument("--trace-air", help="per-tick trace of every jump/dive move (JSON lines; default REPORT_air.jsonl "
                                       "with --report, 'off' for none)")
    s.add_argument("--no-solids", action="store_true", help="plan without the stage's collision objects (nav solids)")
    s.add_argument("--no-learn", action="store_true")
    s.add_argument("--overlay-feed", action="store_true",
                   help="write the nav map (rooms, stand spots, moves worked out) every 2 s into the game copy's "
                        "hodmods/debug/gamesense.txt for the hitbox overlay's AI layer (hs_feed.py)")
    s.add_argument("--level-json", help="a Level Editor level JSON for the stage files (a test level: its boss_room)")
    s.add_argument("--data", help="a folder holding data/stage (the copy's game-data or package) for the stage files")
    s.add_argument("--stage", action="store_true", help="print the stage knowledge and stop")
    s.add_argument("--sim", action="store_true", help="run in the built-in room simulator (offline)")
    s.add_argument("--max-step", type=int, default=3)
    s.add_argument("--snap", action="append", default=[], metavar="EVENT",
                   help="a snapshot at an event: start | room[:N] | boss | boss_dead | kill[:NAME] | death | every:S | "
                        "end (folded feature checks, KITS.md)")
    s.add_argument("--via", metavar="X,Y[;X,Y]", help="pass through these points (x,y in game px, in order) before "
                                                      "going for the --until goal (forces a route, e.g. under a slab)")
    s.add_argument("--meter-secs", type=float, default=0.0, metavar="S",
                   help="with --meter: keep recording at least S seconds even when the play ends sooner (a sound loop "
                        "of a penned enemy keeps going after `--until explored`)")
    s.add_argument("--meter", type=float, default=0.0, metavar="HZ",
                   help="record the game's sound meter at HZ samples/s during the whole run; one 'meter {json}' line "
                        "at the end (hs_run meter_series(lines) -> {t, p} for bursts())")
    s.add_argument("--at", action="append", default=[], metavar="EVENT=COMMAND",
                   help="one hodsense command at an event, run between two decisions (e.g. "
                        "'boss=overlay ab_boss --scale 0.5')")
    s.add_argument("--hunt", action="store_true",
                   help="with --until time: once every room is explored, hunt down the enemies left (as --until clear "
                        "does) instead of standing still (the two-PC kit's pen skeleton)")
    s.add_argument("--no-fight", action="store_true",
                   help="never strike and never pick a fight (no kill, hunt or boss goal, no back-off, no dodges): "
                        "walk the route (--until room:N | explored | boss | time, --via) and take the hits; pair it "
                        "with the kit's setup \"keep_alive\". Not with --until clear or boss_dead")


NO_FIGHT_UNTIL = ("clear", "boss_dead")   # (goals that need a fight: refused with --no-fight)


def check_no_fight(until, no_fight):
    """--no-fight with an --until that needs a fight (clear, boss_dead) stops the command."""
    if no_fight and until in NO_FIGHT_UNTIL:
        raise SystemExit("play --no-fight: --until %s needs a fight; use room:N, explored, boss or time" % until)
    return until


def parse_via(spec):
    """'X,Y;X,Y' -> [(x, y)] (game px); [] for none. A bad spec stops the command."""
    out = []
    for part in str(spec or "").split(";"):
        if part.strip():
            try:
                x, y = (float(v) for v in part.split(","))
            except ValueError:
                raise SystemExit("play --via %r: X,Y[;X,Y] in game pixels" % spec)
            out.append((x, y))
    return out


def check_until(u):
    if u in UNTIL:
        return u
    if u.startswith("room:") and u[5:].isdigit():
        return u
    raise SystemExit("play --until: one of %s or room:N" % ", ".join(UNTIL))


def boss_notes():
    d = os.path.join(hs.NOTES, "bosses")
    out = {}
    for fn in sorted(os.listdir(d)) if os.path.isdir(d) else ():
        if fn.endswith(".json"):
            try:
                out[fn[:-5]] = json.load(open(os.path.join(d, fn), encoding="utf-8"))
            except (OSError, ValueError):
                pass
    return out


def repo_path(p):
    """A kit step's relative path: relative to the checkout when it is not found from here (as hs_nav's)."""
    if p and not os.path.isabs(p) and not os.path.exists(p) and os.path.exists(os.path.join(hs.REPO, p)):
        return os.path.join(hs.REPO, p)
    return p


def write_report(path, rep):
    d = os.path.dirname(path or "")
    if path and not os.path.isabs(path) and d and not os.path.isdir(d) and os.path.isdir(os.path.join(hs.REPO, d)):
        path = os.path.join(hs.REPO, path)
    elif path and not os.path.isabs(path) and d and not os.path.isdir(d):
        path = os.path.join(hs.REPO, path)   # (folder made below, under the repo)
    if path:
        try:
            if os.path.dirname(path):
                os.makedirs(os.path.dirname(path), exist_ok=True)
            json.dump(rep, open(path, "w", encoding="utf-8"), indent=1)
        except OSError as e:
            print("  (report not written: %s)" % e)


def hook_runner(args):
    """Hook commands run in process, on the same game, pad daemon and player as the play run."""
    import io
    import hs_run

    def run(argv):
        buf = io.StringIO()
        full = ["--shots-dir", hs.SHOTS, "--pid", str(args.pid), "--pad", args.pad,
                "--player", str(args.player)] + (["--base", args.base] if args.base else [])
        if getattr(args, "api_access", None) and hs.api_argv(argv):   # (OpenHoD: through the game API)
            full += ["--api-access", args.api_access]
        full += argv   # (the play's own pictures folder: main() resets SHOTS per call)
        try:
            with hs_run.capture(buf):
                rc = hs.main(full)
        except SystemExit as e:
            rc = e.code if isinstance(e.code, int) else 1
            if not isinstance(e.code, int) and e.code:
                buf.write(str(e.code) + "\n")
        return rc or 0, buf.getvalue().splitlines()
    return run


def cmd(args):
    global HUNT_TIME
    HUNT_TIME = bool(getattr(args, "hunt", False))
    no_fight = getattr(args, "no_fight", False)
    until = check_no_fight(check_until(args.until), no_fight)
    hooks = Hooks(args.snap, args.at)
    if args.sim:
        w = demo_world()
        st = sim_stage(w, {5})
        mem = hs_stage.Memory(None)
        rc, rep = Agent(SimBody(w), st, mem, until, args.minutes, args.deaths, args.heal_below,
                        not args.no_learn, hooks=hooks, via=parse_via(args.via), no_fight=no_fight).run()
        print("\n".join(fmt_report(rep)))
        write_report(args.report, rep)
        return rc
    sn = open_sense(args)
    grid = hs.get_grid(args, sn)
    if grid is None:
        print("FAIL play: no collision grid (not in a stage?)")
        return 1
    name = hs_stage.stage_name(sn)
    lj = repo_path(args.level_json or args.level)
    files = hs_stage.level_files(lj) if lj else hs_stage.stage_files(name, repo_path(args.data))
    layer = hs_stage.layer_of(sn)   # (the boss-rules rows of the difficulty played)
    if files and files.get("rule_rows"):
        files["rules"] = hs_stage.rules_of(files["rule_rows"], layer)
    if not (files or {}).get("rules"):   # (an installed level: the boss-rules rows the Mod Loader gave the proxy)
        rules = hs_stage.installed_rules(name, hs_stage.content_root_of(getattr(args, "pid", None)), layer)
        if rules:
            files = dict(files or dict(enemies=[], gimmicks=[], marker=None, src="installed boss rules"), rules=rules)
    stage = hs_stage.build(grid, name, files, hs_stage.live_bosses(sn))
    mem = hs_stage.Memory()
    if args.stage:
        for ln in stage.lines():
            print(ln)
        rec = mem.d["stages"].get(stage.key)
        if rec:
            print("learned: %d runs, %d clears, %d rooms visited before, %d blocked links, death: %s" % (
                rec.get("runs", 0), rec.get("clears", 0), len(rec.get("visited", [])), len(rec.get("blocked", [])),
                rec.get("death_kind") or "not seen"))
        print("files: %s" % (files["src"] if files else "none found (pass --data DIR or --level FILE)"))
        return 0
    import hs_nav
    pad = hs.Pad(hs.pad_addr(args))
    try:
        act = hs.Actor(sn, pad, grid, args.player, max_step=args.max_step)
        m = hs_nav.Model(act.char_id())
        walls = []
        if files:
            import tempfile
            p = os.path.join(tempfile.gettempdir(), "hodsense_play_walls_%d.json" % os.getpid())   # (scratch: never in the tools folder)
            try:
                with open(p, "w", encoding="utf-8") as f:
                    json.dump(hs_stage.as_level_json(files), f)
                walls = hs_nav.walls_from_level(p)
            except OSError:
                pass
            finally:
                try:
                    os.remove(p)
                except OSError:
                    pass
        walls = hs_nav.match_live(walls, hs_nav.live_walls(sn))
        import hs_ride
        known = {"movers": []}

        def make_map():
            """The nav map from the stage as it is now: the grid (override cells included), the collision objects
            that stand still as cells (gates, bridges, lifts at rest) and the moving floors as ride moves (sampled
            again only when an object moves that is not a known mover)."""
            g = hs.get_grid(args, sn) or grid
            if args.no_solids:
                return g, hs_nav.NavMap(g, m, hs_nav.live_warps(sn), walls)
            sol = hs_nav.still_solids(sn)
            still = {s["obj"] for s in sol}
            moving = {s["obj"] for s in hs_nav.live_solids(sn) if s["box"] and s["on"]} - still
            if moving - {v["obj"] for v in known["movers"]}:
                known["movers"] = hs_ride.sample_movers(sn)
            mobj = {v["obj"] for v in known["movers"]}
            sol = [s for s in sol if s["obj"] not in mobj]   # (a floor caught at an end stop is a mover, not a cell)
            known["sol"] = sol
            return g, hs_ride.RideMap(g, m, known["movers"], warps=hs_nav.live_warps(sn), walls=walls, solids=sol)

        grid, nm = make_map()
        sol = known.get("sol", [])
        body = LiveBody(sn, act, grid, nm, stage, files=files, make_map=make_map)
        body.no_fight = no_fight
        if no_fight:
            print("play: --no-fight: no strikes, no fights, no dodges; walking the route only")
        print("play: stage %s, %s, until %s; %d still collision objects planned as cells, %d moving floors as "
              "rides, %d switches" % (name or "?", "boss area %s" % sorted(stage.boss_area) if stage.boss_area else
                                      "boss area unknown (explores)", until, len(sol), len(known["movers"]),
                                      len(body.switches())))
        hooks.run_cmd = hook_runner(args)
        ta = getattr(args, "trace_air", None) or (os.path.splitext(args.report)[0] + "_air.jsonl" if args.report else None)
        if ta and ta != "off":
            import hs_nav
            hs_nav.TRACE_AIR = ta   # (every jump/dive move: real x/y/state per tick next to the planner's arc [GC3 take-off drift])
            if os.path.dirname(ta) and not os.path.isdir(os.path.dirname(ta)):
                # (a kit's report folder may not exist yet: C-fork-p5-input 13:22 FileNotFoundError; a relative
                # path is made under the repo, as write_report resolves it, never in a stray working folder)
                if not os.path.isabs(ta):
                    ta = os.path.join(hs.REPO, ta)
                    hs_nav.TRACE_AIR = ta
                os.makedirs(os.path.dirname(ta), exist_ok=True)
            open(ta, "w").close()
            print("play: air-move trace into %s" % ta)
            import hs_act   # (every watched strike swing and throw: its frames next to the target's hurt/guard records)
            hs_act.TRACE_SWING = ta[:-len("_air.jsonl")] + "_swings.jsonl" if ta.endswith("_air.jsonl") else \
                os.path.splitext(ta)[0] + "_swings.jsonl"
            open(hs_act.TRACE_SWING, "w").close()
            print("play: swing/throw trace into %s" % hs_act.TRACE_SWING)
        shots = None
        sd = args.shots or (os.path.splitext(args.report)[0] + "_shots" if args.report else None)
        if sd and sd != "off" and not os.path.isabs(sd) and os.path.dirname(sd) and \
                not os.path.isdir(os.path.dirname(sd)):
            sd = os.path.join(hs.REPO, sd)   # (as the air trace and write_report: under the repo, never a stray cwd)
        if sd and sd != "off" and getattr(args, "pid", None):
            import hs_shots
            shots = hs_shots.Shots(sd, pid=args.pid, log=print)
            print("play: key-moment shots into %s (shots.log)" % sd)
        mrec = MeterRec(args.meter, pid=getattr(args, "pid", None)).start() if getattr(args, "meter", 0) > 0 else None
        t_meter = time.time()
        feed = None
        if getattr(args, "overlay_feed", False):
            import hs_feed
            gd = hs_feed.exe_dir_of_pid(args.pid) if getattr(args, "pid", None) else None
            if gd:
                feed = hs_feed.FeedWriter(lambda: body.nm, gd).start()
                print("play: overlay feed into %s" % os.path.join(gd, "hodmods", "debug", "gamesense.txt"))
            else:
                print("play: no overlay feed (the game's folder is not known)")
        try:
            rc, rep = Agent(body, stage, mem, until, args.minutes, args.deaths, args.heal_below, not args.no_learn,
                            boss_notes=boss_notes(), hooks=hooks, shots=shots,
                            via=parse_via(args.via), no_fight=no_fight).run()
        finally:
            if feed:
                feed.stop()
            if mrec:
                while time.time() - t_meter < getattr(args, "meter_secs", 0.0):
                    time.sleep(0.5)
                print(MeterRec.line(mrec.stop()))
    finally:
        pad.close()
    print("\n".join(fmt_report(rep)))
    write_report(args.report, rep)
    return rc


# ------------------------------------------------------------------------------------------------- selftest
def selftest():
    # (an empty reach file of its own: the checks use the default swing boxes (MOVES), not what live runs have
    # learned into data/reach.json, and nothing a sim learns is written there; T-sense-selftest-learned-reach)
    keep = hs.REACH_FILE
    with tempfile.TemporaryDirectory() as tmp:
        hs.REACH_FILE = os.path.join(tmp, "reach.json")
        try:
            _selftest()
        finally:
            hs.REACH_FILE = keep


def _selftest():
    hs_stage.selftest()

    def _refused(f, *x):
        try:
            f(*x)
        except SystemExit:
            return True
        return False

    def ok(name, cond, info=""):
        print(("  ok   " if cond else "  FAIL ") + name + (("  (%s)" % info) if info else ""))
        if not cond:
            raise SystemExit("hs_play selftest failed: " + name)

    def play(w, st=None, until="clear", mem=None, quiet=True, **kw):
        logs = []
        mem = mem or hs_stage.Memory(None)
        body = kw.pop("body", None) or SimBody(w)
        ag = Agent(body, st or sim_stage(w, {5}), mem, until, log=logs.append if quiet else print, **kw)
        rc, rep = ag.run()
        return rc, rep, ag, logs

    print("hs_play selftest")
    rc, rep, ag, logs = play(demo_world())
    fg = rep["fights"]["gergoth"]
    ok("each hit by the boss is logged with its kind (hit_log)", fg["hits"] == 0 or (
        len(fg.get("hit_log", [])) == min(fg["hits"], 60) and all(h["kind"] in ("attack box", "contact box", "contact")
                                                                 for h in fg["hit_log"])), fg.get("hit_log", [])[:3])
    sl = fg.get("swing_log", [])
    ok("each swing at the boss is logged with what it dealt (swing_log)", fg["swings"] > 0 and
       0 < len(sl) <= min(fg["swings"], 80) and any(w["dealt"] > 0 for w in sl) and
       any("swings logged" in ln for ln in fmt_report(rep)), str(sl[:3]))
    ok("clears the demo stage: travel, kills, boss", rc == 0 and rep["fights"]["gergoth"]["won"],
       "%s; %d kills, %d hits" % (rep["reason"], rep["kills"], rep["fights"]["gergoth"]["hits"]))
    ok("report names rooms, deaths, fights", rep["rooms_visited"][:1] == [1] and 5 in rep["rooms_visited"] and
       "gergoth" in rep["fights"] and fmt_report(rep)[0].startswith("PASS"))
    rep["fights"]["gergoth"].update(ai_states={"14": 9, "2": 4, "0": 30}, ai_modes={"1": 20, "2": 3},
                                    hit_states={"8": (2, 40.0), "0": (1, 20.0)},
                                    hit_kinds={"attack box": 2, "contact": 1})
    ok("report lists a boss's own states and modes (BOSS_AI_READS)",
       any("its states seen (frames): 0:30, 2:4, 14:9; modes: 1:20, 2:3" in ln for ln in fmt_report(rep)))
    ok("report lists hits taken by the boss's state and kind",
       any("hits taken by its state (hits/HP): 0:1/20, 8:2/40; by kind: attack box 2, contact 1" in ln
           for ln in fmt_report(rep)), [ln for ln in fmt_report(rep) if "hits taken by" in ln])
    # a walking shot near the boss (Legion's corpses): its box tracked by its source object, moved ahead; two boxes
    # of one key in a frame are not tracked (ambiguous) [game 2026-12-06 em_folded LEG]
    fm = type("FM", (), {})()
    fm.dtrack, clock = {}, [20.0]
    fm.b = type("B", (), {"now": staticmethod(lambda: clock[0])})()
    fm.dkey = Agent.dkey
    fm.dtracked = Agent.dtracked
    lb = dict(tag="E2", x=1150.0)
    for k in range(6):
        clock[0] = 20.0 + 0.1 * k
        cx = 1030.0 - 10.0 * k   # (100 px/s toward x 1000)
        Agent.track_dangers(fm, [dict(box=(cx - 8, 700.0, cx + 8, 732.0), who="E2", kind="attack", src=0x4000),
                                 dict(box=(1100.0, 700.0, 1116.0, 732.0), who="E2", kind="attack", src=0x5000),
                                 dict(box=(1200.0, 700.0, 1216.0, 732.0), who="E2", kind="attack", src=0x5000),
                                 dict(box=(1110.0, 650.0, 1190.0, 750.0), who="E2", kind="contact", src=0x6000)], lb)
    now_a = [dict(box=(972.0, 700.0, 988.0, 732.0), who="E2", kind="attack", src=0x4000),
             dict(box=(1100.0, 700.0, 1116.0, 732.0), who="E2", kind="attack", src=0x5000)]
    mv = Agent.moving_ahead(fm, now_a, lb)
    ok("a walking shot's box moved 0.3/0.6/1.0 s ahead at its speed; an ambiguous key and the boss's body are not",
       [round(a["box"][0]) for a in mv] == [942, 912, 872] and len(fm.dtrack) == 1, str((mv, list(fm.dtrack))))
    clock[0] += 0.1   # (the key jumps 300 px in 0.1 s: another object, the track starts again)
    Agent.track_dangers(fm, [dict(box=(1272.0, 700.0, 1288.0, 732.0), who="E2", kind="attack", src=0x4000)], lb)
    ok("a jump faster than a walk restarts the track (no fake speed)",
       fm.dtrack[(0x4000, "attack", 16, 32)] == [(clock[0], 1280.0)], str(fm.dtrack))
    # a boss walking at a waiting player: its body ahead is a danger now, the pick steps away [game 2026-12-06 GX]
    fa = type("FA", (), {})()
    fa.btrack = {"E3": [(10.0 + k * 0.1, 1210.0 - 12.0 * k) for k in range(6)]}   # (x 1210 -> 1150 in 0.5 s)
    wb = dict(tag="E3", name="gergoth", x=1150.0, y=256.0, face=-1, hw=40.0)
    vx = Agent.boss_vx(fa, "E3")
    body = [dict(box=(1110.0, 200.0, 1190.0, 256.0), who="E3", kind="contact")]
    fa.boss_vx = lambda tag: Agent.boss_vx(fa, tag)
    ahead = Agent.body_ahead(fa, wb, body)
    ok("boss walk speed from its x track (-120 px/s); its body moved 0.3/0.6/1.0 s ahead",
       abs(vx + 120.0) < 1.0 and [round(a["box"][0]) for a in ahead] == [1074, 1038, 990], str((vx, ahead)))
    spots = [(float(x), 256.0) for x in range(800, 1101, 16)]
    me_w = dict(x=1000.0, y=256.0)
    bl = BossLearner(dict(bins={}, hits=[], ticks=0))
    sp0, _, _ = bl.pick(wb, spots, 40.0, (), body, 40.0, me=me_w)
    sp1, d1, m1 = bl.pick(wb, spots, 40.0, (), body + ahead, 40.0, me=me_w)
    ok("its body ahead counted: the pick moves off x 1000 to a spot it does not reach in 1 s",
       sp0[0] >= 990 and sp1[0] < 990 - 8 and d1 < 1.0, str((sp0, sp1, d1, m1)))
    ok("a forced strike while it walks: judged by its live boxes, the farthest strike spot",
       bl.best_strike == (1088.0, 256.0), str(bl.best_strike))
    # the live frame reader: a hurt record with 0x1 (contact damage) is a danger box too; the player's are not
    class _Mem:
        u8 = s32 = staticmethod(lambda a: 0)

    class _G:
        room = staticmethod(lambda cx, cy: 3)
    fake = type("F", (), {})()
    fake.sn, fake.a, fake.g = type("S", (), {"mem": _Mem()})(), type("A", (), {"player": 1})(), _G()
    rec = lambda role, fl, who, box: dict(role=role, flags=fl, who=who, box=box)
    fr = dict(entities=[], records=[rec("hurt", 0x40000009, "E1", (90, 0, 140, 40)),
                                    rec("hurt", 0x40000008, "E1", (0, 0, 10, 10)),
                                    rec("attack", 2, "E1", (200, 0, 240, 20)),
                                    rec("attack", 2, "P1", (300, 0, 340, 20)),
                                    rec("hurt", 0x40000009, "P1", (400, 0, 410, 10))])
    sa = LiveBody.snap_of(fake, fr)["attacks"]
    ok("frame reader: an enemy's contact hurt box and attack box are dangers; plain hurt and the player's are not",
       sorted((a["kind"], a["box"][0]) for a in sa) == [("attack", 200), ("contact", 90)], sa)
    # a boss's extra words (BOSS_EXTRA_READS): Menace's read with their own types, kept per frame and in snapshots;
    # a boss with none (fafni) gets no "extra" key, so its snapshot is as before
    words = {0x10000 + 0xF760: 1, 0x10000 + 0xF770: 5, 0x10000 + 0xF3A4: 7, 0x10000 + 0xF414: 2090.25,
             0x10000 + 0xF418: 816.0, 0x10000 + 0xF76C: 1, 0x10000 + 0xF762: 0, 0x10000 + 0xF763: 1,
             0x10000 + 0xF4E8: 3}

    class _Mem2:
        u8 = s32 = staticmethod(lambda a: int(words.get(a, 0)))
        f32 = staticmethod(lambda a: float(words.get(a, 0)))
    fake.sn = type("S", (), {"mem": _Mem2()})()
    ent = lambda nm: dict(kind="E", tag="E1", name=nm, x=2400.0, y=1408.0, hp=900, hpmax=1500, face=1,
                          obj=0x10000, boxes=[])
    se = LiveBody.snap_of(fake, dict(entities=[ent("last"), ent("fafni")], records=[]))["enemies"]
    ok("Menace's extra words read with their types (u8 intro/floor/ledge, s32 step/state/deft/pick, f32 tx/ty)",
       se[0]["extra"] == dict(intro=1, step=5, state=7, tx=2090.25, ty=816.0, deft=1, floor=0, ledge=1, pick=3) and
       se[0]["ai"] == (7, 3) and "extra" not in se[1], se)
    sd = snap_dict("every:30", 30.0, dict(kind="stage", me=None, enemies=se))
    ok("snapshot keeps Menace's extra words (floats to 0.1); fafni's entry has exactly the old keys",
       sd["enemies"][0]["extra"]["tx"] == 2090.2 and sd["enemies"][0]["extra"]["intro"] == 1 and
       list(sd["enemies"][1]) == ["tag", "name", "hp", "hpmax", "boss", "room", "x", "y"], sd)
    # a boss-rules Stage boss of an ordinary class (boss byte 0): the frame reader marks it a boss [F6 2026-12-07]
    fake.sn = type("S", (), {"mem": _Mem()})()
    fake.rules = hs_stage.RuleBosses([("boss", "ya_skl", 550.0, 735.0)])
    sk = lambda tag, x: dict(ent("ya_skl"), tag=tag, x=x, y=735.0)
    se = LiveBody.snap_of(fake, dict(entities=[sk("E4", 560.0), sk("E5", 600.0), dict(ent("zombi"), x=550.0, y=735.0)],
                                     records=[]))["enemies"]
    ok("boss rules: the ya_skl at its Stage boss placement is a boss (boss byte 0); a 2nd ya_skl and a zombi are not",
       [e["boss"] for e in se] == [True, False, False], se)
    fake.rules = hs_stage.RuleBosses([("boss", "ya_skl", 550.0, 735.0)])
    se = LiveBody.snap_of(fake, dict(entities=[sk("E4", 640.0), sk("E5", 552.0)], records=[]))["enemies"]
    ok("boss rules: two ya_skl first seen in one frame: the one nearest the placement is the boss (not the lower tag)",
       [e["boss"] for e in se] == [False, True], se)
    del fake.rules
    # boss area unknown: exploration finds the boss (boss in sight interrupts travel)
    w = demo_world()
    rc, rep, ag, logs = play(w, sim_stage(w, None))
    ok("unknown boss area: explores, finds and beats the boss", rc == 0 and any("explore" in t[1] for t in
                                                                            rep["timeline"]), rep["reason"])
    # --until room:N and explored
    rc, rep, _, _ = play(demo_world(boss=None), until="room:4")
    ok("--until room:4", rc == 0 and rep["reason"].startswith("--until room:4"))
    w = demo_world(boss=None, enemies=[])
    rc, rep, _, _ = play(w, sim_stage(w, None), until="explored")
    ok("--until explored visits every room", rc == 0 and rep["rooms_visited"] == [1, 2, 3, 4, 5, 6])
    # --until clear with no boss (live 2026-12-06 AB4 gave up with enemies alive): the enemies left are hunted down
    w = demo_world(boss=None, clear_all=True, enemies=[dict(name="zombi", room=2, x=500, hp=20, dmg=10, chase=True),
                                                       dict(name="golem", room=6, x=800, hp=300, dmg=5, chase=False)])
    rc, rep, ag, _ = play(w, sim_stage(w, None))
    ok("--until clear, no boss: hunts the 300 HP enemy engage avoided; the stage ends with no enemy left",
       rc == 0 and rep["hunted"] >= 1 and all(e["hp"] <= 0 for e in w.ens) and
       any(t[1].startswith("hunt") for t in rep["timeline"]), "%s; hunted %d" % (rep["reason"], rep["hunted"]))
    w = demo_world(boss=None, clear_all=True, enemies=[dict(name="golem", room=6, x=800, hp=300, dmg=5, chase=False)])
    rc, rep, ag, _ = play(w, sim_stage(w, None), until="time")
    ok("--until time without --hunt: stands still, nothing hunted", rep["hunted"] == 0)
    global HUNT_TIME
    HUNT_TIME = True
    w = demo_world(boss=None, clear_all=True, enemies=[dict(name="golem", room=6, x=800, hp=300, dmg=5, chase=False)])
    rc, rep, ag, _ = play(w, sim_stage(w, None), until="time")
    HUNT_TIME = False
    ok("--until time --hunt, no boss: the enemy left after exploring is hunted (two-PC C4)",
       rep["hunted"] >= 1 and all(e["hp"] <= 0 for e in w.ens), "%s; hunted %d" % (rep["reason"], rep["hunted"]))
    w = demo_world(boss=None, enemies=[dict(name="wall", room=4, x=1100, hp=1e7, dmg=1, chase=False)])
    rc, rep, ag, _ = play(w, sim_stage(w, None))
    ok("--until clear, no boss, an enemy that won't die: HUNT_TRIES tries, then gives up with a hunt note",
       rc == 2 and ag.hunt_fails.get("E1") == HUNT_TRIES and "hunt: 0 enemies killed, 1 left alive" in rep["reason"],
       rep["reason"])
    ok("--until clear, a ground enemy hunted: plain strikes, body.hunt_air never used (T-sense-hunt-flyer-high)",
       not getattr(ag.b, "air_calls", None) and not any("air hunt" in str(t) for t in rep["timeline"]),
       getattr(ag.b, "air_calls", None))
    # a high hovering flyer (live 2026-12-06 AB4: DLL_FCbat 236 px over the floor, 0 killed after 4 x 15 s of ground
    # tries): the hunt goes under it and uses the jump plan; one out of a jump's reach gets the reach hop first
    w = demo_world(boss=None, clear_all=True, enemies=[dict(name="DLL_FCbat", room=2, x=550, hp=40, dmg=0, alt=100.0)])
    rc, rep, ag, _ = play(w, sim_stage(w, None))
    ok("--until clear, a flyer 100 px up: hunted with the jump plan (no reach hop), killed, the stage ends",
       rc == 0 and w.ens[0]["hp"] <= 0 and rep["hunted"] == 1 and ag.b.air_calls and
       all(c[0] == "jump plan" for c in ag.b.air_calls), "%s; %s" % (rep["reason"], getattr(ag.b, "air_calls", None)))
    w = demo_world(boss=None, clear_all=True, enemies=[dict(name="DLL_FCbat", room=2, x=550, hp=40, dmg=0, alt=236.0,
                                                            wakes=True)])
    rc, rep, ag, _ = play(w, sim_stage(w, None))
    calls = getattr(ag.b, "air_calls", [])
    ok("--until clear, a flyer 236 px up (AB4): reach hop under it, then the jump plan kills it once it comes down",
       rc == 0 and w.ens[0]["hp"] <= 0 and rep["hunted"] == 1 and ("reach hop", 236.0) in calls and
       calls[-1] == ("jump plan", 60.0) and abs(ag.b.w.x - 550) <= 2, "%s; %s" % (rep["reason"], calls))
    w = demo_world(boss=None, clear_all=True, enemies=[dict(name="DLL_FCbat", room=2, x=550, hp=40, dmg=0, alt=236.0)])
    rc, rep, ag, _ = play(w, sim_stage(w, None))
    calls = getattr(ag.b, "air_calls", [])
    ok("--until clear, a flyer that never comes in reach: HUNT_AIR_TRIES air tries per hunt try, then given up",
       rc == 2 and ag.hunt_fails.get("E1") == HUNT_TRIES and calls.count(("reach hop", 236.0)) ==
       HUNT_TRIES * HUNT_AIR_TRIES and any("air hunt, last:" in str(t) for t in rep["timeline"]),
       "%s; %d calls" % (rep["reason"], len(calls)))
    # T-sense-hunt-crowd (live limits_folded 2026-12-07: 100 stacked Creatures; the target read no HP drop while the
    # swings wore down the others, 8 "misses", contact hits took 303 HP in 22 s, no back-off): a shielded target in
    # a chasing crowd of 8, 5 px apart, no heals, one death ends the stage
    def crowd(n=8, hp=100):
        rooms = {1: (0, 1600, 400)}
        ens = [dict(name="DLL_FCfranc", room=1, x=700 + 5 * k, hp=hp, dmg=10, chase=True, speed=20.0) for k in range(n)]
        ens[0]["shield"] = True
        return PlayWorld(rooms, {}, (1, 560.0), ens, None, death="over", clear_all=True, hp=100.0)
    w = crowd()
    rc, rep, ag, _ = play(w, sim_stage(w, None), minutes=1.0, deaths=0)
    tl = [str(t) for t in rep["timeline"]]
    died_at = next((t[0] for t in rep["timeline"] if "died" in str(t[3]) or t[1] == "recover"), None)
    back_at = next((t[0] for t in rep["timeline"] if "backed off" in str(t[3])), None)
    ok("crowd: a swing that wore down the others is a crowd hit, not a miss (the fight moves to the most worn one)",
       any("crowd hits" in t for t in tl) and not any("8 misses" in t for t in tl), tl[:6])
    ok("crowd: backs off before dying (inside the crowd under %.0f%% HP, or at low HP with no heal)" % CROWD_RETREAT_PCT,
       rep["backoffs"] >= 1 and back_at is not None and (died_at is None or back_at < died_at),
       "backoffs %d, first at %s, death at %s; %s" % (rep["backoffs"], back_at, died_at, tl[:8]))
    ok("crowd: the low-HP hold is bounded (LOW_HOLD_S): it fights on, the run does not end on the time limit",
       "time limit" not in rep["reason"] and any("hunt" in t[1] and t[0] > 20.0 for t in rep["timeline"]),
       "%s; %s" % (rep["reason"], tl[-6:]))
    w = crowd(hp=30)
    rc, rep, ag, _ = play(w, sim_stage(w, None), minutes=1.0, deaths=0)
    ok("crowd of weaker ones (30 HP): the crowd hits add up to kills",
       rep["kills"] >= 1, "kills %d, %.0f s, %s; %s" % (rep["kills"], rep["seconds"], rep["reason"],
                                                       [str(t) for t in rep["timeline"]][-6:]))
    # live HC 2026-12-07 (20 Creatures): the back-off's walk dodged, every step inside the crowd stop-dodged, three
    # stops ended it as stalled where it stood; 3 silent back-offs, death at t 29.6. CrowdStall plays that nav: a
    # dodging walk (travel_xy) with CROWD_N enemies within CROWD_PX stalls at once; escape_xy (no dodges) walks.
    class CrowdStall(SimBody):
        def travel_xy(self, x, y, tol=8.0, timeout=10.0, hook=None, avoid=None):
            if sum(1 for e in self.w.ens if e["hp"] > 0 and abs(e["x"] - self.w.x) <= CROWD_PX) >= CROWD_N:
                self.stalls = getattr(self, "stalls", 0) + 1
                return False, "stalled at x=%.0f: 3 stop dodges in a row" % self.w.x
            return SimBody.travel_xy(self, x, y, tol, timeout, hook)

    class CrowdEscape(CrowdStall):
        def escape_xy(self, x, y, tol=8.0, timeout=10.0, hook=None):
            self.escapes = getattr(self, "escapes", 0) + 1
            return SimBody.travel_xy(self, x, y, tol, timeout, hook)
    w = crowd()
    rc, rep, ag, lg = play(w, sim_stage(w, None), minutes=1.0, deaths=0, body=CrowdEscape(w))
    died_at = next((t[0] for t in rep["timeline"] if "died" in str(t[3]) or t[1] == "recover"), None)
    back_at = next((t[0] for t in rep["timeline"] if "backed off" in str(t[3])), None)
    ok("crowd, a nav that stalls dodging walks inside it (HC): the back-off walks out with no dodges, before dying",
       getattr(ag.b, "escapes", 0) >= 1 and back_at is not None and (died_at is None or back_at < died_at),
       "escapes %s, back at %s, death at %s; %s" % (getattr(ag.b, "escapes", 0), back_at, died_at,
                                                   [str(t) for t in rep["timeline"]][:6]))
    w = crowd()
    rc, rep, ag, lg = play(w, sim_stage(w, None), minutes=1.0, deaths=0, body=CrowdStall(w))
    ok("crowd, a back-off whose walk fails: logged as 'back-off failed' (never 'backed off'), the fight goes on",
       rep["backoffs"] >= 1 and any("back-off failed, x=" in ln and "fighting on" in ln for ln in lg) and
       not any("backed off" in str(t[3]) for t in rep["timeline"]),
       "backoffs %d; %s; %s" % (rep["backoffs"], [ln for ln in lg if "back-off" in ln][:3],
                                [str(t) for t in rep["timeline"]][:4]))
    # review 2026-12-07: low HP with no heal and one motionless enemy left: no endless hold, it is hunted and killed
    w = PlayWorld({1: (0, 1600, 400)}, {}, (1, 300.0), [dict(name="zombi", room=1, x=700, hp=20, dmg=10)], None,
                  clear_all=True, hp=100.0)
    w.hp = 30.0
    rc, rep, ag, _ = play(w, sim_stage(w, None), minutes=1.0)
    ok("low HP (30%), no heal, one lone enemy: hunted and killed, the stage ends (no hold to the time limit)",
       rc == 0 and rep["kills"] == 1 and rep["seconds"] < 30.0, "%s; %.0f s; %s" % (rep["reason"], rep["seconds"],
                                                                         rep["timeline"][-4:]))
    ag2 = Agent(SimBody(crowd()), sim_stage(crowd(), None), hs_stage.Memory(None), "clear", log=lambda *_: None)
    s_ = ag2.b.read()
    s_["me"]["x"], s_["me"]["hp"] = 1580.0, 20.0
    for e_ in s_["enemies"]:
        e_["x"] = 1560.0
    ok("crowd: no back-off spot when cornered (the only way out is through them): fight on",
       ag2.backoff_spot(s_) is None, ag2.backoff_spot(s_))
    # T-sense-hunt-commit (live AB-2 2026-12-07): two Skeletons that hop back from each swing in reach. The old
    # 2-miss rule left each after ~2 s and switched to the other: 0 killed. Committed, each is pinned to a wall and dies.
    def hoppers():
        return demo_world(boss=None, clear_all=True, enemies=[dict(name="ya_skl", room=2, x=420, hp=12, dmg=0, hops=50.0),
                                                              dict(name="ya_skl", room=2, x=560, hp=12, dmg=0, hops=50.0)])
    w = hoppers()
    rc, rep, ag, _ = play(w, sim_stage(w, None), minutes=4)
    ok("commit: two hopping Skeletons (AB-2) each struck until it dies; both killed, the stage ends",
       rc == 0 and all(e["hp"] <= 0 for e in w.ens) and rep["kills"] == 2 and rep["avoided"] <= 1,
       "%s; kills %d avoided %d" % (rep["reason"], rep["kills"], rep["avoided"]))
    g_, old_ = globals(), (COMMIT_MISSES, COMMIT_S)
    try:
        g_["COMMIT_MISSES"], g_["COMMIT_S"] = 2, 0.0
        w = hoppers()
        rc, rep, ag, _ = play(w, sim_stage(w, None), minutes=4)
    finally:
        g_["COMMIT_MISSES"], g_["COMMIT_S"] = old_
    ok("commit: the same stage with the old 2-miss rule is not cleared (the test sees the AB-2 failure)",
       rc != 0 and any(e["hp"] > 0 for e in w.ens), "%s; kills %d" % (rep["reason"], rep["kills"]))

    class WallBody(SimBody):
        def strike(self, tag, timeout=6.0, hook=None, closer=0.0):
            self.n = getattr(self, "n", 0) + 1
            self._tick(hook)
            return False, "approach %s(ledge): wall 5 cells high at x=600 (max step 3)" % tag
    w = demo_world(boss=None, enemies=[dict(name="ledge", room=2, x=500, hp=12, dmg=0)])
    w.room, w.x = 2, 400.0
    wb = WallBody(w)
    ag = Agent(wb, sim_stage(w, None), hs_stage.Memory(None), "clear", log=lambda *a: None)
    okk, why = ag.kill(dict(w.snap()["enemies"][0]), budget=HUNT_BUDGET, hunt=True)
    ok("commit: a target out of reach (2 'wall' results in a row) is left at once, the reason named",
       not okk and wb.n == COMMIT_UNREACH and "out of reach: approach" in why, why)
    # T-sense-flying-boss-strike (live AB-4 2026-12-07): a bat boss 86 px over the floor, no hurt record: every ground
    # strike "hurt box from guess, attack box seen, no overlap". After GUESS_MISSES the round re-plans (hunt_air under
    # its x) and the strike spots that missed are left out.
    def batboss():
        return demo_world(enemies=[], boss=dict(name="DLL_aBBAT", room=5, x=1440, y=400, face=-1, hp=40, dmg=10,
                                                alt=86.0, guess=True, pattern=[(4.0, 0.0, 0.3, -30, 30)]))
    w = batboss()
    rc, rep, ag, _ = play(w, minutes=4)
    fb = rep["fights"]["DLL_aBBAT"]
    sx = [float(re.search(r"strike from x=([-\d.]+)", t[3]).group(1)) for t in rep["timeline"]
          if "strike from x=" in str(t[3])]
    ok("guess box: re-plans under the flying boss after %d no-overlap misses and beats it (AB-4)" % GUESS_MISSES,
       rc == 0 and fb["won"] and fb.get("replans", 0) >= 1 and fb.get("replan_hits", 0) >= 1 and
       fb.get("guess_misses", 0) >= GUESS_MISSES and any("re-plan after" in str(t[3]) for t in rep["timeline"]),
       "%s; replans %s hits %s misses %s" % (rep["reason"], fb.get("replans"), fb.get("replan_hits"),
                                             fb.get("guess_misses")))
    ok("guess box: the strike spot varies after a guess miss (not the same x twice in a row)",
       len(sx) >= 2 and sx[0] != sx[1], sx[:4])
    g_, old_ = globals(), GUESS_MISSES
    try:
        g_["GUESS_MISSES"] = 10 ** 6
        w = batboss()
        rc, rep, ag, _ = play(w, minutes=2)
    finally:
        g_["GUESS_MISSES"] = old_
    ok("guess box: without the re-plan the same fight deals 0 damage (the test sees the AB-4 failure)",
       rc != 0 and w.boss["hp"] == 40, "%s; boss hp %s" % (rep["reason"], w.boss["hp"]))
    # T-sense-boss-air-gate (live BA7 2026-12-07 22:15): a danger right under the boss (Dracula's own body box on the
    # floor) no longer stops the air try; a danger everywhere stops it only until GUESS_FORCE misses in a row.
    old_d = BossLearner.danger
    for name_, cover, old_rule in (("under it only", 20.0, False), ("everywhere", 1e9, False),
                                   ("under it only, old gate", 20.0, True)):
        def dz(self_, b, x, y, now_boxes=(), cover=cover):
            return 1.0 if abs(x - b["x"]) < cover else old_d(self_, b, x, y, now_boxes)
        old_ad = Agent.air_danger
        try:
            BossLearner.danger = dz
            if old_rule:
                Agent.air_danger = lambda self_, b, f, me, nb, ln: (ln.danger(b, b["x"], me["y"], nb), False)
            w = batboss()
            rc, rep, ag, _ = play(w, minutes=4)
        finally:
            BossLearner.danger, Agent.air_danger = old_d, old_ad
        fb = rep["fights"]["DLL_aBBAT"]
        if old_rule:
            ok("air gate: with the old under-it-only gate the same fight deals 0 damage (the test sees the BA7 failure)",
               rc != 0 and w.boss["hp"] == 40, "%s; boss hp %s" % (rep["reason"], w.boss["hp"]))
        else:
            ok("air gate: danger %s: the air re-plan still runs and beats the flying boss (BA7)" % name_,
               rc == 0 and fb["won"] and fb.get("replan_hits", 0) >= 1 and
               (fb.get("replans_forced", 0) >= 1) == (cover > 100),
               "%s; replans %s forced %s hits %s" % (rep["reason"], fb.get("replans"), fb.get("replans_forced"),
                                                    fb.get("replan_hits")))
    # T-sense-ab4-bat-inert (live AB-4 2026-12-07): a boss that vanished (no hurt record, not moving): the run ends
    class _Clk:
        t = 0.0
        now = lambda self: self.t
    ag = Agent(_Clk(), sim_stage(w, None), hs_stage.Memory(None), "clear", log=lambda *a: None)
    bs = dict(name="DLL_aBBAT", tag="E2", x=228.4, y=714.2)
    ag.fights["DLL_aBBAT"] = dict(won=False, boxes_seen={"hurt 29 [-8,0,8,16]": 5})
    msg = "boss DLL_aBBAT: strike from x=184 (danger 0.00): E2(DLL_aBBAT) move=x dx=46 hp 40 -> 40, hurt box from guess, attack box overlapped at +0.38 s, player states [23]"
    for k in range(INERT_SWINGS - 1):
        ag.b.t = 2.6 * k
        ag.guess_note(bs, msg)
    ok("inert boss: not yet after INERT_SWINGS - 1 guess strikes", not getattr(ag, "inert", None))
    ag.b.t = 2.6 * INERT_SWINGS
    ag.guess_note(bs, msg)
    ok("inert boss: INERT_SWINGS no-damage guess strikes at a boss that never moved end the run as inert (vanished)",
       "boss inert (vanished)" in (getattr(ag, "inert", None) or ""), getattr(ag, "inert", None))
    ag.inert = None
    ag.guess_note(dict(bs, x=300.0), msg)
    ag.guess_note(dict(bs, x=300.0), msg.replace("hp 40 -> 40", "hp 40 -> 30"))
    ok("inert boss: a boss that moved or took damage resets the count", not ag.inert and "inert" not in ag.fights["DLL_aBBAT"])
    lmsg = ("boss x1dr00: strike from x=1100 (danger 0.00): E6(x1dr00) move=x dx=20 hp 800 -> 800, hurt box from list, "
            "attack box seen, no overlap, player states [3, 1]")
    for high_, want in ((True, 2), (False, 0)):
        class _HiClk(_Clk):
            air_target = lambda self, tag, h=high_: h
        ah = Agent(_HiClk(), sim_stage(w, None), hs_stage.Memory(None), "clear", log=lambda *a: None)
        ah.fights["x1dr00"] = dict(won=False)
        for k in range(2):
            ah.guess_note(dict(name="x1dr00", tag="E6", x=1120.0 + 30 * k, y=675.0), lmsg)
        ok("air gate: a listed hurt box %s the ground swing: its no-overlap misses %s toward the re-plan (BA7)" % (
            ("above", "count") if high_ else ("in reach of", "do not count")),
           ah.fights["x1dr00"].get("gmiss", 0) == want, ah.fights["x1dr00"])
    dr = dict(name="x1dr00", tag="E6", x=1120.0, y=675.0)
    ag.fights["x1dr00"] = dict(won=False)
    for k in range(INERT_SWINGS + 1):
        ag.b.t = 100.0 + 1.8 * k
        ag.guess_note(dr, msg)
    ok("inert boss: no hurt record yet this fight (an intro): not given up after INERT_SWINGS strikes", not ag.inert,
       ag.inert)
    ag.b.t = 100.0 + INERT_UNSEEN_S + 1
    ag.guess_note(dr, msg)
    ok("inert boss: never a hurt record, INERT_UNSEEN_S later: given up", "never showed a hurt box" in (ag.inert or ""),
       ag.inert)
    ag.inert = None
    w = demo_world(enemies=[dict(name="golem", room=6, x=800, hp=300, dmg=5, chase=False)])
    w.boss.update(result_delay=1e9)   # (the boss falls, no result screen comes)
    rc, rep, ag, _ = play(w)
    ok("--until clear, the boss fell and no result came: after the area wait the enemy left is hunted",
       rep["fights"]["gergoth"]["won"] and rep["hunted"] == 1 and w.ens[0]["hp"] <= 0 and
       "no stage end came" in rep["reason"], "%s; hunted %d" % (rep["reason"], rep["hunted"]))
    w = demo_world(enemies=[dict(name="brau", room=6, x=800, hp=300, dmg=5, chase=False)])   # (a second boss, by name)
    w.boss.update(result_delay=1e9)
    rc, rep, ag, _ = play(w, minutes=8)
    ok("--until clear, two bosses: the first one's fall does not drop the goal; both fought and beaten, none hunted",
       rep["fights"]["gergoth"]["won"] and rep["fights"].get("brau", {}).get("won") and rep["hunted"] == 0,
       "%s; fights %s" % (rep["reason"], {n: f["won"] for n, f in rep["fights"].items()}))
    w = demo_world(enemies=[dict(name="golem", room=6, x=800, hp=300, dmg=5, chase=False)])
    rc, rep, ag, _ = play(w)
    ok("--until clear with a boss: the boss ends the stage, nobody is hunted", rc == 0 and rep["hunted"] == 0,
       "%s; hunted %d" % (rep["reason"], rep["hunted"]))
    # kill vs avoid: a tanky walker off the route is avoided; a cheap one in the way is killed
    w = demo_world(boss=None, enemies=[dict(name="zombi", room=2, x=480, hp=10, dmg=10),
                                       dict(name="golem", room=3, x=700, hp=900, dmg=5, chase=False)])
    rc, rep, ag, _ = play(w, until="room:5")
    ok("kills the cheap blocker, avoids the 900 HP one", rc == 0 and rep["kills"] == 1 and rep["avoided"] >= 1,
       "kills %d avoided %d" % (rep["kills"], rep["avoided"]))
    # respawning enemies (user 2026-12-08): the same cheap blocker at a spot the stage memory knows it comes back to
    # is passed, not killed; a kill seen coming back during the run is learned as such
    mem = hs_stage.Memory(None)
    mem.stage("sim#0").setdefault("respawns", []).append([2, "zombi", 480, 400])
    w = demo_world(boss=None, enemies=[dict(name="zombi", room=2, x=480, hp=10, dmg=10)])
    rc, rep, ag, _ = play(w, until="room:5", mem=mem)
    ok("a known respawning blocker is passed, not killed", rc == 0 and rep["kills"] == 0 and rep["respawn_skips"] >= 1,
       "%s; kills %d passed %d" % (rep["reason"], rep["kills"], rep["respawn_skips"]))
    w = demo_world(boss=None, enemies=[dict(name="zombi", room=2, x=480, hp=10, dmg=10, respawn=0.5)])
    rc, rep, ag, logs = play(w, until="room:5")
    ok("a blocker killed and seen back at its spot is learned as respawning",
       rc == 0 and rep["kills"] == 1 and [2, "zombi", 480, 400] in rep["respawns"],
       "%s; kills %d respawns %s" % (rep["reason"], rep["kills"], rep["respawns"]))
    w = demo_world(boss=None, enemies=[dict(name="zombi", room=2, x=480, hp=10, dmg=10, respawn=0.5)])
    mem = hs_stage.Memory(None)
    rc, rep, ag_nl, _ = play(w, until="room:5", mem=mem, learn=False)
    ok("--no-learn: a blocker seen back at its spot is passed this run but its spot is not kept in the stage memory",
       rc == 0 and rep["kills"] == 1 and rep["respawns"] == [] and mem.stage("sim#0")["respawns"] == [] and
       ag_nl.respawning, "%s; respawns %s respawning %s" % (rep["reason"], rep["respawns"], ag_nl.respawning))
    e2 = dict(tag="E1", name="zombi", room=2, x=482.0, y=400.0, hp=10.0)
    ag.until = "clear"
    ok("--until clear's hunt leaves a respawning enemy alone", ag.respawns(e2) and not ag.hunt_left(dict(enemies=[e2])),
       str(ag.respawning))
    ag.until = "time"
    ok("--until time --hunt's hunt still goes after a respawning enemy (fork_r1_own 2026-12-12)",
       [x["tag"] for x in ag.hunt_left(dict(enemies=[e2]))] == ["E1"], str(ag.respawning))
    ag.until = "room:5"
    # fork_r1_own 2026-12-12: the guest's stages.json knew respawn spots for the zombies, so `play --hunt` never went
    # after them; --until time --hunt now hunts an enemy at a known respawn spot down (HUNT_TIME: global above)
    mem = hs_stage.Memory(None)
    mem.stage("sim#0").setdefault("respawns", []).append([6, "golem", 800, 200])
    w = demo_world(boss=None, clear_all=True, enemies=[dict(name="golem", room=6, x=800, hp=300, dmg=5, chase=False)])
    HUNT_TIME = True
    try:
        rc, rep, ag_t, _ = play(w, sim_stage(w, None), until="time", mem=mem)
    finally:
        HUNT_TIME = False
    ok("--until time --hunt: an enemy at a known respawn spot is hunted down, not left alone",
       rep["hunted"] >= 1 and all(e["hp"] <= 0 for e in w.ens) and len(ag_t.kill_spots) == 1 and
       all(abs(a - b) <= RESPAWN_NEAR for a, b in zip(ag_t.kill_spots[0][2:], (800, 200))),   # (seen at that spot)
       "%s; hunted %d kill spots %s" % (rep["reason"], rep["hunted"], ag_t.kill_spots))
    me2 = dict(x=400.0, y=400.0, room=2, hp=100.0, hpmax=100.0)
    ag.route_dir, ag.cool = 1, {}
    e3 = dict(e2, x=480.0, vx=0.0, hpmax=10.0)
    skip = ag.engage(dict(enemies=[e3]), me2)
    ag.respawn_fight_until = ag.b.now() + 5.0   # (as after a failed travel)
    ok("a standing respawning enemy ahead is passed, but fought once a travel failed (review: it must not block)",
       skip is None and (ag.engage(dict(enemies=[e3]), me2) or {}).get("tag") == "E1", str(skip))
    # learning: the enemy's contact damage and damage per swing are kept
    mem = hs_stage.Memory(None)
    play(demo_world(), mem=mem)
    ok("learns enemy damage dealt and taken", mem.d["enemies"]["zombi"]["dealt"] and
       mem.d["enemies"]["zombi"]["kills"] >= 1)
    # heal
    w = demo_world(boss=None, heal_items=2, hp=100.0,
                   enemies=[dict(name="bat", room=2, x=420, hp=60, dmg=35, chase=True)])
    w.hp = 60.0   # (one bite takes it under 50 %)
    rc, rep, ag, _ = play(w, until="room:4", heal_below=50.0)
    ok("heals below the threshold", rep["heals"] >= 1 and w.items < 2, "heals %d" % rep["heals"])
    # death -> respawn -> carries on
    w = demo_world(boss=None, enemies=[dict(name="ogre", room=3, x=700, hp=40, dmg=60, chase=True)])
    rc, rep, ag, _ = play(w, until="room:5", deaths=5)
    ok("death -> respawn -> carries on", rc == 0 and rep["deaths"] >= 1 and rep["death_kind"] == "respawn",
       "%d deaths, %s" % (rep["deaths"], rep["reason"]))
    # death -> stage over
    w = demo_world(boss=None, death="over", enemies=[dict(name="ogre", room=2, x=420, hp=400, dmg=200, chase=True)])
    rc, rep, _, _ = play(w, until="room:5")
    ok("death -> stage over -> FAIL", rc == 1 and "stage over" in rep["reason"] and rep["death_kind"] == "stage over",
       rep["reason"])
    # key-moment shots (--shots): a fake grab; death, hits, boss first seen / dead
    import hs_shots
    import shutil
    import tempfile

    class FakeIm:
        def save(self, p):
            open(p, "wb").write(b"png")
    sd = tempfile.mkdtemp()
    try:
        sh = hs_shots.Shots(os.path.join(sd, "r_shots"), grab=FakeIm, cap=40)
        w = demo_world(enemies=[dict(name="ogre", room=3, x=700, hp=40, dmg=60, chase=True)])
        rc, rep, _, _ = play(w, deaths=5, shots=sh)
        why = sorted(set(x["reason"] for x in rep.get("shots", [])))
        logl = open(os.path.join(sd, "r_shots", "shots.log"), encoding="utf-8").read().splitlines()
        ok("key-moment shots: death, hit, boss, boss_dead, each in shots.log",
           {"death", "hit", "boss", "boss_dead"} <= set(why) and len(logl) == len(rep["shots"]) <= 40, str(why))
    finally:
        shutil.rmtree(sd, ignore_errors=True)
    # death limit
    w = demo_world(boss=None, enemies=[dict(name="ogre", room=2, x=420, hp=4000, dmg=200, chase=True)])
    rc, rep, _, _ = play(w, until="room:5", deaths=2)
    ok("death limit gives up", rc == 2 and "death limit" in rep["reason"], rep["reason"])
    # stuck link: 3 -> 4 can't be passed; the agent blocks it and takes the 2-6-4 detour
    w = demo_world(boss=None, enemies=[], stuck_links=[(3, 4)])
    mem = hs_stage.Memory(None)
    rc, rep, ag, _ = play(w, until="room:5", mem=mem)
    ok("stuck link blocked, detour taken", rc == 0 and [3, 4] in rep["blocked"] and 6 in rep["rooms_visited"],
       "blocked %s" % rep["blocked"])
    bl = mem.stage("sim#0")["blocked"]
    ok("the blocked link is remembered for the next run, stamped with the nav version and run",
       [[3, 4, nav_version(), mem.stage("sim#0")["runs"]]] == bl, str(bl))
    rn, v = 10, nav_version()
    lb = learned_blocked([[1, 2], [2, 3, "old", 10], [3, 4, v, 10], [4, 5, v, 5], [5, 6, v, 6]], rn, v)
    ok("learned blocked links: no stamp, other nav code or %d runs old are tried again" % BLOCKED_RUNS,
       lb == {(3, 4), (5, 6)}, str(sorted(lb)))
    w = demo_world(boss=None, enemies=[], stuck_links=[(3, 4)])
    rc, rep, ag, _ = play(w, until="room:5", mem=mem)   # (the same nav code, next run: blocked from the start)
    ok("a blocked link is not tried again by the same nav code", (3, 4) in ag.blocked and rc == 0 and
       not any("3 -> 4" in str(t) for t in rep["timeline"]) and 6 in rep["rooms_visited"], str(rep["blocked"]))
    bl[0][2] = "0ldnav00"   # (as if the nav code changed: the entry is no longer enforced)
    w = demo_world(boss=None, enemies=[], stuck_links=[(3, 4)])
    rc, rep, ag, _ = play(w, until="room:5", mem=mem)
    bl = mem.stage("sim#0")["blocked"]
    ok("after a nav change the stale blocked link no longer blocks (the route may use it again)",
       rc == 0 and (3, 4) not in ag.blocked and bl[0][2] == "0ldnav00",
       "%s; run blocked %s, visited %s" % (bl, rep["blocked"], rep["rooms_visited"]))
    # nothing reachable: the boss area is cut off
    rooms = {1: (0, 320, 400), 2: (320, 640, 400), 5: (1280, 1600, 400)}
    w = PlayWorld(rooms, {(1, 2): (318, 322)}, (1, 60.0), [], None)
    st = sim_stage(w, {5})
    st.link(2, 5)   # (the grid says they touch; the body can't get there)
    rc, rep, _, _ = play(w, st)
    ok("unreachable boss area: gives up with a report", rc == 2 and "not reachable" in rep["reason"], rep["reason"])
    # boss learning: the second fight with the learned map takes fewer hits than no learning at all
    base_hits, learned_hits = [], []
    for learn, out in ((False, base_hits), (True, learned_hits)):
        mem = hs_stage.Memory(None)
        for _ in range(2):
            w = demo_world(enemies=[], hp=400.0)
            rc, rep, ag, _ = play(w, mem=mem, learn=learn)
            out.append((rc, w.boss_hits))
    ok("boss learner: fewer boss hits than without learning", learned_hits[1][1] < base_hits[1][1] and
       learned_hits[1][0] == 0, "without %s, with %s" % ([h for _, h in base_hits], [h for _, h in learned_hits]))
    b = dict(x=100.0, y=400.0, face=-1)
    ln = BossLearner(hs_stage.Memory(None).boss("t"))
    for _ in range(10):
        ln.observe(b, [dict(box=(10.0, 340.0, 100.0, 400.0))])   # (in front: the boss faces left)
    ok("danger map: front high, behind low", ln.danger(b, 60, 400) > 0.9 and ln.danger(b, 140, 400) == 0.0)
    ok("boss notes avoid a zone", BossLearner(hs_stage.Memory(None).boss("u"), notes={"avoid": [[0, 60]]}).danger(
        b, 60, 400) >= 1.0)
    # timer: relaxed takes the safe detour around a dangerous room; pressed takes the short way through it
    def route_with(limit):
        w = demo_world(boss=None, enemies=[dict(name="spiker", room=3, x=800, hp=30, dmg=10)], limit=limit)
        mem = hs_stage.Memory(None)
        hs_stage.keep(mem.enemy("spiker")["contact"], 60.0)
        ag = Agent(SimBody(w), sim_stage(w, {5}), mem, "room:5", log=lambda *_: None)
        ag.seen["E1"] = dict(tag="E1", name="spiker", room=3, hp=30, hpmax=30, boss=False, t=0.0, x=800, y=400)
        w.room, w.x = 2, 400.0
        g = ag.choose(w.snap())
        return g, ag.pressed
    g1, p1 = route_with(9000.0)
    g2, p2 = route_with(60.0)
    ok("timer relaxed: detour around the dangerous room", g1[0] == "travel" and g1[1] == 6 and not p1, str(g1))
    ok("timer pressed: the short way through it", g2[0] == "travel" and g2[1] == 3 and p2, str(g2))
    w = demo_world(limit=20.0, enemies=[])
    rc, rep, _, _ = play(w)
    ok("clock runs out: stage over -> FAIL", rc == 1 and "stage over" in rep["reason"])
    # a boss that shows 40 s after the start and a result screen 35 s after its death: holds, fights, waits: PASS
    w = demo_world(enemies=[])
    w.boss.update(appear=40.0, result_delay=35.0)
    rc, rep, _, _ = play(w)
    ok("late boss + slow result screen: holds in the area, then PASS", rc == 0 and
       any(t[1].startswith("hold") for t in rep["timeline"]) and rep["fights"]["gergoth"]["won"], rep["reason"])
    # live-style tick reads (no max HP): the heal still interrupts travel, from the full read's max
    w = demo_world(boss=None, heal_items=1, enemies=[dict(name="bat", room=2, x=450, hp=9000, dmg=45, chase=True)])
    body = SimBody(w)
    tick = body._tick

    def nomax(hook):
        return tick((lambda s: hook(dict(s, me=dict(s["me"], hpmax=float("nan")) if s["me"] else None)))
                    if hook else None)
    body._tick = nomax
    ag = Agent(body, sim_stage(w, {5}), hs_stage.Memory(None), "room:5", heal_below=60.0, log=lambda *_: None)
    rc, rep = ag.run()
    ok("heal interrupt works without a max HP in the tick reads", rep["heals"] >= 1 and
       any(t[3] == "heal" for t in rep["timeline"]), "heals %d" % rep["heals"])
    # --until time (T-sense-flat-level-giveup): nothing left to do, it stands until the time is up and passes
    w = demo_world(enemies=[], boss=None, limit=1e9)
    rc, rep, _, _ = play(w, sim_stage(w, None), until="time", minutes=2.0)
    ok("--until time: plays or stands for --minutes, then PASS", rc == 0 and rep["seconds"] >= 120 and
       "time met" in rep["reason"], "%s after %s s" % (rep["reason"], rep["seconds"]))
    # a boss chest shown with a boss-flagged controller left (T-sense-drop-controller-after-clear, live BA7)
    w = demo_world(chest=(1300.0, 400.0, 5))
    ag = Agent(SimBody(w), sim_stage(w, {5}), hs_stage.Memory(None), "clear", log=lambda *a: None)
    ctl = dict(name="x1dr00", tag="E99", boss=1, hp=800.0, hpmax=800.0, x=1440.0, y=400.0, room=5)
    st = dict(kind="stage", me=dict(x=1300.0, y=400.0, room=5, hp=100.0, hpmax=100.0, mp=0.0, mpmax=0.0),
              enemies=[ctl], elapsed=1.0, limit=1e9)
    ag.boss_dead = True
    ok("no chest shown: the boss-flagged placement stays the goal", ag.choose(st)[0] == "boss" and not ag.dropped)
    w.chest["shown"], ag.chest_at = True, -1e9
    g = ag.choose(st)
    ok("the boss chest shown: the leftover boss placement is dropped and the chest is the goal",
       g[0] == "chest" and ag.dropped == {"E99"} and "dropped E99" in g[3] and ag.boss_of(st) is None and
       not ag.boss_alive(st), str(g))
    # a wait on a wheel floor hops (rooms 10, 42, 44), toward the open end only once past the middle
    import hs_nav
    import types
    g = hs_nav.ascii_grid(hs_nav.rows_of(hs_nav.course(40)))
    for x in range(10, 20):
        g.codes[16 * g.w + x] = 0x35
    nmw = hs_nav.NavMap(g, hs_nav.Model(3, path=os.devnull))
    pressed = []

    def hop(x):
        stub = types.SimpleNamespace(nm=nmw, g=g, a=types.SimpleNamespace(
            me=lambda: dict(x=x, y=256.0), press=lambda seq, d: pressed.append((seq[0][0], d))))
        return LiveBody.hop_wheel(stub)
    ok("wheel floor: hop in place on the open half, hop away from the wall past the middle, none off the wheel",
       hop(200.0) and hop(300.0) and not hop(80.0) and pressed == [("A", -1), ("F+A", -1)], str(pressed))
    # minutes limit
    w = demo_world(enemies=[], hp=1e9, limit=1e9, boss=dict(name="wall", room=5, x=1440, y=400, face=-1, hp=1e9,
                                                            dmg=1, pattern=[]))
    rc, rep, _, _ = play(w, minutes=0.5)
    ok("--minutes limit gives up", rc == 2 and "time limit" in rep["reason"])
    # a spike pit (user 2026-12-06: "Soma died because game-sense wouldn't escape the spiked traps"): jump out
    import hs_nav
    cpit = hs_nav.course(40)
    for x in range(20, 26):
        cpit[16][x] = cpit[17][x] = "."
        cpit[18][x] = "^"
    gp = hs_nav.ascii_grid(hs_nav.rows_of(cpit))
    game, _nav, nlogs = hs_nav.sim_nav(gp, hs_nav.Model(1), 22 * 16 + 8, 304.0)
    snp = ObservingSense(game.mm)
    actp = hs.Actor(snp, game, gp, 1, sleep=game.sleep, now=game.now, log=nlogs.append)
    bp = LiveBody(snp, actp, gp, hs_nav.NavMap(gp, hs_nav.Model(1)), hs_stage.build(gp, "t"), log=nlogs.append)
    ok("in a spike pit with no stand spot: in_hazard", bp.in_hazard())
    okk, why = bp.escape_hazard()
    ok("escape_hazard jumps out onto the floor beside the pit", okk and not bp.in_hazard() and
       actp.me()["y"] == 256.0, why)
    # on a moving floor over the same pit: not "in" it (a jump from there falls into the spikes) [game 2026-12-06 G3]
    import hs_ride
    gm = hs_ride.RideSim(gp, hs_nav.Model(1), 22 * 16 + 8, 272.0,
                         floors=[dict(a=(360.0, 272.0), b=(368.0, 272.0), w=32.0, h=16.0, speed=1.0)])
    for _ in range(10):
        gm.step(0.05)
    snm = ObservingSense(gm.mm)
    actm = hs.Actor(snm, gm, gp, 1, sleep=gm.sleep, now=gm.now, log=nlogs.append)
    bm = LiveBody(snm, actm, gp, hs_nav.NavMap(gp, hs_nav.Model(1)), hs_stage.build(gp, "t"), log=nlogs.append)
    mm_ = actm.me()
    ok("standing on a moving floor over a spike pit: not in_hazard", mm_ and mm_["y"] == 272.0 and not bm.in_hazard(),
       mm_)
    # air targets (user 2026-12-06): a hurt box above the ground swing -> jump attack, then a thrown B slot
    import hs_act

    class _A:
        player = 1

        def __init__(self, ty):
            self.ty = ty

        def me(self):
            return dict(x=100.0, y=256.0, face=1)

        def target(self, tag):
            return dict(tag=tag, boxes=[dict(role="hurt", box=(150.0, self.ty - 32, 182.0, self.ty))])

        def char_id(self):
            return 1
    lb = LiveBody.__new__(LiveBody)
    lb.sn, lb.log = None, lambda *_: None
    lb.a = _A(256.0)
    ok("a target on the floor is not an air target", not lb.air_target("E1"))
    lb.a = _A(180.0)
    ok("a hurt box 76 px up (above the 48 px swing) is an air target", lb.air_target("E1"))

    class _AF(_A):   # (RYU_OWN batch 22: a record up high and in front for a frame, the body's on the floor next)
        def __init__(self, seq):
            self.seq, self.n = seq, 0

        def target(self, tag):
            self.n += 1
            return dict(tag=tag, x=166.0, y=256.0, face=-1,
                        boxes=[dict(role="hurt", box=b) for b in self.seq[min(self.n, len(self.seq)) - 1]])
    high, body = (120.0, 150.0, 140.0, 180.0), (158.0, 224.0, 174.0, 256.0)
    lb.a = _AF([[high], [body], [high]])
    ok("air target: a high record in one read, the body on the floor in the next: not air", not lb.air_target("E1"))
    lb.a = _AF([[high, body]])
    ok("air target: a high record beside the body on the floor: not air", not lb.air_target("E1"))
    lb.a = _AF([[high]])
    ok("air target: only high records in every read: air (AIR_READS reads)", lb.air_target("E1") and lb.a.n == AIR_READS)
    ok("air strike note: the aimed box and records, relative and by facing",
       lb.aim_note("E1") == " (at box [26,-106,46,-76] from list; hurt records [26,-106,46,-76]; guards none; "
                            "touch none; player y-0)", lb.aim_note("E1"))
    lb.a = _AF([[high]])
    _tg = lb.a.target
    lb.a.target = lambda tag: dict(_tg(tag), boxes=_tg(tag)["boxes"] + [
        dict(role="guard", flags=0x40020011, box=(150.0, 200.0, 182.0, 256.0)),
        dict(role="attack", flags=0x40020001, box=(158.0, 224.0, 174.0, 256.0))])
    ok("air strike note: guards and touch boxes too (RYU_OWN batch 25: where a swing is blocked)",
       "guards [-16,-56,16,0]; touch [-16,-56,16,0],[-8,-32,8,0]" in lb.aim_note("E1"), lb.aim_note("E1"))
    calls = []
    saved = (hs_act.intercept, hs_act.attacks, hs_act.cast, hs_act.aimed_cast)
    try:
        modes = []
        hs_act.intercept = lambda *a, **k: (modes.append(a[4]) or calls.append("jump") or (False, "no plan found"))
        hs_act.attacks = lambda sn, pl: (None, [dict(slot=8, item=1674, usable=True, name="Skeleton")])
        hs_act.cast = lambda *a, **k: (calls.append(("cast", k.get("slot"), k.get("at"))) or
                                       (True, "Skeleton slot 8 cost 6: MP 60 -> 54, E1 hp 20 -> 12"))
        okk, why = lb.air_strike("E1", 6.0)
        ok("no jump plan: the B-slot soul/sub-weapon is thrown at it", okk and calls == ["jump", ("cast", 8, "E1")]
           and "threw Skeleton" in why, why)
        ok("an air target gets jump and dive plans only, no ground plan", modes == [("jump", "dive")], modes)
        calls[:] = []
        hs_act.intercept = lambda *a, **k: (calls.append("jump") or (True, "jump x: hp 20 -> 12"))
        okk, why = lb.air_strike("E1", 6.0)
        ok("a jump attack that hits: nothing thrown", okk and calls == ["jump"], why)
        # (RYU_OWN batch 25: a box above the sword; once this run's throw showed its arc, the aimed throw goes first)
        lb.a.arcs = {"1674/char1": [(0.2, 10.0, -60.0, 20.0, -50.0)]}
        hs_act.aimed_cast = lambda a, sn, tag, slot, **k: (calls.append(("aimed", slot, tag)) or
                                                          (True, "aimed from x=90: Skeleton slot 8, E1 hp 20 -> 12"))
        calls[:] = []
        okk, why = lb.air_strike("E1", 6.0)
        ok("a learned arc that reaches the box: the aimed throw first, no jump",
           okk and calls == [("aimed", 8, "E1")] and why.startswith("aimed throw"), str((calls, why)))
        hs_act.aimed_cast = lambda a, sn, tag, slot, **k: (calls.append("aimed") or
                                                          (False, "aimed from x=90: Skeleton slot 8, E1 not hit"))
        hs_act.intercept = lambda *a, **k: (calls.append("jump") or (False, "no hit in 4 s"))
        calls[:] = []
        okk, why = lb.air_strike("E1", 6.0)
        ok("an aimed throw that misses: the jump, then the aimed throw again (never the plain one)",
           not okk and calls == ["aimed", "jump", "aimed"] and "aimed throw first" in why, str((calls, why)))
        hs_act.aimed_cast = lambda a, sn, tag, slot, **k: (calls.append("aimed") or (None, "no spot"))
        calls[:] = []
        okk, why = lb.air_strike("E1", 6.0)
        ok("an arc that reaches no spot: the jump, then the plain throw (which learns the arc again)",
           okk and calls == ["aimed", "jump", "aimed", ("cast", 8, "E1")], str((calls, why)))
        lb.a.arcs = {}
        # hunt_air (T-sense-hunt-flyer-high): a bat 236 px up and 286 px to the side (AB4) -> walk under it, the jump
        # plan with its own travel; no plan -> the reach hop, then the B slot
        clock = [0.0]
        lb.a = _A(500.0)
        lb.a.me = lambda: dict(x=264.0, y=736.0, face=1)
        lb.a.target = lambda tag: dict(tag=tag, x=550.0, y=590.0, hp=40.0,   # (146 px up: the hop's swing reaches)
                                       boxes=[dict(role="hurt", box=(540.0, 560.0, 560.0, 590.0))])
        lb.a.now = lambda: clock[0]
        calls[:] = []

        def _go(goal, what, target, timeout, hook):
            calls.append(("go", what, goal(dict(x=540.0, y=736.0, low=False)), goal(dict(x=300.0, y=736.0, low=False)),
                          goal(dict(x=550.0, y=400.0, low=False))))
            clock[0] += 2.0
            return True, "at x=540"

        def _icp(*a, **k):
            modes.append(a[4])
            calls.append(("intercept", a[4][0], k.get("max_travels"), k.get("timeout")))
            clock[0] += 8.0
            return False, "no hit in 8 s (no plan found: target out of reach)"
        lb._go = _go
        lb.reach_hop = lambda tag: (calls.append("hop") or (False, "reach hop: rose 108 px, no hit"))
        hs_act.intercept = _icp
        modes[:] = []
        okk, why = lb.hunt_air("E2", 28.0)
        ok("hunt_air plans jump and dive only, no ground plan", modes == [("jump", "dive")], modes)
        ok("hunt_air on a bat 146 px up: under it (floor at or below it, within 48 px), the jump plan with travel, "
           "then the reach hop and the B slot (its hit is the try's hit)", okk and "then threw" in why and calls[0] == ("go", "under E2", True, False, False) and
           calls[1][:3] == ("intercept", "jump", 2) and calls[2] == "hop" and calls[3] == ("cast", 8, "E2") and
           "reach hop" in why, "%s; %s" % (calls, why))
        # BA7 23:44: Dracula's head box y 657-667 over feet at 736 (live, not an air target by the learned 84 px up
        # reach: line 656; the real swing reached 58 px up): still no ground plan in the air hunt
        saved_t, calls[:], modes[:] = lb.a.target, [], []
        lb.a.me = lambda: dict(x=548.0, y=736.0, face=1)
        lb.a.target = lambda tag: dict(tag=tag, x=550.0, y=667.0, hp=800.0,
                                       boxes=[dict(role="hurt", box=(546.0, 657.0, 554.0, 667.0))])
        okk, why = lb.hunt_air("E6", 28.0)
        ok("hunt_air at Dracula's head (69-79 px up): jump and dive plans only", modes == [("jump", "dive")],
           "%s; %s" % (modes, why))
        lb.a.target = saved_t
        calls[:] = []
        lb.a.me = lambda: dict(x=548.0, y=736.0, face=1)
        hs_act.intercept = lambda *a, **k: (calls.append("intercept") or (True, "E2 jump plan T=0.40 s; hp 40 -> 30"))
        okk, why = lb.hunt_air("E2", 28.0)
        ok("hunt_air already under it, a jump plan that hits: no walk, no hop, nothing thrown",
           okk and calls == ["intercept"] and "jump plan" in why, "%s; %s" % (calls, why))
        # a DLL_FCbat hanging still 236 px up (AB4 23:58, y 500): its wake zone (player y - its y < 96) is never met
        # from the floor or a hop, and the hop's swing tops out ~200 px up: straight to the throw
        calls[:] = []
        lb.a.target = lambda tag: dict(tag=tag, x=550.0, y=500.0, hp=40.0, vx=0.0,
                                       boxes=[dict(role="hurt", box=(540.0, 470.0, 560.0, 500.0))])
        okk, why = lb.hunt_air("E2", 28.0)
        ok("hunt_air on a still bat above every swing (236 px up): no jump plan, no hop, the B slot thrown at once",
           okk and calls == [("cast", 8, "E2")] and "out of every swing's reach" in why, "%s; %s" % (calls, why))
        calls[:] = []
        lb.a.target = lambda tag: dict(tag=tag, x=550.0, y=500.0, hp=40.0, vx=90.0,
                                       boxes=[dict(role="hurt", box=(540.0, 470.0, 560.0, 500.0))])
        hs_act.intercept = lambda *a, **k: (calls.append("intercept") or (True, "E2 jump plan T=0.40 s; hp 40 -> 30"))
        okk, why = lb.hunt_air("E2", 28.0)
        ok("the same height while it flies (vx 90): the jump plan is still tried (it may come down)",
           okk and calls == ["intercept"], "%s; %s" % (calls, why))
        # review 2026-12-07: the same still box, but a ledge (stand spot y 500, near it) gets the hop to it: no
        # shortcut, intercept's travel climbs there; floor spots only (y 736): the shortcut as before
        lb.a.target = lambda tag: dict(tag=tag, x=550.0, y=500.0, hp=40.0, vx=0.0,
                                       boxes=[dict(role="hurt", box=(540.0, 470.0, 560.0, 500.0))])

        class _NM:
            nodes = {}
        lb.nm = _NM()
        lb.nm.nodes = {k: dict(x=float(x), y=736.0, low=False) for k, x in enumerate(range(400, 700, 16))}
        ok("still box 236 px up, floor spots only: out of every swing's reach",
           bool(lb.above_every_swing("E2")), lb.above_every_swing("E2"))
        lb.nm.nodes["ledge"] = dict(x=600.0, y=500.0, low=False)
        calls[:] = []
        okk, why = lb.hunt_air("E2", 28.0)
        ok("still box 236 px up next to a ledge stand spot: no throw shortcut, intercept (its travel climbs) is tried",
           lb.above_every_swing("E2") is None and calls and calls[0] == "intercept", "%s; %s" % (calls, why))
        del lb.nm
    finally:
        hs_act.intercept, hs_act.attacks, hs_act.cast, hs_act.aimed_cast = saved
    ag = Agent.__new__(Agent)
    ag.bhp0 = {}

    def _b(tag, hp, hpmax=800.0, room=1, y=700.0):
        return dict(tag=tag, name=tag, boss=True, hp=hp, hpmax=hpmax, room=room, x=320.0, y=y)

    def _pick(*es):
        return ag.boss_of(dict(enemies=list(es)))["tag"]
    parked = (_b("E4", 1200.0, 1200.0, 0, 0.0), _b("E5", 1500.0, 1500.0, 0, 0.0))
    ok("boss pick, equal max HP and none hurt: the later tag (parked forms left out)",
       _pick(_b("E2", 800.0), _b("E6", 800.0), *parked) == "E6")
    ok("boss pick: the one that has lost HP wins the tie, whatever its tag",
       _pick(_b("E2", 792.0), _b("E6", 800.0), *parked) == "E2")
    ok("boss pick: a form at HP 0 is dropped for the next one",
       _pick(_b("E2", 800.0), _b("E6", 0.0), _b("E5", 1500.0, 1500.0)) == "E5")
    ok("boss pick: the larger max HP still comes first", _pick(_b("E2", 700.0), _b("E5", 1500.0, 1500.0)) == "E5")
    # a gate shut until a switch is used (T-sense-nav-gimmicks G2): explores what it can reach, then uses the switch
    w = demo_world(enemies=[], gates={(4, 5): 0}, switches=[dict(i=0, kind="switch", x=800.0, y=400.0, room=3)])
    rc, rep, ag, logs = play(w, until="room:5")
    ok("a shut gate: uses the reachable switch once, then reaches the room behind it",
       rc == 0 and ag.sw_tried == {0} and any("switch #0" in str(x) for x in rep["timeline"]),
       "%s; %s" % (rep["reason"], [x for x in rep["timeline"] if "switch" in str(x)][:2]))
    w = demo_world(enemies=[], gates={(4, 5): 0}, switches=[])
    rc, rep, ag, logs = play(w, until="room:5")
    ok("a shut gate and no switch: gives up (nothing left to try)", rc == 2 and "nothing left" in rep["reason"],
       rep["reason"])
    # not in a stage
    w = demo_world()
    w.kind = "menu"
    rc, rep, _, _ = play(w)
    ok("not in a stage -> FAIL", rc == 1 and "not in a stage" in rep["reason"])
    # the live body's interrupt path over hs_nav's simulated game (one room, a goto interrupted by the hook)
    import hs_nav
    g = hs_nav.ascii_grid(hs_nav.rows_of(hs_nav.course(40)))
    game, nav, nlogs = hs_nav.sim_nav(g, hs_nav.Model(1), 100.0, 256.0)
    sn = ObservingSense(game.mm)
    act = hs.Actor(sn, game, g, 1, sleep=game.sleep, now=game.now, log=nlogs.append)
    st = hs_stage.build(g, "t")
    body = LiveBody(sn, act, g, hs_nav.NavMap(g, hs_nav.Model(1)), st, log=nlogs.append)
    seen = []

    def hook(s):
        seen.append(s["me"]["x"] if s["me"] else None)
        return "engage E1" if len(seen) > 30 else None
    okk, why = body.travel_xy(500.0, 256.0, tol=8.0, timeout=20.0, hook=hook)
    ok("live body: the per-tick hook sees frames and interrupts nav", not okk and why == "engage E1" and
       len(seen) > 30, why)
    okk, why = body.travel_xy(500.0, 256.0, tol=8.0, timeout=30.0)
    ok("live body: travel_xy over hs_nav arrives", okk, why)
    # boss-fight fixes after PL3 [game 2026-12-06]: stall breaker, path danger, HP-aware strikes
    sw = StallWatch()
    seq = [sw.add("stop", 2174), sw.add("stop", 2175), sw.add("stop", 2174)]
    sw2 = StallWatch()
    seq2 = [sw2.add("stop", 2174), sw2.add("jump", 2174), sw2.add("stop", 2174), sw2.add("stop", 2200),
            sw2.add("stop", 2201)]
    ok("StallWatch: 3 stand-still dodges on one spot stall; a moving dodge or a step away resets",
       seq[:2] == [None, None] and seq[2] and seq[2].startswith("stalled") and seq2 == [None] * 5, seq)
    nv = body._nav()
    me0 = act.me()
    try:
        for _ in range(3):
            nv.dodge("stop", me0, [dict(box=(me0["x"] + 20, me0["y"] - 40, me0["x"] + 40, me0["y"]))], 0.5, -1)
        why = "no event"
    except hs_nav.Nav.Event as e:
        why = str(e)
    ok("live body: the 3rd stop dodge on one spot raises 'stalled' out of nav", why.startswith("stalled"), why)
    ln = BossLearner(dict(bins={}, ticks=0, hits=[]))
    boss = dict(x=2100.0, y=688.0, face=-1, hw=16.0)
    spots = [(float(x), 688.0) for x in range(1900, 2300, 8)]
    wall = [dict(box=(2140.0, 640.0, 2160.0, 688.0))]   # (a live box between the player at 2190 and the boss)
    sp, dd, md = ln.pick(boss, spots, 40.0, (), wall, 16.0)
    sp2, dd2, md2 = ln.pick(boss, spots, 40.0, (), wall, 16.0, me=dict(x=2190.0, y=688.0))
    ok("pick: a spot past a live box is not a strike spot once the path counts",
       md == "strike" and sp[0] < 2140 and md2 == "retreat" and sp2[0] > 2160, repr((sp, md, sp2, md2)))
    sp3, _, md3 = ln.pick(boss, spots, 40.0, (), [], 16.0, me=dict(x=2190.0, y=688.0), stalls=[2168.0])
    lnc = BossLearner(dict(bins={"0,-1": 2, "0,-2": 2, "0,-3": 2}, ticks=10, hits=[]))
    bc = dict(x=2190.0, y=688.0, face=1, hw=16.0)
    ok("path_danger: careful still sees a live box past a learned zone; the player's own spot is not 'on the way'",
       lnc.path_danger(bc, 2190.0, (2120.0, 688.0), wall, careful=True) >= 5.0 and
       ln.path_danger(boss, 2150.0, (2190.0, 688.0), wall) < 5.0,
       repr((lnc.path_danger(bc, 2190.0, (2120.0, 688.0), wall, careful=True),
             ln.path_danger(boss, 2150.0, (2190.0, 688.0), wall))))
    ok("path_danger: a stall blocks only the way past it, not the way back",
       ln.path_danger(boss, 2190.0, (2140.0, 688.0), (), [2182.0]) >= 5.0 and
       ln.path_danger(boss, 2190.0, (2300.0, 688.0), (), [2182.0]) == 0.0)
    ok("pick: a stall on the way keeps the next pick on this side", md3 == "retreat" and sp3[0] > 2168,
       repr((sp3, md3)))
    ln.rec["hits"][:] = [[0, 0, 60.0], [4, 0, 50.0]]
    ok("pick: a retreat still names the best strike spot (a forced strike goes there, not from nowhere)",
       md2 == "retreat" and ln.pick(boss, spots, 40.0, (), wall, 16.0, me=dict(x=2190.0, y=688.0))[2] == "retreat"
       and ln.best_strike is not None and abs(abs(ln.best_strike[0] - 2100.0) - 16.0) <= 40.0, repr(ln.best_strike))
    ok("one_hit: the mean learned boss hit", abs(ln.one_hit() - 55.0) < 1e-6, ln.one_hit())
    w = demo_world(enemies=[], hp=100.0, boss=dict(name="brute", room=5, x=1440, y=400, face=-1, hp=500, dmg=60,
                                                   pattern=[(3.0, 1.0, 1.6, 0, 60)]))
    w.room, w.x, w.y, w.hp = 5, 1300.0, 400.0, 50.0
    ag = Agent(SimBody(w), sim_stage(w, {5}), hs_stage.Memory(None), "clear", log=lambda *_: None)
    ag.learner("brute").rec["hits"][:] = [[30, 0, 60.0]]
    ag.learner("brute").rec["bins"].update({"%d,%d" % (i, j): 3 for i in range(0, 4) for j in range(-4, 0)})
    ag.learner("brute").rec["ticks"] = 10
    s0 = ag.b.read()
    okb, whyh = ag.boss_round(next(e for e in s0["enemies"] if e["boss"]), s0)   # (tries a heal first: none)
    s0 = ag.b.read()
    okb, whyb = ag.boss_round(next(e for e in s0["enemies"] if e["boss"]), s0)
    ok("one learned hit >= HP and no potion: heal tried, then no strike into a seen attack zone",
       "none left" in whyh and ag.heal_off and "strike" not in whyb and w.hp == 50.0, whyh + " | " + whyb)

    # the miss step: swings that show the attack box short of the boss (0 damage) bring the next ones closer
    class MissBody(SimBody):
        def strike(self, tag, timeout=6.0, hook=None, closer=0.0):
            self.closers = getattr(self, "closers", []) + [closer]
            if len(self.closers) in self.hit_on:
                return True, "E1(dormant) move=x dx=30 hp 500 -> 490, hurt box from list, attack box overlapped"
            if len(self.closers) in self.other_on:   # (an overlap it shrugged off: neither counts nor resets)
                return False, "E1(dormant) move=x dx=30 hp 500 -> 500, hurt box from list, attack box overlapped"
            return False, ("E1(dormant) move=x dx=40 hp 500 -> 500, hurt box from list, attack box seen, no overlap, "
                           "player states [1]")
    w = demo_world(enemies=[], hp=100.0, boss=dict(name="dormant", room=5, x=1440, y=400, face=-1, hp=500, dmg=0,
                                                   pattern=[(3.0, 1.0, 1.6, 0, 60)]))
    w.room, w.x, w.y = 5, 1380.0, 400.0
    mb = MissBody(w)
    mb.hit_on, mb.other_on = {10}, {7}
    mlogs = []
    ag = Agent(mb, sim_stage(w, {5}), hs_stage.Memory(None), "clear", log=mlogs.append)
    ag.learner("dormant").pick = lambda *a, **k: ((w.x, w.y), 0.0, "strike")
    whys = []
    for _ in range(11):
        s0 = ag.b.read()
        whys.append(ag.boss_round(next(e for e in s0["enemies"] if e["boss"]), s0)[1])
    ok("miss step: from the 4th no-overlap 0-damage swing on, +12 px closer per miss; an overlap without damage "
       "keeps it; damage resets it", mb.closers == [0, 0, 0, 0, 12, 24, 36, 36, 48, 60, 0], mb.closers)
    ok("miss step: one log line when it starts, and the strike line says how much closer",
       sum("stepping closer" in ln for ln in mlogs) == 1 and "stood 12 px closer after 4 misses" in whys[4],
       "%s | %s" % (mlogs, whys[4]))
    # the step back: no-overlap misses from on top of the boss stand farther, until damage or a miss from farther off
    class CloseBody(MissBody):
        def strike(self, tag, timeout=6.0, hook=None, closer=0.0):
            r = MissBody.strike(self, tag, timeout, hook, closer)
            self.w.x = 1430.0 if len(self.closers) in self.close_on else 1380.0   # (boss at 1440)
            return r
    w = demo_world(enemies=[], hp=100.0, boss=dict(name="dormant", room=5, x=1440, y=400, face=-1, hp=500, dmg=0,
                                                   pattern=[(3.0, 1.0, 1.6, 0, 60)]))
    w.room, w.x, w.y = 5, 1380.0, 400.0
    cb = CloseBody(w)
    cb.hit_on, cb.other_on, cb.close_on = {10}, set(), {1, 2, 3, 4}
    clogs = []
    ag = Agent(cb, sim_stage(w, {5}), hs_stage.Memory(None), "clear", log=clogs.append)
    ag.learner("dormant").pick = lambda *a, **k: ((w.x, w.y), 0.0, "strike")
    cwhys = []
    for _ in range(11):
        s0 = ag.b.read()
        cwhys.append(ag.boss_round(next(e for e in s0["enemies"] if e["boss"]), s0)[1])
    ok("step back: 2 close no-overlap misses -> 16 px farther; a far miss ends it and the miss step counts anew; "
       "damage resets", cb.closers == [0, 0, -16, -16, -16, 0, 0, 0, 12, 24, 0], cb.closers)
    ok("step back: one log line when it starts", sum("stepping back" in ln for ln in clogs) == 1, clogs)
    ok("miss step: miss_step_px", (miss_step_px(3), miss_step_px(4), miss_step_px(6)) == (0.0, 12.0, 36.0))
    ok("miss step: capped at MISS_STEP_MAX (BA7: 42 misses grew it to 468 px)", miss_step_px(42) == MISS_STEP_MAX)
    w = demo_world(enemies=[], stops=True, boss=dict(name="gergoth", room=5, x=1440, y=400, face=-1, hp=120,
                                                     dmg=25, pattern=[(3.0, 0.5, 2.7, 20, 100)]))
    rc, rep, ag, logs = play(w, minutes=6)
    ok("a boss box that stalls the walk: the agent waits it out and still wins", rc == 0 and
       any("stalled" in t[3] for t in ag.timeline), rep["reason"])

    # stalled walks with no hit taken: the next round strikes from where it is [MB8 2026-12-07: a 2-HP Puppet Master
    # copy, 294 rounds of "walk to x=1112 stalled at x=1075", 0 swings, 0 hits taken]
    class StallBody(SimBody):
        def travel_xy(self, x, y, tol=8.0, timeout=10.0, hook=None, avoid=None):
            self.walks = getattr(self, "walks", 0) + 1
            return False, "stalled at x=%.0f: 3 stop dodges in a row" % self.w.x

        def strike(self, tag, timeout=6.0, hook=None, closer=0.0):
            self.strikes = getattr(self, "strikes", 0) + 1
            return True, "E1(puppet) move=x dx=20 hp 2 -> 1, hurt box from list, attack box overlapped"

    def stall_rounds(n, hit_after=None, hp_after=None):
        w = demo_world(enemies=[], hp=100.0, boss=dict(name="puppet", room=5, x=1150, y=400, face=-1, hp=2, dmg=0,
                                                       pattern=[(3.0, 1.0, 1.6, 0, 60)]))
        w.room, w.x, w.y = 5, 1048.0, 400.0
        sb, lg = StallBody(w), []
        sb.nm = None   # (got_hit reads the nav map's note_hit: none here)
        ag = Agent(sb, sim_stage(w, {5}), hs_stage.Memory(None), "boss_dead", log=lg.append)
        ag.learner("puppet").pick = lambda *a, **k: ((1112.0, 400.0), 0.9, "strike")
        out = []
        for i in range(n):
            s0 = ag.b.read()
            out.append(ag.boss_round(next(e for e in s0["enemies"] if e["boss"]), s0)[1])
            if hit_after == i:
                ag.fights["puppet"]["hits"] += 1
            if hp_after == i:
                w.hp -= 10.0
        return sb, out, lg
    sb, whys, lg = stall_rounds(6)
    ok("stalled walks, no hit taken: every 3rd round strikes from where it stands (no walk first)",
       getattr(sb, "strikes", 0) == 2 and sb.walks == 4 and "strike from x=1048" in whys[2] and
       sum("no hit taken: strike from here" in x for x in lg) == 2, whys)
    sb, whys, _ = stall_rounds(3, hit_after=0)
    ok("a hit taken during the stalls: the dodges were right, no push yet", getattr(sb, "strikes", 0) == 0, whys)
    sb, whys, _ = stall_rounds(3, hp_after=0)
    ok("HP lost to a shot no enemy owns (no boss hit counted): no push yet either", getattr(sb, "strikes", 0) == 0, whys)

    def dying(w, at):   # (the game closes at `at`: every read after it is unreadable)
        live = w.snap
        w.snap = lambda: live() if w.t < at else dict(kind="unreadable", me=None, enemies=[], attacks=[],
                                                      elapsed=None, limit=None)
        return w

    for at in (2.0, 5.0, 9.0):
        w = dying(demo_world(), at)
        rc, rep, ag, logs = play(w, minutes=6, hooks=Hooks(["kill", "end"], [], log=lambda *_: None))
        late = [d for d in rep["snaps"] if d["event"].startswith("kill") and d["t"] >= at]
        ok("game gone at %.0f s: rc 2 soon after, no kill counted from the dead reads" % at,
           rc == 2 and GONE_REASON in rep["reason"] and w.t < at + 40 and not late and
           rep["snaps"][-1]["kind"] == "unreadable", "%d %s t=%.1f late=%r" % (rc, rep["reason"], w.t, late))
    # The game dies just before the time limit (inside the last action): the end read is taken fresh, so whenever the
    # game was dead by the play's end, the verdict and the end snapshot say so (hs_run.game_gone / alive_at_end).
    bad, seen = [], [0, 0]
    for i in range(41):
        at = 8.0 + i * 0.25
        w = dying(demo_world(), at)
        rc, rep, ag, logs = play(w, minutes=0.2, hooks=Hooks(["end"], [], log=lambda *_: None))
        dead, said = at <= w.t, GONE_REASON in rep["reason"] and rep["snaps"][-1]["kind"] == "unreadable"
        seen[dead] += 1
        if dead != said or (dead and rc != 2):
            bad.append((at, round(w.t, 2), rc, rep["reason"], rep["snaps"][-1]["kind"]))
    ok("game gone just before the time limit (death at 8..18 s, 12 s limit): dead by the end <=> verdict and end "
       "snapshot say gone", not bad and all(seen), "dead/alive runs %r; wrong: %r" % (seen[::-1], bad[:4]))
    # folded feature checks: --snap / --at hooks (KITS.md "Folded kits")
    calls = []
    hk = Hooks(["start", "room:4", "boss", "boss_dead", "kill", "end", "every:5"],
               ["room:4=read status", "boss=overlay hk_boss --scale 0.5", "end=save"],
               run_cmd=lambda argv: (calls.append(argv) or 0, ["PASS " + argv[0]]), log=lambda *_: None)
    rc, rep, ag, logs = play(demo_world(), hooks=hk)
    evs = [d["event"] for d in rep.get("snaps", [])]
    ok("hooks: start, room:4, boss, boss_dead, end snapshots, in order", rc == 0 and evs[0] == "start" and
       evs[-1] == "end" and "room:4" in evs and evs.index("boss") < evs.index("boss_dead") and
       evs.index("room:4") < evs.index("boss_dead"),
       evs)
    hk2 = Hooks(["every:5", "every:10"], ["every:10=read status"], run_cmd=lambda a: (0, ["ok"]), log=lambda *_: None)
    rep2 = play(demo_world(), hooks=hk2)[1]
    ok("hooks: every:10's command runs on every:10 only, not on every:5",
       rep2["hooks"] and all(h["event"] == "every:10" for h in rep2["hooks"]) and
       len(rep2["hooks"]) == sum(d["event"] == "every:10" for d in rep2["snaps"]), rep2["hooks"])
    ok("hooks: a kill event per kill; every:5 fires", rep["kills"] > 0 and
       sum(e.startswith("kill:") for e in evs) == rep["kills"] and "every:5" in evs, evs)
    ok("hooks: room:4, boss, end commands ran once each (end last)",
       sorted(c[0] for c in calls) == ["overlay", "read", "save"] and calls[-1][0] == "save" and
       sorted(h["event"] for h in rep["hooks"]) == ["boss", "end", "room:4"], calls)
    bs = next(d for d in rep["snaps"] if d["event"] == "boss")
    ok("hooks: the boss snapshot holds the boss's HP and the player's room",
       any(e["boss"] and e["hp"] for e in bs["enemies"]) and bs["room"] is not None, bs)
    ok("hooks: no hooks, no snaps/hooks keys in the report", "snaps" not in play(demo_world())[1])
    hk = Hooks(["kill:zombi"], ["kill=read status"] * 1, run_cmd=lambda a: 1 / 0, log=lambda *_: None)
    rc, rep, ag, logs = play(demo_world(), hooks=hk)
    ok("hooks: kill:NAME matches that enemy only; a crashing hook command is its own rc 1, the run goes on",
       rc == 0 and all(d["event"] == "kill:zombi" for d in rep["snaps"]) and
       all(h["rc"] == 1 and "ZeroDivisionError" in h["out"][0] for h in rep["hooks"]), rep.get("hooks"))
    ran = []
    hk = Hooks(ats=["room:3=read music", "room:3=overlay a", "room:3=act use", "room:3=read status", "boss=read text"],
               run_cmd=lambda a: (ran.append(a[:2]) or 0, ["ok"]), log=lambda *_: None)
    hk.fire("room", "3", {}, 1.0)
    hk.fire("boss", "", {}, 1.0)
    hk.ats.append(parse_at("boss_dead=read music"))
    hk.fire("boss_dead", "", {}, 1.0)
    first = list(ran)
    hk.drain(2.0)
    ok("hooks: a cheap read and a room's overlay run on the tick; one after a queued command, or a slow kind, waits",
       first == [["read", "music"], ["overlay", "a"]] and ran[2:] == [["act", "use"], ["read", "status"],
                                                                     ["read", "text"], ["read", "music"]], ran)
    ran = []
    hk = Hooks(ats=["every:3=read dlc --step x", "every:3=read status", "room:3=read dlc --step x"],
               run_cmd=lambda a: (ran.append(a[:2]) or 0, ["ok"]), log=lambda *_: None)
    for t in (3.0, 6.0, 9.0, 12.0, 15.0):   # (a long hunt: no decision boundary, five every:3 firings pile up)
        hk.fire("every", "3", {}, t)
    hk.fire("room", "3", {}, 15.0)
    queued_n = len(hk.queue)
    hk.drain(16.0)
    hk.fire("every", "3", {}, 18.0)
    hk.drain(18.0)
    ok("hooks: an every:S command still waiting runs once however many times it fired (no burst of held-back reads); "
       "another event's command, and the next firing after the drain, still queue",
       queued_n == 3 and len(ran) == 5 and ran[:3].count(["read", "dlc"]) == 2 and ran[3:] == [["read", "dlc"], ["read", "status"]],
       str((queued_n, ran)))
    # a boss chest the clear made appear: opened before the end wait (T-sense-clear-open-chest); a chest that will not
    # open is given up after CHEST_TRIES
    w = demo_world(boss=None, chest=(900.0, 400.0, 3),
                   enemies=[dict(name="zombi", room=2, x=500, hp=20, dmg=10, chase=True)])
    rc, rep, _, _ = play(w, sim_stage(w, None))
    ok("--until clear: the boss chest that appeared after the last kill is walked to and opened, the stage ends",
       rc == 0 and w.chest["opened"] and any(t[1].startswith("chest") and t[2] == "ok" for t in rep["timeline"]),
       str(rep["timeline"][-4:]))
    w = demo_world(boss=None, chest=(900.0, 400.0, 3), enemies=[dict(name="zombi", room=2, x=500, hp=20, dmg=10)])
    wb = SimBody(w)
    wb.open_chest = lambda c: (False, "prompt not shown")
    rc, rep, _, _ = play(w, sim_stage(w, None), body=wb)
    ok("--until clear: a chest that will not open: CHEST_TRIES tries, then given up (gave up, not a loop)",
       rc == 2 and sum(1 for t in rep["timeline"] if t[1].startswith("chest")) == CHEST_TRIES, str(rep["timeline"][-4:]))

    # the boss fell before the play began and enemies stay alive (T-sense-play-boss-chest-among-enemies, live
    # shots_online 2026-12-25: 6 min in the boss area beside his shown chest)
    def fallen(**kw):
        w = demo_world(boss=None, chest=(900.0, 400.0, 3), enemies=[dict(name="zombi", room=5, x=1500, hp=20, dmg=10)], **kw)
        w.chest["shown"] = True
        return w
    w = fallen()
    rc, rep, ag, _ = play(w, sim_stage(w, {5}))
    ok("--until clear: a boss chest shown from the start is opened though an enemy lives and no boss was fought",
       rc == 0 and w.chest["opened"] and w.ens[0]["hp"] > 0 and rep["seconds"] < 60, "%s %s" % (
           rep["reason"], rep["timeline"][-4:]))
    w = fallen()
    ag = Agent(SimBody(w), sim_stage(w, {5}), hs_stage.Memory(None), "clear", log=lambda *a: None)
    st = lambda *es: dict(kind="stage", me=dict(x=700.0, y=400.0, room=3, hp=100.0, hpmax=100.0, mp=0.0, mpmax=0.0),
                          enemies=[dict(name="zombi", tag="E1", boss=0, hp=20.0, hpmax=20.0, x=100.0, y=400.0, room=1)] +
                          list(es), elapsed=1.0, limit=1e9)
    bs = dict(name="frank", tag="E9", boss=1, hp=50.0, hpmax=50.0, x=800.0, y=400.0, room=3)
    ag.boss_tags["E9"] = "frank"
    ok("a boss alive in the read is fought first, chest shown or not", ag.choose(st(bs))[0] == "boss")
    ag.chest_at = -1e9
    ok("a boss at HP 0 that was never fought: his shown chest is the goal", ag.choose(st(dict(bs, hp=0.0)))[0] == "chest")
    ag.chest_at = -1e9
    ok("a boss seen earlier and beaten by another player: his shown chest is the goal", ag.choose(st())[0] == "chest")
    ag.chest_at = -1e9
    ok("... also when a spawned enemy got the fallen boss's tag",
       ag.choose(st(dict(name="zombi", tag="E9", boss=0, hp=20.0, hpmax=20.0, x=110.0, y=400.0, room=1)))[0] == "chest")
    w.chest["shown"], ag.chest_at = False, -1e9
    ok("no chest shown: the boss area stays the goal", ag.choose(st())[0] == "travel")
    w = fallen()
    ag = Agent(SimBody(w), sim_stage(w, {5}), hs_stage.Memory(None), "clear", log=lambda *a: None)
    menu = dict(kind="menu", result=0)
    ok("a menu screen with no clear sign is not the result book opening", not ag.after_clear(menu))
    ag.choose(st())
    ok("... after a shown boss chest it is, also when another player opened it; not after a time-up",
       ag.after_clear(menu) and not ag.after_clear(dict(menu, result=-1)))

    # AB4 live 2026-12-07: after the clear the result book opens through a "menu" read (clock frozen, no player)
    def menu_first(w, gap, result=None, over_too=False):
        """The world's result screen (or, over_too, its stage over) reads 'menu' for `gap` s first; result: the
        stage manager's +0x4C in every non-stage read (-1 time-up)."""
        step, snap = w.step, w.snap

        def st(dt):
            was = w.kind
            step(dt)
            if was == "stage" and (w.kind == "result" or (over_too and w.kind == "title")):
                w.after, w.kind, w.menu_until = w.kind, "menu", w.t + gap
            if w.kind == "menu" and w.t >= getattr(w, "menu_until", 1e18):
                w.kind = w.after

        def sn():
            d = snap()
            if d["kind"] != "stage" and result is not None:
                d["result"] = result
            return d
        w.step, w.snap = st, sn
        return w
    chw = lambda: demo_world(boss=None, chest=(900.0, 400.0, 3),
                             enemies=[dict(name="zombi", room=2, x=500, hp=20, dmg=10, chase=True)])
    w = menu_first(chw(), 6.0)
    rc, rep, ag, _ = play(w, sim_stage(w, None))
    ok("--until clear: the chest opened, then 6 s of 'menu' before the result screen: PASS (the result book opening)",
       rc == 0 and ag.chest_ok and "result screen came" in rep["reason"], rep["reason"])
    w = menu_first(chw(), 1e9)
    rc, rep, _, _ = play(w, sim_stage(w, None))
    ok("--until clear: the chest opened, then 'menu' and no result screen: FAIL after RESULT_WAIT_S",
       rc == 1 and "no result screen within" in rep["reason"], rep["reason"])
    # online (B-sense-online-result-not-seen): the results pages come with the presence still 4, then the lobby
    import hs_scene
    w = chw()
    step0, snap0 = w.step, w.snap

    def online_step(dt):
        step0(dt)
        if w.kind == "result" and not hasattr(w, "over_at"):
            w.over_at = w.t

    def online_snap():
        d = snap0()
        if hasattr(w, "over_at"):
            at = w.t - w.over_at
            pres, book, page, res = (4, "closed", None, 1) if at < 1 else (4, "opening", None, 1) if at < 2 else \
                (4, "open", 37, 1) if at < 8 else (4, "open", 38, 1) if at < 14 else (7, "open", 13, -2)
            d.update(result=res, kind=hs_scene._kind(dict(presence=pres, book=book, page=page, mgr_state=0, result=res,
                                                          players=0), False)["kind"])
        return d
    w.step, w.snap = online_step, online_snap
    rc, rep, _, _ = play(w, sim_stage(w, None))
    ok("--until clear online: the results page with the presence still 4 ends the play: PASS", rc == 0, rep["reason"])
    w = menu_first(demo_world(), 4.0)
    rc, rep, _, _ = play(w)
    ok("--until clear: a boss beaten, then 'menu' before the result screen: PASS", rc == 0, rep["reason"])
    w = menu_first(chw(), 4.0, result=-1)
    rc, rep, _, _ = play(w, sim_stage(w, None))
    ok("--until clear: after the chest a 'menu' read with time-up (result -1): stage over, FAIL at once",
       rc == 1 and rep["reason"].startswith("stage over (menu screen)") and "no result" not in rep["reason"], rep["reason"])
    w = menu_first(demo_world(death="over", hp=10.0, limit=600.0), 2.0, over_too=True)
    rc, rep, _, _ = play(w, deaths=9)
    ok("--until clear: a death that ends the stage into a 'menu' screen (no clear sign): FAIL",
       rc == 1 and "stage over" in rep["reason"] and "no result" not in rep["reason"], rep["reason"])
    w = menu_first(demo_world(limit=5.0), 2.0, over_too=True)
    rc, rep, _, _ = play(w)
    ok("--until clear: time up into a 'menu' screen before any clear sign: FAIL",
       rc == 1 and "stage over" in rep["reason"], rep["reason"])
    # --via X,Y: waypoints first (forces a route past a spot), then the --until goal; a bad spec is refused
    rc, rep, _, _ = play(demo_world(), until="room:2")
    ok("--until room:2 alone never enters room 3", rc == 0 and 3 not in rep["rooms_visited"], rep["rooms_visited"])
    rc, rep, _, _ = play(demo_world(), until="room:2", via=parse_via("850,400"))
    ok("--via 850,400 (room 3) then --until room:2: the waypoint is passed first, then the goal is met",
       rc == 0 and 3 in rep["rooms_visited"] and any(t[1] == "via" and "passed" in t[3] for t in rep["timeline"]) and
       rep["reason"].startswith("--until room:2"), str((rep["rooms_visited"], rep["timeline"][:4])))
    ok("--via parses X,Y;X,Y and refuses a bad spec", parse_via("1,2;3.5,4") == [(1.0, 2.0), (3.5, 4.0)] and
       parse_via(None) == [] and _refused(parse_via, "1;2"))
    # --meter HZ: the recorder samples in a thread; its printed line comes back as {t, p} (hs_run.meter_series)
    import hs_run
    fake = iter([0.1, 0.1, 0.9, 0.8, 0.1, 0.1] * 50)
    mr = MeterRec(200, sample=lambda: next(fake)).start()
    for _ in range(100):   # (up to 2 s: a loaded PC may start the thread late)
        if len(mr.p) >= 6:
            break
        time.sleep(0.02)
    md = mr.stop()
    ms = hs_run.meter_series(["play: x", MeterRec.line(md), "PASS play --until clear: ok"])
    ok("play --meter: samples in a thread, the line parses back to {t, p} for bursts()",
       len(md["p"]) >= 6 and ms and ms["t"] == md["t"] and ms["p"] == md["p"] and
       isinstance(hs_run.bursts(ms), list) and hs_run.meter_series(["no meter here"]) is None, len(md["p"]))
    for bad in ("room:x", "boss:1", "every:0", "nope"):
        try:
            parse_event(bad)
            ok("bad hook event %r refused" % bad, False)
        except SystemExit:
            pass
    for bad in ("boss", "boss=", "boss=play --until clear", "end=run x.json"):
        try:
            parse_at(bad)
            ok("bad hook command %r refused" % bad, False)
        except SystemExit:
            pass
    ok("hooks: bad events and nested play/run commands are refused", True)
    # weak points (T-sense-boss-weak-points): a many-part boss is struck one part at a time, from a spot whose ground
    # swing reaches that part (a platform), and the part dealing the most per swing is kept
    import types
    knee, face = (1100.0, 1150.0, 1140.0, 1190.0), (1080.0, 700.0, 1120.0, 740.0)
    wb = dict(tag="E1", name="wp", x=1000.0, y=1000.0, face=1, hp=500.0, hw=60.0,
              recs=[("hurt", 9, knee), ("hurt", 8, face), ("attack", 1, (900.0, 900.0, 950.0, 950.0))])
    wspots = [(float(x), 1400.0) for x in range(900, 1400, 16)] + [(float(x), 1200.0) for x in range(1150, 1260, 8)] + \
        [(float(x), 750.0) for x in range(1124, 1160, 8)]
    wlog = []
    ns = types.SimpleNamespace(b=types.SimpleNamespace(reach=lambda: 40.0), log=wlog.append)
    ns.part_stats = lambda ln_, f_: Agent.part_stats(ns, ln_, f_)
    wln = BossLearner(hs_stage.Memory(None).boss("wp"))
    wf = dict(rounds=1, swings=0)
    k1, b1 = Agent.choose_part(ns, wb, wf, wln, wspots, (48.0, 0.0), dict(x=1160.0))
    ok("weak points: two hurt parts -> one is aimed at (nothing learned: the nearer, knee)",
       k1 == part_key(1, 1000.0, 1000.0, knee) and b1 == knee, str((k1, b1, wlog)))
    st = wln.rec["parts"]
    st[k1] = [2, 2.0]
    kf = part_key(1, 1000.0, 1000.0, face)
    st[kf] = [2, 20.0]
    wf["rounds"] = 2
    k2, b2 = Agent.choose_part(ns, wb, wf, wln, wspots, (48.0, 0.0), dict(x=1160.0))
    ok("weak points: once a part deals 10/swing and another 1, the 10 one is kept", k2 == kf and b2 == face, str((k2, wlog)))
    sp, _d, md = wln.pick(wb, wspots, 40.0, part=face, band=(48.0, 0.0))
    ok("weak points: the strike spot for a high part is on its platform, not the floor",
       md == "strike" and sp[1] == 750.0 and part_spot(sp, face, 40.0, (48.0, 0.0)), str((sp, md)))
    ok("weak points: the floor reaches neither part", not any(part_spot(p, b, 40.0, (48.0, 0.0))
                                                             for p in wspots if p[1] == 1400.0 for b in (knee, face)))
    ent = dict(x=1000.0, y=1000.0, face=1, boxes=[dict(role="hurt", box=knee), dict(role="hurt", box=face),
                                                   dict(role="attack", box=face)])
    ok("weak points: part_aim follows the part's hurt record; a far key finds none (the whole box then)",
       part_aim(kf)(ent) == face and part_aim(k1)(ent) == knee and part_aim("20,20")(ent) is None and
       hs.aimed_box(ent, part_aim("20,20"))[1] != "part" and hs.aimed_box(ent, part_aim(kf)) == (face, "part"))
    one = dict(wb, recs=[("hurt", 9, knee)])
    ok("weak points: a one-part boss is struck as before (no part)",
       Agent.choose_part(ns, one, dict(rounds=1), wln, wspots, (48.0, 0.0)) == (None, None))
    # one hurt box above every floor swing, a ledge in front of it (Ryukotsuki form 3, user 2026-12-09: "Might need a
    # platform at his hitbox height"): strike spots are the ledge spots whose swing reaches it clear of his guards
    ry = dict(tag="E1", name="ryu", x=2000.0, y=736.7, face=-1, hp=10.0, hw=16.0,
              recs=[("hurt", 9, (1952.0, 616.7, 1984.0, 648.7)), ("guard", 0x11, (1968.0, 624.7, 2032.0, 736.7)),
                    ("guard", 0x11, (1960.0, 584.7, 2008.0, 624.7)), ("attack", 1, (1928.0, 584.7, 1960.0, 624.7))])
    floor = [(8.0 + 16 * c, 736.7) for c in range(100, 140)]
    ledge = [(8.0 + 16 * c, 704.0) for c in range(113, 121)]
    hl = []
    hbody = types.SimpleNamespace(reach=lambda: 60.0, swing_reach=lambda: (60.0, -30.0, 74.0, 15.0))
    hn = types.SimpleNamespace(b=hbody, log=hl.append)
    hf = {}
    hk, hb_, hfit = Agent.high_part(hn, ry, hf, floor + ledge, (74.0, 15.0))
    fits = [s for s in floor + ledge if hfit and hfit(s)]
    ok("high box: one hurt box over the floor swing, a ledge in front: aimed at it from the ledge spots near the "
       "guard-clear stand x (1894-1908)", hk is not None and hb_ == ry["recs"][0][2] and fits and
       all(s[1] == 704.0 and abs(s[0] - 1901.0) <= HIGH_SPOT_PX for s in fits) and hl, str((hk, fits, hl)))
    hsp, _d, hmd = BossLearner(hs_stage.Memory(None).boss("ryu")).pick(ry, floor + ledge, 60.0, part=hb_, fit=hfit)
    ok("high box: the pick strikes from the ledge", hmd == "strike" and hsp in fits, str((hsp, hmd)))
    behind = [(8.0 + 16 * c, 704.0) for c in range(128, 136)]   # (a ledge behind him: every swing crosses his body)
    ok("high box: a ledge only behind him, none in front, or no ledge: no high aim (the air rules as before)",
       Agent.high_part(hn, ry, {}, floor + behind, (74.0, 15.0)) == (None, None, None) and
       Agent.high_part(hn, ry, {}, floor, (74.0, 15.0)) == (None, None, None))
    av = Agent.body_avoid(None, ry)
    ok("high box: the walk to the ledge keeps out of his touch boxes (guards with 0x1, the hurt box, the skull), grown",
       len(av) == 4 and {tuple(round(v, 1) for v in b) for b in av} == {
           (1936.0, 612.7, 2000.0, 652.7), (1952.0, 620.7, 2048.0, 740.7), (1944.0, 580.7, 2024.0, 628.7),
           (1912.0, 580.7, 1976.0, 628.7)}, str(av))
    seen_lh = []
    tb = types.SimpleNamespace(nm=types.SimpleNamespace(learned_hurt=[(1.0, 2.0, 3.0, 4.0)], cache={1: 2}, nodes={}))
    tb._set_hurt = lambda bx: LiveBody._set_hurt(tb, bx)
    tb._go = lambda goal, what, target, timeout, hook: (seen_lh.append((list(tb.nm.learned_hurt), what)),
                                                        tb.nm.learned_hurt.append((9.0, 9.0, 9.0, 9.0)), (True, "ok"))[2]
    LiveBody.travel_xy(tb, 1900.0, 704.0, avoid=av)
    ok("high box: travel_xy plans around the avoid boxes for that walk only (an area learned meanwhile stays)",
       seen_lh and all(b in seen_lh[0][0] for b in av) and "around 4 box(es)" in seen_lh[0][1] and
       tb.nm.learned_hurt == [(1.0, 2.0, 3.0, 4.0), (9.0, 9.0, 9.0, 9.0)] and not tb.nm.cache, str((seen_lh, tb.nm)))
    # trap gimmicks (iron maidens): sync_traps plans around each harmful object's box, follows state, drops freed ones
    import struct as _st
    import hs_nav as _hn
    words = {0x2000: 0x821E6698, 0x2000 + 0xF0: 0, 0x2000 + 0xE8: 450.0, 0x2000 + 0xEC: 711.0}
    scans = []

    class _TMem:
        m = object()

        def u32(self, a):
            v = words.get(a, 0)
            return v if isinstance(v, int) else 0

        def f32(self, a):
            v = words.get(a)
            return float(v) if isinstance(v, float) else float("nan")

    import hs_menu as _hm
    real_scan = _hm.scan_vtables
    _hm.scan_vtables = lambda m, vts, *a: (scans.append(1), iter([(0x2000, 0x821E6698)] if words.get(0x2000) else []))[1]
    try:
        nm_t = types.SimpleNamespace(learned_hurt=[], cache={}, nodes={})
        nm_t.set_traps = lambda bx: _hn.NavMap.set_traps(nm_t, bx)
        clock = [0.0]
        tb2 = types.SimpleNamespace(nm=nm_t, sn=types.SimpleNamespace(mem=_TMem()), now=lambda: clock[0],
                                    log=lambda *a: None, TRAP_POLL_S=0.4, TRAP_SCAN_S=12.0)
        n1 = LiveBody.sync_traps(tb2)
        ok("trap sync: a kind-0 maiden at (450, 711) becomes one hurt area (default box x-8..x+8, y-32..y, grown)",
           n1 == 1 and nm_t.learned_hurt == [(432.0, 673.0, 468.0, 717.0)], str(nm_t.learned_hurt))
        clock[0] = 0.1
        LiveBody.sync_traps(tb2)
        ok("trap sync: re-reads are throttled (no second scan within the poll time)", len(scans) == 1, str(scans))
        words[0x2000 + 0xE8] = 600.0
        clock[0] = 1.0
        LiveBody.sync_traps(tb2)
        ok("trap sync: a maiden that moved gets its new area, the old one goes", len(scans) == 1 and
           nm_t.learned_hurt == [(582.0, 673.0, 618.0, 717.0)], str((scans, nm_t.learned_hurt)))
        words[0x2000 + 0xE4] = 3
        clock[0] = 1.5
        words.update({0x3000 + 0x97C: 1, 0x3000 + 0x8D4: 600.0, 0x3000 + 0x8D8: 705.0})   # (the player: caught, in the box)
        words.update({0x3000 + 4: 0x77, 0x2000 + 0x114: 0x77, 0x2000 + 0x118: 1})   # (handle 0x77; the maiden holds it, boss-fired)
        tb2.a, tb2.sn.m = types.SimpleNamespace(player=0), None
        real_pl = hs.cm.players
        hs.cm.players = lambda m: {0: (0x3000,)}
        try:
            LiveBody.sync_traps(tb2)   # (finds the player entity; no tick counted yet)
            clock[0] = 1.6
            LiveBody.sync_traps(tb2)   # (tick 1: caught, inside)
            words[0x3000 + 0x97C] = 0
            words[0x3000 + 0x8D4] = 300.0
            clock[0] = 1.7
            LiveBody.sync_traps(tb2)   # (tick 2: free, outside)
        finally:
            hs.cm.players = real_pl
        rp = LiveBody.trap_report(tb2)
        ok("trap sync: the report counts the boxes, the maiden states and the ticks caught / inside a trap box",
           rp and rp["max"] == 1 and rp["trapped"] == 1 and rp["in_box"] == 1 and rp["ticks"] == 2 and
           rp["states"].get("3") == 1 and [592.0, 679.0, 608.0, 711.0] in rp["boxes"], str(rp))
        ok("trap sync: the caught tick and the grab are the boss-fired maiden's (+0x114 = the player's handle, +0x118 = 1)",
           rp["grabs_boss"] == 1 and rp["grabs_own"] == 0 and rp["trapped_boss"] == 1 and rp["trapped_own"] == 0 and
           rp["trapped_other"] == 0, str(rp))
        words[0x2000 + 0x118] = 0   # (own contact: caught again, then the maiden's link goes: counted as other)
        words[0x3000 + 0x97C] = 1
        hs.cm.players = lambda m: {0: (0x3000,)}
        try:
            for t in (2.1, 2.2, 2.3):
                clock[0] = t
                LiveBody.sync_traps(tb2)
                if t == 2.2:
                    words[0x2000 + 0x114] = 0
        finally:
            hs.cm.players = real_pl
        rp = LiveBody.trap_report(tb2)
        ok("trap sync: an own-contact grab counts apart; a hold with no maiden linked counts as other",
           rp["grabs_own"] == 1 and rp["trapped_own"] == 2 and rp["trapped_other"] == 1 and rp["grabs_boss"] == 1,
           str(rp))
        words[0x2000 + 0x114], words[0x3000 + 0x97C] = 0x77, 0
        words[0x2000] = 0   # (freed: the vtable word is gone)
        clock[0] = 3.0
        n3 = LiveBody.sync_traps(tb2)
        ok("trap sync: a freed object's area is dropped", n3 == 0 and nm_t.learned_hurt == [], str(nm_t.learned_hurt))
    finally:
        _hm.scan_vtables = real_scan
    low = dict(ry, recs=[("hurt", 9, (1984.0, 680.0, 2016.0, 736.7))])
    ok("high box: a hurt box the floor swing reaches is struck as before",
       Agent.high_part(hn, low, {}, floor + ledge, (74.0, 15.0)) == (None, None, None))
    # with the swing's own sub-boxes (char1's arc, GTC 4 batch 28): the row-44 ledge (feet 704) reaches his box with
    # none of them clear of the guards; a row-43 ledge (feet 688) does, 90-102 px in front of him
    arc = [(25, 9, 74, 58), (35, 11, 70, 46), (56, 32, 53, 5), (60, 44, 15, -1), (-12, -28, 41, 25), (9, -15, 65, 41)]
    sbody = types.SimpleNamespace(reach=lambda: 60.0, swing_reach=lambda: (60.0, -30.4, 74.3, -14.6),
                                  swing_shape=lambda: arc)
    rs = dict(ry, y=736.0, recs=[("hurt", 9, (1952.0, 614.0, 1988.0, 650.0)), ("guard", 0x11, (1970.0, 626.0, 2030.0, 736.0)),
                                 ("guard", 0x11, (1960.0, 586.0, 2010.0, 626.0)),
                                 ("attack", 1, (1930.0, 586.0, 1960.0, 626.0))])
    sl = []
    ledge43 = [(8.0 + 16 * c, 688.0) for c in range(113, 121)]
    _k, _b, sfit = Agent.high_part(types.SimpleNamespace(b=sbody, log=sl.append), rs, {}, floor + ledge43,
                                   (74.3, -14.6))
    sfits = [s for s in floor + ledge43 if sfit and sfit(s)]
    ok("high box: with the swing's sub-boxes, a row-43 ledge spot 90-102 px in front of him is the strike spot; the "
       "row-44 ledge has none", sfits and all(s[1] == 688.0 and 1882.0 <= s[0] <= 1926.0 for s in sfits) and
       any("swing sub-boxes" in x for x in sl) and
       Agent.high_part(types.SimpleNamespace(b=sbody, log=sl.append), rs, {}, floor + ledge, (74.3, -14.6)) ==
       (None, None, None), str((sfits, sl)))
    wr = fmt_report(dict(result="FAIL", reason="x", until="clear", stage="s", seconds=1.0, game_clock=[1.0, 2.0],
                         deaths=0, kills=0, avoided=0, heals=0, unsticks=0, rooms_visited=[], boss_area=[], blocked=[],
                         death_kind="", fights={"wp": dict(won=False, rounds=3, swings=4, hits=0, taken=0.0,
                                                          part_log={k1: [2, 2.0], kf: [2, 20.0]})}))
    ok("weak points: the report lists what each part took, most first",
       "    parts struck (swings/HP): %s 2/20, %s 2/2" % (kf, k1) in wr, str(wr[-3:]))
    # a floater no stand spot reaches (Legion ~150 px up, no platform: live LEG 2026-12-07): air hunts at once
    w = demo_world(enemies=[], boss=dict(name="floater", room=5, x=1440, y=400, face=-1, hp=40, dmg=10, alt=120.0,
                                         pattern=[(4.0, 0.0, 0.3, -30, 30)]))
    rc, rep, ag, _ = play(w, minutes=3)
    fb = rep["fights"]["floater"]
    ok("weak points: a boss above every ground swing with no stand spot in reach gets air hunts at once and dies",
       rc == 0 and fb["won"] and fb.get("air_rounds", 0) >= 1 and fb.get("air_hits", 0) >= 1 and
       any("air hunt at x=" in str(t[3]) for t in rep["timeline"][:6] if "boss" in str(t[1])),
       "%s; air %s/%s; %s" % (rep["reason"], fb.get("air_hits"), fb.get("air_rounds"),
                              [str(t[3])[:60] for t in rep["timeline"][:5]]))
    # --no-fight (GTC 3's walk-through levels, user 2026-12-08: "Tell game-sense not to fight but to just keep
    # moving"): no strike at all, no kill / hunt / boss goal, the route to the --until goal only
    class CountBody(SimBody):
        def strike(self, tag, timeout=6.0, hook=None, closer=0.0):
            self.strikes = getattr(self, "strikes", 0) + 1
            return SimBody.strike(self, tag, timeout, hook, closer)
    fights = ("kill", "hunt", "boss", "backoff")
    w = demo_world()
    rc, rep, ag, logs = play(w, until="room:4", body=CountBody(w))
    killed_before = rep["kills"]
    w = demo_world()
    rc, rep, ag, logs = play(w, until="room:4", body=CountBody(w), no_fight=True)
    ok("--no-fight walks to room 4 past the walkers with no strike and no fight goal (the same route fights "
       "without it: %d kills)" % killed_before,
       rc == 0 and rep["kills"] == 0 and getattr(ag.b, "strikes", 0) == 0 and killed_before > 0 and rep["no_fight"]
       and 4 in rep["rooms_visited"] and not any(str(t[1]).split(" ")[0] in fights for t in rep["timeline"]),
       "%s; kills %d, strikes %d; %s" % (rep["reason"], rep["kills"], getattr(ag.b, "strikes", 0),
                                        [str(t[1]) for t in rep["timeline"][:8]]))
    ok("--no-fight's report says so", any("--no-fight: walked the route only" in ln for ln in fmt_report(rep)))
    w = demo_world()
    rc, rep, ag, logs = play(w, until="boss", body=CountBody(w), no_fight=True)
    ok("--no-fight --until boss reaches the boss area and starts no boss fight",
       rc == 0 and not rep["fights"] and getattr(ag.b, "strikes", 0) == 0 and 5 in rep["rooms_visited"],
       "%s; fights %s, strikes %d" % (rep["reason"], list(rep["fights"]), getattr(ag.b, "strikes", 0)))
    ok("--no-fight refuses --until clear and boss_dead, takes room:N / explored / boss / time",
       _refused(check_no_fight, "clear", True) and _refused(check_no_fight, "boss_dead", True) and
       all(check_no_fight(u, True) == u for u in ("room:3", "explored", "boss", "time")) and
       check_no_fight("clear", False) == "clear")
    print("hs_play selftest: all ok")
