# Bosses outside their own chapter: what each one needs (2026-11-29)

Status: Legion's real bug is found, fixed in the clone engine and game-tested. Every custom enemy can now be the
stage's boss or not (§5). Game-tested 2026-11-29: DLC boss clones as mini-bosses, a DLC clone made a boss, a Dullahan
copy made a boss, Gergoth (keeping the floor) and Puppet Master copies as mini-bosses. Menace, Brauner and Death copies
use the same path, not yet tried in game. Gergoth's falling version works in an editor-built level [game]. Astarte and
Dracula copies work as bosses [game, 2026-11-29] (§5).

Sources: reverse engineering of the generated code (exe and DLC modules) by four Opus passes. Their full notes are in
the group's side-session-notes folder: `boss-re-legion.md`, `boss-re-gergoth.md`, `boss-re-others.md` and
`boss-re-intro.md`. The game tests used `bt.py` in that session's scratchpad. **[game]** marks results seen in game,
**[seen]** results read in code, **[inferred]** conclusions not yet checked.

## 1. Rules every boss shares (exe)

- **"The boss" is the first boss-flagged enemy created.** The spawn function `0x8224C478` stores it in the enemy
  manager (`[0x8291D8F4]+652`) when that slot is empty and the new enemy's `+0xEC` boss byte is set. The stage placer
  spawns placed enemies at load in file order, so it is the first boss in the level's enemy list (after the solo/co-op
  gates). [seen, game: the slot holds the first Legion; it stays 0 with two mini-boss Legions]
- That one enemy gets the stage-start intro (the camera pan and `data/menu/target.dds`, HUD state machine
  `0x82479998`), and its defeat clears the stage (`0x825950B0` checks its `+467`). It also makes the boss chest appear
  (message 533 through the gimmick manager `+168`). A second boss in the level never clears the stage, but still
  plays its own boss music. [seen]
- **The pause map's boss icon comes from the level's Boss room setting** (the minimap marker), not from any enemy. It
  can point at any room, so a decoy room works today. [seen]
- **There is no chapter or stage-id check in any boss.** No boss looks up a gimmick by name, except Puppet Master's
  PushBox test on his iron maidens (below). [seen]
- Boss flags in the live object (DLC modules, `ENEMY_AI.md` §4.1): `+61` "is a boss" (read only through the s12
  getter, vt+48), `+62` boss start (music), `+63`/`+65` on defeat. They are set by the boss's own code while the game
  runs; they are not level data.

## 2. Per boss

| Boss | Class / module | Works in a custom level? | What it needs |
|---|---|---|---|
| Legion | `DLL_Region` | **Yes** [game] | A room it can float in, with its parts in reach. Its 9 corpse parts break on hits (falling bodies, sound 299), and its core opens when the front part (part 8, layer 1) breaks. **Clones with "only my AI" were broken (fixed, §3).** |
| Beelzebub | `DLL_PsBeel` | Yes [game: loads and stands beside a Legion clone] | A room. Only one of the four stock DLC bosses per stage (one code address); clones do not count. Its placement flags `0x140C0004` are not decoded. |
| R. The Count | `DLL_FcDracula` | Likely yes [seen] | Solid walls on both sides of his room: he measures it with floor and wall probes. `DLL_FcDraPet` also has the boss byte: keep it after him in the enemy list. |
| Ryukotsuki | `DLL_Ryukotsu` | **Only near x 3700-4200 px** [seen]; clones anywhere since 2026-12-06 (§6.3) [code, not game-tested] | His vanish spots, steps, form-3 choice and sword rain are fixed world x values (3724 + n × 62.3, 4055, 3880-4170, 3710-4180): the stock one's room must cover them; clones map them to their own room. |
| Gergoth | `fafni` (exe) | **Not without his tower** [seen] | See §4. |
| Puppet Master | `puppet` | **Yes, with iron maidens** [code, 2026-12-10; `ai_copies/puppet.md`] | His own point in a room the players reach (his fight starts, and hits count, only once a player stands in that room). His iron-maiden attack (3 rolls in 5) uses ironMaiden gimmicks that report to the boss slot each frame, Boss uses it on (off first below 3/4 health); above 3/4 health he does not move, and a doll at his side must come within 110 px of the maiden (Chapter 2: two at 100 px to each side, 59 px lower). With none usable he stops attacking after his first try [code; not seen in game]; a mini-boss copy never gets any. A PushBox within 22 px blocks an iron maiden (`0x82395468` tests the maiden's spot, not a player's; the old "cover for a player" reading was wrong). Stage-start close-up and secret-boss hold: `ai_copies/puppet.md` and `MULTI_BOSS.md` §5. |
| Menace, Brauner | `last`, `brau` | **Only at their stock coordinates** [code, 2026-12-06; the earlier "yes" missed it] | Menace's moves, walk target and targets use fixed points of his stage; Brauner's fight starts only with the player inside his stock room's x/y. §6. |
| Astarte | `asyu` | Yes [game] | A room, with the floor cell under her in that room: she wakes, at any distance, only when a player is in the room of her floor cell (her wake test 0x82266250 reads the room at her ground point +0x58/+0x5C). A floor in another room or none and she stays a picture, unhittable [game]. |
| Death | `death` | Yes [seen] | Keeps within the map size (`0x82592800`). |
| Dracula | `x1dr00` → `x1dr01` → `DRA3` | Yes [game: a copy as the boss, all three forms beaten, the boss chest] | A room; all his attacks only at x 64-576 (his 2nd and 3rd forms use x 320, §6). He wakes when a player is in his room and within 192 px across (his first form's intro reads the room 60 px above his floor: Enemy Maker's decoding, seen by the user). His second form plays the second boss track (`bgm_extra`). `DRA3`'s globals are not traced. |

