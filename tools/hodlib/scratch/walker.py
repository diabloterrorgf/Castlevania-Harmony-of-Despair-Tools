"""Milestone M2: movement for from-scratch enemies, as PowerPC guest code (FROM_SCRATCH_ENEMY_DESIGN.md "M2 results").

Nothing here is copied from an existing enemy. The exe does the physics as it does for every DLC enemy; our code only
asks for it and decides, through the engine's functions:

  collision + gravity   a body box from a rectangle (the DLC way: +668..+680 = {l, t, r, b}, +688 = 1; the exe's
                        sub_82243B90 makes the head, feet and wall points from it and sets its +293, so its
                        sub_82243EA8 collides the enemy with the map every frame), and gravity on through the
                        library's s163 (the exe applies it only while the enemy collides). m2_box is our library's
                        "request a box" (DLC enemies store those fields themselves).
  walking               the velocity through the library's s129 / s123 (get, then set vx and keep the exe's vy, which
                        holds its gravity), the walk animation through s199, the facing through s186 (part +48: 0 = the
                        art's own facing, left; 2 = mirrored, right).
  wall / ledge probes   the exe's own read-only map services, the ones it hands every enemy object (+76 CellCodeAt
                        0x823C2178, +80 / +84 the left / right wall tests 0x8225B080 / 0x8225B0C8, +92 the floor test
                        0x8225B150), called from our code with the Xbox ABI through those pointers, with the probe rules
                        of tools/enemyai/hodai_game.h (the DLC engine's wall_ahead / ledge_ahead: the wall points of
                        the box 2 px ahead at the feet's floor push, the slope skips; the ledge probe 12 px ahead with
                        the step-down, the deeper probe and the slope foot), as hodlib/aiscenarios.py ports them.
  random pauses         the exe's RandInt service (+17396, channel +17404), as the zombie uses it.
  the patrol (s7)       walk; turn at walls, and at ledges unless the spec says "walk off"; stop briefly now and then.

The enemy's own fields (from +17600, guestlib.BASE_SIZE): see F_*. Library routines (not vtable slots: functions of
our library that the behaviour calls): m2_box, m2_face, m2_set_vx, m2_set_anim, m2_rand, m2_cell, m2_floor, m2_wall,
m2_slope, m2_wall_ahead, m2_ledge_ahead.
"""
import struct

from .. import aiscenarios

OWN = 17600                       # guestlib.BASE_SIZE: the enemy's own fields start here
F_DIR, F_STATE, F_TIMER, F_ANIM, F_COOL, F_TURNS, F_PAUSES = (OWN + 4 * i for i in range(7))
STATE_NEW, STATE_WALK, STATE_PAUSE = 0, 1, 2
SVC_CELL, SVC_WALL_L, SVC_WALL_R, SVC_FLOOR, SVC_RANDINT, RAND_KEY = 76, 80, 84, 92, 17396, 17404
BOX_DATA, BOX_PENDING = 668, 688
S_GETVEL, S_SETVEL, S_SETGRAVITY, S_FLIP, S_SETANIM = 129, 123, 163, 186, 199
# hodai_game.h / aiscenarios: kWallBeyond, kFloorX, kFloorY, kBackMax, kLedgeMargin, kDrop, kNearGround
WALL_BEYOND, FLOOR_X, FLOOR_Y, BACK_MAX, LEDGE_MARGIN, DROP, NEAR_GROUND = 2, 12, 6, 10, 2, 16, 8
# the slope codes at which the game's wall points take no push
SLOPES = tuple(sorted(aiscenarios.WALL_SLOPES))
LEDGES = ("turn", "walk off")


class WalkError(ValueError):
    pass


def box_points(l, t, r, b):
    """The points the game tests for a body's box (aiscenarios.box_points): (walls [(|x|, y)], feet [(x, y)])."""
    return aiscenarios.box_points(l, t, r, b)[1:]


