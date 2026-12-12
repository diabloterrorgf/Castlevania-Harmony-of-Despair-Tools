"""Build the guide's annex "Enemy AI script reference" from the AI language's own definition.

  python tools/docs_ai_reference.py            -> docs/research/ai_reference/annex_ai_reference.html (an HTML fragment
                                                  in docs/guide/guide.html's structure and CSS classes)
                                                  and docs/research/AI_SCRIPT_REFERENCE.md (the same, as Markdown)
  python tools/docs_ai_reference.py --check    builds in memory only and fails when something is out of sync

The tables (sensors, functions, actions, moves, projectiles, AI modes, `attack own` enemies, presets, limits, the rule
and state-machine forms) come straight from hodlib/enemyai.py (and the base tables in customenemies.py / enemyclone.py,
the editor's labels in editor/static/enemies_ai.js). The hand-written words around them are below. A name the code has
and this file does not describe (a new sensor, action, move or function) stops the build, so the annex can't silently
miss one. The example scripts are compiled with enemyai.compile_script on every build.

Inline markup in the prose: `code`, **bold**. Everything else is plain text.
"""
import html
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))

from hodlib import enemyai as A            # noqa: E402
from hodlib import customenemies as CE     # noqa: E402
from hodlib import enemyclone as EC        # noqa: E402

OUT_HTML = os.path.join(ROOT, "docs", "research", "ai_reference", "annex_ai_reference.html")
OUT_MD = os.path.join(ROOT, "docs", "research", "AI_SCRIPT_REFERENCE.md")
UI_JS = os.path.join(ROOT, "tools", "editor", "static", "enemies_ai.js")
TITLE = "Annex: Enemy AI script reference"


# ------------------------------------------------------------------------------------------------ the editor's labels
def ui_labels():
    """{"CONDS" | "ACTS" | "MOVES_UI": {key: label}} from enemies_ai.js (the words the AI editor shows)."""
    try:
        src = open(UI_JS, encoding="utf-8").read()
    except OSError:
        return {"CONDS": {}, "ACTS": {}, "MOVES_UI": {}}
    out = {}
    for name in ("CONDS", "ACTS", "MOVES_UI"):
        m = re.search(r"const %s = \[(.*?)\];" % name, src, re.S)
        out[name] = dict(re.findall(r"\['([^']*)', '([^']*)'\]", m.group(1))) if m else {}
    return out


UI = ui_labels()


def title_of(base):
    return CE.BASE_GAME_TITLES.get(base, base)


def titles(bases):
    return ", ".join(title_of(b) for b in bases)


# ------------------------------------------------------------------------------------------------ hand-written words
# Sensors: name -> (unit, meaning and notes). Every name in enemyai.SENSOR_IDS must be here.
SENSOR_DOC = {
    "distance(player)": ("px", "Distance to the nearest living player (the centre of the player's body box). "
                               "1000000 when the game gives the enemy no player to aim at."),
    "distance(home)": ("px", "Distance to its home: where it stood on its first frame."),
    "dx(player)": ("px", "Horizontal offset to the player: positive when the player is to the right, negative to the "
                         "left. 0 when there is no player."),
    "dx(home)": ("px", "Horizontal offset to its home (positive: home is to the right)."),
    "dy(player)": ("px", "Vertical offset to the player: positive when the player is **below**, negative above. 0 "
                         "when there is no player."),
    "dy(home)": ("px", "Vertical offset to its home (positive: home is below)."),
    "facing_player": ("1 / 0", "1 when it faces the side the player is on (0 with no player)."),
    "on_ground": ("1 / 0", "1 when it stands on something. On a base-game enemy with `walls off` it is 0 while it "
                           "moves up or down, and 0 on the frame after its own jump."),
    "wall_ahead": ("1 / 0", "1 when a wall is just ahead on the side it faces (2 px past its body's wall points). On "
                            "Lerajie and the Skeleton Gunman (feet only, no wall points): a probe 10 px ahead."),
    "ledge_ahead": ("1 / 0", "1 when the floor ends ahead (12 px ahead of its feet; a step down of less than 16 px is "
                             "not a ledge). In the Enemy Maker's preview it works in the rooms with a pit or a ledge; on flat "
                             "floor it is always 0."),
    "hp": ("HP", "Its current HP."),
    "hp_percent": ("%", "Its HP as a percent of its maximum (0 to 100)."),
    "time_in_state": ("s", "Seconds since the current state was entered. A `goto` (also to the same state) sets it "
                           "back to 0; a `wait` or the state starting over does not."),
    "anim_done": ("1 / 0", "1 when the animation playing has ended: a one-shot from its end on, a looped one at each "
                           "cycle end."),
    "players": ("1 / 0", "1 when the game gives the enemy a player to aim at, else 0. The game gives an enemy only its "
                         "nearest player, so in the game this is never more than 1 (the preview always says 1)."),
}

# Functions: name -> (syntax, result). Every name in enemyai.FUNCTIONS must be here.
FUNC_DOC = {
    "chance": ("chance(P)", "1 with P % odds, else 0 (rolled each time it is reached: `chance(25)` is true one time "
                            "in four)."),
    "random": ("random(A, B)", "A random number from A up to (not quite) B. Not a whole number: `random(1, 3)` can "
                               "give 2.37."),
    "abs": ("abs(X)", "X without its sign: `abs(dx(player)) < 64` is \"within 64 px sideways\"."),
    "min": ("min(A, B)", "The smaller of A and B."),
    "max": ("max(A, B)", "The larger of A and B."),
    "sin": ("sin(DEG)", "The sine of an angle in degrees: `offset 0, sin(t * 360) * 16` bobs 16 px once a second."),
    "cos": ("cos(DEG)", "The cosine of an angle in degrees."),
    "sqrt": ("sqrt(X)", "The square root (0 for a negative X): `sqrt(dx(player) * dx(player) + dy(player) * dy(player))`."),
    "atan2": ("atan2(Y, X)", "The angle of the point (X, Y) in degrees (0 right, 90 down, 180 left, -90 up; 0 for (0, 0))."),
    "floor": ("floor(X)", "X rounded down to a whole number."),
    "round": ("round(X)", "X rounded to the nearest whole number (halves up)."),
    "randint": ("randint(A, B)", "A random whole number from A up to B - 1, as the game's own random number (never B "
                                 "itself): `randint(0, 3)` is 0, 1 or 2."),
    "sign": ("sign(X)", "1 when X is above 0, -1 below, 0 for 0."),
}

