"""Enemy AI for cloned enemies: HoD Script, its compiler to bytecode, the rule-list and state-machine forms that
compile to it, and a reference VM (the C++ engine in tools/enemyai does the same in the game, frame by frame).

Three ways to write an enemy's AI, one result:
  * rule list    ("When a player is within 200 px -> walk toward them at 1.5, every 3 s 40% -> shoot Axe")
  * state machine (states with what to do on entering and while in them, arrows with conditions)
  * HoD Script   (the full language below)
The rule list and the state machine are turned into HoD Script, which is compiled to bytecode. The bytecode is what
the game runs; it is written into the reserved AI area of the clone's image when the level is installed.

HoD Script, by example:

    # comments start with #
    state idle:                      # the first state is where the enemy starts
        move stop
        face player
        if distance(player) < 200:
            goto chase
        wait 0.5                     # waits are in seconds; the state starts over when it ends

    state chase:
        move toward player 1.5       # a movement setting: it keeps moving every frame until another "move"
        every 3:                     # at most once per 3 seconds in this state
            if chance(40):
                shoot "axe" speed 3
        if distance(player) > 400 or distance(home) > 300:
            goto idle

Statements:
  state NAME:            a state (top level only)
  if C: / elif C: / else:, while C:
  NAME = EXPR            a variable (numbers only; shared by all states of this enemy)
  goto NAME              enter another state (its body starts from the top)
  wait EXPR              pause this state for EXPR seconds (movement settings go on meanwhile)
  every EXPR:            the block runs at most once per EXPR seconds while in this state
  stop                   end this run of the state (it starts over next frame)
  ACTION args...         see ACTIONS
Expressions: numbers, + - * / %, comparisons (< <= > >= == !=), and / or / not, parentheses, sensors (SENSORS),
  and functions: chance(P) (P % of the time), random(A, B), abs(X), min(A, B), max(A, B).
"""
import math
import os
import re
import struct

FORMAT = 1   # bytecode format. Changing the bytecode (an opcode, an operand) means bumping this AND enemyclone.LAYOUT:
             # the interpreter is built into each clone's module, and LAYOUT is what installs check modules against
MAX_BLOB = 0x10000 - 12 - 8   # the whole compiled AI (header, texts, code) in the AI area after its 12-byte "HAIM" header
                              # (the last 8 bytes stay free for the gravity record: enemyclone.GRAVITY_SIZE)
FORMAT2 = 2  # a program that uses EXT or a format-2 function (hodai_vm.h): engines from before refuse it, so the enemy
             # keeps its own AI there; programs without them stay format 1
MAGIC = b"HAI1"
MAX_CODE = 0xF000   # the reserved AI area (hodlib/enemyclone.AI_AREA) minus the header
MAX_STATES = 32
MAX_VARS = 32

# Things an enemy can sense (numbers). Units: pixels, pixels per frame (60 frames a second), seconds, percent.
SENSORS = {
    "distance": ("player", "home"),      # distance(player): to the nearest living player; distance(home): to its start
    "dx": ("player", "home"),            # horizontal offset to it (positive: to the right)
    "dy": ("player", "home"),            # vertical offset to it (positive: below)
    "facing_player": (),                 # 1 when it faces the nearest player
    "on_ground": (),                     # 1 when standing on something
    "wall_ahead": (),                    # 1 when a wall is right in front
    "ledge_ahead": (),                   # 1 when the floor ends right in front
    "hp": (),                            # current HP
    "hp_percent": (),                    # current HP in percent of the maximum
    "time_in_state": (),                 # seconds since the current state was entered
    "anim_done": (),                     # 1 when the animation playing has ended
    "players": (),                       # how many players are alive
}
FUNCTIONS = {"chance": 1, "random": 2, "abs": 1, "min": 2, "max": 2,
             # (format 2, hodai_vm.h SIN..SIGN: degrees for sin / cos / atan2(y, x); randint(A, B) as the game's random
             # whole number, A up to B - 1, never B; round: halves up)
             "sin": 1, "cos": 1, "sqrt": 1, "atan2": 2, "floor": 1, "round": 1, "randint": 2, "sign": 1}
FORMAT2_FUNCTIONS = ("sin", "cos", "sqrt", "atan2", "floor", "round", "randint", "sign")

# Format 2 (hodai_vm.h EXT id n): values and actions the engines answer through Host::ext. name -> (id, arguments).
# Both engines and the preview carry each out (docs/research/AI_COPY_FIDELITY.md says how); a base or engine that can't
# answers 0 / does nothing. Sounds and effects are capped per enemy at EXT_RATE (a frame, a second: hodai_vm.h Rate).
EXT = {
    # values
    "vx": (0, 0),            # its velocity, px a frame (positive: right / down)
    "vy": (1, 0),
    "frame_time": (2, 0),    # this frame's length in seconds (the game's dt)
    "hard_mode": (3, 0),     # 1 when the game is played on Hard
    "hit": (4, 0),           # 1 on the first think after it lost HP
    "in_water": (5, 0),      # 1 when its position is in water
    "room": (6, 1),          # the room number at its position (0), its target player's (1) or its home (2); 0: outside
    "field": (7, 2),         # (offset, kind) of its own object: only made by the compiler, for placement()
    "sees_player": (8, 0),   # 1 when no wall cell lies between it and its target player (the game's own test)
    "has_path": (9, 0),      # 1 when its placement has a patrol path (the level's Paths layer; the HoD proxy's)
    "anim_frame": (10, 0),   # the key frame number its animation shows now (the sprite's frame: not the animation
                             # clock, inner +0x14 in 1/60 s, that some classes' own code times by, e.g. the Axe Knight's
                             # walk; the Fire / Thunder / Sea Demon: their jointed part's key)
    "room_left": (11, 0),    # its room's left edge minus its x (px, negative: to the left); 0 outside a room
    "room_right": (12, 0),   # its room's right edge minus its x (px); 0 outside a room
    "own_running": (13, 0),  # 1 while an `own state N` it started is running (the wait after `own state` reads it)
    # actions (a statement: its answer is dropped)
    "velocity": (32, 2),     # a movement setting: that velocity (px a frame) every frame, without turning it
    "offset": (33, 2),       # its picture drawn DX, DY px from its body (the body, its hit box, does not move)
    "opacity": (34, 1),      # its picture's opacity, 0 to 100 %
    "rotate": (35, 1),       # its picture turned DEG degrees (counter-clockwise)
    "scale": (36, 1),        # its picture's size (1 = normal)
    "show": (37, 1),         # 1 shown, 0 hidden (hide)
    "sound": (38, 1),        # the game's sound N at its position
    "effect": (39, 3),       # the game's effect N at DX, DY px from it
    "teleport": (40, 2),     # moved DX, DY px at once (teleport home: back to its home)
    "harmless": (41, 1),     # 1: its touch does not hurt; 0: it does again
    "heal": (42, 0),         # its HP back to full
    "own_sound": (43, 1),    # its own sound N (its Sounds list, 0 first): written `sound "NAME"`, made by the compiler
    "path_move": (44, 1),    # `move path [SPEED]`: along its placement's patrol path (move mode 9; 0: the path's speed)
    "form": (45, 1),         # R. The Count only: his form N (0 / 1 first form, 2 true form): the engine shows that form's
                             # parts, animates and boxes them (FORM_BASES; elsewhere refused by the AI check)
    "hitbox": (46, 4),       # `hitbox L, T, R, B`: an attack box for this frame, L..R px ahead, T..B px down (DLC bases)
    "hitbox_frame": (47, 1), # `hitbox frame N`: box N of its animation's frame now as an attack box for this frame (DLC)
    "own_state": (48, 2),    # `own state N [, COLUMN]`: its base's own state N (OWN_STATES; -1: no column given); the
                             # compiler adds the wait while own_running (AI_ENGINE_SHARED_RULES.md §8)
    "voice": (49, 1),        # `voice "VX_NAME"`: the game's voice cue of that name at its position, in the voice
                             # language set (the id of the name in the game's sound table; AI_ENGINE_SHARED_RULES.md §9)
}
# An enemy's own sounds (the Enemy Maker's Sounds list, hodlib/enemysounds.py): `sound "NAME"` plays one, by its name in
# that list; the compiler turns the name into its place (own_sound N)
MAX_SOUNDS = 16
SOUND_NAME_RE = re.compile(r"^[A-Za-z0-9_][A-Za-z0-9_ \-]{0,23}\Z")
EXT_RATE = (2, 8)
EXT_VALUES = ("vx", "vy", "frame_time", "hard_mode", "hit", "in_water", "sees_player", "has_path", "anim_frame",
              "room_left", "room_right", "own_running")   # (bare words)
EXT_ACTIONS = ("velocity", "offset", "opacity", "rotate", "scale", "show", "hide", "sound", "effect", "teleport",
               "harmless", "heal", "form", "hitbox", "voice")
# `voice "VX_NAME"` (EXT voice): the name's place in the game's sound table (soundnames.py:
# the table at 0x821091C0, 0x80 bytes a name); only VX_ names (the game swaps VX_ / VXJ_ to the voice
# language itself; other names are plain sounds: sound N). The engines pass the table entry to the game's play by name.
SOUND_TABLE_COUNT = 0x1683
VOICE_UNKNOWN = 'voice "%s": the game has no voice of that name (the VX_ names of its sound table)'
VOICE_NOT_VX = 'voice "%s": voice takes a VX_ name; for other game sounds write sound N'
VOICE_SYNTAX = 'write voice "VX_NAME" (one game voice, by its name)'


def sound_table_id(name):
    """The id of `name` in the game's sound table, or None."""
    from . import soundnames
    return soundnames.number(name)
# A base's own values, by name (read only, the engine's field read): {base: {name: (offset, kind, what)}}; each a flag,
# compiled as field(OFFSET, KIND) != 0 (format 2, as every ext). Only on that base (elsewhere: refused)
OWN_VALUES = {"harpy": {"carrying": (0xF3D8, "u8", "1 while it carries something to throw (its own throw clears it; "
                                                   "set by its activation, not a level-editor setting)")}}
_OWN_VALUE_WORDS = {n for v in OWN_VALUES.values() for n in v}
# field kinds (hodai_vm EXT field: the enemy's own object, read only): 0 u8, 1 u16, 2 u32, 3 f32
FIELD_KINDS = {"u8": 0, "u16": 1, "u32": 2, "f32": 3}
# The level editor's placement settings (tools/editor/static/editor.js FLAG_FIELDS, in its order: placement(1) is the
# first) as the enemy's own code keeps them after reading its placement: per base, (label, expression over field
# reads). The values are the level editor's numbers (what the box or field shows). A base not here: placement() is
# refused ("not decoded yet").
def _f(off, kind):
    return ("ext", "field", [("num", float(off)), ("num", float(FIELD_KINDS[kind]))])


def _b(op, a, b):
    return ("bin", op, a, b)


# The decoders live in tools/hodlib/ai_placement/<base>.json, one per base: {"base", "settings": [{"label", "expr",
# "what"}], "sources": [str]}, "expr" a HoD Script expression over field(OFFSET, KIND) (OFFSET may be hex: 0xF444;
# KIND u8 / u16 / u32 / f32) of the enemy's own object: the field its own placement code fills (docs/research/ai_copies/
# <base>.md says which). Read once (placement_table()); a damaged file is left out (placement() is then refused there).
PLACEMENT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "ai_placement")
_PLACEMENT = None


def placement_expr(text):
    """A decoder's expression (its field() reads allowed) -> the compiler's tree. ScriptError when it is not one."""
    src = re.sub(r"\b0x([0-9A-Fa-f]+)\b", lambda m: str(int(m.group(1), 16)), str(text))
    e = _Expr(_tokens(src, 0), 0)
    e.fields = True
    x = e.parse()
    if e.i != len(e.t):
        raise ScriptError("unexpected %r" % (e.t[e.i][1],))
    return x


def placement_table():
    """{base: ((label, tree), ...)} from PLACEMENT_DIR (read once)."""
    global _PLACEMENT
    if _PLACEMENT is None:
        import json
        out = {}
        if os.path.isdir(PLACEMENT_DIR):
            for f in sorted(os.listdir(PLACEMENT_DIR)):
                if not f.endswith(".json"):
                    continue
                try:
                    with open(os.path.join(PLACEMENT_DIR, f), encoding="utf-8") as fh:
                        d = json.load(fh)
                    out[str(d["base"])] = tuple((str(k["label"]), placement_expr(k["expr"])) for k in d["settings"])
                except (OSError, ValueError, KeyError, TypeError, ScriptError):
                    continue
        _PLACEMENT = out
    return _PLACEMENT

# Actions: name -> list of (word or "*" for an argument). Units as above.
ACTIONS = {
    # movement settings (kept every frame until changed)
    "move": "stop | toward player SPEED | away player SPEED | forward SPEED | home SPEED | patrol SPEED | fly toward player SPEED | hover SPEED | path [SPEED]",
    "gravity": "on | off",               # off: it floats (flies) instead of falling
    "walls": "on | off",                 # off: it passes through walls; on: walls, floors and ceilings stop it (flyers get a body box)
    "leash": "RANGE",                    # it never goes farther than RANGE px from its start (0: no limit): patrol turns there, other moves stop
    "face": "player | left | right | away",
    "turn": "",                          # turn around
    "jump": "HEIGHT",                    # jump up to HEIGHT px (when on the ground)
    # one-off actions
    "anim": "N",                         # play animation N of its sprite
    "attack": "N | own [N]",             # play animation N with its attack boxes hurting players; "attack own": the
                                         # base-game enemy's own attack N (1 when left out), its real projectile
                                         # (ATTACK_OWN: only on enemies made from base-game enemies)
    "shoot": "NAME [speed SPEED] [angle DEGREES] [from X, Y]",   # fire a projectile of that type toward where it faces (angle up/down); from: px ahead, px down of its position (default: its body's front edge, middle height)
    "spawn": "NAME [at DX, DY]",         # (not in the game: refused, minions are shots; kept so old scripts say why)
    "say": "TEXT",                       # write to the game log (for testing)
    # format 2 (EXT): its velocity, picture, sounds and effects
    "velocity": "VX, VY",                # a movement setting: that velocity (px a frame) every frame; it does not turn
    "offset": "DX, DY",                  # its picture drawn DX, DY px from its body
    "opacity": "PERCENT",                # its picture's opacity (0 invisible .. 100)
    "rotate": "DEGREES",                 # its picture turned (counter-clockwise)
    "scale": "SIZE",                     # its picture's size (1 normal)
    "show": "",                          # its picture shown
    "hide": "",                          # its picture hidden
    "sound": "N",                        # the game's sound N at its position (sound "NAME": its own sound NAME)
    "voice": "\"VX_NAME\"",              # the game's voice of that name at its position (in the voice language set)
    "effect": "N [at DX, DY]",           # the game's effect N at its position (or DX, DY px from it)
    "teleport": "DX, DY | home",         # moved at once
    "harmless": "on | off",              # on: its touch does not hurt players
    "heal": "",                          # its HP back to full
    "form": "N",                         # R. The Count only: his form (0 / 1 first, 2 true form; FORM_BASES)
    "hitbox": "L, T, R, B | frame N",    # an attack box for this frame only (write it every frame it should hurt):
                                         # L..R px ahead, T..B px down of its position, or box N (0 first) of its
                                         # animation's frame now; enemies made from DLC enemies only (HITBOX_DLC)
    "own": "state N [, COLUMN]",         # its base's own state N (its intro, teleport, transform ...), run by its own
                                         # code; the AI waits until it ends. Only my AI, OWN_STATES bases only
}
MOVES = {"stop": 0, "toward": 1, "away": 2, "forward": 3, "home": 4, "patrol": 5, "fly": 6, "hover": 7}
VELOCITY_MODE = 8   # (the movement setting `velocity VX, VY` makes: the engines' move mode 8, never a `move` word)
# `move path [SPEED]`: along the patrol path its placement is linked to (the level's Paths layer), pausing at each
# point as the path says; SPEED px a frame (left out: the path's own speed). Format 2 (EXT path_move, the exe engine's
# move mode 9, which asks the HoD proxy's enemy paths each frame); with no path it stands. Only enemies made from
# base-game enemies, and from DLC enemies but bosses on an OpenHoD that can (enemypaths.MOVE_PATH_WITH): path_errors
PATH_MODE = 9
PATH_DLC = ("line %d: move path: in this game only enemies made from base-game enemies can follow a patrol path from their "
            "AI (a newer OpenHoD can move copies of DLC enemies too)")
PATH_DLC_BOSS = "line %d: move path: this enemy is made from a boss, and bosses don't follow patrol paths"
# Projectiles a cloned enemy can fire: name -> (shot class type, id, the DLC whose shot DLL it is). The game finds a
# shot DLL by this pair (registered at boot from every installed package's dllshot*.dll; docs/research/ENEMY_AI.md).
SHOTS = {
    "axe": (0, 61, "Origins"), "fireball": (8, 23, "Origins"), "bone": (8, 24, "Origins"),
    "dracula fire": (11, 6, "Origins"), "dracula wave": (11, 7, "Origins"),
    "legion fire": (11, 100, "The One Who is Many"), "legion body": (11, 101, "The One Who is Many"),
    "legion laser": (0, 6, "The One Who is Many"), "fly swarm": (11, 5, "Lord of Flies"),
    # (2026-11-29, the shots the official enemies of these DLC make, read in their code: docs/research/ai_copies)
    "medusa snake": (0, 75, "Origins"), "mummy bandage": (0, 76, "Origins"), "sickle": (0, 78, "Origins"),
    "fish head spit": (11, 1, "The One Who is Many"), "ukoback fire": (0, 55, "The One Who is Many"),
    "slogra spear": (11, 2, "Lord of Flies"), "gaibon fire": (11, 3, "Lord of Flies"),
    "fugu shot": (0, 80, "Legend of Fuma"), "dokugan eye": (0, 86, "Legend of Fuma"),
    "oxocutioner soul": (0, 88, "Legend of Fuma"), "oxocutioner pillar": (0, 88, "Legend of Fuma"),
    "chimyriad shot": (0, 89, "Legend of Fuma"), "ryukotsuki fire": (11, 4, "Legend of Fuma"),
    "ryukotsuki rock": (0, 88, "Legend of Fuma"), "dokugan bomb": (0, 86, "Legend of Fuma"),
    # (2026-12-09, Ryukotsuki's form-3 fan: his fire (11, 4) as his fan sends it, flying along the shoot's angle)
    "ryukotsuki fan": (11, 4, "Legend of Fuma"), "ryukotsuki fan lead": (11, 4, "Legend of Fuma"),
}
# The request's argument (+32) a shot gets from both engines (hodai_vm.h shot_arg: keep the two alike), as the shot's own
# base passes it; every other shot gets 0. The bone's 1 is the thrown bone; with 0 it is a spawner that makes a second
# bone (B-em-clone-shot-cap-double). The Decapiclops shot (0, 86) reads it as its mode: 1 its eye shot (170 px/s along
# the request's velocity), 4 its sweep's falling shot ("dokugan bomb", by the key's name: SHOT_ARG_NAMED), 0 a
# player-soul helper that fires two extra shots. The Oxocutioner's shot (0, 88) as Ryukotsuki drops it ("ryukotsuki
# rock"): 2, its falling blade. Ryukotsuki's fire (11, 4) as his form-3 fan sends it (SHOT_AIMED: name -> the lead
# shot): the mode (3, the lead and all on Hard 4: the big one), its bounces (2, Hard 3), the shoot's direction in
# 2-degree steps (shot_deg) and the lead's sound flag; "ryukotsuki fire" 0, his breath (hodai_vm.h says more).
SHOT_ARG = {(8, 24): 1, (0, 86): 1}
SHOT_ARG_NAMED = {"dokugan bomb": 4, "ryukotsuki rock": 2, "oxocutioner pillar": 2}   # (the pillar: 0x89212B88 passes 2)
SHOT_AIMED = {"ryukotsuki fan": False, "ryukotsuki fan lead": True}
# `from X, Y` of these shots: X px from its target player's x (not turned with its facing; left out 0), Y px down of its
# own position, as Ryukotsuki drops his rocks over the player (hodai_vm.h shot_at_target)
SHOT_AT_TARGET = ("ryukotsuki rock",)


def shot_deg(direction, angle):
    """The direction of `shoot ... angle ANGLE` (up from where it faces; direction its facing, +1 right) in the shots'
    own count: degrees from straight right, clockwise (y down), 0 up to 360 (hodai_vm.h shot_deg; not a number: NaN,
    as C's fmod gives)."""
    if not math.isfinite(angle):
        return math.nan
    d = math.fmod(180.0 + angle if direction < 0 else -angle, 360.0)
    return d + 360.0 if d < 0 else d


def shot_at_target(name):
    return name in SHOT_AT_TARGET


def shot_arg(t, i, name=None, deg=0.0, hard=False):
    """The request's +32 for shot (t, i) fired as `shoot NAME` (hodai_vm.h shot_arg; name None: no name known), with
    deg its direction (shot_deg) and hard the game's difficulty for Ryukotsuki's fan."""
    if (t, i) == (11, 4) and name in SHOT_AIMED:
        lead = SHOT_AIMED[name]
        a = (min(int(deg), 360) >> 1) if math.isfinite(deg) and deg > 0 else 0
        return (0x01000000 if lead else 0) | (0x30000 if hard else 0x20000) | a << 8 | (4 if lead or hard else 3)
    if name in SHOT_ARG_NAMED and tuple(SHOTS[name][:2]) == (t, i):
        return SHOT_ARG_NAMED[name]
    return SHOT_ARG.get((t, i), 0)
FACES = {"player": 0, "left": 1, "right": 2, "away": 3}

# Bytecode: one opcode byte, then its operand (if any). Numbers are f32, big-endian (the engine is in a big-endian
# guest image but reads them on the host: it byte-swaps).
OPS = ["NUM", "VAR", "SETVAR", "SENSOR", "FUNC", "BIN", "NOT", "NEG", "JMP", "JZ", "GOTO", "WAIT", "EVERY", "END",
       "MOVE", "GRAVITY", "WALLS", "LEASH", "FACE", "TURN", "JUMP", "ANIM", "ATTACK", "SHOOT", "SPAWN", "SAY", "POP",
       "ATTACK_OWN", "EXT"]   # (ATTACK_OWN, then EXT (format 2): the opcodes before them keep their numbers)
OP = {n: i for i, n in enumerate(OPS)}
BINOPS = ["+", "-", "*", "/", "%", "<", "<=", ">", ">=", "==", "!=", "and", "or"]
SENSOR_IDS = {}
for _n, _args in SENSORS.items():
    for _a in (_args or ("",)):
        SENSOR_IDS["%s(%s)" % (_n, _a) if _a else _n] = len(SENSOR_IDS)
FUNC_IDS = {n: i for i, n in enumerate(FUNCTIONS)}


class ScriptError(ValueError):
    def __init__(self, msg, line=0):
        super().__init__("line %d: %s" % (line, msg) if line else msg)
        self.line = line


# ------------------------------------------------------------------------------------------------ lexer
TOKEN_RE = re.compile(r"\s*(?:(\d+\.\d*|\.\d+|\d+)|(\"[^\"\n]*\")|([A-Za-z_][A-Za-z0-9_]*)|(<=|>=|==|!=|[-+*/%<>()=:,]))")


def _tokens(text, lineno):
    out, pos = [], 0
    text = text.split("#", 1)[0].rstrip()
    while pos < len(text):
        m = TOKEN_RE.match(text, pos)
        if not m or m.end() == pos:
            raise ScriptError("I don't understand %r" % text[pos:pos + 12].strip(), lineno)
        num, s, word, sym = m.groups()
        out.append(("num", float(num)) if num else ("str", s[1:-1]) if s else ("word", word) if word else ("sym", sym))
        pos = m.end()
    return out


def _lines(src):
    """[(line number, indent, tokens)] of the non-empty lines."""
    out = []
    for i, raw in enumerate(src.replace("\t", "    ").split("\n"), 1):
        body = raw.split("#", 1)[0]
        if not body.strip():
            continue
        indent = len(body) - len(body.lstrip(" "))
        out.append((i, indent, _tokens(body, i)))
    return out


# ------------------------------------------------------------------------------------------------ parser
class _Expr:
    """Expression parser over one line's tokens (precedence: or < and < not < comparison < + - < * / % < unary)."""

    def __init__(self, toks, line):
        self.t, self.i, self.line = toks, 0, line

    def peek(self, kind=None, value=None):
        if self.i >= len(self.t):
            return None
        k, v = self.t[self.i]
        if (kind and k != kind) or (value is not None and v != value):
            return None
        return self.t[self.i]

    def take(self, kind=None, value=None):
        tok = self.peek(kind, value)
        if not tok:
            got = self.t[self.i][1] if self.i < len(self.t) else "the end of the line"
            raise ScriptError("expected %s, got %r" % (value or kind, got), self.line)
        self.i += 1
        return tok

    def parse(self):
        return self.or_()

    def or_(self):
        e = self.and_()
        while self.peek("word", "or"):
            self.i += 1
            e = ("bin", "or", e, self.and_())
        return e

    def and_(self):
        e = self.not_()
        while self.peek("word", "and"):
            self.i += 1
            e = ("bin", "and", e, self.not_())
        return e

    def not_(self):
        if self.peek("word", "not"):
            self.i += 1
            return ("not", self.not_())
        return self.cmp()

    def cmp(self):
        e = self.add()
        tok = self.peek("sym")
        if tok and tok[1] in ("<", "<=", ">", ">=", "==", "!="):
            self.i += 1
            e = ("bin", tok[1], e, self.add())
        return e

    def add(self):
        e = self.mul()
        while self.peek("sym") and self.t[self.i][1] in "+-":
            op = self.t[self.i][1]
            self.i += 1
            e = ("bin", op, e, self.mul())
        return e

    def mul(self):
        e = self.unary()
        while self.peek("sym") and self.t[self.i][1] in ("*", "/", "%"):
            op = self.t[self.i][1]
            self.i += 1
            e = ("bin", op, e, self.unary())
        return e

    def unary(self):
        if self.peek("sym", "-"):
            self.i += 1
            return ("neg", self.unary())
        return self.atom()

    def atom(self):
        tok = self.peek()
        if not tok:
            raise ScriptError("an expression is missing", self.line)
        k, v = tok
        if k == "num":
            self.i += 1
            return ("num", v)
        if k == "sym" and v == "(":
            self.i += 1
            e = self.parse()
            self.take("sym", ")")
            return e
        if k == "word":
            self.i += 1
            if v in ("true", "false"):
                return ("num", 1.0 if v == "true" else 0.0)
            if self.peek("sym", "("):
                self.i += 1
                args = []
                if not self.peek("sym", ")"):
                    while True:
                        if self.peek("word") and self.t[self.i][1] in ("player", "home"):   # (sensor targets)
                            args.append(("target", self.t[self.i][1]))
                            self.i += 1
                        else:
                            args.append(self.parse())
                        if not self.peek("sym", ","):
                            break
                        self.i += 1
                self.take("sym", ")")
                if v in SENSORS:
                    allowed = SENSORS[v]
                    if len(args) != (1 if allowed else 0) or (allowed and (args[0][0] != "target" or args[0][1] not in allowed)):
                        raise ScriptError("%s takes %s" % (v, "(" + " or ".join(allowed) + ")" if allowed else "nothing"), self.line)
                    return ("sensor", "%s(%s)" % (v, args[0][1]) if allowed else v)
                if v == "room":   # room / room(player) / room(home)
                    if len(args) != 1 or args[0][0] != "target":
                        raise ScriptError("room takes (player) or (home), or nothing (its own room)", self.line)
                    return ("ext", "room", [("num", 1.0 if args[0][1] == "player" else 2.0)])
                if v == "field" and getattr(self, "fields", False):   # (a placement decoder's own read)
                    if (len(args) != 2 or args[0][0] != "num" or args[1][0] != "var" or args[1][1] not in FIELD_KINDS
                            or not 0 <= args[0][1] < 0x20000):
                        raise ScriptError("write field(OFFSET, u8 | u16 | u32 | f32)", self.line)
                    return _f(int(args[0][1]), args[1][1])
                if v == "placement":   # placement(N): resolved with the base at compile time
                    if len(args) != 1 or args[0][0] != "num" or args[0][1] != int(args[0][1]) or args[0][1] < 1:
                        raise ScriptError("write placement(N): N the setting's place in the level editor's list (1 "
                                          "is the first)", self.line)
                    return ("placement", int(args[0][1]))
                if v in FUNCTIONS:
                    if len(args) != FUNCTIONS[v] or any(a[0] == "target" for a in args):
                        raise ScriptError("%s takes %d number(s)" % (v, FUNCTIONS[v]), self.line)
                    return ("func", v, args)
                raise ScriptError("there is no function %r" % v, self.line)
            if v in SENSORS and not SENSORS[v]:
                return ("sensor", v)
            if v in EXT_VALUES:
                return ("ext", v, [])
            if v == "room":
                return ("ext", "room", [("num", 0.0)])
            if v == "placement":
                raise ScriptError("write placement(N)", self.line)
            if v in _OWN_VALUE_WORDS:   # (resolved with the base at compile time)
                return ("own_value", v)
            if v in SENSORS:
                raise ScriptError("%s needs (player) or (home)" % v, self.line)
            if v in ACTIONS or v in ("state", "if", "elif", "else", "while", "goto", "wait", "every", "stop", "and", "or", "not"):
                raise ScriptError("%r is a command, not a value" % v, self.line)
            return ("var", v)
        raise ScriptError("unexpected %r" % v, self.line)