def box_from_hitbox(hb, half=None):
    """The collision rectangle from a frame's hitbox 0 relative to the pivot (x0, y0, x1, y1): {l, t + 1, r, b + 1},
    the rule the zombie's own code uses for its box (ENEMY_AI.md 1.6), made symmetric about the pivot (the exe's box is
    symmetric anyway but for its centre foot) and at most 25 px a side (the exe clamps its wall and side-feet x there).
    half: the author's half width instead of the hitbox's (a walker's feet; see BACK_MAX)."""
    x0, y0, x1, y1 = (int(v) for v in hb)
    hw = min(max(-x0, x1, 1) if half is None else int(half), 25)
    return (-hw, y0 + 1, hw, y1 + 1)


# A known limit of the DLC engine's ledge rule (hodai_game.h ledge_ahead, kBackMax 10), kept as is: a box whose feet
# reach more than 10 px behind the position can take the top of a 45 degree down-slope for a ledge while it still
# stands on its rear foot (the game holds it up there until that foot leaves the edge). A walker that must cross such
# slopes keeps its collision box at most 10 px a side (its hitbox 0, which hurts and is hit, can be wider).
WALKER_HALF_MAX = BACK_MAX


class Patrol:
    """The built-in patrol: speed (px/s, at most the exe's step cap 479), ledges "turn" / "walk off", pause_chance
    (per mille a standing frame), pauses (seconds; one picked at random), idle / walk (animation indices),
    cooldown (s: no second turn so soon, so a narrow spot does not flip it every frame)."""

    def __init__(self, speed=40.0, ledges="turn", pause_chance=3, pauses=(0.5, 0.8, 1.1, 1.4), idle=0, walk=1,
                 cooldown=0.2):
        if not (0 < float(speed) <= 479):
            raise WalkError("speed: 1-479 px/s (the game moves an enemy at most about 8 px a frame)")
        if ledges not in LEDGES:
            raise WalkError("ledges: turn or walk off")
        if not 0 <= int(pause_chance) <= 1000 or not pauses or len(pauses) > 8 or not all(0 < p <= 30 for p in pauses):
            raise WalkError("pauses: 1-8 durations of up to 30 s, a chance of 0-1000 per mille")
        if not (0 <= idle < 0x8000 and 0 <= walk < 0x8000) or not 0 <= cooldown <= 5:
            raise WalkError("bad animation index or cooldown")
        self.speed, self.ledges, self.pause_chance = float(speed), ledges, int(pause_chance)
        self.pauses, self.idle, self.walk, self.cooldown = [float(p) for p in pauses], idle, walk, float(cooldown)


# ---------------------------------------------------------------------- constants (one read-only block)
K = {"zero": 0, "speed": 4, "cool": 8, "ahead": 12, "fx0": 16, "fy0": 20, "line": 24, "pauses": 28}


def _consts(spec):
    p, (walls, feet) = spec.patrol, box_points(*spec.box)
    fx0, fy0 = feet[0]
    line = max(fy for _, fy in feet) + 1
    pauses = list(p.pauses if p else [1.0]) + [0.0] * (8 - len(p.pauses if p else [1.0]))
    vals = [0.0, p.speed if p else 0.0, p.cooldown if p else 0.0, float(FLOOR_X), float(fx0), float(fy0), float(line)]
    return struct.pack(">7f", *vals) + struct.pack(">8f", *pauses)


def _walls_table(spec):
    walls, _ = box_points(*spec.box)
    return b"".join(struct.pack(">fff", wx + WALL_BEYOND, wx + 1, wy) for wx, wy in walls)


def _backs(spec):
    """How far the feet reach behind the position when it stands (ledge_ahead's `back`), facing right / left."""
    _, feet = box_points(*spec.box)
    right = min(max([0] + [-fx for fx, _ in feet]), BACK_MAX)
    left = min(max([0] + [fx for fx, _ in feet]), BACK_MAX)
    return right, left