# Values of bytecode format 2 (enemyai.EXT_VALUES, room, placement): name -> (unit, meaning). Every one must be here.
VALUE_DOC = {
    "vx": ("px a frame", "Its horizontal speed now (positive: right)."),
    "vy": ("px a frame", "Its vertical speed now (positive: down)."),
    "frame_time": ("s", "How long this frame is (about 1/60): add `speed * frame_time` to keep time with the game."),
    "hard_mode": ("1 / 0", "1 when the game is played on Hard."),
    "hit": ("1 / 0", "1 on the frame after it lost HP (it was hit)."),
    "in_water": ("1 / 0", "1 when its position is in water (the game's own water test)."),
    "sees_player": ("1 / 0", "1 when no wall lies between it and the player (the game's own line test), 0 with no "
                             "player."),
    "has_path": ("1 / 0", "1 when the level links a patrol path to this placement (the Level Editor's Paths layer): "
                          "`move path` follows it. 0 in the preview, which has no level."),
    "anim_frame": ("number", "The frame number its animation shows now (the sprite's own frame number, the one the "
                             "original enemies' code compares: R. The Count casts on frame 4). Wait for a frame with "
                             "`when anim_frame == K`, not with a guessed `wait`. The preview counts the sprite's frames "
                             "when it has them, else 0."),
    "room_left": ("px", "Its room's left edge minus its x (negative: the edge is to its left), along the room cells "
                        "at its feet; 0 outside a room. In the preview: its one room."),
    "room_right": ("px", "Its room's right edge minus its x (positive: to its right); 0 outside a room."),
    "own_running": ("0 / 1", "1 while an `own state N` it started is still running (R. The Count, Chimyriad, R. Queen Medusa, Ryukotsuki). `own state` "
                             "already waits for it, so a script rarely needs it. 0 in the preview."),
    "room": ("number", "`room`: the number of the room it is in; `room(player)`: the player's room; `room(home)`: the "
                       "room it started in (0: outside any room). `room(player) == room(home)` is \"the player is in "
                       "its room\"."),
    "placement": ("number", "`placement(N)`: the level editor's placement setting N of this enemy (1 is the first "
                            "setting the level editor lists for it), as the number the box or field shows. Only on "
                            "enemies whose settings are decoded (the AI check says so)."),
    "carrying": ("1 / 0", "Only on the Harpy (made from the base-game Harpy): 1 while it carries something to throw (set "
                          "by its activation, not a level-editor setting; its own throw clears it). Read only."),
}