## 3. Legion: the "parts break but nothing falls, no core" bug

**The user's report:** the 9 parts have hitboxes and can be broken, but no falling animation plays, the heart is never
revealed, and the core keeps spawning dead men with no hitbox.

**What happens [game]:**
- The stock Legion works in a custom level. When a part's HP reaches 0, the game's per-box "died" callback (s32
  `0x8BF13810`) sets bit i of `+0x44C0`. On the next frame, Legion's own think `0x8BF12548` calls its break routine
  `0x8BF13308(this, i)` for each of the 9 parts. That routine plays the break, the falling bodies and sound 299,
  marks the part done in `+0x44C4`, and for part 8 shows the core layer (layer 0, byte +0x29) and so its box.
- An Enemy Maker clone with **"only my AI"** (replace mode) runs the AI engine instead of that think, so the break
  routine never ran. The part boxes still vanished (game side), but nothing fell, the core stayed hidden with no
  box, and the AI went on shooting "legion body" minions. Reproduced in game: bits `0x6` set, done stayed `0x0`.

**Fix (`hodai_engine.cpp`, `enemyclone.PART_BREAK`):** in replace mode the engine calls the clone's own
`0x8BF13308(this, i)` for i = 0..8 before the AI each frame, as Legion's think does. The call is checked by its
signature, as the turn function is. **Game-tested:** done follows bits (`0x6`), and after part 8 broke the core layer
showed (`+0x29` = 1). Clones built before this need **Build modules** again: the engine version changed, so the
Enemy Maker flags them.

**Ruled out:** the placement flags (Legion decodes them into part and core HP fractions, `0x8BF117E8`: `0x25025` =
25 %, 0 = 20 %), the stage def, the boss room, the class name and the shot ids.

## 4. Gergoth (Chapter 1)

- **The fight [seen]:** below 75 % HP he stomps (state 12): a ray down finds the floor he stands on and sends message
  519, which breaks a fafniFloor. Then he falls (state 13), breaking every floor below, until his feet reach
  **y ≥ 1968** (hard-coded) on plain ground. That sets `+0xF3C1` ("fall done"). While it is 0, his HP is clamped to
  50 % in four places and his death is blocked. Some attack and turn tests also use the Chapter 1 tower's x values
  (3100/3530, 3280/3360/3320).
- **In a custom level without the floors** he drops to the ground at once, then stomps forever below 75 % and stays
  at half HP: he can't be beaten. The level check now says so. [game: HP written to 30 % snapped back to 50 %, "fall
  done" stayed 0]
- **Falling version [game, 2026-11-29]:** a copy of the Chapter 1 rebuild (`projects/ch1_remake.json`, the editor's
  own level: tower, 5 fafniFloors, Gergoth) played as an editor level, players started in his room. At 70 % HP he
  stomped (state 12), fell through every floor (state 13) from y 333 to y 1890 with the floors breaking, "fall done"
  turned 1, and he fought on at the bottom. HP written to 2 % then stayed (no clamp). The recipe:
  - build his tower at Chapter 1's coordinates, walls about x 3072 and 3536-3600;
  - place him at world x 3312-3360 (editor x 6624-6720), flags 0, params 0;
  - place up to 5 fafniFloor at x 3088 with params `00000000`, the top one within 100 px under him; leave their cells
    empty, because each floor writes its own solid row;
  - put plain ground at y 1968 or lower under the last floor;
  - make the room cover the whole shaft.
  Ch1's own placements (`library/stage00_00`): floors at y 364, 816, 1200, 1584, 1776; boss doors at y 1664/1856.
- **Non-falling variant:** a base-game copy whose `+0xF3C1` starts at 1 (his constructor `0x8228E608` stores 0).
  That skips the stomp and the clamps [game, 2026-11-29: HP stayed at 30 %]; the death block too [inferred]. Done:
  the Enemy Maker's "Breaks the floor it stands on" off, written by the HoD proxy (`poke ... F3C1 01`, §5). The tower
  x tests stay, so his wall reaction in state 17 fires at the wrong places away from x 3100-3530 [inferred].