# ---------------------------------------------------------------------- helpers (emitted inline)
def vcall(f, slot):
    """Call slot `slot` of the object in r3 through its vtable (r3 = this, the arguments already in place)."""
    f.lwz(11, 0, 3)
    f.lwz(11, 4 * slot, 11)
    f.mtctr(11)
    return f.bctrl()


def to_int(f, rt, fs):
    """rt = (int) fs, toward zero, as the exe's own fctiwz does (needs the frame's 8 bytes at r1+0x50)."""
    f.fctiwz(0, fs)
    f.stfd(0, 0x50, 1)
    f.lwz(rt, 0x54, 1)
    return f.extsw(rt, rt)


def _side(f, dreg, fa, fb, ft, label):
    """ft = fa + fb when dreg > 0, else fa - fb (labels: label + .p / .j)."""
    f.cmpwi(6, dreg, 0)
    f.bc("lt", 6, label + "n")
    f.fadds(ft, fa, fb)
    f.b(label + "j")
    f.label(label + "n")
    f.fsubs(ft, fa, fb)
    f.label(label + "j")


def _services_or(f, label):
    """Branch to label when one of the exe's map services is missing (no answer to trust: no wall, no ledge)."""
    for off in (SVC_CELL, SVC_WALL_L, SVC_WALL_R, SVC_FLOOR):
        f.lwz(11, off, 31)
        f.cmplwi(6, 11, 0)
        f.bc("eq", 6, label)


# ---------------------------------------------------------------------- library routines
def _box(m, spec):
    """m2_box(this): the collision box request, from the rectangle (+668..+680 ints, +688 = 1)."""
    f = m.func("m2_box")
    for k, v in enumerate(spec.box):
        f.li(10, v)
        f.stw(10, BOX_DATA + 4 * k, 3)
    f.li(10, 1)
    f.stb(10, BOX_PENDING, 3)
    return f.blr()


def _rand(m):
    f = m.func("m2_rand")
    f.enter(saves=(31,))
    f.mr(31, 4)
    f.lwz(11, SVC_RANDINT, 3)
    f.cmplwi(6, 11, 0)
    f.bc("eq", 6, ".none")
    f.lwz(0, RAND_KEY, 3)
    f.mr(3, 4)
    f.mr(4, 5)
    f.mr(5, 0)
    f.call_ptr(11)
    f.extsw(3, 3)
    f.b(".out")
    f.label(".none")
    f.mr(3, 31)
    f.label(".out")
    f.leave()


def _face(m, spec):
    """m2_face(this, dir): every list-1 part's flip through the library's s186 (2 = mirrored = facing right)."""
    n1 = sum(1 for p in spec.parts if p[0] == 1)
    f = m.func("m2_face")
    f.enter(saves=(31, 30))
    f.mr(31, 3)
    f.li(30, 0)
    f.cmpwi(6, 4, 0)
    f.bc("le", 6, ".left")
    f.li(30, 2)
    f.label(".left")
    for i in range(n1):
        f.mr(3, 31)
        f.li(4, i)
        f.mr(5, 30)
        vcall(f, S_FLIP)
    f.leave()


def _set_vx(m):
    """m2_set_vx(this, f1 = vx): s129 gets (vx, vy), vx replaced, s123 sets them (vy stays the exe's: its gravity)."""
    f = m.func("m2_set_vx")
    f.enter(saves=(31,), extra=16)
    f.mr(31, 3)
    f.stfs(1, 0x58, 1)
    f.addi(4, 1, 0x50)
    f.addi(5, 1, 0x54)
    vcall(f, S_GETVEL)
    f.lfs(0, 0x58, 1)
    f.stfs(0, 0x50, 1)
    f.mr(3, 31)
    f.addi(4, 1, 0x50)
    f.addi(5, 1, 0x54)
    vcall(f, S_SETVEL)
    f.leave()