# Actions: name -> (syntax lines, what it does, notes for DLC clones and base-game enemies). Every name in
# enemyai.ACTIONS must be here.
ACTION_DOC = {
    "move": (["move stop", "move toward player SPEED", "move away player SPEED", "move forward SPEED",
              "move home SPEED", "move patrol SPEED", "move fly toward player SPEED", "move hover SPEED",
              "move path", "move path SPEED"],
             "A movement setting: it is kept and applied every frame until another `move` (also during a `wait` and "
             "after a `goto`). SPEED is in px a frame (1 = 60 px/s); its sign is ignored. See \"Moves\" below.",
             "Both kinds. The game moves an enemy at most about 8 px a frame, so speeds above 8 are cut there (the "
             "Creature, `frank`, has no such cap). With \"plus mine\" the enemy's own code moves it until your AI's "
             "first `move`; from then on your movement setting wins."),
    "gravity": (["gravity on", "gravity off"],
                "Off: it floats, and `move` goes up and down too (fly toward, home). On: it falls and lands.",
                "DLC clones: a walker falls by default with \"only my AI\"; a flyer (no body box of its own) gets "
                "gravity only once `walls on` has given it a box (said before, it applies then). Base-game enemies: "
                "only on enemies with collision of their own; on the others it does nothing (the AI check says so)."),
    "walls": (["walls on", "walls off"],
              "Off: it passes through walls, floors and ceilings, so a walker with gravity on falls through the floor "
              "and out of the level (say `gravity off` too to keep it at its height). On: they stop it.",
              "DLC clones: a flyer (bat, ghost, Medusa head...) gets a body box after a short check of the space "
              "around it, then walls, floors and ceilings stop it; turn walls on in the open. Base-game enemies: only "
              "on enemies with collision of their own. Beside its own AI, `walls off` makes some base-game enemies "
              "sink or get stuck (warned)."),
    "leash": (["leash RANGE"],
              "It never moves sideways farther than RANGE px from its home (a move that would take it farther is "
              "stopped). 0: no limit.",
              "Both kinds. Horizontal only."),
    "face": (["face player", "face left", "face right", "face away"],
             "Turns it to that side (`away`: away from the player). With no player, `face player` / `face away` do "
             "nothing.",
             "On six DLC bases whose own code never turns their body (Legion, Beelzebub, R. Phantom Bat, R. Queen "
             "Medusa, the Fire Pillar, Peepilliary) and on the Spittle Bone and the Treant, the picture does not turn: "
             "only the side it moves, shoots and probes toward (warned). Beside its own AI, the Merman, the Axe "
             "Knight, Malachi and Buer are not turned back toward a wall or ledge their own AI just turned away from."),
    "turn": (["turn"],
             "Turns it around (a one-off: do it once, not every frame).",
             "As `face`."),
    "jump": (["jump HEIGHT"],
             "Jumps HEIGHT px high, only when it stands on the ground (else nothing). Gravity comes on for the jump "
             "unless the AI said `gravity off`. At most %d px (higher is cut, warned)." % A.JUMP_MAX,
             "DLC clones: a flyer jumps only with a body box (`walls on`; a jump said while the box is being checked "
             "is done when it comes, within 0.5 s). Base-game enemies: only with collision of their own, not while "
             "its own attack holds it, and with \"plus mine\" not while its own code has turned gravity off."),
    "anim": (["anim N"],
             "Plays animation N of its sprite (numbers differ per base: see the Enemy Maker's Look preview).",
             "DLC clones: the animation starts over each time it is said, so never say it every frame (it would stay "
             "on its first picture): play it once on entering a state. Base-game enemies: the animation it is already "
             "playing is not started over (a finished one-shot plays again); beside its own AI it is ignored while its "
             "own AI waits on one of its animations (warned)."),
    "attack": (["attack N", "attack own", "attack own N"],
               "`attack N`: plays animation N with its attack boxes hurting players. `attack own [N]`: a base-game "
               "enemy's own attack N (1 when left out, 1 to %d), with its real projectile: see \"attack own\" below."
               % A.MAX_OWN_ATTACKS,
               "DLC clones: `attack N` plays N and turns its touch box on for 0.6 s. Base-game enemies: N plays as a "
               "one-shot, always from its start, and the frames' own hit boxes hurt. `attack own` works on base-game "
               "enemies only, and only on the ones listed below; it is refused on the others."),
    "shoot": (['shoot "NAME"', 'shoot "NAME" speed SPEED', 'shoot "NAME" angle DEGREES', 'shoot "NAME" from X, Y'],
              "Fires a projectile from the front of its body, at its middle height, toward the side it faces. SPEED in "
              "px a frame (1 = 60 px/s; 0 when left out, so give one); DEGREES above (positive) or below (negative) "
              "straight ahead. Give both with `speed 3 angle 20`. `from X, Y` starts it X px ahead of the enemy's "
              "position and Y px below it (negative: above), plain numbers within %d px: `from 6, -24` is the Fish "
              "Man's mouth. NAME from the projectile list below." % A.SHOT_FROM_MAX,
              "Both kinds (`from`: not on enemies made from scratch). The players need the DLC the projectile comes "
              "from; without it nothing is fired. At most "
              "%d shots a frame and %d a second per enemy: a shoot over a cap is dropped and the AI goes on."
              % (A.SHOTS_PER_FRAME, A.SHOTS_PER_SECOND)),
    "spawn": (['spawn "NAME" [at DX, DY]'],
              "Not in the game: refused by the compiler. Enemies can't create other enemies; for minions shoot "
              "\"fly swarm\" or \"legion body\".",
              "Kept only so an old script says why it is refused."),
    "velocity": (["velocity VX, VY"],
                 "A movement setting: it moves at VX, VY px a frame (1 = 60 px/s; positive right / down), every frame "
                 "until another `move` or `velocity`, without turning it. With `vx` / `vy` it steers by "
                 "accelerations: `velocity vx + 0.1, vy`.",
                 "Both kinds. The game moves an enemy at most about 8 px a frame; with gravity on the game's gravity "
                 "still pulls it."),
    "offset": (["offset DX, DY"],
               "Draws its picture DX, DY px from its body (its body and hit box stay where they are): bobs and wiggles.",
               "Both kinds: base-game enemies, their first picture; DLC clones, every part of their body (the parts "
               "their own turn flips: R. The Count's cape and head in his first form)."),
    "opacity": (["opacity PERCENT"],
                "Its picture's opacity: 100 solid, 0 invisible (it still hurts and can be hit: `harmless on` too).",
                "Both kinds, as offset."),
    "rotate": (["rotate DEGREES"],
               "Turns its picture DEGREES clockwise (from its normal look; say it every frame for a spin).",
               "Both kinds, as offset."),
    "scale": (["scale SIZE"],
              "Its picture's size: 1 normal, 2 twice as big.",
              "Both kinds, as offset."),
    "show": (["show"], "Shows its picture again after `hide`.",
             "Both kinds, as offset. DLC clones: shows the parts the last `hide` hid (every body part when there was "
             "none), so a part its own code keeps hidden stays hidden."),
    "hide": (["hide"], "Hides its picture (it still hurts and can be hit).", "Both kinds, as offset."),
    "sound": (["sound N", 'sound "NAME"'],
              "Plays the game's sound N at its position. The AI page's **Sounds…** button lists the game's sound "
              "effects by name, plays each, and puts the one you pick into the script; the \"its own AI\" scripts "
              "name theirs. `sound \"NAME\"` plays one of the enemy's own sounds, by its name in its **Sounds** "
              "list (audio files you import: up to 16, 10 s each).",
              "Both kinds. Numbers the game doesn't have play nothing. Own sounds: clones of DLC enemies and copies "
              "of base-game enemies (not bosses); a name not in its list is an error."),
    "voice": (['voice "VX_NAME"'],
              "Says one of the game's voice lines by its name, at its position, in the voice language the player set "
              "(English or Japanese: the game swaps `VX_` and `VXJ_` itself). Write the English name, for example "
              "`voice \"VX_PROS_ATK\"` (Persephone's attack voice); her preset says it with her sound 74.",
              "Both kinds. Only `VX_` names the game's sound table has: other names are an error (`VXJ_` names are "
              "not taken, and for other game sounds write `sound N`). 45 enemy voices (Persephone, the Succubus, "
              "Frankenstein, Aliorumnas, the witches, the Zombie...) are in the always-loaded preset sounds and "
              "play anywhere; a boss's voice (for example `VX_ASH_*`) plays only where its boss sounds are loaded. "
              "The preview logs it as an event."),
    "effect": (["effect N", "effect N at DX, DY"],
               "Shows the game's small particle N (the dust, sparkles and puffs enemies make; 2 is the Axe Knight's "
               "dust) at its position, or DX px ahead of it and DY px below.",
               "Both kinds."),
    "teleport": (["teleport DX, DY", "teleport home"],
                 "Moves it at once, DX px right and DY px down (or back to where it started).",
                 "Both kinds. Into a wall, the game's collision pushes a body with collision back out."),
    "form": (["form N"],
             "R. The Count only: switches him to form N (0 or 1: his first form, the cape and head; 2: his true form). "
             "The game then shows that form's body, plays `anim` on it and takes hits on it (his head in the first "
             "form).",
             "Only on enemies made from R. The Count (`DLL_FcDracula`) with \"only my AI\"; refused on others. His "
             "preset switches at 60% HP, as his own transform."),
    "hitbox": (["hitbox L, T, R, B", "hitbox frame N"],
               "Adds an attack box that hurts players for this frame only: from L to R px ahead of it and from T to B "
               "px below its position (negative: above), or `hitbox frame N`: box N (0 the first) of the frame its "
               "animation shows now, turned with its picture. Write it every frame it should hurt, for example "
               "`if anim_frame == 4:` then `hitbox 8, -22, 48, -16` (Hellmont's whip).",
               "Only on clones of DLC enemies (refused on base-game enemies, which hurt through their own frames' "
               "boxes). The box hurts as the enemy's own attacks do; its body's touch is unchanged (`harmless`). "
               "A frame with no box N adds nothing. The preview shows no boxes."),
    "own": (["own state N", "own state N, COLUMN"],
            "R. The Count, Chimyriad, R. Queen Medusa and Ryukotsuki only (below): its own code runs its state N, as the original does, and the AI waits until it ends "
            "(then the next line runs). His states: 1 his rise (ends in his first form), 2 his teleport (COLUMN: "
            "which column of his room, 16 px each from its left edge; left out: his own random pick), 3 his backdash "
            "to an end of his room, 4 his hellfire, 5 his transform into his true form, 6 his hops (COLUMN: his hop "
            "pattern 0..4; left out: his own pick), 7 his leap, 8 his flame waves, 9 his charge, 10 his far spell "
            "(6-10: true form). State 0, his room measure, runs once by itself at his start.",
            "Only on enemies made from those bases with \"only my AI\"; refused on others. R. The Count "
            "(`DLL_FcDracula`): his hops, leap and charge (6 / 7 / 9) jump with the game's gravity (turned on while they run): they start only "
            "while he stands on his room's floor with collision on (not after `walls off`). When his code can't run "
            "the state now (his room measure missing, a state of the other form, not standing on the floor), nothing "
            "happens and the AI goes on at once: test "
            "`time_in_state` before and after to fall back to script lines, as his preset does. Shown and hittable "
            "follow his own code while it runs; afterwards `harmless` decides again. The preview can't run his code: "
            "there the state is over at once. "
            "Chimyriad (`DLL_FuRyukibi`): 2 his rise to his hover height, 4 his glide (COLUMN: spot 0..15 across his "
            "room), 5 his flip (vanishes, turns upside down or back), 6 his charge and 7 his stream of 13 shots "
            "(COLUMN: 1 the left wall first, 0 the right; left out: the nearer); his room measure runs once by itself "
            "at his start; 4-7 start only at his hover height (after 2). R. Queen Medusa (`DLL_FCmedusa`): 1 one round "
            "of her own attack loop, 2 her wind-up, snakes and flight (COLUMN: the direction in degrees, 0 right, 90 "
            "down), 4 her pause with her wake look (body shown, waiting picture hidden; COLUMN: 1 her next flight goes "
            "home). Their states need no gravity: it is off while they run. "
            "Ryukotsuki (`DLL_Ryukotsu`): his form 1 moves 21 walk, 22 hop, 23 vanish (COLUMN: spot 0..7 across his "
            "room; left out: a random spot inside it; refused in a room too narrow for the spot), 24 fire breath; his "
            "form 2 moves 61 walk, 62 high and 63 low fire breath; 3 his first burst (into form 2: needs him standing "
            "at the height he was placed at, collision on) and 7 his second (into form 3, reforming where he was "
            "placed). His hop turns the game's gravity on while it runs. His copies' HP gates are off, so his HP "
            "falls past 80 % and 60 % and he can die; his bursts come only from the AI."),
    "harmless": (["harmless on", "harmless off"],
                 "On: touching it does not hurt players (it can still be hit). Off: it hurts again.",
                 "Both kinds."),
    "heal": (["heal"], "Its HP back to its maximum.", "Both kinds."),
    "say": (['say "TEXT"'],
            "Writes a line, for testing. At most 63 characters (letters, digits, plain punctuation; no `#`).",
            "The Enemy Maker's preview shows it as a speech bubble. Base-game enemies: written to "
            "hodmods/hodproxy.log (the first 200). DLC clones: nothing in the game."),
}

