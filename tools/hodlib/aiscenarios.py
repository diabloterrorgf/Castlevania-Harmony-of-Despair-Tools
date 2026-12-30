"""Small test rooms for the Enemy Maker's AI preview (and its "Preview in game" room), the game's playable characters'
bodies, and the game's own cell collision on a 16 px grid, so the preview's simulation (enemyai.SimHost with a room)
stands, walks, falls, turns and probes as the game does.

Rooms: build(scenario, distance) -> a dict both the preview and the in-game room generator read:
    {"id", "name", "cell": 16, "cols", "rows",
     "cells": [[code, ...] per row, top row first],   # the game's collision bytes (see below)
     "player": {"x", "floor"},                         # px; floor = the top row of the floor under it (y down)
     "enemy": {"x", "floor"},                          # the same for the enemy's start
     "camera": {"w", "h"},                             # the part of the room the game shows at once (see CAMERA)
     "face": -1 / 1}                                   # the enemy's start facing (toward the player by default)
  The player starts on the left, the enemy `distance` px to its right. Cell codes: 0 air, 3 a full block (0x01 floor
  + 0x02 wall/ceiling), 45° slopes 0x41 (down to the right) / 0x45 (up to the right), the two-cell (27°) slopes
  0x81, 0xA1 (down) / 0xA5, 0x85 (up) with full blocks under them. Outside the room counts as a full block (the game's
  cell query answers 3 there), so the room's sides are walls.

Collision: what the game answers for a cell, a floor, a wall and a body's step on the ground, written from what those
rules mean (head points and freezes left out: these rooms are open), and the engines' wall_ahead / ledge_ahead
(tools/enemyai/hodai_game.h). The rules are described in ENEMY_AI.md section 4.

Characters (CHARACTERS): each playable character's body box, from its player DLL's box function (the control
object's vt+656, which the main module copies to player+2432..2444 in sub_82445D78 / sub_82447D40; the target point
the enemies see is that box's centre, sub_82448730): l, t, r, b in px from the player's position, y down. Read from
the recompiled DLLs (generated/dll<name>) and their images: the standing box (the second branch; the first is the
crouch). Richter's function has another shape: his box is the same table in his image (-4, -20, 4, 23)."""
import math

CELL = 16
# The close camera: the game draws its 1280x720 picture at 2x when zoomed in (a far view shows twice as much). Not
# measured in a game capture of the close view (unverified); the preview frames this much of the room.
CAMERA = (640, 360)

# (lobby number as tools/dev_unlock_lib.py and the editor's Play list, name, character pack's package number or None,
#  sprite folder under data/opd/player, opd, body box (l, t, r, b), idle animation, walk animation)
CHARACTERS = [
    (0, "Soma", None, "soma", "p_soma.opd", (-4, -40, 4, -1), 0, 1),
    (1, "Alucard", None, "aru", "P_ARU_00.OPD", (-4, -19, 4, 24), 0, 5),
    (2, "Jonathan", None, "tpm", "P_TPM.OPD", (-4, -43, 4, -1), 0, 1),
    (6, "Charlotte", None, "tpf", "p_tpf.opd", (-4, -40, 4, -1), 0, 1),
    (5, "Shanoa", None, "syanoa", "p_rplay.opd", (-4, -43, 4, -1), 0, 1),
    (3, "Julius", 11, "julius", "p_juli.opd", (-4, -40, 4, -1), 0, 1),
    (7, "Yoko", 14, "yoko", "p_yoko.opd", (-4, -40, 4, -1), 0, 1),
    (4, "Richter", 13, "ric", "P_0S_RIC.OPD", (-4, -20, 4, 23), 1, 2),
    (8, "Maria", 12, "maria", "P_2P_0.OPD", (-4, -10, 4, 21), 4, 1),
    (9, "Simon", 15, "simon", "p_simon.opd", (-4, -30, 4, -1), 0, 1),
    (10, "Getsu Fuma", 16, "fuma", "p_fuma.opd", (-4, -30, 4, -1), 1, 2),
]


def character(cid):
    """A character's record as a dict (an unknown number: the first, Soma). "height": its body's rows; "centre": how far
    the point enemies aim at (its box's centre) is above its feet; "feet": its feet's y from its position."""
    try:
        cid = int(cid)
    except (TypeError, ValueError):
        cid = CHARACTERS[0][0]
    rec = next((c for c in CHARACTERS if c[0] == cid), CHARACTERS[0])
    n, name, pack, folder, opd, box, idle, walk = rec
    l, t, r, b = box
    return {"id": n, "name": name, "pack": pack, "folder": folder, "opd": opd, "box": list(box), "idle": idle,
            "walk": walk, "height": b - t + 1, "feet": b + 1, "centre": (b + 1) - (t + b) / 2.0}