def _set_anim(m, spec):
    """m2_set_anim(this, anim): only on a change (F_ANIM), the body part's animation through s199 (loop, f1 0.0)."""
    lst, i = spec.body if spec.body else (1, 0)
    f = m.func("m2_set_anim")
    f.enter(saves=(31,))
    f.lwz(0, F_ANIM, 3)
    f.cmpw(6, 0, 4)
    f.bc("eq", 6, ".out")
    f.stw(4, F_ANIM, 3)
    f.mr(5, 4)
    f.li(4, i)
    f.li(6, 1)
    f.la(12, "k_m2")
    f.lfs(1, K["zero"], 12)
    vcall(f, S_SETANIM)
    f.label(".out")
    f.leave()


def _wall_ahead(m, spec):
    """m2_wall_ahead(this, dir) -> 1 when a wall is ahead (hodai_game.h wall_ahead with the cell query)."""
    nw = len(box_points(*spec.box)[0])
    f = m.func("m2_wall_ahead")
    f.enter(saves=(31, 30, 29, 28, 27, 26, 25, 24, 23, 22), extra=16)
    f.mr(31, 3)
    f.mr(30, 4)
    _services_or(f, ".no")
    # up: the first feet point's floor push at (x + fx0, int(y + fy0) + 1) when -16..-1, else 0
    f.la(12, "k_m2")
    f.lfs(1, 164, 31)
    f.lfs(2, K["fx0"], 12)
    f.fadds(1, 1, 2)
    to_int(f, 4, 1)
    f.la(12, "k_m2")
    f.lfs(1, 168, 31)
    f.lfs(2, K["fy0"], 12)
    f.fadds(1, 1, 2)
    to_int(f, 5, 1)
    f.addi(5, 5, 1)
    f.mr(3, 31)
    f.bl("m2_floor")
    f.li(29, 0)
    f.cmpwi(6, 3, 0)
    f.bc("ge", 6, ".upok")
    f.cmpwi(6, 3, -16)
    f.bc("lt", 6, ".upok")
    f.mr(29, 3)
    f.label(".upok")
    f.la(28, "t_m2walls")
    f.li(27, nw)
    f.label(".loop")
    f.cmpwi(6, 27, 0)
    f.bc("eq", 6, ".no")
    f.lfs(1, 164, 31)
    f.lfs(2, 0, 28)
    _side(f, 30, 1, 2, 3, ".qx")
    to_int(f, 26, 3)                     # qx: 2 px past the point
    f.lfs(2, 4, 28)
    _side(f, 30, 1, 2, 3, ".sx")
    to_int(f, 25, 3)                     # sx: 1 px past it (where the game's loop looks up the cells)
    f.lfs(1, 168, 31)
    f.lfs(2, 8, 28)
    f.fadds(3, 1, 2)
    to_int(f, 24, 3)
    f.add(24, 24, 29)                    # qy: its height at the feet's push
    # the game's wall loop skips: the cell a slope; the cell 16 px back a slope; that one a full block with a slope
    # above it or 16 px further back
    f.mr(3, 31)
    f.mr(4, 25)
    f.mr(5, 24)
    f.bl("m2_cell")
    f.bl("m2_slope")
    f.cmpwi(6, 3, 0)
    f.bc("ne", 6, ".next")
    f.mulli(0, 30, 16)
    f.subf(23, 0, 25)                    # sx - 16 d
    f.mr(3, 31)
    f.mr(4, 23)
    f.mr(5, 24)
    f.bl("m2_cell")
    f.mr(22, 3)
    f.bl("m2_slope")
    f.cmpwi(6, 3, 0)
    f.bc("ne", 6, ".next")
    f.cmpwi(6, 22, 3)
    f.bc("ne", 6, ".ask")
    f.mr(3, 31)
    f.mr(4, 23)
    f.addi(5, 24, -16)
    f.bl("m2_cell")
    f.bl("m2_slope")
    f.cmpwi(6, 3, 0)
    f.bc("ne", 6, ".next")
    f.mulli(0, 30, 32)
    f.subf(4, 0, 25)
    f.mr(3, 31)
    f.mr(5, 24)
    f.bl("m2_cell")
    f.bl("m2_slope")
    f.cmpwi(6, 3, 0)
    f.bc("ne", 6, ".next")
    f.label(".ask")
    f.mr(3, 31)
    f.mr(4, 30)
    f.mr(5, 26)
    f.mr(6, 24)
    f.bl("m2_wall")
    f.cmpwi(6, 3, 0)
    f.bc("ne", 6, ".yes")
    f.label(".next")
    f.addi(28, 28, 12)
    f.addi(27, 27, -1)
    f.b(".loop")
    f.label(".yes")
    f.li(3, 1)
    f.b(".out")
    f.label(".no")
    f.li(3, 0)
    f.label(".out")
    f.leave()