def parse(src):
    """HoD Script -> {"states": [(name, body, line)], ...}. Bodies are statement lists."""
    lines = _lines(src)
    pos = [0]

    def block(indent):
        out = []
        while pos[0] < len(lines):
            ln, ind, toks = lines[pos[0]]
            if ind < indent:
                break
            if ind > indent:
                raise ScriptError("this line is indented more than the lines above it", ln)
            pos[0] += 1
            out.append(statement(ln, ind, toks))
        return out

    def body(ln, ind):
        if pos[0] >= len(lines) or lines[pos[0]][1] <= ind:
            raise ScriptError("the block after ':' is empty (indent the lines that belong to it)", ln)
        return block(lines[pos[0]][1])

    def colon_expr(toks, ln, start):
        if not toks or toks[-1] != ("sym", ":"):
            raise ScriptError("this line must end with ':'", ln)
        e = _Expr(toks[start:-1], ln)
        x = e.parse()
        if e.i != len(e.t):
            raise ScriptError("unexpected %r" % (e.t[e.i][1],), ln)
        return x

    def statement(ln, ind, toks):
        k, v = toks[0]
        if k == "word" and v == "state":
            raise ScriptError("a state can only start at the left edge, outside other blocks", ln)
        if k == "word" and v in ("if", "while"):
            st = (v, ln, colon_expr(toks, ln, 1), body(ln, ind))
            if v == "if":
                elifs, other = [], None
                while pos[0] < len(lines) and lines[pos[0]][1] == ind and lines[pos[0]][2][0] in (("word", "elif"), ("word", "else")):
                    ln2, _, t2 = lines[pos[0]]
                    pos[0] += 1
                    if t2[0][1] == "elif":
                        elifs.append((colon_expr(t2, ln2, 1), body(ln2, ind)))
                    else:
                        if t2 != [("word", "else"), ("sym", ":")]:
                            raise ScriptError("'else' takes no condition: write 'else:'", ln2)
                        other = body(ln2, ind)
                        break
                return ("if", ln, [(st[2], st[3])] + elifs, other)
            return st
        if k == "word" and v in ("elif", "else"):
            raise ScriptError("'%s' without an 'if' above it" % v, ln)
        if k == "word" and v == "every":
            return ("every", ln, colon_expr(toks, ln, 1), body(ln, ind))
        if k == "word" and v == "goto":
            if len(toks) != 2 or toks[1][0] != "word":
                raise ScriptError("write 'goto STATE'", ln)
            return ("goto", ln, toks[1][1])
        if k == "word" and v == "wait":
            e = _Expr(toks[1:], ln)
            x = e.parse()
            if e.i != len(e.t):
                raise ScriptError("unexpected %r" % (e.t[e.i][1],), ln)
            return ("wait", ln, x)
        if k == "word" and v == "stop" and len(toks) == 1:
            return ("stop", ln)
        if k == "word" and len(toks) >= 2 and toks[1] == ("sym", "="):
            if v in _OWN_VALUE_WORDS:
                raise ScriptError("%s is the enemy's own value, read only: pick another variable name" % v, ln)
            if v in SENSORS or v in FUNCTIONS or v in ACTIONS or v in EXT_VALUES or v in ("room", "placement"):
                raise ScriptError("%r is a built-in name: pick another variable name" % v, ln)
            e = _Expr(toks[2:], ln)
            x = e.parse()
            if e.i != len(e.t):
                raise ScriptError("unexpected %r" % (e.t[e.i][1],), ln)
            return ("set", ln, v, x)
        if k == "word" and v in ACTIONS:
            return ("action", ln) + _action(v, toks[1:], ln)
        raise ScriptError("I don't know the command %r" % v, ln)

    states = []
    while pos[0] < len(lines):
        ln, ind, toks = lines[pos[0]]
        pos[0] += 1
        if ind != 0 or toks[0] != ("word", "state") or len(toks) != 3 or toks[1][0] != "word" or toks[2] != ("sym", ":"):
            raise ScriptError("expected 'state NAME:' here (every command belongs to a state)", ln)
        states.append((toks[1][1], body(ln, 0), ln))
    if not states:
        raise ScriptError("the script has no state (start with 'state NAME:')")
    return states


def _num_arg(toks, i, ln, what):
    """An expression argument from toks[i:] up to the next keyword word (speed/angle/at); -> (expr, next i)."""
    j = i
    depth = 0
    while j < len(toks):
        k, v = toks[j]
        if depth == 0 and ((k == "word" and v in ("speed", "angle", "at", "from") and j > i) or (k == "sym" and v == ",")):
            break
        if k == "sym" and v == "(":
            depth += 1
        if k == "sym" and v == ")":
            depth -= 1
        j += 1
    if j == i:
        raise ScriptError("%s is missing" % what, ln)
    e = _Expr(toks[i:j], ln)
    x = e.parse()
    if e.i != len(e.t):
        # two numbers in a row ("at 10 -20"): take the first only
        j = i + e.i
    return x, j


SHOT_FROM_MAX = 512   # (px: `shoot ... from X, Y` offsets are within this of the enemy's position)


def _shot_offset(x, ln):
    """A `shoot ... from` offset: a plain number (or minus one) -> float; anything else is an error."""
    neg = False
    while x[0] == "neg":
        neg, x = not neg, x[1]
    if x[0] != "num":
        raise ScriptError("write plain numbers after 'from' (px ahead, px down: from 6, -24)", ln)
    v = -float(x[1]) if neg else float(x[1])
    if not abs(v) <= SHOT_FROM_MAX:
        raise ScriptError("a 'from' offset is out of range (-%d to %d px)" % (SHOT_FROM_MAX, SHOT_FROM_MAX), ln)
    return v


def shot_key(t, i, name, frm=None):
    """The engine's key for a shot: "type:id:name", then "@X,Y" for `from X, Y` (engines read the suffix; one built
    before it ignores it and fires from its middle height, as before)."""
    k = "%d:%d:%s" % (t, i, name)
    return k if frm is None else k + "@%s,%s" % (_num(frm[0]), _num(frm[1]))


def split_shot_key(key):
    """A shot key -> (the key without "@X,Y", (X, Y) or None)."""
    k, at, rest = str(key).partition("@")
    if not at:
        return k, None
    try:
        x, y = (float(v) for v in rest.split(","))
    except ValueError:
        return k, None
    return k, (x, y)


def _action(name, a, ln):
    """-> (name, args) with args a dict of constants and expressions."""
    words = [v for k, v in a if k == "word"]
    if name == "move":
        if not a:
            raise ScriptError("move what? (stop, toward player SPEED, away player SPEED, forward SPEED, home SPEED, patrol SPEED, fly toward player SPEED, hover SPEED, path [SPEED])", ln)
        mode = a[0][1]
        if mode == "path":   # (its patrol path: format 2's EXT path_move; SPEED left out = the path's own speed)
            if len(a) == 1:
                return ("ext", {"id": "path_move", "args": [("num", 0.0)]})
            speed, j = _num_arg(a, 1, ln, "the speed")
            if j != len(a):
                raise ScriptError("unexpected %r after the speed" % (a[j][1],), ln)
            return ("ext", {"id": "path_move", "args": [speed]})
        if mode not in MOVES:
            raise ScriptError("unknown move %r" % mode, ln)
        i = 1
        if mode == "fly":
            if len(a) < 3 or a[1] != ("word", "toward") or a[2] != ("word", "player"):
                raise ScriptError("write 'move fly toward player SPEED'", ln)
            i = 3
        elif mode in ("toward", "away"):
            if len(a) < 2 or a[1] != ("word", "player"):
                raise ScriptError("write 'move %s player SPEED'" % mode, ln)
            i = 2
        if mode == "stop":
            if len(a) != 1:
                raise ScriptError("'move stop' takes nothing more", ln)
            return ("move", {"mode": MOVES["stop"], "speed": ("num", 0.0)})
        speed, j = _num_arg(a, i, ln, "the speed")
        if j != len(a):
            raise ScriptError("unexpected %r after the speed" % (a[j][1],), ln)
        return ("move", {"mode": MOVES[mode], "speed": speed})
    if name in ("gravity", "walls"):
        if words != ["on"] and words != ["off"] or len(a) != 1:
            raise ScriptError("write '%s on' or '%s off'" % (name, name), ln)
        return (name, {"on": 1 if words == ["on"] else 0})
    if name == "face":
        if len(a) != 1 or a[0][1] not in FACES:
            raise ScriptError("write 'face player', 'face left', 'face right' or 'face away'", ln)
        return ("face", {"to": FACES[a[0][1]]})
    if name == "turn":
        if a:
            raise ScriptError("'turn' takes nothing more", ln)
        return ("turn", {})
    if name == "attack" and a and a[0] == ("word", "own"):   # attack own [N]: a whole number 1..MAX_OWN_ATTACKS
        if len(a) == 1:
            return ("attack_own", {"n": 1})
        if len(a) != 2 or a[1][0] != "num" or a[1][1] != int(a[1][1]) or not 1 <= a[1][1] <= MAX_OWN_ATTACKS:
            raise ScriptError("write 'attack own' or 'attack own N' (N a whole number from 1 to %d)" % MAX_OWN_ATTACKS, ln)
        return ("attack_own", {"n": int(a[1][1])})
    if name == "own":   # own state N [, COLUMN]: N a whole number (the AI check knows each base's states: OWN_STATES)
        if (len(a) < 2 or a[0] != ("word", "state") or a[1][0] != "num" or a[1][1] != int(a[1][1])
                or not 0 <= a[1][1] <= 127):
            raise ScriptError("write 'own state N' or 'own state N, COLUMN' (N a whole number, the base's own state)", ln)
        arg = None
        if len(a) > 2:
            if a[2] != ("sym", ",") or len(a) == 3:
                raise ScriptError("write 'own state N, COLUMN' (with a comma)", ln)
            arg = _ext_args(a[3:], ln, 1, "'own state N, COLUMN'")[0]
        return ("own_state", {"n": int(a[1][1]), "arg": arg})
    if name in ("leash", "jump", "anim", "attack"):
        x, j = _num_arg(a, 0, ln, "the number")
        if j != len(a):
            raise ScriptError("unexpected %r" % (a[j][1],), ln)
        return (name, {"value": x})
    if name in ("shoot", "spawn", "say"):
        if not a or a[0][0] != "str":
            raise ScriptError('write the name in quotes: %s "NAME"' % name, ln)
        out = {"name": a[0][1]}
        i = 1
        while i < len(a):
            if a[i][0] != "word":
                raise ScriptError("unexpected %r" % (a[i][1],), ln)
            key = a[i][1]
            if name == "shoot" and key in ("speed", "angle"):
                out[key], i = _num_arg(a, i + 1, ln, "the " + key)
            elif name == "shoot" and key == "from":   # from X, Y: px ahead (+) and down (+) of its position, numbers only
                x, i = _num_arg(a, i + 1, ln, "the x offset")
                if i >= len(a) or a[i] != ("sym", ","):
                    raise ScriptError("write 'from X, Y' (with a comma)", ln)
                y, i = _num_arg(a, i + 1, ln, "the y offset")
                out["from"] = (_shot_offset(x, ln), _shot_offset(y, ln))
            elif name == "spawn" and key == "at":   # at DX, DY
                out["dx"], i = _num_arg(a, i + 1, ln, "the x offset")
                if i >= len(a) or a[i] != ("sym", ","):
                    raise ScriptError("write 'at X, Y' (with a comma)", ln)
                out["dy"], i = _num_arg(a, i + 1, ln, "the y offset")
            else:
                raise ScriptError("unexpected %r" % key, ln)
        if name == "say" and len(a) > 1:
            raise ScriptError("say takes one text", ln)
        return (name, out)
    if name in EXT_ACTIONS:
        return _ext_action(name, a, ln)
    raise ScriptError("unknown action %r" % name, ln)


def _ext_args(a, ln, n, what):
    """n comma-separated expressions from tokens a -> [expr]."""
    out, i = [], 0
    for k in range(n):
        if i >= len(a):
            raise ScriptError("write %s" % what, ln)
        x, i = _num_arg(a, i, ln, "a number")
        out.append(x)
        if k < n - 1:
            if i >= len(a) or a[i] != ("sym", ","):
                raise ScriptError("write %s (with a comma)" % what, ln)
            i += 1
    if i != len(a):
        raise ScriptError("unexpected %r: write %s" % (a[i][1], what), ln)
    return out


def _ext_action(name, a, ln):
    """A format-2 action -> ("ext", {"id": EXT name, "args": [expr]})."""
    if name == "sound" and a and a[0][0] == "str":   # sound "NAME": its own sound (its place found at compile time)
        if len(a) != 1:
            raise ScriptError("write sound \"NAME\" (one of its own sounds) or sound N (the game's sound N)", ln)
        return ("ext", {"id": "own_sound", "args": [], "sound": a[0][1]})
    if name == "voice":   # voice "VX_NAME": the name's id in the game's sound table, found here
        if len(a) != 1 or a[0][0] != "str":
            raise ScriptError(VOICE_SYNTAX, ln)
        cue = str(a[0][1])
        if not cue.startswith("VX_"):
            raise ScriptError(VOICE_NOT_VX % cue, ln)
        sid = sound_table_id(cue)
        if sid is None:
            raise ScriptError(VOICE_UNKNOWN % cue, ln)
        return ("ext", {"id": "voice", "args": [("num", float(sid))]})
    if name in ("show", "hide", "heal"):
        if a:
            raise ScriptError("'%s' takes nothing more" % name, ln)
        if name == "heal":
            return ("ext", {"id": "heal", "args": []})
        return ("ext", {"id": "show", "args": [("num", 1.0 if name == "show" else 0.0)]})
    if name == "harmless":
        if len(a) != 1 or a[0] not in (("word", "on"), ("word", "off")):
            raise ScriptError("write 'harmless on' or 'harmless off'", ln)
        return ("ext", {"id": "harmless", "args": [("num", 1.0 if a[0][1] == "on" else 0.0)]})
    if name == "teleport":
        if a == [("word", "home")]:
            return ("ext", {"id": "teleport", "args": [("sensor", "dx(home)"), ("sensor", "dy(home)")]})
        return ("ext", {"id": "teleport", "args": _ext_args(a, ln, 2, "'teleport DX, DY' or 'teleport home'")})
    if name in ("velocity", "offset"):
        return ("ext", {"id": name, "args": _ext_args(a, ln, 2, "'%s X, Y'" % name)})
    if name == "effect":
        at = [j for j, t in enumerate(a) if t == ("word", "at")]
        if at:
            n = _ext_args(a[:at[0]], ln, 1, "'effect N' or 'effect N at DX, DY'")
            return ("ext", {"id": "effect", "args": n + _ext_args(a[at[0] + 1:], ln, 2, "'effect N at DX, DY'")})
        return ("ext", {"id": "effect", "args": _ext_args(a, ln, 1, "'effect N'") + [("num", 0.0), ("num", 0.0)]})
    if name == "hitbox":
        if a and a[0] == ("word", "frame"):
            return ("ext", {"id": "hitbox_frame", "args": _ext_args(a[1:], ln, 1, "'hitbox frame N'")})
        return ("ext", {"id": "hitbox", "args": _ext_args(a, ln, 4, "'hitbox L, T, R, B' or 'hitbox frame N'")})
    return ("ext", {"id": name, "args": _ext_args(a, ln, 1, "'%s %s'" % (name, ACTIONS[name]))})


# ------------------------------------------------------------------------------------------------ compiler
MAX_STACK = 48   # the engine's VM stack holds 64 values (hodai_vm.h kStack): room left for statements' own values


def _stack_need(e):
    """How many VM stack slots evaluating the expression `e` takes at most (as compile_script emits it)."""
    k = e[0]
    if k in ("num", "var", "sensor"):
        return 1
    if k in ("func", "ext"):
        return max([i + _stack_need(a) for i, a in enumerate(e[2])] + [1])
    if k == "placement":
        return 8
    if k == "own_value":
        return 3
    if k == "bin":
        if e[1] in ("and", "or"):   # (the left side is popped by its jump before the right side runs)
            return max(_stack_need(e[2]), _stack_need(e[3]))
        return max(_stack_need(e[2]), 1 + _stack_need(e[3]))
    if k in ("not", "neg"):
        return _stack_need(e[1])
    return 1


def compile_script(src, shots=None, enemies=None, base=None, sounds=None, own_shots=None):
    """HoD Script -> bytecode blob (bytes). `shots` / `enemies`: the names `shoot` and `spawn` may use (None: any).
    own_shots: (M5, enemies made from scratch) {name: (type, id)} of the enemy's own projectiles: then `shoot` takes
    only those (the DLC's SHOTS are refused: user decision 4, FROM_SCRATCH_ENEMY_DESIGN.md).
    base: the enemy's base (customenemies), for placement(N) (PLACEMENT); None: placement() is refused.
    sounds: the names of the enemy's own sounds, in order (`sound "NAME"`; None or empty: it has none).
    Raises ScriptError with the line of the first problem."""
    try:
        return _compile_script(src, shots, enemies, base, sounds, own_shots)
    except RecursionError:
        raise ScriptError("an expression is too long or nested too deeply: split it over several lines (with variables)")
    except struct.error:
        raise ScriptError("the script is too long for the AI area (at most %d bytes of code)" % MAX_CODE)


def _compile_script(src, shots, enemies, base=None, sounds=None, own_shots=None):
    states = parse(src)
    names = [s[0] for s in states]
    if len(set(names)) != len(names):
        dup = sorted({n for n in names if names.count(n) > 1})
        raise ScriptError("two states share a name (%s)%s" % (", ".join(dup), "; a state with entry actions also makes "
                          "a state NAME__loop, so don't name one that way" if any(n.endswith("__loop") for n in dup) else ""))
    if len(states) > MAX_STATES:
        raise ScriptError("at most %d states" % MAX_STATES)
    code = bytearray()
    strings, variables, everys = [], [], [0]
    fixups = []   # (code offset of a u16 state index, state name, line)
    line_at = []   # ((code offset, script line) as each statement starts: the preview maps its pc to a line)
    own = []      # (the `attack own` lines: (N, line))
    path_lines = []   # (the `move path` lines)
    form_lines = []   # (the `form N` lines)
    hitbox_lines = []   # (the `hitbox` lines)
    own_state_lines = []   # (the `own state` lines: (N, line))
    fmt2 = [False]   # (EXT or a format-2 function used: the blob says format 2)

    def u8(v):
        code.append(v)

    def u16(v):
        code.extend(struct.pack(">H", v))

    def f32(v):
        if not math.isfinite(v) or abs(v) > 3.0e38:
            raise ScriptError("a number is out of range")
        code.extend(struct.pack(">f", v))

    def string(s):
        if s not in strings:
            if len(strings) >= 255:
                raise ScriptError("too many texts and names")
            strings.append(s)
        return strings.index(s)

    def var(n, ln):
        if n not in variables:
            if len(variables) >= MAX_VARS:
                raise ScriptError("at most %d variables" % MAX_VARS, ln)
            variables.append(n)
        return variables.index(n)

    def _expr(e, ln):
        k = e[0]
        if k == "num":
            u8(OP["NUM"]); f32(e[1])
        elif k == "var":
            u8(OP["VAR"]); u8(var(e[1], ln))
        elif k == "sensor":
            u8(OP["SENSOR"]); u8(SENSOR_IDS[e[1]])
        elif k == "func":
            for a in e[2]:
                _expr(a, ln)
            if e[1] in FORMAT2_FUNCTIONS:
                fmt2[0] = True
            u8(OP["FUNC"]); u8(FUNC_IDS[e[1]])
        elif k == "ext":
            for a in e[2]:
                _expr(a, ln)
            fmt2[0] = True
            u8(OP["EXT"]); u8(EXT[e[1]][0]); u8(len(e[2]))
        elif k == "placement":
            known = placement_table().get(base)
            if not known:
                raise ScriptError("placement(%d): %s" % (e[1], "this enemy's placement settings are not decoded yet"
                                  if base else "placement() needs the enemy's base"), ln)
            if e[1] > len(known):
                raise ScriptError("placement(%d): this enemy has %d placement setting%s (%s)" % (
                    e[1], len(known), "" if len(known) == 1 else "s", ", ".join(lbl for lbl, _ in known)), ln)
            _expr(known[e[1] - 1][1], ln)
        elif k == "own_value":
            known = (OWN_VALUES.get(base) or {}).get(e[1])
            if not known:
                raise ScriptError("%s: only an enemy made from the base-game %s has it" % (e[1], " or ".join(
                    b for b, v in OWN_VALUES.items() if e[1] in v)), ln)
            _expr(_b("!=", _f(known[0], known[1]), ("num", 0.0)), ln)
        elif k == "bin":
            if e[1] in ("and", "or"):   # (short-circuit: chance() must not be rolled when it does not matter)
                _expr(e[2], ln)
                other = jump("JZ")   # left false: "or" needs the right side, "and" is 0
                if e[1] == "or":     # left true: 1
                    u8(OP["NUM"]); f32(1.0)
                else:                # left true: the right side, as 0/1
                    _expr(e[3], ln); u8(OP["NOT"]); u8(OP["NOT"])
                end = jump("JMP")
                land(other)
                if e[1] == "or":
                    _expr(e[3], ln); u8(OP["NOT"]); u8(OP["NOT"])
                else:
                    u8(OP["NUM"]); f32(0.0)
                land(end)
            else:
                _expr(e[2], ln); _expr(e[3], ln)
                u8(OP["BIN"]); u8(BINOPS.index(e[1]))
        elif k == "not":
            _expr(e[1], ln); u8(OP["NOT"])
        elif k == "neg":
            _expr(e[1], ln); u8(OP["NEG"])
        else:
            raise ScriptError("%s cannot be used here" % k, ln)

    def expr(e, ln):
        if _stack_need(e) > MAX_STACK - 2:   # (a statement keeps up to 2 values of its own while evaluating)
            raise ScriptError("this expression is nested too deeply: split it over several lines (with variables)", ln)
        _expr(e, ln)

    def jump(op):
        u8(OP[op]); at = len(code); u16(0)
        return at

    def land(at, target=None):
        struct.pack_into(">H", code, at, len(code) if target is None else target)

    def stmts(body):
        for st in body:
            stmt(st)

    def stmt(st):
        k, ln = st[0], st[1]
        line_at.append((len(code), ln))   # (the preview's pc -> line: meta "lines"; the bytecode is unchanged)
        if k == "if":
            ends = []
            for cond, b in st[2]:
                expr(cond, ln)
                nxt = jump("JZ")
                stmts(b)
                ends.append(jump("JMP"))
                land(nxt)
            if st[3]:
                stmts(st[3])
            for e in ends:
                land(e)
        elif k == "while":
            top = len(code)
            expr(st[2], ln)
            out = jump("JZ")
            stmts(st[3])
            u8(OP["JMP"]); u16(top)
            land(out)
        elif k == "every":
            slot = everys[0]
            if slot >= 255:
                raise ScriptError("too many 'every' blocks", ln)
            everys[0] += 1
            expr(st[2], ln)
            u8(OP["EVERY"]); u8(slot)   # pops the period, pushes 1 when due (and restarts that timer)
            skip = jump("JZ")
            stmts(st[3])
            land(skip)
        elif k == "goto":
            if st[2] not in names:
                raise ScriptError("there is no state %r" % st[2], ln)
            u8(OP["GOTO"]); fixups.append((len(code), st[2], ln)); u16(0)
        elif k == "wait":
            expr(st[2], ln); u8(OP["WAIT"])
        elif k == "stop":
            u8(OP["END"])
        elif k == "set":
            expr(st[3], ln); u8(OP["SETVAR"]); u8(var(st[2], ln))
        elif k == "action":
            name, args = st[2], st[3]
            if name == "move":
                expr(args["speed"], ln); u8(OP["MOVE"]); u8(args["mode"])
            elif name in ("gravity", "walls"):
                u8(OP[name.upper()]); u8(args["on"])
            elif name == "face":
                u8(OP["FACE"]); u8(args["to"])
            elif name == "turn":
                u8(OP["TURN"])
            elif name in ("leash", "jump", "anim", "attack"):
                expr(args["value"], ln); u8(OP[name.upper()])
            elif name == "attack_own":   # (the AI check says per base whether it has that attack: check(ai, base))
                u8(OP["ATTACK_OWN"]); u8(args["n"])
                own.append((args["n"], ln))
            elif name == "own_state":   # (EXT own_state N, COLUMN (-1: none), then the wait while own_running: each
                # frame it ends here until the engine says the state is over; refused (nothing started): no wait)
                own_state_lines.append((args["n"], ln))
                expr(("ext", "own_state", [("num", float(args["n"])), args["arg"] or ("num", -1.0)]), ln)
                u8(OP["POP"])
                top = len(code)
                _expr(("ext", "own_running", []), ln)
                out = jump("JZ")
                u8(OP["NUM"]); f32(0.0); u8(OP["WAIT"])
                u8(OP["JMP"]); u16(top)
                land(out)
            elif name == "shoot":   # (the engine gets "type:id:name": the game's key for the shot DLL)
                known = SHOTS if shots is None else {k: v for k, v in SHOTS.items() if k in shots}
                if own_shots is not None:
                    known = {k: tuple(v[:2]) + ("own",) for k, v in own_shots.items()}
                    if args["name"] not in known:
                        raise ScriptError(("it has no projectile %r of its own (its shots: %s)" % (args["name"], ", ".join(sorted(known))))
                                          if known else "it has no projectiles of its own yet: add one in its Shots tab", ln)
                if args["name"] not in known:
                    raise ScriptError("there is no projectile %r (there are: %s)" % (args["name"], ", ".join(sorted(known))), ln)
                if own_shots is not None and args.get("from") is not None:
                    raise ScriptError("'from' is for clones and base-game copies: an enemy made from scratch's "
                                      "shots start where its own code puts them", ln)
                t, i, _ = known[args["name"]]
                expr(args.get("speed", ("num", 0.0)), ln); expr(args.get("angle", ("num", 0.0)), ln)
                key = shot_key(t, i, args["name"], args.get("from"))
                if len(key) > 63:   # (the engines' string slots: hodai_vm.h Program::load; a cut key would lose its "@X,Y")
                    raise ScriptError("this shoot's name and 'from' are too long together", ln)
                u8(OP["SHOOT"]); u8(string(key))
            elif name == "spawn":   # (DLC enemy code can't create enemies: minions are projectiles, as Legion's)
                raise ScriptError(SPAWN_REFUSED, ln)
            elif name == "say":
                u8(OP["SAY"]); u8(string(args["name"]))
            elif name == "ext":
                ext_args = args["args"]
                if "sound" in args:   # (sound "NAME": its place in the enemy's own Sounds list)
                    known = [str(n).lower() for n in (sounds or [])]
                    if str(args["sound"]).lower() not in known:
                        raise ScriptError(OWN_SOUND_UNKNOWN % (args["sound"], ", ".join('"%s"' % n for n in sounds))
                                          if sounds else OWN_SOUND_NONE % args["sound"], ln)
                    ext_args = [("num", float(known.index(str(args["sound"]).lower())))]
                if args["id"] == "path_move":
                    path_lines.append(ln)
                if args["id"] == "form":
                    form_lines.append(ln)
                if args["id"] in ("hitbox", "hitbox_frame"):
                    hitbox_lines.append(ln)
                expr(("ext", args["id"], ext_args), ln); u8(OP["POP"])
        else:
            raise ScriptError("unknown statement", ln)

    starts = {}
    for name, body, ln in states:
        starts[name] = len(code)
        stmts(body)
        u8(OP["END"])
    for at, name, ln in fixups:
        struct.pack_into(">H", code, at, names.index(name))
    if len(code) > MAX_CODE:
        raise ScriptError("the script is too long for the AI area (%d bytes, at most %d)" % (len(code), MAX_CODE))
    # header: magic, format, counts, state starts, strings, then the code
    head = bytearray(MAGIC) + struct.pack(">BBBB", FORMAT2 if fmt2[0] else FORMAT, len(states), len(variables),
                                          everys[0])
    for name, _, _ in states:
        head += struct.pack(">H", starts[name])
    head += struct.pack(">B", len(strings))
    for s in strings:
        b = s.encode("ascii", "replace")[:63]
        head += struct.pack(">B", len(b)) + b
    head += struct.pack(">H", len(code))
    if len(head) + len(code) > MAX_BLOB:
        raise ScriptError("the script is too long for the AI area (%d bytes with its texts, at most %d)"
                          % (len(head) + len(code), MAX_BLOB))
    return bytes(head + code), {"states": names, "variables": variables, "strings": strings, "code_bytes": len(code),
                                "lines": line_at,
                                "attack_own": own, "path": path_lines, "form": form_lines, "hitbox": hitbox_lines,
                                "own_state": own_state_lines, "format": FORMAT2 if fmt2[0] else FORMAT}


# ------------------------------------------------------------------------------------------------ rule list, graph
def _cond_text(c):
    """A rule/transition condition ({"what", "op", "value"}) as HoD Script."""
    what = c.get("what")
    table = {"player_distance": "distance(player)", "home_distance": "distance(home)", "player_dx": "dx(player)",
             "player_dy": "dy(player)", "hp_percent": "hp_percent", "time_in_state": "time_in_state",
             "on_ground": "on_ground", "wall_ahead": "wall_ahead", "ledge_ahead": "ledge_ahead",
             "anim_done": "anim_done", "facing_player": "facing_player", "players": "players"}
    if what == "always":
        return "1"
    if what not in table:
        raise ScriptError("unknown condition %r" % what)
    op = c.get("op", "<")
    if op not in ("<", "<=", ">", ">=", "==", "!="):
        raise ScriptError("unknown comparison %r" % op)
    return "%s %s %s" % (table[what], op, _num(c.get("value", 0)))


def _num(v):
    try:
        v = float(v)
    except OverflowError:
        raise ScriptError("a number is out of range")
    if v != v or abs(v) > 1e7:
        raise ScriptError("a number is out of range")
    if v == int(v):
        return "%d" % v
    return ("%.6f" % v).rstrip("0").rstrip(".") or "0"   # (never an exponent: the lexer reads plain decimals)


def _chance(v):
    """A rule's chance in percent: missing or blank means 100; 0 stays 0 (the rule never fires)."""
    if v is None or v == "":
        return 100.0
    try:
        v = float(v)
    except OverflowError:
        raise ScriptError("a chance is out of range")
    if not math.isfinite(v):
        raise ScriptError("a chance is out of range")
    return v