- **Away from x 3280-3360 he never attacks (2026-12-06, static read of the exe; the tower x tests matter
  far more than the state-17 note above says).** The user saw the custom-level copy "@cfafni" (test level `work/hodsense_1206/mklevel_play.py`, room x
  1600-2800, placed at x 2400) "missing a lot of attacks". Cause [code]:
  - His six attacks, **actions 2, 6, 8, 10, 16, 17**, are requested in only one place: the attack chooser `82299608`
    (index `+0xF3B8` 0-5 → 6, 8, 2, 10, 16, 17; random 0-5 when the target is in his room; action 2 when the target
    is behind him). Every other request site (`ppc.py callers 82290B58`) asks for 4, 11, 12, 13 or 14.
  - The chooser is called only from **mode 2** of his per-frame decision `82298E38` (mode word `+0xF3B0`). Mode 0
    (the pause between moves, timer `+0xF3C8`) picks the next mode from his **body x** (position + model bone x):
    body x < **3280** or > **3360** (`821DCFE0/E4`) → always mode 1; inside 3280-3360 → mode 2 when the last mode
    was 1 (`+0xF3B4` = 1), so in Chapter 1 he alternates move / attack while he crosses the tower axis.
  - Mode 1 is moves only: turn (action 1) when the target is behind and he has 128 px, else action 15; with the
    target in front, walk (action 0) or action 15 by which side has more floor (`823CF748` + `8224E890`, relative to
    his floor, not fixed x). Mode 1 also holds the stomp gate (12, skipped when "fall done" is 1).
  - Mode 3 (the walk) ends when he faces left and x < 3280, faces right and x > 3360, or after 2 s (`+0xF3D0` >
    2.0 [inferred: the walk timer]).
  - **So at x 1600-2800 he only walks, turns and does action 15** (plus hit, stun and death states 3/4/5/11); none of
    the six attacks can start. "Fall done" is not the cause: with it 1 only the stomp (12) and its fall (13) go,
    which is intended. No floor check gates the attacks. [code; the game shows the same: the user's watch]
  - State 17 (a charge): while it moves (`+0xF3F4`), its front point (position + bone `+0x3C` x) outside
    **3100-3530** (`821E0138/3C`) zeroes the speed `+0xF468`, so in a room left of 3100 the charge never moves [code].
    Its wall-distance abort (< 64 px) uses `823CF748`, floor-relative [code].
  - In the chooser, a target in **another** room uses 3280/3320 again (attack 6 vs 8) [code]; irrelevant while the
    players fight him in his own room.
  - **Fix without touching the base enemy [inferred, untested]:** put his room at Chapter 1's x. Floor height can stay
    (no y constant is read once "fall done" is 1; 1968 is only the fall's landing). Inner walls at about x 3072 and
    3536 (Ch1's tower), him at x 3312-3360 (editor x 6624-6720), so his pacing crosses 3280-3360 and his charge
    stops at the walls, as in Chapter 1. No Enemy Maker setting can do it: the constants are shared exe data read by
    every fafni (an edit = editing the base enemy), and base-game copies are data-only pokes with no per-copy x
    offset. The falling recipe above also puts him at these x values, so its fight has all attacks; it is not
    needed for the attacks alone.
  - **Run logs can't confirm it yet:** `work/hodsense_1206/run/play_pl3.json` (20:55) is still the Astarte copy
    (`asyu.200`), and Game-sense records no boss state. A read of fafni `+0xF3A4` (state) and `+0xF3B0` (mode) in the
    fight log would show it: expected only 0/1/14/15 (+3/4/5) in the old room, 2/6/8/10/16/17 too after the move.
  - **Fix for every copy (user, 2026-12-06: "fix this Gergoth for everyone"; HoD proxy, built, not yet in game):**
    the five words (`821DCFE0/E4/E8` = 3280/3360/3320, `821E0138/3C` = 3100/3530) are read only by fafni's four
    functions `82295D68`, `82297470`, `82298E38`, `82299608` [code: a register-tracking scan of every lfs/lwz built
    from lis/addi over the exe, 2026-12-06]. The proxy's copy think wrapper (`bcx_think`, `FafniXScope`, since replaced by `RoomScope`, §6.2) writes them
    for the length of each Gergoth copy's think, then puts the stock values back. They are mapped from Ch1's room
    (x 3056-3568 at his rows [code: stage00_00 cells, rooms 4/9]) onto the room at the copy's position: the axis
    values keep their offset from the room centre, the charge stops their offset from the room's edges. A copy in
    Ch1's tower gets the stock values; the stock Gergoth never goes through the wrapper. (First build's log line, now
    replaced: see the Fix bullet below.) A copy should stand near his room's centre, as in
    Ch1, so his pacing crosses the axis.
  - **Live FAIL of the room-centre anchor (autoplay GX1, 2026-12-06 ~21:40, dev build bacbbc22):** test level room 3
    x 1600-3584 with a 3-cell step at x 3040-3072, copy placed at x 2600 (room centre 2592, window 2560-2640). Modes
    3:17823 0:1533 1:140, states 0/15 (walks) only; mode 2 never came, so no attack. He stayed near x 2330-2390. Why:
    mode 1 (`82298E38`) measures his wall distances on both sides (`8224E890`, which calls the collision code at
    `823C37D0`) and walks toward the side with more room. Mode 3 ends a walk after about 2 s (`+0xF3D0` > 2.0). So he
    paces around the centre of his **floor span between walls**, not the room's. The step cut that span to 1600-3040
    (centre 2320), and the room-centred window lay 240 px away.
  - **Fix (built, offline-checked, not yet in game):** Gergoth's x words anchor to his floor span:
    - the free cells on his rows 8/24/40/56 px above his feet, up to the nearest wall (a collision code below 0x40
      with bit 0x02) or the room's end; the tightest of those rows wins;
    - stock span: x 3088-3536 (Ch1 room 4's walls [stage cells: `projects/ch1_remake.json`]). Ch1's placement maps
      to exactly the stock values;
    - the test level at x 2600 gets 1600-3040: axis 2288/2368/2328, charge stops 1612/3034;
    - no span found: room anchors as before.
    Log line: "bcx: a Gergoth copy at (x, y): room x .. y .. (stock room ..) floor span L-R; first word 3280 -> V".
  - **Live FAIL of the floor-span anchor (autoplay GX1, 2026-12-06 22:30, dll edc2e1df):** log "floor span 1600-3040;
    first word 3280 -> 2288", yet modes only 0:1519 / 1:150 / 3:21489, states 0/1/3/4/5/14/15, never mode 2. What
    gates mode 2 [code, 2026-12-06, `82298E38` mode 0 at `822994F0..822995F4`]: when the pause timer `+0xF3C8` is
    spent, his **body x** (`0x70(r1)` = position `+0x58` x + the model's root bone x, `*(*(*(obj+0xF418)+0xCC)+0x14)+4`;
    the y gets that bone's +8 and +16) must lie inside `[821DCFE0, 821DCFE4]` AND `+0xF3B4` (set to 1 by mode 1, to 2
    by mode 2) must be 1; else mode 1. Mode 1 and mode 2 each last one think (both set mode 3 at once; mode 3 is the
    walk / wait that ends on the 2 s timer or when his position x (no bone) passes the window edge, `+0xF3D0`). No other word gates it: the chooser
    `82299608` with the target in his room is a random 0-5 plus the behind test (3280/3320 are read only for a target
    in another room). Mode 1's walk-or-wait pick (`8224E890`: two 4096 px collision rays, left and right, from the body;
    walks toward the side with more room, action 15 when facing the nearer wall) puts him near the middle of the floor
    span (rays hit the walls; a miss returns 0.0), but where his body x lies relative to that middle (the bone x is
    animation data, unreadable offline) decides if a window anchored to the span's centre ever catches him. It did
    not in 150 pauses.
  - **Fix (built, offline-checked, not yet in game):** for a copy not in the stock tower (span / room width not equal
    to the stock one) the proxy now centres the window pair (`821DCFE0/E4`, stock width 80) on the copy's own body x at
    every think (position + bone x read from the same chain; the word 3320 and the charge stops stay mapped to the
    span). The window then contains him at every pause end, so mode 2 follows every mode 1: he alternates move and
    attack. Log line: "bcx: a Gergoth copy: body x X (position P + bone B): attack window L-R follows it" (first four
    thinks). A copy in Chapter 1's tower keeps the stock window. If the next live run still shows no mode 2 with that
    line present, the gate is not what the code says: read `+0xF3B4` and `+0xF3C8` live.
  - **Third live FAIL (autoplay GX1, 2026-12-06 23:23, dll 0b0849d8) and the real cause [code, 2026-12-06]:** the log
    had "body x 2605.0 ... attack window 2565-2645 follows it", yet states only 0/3/4/5/14/15 and modes 0:2218 / 1:297
    / 3:42790. The gate above is right; **the wrapper was on the wrong function.** `82298E38` (and the chooser
    `82299608`) has one caller, `8228F3B8` (bl at `8228FACC`), which is fafni's **vt+0x6C**; the proxy's `bcx_think`
    wraps vt+0x70 (`8228FE90`, which reaches only the other two readers `82295D68` / `82297470`, and makes no
    virtual call to vt+0x6C: its two `bctrl` are vt+0x78 and vt+0x50). So every mode-0 gate read the stock 3280/3360
    while he stood near x 2600: always mode 1. The claim above that the think wrapper covers the four readers was
    wrong for these two. Other gates checked and clear: `+0xF3B4` is set to 1 by every mode 1 (`82299218`), 2 by mode
    2 (`82299140`), nothing else; `+0xF3C8` > 0 forces mode 0; mode 3 ends only in state 0 (frame 4) or 15 (frame 5)
    after the 2 s `+0xF3D0` or the position-x window edge, or at once in state 14; no HP, facing or "fall done" test.
  - **Fix (built, offline-checked, not yet in game):** the Gergoth copies' vtable copy also runs vt+0x6C inside a
    `RoomScope` (`fafni_vt6c`, one more thunk; checks the live slot is `8228F3B8`). The window follows his body x only
    in a vt+0x6C call that can reach the gate (mode 0, pause running, or mode 3 in state 14); walks and the think get
    the span-mapped window, so walks end at the mapped axis as in Chapter 1. New log line once: "bcx: a Gergoth
    copy's decision (vt+0x6C 8228F3B8 -> 82298E38) runs in its room too". Expected live: mode 2 after every mode 1
    (about as many 2s as 1s in samples) and attack states among 2/6/8/10/16/17.

## 5. Mini-bosses (non-boss variants), bosses made from normal enemies, and trick bosses

- **The setting:** the Enemy Maker's "Counts as the stage's boss" on every clone (`clone.boss`) and base-game copy
  (`boss`), kept only when unlike its base. The Level Editor's Custom enemies dialog has **Mini-boss → Make and add**
  for the four DLC bosses and the five base-game bosses.
- **DLC clones:** `enemyclone.clone_fixes` patches the module's one boss getter (s12, `lbz r3,61(r3); blr`, the only
  reader of +61 in all 42 official modules) to `li r3,0` or `li r3,1`. A mini-boss never takes the boss slot [game:
  two mini-boss Legions]. A clone made a boss (`-DHODAI_MADE_BOSS`) also gets the events its own code never sends
  (`hodai_engine.cpp`): +62 (boss music; the stand-in latches it) once +544 == +545, and +63/+65 once +64 (dead) is
  set; +65 goes to the exe's +467, which the stage clear reads [game: an Axe Armor clone took the slot, its music
  started in its room, it died with +63/+65 set and the boss chest came].