def _ledge_ahead(m, spec):
    """m2_ledge_ahead(this, dir) -> 1 when it stands with no floor ahead (hodai_game.h ledge_ahead with the cell
    query: 12 px ahead, 6 px under the floor line and at it free; a floor less than 16 px down is a step; deeper, a
    floor found 16 px or more down is a ledge unless a 45 degree slope from under its feet could put it there and it is
    a slope or a slope's foot)."""
    back_r, back_l = _backs(spec)
    f = m.func("m2_ledge_ahead")
    f.enter(saves=(31, 30, 29, 28, 27, 26, 25, 24, 23), extra=16)
    f.mr(31, 3)
    f.mr(30, 4)
    _services_or(f, ".no")
    f.lbz(0, 67, 31)                     # standing: the exe's own on-ground answer (+67 = 0)
    f.li(29, 0)
    f.cmpwi(6, 0, 0)
    f.bc("ne", 6, ".s1")
    f.li(29, 1)
    f.label(".s1")
    f.la(12, "k_m2")
    f.lfs(1, 164, 31)
    f.lfs(2, K["ahead"], 12)
    _side(f, 30, 1, 2, 3, ".qx")
    to_int(f, 28, 3)                     # qx
    f.lfs(1, 164, 31)
    to_int(f, 27, 1)                     # nx
    f.la(12, "k_m2")
    f.lfs(1, 168, 31)
    f.lfs(2, K["line"], 12)
    f.fadds(1, 1, 2)
    to_int(f, 26, 1)                     # ref: the floor line
    f.li(25, 0)                          # back (standing only)
    f.cmpwi(6, 29, 0)
    f.bc("eq", 6, ".air")
    f.li(25, back_l)
    f.cmpwi(6, 30, 0)
    f.bc("lt", 6, ".stand")
    f.li(25, back_r)
    f.b(".stand")
    f.label(".air")                      # in the air: rising, never a ledge; else within 8 px over a floor counts
    f.la(12, "k_m2")
    f.lfs(1, 176, 31)
    f.lfs(2, K["zero"], 12)
    f.fcmpu(6, 1, 2)
    f.bc("lt", 6, ".no")
    f.mr(3, 31)
    f.mr(4, 27)
    f.addi(5, 26, NEAR_GROUND)
    f.bl("m2_floor")
    f.cmpwi(6, 3, 0)
    f.bc("ge", 6, ".no")
    f.cmpwi(6, 3, -16)
    f.bc("lt", 6, ".no")
    f.add(26, 26, 3)
    f.addi(26, 26, NEAR_GROUND + 1)
    f.label(".stand")
    for dy in (FLOOR_Y, 0, DROP - 1):    # ahead: free under the line and at it; no floor less than 16 px down
        f.mr(3, 31)
        f.mr(4, 28)
        f.addi(5, 26, dy)
        f.bl("m2_floor")
        f.cmpwi(6, 3, 0)
        f.bc("lt", 6, ".no")
    f.add(24, 26, 25)
    f.addi(24, 24, FLOOR_X + FLOOR_Y + LEDGE_MARGIN)   # the deeper probe
    f.mr(3, 31)
    f.mr(4, 28)
    f.mr(5, 24)
    f.bl("m2_floor")
    f.cmpwi(6, 3, 0)
    f.bc("ge", 6, ".yes")
    f.cmpwi(6, 3, -16)
    f.bc("lt", 6, ".no")
    f.add(23, 24, 3)
    f.addi(23, 23, 1)                    # s: that floor's top row
    f.subf(0, 26, 23)                    # drop = s - ref
    f.cmpwi(6, 0, DROP)
    f.bc("lt", 6, ".no")
    f.addi(9, 25, FLOOR_X + 1)
    f.cmpw(6, 0, 9)
    f.bc("gt", 6, ".yes")
    f.mr(3, 31)
    f.mr(4, 28)
    f.mr(5, 23)
    f.bl("m2_cell")
    f.bl("m2_slope")
    f.cmpwi(6, 3, 0)
    f.bc("ne", 6, ".no")
    f.mulli(0, 30, 16)
    f.subf(4, 0, 28)
    f.mr(3, 31)
    f.addi(5, 23, -1)
    f.bl("m2_cell")
    f.bl("m2_slope")
    f.cmpwi(6, 3, 0)
    f.bc("ne", 6, ".no")
    f.label(".yes")
    f.li(3, 1)
    f.b(".out")
    f.label(".no")
    f.li(3, 0)
    f.label(".out")
    f.leave()