def player_position(ch, floor):
    """The position (y) of a character standing on a floor whose top row is `floor` (its box's bottom row just above
    it), and the point enemies aim at (the box's centre)."""
    l, t, r, b = ch["box"]
    y = floor - 1 - b
    return y, (y + (t + b) / 2.0)


# ------------------------------------------------------------------------------------------------ the game's cells
# A cell's code: 1 floor, 2 wall/ceiling, and its shape in the bits above. With SLOPE bits it is a slope over 1, 2 or 4
# cells (0x40, 0x80, 0xC0), 0x30 says which part of it (in 4 px of height) and 4 that it goes up to the right. Without
# them 0x20 is the upper and 0x30 the lower half of a block. 0xFF is a full block.
FLOOR, WALL, SLOPE, UP_RIGHT = 1, 2, 0xC0, 4
SLOPE_PARTS = [0x40, 0x80, 0xA0, 0xC0, 0xD0, 0xE0, 0xF0]
# (8: a second set of floor slopes, which stop no wall point either but are not followed downhill)
FLOOR_SLOPES = {part | way | FLOOR for part in SLOPE_PARTS for way in (0, UP_RIGHT, 8, 8 | UP_RIGHT)}
CEIL_SLOPES = {part | way | FLOOR | WALL for part in SLOPE_PARTS for way in (0, UP_RIGHT)}
WALL_SLOPES = FLOOR_SLOPES | CEIL_SLOPES   # (a body's wall points take no push at these)
# The slopes a walker follows downhill, and how far a px of walking takes it down
HANDLED = {code: {0x40: 1.0, 0x80: 0.5, 0xC0: 0.25}[code & SLOPE] for code in FLOOR_SLOPES if not code & 8}
UPHILL_RIGHT = {code for code in HANDLED if code & UP_RIGHT}
UPHILL_LEFT = set(HANDLED) - UPHILL_RIGHT


def is_slope(code):
    return code in WALL_SLOPES


def cell_shape(code):
    """"block", "upper" / "lower" (half a block) or "slope", whether it is a floor, a wall or both."""
    if code & SLOPE and code != 0xFF:
        return "slope"
    if code & 0x20 and not code & (SLOPE | UP_RIGHT):
        return "lower" if code & 0x10 else "upper"
    return "block"


def floor_row(code, col):
    """The row of a cell (0 = its top) where its floor begins at px column col; None: no floor. (A slope's part can put
    it below the cell: 16 or more.)"""
    shape = cell_shape(code)
    if not code & FLOOR or (shape == "slope" and code & WALL):
        return None
    if shape == "slope":
        cells = {0x40: 1, 0x80: 2, 0xC0: 4}[code & SLOPE]
        from_top = CELL - 1 - col if code & UP_RIGHT else col
        return from_top // cells + 4 * (code >> 4 & 3)
    return CELL // 2 if shape == "lower" else 0