SPAWN_REFUSED = ("enemies can't call other enemies in the game: for minions, shoot a projectile such as \"fly swarm\" "
                 "(Beelzebub's flies) or \"legion body\" (Legion's bodies); the players need that DLC installed")


SPAWN_LINE_RE = re.compile(r"^([ \t]*)spawn\b[^\n#]*", re.M)


def strip_spawn(ai):
    """An AI from before `spawn` was refused (made with a pre-release editor) -> (a copy without its spawn actions,
    how many were dropped). In a script each spawn line becomes `say "spawn removed"` (a log line: its block stays
    whole); in rule lists and state machines the actions go. Anything else is left as it is."""
    import copy
    if not isinstance(ai, dict):
        return ai, 0
    out, n = copy.deepcopy(ai), 0

    def acts(lst):
        nonlocal n
        if not isinstance(lst, list):
            return lst
        keep = [a for a in lst if not (isinstance(a, dict) and a.get("do") == "spawn")]
        n += len(lst) - len(keep)
        return keep
    r = out.get("rules")
    if isinstance(r, dict):
        if "setup" in r:
            r["setup"] = acts(r["setup"])
        for rule in r["rules"] if isinstance(r.get("rules"), list) else []:
            if isinstance(rule, dict) and "do" in rule:
                rule["do"] = acts(rule["do"])
    g = out.get("graph")
    if isinstance(g, dict) and isinstance(g.get("states"), list):
        for s in g["states"]:
            if not isinstance(s, dict):
                continue
            for k in ("enter", "do"):
                if k in s:
                    s[k] = acts(s[k])
            for ev in s["every"] if isinstance(s.get("every"), list) else []:
                if isinstance(ev, dict) and "do" in ev:
                    ev["do"] = acts(ev["do"])
    if isinstance(out.get("script"), str):
        out["script"], k = SPAWN_LINE_RE.subn(lambda m: m.group(1) + 'say "spawn removed"', out["script"])
        n += k
    return out, n


SPAWN_NOTE = ("its AI called other enemies (spawn), which the game can't do: those actions were left out (for minions, "
              "shoot a projectile such as \"fly swarm\" instead)")


def _q(s):
    s = str(s)
    if not s:
        raise ScriptError("pick what to shoot (a name is empty)")
    if not re.fullmatch(r"[A-Za-z0-9_ .\-]{1,40}", s):
        raise ScriptError("bad name %r" % s[:40])
    return '"%s"' % s


def action_text(a):
    """A rule-list / state-machine action ({"do": ..., ...}) as one line of HoD Script."""
    d = a.get("do")
    if d == "move":
        m = a.get("mode", "stop")
        if m == "stop":
            return "move stop"
        if m == "path":   # (its patrol path; no speed or 0: the path's own)
            sp = a.get("speed", 0)
            return "move path" + (" %s" % _num(sp) if sp else "")
        prefix = {"toward": "toward player", "away": "away player", "fly": "fly toward player"}.get(m, m)
        if m not in MOVES:
            raise ScriptError("unknown move %r" % m)
        return "move %s %s" % (prefix, _num(a.get("speed", 1)))
    if d in ("gravity", "walls"):
        return "%s %s" % (d, "on" if a.get("on", True) else "off")
    if d == "face":
        if a.get("to") not in FACES:
            raise ScriptError("unknown facing %r" % a.get("to"))
        return "face " + a["to"]
    if d == "turn":
        return "turn"
    if d in ("leash", "jump", "anim", "attack", "wait"):
        return "%s %s" % (d, _num(a.get("value", 0)))
    if d == "attack_own":   # (the base-game enemy's own attack N: "attack own N")
        n = a.get("n", 1)
        try:
            n = float(n)
        except (TypeError, ValueError, OverflowError):
            raise ScriptError("its own attack's number is not a number")
        if n != n or n != int(n) or not 1 <= n <= MAX_OWN_ATTACKS:
            raise ScriptError("its own attack's number must be 1 to %d" % MAX_OWN_ATTACKS)
        return "attack own %d" % n
    if d == "shoot":
        return "shoot %s speed %s angle %s" % (_q(a.get("name", "")), _num(a.get("speed", 0)), _num(a.get("angle", 0)))
    if d == "spawn":   # (an AI from before: said why, whatever its fields hold)
        raise ScriptError(SPAWN_REFUSED)
    if d == "goto":
        return "goto %s" % _ident(a.get("state"))
    raise ScriptError("unknown action %r" % d)


def _ident(n):
    n = str(n or "")
    if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]{0,30}", n) or n in ACTIONS or n in SENSORS:
        raise ScriptError("bad state name %r" % n[:30])
    return n


def rules_to_script(rules):
    """A rule list -> HoD Script. rules: {"setup": [action], "rules": [{"when": cond, "do": [action],
    "every": seconds or 0, "chance": percent or 100}]}. Rules are checked top to bottom every frame; each rule's
    actions run when its condition holds (at most once per "every" seconds, with "chance" % odds)."""
    out = ["state main:"]
    setup = rules.get("setup") or []
    for a in list(setup) + [a for r in rules.get("rules") or [] for a in (r.get("do") or [])]:
        if isinstance(a, dict) and a.get("do") == "goto":
            raise ScriptError("'go to state' works in a state machine only, not in a rule list")
    if setup:
        out = ["state start:"] + ["    " + action_text(a) for a in setup] + ["    goto main", "", "state main:"]
    body = []
    for r in rules.get("rules") or []:
        cond = _cond_text(r.get("when") or {"what": "always"})
        acts = ["        " + action_text(a) for a in r.get("do") or []]
        if not acts:
            continue
        chance = _chance(r.get("chance"))
        every = r.get("every", 0) or 0
        try:
            every = float(every)
        except (TypeError, ValueError, OverflowError):
            raise ScriptError("a rule's 'every' is not a number")
        if not math.isfinite(every):
            raise ScriptError("a rule's 'every' is out of range")
        inner = acts if chance >= 100 else ["        if chance(%s):" % _num(chance)] + ["    " + x for x in acts]
        if every > 0:
            body.append("    if %s:" % cond)
            body.append("        every %s:" % _num(every))
            body += ["    " + x for x in inner]
        else:
            body.append("    if %s:" % cond)
            body += inner
    out += body or ["    stop"]
    return "\n".join(out) + "\n"


def graph_to_script(graph):
    """A state machine -> HoD Script. graph: {"states": [{"name", "enter": [action], "do": [action],
    "every": [{"seconds", "chance", "do": [action]}], "to": [{"when": cond, "state": name}]}]}; the first state is the
    start. "enter" runs once when the state is entered, then "do" / "every" / transitions are checked each frame."""
    out = []
    names = [_ident(s.get("name")) for s in graph.get("states") or []]
    if not names:
        raise ScriptError("the state machine has no state")
    for s in graph["states"]:
        n = _ident(s["name"])
        enter = s.get("enter") or []
        if enter:   # (a state's entry actions run once: an extra state holds them, then the loop)
            out.append("state %s:" % n)
            out += ["    " + action_text(a) for a in enter]
            out.append("    goto %s__loop" % n)
            out.append("")
            out.append("state %s__loop:" % n)
        else:
            out.append("state %s:" % n)
        lines = ["    " + action_text(a) for a in s.get("do") or []]
        for ev in s.get("every") or []:
            acts = ["        " + action_text(a) for a in ev.get("do") or []]
            if not acts:   # (timed actions with nothing in them yet: nothing to do)
                continue
            chance = _chance(ev.get("chance"))
            lines.append("    every %s:" % _num(ev.get("seconds", 1)))
            lines += acts if chance >= 100 else ["        if chance(%s):" % _num(chance)] + ["    " + x for x in acts]
        for t in s.get("to") or []:
            if _ident(t.get("state")) not in names:
                raise ScriptError("state %s goes to %r, which does not exist" % (n, t.get("state")))
            lines.append("    if %s:" % _cond_text(t.get("when") or {"what": "always"}))
            lines.append("        goto %s" % t["state"])
        out += lines or ["    stop"]
        out.append("")
    return "\n".join(out)


def to_script(ai):
    """The HoD Script of an enemy's AI description ({"level": "rules"|"graph"|"script", ...})."""
    level = ai.get("level")
    if level == "timeline":   # (the Timeline tab: hodlib/enemytimeline.py, docs/research/EM_TIMELINE_EDITOR_PLAN.md)
        from .enemytimeline import timeline_to_script
        return timeline_to_script(ai.get("timeline") or {})
    if level == "rules":
        return rules_to_script(ai.get("rules") or {})
    if level == "graph":
        return graph_to_script(ai.get("graph") or {})
    if level == "script":
        return str(ai.get("script") or "")
    if level == "lua":
        return from_lua(ai)[0]
    raise ScriptError("unknown AI kind %r" % level)


_from_lua = {}


def from_lua(ai, base=None, sounds=None):
    """An AI in Lua (hodlib/enemyback.py) -> (HoD Script, its lines' Lua lines), as long as the game runs an enemy the old
    way. ScriptError, with the Lua line, for what that way can't do."""
    from . import enemyback, enemylua, luaast
    anims = ai.get("anims") if isinstance(ai.get("anims"), list) else enemylua.base_anims(base)
    lua = str(ai.get("lua") or "")
    key = repr((lua, anims, sounds, base))
    got = _from_lua.pop(key, None)   # (kept: the library asks for each of its enemies whenever it is read)
    if got is None:
        try:
            old = enemyback.to_old(lua, anims, sounds, base)
            got = old.script, old.lines
        except enemyback.NotYet as e:
            line, text = e.problems[0]
            more = len(e.problems) - 1
            got = None, (text if text == luaast.TOO_MUCH else "the game can't run this line yet: %s%s" % (text, " (and %d more)" % more if more else ""), line)
    _from_lua[key] = got
    while len(_from_lua) > 200:
        _from_lua.pop(next(iter(_from_lua)), None)
    if got[0] is None:
        raise ScriptError(*got[1])
    return got[0], list(got[1])


# ------------------------------------------------------------------------------------------------ an enemy's AI
MODES = ("original", "extend", "replace")   # its base's own AI / the base's AI plus this one / only this one
LEVELS = ("rules", "graph", "script", "timeline", "lua")   # (lua: the Script tab; "script": an AI from before, in this language)
MAX_SCRIPT = 20000
MAX_LUA = 200000

# Shoots the engine's caps would cut (SHOTS_PER_FRAME / SHOTS_PER_SECOND): warnings, not refusals. The Enemy Maker's
# page shows the same ones (enemies_ai.js shotWarnings: the same scan of the script, keep both the same).
SHOT_LOOP_WARNING = ("line %d: shoot inside a 'while' loop with no wait: the game fires at most %d shots a frame and %d "
                     "a second for an enemy and drops the rest; put a wait in the loop")   # (line, per frame, per second)
SHOT_FRAME_WARNING = ("line %d: shoot each frame (a rule or timed actions with every 0, or each-frame actions): the game "
                      "fires at most %d shots a second for an enemy and drops the rest; give it an every of 1 s or more")
_EVERY_NUM = re.compile(r"every\s*(-?)\s*(\d+\.\d*|\.\d+|\d+)\s*:")


def shot_warnings(script):
    """A compiled HoD Script -> warnings ("line N: ...", by line) about shoots the engine's caps would cut: a shoot inside
    a while whose body has no wait (a tight loop), and a shoot that runs each frame: not inside an every with a time
    above 0, with no wait in its own block or a block around it, and no goto at the state's top level (a rule with
    every 0, an "every 0" block, the state machine's each-frame actions; a wait in another branch does not count).
    A light scan of the text: it may miss some, it never refuses."""
    out = {}
    lines = []
    for i, raw in enumerate(str(script).replace("\t", "    ").split("\n"), 1):
        body = raw.split("#", 1)[0].rstrip()
        if body.strip():
            lines.append((i, len(body) - len(body.lstrip(" ")), body.strip()))
    st, stack = None, []

    def close(b):
        if b["kind"] == "while" and b["shoots"] and not b["wait"]:
            out.setdefault(b["shoots"][0], SHOT_LOOP_WARNING % (b["shoots"][0], SHOTS_PER_FRAME, SHOTS_PER_SECOND))

    def end_state():
        while stack:
            close(stack.pop())
        if st and not st["wait"] and not st["goto"]:
            for ln, chain in st["frame"]:
                if not any(b["direct"] for b in chain):   # (a wait in its own block or one around it)
                    out.setdefault(ln, SHOT_FRAME_WARNING % (ln, SHOTS_PER_SECOND))

    for ln, ind, text in lines:
        m = re.match(r"[A-Za-z_]\w*", text)
        word = m.group(0) if m else ""
        if ind == 0 and word == "state":
            end_state()
            st = {"wait": False, "goto": False, "frame": []}
            continue
        if st is None:
            continue
        while stack and stack[-1]["indent"] >= ind:
            close(stack.pop())
        if text.endswith(":") and word in ("if", "elif", "else", "while", "every"):
            n = _EVERY_NUM.fullmatch(text) if word == "every" else None
            zero = bool(n) and (n.group(1) == "-" or float(n.group(2)) == 0)
            stack.append({"indent": ind, "kind": word, "zero": zero, "wait": False, "direct": False, "shoots": []})
        elif word == "wait":
            if stack:
                stack[-1]["direct"] = True   # (waits on this path only)
            else:
                st["wait"] = True            # (the state's top level: every path waits)
            for b in stack:
                b["wait"] = True
        elif word == "goto" and not stack:
            st["goto"] = True
        elif word == "shoot":
            whiles = [b for b in stack if b["kind"] == "while"]
            for b in whiles:
                b["shoots"].append(ln)
            if not whiles and not any(b["kind"] == "every" and not b["zero"] for b in stack):
                st["frame"].append((ln, list(stack)))
    end_state()
    return [out[k] for k in sorted(out)]


# What the HoD proxy's engine for base-game enemies (tools/enemyai/hodai_exe.h) does differently: said in the Enemy
# Maker for an enemy made from a base-game class (warnings, not refusals: the rest of the AI runs). Since engine 2 it
# shoots (the same projectiles as cloned enemies, SHOTS: none is refused), reads wall_ahead / ledge_ahead and turns on
# patrol. What is left: "walls", "gravity" and "jump" act only on classes with collision of their own
# (customenemies.BASE_GAME_NO_COLLISION: the engine gives no box of its own on exe objects).
BASEGAME_NO_COLLISION_WARNING = ("%s has no collision of its own: walls, gravity and jump do nothing on it (it flies "
                                 "through walls as its own code moves it)")
_BASEGAME_COLLISION_RE = re.compile(r"^\s*(walls|gravity|jump)\b", re.M)
# Beside the class's own AI ("plus mine"), facing the player and the moves that head for a point (toward, away, home,
# fly toward) never turn it back toward a wall or ledge its own code has just turned away from (hodai_exe.h
# ExeHost::own_block): so it does not follow a player down off a ledge its own code turned at. A choice, said in the
# Enemy Maker (ENEMY_AI.md "Mode 1"); only for the classes the engine watches for that: those whose own wall / ledge turns
# write a side field, with collision of their own (BASE_GAME_OWN_TURN: the proxy's kOwnTurn, which a test keeps the
# same, hodproxy.cpp; the others' turns are not seen, so nothing waits there)
BASE_GAME_OWN_TURN = ("fm68", "axe_am", "evil", "buer")
BASEGAME_OWN_TURN_WARNING = ("%s's own AI turns it at walls and ledges, and yours does not turn it back there: face "
                             "player and move toward / away / home / fly toward wait until the player is no longer past "
                             "that point or your AI changes state, so it does not follow a player down off a ledge it "
                             "turned at")
# Malachi's own check finds walls only (its sub_822DEA40 asks the wall queries at its hitbox's edge, no ledge probe: the
# proxy's kOwnWallOnly), so its note speaks of walls alone
BASE_GAME_OWN_TURN_WALLS = ("evil",)
BASEGAME_OWN_TURN_WALL_WARNING = ("%s's own AI turns it at walls, and yours does not turn it back there: face player and "
                                  "move toward / away / home / fly toward wait until the player is no longer past that "
                                  "point or your AI changes state")
_BASEGAME_TARGET_RE = re.compile(r"^\s*(face\s+(player|away)|move\s+(fly\s+)?(toward|away|home))\b", re.M)
# The base-game classes with feet points and no wall points (their activations register feet points only: Malachi,
# Lerajie, Disc Armor, Skeleton Gunman), so the game's collision never stops them at a wall sideways. The HoD proxy
# stops the AI's moves at a wall it sees ahead (hodai_exe.h ExeHost::feet_only / wall_ahead): for Malachi and (while it
# stands) Disc Armor with their own wall checks (the proxy's kOwnCheck), for the others (BASE_GAME_FEET_ONLY_PROBE)
# with a probe 10 px ahead, not their own check, and their own AI's walk or a jump's drift can still take them into
# one: said in the Enemy Maker when the AI moves or jumps. Lerajie's own wall turn (its sub_822E4F48: a wall at its own
# position, 24 px apart, then its turn) needs it at the wall, which the probe stops 10 px short of: its own turn there
# is lost (BASEGAME_FEET_ONLY_LOST)
BASE_GAME_FEET_ONLY = ("evil", "snip0", "disk00", "fu_sg")
BASE_GAME_FEET_ONLY_PROBE = ("snip0", "fu_sg")
BASEGAME_FEET_ONLY_WARNING = ("%s has no wall points of its own (feet only), so the game never stops it at a wall: the "
                              "HoD proxy stops your moves where a probe 10 px ahead finds a wall (not its own wall "
                              "check), and its own AI's walk or a jump can still carry it into a wall")
BASEGAME_FEET_ONLY_LOST = {"snip0": "; your moves stop it 10 px short of a wall, so its own turn at the wall (it turns "
                                    "only once it touches one) never comes: turn it yourself (if wall_ahead: turn)"}
_BASEGAME_MOVE_RE = re.compile(r"^\s*(move\s+(?!stop\b|hover\b)\w|jump\b)", re.M)
# The base-game classes whose own think adds a gravity of its own while the game's sub_82240348 answers "airborne"
# (the proxy's kAirG, which a test keeps the same). With collision off that query asks the floor 1 px over (the Axe
# Knight, the Mimic) or under (the Minotaur, Yorick: class succ) the position, inside or above the body, so on solid ground
# it answers "airborne": beside its own AI (mode "extend") `walls off` makes its own think pull it down every frame,
# whatever the AI's gravity, and it sinks through the floor (the Axe Knight also stops walking: its own airborne code
# zeroes vx; game test, round 53: it fell through the floor and its attack own was refused). With only the AI (mode
# "replace") its think does not run, so walls off holds it where the AI's gravity says. Round 55 (review round 52):
# the Dead Warrior (halfh) adds 5.0 px/s to vy on every airborne frame (its think end, 0x823244A4..0x82324550) and its
# feet are 36 px under its position, so it sinks too; the Moldy Corpse (matan0) adds the same, but its position is at
# its feet (the floor 1 px under it is solid ground): it stands, so it is in BASE_GAME_OWN_AIR_ADD (all of kAirG,
# kept the same by a test) but not in the warning. With gravity off, a move that sets vy every frame (move stop,
# hover, home, fly toward: the engine zeroes vy or steers it) holds it against that pull while it lasts
BASE_GAME_OWN_AIR_GRAVITY = ("axe_am", "minoHD", "succ", "mimi00", "halfh")
BASE_GAME_OWN_AIR_ADD = ("axe_am", "minoHD", "succ", "mimi00", "halfh", "matan0")
BASEGAME_OWN_AIR_GRAVITY_WARNING = ("%s's own AI pulls it down with a gravity of its own whenever it finds no floor, "
                                    "and with walls off it never finds one: beside its own AI, walls off makes it "
                                    "sink through the floor (gravity off alone does not stop that: only while a "
                                    "`move stop`, `move hover`, `move home` or `move fly toward player` holds it, which "
                                    "with gravity "
                                    "off set its vertical speed every frame; and `jump`%s is refused while it sinks): "
                                    "keep walls on")
BASEGAME_OWN_AIR_GRAVITY_REPLACE = " beside its own AI, or use walls off with \"only my AI\", where its own AI does not run"
_BASEGAME_WALLS_OFF_RE = re.compile(r"^\s*walls\s+off\b", re.M)
# A script beside its own AI that plays animations (`anim`, `attack N`) on a class whose own AI moves on only at its
# animation's cycle ends in some states (OWN_WAITS "cycle"): the engine ignores them there (hodai_exe.h own_anim_busy;
# before round 55 the game's Axe Knight with `every 0.5: anim 0` never attacked, game item 150). `anim` asks
# SetAnimation with force 0 in both modes, so `anim` of the animation it is playing does not restart it (a finished
# one-shot plays again); what would keep it in such a state for good is switching between different animations, or
# `attack N` said again and again (still forced: it restarts the animation). The hint to pick "only my AI" only for
# the classes that have that mode (customenemies.BASE_GAME_REPLACE), as the sinking warning's
_BASEGAME_ANIM_RE = re.compile(r"^\s*(?:anim\s|attack\s+(?!own\b))", re.M)
BASEGAME_OWN_CYCLE_WARNING = ("%s's own AI moves on only at the end of one of its animations %s: beside its own AI "
                              "your `anim` and `attack N` are ignored there (switching it to another animation there, "
                              "or `attack N` said again and again, which starts its animation over each time, would "
                              "keep it in that state for good)")
BASEGAME_OWN_CYCLE_REPLACE = "; to play your own animations there, pick \"only my AI\", where its own AI does not run"
# Walls off beside its own AI on a class whose own think checks "airborne" (the game's sub_82240348, which with its
# collision off asks the floor 1 px under its POSITION) and changes state on the answer, where that point is inside its
# body (its position above its feet), so it reads "airborne" on solid ground (review round 53, scan of every class's
# think, r56 in ENEMY_AI.md "Walls off beside its own AI"):
#  - BASE_GAME_OWN_AIR_STUCK: its think puts it in a fall state whenever it reads airborne, from (almost) any state: on
#    solid ground it stays there at once. The Skeleton (ya_skl): its think's start (0x8236D2E0..0x8236D3A4, every
#    state but 5 and 6) sets state 4 (+0xF3A4), hides its main sprite and shows its falling pose; state 4 goes back to
#    walking only when it reads standing. Its position is 19 px above its feet (feet points at +19 from its hitbox 0),
#    so with walls off it never does: no walk or throw of its own (state 4 keeps the speed its walk set, so it glides
#    in its falling pose unless the AI moves it), `attack own` refused (its throw starts only from its walk), and
#    `anim` plays on the hidden main sprite
#  - BASE_GAME_OWN_AIR_LANDING: a state of its own moves on only once it reads standing (a landing after a jump, hop
#    or fall of its own, or the Merman's walk) and never does with walls off: once its own AI goes there it stays.
#    Glasya Labolas (grasha: its states 4 and 5, sub-state +0xF3D0 1 reads airborne and goes to sub-state 2,
#    0x82321830; sub-state 2 lands only on standing, 0x823217A4; feet about 5 px under its position), the Fleaman
#    (nirus: 0x8233E910 / 0x8233ECE0 / 0x8233F230 wait for standing before its state 4; feet about 10 px under), the
#    Cave Troll (cyupa: 0x822FE5FC in its state 2, 0x822FEDA0 in its state 5; feet about 16 px under), Malachi (evil:
#    its state 1 sub-state 3, 0x822DD854: standing goes on to its landing; feet about 39 px under), the Merman (fm68:
#    only its state 1 needs standing: its walk, 0x822E0078, counts its timers on to state 1 only while standing, so
#    it walks for good; its state 6 comes from a water check, so it is stuck only on land; feet about 26 px under). Read in the code, not seen in
#    the game. (The state numbers were corrected in review round 54: the round 53 scan, r56\sw.py, multiplied
#    byte-offset jump tables by 4.)
#  Not listed: the classes whose position is at their feet (matan0, snip0, pros: the floor 1 px under it is solid
#  ground, so they read standing), those already in the sinking warning (BASE_GAME_OWN_AIR_GRAVITY), and those
#  without collision of their own (walls do nothing on them)
BASE_GAME_OWN_AIR_STUCK = {
    "ya_skl": ("%s's own AI puts it in its fall state whenever it finds no floor under it, and with walls off it never "
               "finds one (its position is 19 px above its feet): beside its own AI, walls off keeps it in that state "
               "on solid ground, its main sprite hidden and its falling pose shown: its own walk and throw stop (it "
               "keeps the speed its walk had and glides in its falling pose unless your AI moves it), `attack own` "
               "is refused and your `anim` plays on the hidden sprite: keep walls on"),
}
BASE_GAME_OWN_AIR_LANDING = ("grasha", "nirus", "cyupa", "evil", "fm68")
BASEGAME_OWN_AIR_LANDING_WARNING = ("%s's own AI waits until it finds a floor under it again in some of its states (a "
                                    "landing after a jump, hop or fall of its own, or a walk that moves on only while "
                                    "it stands), and with walls off it never finds one (its "
                                    "position is above its feet): beside its own AI, walls off keeps it in such a "
                                    "state for good once its own AI goes there: keep walls on")


def basegame_warnings(script, base=None, mode=None, uses=None, own=None):
    """Warnings about what a compiled HoD Script uses that the engine on base-game enemy `base` does not do (see
    above), and, beside its own AI (mode "extend"), how target-relative facing meets its own wall / ledge turns; on a
    feet-only class without an own wall check (BASE_GAME_FEET_ONLY_PROBE), that walls stop its moves by a probe only;
    beside its own AI on a class with its own airborne gravity (BASE_GAME_OWN_AIR_GRAVITY), that `walls off` sinks it,
    and on the classes whose own think reads "airborne" on solid ground with walls off and stays in a state for it
    (BASE_GAME_OWN_AIR_STUCK, BASE_GAME_OWN_AIR_LANDING), that it gets stuck there. Without a base, none.
    uses, own: what a script in Lua does (hodlib/enemychecks.py), in place of a look at an old script's text: the words
    "collision" (walls, gravity, jump), "target" (goes for or faces the player or home), "move", "anim", "walls_off",
    and its own attacks [(N, line)]: one set of rules for both languages."""
    from .customenemies import BASE_GAME_NO_COLLISION, BASE_GAME_TITLES
    text = str(script)
    if uses is None:
        uses = {k for k, r in (("collision", _BASEGAME_COLLISION_RE), ("target", _BASEGAME_TARGET_RE), ("move", _BASEGAME_MOVE_RE),
                               ("anim", _BASEGAME_ANIM_RE), ("walls_off", _BASEGAME_WALLS_OFF_RE)) if r.search(text)}
    out = []
    title = BASE_GAME_TITLES.get(base, base)   # (the name the Enemy Maker shows, not the class's code name)
    if base in BASE_GAME_NO_COLLISION and "collision" in uses:
        out.append(BASEGAME_NO_COLLISION_WARNING % title)
    if mode == "extend" and base in BASE_GAME_OWN_TURN and base not in BASE_GAME_NO_COLLISION and \
            "target" in uses:
        out.append((BASEGAME_OWN_TURN_WALL_WARNING if base in BASE_GAME_OWN_TURN_WALLS else BASEGAME_OWN_TURN_WARNING)
                   % title)
    if base in BASE_GAME_FEET_ONLY_PROBE and mode in ("extend", "replace") and "move" in uses:
        out.append(BASEGAME_FEET_ONLY_WARNING % title + BASEGAME_FEET_ONLY_LOST.get(base, ""))
    from .customenemies import BASE_GAME_REPLACE
    if mode == "extend" and (OWN_WAITS.get(base) or {}).get("cycle") and "anim" in uses:
        out.append(BASEGAME_OWN_CYCLE_WARNING % (title, OWN_WAITS[base]["cycle_where"])
                   + (BASEGAME_OWN_CYCLE_REPLACE if base in BASE_GAME_REPLACE else ""))
    walls_off = mode == "extend" and base not in BASE_GAME_NO_COLLISION and "walls_off" in uses
    if walls_off and base in BASE_GAME_OWN_AIR_GRAVITY:
        out.append(BASEGAME_OWN_AIR_GRAVITY_WARNING % (title, " (and `attack own`)" if base in ATTACK_OWN else "")
                   + (BASEGAME_OWN_AIR_GRAVITY_REPLACE if base in BASE_GAME_REPLACE else ""))
    if walls_off and base in BASE_GAME_OWN_AIR_STUCK:
        out.append(BASE_GAME_OWN_AIR_STUCK[base] % title
                   + (BASEGAME_OWN_AIR_GRAVITY_REPLACE if base in BASE_GAME_REPLACE else ""))
    if walls_off and base in BASE_GAME_OWN_AIR_LANDING:
        out.append(BASEGAME_OWN_AIR_LANDING_WARNING % title
                   + (BASEGAME_OWN_AIR_GRAVITY_REPLACE if base in BASE_GAME_REPLACE else ""))
    return out + attack_warnings(text, base, mode, own)