# ---------------------------------------------------------------------- the enemy's hooks
def init_tail(f, spec):
    """The end of Init (s2) for a moving enemy, r31 = this: its own fields, gravity through s163, the box request."""
    first_anim = next((a for lst, a, _, _ in spec.parts if lst == 1), 0)
    f.li(10, first_anim)
    f.stw(10, F_ANIM, 31)
    if spec.gravity:
        f.mr(3, 31)
        f.li(4, 1)
        vcall(f, S_SETGRAVITY)
    f.mr(3, 31)
    f.bl("m2_box")


def _activate(m):
    """s3 OnActivate: the box asked again (as the zombie asks for its box there)."""
    f = m.func("s3")
    f.enter()
    f.bl("m2_box")
    f.leave()


def _reset(m):
    """s81 OnReset: the box again, the patrol starts over (facing from the exe again)."""
    f = m.func("s81")
    f.enter(saves=(31,))
    f.mr(31, 3)
    f.bl("m2_box")
    f.li(0, STATE_NEW)
    f.stw(0, F_STATE, 31)
    f.leave()


def _think(m, spec):
    """s7 Think(dt): the patrol."""
    p = spec.patrol
    f = m.func("s7")
    f.enter(saves=(31, 30), extra=16)
    f.mr(31, 3)
    f.stfs(1, 0x58, 1)                   # dt
    f.la(30, "k_m2")
    f.lbz(0, 64, 31)                     # dead: stand still
    f.cmpwi(6, 0, 0)
    f.bc("eq", 6, ".alive")
    f.lfs(1, K["zero"], 30)
    f.mr(3, 31)
    f.bl("m2_set_vx")
    f.b(".out")
    f.label(".alive")
    f.lwz(0, F_STATE, 31)
    f.cmpwi(6, 0, STATE_NEW)
    f.bc("ne", 6, ".started")
    f.li(4, -1)                          # first think: the exe's facing (+188 > 0 = right), else left
    f.lfs(1, 188, 31)
    f.lfs(2, K["zero"], 30)
    f.fcmpu(6, 1, 2)
    f.bc("le", 6, ".f")
    f.li(4, 1)
    f.label(".f")
    f.stw(4, F_DIR, 31)
    f.mr(3, 31)
    f.bl("m2_face")
    f.li(0, STATE_WALK)
    f.stw(0, F_STATE, 31)
    f.label(".started")
    f.lwz(0, F_STATE, 31)
    f.cmpwi(6, 0, STATE_PAUSE)
    f.bc("ne", 6, ".walk")
    f.lfs(1, F_TIMER, 31)                # pausing: count down, stand still in the idle animation
    f.lfs(2, 0x58, 1)
    f.fsubs(1, 1, 2)
    f.stfs(1, F_TIMER, 31)
    f.lfs(2, K["zero"], 30)
    f.fcmpu(6, 1, 2)
    f.bc("gt", 6, ".stay")
    f.li(0, STATE_WALK)
    f.stw(0, F_STATE, 31)
    f.label(".stay")
    f.lfs(1, K["zero"], 30)
    f.mr(3, 31)
    f.bl("m2_set_vx")
    f.mr(3, 31)
    f.li(4, p.idle)
    f.bl("m2_set_anim")
    f.b(".out")
    f.label(".walk")
    f.lfs(1, F_COOL, 31)
    f.lfs(2, 0x58, 1)
    f.fsubs(1, 1, 2)
    f.stfs(1, F_COOL, 31)
    f.lfs(2, K["zero"], 30)
    f.fcmpu(6, 1, 2)
    f.bc("gt", 6, ".noturn")
    f.mr(3, 31)
    f.lwz(4, F_DIR, 31)
    f.bl("m2_wall_ahead")
    f.cmpwi(6, 3, 0)
    f.bc("ne", 6, ".turn")
    if p.ledges == "turn":
        f.mr(3, 31)
        f.lwz(4, F_DIR, 31)
        f.bl("m2_ledge_ahead")
        f.cmpwi(6, 3, 0)
        f.bc("ne", 6, ".turn")
    f.b(".noturn")
    f.label(".turn")
    f.lwz(4, F_DIR, 31)
    f.neg(4, 4)
    f.stw(4, F_DIR, 31)
    f.mr(3, 31)
    f.bl("m2_face")
    f.lfs(1, K["cool"], 30)
    f.stfs(1, F_COOL, 31)
    f.lwz(9, F_TURNS, 31)
    f.addi(9, 9, 1)
    f.stw(9, F_TURNS, 31)
    f.label(".noturn")
    if p.pause_chance:
        f.lbz(0, 67, 31)                 # only while standing
        f.cmpwi(6, 0, 0)
        f.bc("ne", 6, ".go")
        f.mr(3, 31)                      # and on its centre foot: not held up by a side foot at a slope's foot (the
        f.bl("m2_centre_down")           # game's 3-feet rule keeps a stopped walker there, up to its half width high)
        f.cmpwi(6, 3, 0)
        f.bc("eq", 6, ".go")
        f.mr(3, 31)
        f.li(4, 0)
        f.li(5, 1000)
        f.bl("m2_rand")
        f.cmpwi(6, 3, p.pause_chance)
        f.bc("ge", 6, ".go")
        f.mr(3, 31)
        f.li(4, 0)
        f.li(5, len(p.pauses))
        f.bl("m2_rand")
        f.cmplwi(6, 3, len(p.pauses) - 1)
        f.bc("le", 6, ".pick")
        f.li(3, 0)
        f.label(".pick")
        f.slwi(3, 3, 2)
        f.add(9, 30, 3)
        f.lfs(1, K["pauses"], 9)
        f.stfs(1, F_TIMER, 31)
        f.li(0, STATE_PAUSE)
        f.stw(0, F_STATE, 31)
        f.lwz(9, F_PAUSES, 31)
        f.addi(9, 9, 1)
        f.stw(9, F_PAUSES, 31)
        f.b(".started")
        f.label(".go")
    f.lfs(1, K["speed"], 30)
    f.lwz(0, F_DIR, 31)
    f.cmpwi(6, 0, 0)
    f.bc("gt", 6, ".pos")
    f.fneg(1, 1)
    f.label(".pos")
    f.mr(3, 31)
    f.bl("m2_set_vx")
    f.mr(3, 31)
    f.li(4, p.walk)
    f.bl("m2_set_anim")
    f.label(".out")
    f.leave()


