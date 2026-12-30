"""hodsense part 13: navigation. Plans a route over the collision grid for the character in play and drives the pad
along it, dodging and blocking on the way. Pad and reads only (never writes guest memory, never takes window focus).

  hodsense.py nav goto --xy X Y | --room N | --enemy SEL [--range PX]   plan, then go: PASS arrived, or FAIL with the
                          reason (no route, stuck, landed elsewhere too often, hit with --no-hits, died, timeout)
  hodsense.py nav plan --from X Y (--xy X Y | --room N) [--level JSON]   the route only (offline with --level)
  hodsense.py nav map [--level JSON]      stand spots, slide-only spots, rooms and the links between them, warp mirrors
  hodsense.py nav dodge --seconds S       stand and dodge what comes (crouch, guard, jump, backdash, slide): PASS no hit
  hodsense.py nav block SEL [--seconds S] face SEL and guard: PASS when a guard box or guard state showed, no HP lost
  hodsense.py nav calibrate               measure walk, jump, double jump, slide, backdash (and guard) live; saved per
                                          character in data/nav.json and used from then on (like reach.json)
  hodsense.py nav model                   the movement model in use, each value with its tag
  hodsense.py nav calibrate --water       on a pool floor: water walk, stroke rise, water gravity, sink speed (merged
                                          into the same data/nav.json entry)
  hodsense.py nav warps                   the mirrors (level file tags HIDE/AUTO/DOOR/SWON; live objects' state)
  hodsense.py nav warp M<n>               go to mirror n's usable end and warp (RT; AUTO: step into its zone): PASS at
                                          the other end
  hodsense.py nav walls                   breakable walls (hits left, broken: live) and hidden walls (pictures)
  hodsense.py nav break [W<n>|nearest]    go before the wall and swing until it breaks: PASS on its broken byte (or,
                                          with no live object, when the body walks into its box)
  hodsense.py nav backdash --times N      LB N times: PASS when each moved over 8 px back and stayed on the floor
  hodsense.py nav hop SEL                 walk up to the enemy and jump (or air jump) over it: PASS beyond it, no hit
  hodsense.py nav divekick [SEL] [--straight] [--chain N]   jump, air jump, Down+A: PASS on state 22 (with SEL: its
                                          HP drops or a bounce; --chain: dive again after each bounce)
  hodsense.py --selftest nav              synthetic grids (gap, ledge, low ceiling, one-way, rooms, mirror, projectile
                                          lane, pool, tagged mirrors, breakable wall, enemy to hop, dive kick) planned
                                          and driven in a simulated game, plus real level JSONs
Options: --level JSON (grid, mirrors and walls from a level file), --warps JSON (mirrors only), --walls JSON (walls
only), --warps-on (SWON mirrors count as on), --no-break (never break a wall on a route), --char N (model override),
--no-react (no dodging), --no-hits (a hit is a FAIL), --timeout S. Without a level file the mirrors and walls come
from the game's objects (vtables 0x821E7908, 0x821E58A0, 0x821E61C8 in the entity table [guess: not game-checked]).

How it works:
- Map: a stand spot is a floor cell (bit 0x01, slopes by their height formula, half cells at +8) with room above it
  for the body (stand height) or, with a slide, for the crouch box (a slide-only spot). Walls stop the body from the
  side (hodsense.is_wall), 0x02 stops the head (0x23/0x33 too), one-way floors (0x01 without 0x02) are passed from
  below and dropped through with Down+A, hurting cells (0x04 non-slope, non-water, not 0x07) are never entered.
- Moves: every edge is found by simulating the body with the movement model: walk (or slide) to the next column,
  walk off a ledge (falls), a jump with a direction held until a release distance (0-6 cells or all the way) with 0 or
  1 air jump at the apex, a drop through a one-way floor, a warp mirror (RT; AUTO: its zone, where the warp is the
  only way on; SWON skipped unless on), a swim from a water floor (strokes at each top, the air jump once out), a
  dive kick at the top of the air jump, and any of these through a closed breakable wall as a "break" move (swing at
  it, then the move). A walk with an enemy standing in the way hops over it. A* over the stand spots; the in-air
  states (jumps used, height) live inside each simulated arc, so a route is a list of whole moves from ground to
  ground, each with the pad plan that makes it.
- Driving: each move is played on the pad, then the feet cell is checked against the planned landing; a miss replans
  from where the player is (at most --replans times). Walks in one direction are merged into one hold.
- Reacting: each tick the damaging boxes of enemies and projectiles (attack role, or contact-damage hurt boxes) are
  tracked from frame to frame for their speed; when the next 0.6 s puts one into the player's hurt box, the first safe
  option of: keep going, stop, crouch, guard, jump, hop (toward it, air jump over), backdash, slide, dive (jump, air
  jump, dive kick away) is taken (options that would land in a pit or a hurting cell are dropped), then the route is
  planned again.

Facts (tags: [code] read in the recompiled code, [game]/[live] measured in game, [docs], [guess]; sources in
docs/research/charhost/*_TEMPLATE_RE.md, CHARLOTTE_DIVE_KICK.md, PLAYER_DEFAULT_HURTBOX.md, BEHAVIOUR_API_SPEC.md,
EQUIPMENT_ABILITIES.md, GIMMICK_PARAMS.md, game-test-results.md, memory game-collision-bits / game-slope-formula):
see MODEL and OVERRIDES below; `nav model` prints them with their tags.
"""
import heapq
import json
import math
import os
import time

import hodsense as hs
import hs_stage

NAV_FILE = os.path.join(hs.NOTES, "nav.json")
CELL = 16
TICK = 1 / 60.0
TRACE_AIR = None   # (path: air_move appends one JSON line per move: real x/y/state per tick next to the planner's own arc)
CLIMB_MARGIN = 3.0   # (px: a jump that lands on a ledge higher than its take-off must clear it by this much at the apex; GC3 2026-12-07 planned a 0.2 px climb, and any real wobble misses it)
TRACE_MAX = 4000   # (moves traced per run)
LANDING_STATES = (17, 18, 19, 20, 22)   # [code] dive kick 22, landings 17-20 (CHARLOTTE_DIVE_KICK.md)
HOP_MARGIN = 6.0   # (px kept between a hop and the enemy's box on the sides and above: reads lag a frame or two)
# The dive kick's attack box (box 1) from the feet, facing right: x0, y0, x1, y1 [data: Soma's p_soma.opd, action 46
# diagonal (-3,-12,22,22) and 45 straight (-7,-16,16,30) as x, y, w, h; CHARLOTTE_DIVE_KICK.md section 1.5]. It reaches
# 19 px ahead and 10 px below the feet; a hit needs it on the target's hurt box (0x8) [code: sub_8244B258].
KICK_BOX = {1: (-3.0, -12.0, 19.0, 10.0), 0: (-7.0, -16.0, 9.0, 14.0)}
DIVE_LAG = 0.06   # (s from the dive's choice to the kick: Down held a tick and a half, then Jump, then a read)

# ------------------------------------------------------------------------------------------------- movement model
CHARS = {1: "Soma", 2: "Alucard", 3: "Jonathan", 4: "Julius", 5: "Richter", 6: "Shanoa", 7: "Charlotte", 8: "Yoko",
         9: "Maria", 10: "Simon", 11: "Fuma", 16: "Axe Armor"}   # [code] each module's id function (li r3,N)

MODEL = {
    "walk": (90.0, "[code] walk base body+316 (all 12 stock modules); [game] ~90 px/s dry"),
    "water_walk": (45.0, "[game] whole-cell water 0x08 halves the walk"),
    "gravity": (580.0, "[code] ctrl+708 stock gravity"),
    "fall_max": (480.0, "[code] fall speed cap (BEHAVIOUR_API_SPEC)"),
    "rise": (64.5, "[live 12-06] Soma, A held 0.3 s (74.9 px with A held to the apex [game])"),
    "rise_full": (74.9, "[game] Soma, A held to the apex (hs_nav FULL jumps; the 0.3 s hold gives 64.5)"),
    "rise2": (43.8, "[game] air jump rise above where it starts (state 12); calibrate holds A AIR_HOLD s, as play does"),
    "rise2_full": (43.8, "[guess] air jump rise with A held to its top (hs_nav FULL moves); nav calibrate measures it"),
    "air_jumps": (1, "[code] one innate air jump for every stock character (TryDoubleJump has no ability check)"),
    "height": (40.0, "[code] default hurt box -40..-1 (PLAYER_DEFAULT_HURTBOX)"),
    "half_w": (4.0, "[code] default hurt box -4..4; [game] body 8x40"),
    "crouch_h": (16.0, "[code] crouch box -16..-1; [game] Soma crouch state 8, box 8x15"),
    "slide": ("D+A", "[code] Down held + Jump in the crouch update -> state 10"),
    "slide_speed": (180.0, "[guess] not documented: nav calibrate measures it"),
    "slide_time": (0.4, "[guess] not documented: nav calibrate measures it"),
    "backdash": ("LB", "[game] HoD 360 controls; [code] logical 0x200 -> state 6"),
    "backdash_dist": (40.0, "[game] 32.4 px (EM14) to 47.2 px (EM6), Simon stock"),
    "backdash_time": (0.3, "[guess] nav calibrate measures it"),
    "backdash_iframes": (False, "[docs] not found: treated as none"),
    "dive": ("D+A", "[code] Down+Jump in the air after the air jump -> state 22 (vy +450, vx +-260)"),
    "guard": (None, "[code] no guard: ctrl+528 lacks 0x80 and no shield guard"),
    "guard_states": ([], "[code]"),
    "drop": ("D+A", "[game] Down+Jump drops through a one-way floor"),
    "warp": ("RT", "[game] RT at the 'Enter mirror' prompt; the warp follows 0.4 s later"),
    "attack": ("X", "[game] HoD 360 controls: X swings the weapon (breaks walls)"),
    "water_gravity": (290.0, "[guess] not found in the code: half the dry gravity; nav calibrate --water measures it"),
    "water_fall": (120.0, "[guess] sink speed cap in water; nav calibrate --water measures it"),
    "stroke": (32.0, "[guess] rise of one stroke; nav calibrate --water measures it"),
    "strokes": ("unlimited", "[code] each jump in water is a stroke (state 12) that stores ctrl+598 = 0: no limit, "
                             "and the air jump is ready again on leaving the water"),
    "dive_vx": (260.0, "[code] dive kick state 22: vx +-260 with a direction held, 0 straight"),
    "dive_vy": (450.0, "[code] dive kick: vy +450, gravity 0 until it lands (states 17-20)"),
    "dive_bounce": (300.0, "[code] a dive kick that hits bounces: vy -300, state 11, the air jump back (chains)"),
}
OVERRIDES = {
    1: {"guard": ("RB", "[code] a guardian soul of guard kind 36/47 held on RB (824501D0, needs MP) -> state 39 "
                        "ground / 38 air: needs that soul equipped"),
        "guard_states": ([38, 39], "[code] SOMA_TEMPLATE_RE")},
    2: {"guard": ("X", "[code] hold X (or Y) with a shield in that hand (82450658); the guard box has flags "
                       "0x80000010: needs a shield equipped"),
        "height": (44.0, "[code] box -19..24, the feet 25 under his position")},
    3: {"height": (43.0, "[code] -43..-1")},
    6: {"height": (43.0, "[code] -43..-1")},
    7: {"dive": (None, "[code] off natively (the mod charlotte-jump-kick turns it on)")},
    8: {"dive": (None, "[code] off natively (the mod yoko-dive-kick turns it on)")},
    5: {"height": (44.0, "[code] box -20..23, the feet 24 under his position")},
    9: {"height": (32.0, "[code] box -10..21, the feet 22 under her position")},
    10: {"height": (30.0, "[code] -30..-1")},
    11: {"height": (30.0, "[code] -30..-1")},
    16: {"height": (33.0, "[code] box -8..24, the feet 25 under his position")},
}


class Model:
    """Movement values for one character: MODEL, then OVERRIDES[char], then data/nav.json (nav calibrate)."""

    def __init__(self, char=0, path=None, extra=None):
        self.char = char
        self.v, self.tag = {}, {}
        for k, (v, t) in MODEL.items():
            self.v[k], self.tag[k] = v, t
        for k, (v, t) in OVERRIDES.get(char, {}).items():
            self.v[k], self.tag[k] = v, t
        cal = load_cal(path).get("char%d" % char, {})
        when = cal.get("measured", "?")
        for k, v in cal.items():
            if k in self.v and (v is not None or k in ("slide", "backdash", "guard", "dive")):   # (None: measured none)
                self.v[k], self.tag[k] = v, "[live calibrate %s]" % when
        for k, v in (extra or {}).items():
            self.v[k], self.tag[k] = v, "[given]"

    def __getattr__(self, k):
        try:
            return self.__dict__["v"][k]
        except KeyError:
            raise AttributeError(k)

    @property
    def name(self):
        return CHARS.get(self.char, "char%d" % self.char)

    @property
    def v0(self):
        return math.sqrt(2 * self.gravity * self.rise)

    @property
    def v0f(self):
        """Take-off speed of a jump with A held to the apex."""
        return math.sqrt(2 * self.gravity * max(self.rise, self.rise_full))

    @property
    def v1(self):
        return math.sqrt(2 * self.gravity * self.rise2)

    @property
    def v1f(self):
        """Take-off speed of an air jump with A held to its top."""
        return math.sqrt(2 * self.gravity * max(self.rise2, self.rise2_full))

    @property
    def vs(self):
        """Speed of one stroke in water (from the stroke rise and the water gravity)."""
        return math.sqrt(2 * self.water_gravity * self.stroke)

    def lines(self):
        return ["%-17s %-10s %s" % (k, self.v[k], self.tag[k]) for k in MODEL]


def load_cal(path=None):
    try:
        return json.load(open(path or NAV_FILE, encoding="utf-8"))
    except (OSError, ValueError):
        return {}


# ---------------------------------------------------------------------------------------------- cell rules
def cell(v):
    return int(math.floor(v / CELL))


def is_slope(c):
    return bool(c & 0xC0)


def has_floor(c):
    return bool(c & 1)


def head_block(c):
    """The ceiling probe stops the head: 0x02 on a non-slope (0x23 and 0x33 like a full cell) [game]."""
    return bool(c & 2) and not c & 0xC0


def one_way(c):
    """Stood on, passed from below and the side, dropped through with Down+A: 0x01/0x21/0x31, water 0x09/0x29/0x39."""
    return bool(c & 1) and not c & 2 and not c & 0xC0


def hurts(c):
    """Hazard: 0x04 on a non-slope without water and not solid 0x07 (0x05 hurts from the side/below) [game], piece
    (c >> 4) & 3 of 0 or 1 only: the player's hazard check 8244BB88 skips 0x25/0x35, which are full-cell ledges like 0x01
    [code; memory game-collision-bits] (Chapter 1's room 42 ledges, x 1632-1760: counted as spikes, they cut autoplay's
    way to room 48, 2026-12-06)."""
    return bool(c & 4) and not c & 0xC0 and not c & 8 and (c & 3) != 3 and (c >> 4) & 3 in (0, 1)


def is_water(c):
    return bool(c & 8) and not c & 0xC0


AIR_HOLD = 0.2   # (s A is held for a planned air jump, by play and calibrate alike: its rise grows with the hold; live
#                  2026-12-07 traces: a 0.12 s press rose 28-32 px, calibrate's 0.2 s 38.3 [live]. FULL moves hold to the top)
LATE_AIR = (16.0, 32.0)   # (px below the first jump's top: late air-jump variants tried when the apex one hits a ceiling
#                           [Chapter 1 room 41's upper ledge under a ledge, 2026-12-07 offline; the late press is a guess until GD])
CARRY_V = 60.0   # (px/s: the wheel floors' push [code 82458C58]: 1 px a frame, position only, so a jump takes none)


def carry(c):
    """The way a wheel floor pushes a player standing on it: 0x25 left (-1), 0x35 right (+1), else 0 [code 82454C78
    classes 7 / 8; Chapter 1's wheel rooms 10, 42, 44, where the push is toward the wall spikes]."""
    if c & 0xC0 or c & 8 or not c & 4 or c & 3 != 1:
        return 0
    return {2: -1, 3: 1}.get((c >> 4) & 3, 0)


def surface(c, r, x):
    """Feet y on a floor cell c at row r, at world x: slope height ((c>>4)&3)*4 + (x' >> ((c>>6)-1)), x' = 15-x when
    c&4 [code game-slope-formula]; half cells 0x3x at +8 (0x35 is a full-cell ledge) [code]."""
    if c & 0xC0:
        xp = int(x) % CELL
        if c & 4:
            xp = 15 - xp
        h = ((c >> 4) & 3) * 4 + (xp >> ((c >> 6) - 1))
        return r * CELL + CELL - min(CELL, h + 1)
    return r * CELL + (8 if (c & 0x30) == 0x30 and c != 0x35 else 0)


class Arc:
    __slots__ = ("key", "x", "y", "t", "air", "kind", "walls")

    def __init__(self, key, x, y, t, air, walls=()):
        self.key, self.x, self.y, self.t, self.air, self.walls = key, x, y, t, air, set(walls)


# ------------------------------------------------------------------------------------------ warps and walls
# warpMirror [code GIMMICK_PARAMS 823ADF68, tools/hodproxy/hiddenwarp.h]: vtable 0x821E7908; reader: +236 mode (word 2,
# 3+ -> 0), +244/+248 its own spot (end a, int px), +292/+296 the second end (words 0/1, int px); +0xE4 state (2 idle),
# +0x1A4 the end the player is in (-1 none), +0x1A8 use, +0x1B4 warp state. Word 3 tags (the HoD proxy's gimmick_tags,
# Enhanced Level Editor Features; the game never reads word 3): HIDE not drawn, AUTO end a warps on entry with no
# button (one way), DOOR "Enter" prompt, SWON off until the gimmick it is linked under sends on (message 522).
# Trap gimmicks: objects that hurt or capture a player standing in their box, read live and planned around as hurt
# areas (NavMap.set_traps). One entry per vtable [code: ironMaiden vtable 0x821E6698 (ctor 82393F50), kind u32 at
# +0xF0 (0 = the trap), box floats at +0xF8 (x0, y0) and +0x100 (x1, y1) set by init 82394090 as x-8..x+8, y-32..y
# of its bottom centre (+0xE8, +0xEC), state u32 at +0xE4 (2 idle and armed, 3 closing, 4 holding, 5 opening and
# damaging); the Puppet Master's state 7 can fire it with no position check, so a kind-0 maiden is a hazard in every
# state; notes work/ side-session maiden_code_facts.md]. Add a trap type here to make autoplay avoid it.
TRAP_TYPES = {
    0x821E6698: dict(name="ironMaiden", kind_off=0xF0, kind_ok=(0,), x_off=0xE8, y_off=0xEC, box_off=(0xF8, 0x100),
                     state_off=0xE4, default=(-8.0, -32.0, 8.0, 0.0)),
}
TRAP_GROW = (10.0, 6.0)   # (px the trap box grows in x / y on every side: the body's own half width is added by hurts_at)


def trap_box(mem, o, t):
    """((x0, y0, x1, y1), state) of the trap object o of type t, or None (not a harmful kind, or unreadable). The box is
    the object's own (+box_off floats) when it sits within 64 px of its x / y, else the type's default around them."""
    try:
        if t.get("kind_off") is not None and mem.u32(o + t["kind_off"]) not in t["kind_ok"]:
            return None
        x, y = mem.f32(o + t["x_off"]), mem.f32(o + t["y_off"])
        bx = tuple(mem.f32(o + t["box_off"][0] + 4 * i) for i in range(4))   # (x0, y0) at +0xF8, (x1, y1) at +0x100)
        box = trap_area(x, y, bx, t["default"])
        return box and (box, (mem.u32(o + t["state_off"]) if t.get("state_off") is not None else None))
    except Exception:
        return None


def trap_area(x, y, bx, d):
    """A trap's own box bx when it sits within 64 px of its x / y, else the type's default d around them; None when the
    spot itself makes no sense."""
    if not (abs(x) < 1e5 and abs(y) < 1e5):
        return None
    if bx and all(abs(v) < 1e5 for v in bx) and bx[0] < bx[2] and bx[1] < bx[3] and abs(bx[0] - x) < 64 and \
            abs(bx[2] - x) < 64 and abs(bx[1] - y) < 96 and abs(bx[3] - y) < 96:
        return tuple(bx)
    return (x + d[0], y + d[1], x + d[2], y + d[3])


def traps_hurt(boxes, grow=TRAP_GROW):
    """Hurt-area boxes (grown by grow) for trap boxes [(x0, y0, x1, y1)]."""
    return [(b[0] - grow[0], b[1] - grow[1], b[2] + grow[0], b[3] + grow[1]) for b in boxes]


MIRROR_VT = 0x821E7908
TAGS = {0x48494445: "HIDE", 0x4155544F: "AUTO", 0x444F4F52: "DOOR", 0x53574F4E: "SWON"}
AUTO_ZONE = (24.0, 24.0)   # [guess] the player-in-box zone of an end: not read out of 823AE168 yet
# attackBreakWall [code 8237B500 ctor, 8237B750 reader, 8237BC68 update]: vtable 0x821E58A0; +228 state (0 load, 1 set
# up, 2 standing, 3/4 breaking, 5 done: removed), +232/+236 its spot snapped to 16 px (int), +240/+244 picture pack and
# picture, +252/+256 picture w/h, +268 the drop, +412 hits left (3 at start; a hit with the cool-down +416 off takes
# one), +292 broken byte (1 when +412 reaches 0: sound 258, message 521 to what it is linked to). The box words 3-6
# are the hit box (from the snapped spot, only when left < right and top < bottom, else the picture). Its cells in the
# grid are empty in the shipped chapters (4 of 4 in Chapter 1 sit in a gap of 0x00 cells) [data]: the wall blocks as a
# solid collision object [guess: COLLISION_PROBES_WALLS l.149-153, not game-checked].
# eraseWall [code 8238F518, update 8238F758]: vtable 0x821E61C8; +228 state (1 shown, 2 fading, 3 gone), +236/+240 spot,
# +276 the trigger seen. A picture over a hidden room, not solid [data: the base game's is 320x176; editor].
BWALL_VT, EWALL_VT = 0x821E58A0, 0x821E61C8
WALL_HITS = 3


def _words(params):
    out = []
    for i in range(0, len(params or "") - 7, 8):
        try:
            v = int(params[i:i + 8], 16)
        except ValueError:
            break
        out.append(v - (1 << 32) if v & 0x80000000 else v)
    return out


def _pic_size(kind, pack, pic):
    """(w, h) of an attackBreakWall/eraseWall picture from the editor's sprite index (16x64 / 320x176 when unknown)."""
    try:
        d = os.path.join(hs.REPO, "library", "sprites", "gimmicks")
        meta = json.load(open(os.path.join(d, "%s@%d,%d.json" % (kind, pack, pic)), encoding="utf-8"))
        return float(meta["w"]), float(meta["h"])
    except (OSError, ValueError, KeyError):
        return (16.0, 64.0) if kind == "attackBreakWall" else (320.0, 176.0)


def walls_from_level(path):
    """attackBreakWall (kind "break", solid until broken) and eraseWall (kind "hidden", a picture) of a level JSON:
    [{i, kind, spot, box (the picture: blocks), hit (the box an attack must reach), hits, broken}]."""
    try:
        p = json.load(open(path, encoding="utf-8"))
    except (OSError, ValueError):
        return []
    out = []
    for gm in (p.get("normal") or {}).get("gimmicks", []):
        name = str(gm.get("name") or "").lstrip("+")
        if name not in ("attackBreakWall", "eraseWall"):
            continue
        try:
            x, y = hs_stage.gimmick_px(gm)
        except (KeyError, ValueError, TypeError):
            continue
        w = _words(gm.get("params"))
        pack, pic = (w + [0, 0])[:2]
        pw, ph = _pic_size(name, pack, pic)
        if name == "attackBreakWall":
            sx, sy = x - x % CELL, y - y % CELL
            box = (float(sx), float(sy), sx + pw, sy + ph)
            hit = (sx + w[3], sy + w[4], sx + w[5], sy + w[6]) if len(w) >= 7 and w[3] < w[5] and w[4] < w[6] else box
            out.append(dict(i=len(out), kind="break", spot=(sx, sy), box=box, hit=tuple(float(v) for v in hit),
                            hits=WALL_HITS, broken=False))
        else:
            box = (float(x), float(y), x + pw, y + ph)
            out.append(dict(i=len(out), kind="hidden", spot=(x, y), box=box, hit=box, hits=0, broken=False))
    return out


def live_objects(sn, vt):
    """[(handle, object)] of the entity table whose vtable is vt [guess: gimmicks are entity-table entries (they have
    handles: a mirror's +4 is the sender word of its messages); not game-checked]."""
    mem = sn.mem
    return [(h, o) for h, o in sn.table() if mem.u32(o) == vt]


def live_warps(sn):
    if hasattr(sn, "api"):   # (OpenHoD: stage.gimmicks)
        return sn.warps()
    mem, out = sn.mem, []
    for h, o in live_objects(sn, MIRROR_VT):
        a, b = (mem.s32(o + 244), mem.s32(o + 248)), (mem.s32(o + 292), mem.s32(o + 296))
        out.append(dict(i=len(out), a=(float(a[0]), float(a[1])), b=(float(b[0]), float(b[1])), mode=mem.s32(o + 236),
                        tag="", obj=o, state=mem.s32(o + 0xE4), end=mem.s32(o + 0x1A4), warping=mem.s32(o + 0x1B4),
                        src="live"))
    return out