# `attack own [N]`: a base-game enemy's OWN attack N, its real projectile (hodai_exe.h ExeHost::attack_own, the HoD
# proxy's kAttack: ENEMY_AI.md "attack own"). The class's projectile is made by its own per-frame code (its vt+108),
# which runs for a copy in both modes, behind a gate its think opens: the engine opens the same gate (a request byte,
# its state with its once-flag, or its own "next state" field) and, where its code plays one, plays the attack's
# animation through the class's own SetAnimation; the game's own code makes the projectile, with its own timing and
# placement. Per class (keep the same as the proxy's kAttack: a test compares them):
#   what     what it does (said in the Enemy Maker); modes: the AI modes it works in ("extend": beside its own AI,
#            "replace": instead of it); anim / loop: the animation the attack plays (None: the class's own think plays
#            whatever it plays, or none); release: frames after the start when its own code makes the projectile (None:
#            at the animation's end, or at once without one: for the preview's marker only); start: in mode 1, the
#            states of its own it starts from (what its think does when it attacks), said in the Enemy Maker
# Refused by the AI check (check(ai, base)) on every other base: those have no attack of their own the engine can start
# (the touch-only ones in OWN_TOUCH; the rest's projectiles hang on models, linked objects or pools: later)
MAX_OWN_ATTACKS = 4
OWN_BOTH, OWN_BESIDE = ("extend", "replace"), ("extend",)
# More per attack: ground: refused while it is airborne or jumped this frame or the last (the engine's air_refuse;
#            never on a class without collision of its own); still: beside its own AI it stands while its attack runs
#            (the engine holds vx 0); stands: its own attack stands it (zeroes its velocity: fm68, matan0, imp), for the
#            preview only; stands_from: from that frame on only (the imp keeps moving until its shot, which zeroes its
#            velocity at 0x8232D1AC); back_off: (from frame, frames, px/s, slowing per s) it backs off then instead of
#            standing (fm68's state 3: 100 px/s away from where it faces, 0x822DFBCC, slowed by vx * -1.2 * dt each frame,
#            0x822E124C, for 0.8 s; its state 4 stands again); face: beside its own AI it turns to the player first, as
#            its own entry does (the engine's turn; the preview turns it too); lasts: frames its own attack runs beside
#            its own AI (for the preview's hold: the engine holds the AI's moves until its own code is done, at most
#            ATTACK_OWN_LET_GO frames); waits: some state of this attack waits on its own animation (for the preview
#            and the Enemy Maker's wording; the engine's rule is per class, OWN_WAITS / the proxy's kOwnWait: the AI's
#            `anim` / `attack N` are ignored in those states beside its own AI); wait_frames: for the
#            preview, the frames of an attack own beside its own AI in which those states run ((from, to), to not
#            included; without it the preview ignores them through the whole attack): fm68's wind-up (state 2) and
#            recovery (state 4), not its back-off (state 3); freezes: one of those states waits on a key or frame of its
#            own animation (fm68's state 2 on key 12, matan0's sub-state 1 on frame 10), so another animation would
#            freeze it there, where in the others it would cut the attack short
ATTACK_OWN_LET_GO = 300   # (hodai_exe.h kAtkMaxFrames: an attack own still under way after 5 s is let go)
# (the Axe Knight's three throws, as its own sub-state 0 picks them: attack own 1 / 2 / 3)
_AXE_START = ("only while it patrols or approaches (not while it attacks, is hurt or in the air); it turns to the "
              "player first and stands while it throws, then goes back to approaching, as after its own throw")
_CYUPA_START = ("only while it stands deciding, after a landing or an attack (not while it hops, turns, attacks or "
                "dies); it turns to the player itself")
_MINO_START = ("only while it walks (not while it waits for a player, attacks, is hurt or dies); it turns to the player "
               "first, as its own walk does")
ATTACK_OWN = {
    "ya_skl": ({"what": "throws its own bone: the game's bone, made by the Skeleton's own code at frame 31 of its throw "
                        "(animation 1)", "modes": OWN_BOTH, "anim": 1, "loop": 1, "release": 31, "projectile": "bone",
                "ground": True, "still": True, "face": True, "lasts": 79, "waits": True,
                "start": "only while it walks (not while it rises, throws, is hurt or in the air); it turns to the "
                         "player first and stands while it throws (the engine stands it at once; its own throw stops "
                         "it at frame 19)"},),
    "axe_am": ({"what": "throws its own axe, its first throw: animation 1 (once) and the axe made by the Axe Knight's own "
                        "code at frame 43, flying straight ahead at 150 px/s from lower down than its second throw's",
                "modes": OWN_BOTH, "anim": 1, "loop": 0, "release": 43, "projectile": "axe",
                "ground": True, "still": True, "face": True, "lasts": 75, "waits": True, "start": _AXE_START},
               {"what": "throws its own axe straight, its second throw: animation 2 (once) and the axe made by the Axe "
                        "Knight's own code at frame 20, flying straight ahead at 150 px/s", "modes": OWN_BOTH, "anim": 2,
                "loop": 0, "release": 20, "projectile": "axe", "ground": True, "still": True, "face": True, "lasts": 57,
                "waits": True, "start": _AXE_START},
               {"what": "lobs its own axe, its third throw: animation 2 (once) and the axe made by the Axe Knight's own "
                        "code at frame 20, thrown up in an arc (70 px/s ahead, 200 px/s up)", "modes": OWN_BOTH,
                "anim": 2, "loop": 0, "release": 20, "projectile": "axe", "ground": True, "still": True, "face": True,
                "lasts": 57, "waits": True, "start": _AXE_START}),
    "fu_sg": ({"what": "fires its own bullet at once (its animation stays the one its own AI plays)", "modes": OWN_BESIDE,
               "anim": None, "loop": 0, "release": 0, "projectile": "bullet", "start": None, "lasts": 0},),
    "fm68": ({"what": "starts its own spit: it stops for its own wind-up (animation 1, about 1.85 s), spits at its end and "
                      "backs off for 0.8 s, then recovers (animation 2)", "modes": OWN_BESIDE, "anim": 1, "loop": 0,
              "release": 111, "projectile": "spit", "stands": True, "back_off": (111, 48, 100.0, 1.2), "lasts": 195,
              "waits": True, "wait_frames": ((0, 111), (159, 195)), "freezes": True,
              "start": "only while it wanders or walks (not while it attacks; it has no hurt state)"},),
    "evil": ({"what": "starts its own spell: its own attack (state 3, its animations 2 and 3), the spell on its own timer "
                      "about 0.9 s in", "modes": OWN_BESIDE, "anim": None, "loop": 0, "release": 52,
              "projectile": "spell", "still": True, "lasts": 192, "waits": True,
              "start": "only while it waits between its hops; it stands while it casts"},),
    "YA_SK7": ({"what": "fires its own beam at once (its animation stays the one its own AI plays)", "modes": OWN_BESIDE,
                "anim": None, "loop": 0, "release": 0, "projectile": "beam", "start": None, "lasts": 0},),
    "syoku": ({"what": "spits one of its own seeds at once (its animation stays its own; the seed counts toward its own "
                       "volley of three)", "modes": OWN_BESIDE, "anim": None, "loop": 0, "release": 0,
               "projectile": "seed", "start": None, "lasts": 0},
              {"what": "makes its own second attack's object at once (its animation stays its own; it counts toward its "
                       "own volley)", "modes": OWN_BESIDE, "anim": None, "loop": 0, "release": 0,
               "projectile": "second shot", "start": None, "lasts": 0}),
    "oferia": ({"what": "starts its own ice shot: it stops (the engine stands it at once, where its own code slows it to "
                        "a stop) and fires a few frames later (no animation of its own), then rests about 5 s; your "
                        "moves come back after 5 s, the engine's limit, before its rest is quite over",
                "modes": OWN_BESIDE, "anim": None, "loop": 0, "release": 12,
                "projectile": "ice", "still": True, "lasts": 300,
                "start": "only while it floats (not while it turns or attacks; it has no hurt state)"},
               {"what": "starts its own frost breath: it slows to a stop (the engine stands it at once), plays its "
                        "animation 1, and at its frame 187 breathes (effect 70, sound 70) at the player for 2 s, then "
                        "animation 3", "modes": OWN_BESIDE, "anim": None, "loop": 0, "release": 290,
                "projectile": "frost breath", "still": True, "lasts": 450, "let_go": 540, "waits": True,
                "freezes": True, "start": "only while it floats (not while it turns or attacks; it has no hurt state)"}),
    "harpy": ({"what": "starts its own feather volley: its own approach and wind-up, then three feathers (2 to 4 s in)",
               "modes": OWN_BESIDE, "anim": None, "loop": 0, "release": 124, "projectile": "feathers", "lasts": 184,
               "start": "only while it flies about the player (not while it wanders before it has noticed one, nor "
                        "while it attacks; it has no hurt state)"},
              {"what": "starts its own throw: its own approach to 70 px of the player, a 1 s wait, its wind-up and spin, "
                       "then the load it carries thrown at 45 degrees (it carries nothing after)", "modes": OWN_BESIDE,
               "anim": None, "loop": 0, "release": 190, "projectile": "load", "lasts": 250, "let_go": 360,
               "start": "only while it carries something (carrying) and flies about the player (not while it wanders "
                        "before it has noticed one, nor while it attacks; it has no hurt state)"}),
    "amala": ({"what": "starts its own aimed shot: animation 2, the bullet at frame 53", "modes": OWN_BESIDE, "anim": 2,
               "loop": 1, "release": 53, "projectile": "bullet", "still": True, "lasts": 141, "waits": True,
               "start": "only while it stands aiming (not while it attacks or moves; it has no hurt state)"},
              {"what": "starts its own special: it tips for 5 frames, then animation 5 and 16 shots of its own all round "
                       "it that spin out and fade, then 1 s before it aims again", "modes": OWN_BESIDE, "anim": None,
               "loop": 0, "release": 6, "projectile": "bullet", "still": True, "lasts": 216, "waits": True,
               "start": "only while it stands aiming (not while it attacks or moves; it has no hurt state)"}),
    "matan0": ({"what": "starts its own gas breath: animation 7, the gas at frame 11", "modes": OWN_BESIDE, "anim": 7,
                "loop": 1, "release": 11, "projectile": "gas", "ground": True, "stands": True, "lasts": 24,
                "waits": True, "freezes": True,
                "start": "only while it walks (not while it attacks or is in the air; it has no hurt state)"},),
    # (the Imp: its three attacks as its own picker starts them, run by its own code in both modes; with "only my AI"
    # its own think runs the attack's states, so its moves, sounds, the grab's catch and its online message are its
    # own: docs/research/ai_copies/imp.md)
    "imp": ({"what": "starts its own shot: it turns, slows down while its bobbing fades for 0.5 s, stops and fires its "
                     "own projectile, waits 1.5 s, then drifts back a little", "modes": OWN_BOTH, "anim": None,
             "loop": 0, "release": 31, "projectile": "shot", "stands": True, "stands_from": 31, "lasts": 120,
             "start": "only while it flies about (not while it attacks; it has no hurt state)"},
            {"what": "starts its own swoop: it backs off from the player, slowing, for 0.75 s (a sound), then speeds at "
                     "the spot where the player stood until it passes it, and brakes for 1 s with a slight rise",
             "modes": OWN_BOTH, "anim": None, "loop": 0, "release": None, "projectile": None, "lasts": 150,
             "start": "only while it flies about (not while it attacks; it has no hurt state)"},
            {"what": "starts its own grab: it stops bobbing (a sound), wiggles for 1.2 s, pushes sideways, up and "
                     "across for 0.7 s each, then dives at the player for up to 4 s; within 10 px it catches them (a "
                     "sound) and holds on until they mash free (10 presses) or 3 s pass, or it is hit",
             "modes": OWN_BOTH, "anim": None, "loop": 0, "release": None, "projectile": None, "lasts": 690,
             "let_go": 720, "start": "only while it flies about (not while it attacks; it has no hurt state)"}),
    # (the classes whose own state is a function pointer, or that need a start-only condition: frdm, sedm, sakyu, troop
    # (AENTER, the pointer's rest function as the gate); the rest as their notes in docs/research/ai_copies)
    "frdm": ({"what": "starts its own close attack: it closes in to 30-75 px beside the player at their height, brakes "
                      "for 0.4 s, strikes with its own attack (made by its own code) for 0.5 s, is thrown back for "
                      "0.3 s and waits 1 s, then hovers again", "modes": OWN_BESIDE, "anim": None, "loop": 0,
              "release": None, "projectile": None, "lasts": 165,
              "start": "only while it hovers (not while it appears, attacks, dives or is hurt); it flies through walls"},
             {"what": "starts its own dive: half the time it first climbs above the player's far side, brakes, backs "
                      "off from the player's spot for 1 s, then dives at that spot (up to 600 px/s, sound 209) and "
                      "brakes back to hovering", "modes": OWN_BESIDE, "anim": None, "loop": 0, "release": None,
              "projectile": None, "lasts": 200,
              "start": "only while it hovers (not while it appears, attacks, dives or is hurt); it flies through walls"}),
    "sedm": ({"what": "starts its own strike: it closes in on a spot 70-115 px beside and 70-130 px above the player, "
                      "then strikes with its jointed body (its own code's, its own damage) in steps of 0.4, 0.5 and "
                      "0.3 s, then 1 s more, and hovers again", "modes": OWN_BESIDE, "anim": None, "loop": 0,
              "release": None, "projectile": None, "lasts": 165,
              "start": "only while it hovers (not while it appears, attacks, dives or is hurt); it flies through walls"},),
    "sakyu": ({"what": "starts her own leap: animation 4, a lunge of about 45 px; if her body touches the player "
                       "(standing or walking) she bites: she holds on to them for 0.9 s with her own bite (its own "
                       "damage and sound 193), springs back for 1 s and walks again; a miss walks again after 0.8 s "
                       "(her leap's sound 194 is her approach's: play it with `sound 194`)",
               "modes": OWN_BESIDE, "anim": None, "loop": 0, "release": None, "projectile": None, "ground": True,
               "face": True, "lasts": 190, "waits": True,
               "start": "only while she walks (not while disguised, attacking, hurt or in the air); she turns to the "
                        "player first"},),
    "troop": ({"what": "starts its own attack A: its model's animation 4, its blade thrown out (300 px/s) and caught "
                       "again by its own code, with its own sounds, then it rests", "modes": OWN_BESIDE, "anim": None,
               "loop": 0, "release": None, "projectile": None, "ground": True, "lasts": 120,
               "start": "only while it rests between its moves (not while it walks, lunges, attacks or is hurt)"},
              {"what": "starts its own attack B: its model's animation 5, a rush at 500 px/s that its own code stops at "
                       "walls, with its own sounds, then it rests", "modes": OWN_BESIDE, "anim": None, "loop": 0,
               "release": None, "projectile": None, "ground": True, "lasts": 120,
               "start": "only while it rests between its moves (not while it walks, lunges, attacks or is hurt)"}),
    "boosk": ({"what": "starts its own head shake: its spit made at its mouth and held there while its head swings 45 "
                       "degrees each way for 2 s", "modes": OWN_BESIDE, "anim": None, "loop": 0, "release": 0,
               "projectile": "spit", "lasts": 122,
               "start": "only with its Spit box on, while its head rests between shakes (its own shakes also come "
                        "every 7 s)"},),
    "snip0": ({"what": "starts its own shot: it turns to the player, stops and draws (animation 4 or 6), holds 2 s, "
                       "lets its own arrow go (its voice and sound), recovers, then waits until the arrow is gone",
               "modes": OWN_BESIDE, "anim": None, "loop": 0, "release": 2, "projectile": "arrow", "ground": True,
               "face": True, "stands": True, "lasts": 200, "waits": True,
               "start": "only while it rests (not while it hops, is wary, attacks, is hurt or in the air)"},
              {"what": "starts its own wary shot: it stops and draws (animation 8 or 10), holds 2 s, lets its own "
                       "arrow go, recovers, waits until the arrow is gone, then is wary again",
               "modes": OWN_BESIDE, "anim": None, "loop": 0, "release": 2, "projectile": "arrow", "ground": True,
               "stands": True, "lasts": 200, "waits": True,
               "start": "only while it is wary (after its hop hit a wall; not while it rests, hops, attacks or is "
                        "hurt); it does not turn first"}),
    "succ": ({"what": "starts its own kick: it stops, turns to the player and plays animation 1; at its 6th frame it "
                      "kicks its own skull ahead (its kick sound), then walks on when the animation ends",
              "modes": OWN_BESIDE, "anim": None, "loop": 0, "release": 7, "projectile": "skull", "ground": True,
              "stands": True, "lasts": 40, "waits": True,
              "start": "only while it walks (not while it attacks, kicks, backs off or is in the air)"},),
    "wdrag": ({"what": "starts its own breath: its head aims near the player for about 1 s, then its own breath "
                       "streams for 1.5 s", "modes": OWN_BESIDE, "anim": None, "loop": 0, "release": 61,
               "projectile": "breath", "lasts": 152,
               "start": "only while it watches (not while it attacks or once defeated)"},
              {"what": "starts its own neck swing: its head swings at the player in several quick phases",
               "modes": OWN_BESIDE, "anim": None, "loop": 0, "release": None, "projectile": None, "lasts": 180,
               "waits": True, "start": "only while it watches (not while it attacks or once defeated)"}),
    "disk00": ({"what": "starts its own disc throw: it stops, turns to the player and plays animation 2; its own disc "
                        "flies out at frame 21 and comes back, it catches it (animation 3, its catch sound), then "
                        "stands or backs away as its own roll says", "modes": OWN_BESIDE, "anim": None, "loop": 0,
                "release": 22, "projectile": "disc", "ground": True, "stands": True, "lasts": 150, "waits": True,
                "freezes": True,
                "start": "only while it stands, walks or backs away (not while it throws, is dying or in the air)"},),
    "cyupa": ({"what": "starts its own close attack: it stops and turns to the player (animation 3); 0.5 s in (0.3 s "
                       "on Hard) its own hit box appears just ahead of it for 1 s", "modes": OWN_BESIDE, "anim": None,
               "loop": 0, "release": None, "projectile": None, "ground": True, "stands": True, "lasts": 92,
               "start": _CYUPA_START},
              {"what": "starts its own leap: it winds up (animation 5), leaps straight up, stops in the air and spins "
                       "toward the player with its own hit box at its head for 0.8 s, springs back and falls, landing "
                       "with its sound", "modes": OWN_BESIDE, "anim": None, "loop": 0, "release": None,
               "projectile": None, "ground": True, "lasts": 170, "waits": True, "start": _CYUPA_START},
              {"what": "starts its own flail: it stops, turns to the player, winds up (animation 3), flails about "
                       "2 s, then 2 s more with a sound every 0.25 s and dust", "modes": OWN_BESIDE, "anim": None,
               "loop": 0, "release": None, "projectile": None, "ground": True, "stands": True, "lasts": 270,
               "waits": True, "start": _CYUPA_START}),
    "grasha": ({"what": "starts its own beam: it stops and winds up (animation 17 six times, 18, then 19), then its own "
                        "beam comes on about 0.9 s in, aimed by its own code ahead of it, and lasts 100/60 s",
                "modes": OWN_BESIDE, "anim": None, "loop": 0, "release": 53, "projectile": "beam", "ground": True,
                "stands": True, "lasts": 154, "waits": True,
                "start": "only while it stands idle (not while it turns, lunges, steps back, beams or is in the air); it "
                         "fires the way it faces"},),
    "majo": ({"what": "starts her own spell: she flies to a spot just past the player and above them (turning first when "
                      "it is behind her), stops, holds still 1.4 s, then casts (animation 1); her own spell, the game's "
                      "shot, comes at its picture 19, then she floats again",
              "modes": OWN_BESIDE, "anim": None, "loop": 0, "release": 250, "projectile": "spell", "lasts": 330,
              "let_go": 600, "waits": True,
              "start": "only while she floats (not while she flies, casts or dies; she has no hurt state)"},
             {"what": "starts her own floor spell: she looks for a floor up to 200 px under her; with one, her voice and "
                      "her own attack on that floor, then 2 s; without one she goes straight back to floating",
              "modes": OWN_BESIDE, "anim": None, "loop": 0, "release": 1, "projectile": "floor spell", "lasts": 120,
              "start": "only while she floats (not while she flies, casts or dies; she has no hurt state)"},
             {"what": "casts her own spell where she is: animation 1 and her own spell at its picture 19 (frame 37), "
                      "then she floats again (without the 1.4 s hold and the voice of her own cast)",
              "modes": OWN_BESIDE, "anim": 1, "loop": 1, "release": 37, "projectile": "spell", "stands": True,
              "lasts": 80, "waits": True, "freezes": True,
              "start": "only while she floats (not while she flies, casts or dies; she has no hurt state)"}),
    "maze": tuple({"what": "sends out its own part %d (Special %d): it settles, then its own code places, shows and sends "
                           "that part (its voice, animation 5); it no longer has that part afterwards" % (n + 1, n + 1),
                   "modes": OWN_BESIDE, "anim": None, "loop": 0, "release": None, "projectile": None, "lasts": 200,
                   "start": "only while it floats (not while it attacks or dies; it has no hurt state), and only while it "
                            "still has part %d (refused once it has sent it, or when the level turned it off)" % (n + 1)}
                  for n in range(3))
            + ({"what": "starts its own cast: it faces the player and stops, then animations 1, 2 (its own effect and "
                        "sound) and 3 on its own body, then floats again (without the short settling its own cast has "
                        "first)",
                "modes": OWN_BESIDE, "anim": None, "loop": 0, "release": 60, "projectile": "cast", "lasts": 270,
                "start": "only while it floats (not while it attacks or dies; it has no hurt state)"},),
    "minoHD": ({"what": "starts its own leap: animation 2 then 3, it jumps with its axe and lands (its own swing, jump and "
                        "landing sounds and its own landing effects)", "modes": OWN_BESIDE, "anim": None, "loop": 0,
                "release": None, "projectile": None, "face": True, "lasts": 210, "waits": True,
                "start": _MINO_START},
               {"what": "starts its own axe thrust: animation 10 (its own sound)", "modes": OWN_BESIDE, "anim": None,
                "loop": 0, "release": None, "projectile": None, "face": True, "stands": True, "lasts": 158,
                "waits": True, "start": _MINO_START},
               {"what": "starts its own roar volley: animation 8; from frame 100 its own sound and six of its own shots "
                        "(one a frame)", "modes": OWN_BESIDE, "anim": None, "loop": 0, "release": 101,
                "projectile": "debris", "ground": True, "face": True, "stands": True, "lasts": 151, "waits": True,
                "start": _MINO_START},
               {"what": "starts its own breath: animation 4; its own attack object aimed at the player and held about "
                        "2 s, then switched off", "modes": OWN_BESIDE, "anim": None, "loop": 0, "release": 2,
                "projectile": "breath", "face": True, "stands": True, "lasts": 130, "waits": True,
                "start": _MINO_START}),
}
# the base-game classes with no projectile at all (they hurt by touch or by their frames' hit boxes)
OWN_TOUCH = ("zombi", "armc02", "halfh", "nirus", "sf_bor", "sf_une", "pros", "ent", "eye", "fu_he", "buer",
             "mimi00", "spec00")
# Beside its own AI (mode "extend"): the states of each class's own AI that wait on its own animation or move on only
# at its animation's cycle ends (the proxy's kOwnWait, hodai_exe.h OwnWait / ExeHost::own_anim_busy: the AI's `anim` /
# `attack N` are ignored there, whoever began that state; a test keeps them the same). Per class, not per attack:
# state_off its state field; wait the states that wait (in every sub-state unless named in subs: {state: [sub-states]},
# the u32 at sub_off); cycle the states that move on only at a cycle's end; freezes: one wait is on a key or a frame
# of its animation, where another animation freezes it (elsewhere it cuts the attack short); where: said in the Enemy
# Maker; cycle_where: its cycle states, said in the warning for scripts that play animations beside its own AI.
# fu_sg, syoku and imp read no first run, cycle end or frame in their own code: none
OWN_WAITS = {
    "ya_skl": {"state_off": 0xF3A4, "wait": [3], "where": "its bone throw"},
    "axe_am": {"state_off": 0xF3A4, "wait": [3, 4], "cycle": [2], "sub_off": 0xF3D4,
               "subs": {3: [1, 2, 3, 5], 4: [1, 2, 3]}, "where": "its axe throws, its lunge and its charge",
               "cycle_where": "while it approaches (it counts its walk's cycles before it attacks)"},
    "fm68": {"state_off": 0xF3A4, "wait": [2, 4], "freezes": True, "where": "its spit's wind-up and recovery"},
    "evil": {"state_off": 0xF3A4, "wait": [1, 2, 3], "sub_off": 0xF3AC, "subs": {1: [3], 3: [4, 7]},
             "where": "its landing, its melee attack and its spell's two animations"},
    "YA_SK7": {"state_off": 0xF444, "wait": [4, 5, 6], "cycle": [1, 2, 3], "where": "its beam",
               "cycle_where": "in its states outside its beam, except in its 1 s rest after each beam (it decides "
                              "only at an animation's end; with the beam's own waits, your animations play on it "
                              "beside its own AI only in that rest: its start lasts a single frame)"},
    "oferia": {"state_off": 0xF3A4, "wait": [2, 4], "cycle": [1], "sub_off": 0xF568, "subs": {4: [1, 4]},
               "freezes": True, "where": "its turn and its dash",
               "cycle_where": "while it floats (it picks its attack at an animation's end)"},
    "harpy": {"state_off": 0xF3A4, "cycle": [2], "where": "",
              "cycle_where": "while it flies about the player (it picks its attack at an animation's end)"},
    "amala": {"state_off": 0xF3A4, "wait": [8, 9], "cycle": [3, 4, 5, 7], "sub_off": 0xF7E4, "subs": {8: [0], 9: [2]},
              "where": "its aimed shot and its jump",
              "cycle_where": "while it aims or moves about (it moves on only at an animation's end)"},
    "matan0": {"state_off": 0xF3A4, "wait": [2, 5, 6], "cycle": [3], "sub_off": 0xF4D8, "subs": {6: [1, 3]},
               "freezes": True, "where": "its rising, its turn and its gas breath",
               "cycle_where": "while it stands up to walk (it moves on at an animation's end)"},
    "snip0": {"state_off": 0xF3A4, "wait": [3, 5], "sub_off": 0xF3AC, "subs": {3: [2], 5: [2]},
              "where": "its two shots (after it lets the arrow go)"},
    "succ": {"state_off": 0xF3A4, "wait": [3, 4], "where": "its kick and its attack"},
    "wdrag": {"state_off": 0xF3A4, "wait": [4], "sub_off": 0xF3A8, "subs": {4: [2]}, "where": "its neck swing"},
    "disk00": {"state_off": 0xF3A4, "wait": [3], "sub_off": 0xF3AC, "subs": {3: [0, 2]}, "freezes": True,
               "where": "its disc throw and its catch"},
    "cyupa": {"state_off": 0xF3A4, "wait": [4, 5, 7], "sub_off": 0xF3C8, "subs": {5: [1], 7: [1]},
              "where": "its turn, its leap's wind-up and its flail's wind-up"},
    "grasha": {"state_off": 0xF3A4, "wait": [3, 4, 5, 6], "cycle": [1], "sub_off": 0xF3D0, "subs": {6: [1, 2]},
               "freezes": True, "where": "its turn, its lunge, its back-step and its beam's wind-up",
               "cycle_where": "while it stands idle (it decides only at an animation's end)"},
    "majo": {"state_off": 0xF3A4, "wait": [1, 3], "sub_off": 0xF3AC, "subs": {1: [2], 3: [2, 6, 7, 8]},
             "freezes": True, "where": "her turn before a flight and her spell's cast"},
    "minoHD": {"state_off": 0xF3A4, "wait": [3, 4, 5, 6, 7], "cycle": [2], "freezes": True,
               "where": "its five attacks",
               "cycle_where": "while it walks (it picks its attacks on some frames of its walk)"},
}
# The Witch's ready-made AI until 2026-12-24 ended its own flight only near its spot. Her own code may move her meanwhile
# (OWN_TRIPS): then she passed it and flew on out of the level. A copy with that text gets the line of today's
MENDS = {"majo": {
    "script": ("if sqrt(ox * ox + oy * oy) < 24:", "if sqrt(ox * ox + oy * oy) < 24 or ox * ux + oy * uy <= 0:"),
    "lua": ("if math.sqrt(ox * ox + oy * oy) < 24 then", "if math.sqrt(ox * ox + oy * oy) < 24 or ox * me.ux + oy * me.uy <= 0 then"),
}}


def mended(ai, base):
    """`ai` with the known fault of an old ready-made AI taken out of its text (MENDS); else `ai` itself."""
    for form, (old, new) in MENDS.get(base if isinstance(base, str) else "", {}).items():
        if isinstance(ai.get(form), str) and old in ai[form]:
            ai = dict(ai, **{form: ai[form].replace(old, new)})
    return ai


# Beside its own AI (mode "extend"): the states of a class's own attack or leap that end only once it has got somewhere
# (the proxy's kOwnTrip, hodai_exe.h OwnTrip / ExeHost::own_trip): the AI's moves and jumps wait there, whoever began the
# state, or a `velocity 0, 0` would keep it there for good. state_off its state field; states; subs only in these
# sub-states (the u32 at sub_off); at: its state is its handler's address; vertical: only up and down
# is its own there, sideways the AI's move goes on; where: said in the Enemy Maker. Kept the same
# as kOwnTrip by tools/enemyai/owntrip_test.py
OWN_TRIPS = {
    "maze": {"state_off": 0xF470, "states": [2], "where": "its attack's wind-up"},
    "majo": {"state_off": 0xF3A4, "states": [1, 3], "where": "her flights and her spell"},
    "imp": {"state_off": 0xF3B0, "states": [5], "sub_off": 0xF3B4, "subs": [2], "where": "its swoop"},
    "frdm": {"state_off": 0xF430, "at": [0x8231E478, 0x8231E7B8, 0x8231EB50, 0x8231EE40], "where": "its dive and its strike's way in"},
    "thdm": {"state_off": 0xF430, "at": [0x82361098, 0x823613D8, 0x82361770, 0x82361A60], "where": "its dive and its strike's way in"},
    "sedm": {"state_off": 0xF430, "at": [0x8234FA68, 0x8234FD68, 0x82350100, 0x823503F0], "where": "its dive and its strike's way in"},
    "mimi00": {"state_off": 0xF3A4, "states": [5, 6], "where": "its lunge"},
    "nirus": {"state_off": 0xF3A4, "states": [2, 4], "sub_off": 0xF3B8, "subs": [2], "vertical": True, "where": "its hops"},
    "fm68": {"state_off": 0xF3A4, "states": [7], "vertical": True, "where": "its leap out of the water"},
}
ATTACK_OWN_NONE = "line %d: attack own: %s: this enemy has no attack of its own the AI can start%s"
ATTACK_OWN_RANGE = "line %d: attack own %d: %s has %s of its own (attack own%s)"
ATTACK_OWN_MODE = "line %d: attack own %d: %s's own attack works only beside its own AI (pick \"its base's AI plus mine\")"
ATTACK_OWN_DLC = ("line %d: attack own: only enemies made from base-game enemies have an own attack the AI can start "
                  "(for this one, use shoot or attack N)")