def died_tail(f, spec):
    """Added to OnDied (s32) of a moving enemy, r31 = this: it stops (vx 0 through the library)."""
    f.la(12, "k_m2")
    f.lfs(1, K["zero"], 12)
    f.mr(3, 31)
    f.bl("m2_set_vx")


SLOTS = (3, 7, 81)   # the hooks a patrol implements (s2 and s32 get tails; the rest stay the library's)


def add_library(m, spec):
    """The M2 library routines and data, for a spec with a box (and the patrol's when it has one)."""
    _box(m, spec)
    m.ro("k_m2", _consts(spec))
    m.ro("t_m2walls", _walls_table(spec))
    m.ro("t_m2slope", bytes(1 if c in SLOPES else 0 for c in range(256)))
    if spec.patrol or getattr(spec, "ai", None) is not None:   # (M3: an AI uses the same routines)
        _cells_floor_wall(m)
        f = m.func("m2_slope")
        f.clrlwi(3, 3, 24)
        f.la(10, "t_m2slope")
        f.lbzx(3, 10, 3)
        f.blr()
        _rand(m)
        _face(m, spec)
        _set_vx(m)
        _set_anim(m, spec)
        _wall_ahead(m, spec)
        _ledge_ahead(m, spec)
        _centre_down(m)