# Moves: MOVES name -> (syntax, what it does). Every name in enemyai.MOVES must be here.
MOVE_DOC = {
    "stop": ("move stop", "Stands still (sideways; a flying enemy also stops rising or sinking)."),
    "toward": ("move toward player SPEED", "Walks sideways toward the nearest player and faces them; stops when "
                                           "within about SPEED + 1 px sideways. Horizontal only."),
    "away": ("move away player SPEED", "Walks sideways away from the nearest player."),
    "forward": ("move forward SPEED", "Goes the way it faces. A vertical speed set before is kept, so a flyer keeps "
                                      "drifting up or down."),
    "home": ("move home SPEED", "Goes back to its home (where it started); a flying enemy goes there in a straight "
                                "line, up or down too."),
    "patrol": ("move patrol SPEED", "Goes the way it faces and turns around at walls (and, when it walks, at ledges)."),
    "fly": ("move fly toward player SPEED", "Heads straight for the player, up or down too, when it flies (gravity "
                                            "off, or a flyer). A walker with gravity on goes only sideways."),
    "hover": ("move hover SPEED", "Holds it in place, in the air too (sets both speeds to 0 every frame; the speed is "
                                  "needed but not used): use it with "
                            "gravity off."),
}

# Statements of the language (hand-written: they are the parser's own keywords).
STATEMENTS = [
    ("state NAME:", "Starts a state, at the left edge only. The first state is where the enemy starts. Names: "
                    "letters, digits and _, not starting with a digit."),
    ("if C: / elif C: / else:", "Runs the indented lines below when C is true (not 0). `elif` and `else` must line "
                                "up with their `if`."),
    ("while C:", "Repeats the indented lines while C is true. Put a `wait` inside, or it spins: after %d steps in one "
                 "frame the state is stopped for that frame and goes on next frame." % A.OPS_PER_FRAME),
    ("every T:", "Runs the indented lines at most once every T seconds while in this state. Due at once when the "
                 "state is entered; `every 0:` is every frame. T is worked out each time it is reached."),
    ("goto NAME", "Enters state NAME: it starts from its top on the next frame (the lines after `goto` do not run). "
                  "`time_in_state` and the `every` timers start again, also for a `goto` to the same state."),
    ("wait T", "Pauses this state for T seconds (0 or less: until the next frame); then it goes on with the next line. "
               "Movement settings keep acting meanwhile."),
    ("stop", "Ends this run of the state; it starts again from its top next frame. (`move stop` is the movement.)"),
    ("NAME = EXPR", "Sets a variable. To add: `count = count + 1`."),
    ("ACTION ...", "One of the actions below (move, face, shoot...)."),
]

OPERATORS = [
    ("( )", "Grouping."),
    ("-X", "Minus (unary)."),
    ("*  /  %", "Times, divided by, remainder. Dividing by 0 gives 0; `%` takes the divisor's sign (`-1 % 4` is 3)."),
    ("+  -", "Plus, minus."),
    ("<  <=  >  >=  ==  !=", "Comparisons: 1 when true, 0 when false. One per expression level: write "
                             "`a < b and b < c`, not `a < b < c`."),
    ("not", "1 when its value is 0, else 0."),
    ("and", "True when both are; the right side is not worked out when the left is false (so a `chance` there is "
            "not rolled)."),
    ("or", "True when either is; the right side is not worked out when the left is true."),
]

MODE_DOC = {
    "original": ("Its base's own AI", "The enemy acts exactly like its base: no script runs."),
    "extend": ("Its base's AI plus mine", "The base's own AI runs first each frame, then yours. Good for extra attacks "
                                          "on a timer. Once your AI says `move`, your movement setting wins over its "
                                          "own; its own attacks still happen."),
    "replace": ("Only my AI", "Only your AI runs. The base's code still draws it, takes hits and dies (its death runs "
                              "as its own), and it still hurts players by touch."),
}

EXAMPLES = [
    ("A walker", "Walks back and forth between walls and ledges, and turns to a player who comes close.", "\n".join([
        "state walk:",
        "    move patrol 1",
        "    if distance(player) < 120 and not facing_player:",
        "        turn",
        "        wait 0.5",
    ])),
    ("A chaser", "Waits, chases a player who comes within 250 px, gives up when they are far or it is far from home.",
     "\n".join([
         "state idle:",
         "    move stop",
         "    if distance(player) < 250:",
         "        goto chase",
         "",
         "state chase:",
         "    move toward player 1.5",
         "    if wall_ahead and on_ground:",
         "        jump 48",
         "    if distance(player) > 400 or distance(home) > 300:",
         "        goto back",
         "",
         "state back:",
         "    move home 1",
         "    if distance(home) < 4:",
         "        goto idle",
         "    if distance(player) < 200:",
         "        goto chase",
     ])),
    ("A shooter", "Stands still and fires fireballs at a player in range, two at a time below half HP (needs "
                  "Origins installed for the fireball).", "\n".join([
        "state guard:",
        "    move stop",
        "    if distance(player) < 350:",
        "        face player",
        "        every 2:",
        "            shoot \"fireball\" speed 3",
        "            if hp_percent < 50:",
        "                shoot \"fireball\" speed 3 angle 20",
    ])),
    ("A base-game \"plus mine\" add-on", "For an enemy made from the base game's Skeleton, with \"Its base's AI plus "
     "mine\": its own AI walks and throws as usual, and this adds an extra bone throw (its own attack) now and then "
     "when a player is near. It says no `move`, so its own walk stays in charge.", "\n".join([
        "state extra:",
        "    every 4:",
        "        if distance(player) < 200 and chance(50):",
        "            attack own",
     ])),
]
EXAMPLE_BASES = {3: ("ya_skl", "extend")}   # (index -> the base and mode the example is meant for: checked too)

WARNINGS = [
    # (what triggers it, what it means / what to do); the constant names are checked to exist in enemyai
    ("SHOT_LOOP_WARNING", "A `shoot` in a `while` loop with no `wait`.",
     "The game fires at most %d shots a frame and %d a second per enemy and drops the rest. Put a `wait` in the loop."
     % (A.SHOTS_PER_FRAME, A.SHOTS_PER_SECOND)),
    ("SHOT_FRAME_WARNING", "A `shoot` that runs every frame (a rule or timed actions with every 0, or each-frame "
                           "actions).", "Only %d a second get out. Give it an `every` of 1 s or more (the rule "
                                        "editor gives a new shoot rule every 1 s)." % A.SHOTS_PER_SECOND),
    ("MOVE_SPEED_WARNING", "`move ... SPEED` with a number above 8.", "The game moves an enemy at most about 8 px a "
                                                                      "frame: it goes no faster."),
    ("JUMP_HEIGHT_WARNING", "`jump` higher than %d px." % A.JUMP_MAX, "The engines rise no higher than that (with a "
                                                                     "strong gravity less: next row)."),
    ("JUMP_GRAVITY_WARNING", "`jump` higher than its fastest jump rises under its gravity (Gravity × above 1).",
     "It rises only that high: the warning says how high."),
    ("TURN_WARNING", "`face` / `turn` on a DLC base whose own code never turns its body.",
     "Its art is not flipped; only the side it moves, shoots and looks for walls toward changes."),
    ("NO_PARTS_WARNING", "`face`, `turn`, `anim` or `attack` on Legion.",
     "Legion has no body parts the engine can turn or animate: nothing shows."),
    ("BASEGAME_TURN_WARNING", "`face` / `turn` on the Spittle Bone or the Treant.",
     "Their picture never turns; only the AI's direction does (the Treant can visibly walk backwards)."),
    ("BASEGAME_NO_COLLISION_WARNING", "`walls`, `gravity` or `jump` on a base-game enemy without collision of its own.",
     "They do nothing on it: it flies through walls as its own code moves it."),
    ("BASEGAME_OWN_TURN_WARNING", "\"Plus mine\" on the Merman, the Axe Knight or Buer, with `face player`, "
                                  "`face away` or a move toward / away / home.",
     "Its own AI turns it at walls and ledges, and yours does not turn it back there, so it does not follow a player "
     "down off a ledge it turned at."),
    ("BASEGAME_OWN_TURN_WALL_WARNING", "The same on Malachi.",
     "Its own AI turns it at walls only (no ledges), and yours does not turn it back there."),
    ("BASEGAME_FEET_ONLY_WARNING", "Moves or jumps on Lerajie or the Skeleton Gunman.",
     "They have no wall points: a probe 10 px ahead stops your moves; its own walk or a jump can still carry it into a "
     "wall. On Lerajie turn it yourself (`if wall_ahead: turn`)."),
    ("BASEGAME_OWN_CYCLE_WARNING", "\"Plus mine\" with `anim` / `attack N` on an enemy whose own AI moves on only at "
                                   "the end of its animations in some states.",
     "Your animations are ignored there; switching animations there, or `attack N` again and again, would keep it "
     "in that state for good."),
    ("BASEGAME_OWN_AIR_GRAVITY_WARNING", "\"Plus mine\" with `walls off` on the Axe Knight, the Minotaur, Yorick, "
                                         "the Mimic or the Dead Warrior.",
     "Its own AI pulls it down whenever it finds no floor, and with walls off it never finds one: it sinks through "
     "the floor. Keep walls on (or use \"only my AI\" where it exists)."),
    ("BASE_GAME_OWN_AIR_STUCK", "\"Plus mine\" with `walls off` on the Skeleton.",
     "It stays in its fall state on solid ground: no walk or throw of its own, `attack own` refused. Keep walls on."),
    ("BASEGAME_OWN_AIR_LANDING_WARNING", "\"Plus mine\" with `walls off` on Glasya Labolas, the Fleaman, the Cave "
                                         "Troll, Malachi or the Merman.",
     "Some of its own states wait for a floor under it, which walls off never gives: it can get stuck there. Keep "
     "walls on."),
    ("ATTACK_OWN_WARNING", "`attack own` on an enemy that has it.",
     "Says what its own attack does, when it may start beside its own AI, and that the engine refuses it while the "
     "enemy is dying or not there yet, while that attack is under way, and over the shot caps (it counts as a shot)."),
]