ATTACK_OWN_WARNING = "attack own%s: %s %s%s"
ATTACK_OWN_ALWAYS = (" The engine refuses it (nothing happens, the AI goes on) while the enemy is dying or not yet "
                     "there, while that attack is already under way, and over the shot caps (it counts as a shot, "
                     "even when it is refused).")


# `form N`: the bases whose forms the DLC engine knows (hodai_engine.cpp: turn kind 2, his parts by form +17624)
FORM_BASES = ("DLL_FcDracula",)
FORM_OTHER = "line %d: form: only R. The Count's copies have forms (an enemy made from DLL_FcDracula)"


def form_errors(lines, base):
    """The AI check's refusals of `form N` lines (compile_script's meta "form") on base `base`: every one on a base
    not in FORM_BASES."""
    return [FORM_OTHER % ln for ln in lines] if lines and base not in FORM_BASES else []


# `hitbox`: an attack box pushed into a DLC object's attack-shape vector (hodai_engine.cpp push_rect); the base-game
# engine (hodai_exe.h) has no such vector: its classes hurt through their sprites' frame boxes
HITBOX_DLC = ("line %d: hitbox: only enemies made from DLC enemies can add attack boxes from their AI (a base-game "
              "enemy hurts through its own frames' boxes)")


def hitbox_errors(lines, base):
    """The AI check's refusals of `hitbox` lines (compile_script's meta "hitbox") on base `base`: every one on a
    base-game enemy (HITBOX_DLC)."""
    from .customenemies import BASE_GAME
    return [HITBOX_DLC % ln for ln in lines] if lines and base in BASE_GAME else []


# `own state N [, COLUMN]`: a DLC base's own state N run by its own code (hodai_engine.cpp HODAI_OWN_STATE, the
# engine's per-base data; AI_ENGINE_SHARED_RULES.md §8). {base: {N: what it does}}: the states the AI may start, each
# read for that base (docs/research/ai_copies/<base>_OWN_STATE.md); other states and other bases are refused. The
# engine itself also refuses a state whose form or room measure is missing (OWN_STATE_RUNTIME): nothing happens then
# and the AI goes on.
OWN_STATES = {
    "DLL_FcDracula": {
        0: "measures his room (the columns his teleport and dash use; the engine runs it once at his start)",
        1: "his rise (his intro: his head rises 44 px and his cape blinks in; ends in his first form, form 1)",
        2: "his teleport (vanishes and comes back at a column of his room, facing the player; COLUMN: which, 0 the "
           "room's left edge, 16 px each; left out: his own random pick)",
        3: "his dash to an end of his room (COLUMN: rounded to the nearer end; left out: his own pick)",
        4: "his hellfire (17 fireballs on Hard, else 1)",
        5: "his transform into his true form (form 2): his head flies around the room, then his true form",
        6: "his hops forward or back (true form; COLUMN: his hop pattern 0..4; left out: his own random pick)",
        7: "his big leap toward the player (true form)",
        8: "his flame waves (true form)",
        9: "his charge across the room (true form: a hop back, then a flight at the far wall)",
        10: "his far spell (true form: at the player once the player has left his room)",
    },
    # (Chimyriad, 2026-12-09: ai_copies/DLL_FuRyukibi_OWN_STATE.md; the engine runs his room measure, 0, at the start)
    "DLL_FuRyukibi": {
        2: "his rise to his hover height (100 px above his room's floor)",
        4: "his glide to one of 16 spots across his room, with a dip (COLUMN: the spot 0..15, 0 the left end; left "
           "out: his own random pick, never the spot he is at)",
        5: "his flip (he vanishes, turns upside down or back, and comes back)",
        6: "his charge along his room (COLUMN: 1 the left wall first, 0 the right; left out: the nearer wall)",
        7: "his stream of 13 shots from a wall (COLUMN: 1 the left wall, 0 the right; left out: the nearer wall)",
    },
    # (R. Queen Medusa, 2026-12-09: ai_copies/DLL_FCmedusa_OWN_STATE.md)
    "DLL_FCmedusa": {
        1: "one round of her own attack loop (a pause, then her snakes and her flight; her own choice of where)",
        2: "her wind-up, her own snakes and her flight (COLUMN: the flight's direction in degrees, 0 right, 90 down; "
           "left out: toward the player, or home when the player is in her home room; with COLUMN, a home flight or not "
           "as the last `own state 4, H` said)",
        4: "her pause, with her wake look: her body shown and her waiting picture hidden (COLUMN: 1 her next flight "
           "goes home, 0 not; left out: her own rule)",
    },
    # (Ryukotsuki, 2026-12-09: ai_copies/DLL_Ryukotsu_OWN_STATE.md; N = 10 x his form's state + move, a burst its state)
    "DLL_Ryukotsu": {
        3: "his first burst: he flies apart and comes back together in his second form (form 2)",
        7: "his second burst: he flies apart and reforms where he was placed, in his third form (form 3)",
        21: "his walk (first form, 1 s, turning at walls)",
        22: "his hop forward (first form)",
        23: "his vanish: he flickers, can't be hurt, and comes back at one of 8 spots across his room (COLUMN: the spot "
            "0..7, 0 the left end; left out: a random spot inside his room)",
        24: "his fire breath (first form)",
        61: "his walk (second form, 1 s, turning at walls)",
        62: "his high fire breath (second form)",
        63: "his low fire breath (second form)",
    },
}
OWN_STATE_RUNTIME = {   # (what the engine checks when it starts one: the AI check can't know the form at that time)
    "DLL_FcDracula": ("states 0, 1, 4: forms 0 / 1; 2, 3: after his room measure (state 0); 5: form 1 after the "
                      "measure; 8, 10: his true form (form 2); 6, 7, 9 (they jump): his true form, after the measure, "
                      "standing on his room's floor, with the game's collision on (not after `walls off`)"),
    "DLL_FuRyukibi": ("all: after his room measure, in the room it measured; 4, 5, 6, 7: at his hover height (after "
                      "state 2); 5: his second picture there"),
    "DLL_FCmedusa": "all: not dying; 1: not on an online guest",
    "DLL_Ryukotsu": ("21-24: his first form; 61-63: his second form; 3: first form, standing within 8 px of the height "
                     "he was placed at, with the game's collision on (not after `walls off`) and his four body pieces; "
                     "7: first or second form, with his body pieces; 22: first form, standing, at the height he was "
                     "placed at, collision on; 23: a spot inside his room (the room must be wide enough)"),
}
# (states read but not open yet: none since R-own-1, 2026-12-08; the engine turns the game's gravity on for 6 / 7 / 9)
OWN_STATE_HELD = {}
OWN_STATE_TITLES = {"DLL_FcDracula": "R. The Count", "DLL_FuRyukibi": "Chimyriad", "DLL_FCmedusa": "R. Queen Medusa",
                    "DLL_Ryukotsu": "Ryukotsuki"}
OWN_STATE_OTHER = ("line %d: own state: only copies of R. The Count, Chimyriad, R. Queen Medusa and Ryukotsuki can run "
                   "their own states yet (enemies made from DLL_FcDracula, DLL_FuRyukibi, DLL_FCmedusa, DLL_Ryukotsu); "
                   "other bases need their own read first")
OWN_STATE_RANGE = "line %d: own state %d: %s's own states the AI can start are %s"
OWN_STATE_HOLD = ("line %d: own state %d: %s (%s) is not open yet: whether it needs the game's gravity, which \"only "
                  "my AI\" turns off, is still to be read")
OWN_STATE_MODE = "line %d: own state %d: own states work only with \"only my AI\" (beside its own AI its own code runs them)"


def own_state_errors(lines, base, mode=None):
    """The AI check's refusals of `own state` lines ([(N, line)], compile_script's meta "own_state") on base `base`
    in AI mode `mode`: a base not in OWN_STATES refuses every one, a state not open there that line, and any mode but
    "replace" every one."""
    out = []
    title = OWN_STATE_TITLES.get(base, base)
    for n, ln in lines or ():
        states = OWN_STATES.get(base)
        if not states:
            out.append(OWN_STATE_OTHER % ln)
        elif n in OWN_STATE_HELD.get(base, {}):
            out.append(OWN_STATE_HOLD % (ln, n, "%s's state %d" % (title, n), OWN_STATE_HELD[base][n]))
        elif n not in states:
            out.append(OWN_STATE_RANGE % (ln, n, title, ", ".join(str(k) for k in sorted(states))))
        elif mode and mode != "replace":
            out.append(OWN_STATE_MODE % (ln, n))
    return out


def path_errors(lines, base):
    """The AI check's refusals of `move path` lines (compile_script's meta "path") on base `base`: every one on a DLC
    enemy that is a boss (PATH_DLC_BOSS), or that the game can't move along a path from its AI (PATH_DLC)."""
    from . import enemypaths
    from .customenemies import BASE_GAME
    if not lines or base in BASE_GAME:
        return []
    boss = enemypaths.WHY_NOT.get(base) == enemypaths._BOSS
    if not boss and enemypaths.MOVE_PATH_WITH in enemypaths.known()[0]:
        return []
    return [(PATH_DLC_BOSS if boss else PATH_DLC) % ln for ln in lines]


def attack_own_errors(own, base, mode=None):
    """The AI check's refusals of `attack own` lines ([(N, line)], compile_script's meta "attack_own") on base `base`
    in AI mode `mode`: a list of "line N: ..." texts (empty: all fine). A DLC base or a base-game class without an
    entry in ATTACK_OWN refuses every one; N past the class's attacks, or "only my AI" on an attack that works beside
    its own AI only, refuses that line."""
    if not own:
        return []
    from .customenemies import BASE_GAME, BASE_GAME_TITLES
    out = []
    title = BASE_GAME_TITLES.get(base, base)
    for n, ln in own:
        if base not in BASE_GAME:
            out.append(ATTACK_OWN_DLC % ln)
        elif base not in ATTACK_OWN:
            out.append(ATTACK_OWN_NONE % (ln, title, " (it hurts by touch)" if base in OWN_TOUCH else ""))
        elif n > len(ATTACK_OWN[base]):
            k = len(ATTACK_OWN[base])
            out.append(ATTACK_OWN_RANGE % (ln, n, title, "one attack" if k == 1 else "%d attacks" % k,
                                           "" if k == 1 else " 1 to %d" % k))
        elif mode and mode not in ATTACK_OWN[base][n - 1]["modes"]:
            out.append(ATTACK_OWN_MODE % (ln, n, title))
    return out


def attack_warnings(script, base=None, mode=None, own=None):
    """What `attack own` does on base-game enemy `base` (said in the Enemy Maker for each attack the script uses, with
    the display names): its own attack, when it may start, and the engine's refusals. None without a base or such a
    line, or for an attack the AI check refuses. own: the attacks it uses [(N, line)] (None: read from the script)."""
    if base not in ATTACK_OWN:
        return []
    from .customenemies import BASE_GAME_TITLES
    try:
        own = compile_script(str(script), base=base)[1]["attack_own"] if own is None else own
    except ScriptError:
        return []
    out, seen = [], set()
    title = BASE_GAME_TITLES.get(base, base)
    for n, _ in own:
        if n in seen or n > len(ATTACK_OWN[base]):
            continue
        seen.add(n)
        a = ATTACK_OWN[base][n - 1]
        start = ""
        if mode == "replace":
            start = ("; with only your AI the engine plays the attack's animation, it stands still meanwhile (no jump), "
                     "and its state is put back when the animation ends, or at once when your AI plays another "
                     "animation (`anim` / `attack N`), which ends the attack" + ("; not in the air" if a.get("ground") else ""))
        elif a.get("start"):
            ow = OWN_WAITS.get(base) or {}
            start = ("; beside its own AI it starts %s, and your moves and jumps wait while its own attack runs" % a["start"]
                     + (("; your `anim` and `attack N` are ignored while its own AI waits on its animation (%s; also "
                         "when its own AI started that state), as another animation would %s"
                         % (ow["where"], "freeze it there or cut it short" if ow.get("freezes") else "cut it short"))
                        if ow.get("wait") else "")
                     + ("" if a.get("waits") else "; this attack itself waits on no animation, so your `anim` and "
                        "`attack N` still play while it runs"))
        out.append(ATTACK_OWN_WARNING % ("" if n == 1 else " %d" % n, title, a["what"], start + ".") + ATTACK_OWN_ALWAYS)
    return out


def attack_own_preview(base, mode=None):
    """For the preview (SimHost attack_own=): {N: {"anim", "loop", "release", "projectile", "ground", "still", "face",
    "lasts", "mode"}} of base's own attacks that work in `mode` (None: in its first mode), or None. The preview cannot
    run the game's code: it plays the animation, marks the release frame and holds the AI's moves as the engine does;
    the real path is only in the game. still: it stands while its attack runs (the engine's hold, or its own entry's
    stop: "stands"), from frame still_from on (the imp: its shot), but backs off at back_off (from, frames, px/s,
    slowing per s: fm68's state 3); face: beside its own AI it turns to the player first; waits: `anim` / `attack N`
    are ignored while it runs beside its own AI (some state of it waits on its animation): True for the whole attack,
    or the frames of it where they are ([from, to], ATTACK_OWN's wait_frames: fm68's wind-up and recovery, not its
    back-off); False never. The class's own states (where its own AI may start the attack, mode 1) are not
    modelled."""
    if base not in ATTACK_OWN:
        return None
    out = {}
    for i, a in enumerate(ATTACK_OWN[base]):
        if mode and mode not in a["modes"]:
            continue
        e = {k: a.get(k) for k in ("anim", "loop", "release", "projectile", "lasts", "let_go")}
        e.update(ground=bool(a.get("ground")), still=bool(a.get("still") or a.get("stands")), face=bool(a.get("face")),
                 mode=mode or a["modes"][0], request=a.get("start") is None,
                 waits=[list(w) for w in a["wait_frames"]] if a.get("waits") and a.get("wait_frames") else bool(a.get("waits")),
                 still_from=int(a.get("stands_from") or 0), back_off=list(a["back_off"]) if a.get("back_off") else None)
        out[i + 1] = e
    return out


# A move faster than the game moves an enemy (its step is at most about 8 px a frame: STEP_CAP; the engines and the
# preview clamp it there): said in the Enemy Maker, never refused.
MOVE_SPEED_WARNING = ("line %d: move at speed %s: the game moves an enemy at most 8 px a frame, so it goes no faster "
                      "than speed 8")
_MOVE_SPEED_RE = re.compile(r"\s*move\s+[A-Za-z_][A-Za-z_ ]*?\s+(-?(?:\d+\.?\d*|\.\d+))\s*(?:#.*)?$")


# A jump higher than the engines go (hodai_game.h kJumpMax: their speed stops at 3000 px/s): cut there, said the same way
JUMP_HEIGHT_WARNING = "line %d: jump %s: the engines jump at most %d px high, so it rises no higher than that"
_JUMP_RE = re.compile(r"\s*jump\s+(-?(?:\d+\.?\d*|\.\d+))\s*(?:#.*)?$")
# (an enemy whose gravity is stronger than the base's 1: the engines' fastest jump, JUMP_SPEED_MAX, rises less than
# JUMP_MAX; the Enemy Maker's Gravity, customenemies.effective_gravity)
JUMP_GRAVITY_WARNING = ("line %d: jump %s: with gravity x%s its fastest jump rises about %d px, so it rises no higher "
                        "than that")


def move_warnings(script, base=None, gravity=None, mode=None, uses=None):
    """Warnings ("line N: ...") about moves whose speed is a number above 8 (px a frame): the game caps the step there
    (not for a base whose step has no cap: customenemies.BASE_GAME_NO_STEP_CAP, frank); and jumps higher than JUMP_MAX
    px (the engines cut them there), or than the fastest jump reaches under the enemy's gravity (gravity: its own
    multiplier, customenemies.clean_gravity; times its base class's own scale, as customenemies.effective_gravity with
    the AI's mode). A light scan of the text (a value worked out at run time is not seen). uses: what a script in Lua
    does (hodlib/enemychecks.py) in place of the text: [(line, "move" or "jump", the number as text)], moves in px a frame."""
    from .customenemies import BASE_GAME_NO_STEP_CAP, effective_gravity
    capped = base not in BASE_GAME_NO_STEP_CAP
    k = gravity_k_of(effective_gravity(base, gravity, mode))
    top = jump_peak(JUMP_SPEED_MAX, k, 0.0, STEP_CAP if capped else None) if k > 1 else math.inf
    out = []
    if uses is None:
        uses = []
        for i, raw in enumerate(str(script).replace("\t", "    ").split("\n"), 1):
            for what, r in (("move", _MOVE_SPEED_RE), ("jump", _JUMP_RE)):
                m = r.fullmatch(raw.rstrip())
                if m:
                    uses.append((i, what, m.group(1)))
    for i, what, n in uses:
        if what == "move" and capped and abs(float(n)) > 8:
            out.append(MOVE_SPEED_WARNING % (i, n))
        elif what == "jump" and float(n) > JUMP_MAX:
            out.append(JUMP_HEIGHT_WARNING % (i, n, JUMP_MAX))
        elif what == "jump" and float(n) > top:
            out.append(JUMP_GRAVITY_WARNING % (i, n, "%g" % round(k, 3), top))
    return out


# What a turn does on a base whose own code never turns its body (enemyclone.NO_FLIP): the engine flips nothing there
# and only keeps the side the AI chose (it moves, patrols, shoots and looks for walls and ledges that way), so `face`
# and `turn` show nothing. Legion has no parts the engine can turn or animate at all (enemyclone.NO_PARTS): `anim` and
# an attack's animation show nothing either. Said in the Enemy Maker's AI check, never refused.
TURN_WARNING = ("line %d: %s: %s never turns its body in its own code, so the engine does not flip its art: this only "
                "changes which way it moves, shoots and looks for walls")
NO_PARTS_WARNING = ("line %d: %s: %s has no body parts the engine can turn or animate, so it can't visibly turn or play "
                    "an animation; face and turn only change which way it moves, shoots and looks for walls")
_TURN_RE = re.compile(r"\s*(face|turn)\b.*$")
_ANIM_RE = re.compile(r"\s*(anim|attack)\b.*$")
# The base-game classes whose own code never turns them after their activation (hodai_exe.h ClassInfo::no_turn: the
# Spittle Bone's changes of direction are rotations of its crawl, the Treant has no sprite of its own): the HoD proxy
# turns neither, and `face` / `turn` only change the AI's direction (its moves, shots and probes), never the picture.
# The Treant can visibly walk backwards. Said in the Enemy Maker's AI check, as for the DLC NO_FLIP bases
BASEGAME_NO_TURN = {"boosk": "the Spittle Bone", "ent": "the Treant"}
BASEGAME_TURN_WARNING = ("line %d: %s: %s never turns its picture in its own code, so the HoD proxy does not either: "
                         "face and turn only change the AI's direction (which way it moves, shoots and looks for walls "
                         "and ledges), never which way it is drawn")
BASEGAME_BACKWARDS = {"ent": " (so the Treant can visibly walk backwards)"}


def turn_warnings(script, base=None, uses=None):
    """Warnings ("line N: ...") about `face` / `turn` (and, on Legion, `anim` / `attack`) on a DLC base that can't show
    them (enemyclone.NO_FLIP / NO_PARTS), and about `face` / `turn` on a base-game class whose own code never turns it
    (BASEGAME_NO_TURN). A light scan of the text, as move_warnings. uses: what a script in Lua does, in place of the text:
    [(line, "face", "turn", "anim" or "attack")]."""
    from .enemyclone import NO_FLIP, NO_PARTS
    if base not in NO_FLIP and base not in BASEGAME_NO_TURN:
        return []
    out, seen = [], set()
    if uses is None:
        uses = []
        for i, raw in enumerate(str(script).replace("\t", "    ").split("\n"), 1):
            line = raw.split("#")[0].rstrip()
            m = _TURN_RE.fullmatch(line) or _ANIM_RE.fullmatch(line)
            if m:
                uses.append((i, m.group(1)))
    for i, word in uses:
        if word in seen or (word not in ("face", "turn") and base not in NO_PARTS):   # (each word once: its first line)
            continue
        seen.add(word)
        if base in BASEGAME_NO_TURN:
            out.append(BASEGAME_TURN_WARNING % (i, word, BASEGAME_NO_TURN[base]) + BASEGAME_BACKWARDS.get(base, ""))
        else:
            out.append((NO_PARTS_WARNING if base in NO_PARTS else TURN_WARNING) % (i, word, NO_FLIP[base]))
    return out


class Checked(tuple):
    """check()'s (clean dict, script, bytecode or None), with .warnings (shot_warnings of the script)."""
    warnings = ()


OWN_SOUND_UNKNOWN = 'this enemy has no sound of its own named "%s" (its sounds: %s)'
OWN_SOUND_NONE = 'sound "%s": this enemy has no sounds of its own yet (add them in its Sounds list)'


def check(ai, base=None, sounds=None, own_shots=None):
    """An enemy's AI description ({"mode", "level", "rules" | "graph" | "script"}) checked -> (clean dict, script,
    bytecode; None: no AI; b"": Lua that only a game with hodlib/clonescript.FEATURE runs), a Checked tuple whose .warnings lists what compiles but the engine would cut (shot_warnings).
    base: the enemy's base (a DLC base's folder name or a base-game class): `attack own` is refused where that base
    has no such attack (attack_own_errors); without a base it is not checked. Raises ScriptError (with the line for a
    script). sounds: the names of its own sounds, in order (its Sounds list: `sound "NAME"`)."""
    r = _check(ai, base, sounds, own_shots)
    if base and r[2]:
        meta = compile_script(r[1], base=str(base), sounds=sounds, own_shots=own_shots)[1]
        errs = attack_own_errors(meta["attack_own"], str(base), r[0].get("mode")) + path_errors(meta["path"], str(base))
        errs += form_errors(meta["form"], str(base)) + hitbox_errors(meta["hitbox"], str(base))
        errs += own_state_errors(meta["own_state"], str(base), r[0].get("mode"))
        if errs:
            m = re.match(r"line (\d+): (.*)", errs[0], re.S)
            raise ScriptError(m.group(2), int(m.group(1)))
    out = Checked(r)
    out.warnings = shot_warnings(r[1]) if r[2] else []
    return out


def _check(ai, base=None, sounds=None, own_shots=None):
    if not isinstance(ai, dict):
        raise ScriptError("the AI must be an object")
    from .safejson import MAX_DEPTH, check_depth
    try:   # (room for the files it is saved inside: a level, a recipe, a pack hold it 3-4 levels down)
        check_depth(ai, MAX_DEPTH - 8)
    except ValueError:
        raise ScriptError("the AI is damaged (nested too deep)")
    ai = mended(ai, base)
    mode = ai.get("mode", "original")
    if mode not in MODES:
        raise ScriptError("unknown AI mode %r" % mode)
    clean = {"mode": mode}
    if mode == "original":   # (the base's own AI runs: what the player wrote is kept, never compiled, for switching back)
        if ai.get("level") in LEVELS:
            clean["level"] = ai["level"]
        _keep_forms(ai, clean)
        return clean, "", None
    level = ai.get("level", "rules")
    if level not in LEVELS:
        raise ScriptError("unknown AI kind %r" % level)
    clean["level"] = level
    if level == "script":
        src = str(ai.get("script") or "")
        if len(src) > MAX_SCRIPT:
            raise ScriptError("the script is too long (%d characters, at most %d)" % (len(src), MAX_SCRIPT))
        clean["script"] = src
    elif level == "lua":
        src = str(ai.get("lua") or "")
        if len(src) > MAX_LUA:
            raise ScriptError("the script is too long (%d characters, at most %d)" % (len(src), MAX_LUA))
        clean["lua"] = src
        try:
            script, lines = from_lua(ai, str(base) if base else None, sounds)
            try:
                blob, _ = compile_script(script, base=str(base) if base else None, sounds=sounds, own_shots=own_shots)
            except ScriptError as e:   # (its line is the made script's: said for the Lua)
                if not e.line:
                    raise
                raise ScriptError(re.sub(r"^line \d+: ", "", str(e)), lines[min(e.line, len(lines)) - 1])
        except ScriptError:
            from . import clonescript, dlccopies   # (a copy of one of the game's enemies, in a game that runs its Lua as it is)
            if own_shots or not (clonescript.is_copy(base) and clonescript.supported() or dlccopies.is_copy(base) and dlccopies.supported()):
                raise
            bad = clonescript.problems(dict(ai, mode=mode), base, sounds)
            if bad:
                raise ScriptError(bad[0][1], bad[0][0] or None)
            script, blob = "", b""   # (nothing of the old way)
        _keep_forms(ai, clean)
        return clean, script, blob
    else:
        try:   # (the editor's own shapes: kept as given once they compile; JSON-able plain data only)
            import json
            data = json.loads(json.dumps(ai.get(level) or {}, allow_nan=False))
        except (TypeError, ValueError):
            raise ScriptError("the %s damaged" % {"rules": "rules are", "graph": "state machine is"}.get(level, "timeline is"))
        if len(json.dumps(data)) > MAX_SCRIPT * 2:
            raise ScriptError("the AI is too large")
        clean[level] = data
    try:
        script = to_script(clean)
    except (TypeError, AttributeError, KeyError, ValueError, OverflowError) as e:
        if isinstance(e, ScriptError):
            raise
        raise ScriptError("the AI is damaged (%s)" % e)
    blob, _ = compile_script(script, base=str(base) if base else None, sounds=sounds, own_shots=own_shots)
    _keep_forms(ai, clean)
    return clean, script, blob


def _keep_forms(ai, clean):
    """The forms of `ai` that are not in use, kept in `clean` as they are (the page switches between them and promises to
    keep them), as plain data."""
    import json
    for other in LEVELS:
        if other in clean or other not in ai:
            continue
        try:
            v = json.loads(json.dumps(ai[other], allow_nan=False))
        except (TypeError, ValueError):
            continue   # (a damaged form that is not in use: left out)
        if (isinstance(v, str) if other in ("script", "lua") else isinstance(v, dict)) and len(json.dumps(v)) <= (MAX_LUA if other == "lua" else MAX_SCRIPT) * 2:
            clean[other] = v
    a = ai.get("anims")   # (what the names in the Lua stand for: the animations' names in their order)
    if isinstance(a, list) and len(a) <= 1024 and all(isinstance(x, str) and re.fullmatch(r"[a-z][a-z0-9_]{0,63}", x) for x in a):
        clean["anims"] = list(a)
    if isinstance(ai.get("converted_from"), str) and len(ai["converted_from"]) <= MAX_SCRIPT * 2:   # (the text it was before Lua)
        clean["converted_from"] = ai["converted_from"]