- **Base-game copies** (HoD proxy, `poke` lines in `hodmods/baseclones.txt`, written at the copy's factory: the
  spawn's r28 at its factory call 0x8224C6A0 is the placed name's hash): `EC 00` on the five bosses (a mini-boss),
  `EC 01` on any other class (made a boss: the proxy's think also sets +467 once +466 is set, as exe bosses do on
  defeat), `F3C1 01` on Gergoth (his fall done: no stomp and no 50 % clamp; his constructor 0x8228E608 is the only
  writer of 0) [game, 2026-11-29: a Dullahan copy took the slot and cleared the stage; Gergoth and Puppet Master
  mini-bosses had +0xEC 0 and no slot; the Gergoth copy kept 30 % HP]. A mini-boss copy gets normal-enemy HP scaling
  (the HP setter 0x82240538 reads +0xEC). The bosses' copies are data only (no AI, colours or gravity).
- **Astarte and Dracula copies** [game, 2026-11-29]: Astarte (`asyu`) is data only like the others, her record copied
  from the Pyramid Map Pack's EnemyParam01.dat record 0 (`customenemies.BASE_GAME_DLC`; the DLC is needed where the
  package is built or installed). Dracula's placed `x1dr00` is an invisible controller whose first update builds his
  three forms with their own records (50-52), so a copy keeps base stats (`BASE_GAME_BASE_STATS`); the proxy gives each
  copy its block of three net ids at its factory (the spawn does it by name for the stock one: `+0xF3A4` = manager
  `+0x288`, counter += 3). Tested: an Astarte copy boss beaten (+467), a Dracula copy boss with all three forms beaten
  (the controller's +467, the boss chest came). Dracula wakes on room plus proximity: his first form's intro reads the
  room 60 px above his floor and needs the player within 192 px across (Enemy Maker's decoding, docs/research/ai_copies/
  x1dr00.md; seen by the user, not measured), so the Astarte floor-room check doesn't cover him.
- **The boss chest:** the stage clear sends message 533 to the level's boss chest (a treasureBox of style 4, gimmick
  manager +168); the stage ends when it is opened. With no such chest the boss dies and nothing comes [game]. The
  level check flags it.