REFUSALS = [
    ("ATTACK_OWN_DLC", "`attack own` on an enemy made from a DLC base.", "Only base-game enemies have an own attack "
                                                                        "the AI can start: use `shoot` or `attack N`."),
    ("ATTACK_OWN_NONE", "`attack own` on a base-game enemy not in the list.", "It has no attack of its own the AI can "
                                                                            "start (some hurt by touch only)."),
    ("ATTACK_OWN_RANGE", "`attack own N` with N above its number of attacks.", "Use a number it has (see the list)."),
    ("ATTACK_OWN_MODE", "`attack own` with \"only my AI\" on an attack that works beside its own AI only.",
     "Pick \"Its base's AI plus mine\"."),
    ("SPAWN_REFUSED", "`spawn`.", "Enemies can't create enemies in the game: shoot \"fly swarm\" or \"legion body\" "
                                  "for minions."),
    (None, "\"there is no projectile ...\"", "A `shoot` name not in the projectile list (the message lists them)."),
    (None, "\"expected 'state NAME:' here\"", "A command outside a state, or a state line indented."),
    (None, "\"this line is indented more than the lines above it\"", "Indent only after a line ending in `:`."),
    (None, "\"the block after ':' is empty\"", "Indent the lines that belong to the `if` / `while` / `every` / state."),
    (None, "\"there is no state ...\"", "A `goto` to a state name the script does not have."),
    (None, "\"... is a built-in name\"", "A variable named like a sensor, function or action."),
    (None, "\"this expression is nested too deeply\"", "Split it over several lines with variables."),
]