# Ready-made AIs to start from (the Enemy Maker's "Start from"): plain rule lists and state machines.
# id -> (what it does, the AI, {"group": "basic" | "enemy" | "boss", "name": its menu name, "imitates": the official
# enemy, "base": the DLC base it fits best, "needs": the DLC whose projectile it shoots}). The "enemy" and "boss" ones
# only imitate official enemies with this language (the engine runs in cloned enemies only; the game's own enemies are
# never touched). They hurt by touch (an AI-run clone keeps its touch box on); "attack N" with the base's attack
# animation can be added. Projectiles come from SHOTS, so the players need that DLC installed; minions are shots too.
PRESETS = {
    # ---- basic
    "walker": ("Walks back and forth, turns at walls", {"level": "rules", "rules": {"setup": [{"do": "move", "mode": "patrol", "speed": 1}], "rules": []}},
               {"group": "basic", "name": "Walker"}),
    "chaser": ("Walks toward the nearest player when near, goes home when far", {"level": "graph", "graph": {"states": [
        {"name": "wait", "enter": [{"do": "move", "mode": "stop"}],
         "to": [{"when": {"what": "player_distance", "op": "<", "value": 250}, "state": "chase"}]},
        {"name": "chase", "do": [{"do": "move", "mode": "toward", "speed": 1.5}],
         "to": [{"when": {"what": "player_distance", "op": ">", "value": 400}, "state": "back"}]},
        {"name": "back", "do": [{"do": "move", "mode": "home", "speed": 1}],
         "to": [{"when": {"what": "home_distance", "op": "<", "value": 8}, "state": "wait"},
                {"when": {"what": "player_distance", "op": "<", "value": 200}, "state": "chase"}]}]}},
               {"group": "basic", "name": "Chaser"}),
    "flyer": ("Flies toward the nearest player (no gravity, through walls)", {"level": "rules", "rules": {
        "setup": [{"do": "gravity", "on": False}, {"do": "walls", "on": False}],
        "rules": [{"when": {"what": "player_distance", "op": "<", "value": 400}, "do": [{"do": "move", "mode": "fly", "speed": 1.2}]},
                  {"when": {"what": "player_distance", "op": ">=", "value": 400}, "do": [{"do": "move", "mode": "hover", "speed": 0}]}]}},
              {"group": "basic", "name": "Flyer"}),
    "floater": ("Floats in place and turns to face players", {"level": "rules", "rules": {
        "setup": [{"do": "gravity", "on": False}, {"do": "move", "mode": "hover", "speed": 0}],
        "rules": [{"when": {"what": "always"}, "do": [{"do": "face", "to": "player"}]}]}},
                {"group": "basic", "name": "Floater"}),
    "turret": ("Stands still and shoots fireballs at players in range (needs Origins installed; any projectile will do)", {"level": "rules", "rules": {
        "setup": [{"do": "move", "mode": "stop"}],
        "rules": [{"when": {"what": "player_distance", "op": "<", "value": 350}, "every": 2, "chance": 100,
                   "do": [{"do": "face", "to": "player"}, {"do": "shoot", "name": "fireball", "speed": 3, "angle": 0}]}]}},
               {"group": "basic", "name": "Turret", "needs": "Origins"}),
    "summoner": ("Sends a swarm of flies at players who come near, now and then (needs Lord of Flies installed)", {"level": "rules", "rules": {
        "setup": [{"do": "move", "mode": "stop"}],
        "rules": [{"when": {"what": "player_distance", "op": "<", "value": 400}, "every": 5, "chance": 70,
                   "do": [{"do": "face", "to": "player"}, {"do": "shoot", "name": "fly swarm", "speed": 3, "angle": 0}]}]}},
                 {"group": "basic", "name": "Summoner", "needs": "Lord of Flies"}),
    # (chase: faces the player and hops at a wall ahead, or when facing the player did not take: on a base-game enemy
    # beside its own AI, its own turn at a wall that facing the player may not undo, hodai_exe.h own_block. wall_ahead
    # keeps its plain meaning, the wall in front. With no player alive it waits: facing nobody is not held back)
    "brute": ("Chases, attacks up close, jumps over walls", {"level": "graph", "graph": {"states": [
        {"name": "chase", "do": [{"do": "face", "to": "player"}, {"do": "move", "mode": "toward", "speed": 1.8}],
         "to": [{"when": {"what": "players", "op": "==", "value": 0}, "state": "idle"},
                {"when": {"what": "player_distance", "op": "<", "value": 40}, "state": "hit"},
                {"when": {"what": "wall_ahead", "op": "==", "value": 1}, "state": "hop"},
                {"when": {"what": "facing_player", "op": "==", "value": 0}, "state": "hop"}]},
        {"name": "idle", "enter": [{"do": "move", "mode": "stop"}],
         "to": [{"when": {"what": "players", "op": ">", "value": 0}, "state": "chase"}]},
        {"name": "hit", "enter": [{"do": "move", "mode": "stop"}, {"do": "face", "to": "player"}, {"do": "attack", "value": 1},
                                  {"do": "wait", "value": 0.8}],
         "to": [{"when": {"what": "always"}, "state": "chase"}]},
        {"name": "hop", "enter": [{"do": "jump", "value": 48}, {"do": "wait", "value": 0.5}],
         "to": [{"when": {"what": "always"}, "state": "chase"}]}]}},
              {"group": "basic", "name": "Brute"}),
    "boss": ("Two phases: walks and shoots fireballs, then faster below half HP (needs Origins installed; any projectile will do)", {"level": "graph", "graph": {"states": [
        {"name": "phase1", "do": [{"do": "move", "mode": "toward", "speed": 1}],
         "every": [{"seconds": 3, "chance": 100, "do": [{"do": "face", "to": "player"}, {"do": "shoot", "name": "fireball", "speed": 3, "angle": 0}]}],
         "to": [{"when": {"what": "hp_percent", "op": "<", "value": 50}, "state": "phase2"}]},
        {"name": "phase2", "enter": [{"do": "anim", "value": 0}, {"do": "wait", "value": 1}],
         "do": [{"do": "move", "mode": "toward", "speed": 2.2}],
         "every": [{"seconds": 1.5, "chance": 80, "do": [{"do": "face", "to": "player"}, {"do": "shoot", "name": "fireball", "speed": 4, "angle": -10}]}]}]}},
             {"group": "basic", "name": "Two-phase boss", "needs": "Origins"}),

    # ---- like official enemies (numbers from their code where it was read: wake ranges, speeds, throw timers)
    "zombie": ("Wanders, then shuffles toward a player who comes within 128 px", {"level": "rules", "rules": {
        "setup": [{"do": "move", "mode": "patrol", "speed": 0.5}],
        "rules": [{"when": {"what": "player_distance", "op": ">=", "value": 128}, "do": [{"do": "move", "mode": "patrol", "speed": 0.5}]},
                  {"when": {"what": "player_distance", "op": "<", "value": 128}, "do": [{"do": "move", "mode": "toward", "speed": 0.8}]}]}},
               {"group": "enemy", "name": "Zombie (best on R. Zombie)", "imitates": "Zombie", "base": "DLL_FCzombi"}),
    "skeleton": ("Paces near its spot and lobs bones at players within 256 px (needs Origins installed)", {"level": "rules", "rules": {
        "setup": [{"do": "move", "mode": "forward", "speed": 0.6}, {"do": "leash", "value": 96}],
        "rules": [{"when": {"what": "always"}, "every": 1.6, "chance": 100, "do": [{"do": "turn"}]},
                  {"when": {"what": "player_distance", "op": "<", "value": 256}, "every": 2.5, "chance": 80,
                   "do": [{"do": "face", "to": "player"}, {"do": "shoot", "name": "bone", "speed": 2.5, "angle": 60}]}]}},
                 {"group": "enemy", "name": "Skeleton (best on R. Skeleton)", "imitates": "Skeleton", "base": "DLL_FCskl", "needs": "Origins"}),
    "axe_armor": ("Wakes within 256 px, keeps about 100-140 px away and throws an axe in an arc every 2.5 s (needs Origins installed)", {"level": "rules", "rules": {
        "setup": [{"do": "move", "mode": "stop"}],
        "rules": [{"when": {"what": "player_distance", "op": "<", "value": 256}, "do": [{"do": "move", "mode": "toward", "speed": 0.7}]},
                  {"when": {"what": "player_distance", "op": "<", "value": 140}, "do": [{"do": "move", "mode": "stop"}, {"do": "face", "to": "player"}]},
                  {"when": {"what": "player_distance", "op": "<", "value": 96}, "do": [{"do": "move", "mode": "away", "speed": 0.7}]},
                  {"when": {"what": "player_distance", "op": ">=", "value": 256}, "do": [{"do": "move", "mode": "stop"}]},
                  {"when": {"what": "player_distance", "op": "<", "value": 256}, "every": 2.5, "chance": 100,
                   "do": [{"do": "face", "to": "player"}, {"do": "shoot", "name": "axe", "speed": 3, "angle": 45}]}]}},
                  {"group": "enemy", "name": "Axe Armor (best on R. Axe-Man)", "imitates": "Axe Armor", "base": "DLL_FCaxe", "needs": "Origins"}),
    "spear_guard": ("Paces slowly and charges a player who comes within 128 px", {"level": "rules", "rules": {
        "setup": [{"do": "move", "mode": "patrol", "speed": 0.5}],
        "rules": [{"when": {"what": "player_distance", "op": ">=", "value": 128}, "do": [{"do": "move", "mode": "patrol", "speed": 0.5}]},
                  {"when": {"what": "player_distance", "op": "<", "value": 128}, "do": [{"do": "move", "mode": "toward", "speed": 1}]}]}},
                    {"group": "enemy", "name": "Spear Guard (best on R. Black Knight)", "imitates": "Spear Guard", "base": "DLL_FClance"}),
    "bat": ("Hangs still until a player comes within 160 px, then swoops at them and flutters about; goes back when they leave", {"level": "graph", "graph": {"states": [
        {"name": "hang", "enter": [{"do": "gravity", "on": False}, {"do": "walls", "on": False}, {"do": "move", "mode": "hover"}],
         "to": [{"when": {"what": "player_distance", "op": "<", "value": 160}, "state": "swoop"}]},
        {"name": "swoop", "do": [{"do": "move", "mode": "fly", "speed": 2}],
         "to": [{"when": {"what": "time_in_state", "op": ">", "value": 1.2}, "state": "flutter"}]},
        {"name": "flutter", "enter": [{"do": "move", "mode": "hover"}], "do": [{"do": "move", "mode": "forward", "speed": 1.5}],
         "to": [{"when": {"what": "player_distance", "op": ">", "value": 400}, "state": "back"},
                {"when": {"what": "time_in_state", "op": ">", "value": 0.8}, "state": "swoop"}]},
        {"name": "back", "do": [{"do": "move", "mode": "home", "speed": 1.5}],
         "to": [{"when": {"what": "home_distance", "op": "<", "value": 8}, "state": "hang"},
                {"when": {"what": "player_distance", "op": "<", "value": 160}, "state": "swoop"}]}]}},
            {"group": "enemy", "name": "Bat (best on R. Vampire Bat)", "imitates": "Bat", "base": "DLL_FCbat"}),
    # (the wave: one frame of "fly toward player" or "move home" sets its up/down speed, which "forward" keeps; it
    # weaves between the player's height and its own (at most 96 px above the player), flatter the farther it gets
    # from its start)
    "medusa_head": ("Flies across the room through walls, weaving up and down between its own height and the player's", {"level": "graph", "graph": {"states": [
        {"name": "start", "enter": [{"do": "gravity", "on": False}, {"do": "walls", "on": False}, {"do": "move", "mode": "hover"}],
         "to": [{"when": {"what": "player_dx", "op": ">", "value": 0}, "state": "r_dip"}, {"when": {"what": "always"}, "state": "l_dip"}]},
        {"name": "r_dip", "enter": [{"do": "move", "mode": "fly", "speed": 3}, {"do": "goto", "state": "r_down"}]},
        {"name": "r_down", "enter": [{"do": "face", "to": "right"}, {"do": "move", "mode": "forward", "speed": 1.5}],
         "to": [{"when": {"what": "player_dy", "op": "<", "value": 0}, "state": "r_climb"},
                {"when": {"what": "time_in_state", "op": ">", "value": 0.6}, "state": "r_climb"}]},
        {"name": "r_climb", "enter": [{"do": "move", "mode": "home", "speed": 6}, {"do": "goto", "state": "r_up"}]},
        {"name": "r_up", "enter": [{"do": "face", "to": "right"}, {"do": "move", "mode": "forward", "speed": 1.5}],
         "to": [{"when": {"what": "player_dy", "op": ">", "value": 96}, "state": "r_dip"},
                {"when": {"what": "time_in_state", "op": ">", "value": 0.6}, "state": "r_dip"}]},
        {"name": "l_dip", "enter": [{"do": "move", "mode": "fly", "speed": 3}, {"do": "goto", "state": "l_down"}]},
        {"name": "l_down", "enter": [{"do": "face", "to": "left"}, {"do": "move", "mode": "forward", "speed": 1.5}],
         "to": [{"when": {"what": "player_dy", "op": "<", "value": 0}, "state": "l_climb"},
                {"when": {"what": "time_in_state", "op": ">", "value": 0.6}, "state": "l_climb"}]},
        {"name": "l_climb", "enter": [{"do": "move", "mode": "home", "speed": 6}, {"do": "goto", "state": "l_up"}]},
        {"name": "l_up", "enter": [{"do": "face", "to": "left"}, {"do": "move", "mode": "forward", "speed": 1.5}],
         "to": [{"when": {"what": "player_dy", "op": ">", "value": 96}, "state": "l_dip"},
                {"when": {"what": "time_in_state", "op": ">", "value": 0.6}, "state": "l_dip"}]}]}},
                    {"group": "enemy", "name": "Medusa Head (best on R. Medusa)", "imitates": "Medusa Head", "base": "DLL_FCmeduhead"}),
    "ghost": ("Drifts slowly toward a player within 300 px, through walls", {"level": "rules", "rules": {
        "setup": [{"do": "gravity", "on": False}, {"do": "walls", "on": False}, {"do": "move", "mode": "hover"}],
        "rules": [{"when": {"what": "player_distance", "op": "<", "value": 300}, "do": [{"do": "move", "mode": "fly", "speed": 0.7}]},
                  {"when": {"what": "player_distance", "op": ">=", "value": 300}, "do": [{"do": "move", "mode": "hover"}]}]}},
              {"group": "enemy", "name": "Ghost (best on R. Ghost)", "imitates": "Ghost", "base": "DLL_FCghost"}),
    "fleaman": ("Hops at the player in quick low jumps, with a high leap now and then", {"level": "graph", "graph": {"states": [
        {"name": "crouch", "enter": [{"do": "move", "mode": "stop"}],
         "to": [{"when": {"what": "player_distance", "op": "<", "value": 220}, "state": "hop"}]},
        {"name": "hop", "enter": [{"do": "face", "to": "player"}, {"do": "move", "mode": "forward", "speed": 2.5}, {"do": "jump", "value": 20},
                                  {"do": "wait", "value": 0.2}],
         "to": [{"when": {"what": "on_ground", "op": "==", "value": 1}, "state": "land"}]},
        {"name": "leap", "enter": [{"do": "face", "to": "player"}, {"do": "move", "mode": "forward", "speed": 2}, {"do": "jump", "value": 64},
                                   {"do": "wait", "value": 0.2}],
         "to": [{"when": {"what": "on_ground", "op": "==", "value": 1}, "state": "land"}]},
        {"name": "land", "enter": [{"do": "move", "mode": "stop"}, {"do": "wait", "value": 0.15}],
         "every": [{"seconds": 1, "chance": 35, "do": [{"do": "goto", "state": "leap"}]}],
         "to": [{"when": {"what": "player_distance", "op": ">", "value": 400}, "state": "crouch"},
                {"when": {"what": "always"}, "state": "hop"}]}]}},
                {"group": "enemy", "name": "Fleaman (best on R. Hunchback)", "imitates": "Fleaman", "base": "DLL_FCnomi"}),
    "panther": ("Crouches until a player comes within 150 px, then leaps at them and dashes off", {"level": "graph", "graph": {"states": [
        {"name": "crouch", "enter": [{"do": "move", "mode": "stop"}, {"do": "face", "to": "player"}],
         "to": [{"when": {"what": "player_distance", "op": "<", "value": 150}, "state": "pounce"}]},
        {"name": "pounce", "enter": [{"do": "face", "to": "player"}, {"do": "move", "mode": "forward", "speed": 2.5}, {"do": "jump", "value": 36},
                                     {"do": "wait", "value": 0.3}],
         "to": [{"when": {"what": "on_ground", "op": "==", "value": 1}, "state": "dash"}]},
        {"name": "dash", "do": [{"do": "move", "mode": "forward", "speed": 3}],
         "to": [{"when": {"what": "wall_ahead", "op": "==", "value": 1}, "state": "crouch"},
                {"when": {"what": "time_in_state", "op": ">", "value": 2.5}, "state": "crouch"}]}]}},
                {"group": "enemy", "name": "Panther (best on R. Black Leopard)", "imitates": "Black Panther", "base": "DLL_FCpanther"}),
    "raven": ("Perches until a player comes within 160 px, dives at them, then flies back up", {"level": "graph", "graph": {"states": [
        {"name": "perch", "enter": [{"do": "gravity", "on": False}, {"do": "walls", "on": False}, {"do": "move", "mode": "hover"}, {"do": "face", "to": "player"}],
         "to": [{"when": {"what": "player_distance", "op": "<", "value": 160}, "state": "dive"}]},
        {"name": "dive", "do": [{"do": "move", "mode": "fly", "speed": 2.5}],
         "to": [{"when": {"what": "time_in_state", "op": ">", "value": 1.2}, "state": "climb"}]},
        {"name": "climb", "do": [{"do": "move", "mode": "home", "speed": 1.5}],
         "to": [{"when": {"what": "home_distance", "op": "<", "value": 8}, "state": "perch"},
                {"when": {"what": "time_in_state", "op": ">", "value": 4}, "state": "perch"}]}]}},
              {"group": "enemy", "name": "Raven (best on R. Raven)", "imitates": "Raven", "base": "DLL_FCcrow"}),
    "eagle": ("Flies back and forth high up on the player's side of the room, through walls", {"level": "graph", "graph": {"states": [
        {"name": "start", "enter": [{"do": "gravity", "on": False}, {"do": "walls", "on": False}, {"do": "face", "to": "away"}],
         "to": [{"when": {"what": "always"}, "state": "leg"}]},
        {"name": "leg", "enter": [{"do": "turn"}], "do": [{"do": "move", "mode": "forward", "speed": 2.2}],
         "to": [{"when": {"what": "time_in_state", "op": ">", "value": 3}, "state": "leg"}]}]}},
              {"group": "enemy", "name": "Eagle (best on R. Eagle)", "imitates": "Eagle", "base": "DLL_FCaltair"}),
    "bone_pillar": ("Stays put and spits two fireballs at a player within 192 px (needs Origins installed)", {"level": "rules", "rules": {
        "setup": [{"do": "move", "mode": "stop"}],
        "rules": [{"when": {"what": "player_distance", "op": "<", "value": 192}, "every": 2.5, "chance": 100,
                   "do": [{"do": "face", "to": "player"}, {"do": "shoot", "name": "fireball", "speed": 2, "angle": 0}, {"do": "wait", "value": 0.4},
                          {"do": "shoot", "name": "fireball", "speed": 2, "angle": 0}]}]}},
                    {"group": "enemy", "name": "Bone Pillar (best on R. Dragon Cannon)", "imitates": "Bone Pillar", "base": "DLL_FCbonep", "needs": "Origins"}),
    "bone_dragon": ("Hangs in place facing the player and breathes fireballs at them within 208 px (needs Origins installed)", {"level": "rules", "rules": {
        "setup": [{"do": "gravity", "on": False}, {"do": "move", "mode": "hover"}],
        "rules": [{"when": {"what": "always"}, "do": [{"do": "face", "to": "player"}]},
                  {"when": {"what": "player_distance", "op": "<", "value": 208}, "every": 3, "chance": 100,
                   "do": [{"do": "shoot", "name": "fireball", "speed": 2.5, "angle": 0}, {"do": "wait", "value": 0.3},
                          {"do": "shoot", "name": "fireball", "speed": 2.5, "angle": -15}]}]}},
                    {"group": "enemy", "name": "Bone Dragon (best on R. Skele-Dragon)", "imitates": "Bone Dragon", "base": "DLL_FCwhitedra", "needs": "Origins"}),
    "merman": ("Leaps up high, then walks at the player and spits fireballs (needs Origins installed)", {"level": "graph", "graph": {"states": [
        {"name": "leap", "enter": [{"do": "walls", "on": True}, {"do": "gravity", "on": True}, {"do": "face", "to": "player"}, {"do": "jump", "value": 96},
                                   {"do": "wait", "value": 0.4}],
         "to": [{"when": {"what": "on_ground", "op": "==", "value": 1}, "state": "walk"}]},
        {"name": "walk", "do": [{"do": "move", "mode": "toward", "speed": 0.8}],
         "every": [{"seconds": 3, "chance": 70, "do": [{"do": "move", "mode": "stop"}, {"do": "face", "to": "player"}, {"do": "wait", "value": 0.3},
                                                       {"do": "shoot", "name": "fireball", "speed": 2, "angle": 0}, {"do": "wait", "value": 0.4}]}]}]}},
               {"group": "enemy", "name": "Merman (best on R. Fish Man)", "imitates": "Merman", "base": "DLL_FCfishman", "needs": "Origins"}),
    "warg": ("Prowls, then charges at a player within 256 px and pounces when close", {"level": "graph", "graph": {"states": [
        {"name": "prowl", "do": [{"do": "move", "mode": "patrol", "speed": 0.8}],
         "to": [{"when": {"what": "player_distance", "op": "<", "value": 256}, "state": "charge"}]},
        {"name": "charge", "do": [{"do": "move", "mode": "toward", "speed": 2}],
         "to": [{"when": {"what": "player_distance", "op": "<", "value": 80}, "state": "pounce"},
                {"when": {"what": "player_distance", "op": ">", "value": 400}, "state": "prowl"}]},
        {"name": "pounce", "enter": [{"do": "face", "to": "player"}, {"do": "move", "mode": "forward", "speed": 2.5}, {"do": "jump", "value": 40},
                                     {"do": "wait", "value": 0.3}],
         "to": [{"when": {"what": "on_ground", "op": "==", "value": 1}, "state": "recover"}]},
        {"name": "recover", "enter": [{"do": "move", "mode": "stop"}, {"do": "wait", "value": 0.6}],
         "to": [{"when": {"what": "always"}, "state": "charge"}]}]}},
             {"group": "enemy", "name": "Warg (best on Warg)", "imitates": "Warg", "base": "DLL_PSanfauglir"}),
    "slogra": ("Stalks the player, lunges with its spear, then hops back", {"level": "graph", "graph": {"states": [
        {"name": "stalk", "do": [{"do": "move", "mode": "toward", "speed": 1}],
         "to": [{"when": {"what": "player_distance", "op": "<", "value": 72}, "state": "lunge"}]},
        {"name": "lunge", "enter": [{"do": "face", "to": "player"}, {"do": "move", "mode": "forward", "speed": 3}, {"do": "wait", "value": 0.3}],
         "to": [{"when": {"what": "always"}, "state": "hop_back"}]},
        {"name": "hop_back", "enter": [{"do": "move", "mode": "away", "speed": 2}, {"do": "jump", "value": 24}, {"do": "wait", "value": 0.5},
                                       {"do": "move", "mode": "stop"}, {"do": "face", "to": "player"}, {"do": "wait", "value": 0.4}],
         "to": [{"when": {"what": "always"}, "state": "stalk"}]}]}},
               {"group": "enemy", "name": "Slogra (best on Slogra)", "imitates": "Slogra", "base": "DLL_PSberrigan"}),
    "gaibon": ("Flies after the player, spits fireballs down at them, then dives and flies back up (needs Origins installed)", {"level": "graph", "graph": {"states": [
        {"name": "glide", "enter": [{"do": "gravity", "on": False}, {"do": "walls", "on": False}, {"do": "move", "mode": "hover"}],
         "do": [{"do": "move", "mode": "toward", "speed": 1.2}],
         "every": [{"seconds": 2, "chance": 100, "do": [{"do": "face", "to": "player"}, {"do": "shoot", "name": "fireball", "speed": 2.5, "angle": -20}]}],
         "to": [{"when": {"what": "time_in_state", "op": ">", "value": 4}, "state": "dive"}]},
        {"name": "dive", "enter": [{"do": "face", "to": "player"}], "do": [{"do": "move", "mode": "fly", "speed": 3}],
         "to": [{"when": {"what": "time_in_state", "op": ">", "value": 0.8}, "state": "climb"}]},
        {"name": "climb", "do": [{"do": "move", "mode": "home", "speed": 2}],
         "to": [{"when": {"what": "home_distance", "op": "<", "value": 16}, "state": "glide"},
                {"when": {"what": "time_in_state", "op": ">", "value": 2.5}, "state": "glide"}]}]}},
               {"group": "enemy", "name": "Gaibon (best on Gaibon)", "imitates": "Gaibon", "base": "DLL_PSgaibon", "needs": "Origins"}),
    "ukoback": ("Floats after the player and tosses fireballs down at them (needs Origins installed)", {"level": "rules", "rules": {
        "setup": [{"do": "gravity", "on": False}, {"do": "walls", "on": False}, {"do": "move", "mode": "hover"}],
        "rules": [{"when": {"what": "player_distance", "op": "<", "value": 300}, "do": [{"do": "move", "mode": "toward", "speed": 0.8}]},
                  {"when": {"what": "player_distance", "op": "<", "value": 60}, "do": [{"do": "move", "mode": "hover"}]},
                  {"when": {"what": "player_distance", "op": ">=", "value": 300}, "do": [{"do": "move", "mode": "hover"}]},
                  {"when": {"what": "player_distance", "op": "<", "value": 300}, "every": 2.5, "chance": 80,
                   "do": [{"do": "face", "to": "player"}, {"do": "shoot", "name": "fireball", "speed": 2, "angle": -30}]}]}},
                {"group": "enemy", "name": "Ukoback (best on Ukoback)", "imitates": "Ukoback", "base": "DLL_PSukobach", "needs": "Origins"}),

    # ---- like official bosses (two phases: below half HP they get faster)
    "giant_bat": ("Flutters after the player, spits fireballs and swoops at them; faster, with two fireballs, below half HP (needs Origins installed)", {"level": "graph", "graph": {"states": [
        {"name": "flutter", "enter": [{"do": "gravity", "on": False}, {"do": "walls", "on": False}, {"do": "move", "mode": "hover"}],
         "do": [{"do": "move", "mode": "toward", "speed": 1.2}],
         "every": [{"seconds": 2.5, "chance": 60, "do": [{"do": "face", "to": "player"}, {"do": "shoot", "name": "fireball", "speed": 2.5, "angle": -30}]}],
         "to": [{"when": {"what": "hp_percent", "op": "<", "value": 50}, "state": "rage"},
                {"when": {"what": "time_in_state", "op": ">", "value": 3}, "state": "swoop"}]},
        {"name": "swoop", "do": [{"do": "move", "mode": "fly", "speed": 3}],
         "to": [{"when": {"what": "time_in_state", "op": ">", "value": 0.9}, "state": "rise"}]},
        {"name": "rise", "do": [{"do": "move", "mode": "home", "speed": 2}],
         "to": [{"when": {"what": "home_distance", "op": "<", "value": 16}, "state": "flutter"},
                {"when": {"what": "time_in_state", "op": ">", "value": 2}, "state": "flutter"}]},
        {"name": "rage", "enter": [{"do": "move", "mode": "hover"}],
         "do": [{"do": "move", "mode": "toward", "speed": 2}],
         "every": [{"seconds": 1.5, "chance": 80, "do": [{"do": "face", "to": "player"}, {"do": "shoot", "name": "fireball", "speed": 3, "angle": -30},
                                                         {"do": "shoot", "name": "fireball", "speed": 3, "angle": -10}]}],
         "to": [{"when": {"what": "time_in_state", "op": ">", "value": 2}, "state": "rage_swoop"}]},
        {"name": "rage_swoop", "do": [{"do": "move", "mode": "fly", "speed": 4}],
         "to": [{"when": {"what": "time_in_state", "op": ">", "value": 0.8}, "state": "rage_rise"}]},
        {"name": "rage_rise", "do": [{"do": "move", "mode": "home", "speed": 3}],
         "to": [{"when": {"what": "home_distance", "op": "<", "value": 16}, "state": "rage"},
                {"when": {"what": "time_in_state", "op": ">", "value": 1.5}, "state": "rage"}]}]}},
                  {"group": "boss", "name": "Giant Bat (best on R. Phantom Bat)", "imitates": "Giant Bat", "base": "DLL_FCbigbat", "needs": "Origins"}),
    "dracula": ("A simple lookalike, not his real AI (that is the copy \"R. The Count\" of the official AIs): stands his ground and fires three fireballs at once; below half HP he leaps about and adds a wave of flame (needs Origins installed)", {"level": "graph", "graph": {"states": [
        {"name": "stand", "enter": [{"do": "walls", "on": True}, {"do": "gravity", "on": True}, {"do": "move", "mode": "stop"}],
         "do": [{"do": "face", "to": "player"}],
         "every": [{"seconds": 3, "chance": 100, "do": [{"do": "shoot", "name": "dracula fire", "speed": 2.5, "angle": 15},
                                                       {"do": "shoot", "name": "dracula fire", "speed": 2.5, "angle": 0},
                                                       {"do": "shoot", "name": "dracula fire", "speed": 2.5, "angle": -15}]}],
         "to": [{"when": {"what": "hp_percent", "op": "<", "value": 50}, "state": "fury"}]},
        {"name": "fury", "enter": [{"do": "move", "mode": "stop"}, {"do": "wait", "value": 1}],
         "do": [{"do": "face", "to": "player"}],
         "every": [{"seconds": 2, "chance": 100, "do": [{"do": "shoot", "name": "dracula fire", "speed": 3, "angle": 15},
                                                       {"do": "shoot", "name": "dracula fire", "speed": 3, "angle": 0},
                                                       {"do": "shoot", "name": "dracula fire", "speed": 3, "angle": -15}]},
                   {"seconds": 3.5, "chance": 100, "do": [{"do": "move", "mode": "toward", "speed": 2}, {"do": "jump", "value": 80}, {"do": "wait", "value": 0.8},
                                                         {"do": "move", "mode": "stop"}, {"do": "shoot", "name": "dracula wave", "speed": 3, "angle": 0}]}]}]}},
                {"group": "boss", "name": "Dracula-like, simple (best on R. The Count)", "imitates": "Dracula", "base": "DLL_FcDracula", "needs": "Origins"}),
    "reaper": ("Floats after the player through walls and dashes at them; faster below half HP", {"level": "graph", "graph": {"states": [
        {"name": "drift", "enter": [{"do": "gravity", "on": False}, {"do": "walls", "on": False}],
         "do": [{"do": "move", "mode": "fly", "speed": 0.8}],
         "to": [{"when": {"what": "hp_percent", "op": "<", "value": 50}, "state": "fury"},
                {"when": {"what": "time_in_state", "op": ">", "value": 3}, "state": "aim"}]},
        {"name": "aim", "enter": [{"do": "move", "mode": "hover"}, {"do": "face", "to": "player"}, {"do": "wait", "value": 0.5}],
         "to": [{"when": {"what": "always"}, "state": "dash"}]},
        {"name": "dash", "do": [{"do": "move", "mode": "fly", "speed": 4}],
         "to": [{"when": {"what": "time_in_state", "op": ">", "value": 0.6}, "state": "drift"}]},
        {"name": "fury", "do": [{"do": "move", "mode": "fly", "speed": 1.5}],
         "to": [{"when": {"what": "time_in_state", "op": ">", "value": 1.5}, "state": "fury_aim"}]},
        {"name": "fury_aim", "enter": [{"do": "move", "mode": "hover"}, {"do": "face", "to": "player"}, {"do": "wait", "value": 0.3}],
         "to": [{"when": {"what": "always"}, "state": "fury_dash"}]},
        {"name": "fury_dash", "do": [{"do": "move", "mode": "fly", "speed": 5}],
         "to": [{"when": {"what": "time_in_state", "op": ">", "value": 0.6}, "state": "fury"}]}]}},
               {"group": "boss", "name": "Grim Reaper (best on R. Grim Reaper)", "imitates": "Death", "base": "DLL_FCdeath"}),
    "creature": ("Lumbers toward the player, leaps at them when close or at a wall, and stomps", {"level": "graph", "graph": {"states": [
        {"name": "lumber", "do": [{"do": "move", "mode": "toward", "speed": 0.8}],
         "to": [{"when": {"what": "player_distance", "op": "<", "value": 100}, "state": "leap"},
                {"when": {"what": "wall_ahead", "op": "==", "value": 1}, "state": "leap"}]},
        {"name": "leap", "enter": [{"do": "face", "to": "player"}, {"do": "move", "mode": "forward", "speed": 2}, {"do": "jump", "value": 56},
                                   {"do": "wait", "value": 0.3}],
         "to": [{"when": {"what": "on_ground", "op": "==", "value": 1}, "state": "stomp"}]},
        {"name": "stomp", "enter": [{"do": "move", "mode": "stop"}, {"do": "wait", "value": 1.2}],
         "to": [{"when": {"what": "always"}, "state": "lumber"}]}]}},
                 {"group": "boss", "name": "The Creature (best on R. The Creature)", "imitates": "Frankenstein's Creature", "base": "DLL_FCfranc"}),
    "legion": ("Hovers and sends bodies, fire and lasers at players, more often below half HP (needs The One Who is Many installed)", {"level": "graph", "graph": {"states": [
        {"name": "loom", "enter": [{"do": "gravity", "on": False}, {"do": "walls", "on": False}, {"do": "move", "mode": "hover"}],
         "do": [{"do": "face", "to": "player"}, {"do": "move", "mode": "toward", "speed": 0.3}],
         "every": [{"seconds": 3, "chance": 100, "do": [{"do": "shoot", "name": "legion body", "speed": 1.5, "angle": -20}]},
                   {"seconds": 4, "chance": 70, "do": [{"do": "shoot", "name": "legion fire", "speed": 2.5, "angle": 0}]},
                   {"seconds": 7, "chance": 60, "do": [{"do": "move", "mode": "hover"}, {"do": "wait", "value": 0.5},
                                                      {"do": "shoot", "name": "legion laser", "speed": 4, "angle": 0}, {"do": "wait", "value": 0.5}]}],
         "to": [{"when": {"what": "hp_percent", "op": "<", "value": 50}, "state": "rage"}]},
        {"name": "rage", "do": [{"do": "face", "to": "player"}, {"do": "move", "mode": "toward", "speed": 0.6}],
         "every": [{"seconds": 1.8, "chance": 100, "do": [{"do": "shoot", "name": "legion body", "speed": 2, "angle": -20},
                                                         {"do": "shoot", "name": "legion body", "speed": 2, "angle": 20}]},
                   {"seconds": 2.5, "chance": 80, "do": [{"do": "shoot", "name": "legion fire", "speed": 3, "angle": 0}]},
                   {"seconds": 4.5, "chance": 70, "do": [{"do": "move", "mode": "hover"}, {"do": "wait", "value": 0.4},
                                                        {"do": "shoot", "name": "legion laser", "speed": 4, "angle": 0}, {"do": "wait", "value": 0.4}]}]}]}},
               {"group": "boss", "name": "Legion (best on Legion)", "imitates": "Legion", "base": "DLL_Region", "needs": "The One Who is Many"}),
    "fly_lord": ("Hangs in the air facing the player and keeps sending fly swarms, two at a time below half HP (needs Lord of Flies installed)", {"level": "graph", "graph": {"states": [
        {"name": "loom", "enter": [{"do": "gravity", "on": False}, {"do": "walls", "on": False}, {"do": "move", "mode": "hover"}],
         "do": [{"do": "face", "to": "player"}],
         "every": [{"seconds": 4, "chance": 100, "do": [{"do": "shoot", "name": "fly swarm", "speed": 2, "angle": 0}]}],
         "to": [{"when": {"what": "hp_percent", "op": "<", "value": 50}, "state": "swarm"}]},
        {"name": "swarm", "do": [{"do": "face", "to": "player"}],
         "every": [{"seconds": 2, "chance": 100, "do": [{"do": "shoot", "name": "fly swarm", "speed": 2.5, "angle": 20},
                                                       {"do": "shoot", "name": "fly swarm", "speed": 2.5, "angle": -20}]}]}]}},
                 {"group": "boss", "name": "Beelzebub (best on Beelzebub)", "imitates": "Beelzebub", "base": "DLL_PsBeel", "needs": "Lord of Flies"}),
}