- **R. Grim Reaper, R. Queen Medusa, R. Mummy Man, R. The Creature** (Chapter 10) are not bosses to the game (only the
  base constructor's +61 store); a clone of one can be made a boss like any normal enemy.
- **Clones in clone slots don't share the stock bosses' code address:** a Legion clone and a stock Beelzebub ran
  together with no crash [game]. The level check no longer counts clones toward that rule (variants still count).
- **Trick bosses:** the intro, the Boss tag and the stage clear all follow the same boss slot, so data alone can't
  split them. Possible later:
  - the pause-map icon in a decoy room (Boss room setting, works today);
  - a hidden boss with no intro: no boss placed at load, the real boss spawned later by an enemySwitch [inferred];
  - a decoy that gets the intro while the real boss clears the stage: two placements of one clone module sharing a
    "real boss dead" flag (native code in the clone).

## 6. Fixed world-position tests in every boss, and their room-relative fix (2026-12-06)

The user (2026-12-06): every boss whose AI compares positions with fixed pixel values must work relative to its room,
**for Level Editor / Enemy Maker copies and clones only**; the stock enemies stay as they are.

**How it was found [code]:** a register-tracking scan of each boss's code (exe: the class's ctor up to the next
class's; the classes' factories are the name table at 0x821DDCD0..; DLC: the recompiled modules) for float loads from
the image's read-only data (`lfs`/`lfd` and the 16-byte splats loaded with `lvx128`), the values over ~100 px followed
by a compare with a position, a body point or a target point, each read in the recompiled C. Speeds, timers, random
ranges and distances (`|dx| < k`) were dropped. Each kept word's other readers were listed over the whole exe, and a
direct-call closure from the boss's code checked that no other class's reader of a shared word can run inside it.
Notes and scripts: side-session notes `boss-fixedx-*.md`.