# ------------------------------------------------------------------------------------------------ document model
# Blocks: ("h3", text) ("p", text) ("ul", [text]) ("table", headers, rows, tight, nowrap columns) ("pre", text)
# ("box", text, warn)
def build():
    D = []
    h3 = lambda t: D.append(("h3", t))
    p = lambda t: D.append(("p", t))
    ul = lambda items: D.append(("ul", list(items)))
    table = lambda head, rows, tight=True, nowrap=(): D.append(("table", head, rows, tight, tuple(nowrap)))
    pre = lambda t: D.append(("pre", t))
    box = lambda t, warn=False: D.append(("box", t, warn))

    for want, have, what in ((set(A.SENSOR_IDS), set(SENSOR_DOC), "sensor"), (set(A.FUNCTIONS), set(FUNC_DOC), "function"),
                             (set(A.EXT_VALUES) | {"room", "placement"} | A._OWN_VALUE_WORDS, set(VALUE_DOC), "value"),
                             (set(A.ACTIONS), set(ACTION_DOC), "action"), (set(A.MOVES), set(MOVE_DOC), "move")):
        if want - have:
            raise SystemExit("docs_ai_reference: describe the %s(s) %s (new in enemyai.py)" % (what, ", ".join(sorted(want - have))))
        if have - want:
            raise SystemExit("docs_ai_reference: the %s(s) %s are gone from enemyai.py" % (what, ", ".join(sorted(have - want))))
    for name, _, _ in WARNINGS + [r for r in REFUSALS if r[0]]:
        if not hasattr(A, name):
            raise SystemExit("docs_ai_reference: enemyai.%s is gone: update WARNINGS / REFUSALS" % name)
    missing = sorted(n for n in dir(A) if n.endswith("_WARNING") and n not in {w[0] for w in WARNINGS})
    if missing:   # (the annex says it lists every warning)
        raise SystemExit("docs_ai_reference: describe the warning(s) %s (new in enemyai.py)" % ", ".join(missing))

    p("This annex lists everything the Enemy Maker's AI language (HoD Script) has, to look things up while you "
      "write. The **Rules** and **State machine** tabs are turned into the same script (\"Edit as script\" shows it), "
      "so it also says what they do. Where an enemy behaves differently, the Enemy Maker's AI check under the editor "
      "says so for that enemy: read its warnings.")

    # ---- structure
    h3("A.1 How a script is built")
    ul([
        "A script is a list of **states**. Each starts with `state NAME:` at the left edge; the lines that belong to it "
        "are indented under it. The first state is where the enemy starts.",
        "**Each frame** (60 a second) the current state runs from where it left off: from its top, or from the line "
        "after a `wait` that has ended. When it reaches its end it starts over from its top on the next frame. So "
        "lines at a state's top level run every frame unless a `wait` holds them.",
        "**Indentation** makes blocks: a line ending in `:` (`state`, `if`, `elif`, `else`, `while`, `every`) is "
        "followed by lines indented deeper. Any depth works as long as a block's lines line up; a tab counts as 4 "
        "spaces.",
        "**Comments** start with `#` and run to the end of the line (so `#` can't be used inside a text).",
        "**Movement settings** (`move`, `gravity`, `walls`, `leash`) stay in force until changed, across `wait` and "
        "`goto`. **One-off actions** (`turn`, `jump`, `anim`, `attack`, `shoot`) happen each time they run: put them "
        "under an `every`, after a condition that changes, or in a state you enter once, never bare at a state's top "
        "level (they would run every frame).",
        "A state that does something once on entering and then loops is written as two states: `state charge:` with "
        "the one-off actions and `goto charge_loop`, then `state charge_loop:`. The state machine tab does this for "
        "\"on entering\" actions (its second state is called NAME__loop).",
        "**Variables** are shared by all the states of one enemy (each enemy has its own), start at 0 and keep their "
        "value across `goto`.",
    ])
    pre("\n".join([
        "# comments start with #",
        "state idle:                      # the first state: it starts here",
        "    move stop",
        "    face player",
        "    if distance(player) < 200:",
        "        goto chase",
        "    wait 0.5                     # seconds; then the state starts over",
        "",
        "state chase:",
        "    move toward player 1.5       # kept every frame until another move",
        "    every 3:                     # at most once per 3 s in this state",
        "        if chance(40):",
        "            shoot \"axe\" speed 3",
        "    if distance(player) > 400 or distance(home) > 300:",
        "        goto idle",
    ]))

    h3("A.2 Statements")
    table(["Statement", "What it does"], [["`%s`" % s, d] for s, d in STATEMENTS], nowrap=[0])

    h3("A.3 Values: numbers, units, operators, functions")
    ul([
        "**Numbers** are written plainly: `3`, `1.5`, `.25` (no exponents). `true` is 1 and `false` is 0. A minus "
        "sign in front makes a negative number. All values are numbers; conditions are true when not 0.",
        "**Units**: positions and distances in **px** (y grows downward: positive `dy` is below); **speeds** of "
        "`move` and `shoot` in **px a frame** (1 = 60 px/s; the game moves an enemy at most about 8 px a frame); "
        "times (`wait`, `every`, `time_in_state`) in **seconds**; `chance` and `hp_percent` in **percent**; `shoot` "
        "angles in **degrees** above straight ahead.",
        "**Variables**: any name that is not a built-in word (letters, digits, _). Set one with `name = value`; add "
        "with `name = name + 1`. Using one before it is set gives 0.",
        "**Texts** (projectile names, `say`) are in double quotes.",
    ])
    p("Operators, from the loosest to the tightest:")
    table(["Operator", "Meaning"], [["`%s`" % o, d] for o, d in reversed(OPERATORS)])
    p("Functions:")
    table(["Function", "Gives"], [["`%s`" % FUNC_DOC[n][0], FUNC_DOC[n][1]] for n in A.FUNCTIONS], nowrap=[0])
    p("`chance`, `random` and `randint` give each enemy its own numbers, different in every play (in the game: from "
      "the enemy's handle, the game's own random number for it and a number that changes each play). For tests that "
      "need the same choices every play, set the environment variable `HOD_AI_SEED` to a whole number for the game "
      "(a Game-sense kit: `\"setup\": {\"env\": {\"HOD_AI_SEED\": \"1\"}}`).")

    # ---- sensors
    h3("A.4 Sensors (what an enemy can sense)")
    p("Sensors are values: use them in conditions and expressions. `distance`, `dx` and `dy` take `(player)` or "
      "`(home)`; the others take nothing. In the Rules and State machine tabs they appear as conditions (A.11).")
    table(["Sensor", "Unit", "Meaning and notes"], [["`%s`" % n, SENSOR_DOC[n][0], SENSOR_DOC[n][1]] for n in A.SENSOR_IDS],
          nowrap=[0, 1])
    p("More values (from the tools' 2026-11-29 engine; an enemy built with older tools gets its own AI back until its "
      "modules are built again): its speed, the frame's length, the game's difficulty, a hit, water, the line to the "
      "player, rooms and its placement settings.")
    table(["Value", "Unit", "Meaning"], [["`%s`" % n, VALUE_DOC[n][0], VALUE_DOC[n][1]]
                                         for n in list(A.EXT_VALUES) + ["room", "placement"] + sorted(A._OWN_VALUE_WORDS)],
          nowrap=[0, 1])

    # ---- actions
    h3("A.5 Actions")
    p("An action is a line of its own. \"DLC clones\" are enemies made from a DLC enemy (they run in their own module); "
      "\"base-game enemies\" are made from one of the base game's enemies (the HoD proxy runs them).")
    rows = []
    for n in A.ACTIONS:
        syn, what, notes = ACTION_DOC[n]
        rows.append(["<br>".join("`%s`" % s for s in syn), what, notes])
    table(["Syntax", "What it does", "DLC clones / base-game enemies"], rows, nowrap=[0])
    box("**Animations restart.** On DLC clones `anim N` and `attack N` start the animation over each time they run, "
        "and `attack N` always does on both kinds. A state that says them on every frame keeps the enemy on the "
        "animation's first picture: play them once (on entering a state, or under an `every`), then wait for "
        "`anim_done` or a time.", warn=True)

    # ---- moves
    h3("A.6 Moves")
    lab = UI.get("MOVES_UI", {})
    table(["Script", "In the Rules / State machine tabs", "What it does"],
          [["`%s`" % MOVE_DOC[n][0], lab.get(n, ""), MOVE_DOC[n][1]] for n in A.MOVES], nowrap=[0])
    ul([
        "Only one movement setting is in force at a time: the latest `move`.",
        "`move` turns the enemy toward where it goes (toward, away, home, fly toward), and patrol turns it at walls.",
        "`leash R` limits every move sideways to R px from home.",
        "Flying or walking: a walker with gravity on moves sideways only; `gravity off` (or a flyer) lets `home` and "
        "`fly toward player` move it up and down too.",
        "`move path [SPEED]` (in the Rules / State machine tabs: \"follow its patrol path\"): along the patrol path "
        "the level links to this placement (the Level Editor's Paths layer), pausing at each point and turning at its "
        "ends as the path says; SPEED px a frame, left out or 0: the path's own speed. Each frame of `move path` is one "
        "step of the path, so it picks up where it left off. With no path it stands (so does the preview). Only enemies "
        "made from base-game enemies (not bosses): a DLC base's AI runs in its own module, which has no paths. On a "
        "copy with \"plus mine\" the path walks it until your AI's first `move`, and comes back only with `move path` "
        "(for example `if has_path: move path` in its calm state).",
    ])

    # ---- shots
    h3("A.7 Projectiles (shoot)")
    p("The names `shoot` takes. Each comes from a DLC's shot code, so **the players need that DLC installed**; "
      "without it nothing is fired. They work on DLC clones and on base-game enemies alike.")
    table(["Name", "Needs the DLC"], [['`"%s"`' % n, v[2]] for n, v in A.SHOTS.items()])
    p("Some are sent as their own enemy sends them. `\"ryukotsuki fan\"` and `\"ryukotsuki fan lead\"` (Ryukotsuki's "
      "fan: the lead one is big and makes its sound) fly at 150 px/s along the `angle` you give, whatever their speed, "
      "and bounce off walls and floors twice (three times on Hard); `\"ryukotsuki fire\"` is his breath, straight "
      "ahead. `\"ryukotsuki rock\"` is a blade dropped over the player: its `from X, Y` counts X from the player's x "
      "(not turned with the enemy's facing) and Y down from the enemy's own position. `\"oxocutioner pillar\"` is the "
      "Oxocutioner's pillar as he sends it (the same blade); `\"oxocutioner soul\"` is only his souls' object: "
      "without his own code it is not thrown.")

    # ---- modes
    h3("A.8 AI modes")
    table(["Mode (in the Enemy Maker)", "What runs", "Which enemies"],
          [[MODE_DOC[m][0], MODE_DOC[m][1],
            "Every enemy." if m != "replace" else
            "Every DLC clone; of the base-game enemies only %s (the others show it greyed out)." % titles(CE.BASE_GAME_REPLACE)]
           for m in A.MODES])
    ul([
        "Base-game enemies without collision of their own ignore `walls`, `gravity` and `jump`: %s."
        % titles(CE.BASE_GAME_NO_COLLISION),
        "DLC bases whose own code never turns their body (face / turn change only the AI's direction): %s; on "
        "Legion `anim` and an attack's animation show nothing either." % ", ".join(EC.NO_FLIP.values()),
        "Base-game enemies whose picture never turns: %s." % ", ".join(A.BASEGAME_NO_TURN.values()),
        "With the Creature (base game) there is no 8 px a frame cap on speed.",
    ])

    # ---- attack own
    h3("A.9 attack own (base-game enemies only)")
    p("`attack own` starts the base-game enemy's **own** attack N (1 when left out), so the game's own code makes its "
      "real projectile with its own timing. Only these enemies have one; the AI check refuses it on every other enemy, "
      "and on DLC clones. \"Both modes\" is plus mine and only my AI; where the table says \"plus mine only\", the attack needs its own AI running (it is refused "
      "with \"only my AI\"). "
      "The engine also refuses it, without stopping the AI, while the enemy is dying or not there yet, while that "
      "attack is already under way, and over the shot caps (it counts as a shot).")
    rows = []
    for b, attacks in A.ATTACK_OWN.items():
        for i, a in enumerate(attacks, 1):
            modes = "both modes" if tuple(a["modes"]) == A.OWN_BOTH else "plus mine only"
            start = a.get("start")
            rows.append([title_of(b) if i == 1 else "", "`attack own %d`" % i if len(attacks) > 1 else "`attack own`",
                         modes, a["what"][0].upper() + a["what"][1:] + "." +
                         (" Beside its own AI it starts %s." % start if start else "")])
    table(["Enemy", "Script", "Works with", "What it does"], rows, nowrap=[1, 2])
    p("No own attack the AI can start (they hurt by touch or by their frames' hit boxes): %s. Use `attack N` or "
      "`shoot` on them." % titles(A.OWN_TOUCH))

    # ---- limits
    h3("A.10 Limits")
    table(["What", "Limit"], [
        ["States", "%d" % A.MAX_STATES],
        ["Variables", "%d per enemy" % A.MAX_VARS],
        ["`every` blocks", "255 per script"],
        ["Texts and projectile names", "255 different ones; each at most 63 characters"],
        ["Script length", "%d characters; %d bytes of compiled code" % (A.MAX_SCRIPT, A.MAX_CODE)],
        ["Expression depth", "the engine's stack holds 64 values; a very nested expression is refused: split it with variables"],
        ["Steps a frame", "%d (a loop without `wait` goes on next frame)" % A.OPS_PER_FRAME],
        ["Shots", "%d a frame and %d in any second per enemy (`attack own` counts too); over a cap they are dropped"
         % (A.SHOTS_PER_FRAME, A.SHOTS_PER_SECOND)],
        ["Speed", "about 8 px a frame (the game's own cap; not on the Creature)"],
        ["Jump", "%d px high" % A.JUMP_MAX],
        ["`attack own N`", "N from 1 to %d (and only what the enemy has)" % A.MAX_OWN_ATTACKS],
    ])

    # ---- rules and graph
    h3("A.11 The Rules and State machine tabs")
    p("Both tabs are another way to write a script; \"Edit as script\" switches to the script they make (the tabs "
      "keep their own copy). How they turn into HoD Script:")
    ul([
        "**Rules**: \"At the start\" actions go in a first state (`state start:` ... `goto main`); each rule becomes "
        "`if CONDITION:` in `state main:`, checked top to bottom every frame. A rule's \"every N s\" (not 0) adds "
        "`every N:` inside the `if`, and a chance below 100 % adds `if chance(P):`. Rules have no `go to state`.",
        "**State machine**: each state becomes `state NAME:`. \"On entering\" actions run once (an extra state "
        "NAME__loop holds the rest), \"each frame\" actions run every frame, \"timed actions\" become `every N:` "
        "(with `if chance(P):` below 100 %), and each arrow becomes `if CONDITION: goto OTHER`. The first state is "
        "the start (\"start here\" changes it).",
        "The `wait` action pauses the whole state it is in, rules included.",
    ])
    conds = UI.get("CONDS", {})
    rows = []
    for key, label in (conds.items() if conds else []):
        rows.append([label, "`1` (always true)" if key == "always" else
                     "`%s`" % A._cond_text({"what": key, "op": "<", "value": 0}).replace(" < 0", "")])
    if rows:
        table(["Condition in the tabs", "Script"], rows)
        p("A condition is the sensor, a comparison and a number: \"distance to the nearest player < 250\" is "
          "`distance(player) < 250`. \"players alive\" is the `players` sensor, 1 or 0 in the game (A.4).")
    acts = UI.get("ACTS", {})
    if acts:
        sample = {"move": {"mode": "toward", "speed": 1.5}, "face": {"to": "player"}, "turn": {},
                  "jump": {"value": 48}, "gravity": {"on": False}, "walls": {"on": True}, "leash": {"value": 200},
                  "attack": {"value": 2}, "anim": {"value": 1}, "shoot": {"name": "axe", "speed": 3, "angle": 20},
                  "wait": {"value": 1}}
        rows = [[label, "`%s`" % A.action_text(dict(sample.get(key, {}), do=key))] for key, label in acts.items()
                if key in sample]
        rows.append(["go to state (state machine only)", "`goto NAME`"])
        rows.append(["its own attack (number), base-game enemies only", "`%s`" % A.action_text({"do": "attack_own", "n": 1})])
        table(["Action in the tabs", "Script (example values)"], rows)

    # ---- the Timeline tab (hodlib/enemytimeline.py; docs/research/EM_TIMELINE_EDITOR_PLAN.md)
    from hodlib import enemytimeline as TLC
    h3("A.11b The Timeline tab")
    p("A third way to write a script: the attack patterns as **lanes** of **blocks** played left to right (a block's "
      "width is its time), in **phases**. Each lane becomes one `state`; the blocks become the lines below, in order. "
      "\"Edit as script\" switches to the script it makes (the timeline is kept beside it). Back on the Timeline tab "
      "the script is read back: when the timeline would write exactly that script again (numbers, names and "
      "conditions may be changed by hand) it opens editable; otherwise it opens read-only with a note naming the first "
      "line it can't show, and the script stays what runs.")
    ul([
        "**Blocks**: Move (for a time, until a condition with an \"at most\", or as a setting that stays on), Wait (a "
        "fixed or random time), Wind-up and Attack (an animation for a time or until it ends; an attack can shoot, play "
        "a sound or a voice, show an effect or say something at times inside it), Cooldown, Jump (and wait for the "
        "landing), Face, Turn, Shoot, Sound, Voice, Effect, Say, a Setting, \"If → lane\" and \"Chance → lane\".",
        "\"Until\" blocks wait for their condition but never longer than their \"at most\" (at most 60 s), using the "
        "variable `tl_t`; the lane end \"pick at random\" uses `tl_r`. Lane names follow state names (A.1).",
        "**Phases**: a later phase starts when its condition holds, checked before each block and at each lane's end, "
        "so the running block always finishes first. A phase is never left for an earlier one, and lanes go only to "
        "lanes of their own phase.",
        "Marker comments (`# timeline 1`, `# phase NAME`, `# block KIND`) say where each block's lines start: keep them "
        "if you want to edit the script and go back to the timeline.",
        "**Graph** shows a phase's lanes as nodes: \"If → lane\" and \"Chance → lane\" blocks are solid arrows (click "
        "one to pick its block), lane ends dashed ones. Dragging from a lane's round port onto another lane adds an "
        "\"If → lane\" block at the end of the first. It only draws the lanes: the script is the same.",
    ])
    sample = {"phases": [{"name": "calm", "lanes": [{"name": "slash", "blocks": [
        {"kind": "windup", "anim": 2, "seconds": 0.4, "face": True},
        {"kind": "attack", "anim": 3, "seconds": 1, "events": [{"at": 0.2, "do": "sound", "n": 98}]},
        {"kind": "cooldown", "seconds": 0.8}], "end": {"to": "loop"}}]},
        {"name": "rage", "when": {"what": "hp_percent", "op": "<", "value": 50}, "lanes": [{"name": "fury", "blocks": [
            {"kind": "attack", "anim": 3, "seconds": 0.6}], "end": {"to": "loop"}}]}]}
    p("A wind-up, an attack with a sound 0.2 s into it and a cooldown, then a second phase under half HP:")
    pre(TLC.timeline_to_script(sample).rstrip("\n"))

    # ---- presets
    h3("A.12 Ready-made AIs (Start from...)")
    p("**Start from...** copies one of these into the enemy's AI, as rules or a state machine you can then change. "
      "The \"like official\" ones imitate official enemies with this language only (the game's own enemies are never "
      "touched); they hurt by touch, and play no animations (numbers differ per base): add `attack N` with your base's "
      "attack animation.")
    groups = {"basic": "Basic", "enemy": "Like official enemies", "boss": "Like official bosses"}
    rows = []
    for key, (what, ai, info) in A.PRESETS.items():
        rows.append([info.get("name", key), groups.get(info.get("group"), info.get("group", "")),
                     "Rules" if ai.get("level") == "rules" else "State machine", what])
    table(["Name", "Group", "Form", "What it does"], rows)

    # ---- warnings
    h3("A.13 Warnings and refusals")
    p("The AI check runs as you type. A **refusal** names the line, and the AI does not compile until it is fixed. A "
      "**warning** does not stop anything: the AI runs, but the game will do something other than the script seems "
      "to say.")
    table(["Warning", "What it means"], [[t, m] for _, t, m in WARNINGS])
    table(["Refusal", "What to do"], [[t, m] for _, t, m in REFUSALS])

    # ---- examples
    h3("A.14 Examples")
    for i, (name, what, src) in enumerate(EXAMPLES):
        p("**%s.** %s" % (name, what))
        pre(src)
    return D