# ------------------------------------------------------------------------------------------------ reference VM
FPS = 60
OPS_PER_FRAME = 2000   # a state that loops without waiting is stopped here for the frame (and goes on next frame)
# Shots per enemy (each one is a heap object in the game): at most SHOTS_PER_FRAME in one frame (Dracula's three-way
# spread is the most a preset fires at once) and SHOTS_PER_SECOND in any FPS frames in a row; a shoot over either cap
# is dropped (its values are still taken) and the AI goes on. hodai_vm.h kShotsPerFrame / kShotsPerSecond: the same.
SHOTS_PER_FRAME = 3
SHOTS_PER_SECOND = 8


def load(blob):
    """Bytecode blob -> {"states": [start], "nvars", "neverys", "strings", "code"}."""
    if blob[:4] != MAGIC or blob[4] not in (FORMAT, FORMAT2):
        raise ScriptError("not AI bytecode of this version")
    nstates, nvars, neverys = blob[5], blob[6], blob[7]
    p = 8
    starts = list(struct.unpack_from(">%dH" % nstates, blob, p))
    p += 2 * nstates
    strings = []
    for _ in range(blob[p]):
        n = blob[p + 1]
        strings.append(blob[p + 2:p + 2 + n].decode("ascii", "replace"))
        p += 1 + n
    p += 1
    clen = struct.unpack_from(">H", blob, p)[0]
    return {"states": starts, "nvars": nvars, "neverys": neverys, "strings": strings, "code": blob[p + 2:p + 2 + clen]}


class Vm:
    """One enemy's AI. Each frame: step(host). The host is the enemy in the game (the C++ engine) or a simulation; it
    answers sensors and carries out actions (SimHost shows the interface). This is the specification the C++ engine
    (tools/enemyai) follows."""

    def __init__(self, blob):
        self.p = load(blob)
        self.vars = [0.0] * self.p["nvars"]
        self.time = 0.0
        self.frame = 0
        self.frames60 = 0.0   # (the 60 FPS frames of those thinks)
        self.shot_frames = []   # (the frames of the last SHOTS_PER_SECOND shots, oldest first; kept across states)
        self.enter(0)

    def enter(self, s):
        self.state, self.pc, self.stack = s, self.p["states"][s], []
        self.entered, self.wait_until = self.time, 0.0
        self.last = [-1e9] * self.p["neverys"]   # (an "every" block is due at once when its state is entered)

    def at60(self):
        return int(self.frames60 + 1e-6)

    def shot_allowed(self, shots):
        """The shot caps, as hodai_vm.h: shots = the ones fired this frame so far. True: this one is fired (counted)."""
        if shots >= SHOTS_PER_FRAME:
            return False
        if len(self.shot_frames) >= SHOTS_PER_SECOND and self.at60() - self.shot_frames[0] < FPS:
            return False
        self.shot_frames = (self.shot_frames + [self.at60()])[-SHOTS_PER_SECOND:]
        return True

    def step(self, host, steps=1.0):
        """steps: the 60 FPS frames this think is worth (hodai_vm.h frame_steps; 1 at the game's own rate)."""
        self.frame += 1
        self.frames60 += steps
        self.time += steps / FPS
        host.time_in_state = self.time - self.entered
        if self.time < self.wait_until:
            return
        code, ops, shots = self.p["code"], 0, 0
        pop = self.stack.pop
        while ops < OPS_PER_FRAME:
            ops += 1
            op = OPS[code[self.pc]]
            self.pc += 1
            if op == "NUM":
                self.stack.append(struct.unpack_from(">f", code, self.pc)[0])
                self.pc += 4
            elif op == "VAR":
                self.stack.append(self.vars[code[self.pc]])
                self.pc += 1
            elif op == "SETVAR":
                self.vars[code[self.pc]] = pop()
                self.pc += 1
            elif op == "SENSOR":
                self.stack.append(float(host.sensor(code[self.pc])))
                self.pc += 1
            elif op == "FUNC":
                name = list(FUNC_IDS)[code[self.pc]]
                self.pc += 1
                if name == "chance":   # (random numbers come from the host, as in the engine)
                    self.stack.append(1.0 if host.random01() * 100 < pop() else 0.0)
                elif name == "random":
                    b, a = pop(), pop()
                    self.stack.append(a + (b - a) * host.random01())
                elif name == "abs":
                    self.stack.append(abs(pop()))
                elif name in FORMAT2_FUNCTIONS:
                    self.stack.append(_func2(name, pop, host))
                else:
                    b, a = pop(), pop()   # (as hodai_vm.h: a < b ? a : b, so NaN gives the same result there and here)
                    self.stack.append((a if a < b else b) if name == "min" else (a if a > b else b))
            elif op == "BIN":
                o = BINOPS[code[self.pc]]
                self.pc += 1
                b, a = pop(), pop()
                self.stack.append(_bin(o, a, b))
            elif op == "NOT":
                self.stack.append(0.0 if pop() else 1.0)
            elif op == "NEG":
                self.stack.append(-pop())
            elif op in ("JMP", "JZ"):
                t = struct.unpack_from(">H", code, self.pc)[0]
                self.pc += 2
                if op == "JMP" or not pop():
                    self.pc = t
            elif op == "GOTO":
                self.enter(struct.unpack_from(">H", code, self.pc)[0])
                return   # (the new state starts next frame)
            elif op == "WAIT":
                self.wait_until = self.time + max(0.0, pop())
                return
            elif op == "EVERY":
                slot = code[self.pc]
                self.pc += 1
                period = pop()
                due = self.time - self.last[slot] >= period
                if due:
                    self.last[slot] = self.time
                self.stack.append(1.0 if due else 0.0)
            elif op == "END":
                self.pc, self.stack = self.p["states"][self.state], []
                pop = self.stack.pop
                return
            elif op == "POP":
                pop()
            elif op == "MOVE":
                mode = code[self.pc]
                self.pc += 1
                host.move(mode, pop())
            elif op in ("GRAVITY", "WALLS", "FACE"):
                v = code[self.pc]
                self.pc += 1
                getattr(host, op.lower())(v)
            elif op == "TURN":
                host.turn()
            elif op in ("LEASH", "JUMP"):
                getattr(host, op.lower())(pop())
            elif op in ("ANIM", "ATTACK"):   # (as hodai_vm.h to_index: whole numbers in range, else -1)
                v = pop()
                getattr(host, op.lower())(int(v) if 0 <= v < 1e6 else -1)
            elif op == "ATTACK_OWN":   # (counted by the shot caps as a shoot is, as hodai_vm.h)
                n = code[self.pc]
                self.pc += 1
                if self.shot_allowed(shots):
                    shots += 1
                    if hasattr(host, "attack_own"):   # (a host without it: nothing, as the DLC engine)
                        host.attack_own(n)
            elif op == "SHOOT":
                name = self.p["strings"][code[self.pc]]
                self.pc += 1
                angle, speed = pop(), pop()
                if self.shot_allowed(shots):   # (over a cap: dropped, the AI goes on)
                    shots += 1
                    host.shoot(name, speed, angle)
            elif op == "SPAWN":
                name = self.p["strings"][code[self.pc]]
                self.pc += 1
                dy, dx = pop(), pop()
                host.spawn(name, dx, dy)
            elif op == "SAY":
                host.say(self.p["strings"][code[self.pc]])
                self.pc += 1
            elif op == "EXT":   # (as hodai_vm.h: the first argument pushed first; a host without ext answers 0)
                i, n = code[self.pc], code[self.pc + 1]
                self.pc += 2
                args = [pop() for _ in range(n)][::-1]
                r = host.ext(i, args) if hasattr(host, "ext") else 0.0
                self.stack.append(float(r) if isinstance(r, (int, float)) and math.isfinite(r) else 0.0)
            else:
                raise ScriptError("bad opcode %d" % code[self.pc - 1])


def _func2(name, pop, host):
    """The format-2 functions, as hodai_vm.h (degrees; sqrt of a negative 0; atan2(0, 0) 0)."""
    if name in ("atan2", "randint"):
        b, a = pop(), pop()
        if name == "atan2":   # atan2(y, x)
            return 0.0 if a == 0 and b == 0 else math.degrees(math.atan2(a, b))
        return float(math.floor(a + (b - a) * host.random01())) if b > a else float(math.floor(a))
    a = pop()
    if name == "sin":
        return math.sin(math.radians(a))
    if name == "cos":
        return math.cos(math.radians(a))
    if name == "sqrt":
        return math.sqrt(a) if a > 0 else 0.0
    if name == "floor":
        return float(math.floor(a))
    if name == "round":
        return float(math.floor(a + 0.5))
    return 1.0 if a > 0 else -1.0 if a < 0 else 0.0   # sign


EXT_NAMES = {v[0]: k for k, v in EXT.items()}


def _bin(o, a, b):
    if o == "+":
        return a + b
    if o == "-":
        return a - b
    if o == "*":
        return a * b
    if o == "/":
        return a / b if b else 0.0
    if o == "%":
        return a % b if b else 0.0
    return 1.0 if {"<": a < b, "<=": a <= b, ">": a > b, ">=": a >= b, "==": a == b, "!=": a != b}[o] else 0.0


SENSOR_NAMES = list(SENSOR_IDS)


def _fin(v):
    """A preview value the page can read (JSON has no inf or NaN): finite, else 0."""
    return v if math.isfinite(v) else 0.0


# The game's movement rules both engines follow (tools/enemyai/hodai_game.h, review rounds 38-39): its step moves an
# enemy at most 8 * dt * 59.94 px (sub_82241F10: about 8 px a frame, STEP_CAP px/s), the (vx, vy) step capped as a whole;
# its gravity (sub_82243EA8, airborne frames only) adds k * 600 * dt + k * 0.5 * 0.8 * t^2 to vy (0.8 the float at
# 0x821C497C), t the air time, k the enemy's gravity scale (+232: 1 for most, customenemies.BASE_GAME_GRAVITY); a jump's
# frame is still grounded (no gravity). frank's step is its own, without the cap (customenemies.BASE_GAME_NO_STEP_CAP:
# its vt+0x74 is sub_82316CC8): no cap on its speed or in its jump (step_cap None below).
STEP_CAP = 8 * 59.94           # px/s (move speeds are clamped to STEP_CAP / 60 px a frame, as the engines do)
GRAVITY = 600.0                # px/s^2
GRAVITY_T2 = 0.5 * 0.8         # (k = 1; GRAVITY_T2_IMAGE is where the 0.8 is in the game)
GRAVITY_T2_IMAGE = 0x821C497C  # (the float 0.8 sub_82243EA8 loads for its t^2 term; the tests read it from the image)
JUMP_SPEED_MAX = 3000.0        # px/s: the most the engines write (their kMaxSpeed)
JUMP_MAX = 1700.0              # px: the highest jump (JUMP_SPEED_MAX reaches it at k <= 1, at any horizontal speed)


def jump_peak(v, k=1.0, vx=0.0, step_cap=STEP_CAP):
    """The peak (px) of a jump with upward speed v (px/s) under the game's gravity (scale k) and step cap, moving sideways
    at vx px/s all the while (hodai_game.h: the (vx, vy) step is capped as a whole). step_cap None: no cap (frank)."""
    cap = math.inf if step_cap is None else step_cap / FPS
    vy, y, t, peak, sx = -v, 0.0, 0.0, 0.0, abs(vx) / FPS
    for f in range(4000):
        if f:
            t += 1.0 / FPS
            vy += k * GRAVITY / FPS + k * GRAVITY_T2 * t * t
        if vy >= 0:
            break
        s, n = vy / FPS, math.hypot(sx, vy / FPS)
        y += s * cap / n if n > cap else s
        peak = min(peak, y)
    return -peak


def gravity_k_of(k):
    """A gravity scale as the engines take it (hodai_game.h gravity_k): 0 < k <= 16, else 1."""
    try:
        k = float(k)
    except (TypeError, ValueError, OverflowError):
        return 1.0
    return k if math.isfinite(k) and 0 < k <= 16 else 1.0


def jump_speed(h, k=1.0, vx=0.0, step_cap=STEP_CAP):
    """The upward speed (px/s) for which `jump h` rises h px in the game (hodai_game.h jump_speed: the same bisection;
    h at most JUMP_MAX, the speed at most JUMP_SPEED_MAX; step_cap None: without the cap, frank)."""
    if not h > 0:
        return 0.0
    h, k = min(h, JUMP_MAX), gravity_k_of(k)
    vx = abs(vx) if math.isfinite(vx) else 0.0
    if jump_peak(JUMP_SPEED_MAX, k, vx, step_cap) <= h:
        return JUMP_SPEED_MAX
    lo, hi = 0.0, 512.0
    while jump_peak(hi, k, vx, step_cap) < h and hi < JUMP_SPEED_MAX:
        hi *= 2
    hi = min(hi, JUMP_SPEED_MAX)
    for _ in range(48):
        mid = (lo + hi) / 2
        if jump_peak(mid, k, vx, step_cap) < h:
            lo = mid
        else:
            hi = mid
    return hi


MAX_LIFTS = 4      # (hodai_engine.cpp kMaxLifts: 8 px moves a flyer's "walls on" may make to get its box out)
RETRY_FRAMES = 8   # (kRetryFrames: frames between two box checks while the box cannot come yet)
JUMP_KEEP_FRAMES = 30   # (kJumpKeepFrames: a jump kept while the box check runs is dropped when older, 0.5 s)