class Grid:
    """A room's cells (rows of codes, top first) and the game's questions about them. x, y in px (y down)."""

    def __init__(self, cells):
        self.g = [list(map(int, row)) for row in cells]
        self.h = len(self.g)
        self.w = len(self.g[0]) if self.g else 0

    def cell(self, x, y):   # (outside the room: a full block)
        cx, cy = math.floor(x / CELL), math.floor(y / CELL)
        if 0 <= cx < self.w and 0 <= cy < self.h:
            return self.g[cy][cx]
        return 3

    def solid(self, x, y):
        return self.cell(x, y) & 3 != 0

    def wall(self, x, y, right):
        """How far a point going right (or left) has to go back out of a wall, 0 = free."""
        x, y = int(x), int(y)
        code = self.cell(x, y)
        empty_half = "upper" if y % CELL > CELL // 2 else "lower"   # (the half block that leaves this row free)
        if not code & WALL or cell_shape(code) in ("slope", empty_half):
            return 0
        return -1 - x % CELL if right else CELL - x % CELL

    def floor_q(self, x, y, flag=0):
        """How deep a point is inside a floor: 0 = not, else negative, the way up to the px above the surface. It looks for
        the surface in the point's cell and the one above, no further. flag: only cells that are walls too count."""
        x, y = int(x), int(y)
        surface, look = y + 1, y
        for _ in range(2):
            code, row = self.cell(x, look), look % CELL
            shape, first = cell_shape(code), floor_row(code, x % CELL)
            if first is None or (flag and not code & WALL) or (shape == "upper" and row >= CELL // 2):
                break
            surface = look - row + first
            if shape in ("slope", "lower"):   # (open above its surface; the others may go on in the cell above)
                break
            look -= row + 1
        return min(surface - 1 - y, 0)

    def surface(self, x, y0=0):
        """The top row of the first floor at or below y0 under x (the room's bottom edge when there is none)."""
        y, y1 = int(y0), self.h * CELL
        while y < y1 and self.floor_q(int(x), y) >= 0:
            y += 1
        return y

    def game_wall_push(self, x0, y0, walls, d, lift):
        """The push out of a wall for a body going to side d: that of the first wall point inside one, points at a slope
        left out; before end_adjust. walls: [(x, y)] as box_points makes them (x a magnitude); lift: push_up's answer."""
        for wx, wy in walls:
            x, y = int(x0 + (wx + 1) * d), int(y0 + wy) + lift
            push = 0 if _skip(self, x, y, d) else self.wall(x, y, d > 0)
            if push:
                return push
        return 0


def box_points(l, t, r, b):
    """The points the game tests for a body's box (ints, px from the position, y down): head, wall points [(|x|, y)],
    feet (middle, left, right). The sides are at most 25 px out; a wall point every 16 px from 4 px above the bottom, or
    only one at half the height when the box is too low for two."""
    l, t, r, b = int(l), int(t), int(r), int(b)
    width, middle = r - l, (l + r) // 2
    left, right = -min((width + 1) // 2, 25), min(width // 2, 25)
    more = min((abs(b - t) - 4) // 16, 10)
    heights = [b - 4 - 16 * i for i in range(more + 1)] if more > 0 else [(t + b) // 2]
    return (middle, t + 1), [(abs(left), y) for y in heights], [(x, b - 1) for x in (middle, left, right)]


def end_adjust(push):
    """A wall's push as the body moves: one px short, so it goes on touching the wall."""
    return push + (push < 0) - (push > 0)


def _foot_depth(g, x, y, foot, push=0):
    """How deep the px under a feet point is inside a floor (floor_q); push: a wall's push, not in x yet."""
    return g.floor_q(int(x + foot[0]) + push, int(y + foot[1]) + 1)


def push_up(g, x, y, feet):
    """How far the ground under the first feet point lifts the body: -16..-1, 0 = not (or too deep inside)."""
    depth = _foot_depth(g, x, y, feet[0])
    return depth if depth >= -16 else 0


def on_ground(g, x, y, feet):
    """The game's grounded answer: a feet point with a floor 1 px under it."""
    return any(_foot_depth(g, x, y, foot) < 0 for foot in feet)


# The engines' probes (hodai_game.h): kWallBeyond, kFloorX, kFloorY, kBackMax, kLedgeMargin, kDrop, kNearGround
WALL_BEYOND, FLOOR_X, FLOOR_Y, BACK_MAX, LEDGE_MARGIN, DROP, NEAR_GROUND = 2, 12, 6, 10, 2, 16, 8


def _skip(g, qx, qy, d):
    """Whether a wall point going to side d is at a slope: in one, just past one, or past the full block at its end."""
    if is_slope(g.cell(qx, qy)):
        return True
    b = g.cell(qx - 16 * d, qy)
    if is_slope(b):
        return True
    return b == 3 and (is_slope(g.cell(qx - 16 * d, qy - 16)) or is_slope(g.cell(qx - 32 * d, qy)))


def wall_ahead(g, x, y, d, walls, feet):
    """hodai_game.h wall_ahead with the cell query: 2 px past each wall point on side d, at its height plus push_up."""
    up = push_up(g, x, y, feet)
    for wx, wy in walls:
        qx, sx, qy = int(x + d * (wx + WALL_BEYOND)), int(x + d * (wx + 1)), int(y + wy) + up
        if not _skip(g, sx, qy, d) and g.wall(qx, qy, d > 0) != 0:
            return True
    return False


def ledge_ahead(g, x, y, d, feet, standing, rising=False):
    """hodai_game.h ledge_ahead with the cell query (the floor line: the lowest feet point + 1)."""
    line = max(fy for _, fy in feet) + 1
    qx, nx, ref = int(x + d * FLOOR_X), int(x), int(y + line)
    back, stand = 0, standing
    if stand:
        back = min(max([0] + [-d * fx for fx, _ in feet]), BACK_MAX)
        under = next((r for r in (g.floor_q(int(x + fx), ref) for fx, _ in feet) if r < 0), 0)
        if under == -2:   # (the game leaves it a px in the floor: from the floor's top all the same)
            ref -= 1
    elif not rising:
        r = g.floor_q(nx, ref + NEAR_GROUND)
        if -16 <= r < 0:
            stand = True
            ref += NEAR_GROUND + r + 1
    if not (stand and g.floor_q(qx, ref + FLOOR_Y) >= 0 and g.floor_q(qx, ref) >= 0):
        return False
    if g.floor_q(qx, ref + DROP - 1) < 0:
        return False
    qy = ref + int(FLOOR_X + back + FLOOR_Y + LEDGE_MARGIN)
    r = g.floor_q(qx, qy)
    if r >= 0:
        return True
    s = qy + r + 1
    drop = s - ref
    ledge = r >= -16 and drop >= DROP
    if ledge and drop <= int(FLOOR_X + back) + 1:
        if is_slope(g.cell(qx, s)) or is_slope(g.cell(qx - 16 * d, s - 1)):
            ledge = False
    return ledge


def foot_side(g, x, y, feet):
    """hodai_game.h foot_side: 0 when the foot nearest its position has the floor (or none has), else the side of the one that has."""
    ref, mid = int(y + max(fy for _, fy in feet) + 1), min(range(len(feet)), key=lambda k: abs(feet[k][0]))
    stands = [g.floor_q(int(x + fx), ref) < 0 for fx, _ in feet]
    if stands[mid] or not any(stands):
        return 0
    return -1 if feet[stands.index(True)][0] < feet[mid][0] else 1


def _plain_step(g, x, y, dx, vy, feet, walls):
    """ground_step without gamestep.py: out of the wall, then the feet onto the surface, one px in it."""
    push = g.game_wall_push(x, y, walls, 1 if dx > 0 else -1, push_up(g, x, y, feet)) if dx else 0
    x += end_adjust(push)
    if vy < 0:
        return x, float(y), False, push != 0
    reach = CELL if vy == 0 else 1   # (standing, it goes down with the ground; falling, it lands when it touches it)
    for fx, fy in feet:
        for way in range(-CELL + 1, reach):
            if g.floor_q(int(x + fx), int(y + fy) + 1 + way) < 0:
                return x, float(int(y) + way), True, push != 0
    return x, float(y), False, push != 0


def ground_step(g, x, y, dx, vy, feet, walls):
    """The game's step for a body with a box, after the move put it at (x, y) (dx: the move's x this frame, vy its
    vertical speed, >= 0 falling or standing): out of the wall it walked into, then onto the ground, down along a slope
    when it walks down one. -> (x, y, grounded, pushed). gamestep.py does it px for px as the game; in the public source
    that file is locked until OpenHoD was built from it, and a plain step of our own stands in."""
    try:
        from .gamestep import ground_step as step
    except ImportError:
        step = _plain_step
    return step(g, x, y, dx, vy, feet, walls)


# ------------------------------------------------------------------------------------------------ the rooms
# (id, name) in the preview's menu order
SCENARIOS = [
    ("flat", "Same level"),
    ("above", "Enemy on a platform above"),
    ("below", "Enemy on a platform below"),
    ("slope45_up", "45° slope up to the player"),
    ("slope45_down", "45° slope down to the player"),
    ("slope2_up", "Two-cell slope up to the player"),
    ("slope2_down", "Two-cell slope down to the player"),
    ("pit", "A pit between them"),
    ("wall", "A wall between them"),
    ("ledge", "Enemy on a ledge"),
]
SCENARIO_IDS = [s for s, _ in SCENARIOS]
DIST_MIN, DIST_MAX, DIST_DEFAULT = 32, 1200, 240
# (cells) At least the game's view: 120 x 68 cells (1920 x 1080 level px; the level editor's MIN_W / MIN_H, measured
# in game: a smaller level shows in a corner and its camera jumps), as the Enemy Maker's "Test in game" arena
# (enemymaker.ARENA_W / ARENA_H); "Preview in game" builds its stage from these rooms. The floor near the bottom, so the
# players stand well below the game's HUD; MARGIN: room beside the two
MIN_COLS, ROWS = 120, 68
FLOOR_ROW, MARGIN = ROWS - 5, 12
PLATFORM_UP, PIT_W, PIT_DEEP, WALL_H, LEDGE_UP = 4, 4, 3, 4, 3


def _desc(g, col, top, codes, rises):
    """A slope going down to the right from row `top` over `rises` rows (full blocks under it); -> the column after it."""
    row = top
    for _ in range(rises):
        for code in codes:
            g[row][col] = code
            for r in range(row + 1, len(g)):
                g[r][col] = 3
            col += 1
        row += 1
    return col


def _asc(g, col, low, codes, rises):
    """A slope going up to the right from the floor at row `low` over `rises` rows; -> the column after it."""
    row = low
    for _ in range(rises):
        row -= 1
        for code in codes:
            g[row][col] = code
            for r in range(row + 1, len(g)):
                g[r][col] = 3
            col += 1
    return col


def _fill(g, c0, c1, row):
    """Full blocks from row down in columns c0..c1-1."""
    for c in range(max(c0, 0), min(c1, len(g[0]))):
        for r in range(row, len(g)):
            g[r][c] = 3


def build(scenario="flat", distance=DIST_DEFAULT, face=None):
    """A test room (see the module's docstring). distance: px from the player to the enemy (clamped to DIST_MIN..
    DIST_MAX; the features between them need room: a pit, a wall and the slopes take what they need). face: the enemy's
    start facing, -1 left / 1 right / None toward the player."""
    sid = scenario if scenario in SCENARIO_IDS else "flat"
    try:
        dist = float(distance)
    except (TypeError, ValueError):
        dist = DIST_DEFAULT
    dist = int(min(max(dist if dist == dist else DIST_DEFAULT, DIST_MIN), DIST_MAX))
    need = {"slope45_up": 112, "slope45_down": 112, "slope2_up": 128, "slope2_down": 128, "pit": PIT_W * CELL + 64,
            "wall": 64, "ledge": 96, "above": 96, "below": 96}.get(sid, DIST_MIN)
    dist = max(dist, need)
    cols = max(int(math.ceil((dist + 2 * MARGIN * CELL) / CELL)), CAMERA[0] // CELL, MIN_COLS)
    g = [[0] * cols for _ in range(ROWS)]
    xp = MARGIN * CELL + 8
    xe = xp + dist
    cp, ce, cm = xp // CELL, xe // CELL, (xp + xe) // 2 // CELL
    F = FLOOR_ROW
    if sid in ("flat", "above", "below", "wall"):
        _fill(g, 0, cols, F)
        if sid == "above":   # (a one-row platform under the enemy, kept clear of the player)
            for c in range(max(ce - 4, cp + 2), ce + 5):
                if 0 <= c < cols:
                    g[F - PLATFORM_UP][c] = 3
        elif sid == "below":
            for c in range(cp - 4, min(cp + 5, ce - 1)):
                if 0 <= c < cols:
                    g[F - PLATFORM_UP][c] = 3
        elif sid == "wall":
            for r in range(F - WALL_H, F):
                g[r][cm] = 3
    elif sid in ("slope45_up", "slope2_up"):   # (the player's side higher: down to the right)
        codes, rises = ([0x41], 3) if sid == "slope45_up" else ([0x81, 0xA1], 2)
        s = cm - len(codes) * rises // 2
        _fill(g, 0, s, F - rises)
        end = _desc(g, s, F - rises, codes, rises)
        _fill(g, end, cols, F)
    elif sid in ("slope45_down", "slope2_down"):   # (the player's side lower: up to the right)
        codes, rises = ([0x45], 3) if sid == "slope45_down" else ([0xA5, 0x85], 2)
        s = cm - len(codes) * rises // 2
        _fill(g, 0, s, F)
        end = _asc(g, s, F, codes, rises)
        _fill(g, end, cols, F - rises)
    elif sid == "pit":
        s = cm - PIT_W // 2   # (its floor PIT_DEEP cells down: a ledge to a walker, a jump gets out)
        _fill(g, 0, s, F)
        _fill(g, s, s + PIT_W, F + PIT_DEEP)
        _fill(g, s + PIT_W, cols, F)
    elif sid == "ledge":   # (the enemy's side raised; its edge 3 cells toward the player)
        edge = max(ce - 3, cp + 2)
        _fill(g, 0, edge, F)
        _fill(g, edge, cols, F - LEDGE_UP)
    grid = Grid(g)
    return {"id": sid, "name": dict(SCENARIOS)[sid], "cell": CELL, "cols": cols, "rows": ROWS, "cells": g,
            "player": {"x": xp, "floor": grid.surface(xp)}, "enemy": {"x": xe, "floor": grid.surface(xe)},
            "camera": {"w": CAMERA[0], "h": CAMERA[1]}, "distance": dist,
            "face": face if face in (-1, 1) else (-1 if xp < xe else 1)}


def grid_of(room):
    return Grid(room["cells"])