# ------------------------------------------------------------------------------------------------ output
def _inline_html(t):
    t = html.escape(t, quote=False)
    t = t.replace("&lt;br&gt;", "<br>")
    t = re.sub(r"`([^`]+)`", r"<code>\1</code>", t)
    return re.sub(r"\*\*([^*]+)\*\*", r"<b>\1</b>", t)


def to_html(D):
    out = ["<!-- %s: made by tools/docs_ai_reference.py from tools/hodlib/enemyai.py; edit that script, not this file -->"
           % TITLE, "<section>", '  <h2 style="break-before: page">%s</h2>' % html.escape(TITLE)]
    for b in D:
        k = b[0]
        if k == "h3":
            out.append("  <h3>%s</h3>" % _inline_html(b[1]))
        elif k == "p":
            out.append("  <p>%s</p>" % _inline_html(b[1]))
        elif k == "ul":
            out.append("  <ul>\n" + "\n".join("    <li>%s</li>" % _inline_html(x) for x in b[1]) + "\n  </ul>")
        elif k == "box":
            out.append('  <div class="box%s">%s</div>' % (" warn" if b[2] else "", _inline_html(b[1])))
        elif k == "pre":
            out.append('  <pre style="font: 8.5pt/1.35 Consolas, monospace; background: var(--soft); border-left: 3px '
                       'solid var(--accent); padding: 2mm 3mm; margin: 1mm 0 3mm; white-space: pre-wrap; '
                       'break-inside: avoid;">%s</pre>' % html.escape(b[1], quote=False))
        elif k == "table":
            head, rows, tight, nw = b[1], b[2], b[3], b[4]
            lines = ['  <table%s>' % (' class="tight"' if tight else ""),
                     "    <tr>" + "".join("<th>%s</th>" % _inline_html(h) for h in head) + "</tr>"]
            for r in rows:
                lines.append("    <tr>" + "".join(("<td style=\"white-space: nowrap\">%s</td>" if i in nw else "<td>%s</td>")
                                                    % _inline_html(str(c)) for i, c in enumerate(r)) + "</tr>")
            lines.append("  </table>")
            out.append("\n".join(lines))
    out.append("</section>")
    return "\n".join(out) + "\n"