class SimHost:
    """A simple world for trying an AI without the game: a flat floor (y = 0 is the floor, up is negative), walls at
    x = 0 and x = width, one player standing at player_x. The game's engine answers the same questions about the
    real enemy and stage. As in the game (review rounds 38-40): the step is at most about 8 px a frame (the (vx, vy)
    step as a whole; no cap for frank: step_cap), gravity is the game's (600 px/s^2 and its t^2 term, times the enemy's
    gravity scale; the engines' own gravity while walls are off follows the same rule),
    `jump H` rises H px (with the horizontal speed the move ends that frame with), a body with a box stops where its side is 1 px from a wall
    and wall_ahead is 2 px past its half width (half_width), home is where it starts, a looped animation (loops) ends a
    cycle every 0.5 s. Not modelled: ledges, slopes and platforms (the floor is flat: ledge_ahead is 0), animation lengths
    (0.5 s each), the shot's start point.

    With a room (room=: a dict of hodlib/aiscenarios.build) the world is that room's cells instead, with the game's
    collision (aiscenarios: sub_82243EA8's step, the engines' wall_ahead / ledge_ahead, on_ground from the feet points):
    platforms, slopes, pits and walls; x, y are the room's px (y down) and the enemy's position its sprite pivot, its
    body the box `box` (l, t, r, b from the pivot). The player stands where the room puts it and the sensors aim at its
    body box's centre (player_box: a character's box, aiscenarios.CHARACTERS), as the game's target point.
    Animations (both worlds): anim_lengths {N: frames at 60 a second} makes anim_done follow each animation's real
    length (0.5 s for one not listed); start_anim: the animation playing when it starts (looped unless start_loop is
    False); keep_loop: `anim N` keeps the loop setting playing now when `loops` doesn't list N (as both engines: the
    sprite's / the part's own mode), and `attack N` too when attack_keeps (the DLC engine plays an attack as anim).
    Without these, as before: one-shots of 0.5 s and anim_done true until something plays."""

    def __init__(self, width=1200.0, x=600.0, player_x=200.0, flyer=False, box_check=True, no_collision=False,
                 half_width=8, loops=None, gravity_k=1.0, step_cap=True, room=None, y=None, box=None,
                 player_box=None, anim_lengths=None, start_anim=None, start_loop=True, keep_loop=False,
                 attack_keeps=False, face=None, attack_own=None, exe=False, hard_mode=False, anim_keys=None):
        """attack_own: the base's own attacks as attack_own_preview gives them ({N: {"anim", "loop", "release",
        "projectile"}}; None: `attack own` plays nothing, as on a base without one): `attack own N` plays the attack's
        animation and adds the event ("attack_own", N, release frames or None, projectile name) for the preview's
        marker (the game's own code makes the real projectile; its path is not modelled).
        flyer: a base without a box of its own (enemyclone.flies_alone): it flies and passes through walls until the
        AI says "walls on", which gives it a body box (as the engine asks the game for one): then walls and the floor
        stop it, and "gravity on" and "jump" work for it too. "walls off" takes the box away again (it flies). As in
        the engine, the box comes after the box check (see _lift_step): one probe answer a frame, the enemy held still
        meanwhile; feet 16 px or more inside the floor with the head free -> 8 px up (at most 4 times); the head inside
        too, or a point in a wall -> no box yet, the check again 8 frames later (it flies on meanwhile); a jump said
        while it waits is done the frame after the box came, unless it is older than JUMP_KEEP_FRAMES frames by then.
        box_check False: the box at once, unchecked (as the engine gives it to Dracula beside his own AI, whose probe
        is his own).
        no_collision: a base-game class without collision of its own (customenemies.BASE_GAME_NO_COLLISION), as the
        HoD proxy's engine runs it: it flies, and "walls", "gravity" and "jump" do nothing (no body box ever); patrol
        still turns at walls (the game answers its wall probes).
        half_width: the body's half width as the game's points have it (at most 25: enemyclone.WALK_BOX / FLY_BOX); a
        body with a box rests with its side 1 px from a wall, and wall_ahead looks 2 px past its side.
        loops: {animation: 1 looped / 0 one-shot} as the enemy's own code plays them, when known (the base-game classes
        of "only my AI"); others play once.
        gravity_k: the enemy's gravity scale (the game multiplies its gravity by it: customenemies.effective_gravity,
        its base class's own (BASE_GAME_GRAVITY; 1 for the others and for cloned DLC enemies) times its own Gravity).
        step_cap: False for a base whose step has no cap (customenemies.BASE_GAME_NO_STEP_CAP, frank): its speed is
        clamped to the engines' most (50 px a frame) only, and its jump solved without the cap.
        exe: a base-game class (the HoD proxy's engine): with its walls off, on_ground (the sensor, jump and `attack
        own`'s airborne refusal) is also 0 while it moves vertically, as hodai_exe.h ExeHost::on_ground."""
        self.k = gravity_k_of(gravity_k)
        self.exe = bool(exe)
        self.hard = bool(hard_mode)
        self.vel = (0.0, 0.0)   # (velocity VX, VY: the setting)
        self.pic = {}           # (the picture's settings of EXT: offset, opacity, rotate, scale, shown, harmless)
        self.cap = STEP_CAP if step_cap else None   # (px/s; None: no cap)
        self.fall_t = 0.0   # (the air time of the engines' own gravity while walls are off)
        self.walls0 = None  # (the walls as this think found them, once it said walls: _standing)
        self.jumped = 0.0   # (a jump of this frame: its speed is worked out in physics, with the final vx)
        self.no_collision = bool(no_collision)
        try:
            hw = int(half_width)
        except (TypeError, ValueError, OverflowError):
            hw = 8
        self.hw = min(max(hw, 0), 25)
        self.loops = {int(k): int(v) for k, v in (loops or {}).items()}
        self.anim_loop, self.air_t = False, 0.0
        flyer = flyer or self.no_collision
        self.flyer = bool(flyer)
        self.box_check = bool(box_check)
        self.width, self.x, self.y, self.vx, self.vy = width, x, (-60.0 if flyer else 0.0), 0.0, 0.0
        self.home = (x, 0.0)
        self.player = [player_x, 0.0]
        # (walls_on: as the AI last said, on at the start; the game answers a flyer's wall probes too, so patrol turns
        # at walls even without a box)
        self.mode, self.speed, self.gravity_on, self.walls_on, self.leash_r, self.face_dir = 0, 0.0, not flyer, True, 0.0, -1
        # as the engine's Enemy: what the game runs for it (collision, a whole box) and the AI's gravity (None: never said)
        self.box = self.collision = not self.flyer
        self.grav_set = None
        # ("walls on" waiting for its box: the engine's box check, hodai_engine.cpp Enemy::lift and the fields after it)
        self.lift, self.lift_q, self.lift_wait, self.lifts, self.lift_dir = 0, -1, 0, 0, 0
        self.head_deep, self.boxed_now, self.head_push, self.feet_push, self.push = False, False, 0, 0, 0
        self.head_solid, self.jump_h, self.jump_age = False, 0.0, 0
        self.home = (x, self.y)
        self.hp, self.hp_max, self.time_in_state, self.anim_left = 100, 100, 0.0, 0
        self.events = []
        self.own = {}   # (attack_own: {N: its preview entry})
        # (an attack own under way, as the engine's Enemy::atk_*: {"a": its entry, "t": frames since, "anim": the
        # animation played or None}; None: none)
        self.atk = None
        for k, v in (attack_own or {}).items():
            try:
                self.own[int(k)] = dict(v)
            except (TypeError, ValueError):
                pass
        self.seed = 12345
        # animations: what plays (-1: nothing yet), its frames played, its length (None: 0.5 s)
        self.lengths = {}
        for k, v in (anim_lengths or {}).items():
            try:
                if int(v) > 0:
                    self.lengths[int(k)] = int(v)
            except (TypeError, ValueError, OverflowError):
                pass
        # (anim_keys: {animation: [(frame number, frames shown)]} from its sprite, for anim_frame; {}: 0)
        self.keys = {}
        for k, v in (anim_keys or {}).items():
            try:
                self.keys[int(k)] = [(int(f), max(1, int(d))) for f, d in v]
            except (TypeError, ValueError, OverflowError):
                pass
        self.keep_loop, self.attack_keeps = bool(keep_loop), bool(attack_keeps)
        self.cur_anim, self.anim_t, self.anim_len = -1, 0, 30
        if start_anim is not None and int(start_anim) >= 0:
            self.cur_anim = int(start_anim)
            self.anim_len = self.lengths.get(self.cur_anim, 30)
            self.anim_left = self.anim_len
            self.anim_loop = self.loops.get(self.cur_anim, 1 if start_loop else 0) == 1
        if face in (-1, 1):
            self.face_dir = face
        # the room (None: the flat world above)
        self.room = None
        self.player_box = tuple(player_box) if player_box else None
        if self.player_box and room is None:   # (flat: the player's feet on the floor at y = 0, aimed at its centre)
            l, t, r, b = self.player_box
            self.player = [player_x, -1 - b + (t + b) / 2.0]
        if room is not None:
            from . import aiscenarios
            self.A = aiscenarios
            self.room = aiscenarios.grid_of(room)
            self.width = self.room.w * aiscenarios.CELL
            self.ebox = tuple(box) if box else (-self.hw, -26, self.hw, 1)
            _, self.wpts, self.fpts = aiscenarios.box_points(*self.ebox)
            self.hw = self.wpts[0][0]
            self.y = float(y if y is not None else room["enemy"]["floor"] - self.ebox[3] - (60 if self.flyer else 0))
            self.home = (self.x, self.y)
            pb = self.player_box or (-4, -40, 4, -1)
            self.player_box = tuple(pb)
            fl = room["player"]["floor"]
            self.player_pos = (float(player_x), fl - 1.0 - pb[3])
            self.player = [float(player_x), self.player_pos[1] + (pb[1] + pb[3]) / 2.0]

    def random01(self):
        """A simple repeatable random number in [0, 1) (the same one the engine's test host uses)."""
        self.seed = (self.seed * 1103515245 + 12345) & 0x7FFFFFFF
        return self.seed / 2147483648.0

    def sensor(self, i):
        n = SENSOR_NAMES[i]
        px, py = self.player
        values = {
            "distance(player)": ((px - self.x) ** 2 + (py - self.y) ** 2) ** 0.5,
            "distance(home)": ((self.home[0] - self.x) ** 2 + (self.home[1] - self.y) ** 2) ** 0.5,
            "dx(player)": px - self.x, "dy(player)": py - self.y,
            "dx(home)": self.home[0] - self.x, "dy(home)": self.home[1] - self.y,
            "facing_player": 1 if (px - self.x) * self.face_dir > 0 else 0,
            "on_ground": 1 if self._standing() else 0,
            "wall_ahead": 1 if self._wall_ahead() else 0,
            "ledge_ahead": 1 if self._ledge_ahead() else 0, "hp": self.hp, "hp_percent": 100.0 * self.hp / self.hp_max,
            "time_in_state": self.time_in_state, "anim_done": 1 if self.anim_left <= 0 else 0, "players": 1,
        }
        return values.get(n, 0)

    def _wall_ahead(self, d=None):
        """2 px past the body's side on side d, else the side it faces (hodai_game.h: past its wall points)."""
        d = d or self.face_dir
        if self.room is not None:   # (the room: the engines' probe from the body's wall points)
            return self.A.wall_ahead(self.room, self.x, self.y, d, self.wpts, self.fpts)
        reach = self.hw + 2
        return (d < 0 and self.x - reach < 0) or (d > 0 and self.x + reach >= self.width)

    def _grounded(self):
        """The game's on-ground answer: the flat floor, or a feet point with a floor 1 px under it in the room."""
        if self.room is None:
            return self.y >= 0
        return self.A.on_ground(self.room, self.x, self.y, self.fpts)

    def _standing(self):
        """on_ground as the engine answers it: the game's (_grounded); for a base-game class (exe) whose walls are off,
        not while it moves vertically (hodai_exe.h ExeHost::on_ground: vy not 0, or its walls-off fall's timer running:
        the floor under its feet alone would find one while it falls through it, game item 142)."""
        # (and in the think whose `walls on` turned them on from off, as the engine's coll0 rule: the game's answer is
        # stale there; walls0: the walls as this think found them, None before the first walls of a think)
        if self.exe and not self.flyer and (not self.walls_on or self.walls0 is False) and \
                (self.vy != 0 or self.fall_t > 0):
            return False
        return self._grounded()

    def _ledge_ahead(self, d=None):
        """No floor ahead on side d, else the side it faces (the engines' probe): never on the flat floor; in the room hodai_game.h's rule."""
        if self.room is None:
            return False
        # (with the engine's on_ground, _standing: for walls off its rule, not the floor alone; rising only while not
        # standing, as hodai_exe.h ledge_ahead)
        st = self._standing()
        return self.A.ledge_ahead(self.room, self.x, self.y, d or self.face_dir, self.fpts, st, not st and self.vy < 0)

    def _touch(self):
        """The enemy's body box overlaps the player's (room only; 0 in the flat world)."""
        if self.room is None:
            return 0
        l, t, r, b = self.ebox
        pl, pt, pr, pb = self.player_box
        px, py = self.player_pos
        return 1 if (self.x + l <= px + pr and px + pl <= self.x + r and self.y + t <= py + pb and py + pt <= self.y + b) else 0

    def move(self, mode, speed):   # (speeds as the engines clamp them: finite, at most the game's step cap)
        cap = (self.cap if self.cap is not None else JUMP_SPEED_MAX) / FPS
        self.mode, self.speed = mode, (min(max(speed, -cap), cap) if math.isfinite(speed) else 0.0)

    def gravity(self, on):
        if self.no_collision:   # (as the proxy's engine: nothing on a class without collision of its own)
            return
        self.grav_set = bool(on)
        if not self.flyer or self.box:   # (a flyer without a box would fall through floors: "walls on" applies it)
            self.gravity_on = bool(on)

    def walls(self, on):
        if self.no_collision:   # (as the proxy's engine: nothing, it never gets a box)
            return
        if self.walls0 is None:   # (the walls as this think found them: _standing's walls-on rule)
            self.walls0 = self.walls_on
        self.walls_on = bool(on)
        if on and not self.box:   # (a flyer: the engine's box, after the lift; a walker after "walls off": its own)
            if not self.flyer or not self.box_check:
                self._box_on()
            elif not self.lift:
                self.lift, self.lifts, self.lift_dir = 1, 0, 0
                self._start_check()
        elif not on and self.lift:   # (the box was not asked for yet: the check stops, no jump kept)
            self._stop_lift()
            self.jump_h = 0.0
        elif not on and self.box:   # (as the engine: only a box goes; Dracula's own feet point stays)
            self.box = self.collision = False
            if self.flyer:   # (as the engine: a flyer falling or jumping stops there, no fall speed kept)
                self.vy = 0.0

    def _box_on(self):
        self._stop_lift()
        self.box = self.collision = True
        if self.flyer:   # (it keeps flying until the AI says "gravity on")
            self.gravity_on = self.grav_set is True

    # --- the engine's box check (hodai_engine.cpp: the comment before kQuestions, GameHost::lift_step), on the
    # preview's world: the floor (y >= 0) and the side walls (x < 0, x >= width) are solid cells (16 px; floor and wall bits
    # both, as solid blocks in the game). The preview's enemy is a point with a nominal body: feet test point at y
    # (all three feet: it has no width), head test point at y - 16, one wall point a side at (x +- 1, y - 8).
    _T, _B, _WX, _WY = -16, 0, 1, -8
    _QUESTIONS = 14   # (10 + 4 x one wall point, as the engine with a box shorter than 20 px)

    def _solid(self, x, y):
        if self.room is not None:
            return self.room.solid(x, y)
        return y >= 0 or x < 0 or x >= self.width

    def _question(self, q):
        """(dx, dy) of question q (as the engine's question(q, push), for the nominal body)."""
        T, B, p = self._T, self._B, self.push
        if q < 6:
            return [(0, T), (0, T + 16), (0, B), (0, B - 16),
                    (0, T + p) if p < 0 else (0, B + p), (0, T + p + 16) if p < 0 else (0, B + p - 16)][q]
        if q < 10:
            return (0, B + p - (16 if q % 2 == 0 else 0))
        side = -1 if ((q - 10) // 2) % 2 else 1
        return (side * self._WX - (side * 16 if q % 2 else 0), self._WY + p)

    def _start_check(self):
        self.head_solid, self.head_deep, self.head_push, self.feet_push, self.push = False, False, 0, 0, 0
        self.lift_q = 0

    def _stop_lift(self):
        self.lift = self.lifts = self.lift_dir = self.lift_wait = 0
        self.lift_q = -1

    def _wait_retry(self):
        self.lift_q, self.lift_wait, self.lift_dir = -1, RETRY_FRAMES, 0

    def _lift_move(self, d):
        if self.lifts >= MAX_LIFTS or self.lift_dir == -d:
            return self._wait_retry()
        self.y -= 8.0 * d
        self.lifts += 1
        self.lift_dir = d
        self._start_check()

    def _lift_step(self):
        """One frame of the engine's box check (GameHost::lift_step), at the end of the frame (the engine reads the
        probe's answer at the start of the next one): the answer to the question out, then the next question, an 8 px
        move, the box, or a retry RETRY_FRAMES later."""
        self.boxed_now = False
        if self.jump_h > 0:   # (as the engine: a kept jump too old is dropped, the AI has moved on)
            self.jump_age += 1
            if self.jump_age > JUMP_KEEP_FRAMES:
                self.jump_h = 0.0
        if not self.lift:
            if self.jump_h > 0:   # (a jump said while it waited: now, the frame after the box came, if it is still on)
                h, self.jump_h = self.jump_h, 0.0
                if self.box:
                    self.jump(h)
            return
        if self.lift_q < 0:   # (between two checks)
            self.lift_wait -= 1
            if self.lift_wait <= 0:
                self._start_check()
            return
        q = self.lift_q
        dx, dy = self._question(q)
        solid = self._solid(int(self.x + dx), int(self.y + dy))
        nxt = q + 1
        if q == 0:   # the head's test point free: fine
            self.head_solid = solid
            if not solid:
                nxt = 2
        elif q == 1:   # the cell below it: both solid -> deep; else the push down
            if solid:
                self.head_deep = True
            else:
                self.head_push = 16 - (int(self.y + self._T) & 15)
        elif q in (2, 3):   # the centre feet: B, then B - 16
            if q == 2 and solid:
                nxt = 3
            else:
                if q == 3 and solid:   # (the head solid too: inside a wall or block, no move: the check again later)
                    return self._wait_retry() if self.head_solid else self._lift_move(1)
                if q == 3:
                    self.feet_push = -((int(self.y + self._B) & 15) + 1)
                if self.head_deep:
                    return self._lift_move(-1)
                fp, hp = self.feet_push, self.head_push
                self.push = 0 if (fp and hp) else (fp or hp)
                nxt = 4 if self.push else 6
        elif q == 4:   # after the push: the other one of the two again
            if not solid:
                nxt = 6
        elif q == 5:
            if solid:
                return self._wait_retry()
        elif q in (6, 8):   # the side feet: B - 16 first
            if not solid:
                nxt = q + 2
        elif q in (7, 9):
            if solid:
                return self._wait_retry()
        elif (q - 10) % 2 == 0:   # a wall point's cell: a wall -> its column, then the cell beside it
            if not solid:
                nxt = q + 2
            else:
                side = -1 if ((q - 10) // 2) % 2 else 1
                if (int(self.x + side * self._WX) & 15) == (15 if side > 0 else 0):
                    return self._wait_retry()
        elif solid:
            return self._wait_retry()
        if nxt >= self._QUESTIONS:   # every point clear: the box
            self._box_on()
            self.boxed_now = True
            return
        self.lift_q = nxt

    def leash(self, r):
        self.leash_r = r

    def face(self, to):
        toward = 1 if self.player[0] > self.x else -1
        self.face_dir = {FACES["player"]: toward, FACES["left"]: -1, FACES["right"]: 1}.get(to, -toward)

    def turn(self):
        self.face_dir = -self.face_dir

    def jump(self, h):
        if not h > 0 or self.no_collision:   # (as the proxy's engine: no jump without collision of its own)
            return
        # (as the engine: kept while it waits for its box, and in the frame of the box; done the frame after the box)
        if self.flyer and (not self.box or self.boxed_now):
            if self.lift or self.boxed_now:
                self.jump_h, self.jump_age = h, 0
            return
        if self._holds():   # (as the engine: no jump while an attack own holds its moves)
            return
        # (as hodai_exe.h jump: walls off and the AI's own gravity off, nothing would bring it down: no jump)
        if self.exe and not self.flyer and not self.walls_on and self.grav_set is False:
            return
        if self._standing():   # (the game's on-ground answer: the flat floor, or the room's feet points)
            if self.flyer and self.grav_set is None:   # (a jump comes down again, as in the engine)
                self.gravity(True)
            self.jumped = min(h, JUMP_MAX)
            self.vy = -jump_speed(self.jumped, self.k, self.vx * FPS, self.cap) / FPS

    def anim(self, n):
        if n < 0 or self._own_anim_busy():   # (as the engine: no such animation, or its own attack runs: not played)
            return
        # (looped as its code plays it when listed; else the loop setting playing now (keep_loop, as both engines), or
        # once)
        loop = self.loops.get(int(n), (1 if self.anim_loop else 0) if self.keep_loop else 0) == 1
        # (a base-game class: the animation it is playing goes on, as hodai_exe.h anim asks SetAnimation with force 0:
        # looped, or its first run not over; a one-shot that ended plays again)
        if not (self.exe and int(n) == self.cur_anim and (self.anim_loop or self.anim_left > 0)):
            self._play(int(n), loop)
        self.events.append(("anim", int(n)))

    def attack(self, n):
        if n < 0 or self._own_anim_busy():   # (as the engine: no such animation, or its own attack runs: no attack)
            return
        # (a one-shot, as the exe engine plays it; the DLC engine plays it as `anim`, with the part's own mode)
        self._play(int(n), self.anim_loop if (self.attack_keeps and self.keep_loop) else False)
        self.events.append(("attack", int(n)))

    def attack_own(self, n):
        """`attack own N`: the base's own attack N (attack_own=). Its animation from the start when it has one (looped
        as its code plays it), and the event ("attack_own", N, release, projectile): release is the frame its own code
        makes the projectile (None: at the animation's end, or at once without one). Without that attack: nothing.
        As the engine (hodai_exe.h ExeHost::attack_own): refused while one is under way, and (ground) while it is
        airborne or jumped this frame (never on a class without collision of its own). While it runs the AI's moves
        and jumps wait (with only its AI, or beside its own AI where it is not a request byte): with only its AI it
        stands, and the attack ends when its animation's first run ends or another animation is played; beside its own
        AI it turns to the player first ("face"), it lasts its own attack's frames ("lasts"; it stands when "still",
        else the AI's last move is left) and `anim` / `attack N` are ignored meanwhile; at most ATTACK_OWN_LET_GO
        frames. The class's own states (where it may start, and its own AI's attacks) are not modelled."""
        a = self.own.get(int(n))
        if not a or self.atk is not None:
            return
        if a.get("ground") and not self.no_collision and (self.jumped > 0 or not self._standing()):
            return
        if a.get("face") and a.get("mode") != "replace":   # (beside its own AI: it turns to the player first)
            self.face_dir = 1 if self.player[0] > self.x else -1
        anim = None
        if a.get("anim") is not None and int(a["anim"]) >= 0:
            anim = int(a["anim"])
            self._play(anim, bool(a.get("loop")))
        rel = a.get("release")
        if rel is None:
            rel = self.anim_len if a.get("anim") is not None else 0
        self.events.append(("attack_own", int(n), int(rel), str(a.get("projectile") or "")))
        self.atk = {"a": a, "t": 0, "anim": anim}

    def _replace(self):
        return self.atk is not None and self.atk["a"].get("mode") == "replace"

    def _holds(self):
        """An attack own holds the AI's moves (hodai_exe.h atk_holds): with only its AI, or beside its own AI where its
        own code runs the attack (not a request byte)."""
        return self.atk is not None and (self._replace() or not self.atk["a"].get("request"))

    def _own_anim_busy(self):
        """Beside its own AI, `anim` / `attack N` are ignored while an attack own runs that waits on its own animation
        ("waits": the engine's AttackOwn::wait, by state; the preview does not model its states, so through the whole
        attack, or in the frames of it where those states run when known: a list of [from, to])."""
        if not self._holds() or self._replace():
            return False
        w = self.atk["a"].get("waits")
        if isinstance(w, (list, tuple)):
            return any(f <= self.atk["t"] < t for f, t in w)
        return bool(w)

    def _atk_track(self):
        """Each frame (before the AI's step, as the engine's attack_track): over when its time is up."""
        k = self.atk
        if k is None:
            return
        k["t"] += 1
        a = k["a"]
        if k["t"] > int(a.get("let_go") or ATTACK_OWN_LET_GO):   # (hodai_exe.h AttackOwn::frames)
            self.atk = None
        elif self._replace():
            if k["anim"] is None or self.cur_anim != k["anim"] or self.anim_left <= 0:
                self.atk = None
        elif a.get("request") or k["t"] >= int(a.get("lasts") or 0):
            self.atk = None

    def _frame_now(self):
        """The frame number the playing animation shows now (anim_keys; 0 without them): its keys in order, a looped
        one around again, a one-shot held on its last."""
        keys = self.keys.get(self.cur_anim)
        if not keys:
            return 0
        total = sum(d for _, d in keys)
        t = self.anim_t % total if self.anim_loop else min(self.anim_t, total - 1)
        for f, d in keys:
            if t < d:
                return f
            t -= d
        return keys[-1][0]

    def _play(self, n, loop):
        """Play animation n from its start: its real length when known (anim_lengths), else 0.5 s. (With only its AI,
        another animation over an attack own ends it, as the engine.)"""
        if self._replace() and n != self.atk["anim"]:
            self.atk = None
        self.cur_anim, self.anim_t, self.anim_loop = n, 0, bool(loop)
        self.anim_len = self.lengths.get(n, 30)
        self.anim_left = self.anim_len

    def shoot(self, name, speed, angle):
        name, frm = split_shot_key(name)   # (`from X, Y`: a fifth item, [X, Y], where the preview starts it)
        name, _, wait = name.partition("~")   # (me:shoot_later: a sixth item, the seconds it hangs there first)
        if wait:
            self.events.append(("shoot", name, _fin(speed), _fin(angle), None if frm is None else list(frm), float(wait)))
            return
        self.events.append(("shoot", name, _fin(speed), _fin(angle)) + (() if frm is None else (list(frm),)))

    def part_state(self):
        """[{"x", "y", "turn", "shown", "opacity", "harmless", "hp", "full", "hit", "broken"}] of all its parts, in its data's order (part_rows: the
        data's rows, set by the caller). hit and broken: since the script's last frame; strike_part sets them."""
        if not hasattr(self, "_parts"):
            self._parts = [{"x": 0.0, "y": 0.0, "turn": 0.0, "shown": False, "opacity": 100.0, "harmless": False, "hp": float(r["hp"]), "full": float(r["hp"]),
                            "hit": False, "broken": False} for r in getattr(self, "part_rows", ()) for _ in range(r["count"])]
        return self._parts

    def strike_part(self, i, power):
        """A blow on part i (0 the first), as the game counts it: only one that is there is hit."""
        p = self.part_state()[i]
        if p["shown"] and p["hp"] > 0:
            p["hp"], p["hit"] = max(0.0, p["hp"] - power), True
            p["broken"] = not p["hp"]

    def _part(self, i, a):
        """me:part_...: enemy scripts only (bh_enemyscript.h, ext 52 to 64)."""
        ps, at = self.part_state(), int(a[0])
        if not 0 <= at < len(ps):
            return 0.0
        p = ps[at]
        if i == 52:
            p["x"], p["y"] = _fin(a[1]), _fin(a[2])
            if a[3] == a[3]:   # (left out: not a number)
                p["turn"] = math.fmod(_fin(a[3]), 360)
        elif i == 53:
            p["shown"] = bool(a[1])
        elif i == 54:
            p["opacity"] = min(100.0, max(0.0, _fin(a[1])))
        elif i == 55:
            p["harmless"] = bool(a[1])
        elif i == 56:
            p["hp"] = p["full"]
        elif i == 57:
            self.events.append(("part_anim", at, int(a[1])))
        elif i == 64:
            return float(sum(1 for q in ps[at:at + int(a[1])] if q["hp"] > 0))
        elif i in (62, 63):
            return float(p["hit" if i == 62 else "broken"])
        else:
            return p[{58: "hp", 59: "x", 60: "y", 61: "turn"}[i]]
        return 0.0

    def ext(self, i, a):
        """EXT (format 2) in the preview: its velocity, a flat world (one room, no water, the player always seen, on
        Normal unless hard_mode=, placement settings 0, as the level editor's default), the picture's settings kept
        for row(), sounds and effects as events ("sound", N) / ("effect", N)."""
        a = list(a) + [0.0] * 4
        if int(i) in (50, 51):   # (me:let_go, me:let_go_alive: scripts only. The preview shows no other enemy: they come and live on, one of each,
            # or as many as let_most says: {its number: at_once})
            out = self.__dict__.setdefault("let_out", {})
            if int(i) == 51:
                return float(out.get(a[0], 0))
            if out.get(a[0], 0) >= getattr(self, "let_most", {}).get(int(a[0]), 1):
                return 0.0
            out[a[0]] = out.get(a[0], 0) + 1
            self.events.append(("let_go", int(a[0])))
            return 1.0
        if 52 <= int(i) <= 64:
            return self._part(int(i), a)
        name = EXT_NAMES.get(int(i))
        if name == "vx":
            return self.vx
        if name == "vy":
            return self.vy
        if name == "frame_time":
            return 1.0 / FPS
        if name == "hard_mode":
            return 1.0 if self.hard else 0.0
        if name == "hit":
            return 1.0 if getattr(self, "struck", False) else 0.0       # (enemyimport_compare.py strikes it; the preview doesn't)
        if name == "in_water" and getattr(self, "wet", False):                    # (only where a check says so)
            return 1.0
        if name in ("in_water", "field"):
            return 0.0
        if name == "room":
            return 1.0
        if name == "sees_player":
            return 1.0
        if name == "has_path":   # (the preview has no level: no path)
            return 0.0
        if name == "anim_frame":
            return float(self._frame_now())
        if name == "room_left":   # (the preview's one room: 0 .. width)
            return -self.x
        if name == "room_right":
            return self.width - self.x
        if name == "own_state":   # (its base's own code runs it in the game: the preview can't, so it is over at once)
            self.events.append(("own_state", int(_fin(a[0]))))
            return 0.0
        if name == "own_running":
            return 0.0
        if name == "path_move":   # (`move path`: the preview has no path, so it stands as the game does without one)
            self.mode, self.speed = PATH_MODE, 0.0
            return 0.0
        if name == "velocity":   # (a movement setting, kept as `move` is; it does not turn it)
            self.mode, self.vel = VELOCITY_MODE, (_fin(a[0]), _fin(a[1]))
        elif name == "offset":
            self.pic["offset"] = (round(_fin(a[0]), 2), round(_fin(a[1]), 2))
        elif name == "opacity":
            self.pic["opacity"] = round(min(max(_fin(a[0]), 0.0), 100.0), 2)
        elif name == "rotate":
            self.pic["rotate"] = round(_fin(a[0]) % 360.0, 2)
        elif name == "scale":
            self.pic["scale"] = round(min(max(_fin(a[0]), 0.0), 16.0), 3)
        elif name == "show":
            self.pic["shown"] = 1 if a[0] else 0
        elif name in ("sound", "effect", "own_sound", "voice"):
            self.events.append((name, int(_fin(a[0]))))
        elif name == "teleport":
            self.x, self.y = self.x + _fin(a[0]), self.y + _fin(a[1])
        elif name == "harmless":
            self.pic["harmless"] = 1 if a[0] else 0
        elif name == "heal":
            self.hp = self.hp_max
        elif name in ("hitbox", "hitbox_frame"):   # (an attack box for this frame: the preview has no player boxes or
            # frame boxes, so it only keeps the last one asked, no event: one every frame would fill the trace)
            self.hitbox = (name, tuple(round(_fin(v), 2) for v in a[:4 if name == "hitbox" else 1]))
        return 0.0

    def spawn(self, name, dx, dy):
        self.events.append(("spawn", name, _fin(dx), _fin(dy)))

    def say(self, text):
        self.events.append(("say", text))

    def _past_leash(self, dx):
        """A step of dx px takes it past its leash and farther off than it is (hodai_game.h past_leash)."""
        n = abs(self.x + dx - self.home[0])
        return self.leash_r > 0 and n > self.leash_r and n > abs(self.x - self.home[0])

    def physics(self):
        """One frame of movement from the settings (what the engine does each frame in the game)."""
        px, py = self.player
        # (as hodai_engine.cpp GameHost::apply: a walker flies after "gravity off"; a flyer flies unless it has a box and
        # the AI said "gravity on")
        fly = (not self.box or self.grav_set is not True) if self.flyer else not self.gravity_on
        sp, m = abs(self.speed), self.mode
        vx0, vy0 = self.vx, self.vy   # (the velocity before the move: kept while an attack own holds it)

        def toward(gx, gy, vertical):
            dx, dy = gx - self.x, gy - self.y
            d = math.hypot(dx, dy) if vertical else abs(dx)
            if d < sp + 1:
                self.vx = 0.0
                if vertical:
                    self.vy = 0.0
                return
            self.vx = sp * dx / d
            if vertical:
                self.vy = sp * dy / d
            if abs(dx) > 1:
                self.face_dir = 1 if dx > 0 else -1
        if m == MOVES["stop"]:
            self.vx = 0.0
            if fly:
                self.vy = 0.0
        elif m == MOVES["toward"]:
            toward(px, py, False)
        elif m == MOVES["away"]:
            toward(2 * self.x - px, self.y, False)
        elif m == MOVES["forward"]:
            self.vx = self.face_dir * sp
        elif m == MOVES["patrol"]:   # (as the engines: it turns at walls, walking at ledges, and at its leash's end)
            # (a base-game walker has its feet with gravity off, too: hodai_exe.h on_feet)
            walks, d = not fly or (self.exe and not self.flyer), self.face_dir

            def blocked(side):
                return self._wall_ahead(side) or (walks and self._ledge_ahead(side))
            # (at the leash's end with a wall or ledge right behind it: it stands, the leash below)
            # (no way to go, with a ledge on one side at least, as on a stair one cell wide: it stands, else it would turn every frame.
            # Hanging over an edge by an outer foot, it goes to that foot's side first: aiscenarios.foot_side)
            at = blocked(d)
            shut = at and blocked(-d) and walks and (self._ledge_ahead(d) or self._ledge_ahead(-d))
            if shut:
                foot = self.A.foot_side(self.room, self.x, self.y, self.fpts) if self.room is not None else 0
                if foot and not self._wall_ahead(foot):
                    self.face_dir, shut = foot, False
            elif at or (self._past_leash(d * sp) and not self._past_leash(-d * sp) and not blocked(-d)):
                self.face_dir = -d
            self.vx = 0.0 if shut else self.face_dir * sp
        elif m == MOVES["home"]:
            toward(self.home[0], self.home[1], fly)
        elif m == MOVES["fly"]:
            toward(px, py, fly)
        elif m == MOVES["hover"]:
            self.vx = self.vy = 0.0
        elif m == PATH_MODE:   # (no path in the preview: it stands)
            self.vx = 0.0
            if fly:
                self.vy = 0.0
        elif m == VELOCITY_MODE:   # (velocity VX, VY: written every frame; the game's gravity still adds to vy)
            self.vx, self.vy = self.vel
        if self._holds():   # (an attack own: the move waits; it stands with only its AI or when its own attack does)
            self.vx, self.vy = vx0, vy0
            a, t = self.atk["a"], self.atk["t"]
            if self._replace() or (a.get("still") and t >= int(a.get("still_from") or 0)):
                self.vx = 0.0
                if fly:
                    self.vy = 0.0
                bo = a.get("back_off")   # (fm68: it backs off from where it faces, slowing, then stands again)
                if bo and not self._replace() and bo[0] <= t < bo[0] + bo[1]:
                    self.vx = -self.face_dir * float(bo[2]) * (1.0 - float(bo[3]) / FPS) ** (t - bo[0]) / FPS
        # (as the engines: no step past its leash, the way back is free; here also while an attack holds the move, whose speed is
        # the script's last one in the preview, the class's own in the game)
        if self._past_leash(self.vx):
            self.vx = 0.0
        jumped = self.jumped > 0
        if jumped:   # (as the engines: the jump's speed with the horizontal speed the move ended with)
            self.vy = -jump_speed(self.jumped, self.k, self.vx * FPS, self.cap) / FPS
            self.jumped = 0.0
        if (self.lift and self.lift_q >= 0) or self.boxed_now:   # (as the engine: held still while the box check runs,
            self.vx = self.vy = 0.0                               # and in the frame of the box)
        # gravity before the step, as the game: its own (600 px/s^2 and the t^2 term, airborne frames only: a jump's
        # frame is still grounded) for a body on the floor with gravity on; the engines' own, by the same rule
        # (hodai_game.h fall: not on a jump's frame), for a walker after "walls off"
        floor = (self.flyer and self.box) or (not self.flyer and self.gravity_on and self.walls_on)
        free_fall = self.gravity_on and not self.walls_on and not self.flyer
        if floor and self.gravity_on:
            if not self._grounded():
                self.air_t += 1.0 / FPS
                self.vy = min(self.vy + self.k * (GRAVITY / FPS + GRAVITY_T2 * self.air_t ** 2) / FPS, 50.0)
            else:
                self.air_t = 0.0
        if not free_fall or jumped:
            self.fall_t = 0.0
        elif free_fall:
            self.fall_t += 1.0 / FPS
            self.vy = min(self.vy + self.k * (GRAVITY / FPS + GRAVITY_T2 * self.fall_t ** 2) / FPS, 50.0)
        # the step: at most the game's cap (about 8 px a frame), along the move (frank: no cap)
        dx, dy, cap = self.vx, self.vy, (math.inf if self.cap is None else self.cap / FPS)
        n = math.hypot(dx, dy)
        if n > cap:
            dx, dy = dx * cap / n, dy * cap / n
        nx = self.x + dx
        if self.room is not None:   # (the room's cells, with the game's collision)
            self._room_move(nx, dy, floor, free_fall)
        else:
            if self.box:   # (a body with a box stops where its side is 1 px from a wall, as the game's wall push leaves
                # it; flyers without one pass through, though patrol turns at walls: the game answers their wall probes)
                nx = min(max(nx, self.hw + 1.0), self.width - self.hw - 2.0)
            self.x = nx
            if floor:   # (its box: the floor stops it; it lands when gravity is on)
                self.y = min(0.0, self.y + dy)
                if self.y >= 0:
                    self.vy, self.air_t = 0.0, 0.0
            elif free_fall:   # (a walker after "walls off": no floor either, as in the game; it falls away)
                self.y = min(self.y + dy, 1000.0)
            else:   # (flying; a flyer without a box never falls)
                self.y += dy
        self._lift_step()
        self.anim_t += 1
        if self.anim_left > 0:
            self.anim_left -= 1
        elif self.anim_loop:   # (a looped animation: anim_done for the frame its cycle ends, then the next cycle)
            self.anim_left = self.anim_len - 1
        self._atk_track()   # (as the engine's attack_track at the next think's start: its animation has moved on)
        self.walls0 = None   # (the next think finds the walls as they are now)

    def _room_move(self, nx, dy, floor, free_fall):
        """The step in the room: a body with a box (floor) through sub_82243EA8's grounded step (walls push it out,
        its feet stand it on floors and slopes, it walks down slopes; with gravity off floors and walls still stop
        it); without a box it passes through (flying), or falls away (a walker after "walls off")."""
        A, g, dxm = self.A, self.room, nx - self.x
        if floor and self.gravity_on:
            x, y, grounded, _ = A.ground_step(g, nx, self.y + dy, dxm, self.vy, self.fpts, self.wpts)
            self.x, self.y = x, y
            if grounded and self.vy >= 0:
                self.vy, self.air_t = 0.0, 0.0
        elif floor:
            x, y = nx, self.y + dy
            d = 1 if dxm > 0 else -1 if dxm < 0 else 0
            if d:
                x += A.end_adjust(g.game_wall_push(x, y, self.wpts, d, A.push_up(g, x, y, self.fpts)))
            r = A.push_up(g, x, y, self.fpts)
            if r < 0 and dy >= 0:   # (a floor stops it)
                y += r + 1
                self.vy = 0.0
            self.x, self.y = x, y
        elif free_fall:
            self.x, self.y = nx, min(self.y + dy, g.h * A.CELL + 1000.0)
        else:
            self.x, self.y = nx, self.y + dy

    def row(self):
        """What the preview draws besides the position: {"anim": the animation playing (-1: none yet), "at": seconds
        it has played, "loop", "face": -1 / 1, "ground": on_ground, "touch": its box overlaps the player's (room)}."""
        out = {"anim": self.cur_anim, "at": round(self.anim_t / FPS, 3), "loop": 1 if self.anim_loop else 0,
               "face": self.face_dir, "ground": 1 if self._standing() else 0, "touch": self._touch()}
        out.update(self.pic)   # (format 2: offset, opacity, rotate, scale, shown, harmless, once said)
        return out


def simulate(blob, seconds=10.0, every=6, detail=False, **world):
    """Run an AI in SimHost for `seconds`: [(time, x, y, state, events)] every `every` frames (6: about 10 times a
    second) and on events, for the Enemy Maker's preview. detail: each row gets a sixth field, SimHost.row() (the
    animation playing, how long it has played, its loop setting, the facing, on_ground, touching the player)."""
    vm, host = Vm(blob), SimHost(**world)
    out, every = [], max(1, int(every))
    for f in range(int(seconds * FPS)):
        vm.step(host)
        host.physics()
        if f % every == 0 or host.events:
            row = (round(vm.time, 2), round(host.x, 1), round(host.y, 1), vm.state, host.events)
            # (detail: "pc", where the AI stands in its code, for the Timeline tab's playhead with meta "lines")
            out.append(row + (dict(host.row(), pc=vm.pc),) if detail else row)
            host.events = []
    return out