def _centre_down(m):
    """m2_centre_down(this) -> 1 when the centre feet point stands on a floor: the floor query 1 px under it (as the
    game's own feet test, int(y + fy) + 1) finds a floor at most 16 px deep. 0 when the walker is held up by a side foot
    (stopped at the foot of a slope, the game's 3-feet rule keeps it there, up to its half width above the floor) or a
    service is missing."""
    f = m.func("m2_centre_down")
    f.enter(saves=(31,), extra=16)
    f.mr(31, 3)
    _services_or(f, ".no")
    f.la(12, "k_m2")
    f.lfs(1, 164, 31)
    f.lfs(2, K["fx0"], 12)
    f.fadds(1, 1, 2)
    to_int(f, 4, 1)
    f.la(12, "k_m2")
    f.lfs(1, 168, 31)
    f.lfs(2, K["fy0"], 12)
    f.fadds(1, 1, 2)
    to_int(f, 5, 1)
    f.addi(5, 5, 1)
    f.mr(3, 31)
    f.bl("m2_floor")
    f.cmpwi(6, 3, 0)
    f.bc("ge", 6, ".no")
    f.cmpwi(6, 3, -16)
    f.bc("lt", 6, ".no")
    f.li(3, 1)
    f.b(".out")
    f.label(".no")
    f.li(3, 0)
    f.label(".out")
    f.leave()


def _cells_floor_wall(m):
    f = m.func("m2_cell")
    f.enter()
    f.lwz(11, SVC_CELL, 3)
    f.extsw(3, 4)
    f.extsw(4, 5)
    f.call_ptr(11)
    f.clrlwi(3, 3, 24)
    f.leave()
    f = m.func("m2_floor")
    f.enter()
    f.lwz(11, SVC_FLOOR, 3)
    f.extsw(3, 4)
    f.extsw(4, 5)
    f.call_ptr(11)
    f.extsw(3, 3)
    f.leave()
    f = m.func("m2_wall")
    f.enter()
    f.lwz(11, SVC_WALL_L, 3)
    f.cmpwi(6, 4, 0)
    f.bc("le", 6, ".l")
    f.lwz(11, SVC_WALL_R, 3)
    f.label(".l")
    f.extsw(3, 5)
    f.extsw(4, 6)
    f.li(5, 0)
    f.call_ptr(11)
    f.extsw(3, 3)
    f.leave()


def add_hook(m, s, spec):
    """The patrol's own body of hook s (SLOTS), or None."""
    if not spec.patrol or s not in SLOTS:
        return None
    {3: lambda: _activate(m), 7: lambda: _think(m, spec), 81: lambda: _reset(m)}[s]()
    return True