def _md_cell(t):
    return str(t).replace("|", "\\|").replace("<br>", " / ")


def to_md(D):
    out = ["<!-- Made by tools/docs_ai_reference.py from tools/hodlib/enemyai.py; edit that script, not this file -->",
           "", "# " + TITLE, ""]
    for b in D:
        k = b[0]
        if k == "h3":
            out += ["## " + b[1], ""]
        elif k == "p":
            out += [b[1], ""]
        elif k == "ul":
            out += ["- " + x for x in b[1]] + [""]
        elif k == "box":
            out += ["> " + b[1], ""]
        elif k == "pre":
            out += ["```", b[1], "```", ""]
        elif k == "table":
            head, rows = b[1], b[2]
            out.append("| " + " | ".join(_md_cell(h) for h in head) + " |")
            out.append("|" + "---|" * len(head))
            out += ["| " + " | ".join(_md_cell(c) for c in r) + " |" for r in rows]
            out.append("")
    return "\n".join(out)


SAMPLE_ARGS = {"SPEED": "1", "HEIGHT": "48", "RANGE": "200", "N": "2", "DEGREES": "20", '"NAME"': '"axe"',
               '"TEXT"': '"hi"', '"VX_NAME"': '"VX_PROS_ATK"'}


def check_syntax():
    """Compile every syntax line the annex shows (placeholders filled in); `spawn` must be refused. Raise on a problem."""
    lines = [s for n, d in ACTION_DOC.items() for s in d[0]] + [d[0] for d in MOVE_DOC.values()]
    for s in lines:
        src = re.sub(r"SPEED|HEIGHT|RANGE|DEGREES|\bN\b|\"VX_NAME\"|\"NAME\"|\"TEXT\"", lambda m: SAMPLE_ARGS[m.group(0)],
                     s.replace(" [at DX, DY]", "").replace(" from X, Y", " from 6, -24"))   # (from: numbers only)
        try:
            A.compile_script("state a:\n    %s\n" % src, sounds=["axe"])   # (sound "NAME": one of its own)
            ok = True
        except A.ScriptError as e:
            ok, err = False, e
        if ok == src.startswith("spawn"):
            raise SystemExit("docs_ai_reference: the syntax %r %s" % (s, "compiles (it should be refused)" if ok
                                                                      else "does not compile: %s" % err))


def check_examples():
    """Compile every example (and run the AI check for the ones meant for a base); raise on a problem."""
    check_syntax()
    for i, (name, _, src) in enumerate(EXAMPLES):
        A.compile_script(src)
        if i in EXAMPLE_BASES:
            base, mode = EXAMPLE_BASES[i]
            A.check({"mode": mode, "level": "script", "script": src}, base)


def main(argv):
    check_examples()
    D = build()
    h, m = to_html(D), to_md(D)
    if "--check" in argv:   # (the files on disk must be what this build writes)
        stale = []
        for path, text in ((OUT_HTML, h), (OUT_MD, m)):
            try:
                with open(path, encoding="utf-8", newline="") as f:
                    if f.read() != text:
                        stale.append(os.path.relpath(path, ROOT))
            except OSError:
                stale.append(os.path.relpath(path, ROOT))
        if stale:
            print("docs_ai_reference: out of sync: %s (run python tools/docs_ai_reference.py)" % ", ".join(stale))
            return 1
        print("docs_ai_reference: in sync (%d blocks)" % len(D))
        return 0
    os.makedirs(os.path.dirname(OUT_HTML), exist_ok=True)
    with open(OUT_HTML, "w", encoding="utf-8", newline="\n") as f:
        f.write(h)
    with open(OUT_MD, "w", encoding="utf-8", newline="\n") as f:
        f.write(m)
    print("wrote %s\nwrote %s" % (os.path.relpath(OUT_HTML, ROOT), os.path.relpath(OUT_MD, ROOT)))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