**Clean (no fixed world position in their AI) [code]:** Astarte (`asyu`: offsets ±300/±400 only; her earlier problem
was her floor's room, fixed by the level check, §2), Puppet Master (`puppet`: random ranges 510-650, a 5000 sentinel;
his iron-maiden and PushBox tests are relative to the maidens' points, `ai_copies/puppet.md`), Death (`death`: 666 is a timer wrap, 5000 a sentinel; map size via 0x82592800), the
Dracula controller (`x1dr00`, 9000 is a nearest-search start) and his first form (304/480 are speed caps).

### 6.1 Per boss (exe)

Stock fight rooms (library/stage00_NN, room id = the cell word's high byte; px): Gergoth stage00_00 room 4 x 3056-3568
y 64-400; Menace stage00_02 room 16 x 560-3152 y 656-1984 (floor at y ~1984), placed at (2400, 1880); Brauner
stage00_05 room 26 x 3152-3824 y 448-640, placed at (3696, 608); Dracula stage00_08 room 2 x 64-576 y 208-512 (centre
x 320), placed at (320, 400). (Placement x as the game reads it, the level file's x / 2.)

| Boss | Function | Word (value) | Compared with | What it does | Elsewhere |
|---|---|---|---|---|---|
| Gergoth | see §4 | 821DCFE0/E4/E8 (3280/3360/3320), 821E0138/3C (3100/3530) | body x | §4 | no attacks (fixed for copies: `FafniXScope`, T-proxy-gergoth-room-x) |
| Gergoth | stomp/fall `82295D68` | **vector 821F9930 (3320)** | his x (`|x - 3320|` sets the drift's sign) [code] | steers toward x 3320 while he falls | only copies that keep the floor break; `FafniXScope` does not map it yet |
| Gergoth | `822951A8`, `8229B418` | 821E0198 (1968), vector 821F99C0 (1968) | feet y | the fall's landing (§4) | only the floor-breaking copy |
| Menace | think `8229F598` → decision `822A67D0` | 821EFA70 (700, shared), 821DC928 (1050), 821DC7C4 (1400, shared) vs 821DC7CC (2350), 821DC7D0 (2650), 821EE0B8 (3000, shared) | x of two body points (`+0xF404` lower, `+0xF40C` upper: bone 5 and bone 0 in world space, written by the think) | picks his next move (+0xF4E8 = 2 near the edges, 3, or the two inner choices) by how close his body is to the arena's sides | the band test sees him "near an edge" or "in the middle" wrongly: wrong move choices [code; effect inferred] |
| Menace | `822A67D0` | 821DC7D8 (1875, ×6), 821DFEF0 (1170) | his x (+0x58) and the target point's x (+0xF414) | which half of the arena each is in: left/right moves | wrong side picked [code] |
| Menace | `8229EBA8` | 821DC928 (1050), 821DC7D0 (2650) | the target point x (+0xF414) | **clamps his target x to 1050-2650** | he walks toward x 1050-2650, out of a room elsewhere [code] |
| Menace | target pick `822AB0C0` | vectors 821F9610/9620 (point 1020,1360), 821F9600 (1050), 821F95C0/D0 (2410,430), 821F95E0/F0 (1540,415) | — | fixed aim points (the default one while +0xF760 is 0) | aims at the stock arena's spots [code] |
| Menace | `822AB0C0`, `8229E898`, `8229EBA8` | rects via point-in-rect `822ABC00(pt, x0, y0, x1, y1)`: (570,1800)-(2930,2000) [821DC918, 821DC920, 821DC91C, 82103664 (2000, shared)], (550,1250)-(900,1800) [821DC908, 821DC910, 821BD808 (900, shared), 821DC920], (2189,270)-(2625,450) [821DC8F8, 821DC8F0, 821DC8FC, 82103C28 (450, shared)], (1460,270)-(1615,450) [821DC8E8, 821DC8F0, 821DC8EC, 82103C28] | players' / target points | which player he goes for, by where they stand in the stock map (the floor band, the left ledge, the rooms above); the rects are tested only on an online host (offline 822AB0C0 returns his target handle +44's position). Copies online: the four tests (return addresses 822AB388 / 822AB420 / 822AB4E4 / 822AB4F8) get the copy's rects from the hub hook "menace-rects" (`tools/hodproxy/lastrects.h`, 2026-12-08) | no player matches: falls back to the default point [code; effect inferred] |
| Menace | `822A9770` | 821DFA74 (1987) | the candidate target's y | refuses targets below y 1987 (under the stock floor) | in a room lower than y 1987 he can't target anyone [code] |
| Menace | `822A7700` | 821DC920 (1800) | a point's y | y above 1800 → a different branch | [code; effect not traced] |
| Brauner | think `8226A990` → intro `8226B0B0` | 821DD554 (3169), 821DD55C (464, shared), 821DD558 (3808), 821DD560 (624, shared) | the **target player's position** (+96/+100) | his intro's next step (then `82224210(5, 0)`) waits until that player stands inside (3169,464)-(3808,624) = his room less 16 px at each edge | **never starts** [code; "never starts" inferred from the state gate] |
| Brauner | `8226B498` (×5) | 821E01F4 (594); vector 821F8BC0 (464) | his sprite 0's world y (`822400E0`) | a height test before a rect test (state 4) | wrong branch [code; effect inferred] |
| Brauner | think → `8226B498`, `8226AD30`, `82271420`; vt+0x6C `82269CC0`; vt+0x24 `82269628` | .bss 8291F51C (3488.5), 8291F520 (544), 8291F514 (3568), 8291F518 (544): made once at boot by static initialisers `827D33B8..827D3430` (size × 0.5 + corner: 480/160/639/160 at 828F6084..90 on 821DD544 3328, 821DD54C 464, 821DD554 3169, 821DD55C 464); no other reader | his position (atan2 toward the centre), a child's x clamp (centre ± 639 × 0.35), his paintings' draw point | his moves head for the stock arena's centre ± 639·k: **he leaves the copy's room for x 3285 / 3692** (BRC-B live, 2026-12-07) | fixed: in kBrauW, vt+0x24 / vt+0x6C wrapped (B-proxy-brauner-copy-leaves-room) [code] |
| Brauner | `8226AD30` (think) → state 2 steps 3-4 in `8226B498` | .bss point pairs 8291F54C (3696, 550) and 8291F554 (3281, 550), made at boot by `827D3570` / `827D35B8` from vectors 821F9B10/20/30; read only by `8226AD30` (an `ld`, missed by the first float-only scan) | his x vs 8291F51C picks the far perch, copied into his flight target +0xF52C; `82534650` smooths +0xF4DC toward it | **he flies to the stock perch x 3281 / 3696** (BRC-B live 11:43, every think mapped) | fixed: in kBrauW (B-proxy-brauner-copy-leaves-room) [code] |
| Brauner | vt+0x6C `82269CC0` → children class 821EA800 (ctor `824A22D8`, update `824A2638`) | 821DD560 (624, shared) passed to the child's vt+148 → its +404 | the child's y | its landing height (624 − k) | his falling children land at the stock height; not his position, left stock [code; effect inferred] |
| Dracula, 2nd form | pick `822808F8` (from vt+0x6C → `8227E198`) | 821D7AA4 (200, **shared**), 82103C28 (450, shared), vector 821F90C0 (320) | his x | his move pick; documented in `ai_copies/x1dr00.md` | always the "near a side" table: never move 5 [code] |
| Dracula, 3rd form | brain `82285360`; big attacks `82286FB8`, `82287360`; fire pillar `82287A58` (vt+0x6C) | vector 821F90C0 (320) | his x (`|x - 320|`) | the brain slides toward the roomier side while >64 px from 320; the three big attacks first walk to x 320 and fire only within 8 px | **the three big attacks never fire**; he slides into a wall [code; effect inferred]. Copies: the walk to 320 is made again toward the copy's room centre (`dra3walk.h`, 2026-12-07; C-proxy-dra3-walk owed); the brain's slide is still stock (T-proxy-dra3-brain-slide) |

### 6.2 The fix for base-game copies (proxy, per copy, for the length of its own code)

Generalise `FafniXScope` into one table: per class, the stock fight room (left, top, right, bottom) and rows
`{word, stock value, lanes (1 scalar / 4 vector), axis x|y, anchor left|centre|right|top|bottom}`; for a copy only,
write `copy room edge + (stock value - stock room edge)` (anchor centre: from the centre) before the wrapped code and
put the stock value back after it. A copy in a room the size of the stock one gets exactly the stock behaviour; a copy
in the stock room maps onto the stock values.

- **The copy's fight room:** the room at its position (every stock boss stands in its fight room). Rooms come from the
  stage's cell words, as `stage_room_row` does; use the room's full extent (left/right along the copy's row,
  top/bottom along its column).
- **Anchors:** Gergoth as built. Menace: x from the room's left edge, y from its bottom (his floor). Brauner: x from
  the left edge, y from the bottom. Dracula: x from the room's centre (320 is the stock room's centre; 200/450 keep
  their offsets from it).
- **Where to wrap:** Gergoth, Menace and Brauner: their think (`kBaseClasses` think: `8229F598` Menace, `8226A990`
  Brauner; every hit is reached from it). Dracula: his 2nd and 3rd forms are **not** in `kBaseClasses` (only the controller is),
  and the hits run from vt+0x6C, not the think. Wrap `822808F8` itself for the 2nd form (the shared 200 at 821D7AA4 is
  also read by the effect helper `82228938`, which the forms' update can reach through `82228D38`; nothing inside
  `822808F8` reaches it), and DRA3's update (vt+0x6C `82283288` and think `82284478`) for vector 320 (read only by
  DRA3, `822808F8` and `823BBD48`, which DRA3 can't reach). A form belongs to a copy when its +0x228 net id is in the
  copy controller's block (+0xF3A4 .. +2, which `bcx_factory` gives each copy).
- **Shared words:** 700, 1400, 3000 (Menace), 624/464 (Brauner), 2000/900/450 (Menace) are read by other classes too,
  but none of those readers is reachable (direct calls) from the boss's own code [code]; virtual calls were not
  followed, so the proxy should still map only inside the wrapped code.
- **Room size:** the mapped values assume a room at least the stock size (Menace 2592 x 1328, Brauner's fight room
  672 x 192, Dracula 512 wide); the level check should say so for copies of these bosses (Level Editor `BOSS_NEEDS`
  and the copy check).

Status: **built, offline-checked, not yet in game** (2026-12-06, `T-proxy-boss-room-consts`; check
`C-proxy-boss-room-consts`). `hodproxy.cpp`:
- **`RoomTable` / `RoomScope`** replace `FafniXScope`. Each table holds the stock room and its rows as listed in §6.1,
  including Gergoth's vector 3320 `821F9930`.
- **Checks before any write:** every word (each vector lane) must read its stock value, or that table is off with a
  log line. Pages that are not writable are made writable once.
- **The copy's room** is the room at its +0x58/+0x5C, found again at each wrapped call (no cache): x along its row, y
  along its column. Menace's aim points: 821F95E0 = 415 (y) and 821F95F0 = 1540 (x) [code: image bytes].
- **Nesting:** a nested call of the same table leaves the outer mapping in place.
- **Gergoth, Menace and Brauner** copies: around their think (`bcx_think`).
- **Dracula:** each think of a copy controller looks up its 2nd and 3rd forms through its handles +0xF3BC / +0xF3C0
  (`handle_obj`) and gives each form a copied vtable:
  - x1dr01: vt+0x6C wrapped;
  - DRA3: vt+0x6C and its think (vt+0x70) wrapped;
  - three more boot thunks.
  The stock Dracula's forms keep the stock vtables.
- **Log lines:** "bcx: <boss> copies' room values: ready (N words)", "bcx: a <boss> copy at (x, y): room x .. y ..",
  "bcx: a Dracula copy's 2nd/3rd form ... runs in its own room".

The direct-call closure from x1dr01's vt+0x6C reaches the pick 822808F8 but not the effect helper 82228938 (the other
reader of the shared 200) or 823BBD48. DRA3's vt+0x6C and think reach none of them [code].

The game check passed (2026-12-07): the Level Editor's notes for these bosses' copies name the room size they need
(`BOSS_COPY_ROOM`, `BOSS_COPY_NEEDS`), and its level check warns when a copy's room, along its own row and column, is
smaller; the stock bosses' notes keep the stock coordinates (`T-editor-boss-room-notes`, suite `tests/bosscopyroom.js`).

### 6.3 DLC modules (all 42 read) and the clone fix

Only Ryukotsuki and the Fuma trio read fixed stage positions [code; full table: side-session notes
`boss-fixedx-dlc.md`]. Legion, Beelzebub, R. The Count (+ DraPet), R. Grim Reaper (measures its room's edges),
R. Queen Medusa, R. Mummy Man, R. The Creature, the Fuma trio's other code and every other module are clean.

| Boss | Function | Word (RVA, value) | What it does | Elsewhere |
|---|---|---|---|---|
| Ryukotsuki | form 1 `8BF13138` | 0x1CEC 3724, step 0x1DA8 62.29 | vanish: x = 3724 + n × 62.29 (n = rand & 7) | reappears at the stock x, outside his room [code] |
| Ryukotsuki | form 3 `8BF14140` | 0x1CE0 **4055** (new) | left of it: always the 16 px steps; right: one of two other moves | choice only [code] |
| Ryukotsuki | steps `8BF14800` | 0x1CE4 3880, 0x1CE8 4170 | the step **turns back** when the next x leaves the band (it was noted as a gate) | shuffles one step back and forth [code] |
| Ryukotsuki | sword rain `8BF15210` | 0x1D0C 3710, 0x1D10 4180 | a sword (0/86, 0/88, 0/89) falls only where the player's x ± k × 60 is in the band | **no swords** [code] |
| Ryukotsuki | — | 0x1CF0 4160 | unread (the last vanish x) | — |
| Decapiclops, Oxocutioner, Chimyriad | setup | partner points (608,688), (3872,1248), (416,1624) | finding the partners | handled by the clone engine's `fuma_link` [game, 2026-12-03] |
| Decapiclops `89193C10`, Oxocutioner `892136C0`, Chimyriad `89293A10` | heads | 0x1D74 (352,1584/1616), 0x1F98 (3952,1120/1152), 0x1D24 (576,624/656) | when a partner goes: object 0/89 at that fixed point (a sparkle [inferred]) | appears at the stock stage's spot; visual only: 0/89 is `DLLShotSoulFumaRyukibi`, mode 5 at these points is a frozen background-layer picture with no hit code [code, 2026-12-07; frames' attack boxes not read] |

Stock rooms (stage00_11): Ryukotsuki room 11 x 3664-4288 y 544-816, placed at (4128, 768).

**Built (2026-12-06): Ryukotsuki clones** (`enemyclone.ROOM_X`, `hodai_engine.cpp` `RoomXScope`, `-DHODAI_ROOM_X` /
`HODAI_ROOM_X_IMAGE` from `enemymodule`): for the length of each clone's think (every mode, from the top of
`HODAI_THINK`) the clone image's seven words hold the stock value + (centre of the room at its position − 3976, the
stock room's centre), then the stock value again. Each placement maps to its own room; a clone in his stock room
keeps the stock values; the stock one and his variants (the stock module) are untouched. Off when a word doesn't hold
its stock value or its page can't be made writable. The room is the cell row at his position (y − 8, − 32, then y).
The step 62.29 is kept: a room narrower than 624 px puts some spots outside (the Level Editor warns). Compile-checked
(a Ryukotsuki clone module built with it; it imports VirtualProtect); **not game-tested** (`C-em-ryukotsu-room-x`).
Changes the engine version: existing clone modules are flagged for **Build modules** again.
**Scaled 2026-12-09** (B-em-ryukotsu-room-x-rain-no-rocks): shifting alone left the 470 px rain band in the middle
quarter of a 1856 px room. The bands and the pick (0x1CE0, 0x1CE4 / 0x1CE8, 0x1D0C / 0x1D10) now cover the same share of
the room as in stock (new centre + (stock - 3976) x width / 624; `hodgame::room_x_word`); the vanish spots still shift.
A room of the stock width gets exactly the shift. Offline test `tools/enemyai/roomx_test.py`; not game-tested.

**Not fixed:** variants of Ryukotsuki and of the Fuma trio (the stock module: no per-variant code), and the Fuma
sparkle points (visual only, dropped: `T-em-fuma-sparkle-points`).