def solids_of(mem, max_objs=4000):
    """The stage's collision objects: moving floors, lifts, gates and other gimmick bodies the player's floor and wall
    probes test before the cell grid [code COLLISION_PROBES_FLOOR.md §3, COLLISION_PROBES_WALLS.md §5: stage
    (0x8291D918) +4/+8 = vector of per-area lists; list +20/+24 = object pointers; object +0 id, +4 flags (0xC0000000
    disabled, 1 floor probe, 2 ceiling/wall probe; 1 without 2 = one-way), +8 shape: +4 type, type 1 box floats
    +8/+12/+16/+20, type 2 circle +8/+12 r +16, type 3 quad vec2 +8/+16/+24/+32]. Not game-read yet (G3).
    -> [dict(obj, id, flags, on, floor, solid, oneway, kind, box, area)], each object once."""
    st = mem.u32(hs.STAGE)
    if not hs.is_ptr(st):
        return []
    b0, b1 = mem.u32(st + 4), mem.u32(st + 8)
    if not (hs.is_ptr(b0) and b0 <= b1 and (b1 - b0) // 4 <= 1024):
        return []
    out, seen = [], set()
    for area in range((b1 - b0) // 4):
        lst = mem.u32(b0 + 4 * area)
        if not hs.is_ptr(lst):
            continue
        p0, p1 = mem.u32(lst + 20), mem.u32(lst + 24)
        if not (hs.is_ptr(p0) and p0 <= p1 and (p1 - p0) // 4 <= max_objs):
            continue
        for i in range((p1 - p0) // 4):
            o = mem.u32(p0 + 4 * i)
            if not hs.is_ptr(o) or o in seen or len(seen) >= max_objs:
                continue
            seen.add(o)
            fl, shp = mem.u32(o + 4), mem.u32(o + 8)
            kind = mem.u32(shp + 4) if hs.is_ptr(shp) else 0
            box = None
            if kind == 1:
                xa, ya, xb, yb = (mem.f32(shp + k) for k in (8, 12, 16, 20))
                box = (min(xa, xb), min(ya, yb), max(xa, xb), max(ya, yb))
            elif kind == 2:
                cx, cy, r = (mem.f32(shp + k) for k in (8, 12, 16))
                box = (cx - r, cy - r, cx + r, cy + r)
            elif kind == 3:
                xs = [mem.f32(shp + k) for k in (8, 16, 24, 32)]
                ys = [mem.f32(shp + k + 4) for k in (8, 16, 24, 32)]
                box = (min(xs), min(ys), max(xs), max(ys))
            if box and not (all(hs.fin(v) and abs(v) < 1e6 for v in box)):
                box = None
            out.append(dict(obj=o, id=mem.u32(o), flags=fl, on=not fl & 0xC0000000, floor=bool(fl & 1),
                            solid=bool(fl & 2), oneway=bool(fl & 1) and not fl & 2, kind=kind, box=box, area=area,
                            water=bool(fl & 8) and not fl & 3))   # (sluiceWater's pools: flags 8 [code 823B5898])
    return out


def live_solids(sn):
    if hasattr(sn, "api"):   # (OpenHoD: stage.solids)
        return sn.solids()
    return solids_of(sn.mem)


def still_solids(sn, wait=0.5, sleep=time.sleep):
    """The collision objects that stayed put over `wait` s (gates, bridges, lifts at rest); moving ones are left out
    (a cell stamp of a moving floor is wrong a moment later)."""
    a = live_solids(sn)
    sleep(wait)
    b = {s["obj"]: s for s in live_solids(sn)}
    return [s for s in a if s["obj"] in b and s["box"] and b[s["obj"]]["box"] and
            max(abs(u - v) for u, v in zip(s["box"], b[s["obj"]]["box"])) <= 0.5]


def live_walls(sn):
    if hasattr(sn, "api"):   # (OpenHoD: stage.gimmicks)
        return sn.walls()
    mem, out = sn.mem, []
    for vt, kind in ((BWALL_VT, "break"), (EWALL_VT, "hidden")):
        for h, o in live_objects(sn, vt):
            if kind == "break":
                sx, sy, pw, ph = mem.s32(o + 232), mem.s32(o + 236), mem.s32(o + 252), mem.s32(o + 256)
                out.append(dict(kind=kind, spot=(sx, sy), box=(float(sx), float(sy), float(sx + pw), float(sy + ph)),
                                state=mem.s32(o + 228), hits=mem.s32(o + 412), broken=bool(mem.u8(o + 292)), obj=o))
            else:
                sx, sy = mem.s32(o + 236), mem.s32(o + 240)
                out.append(dict(kind=kind, spot=(sx, sy), state=mem.s32(o + 228), broken=mem.s32(o + 228) >= 2,
                                trigger=bool(mem.u8(o + 276)), obj=o))
    return out


def match_live(walls, live):
    """Copy the live state (hits left, broken, state) onto the level's walls by kind and spot; walls only the game has
    are added. Returns the merged list."""
    out = [dict(w) for w in walls]
    for lv in live:
        for w in out:
            if w["kind"] == lv["kind"] and tuple(w["spot"]) == tuple(lv["spot"]):
                w.update({k: lv[k] for k in ("hits", "broken", "state", "obj") if k in lv}, live=True)
                break
        else:
            if "box" in lv:
                out.append(dict(lv, i=len(out), hit=lv["box"], live=True))
    return out


class WallGrid:
    """A grid with closed breakable walls' cells made solid (0x03): what the body meets before a wall breaks. With
    fill=0x00 the same cells are made empty instead: the planner's view, whose moves pass through a closed wall's box
    and become "break" moves (the game's own grid has a closed wall's cells solid [game: nav_gamecheck 2026-12-06 19:23,
    NC3: the live search stopped at W1's column; W0's cells were open once it broke])."""

    def __init__(self, grid, boxes, fill=0x03):
        self.base, self.w, self.h, self.src = grid, grid.w, grid.h, grid.src
        self.fill = fill
        self.solid = set()
        for b in boxes:
            for cx in range(cell(b[0] + 1), cell(b[2] - 1) + 1):
                for cy in range(cell(b[1] + 1), cell(b[3] - 1) + 1):
                    self.solid.add((cx, cy))

    def code(self, cx, cy):
        return self.fill if (cx, cy) in self.solid else self.base.code(cx, cy)

    def room(self, cx, cy):
        return self.base.room(cx, cy)


class SolidGrid:
    """A grid with the stage's collision objects (solids_of) stamped in as cells, at their place when read: a solid
    one (flag 2) fills the cells its box covers with 0x03; a one-way floor (flag 1 only) puts 0x01 on the cells of its
    top row. Disabled objects and objects without a box are left out [guess: a gimmick body is what the probes meet,
    so a cell view of it is what the planner needs; moving ones are planned where they stand]."""

    def __init__(self, grid, solids):
        self.base, self.w, self.h, self.src = grid, grid.w, grid.h, grid.src
        self.cells = {}
        for s in solids:
            b = s.get("box")
            if not s.get("on", True) or not b or (b[2] - b[0]) * (b[3] - b[1]) > 4096 * 256:
                continue
            xs = range(cell(b[0] + 1), cell(b[2] - 1) + 1)
            if s.get("solid"):
                for cx in xs:
                    for cy in range(cell(b[1] + 1), cell(b[3] - 1) + 1):
                        self.cells[(cx, cy)] = 0x03
            elif s.get("floor"):
                for cx in xs:
                    k = (cx, cell(b[1] + 1))
                    if k not in self.cells and grid.code(*k) & 3 != 3:   # (never over a solid cell)
                        self.cells[k] = 0x01
            elif s.get("water"):   # (a water collider: its empty cells at least half under the surface swim as 0x08
                for cx in xs:      # whole-cell water; Chapter 1's two sluice pools [code 823B5898, IsWaterAt 823C2340])
                    for cy in range(cell(b[1] + 8), cell(b[3] - 1) + 1):
                        if (cx, cy) not in self.cells and grid.code(cx, cy) == 0:
                            self.cells[(cx, cy)] = 0x08

    def code(self, cx, cy):
        return self.cells.get((cx, cy), self.base.code(cx, cy))

    def room(self, cx, cy):
        return self.base.room(cx, cy)


# ------------------------------------------------------------------------------------------------------- map
class NavMap:
    """Stand spots and the moves between them for one movement model. grid: hodsense.Grid (memory or level)."""

    BREAK_COST = 3.0   # (s: walking up, three swings, the wall's break)
    rec = None   # (a list: _fly appends (t, x, y, vy) per step; air_move's trace)

    def __init__(self, grid, model, warps=(), walls=(), warps_on=False, can_break=True, solids=()):
        """walls (walls_from_level, match_live): closed breakable walls block every move that passes through their
        box; with can_break such a move becomes a "break" move (strike the wall, then the move). The grid itself keeps
        the wall's cells open (the game's grid has them solid while the wall stands: they are emptied here), so the
        spots behind a wall exist and a move can pass through its box."""
        if solids:   # (gimmick bodies as cells: solids_of / live_solids)
            grid = SolidGrid(grid, solids)
        closed = [w["box"] for w in walls if w["kind"] == "break" and not w["broken"] and w.get("box")]
        if closed:
            grid = WallGrid(grid, closed, fill=0x00)
        self.g, self.m = grid, model
        self.H = float(model.height)
        self.Hs = float(model.crouch_h) if model.slide else self.H
        self.hw = float(model.half_w)
        self.nodes, self.cols, self.cache = {}, {}, {}
        self.hit_spots = []   # ((x, y) of hits that no enemy or attack box explains, see note_hit)
        self.learned_hurt = []   # (boxes (x0, y0, x1, y1) where such hits repeated: hurting like a hurt cell)
        self.fails = {}   # ((from key, dest key, fmt_move) -> misses: an air move that keeps failing, see fail_move)
        self.warps = list(warps)
        self.warps_on, self.can_break = warps_on, can_break
        self.walls = [dict(w) for w in walls]
        self.wall_boxes = [(w["i"], w["box"]) for w in self.walls if w["kind"] == "break" and not w["broken"]]
        for cx in range(grid.w):
            for r in range(1, grid.h):
                c = grid.code(cx, r)
                if not has_floor(c):
                    continue
                above = grid.code(cx, r - 1)
                if head_block(above) or is_slope(above):
                    continue
                x = cx * CELL + 8
                y = surface(c, r, x)
                k = 1
                while k <= 8 and not head_block(grid.code(cx, r - k)):
                    k += 1
                top = (r - k + 1) * CELL
                clear = y - top
                if clear < min(self.H, self.Hs):
                    continue
                if any(hurts(grid.code(cx, rr)) for rr in range(cell(y - min(self.H, clear)), cell(y - 0.5) + 1)):
                    continue
                n = dict(key=(cx, r), x=x, y=y, low=clear < self.H, clear=clear,
                         water=is_water(grid.code(cx, cell(y - 8))),   # (the cell in_water reads)
                         room=grid.room(cx, r - 1) or grid.room(cx, r), oneway=one_way(c))
                self.nodes[(cx, r)] = n
                self.cols.setdefault(cx, []).append(n)
        self.warp_edges, self.auto_zone = {}, {}
        for w in self.warps:
            if w.get("tag") == "SWON" and not (warps_on or w.get("on")):
                continue   # (off until a switch turns it on: not used unless told it is on)
            a, b = self.node_near(*w["a"]), self.node_near(*w["b"])
            if not (a and b):
                continue
            if w.get("tag") == "AUTO":   # (end a only, no button; standing in its zone warps)
                self.warp_edges.setdefault(a["key"], []).append((b["key"], w))
                for n in self.nodes.values():
                    if abs(n["x"] - w["a"][0]) <= AUTO_ZONE[0] and abs(n["y"] - w["a"][1]) <= AUTO_ZONE[1]:
                        self.auto_zone[n["key"]] = (b["key"], w)
                continue
            self.warp_edges.setdefault(a["key"], []).append((b["key"], w))
            if w.get("mode") == 2:
                self.warp_edges.setdefault(b["key"], []).append((a["key"], dict(w, a=w["b"], b=w["a"])))

    def open_wall(self, i):
        """Wall i broke: moves through it need no break any more."""
        for w in self.walls:
            if w["i"] == i:
                w["broken"] = True
        self.wall_boxes = [(j, b) for j, b in self.wall_boxes if j != i]
        self.cache.clear()

    def wall(self, i):
        return next((w for w in self.walls if w["i"] == i), None)

    def in_water(self, x, y):
        """The lower body is in a water cell [guess for the game's ctrl+724 flag: the same cell the walk speed uses]."""
        return is_water(self.g.code(cell(x), cell(y - 8)))

    # -- lookups
    def node_at(self, x, y, tol=10.0):
        best = None
        for cx in (cell(x), cell(x - self.hw), cell(x + self.hw)):
            for n in self.cols.get(cx, ()):
                dd = abs(n["y"] - y) + abs(n["x"] - x) * 0.1
                if abs(n["y"] - y) <= tol and (best is None or dd < best[0]):
                    best = (dd, n)
            if best:
                return best[1]
        return None

    def node_near(self, x, y, reach=48.0):
        best = None
        for cx in range(cell(x - reach), cell(x + reach) + 1):
            for n in self.cols.get(cx, ()):
                d = math.hypot(n["x"] - x, n["y"] - y)
                if d <= reach and (best is None or d < best[0]) and not n["low"]:
                    best = (d, n)
        return best[1] if best else None

    # -- body against the grid
    def side_hit(self, x, y, d, H):
        """A wall in the body's rows just ahead. A wall cell whose top is at most 5 px above the feet is stepped on
        (the top of a slope) [guess; 0x33's 8 px edge is a wall, game-tested]."""
        cx = cell(x + d * self.hw)
        for r in range(cell(y - H), cell(y - 0.5) + 1):
            c = self.g.code(cx, r)
            if is_slope(self.g.code(cx, r - 1)):
                continue   # (a cell under a slope: the body walks up the slope)
            if hs.is_wall(c) and not (has_floor(c) and y - 5.0 <= surface(c, r, x) <= y + 1.0):
                return True
        return False

    def head_row_blocked(self, x, r):
        return any(head_block(self.g.code(cx, r)) for cx in range(cell(x - self.hw), cell(x + self.hw) + 1))

    HURT_MARGIN = 4.0   # (px kept from hurting cells: a planned jump over spikes landed with the body's edge 4 px into
    #                      the last spike column, took the hit and was knocked back onto them [game: act_gamecheck
    #                      2026-12-06 AC5, landed x=1011 by spikes ending at 1008])

    DANGER_SIDE = 6.0   # (px: a stand spot whose body box, grown this much on both sides, meets a hurt cell)
    SLIP, OVERSHOOT = 4.0, 8.0   # (take-off x error, release error: air moves must survive them [game GC3 2026-12-07:
    #                              planned from x 1608 beside spikes ending at 1600, took off at 1604, hit])

    def is_danger(self, key):
        """Stand spot beside a hurt cell (a hit waits for any small positioning error). Air moves from or to one
        are left out, walks stay allowed."""
        n = self.nodes[key]
        if "danger" not in n:
            n["danger"] = self.hurts_at(n["x"], n["y"], self.H, self.DANGER_SIDE)
        return n["danger"]

    def robust(self, x0, y0, mv, H=None):
        """True when the air move still touches no hurt cell with its take-off x off by SLIP either way and its release
        off by OVERSHOOT (it may land elsewhere)."""
        start = {"fall": "walk", "drop": "drop"}.get(mv["kind"], "jump")
        rel, d = mv.get("release"), mv.get("d", 0)
        vs = [(x0 - self.SLIP, rel), (x0 + self.SLIP, rel)]
        if d and rel:
            vs += [(x0, rel + self.OVERSHOOT), (x0, max(0.0, rel - self.OVERSHOOT))]
        lim = self.fall_t(y0) if start != "jump" else 4.0   # (a fall or drop flies as long as edges() let it)
        for xs, r_ in vs:   # (stops at the first variant that touches a hurt cell)
            if self.fly(xs, y0, d, release=r_, jumps=mv.get("jumps", 1), start=start, H=H, strokes=mv.get("strokes", 0),
                        dive=mv.get("dive"), full=mv.get("full", False), late=mv.get("late", 0.0), max_t=lim) is None:
                return False
        return True

    HIT_AREA_N = 3   # (hits with no source this close together make a hazard area)
    HIT_AREA_NEAR = (24.0, 12.0)   # (px in x, y)
    HIT_AREA_GROW = 2.0   # (px the area's body box is grown on every side: small, so the neighbouring column stays usable)
    HIT_AREA_WINDOW = 90.0   # (s: hits older than this do not count, a ranged shooter's stray hits are no hazard)

    def note_hit(self, x, y, now=None):
        """A hit with no enemy, attack box or contact box to blame at feet (x, y) [game 2026-12-07 GC3: 20 hits of 30 HP
        at the room 41/42 ledge take-off, the source a hurt cell column beside the body; got_hit dropped them]. After
        HIT_AREA_N hits near each other the body box there (grown) counts as a hurt area for every plan (hurts_at,
        fly). Returns True when a new area was added (the plan cache is cleared)."""
        nx, ny = self.HIT_AREA_NEAR
        now = time.monotonic() if now is None else now
        self.hit_spots = [p for p in self.hit_spots if now - p[2] <= self.HIT_AREA_WINDOW] + [(x, y, now)]
        near = [p for p in self.hit_spots if abs(p[0] - x) <= nx and abs(p[1] - y) <= ny]
        g = self.HIT_AREA_GROW
        box = (x - self.hw - g, y - self.H - g, x + self.hw + g, y + g)
        if len(near) < self.HIT_AREA_N or any(b[0] <= x <= b[2] and b[1] <= y - 1 <= b[3]
                                              for b in self.learned_hurt):
            return False
        self.learned_hurt.append(box)
        self.cache.clear()
        for nd in self.nodes.values():
            nd.pop("danger", None)
        return True

    def set_traps(self, boxes):
        """Trap objects' hurt areas (traps_hurt of trap_box, read live): replaces the previous set, keeps the areas
        learned from hits. True when the set changed (the plan cache and node dangers are cleared then)."""
        boxes = [tuple(float(v) for v in b) for b in boxes]
        old = getattr(self, "trap_hurt", [])
        if sorted(old) == sorted(boxes):
            return False
        kept = [b for b in self.learned_hurt if b not in old]
        self.learned_hurt = kept + [b for b in boxes if b not in kept]
        self.trap_hurt = boxes
        self.cache.clear()
        for nd in self.nodes.values():
            nd.pop("danger", None)
        return True

    def hurts_at(self, x, y, H, margin=0.0):
        mg = self.hw + margin
        if self.learned_hurt:
            bx = (x - mg, y - H, x + mg, y)
            if any(b[0] < bx[2] and bx[0] < b[2] and b[1] < bx[3] and bx[1] < b[3] and not (
                    b in self._start_in and abs(x - (b[0] + b[2]) / 2.0) >= self._start_in[b] - 1.0)
                   for b in self.learned_hurt):
                return True
        for cx in range(cell(x - mg), cell(x + mg) + 1):
            for r in range(cell(y - H), cell(y - 0.5) + 1):
                if hurts(self.g.code(cx, r)):
                    return True
        return False

    def land(self, x, y0, y1, ignore=None):
        """(surface, row) of the first floor crossed going down from feet y0 to y1 in x's column."""
        cx = cell(x)
        for r in range(cell(y0 - 0.01), cell(y1) + 1):
            c = self.g.code(cx, r)
            if not has_floor(c) or r == ignore:
                continue
            s = surface(c, r, x)
            if y0 - 0.01 <= s <= y1 + 0.01:
                return s, r
        return None

    def ground(self, x, y, up=4.5, down=4.5):
        cx = cell(x)
        best = None
        for r in range(cell(y - CELL), cell(y + CELL) + 1):
            c = self.g.code(cx, r)
            above = self.g.code(cx, r - 1)
            if not has_floor(c) or (head_block(above) or is_slope(above)) and not is_slope(c):
                continue
            s = surface(c, r, x)
            if y - up <= s <= y + down and (best is None or abs(s - y) < abs(best[0] - y)):
                best = (s, r)
        return best

    def carry_at(self, x, y):
        """carry() of the floor under the feet at (x, y), 0 off the ground."""
        f = self.ground(x, y, 2.0, 2.0)
        return carry(self.g.code(cell(x), f[1])) if f else 0

    def walk_speed(self, x, y, d):
        """Ground speed walking d (-1, 1) from the feet (x, y): the wheel floor's push with or against it."""
        return max(15.0, self.speed(x, y) + d * self.carry_at(x, y) * CARRY_V)

    def speed(self, x, y):
        return self.m.water_walk if is_water(self.g.code(cell(x), cell(y - 8))) else self.m.walk

    _start_in = {}   # (learned area -> the feet's distance from its centre in x, for areas holding the feet of the move being
    # simulated: they do not seal their own start, but the move may not get closer to the centre than it began)

    def fall_t(self, y0):
        """Time limit (s) of a walk-off or drop-through flight from feet y0: the fall to the map's bottom edge (gravity
        up to the slower of the dry and water fall caps) plus 1 s, never under the 4 s every flight has. A flight ends
        when it lands or leaves the map, so the limit only lets a deep fall land: with 4 s a fall stopped ~1700 px
        down, and a 6496 px shaft (work/netpos --tall, ledge to floor y 6623) had no route down [GTC 17 2026-12-15].
        (A cap under 30 px/s counts as 30 and the limit stays under 90 s: a bad calibration costs no endless flight.)"""
        m = self.m
        d = max(0.0, self.g.h * CELL + 64.0 - y0)
        cap = max(30.0, min(m.fall_max, m.water_fall))
        t_cap = cap / m.gravity
        d_cap = 0.5 * m.gravity * t_cap * t_cap
        t = math.sqrt(2.0 * d / m.gravity) if d <= d_cap else t_cap + (d - d_cap) / cap
        return max(4.0, min(90.0, t + 1.0))

    def fly(self, x0, y0, d, release=None, jumps=1, start="jump", H=None, max_t=4.0, dt=1 / 30.0, strokes=0,
            dive=None, avoid=None, full=False, late=0.0):
        self._start_in = {b: abs(x0 - (b[0] + b[2]) / 2.0) for b in self.learned_hurt
                          if b[0] <= x0 <= b[2] and b[1] <= y0 - 1 <= b[3]}
        self.bonked = False
        try:
            return self._fly(x0, y0, d, release, jumps, start, H, max_t, dt, strokes, dive, avoid, full, late)
        finally:
            self._start_in = {}

    bonked = False   # (the last fly() hit a ceiling while rising)

    def _fly(self, x0, y0, d, release=None, jumps=1, start="jump", H=None, max_t=4.0, dt=1 / 30.0, strokes=0,
             dive=None, avoid=None, full=False, late=0.0):
        """Simulate one move from feet (x0, y0): start "jump" (A, plus an air jump at the apex when jumps == 2),
        "walk" (walk until the release distance; walking off a ledge falls) or "drop" (through the one-way floor
        under the feet). The direction d is held until |x - x0| >= release (None: all the way). In water a jump is a
        stroke (vs) and `strokes` more strokes follow, one at each top of the rise while still in water; the planned
        air jump waits until the body is out of the water. dive (-1, 0, 1): a dive kick at the top of the air jump
        (jumps == 2), that direction (0 straight). full: A held to the apex (rise_full, not the 0.3 s hold), the air
        jump's too (rise2_full, not the AIR_HOLD press). late: the
        air jump waits until the feet are this many px below the first jump's top (under a low ceiling a later air
        jump keeps the body up longer). avoid (box, vx, vy): a moving box the body must never touch.
        Returns Arc (key = the landing stand spot or None; walls = the closed breakable walls the body passed
        through) or None when the move hits a hurting cell, touches `avoid` or leaves the map."""
        m, H = self.m, H or self.H
        x, y, t = x0, y0, 0.0
        air = start != "walk"
        vy = (-m.vs if self.in_water(x0, y0) else -(m.v0f if full else m.v0)) if start == "jump" else 0.0
        second = jumps >= 2
        air_used, diving, left = False, False, strokes
        crossed = set()
        ignore = None
        apex = y0
        if start == "drop":
            g = self.ground(x0, y0)
            ignore, y = (g[1] if g else None), y0 + 0.5
        was_air = air
        while t < max_t:
            t += dt
            inw = self.in_water(x, y)
            if diving and inw:
                diving = False   # (a dive kick needs ctrl+724 == 0: water ends it [guess])
            moving = d and (release is None or abs(x - x0) < release - 1e-6)
            if diving:
                nx = x + dive * m.dive_vx * dt
                if dive and self.side_hit(nx, y, dive, H):
                    nx = x
                x = nx
            elif moving:
                step = d * self.speed(x, y) * dt
                if release is not None:
                    step = d * min(abs(step), release - abs(x - x0))
                nx = x + step
                if self.side_hit(nx, y, d, H):
                    if not air:
                        return Arc(None, x, y, t, was_air, crossed) if start == "walk" else None
                    nx = x
                x = nx
            if air:
                if diving:
                    vy = m.dive_vy
                elif inw and vy >= 0 and left > 0:
                    vy, left = -m.vs, left - 1
                elif second and vy >= 0 and not inw and y >= apex + late - 1e-6:
                    vy, second, air_used = -(m.v1f if full else m.v1), False, True
                elif dive is not None and air_used and vy >= 0 and not inw:
                    diving, vy = True, m.dive_vy
                if not diving:
                    vy = min(vy + (m.water_gravity if inw else m.gravity) * dt, m.water_fall if inw else m.fall_max)
                ny = y + vy * dt
                if vy < 0:
                    hr = cell(ny - H)
                    if hr < cell(y - H) and self.head_row_blocked(x, hr):
                        ny, vy = (hr + 1) * CELL + H, 0.0
                        self.bonked = True
                else:
                    hit = self.land(x, y, ny, ignore)
                    if hit:
                        if hit[0] < y0 - 8 and hit[0] - apex < CLIMB_MARGIN:
                            return None   # (a climb with no room to spare: planned another way, or not at all)
                        y = hit[0]
                        if self.hurts_at(x, y, H, self.HURT_MARGIN) or self._touch(x, y, H, t, avoid, crossed):
                            return None
                        return self.arrive(x, y, hit[1], t, was_air, crossed)
                    if ignore is not None and cell(ny) > ignore:
                        ignore = None
                y = ny
                apex = min(apex, y)
            else:
                gnd = self.ground(x, y)
                if gnd is None:
                    air, vy, was_air = True, 0.0, True
                else:
                    y = gnd[0]
                    if not moving:
                        if self._touch(x, y, H, t, avoid, crossed):
                            return None
                        return self.arrive(x, y, gnd[1], t, was_air, crossed)
            if self.rec is not None:
                self.rec.append((round(t, 3), round(x, 1), round(y, 1), round(vy, 1)))
            if self.hurts_at(x, y, H, self.HURT_MARGIN if air else 0.0) or self._touch(x, y, H, t, avoid, crossed):
                return None
            if y > self.g.h * CELL + 64 or x < 0 or x >= self.g.w * CELL:
                return None
        return None

    def _touch(self, x, y, H, t, avoid, crossed):
        """Notes the closed walls the body is in; True when it touches the avoid box."""
        body = (x - self.hw, y - H, x + self.hw, y - 1)
        for i, b in self.wall_boxes:
            if hs.overlaps(body, (b[0] + 0.5, b[1] + 0.5, b[2] - 0.5, b[3] - 0.5)):
                crossed.add(i)
        if avoid:
            b, vx, vy = avoid
            return hs.overlaps(body, (b[0] + vx * t, b[1] + vy * t, b[2] + vx * t, b[3] + vy * t))
        return False

    def arrive(self, x, y, r, t, air, walls=()):
        key = (cell(x), r)
        if key not in self.nodes:
            n = self.node_at(x, y)
            key = n["key"] if n else None
        return Arc(key, x, y, t, air, walls)

    # -- edges
    def edges(self, key):
        """[(dest key, cost s, move dict)] out of stand spot key (cached)."""
        if key in self.cache:
            return self.cache[key]
        n, m = self.nodes[key], self.m
        out = {}
        if key in self.auto_zone:   # (standing here warps: the only way on)
            dest, w = self.auto_zone[key]
            self.cache[key] = [(dest, 0.8, dict(kind="warp", warp=w, auto=True))] if dest != key else []
            return self.cache[key]

        def add(dest, cost, mv, arc=None):
            if arc is not None and arc.walls:   # (through a closed breakable wall: break it first, or not at all)
                if not self.can_break:
                    return
                cost, mv = cost + self.BREAK_COST, dict(kind="break", wall=min(arc.walls), then=mv)
            if not (dest and dest != key and dest in self.nodes and (dest not in out or cost < out[dest][0])):
                return   # (cheap test first: robust() is five flights)
            inner = mv["then"] if mv["kind"] == "break" else mv
            if inner["kind"] in ("jump", "fall", "drop", "swim", "dive") and dest in self.nodes and                     (self.is_danger(key) or self.is_danger(dest)):
                return
            if arc is not None and arc.air and inner["kind"] in ("jump", "fall", "drop") and                     not self.robust(n["x"], n["y"], inner, self.Hs if n["low"] else self.H):
                return
            if dest and dest != key and dest in self.nodes and (dest not in out or cost < out[dest][0]):
                out[dest] = (cost, mv)
        x0, y0 = n["x"], n["y"]
        H = self.Hs if n["low"] else self.H
        for d in (-1, 1):
            a = self.fly(x0, y0, d, release=CELL, start="walk", H=self.H)
            if (not a or not a.key) and m.slide:
                a = self.fly(x0, y0, d, release=CELL, start="walk", H=self.Hs)
                if a and a.key and not a.air:
                    add(a.key, a.t * 1.3 + 0.05, dict(kind="slide", d=d), a)
                    a = None
            if a and a.key and not a.air:
                add(a.key, abs(a.x - x0) / self.walk_speed(x0, y0, d), dict(kind="walk", d=d), a)
            if not a or a.air or not a.key:   # (a ledge or a wall: walking further may fall somewhere)
                for rel in (CELL, 2 * CELL, 3 * CELL, 5 * CELL, None):
                    a2 = self.fly(x0, y0, d, release=rel, start="walk", H=H, max_t=self.fall_t(y0))
                    if a2 and a2.key and a2.air:
                        add(a2.key, a2.t + 0.05, dict(kind="fall", d=d, release=rel), a2)
        if not n["low"] and n["water"]:   # (in water: strokes, then the air jump once out)
            for jumps in ((1, 2) if m.air_jumps >= 1 else (1,)):
                for d in (-1, 0, 1):
                    for rel in ((0,) if d == 0 else (CELL, 3 * CELL, None)):
                        for k in (0, 1, 2, 4, 7):
                            a = self.fly(x0, y0, d, release=rel, jumps=jumps, start="jump", strokes=k)
                            if a and a.key:
                                add(a.key, a.t + 0.15 * k + 0.5 * jumps,
                                    dict(kind="swim", d=d, release=rel, strokes=k, jumps=jumps), a)
                            if jumps == 2 and m.rise2_full > m.rise2 and (not (a and a.key) or a.y >= y0 - 1):
                                # (out of the water the air jump held to its top: Chapter 1 room 34's full pool B
                                # tops 1725.7 short, 1716.3 held, under the 1728 ledge into room 35)
                                a = self.fly(x0, y0, d, release=rel, jumps=2, start="jump", strokes=k, full=True)
                                if a and a.key:
                                    add(a.key, a.t + 0.15 * k + 1.02,
                                        dict(kind="swim", d=d, release=rel, strokes=k, jumps=2, full=True), a)
        elif not n["low"]:
            for jumps in ((1, 2) if m.air_jumps >= 1 else (1,)):
                for d in (-1, 0, 1):
                    for rel in ((0,) if d == 0 else (8, CELL, 2 * CELL, 3 * CELL, 4 * CELL, 6 * CELL, None)):
                        a = self.fly(x0, y0, d, release=rel, jumps=jumps, start="jump")
                        bonk = self.bonked
                        if a and a.key:
                            add(a.key, a.t + 0.5 * jumps, dict(kind="jump", d=d, release=rel, jumps=jumps), a)
                        if (m.rise_full > m.rise or jumps == 2 and m.rise2_full > m.rise2) and (
                                not (a and a.key) or a.y >= y0 - 1 and self._spot_above(x0, a.x, d, y0, jumps)):
                            # (nothing the short hold reaches, a climb with no room, or back down no higher than the
                            # take-off under a stand spot the held jump may reach (room 41's 96 px ledge: the short
                            # x2 tops 0.1 px under it): A held to the tops)
                            a = self.fly(x0, y0, d, release=rel, jumps=jumps, start="jump", full=True)
                            bonk = bonk or self.bonked
                            if a and a.key:
                                add(a.key, a.t + 0.5 * jumps + 0.02,
                                    dict(kind="jump", d=d, release=rel, jumps=jumps, full=True), a)
                        if jumps == 2 and d and bonk:   # (the air jump hit a ceiling: pressed later, falling, it stays up longer)
                            for late in LATE_AIR:
                                a = self.fly(x0, y0, d, release=rel, jumps=2, start="jump", full=True, late=late)
                                if a and a.key:
                                    add(a.key, a.t + 1.04,
                                        dict(kind="jump", d=d, release=rel, jumps=2, full=True, late=late), a)
            if m.dive and m.air_jumps >= 1:   # (jump, air jump, dive kick at its top)
                for d in (-1, 0, 1):
                    for rel in ((0,) if d == 0 else (CELL, 3 * CELL)):
                        for dv in (-1, 1):
                            a = self.fly(x0, y0, d, release=rel, jumps=2, start="jump", dive=dv)
                            if a and a.key:
                                add(a.key, a.t + 1.2, dict(kind="dive", d=d, release=rel, jumps=2, dive=dv), a)
        if n["oneway"]:
            a = self.fly(x0, y0, 0, start="drop", max_t=self.fall_t(y0))
            if a and a.key:
                add(a.key, a.t + 0.1, dict(kind="drop"), a)
        for dest, w in self.warp_edges.get(key, ()):
            add(dest, 1.5, dict(kind="warp", warp=w, auto=w.get("tag") == "AUTO"))
        res = [(k, c, mv) for k, (c, mv) in out.items()]
        self.cache[key] = res
        return res

    def _spot_above(self, x0, x1, d, y0, jumps):
        """A stand spot above the take-off y0 (8 px up to the held jump's reach) in the columns from x0 to x1 and
        3 cells on in direction d (the held jump flies longer)."""
        m = self.m
        reach = max(m.rise, m.rise_full) + (max(m.rise2, m.rise2_full) if jumps >= 2 else 0.0) + 8
        a, b = sorted((cell(x0), cell(x1)))
        a, b = (a - 3, b) if d < 0 else (a, b + 3) if d > 0 else (a, b)
        return any(y0 - reach <= o["y"] < y0 - 8 for cx in range(a, b + 1) for o in self.cols.get(cx, ()))

    # -- moves that keep failing
    FAIL_KINDS =("jump", "fall", "swim", "dive", "drop")
    FAIL_COST = 5.0   # (s added to the move per miss)
    FAIL_BAN = 2      # (misses after which the move is left out of every plan)
    FAIL_FORGET = 90.0   # (s after its last miss a left-out move is planned again, still dearer: edges() keeps one
    #                      move per destination, so a ban cuts the link a -> b; no ban lasts for good [review])

    def fail_move(self, a, b, mv, now=None):
        """One more miss of the air move a -> b (Nav.goto: landed elsewhere). Each miss makes it dearer to plan; after
        FAIL_BAN it is out [game 2026-12-06 GC3: the same "jump x2 L release 64 px" landed short in a spike pit 12
        times in a row, 30 HP each, until the death]. Walks are not counted (an enemy in the way stalls them).
        Returns the misses so far, or 0 for a move that is not counted."""
        if mv["kind"] not in self.FAIL_KINDS:
            return 0
        k = (a, b, fmt_move(mv))
        n = self.fails.get(k, (0, 0.0))[0] + 1
        self.fails[k] = (n, time.monotonic() if now is None else now)
        rk = ("climb", a[1], b[1], a[0] // 4, (b[0] > a[0]) - (b[0] < a[0]), mv["kind"])   # (the same climb tried in other variants from the same
        #   band counts too: 6 different jumps all landed back on the floor [game GC3 2026-12-07])
        rn = self.fails.get(rk, (0, 0.0))[0] + 1
        self.fails[rk] = (rn, time.monotonic() if now is None else now)
        return max(n, rn)

    def fail_cost(self, a, b, c, mv, now=None):
        """The cost of move a -> b with its misses, or None while it is out (FAIL_BAN misses, the last one less than
        FAIL_FORGET s ago)."""
        if mv["kind"] not in self.FAIL_KINDS:
            return c
        n, t = self.fails.get((a, b, fmt_move(mv)), (0, 0.0))
        rn, rt = self.fails.get(("climb", a[1], b[1], a[0] // 4, (b[0] > a[0]) - (b[0] < a[0]), mv["kind"]), (0, 0.0))
        if rn > n:
            n, t = rn, rt
        if n >= self.FAIL_BAN and (time.monotonic() if now is None else now) - t < self.FAIL_FORGET:
            return None
        return c + self.FAIL_COST * n

    # -- search
    def plan(self, start, goal, target=None, limit=40000, seconds=30.0):
        """A* from stand spot start to the first spot where goal(node) is true. target (x, y) gives the heuristic
        (|dx| / walk speed; none with warps). Returns [(from, to, cost, move)] or None, and the spots expanded."""
        if start not in self.nodes:
            return None, 0
        spd = max(self.m.walk, self.m.slide_speed if self.m.slide else 0)

        def h(k):
            if target is None or self.warps:
                return 0.0
            return abs(self.nodes[k]["x"] - target[0]) / spd
        t_end = time.monotonic() + seconds
        openq, came, cost, seen, n = [(h(start), 0, start)], {start: None}, {start: 0.0}, set(), 0
        tie = 0
        while openq:
            _, _, k = heapq.heappop(openq)
            if k in seen:
                continue
            seen.add(k)
            n += 1
            if goal(self.nodes[k]):
                path = []
                while came[k]:
                    prev, c, mv = came[k]
                    path.append((prev, k, c, mv))
                    k = prev
                return path[::-1], n
            if n > limit or time.monotonic() > t_end:
                return None, n
            for dest, c, mv in self.edges(k):
                if self.fails:
                    c = self.fail_cost(k, dest, c, mv)
                    if c is None:
                        continue
                nc = cost[k] + c
                if nc < cost.get(dest, 1e18):
                    cost[dest], came[dest] = nc, (k, c, mv)
                    tie += 1
                    heapq.heappush(openq, (nc + h(dest), tie, dest))
        return None, n

    def reach(self, start, limit=3000):
        """Spots reachable from start (Dijkstra, at most limit expanded): {key: cost}."""
        openq, cost, seen = [(0.0, start)], {start: 0.0}, set()
        while openq and len(seen) < limit:
            c, k = heapq.heappop(openq)
            if k in seen:
                continue
            seen.add(k)
            for dest, cc, mv in self.edges(k):
                if self.fails:
                    cc = self.fail_cost(k, dest, cc, mv)
                    if cc is None:
                        continue
                if c + cc < cost.get(dest, 1e18):
                    cost[dest] = c + cc
                    heapq.heappush(openq, (c + cc, dest))
        return {k: cost[k] for k in seen}

    def rooms(self):
        """{room: spot count} and the room links {(a, b)} found from the moves out of spots at room edges."""
        count, links = {}, set()
        for k, n in self.nodes.items():
            count[n["room"]] = count.get(n["room"], 0) + 1
        for k, n in self.nodes.items():
            for cx in (k[0] - 1, k[0] + 1):
                for o in self.cols.get(cx, ()):
                    if o["room"] != n["room"] and abs(o["y"] - n["y"]) <= 16:
                        links.add(tuple(sorted((n["room"], o["room"]))))
        for a, lst in self.warp_edges.items():
            for b, w in lst:
                links.add(tuple(sorted((self.nodes[a]["room"], self.nodes[b]["room"]))) + ("mirror",))
        return count, links


def warps_from_level(path):
    """warpMirror gimmicks of a level JSON: end a = its own spot, end b = words 0/1, mode = word 2 (1 only end a is
    entered, 2 both, 3+ acts as 0 [code 823ADF68]; 0 treated as one way [guess]), tag = word 3 (HIDE, AUTO, DOOR,
    SWON; the proxy's gimmick_tags). Positions are world px [data: in 5 levels both ends sit on floors as px, as halves
    neither; not game-checked]."""
    try:
        p = json.load(open(path, encoding="utf-8"))
    except (OSError, ValueError):
        return []
    out = []
    for gm in (p.get("normal") or {}).get("gimmicks", []):
        if str(gm.get("name") or "").lstrip("+") != "warpMirror":
            continue
        try:
            w = [int(gm["params"][i:i + 8], 16) for i in range(0, 24, 8)]
            tag = TAGS.get(int(gm["params"][24:32], 16), "") if len(gm["params"]) >= 32 else ""
            x, y = hs_stage.gimmick_px(gm)
            out.append(dict(i=len(out), a=(float(x), float(y)), b=(float(w[0]), float(w[1])),
                            mode=w[2] if w[2] < 3 else 0, tag=tag, src="level"))
        except (KeyError, ValueError, TypeError):
            continue
    return out


def fmt_move(mv):
    k = mv["kind"]
    if k in ("walk", "slide", "fall"):
        s = "%s %s" % (k, "R" if mv["d"] > 0 else "L")
        if k == "fall":
            s += " release %s" % ("-" if mv["release"] is None else "%d px" % mv["release"])
        return s
    rel = lambda: "-" if mv["release"] is None else "%d px" % mv["release"]
    side = lambda v: {1: "R", -1: "L", 0: "up"}[v]
    if k == "jump":
        return "jump%s%s %s release %s%s" % (" x2" if mv["jumps"] == 2 else "", " full" if mv.get("full") else "",
                                             side(mv["d"]), rel(),
                                             (", air jump %d px into the fall" % mv["late"]) if mv.get("late") else "")
    if k == "swim":
        return "swim %s release %s, %d more strokes%s" % (side(mv["d"]), rel(), mv["strokes"],
                                                          ", air jump" if mv["jumps"] == 2 else "")
    if k == "dive":
        return "jump x2 %s release %s, dive kick %s" % (side(mv["d"]), rel(), {1: "R", -1: "L", 0: "down"}[mv["dive"]])
    if k == "warp":
        w = mv["warp"]
        return "warp mirror%s%s (%d,%d) -> (%d,%d)" % (" %d" % w["i"] if "i" in w else "",
                                                        " [%s]" % w["tag"] if w.get("tag") else "", *(w["a"] + w["b"]))
    if k == "break":
        return "break wall W%d, then %s" % (mv["wall"], fmt_move(mv["then"]))
    if k == "ride":   # (hs_ride: a moving floor)
        return "ride F%d %s->%s" % (mv["mover"], mv["board"], mv["off"])
    return k


def merge(path):
    """Consecutive walks (or slides) in one direction become one segment: [(kind, dest key, move, [steps])]."""
    out = []
    for prev, k, c, mv in path:
        if out and mv["kind"] in ("walk", "slide") and out[-1][0] == mv["kind"] and out[-1][2]["d"] == mv["d"]:
            out[-1] = (mv["kind"], k, mv, out[-1][3] + [(prev, k, c, mv)])
        else:
            out.append((mv["kind"], k, mv, [(prev, k, c, mv)]))
    return out


# ----------------------------------------------------------------------------------------------- threats
class Threats:
    """Damaging boxes not owned by a player, with a speed from the previous frame (matched by owner + flags)."""

    def __init__(self):
        self.prev = {}

    def update(self, fr, now):
        cur, out = {}, []
        for r in fr["records"]:
            if str(r.get("who", "-")).startswith("P"):
                continue
            if not (r["role"] == "attack" or (r["role"] == "hurt" and r["flags"] & 1)):
                continue
            b = r["box"]
            c = ((b[0] + b[2]) / 2, (b[1] + b[3]) / 2)
            key = (r["owner"], r["flags"])
            vx = vy = 0.0
            best = None
            for pt, pc in self.prev.get(key, ()):
                dd = math.hypot(c[0] - pc[0], c[1] - pc[1])
                if dd < 96 and now > pt and (best is None or dd < best[0]):
                    best = (dd, pt, pc)
            if best:
                vx, vy = (c[0] - best[2][0]) / (now - best[1]), (c[1] - best[2][1]) / (now - best[1])
            cur.setdefault(key, []).append((now, c))
            out.append(dict(box=tuple(b), vx=vx, vy=vy, who=r.get("who", "-"), flags=r["flags"]))
        self.prev = cur
        return out


def first_hit(pbox, threats, horizon=0.6, dt=1 / 30.0, blocked=None):
    """Seconds until a threat's box (moving at its speed) overlaps pbox(t) (None: never in the horizon)."""
    for i in range(int(horizon / dt) + 1):
        t = i * dt
        pb = pbox(t)
        if pb is None:
            continue
        for th in threats:
            b = th["box"]
            tb = (b[0] + th["vx"] * t, b[1] + th["vy"] * t, b[2] + th["vx"] * t, b[3] + th["vy"] * t)
            if hs.overlaps(pb, tb) and not (blocked and blocked(th, tb)):
                return t
    return None


OPTIONS = ("go", "stop", "crouch", "guard", "jump", "hop", "backdash", "slide", "dive")


def air_height(m, t, jumps=1):
    """Height above the start after t s of a jump (A held), with the air jump at the top when jumps == 2."""
    ta = m.v0 / m.gravity
    if jumps < 2 or t <= ta:
        return max(0.0, m.v0 * t - m.gravity * t * t / 2)
    u = t - ta
    return max(0.0, m.rise + m.v1 * u - m.gravity * u * u / 2)


def choose(hb, x, y, face, d, threats, m, nm=None, horizon=0.6, skip=()):
    """The dodge for player hurt box hb at feet (x, y) facing face, walking d (0: standing): None when the current
    course is safe, else the first safe option of OPTIONS (or the one hit latest), as (option, seconds to the hit).
    hop: a jump toward the nearest threat with the air jump at the top (over it); dive: jump, air jump and a dive kick
    away from it (characters with the dive kick)."""
    if not threats or hb is None:
        return None
    w0, w1 = hb[0] - x, hb[2] - x
    near = min(threats, key=lambda th: abs((th["box"][0] + th["box"][2]) / 2 - x))
    toward = 1 if (near["box"][0] + near["box"][2]) / 2 >= x else -1

    def shifted(dx, dy=0.0, top=None):
        return (x + dx + w0, (y - top if top is not None else hb[1]) + dy, x + dx + w1, hb[3] + dy)
    walk = m.walk
    bd_v = m.backdash_dist / max(0.05, m.backdash_time)
    sl_v = m.slide_speed
    td = m.v0 / m.gravity + m.v1 / m.gravity   # (the top of the air jump: the dive starts)

    def dive_box(t):
        if t <= td:
            return shifted(0, -air_height(m, t, 2))
        u = t - td
        return shifted(-toward * m.dive_vx * u, -max(0.0, air_height(m, td, 2) - m.dive_vy * u))
    boxes = {
        "go": lambda t: shifted(d * walk * t),
        "stop": lambda t: shifted(0),
        "crouch": lambda t: shifted(0, top=m.crouch_h),
        "guard": lambda t: shifted(0),
        "jump": lambda t: shifted(d * walk * t, -air_height(m, t)),
        "hop": lambda t: shifted(toward * walk * t, -air_height(m, t, 2)),
        "backdash": lambda t: None if m.backdash_iframes and t < m.backdash_time else
        shifted(-face * bd_v * min(t, m.backdash_time)),
        "slide": lambda t: shifted(face * sl_v * min(t, m.slide_time), top=m.crouch_h),
        "dive": dive_box,
    }

    def guard_blocks(th, tb):   # (it comes from the side faced: judged where it is now)
        b = th["box"]
        return (b[0] + b[2]) / 2 > x if face > 0 else (b[0] + b[2]) / 2 < x
    cur = "go" if d else "stop"
    t0 = first_hit(boxes[cur], threats, horizon)
    if t0 is None:
        return None
    avail = [o for o in OPTIONS if (o != "go" or d) and (o != "guard" or m.guard) and (o != "slide" or m.slide)
             and (o != "backdash" or m.backdash) and (o not in ("hop", "dive") or m.air_jumps >= 1)
             and (o != "dive" or m.dive) and o not in skip]   # (skip: options proven useless here, Nav.dodge_off)
    if nm is not None:   # (no dodging into a pit or a hurting cell)
        ok = []
        for o in avail:
            if o == "jump" and nm.fly(x, y, d, release=None, start="jump", max_t=2.0) is None:
                continue
            if o == "hop" and nm.fly(x, y, toward, release=None, jumps=2, start="jump", max_t=2.5) is None:
                continue
            if o == "dive" and nm.fly(x, y, 0, release=0, jumps=2, start="jump", dive=-toward, max_t=2.5) is None:
                continue
            if o == "backdash" and (nm.ground(x - face * m.backdash_dist, y, 8, 8) is None or
                                    nm.hurts_at(x - face * m.backdash_dist, y, nm.H)):
                continue
            if o == "slide" and (nm.ground(x + face * sl_v * m.slide_time, y, 8, 8) is None or
                                 nm.hurts_at(x + face * sl_v * m.slide_time, y, nm.Hs)):
                continue
            ok.append(o)
        avail = ok
    best = None
    for o in avail:
        th = first_hit(boxes[o], threats, horizon, blocked=guard_blocks if o == "guard" else None)
        if th is None:
            return o, t0
        if best is None or th > best[1]:
            best = (o, th)
    return (best[0] if best else "stop"), t0


# ---------------------------------------------------------------------------------------------------- driver
PUSH_HOLD, PUSH_MAX = 3.0, 4   # (Nav.push_through: s an enemy is not a blocker once walked into; tries per enemy)


class Nav:
    """Drives the pad along planned routes with an hodsense.Actor (sense, pad, sleep/now injectable)."""

    def __init__(self, act, nm, react=True, hits_fail=False, replans=6, log=print, auto_hop=True):
        self.a, self.nm, self.m = act, nm, nm.m
        self.react, self.hits_fail, self.replans, self.log = react, hits_fail, replans, log
        self.auto_hop = auto_hop   # (a walk with an enemy standing in the way hops over it)
        # (push_through, play --no-fight with setup keep_alive: an enemy no jump clears is walked through, the hit
        # taken; enemies don't stop the player's body [GTC 3 batch 2 2026-12-09: Slogra / a DLC copy at x 1281-1741
        # ended every walk-through past room 5 with "no jump clears"]; per enemy at most PUSH_MAX times a walk)
        self.push_through, self.pushed = False, {}
        self.wall_state = self.live_wall_state   # (i -> {broken, hits} or None; the selftest swaps in its own)
        self.states = []   # (player states seen by air_move: the dive kick's 22, the bounce's 11)
        self.threats = Threats()
        self.hits, self.hp0, self.hp = 0, None, None
        self.dodges = []
        self.frame = None
        self.last_threats = []
        self.moves = []   # (the moves played, as fmt_move text)
        self.tracks = {}   # (enemy handle -> [(time, x)] over the last 0.5 s, filled by tick)
        self.shapes = {}   # (enemy handle -> [(time, keep-clear box, hurt box)] relative to its x, y, last 1 s)

    class Event(Exception):
        pass

    # -- one tick: hold, sleep, read; hits and death; threats
    def tick(self, btns, react=None):
        self.a.pad.hold(btns)
        self.a.sleep(self.a.tick)
        fr = self.a.sn.frame(tries=1)
        self.frame = fr
        me = self.a.me(fr)
        if not me or not hs.fin(me["x"], me["y"]):
            raise Nav.Event("player %d not found" % self.a.player)
        if hs.fin(me["hp"]):
            if self.hp is not None and me["hp"] < self.hp - 0.01:
                self.hits += 1
                self.log("  hit: hp %.0f -> %.0f at x=%.0f y=%.0f" % (self.hp, me["hp"], me["x"], me["y"]))
                if self.hits_fail:
                    raise Nav.Event("hit (hp %.0f -> %.0f) at x=%.0f y=%.0f" % (self.hp, me["hp"], me["x"], me["y"]))
            if me["hp"] <= 0:
                raise Nav.Event("died at x=%.0f y=%.0f" % (me["x"], me["y"]))
            self.hp = me["hp"]
            if self.hp0 is None:
                self.hp0 = me["hp"]
        now = self.a.now()
        for e in fr["entities"]:   # (enemy speed from its own positions: the +0x80 field is not game-checked)
            if e["kind"] == "E" and hs.fin(e["x"]):
                tr = self.tracks.setdefault(e["handle"], [])
                tr.append((now, e["x"]))
                while tr and now - tr[0][0] > 0.5:
                    tr.pop(0)
                kb, hb = self.keep_clear(e, hist=False), hs.hurt_box(e)[0]
                if kb and hb and hs.fin(e["y"]):
                    rel = lambda b: (b[0] - e["x"], b[1] - e["y"], b[2] - e["x"], b[3] - e["y"])
                    sh = self.shapes.setdefault(e["handle"], [])
                    sh.append((now, rel(kb), rel(hb)))
                    while sh and now - sh[0][0] > 1.0:
                        sh.pop(0)
        th = self.threats.update(fr, now)
        self.last_threats = th
        # (react=True only turns a wait's dodging back on where dodging is on at all: with --no-react the settle() before
        # a move and between routes still dodged [game: combined_solo_3 A-taken 2026-12-22, "1 dodges"])
        if self.react and react is not False and th:
            hb, _ = hs.hurt_box(me)
            d = (1 if "R" in btns else -1 if "L" in btns else 0)
            pick = choose(hb, me["x"], me["y"], me["face"], d, th, self.m, self.nm, skip=self.dodge_off())
            if pick:
                self.dodge(pick[0], me, th, pick[1], d)
                raise Nav.Event("dodged")
        return me

    def me(self):
        return self.a.me()

    def landed_on_object(self, me):
        """An air move has landed on a moving object the map's cells do not show (hs_ride: a swinging floor, whose
        feet never stay put). Plain Nav: never."""
        return False

    def settle(self, limit=1.5, react=False):
        """Wait until the feet stay put on a floor (3 reads); returns the player."""
        t0, same, last = self.a.now(), 0, None
        me = None
        while self.a.now() - t0 < limit:
            me = self.tick([], react=react)
            if last is not None and abs(me["y"] - last[1]) < 0.25 and self.nm.carry_at(me["x"], me["y"]):
                return me   # (a wheel floor never lets the feet rest: waiting here is drifting into its spikes)
            if last is not None and abs(me["y"] - last[1]) < 0.25 and abs(me["x"] - last[0]) < 0.25:
                same += 1
                if same >= 3 and self.nm.ground(me["x"], me["y"], 2, 2):
                    return me
            else:
                same = 0
            last = (me["x"], me["y"])
        return me

    # -- dodges
    # In-place dodges that keep failing (live F4R 2026-12-07, a Ryukotsuki clone: Soma "guard"ed at x 1082 again and
    # again - his RB guard needs a guard-kind guardian soul equipped (OVERRIDES[1]), the default loadout has none - and
    # took 6 hits / 303 HP in 23 s without a step back). A guard dodge with a hit inside it turns the guard off for the
    # rest of the run (on the NavMap, which outlives each Nav); IN_PLACE_HITS hits within IN_PLACE_S during in-place
    # dodges (stop, guard, crouch) turn those off for IN_PLACE_OFF s, so the next dodge moves (backdash, jump, hop...).
    IN_PLACE = ("stop", "guard", "crouch")
    IN_PLACE_HITS, IN_PLACE_S, IN_PLACE_OFF = 2, 3.0, 3.0

    def dodge_off(self):
        """The dodge options switched off now (proven useless here)."""
        off = getattr(self.nm, "dodge_off_until", {})
        now = self.a.now()
        return tuple(o for o, t in off.items() if t > now)

    def _dodge_result(self, opt, hits0, me):
        if self.hits <= hits0 or opt not in self.IN_PLACE:
            return
        off = self.nm.__dict__.setdefault("dodge_off_until", {})
        now = self.a.now()
        if opt == "guard" and off.get("guard", 0) < 1e18:
            off["guard"] = 1e18
            self.log("  dodge: the guard took a hit at x=%.0f: no guard dodges from now on (%s)" % (
                me["x"], self.m.tag.get("guard", "")))
        hl = self.nm.__dict__.setdefault("in_place_hits", [])
        hl.append(now)
        del hl[:-10]
        recent = [t for t in hl if now - t <= self.IN_PLACE_S]
        if len(recent) >= self.IN_PLACE_HITS:
            for o in self.IN_PLACE:
                off[o] = max(off.get(o, 0), now + self.IN_PLACE_OFF)
            hl[:] = []
            self.log("  dodge: %d hits in %.0f s dodging in place at x=%.0f: the next dodges move away (%.0f s)" % (
                len(recent), self.IN_PLACE_S, me["x"], self.IN_PLACE_OFF))

    def dodge(self, opt, me, threats, t_hit, d=0):
        hits0 = self.hits
        try:
            self._dodge(opt, me, threats, t_hit, d)
        finally:
            self._dodge_result(opt, hits0, me)

    def _dodge(self, opt, me, threats, t_hit, d=0):
        m = self.m
        self.dodges.append(opt)
        self.log("  dodge: %s (a hit in %.2f s at x=%.0f)" % (opt, t_hit, me["x"]))
        src = min(threats, key=lambda th: abs((th["box"][0] + th["box"][2]) / 2 - me["x"]))
        toward = 1 if (src["box"][0] + src["box"][2]) / 2 >= me["x"] else -1
        if opt in ("stop", "go"):   # (go: nothing safer was found; stopping keeps the next plan honest)
            for _ in range(int(0.25 / self.a.tick)):
                self.tick([], react=False)
        elif opt == "crouch":
            self.hold_while(["D"], 0.8)
        elif opt == "guard":
            if me["face"] != toward:
                self.tick(["R" if toward > 0 else "L"], react=False)
            self.hold_while(guard_buttons(m), 1.0)
        elif opt == "jump":
            self.jump_now(d)
        elif opt == "hop":
            self.air_move(dict(kind="jump", d=toward, release=None, jumps=2), me)
        elif opt == "dive":
            self.air_move(dict(kind="dive", d=0, release=0, jumps=2, dive=-toward), me)
        elif opt == "backdash":
            self.tap([m.backdash], 0.1)
            self.wait(m.backdash_time + 0.1)
        elif opt == "slide":
            self.tap(["D"], 0.05)
            self.tap(["D", "A"], 0.1)
            self.wait(m.slide_time + 0.1)

    def hold_while(self, btns, limit):
        """Hold btns while standing still would still be hit (at most limit s)."""
        t0 = self.a.now()
        while self.a.now() - t0 < limit:
            me = self.tick(btns, react=False)
            m = self.m   # (the standing box, not the crouched one the game shows now)
            hb = (me["x"] - m.half_w, me["y"] - m.height, me["x"] + m.half_w, me["y"] - 1)
            if first_hit(lambda t: hb, self.last_threats, 0.4) is None and self.a.now() - t0 > 0.15:
                break
        self.a.pad.hold([])

    def tap(self, btns, s):
        t0 = self.a.now()
        while self.a.now() - t0 < s:
            self.tick(btns, react=False)
        self.a.pad.hold([])

    def wait(self, s):
        t0 = self.a.now()
        while self.a.now() - t0 < s:
            self.tick([], react=False)

    def jump_now(self, d):
        t0 = self.a.now()
        dirb = ["R"] if d > 0 else ["L"] if d < 0 else []
        while self.a.now() - t0 < hs.JUMP_HOLD:
            self.tick(dirb + ["A"], react=False)
        self.land(dirb, 2.0)

    def vx_of(self, e):
        """Enemy e's speed in px/s from the positions tick has seen (at least 0.15 s of them), else 0."""
        tr = self.tracks.get(e["handle"]) or []
        if len(tr) >= 2 and tr[-1][0] - tr[0][0] >= 0.15:
            v = (tr[-1][1] - tr[0][1]) / (tr[-1][0] - tr[0][0])
            return v if abs(v) < 400 else 0.0
        return 0.0

    def live(self, handle):
        """The live enemy with this handle in the last frame read, or None."""
        fr = self.frame
        e = next((x for x in fr["entities"] if x["handle"] == handle), None) if fr else None
        return e if e and e["kind"] == "E" and hs.fin(e["hp"]) and e["hp"] > 0 else None

    def ready(self, me, limit=1.0):
        """Wait out a landing (states 17-20) or a dive kick (22) before a jump: a Jump pressed then is dropped [game:
        nav_gamecheck 2026-12-06 NC11, a second divekick right after the first saw only state 20]."""
        t0 = self.a.now()
        while me["state"] in LANDING_STATES and self.a.now() - t0 < limit:
            me = self.tick([], react=False)
        return me

    def keep_clear(self, e, hist=True, margin=0.0, which=1):
        """The box to keep clear of: enemy e's hurt box joined with its damaging boxes (a zombie's reach is wider than
        its hurt box [game: nav_gamecheck ND1, hit while walking up to 24 px from the hurt box]). hist: joined with
        every shape it showed over the last 1 s, placed where it stands now (one read is one animation frame: a
        hop planned on a narrow frame was hit by a wider one [game: nav_gamecheck 2026-12-06 ND1, hit at y=701
        coming down behind it]). margin: px added on the sides and the top. which 2: its hurt box alone (what a
        kick must touch), with the same history."""
        if which == 2:
            b = hs.hurt_box(e)[0]
            bs = [b] if b else []
        else:
            bs = [b for b in [hs.hurt_box(e)[0]] + list(hs.attack_boxes(e)) if b and
                  abs((b[0] + b[2]) / 2 - e["x"]) < 96 and abs((b[1] + b[3]) / 2 - e["y"]) < 128]   # (its own
            #                                                    body: no shot far away, no parked record)
        if hist and hs.fin(e["x"], e["y"]):
            bs += [(r[0] + e["x"], r[1] + e["y"], r[2] + e["x"], r[3] + e["y"]) for r in
                   (s[which] for s in self.shapes.get(e["handle"], []))]
        if not bs:
            return None
        return (min(b[0] for b in bs) - margin, min(b[1] for b in bs) - margin, max(b[2] for b in bs) + margin,
                max(b[3] for b in bs))

    def hop_from(self, x, y, e, d, vx):
        """('ok', jumps) when a jump from (x, y) now clears enemy e (moving at vx) and lands beyond it; ('touch', None)
        when every jump meets it (too close), ('short', None) when they land before it (too far)."""
        box = self.keep_clear(e, margin=HOP_MARGIN)
        if box is None:
            return "short", None
        far = box[2] if d > 0 else box[0]
        short = False
        for jumps in ((1, 2) if self.m.air_jumps >= 1 else (1,)):
            a = self.nm.fly(x, y, d, release=None, jumps=jumps, start="jump", avoid=(box, vx, 0.0))
            if a and a.key:
                if (a.x - (far + vx * a.t)) * d > self.nm.hw + 2:
                    return "ok", jumps
                short = True
        return ("short" if short else "touch"), None

    def dive_pick(self, me, vy, handle, dirs=(1, -1, 0), face=1):
        """The dive direction (1, -1, 0) whose kick, started now, meets enemy `handle`'s hurt box before the feet
        reach its floor; None when none does (yet). Flies the kick box (KICK_BOX) at the dive's speed after DIVE_LAG
        of falling (vy now, the held direction moving the body at the walk speed), the enemy's box (its shapes over
        the last 1 s) moving at its speed. Picks the hit with the widest side overlap. Chosen at the dive, not at the
        jump: an enemy that turns during the 0.9 s jump and air jump no longer slips under the kick [game:
        nav_gamecheck 2026-12-06 ND2, the zombie passed under a dive aimed at the jump]."""
        e = self.live(handle)
        if e is None:
            return None
        hb = self.keep_clear(e, which=2)
        if hb is None:
            return None
        m, vx, floor = self.m, self.vx_of(e), e["y"]
        best = None
        for f in dirs:
            k = KICK_BOX[1 if f else 0]
            if (f or face) < 0:   # (mirrored facing left; a straight kick faces the way the player does)
                k = (-k[2], k[1], -k[0], k[3])
            x = me["x"] + f * m.walk * DIVE_LAG
            y = me["y"] + vy * DIVE_LAG + m.gravity * DIVE_LAG ** 2 / 2
            if y >= floor:
                continue
            t, dt = 0.0, 1 / 120.0
            while y + t * m.dive_vy < floor + 1 and t < 1.0:
                px, py = x + f * m.dive_vx * t, y + m.dive_vy * t
                sh = vx * (DIVE_LAG + t)
                ox = min(px + k[2], hb[2] + sh) - max(px + k[0], hb[0] + sh)
                oy = min(py + k[3], hb[3]) - max(py + k[1], hb[1])
                if ox >= 3 and oy >= 2:
                    depth = min(ox, 12.0)   # (the side overlap at first touch: room for a read that is off)
                    if best is None or depth > best[1]:
                        best = (f, depth)
                    break
                t += dt
        return best[0] if best else None

    def time_to(self, handle, d, judge, limit=15.0):
        """Stand, step toward (d) or step away until judge(player, enemy, its speed) says 'go'; judge answers 'go',
        'closer' or 'back'. 'closer' waits instead of walking when the enemy is coming at the player. Returns
        (player, enemy, speed, extra) or (None, why, 0, None)."""
        t0, btns, verdict, goes = self.a.now(), [], None, 0
        toward, away = ["R" if d > 0 else "L"], ["L" if d > 0 else "R"]
        while self.a.now() - t0 < limit:
            me = self.tick(btns, react=False)
            e = self.live(handle)
            if e is None:
                self.a.pad.hold([])
                return None, "the enemy is gone", 0.0, None
            vx = self.vx_of(e)
            if self.a.now() - t0 < 0.2:   # (a speed first)
                btns = []
                continue
            verdict, extra = judge(me, e, vx)
            goes = goes + 1 if verdict == "go" else 0
            if goes >= 2:   # (two reads in a row: one read can miss its attack boxes)
                self.a.pad.hold([])
                return me, e, vx, extra
            if verdict == "go":
                btns = []
                continue
            coming = vx * d < -10.0
            far = abs(e["x"] - me["x"]) > 160   # (far off: walk up even while it comes)
            btns = away if verdict == "back" else [] if coming and not far else toward
        self.a.pad.hold([])
        return None, "no moment to go in %.0f s (last: %s)" % (limit, verdict), 0.0, None

    def air_move(self, mv, me, limit=5.0, chain=0, pick=None):
        """Play a jump, swim or dive move as the planner flies it: A held (in water: a stroke tap), more strokes at
        each top while in water, the air jump at the top once out of the water, the dive kick (Down held + A, with
        the dive's direction) at the top of the air jump. chain: after a dive kick bounces (state 11 rising after
        22), air jump and dive again, that many times. pick(player, vy): each dive's direction (-1, 0, 1), asked from
        the top of the air jump on, every read while falling, until it gives one (None: not yet); within 28 px of
        the start height the move's own direction is taken. Stops on landing; returns the player."""
        nm, m = self.nm, self.m
        me = self.ready(me)
        x0, ystart = me["x"], me["y"]
        dirb = ["R"] if mv["d"] > 0 else ["L"] if mv["d"] < 0 else []
        strokes, air = mv.get("strokes", 0), mv.get("jumps", 1) >= 2
        dive = mv.get("dive")
        t0 = self.a.now()
        a_until = t0 + (0.08 if nm.in_water(me["x"], me["y"]) else self.nm.m.v0f / self.nm.m.gravity if mv.get("full") else hs.JUMP_HOLD)
        next_ok, air_done, diving, last_y = a_until + 0.05, False, None, me["y"]   # (A must be up for a tick before the air jump's press, a full hold too)
        seen22 = False
        tr = self._trace_begin(mv, me)
        self.airborne = True   # (a PlayNav hook that wants to engage an enemy waits for the landing [GC3 2026-12-07 trace])
        try:
            return self._air_loop(mv, me, limit, chain, pick, t0, a_until, next_ok, air_done, diving, last_y, seen22, tr,
                                  dirb, strokes, air, dive, x0, ystart)
        finally:
            self.airborne = False

    def _air_loop(self, mv, me, limit, chain, pick, t0, a_until, next_ok, air_done, diving, last_y, seen22, tr,
                  dirb, strokes, air, dive, x0, ystart):
        nm = self.nm
        top, late = ystart, mv.get("late", 0.0)
        while self.a.now() - t0 < limit:
            now = self.a.now()
            top = min(top, me["y"])
            moving = dirb and (mv.get("release") is None or abs(me["x"] - x0) < mv["release"] - 0.5)
            btns = list(dirb) if moving else []
            inw = nm.in_water(me["x"], me["y"])
            if diving is not None:
                btns = ["D"] + (["R"] if dive > 0 else ["L"] if dive < 0 else [])
                if TICK * 1.5 <= now - diving < 0.1:   # (Down held first, then Jump pressed with it)
                    btns.append("A")
                if me["state"] == 22:
                    seen22 = True
                if seen22 and me["state"] == 11 and me["y"] < last_y and chain > 0:   # (bounced: again)
                    chain -= 1
                    diving, air_done, air, seen22 = None, True, False, False   # (this press is the air jump)
                    a_until, next_ok = now + 0.12, now + 0.2
                    btns = []
            elif now < a_until:
                btns.append("A")
            elif now >= next_ok and me["y"] >= last_y - 0.01:   # (a top: the rise stopped)
                if inw and strokes > 0:
                    strokes, a_until, next_ok = strokes - 1, now + 0.08, now + 0.2
                    btns.append("A")
                elif air and not inw:
                    if me["y"] >= top + late - 0.01:   # (late: falling that far below the top first)
                        hold = nm.m.v1f / nm.m.gravity if mv.get("full") else AIR_HOLD   # (as the planner flies it)
                        air, air_done, a_until, next_ok = False, True, now + hold, now + hold + 0.08
                        btns.append("A")
                elif dive is not None and air_done and not inw:
                    f = pick(me, (me["y"] - last_y) / self.a.tick) if pick else dive
                    if f is None and me["y"] > ystart - 28:
                        f = dive   # (nothing met it from up high: the planned kick, for the record)
                    if f is not None:
                        dive, diving = f, now
                        btns = ["D"] + (["R"] if dive > 0 else ["L"] if dive < 0 else [])
            last_y = me["y"]
            try:
                me = self.tick(btns, react=False)
            except Nav.Event as ev:   # (a hit or death: the trace keeps the ticks up to it)
                if tr is not None:
                    self._trace_end(tr, t0, str(ev))
                raise
            self.states.append(me["state"])
            if tr is not None:
                tr["real"].append((round(self.a.now() - t0, 3), round(me["x"], 1), round(me["y"], 1), me["state"],
                                   "".join(b[0] for b in btns)))
            if now - t0 > 0.15 and (abs(me["y"] - last_y) < 0.25 and nm.ground(me["x"], me["y"], 1.5, 1.5) or
                                    self.landed_on_object(me)):
                break
        self.a.pad.hold([])
        if tr is not None:
            self._trace_end(tr, t0, "landed")
        return me

    def _trace_begin(self, mv, me):
        """The move's own record for TRACE_AIR (None when off): the take-off feet, the move, and the planner's arc
        for it (t, x, y, vy per 1/30 s) to read next to the real ticks."""
        global TRACE_MAX
        if not TRACE_AIR or TRACE_MAX <= 0:
            return None
        TRACE_MAX -= 1
        sim = []
        try:
            self.nm.rec = sim
            if mv.get("kind") in ("jump", "dive"):
                self.nm.fly(me["x"], me["y"], mv["d"], release=mv.get("release"), jumps=mv.get("jumps", 1),
                            dive=mv.get("dive"), full=mv.get("full", False), late=mv.get("late", 0.0))
        except Exception as ex:   # (a trace never breaks a move)
            sim.append(("err", str(ex)))
        finally:
            self.nm.rec = None
        return dict(at=round(self.a.now(), 2), mv=fmt_move(mv), x0=round(me["x"], 1), y0=round(me["y"], 1),
                    sim=sim, real=[])

    def _trace_end(self, tr, t0, why):
        tr["end"] = why
        real, sim = tr["real"], tr["sim"]
        try:
            tr["apex_real"] = min([r[2] for r in real] or [tr["y0"]])
            tr["apex_sim"] = min([r[2] for r in sim if len(r) == 4] or [tr["y0"]])
            self.log("  air trace: %s from x=%.0f y=%.0f: apex real %.0f vs planned %.0f (rise %.0f vs %.0f), %d ticks, "
                     "end %s" % (tr["mv"], tr["x0"], tr["y0"], tr["apex_real"], tr["apex_sim"],
                                 tr["y0"] - tr["apex_real"], tr["y0"] - tr["apex_sim"], len(real), why))
            with open(TRACE_AIR, "a", encoding="utf8") as f:
                f.write(json.dumps(tr) + chr(10))
        except Exception:
            pass

    def blocker(self, me, d, tx):
        """A live enemy whose hurt box stands in the walk's way (body rows, at most 40 px ahead) with the walk's
        target beyond it."""
        fr = self.frame
        if not fr:
            return None
        y0, y1 = me["y"] - self.nm.H, me["y"]
        for e in fr["entities"]:
            if e["kind"] != "E" or not hs.fin(e["hp"]) or e["hp"] <= 0:
                continue
            hb = hs.hurt_box(e)[0]
            if hb is None or hb[3] < y0 or hb[1] > y1:
                continue
            near, far = (hb[0], hb[2]) if d > 0 else (hb[2], hb[0])
            gap = (near - me["x"]) * d - self.nm.hw
            if -2 <= gap <= 40 and (tx - far) * d > 0:
                return e
        return None

    def hop_plan(self, x, y, e, d):
        """(start x, jumps) for a jump from the floor at y over enemy e (its hurt box moving at its speed) landing
        beyond it, starting where the player is or up to 6 half cells back; None when no such jump lands."""
        hb = self.keep_clear(e, margin=HOP_MARGIN)
        if hb is None:
            return None
        vx = self.vx_of(e)
        far = hb[2] if d > 0 else hb[0]
        for back in range(0, 7):
            sx = x - d * back * 8
            if back and (self.nm.ground(sx, y, 2, 2) is None or self.nm.side_hit(sx, y, -d, self.nm.H)):
                break
            for jumps in ((1, 2) if self.m.air_jumps >= 1 else (1,)):
                a = self.nm.fly(sx, y, d, release=None, jumps=jumps, start="jump", avoid=(hb, vx, 0.0))
                if a and a.key and (a.x - (far + vx * a.t)) * d > self.nm.hw + 2:
                    return sx, jumps
        return None

    def hop_over(self, e, d):
        """Hop over enemy e going d: (ok, player or why)."""
        me = self.settle(0.6)
        plan = self.hop_plan(me["x"], me["y"], e, d)
        if not plan:
            return False, "no jump clears %s(%s) from x=%.0f" % (e["tag"], e["name"], me["x"])
        sx, jumps = plan
        if abs(me["x"] - sx) > 3:
            hop, self.auto_hop = self.auto_hop, False
            try:
                ok, me = self.walk_to(sx, -d)
            finally:
                self.auto_hop = hop
            if not ok:
                return False, me
            me = self.settle(0.6)
        self.log("  hop over %s(%s) from x=%.0f (%s)" % (e["tag"], e["name"], me["x"], "air jump" if jumps == 2 else
                                                         "one jump"))
        me = self.air_move(dict(kind="jump", d=d, release=None, jumps=jumps), me)
        self.moves.append("hop %s" % ("R" if d > 0 else "L"))
        hb = hs.hurt_box(e)[0]
        far = hb[2] if d > 0 else hb[0]
        if (me["x"] - far) * d > 0:
            return True, me
        return False, "hop over %s landed at x=%.0f, short of x=%.0f" % (e["tag"], me["x"], far)

    def live_wall_state(self, i):
        """{broken, hits, state} of wall i read from the game's object (matched by its snapped spot), or None when
        no such object is in the entity table."""
        w = self.nm.wall(i)
        if not w:
            return None
        for lv in live_walls(self.a.sn):
            if lv["kind"] == w["kind"] and tuple(lv["spot"]) == tuple(w["spot"]):
                return lv
        return None

    def break_wall(self, i, d, max_swings=8):
        """Stand before breakable wall i (going d), face it and swing until it breaks. Without a live object to read,
        it is broken when the body walks into its box afterwards. Returns (ok, why)."""
        w = self.nm.wall(i)
        if not w:
            return False, "no wall W%d" % i
        if w["broken"]:
            return True, "wall W%d already broken" % i
        hb = w["hit"]
        near = hb[0] if d > 0 else hb[2]
        reach = hs.MOVES["x"][1][0]
        sx = near - d * (self.nm.hw + min(16.0, reach * 0.4))
        me = self.settle(0.6)
        if abs(me["x"] - sx) > 4:
            hop, self.auto_hop = self.auto_hop, False
            try:
                ok, me = self.walk_to(sx, 1 if sx > me["x"] else -1)
            finally:
                self.auto_hop = hop
            if not ok:
                return False, "to wall W%d: %s" % (i, me)
        if me["face"] != d:
            self.tap(["R" if d > 0 else "L"], 0.03)
        st, swings = self.wall_state(i), 0
        while swings < max_swings and not (st and st["broken"]):
            self.tap([self.m.attack], 0.1)
            self.wait(0.45)
            swings += 1
            st = self.wall_state(i)
            if st is None and swings >= WALL_HITS + 1:
                break
        if st is None:   # (no object to read: the box must let the body in now)
            ok, _ = self.walk_to(near + d * (self.nm.hw + 4), d, limit=1.5)
            if not ok:
                return False, "wall W%d: %d swings, still solid (no live object to read: walked into it)" % (i, swings)
            self.nm.open_wall(i)
            return True, "wall W%d: %d swings, passable now (no live object read: [inferred])" % (i, swings)
        if not st["broken"]:
            return False, "wall W%d: %d swings, not broken (hits left %s, state %s)" % (i, swings, st.get("hits"),
                                                                                          st.get("state"))
        self.nm.open_wall(i)
        return True, "wall W%d broken after %d swings (state %s)" % (i, swings, st.get("state"))

    def land(self, btns, limit):
        """Keep btns until the feet are on a floor again (at least 0.1 s in), at most limit s."""
        t0, last, same = self.a.now(), None, 0
        me = None
        while self.a.now() - t0 < limit:
            me = self.tick(btns, react=False)
            if self.a.now() - t0 > 0.1 and last is not None and abs(me["y"] - last) < 0.25 and \
                    self.nm.ground(me["x"], me["y"], 2, 2):
                same += 1
                if same >= 2:
                    break
            else:
                same = 0
            last = me["y"]
        self.a.pad.hold([])
        return me

    # -- moves
    def walk_to(self, tx, d, slide=False, limit=None):
        t0, last_x, last_t = self.a.now(), None, self.a.now()
        if limit is None:   # (half the model's slowest speed over the distance, plus 3 s: long merged walks fit)
            me = self.a.me()
            dist = abs(tx - me["x"]) if me else 0.0
            slow = 0.5 * min(self.m.walk, self.m.water_walk)
            if me and self.nm.carry_at(me["x"], me["y"]) == -d:   # (against a wheel floor's push)
                slow = min(slow, 0.8 * max(15.0, self.m.walk - CARRY_V))
            limit = dist / slow + 3.0
        dirb = "R" if d > 0 else "L"
        phase = 0.0
        while self.a.now() - t0 < limit:
            if slide:
                ph = (self.a.now() - t0 + phase) % 0.5
                # (a crouch frame first, as calibrate does: D+A straight after the walk press is a jump [game 19:55])
                btns = [dirb] if ph < 0.05 else ["D"] if ph < 0.12 else ["D", "A"] if ph < 0.22 else ["D"]
            else:
                btns = [dirb]
            me = self.tick(btns)
            if (me["x"] - tx) * d >= -3.0:
                self.a.pad.hold([])
                return True, me
            e = self.blocker(me, d, tx) if self.auto_hop and not slide else None
            if e is not None and self.a.now() - self.pushed.get(e["tag"], (0, -1e9))[1] < PUSH_HOLD:
                e = None   # (being walked through: --no-fight, see push_through)
            if e is not None:
                ok, res = self.hop_over(e, d)
                if not ok:
                    n = self.pushed.get(e["tag"], (0, 0.0))[0]
                    if not self.push_through or n >= PUSH_MAX or "no jump clears" not in str(res):
                        return False, res
                    self.pushed[e["tag"]] = (n + 1, self.a.now())
                    self.log("  %s; --no-fight walks through it (the hit is taken)" % res)
                    self.moves.append("through %s" % e["tag"])
                last_x, last_t = None, self.a.now()
                continue
            if last_x is None or abs(me["x"] - last_x) > 1.0:
                last_x, last_t = me["x"], self.a.now()
            elif self.a.now() - last_t > 1.2:
                self.a.pad.hold([])
                return False, "stuck at x=%.1f y=%.1f walking %s to x=%.0f" % (me["x"], me["y"], dirb, tx)
        self.a.pad.hold([])
        return False, "walk to x=%.0f timed out" % tx

    def run_move(self, kind, dest, mv, src=None):
        nm = self.nm
        dn = nm.nodes[dest]
        if kind == "break":
            w = nm.wall(mv["wall"])
            if w is None or w["broken"]:   # (broken earlier on this route: only the move)
                inner = mv["then"]
                return self.run_move(inner["kind"], dest, inner)
            here = self.settle(1.0, react=True)
            cx = (w["hit"][0] + w["hit"][2]) / 2 if w else here["x"]
            ok, why = self.break_wall(mv["wall"], 1 if cx >= here["x"] else -1)
            self.log("  " + why)
            if not ok:
                return False, why
            self.moves.append("break W%d" % mv["wall"])
            inner = mv["then"]
            return self.run_move(inner["kind"], dest, inner)
        if kind in ("walk", "slide"):
            ok, me = self.walk_to(dn["x"], mv["d"], slide=kind == "slide")
            if not ok:
                return False, me
        else:
            me = self.settle(1.0, react=True)
            here = nm.node_at(me["x"], me["y"])
            if src is not None and here is not None and src in nm.nodes and kind in ("jump", "fall", "swim", "dive") and                     nm.nodes[src]["y"] == here["y"]:
                here = nm.nodes[src]   # (take off from the planned spot, not the nearest one: a jump planned from
                #                        a safe column was started one column over, beside a hurt cell [GC3 2026-12-07])
            if here and abs(me["x"] - here["x"]) > (1.5 if here.get("danger") else 4) and kind in ("jump", "fall", "warp", "swim", "dive") and \
                    not (kind == "warp" and mv.get("auto")):
                d = 1 if here["x"] > me["x"] else -1
                ok, me = self.walk_to(here["x"], d)
                if not ok:
                    return False, me
                me = self.settle(0.6)
            x0 = me["x"]
            if kind in ("jump", "swim", "dive"):
                me = self.air_move(mv, me)
            elif kind == "fall":
                dirb = ["R"] if mv["d"] > 0 else ["L"]
                t0 = self.a.now()
                lim = 5.0 + max(0.0, dn["y"] - me["y"]) / self.m.fall_max   # (a deep fall: NavMap.fall_t)
                while self.a.now() - t0 < lim:
                    moving = mv["release"] is None or abs(me["x"] - x0) < mv["release"] - 0.5
                    last_y = me["y"]
                    me = self.tick(dirb if moving else [], react=False)
                    if self.a.now() - t0 > 0.15 and (abs(me["y"] - last_y) < 0.25 and self.nm.ground(
                            me["x"], me["y"], 1.5, 1.5) and (not moving or abs(me["y"] - dn["y"]) < 2) or
                            self.landed_on_object(me)):   # (a fall onto a swinging floor: its feet never stay put)
                        break
            elif kind == "drop":
                self.tap(["D"], 0.05)
                self.tap(["D", "A"], 0.12)
                me = self.land([], 3.0 + max(0.0, dn["y"] - me["y"]) / self.m.fall_max)
            elif kind == "warp":
                w = mv["warp"]
                if not mv.get("auto"):
                    self.tap([self.m.warp], 0.12)
                t0 = self.a.now()
                while self.a.now() - t0 < 3.0:   # (AUTO: standing in the zone is enough; step in when outside)
                    btns = []
                    if mv.get("auto") and abs(me["x"] - w["a"][0]) > 6 and self.a.now() - t0 < 1.5:
                        btns = ["R" if w["a"][0] > me["x"] else "L"]
                    me = self.tick(btns, react=False)
                    if math.hypot(me["x"] - w["b"][0], me["y"] - w["b"][1]) < 64:
                        break
            self.a.pad.hold([])
            me = self.settle(1.5)
        here = nm.node_at(me["x"], me["y"])
        if here and here["key"] == dest:
            return True, me
        if here and abs(here["key"][0] - dest[0]) <= 1 and here["key"][1] == dest[1]:
            return True, me   # (one column off on the same floor: the next walk takes it up)
        return False, "%s landed at x=%.0f y=%.0f (spot %s), planned %s" % (
            fmt_move(mv), me["x"], me["y"], here["key"] if here else "none", dest)

    def goto(self, goal, what, target=None, timeout=60.0, retarget=None):
        """Plan and drive to the first spot where goal(node) holds. retarget() gives (goal, target, what) anew each
        replan (a moving enemy). Returns (ok, why)."""
        t0 = self.a.now()
        misses, done_moves, why = 0, 0, ""
        try:
            while self.a.now() - t0 < timeout:
                if retarget:
                    goal, target, what = retarget()
                    if goal is None:
                        return False, what
                try:
                    me = self.settle(1.5, react=True)
                except Nav.Event as e:
                    if str(e) == "dodged":
                        continue
                    raise
                here = self.nm.node_at(me["x"], me["y"])
                if here is None:   # (on a floor with no stand spot, e.g. among spikes after a knock-back [game:
                    #                 act_gamecheck AC5, x=969]: walk to the nearest spot on that floor first)
                    near = self.nm.node_near(me["x"], me["y"], 64.0)
                    if near is None or abs(near["y"] - me["y"]) > 10 or misses > self.replans:
                        return False, "no stand spot at the player (x=%.0f y=%.0f): not on a floor the map knows" % (
                            me["x"], me["y"])
                    misses += 1
                    self.log("  off the map's spots at x=%.0f: to the nearest spot x=%.0f" % (me["x"], near["x"]))
                    try:
                        ok, res = self.walk_to(near["x"], 1 if near["x"] > me["x"] else -1, limit=3.0)
                    except Nav.Event as e:
                        if str(e) != "dodged":
                            raise
                        ok, res = False, "dodged"
                    if not ok:
                        why = res
                    continue
                if goal(here):
                    return True, "at x=%.0f y=%.0f (%s), %d moves, %d replans, %d dodges%s" % (
                        me["x"], me["y"], what, done_moves, misses, len(self.dodges),
                        (", %d hits taken" % self.hits) if self.hits else "")
                path, n = self.nm.plan(here["key"], goal, target)
                if not path:
                    return False, "no route from (x=%.0f y=%.0f) to %s (%d spots searched)" % (
                        me["x"], me["y"], what, n)
                self.log("  route: %d moves (%s)" % (len(path), ", ".join(fmt_move(p[3]) for p in path[:12]) +
                                                    (" ..." if len(path) > 12 else "")))
                for kind, dest, mv, steps in merge(path):
                    try:
                        ok, res = self.run_move(kind, dest, mv, steps[0][0])
                    except Nav.Event as e:
                        if str(e) != "dodged":
                            raise
                        ok, res = False, "dodged"
                    if not ok:
                        if res != "dodged":
                            misses += 1
                            why = res
                            self.log("  replan: " + res)
                            nf = self.nm.fail_move(steps[0][0], dest, mv) if " landed at " in str(res) else 0
                            #   (only a move that flew and came down elsewhere; a walk to its start that failed
                            #   is no miss of the move [review])
                            if nf == self.nm.FAIL_BAN:
                                self.log("  %s from x=%.0f y=%.0f missed %d times: left out of the plans" % (
                                    fmt_move(mv), self.nm.nodes[steps[0][0]]["x"], self.nm.nodes[steps[0][0]]["y"],
                                    nf))
                        if misses > self.replans:
                            return False, "stuck: %d misses, last: %s" % (misses, why)
                        break
                    done_moves += len(steps)
                    self.moves.append(fmt_move(mv))
                    if retarget or kind == "break":
                        break   # (replan: toward where the enemy is now; with the wall open)
            return False, "timeout after %.0f s%s" % (timeout, (" (last miss: %s)" % why) if why else "")
        except Nav.Event as e:
            return False, str(e)
        finally:
            self.a.pad.hold([])

    def dodge_for(self, seconds):
        t0 = self.a.now()
        try:
            while self.a.now() - t0 < seconds:
                try:
                    self.tick([])
                except Nav.Event as e:
                    if str(e) != "dodged":
                        raise
        except Nav.Event as e:
            return False, str(e)
        finally:
            self.a.pad.hold([])
        dodged = ", ".join("%s x%d" % (o, self.dodges.count(o)) for o in OPTIONS if o in self.dodges) or "none needed"
        if self.hits:
            return False, "hit %d times in %.0f s (hp %.0f -> %.0f); dodges: %s" % (
                self.hits, seconds, self.hp0 or 0, self.hp or 0, dodged)
        return True, "no hit in %.0f s; dodges: %s" % (seconds, dodged)

    def block(self, sel, seconds, need_attack=False):
        m = self.m
        if not m.guard:
            return False, "%s can't block: %s" % (m.name, m.tag["guard"])
        fr = self.a.sn.frame(tries=1)
        me, t = self.a.me(fr), hs.pick_enemy(fr, sel, self.a.me(fr))
        if not me or not t:
            return False, "no player or no live enemy %s" % sel
        d = 1 if t["x"] >= me["x"] else -1
        guard_seen, states, met, t0 = 0, set(), 0, self.a.now()
        hp_start = me["hp"]
        try:
            if me["face"] != d:
                self.tick(["R" if d > 0 else "L"], react=False)
            touching = False
            while self.a.now() - t0 < seconds:
                me = self.tick(guard_buttons(m), react=False)
                states.add(me["state"])
                gb = [r["box"] for r in me["boxes"] if r["flags"] & 0x10]
                if gb or me["state"] in (m.guard_states or ()):
                    guard_seen += 1
                hb, _ = hs.hurt_box(me)
                hit_now = any(hs.overlaps(th["box"], hb) or any(hs.overlaps(th["box"], g) for g in gb)
                              for th in self.last_threats)
                if hit_now and not touching:
                    met += 1
                touching = hit_now
        except Nav.Event as e:
            return False, "%s while guarding (guard box/state seen %d ticks, attacks met %d)" % (e, guard_seen, met)
        finally:
            self.a.pad.hold([])
        info = "guard box/state seen %d ticks, attacks met %d, states %s, hp %.0f -> %.0f" % (
            guard_seen, met, sorted(states), hp_start, me["hp"])
        if not guard_seen:
            return False, "no guard box (flags 0x10) or guard state while holding %s: %s; %s" % (
                m.guard, m.tag["guard"], info)
        if self.hits:
            return False, "hit while guarding: " + info
        if need_attack and not met:
            return False, "no attack reached the guard: " + info
        return True, info

    # -- single actions (nav backdash, hop, divekick, warp, break)
    def backdash(self, times=1):
        m = self.m
        if not m.backdash:
            return False, "%s has no backdash: %s" % (m.name, m.tag["backdash"])
        dists, states = [], set()
        try:
            for _ in range(times):
                me = self.settle(1.0)
                x0, y0, face = me["x"], me["y"], me["face"]
                t0 = self.a.now()
                while self.a.now() - t0 < max(0.3, m.backdash_time) + 0.25:
                    me = self.tick([m.backdash] if self.a.now() - t0 < 0.1 else [], react=False)
                    states.add(me["state"])
                me = self.settle(1.0)
                dists.append(round((me["x"] - x0) * -face, 1))
                if abs(me["y"] - y0) > 2:
                    return False, "backdash %d left the floor: y %.0f -> %.0f (distances %s)" % (
                        len(dists), y0, me["y"], dists)
        except Nav.Event as e:
            return False, "%s (distances %s)" % (e, dists)
        finally:
            self.a.pad.hold([])
        info = "distances %s px (model %.0f), states %s" % (dists, m.backdash_dist, sorted(states))
        if any(dx < 8 for dx in dists):
            return False, "a backdash moved less than 8 px back: " + info
        return True, info

    def hop(self, sel):
        """Walk up to enemy sel and jump (or air jump) over it: PASS when the player lands beyond it, no hit (no
        dodging meanwhile: walking at the enemy is the point)."""
        react, self.react = self.react, False
        try:
            fr = self.a.sn.frame(tries=1)
            me = self.a.me(fr)
            e = hs.pick_enemy(fr, sel, me)
            if not me or not e:
                return False, "no player or no live enemy %s" % sel
            d = 1 if e["x"] >= me["x"] else -1
            hits0 = self.hits
            # (no walking up to it and waiting there: it walks at the player, and its reach is wider than its hurt
            # box. Stand, step in or step back until a jump from here, now, clears it as it moves [game: nav_gamecheck
            # 2026-12-06 ND1, hit at x=334 before the hop])
            def judge(p, en, v):
                st, n = self.hop_from(p["x"], p["y"], en, d, v)
                return ("go" if st == "ok" else "back" if st == "touch" else "closer"), n
            me, e2, vx, jumps = self.time_to(e["handle"], d, judge)
            if me is None:
                return False, "hop over %s(%s): %s" % (e["tag"], e["name"], e2)
            self.log("  hop over %s(%s) from x=%.0f, it at x=%.0f moving %.0f px/s (%s), kept clear of %s" % (
                e["tag"], e["name"], me["x"], e2["x"], vx, "air jump" if jumps == 2 else "one jump",
                hs.fmt_box(self.keep_clear(e2, margin=HOP_MARGIN))))
            res = self.air_move(dict(kind="jump", d=d, release=None, jumps=jumps), me)
            self.moves.append("hop %s" % ("R" if d > 0 else "L"))
            e3 = self.live(e["handle"]) or e2
            hb = hs.hurt_box(e3)[0] or (e3["x"] - 8, e3["y"] - 32, e3["x"] + 8, e3["y"])
            far = hb[2] if d > 0 else hb[0]
            if (res["x"] - far) * d <= 0:
                return False, "hop over %s(%s) landed at x=%.0f, short of x=%.0f" % (e["tag"], e["name"], res["x"], far)
            if self.hits > hits0:
                return False, "landed beyond %s(%s) at x=%.0f but took %d hits" % (e["tag"], e["name"], res["x"],
                                                                                 self.hits - hits0)
            return True, "over %s(%s): landed at x=%.0f y=%.0f, no hit" % (e["tag"], e["name"], res["x"], res["y"])
        except Nav.Event as ev:
            return False, str(ev)
        finally:
            self.react = react
            self.a.pad.hold([])

    def divekick(self, sel=None, straight=False, chain=0):
        """Jump, air jump, dive kick (Down + A at the top of the air jump). With sel: stand where the dive line meets
        the enemy first; PASS needs its HP to drop or a bounce. chain N: dive again after each bounce."""
        m = self.m
        if not m.dive:
            return False, "%s has no dive kick: %s" % (m.name, m.tag["dive"])
        if m.air_jumps < 1:
            return False, "the dive kick needs the air jump used first; %s has none" % m.name
        react, self.react = self.react, False
        try:
            me = self.settle(1.0)
            e, hp0, d = None, None, me["face"]
            if sel:
                fr = self.a.sn.frame(tries=1)
                e = hs.pick_enemy(fr, sel, self.a.me(fr))
                if not e:
                    return False, "no live enemy %s" % sel
                d = 1 if e["x"] >= me["x"] else -1
                h = m.rise + m.rise2   # (the dive starts at the top of the air jump)
                t1 = (m.v0 + m.v1) / m.gravity + 0.1   # (Jump pressed -> the dive starts: both rises, the press)

                # (the gap at the press is where the dive line meets it at its middle height when it gets there:
                # walking up to a fixed spot and waiting there let it walk in and hit first [game: nav_gamecheck
                # 2026-12-06 ND2/ND3, hit at x=261, the dive missed])
                def judge(p, en, v):
                    hb = hs.hurt_box(en)[0] or (en["x"] - 8, en["y"] - 32, en["x"] + 8, en["y"])
                    hm = max(0.0, p["y"] - (hb[1] + hb[3]) / 2)
                    tau = max(0.02, (h - hm) / m.dive_vy)
                    come = -v * d * (t1 + tau)   # (how far it comes at the player meanwhile)
                    need, tol = come + (0.0 if straight else m.dive_vx * tau), 5.0
                    if straight:   # (beside it, clear of its body, inside the straight kick's 9 px reach)
                        zw = (hb[2] - hb[0]) / 2
                        reach = zw + KICK_BOX[0][2] - 3   # (dive_pick's 3 px overlap)
                        need, tol = max(need, (self.nm.hw + zw + reach) / 2), 1.0
                    gap = (en["x"] - p["x"]) * d
                    if abs(gap - need) <= tol:
                        return "go", need
                    return ("closer" if gap > need else "back"), need
                me, e2, vx, need = self.time_to(e["handle"], d, judge)
                if me is None:
                    return False, "dive at %s(%s): %s" % (e["tag"], e["name"], e2)
                if me["face"] != d:
                    me = self.tick(["R" if d > 0 else "L"], react=False)
                self.log("  dive at %s(%s) from x=%.0f, it at x=%.0f moving %.0f px/s (gap %.0f wanted)" % (
                    e["tag"], e["name"], me["x"], e2["x"], vx, need))
                hp0 = e2["hp"]
            self.states = []
            pick = None
            if e is not None:   # (each dive, the first and each after a bounce: the kick that meets it from here)
                hdl, dirs = e["handle"], ((0,) if straight else (d, -d, 0))

                def pick(p, vy):
                    f = self.dive_pick(p, vy, hdl, dirs, face=d)
                    if f is not None:
                        t = self.live(hdl)
                        self.log("  dive %s at x=%.0f y=%.0f, it at x=%s moving %.0f px/s" % (
                            "R" if f > 0 else "L" if f < 0 else "down", p["x"], p["y"],
                            "%.0f" % t["x"] if t else "?", self.vx_of(t) if t else 0.0))
                    return f
            me = self.air_move(dict(kind="dive", d=0, release=0, jumps=2, dive=0 if straight else d), me,
                               chain=chain, pick=pick)
            me = self.settle(1.0)
        except Nav.Event as ev:
            return False, str(ev)
        finally:
            self.react = react
            self.a.pad.hold([])
        st = self.states
        bounces = sum(1 for i in range(1, len(st)) if st[i] == 11 and st[i - 1] == 22)
        info = "states %s, %d bounces, landed x=%.0f y=%.0f" % (
            sorted(set(st)), bounces, me["x"], me["y"])
        if 22 not in st:
            return False, "no dive kick (state 22 never seen): %s; %s, %s" % (info, m.name, self.can_kick(me))
        if e is not None:
            fr = self.a.sn.frame(tries=1)
            now = next((x for x in fr["entities"] if x["handle"] == e["handle"]), None)
            hp1 = now["hp"] if now and hs.fin(now["hp"]) else None
            info += ", %s(%s) hp %.0f -> %s" % (e["tag"], e["name"], hp0, "gone" if hp1 is None else "%.0f" % hp1)
            if not bounces and (hp1 is not None and hp1 >= hp0):
                return False, "the dive kick missed: " + info
        if chain and bounces < chain + 1:
            return False, "chain of %d asked (%d dive kicks), %d bounces: %s" % (chain, chain + 1, bounces, info)
        return True, info

    def can_kick(self, me):
        """The player's TryJumpKick answer, ctrl vtable entry 150 (vt+0x258) [code: YOKO_DIVE_KICK.md,
        CHARLOTTE_DIVE_KICK.md]: which function it points at and, when that is 'li r3,N; blr', N. Tells a dive mod
        whose write did not land (Yoko stock 8340CC28 -> the mod's 8340B0F8) from an input problem."""
        if hasattr(self.a.sn, "api"):   # (a check of a mod's code write: no such thing on OpenHoD)
            return "can-kick entry: not read on OpenHoD (no game API read)"
        mem, ctrl = self.a.sn.mem, me.get("ctrl")
        vt = mem.u32(ctrl) if ctrl and hs.is_ptr(ctrl) else None
        if not vt or not hs.is_ptr(vt):
            return "can-kick entry unreadable (ctrl %s)" % ("%08X" % ctrl if ctrl else "none")
        fn = mem.u32(vt + 0x258)
        ins = (mem.u32(fn), mem.u32(fn + 4)) if fn and hs.is_ptr(fn) else (None, None)
        if ins[1] == 0x4E800020 and ins[0] in (0x38600000, 0x38600001):
            what = "li r3,%d; blr: %s" % (ins[0] & 1, "may kick" if ins[0] & 1 else "may NOT kick")
        else:
            what = "code %s" % " ".join("%08X" % v if v is not None else "?" for v in ins)
        return "can-kick entry vt %08X +0x258 -> %08X (%s)" % (vt, fn or 0, what)

    def warp(self, w):
        """Go to the usable end of mirror w (AUTO: just outside its zone) and warp: PASS at the other end."""
        nm = self.nm
        if w.get("tag") == "SWON" and not (nm.warps_on or w.get("on")):
            return False, "mirror %s is SWON (off until switched on): --warps-on when its switch has sent on" % w.get("i")
        me = self.settle(1.0)
        ends = [("a", w)]
        if w.get("mode") == 2 and w.get("tag") != "AUTO":
            ends.append(("b", dict(w, a=w["b"], b=w["a"])))
        ends.sort(key=lambda e: math.hypot(e[1]["a"][0] - me["x"], e[1]["a"][1] - me["y"]))
        why = "no stand spot at either end"
        for _, ww in ends:
            a, b = nm.node_near(*ww["a"]), nm.node_near(*ww["b"])
            if not (a and b):
                continue
            auto = ww.get("tag") == "AUTO"
            ax, ay = ww["a"]
            if auto:
                goal = (lambda n: n["key"] not in nm.auto_zone and abs(n["y"] - ay) <= 24 and
                        abs(n["x"] - ax) <= AUTO_ZONE[0] + 40)
            else:
                goal = (lambda n, k=a["key"]: n["key"] == k)
            ok, why = self.goto(goal, "mirror end (%d,%d)" % (ax, ay), (ax, ay))
            if not ok:
                continue
            try:
                ok, res = self.run_move("warp", b["key"], dict(kind="warp", warp=ww, auto=auto))
            except Nav.Event as e:
                ok, res = False, str(e)
            finally:
                self.a.pad.hold([])
            if ok:
                return True, "warped (%d,%d) -> (%d,%d)%s: at x=%.0f y=%.0f" % (
                    ax, ay, ww["b"][0], ww["b"][1], " [%s]" % ww["tag"] if ww.get("tag") else "", res["x"], res["y"])
            why = res
        return False, why

    def break_cmd(self, i):
        nm = self.nm
        w = nm.wall(i)
        if not w or w["kind"] != "break":
            return False, "no breakable wall W%s" % i
        st = self.wall_state(i)
        if (st and st["broken"]) or w["broken"]:
            return False, "wall W%d is already broken (nothing to do)" % i
        me = self.settle(1.0)
        cx = (w["box"][0] + w["box"][2]) / 2
        d = 1 if cx >= me["x"] else -1
        near = w["box"][0] if d > 0 else w["box"][2]
        bot = w["box"][3]
        goal = (lambda n: 0 <= (near - n["x"]) * d <= nm.hw + 48 and abs(n["y"] - bot) <= 24 and not n["low"])
        ok, why = self.goto(goal, "before wall W%d" % i, (near - d * 24, bot))
        if not ok:
            return False, "to wall W%d: %s" % (i, why)
        try:
            return self.break_wall(i, d)
        except Nav.Event as e:
            return False, str(e)
        finally:
            self.a.pad.hold([])


def guard_buttons(m):
    return [b for b in str(m.guard).split("+")] if m.guard else []


# ----------------------------------------------------------------------------------------------- calibrate
def calibrate(act, nm, log=print):
    """Measure the movement model live on a flat floor with 10 free cells each side and 10 free cells above; returns
    (ok, why, values). Nothing is returned for saving unless every step read the player and the numbers are sane."""
    try:
        return _calibrate(act, nm)
    except _Lost as e:
        act.pad.hold([])
        return False, "player lost while measuring %s (not in a stage, or the read failed)" % e, {}


class _Lost(Exception):
    pass


def _calibrate(act, nm):
    step = ["start"]

    def me():
        e = act.me()
        if not e or not hs.fin(e["x"], e["y"]):
            raise _Lost(step[0])
        return e

    def hold(btns, s, sample=None):
        t0 = act.now()
        while act.now() - t0 < s:
            act.pad.hold(btns)
            act.sleep(TICK)
            if sample is not None:
                e = me()
                sample.append((act.now(), e["x"], e["y"], e["state"], hs.hurt_box(e)[0]))
        act.pad.hold([])

    def still(limit=2.0):
        t0, last, same = act.now(), None, 0
        while act.now() - t0 < limit:
            act.sleep(TICK)
            e = me()
            if last and abs(e["x"] - last[0]) < 0.2 and abs(e["y"] - last[1]) < 0.2:
                same += 1
                if same >= 4:
                    return e
            else:
                same = 0
            last = (e["x"], e["y"])
        raise _Lost(step[0] + " (the player never stood still for 4 reads)")
    e = still()
    y0 = e["y"]
    for k in range(-10, 11):
        x = e["x"] + k * CELL
        if not nm.ground(x, y0, 1, 1) or nm.side_hit(x, y0, 1 if k > 0 else -1, nm.H):
            return False, "needs a flat floor with 10 free cells each side (x=%.0f: not flat at %+d cells)" % (
                e["x"], k), {}
        gnd = nm.ground(x, y0, 1, 1)
        if one_way(nm.g.code(cell(x), gnd[1])) or is_water(nm.g.code(cell(x), cell(y0 - 8))):
            return False, "needs a plain solid floor, not a one-way or water floor (x=%.0f, %+d cells)" % (
                e["x"], k), {}
        if any(head_block(nm.g.code(cell(x), r)) for r in range(cell(y0 - 160), cell(y0 - 0.5) + 1)):
            return False, "needs 160 px of free space above (x=%.0f: a ceiling at %+d cells clips the jumps)" % (
                e["x"], k), {}
    out, notes = {}, []
    s = []
    step[0] = "walk"
    hold(["R"], 1.0, s)
    a = [p for p in s if p[0] - s[0][0] > 0.3]
    if len(a) >= 2 and a[-1][0] > a[0][0]:
        out["walk"] = round((a[-1][1] - a[0][1]) / (a[-1][0] - a[0][0]), 1)
    hold(["L"], 1.0)
    step[0] = "jump"
    e = still()
    s = []
    hold(["A"], hs.JUMP_HOLD, s)
    hold([], 1.5, s)
    top = min(p[2] for p in s)
    land = [p for p in s if p[2] >= e["y"] - 0.25 and p[0] - s[0][0] > 0.1]
    out["rise"] = round(e["y"] - top, 1)
    if land:
        air = land[0][0] - s[0][0]
        out["air_time"] = round(air, 3)
        if air > 0.2:
            out["gravity"] = round(8 * out["rise"] / (air * air), 1)
    step[0] = "air jump"
    e = still()
    s = []
    hold(["A"], hs.JUMP_HOLD, s)
    t0 = act.now()
    while act.now() - t0 < 0.6:
        act.sleep(TICK)
        p = me()
        s.append((act.now(), p["x"], p["y"], p["state"], None))
        if len(s) > 2 and s[-1][2] > s[-2][2]:
            break
    ys = s[-1][2]
    s2 = []
    hold(["A"], AIR_HOLD, s2)
    hold([], 1.2, s2)
    out["rise2"] = round(ys - min(p[2] for p in s2), 1)
    out["air_jumps"] = 1 if out["rise2"] > 8 else 0
    if out["air_jumps"]:   # (the same air jump with A held until it stops rising: hs_nav FULL moves)
        step[0] = "held air jump"
        e = still()
        s = []
        hold(["A"], hs.JUMP_HOLD, s)
        t0 = act.now()
        while act.now() - t0 < 0.6:
            act.sleep(TICK)
            p = me()
            s.append((act.now(), p["x"], p["y"], p["state"], None))
            if len(s) > 2 and s[-1][2] > s[-2][2]:
                break
        ys = s[-1][2]
        s2 = []
        t0 = act.now()
        while act.now() - t0 < 0.8:   # (A held until the rise stops: two reads not higher, after 0.1 s)
            act.pad.hold(["A"])
            act.sleep(TICK)
            p = me()
            s2.append((act.now(), p["x"], p["y"], p["state"], None))
            if act.now() - t0 > 0.1 and len(s2) > 2 and s2[-1][2] >= s2[-2][2] >= s2[-3][2]:
                break
        held = act.now() - t0
        act.pad.hold([])
        hold([], 1.2, s2)
        out["rise2_full"] = round(ys - min(p[2] for p in s2), 1)
        notes.append("air jump A held %.2f s for rise2_full" % held)
    step[0] = "slide"
    for tries in range(2):   # (live GH 2026-12-08 11:32 saw dx 0 once after the held air jump step, where earlier
        e = still()          # runs measured 69.8 px: a "no slide" is saved only when two tries both see no move)
        t0 = act.now()
        while me()["face"] < 0 and act.now() - t0 < 0.3:   # (turn right: a 2-frame tap can be missed)
            hold(["R"], 0.03)
        e = still()
        f = -1 if e["face"] < 0 else 1   # (measured along the facing: a missed turn slides left, still a slide)
        s = []
        hold(["D"], 0.05)
        hold(["D", "A"], 0.1, s)
        hold([], 1.0, s)
        xs = [f * (p[1] - e["x"]) for p in s]
        if xs and max(xs) > 8:
            break
        notes.append("slide try %d: dx %+.1f..%+.1f face %s states %s" % (
            tries + 1, min(xs) if xs else 0, max(xs) if xs else 0, f, sorted({p[3] for p in s})))
    moving = [s[i] for i in range(1, len(s)) if abs(s[i][1] - s[i - 1][1]) > 0.3]
    if xs and max(xs) > 8:
        out["slide_dist"] = round(max(xs), 1)
        if moving:
            dur = moving[-1][0] - moving[0][0]
            out["slide_time"] = round(dur, 3)
            out["slide_speed"] = round(out["slide_dist"] / max(dur, 0.05), 1)
        hts = [p[4][3] - p[4][1] for p in s if p[4]]
        if hts:
            out["crouch_h"] = round(min(hts) + 1, 1)
        notes.append("slide states %s" % sorted({p[3] for p in s}))
    else:
        out["slide"] = None
        notes.append("no slide (dx %.1f)" % (max(xs) if xs else 0))
    step[0] = "backdash"
    e = still()
    s = []
    hold(["LB"], 0.1, s)
    hold([], 0.8, s)
    dx = [abs(p[1] - e["x"]) for p in s]
    if dx and max(dx) > 8:
        out["backdash_dist"] = round(max(dx), 1)
        mv = [s[i] for i in range(1, len(s)) if abs(s[i][1] - s[i - 1][1]) > 0.3]
        if mv:
            out["backdash_time"] = round(mv[-1][0] - mv[0][0], 3)
        notes.append("backdash states %s" % sorted({p[3] for p in s}))
    else:
        out["backdash"] = None
    m = nm.m
    if m.guard:
        e = still()
        seen, st = 0, set()
        t0 = act.now()
        while act.now() - t0 < 0.6:
            act.pad.hold(guard_buttons(m))
            act.sleep(TICK)
            fr = act.sn.frame(tries=1)
            p = act.me(fr)
            if p:
                st.add(p["state"])
                if any(r["flags"] & 0x10 for r in p["boxes"]):
                    seen += 1
        act.pad.hold([])
        notes.append("guard %s: box seen %d ticks, states %s" % (m.guard, seen, sorted(st)))
        out["guard_box_seen"] = seen > 0
    still()
    bad = [k for k, lo in (("walk", 30.0), ("rise", 20.0)) if out.get(k) is None or out[k] < lo]
    if bad:   # (a press that did nothing - a menu, hit stun - must not be saved as the character's model)
        return False, "implausible %s (%s): nothing saved" % (
            " and ".join(bad), ", ".join("%s=%s" % (k, out.get(k)) for k in bad)), out
    return True, ", ".join("%s=%s" % kv for kv in out.items()) + ("; " + "; ".join(notes) if notes else ""), out


def calibrate_water(act, nm):
    """Measure the water values live, standing on the floor of a pool with 4 cells of water over the feet and 3 free
    cells each side: water_walk, stroke (rise of one stroke), water_gravity (from the time to the top), water_fall
    (the fastest sink). Returns (ok, why, values)."""
    def me():
        e = act.me()
        if not e or not hs.fin(e["x"], e["y"]):
            raise _Lost("water")
        return e

    def sample(btns, s, out):
        t0 = act.now()
        while act.now() - t0 < s:
            act.pad.hold(btns)
            act.sleep(TICK)
            e = me()
            out.append((act.now(), e["x"], e["y"]))
        act.pad.hold([])

    def still(limit=3.0):
        t0, last, same = act.now(), None, 0
        while act.now() - t0 < limit:
            act.sleep(TICK)
            e = me()
            if last and abs(e["x"] - last[0]) < 0.2 and abs(e["y"] - last[1]) < 0.2:
                same += 1
                if same >= 4:
                    return e
            else:
                same = 0
            last = (e["x"], e["y"])
        raise _Lost("water (the player never stood still for 4 reads)")
    try:
        e = still()
        x, y = e["x"], e["y"]
        if not nm.ground(x, y, 1, 1) or not all(is_water(nm.g.code(cell(x), cell(y - 8) - k)) for k in range(4)):
            return False, "needs the player on a pool floor with 4 cells of water over the feet (x=%.0f y=%.0f)" % (
                x, y), {}
        for k in range(-3, 4):
            if not nm.ground(x + k * CELL, y, 1, 1) or nm.side_hit(x + k * CELL, y, 1 if k > 0 else -1, nm.H):
                return False, "needs 3 free pool floor cells each side (x=%.0f: not flat at %+d cells)" % (x, k), {}
        out, s = {}, []
        sample(["R"], 0.6, s)
        mv = [p for p in s if p[0] - s[0][0] > 0.15]
        if len(mv) >= 2 and mv[-1][0] > mv[0][0]:
            out["water_walk"] = round((mv[-1][1] - mv[0][1]) / (mv[-1][0] - mv[0][0]), 1)
        sample(["L"], 0.6, [])
        e = still()
        s = [(act.now(), e["x"], e["y"])]
        sample(["A"], 0.08, s)
        sample([], 2.0, s)
        top = min(s, key=lambda p: p[2])
        if not nm.in_water(top[1], top[2]):
            return False, "the stroke rose out of the water (top y %.0f): a deeper pool is needed" % top[2], out
        out["stroke"] = round(e["y"] - top[2], 1)
        tp = top[0] - s[0][0]
        if tp > 0.05 and out["stroke"] > 1:
            out["water_gravity"] = round(2 * out["stroke"] / (tp * tp), 1)
        sink = [(s[i][2] - s[i - 1][2]) / (s[i][0] - s[i - 1][0]) for i in range(1, len(s))
                if s[i][0] > top[0] and s[i][0] > s[i - 1][0] and s[i][2] < e["y"] - 1]
        if sink:
            out["water_fall"] = round(max(sink), 1)
        still()
    except _Lost as ex:
        act.pad.hold([])
        return False, "player lost while measuring %s" % ex, {}
    bad = [k for k, lo in (("water_walk", 10.0), ("stroke", 4.0)) if out.get(k) is None or out[k] < lo]
    if bad:
        return False, "implausible %s (%s): nothing saved" % (" and ".join(bad), out), out
    return True, ", ".join("%s=%s" % kv for kv in out.items()), out


def save_cal(char, vals, path=None):
    """Merge vals into the character's entry (a water calibration keeps the dry values and the other way round)."""
    path = path or NAV_FILE

    def join(d):
        v = dict(d.get("char%d" % char, {}))
        v.update(vals)
        v["measured"] = time.strftime("%Y-%m-%d")
        d["char%d" % char] = v
    os.makedirs(os.path.dirname(path), exist_ok=True)
    hs.hs_slots.merge_json(path, join)


# ----------------------------------------------------------------------------------------------------- cli
def add_parser(sub):
    s = sub.add_parser("nav", help="navigation: goto, plan, map, dodge, block, calibrate, model, warps, warp, walls, "
                                   "break, backdash, hop, divekick (part 13)")
    s.add_argument("what", choices=["goto", "plan", "map", "dodge", "block", "calibrate", "model", "warps", "warp",
                                    "walls", "break", "backdash", "hop", "divekick", "solids"])
    s.add_argument("sel", nargs="?", default=None,
                   help="block/hop/divekick: the enemy (E<index>, a name part, nearest); warp: the mirror (M<n>); "
                        "break: the wall (W<n>, nearest)")
    s.add_argument("--water", action="store_true", help="calibrate: the water values, standing on a pool floor")
    s.add_argument("--times", type=int, default=1, help="backdash: how many")
    s.add_argument("--straight", action="store_true", help="divekick: straight down")
    s.add_argument("--chain", type=int, default=0, help="divekick: dive again after each bounce, N times")
    s.add_argument("--warps-on", action="store_true", help="SWON mirrors count as switched on")
    s.add_argument("--no-break", action="store_true", help="never break a wall on a route")
    s.add_argument("--solids", action="store_true",
                   help="plan with the stage's collision objects (lifts, gates, moving floors: nav solids) as cells")
    s.add_argument("--data", help="solids: a game copy's data folder for the stage files (labels; default: library)")
    s.add_argument("--walls", help="a level JSON to take breakable walls from (default: --level's)")
    s.add_argument("--dive-mod", action="store_true",
                   help="the dive kick is on through a mod (Charlotte: charlotte-jump-kick, Yoko: yoko-dive-kick)")
    s.add_argument("--xy", type=float, nargs=2)
    s.add_argument("--room", type=int)
    s.add_argument("--enemy")
    s.add_argument("--range", type=float, default=32.0)
    s.add_argument("--from", dest="start", type=float, nargs=2, help="plan: start feet x y (default: the player)")
    s.add_argument("--tol", type=float, default=24.0, help="--xy: arrived within this many px")
    s.add_argument("--seconds", type=float, default=10.0)
    s.add_argument("--timeout", type=float, default=60.0)
    s.add_argument("--char", type=int, help="model of this character id (default: the one in play)")
    s.add_argument("--warps", help="a level JSON to take warp mirrors from (default: --level's)")
    s.add_argument("--no-react", action="store_true")
    s.add_argument("--no-hits", action="store_true", help="a hit is a FAIL")
    s.add_argument("--need-attack", action="store_true", help="block: FAIL when no attack reached the guard")
    s.add_argument("--replans", type=int, default=6)
    s.add_argument("--max-step", type=int, default=3)


def label_solids(sols, gimmicks, reach=96.0):
    """Name each object after the nearest stage-file gimmick (name, x, y, params) within reach of its box [guess: a
    gimmick's body sits at or near its placed spot; hard-wired ones (elevator, drawBridge, sluice) are placed at 0,0
    and stay unnamed]."""
    for s in sols:
        b, best = s.get("box"), None
        if b:
            for g in gimmicks or ():
                if not g[1] and not g[2]:
                    continue
                dx = max(b[0] - g[1], 0.0, g[1] - b[2])
                dy = max(b[1] - g[2], 0.0, g[2] - b[3])
                d = math.hypot(dx, dy)
                if d <= reach and (best is None or d < best[0]):
                    best = (d, g[0].lstrip("+"), g[1], g[2])
        s["label"] = "%s @%d,%d" % best[1:] if best else ""
    return sols


def solids_cmd(sn, args):
    """nav solids: the stage's collision objects, twice 1 s apart (moving ones show how far), named after the
    nearest stage-file gimmick."""
    if not sn:
        raise SystemExit("nav solids needs the game")
    a = live_solids(sn)
    time.sleep(1.0)
    b = {s["obj"]: s for s in live_solids(sn)}
    gms = []
    try:
        import hs_stage
        f = hs_stage.stage_files(hs_stage.stage_name(sn), _repo_path(args.data) if args.data else None)
        gms = f["gimmicks"] if f else []
    except Exception as e:   # (labels are a help, not needed)
        print("  (no stage files for labels: %s)" % e)
    label_solids(a, gms)
    moving = 0
    print("nav solids: %d collision objects (%d with a box, %d off); stage files: %d gimmicks" % (
        len(a), sum(1 for s in a if s["box"]), sum(1 for s in a if not s["on"]), len(gms)))
    for s in a:
        s2 = b.get(s["obj"])
        mv = ""
        if s2 and s["box"] and s2["box"]:
            dx, dy = s2["box"][0] - s["box"][0], s2["box"][1] - s["box"][1]
            if abs(dx) > 0.5 or abs(dy) > 0.5:
                moving += 1
                mv = " moving %+.0f,%+.0f px/s" % (dx, dy)
        elif not s2:
            mv = " gone after 1 s"
        print("  S%-3d area %-3d %s%s%s flags %08X type %d %s%s%s" % (
            a.index(s), s["area"], "solid" if s["solid"] else "", " floor" if s["floor"] else "",
            " one-way" if s["oneway"] else "", s["flags"], s["kind"],
            "box (%.0f,%.0f)-(%.0f,%.0f)" % s["box"] if s["box"] else "no box", mv,
            ("  ~ " + s["label"]) if s.get("label") else ""))
    print("%s nav solids: %d objects, %d moving" % ("PASS" if a else "FAIL", len(a), moving))
    return 0 if a else 1


def goal_for(args, nm):
    if args.xy:
        X, Y = args.xy
        return (lambda n: math.hypot(n["x"] - X, n["y"] - Y) <= args.tol), (X, Y), "x=%.0f y=%.0f" % (X, Y)
    if args.room is not None:
        R = args.room
        return (lambda n: n["room"] == R and not n["low"]), None, "room %d" % R
    raise SystemExit("nav %s needs --xy X Y, --room N or --enemy SEL" % args.what)


def _index(sel, prefix):
    s = str(sel or "").upper().lstrip(prefix)
    return int(s) if s.isdigit() else None


def _repo_path(p):
    if p and not os.path.exists(p) and os.path.exists(os.path.join(hs.REPO, p)):
        return os.path.join(hs.REPO, p)   # (a kit step's path: relative to the checkout)
    return p


def cmd(args):
    offline = args.what in ("plan", "map", "warps", "walls") and args.level and not args.pid and not args.snapshot or \
        args.what == "model" and args.char is not None
    sn = None
    if not offline:
        try:
            sn = hs.open_game(args)
        except SystemExit:
            if args.what != "model":
                raise   # (model with no game running: the default model, char 0)
    try:
        return run_cmd(args, sn)
    finally:
        hs.close_game(sn)


def run_cmd(args, sn):
    char = args.char if args.char is not None else (sn.char_id() if hasattr(sn, "api") else sn.mem.u8(
        hs.GAME_STATE + 0xFC1) if sn else 0)
    m = Model(char, extra={"dive": "D+A"} if args.dive_mod else None)
    if args.what == "model":
        print("movement model: %s (char %d)" % (m.name, char))
        for ln in m.lines():
            print("  " + ln)
        return 0
    grid = hs.get_grid(args, sn)
    if grid is None:
        print("FAIL nav %s: no collision grid (not in a stage?)" % args.what)
        return 1
    wsrc = _repo_path(args.warps or args.level)
    warps = warps_from_level(wsrc) if wsrc else (live_warps(sn) if sn else [])
    lsrc = _repo_path(args.walls or args.level)
    walls = walls_from_level(lsrc) if lsrc else []
    if sn:
        walls = match_live(walls, live_walls(sn))
    if args.what == "solids":
        return solids_cmd(sn, args)
    nm = NavMap(grid, m, warps, walls, warps_on=args.warps_on, can_break=not args.no_break,
                solids=live_solids(sn) if sn and args.solids else ())
    if args.what == "warps":
        live = live_warps(sn) if sn else []
        print("nav warps: %d mirrors from %s; %d warpMirror objects in the entity table%s" % (
            len(warps), os.path.basename(wsrc) if wsrc else "the game", len(live), "" if sn else " (offline)"))
        for w in warps:
            lv = next((x for x in live if x["a"] == w["a"] and x["b"] == w["b"]), None) if w.get("src") != "live" \
                else w
            use = {1: "one way", 2: "both ways"}.get(w["mode"], "one way [mode %d: guess]" % w["mode"])
            off = w.get("tag") == "SWON" and not args.warps_on
            print("  M%d%s (%d,%d) -> (%d,%d) %s%s%s" % (
                w["i"], " [%s]" % w["tag"] if w.get("tag") else "", w["a"][0], w["a"][1], w["b"][0], w["b"][1],
                "AUTO: end a only, no button" if w.get("tag") == "AUTO" else use,
                "; off until switched on (not routed)" if off else "",
                "; live: state %d, player end %d, warp state %d" % (lv["state"], lv["end"], lv["warping"]) if lv
                else ""))
        print("PASS nav warps: %d mirrors" % len(warps))
        return 0
    if args.what == "walls":
        print("nav walls: %d from %s%s" % (len(walls), os.path.basename(lsrc) if lsrc else "the game",
                                            "" if sn else " (offline: level file only)"))
        for w in walls:
            b = w.get("box")
            print("  W%d %s %s%s%s" % (
                w["i"], "breakable" if w["kind"] == "break" else "hidden (a picture, not solid)",
                "box (%d,%d)-(%d,%d)" % b if b else "spot (%d,%d)" % tuple(w["spot"]),
                ", hits left %s, broken %s, state %s [live]" % (w.get("hits"), w.get("broken"), w.get("state"))
                if w.get("live") else (", %d hits to break" % w["hits"] if w["kind"] == "break" else ""),
                "" if w.get("live") or not sn else "; no live object matched"))
        print("PASS nav walls: %d" % len(walls))
        return 0
    if args.what == "map":
        count, links = nm.rooms()
        low = sum(1 for n in nm.nodes.values() if n["low"])
        print("nav map: %dx%d cells (%s), model %s: %d stand spots (%d slide-only), rooms %s" % (
            grid.w, grid.h, grid.src, m.name, len(nm.nodes), low,
            " ".join("%d:%d" % kv for kv in sorted(count.items()))))
        print("  room links: %s" % (" ".join("%d-%d%s" % (l[0], l[1], " (mirror)" if len(l) > 2 else "")
                                             for l in sorted(links)) or "none"))
        for w in nm.warps:
            print("  mirror (%d,%d) -> (%d,%d) mode %d" % (w["a"] + w["b"] + (w["mode"],)))
        return 0
    if args.what == "plan":
        if args.start:
            sx, sy = args.start
        else:
            if not sn:
                raise SystemExit("nav plan offline needs --from X Y")
            p = hs.Actor(sn, None, grid, args.player).me()
            if not p:
                raise SystemExit("player %d not found" % args.player)
            sx, sy = p["x"], p["y"]
        st = nm.node_at(sx, sy) or nm.node_near(sx, sy)
        if not st:
            print("FAIL nav plan: no stand spot at x=%.0f y=%.0f" % (sx, sy))
            return 1
        goal, target, what = goal_for(args, nm)
        t0 = time.monotonic()
        path, n = nm.plan(st["key"], goal, target)
        if path == []:
            print("PASS nav plan: already at %s (spot %s)" % (what, st["key"]))
            return 0
        if not path:
            print("FAIL nav plan: no route from %s to %s (%d spots searched, %.1f s)" % (
                st["key"], what, n, time.monotonic() - t0))
            return 1
        for prev, k, c, mv in path:
            print("  %-10s -> %-10s %5.2f s  %s" % (prev, k, c, fmt_move(mv)))
        print("PASS nav plan: %d moves, %.1f s of play to %s (%d spots searched, %.1f s)" % (
            len(path), sum(p[2] for p in path), what, n, time.monotonic() - t0))
        return 0
    pad = hs.Pad(hs.pad_addr(args))
    try:
        act = hs.Actor(sn, pad, grid, args.player, max_step=args.max_step)
        nav = Nav(act, nm, react=not args.no_react, hits_fail=args.no_hits, replans=args.replans)
        if args.what == "goto":
            if args.enemy:
                def retarget():
                    fr = sn.frame(tries=1)
                    p = act.me(fr)
                    e = hs.pick_enemy(fr, args.enemy, p)
                    if not e or not p:
                        return None, None, "no live enemy %s" % args.enemy
                    ex, ey, rng = e["x"], e["y"], args.range
                    return ((lambda n: abs(n["x"] - ex) <= rng and abs(n["y"] - ey) <= 24 and not n["low"]),
                            (ex, ey), "%s(%s) within %.0f px" % (e["tag"], e["name"], rng))
                ok, why = nav.goto(None, "", timeout=args.timeout, retarget=retarget)
            else:
                goal, target, what = goal_for(args, nm)
                ok, why = nav.goto(goal, what, target, timeout=args.timeout)
        elif args.what == "dodge":
            ok, why = nav.dodge_for(args.seconds)
        elif args.what == "block":
            ok, why = nav.block(args.sel or "nearest", args.seconds, args.need_attack)
        elif args.what == "backdash":
            ok, why = nav.backdash(max(1, args.times))
        elif args.what == "hop":
            ok, why = nav.hop(args.sel or "nearest")
        elif args.what == "divekick":
            ok, why = nav.divekick(args.sel, args.straight, max(0, args.chain))
        elif args.what == "warp":
            k = _index(args.sel, "M")
            w = next((x for x in warps if x["i"] == k), None)
            ok, why = nav.warp(w) if w else (False, "no mirror %s (nav warps lists them: M0..M%d)" % (
                args.sel, len(warps) - 1))
        elif args.what == "break":
            k = _index(args.sel, "W")
            if k is None:   # (nearest closed breakable wall)
                me = act.me()
                cand = [w for w in nm.walls if w["kind"] == "break" and not w["broken"]]
                k = min(cand, key=lambda w: abs((w["box"][0] + w["box"][2]) / 2 - me["x"]) +
                        abs(w["box"][3] - me["y"]))["i"] if cand and me else None
            ok, why = nav.break_cmd(k) if k is not None else (False, "no closed breakable wall (nav walls)")
        elif args.water:
            ok, why, vals = calibrate_water(act, nm)
            if ok:
                save_cal(char, vals)
                why += " -> %s char%d" % (os.path.relpath(NAV_FILE, hs.HERE), char)
        else:
            ok, why, vals = calibrate(act, nm)
            if ok:
                save_cal(char, vals)
                why += " -> %s char%d" % (os.path.relpath(NAV_FILE, hs.HERE), char)
    finally:
        pad.close()
    print(("PASS" if ok else "FAIL") + " nav %s: %s" % (args.what, why), flush=True)
    return 0 if ok else 1


# ------------------------------------------------------------------------------------------------------ selftest
CHARMAP = {"#": 0x03, "=": 0x01, "^": 0x04, "~": 0x08, "h": 0x33, "s": 0x05, ".": 0x00}


def ascii_grid(rows, room=lambda cx, cy: 1):
    """A hodsense.Grid from text rows: # solid, = one-way, ^ spikes, ~ water, h half 0x33, s 0x05, . empty."""
    h, w = len(rows), len(rows[0])
    codes, rooms = bytearray(w * h), bytearray(w * h)
    for cy, row in enumerate(rows):
        assert len(row) == w, (cy, len(row), w)
        for cx, ch in enumerate(row):
            codes[cy * w + cx] = CHARMAP[ch]
            rooms[cy * w + cx] = room(cx, cy)
    return hs.Grid(w, h, codes, rooms, "synthetic")


def course(w, h=20, floor=16):
    """Text rows: solid floor rows from `floor` down, empty above, solid side walls."""
    return [["#" if (y >= floor or x in (0, w - 1)) else "." for x in range(w)] for y in range(h)]


def rows_of(g):
    return ["".join(r) for r in g]


def rect(g, x0, y0, x1, y1, ch):
    for y in range(y0, y1 + 1):
        for x in range(x0, x1 + 1):
            g[y][x] = ch


class SimGame:
    """A simulated game in a hodsense synthetic image: the player moves by the held pad buttons with the model's
    numbers (its own integrator; the planner's arcs are not reused), projectiles fly along lanes, spikes and
    projectiles take HP, a held guard facing a projectile blocks it and shows a 0x80000010 guard record."""

    def __init__(self, grid, model, x, y, char=1, projectiles=(), enemy_x=None, walls=(), enemy_contact=False,
                 warps=(), enemy_vx=0.0, land_lag=0.0, enemy_bounds=None):
        """enemy_vx: the zombie walks at that speed (px/s); enemy_bounds (lo, hi): it turns there (its patrol box or
        pen). land_lag: after a dive kick lands, Jump is ignored that long (state 20), as in the game."""
        m, a = hs.synth()
        self.mm, self.a, self.g, self.md = m, a, grid, model
        self.zvx, self.land_lag, self.land_t = float(enemy_vx), float(land_lag), 0.0
        self.zbounds = enemy_bounds
        self.walls = [dict(w) for w in walls]
        self.enemy_contact, self.zhp = enemy_contact, 50.0
        self.diving, self.dive_d, self.air_jumped, self.bounces = False, 0, False, 0
        self.warps, self.warp_to, self.warped = [dict(w) for w in warps], None, 0
        self.rebuild()
        mem = hs.Mem(m)
        st = mem.u32(hs.STAGE)
        hd, cells = mem.u32(st + 16), mem.u32(st + 20)
        m.put(hd + 4, ">HH", grid.w, grid.h)
        raw = bytearray(2 * grid.w * grid.h)
        for i in range(grid.w * grid.h):
            raw[2 * i], raw[2 * i + 1] = grid.rooms[i], grid.codes[i]
        m.blocks[cells] = bytes(raw)
        m.blocks[hs.GAME_STATE] = bytes(0x1000)
        m.put(hs.GAME_STATE + 0xFC1, ">B", char)
        self.recs = 0x45006000
        m.put(0x45003000 + 36, ">II", 0x45004000, 0x45004008)
        m.blocks[0x45004000] = bytes(8)
        m.put(0x45004000, ">II", self.recs, self.recs + 0x300)
        m.put(self.recs + 0x300, ">IIB", 0xFFFFFFFF, 0x80000010, 1)
        m.put(self.recs + 0x300 + 12, ">III", self.recs + 0x340, 0x00030005, 0x00030005)
        m.put(self.recs + 0x340 + 4, ">I", 1)
        for r in (self.recs + 0x200,):
            m.put(r + 0x40 + 4, ">I", 1)
        self.zx, self.zy = (enemy_x if enemy_x is not None else -4000.0), float(y)
        m.put(a["Z"] + 0x58, ">ff", self.zx, y)
        if enemy_contact:   # (its hurt box deals contact damage, as a zombie's 0x40000009)
            m.put(self.recs + 0x100 + 4, ">I", 0x40000009)
        self.x, self.y, self.vy, self.air, self.face = float(x), float(y), 0.0, False, 1
        self.jumps, self.slide_t, self.bd_t, self.ignore, self.lock = 0, 0.0, 0.0, None, 0.0
        self.hp, self.held, self.prev, self.t = 320.0, [], [], 0.0
        self.rise_from = None   # (t, y, plain hold, full rise) of the rise under way: A held longer rises to the full one
        self.lanes = [dict(p) for p in projectiles]
        self.shots = []
        self.guarding = False
        self.write()

    def rebuild(self):
        """The physics map: closed breakable walls are solid cells here (the game's wall object)."""
        closed = [w["box"] for w in self.walls if w["kind"] == "break" and not w["broken"]]
        self.nm = NavMap(WallGrid(self.g, closed) if closed else self.g, self.md)

    def wall_state(self, i):
        w = next((w for w in self.walls if w["i"] == i), None)
        return dict(broken=w["broken"], hits=w["hits"], state=3 if w["broken"] else 2) if w else None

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
        md, nm = self.md, self.nm
        self.t += dt
        held, prev = set(self.held), set(self.prev)
        edge = lambda b: b in held and b not in prev
        d = 1 if "R" in held else -1 if "L" in held else 0
        H = md.height
        inw = nm.in_water(self.x, self.y)
        if self.diving and inw:
            self.diving = False
        if md.attack and edge(md.attack):
            self.swing()
        self.land_t -= dt
        if self.zvx and self.zhp > 0:
            self.zx += self.zvx * dt
            if self.zbounds and (self.zx < self.zbounds[0] and self.zvx < 0 or self.zx > self.zbounds[1] and
                                 self.zvx > 0):
                self.zvx = -self.zvx
        if not self.air:
            low = nm.head_row_blocked(self.x, cell(self.y - md.height)) or any(
                head_block(self.g.code(cell(self.x), r)) for r in range(cell(self.y - md.height), cell(self.y - 0.5)))
            crouch = "D" in held or low
            if self.slide_t <= 0 and self.bd_t <= 0 and self.land_t <= 0:
                if edge("A") and "D" in held:
                    gnd = nm.ground(self.x, self.y)
                    if gnd and one_way(self.g.code(cell(self.x), gnd[1])):
                        self.air, self.vy, self.ignore, self.y = True, 0.0, gnd[1], self.y + 0.5
                    elif md.slide:
                        self.slide_t = md.slide_time
                elif edge("A") and not low:   # (in water a jump is a stroke)
                    self.air, self.vy, self.jumps = True, (-md.vs if inw else -md.v0), md.air_jumps
                    self.air_jumped = False
                    self.rise_from = None if inw else (self.t, self.y, hs.JUMP_HOLD, max(md.rise, md.rise_full))
                elif md.backdash and edge(md.backdash):
                    self.bd_t = md.backdash_time
            vx = 0.0
            if self.slide_t > 0:
                vx, self.slide_t, H = self.face * md.slide_speed, self.slide_t - dt, md.crouch_h
            elif self.bd_t > 0:
                vx, self.bd_t = -self.face * md.backdash_dist / md.backdash_time, self.bd_t - dt
            elif crouch:
                H = md.crouch_h
                if d:
                    self.face = d
            elif d:
                self.face, vx = d, d * nm.speed(self.x, self.y)
        else:
            if edge("A") and inw:   # (a stroke; the air jump is ready again)
                self.vy, self.jumps, self.air_jumped = -md.vs, md.air_jumps, False
            elif edge("A") and "D" in held and self.air_jumped and md.dive and not self.diving:
                self.diving, self.dive_d = True, d
            elif edge("A") and self.jumps > 0:
                self.vy, self.jumps, self.air_jumped = -md.v1, self.jumps - 1, True
                self.rise_from = (self.t, self.y, AIR_HOLD, max(md.rise2, md.rise2_full))
            if (self.rise_from and "A" in held and self.vy < 0 and not self.diving and
                    self.t - self.rise_from[0] > self.rise_from[2] + 0.1):   # (A held past the plain press: the full rise)
                left = self.rise_from[3] - (self.rise_from[1] - self.y)
                self.vy = min(self.vy, -math.sqrt(2 * md.gravity * max(0.0, left)))
                self.rise_from = None
            elif self.rise_from and ("A" not in held or self.vy >= 0):
                self.rise_from = None
            vx = self.dive_d * md.dive_vx if self.diving else d * nm.speed(self.x, self.y)
            if d and not self.diving:
                self.face = d
        if vx:
            nx = self.x + vx * dt
            if nm.side_hit(nx, self.y, 1 if vx > 0 else -1, H):
                self.slide_t = 0.0
            else:
                self.x = nx
        if self.air:
            if self.diving:
                self.vy = md.dive_vy
                zb = (self.zx - 8, self.zy - 32, self.zx + 8, self.zy)
                k = KICK_BOX[1 if self.dive_d else 0]   # (the kick's attack box, mirrored facing left)
                k = k if (self.dive_d or self.face) >= 0 else (-k[2], k[1], -k[0], k[3])
                if self.zhp > 0 and hs.overlaps((self.x + k[0], self.y + k[1], self.x + k[2], self.y + k[3]), zb):
                    self.diving, self.vy, self.jumps, self.air_jumped = False, -md.dive_bounce, md.air_jumps, False
                    self.zhp -= 10
                    self.bounces += 1
                    self.mm.put(self.a["Z"] + 0x98, ">f", self.zhp)
                    self.bounce_t = 0.2
            else:
                self.vy = min(self.vy + (md.water_gravity if inw else md.gravity) * dt,
                              md.water_fall if inw else md.fall_max)
            ny = self.y + self.vy * dt
            if self.vy < 0:
                hr = cell(ny - H)
                if hr < cell(self.y - H) and nm.head_row_blocked(self.x, hr):
                    ny, self.vy = (hr + 1) * CELL + H, 0.0
                self.y = ny
            else:
                hit = nm.land(self.x, self.y, ny, self.ignore)
                if hit:
                    if self.diving:
                        self.land_t = self.land_lag
                    self.y, self.air, self.vy, self.ignore, self.diving = hit[0], False, 0.0, None, False
                else:
                    self.y = ny
        else:
            gnd = nm.ground(self.x, self.y)
            if gnd is None:
                self.air, self.vy = True, 0.0
            else:
                self.y = gnd[0]
                push = nm.carry_at(self.x, self.y)   # (a wheel floor moves the position, not the velocity)
                if push and not nm.side_hit(self.x + push * CARRY_V * dt, self.y, push, H):
                    self.x += push * CARRY_V * dt
        self.guarding = bool(md.guard) and all(b in held for b in guard_buttons(md))
        self.lock -= dt
        if nm.hurts_at(self.x, self.y, H) and self.lock <= 0:
            self.hp, self.lock = self.hp - 5, 0.6
        for ln in self.lanes:
            if self.t >= ln.get("next", ln.get("start", 0.0)):
                ln["next"] = self.t + ln["every"]
                self.shots.append(dict(x=ln["x"], y0=ln["y0"], y1=ln["y1"], w=ln.get("w", 12), vx=ln["vx"]))
        hb = (self.x - md.half_w, self.y - H, self.x + md.half_w, self.y - 1)
        for sh in list(self.shots):
            sh["x"] += sh["vx"] * dt
            b = (sh["x"] - sh["w"] / 2, sh["y0"], sh["x"] + sh["w"] / 2, sh["y1"])
            if hs.overlaps(b, hb):
                if self.guarding and (sh["x"] - self.x) * self.face > 0:
                    self.shots.remove(sh)
                    continue
                if self.lock <= 0:
                    self.hp, self.lock = self.hp - 10, 0.6
                self.shots.remove(sh)
            elif sh["x"] < -100 or sh["x"] > self.g.w * CELL + 100:
                self.shots.remove(sh)
        self.step_warps(edge)
        if self.enemy_contact and self.zhp > 0 and self.lock <= 0 and \
                hs.overlaps(hb, (self.zx - 8, self.zy - 32, self.zx + 8, self.zy)):
            self.hp, self.lock = self.hp - 10, 0.6
        self.prev = list(self.held)
        self.state = 22 if self.diving else 10 if self.slide_t > 0 else 6 if self.bd_t > 0 else 11 if self.air \
            else 20 if self.land_t > 0 else 8 if H < md.height else 2 if vx else 1
        self.H = H
        self.write()

    def step_warps(self, edge):
        """Mirrors: RT in an end's zone (end a; end b too in mode 2) warps 0.4 s later; AUTO end a warps on entry;
        SWON ones only with "on"."""
        if self.warp_to is not None:
            if self.t >= self.warp_to[0]:
                self.x, self.y = self.warp_to[1]
                self.air, self.vy, self.warp_to = False, 0.0, None
                self.warped += 1
            return
        for w in self.warps:
            if w.get("tag") == "SWON" and not w.get("on"):
                continue
            ends = [(w["a"], w["b"])] + ([(w["b"], w["a"])] if w.get("mode") == 2 and w.get("tag") != "AUTO" else [])
            for (ax, ay), dest in ends:
                inside = abs(self.x - ax) <= AUTO_ZONE[0] and abs(self.y - ay) <= AUTO_ZONE[1] and not self.air
                if inside and (edge("RT") or (w.get("tag") == "AUTO" and (ax, ay) == tuple(w["a"]))):
                    self.warp_to = (self.t + 0.4, (float(dest[0]), float(dest[1])))
                    return

    def swing(self):
        """An attack press: each closed wall whose hit box is within 44 px in front loses a hit; at 0 it breaks."""
        reach = (self.x + self.face * 4, self.y - 40, self.x + self.face * 44, self.y - 1)
        reach = (min(reach[0], reach[2]), reach[1], max(reach[0], reach[2]), reach[3])
        for w in self.walls:
            if w["kind"] == "break" and not w["broken"] and hs.overlaps(reach, w["hit"]):
                w["hits"] -= 1
                if w["hits"] <= 0:
                    w["broken"] = True
                    self.rebuild()

    def write(self):
        m, a, md = self.mm, self.a, self.md
        H = getattr(self, "H", md.height)
        m.put(a["P"] + 0x8D4, ">ff", self.x, self.y)
        m.put(a["P"] + 0x980, ">4f", -md.half_w, -H, md.half_w, -1.0)
        m.put(0x42000000 + 0x250, ">i", 1 if self.face < 0 else 0)
        m.put(0x42000000 + 572, ">i", getattr(self, "state", 1))
        m.put(a["PB"] + 4, ">f", self.hp)
        r = self.recs
        m.put(r + 0x40 + 8, ">4f", self.x - md.half_w, self.y - H, self.x + md.half_w, self.y - 1)
        g = (self.x + self.face * 4, self.y - H, self.x + self.face * 14, self.y - 1) if self.guarding else \
            (-9000.0, -9000.0, -8990.0, -8990.0)
        m.put(r + 0x340 + 8, ">4f", *g)
        sh = min(self.shots, key=lambda s: abs(s["x"] - self.x)) if self.shots else None
        b = (sh["x"] - sh["w"] / 2, sh["y0"], sh["x"] + sh["w"] / 2, sh["y1"]) if sh else (-9000.0, -9000.0,
                                                                                          -8990.0, -8990.0)
        m.put(r + 0x200 + 0x40 + 8, ">4f", *b)
        zx = self.zx if self.zhp > 0 else -4000.0
        m.put(r + 0x100 + 0x40 + 8, ">4f", zx - 8, self.zy - 32, zx + 8, self.zy)
        if self.zvx:   # (a walking zombie: its position too)
            m.put(a["Z"] + 0x58, ">ff", zx, self.zy)
        m.put(r + 0x200 + 4, ">I", 0x4000000A)


def sim_nav(grid, model, x, y, **kw):
    react = kw.pop("react", True)
    warps = kw.pop("warps", ())
    game = SimGame(grid, model, x, y, warps=warps, **kw)
    sn = hs.Sense(game.mm)
    logs = []
    act = hs.Actor(sn, game, grid, 1, sleep=game.sleep, now=game.now, log=logs.append)
    walls = kw.get("walls", ())
    closed = [w["box"] for w in walls if w["kind"] == "break" and not w["broken"]]
    pg = WallGrid(grid, closed) if closed else grid   # (as the game's grid: a closed wall's cells are solid)
    nav = Nav(act, NavMap(pg, model, warps, walls), react=react, log=logs.append)
    nav.wall_state = game.wall_state
    return game, nav, logs


def kinds(path):
    return [p[3]["kind"] for p in path]


def selftest():
    soma = Model(1, path=os.devnull)
    assert soma.guard == "RB" and abs(soma.v0 - 273.5) < 0.5 and soma.air_jumps == 1, (soma.guard, soma.v0)
    plain = Model(3, path=os.devnull)
    noslide = Model(3, path=os.devnull, extra={"slide": None})
    single = Model(3, path=os.devnull, extra={"air_jumps": 0})
    assert not plain.guard and plain.height == 43.0
    assert surface(0x33, 10, 0) == 168 and surface(0x03, 10, 0) == 160 and surface(0x35, 10, 0) == 160
    assert hurts(0x04) and hurts(0x05) and hurts(0x15) and not hurts(0x25) and not hurts(0x35) and not hurts(0x07)

    def plan_xy(rows, m, sx, gx, gy=None, warps=(), room=None, **kw):
        g = ascii_grid(rows, **kw)
        nm = NavMap(g, m, warps)
        floor = [r for r in range(g.h) if g.code(sx, r) & 1][0]
        st = nm.node_at(sx * 16 + 8, floor * 16)
        assert st, ("no start", sx)
        if room is not None:
            return nm, nm.plan(st["key"], lambda n: n["room"] == room and not n["low"])[0]
        gy = gy if gy is not None else [r for r in range(g.h) if g.code(gx, r) & 1 and not g.code(gx, r - 1) & 3][0]
        X, Y = gx * 16 + 8, gy * 16
        return nm, nm.plan(st["key"], lambda n: math.hypot(n["x"] - X, n["y"] - Y) <= 12, (X, Y))[0]

    # 1. flat: walks only
    c = course(40)
    nm, p = plan_xy(rows_of(c), plain, 4, 30)
    assert p and set(kinds(p)) == {"walk"} and len(p) == 26, kinds(p)
    # 2. spike pits: 3 wide -> a jump, 7 wide -> the air jump, 12 wide -> no route
    for width, want in ((3, "jump1"), (7, "jump2"), (12, None)):
        c = course(44)
        rect(c, 15, 16, 14 + width, 16, "^")
        nm, p = plan_xy(rows_of(c), plain, 4, 34)
        if want is None:
            assert p is None, (width, kinds(p))
        else:
            jumps = [mv["jumps"] for _, _, _, mv in p if mv["kind"] == "jump"]
            assert p and jumps and max(jumps) == int(want[-1]), (width, [fmt_move(x[3]) for x in p])
            assert all(nm.nodes[k]["x"] < 15 * 16 or nm.nodes[k]["x"] > (15 + width) * 16 for _, k, _, _ in p)
    nm, p = plan_xy(rows_of(c), single, 4, 34)
    assert p is None
    # 3. ledges: 3 cells -> one jump; 5 cells -> the air jump; 8 cells -> no route
    for hgt, want in ((3, 1), (5, 2), (8, None)):
        c = course(40)
        rect(c, 20, 16 - hgt, 38, 15, "#")
        nm, p = plan_xy(rows_of(c), plain, 4, 30)
        if want is None:
            assert p is None, hgt
        else:
            jm = [mv for _, _, _, mv in p if mv["kind"] == "jump"]
            assert jm and max(mv["jumps"] for mv in jm) == want, (hgt, [fmt_move(x[3]) for x in p])
    # 3b. a 4-cell (64 px) ledge: the 0.3 s hold clears it by 0.5 px (refused, CLIMB_MARGIN), A held to the apex by 10 px
    c = course(40)
    rect(c, 20, 12, 38, 15, "#")
    nm, p = plan_xy(rows_of(c), plain, 4, 30)
    assert p, "4-cell ledge: no route"
    a1 = nm.fly(18 * 16 + 8, 16 * 16, 1, release=None, jumps=1, start="jump")
    a2 = nm.fly(18 * 16 + 8, 16 * 16, 1, release=None, jumps=1, start="jump", full=True)
    assert (a1 is None or not a1.key or a1.key[1] != 12) and a2 and a2.key and a2.key[1] == 12, (a1 and a1.key, a2 and (a2.key, a2.x, a2.y))
    assert any(mv.get("full") or mv.get("jumps") == 2 for _, _, _, mv in p if mv["kind"] == "jump"), [fmt_move(x[3]) for x in p]
    # 3c. Chapter 1 room 41's upper ledge (cells shifted): 3 cells up and 6 across, a ledge 6 cells over the target
    # caps the air jump at its top; pressed 16-32 px into the fall it lands (without the late press: no route)
    global LATE_AIR
    c = course(30, h=30, floor=26)
    rect(c, 17, 16, 25, 16, "#")
    rect(c, 6, 13, 10, 13, "#")
    rect(c, 9, 7, 14, 7, "#")
    late_keep = LATE_AIR
    try:
        LATE_AIR = ()
        assert plan_xy(rows_of(c), soma, 17, 8, 13)[1] is None, "3c: reached without the late air jump"
    finally:
        LATE_AIR = late_keep
    nm, p = plan_xy(rows_of(c), soma, 17, 8, 13)
    assert p and any(mv.get("late") for _, _, _, mv in p), p and [fmt_move(x[3]) for x in p]
    # 3d. a 7-cell (112 px) ledge with a short air jump (rise2 30, rise2_full 50): x2 with the plain press tops out at
    # 94.5 px, x2 full with the air jump pressed AIR_HOLD at 104.9; only A held to the air jump's top (124.9) lands.
    # Planned that way, and driven in SimGame (A held to each top)
    hj = Model(3, path=os.devnull, extra={"rise2": 30.0, "rise2_full": 50.0})
    c = course(40)
    rect(c, 20, 9, 38, 15, "#")
    assert plan_xy(rows_of(c), Model(3, path=os.devnull, extra={"rise2": 30.0, "rise2_full": 30.0}), 4, 30)[1] is None
    nm, p = plan_xy(rows_of(c), hj, 4, 30)
    assert p and any(mv.get("full") and mv.get("jumps") == 2 for _, _, _, mv in p), p and [fmt_move(x[3]) for x in p]
    game, nav, logs = sim_nav(ascii_grid(rows_of(c)), hj, 4 * 16 + 8, 256.0, char=3)
    ok, why = nav.goto(lambda n: n["key"] == (30, 9), "the 7-cell ledge", (30 * 16 + 8, 144), timeout=30)
    assert ok and game.y == 144.0, (why, game.y, logs[-8:])
    # and back down: a fall
    c = course(40)
    rect(c, 20, 13, 38, 15, "#")
    nm, p = plan_xy(rows_of(c), plain, 30, 4)
    assert p and "fall" in kinds(p) and "jump" not in kinds(p), kinds(p)
    # 3e. a deep shaft (work/netpos --tall, GTC 17 2026-12-15): off a ledge 406 cells (6496 px) down to the floor, ~14 s
    # of fall at the 480 px/s cap. The 4 s flight limit found no fall edge (no route down) and run_move's 5 s landing
    # wait gave up in mid-air; NavMap.fall_t and the wait sized to the drop plan and drive it (SimGame)
    c = course(30, h=420, floor=414)
    rect(c, 1, 8, 12, 8, "#")
    g = ascii_grid(rows_of(c))
    nm = NavMap(g, soma)
    assert nm.fly(12 * 16 + 8, 128, 1, release=16, start="walk") is None   # (the usual 4 s: still falling)
    a = nm.fly(12 * 16 + 8, 128, 1, release=16, start="walk", max_t=nm.fall_t(128))
    assert a and a.key == (13, 414) and 13.0 < a.t < 15.0, a and (a.key, a.t)
    nm, p = plan_xy(rows_of(c), soma, 4, 20)
    assert p and "fall" in kinds(p), p and [fmt_move(x[3]) for x in p]
    game, nav, logs = sim_nav(g, soma, 4 * 16 + 8, 128.0, char=1)
    ok, why = nav.goto(lambda n: n["key"] == (20, 414), "the shaft's floor", (20 * 16 + 8, 414 * 16), timeout=40)
    assert ok and game.y == 414 * 16, (why, game.y, logs[-6:])
    # 4. a low tunnel (16 px): slides; without a slide no route
    c = course(40)
    rect(c, 15, 0, 25, 14, "#")
    nm, p = plan_xy(rows_of(c), plain, 4, 32)
    assert p and "slide" in kinds(p), kinds(p)
    assert sum(1 for n in nm.nodes.values() if n["low"]) == 11
    nm, p = plan_xy(rows_of(c), noslide, 4, 32)
    assert p is None
    # 5. a one-way floor: jump up through it, then drop down through it
    c = course(40)
    rect(c, 10, 12, 14, 12, "=")
    nm, p = plan_xy(rows_of(c), plain, 4, 12, 12)
    assert p and p[-1][1][1] == 12 and any(mv["kind"] == "jump" and b[1] == 12 for _, b, _, mv in p), [fmt_move(x[3]) for x in p]
    st = nm.nodes[(12, 12)]
    nm2, p2 = nm, nm.plan((12, 12), lambda n: n["key"] == (12, 16))[0]
    assert p2 and kinds(p2) == ["drop"], [fmt_move(x[3]) for x in p2]
    # 6. rooms: left 1, right 2
    c = course(40)
    g = ascii_grid(rows_of(c), room=lambda cx, cy: 1 if cx < 20 else 2)
    nm = NavMap(g, plain)
    p, _ = nm.plan((4, 16), lambda n: n["room"] == 2)
    assert p and nm.nodes[p[-1][1]]["room"] == 2 and p[-1][1][0] == 20
    count, links = nm.rooms()
    assert (1, 2) in links and count[1] == 19 and count[2] == 19, (count, links)
    # 7. a warp mirror across a full wall
    c = course(40)
    rect(c, 20, 0, 20, 15, "#")
    nm, p = plan_xy(rows_of(c), plain, 4, 30)
    assert p is None
    w = [dict(a=(8 * 16 + 8, 256.0), b=(30 * 16 + 8, 256.0), mode=1)]
    nm, p = plan_xy(rows_of(c), plain, 4, 34, warps=w)
    assert p and "warp" in kinds(p), kinds(p)
    # 8. a slope ramp up to a plateau: walks only
    c = course(40)
    rect(c, 13, 13, 38, 15, "#")
    c[15][10], c[14][11], c[13][12] = "A", "A", "A"
    rect(c, 11, 15, 12, 15, "#")
    c[14][12] = "#"
    rows = ["".join({"A": "."}.get(ch, ch) for ch in r) for r in c]
    g = ascii_grid(rows)
    for (x, y) in ((10, 15), (11, 14), (12, 13)):
        g.codes[y * g.w + x] = 0x41
    nm = NavMap(g, plain)
    p, _ = nm.plan((4, 16), lambda n: n["key"] == (20, 13), (20 * 16 + 8, 208))
    assert p and set(kinds(p)) == {"walk"}, [fmt_move(x[3]) for x in p] if p else None
    # 9. standing on 0x05 is fine, walking into it from the side is not
    c = course(30)
    rect(c, 10, 16, 12, 16, "s")
    nm, p = plan_xy(rows_of(c), plain, 4, 20)
    assert p and set(kinds(p)) == {"walk"}
    # 9b. an air move that missed twice is left out of the plans (dearer after one miss)
    c = course(30)
    rect(c, 10, 16, 12, 16, "^")
    nmf, p = plan_xy(rows_of(c), plain, 4, 20)
    air = [x for x in p or () if x[3]["kind"] not in ("walk", "slide")]
    assert air, [fmt_move(x[3]) for x in p] if p else None
    a0 = air[0]
    goal20 = lambda n: n["key"] == p[-1][1]
    assert nmf.fail_move(a0[0], a0[1], a0[3]) == 1 and nmf.fail_cost(a0[0], a0[1], 1.0, a0[3]) == 1.0 + NavMap.FAIL_COST
    assert nmf.fail_move(a0[0], a0[1], a0[3]) == 2 and nmf.fail_cost(a0[0], a0[1], 1.0, a0[3]) is None
    assert nmf.fail_cost(a0[0], a0[1], 1.0, a0[3], now=time.monotonic() + NavMap.FAIL_FORGET + 1) == \
        1.0 + 2 * NavMap.FAIL_COST   # (planned again later, still dearer)
    assert nmf.fail_move(a0[0], a0[1], dict(kind="walk", d=1)) == 0   # (walks are not counted)
    # hits with no source at one spot become a hurt area the plans avoid (GC3 2026-12-07)
    hx, hy = a0[0][0] * 16.0 + 8, a0[0][1] * 16.0 + 8
    assert not nmf.hurts_at(hx, hy, nmf.H)
    assert [nmf.note_hit(hx, hy), nmf.note_hit(hx + 3, hy), nmf.note_hit(hx - 2, hy + 1)] == [False, False, True]
    assert nmf.hurts_at(hx, hy, nmf.H) and not nmf.hurts_at(hx + 200, hy, nmf.H) and not nmf.cache
    assert nmf.fly(hx, hy, 1, release=None, jumps=1, start="walk") is not None   # (a plan from inside the area)
    assert nmf.note_hit(hx, hy) is False and len(nmf.learned_hurt) == 1   # (the area already covers it)
    # trap gimmicks (iron maidens): the object's box becomes a hurt area the plans avoid, replaced on each set
    import struct as _st

    class _TM:   # (a fake guest memory: u32 / f32 words at addresses)
        def __init__(self, words):
            self.w = words

        def u32(self, a):
            return self.w.get(a, 0)

        def f32(self, a):
            v = self.w.get(a)
            return _st.unpack(">f", _st.pack(">I", v))[0] if v is not None else float("nan")

    def _fw(v):
        return _st.unpack(">I", _st.pack(">f", v))[0]
    tt = TRAP_TYPES[0x821E6698]
    o = 0x1000

    def maiden(kind, x, y, box=True, state=2):
        w = {o + 0xF0: kind, o + 0xE4: state, o + 0xE8: _fw(x), o + 0xEC: _fw(y)}
        if box:
            w.update({o + 0xF8: _fw(x - 8), o + 0xFC: _fw(y - 32), o + 0x100: _fw(x + 8), o + 0x104: _fw(y)})
        return _TM(w)
    assert trap_box(maiden(0, 450.0, 711.0), o, tt) == ((442.0, 679.0, 458.0, 711.0), 2)
    assert trap_box(maiden(0, 450.0, 711.0, box=False, state=4), o, tt) == ((442.0, 679.0, 458.0, 711.0), 4)   # default
    assert trap_box(maiden(1, 450.0, 711.0), o, tt) is None and trap_box(_TM({}), o, tt) is None   # (kind 1; unread)
    tz = traps_hurt([(442.0, 679.0, 458.0, 711.0)])
    assert tz == [(432.0, 673.0, 468.0, 717.0)], tz
    nmf.learned_hurt.append((1.0, 1.0, 2.0, 2.0))
    n_lh = len(nmf.learned_hurt)
    tx, ty = hx + 400.0, hy
    nmf.cache[1] = 2
    assert not nmf.hurts_at(tx, ty, nmf.H) and nmf.set_traps([(tx - 18, ty - 38, tx + 18, ty + 6)]) is True
    assert nmf.hurts_at(tx, ty, nmf.H) and not nmf.hurts_at(tx + 60, ty, nmf.H) and not nmf.cache
    assert nmf.set_traps([(tx - 18, ty - 38, tx + 18, ty + 6)]) is False and len(nmf.learned_hurt) == n_lh + 1
    assert nmf.set_traps([]) is True and not nmf.hurts_at(tx, ty, nmf.H) and len(nmf.learned_hurt) == n_lh   # (gone)
    # a move that starts inside a trap area may leave it but not cross to its far side (start-in exemption by distance)
    bxx = (tx - 18, ty - 38, tx + 18, ty + 6)
    nmf.set_traps([bxx])
    nmf._start_in = {bxx: 10.0}
    assert nmf.hurts_at(tx + 14, ty, nmf.H) is False and nmf.hurts_at(tx + 10, ty, nmf.H) is False   # (not closer than the start)
    assert nmf.hurts_at(tx, ty, nmf.H) is True and nmf.hurts_at(tx - 4, ty, nmf.H) is True   # (closer to the centre than the start: the area counts)
    nmf._start_in = {}
    cxx = (tx + 200 - 18, ty - 38, tx + 200 + 18, ty + 6)   # (a second maiden found later: the first stays planned around)
    nmf.set_traps([bxx, cxx])
    assert nmf.hurts_at(tx, ty, nmf.H) and nmf.hurts_at(tx + 200, ty, nmf.H)
    nmf.set_traps([cxx])
    assert not nmf.hurts_at(tx, ty, nmf.H) and nmf.hurts_at(tx + 200, ty, nmf.H)
    nmf.set_traps([])
    p2, _ = nmf.plan(p[0][0], goal20)
    assert not p2 or not any(x[0] == a0[0] and x[1] == a0[1] and fmt_move(x[3]) == fmt_move(a0[3]) for x in p2), \
        [fmt_move(x[3]) for x in p2]
    # 10. the dodge chooser
    m = plain
    hb = (96.0, 216.0, 104.0, 255.0)
    low = [dict(box=(150.0, 244.0, 162.0, 256.0), vx=-200.0, vy=0.0)]
    high = [dict(box=(150.0, 214.0, 162.0, 228.0), vx=-200.0, vy=0.0)]
    away = [dict(box=(150.0, 244.0, 162.0, 256.0), vx=200.0, vy=0.0)]
    assert choose(hb, 100.0, 256.0, 1, 0, away, m) is None
    assert choose(hb, 100.0, 256.0, 1, 0, low, m)[0] == "jump", choose(hb, 100.0, 256.0, 1, 0, low, m)
    assert choose(hb, 100.0, 256.0, 1, 0, high, m)[0] == "crouch"
    alu = Model(2, path=os.devnull)
    assert choose(hb, 100.0, 256.0, 1, 0, low, alu)[0] == "guard"
    assert choose(hb, 100.0, 256.0, -1, 0, low, alu)[0] == "jump"   # (facing away: the guard can't take it)
    # in-place dodges that keep failing (live F4R 2026-12-07: Soma "guard"ed without a guard soul at x 1082, 6 hits)
    assert choose(hb, 100.0, 256.0, 1, 0, low, alu, skip=("guard",))[0] == "jump"
    assert choose(hb, 100.0, 256.0, 1, 0, high, m, skip=Nav.IN_PLACE)[0] not in Nav.IN_PLACE
    soma = Model(1, path=os.devnull)
    assert soma.guard == "RB", soma.guard   # (offered from the override: needs a guard soul nobody checks)
    _g, navd, logd = sim_nav(ascii_grid(rows_of(course(30))), soma, 100.0, 256.0)
    navd._dodge = lambda opt, me, th, t, d=0: setattr(navd, "hits", navd.hits + 1)   # (each dodge takes a hit)
    me_ = dict(x=100.0, y=256.0, face=1)
    navd.dodge("guard", me_, low, 0.2)
    assert navd.dodge_off() == ("guard",), navd.dodge_off()
    assert choose(hb, 100.0, 256.0, 1, 0, low, soma, skip=navd.dodge_off())[0] != "guard"
    navd.dodge("crouch", me_, high, 0.2)   # (a second in-place hit within 3 s: stop/crouch off too, for 3 s)
    assert set(navd.dodge_off()) == set(Nav.IN_PLACE), navd.dodge_off()
    _g.sleep(3.2)
    assert navd.dodge_off() == ("guard",), navd.dodge_off()   # (stop/crouch back; the guard stays off)
    navd.dodge("jump", me_, low, 0.2)   # (a hit during a moving dodge proves nothing about the in-place ones)
    assert navd.dodge_off() == ("guard",) and any("no guard dodges" in l for l in logd), logd
    pit = course(30)
    rect(pit, 7, 16, 28, 16, "^")
    nmp = NavMap(ascii_grid(rows_of(pit)), m)
    assert choose(hb, 100.0, 256.0, 1, 0, low, m, nmp)[0] == "jump"   # (straight up lands where it started)
    assert choose(hb, 100.0, 256.0, 1, 1, low, m, nmp)[0] != "jump"   # (walking right: it would land in spikes)
    print("nav plan tests ok (flat, pits, ledges, fall, tunnel, one-way, rooms, mirror, slope, 0x05, chooser)")

    # 11. driven in the simulated game: a course with a step, a spike pit, a tunnel and a 5-cell ledge
    c = course(90, 24, 20)
    rect(c, 14, 17, 89, 19, "#")                    # a 3-cell step at col 14
    rect(c, 24, 17, 26, 17, "^")                    # a spike pit, 3 wide, in the step's top row
    rect(c, 24, 18, 26, 19, "#")
    rect(c, 36, 0, 44, 15, "#")                     # a tunnel, 16 px high, cols 36-44
    rect(c, 60, 12, 88, 16, "#")                    # a 5-cell ledge at col 60
    g = ascii_grid(rows_of(c), room=lambda cx, cy: 1 if cx < 50 else 2)
    game, nav, logs = sim_nav(g, plain, 4 * 16 + 8, 320.0, char=3)
    ok, why = nav.goto(lambda n: n["key"] == (75, 12), "the ledge top", (75 * 16 + 8, 192), timeout=60)
    assert ok and nav.hits == 0, (why, logs[-12:])
    assert abs(game.x - (75 * 16 + 8)) < 20 and game.y == 192.0, (game.x, game.y)
    used = {p for mv in nav.moves for p in ("slide", "jump x2", "jump R") if mv.startswith(p)}
    assert used == {"slide", "jump x2", "jump R"}, (used, logs)
    # 11b. driven: 3c's ledge under a ledge, the air jump pressed into the fall (air_move waits for it)
    c = course(30, h=30, floor=26)
    rect(c, 17, 16, 25, 16, "#")
    rect(c, 6, 13, 10, 13, "#")
    rect(c, 9, 7, 14, 7, "#")
    game, nav, logs = sim_nav(ascii_grid(rows_of(c)), soma, 20 * 16 + 8, 256.0, char=1)
    ok, why = nav.goto(lambda n: n["y"] == 208 and n["x"] < 176, "the ledge under a ledge", (8 * 16 + 8, 208), timeout=30)
    assert ok and game.y == 208.0 and any("into the fall" in mv for mv in nav.moves), (why, nav.moves, logs[-8:])
    print("nav drive: " + why)
    # the air-move trace: one JSON line per jump, with the real ticks next to the planner's arc
    import tempfile
    global TRACE_AIR
    tf = os.path.join(tempfile.mkdtemp(), "air.jsonl")
    TRACE_AIR = tf
    try:
        game, nav_t, logs_t = sim_nav(g, plain, 4 * 16 + 8, 320.0, char=3)
        nav_t.air_move(dict(kind="jump", d=1, release=None, jumps=2), nav_t.settle(0.6))
        rows = [json.loads(ln) for ln in open(tf, encoding="utf8")]
        assert len(rows) == 1 and rows[0]["real"] and rows[0]["sim"] and rows[0]["end"] == "landed", rows
        assert any("air trace:" in ln for ln in logs_t), logs_t[-4:]
    finally:
        TRACE_AIR = None
    # and back to room 1 by --room
    nav2 = Nav(nav.a, nav.nm, log=logs.append)
    ok, why = nav2.goto(lambda n: n["room"] == 1 and not n["low"], "room 1")
    assert ok and game.x < 50 * 16, (why, logs[-8:])
    # 12. a projectile lane at the feet: dodged by jumping; at the head: by crouching; Alucard guards
    flat = ascii_grid(rows_of(course(40)))
    lane_low = [dict(x=600.0, y0=244.0, y1=255.0, vx=-160.0, every=1.4, start=0.3)]
    game, nav, logs = sim_nav(flat, plain, 200.0, 256.0, char=3, projectiles=lane_low)
    ok, why = nav.dodge_for(6.0)
    assert ok and "jump" in nav.dodges, (why, logs[-10:])
    game, nav, logs = sim_nav(flat, plain, 200.0, 256.0, char=3, projectiles=lane_low, react=False)
    ok, why = nav.dodge_for(6.0)
    assert not ok and game.hp < 320, why   # (the same lane hits a player that does not react)
    near_lane = [dict(x=280.0, y0=244.0, y1=255.0, vx=-160.0, every=0.7, start=0.0)]
    for react in (True, False):   # (goto's waits before and between moves dodge only where dodging is on)
        game, nav, logs = sim_nav(flat, plain, 200.0, 256.0, char=3, projectiles=near_lane, react=react)
        nav.goto(lambda n: abs(n["x"] - 280.0) <= 8, "x=280", (280.0, 256.0), timeout=12.0)
        assert bool(nav.dodges) == react, (react, nav.dodges, logs[-10:])
    lane_high = [dict(x=600.0, y0=212.0, y1=228.0, vx=-160.0, every=1.4, start=0.3)]
    game, nav, logs = sim_nav(flat, plain, 200.0, 256.0, char=3, projectiles=lane_high)
    ok, why = nav.dodge_for(6.0)
    assert ok and "crouch" in nav.dodges, (why, logs[-10:])
    alu = Model(2, path=os.devnull)
    game, nav, logs = sim_nav(flat, alu, 200.0, 256.0, char=2, projectiles=lane_low, enemy_x=560.0)
    ok, why = nav.block("zombi", 4.0, need_attack=True)
    assert ok, (why, logs[-6:])
    game, nav, logs = sim_nav(flat, plain, 200.0, 256.0, char=3, projectiles=lane_low, enemy_x=560.0)
    ok, why = nav.block("zombi", 2.0)
    assert not ok and "can't block" in why, why
    # 13. walking to a moving goal: an enemy
    game, nav, logs = sim_nav(flat, plain, 100.0, 256.0, char=3, enemy_x=500.0)
    sn = nav.a.sn

    def retarget():
        fr = sn.frame(tries=1)
        e = hs.pick_enemy(fr, "zombi", nav.a.me(fr))
        if not e:
            return None, None, "no zombi"
        ex = e["x"]
        return (lambda n: abs(n["x"] - ex) <= 32), (ex, e["y"]), "zombi within 32"
    ok, why = nav.goto(None, "", timeout=20, retarget=retarget)
    assert ok and abs(game.x - 500) <= 40, (why, game.x)
    print("nav react ok: dodge (jump, crouch), unreacting player hit, Alucard guard, enemy goal")
    # 13b. a long merged walk (120 cells, ~21 s) is not a miss
    long_ = ascii_grid(rows_of(course(130)))
    game, nav, logs = sim_nav(long_, plain, 72.0, 256.0, char=3)
    ok, why = nav.goto(lambda n: n["key"] == (124, 16), "far right", (124 * 16 + 8, 256), timeout=60)
    assert ok and ", 0 replans" in why, (why, logs[-4:])
    # 13c. calibrate in the simulated game: plausible numbers; refused under a low ceiling; a measured "no slide"
    open_ = ascii_grid(rows_of(course(40)))
    game, nav, logs = sim_nav(open_, plain, 20 * 16 + 8, 256.0, char=3)
    ok, why, vals = calibrate(nav.a, nav.nm)
    assert ok and abs(vals["walk"] - 90) < 3 and abs(vals["rise"] - 64.5) < 3 and vals["air_jumps"] == 1, (why, vals)
    assert abs(vals["rise2"] - 43.8) < 4 and vals["slide_dist"] > 40 and vals["backdash_dist"] > 20, vals
    assert abs(vals["rise2_full"] - 43.8) < 4, vals   # (this model: no gain from the longer hold)
    game, nav, logs = sim_nav(open_, Model(3, path=os.devnull, extra={"rise2": 30.0, "rise2_full": 50.0}),
                              20 * 16 + 8, 256.0, char=3)
    ok, why, vals = calibrate(nav.a, nav.nm)
    assert ok and abs(vals["rise2"] - 30) < 4 and abs(vals["rise2_full"] - 50) < 4, (why, vals)
    low_c = course(40)
    rect(low_c, 1, 8, 38, 8, "#")
    game, nav, logs = sim_nav(ascii_grid(rows_of(low_c)), plain, 20 * 16 + 8, 256.0, char=3)
    ok, why, vals = calibrate(nav.a, nav.nm)
    assert not ok and "160 px" in why, why
    tmp = os.path.join(os.environ.get("TEMP", "."), "hs_nav_selftest_cal.json")
    save_cal(3, {"walk": 88.0, "slide": None}, tmp)
    mc = Model(3, path=tmp)
    os.remove(tmp)
    assert mc.slide is None and mc.walk == 88.0 and mc.tag["slide"].startswith("[live calibrate"), mc.v
    print("nav review fixes ok: long walk, calibrate (values, low ceiling refused), measured no-slide kept")

    # 15. water: strokes out of a pool onto the dry floor (planned and driven), back in, calibrate --water
    def pool():
        c = course(40, 24, 20)
        rect(c, 1, 14, 14, 19, "#")
        rect(c, 25, 14, 38, 19, "#")
        rect(c, 15, 14, 24, 19, "~")
        return ascii_grid(rows_of(c))
    gp = pool()
    nm = NavMap(gp, plain)
    st = nm.node_at(20 * 16 + 8, 320.0)
    assert st and st["water"], st
    p, _ = nm.plan(st["key"], lambda n: n["key"] == (30, 14), (30 * 16 + 8, 224))
    assert p and "swim" in kinds(p), [fmt_move(x[3]) for x in p] if p else None
    game, nav, logs = sim_nav(gp, plain, 20 * 16 + 8, 320.0, char=3)
    ok, why = nav.goto(lambda n: n["key"] == (30, 14), "out of the pool", (30 * 16 + 8, 224), timeout=40)
    assert ok and game.y == 224.0, (why, logs[-10:])
    ok, why = nav.goto(lambda n: n["key"] == (18, 20), "back in", (18 * 16 + 8, 320), timeout=40)
    assert ok and game.y == 320.0, (why, logs[-10:])
    ok, why, vals = calibrate_water(nav.a, nav.nm)
    assert ok and abs(vals["water_walk"] - 45) < 4 and abs(vals["stroke"] - 32) < 4, (why, vals)
    assert abs(vals["water_gravity"] - 290) < 45 and abs(vals["water_fall"] - 120) < 10, vals
    game, nav, logs = sim_nav(gp, plain, 30 * 16 + 8, 224.0, char=3)
    ok, why, vals2 = calibrate_water(nav.a, nav.nm)
    assert not ok and "pool floor" in why, why
    tmp = os.path.join(os.environ.get("TEMP", "."), "hs_nav_selftest_cal2.json")
    save_cal(3, {"walk": 88.0}, tmp)
    save_cal(3, {"stroke": 30.0}, tmp)
    mc = Model(3, path=tmp)
    os.remove(tmp)
    assert mc.walk == 88.0 and mc.stroke == 30.0, mc.v   # (a water calibration keeps the dry values)
    print("nav water ok: swim out (%s), back in, calibrate --water %s, dry refused" % (
        ", ".join(fmt_move(x[3]) for x in p if x[3]["kind"] == "swim"), vals))
    # 15b. a water collider (Chapter 1's sluice pool B, full) swims as water cells; out of it only the held air jump
    # lands on room 34's 1728 ledge into room 35 (live calibration values of 2026-12-08)
    ch1 = os.path.join(hs.REPO, "projects", "ch1_remake.json")
    if os.path.exists(ch1):
        g1 = hs.Grid.from_level(ch1)
        sg = SolidGrid(g1, [dict(on=True, box=(1296.0, 1776.0, 1712.0, 1904.0), water=True),
                            dict(on=False, box=(1104.0, 1408.0, 1392.0, 1568.0), water=True)])
        assert sg.code(100, 115) == 0x08 and sg.code(100, 110) == 0 and sg.code(108, 115) == g1.code(108, 115) != 0x08
        assert sg.code(75, 92) == g1.code(75, 92)   # (a disabled pool is no water)
        live = Model(1, path=os.devnull, extra={"stroke": 32.5, "water_gravity": 736.9, "water_fall": 173.0, "rise2": 37.0,
                               "rise2_full": 46.9, "rise": 66.9, "gravity": 699.0, "air_jumps": 1})
        nw = NavMap(sg, live)
        sw = [(dk, mv) for dk, c, mv in nw.edges((106, 119)) if dk[1] == 108 and dk[0] >= 107]
        assert sw and all(mv["kind"] == "swim" and mv.get("full") for dk, mv in sw), sw
        assert not [dk for dk, c, mv in NavMap(g1, live).edges((106, 119)) if dk[1] == 108], "dry room 34 climbs?"
        print("nav water collider: pool B stamped as water; swim + held air jump onto the 1728 ledge (%d moves)" % len(sw))

    # 16. warps: tags from a level file; AUTO (zone, no button), SWON off unless on, mode 2 both ways, driven
    tmp = os.path.join(os.environ.get("TEMP", "."), "hs_nav_selftest_level.json")
    gms = [dict(name="warpMirror", x=x, y=256, params="%08x%08x%08x%08x" % (bx, 256, mode, tag))
           for x, bx, mode, tag in ((136, 488, 2, 0x48494445), (136, 488, 1, 0x4155544F), (136, 488, 1, 0x444F4F52),
                                    (136, 488, 1, 0x53574F4E), (136, 488, 5, 0))]
    gms.append(dict(name="attackBreakWall", x=330, y=200, params="0" * 24))
    gms.append(dict(name="attackBreakWall", x=600, y=200, params="%08x" * 7 % (0, 1, 0, 2, 4, 14, 60)))
    gms.append(dict(name="eraseWall", x=50, y=50, params="0" * 16))
    json.dump({"normal": {"gimmicks": gms}}, open(tmp, "w", encoding="utf-8"))
    ws, wl = warps_from_level(tmp), walls_from_level(tmp)
    os.remove(tmp)
    assert [w["tag"] for w in ws] == ["HIDE", "AUTO", "DOOR", "SWON", ""] and ws[4]["mode"] == 0, ws
    assert [w["kind"] for w in wl] == ["break", "break", "hidden"], wl
    assert wl[0]["spot"] == (320, 192) and wl[0]["box"] == (320.0, 192.0, 336.0, 256.0) == wl[0]["hit"], wl[0]
    assert wl[1]["hit"] == (594.0, 196.0, 606.0, 252.0) and wl[1]["box"][:2] == (592.0, 192.0), wl[1]
    c = course(40)
    rect(c, 20, 0, 20, 15, "#")
    gw = ascii_grid(rows_of(c))
    nm = NavMap(gw, plain, [ws[1]])
    assert {k[0] for k in nm.auto_zone} == {7, 8, 9}, sorted(nm.auto_zone)
    assert [mv["kind"] for _, _, mv in nm.edges((8, 16))] == ["warp"]
    p, _ = nm.plan((4, 16), lambda n: n["key"] == (34, 16))
    assert p and kinds(p)[-2:] != [] and any(mv.get("auto") for _, _, _, mv in p), [fmt_move(x[3]) for x in p]
    game, nav, logs = sim_nav(gw, plain, 4 * 16 + 8, 256.0, char=3, warps=[ws[1]])
    ok, why = nav.goto(lambda n: n["key"] == (34, 16), "past the wall", (34 * 16 + 8, 256), timeout=30)
    assert ok and game.warped == 1, (why, logs[-8:])
    assert NavMap(gw, plain, [ws[3]]).plan((4, 16), lambda n: n["key"] == (34, 16))[0] is None   # (SWON: off)
    assert NavMap(gw, plain, [ws[3]], warps_on=True).plan((4, 16), lambda n: n["key"] == (34, 16))[0]
    game, nav, logs = sim_nav(gw, plain, 34 * 16 + 8, 256.0, char=3, warps=[ws[0]])
    ok, why = nav.warp(ws[0])   # (mode 2: entered from end b, RT)
    assert ok and game.warped == 1 and abs(game.x - 136) < 2, (why, logs[-8:])
    game, nav, logs = sim_nav(gw, plain, 4 * 16 + 8, 256.0, char=3, warps=[ws[3]])
    ok, why = nav.warp(ws[3])
    assert not ok and "SWON" in why, why
    print("nav warps ok: tags, AUTO zone and drive, SWON off/on, mode 2 from end b")

    # 17. breakable walls: a route through one breaks it (planned and driven); without breaking no route; live reads
    c = course(40)
    rect(c, 20, 0, 20, 11, "#")   # (over the wall: no way round it)
    gb = ascii_grid(rows_of(c))
    w0 = [dict(i=0, kind="break", spot=(320, 192), box=(320.0, 192.0, 336.0, 256.0), hit=(320.0, 192.0, 336.0, 256.0),
               hits=WALL_HITS, broken=False)]
    nm = NavMap(gb, plain, walls=w0)
    p, _ = nm.plan((4, 16), lambda n: n["key"] == (34, 16), (34 * 16 + 8, 256))
    assert p and "break" in kinds(p), [fmt_move(x[3]) for x in p] if p else None
    assert NavMap(gb, plain, walls=w0, can_break=False).plan((4, 16), lambda n: n["key"] == (34, 16))[0] is None
    gs = WallGrid(gb, [w0[0]["box"]])   # (the game's grid: the closed wall's cells are solid)
    p, _ = NavMap(gs, plain, walls=w0).plan((4, 16), lambda n: n["key"] == (34, 16), (34 * 16 + 8, 256))
    assert p and "break" in kinds(p), [fmt_move(x[3]) for x in p] if p else None
    game, nav, logs = sim_nav(gb, plain, 4 * 16 + 8, 256.0, char=3, walls=w0)
    ok, why = nav.goto(lambda n: n["key"] == (34, 16), "through the wall", (34 * 16 + 8, 256), timeout=40)
    assert ok and game.walls[0]["broken"] and "break W0" in nav.moves, (why, logs[-10:])
    c = course(40)
    rect(c, 1, 0, 38, 12, "#")   # (a low corridor: walked through, several walk steps cross the wall box)
    gl = ascii_grid(rows_of(c))
    game, nav, logs = sim_nav(gl, plain, 4 * 16 + 8, 256.0, char=3, walls=w0)
    ok, why = nav.goto(lambda n: n["key"] == (34, 16), "through the wall", (34 * 16 + 8, 256), timeout=40)
    brk = [ln for ln in logs if "swings" in ln or "already broken" in ln]
    assert ok and len(brk) == 1 and "3 swings" in brk[0], (why, brk)
    game, nav, logs = sim_nav(gb, plain, 4 * 16 + 8, 256.0, char=3, walls=w0)
    ok, why = nav.break_cmd(0)
    assert ok and "3 swings" in why, (why, logs[-6:])
    ok, why = nav.break_cmd(0)
    assert not ok and "already broken" in why, why
    game, nav, logs = sim_nav(gb, plain, 4 * 16 + 8, 256.0, char=3, walls=w0)
    nav.wall_state = lambda i: None   # (no live object: passable afterwards is the proof)
    ok, why = nav.break_cmd(0)
    assert ok and "[inferred]" in why, why
    m_, a_ = hs.synth()
    m_.blocks[0x47000000], m_.blocks[0x47001000] = bytes(0x400), bytes(0x400)
    m_.put(0x40100000 + 20 * 16, ">II", 0x00140014, 0x47000000)
    m_.put(0x40100000 + 21 * 16, ">II", 0x00150015, 0x47001000)
    m_.put(0x47000000, ">I", BWALL_VT)
    for off, v in ((228, 2), (232, 320), (236, 192), (252, 16), (256, 64), (412, 2)):
        m_.put(0x47000000 + off, ">i", v)
    m_.put(0x47001000, ">I", MIRROR_VT)
    for off, v in ((236, 1), (244, 136), (248, 256), (292, 488), (296, 256), (0xE4, 2), (0x1A4, -1)):
        m_.put(0x47001000 + off, ">i", v)
    sn_ = hs.Sense(m_)
    lw, lm = live_walls(sn_), live_warps(sn_)
    assert len(lw) == 1 and lw[0]["hits"] == 2 and not lw[0]["broken"] and lw[0]["box"] == (320, 192, 336, 256), lw
    assert len(lm) == 1 and lm[0]["a"] == (136.0, 256.0) and lm[0]["b"] == (488.0, 256.0) and lm[0]["end"] == -1, lm
    mw = match_live(w0, lw)
    assert mw[0]["live"] and mw[0]["hits"] == 2 and len(mw) == 1, mw
    print("nav walls ok: route breaks W0 (driven), no route without breaking, break / already broken / inferred, "
          "live wall and mirror reads")

    # 18. hop over a standing enemy (its contact hurts), by command and on a walk; backdash x3
    flat = ascii_grid(rows_of(course(40)))
    game, nav, logs = sim_nav(flat, plain, 200.0, 256.0, char=3, enemy_x=400.0, enemy_contact=True, react=False)
    ok, why = nav.hop("zombi")
    assert ok and game.x > 408 and game.hp == 320, (why, game.x, game.hp, logs[-6:])
    game, nav, logs = sim_nav(flat, plain, 200.0, 256.0, char=3, enemy_x=400.0, enemy_contact=True, react=False)
    ok, why = nav.goto(lambda n: n["key"] == (34, 16), "past the zombie", (34 * 16 + 8, 256), timeout=30)
    assert ok and game.hp == 320 and any(mv.startswith("hop") for mv in nav.moves), (why, game.hp, logs[-6:])
    # (--no-fight: an enemy no jump clears is walked through with push_through, the hit taken; refused without it)
    for push in (False, True):
        game, nav, logs = sim_nav(flat, plain, 200.0, 256.0, char=3, enemy_x=400.0, enemy_contact=True, react=False)
        nav.hop_plan = lambda *a, **k: None
        nav.push_through = push
        ok, why = nav.walk_to(34 * 16 + 8, 1)
        if push:
            assert ok and game.x > 408 and str(nav.moves).startswith("['through E") and \
                any("walks through it" in ln for ln in logs), (why, game.x, nav.moves, logs[-4:])
        else:
            assert not ok and "no jump clears" in str(why) and game.x < 400, (why, game.x)
    game, nav, logs = sim_nav(flat, plain, 400.0, 256.0, char=3)
    ok, why = nav.backdash(3)
    assert ok and game.x < 400 - 100, (why, game.x)
    # 19. dive kick: Soma (native), at a zombie (bounce), Charlotte refused; planner edges; chooser
    soma_m = Model(1, path=os.devnull)
    game, nav, logs = sim_nav(flat, soma_m, 200.0, 256.0, char=1)
    ok, why = nav.divekick()
    assert ok and "22" in why, why
    game, nav, logs = sim_nav(flat, soma_m, 200.0, 256.0, char=1, enemy_x=420.0, enemy_contact=True, react=False)
    ok, why = nav.divekick("zombi")
    assert ok and game.bounces == 1 and game.zhp < 50, (why, logs[-6:])
    game, nav, logs = sim_nav(flat, soma_m, 200.0, 256.0, char=1, enemy_x=420.0, enemy_contact=True, react=False)
    ok2, why2 = nav.divekick("zombi", chain=1)
    assert ok2 and game.bounces == 2 and "2 bounces" in why2, why2
    # (live 2026-12-06: a zombie walking at the player hit it during the walk-up, so the hop/dive started late)
    for zx, zv in ((480.0, -30.0), (520.0, -45.0)):
        game, nav, logs = sim_nav(flat, plain, 200.0, 256.0, char=3, enemy_x=zx, enemy_contact=True, react=False,
                                  enemy_vx=zv)
        ok, why = nav.hop("zombi")
        assert ok and game.hp == 320 and game.x > game.zx + 8, (zv, why, game.x, game.zx, game.hp, logs[-4:])
        game, nav, logs = sim_nav(flat, soma_m, 200.0, 256.0, char=1, enemy_x=zx, enemy_contact=True, react=False,
                                  enemy_vx=zv)
        ok, why = nav.divekick("zombi")
        di = next(i for i, ln in enumerate(logs) if "dive at" in ln)
        assert ok and game.bounces >= 1 and not any("hit:" in ln for ln in logs[:di]), (zv, why, logs[-4:])
    walker = why
    # (live ND2/ND3: a zombie walking away turned at its pen wall during the jump and passed under a dive aimed at
    # the jump; the dive is now picked at its start, from the kick's box)
    for ch in (0, 1):
        game, nav, logs = sim_nav(flat, soma_m, 300.0, 256.0, char=1, enemy_x=279.0, enemy_contact=True,
                                  react=False, enemy_vx=-28.0, enemy_bounds=(255.0, 600.0))
        ok, why = nav.divekick("zombi", chain=ch)
        assert ok and game.bounces >= ch + 1 and any(ln.startswith("  dive ") and " at x=" in ln for ln in logs), \
            (ch, why, game.bounces, logs[-6:])
    # (a straight dive at a standing enemy: it stands inside the straight kick's 9 px reach)
    game, nav, logs = sim_nav(flat, soma_m, 200.0, 256.0, char=1, enemy_x=340.0, enemy_contact=True, react=False)
    ok, why = nav.divekick("zombi", straight=True, chain=1)
    assert ok and game.bounces >= 2 and game.hp == 320, (why, game.bounces, game.hp, logs[-6:])
    game, nav, logs = sim_nav(flat, soma_m, 400.0, 256.0, char=1, enemy_x=260.0, enemy_contact=True, react=False)
    ok, why = nav.divekick("zombi", straight=True, chain=1)   # (facing left: the box mirrored)
    assert ok and game.bounces >= 2 and game.hp == 320, (why, game.bounces, game.hp, logs[-6:])
    # (live ND1: one read is one animation frame; the hop keeps clear of every shape seen over 1 s, plus a margin)
    nav.shapes = {7: [(0.0, (-20.0, -40.0, 20.0, 0.0), (-8.0, -32.0, 8.0, 0.0))]}
    zb = nav.keep_clear(dict(handle=7, x=100.0, y=200.0, boxes=[], kind="E"), margin=HOP_MARGIN)
    assert zb == (74.0, 154.0, 126.0, 200.0), zb
    # (live NC11: a second divekick right after the first pressed Jump during the landing (state 20): dropped)
    game, nav, logs = sim_nav(flat, soma_m, 200.0, 256.0, char=1, land_lag=0.3)
    ok, why = nav.divekick()
    ok2, why2 = nav.divekick(straight=True)
    assert ok and ok2 and "22" in why2, (why, why2)
    char_m = Model(7, path=os.devnull)
    game, nav, logs = sim_nav(flat, char_m, 200.0, 256.0, char=7)
    ok, why = nav.divekick()
    assert not ok and "no dive kick" in why, why
    nm = NavMap(flat, soma_m)
    assert "dive" in {mv["kind"] for _, _, mv in nm.edges((10, 16))}
    assert "dive" not in {mv["kind"] for _, _, mv in NavMap(flat, char_m).edges((10, 16))}
    hb = (96.0, 216.0, 104.0, 255.0)
    both = [dict(box=(150.0, 244.0, 162.0, 256.0), vx=-200.0, vy=0.0),
            dict(box=(150.0, 200.0, 162.0, 212.0), vx=-200.0, vy=0.0)]   # (low and at jump height)
    pick = choose(hb, 100.0, 256.0, 1, 0, both, char_m)
    assert pick and pick[0] != "dive", pick
    print("nav hop/backdash/dive ok: chain 1; walking zombie hop + dive (%s); dive after a landing lag; chooser "
          "with both lanes -> %s" % (walker, pick[0]))

    # 14. real levels: the map builds, a far route is found from the player start
    lv = [os.path.join(hs.REPO, "projects", f) for f in ("ch1_remake.json", "test_level_bosses.json",
                                                         "Group Switch Example.json")]
    done = 0
    for path in lv:
        if not os.path.exists(path):
            continue
        g = hs.Grid.from_level(path)
        t0 = time.monotonic()
        nm = NavMap(g, soma, warps_from_level(path), walls_from_level(path))
        p = json.load(open(path, encoding="utf-8"))
        px, py = (p.get("normal") or {}).get("players", [[0, 0]])[0]
        st = None
        for sx in (px, px / 2.0):   # (players' x: px [guess]; LIVE_RESULTS saw editor x = 2 x game x)
            st = nm.node_at(sx, py, 24) or nm.node_near(sx, py, 64)
            if st:
                break
        assert st, (path, px, py)
        rc = nm.reach(st["key"], 1500)
        far = max(rc, key=lambda k: abs(nm.nodes[k]["x"] - st["x"]) + abs(nm.nodes[k]["y"] - st["y"]))
        fx, fy = nm.nodes[far]["x"], nm.nodes[far]["y"]
        route, n = nm.plan(st["key"], lambda nd: nd["key"] == far, (fx, fy))
        assert route and len(rc) >= 40, (path, len(rc))
        count, links = nm.rooms()
        print("nav level %s: %dx%d, %d spots, %d rooms, %d links, %d mirrors; from %s: %d reachable "
              "(of 1500 searched), route to %s %d moves (%s), %.1f s" % (
                  os.path.basename(path), g.w, g.h, len(nm.nodes), len(count), len(links), len(nm.warps),
                  st["key"], len(rc), far, len(route), ",".join(sorted(set(kinds(route)))),
                  time.monotonic() - t0))
        done += 1
    if not done:   # (a release package has no projects/ levels: nothing to check, not a failure)
        print("nav level: skipped (no level under projects/)")
    # collision objects (gimmick bodies) read from a synthetic stage, then planned through
    img = hs.MemImage({})
    stg, vec, lst, arr = 0x40100000, 0x40100100, 0x40100200, 0x40100300
    img.put(hs.STAGE, ">I", stg)
    img.put(stg, ">IIII", 0, vec, vec + 8, 0)
    img.put(vec, ">II", 0, lst)   # (area 0 empty, area 1 holds the three)
    img.put(lst + 20, ">II", arr, arr + 12)
    objs = []
    for i, (fl, box) in enumerate(((0x1, (600.0, 256.0, 760.0, 264.0)),           # a one-way bridge over the pit
                                   (0x3, (240.0, 192.0, 256.0, 256.0)),           # a solid gate
                                   (0x80000003, (100.0, 100.0, 120.0, 120.0)))):  # disabled
        o, shp = 0x40101000 + 0x40 * i, 0x40102000 + 0x40 * i
        img.put(arr + 4 * i, ">I", o)
        img.put(o, ">III", 0x100 + i, fl, shp)
        img.put(shp + 4, ">Iffff", 1, box[0], box[1], box[2], box[3])
        objs.append(o)
    sol = solids_of(hs.Mem(img))
    assert [(s["obj"], s["oneway"], s["solid"], s["on"], s["area"]) for s in sol] == [
        (objs[0], True, False, True, 1), (objs[1], False, True, True, 1), (objs[2], False, True, False, 1)], sol
    assert sol[0]["box"] == (600.0, 256.0, 760.0, 264.0)
    c = course(60)
    rect(c, 38, 16, 46, 18, ".")   # (a 9-cell pit in the floor at x 608-751, too wide to jump, spikes at its bottom)
    rect(c, 38, 19, 46, 19, "^")
    g0 = ascii_grid(rows_of(c))
    st0 = NavMap(g0, soma).node_at(4 * 16 + 8, 16 * 16)
    far = lambda n: n["x"] > 800
    assert not NavMap(g0, soma).plan(st0["key"], far)[0], "the pit should cut the way"
    r1 = NavMap(g0, soma, solids=sol[:1]).plan(st0["key"], far)[0]
    assert r1, "the bridge object should carry the way over the pit"
    nm2 = NavMap(g0, soma, solids=sol)
    assert nm2.g.code(15, 14) == 0x03 and nm2.g.code(41, 16) == 0x01 and nm2.g.code(6, 6) == g0.code(6, 6)
    class _Sn:
        mem = hs.Mem(img)
    ticks = []

    def _move(s):   # (between the two reads the bridge slides 8 px: a moving floor)
        ticks.append(s)
        img.put(0x40102000 + 8, ">f", 608.0)
    still = still_solids(_Sn(), 0.5, sleep=_move)
    assert ticks == [0.5] and [s["obj"] for s in still] == objs[1:], still
    img.put(0x40102000 + 8, ">f", 600.0)
    lab = label_solids([dict(s) for s in sol], [("candle", 650, 250, ""), ("+shutterV", 248, 200, ""),
                                                ("elevator", 0, 0, "")])
    assert [s["label"] for s in lab] == ["candle @650,250", "shutterV @248,200", ""], lab
    # wheel floors (0x25 pushes left, 0x35 right; Chapter 1's wheel rooms)
    assert [carry(c) for c in (0x25, 0x35, 0x01, 0x05, 0x15, 0x33, 0x2D)] == [-1, 1, 0, 0, 0, 0, 0]
    g = ascii_grid(rows_of(course(40)))
    for x in range(8, 30):
        g.codes[16 * g.w + x] = 0x35
    nm = NavMap(g, plain)
    assert nm.carry_at(200.0, 256.0) == 1 and nm.carry_at(200.0, 230.0) == 0 and nm.carry_at(80.0, 256.0) == 0
    assert abs(nm.walk_speed(200.0, 256.0, 1) - (plain.walk + 60)) < 0.1
    assert abs(nm.walk_speed(200.0, 256.0, -1) - (plain.walk - 60)) < 0.1
    game, nav, logs = sim_nav(g, plain, 200.0, 256.0)
    game.sleep(1.0)
    assert 255 < game.x < 265, game.x   # (standing still: carried 60 px in 1 s)
    t0, x0 = game.now(), game.x
    nav.settle(1.5)
    assert game.now() - t0 < 0.3 and game.x - x0 < 15, (game.now() - t0, game.x - x0)   # (no waiting on it)
    game.hold(["A"])
    game.sleep(0.1)
    x0 = game.x
    game.sleep(0.2)
    assert game.air and abs(game.x - x0) < 0.01, (game.x, x0)   # (a jump straight up takes none of the push)
    game.hold([])
    game.sleep(1.0)
    ok, res = nav.walk_to(150.0, -1)
    assert ok, res   # (against the push: 30 px/s, inside its time limit)
    print("nav wheel floors: push read, walk speeds, no settle wait, jump unmoved, a walk against the push arrives")
    print("nav solids: 3 objects read (one-way, solid, disabled), the bridge crosses a 9-cell pit, the gate is cells")
    print("nav selftest ok")
