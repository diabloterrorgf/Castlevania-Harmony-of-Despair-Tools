# Game tests owed by the Enemy Maker session (no launches until the user says so, 2026-11-14)

**Frozen 2026-12-06 (to-do migration M5, `docs/research/TODO_TRACKING.md` §7): history only.** Its still-open items are rows `C-em-<n>` in `docs/research/TEST_STATUS_INDEX.md`; add new owed checks there, not here. Nothing below is deleted or updated any more.

1. (clone-kit part tested 2026-12-05: bat PASS, Gaibon no box under a ceiling lower than its 72 px box, flew on through a wall meanwhile as designed; re-check with a ceiling at row 40 PASS 2026-12-05 slot 21, Dracula mode 1/2 stand PASS; Legion not run; see results) (triage 2026-12-05: STILL OWED, single PC (never run; walls-off items 151/163/169 are not this check)) Flyer walls box check: a bat/Gaibon/Legion clone turning walls on at floor level, beside a wall, under a low
   ceiling; landing with gravity on; walls off/on retry; Dracula (mode 1 and 2) standing on floors.
2. (triage 2026-12-05: still owed, low priority (never run: the presets need DLC modules)) Official-AI presets: Medusa Head wave, Count Dracula, Merman leap, shot angles/speeds (skeleton, axe armor,
   Gaibon, Ukoback, Legion, Beelzebub), jumpers' heights, flyers diving below floors.
3. (triage 2026-12-05: done in part (game-test-results.md part 2 row 23: a zombi copy shooting every frame, no crash); the 3-a-frame / 8-a-second count is not measured) Shot cap: a clone with a tight shoot loop (at most 3 a frame, 8 a second; no slowdown or crash).
4. (triage 2026-12-05: done in part (non-zombie classes ent, armc02, axe_am, halfh, fm68, buer ran on Wrexxial in parts 5-8); the second-stage half is items 16 / 20) Base-game copies other than the zombie (a skeletal class such as ent/troop, armc02 bat), and a second stage in
   one game session ("present" path); both recomps.
5. (triage 2026-12-05: OBSOLETE (Play puts the proxy beside the game at every launch now, parts 32 / 34; the refusal path was rewritten)) Play refusal for base-game levels without the proxy / with a stale modules.txt (in game: the level starts only
   when the proxy is set up for the game version).
6. (triage 2026-12-05: NEEDS THE USER (the portable Microsoft-components path needs the user to accept Microsoft's license; the kit itself was set up in part 29)) Clone kit on Wrexxial: a kit made on a non-system drive without 8.3 names (CMake run there), and the portable
   Microsoft-components path for players without Visual Studio (needs the user to accept Microsoft's license).
7. (tested 2026-11-15: PASS in use (fast Play 11.2-11.6 s all night; minors not targeted), see results) Fast Play after the round-22 minors (A-F) on both recomps (cursor fallback, title box).

## Base-game clones, phase 1 (AI + own sprites through per-object vtable copies; added 2026-11-14)

Code: tools/hodproxy/hodproxy.cpp ("bcx"), tools/enemyai/hodai_exe.h; docs ENEMY_DLLS.md 7.5, ENEMY_AI.md 4.
Each on both recomps (Wrexxial v0.6.0, Dojutsu release runtime); close the game after each run; fast captures or
memory reads for behaviour.

8. (tested 2026-11-15: FAIL at boot with the 02:28 proxy; retested with 02:57: PASS, see results) Boot and first stage: hodproxy.log shows "bcx: 129 thunks made (828CC8C8..)", "43 vtables copied", the settings
   lines ("bcx: zombi.190: AI beside its own, own sprites"), "added (our factory: its own settings)". A bctrl to a
   thunk address really reaches our wrapper (Wrexxial: the exe's own table slot; Dojutsu: the host registry).
9. (tested 2026-11-15: PASS (mechanics), see results) Regression: a data-only zombi.<pp>0 (no AI, no colours) behaves exactly as before (map value = the class factory).
10. (tested 2026-11-15: PASS, see results) Mode 1 on zombi with an empty-ish AI: it walks and attacks exactly like an original zombie beside it; memory:
    the original's obj+0 is still 0x821E55F0, the clone's is the copy; "object ... made with the copied vtable".
11. (tested 2026-11-15: PASS, see results) Mode 1 movement AI (move toward / forward / hover, face, jump, gravity/walls) on zombi, armc02, axe_am: the AI's
    velocity wins after the class's own think; facing (+120) flips the sprite; on_ground (sub_82240348) answers right.
12. (triage 2026-12-05: superseded by items 24-26 (part 2, PASS partial) and parts 3-6; nothing left to run) Mode 2 on zombi, ya_skl, axe_am, armc02: visible at the start (the zombie's own rise does not run), anim N plays
    (sub_8225CEC0 arguments, phase 2: loop as the class's code plays N, force 1, r7 1, start time 0.0), anim_done
    fires, attack N hurts players (frame hitboxes through the class's vt+156), the bat floats (gravity off), the
    death plays (own think while +466). (Superseded in part by 24-26 below.)
13. (tested 2026-11-15: PASS (log; colour not seen in frames), see results) Own sprites on zombi and armc02 (and minoHD for the mino_HD stem, cyupa for a partial one): recoloured next to
    stock originals in the same stage; the log shows "draws from DLCnn:data/opd/enemy/<class>_<pp><k>/p_<stem>.opd";
    the device-qualified path through sub_8225BF80 loads (no stock fallback); derived _idx.dds/_uv.uvb found;
    extra parts (sub_82242C88) from our path; obj+0x17 put back (no side effects).
14. (tested 2026-11-15: PASS partial (HP from record only), see results) Kill a clone of each mode: HP from its record, kill count at its own index, the destructor runs through the
    original slot 0 (leaving the stage and returning: no crash).
15. (tested 2026-11-15: PASS, see results) A spawner of clones (group path sub_822498E8 -> sub_8224CA78 -> our factory thunk).
16. (triage 2026-12-05: STILL OWED, single PC, for base-game copies (only the from-scratch Snort did a second stage, parts 19 / 20)) A second stage in the same session (copy block persists; "present" / "now with its own settings"; settings
    file re-read when changed between stages).
17. (triage 2026-12-05: still owed, low priority (needs a launch outside Play, which rewrites the file)) (tested 2026-11-15: NOT RUN (Play rewrites the file), see results) Without the proxy: the enemies are missing, nothing crashes. With a hand-damaged hodmods\baseclones.txt: the
    line is refused in the log and the clone appears data only.
18. (tested 2026-11-15: PASS, see results) say "..." in an AI writes "ai <obj>: ..." to hodproxy.log (at most 200 lines).
19. (triage 2026-12-05: STILL OWED, single PC (never answered; ENEMY_AI.md still has the revive question open)) Zombie revival with mode 1 (and mode 2): kill a zombi clone with an AI and let it rise again. Does obj+466
    (dying) go back to 0 when it revives? If it stays set, mode 1 runs no AI after the first death (the AI rests
    while +466 is set): then the revive needs another signal. Memory reads of +466, +152 (HP) and the AI's state.
20. (triage 2026-12-05: STILL OWED, single PC (run with item 16)) Stage entry and AI state: a second stage in one session, and a clone object alive across a stage entry (if
    there is one: the proxy keeps the state of an object that still holds its handle and record, drops the rest,
    and a new object at an old address starts fresh). Check that clones in the second stage start their AI from the
    beginning and that nothing left from the first stage runs with a stale state.
21. (triage 2026-12-05: NO GAME NEEDED (can't be forced: the tools refuse such a package; part 25 item 223 covers the stock-look fallback)) Own sprites failing midway (hard to force: a package whose copied folder lacks p_<stem>.opd is refused by the
    tools now): the clone is drawn in the stock look, never invisible and never half from our folder.

## Base-game clones, phase 2 (shoot, probes, patrol, walls, the four replace classes; added 2026-11-14)

Code: hodai_exe.h (engine 2), hodproxy.cpp (bcx_shoot, the probe services, kNoCollision, kReplace loops); docs
ENEMY_AI.md 4.2-4.6. Same rules: both recomps, close the game after each run, fast captures or memory reads.

22. (tested 2026-11-15: FAIL at boot with the 02:28 proxy; retested with 02:57: PASS, Wrexxial (03:40 build): PASS. see results) Boot: hodproxy.log has none of "probes are not the ones the tools know" / "shot path is not the one the tools
    know" (the first-stage code checks pass on both recomps).
23. (tested 2026-11-15: PASS partial, see results) Shoot from a base-game clone: mode 1 zombi with `every 2: face player; shoot "axe" speed 3 angle 20` (Origins
    installed): axes fly from (x+16, y-26) toward the player and hurt (attack power from the clone's +168); log
    "bcx: a zombi clone fired shot 0:61"; the shot's owner handle is the clone's (no crash when the clone dies while
    its axes fly, when the axes hit, when leaving the stage). Then a tight `while 1: shoot` loop: 3 a frame, 8 a second,
    no slowdown. Then a shot whose DLC is not installed (e.g. "legion fire" without that DLC): nothing fired, the
    log line "shot 11:100 is not installed", no crash. Also from armc02 (a flyer) and axe_am in mode 2.
24. (tested 2026-11-15: PASS, Wrexxial: PASS. see results) wall_ahead / ledge_ahead and patrol: mode 2 zombi / axe_am with `move patrol 1`: turns at walls and at the ends
    of a platform, not in the open, not on slopes or half cells by mistake (the probe sizes (+-10, -14) / (+-12, +6)
    are the DLC walkers': check they fit these classes' sprites); `say` of the sensors to the log while walking at
    a wall; the bat (mode 2 patrol) turns at walls only. Probe sizes per class may need tuning.
25. (tested 2026-11-15: PASS, see results) Walls on / off: zombi mode 2 `walls off` (falls with the engine's gravity, passes through floors), `walls on`
    again in the open (stands on the floor again); the bat with `walls on` / `jump`: nothing changes (no collision of
    its own); a walker turning walls on inside a wall: frozen in place until walls off (known limit, as DLC walkers).
26. (tested 2026-11-15: PASS partial, see results) The four replace classes, phase 2 corrections: zombi in mode 2 shows its body once activated (it is not
    invisible underground; its touch box hurts in state 4); `anim 0` raises it, `anim 1` walks (looped), `anim 2`
    sinks; ya_skl anim 0/1/2 (all looped), axe_am 0/5/8 looped, 1/2/4 once; the bat's fixed touch box in state 0
    hurts (its sprite's alpha byte at the start is >= 127.5); attack N plays once and anim_done then reads 1.
27. (tested 2026-11-15: PASS partial, see results) The activation wait: a clone placed far from the player (sprites loading late) does nothing until activated;
    mode 1 runs only its own think meanwhile; no fall through the floor at the start (phase 1 could turn collision
    on before the box existed).
28. (tested 2026-11-15: PASS, see results) (review round 34) on_ground the right way round: a mode 2 zombi / axe_am with `say` of on_ground: 1 standing,
    0 in the air (a jump, a fall after walls off); `jump 50` only from the ground; patrol turns at a platform's end
    only while standing. Read sub_82240348's answer (1 = airborne) once in memory to confirm.
29. (tested 2026-11-15: PASS, see results) (round 34) the wall probe per class: read each collides-class clone's wall points (+320/+324, count +428) once
    activated (memory read) and check the probe sits 2 px past the outermost one: wide classes (minoHD, axe_am,
    frank, ...) turn at walls with patrol and read wall_ahead 1 when stopped against a wall; narrow ones (zombi,
    ya_skl) too; a class whose count is 0 uses the fixed 10 px. The probe height (the outermost point nearest the
    points' mean) must not hit the floor on slopes or half cells.
30. (tested 2026-11-15: PASS (bat), see results) (round 34) the 15 without collision (bat, ghosts, ...): `gravity on` changes nothing (+285 untouched), patrol
    keeps flyer rules (no ledge turns), probes at the flyer's height.
31. (tested 2026-11-15: FAIL at boot with the 02:28 proxy; retested with 02:57: PASS, see results) (round 34) the phase 2 code checks now fail closed: item 22's two log lines (now ending "(or ... code can't be
    read)") must stay absent on both recomps, i.e. the image's code words are readable there; if they appear, probes
    or shots are off in the game. (Round 35, from the runtime sources: both rexglue SDKs load default.xex through
    XexModule, decompress the whole image in place at 0x82000000+ and protect the code pages read-only, which the
    proxy's readable() accepts, so the words at 0x8225B0xx / 0x82252Cxx should be present. What to look for: the two
    lines absent at the first stage; if one appears, read the dword at the named pc (e.g. 0x8225B0F0 for the right
    wall probe's bl) with a memory read once in a stage: 0 / unreadable means the image is not mapped there, another
    value means the code differs from TU2.)
32. (tested 2026-11-15: PASS except succ mode 1 patrol: FAIL (jitter at wall), see results) (round 35) ledge from the feet points: mode 2 ya_skl (or YA_SK7) and axe_am with `move patrol 1` on a long flat
    floor walk straight on (no turning every frame; before the fix they jittered in place) and turn at the platform's
    ends with their feet still on it; read +432 (feet count) and +400/+404 (feet) once activated: the skeleton's
    feet y should be 18, the axe knight's 24; `say` of ledge_ahead reads 0 mid-floor. Also succ / cyupa / fm68 /
    halfh / minoHD in mode 1 with a patrol.
33. (tested 2026-11-15: PASS partial (tall class not run), see results) (round 35) walls at every wall point: a mode 2 zombi with `move patrol 1` walking at a one-tile block on the floor
    turns there (before: walked into it and stood against it); the same at a full wall and at a ledge-high step.
    A tall class (a box >= 164 px, 11 wall points: read +428 = 11) still stands on its feet and turns at walls.
34. (tested 2026-11-15: PASS partial, see results) (round 35) the wall-hit flag +277: with `say` of wall_ahead, a patrolling clone pushed against a wall reads 1 in
    the frame after the push (+277 1 in a memory read right after the collision), and turns only once (no flip back).
    Check +277 is 0 again the frame after it moved away.
35. (tested 2026-11-15: PASS, rise only 24-31 px, see results) (round 35) jump: mode 1 axe_am / zombi `jump 50` jumps and comes down (the class's own gravity on) and the class's
    own gravity toggles still work afterwards; mode 1 on a class while its gravity is off: no jump; eye / syoku (own
    collision off): `jump` does nothing (does not rise for ever); mode 2 zombi `jump 50` still jumps and lands.
36. (tested 2026-11-15: PASS, see results) (round 35) anim_done: mode 2 zombi `attack 1` then `if anim_done: say "stale"` in the same think: nothing said; a
    combo `attack 1 / while not anim_done: wait 0 / attack 2` plays attack 2 only after attack 1 ended.
37. (tested 2026-11-15: PASS, one ledge blip going up, see results) (round 37) patrol over 45-degree slopes: mode 2 zombi, ya_skl and axe_am with `move patrol 1` (or 2) on a stage
    with slopes up and down (Ch1: in the editor's ch1_remake, cells 24..27 row 99, 129..130 row 23): they walk up
    and down without turning (before: stuck turning at the foot of every slope up, and at the top of every slope
    down), and still turn at a one-tile block, at a wall and at a real ledge (a drop of 16 px or more) with their feet
    still on the floor. `say` of wall_ahead / ledge_ahead reads 0 on the slopes. Also a 22.5-degree slope (0x81 /
    0x85 / 0xA1 / 0xA5 cells: ch1_remake 87..90 row 73). Look for no log line "the cell type query is not the one the tools know".
38. (tested 2026-11-15: PASS (8.0 px), see results) (round 37) going down a slope the clone is in the air for a frame or a few (+294 1): read +294 and y while a mode
    2 zombi walks down a 45-degree slope: if it floats more than 8 px over the slope (slow game gravity), ledge turns
    at the slope's foot can be missed (the engine counts it as standing only within 8 px over a floor).
39. (tested 2026-11-15: PASS, see results) (round 37) walls on without feet points: a mode 1 syoku / fm68 clone with `walls on` stays on the floor (its own
    code turns collision off and zeroes its counts: the engine leaves +293 off then; before it fell through the floor);
    a skeleton clone with `gravity off` and `move patrol 1` reads ledge_ahead 0 on flat floor (`say`).

## Review round 38 (the parity review: the game's own rules in both engines; added 2026-11-14)

Code: tools/enemyai/hodai_game.h (shared), hodai_exe.h + hodproxy.cpp (base-game clones), hodai_engine.cpp (cloned
DLC modules: rebuild them first, the engine number changed). Docs: ENEMY_AI.md 1 "The game's movement rules", 4.2.
40. (tested 2026-11-15: FAIL with 02:57 proxy, PASS with 03:13 (shield fix), Wrexxial (03:40 build): PASS; Dojutsu 04:47 build: PASS. see results) Facing flip (base-game clones): mode 2 zombi / ya_skl / axe_am with `move patrol 1` between two walls: after each
    turn the drawn sprite faces the way it walks (before: it walked backwards after every turn); `face player` /
    `turn` likewise; a shot (`shoot "axe"`) leaves from its front. Mode 1 (zombi, axe_am): the class's own turns as
    before, the AI's `turn` mirrors it once. Read sprite +0x30 of the clone's first sprite of +260 (begin +264): 2
    facing right, 0 left; since round 39 only that one turns (as the game's own sub_82242960 / sub_82242A88), and on
    the axe knight also the first sprite of +244 (begin +248, its weapon part). Check that a class's other sprites
    (if any are drawn) do not look wrong after a turn; if they do, round 38's "every sprite of both lists" was right
    for them. No log line "the sprite's flip store is not the one the tools know".
41. (tested 2026-11-15: PASS, Wrexxial: PASS. see results) Jump height, both engines: `jump 48` (and 96) on flat floor next to a wall 3 tiles high: the feet rise 48 px
    (3 tiles), about 0.8 s in the air for 48 (round 39's gravity, t^2 factor 0.4); read y per frame (fast captures or
    memory reads), not screenshots. The
    old speed was measured on 2026-11-13 as "about 50 px, about 1 s in the air": the air time fits the review's model
    (old speed: 74 px, 0.98 s), the height did not; this settles which. If the height is wrong, the gravity factor
    +232 (k) of DLC stand-ins and exe classes is the first thing to read.
42. (tested 2026-11-15: PASS from frames, see results) Wide DLC walkers at walls (rebuilt modules): Warg, Slogra, Panther, Higuruma and Kyokotsu clones with
    `move patrol 1` between walls turn at each wall without pushing it (before: stopped 1-16 px short and pushed; the
    Warg preset for ever); also an 8 px half block (0x33) on the floor. Ryukotsu turns a few px before it touches.
43. (tested 2026-11-15: PASS from frames (slope part not run), see results) Slogra patrol (rebuilt module): mode 2 Slogra with `move patrol 1` on a long flat floor walks straight (before:
    ledge every frame, jitter) and turns at the floor's ends; on a 45-degree and a 27-degree (two-cell) slope down,
    a DLC zombie clone walks down without turning (before: a false ledge at the top).
44. (tested 2026-11-15: PASS, see results) The DLC engine's own exe queries: no crash, both recomps; patrol turns at walls and ledges as in 42/43 (if not,
    the code check failed and it fell back to the old mailbox probes: then walkers behave as before round 38).
45. (tested 2026-11-15: PASS, see results) anim_done on loops (base-game clones): mode 2 ya_skl `anim 0` (looped) then `if anim_done: say "cycle"`: said
    once per cycle; `attack 1` on the axe knight: anim_done once it ends.
46. (tested 2026-11-15: PASS (scripted home), see results) Home (base-game clones): mode 2 ya_skl with the chaser preset: after chasing it walks back and stops at its start
    (before: `distance(home) < 8` never held, the spawn point lies 19 px over where the activation's snap puts it).
47. (tested 2026-11-15: PASS, see results) Step cap: `move forward 20` moves 8 px a frame (fast captures), no faster.
48. (tested 2026-11-15: PASS, see results) Fall-through flag: a dula00 / ent clone (mode 1) with patrol over one-way platforms (if they set +300 there):
    ledge_ahead follows what the game does to its feet.

## Review round 39 (added 2026-11-15)

Code: hodai_game.h (gravity t^2 factor 0.4 from 0x821C497C, jump with the gravity scale and the whole-step cap,
kJumpMax 1700, no ledge while rising), hodai_exe.h + hodproxy.cpp (rebuilt; the drawn flip), hodai_engine.cpp (DLC
modules: rebuild them, the engine number changed). Docs: ENEMY_AI.md 1 "The game's movement rules", 4.2.
49. (tested 2026-11-15: PASS, Wrexxial: PASS. see results) Zombie placed facing right, "only my AI": a zombi clone (mode 2, e.g. `move forward 1` or `move patrol 1`) placed
    facing right in the level: drawn facing right from the moment it shows, walking right (before: drawn facing left
    while it walked right, until its first turn). Read +120 (> 0) and +0x30 of the first sprite of +260 (2) in the
    first frames (fast memory reads). The same zombie placed facing left: drawn left. Mode 1 for comparison: its own
    think turns it as before.
50. (tested 2026-11-15: PASS, see results) Persephone (pros, +232 = 0.5) and Cave Troll (cyupa, +232 = 0.7) jump height: mode 1 clones (they are not replace
    classes) with `every 3: jump 48`: the feet rise 48 px, not 94 / 68 (the old engines' k = 1 speed under their weaker
    gravity); read +232 first (expect 0.5 / 0.7 after the activation / in the think), then y per frame. If +232 reads
    1.0 there, the class's store is elsewhere and the engine's reading is still right (it reads +232 live).
51. (tested 2026-11-15: PASS, see results) Running jump: a zombi clone (mode 2) with `move forward 8` then `jump 96` on a long flat floor: the feet rise 96
    px (before: about 86, the game's step cap shortens the rise when the run and the jump add up past 8 px a frame).
52. (tested 2026-11-15: PASS, see results) Short hop over a floor edge: a mode 2 zombi with `move patrol 2` and `every 1: jump 6` walking off a ledge: no turn
    on the way up of a hop that starts over the floor (before: a ledge could be reported mid-hop and it turned).

## Review round 40 (round 38's minors; added 2026-11-15)

Code: hodai_game.h (fallback keeps the highest wall point, skip cells at +1, kNoCap, fall()), hodai_exe.h +
hodproxy.cpp (rebuilt: frank uncapped, +244 part turns with the body, points cached, VirtualQuery region cache),
hodai_engine.cpp (DLC modules: rebuild them; stack-room check, null stage, walls-off fall, r1-only save per query).
53. (tested 2026-11-15: PASS, 03:40 build: PASS. see results) Multi-part turn, mode 1: a halfh (and a grasha or cyupa) clone with `every 2: turn`: the second part (first
    sprite of +244) faces the same way as the body after each AI turn (read +0x30 of the first sprites of +260 and +244
    each frame); the axe knight as before.
54. (tested 2026-11-15: PASS, see results) frank (mode 1) with `move forward 20`: it moves 20 px a frame (fast captures; it has no step cap of its own), and
    `jump 300` rises about 300 px (read y per frame).
55. (tested 2026-11-15: PASS, see results) Walls off + jump: a zombi clone (mode 2) with `walls off` then `jump 48` over open space (it falls through the floor
    afterwards): the feet rise about 48 px before falling (read y per frame); the same on a DLC walker clone (Skeleton).
56. (tested 2026-11-15: PASS from frames, see results) A DLC Panther or Nomi clone with `move patrol 2`: turns at walls (both engines' fallback only matters without the
    cell query; with it, as before). Optional if the cell query's check passes in the log.
57. (tested 2026-11-15: PASS indirect, see results) Guest stack room (DLC modules): nothing to see normally; patrol still turns at walls and ledges (the queries run).

## Round 42 (turning with each class's own turn code; added 2026-11-15)

Code: hodai_exe.h (ExeHost::turn_to / axe_sync / Enemy::pdir) + hodproxy.cpp (kTurn, bcx_check_turns; rebuilt).
Each test: the clone next to an ORIGINAL of the same class in the same room, both turning; read per frame (fast memory
reads) +120, +124, +0x30 and +0x10 of the first sprites of +260 (both when it has two) and +244, and the class fields
named. Log: no "own turn code is not as the tools know it" line, no "face helper is not" line.
58. (tested 2026-11-15: PASS (03:40 build), 04:47 build: PASS (mode 1 flicks back 1-3 frames). see results) Axe Knight shield, mode 1 and mode 2 (axe_am clones with `every 2: turn`): at every turn the shield (+244 first
    sprite) flips with the body and its +0x10 is +10 facing right / -10 facing left, the same as the original's at its
    own turns (round 41's stopgap matched this in game; the engine now does the think's preamble itself). +0xF3F0 is
    +1 / -1 with the body. Mode 2: the shield stays on the front side while it walks and after each turn.
59. (tested 2026-11-15: PASS turns (03:40 build), see results) halfh, mode 1 (it is not a replace class): `every 2: turn`: the first sprites of +260 and
    +244 flip together, +120 does not change (the original's turn writes no +120 either); `move patrol 2` turns at
    walls once each time (no back-and-forth).
60. (tested 2026-11-15: PASS (03:40 build), see results) cyupa, mode 1: `every 2: turn`: +120 / +124 = (+-1, 0), the first sprite of +260 flips and the first of +244 takes
    the same flip right after (as its own turn copies it). Compare with the original's turn toward the player.
61. (tested 2026-11-15: PASS (03:40 build), see results) grasha, mode 1: `every 2: turn`: the body (+260 first) flips with +120; the first sprite of +244 does NOT flip with
    it (its own turn does not; round 41 flipped it): compare with the original's turn. If the original's +244 sprite
    does turn with its body in the game, report it (the copy at 0x823220A8 would then be per frame after all).
62. (tested 2026-11-15: PASS (03:40 build), see results) frank, mode 1: `every 2: turn`: its own sub_82316D90 is called: the first two sprites of +260 and the first of +244
    flip together, +0xF3F0 = +-1, +120 unchanged; it walks the way it is drawn.
63. (tested 2026-11-15: PASS frdm (03:40 build), see results) frdm / thdm / sedm (mode 1): `every 2: turn`: the first sprites of +260 and +244 flip, +0xF3C0 = +-1 and the object at
    +0xF3A8 (+0x28 = 0 / 1) follows. They never turn by themselves (only their activation calls it): check nothing else
    of theirs breaks (their attack still comes out of the front).
64. (tested 2026-11-15: jittery at walls, then walks away (03:40 build), see results) (game item 32 again) succ, mode 1, `move patrol 2` toward a wall: one turn at the wall, then it walks away (it may
    look jittery if its own think keeps facing it back each frame before the AI runs: report what is drawn).
65. (tested 2026-11-15: PASS (03:40 build), see results) An inline-turn class (evil or YA_SK7, mode 1, `every 2: turn`): the body flips; evil's +0xF3C8 changes sign at each
    turn; YA_SK7's +0xF458 is 0 after each.

## Round 43 (DLC modules call the clone's own library functions; added 2026-11-15)
Code: hodai_engine.cpp (Lib: s123 / s122 / s163 / s75 / s186 / s187 / s192 / s199 through the clone's vtable, the base's own turn function and PushEffect, enemyclone.TURN / PUSH_EFFECT; DLC modules must be rebuilt). Read per frame (fast memory reads) the fields named.
66. (tested 2026-12-05 on a clone-kit build: PASS mode 1 and 2; see results) (tested 2026-11-15 with proxy 06:16 / DLC engine af801e53: partial (frames only), see results) A DLC zombie clone (mode 2) with `move patrol 2`, then `every 2: turn`: it walks and turns as before; after each turn +17608 (its own side) is -1.0 / 1.0 with part 0's flip 0 / 2, and +568 = side x 4, +616 = 1 (its own turn function ran). Same in mode 1: after an AI turn its own walk goes the new way (it used to walk on its old side).
67. (tested 2026-12-05: partial, flips and side PASS, +104 not -1 at the samples, walking not run; see results) (triage 2026-12-05: still owed, low priority (DLC clone engine, memory reads; batch with 66-72 / 85)) (owed) A DLC Warg clone (mode 2), `every 2: turn`: part 0 flips with each turn, +17608 = -1.0 / 1.0, part 0's +104 = -1 (its turn calls s178). It walks the way it is drawn.
68. (tested 2026-12-05: PASS; see results) (triage 2026-12-05: still owed, low priority (batch with 66-72 / 85)) (owed) A Ryukotsu clone (mode 2), `move patrol 2` and `anim` 4..10 in between: with those animations part 0's flip stays 0 (its own turn function's rule), +17640 follows the side, and patrol still turns at walls (the engine reads the side from +17640, not the flip).
69. (tested 2026-12-05: side and part flips PASS; the visible body did not turn: engine fixed the same day (the start shows his form's parts), re-check PASS 2026-12-05 slot 21: the drawn body turns; see results) (triage 2026-12-05: still owed, low priority (batch with 66-72 / 85)) (owed) A Dracula clone (mode 2), `every 2: turn`: +17704 = -1.0 / 1.0 and the parts of his form now flip (form +17624: 0/1 parts 1 and 2, 2 part 0, 4 all). Report what is drawn: whether the visible body turns.
70. (tested 2026-12-05: PASS on a zombie; see results) (triage 2026-12-05: still owed, low priority (batch with 66-72 / 85)) (owed) Speeds through s123: any DLC clone, `move forward 2` (mode 2): x grows 2 px a frame (fast captures); `jump 48` rises 48 px; `gravity on` / `off` on a walker: +553 follows; `walls off` on a walker: it drops through the floor (+689 sent through s75).
71. (tested 2026-12-05: PASS; see results) (triage 2026-12-05: still owed, low priority (batch with 66-72 / 85)) (owed) `anim 3` on a zombie clone (mode 2): part 0's animation 3 plays (SetAnim s199 with its own mode +43 and speed +84 kept); the "only my AI" start shows part 0 full size (s187, s192).
72. (tested 2026-12-05: PASS with Ryukotsu and a zombie, Death not run; see results) (triage 2026-12-05: still owed, low priority (batch with 66-72 / 85)) (owed) Shots through PushEffect: a Death or Ryukotsu clone (mode 2) with `every 2: shoot "fireball" speed 2 angle 0`: the fireball comes out as before (the request went through the base's own PushEffect); a zombie clone (no PushEffect) shoots as before (the engine's own push).
73. (tested 2026-11-15 with proxy 06:16 / DLC engine af801e53: partial: Ghost patrols, facing too small to judge,; DLC 95b6eae1: Ghost PASS (frames: drawn the way it moves, facing the player), Medusa Head not judged; see results) Flip convention (enemyclone.FLIP): a Ghost, a Medusa Head and a Fleaman (Nomi) clone, mode 2, with `face player` and then `move patrol 2`: each is drawn facing the player, and walks the way it is drawn (part 0's flip is 0 facing right, 2 facing left: their art faces right). Also a Death or Bone Pillar clone with `face player` (same convention). A zombie clone with `face player` as before (2 right).

## Base clones' turning, review round 41's fixes (exe engine: hodai_exe.h + hodproxy.cpp kTurn; added 2026-11-15)
Code: hodai_exe.h (ExeHost::turn_to / side_stores / pros_turn / maze_sync / Enemy::hold, facing() from the drawn flip) + hodproxy.cpp (kTurn with side fields, bcx_check_turns: place_ok / pros_ok / show_ok; rebuilt 04:47). Each test: the clone next to an ORIGINAL of the same class in the same room, both turning; read per frame (fast memory reads) +120, the first sprites' +0x30 / +0x10 of +260 and +244 and the fields named. Log: no "own turn code is not as the tools know it" line. Memory samples can land in the middle of a think (between the class's own think and the AI): count turns on captured frames, not on memory samples alone.
74. (tested 2026-11-15 with the 04:47 build: PASS, looks right with flip 0, see results) halfh direction, mode 1: `every 2: turn`: +260's and +244's first flip together and +0xF58C is -1.0 after a turn to flip 2 and +1.0 after a turn to flip 0 (as the original's own turns); between AI turns its own walk goes the way it is drawn, the same way as the original walking with the same flip. Also report which way halfh LOOKS with flip 0 (the tools now treat flip 0 as facing right for halfh and syoku, from their own code): if it looks left with flip 0, say so.
75. (tested 2026-11-15 with the 04:47 build: PASS (memory), see results) pros parts, mode 1: `every 2: turn`: the first five sprites of +260 except the fourth and the first four of +244 flip together; its extra object (handle +0x1281C) has +0x6C = the flip; +0x127E8 = (-1, 0) / (1, 0); +260's fifth sprite's +0x10 is 10 facing left, -10 facing right; compare with the original turning toward the player. Its body parts must look joined after each turn.
76. (tested 2026-11-15 with the 04:47 build: PASS, see results) nirus / syoku / wdrag / oferia parts, mode 1: `every 2: turn`: nirus and oferia flip every sprite of both lists; syoku flips its body and the first nine sprites of +244 (flip 0 = facing right: +0xF3B8 = 1.0 then), wdrag its body and +244's first with +0xF3AC = the flip, oferia's +0xF57C = 1.0 / -1.0; each next to an original placed facing the other way (their activation's flips are the reference: the turned clone must look like the original placed facing that side).
77. (tested 2026-11-15 with the 04:47 build: PASS, see results) maze parts, mode 1: `every 2: turn`: right after each AI turn (same frame) +0xF4A8 = +-1, +260's third sprite's +0x10 = the first's +0x10 - side x 3, every other sprite drawn opposite the first; next frame its own think leaves them so; compare with the original.
78. (tested 2026-11-15 with the 04:47 build: PASS (memory; frames too small), see results) succ one turn per wall, mode 1, `move patrol 2` between two walls: in captured frames it turns once at each wall and walks away (item 64 saw ~8 flip toggles per wall in memory samples; the model test shows the end of every frame drawn and moving the AI's way). Also `face left` once in an idle state beside a player on its right: it stays drawn left for that AI state (mode 1 hold), and turns back to the player after the state changes. +0xF40C = +-1.0 after each AI turn.
79. (tested 2026-11-15 with the 04:47 build: PASS, see results) dula00 turn animation, mode 1: `every 2: turn`: after each flip its animation 6 plays (the sprite's +8 = 6 << 16), as the original's own turn; no animation when it already faced that side.
80. (tested 2026-11-15 with the 04:47 build: PASS, see results) sakyu, mode 1: `every 2: turn`: +0xF3CC = the flip (0 / 2) after each AI turn; its state handler does not set its +0xF3D0 "turned" byte after an AI turn (compare with the original's).
81. (tested 2026-11-15 with the 04:47 build: PASS, see results) A mode-2 zombie clone still shows its body at the start (now through its sprite's vt+0x20, a guest call), and hodproxy.log has no two lines glued together after a long session (the log takes one line at a time).

## Round 42D (DLC module engine minors; added 2026-11-15)
Code: hodai_engine.cpp (turn function only with its parts, the fallback turn by each base's own parts, Dracula's facing byte +17640, NO_FLIP bases keep the AI's side, s44 for +628, pointer arguments in a frame below r1, no shot without room to grow); enemyclone.TURN parts / NO_FLIP. DLC modules must be rebuilt (engine af801e53ef36). Fast captures or per-frame memory reads.
82. (tested 2026-11-15 with proxy 06:16 / DLC engine af801e53: not judged (frames not reviewed),; later DLC build: turns and holds every 2 s (frames, weak); see results) A Dracula clone in mode 1 (beside his own AI) with `every 2: turn`: right after each AI turn +17640 = 1 facing right / 0 facing left and +17704 = 1.0 / -1.0; over the next frames his own think does not turn him back (both stay until the next AI turn) and what is drawn faces that side.
83. (tested 2026-11-15 with proxy 06:16 / DLC engine af801e53: partial: body whole in frames,; 95b6eae1: PASS (frames); see results) A Kyokotsu (Oxocutioner) clone, mode 2, `every 2: turn`: after each turn parts 0 and 2 have flip 0 / 2 and part 1 the other (its own turn function); the body looks right both ways.
84. (tested 2026-11-15 with proxy 06:16 / DLC engine af801e53: inconclusive: wobble near walls in frame tracking,; 95b6eae1: PASS, reverses once per wall, pauses ~2.5 s at the right wall; see results) A Legion clone, mode 2, `move patrol 2` in a room with two walls: it turns once at each wall and goes back across (x reverses once per wall, no back-and-forth at a wall); its picture never mirrors. A Phantom Bat clone with `face player`: its picture never mirrors either (the AI only keeps its side).
85. (tested 2026-12-05: PASS; see results) (triage 2026-12-05: still owed, low priority (batch with 66-72)) (owed) After the frame change for pointer arguments: a Death or Ryukotsu clone still shoots through PushEffect (item 72 again), any clone still moves with s123 (`move forward 2`: 2 px a frame), and a bat clone with `walls on` still gets its box after the box check (the cell answer byte goes back through s44).

## Base clones' turning, review round 42's fixes and game items 58 / fm68 (exe engine; added 2026-11-15, round 44)

86. (tested 2026-11-15 with proxy 06:16 / DLC engine af801e53: PASS, see results) boosk turning, mode 1: `every 2: turn`: its THIRD sprite of +260 flips (2 facing right while its placement byte +0xF3AC is 0; 0 when it is set), +260's first keeps its flip, +120 does not change; while it crawls along a floor or ceiling (+0xF3B8 = 0.0) +0xF3B4 takes the side (+-1.0) and it moves that way; while it climbs a wall (+0xF3B8 +-1.0) +0xF3B4 stays 0.0. Compare an original placed facing each way: the clone drawn right looks like the original placed right. Log: no "boosk's own turn code is not as the tools know it".
87. (tested 2026-11-15 with proxy 06:16 / DLC engine af801e53: PASS, see results) buer turning, mode 1: `every 2: turn`: +0xF3BC changes sign and vx (+128) reverses at each AI turn (it rolls the other way at once); in its states 2 / 3 (+0xF3A4) the second sprite of its own vector +0xF3A8 flips (2 with +0xF3BC > 0); +260 is not touched; no sparks or sound at an AI turn (its wall's only). Its own wall bounces still happen. Frames: its face (second sprite, once shown) looks the way it rolls.
88. (tested 2026-11-15 with proxy 06:16 / DLC engine af801e53: PASS (memory), see results) ent turning, mode 1: `every 2: turn`: +0x13414 = +-1.0 and its model object (+0x13454) +0x28 = 1 / 0 with +0x10 bit 0 set / cleared at each AI turn; frames: its body mirrors with the turn (it did not before: the AI wrote +120 only). Its attacks come out on the side +0x13414 says.
89. (tested 2026-11-15 with proxy 06:16 / DLC engine af801e53: PASS (memory),; 07:25: 0 own turns in 22 s, PASS;; 08:25: 0 own turns in 24 s, PASS;; 11:13: PASS; see results) (game item 58 again) Axe Knight mode 1, `every 2: turn` next to an original (player away): no flick back toward the player after an AI turn (fast captures / reads at 45 Hz: the drawn flip changes once per AI turn while it walks); +0xF3C0 has the drawn side and it walks that way (vx sign = drawn side); when the player comes near and it starts its attack (+0xF3A4 2) it turns to the player by itself and the AI does not turn it back. The shield follows every turn as before.
90. (tested 2026-11-15 with proxy 06:16 / DLC engine af801e53: PASS (frames), see results) (game item fm68 again) fm68 mode 1, `face player` (player on one side, as run r43c): in 14 s no frame shows its other side (reads and frame crops: the drawn flip faces the player in every read while it walks); it walks toward the player (vx sign = drawn side) instead of its home patrol. Compare armc02 `face player` still steady.
91. (tested 2026-11-15 with proxy 06:16 / DLC engine af801e53: PASS halfh / pros; evil not seen (stood still), see results) The hold vs. classes that move as they turn, mode 1, one `face left` in a long state (`state a: face left` then `wait 20`): halfh walks left and at the wall turns by itself and walks away (no pushing into the wall); evil likewise (its +0xF3C8 sign changes once per wall, never twice); pros in its walk state walks the way it faces (no moonwalk) after the face.
92. (tested 2026-11-15 with proxy 06:16 / DLC engine af801e53: PASS, see results) dula00, mode 1, `every 2: turn`: each AI turn flips it with NO animation 6 (+8 of its first sprite stays what its state plays; an attack is not cut). While it turns by itself (+0xF3B8 = 9 / 10) an AI turn waits and comes after. (Replaces item 79's expectation.)
93. (triage 2026-12-05: NO GAME NEEDED (can't be forced in game; the harness covers it)) (owed) halfh / syoku polarity when their own turn code can't be used (no way to force it in game: covered by the harness, R42 7 / R44 4): nothing to run unless a log says "halfh's own turn code is not as the tools know it"; then a turned halfh / syoku must still look the way it walks.
94. (tested 2026-11-15 with proxy 06:16 / DLC engine af801e53: PASS (short sessions), see results) The proxy log under load: a stage with several clones (run r43a's set): no two "baseclones:" or "bcx:" lines run together in hodproxy.log.

## Round 45 (review round 43 of both engines; added 2026-11-15)
Code: hodai_exe.h (ClassInfo::no_turn / Enemy::side for boosk and ent; fm68 state-0 and the Axe Knight timer side stores; buer's table in states 2 / 3; dula00's hold through 9 / 10; pros's +0x127E8 side field; the dm fallback's object; ExeHost::note_own / own_block) + hodproxy.cpp (kTurn; proxy_attach's buffers on the heap; rebuilt 07:25); hodai_engine.cpp (the fallback turn's probe / s178 / Ryukotsu flip 0; nothing of the function's when its words differ: DLC modules must be rebuilt, the engine version changed). Fast captures or per-frame memory reads; clone next to an original where it says.
95. (tested 2026-11-15 with proxy 07:25: PASS, see results) boosk never turned, mode 1: `every 2: turn` and `face player`: nothing of it changes at an AI turn (its third sprite's flip, +0xF3B4 / +0xF3BC / +0xF3D7 / +0xF3D8, +120 stay as its own crawl sets them); it crawls round corners exactly like an original placed the same way, for a full loop round a block (floor, wall, ceiling, wall), with no 180-degree spin at the next corner. A `shoot` from it leaves on the AI's side (`face left` then shoot: left). Log: no "boosk's own turn code is not as the tools know it".
96. (tested 2026-11-15 with proxy 07:25: PASS (memory), see results) ent never turned, mode 1: `every 2: turn`: +0x13414 and its model object (+0x13454: +0x28, +0x10 bit 0) stay as its activation set them; its body never mirrors at an AI turn; its attacks come out on the side it was placed facing.
97. (tested 2026-11-15 with proxy 07:25: PASS (memory), see results) fm68 state 0 (its wander, before it notices the player), mode 1, one `face left` while it wanders right: it turns and walks left at once (vx < 0, drawn left in every frame after the turn: no moonwalk); +0xF3BC = 4.0 right after the AI turn; its own timed turns go on after (every ~4 s it turns by itself), and the hold ends with the first of them.
98. (tested 2026-11-15 with proxy 07:25: PASS (0 own turns between AI turns; both recomps), see results) Axe Knight timer, mode 1, `every 2: turn` (player away, a long floor): +0xF3FC drops by 5.0 at each AI turn (memory reads), and it never turns round by itself between two AI turns at a stomp pause; its own wall turns still happen (and take 5.0 too).
99. (tested 2026-11-15 with proxy 07:25: PASS partial (never walked off),; 08:25 (as 105): never walks off, stands at the edge facing the player; see results) `face player` near a ledge / wall, mode 1: an Axe Knight with `state a: face player` every frame (`every 0` or a `while 1`), the player on a lower floor beyond a ledge: at the floor's end it turns by itself and walks back; it never walks off the ledge (before: it was turned back and walked off). The player walks round to its other side: it turns to face them. Same with a wall between them.
100. (tested 2026-11-15 with proxy 08:25: PASS, see results) buer chase into a wall, mode 1: `move chase 2` with the player beyond a wall: it bounces off the wall once (one set of sparks and sound) and then flies on away from the wall by its own direction (round 46: the refused chase keeps its own vx; before it hovered at the wall with vx 0) (no sparks every other frame); when the player comes round, or drops down between it and the wall with the path clear, it chases again.
101. (tested 2026-11-15 with proxy 08:25: partial (own-turn case not hit), see results) dula00 hold through its own turn, mode 1: `face right` (once, `wait 20` after) given while it turns by itself (+0xF3B8 9 / 10): after its own turn (state 7) it is turned to the side the AI chose (no animation 6), and that holds until its state moves on.
102. (tested 2026-11-15 with proxy 08:25: PASS, see results) pros in its walk state 6, mode 1, one `face left` with its target on its right: when its own turn toward the target comes (+0x127E8 back to (1, 0)) it stays turned that way (the hold ended) and walks toward the target.
103. (tested 2026-11-15 with proxy 07:25: PASS both recomps (chain dll not tried), see results) Proxy stack at load: the game starts and the log's first lines appear as before with the 07:25 proxy (proxy_attach's frame is now under 4 KB: the read buffers moved to the heap); both recomps; also with a dxgi.chain.dll present (its mark check reads it on the heap).
104. (triage 2026-12-05: NO GAME NEEDED (can't be forced; the 66-72 batch's reads of +568 / +616 / +104 cover what can be seen)) (owed) DLC fallback stores (rebuilt modules): a Kyokotsu clone with one part removed is not possible in game; instead a zombie / Warg clone in a crowded stage (to see whether a turn ever falls back: log not available in modules): after each AI turn +568 = side x 4, +616 = 1 (zombie), part 0's +104 = -1 (Warg), whether the turn function ran or the fallback did.

## Round 46 (review round 44's MAJOR: the wall / ledge block now takes effect for the Axe Knight and fm68; added 2026-11-15)
Code: hodai_exe.h (ExeHost::walk_side: the side from the class's walk field, not its drawn flip, in note_own and own_block; a refused move keeps the class's own vx; note_own probes as far as the class's own check, Services::own_reach; the block ends once the goal is no longer beyond the x where it turned; wall_ahead also says the wall it turned away from while the block holds a move back) + hodai_game.h (reach parameters, defaults unchanged) + hodproxy.cpp (kReach: fm68's probe sub_822E18E0, 8.0 at 0x821C0328, word-checked; proxy rebuilt 08:25); hodai_engine.cpp (Ryukotsu's fallback reads part 0's animation through s228: DLC modules must be rebuilt for it). Item 99's earlier "PASS partial" was with the round-45 block, which never took effect for the Axe Knight (models of its own order): run it again. Fast captures or per-frame memory reads; frames must FOLLOW THE CAMERA (crop around the enemy as the camera scrolls, or read +88 every frame), not a fixed screen region.
105. (tested 2026-11-15 with proxy 08:25: never steps off PASS; does not turn back at the edge (stands facing the player, attacking) FAIL,; 09:57: never steps off, stands 41 px short, no turn back;; 11:13: safe for 60 s (accepted); see results) Axe Knight at a ledge, mode 1, `state a: face player` every frame (`every 0` or `while 1`): the player stands on a lower floor past the ledge, and stays there long enough (10 s or more) for the knight to walk all the way to the ledge's end at least twice. At the floor's end it turns by itself and walks back; it is never turned back toward the ledge and never walks off (+88 never past the floor's end; in the frames, it turns once there and walks away). Reads at 45 Hz or more of +88, +0xF3C0, +0xF3FC and its first sprite's flip: +0xF3C0 changes sign once per arrival at the ledge, the flip follows one frame later and stays; +0xF3FC loses 5.0 once per own turn (never every frame). Then the player climbs up onto its floor between the knight and the ledge: it turns to face them at once.
106. (tested 2026-11-15 with proxy 08:25: PASS (face player and move toward), see results) fm68 (Merman) at a wall, mode 1, `state a: face player` every frame, the player beyond a wall: it walks to the wall and turns by itself about 8 px before it (its own probe), walks away, and comes back when its re-aim fires (about once a second); never turned back toward the wall at its own turn (reads of +88, +128, +0xF3CC and its first sprite's flip at 45 Hz or more: +128 changes sign once per arrival, +0xF3CC is 0 only at its own turns and re-aims, not every frame; it never touches the wall: no wall-hit flag +277 set). Same with `move chase 1` instead of `face player`: at its own wall turn the chase does not push it back; it walks away with its own vx (never stands at vx 0 drawn left).
107. (tested 2026-11-15 with proxy 08:25: PASS, but the hop (~32 px) cannot clear a 2-tile wall,; 09:57: hop ~46 px, clears the 2-tile wall; see results) A Brute-preset enemy (chase, hop at walls) made from the Axe Knight, mode 1, the player beyond a low wall it can hop: at its own wall turn it does not stand with its back to the wall: its hop state starts (wall_ahead says the wall it turned from) and it jumps toward the player.
108. (tested 2026-11-15 with proxy 08:25: PASS (backend /api/enemylib/ai; page not opened), see results) Enemy Maker AI check (no game needed): a Spittle Bone or Treant clone with `face player` / `turn` shows the warning that face and turn change only the AI's direction (the Treant can walk backwards); an Axe Knight clone with "Its base's AI plus mine" and `face player` or `move toward` shows the ledge note.

## Round 47 (review round 45's majors: the classes' own wall / ledge checks, wall_ahead plain again, the walk side, evil's bounce, the axe knight's jump; added 2026-11-15)
Code: hodai_exe.h (ExeHost::own_check_at: fm68's sub_822E18E0 and the axe knight's sub_822F4EA8 asked on the side the class turned away from, its side field given that side for the call and put back; own_wall_at / own_ledge_at / own_reach gone; note_own only for fm68 / axe_am / evil / buer; ExeHost::ahead() for move forward, shoot, turn and the facing / wall / ledge sensors; wall_ahead without own_wall_seen; evil's walk side +0xF3C8 in its state 1; the jump solved with the class's airborne gravity in mode 1) + hodai_game.h (jump_peak / jump_speed extra) + hodproxy.cpp (kOwnPos / kOwnFm68 / kOwnAxe / kOwnTurn / kAirG, evil's kTurn sites and state; proxy rebuilt 09:57) + hodai_engine.cpp (the second list's flip through s212: DLC modules must be rebuilt for it) + enemyai.py (the Brute preset, the own-turn note's classes, names and `move fly toward`). Items 105 and 107 above were with round 46's copies: run them again as 109 / 111. Fast captures or per-frame memory reads that FOLLOW THE CAMERA (or read +88 every frame).
109. (tested 2026-11-15 with proxy 09:57, both recomps, no crash: wall PASS; ledge: never steps off, but stands 41 px short and never turns back, see results) Axe Knight at a WALL, mode 1, `state a: face player` every frame (`while 1` or `every 0`), the player beyond a wall: it turns by itself about 15 px before the wall (its own check sweeps 15 px from its sprite) and is never turned back toward it at that turn (reads of +88, +0xF3C0, +0xF3FC and its first sprite's flip at 45 Hz or more: +0xF3C0 changes sign once per arrival; its turn timer +0xF3FC loses 5.0 once per arrival, not every frame; no wall-hit flag +277). Then the same at a LEDGE (its own ledge probe is 2 px ahead): it never steps off, and is not turned back toward the edge while the player stays below beyond it (item 105's FAIL: it stood facing the player at the edge).
110. (tested 2026-11-15 with proxy 09:57, both recomps, no crash: PASS (step and move forward), see results) fm68 (Merman) at a ONE-TILE STEP DOWN (a 16 px drop, the player on the lower floor beyond it), mode 1, `face player`: it turns at the step by itself (its own check: the cell 8 px past its box and 8 px under it is empty) and is not turned back (never goes down the step while the player stays there); with a deep drop the same. And fm68 with `state a: move forward 1` walking at a wall: it turns at the wall (its own probe, 8 px before it) and walks away, never pressed into the wall (the wall-hit flag +277 stays 0).
111. (tested 2026-11-15 with proxy 09:57, both recomps, no crash: PASS (hop ~46 px, cleared the 2-tile wall; plain jump peak 51 px), see results) Brute preset on an Axe Knight clone, mode 1, the player beyond a 2-tile wall (32 px high): at its own wall turn it hops (facing the player did not take) and the hop now rises about 48 px (its own extra gravity counted: before ~30 px); say whether it clears the wall (the hop jumps where its own walk goes, which the block keeps: it may hop away from the wall). Also a plain `state a: jump 48` on a mode 1 axe_am standing still: the peak is 48 px above where it stood (+92 at the top within 2 px); in mode 2 the same.
112. (tested 2026-11-15 with proxy 09:57, both recomps, no crash: PASS, see results) An AI with `move toward 1` and `if wall_ahead: turn` on a mode 1 Axe Knight and on a mode 1 fm68 with the player beyond a wall: no turning back and forth (the drawn flip changes at most a few times in 7 s), fm68 walks away from the wall as its own AI does (MAJOR 2 of review 45).
113. (tested 2026-11-15 with proxy 09:57, both recomps, no crash: not seen: no bounce, stood at the wall x with +0xF3E0 0,; 11:13: state 0 stops at the wall now (861 vs wall 880); bounce still not reached; see results) Malachi (evil) at a wall, mode 1, `state a: move toward 1` (the player beyond the wall): its own state-1 bounce off the wall stands (it bounces once and goes away; its +0xF3E0 grows by 0.75 once per arrival, not every frame), not pushed back into the wall by the chase.
114. (tested 2026-11-15 with proxy 09:57, both recomps, no crash: PASS (backend), see results) Enemy Maker (no game needed): with "Its base's AI plus mine" and `face player`, the AI check's note and the AI note say the wall / ledge waiting only for the Merman, the Axe Knight, Malachi and Buer (not the Succubus, the Dead Warrior or the Zombie), by those names (never "axe_am"); `move fly toward player 2` gets it too. The Bat with `walls on` is named "Bat".
115. (triage 2026-12-05: NO GAME NEEDED (needs a part removed; the Fixed Clone of Chimyriad ran in the Fuma trio checks FT1-FT3, runners 24 / 25)) Chimyriad (Ryukibi) clone, DLC engine (modules rebuilt): when its own turn code can't be called (a part missing), the fallback turn still copies part 0's flip to its second part list (now through the library's s212): its second picture faces the same way as its body after an AI turn.

## Round 48 (review round 46's majors: the airborne own turns, Malachi and the feet-only classes at walls; added 2026-11-15)
Code: hodai_exe.h (ExeHost::air_now: while airborne note_own notes nothing, own_block holds nothing back, walk_side / ahead are the drawn side, walk_agrees holds; the AI's `jump` ends the block; evil's own check sub_822DEA40 (OWN_EVIL) for note_own and in place of the fixed wall probe; ExeHost::feet_only: no AI move into a wall ahead for evil / snip0 / disk00 / fu_sg; the own checks of fm68 and evil not asked on a frame with no hitbox; evil's walk field in walk_agrees and its turn) + hodproxy.cpp (kOwnEvil, kOwnBox, evil in kOwnCheck) + enemyai.py (the feet-only warning for Lerajie / Disc Armor / Skeleton Gunman). Proxy rebuilt 11:08. Fast captures or per-frame memory reads that FOLLOW THE CAMERA (or read +88 every frame).
116. (tested 2026-11-15 with proxy 11:13, both recomps 60 s, no crash: PASS mostly (clears the wall; 2 vx-0 reads in the air), see results) Brute preset on an Axe Knight clone, mode 1, the player beyond a 2-tile wall: the hop now moves at full speed in the air (read +88 and +128 every frame of the hop: +128 toward the player in every airborne frame, the x gained in the air about 1.8 px a frame, not half that); say whether it clears the wall and lands beyond it. The same on an fm68 (Merman) clone: it makes progress in the air (x grows toward the player through the hop) and clears the wall.
117. (tested 2026-11-15 with proxy 11:13, both recomps 60 s, no crash: PASS mostly (moves ~1 px/frame in the air; occasional vx-0 reads), see results) `state a: jump 48` then `move forward 1` (one state; or the Brute's hop) on a mode 1 Axe Knight: in the air it keeps moving the way it is drawn (+88 changes by about 1 px a frame the same way every airborne frame, not 0); its first sprite's flip does not change in the air.
118. (tested 2026-11-15 with proxy 11:13, both recomps 60 s, no crash: state 0 PASS (stops at the wall, never inside); state 1 not reached, see results) Malachi (evil) at a wall in its STATE 0 (+0xF3A4 = 0), mode 1, `state a: move toward 1`, the player beyond the wall: it stops with its body's edge at the wall (never inside it: its own wall check at its frame's hitbox edge now stops the AI's move). And in its STATE 1 (+0xF3A4 = 1, after it has started its walk): its own bounce off the wall stands (+0xF3E0 grows by 0.75 once per arrival), the chase does not push it back in, its body never inside the wall (item 113 was not seen: it stood at the wall x with +0xF3E0 0, probably in state 0).
119. (tested 2026-11-15 with proxy 11:13, both recomps 60 s, no crash: not seen (stayed in state 0), see results) Malachi after its state-1 bounce (drawn facing the wall, walking away), an AI with `if not facing_player: turn` and the player beyond the wall: the turn now turns its walk back (+0xF3C8 and +128 change sign once), it is not stuck; it bounces off the wall again by itself (no crash, no shaking every frame).
120. (tested 2026-11-15 with proxy 11:13, both recomps 60 s, no crash: PASS (stops ~9 px short; warning shown; no flicker in frames), see results) Lerajie (snip0), Disc Armor (disk00) or the Skeleton Gunman (fu_sg) clone, mode 1, `state a: move toward 1`, the player beyond a wall: it stops about 10 px short of the wall (the probe), never walks into it; the Enemy Maker's AI check says the feet-only warning for it.

## Round 49 (review round 47's majors: Malachi's airborne state 1, the block and the hold in the air; Disc Armor's own check; airborne gravity of three more classes; added 2026-11-15)
Code: hodai_exe.h (ClassInfo::own_wall_only / ExeHost::air_gate: evil read in the air as on the ground; own_block holds unchanged in the air; keep_hold not ended by airborne side-field changes; Enemy::own_air: an airborne own turn noted on landing; block_holds: evil's walk not turned back toward the wall while the block holds; OWN_DISC for Disc Armor's wall_ahead while it stands; kInnerBox) + hodproxy.cpp (kOwnWallOnly, kOwnDisk and disk00 in kOwnCheck, kOwnBox's new words, evil's r5 words, kAirG minoHD / succ / mimi00) + enemyai.py (Malachi's note: walls only; Lerajie's warning: its own turn at a wall is lost; no feet-only warning for Disc Armor). Proxy rebuilt 12:19. Fast captures or per-frame memory reads that FOLLOW THE CAMERA (or read +88 every frame).
122. (tested 2026-11-15 with proxy 13:11, both recomps no crash: not seen (stayed in state 0), see results) Malachi (evil) hop at a wall, mode 1, `state a: move toward 1`, the player beyond the wall, once it is in its STATE 1 (+0xF3A4 = 1: its hop and float; wait for it, item 118 never reached it): reads of +88, +92, +128, +0xF3C8, +0xF3E0, +294 and its first sprite's flip every frame: it bounces off the wall once in the air (+0xF3C8 and +128 change sign once, +0xF3E0 grows by 0.75 once), then floats away from the wall (+128 away, +88 moving away) and is not pushed back to the wall by the chase; no second bounce at its landing; its body never inside the wall. Same with `state a: move forward 1`: after the bounce it floats away with its bounce (not pressed into the wall).
123. (tested 2026-11-15 with proxy 13:11, both recomps no crash: not run properly (layout), see results) Axe Knight at a small step near a wall, mode 1, `state a: move toward 1`, the player beyond a wall, a 2-8 px step down a little way back from the wall (it walks off the step after its own wall turn, airborne a few frames): it turns at the wall by itself once, walks away, steps down, and does NOT come back to the wall (no pacing between the step and the wall: one visit per 20 s); in the frames it never turns toward the wall in the air.
124. (tested 2026-11-15 with proxy 13:11, both recomps no crash: suspicious: flips ~2/s, no progress (player was on its right),; 15:09 (as 134): holds ~6 s then turns back; see results) The hold through a jump, mode 1, an Axe Knight with `state a: face right` then `while 1: move forward 1 / jump 48 / wait 1` (the player on its left): it keeps facing and walking right through every hop (its first sprite's flip 2 on every ground frame, +128 > 0 on the ground; +0xF3C0 may flip in the air, but it lands walking right).
125. (tested 2026-11-15 with proxy 13:11, both recomps no crash: PASS (memory), see results) Disc Armor (disk00) at a wall, mode 1, `state a: move toward 1`, the player beyond a wall: it stops where its own check finds the wall (its body's edge at the wall, 40 px up), never walks into it; with `move patrol 1` between two walls it turns at each; the Enemy Maker's AI check no longer shows the feet-only warning for it (it still does for Lerajie, now also saying its own turn at a wall is lost, and for the Skeleton Gunman). Log: no "disk00's own wall / ledge check is not as the tools know it".
126. (tested 2026-11-15 with proxy 13:11, both recomps no crash: PASS (48.0 / 48.3 / 49.4 px), see results) `state a: jump 48` on a mode 1 Minotaur (minoHD), Succubus (succ) and Mimic (mimi00) standing still (each with its collision on and on the floor): the peak is 48 px above where it stood (+92 at the top within 2 px; before about 45 / 36 / 34 px); in mode 2 (where offered) the same. Log: no "... airborne gravity is not as the tools know it" for any of the three.

## Preview in game (Enemy Maker AI page; added 2026-11-15)
Code: tools/editor/static/enemies_preview.js, enemymaker.py preview_in_game / preview_status (installs the room through /api/export and starts it with /api/play, i.e. play_chapter.py --character), hodlib/enemypreview.py (rooms from hodlib/aiscenarios.py drawn with Chapter 1 tiles).
121. (tested 2026-11-15 with proxy 13:11, both recomps no crash: not run: Play from this session fails ("game window not found"),; 22:4x: Wrexxial PASS (flat/pit/above, Maria + Soma, placement right); Dojutsu launch from this session still fails; see results) Preview in game with each layout and with Maria and with another character: for each of the ten layouts (flat, above, below, slope45_up, slope45_down, slope2_up, slope2_down, pit, wall, ledge) press Preview in game on a cloned enemy (and once on a base-game enemy): the game starts straight into the room (fast Play, about 11-13 s), the player stands on the left on the floor (no fall, not inside a wall), the enemy stands on its floor/platform the chosen distance to the right, facing as chosen (toward / away), and the tiles look right (slopes drawn on the slope cells, the player walks up and down them smoothly). Once with Maria (her pack installed) and once with another character (e.g. Alucard): the stage starts as that character; with "the one the menus pick" it starts as the save's own; with a character whose pack is not installed the status says Play refused it. Also: with the game already running, the page asks before closing it; after the preview the level editor's Play still works (its copy replaces the room).

## Round 50: `attack own` (engine 3; added 2026-11-15)
Code: hodai_vm.h (opcode ATTACK_OWN, counted by the shot caps) + hodai_exe.h (kEngine 3, AttackOwn, ExeHost::attack_own / attack_track / atk_holds) + hodproxy.cpp (kAttack: 12 classes, bcx_check_attacks fail closed per class) + enemyai.py (`attack own [N]`, ATTACK_OWN, the AI check's refusals, attack_warnings, the preview's ghost marker) + the "its own AI" scripts of the 12 classes. Proxy rebuilt 13:06. Fast captures or per-frame memory reads (state field, the once-flag / request byte, its first sprite's +8 / +0x49 and inner +0x14, +88 / +128) that FOLLOW THE CAMERA. Log first: no "... own attack is not as the tools know it" for any of the 12; the proxy says "AI engine 3".
127. (tested 2026-11-15 with proxy 13:11, both recomps no crash: PASS modes 2 and 1 (one bone), see results) Skeleton (ya_skl) clone, ONLY MY AI (mode 2), `state a: face player / attack own / wait 2`: it plays animation 1 from its start, stands still, and its OWN bone flies (the game's bone sprite and arc, not a DLC shot) at frame 31 (+0xF3A4 3 and +0xF3B9 0 right after the call; +0xF3B9 1 from the throw); after animation 1's first run (+0x49 0) +0xF3A4 is back to what it was (2 or 0); exactly one bone per `attack own`; the bone hurts the player as the original's does. Then the same BESIDE ITS OWN AI (mode 1) while it walks (+0xF3A4 2): one bone, its own think returns it to its walk (state 2); `attack own` while it throws, rises (1) or falls (4) does nothing.
128. (tested 2026-11-15 with proxy 13:11, both recomps no crash: FAIL: no axe thrown; mode 2 wind-up loops, mode 1 stuck in state 3,; 15:09 (as 132): PASS, one axe both modes; see results) Axe Knight (axe_am) clone, ONLY MY AI, `state a: face player / attack own / wait 3`: animation 8 (its wind-up, looped) from its start, ONE axe at frame 43 of the first cycle (+0xF3D4 1, +0xF3EA 0 then 1), its state back after the first cycle, no second axe in the later cycles; the axe's flight is the game's (its own arc and return, if any). BESIDE ITS OWN AI while it walks (+0xF3A4 1): its own sequence runs (anim 8, the axe, anim 4 and its dash, then state 2), one axe; refused in its melee picker (state 2).
129. (tested 2026-11-15 with proxy 13:11, both recomps no crash: partial (no crash; projectiles not checked), see results) (part 31, Wrexxial 2026-11-22: request bytes set and taken every 3 s; Nova beam seen, Gunman/Plant shots not confirmed visually) The request-byte classes beside their own AI (mode 1), each `state a: every 3: attack own`: Skeleton Gunman (fu_sg: +0xF3BD set, its bullet at once), Nova Skeleton (YA_SK7: +0xF494, its beam), Man-eating Plant (syoku: +0xF3F5, a seed): each time its own projectile comes out within a frame, made by the game (its sprite, speed, damage); no crash when it fires while its own attack also runs.
130. (tested 2026-11-15 with proxy 13:11, both recomps no crash: mostly PASS by memory (harpy/imp not in their start state), see results) The "next state" and state classes beside their own AI, each `state a: every 4: attack own` and waiting until it is in the starting state named (watch the state field): Merman (fm68: from its wander/walk 0 / 1, +0xF3A8 2: its wind-up, its spit, its lunge, then 0), Malachi (evil: from its idle 0, +0xF3A8 3: its spell released on its timer), Frozen Shade (oferia: from 1 / 2, state 3: its wind-up then the ice shot, back to 1), Harpy (harpy: from 2, state 5: its approach, wind-up, three feathers, back to 2), Amalaric Sniper (amala: from 5, animation 2 and its bullet at frame 53, back to 5), Moldy Corpse (matan0: from 4, animation 7 and its gas, back to 4), Imp (imp: from 4, +0xF3B0 7: it turns, waits, fires, back to 4). For each: the projectile is its own, one per call; the AI's moves wait while its attack runs (its own movement then), and resume after.
131. (tested 2026-11-15 with proxy 13:11, both recomps no crash: FAIL: Skeleton attack starts mid-air; other refusals partial,; 15:09 (as 133): airborne refusal PASS; see results) The refusals (nothing happens, no crash, the AI goes on): `attack own` on a dying clone (hit it to death mid-call), before it is activated (in its first frames), twice in a row (the second while the first runs: one projectile), a Skeleton mid-air (mode 2: jump then attack own: nothing until it lands), `while 1: attack own / wait 0` on a request class (at most 8 a second). Mode 2 Skeleton hit during its throw (its hurt state): its state stays the hurt one (not put back to 2), the AI goes on. On a Zombie the Enemy Maker refuses the AI ("this enemy has no attack of its own the AI can start (it hurts by touch)"); on a DLC clone too ("only enemies made from base-game enemies").

## Round 51: review round 48's `attack own` findings, game items 124 / 128 / 131 (added 2026-11-15)
Code: hodai_exe.h (AttackOwn::still / face, w[2][6]; attack_own refuses airborne by air_now or a jump in the same think; atk_end: mode 2 ends at once on another animation; own_anim_busy: mode 1 plays no anim / attack N while its own attack runs; no jump while an attack own holds; the still hold (vx 0, vy 0 with gravity off) and the feet-only wall stop under the hold; death lets go with nothing put back; Enemy::ground_side / air_side: mode 1 keeps the take-off side in the air for own_turns classes and turns the walk back on landing) + hodproxy.cpp (kAttack: the Axe Knight's real throw, state 3 sub 1 with anim 1; oferia from 1 only; still / face per class; amala no airborne refusal; the timers +0xF3B0 / +0xF3F8 / +0xF7F0 / +0xF41C / +0xF4E4 / +0xF4E0; 212 site words, word-checked; kAirG mimi00 comment) + enemyai.py (ATTACK_OWN texts, ground / still / lasts; the preview's refusals, holds and let-go; jump in a room only standing) + aiscenarios.py / enemypreview.py (rooms at least 120 x 68) + enemies_ai.js (halfh / syoku mirrored) + the copies of the Axe Knight, Merman, Malachi and Amalaric Sniper. Proxy rebuilt 15:09 (md5 18b62e6f). Items 124, 128 and 131 above were with the 13:11 proxy: run them again as 132-134. Fast captures or per-frame memory reads that FOLLOW THE CAMERA. Log first: no "... own attack is not as the tools know it" for any of the 12.
132. (tested 2026-11-15 with proxy 15:09, both recomps no crash: PASS both modes (one axe in frames), see results) Axe Knight (axe_am) clone, ONLY MY AI (mode 2), `state a: face player / attack own / wait 3`: it plays animation 1 (its throw, once) from its start, stands still, and ONE axe comes out at frame 43 (+0xF3A4 3, +0xF3D4 1, +0xF3EA 0 right after the call, +0xF3EA 1 from the throw); after animation 1 ends (about 1.25 s) +0xF3A4 is back to what it was; the axe's flight is the game's. BESIDE ITS OWN AI (mode 1), `state a: every 4: attack own`, both far from the player (its walk, state 1) and near it (its approach, state 2): it turns to face the player, plays animation 1, ONE axe at frame 43, then its own think goes to state 2 (approach) with animation 0; it never sticks in state 3; it stands still while it throws. Refused in its charge (state 4) and its attack states (3).
133. (tested 2026-11-15 with proxy 15:09, both recomps no crash: PASS (no throw in the air; anim 0 ends it at once; Merman sequence uncut), see results) The airborne refusal again (game item 131's FAIL): mode 2 Skeleton `state a: jump 48 / attack own / wait 2`: NO throw at the jump (+0xF3A4 stays 0 / 2 through the hop, no animation 1 in the air); with `jump 48 / wait 0.3 / attack own / wait 2` nothing in the air either. Mode 2 Skeleton `state a: attack own / wait 0.2 / anim 0 / move forward 2 / wait 3`: the throw ends at the `anim 0` (state back at once, no bone on animation 0) and it walks on at once (no 5 s stand). Mode 1 Merman (fm68) `state a: every 4: attack own` plus `anim 0` every second (`every 1: anim 0`): its wind-up is never cut (animation 1 runs to its key 12, it spits and backs off, state 0 again), no freeze.
134. (tested 2026-11-15 with proxy 15:09, both recomps no crash: partial/FAIL: walked right ~6 s, then turned round mid-floor and walked left,; 1627b459 (as 137): PASS; see results) The hold through a jump again (game item 124's suspicious result), mode 1, an Axe Knight with the player FAR away (its own think in its walk), `state a: face right` then `goto b` / `state b: while 1: move forward 1 / jump 48 / wait 1`: it moves RIGHT through every hop (+88 grows in the airborne frames too; +128 > 0 on every frame once it moves) and lands walking right (its first sprite's flip 2 on the ground; it may show flip 0 in the air: its own code draws it so), progressing about 60 px a second until a wall. The same with `face right` in state b (one state).
135. (tested 2026-11-15 with proxy 15:09, both recomps no crash: PASS evil / oferia / amala (projectiles in frames), see results) The standing-still classes beside their own AI, each `state a: move toward player 1` with `every 4: attack own`: Malachi (evil, from its state 0) stands through its spell (+128 0 while +0xF3A4 is 3), never slides into a wall or through its spell; the Frozen Shade (oferia) stands (vx and vy 0) through its state 3 and its shot comes 3-22 frames after the call; the Amalaric Sniper (amala, hovering, in its state 5) is NOT refused (state 8 and animation 2 within a frame of the call, +0xF7F0 0) and does not drift while its state 8 runs; Imp (+0xF41C 0 at the call) and Moldy Corpse (+0xF4E0 / +0xF4E4 0) fire once each. Harpy: refused while it wanders (state 1), works once it flies about the player (state 2).
136. Preview in game rooms (with item 121's other checks): the room is 120 cells wide or more and 68 tall; the camera does not jump and the room is not in a corner under the HUD; the player and the enemy stand on the floor near the room's bottom. (No game needed:) the AI page's preview of a Dead Warrior (halfh) or Man-eating Plant (syoku) clone faces the way its AI faces.

## Round 52: review round 49 and game item 134 / the Merman copy's freeze (added 2026-11-15)
Code: hodai_exe.h (Enemy::lift: the think after the AI's jump counts as airborne for the walk, its own turns, the hold and air_side, and refuses a second jump and attack own; air_side / ahead only in ClassInfo::air_noise states (axe 1, fm68 0 / 1) and only when the state at landing is the take-off state, unchanged in the air; own_anim_busy also in the attack's busy states however the attack began; air_refuse: on_ground() fail closed for the airborne refusal) + hodproxy.cpp (kAttack: the Axe Knight's three throws, sub 1 / 2 / 3, with +0xF41C 0 and +0xF400 0.0 in mode 1; kAirNoise; 255 words) + enemyai.py (ATTACK_OWN axe x3, face / stands, texts) + enemies_ai.js (preview ghost from the release frame; the "own states not modelled" note) + basegame_axe_am.json (attack own 1 / 2 / 3) + basegame_fm68.json (no anim). Proxy rebuilt 16:19 (md5 1627b459). Fast captures or per-frame memory reads that FOLLOW THE CAMERA. Log first: no "... own attack is not as the tools know it" for any of the 12 (the Axe Knight's now names 64 words).
137. (tested 2026-11-15 with proxy 1627b459, both recomps 60 s no crash: PASS both versions (turns only at walls), see results) Item 134 again (the take-off think), mode 1, an Axe Knight, the player FAR on its left (its own think in its walk, state 1), both `state a: face right / goto b` + `state b: while 1: move forward 1 / jump 48 / wait 1` AND the one-state version `state a: face right / while 1: move forward 1 / jump 48 / wait 1`: it goes RIGHT through every hop until a wall (+88 grows; +128 > 0 on every ground frame and on the airborne frames after the first; landings walking right). Read the frame right after each jump (vy about -300, +294 may still read 0): +128 stays > 0 there (before: -60 at x 1675 and it walked back). It may show flip 0 in the air (its own code draws it so).
138. (tested 2026-11-15 with proxy 1627b459, both recomps 60 s no crash: hold ends at its own turn, but it then turns every 5 s (not left for good), see results) The hold without jumps, mode 1, Axe Knight, `state a: face right / move forward 1 / wait 1000`, placed facing right, the player far away: it walks right; after about 5 s, at a stomp pause, its own timer turns it (+0xF3C0 turns negative on the ground) and it walks LEFT, no flicker back right away (the hold ends with its own turn, as documented); from then on its own walk timer turns it every 5 s, back and forth, as without the AI (corrected in round 53: the game run showed this, and it is the class's own walk, not the hold).
139. (tested 2026-11-15 with proxy 1627b459, both recomps 60 s no crash: PASS (straight / lobbed axe in frames), see results) Axe Knight `attack own 2` / `attack own 3`, ONLY MY AI (mode 2), `state a: face player / attack own 2 / wait 3` (then the same with 3): state 3, sub-state +0xF3D4 2 (3), animation 2 once from its start; +0xF3EA 0 -> 1 about 20 frames in; ONE axe: with 2 it flies straight ahead (about 150 px/s, level), with 3 it is lobbed up in an arc; state put back about 55 frames after the call. Frames of the axe.
140. (tested 2026-11-15 with proxy 1627b459, both recomps 60 s no crash: PASS by memory (far only), see results) The same beside its own AI (mode 1), `every 4: attack own 2` and `every 4: attack own 3`, near and far from the player (from its walk 1 and approach 2): it turns to the player, stands, state 3 sub 2 / 3, animation 2, one axe each (straight / lobbed), then its own state 2; +0xF41C reads 0 and +0xF400 0.0 right after each call. Never while it is in the air or in state 3.
141. (tested 2026-11-15 with proxy 1627b459, both recomps 60 s no crash: PASS (60 s, no freeze; anim-0 variant not exercised), see results) The Merman's "its own AI" copy (the /api/enemylib/ai_original script for fm68, re-fetched: it plays no `anim` now) in "plus mine", 60 s near the player: its attack cycles (states 2 -> 3 -> 4 -> 0) never stop; it is never in state 2 with an animation other than 1 for more than a frame. Also mode 1 with `every 0.5: anim 0` plus its own AI (no attack own): whenever its own AI enters its wind-up by itself the animation stays 1 (the `anim 0` calls are ignored in states 2-4) and it spits each time.
142. (tested 2026-11-15 with proxy 1627b459, both recomps 60 s no crash: FAIL: bone thrown while falling with walls off,; d51cad5e (as 144): PASS; see results) Item 133's refusals with walls off: mode 2 Skeleton `state a: walls off / gravity on / jump 48 / wait 0.3 / attack own / wait 2`: no throw in the air.
143. (No game needed: the preview) The AI page's preview of a Skeleton / Axe Knight with "plus mine", `face right` then `attack own` with the player on its left: it turns left first and the ghost marker leaves to the left; a Moldy Corpse with `move toward player 1` then `attack own` stands through its attack (round 53: the Merman backs off about 50 px after its spit, the Imp moves on until its shot, then stands: item 148); the note under the preview says it does not run the enemy's own AI.

## Round 53: review round 50 and game item 142 (added 2026-11-15)
Code: hodai_exe.h (on_ground with collision off: airborne while vy is not 0 or the walls-off fall timer runs, else the feet points' floor, the game's answer only without feet points; walls() forgets the think's cached answers when it changes the collision; the on_ground sensor 0 on the lift think; AttackOwn::wait / wait_sub: own_anim_busy only in the states / sub-states that wait on an animation; AirTimer + note_own: a timer turn on an airborne think of an air-noise state is kept, ground_side flipped, the hold ended) + hodproxy.cpp (kAttack waits for 6 classes and 16 more words, 259; kAirTimer: the Axe Knight's state-1 5 s timer and the Merman's state-0 wander timer, 24 words, checked fail closed per class) + enemyai.py (preview: exe walls-off on_ground, the Merman's back-off, the Imp's stand from its shot, waits; texts) + enemymaker.py (own_wait, exe) + enemies_ai.js ("plus mine" note) + basegame_axe_am.json (no "overhand"). Proxy rebuilt 17:29 (md5 d51cad5e). Fast captures or per-frame memory reads that FOLLOW THE CAMERA. Log first: no "... own attack is not as the tools know it" and no "... own walk timer is not as the tools know it".
144. (tested 2026-11-15 with proxy d51cad5e, both recomps 60 s no crash: PASS (rises 48 px, no throw), see results) Item 142 again: mode 2 Skeleton `state a: walls off / gravity on / jump 48 / wait 0.3 / attack own / wait 2`: the jump RISES about 48 px (vy about -235 on the frame after the call; it used to fall at once), then it falls through the floor (walls off) and NO throw at any point (+0xF3A4 never 3, +0xF3B9 stays as it was). Also with `wait 1.0` before `attack own` (falling through the floor then): no throw.
145. (tested 2026-11-15 with proxy d51cad5e, both recomps 60 s no crash: mode 2 PASS; mode 1 FAIL (falls through the floor, no attack),; F9CC12AA mode 2: PASS; see results) Walls off on solid ground: mode 2 Axe Knight `state a: walls off / gravity off / wait 0.5 / attack own / wait 3`: it stays where it stands (y unchanged, +293 0) and at 0.5 s plays animation 1 with state 3 and ONE axe 43 frames in (it was always refused). (Round 54: mode 2 ONLY. Beside its own AI (mode 1) this is expected to fail: its own think reads "airborne" with collision off and adds its own gravity, so it sinks through the floor and the attack is refused; the AI check now warns: item 152.) Its `jump 48` with `walls off / gravity on` rises about 48 px, then falls through the floor.
146. (tested 2026-11-15 with proxy d51cad5e, both recomps 60 s no crash: Merman PASS; Frozen Shade / Imp not exercised, see results) The busy mask, beside its own AI with `every 0.5: anim 0` (no attack own): the Frozen Shade during its state 3 (its shot and 5 s rest) and the Imp in its state 7 now SHOW animation 0 (no freeze, their attacks finish: the ice shot, the Imp's shot); the Axe Knight in state 3 sub-state 0 (its roll, the player far) plays animation 0, but once it throws (sub-state 1-3) the throw's animation runs to its end (one axe); the Merman's states 2 / 4 still keep animation 1 / 2 (no freeze), its state 3 shows animation 0; Malachi's spell (state 3) completes and casts.
147. (tested 2026-11-15 with proxy d51cad5e, both recomps 60 s no crash: PASS, see results) on_ground after a jump, mode 1 or 2: `state a: jump 48 / goto b` + `state b: if on_ground == 1: say "g"` (or a speech-free check: `if on_ground == 1: anim 2`): nothing on the think right after the jump; the reaction comes only once it has landed.
148. (No game needed: the preview) "Plus mine" `move toward player 1` then `attack own`: the Merman stands through its wind-up, then backs off about 50 px away from where it faces (slowing, 0.8 s) and stands; the Imp keeps moving until its shot (about half a second in), then stands. Walls off: a Skeleton falling through the floor never starts its throw; an Axe Knight with walls off and gravity off on the floor does (with "only my AI": beside its own AI it sinks in the game, which the preview does not show; the AI check warns, item 152). The "plus mine" note of a Merman / Skeleton / Axe Knight clone says your play-animation actions are ignored while its own attack waits on its animation.
149. (tested 2026-11-15 with proxy d51cad5e, both recomps 60 s no crash: not seen (no own timer turn in 60 s), see results) Timer turn at a take-off (hard to time: try many hops), mode 1 Axe Knight in its walk (state 1), `while 1: move forward 1 / jump 48 / wait 1`: when its own 5 s walk timer comes due on the think right after a jump (+0xF3FC passes 5.0 there and +0xF3C0 flips), it lands walking the new way and keeps it (before: turned back on landing). The Merman's 1 s re-aim in its state 1 at a take-off is still turned back (known limit).

## Round 54: review round 51 and game item 145 (added 2026-11-15; proxy built 18:34, md5 f9cc12aa, unreviewed)
Code: hodai_exe.h (AttackOwn::wait_sub: one sub-state mask per state; the Axe Knight's mask now state 3 sub 1|2|3|5 and state 4 sub 1|2|3; ground_now keeps the walls-off rule in the think whose `walls on` turned the collision on from off (ExeHost::coll0); jump refused with walls off and the AI's gravity off; the air-timer comment), hodproxy.cpp (kAttack axe: the masks and 38 more code words for the lunge, the charge and their shield gate; site[112]; the kAirG walls-off note), enemyai.py (BASE_GAME_OWN_AIR_GRAVITY warning; preview: ledge_ahead with the engine's on_ground, jump refused walls off + gravity off, the Merman's wait_frames; "freezes" wording), enemies_ai.js / enemymaker.py (own_freeze wording, the preview note), docs.
150. (tested 2026-11-15 with proxy F9CC12AA, both recomps 60 s no crash: not exercised: both knights stuck in state 2 (anim 0) for 54 s, no lunge/charge, see results; round 55 found why: its state 2 counts its walk's cycle ends and the forced `anim 0` every 30 frames restarted the 68-frame walk, so the count never moved: now the walk is never restarted and state 2 ignores the AI's animations: retest with round 55) Axe Knight WITHOUT its shield (the level editor's "No shield" box, formerly "No body", ticked on the placement), beside its own AI (mode 1), `every 0.5: anim 0` (no attack own), the player near so it attacks: when its own roll picks the lunge (state 3 sub-state 5: animation 4) or the charge (state 4: animation 8 three times, then the dash on animation 4), the animation stays 4 / 8 to its end (the `anim 0` calls are ignored there) and it completes them, back to state 2; during its roll (state 3 sub-state 0) animation 0 shows. With the shield (box not ticked) it only throws until its shield breaks; once the shield is broken (sub_822F5D38 clears +0xF3E8 at 0x822F5E5C) it lunges and charges too. During its state 2 (approach) the `anim 0` calls are ignored too (round 55: a cycle state), so it reaches its attacks.
151. (tested 2026-11-15 with proxy F9CC12AA, both recomps 60 s no crash: PASS. The air part passed; the "FAIL" was a misread (round 55 re-read the memory): after landing both enemies jumped 48 px every 3 s; there was no attack because `attack own` right after `jump` in the same think is refused by design (the game still says "standing" on the jump's frame and the next: game items 131 / 134). The script below now has a wait between them) `walls on` in mid-air, mode 2 Skeleton or Axe Knight: `state a: walls off / gravity on / wait 0.4 / walls on / jump 48 / wait 1 / attack own / wait 3` placed over a pit or after falling a little (any moment it is in the air when `walls on` runs): no jump and no attack at that moment (it keeps falling, lands on a floor with walls on, and from then on each pass jumps 48 px, lands, and throws on the ground). Before: it jumped (or threw) in mid-air.
152. (tested 2026-11-15 with proxy F9CC12AA, both recomps 60 s no crash: PASS (backend; minoHD sinks in game), see results) (Enemy Maker, no game needed) An Axe Knight, Minotaur, Yorick (class succ; named "Succubus" before round 56) or Mimic in "plus mine" with `walls off` in its script: the AI check shows the warning that it will sink through the floor beside its own AI (the Axe Knight's adds "or use walls off with only my AI"); the same script in "only my AI" (Axe Knight) shows no such warning. In game (optional): mode 1 Minotaur / Yorick (succ) / Mimic with `walls off / gravity off` on solid ground sink through the floor as the Axe Knight did.
153. (tested 2026-11-15 with proxy F9CC12AA, both recomps 60 s no crash: PASS (no jump with gravity off), see results) `jump` with walls off and gravity off, mode 2 Axe Knight or Skeleton on solid ground: `state a: walls off / gravity off / wait 0.5 / jump 48 / wait 2`: it does NOT jump (y unchanged, vy 0; before round 54 it would rise for ever). With `gravity on` instead it rises about 48 px, then falls through the floor (as item 144).

## Round 55: review round 52 and game item 150 (added 2026-11-15; proxy rebuilt, unreviewed)
Code: hodai_exe.h (OwnWait: the wait masks per class, not per attack, with the cycle states; own_anim_busy reads Services::own_wait, request-byte classes included; `anim` asks SetAnimation with force 0 (anim_keep): the animation it is playing is never restarted; jump_v with the class's per-frame add and the axe knight's state-2 add; ground_now with a rejected feet point), hodai_game.h (jump_peak / jump_speed / JumpCache extra_f, kAirFMax), hodproxy.cpp (kOwnWait: 9 classes, 138 code words; the repeat words of SetAnimation; kAirG: halfh and matan0 per frame, the axe knight's state 2; kAttack: the masks moved out, 0x822F3FDC checked), enemyai.py (OWN_WAITS, the cycle warning, halfh in the sinking warning and its gravity-off wording, the per-class wait wording; preview: no restart of the playing animation, the walls-on think rule), enemymaker.py (own_cycle), enemies_ai.js (the page's notes), docs.
154. (tested 2026-11-22 Wrexxial: PASS (attacks 9x, never stuck), see results part 31) Axe Knight beside its own AI (mode 1), `every 0.5: anim 0`, the player near: it walks, approaches (state 2) and ATTACKS (state 3) within a few seconds, again and again, never stuck in state 2 (item 150's run sat there 54 s). Its animation in state 2 stays its own walk (memory: the walk's frame +0x14 keeps running, never back to 0 every 0.5 s). Without the shield it also lunges / charges (item 150's checks).
155. (tested 2026-11-22 Wrexxial: attacks; anim 3 shows in state 2 about 10%, see results part 31) The same with `every 0.25: anim 0` / `every 0.5: anim 3` (two animations by turns), Axe Knight mode 1: it still attacks (state 2 ignores both); in its walk (state 1) animation 3 shows between the anim 0 calls.
156. (tested 2026-11-22 Wrexxial: close: shot and dash complete; anim 0 also in state 4, see results part 31) Frozen Shade beside its own AI, `every 0.5: anim 0`, the player in range: it floats (state 1), turns (state 2) and attacks: its shot (state 3) and its dash (state 4: sub-state 1 waits for frame 187 of animation 1, then sub-states 2 / 3 / 4): the dash completes and it goes back to state 1 (before round 55 the AI's animation could freeze it in state 4 sub 1 for good). `anim 0` shows only in states 0 / 3.
157. (tested 2026-11-22 Wrexxial: both cycle, none stuck; Nova anim 0 in state 3 too, see results part 31) Nova Skeleton and Amalaric Sniper beside their own AI with `every 0.5: anim 0`: both keep cycling through their own states and attacks (the Nova Skeleton's beam, states 4-6; the Sniper's state 5 to 8 / 9, its state 9 sub 2 waiting on animation 5), none stuck; the Nova Skeleton shows animation 0 from the AI only in its start (state 0) and its 1 s rest after each beam (state 7) (its other states wait or move on only at cycle ends; round 56 correction); the Enemy Maker warns for both.
158. (tested 2026-11-22 Wrexxial: casting loop OK; melee/landing not triggered, see results part 31) Malachi beside its own AI with `every 0.5: anim 0`: its melee (state 2, animation 0's first run) and its landing (state 1 sub 3) complete; it keeps hopping and casting (state 3) as before.
159. (tested 2026-11-22 Wrexxial: PASS (no restart at 0.2 s), see results part 31) `anim N` repeated in mode 2 (any base-game class, e.g. Skeleton `every 0.2: anim 0`): the walk is never restarted (its frame +0x14 runs on, no stutter); `attack 1` still starts its one-shot each time it is called after the last one ended.
160. (tested 2026-11-22 Wrexxial: Dead Warrior sinks ~40 px then stops; Moldy Corpse stays; move stop holds, see results part 31) Dead Warrior (halfh) beside its own AI with `walls off / gravity off` on solid ground: it sinks through the floor (its own 5.0 px/s a frame pull: the Enemy Maker now warns, item 152's check for it); the Moldy Corpse (matan0) with the same script stays on the floor (its position is at its feet). With `walls off / gravity off / move stop` (every frame) the Dead Warrior stays put while the move holds it.
161. (tested 2026-11-22 Wrexxial: Moldy Corpse and Axe Knight ~48 px PASS; Dead Warrior cut short (28-46 px), see results part 31) `jump 48` beside its own AI (mode 1, walls on) for the Dead Warrior and the Moldy Corpse, and for the Axe Knight while it approaches (state 2): each rises about 48 px (memory: the top of the jump 48 +-2 px above the take-off). Before round 55 their own adds were left out of the solver, so these jumps rose only about 34 px (halfh / matan0) and 35 px (the Axe Knight in state 2).

## Round 56: review round 53 (added 2026-11-15; no proxy change: Enemy Maker texts, warnings and "its own AI" files only)
162. Skeleton beside its own AI (mode 1) with `walls off` (gravity on or off) placed on solid ground: it goes to its fall state 4 at once and stays there (memory: +0xF3A4 = 4 every frame; its main sprite hidden, the falling pose shown), never walks or throws by itself, `attack own` is refused, and an `anim` plays on the hidden main sprite. The Enemy Maker warns ("keep walls on beside its own AI, or use walls off with only my AI"). Mode 2 with the same script: no warning, it stands and walks as the AI says.
163. Walls off beside their own AI (mode 1), on solid ground, for Glasya Labolas, the Fleaman, the Cave Troll, Malachi and the Merman: once its own AI jumps, hops or falls into its landing wait, it stays there (Glasya: state 1 with sub-state +0xF3D0 = 2; the Fleaman before its state 4; the Cave Troll in its state 2; Malachi before its landing state 3; the Merman's timers stop moving it to state 1 / 6). Read in the code only; the Enemy Maker warns for each.
164. (Enemy Maker, no game needed) Names: the Succubus is class sakyu (its sprite flies, a woman in a red dress in its standing placement), Yorick is class succ (a skeleton); the Enemy Maker's list, the AI check's warnings and the "its own AI" entries use those names.
165. (tested 2026-11-22 Wrexxial: 46.8 px PASS, then falls out (walls off), see results part 31) Moldy Corpse beside its own AI with `walls off / gravity on`, `jump 48`: it rises about 46-47 px (1-2 px short of the 48 asked; known, not warned).
166. (tested 2026-11-22 Wrexxial: PASS (Skeleton once then loop; Axe Knight one-shot), see results part 31) `attack 1` then at once `anim 1` (mode 2, Skeleton or Axe Knight): animation 1 plays once (the forced one-shot) and does not switch to looping; `anim 1` said again after it ends makes it loop (Axe Knight: animation 1 is a one-shot in its own table, so it plays once again).

## Round 57: an enemy's own gravity (Enemy Maker "Gravity"; added 2026-11-15; proxy rebuilt 22:14, md5 730959c6, DLC modules need a rebuild; unreviewed)
Code: hodproxy.cpp (baseclones.txt "gravity <name> <k>" lines, bcx_read_gravity; bcx_grav_*: the clone's +232 = the class's own x k, around the class's think), hodai_engine.cpp (the AI area's "HAIG" record; the stand-in found through sub_82232BA0, its +232 = its own x k; jump_v / the walls-off fall use it), customenemies / enemyproxy / enemyclone / enemylib / enemymaker / enemies.js. ENEMY_AI.md 4.9.
167. (tested 2026-11-15 with proxy cd40ddcc, no crash: PASS (rise ~48, air 1.1 / 0.55 s), see results) Base-game clone, Zombie with `jump 48` ("only my AI" or beside its own), Gravity 0.5 and then 2.0: each jump rises about 48 px (memory: the top 48 +-2 px above the take-off; the clone's +232 reads 0.5 / 2.0, the original Zombie's beside it stays 1.0); at 0.5 it is visibly floatier (about 1.4 s in the air vs 1 s), at 2.0 snappier (about 0.7 s).
168. (tested 2026-11-15 with proxy cd40ddcc, no crash: not seen (DLC zombies never surfaced), see results) (part 33, engine 1b48d0cdce10: PASS, +232 0.5 / 2.0, apex 0.55 / 0.26 s, rise ~48 px) (part 31, Wrexxial 2026-11-22: FAIL gravity: +232 = 1.0 and the same airtime for 0.5 and 2.0; jump 48 px OK) DLC clone (e.g. a Zombie or Panther clone, modules rebuilt), `jump 48`, Gravity 0.5 and 2.0: rises about 48 px each time; memory: the stand-in's +232 (stand-in = the object whose +62424 is the DLL object) reads 0.5 / 2.0, an unmodified DLC enemy of the same kind stays 1.0. A clone with Gravity and no AI of its own: its own behaviour, falling at the scaled gravity.
169. (tested 2026-11-15 with proxy cd40ddcc, no crash: PASS roughly (1.46:1:0.79; k2 capped), see results) Fall speed comparison: the same base-game clone with Gravity 0.5, 1 (empty) and 2.0 walked off a ledge (or `walls on` after spawning in the air): the time to fall 64 px about 1.41 : 1 : 0.71 (k^-1/2); vy after 0.5 s about 0.5x / 1x / 2x of the plain one. The same for a DLC clone.
170. (tested 2026-11-15 with proxy cd40ddcc, no crash: PASS (+232 1.0 / 0.25 / 0.35; cyupa log text says 0.5), see results) Persephone x user: a Persephone clone with Gravity 2.0: memory +232 = 1.0 (her own 0.5 x 2, set by her first update) from her first think; Gravity 0.5: 0.25. Her own hops / falls (beside her own AI) look like a normal enemy's at 2.0, very floaty at 0.5. Cave Troll with Gravity 0.5: +232 = 0.35 from its first frame (its own 0.7 x 0.5).
171. (tested 2026-11-15 with proxy cd40ddcc, no crash: PASS, see results) hodproxy.log: "bcx: <name>: gravity x2.00" (or "no AI, gravity x2.00") per clone with Gravity, "a <class> clone's gravity scale: ..." once per class; no "refused" lines for the tools' own file. An older dxgi.dll with the new file: logs "line N refused: unknown" for the gravity lines only, the clones still run (with the class's gravity).

## From-scratch enemies: milestone M1, the static dummy "Gloop" (added 2026-11-15; nothing run in game yet)

Code: tools/hodlib/scratch/ (guestlib, xexwrite, ownkind, m1), docs FROM_SCRATCH_ENEMY_DESIGN.md "Phase 1 / M1
results" (P1.6). Built offline: XEX projects/enemymods/DLL_Gloop/own/DLL_Gloop.xex (guest slot 0x87F00000), host
libraries projects/enemymods/DLL_Gloop/{dojutsu,wrexxial}/harmonyrecomp_DLL_Gloop.dll, level
projects/zz_test_scratch_m1.json (3 Gloops at x 1650/1760/2250, y 735). Rebuild everything with
`python -m hodlib.scratch.m1` from tools/ (about 45 s); offline checks: `python -m hodlib.scratch.selftest`.
Install: build_package.build(project) with "package" set to a free safe package (default 20; HoDEditor_20 already
exists here, so 19/18/17/10/9), or the editor's Play. Both recomps (Dojutsu release runtime, Wrexxial v0.6.0); close
the game after each run; fast captures or memory reads for the animation.

172. (tested 2026-11-16: PASS both recomps (registered, image 87F00000, 315 functions), see results) Module loads: hodmods/modules.txt lists dll/enemy/dll_gloop.dll; hodproxy.log shows it registered; the runtime
     log shows DLL_<flip>.dll (DLL_gloop for package 20) loaded at 0x87F00000; no trap at the stage start.
173. (tested 2026-11-16: PASS Dojutsu (3 slimes on the floor, blinking), see results) It stands and animates in its own colours: three green one-eyed slimes with horns on the floor by the player
     starts, bobbing / squashing and blinking (a 4-frame loop of about 68/60 s); not falling, floating or invisible.
174. (tested 2026-11-16: PASS (10 damage, knockback), see results) Touching one hurts the player (contact damage and knockback).
175. (tested 2026-11-16: partial: hits land; HP-1 copy dies, vanishes, drops a Potion; full 30-HP kill not done, see results) It takes hits, dies after a few (HP 30), disappears, drops a Potion every time, gives points; no leftover box
     that can still be hit; no crash afterwards or when leaving the stage.
176. (triage 2026-12-05: still owed as part of item 207 (compendium after a real save)) (tested 2026-11-16: not run, see results) The Monster Compendium lists "Gloop" (portrait, description "A one-eyed slime ..."); its kill count goes up per
     kill (record index 246 when installed as package 20).
177. (tested 2026-11-16: not run (5 fresh loads OK), see results) A second load of the stage, another stage, then back: no crash; the slimes appear again (module released with
     s10 and loaded again).
178. (tested 2026-11-16: partial (Wrexxial loads; no input reached), see results) Items 172-177 on the other recomp too.
179. (tested 2026-11-16: not run, see results) Optional memory reads: the DLL object (stand-in +62424) has its vtable at +0 (0x87F01000-0x87F02000) and +56 ->
     "DLL_Gloop"; the main descriptor +17452 gets a box id >= 0 each frame; part 0 +41 = 0 after the death.
180. (triage 2026-12-05: NEEDS THE USER (only with the user's own Xenia, game and DLC)) Optional, only if the user has Xenia with their own game and DLC: the installed package folder in Xenia's
     content: the module loads (XexLoadImage of dll\enemy\DLL_gloop.dll), no unimplemented-instruction or
     invalid-access lines, same behaviour (our real PowerPC run by Xenia's JIT, no recompiler).

## From-scratch enemies: milestone M2, the walker "Fungo" (added 2026-11-16; nothing run in game yet)

Code: tools/hodlib/scratch/ (walker, m2world, m2, selftest_m2; guestlib's patrol hooks), docs
FROM_SCRATCH_ENEMY_DESIGN.md "M2 results" (M2.6 has these steps in full). Built offline: XEX
projects/enemymods/DLL_Fungo/own/DLL_Fungo.xex (guest slot 0x87D00000), host libraries
projects/enemymods/DLL_Fungo/{dojutsu,wrexxial}/harmonyrecomp_DLL_Fungo.dll, level projects/zz_test_scratch_m2.json
(package 19; four Fungos: A x 400 left floor, B x 980 platform, C x 1400 by the pit, D x 1950 on the slopes' plateau).
Rebuild with `python -m hodlib.scratch.m2` from tools/ (about 45 s); offline checks: `python -m hodlib.scratch.selftest`
(15 of 15). M1's Gloop (0x87F00000, zz_test_scratch_m1.json) is unchanged and can be tested beside it.
Keys in --mnk_mode (the SDKs' defaults; no keybind override in either game): walk A / D; jump Space (Dojutsu also ;);
**attack L on Dojutsu, R on Wrexxial** (the pad's X); K on Dojutsu is the right-stick press (the zoom toggle M1's
test hit); X on Dojutsu is Start. Close the game after each run; fast captures or memory reads for the movement.

181. (tested 2026-11-16: PASS both, see results part 17) Module loads: modules.txt lists dll/enemy/dll_fungo.dll; hodproxy.log shows it registered; the runtime log shows
     it at 0x87D00000 with 326 functions; no trap at the stage start.
182. (tested 2026-11-16: PASS; minor: D floats ~10-15 px at the left slope foot ~2 s, see results part 17) The four stand on their floors in their own colours (red cap, white spots, cream stem), feet on the ground (not
     floating or sunk), and walk in the walk animation (feet stepping), mirrored when walking right.
183. (tested 2026-11-16: PASS, see results part 17) Walls and edges: A turns at the room's left edge and at the 4-cell wall without pushing into it; B turns at both
     edges of its platform and never falls; C turns at the pit's edge and at the platform's side.
184. (tested 2026-11-16: PASS (0.49-1.42 s), see results part 17) Pauses: now and then one stops for about 0.5-1.4 s in the idle animation (it blinks), then walks on.
185. (tested 2026-11-16: PASS first half-loop; closing wall not reached in 60 s, see results part 17) Slopes: D walks down the 45 degree slope and on to the pit's far edge, turns, then up the 45 degree slope, over the
     plateau, down the two-cell slope, and turns at the closing wall; it never turns on a slope (about 80 s a loop).
186. (tested 2026-11-16: PASS both, see results part 17) Touch hurts (contact damage, knockback), as M1's 174.
187. (tested 2026-11-16: PASS both (4 hits, Potion, no box); points not checked, see results part 17) The full kill (M1's 175 left over): about 4 hits with L / R kill a 30-HP Fungo; it vanishes, drops a Potion every
     time and gives 150 points; no leftover box (walk through the spot and swing: no damage, no hit); it does not
     slide or fall after death; no crash.
188. (triage 2026-12-05: still owed as part of item 207) (tested 2026-11-16: NOT RUN again (part 18), see results part 18) (part 21: same as 200: Fungo/Snort kills count in memory, lost on Exit Game) (tested 2026-11-16: NOT RUN, see results part 17) Compendium (M1's 176): "Fungo" with its portrait and text; the kill count goes up per kill (record index 236 for
     package 19).
189. (tested 2026-11-16: NOT RUN again (part 18), see results part 18) (part 20: Wrexxial PASS too: the exit box is the runtime's ImGui message box, confirmed by a mouse click on Yes) (part 19: Dojutsu PASS: Chapter 1 then back, fresh Snorts acting; Wrexxial exit box not confirmed by keys) (tested 2026-11-16: NOT RUN, see results part 17) A second stage and back (M1's 177): restart the stage, another stage, then back: no crash; the Fungos appear and
     walk again.
190. (tested 2026-11-16: PASS for 181/183/186/187, see results part 17) Wrexxial (M1's 178): items 181-189 there too, at least touch and the kill (attack R).
191. (tested 2026-11-16: PARTIAL: +17600 is an int not +/-1.0f; +188 always -1.0, see results part 17) Optional memory reads: the DLL object (stand-in +62424): +0 = 0x87D01160, +56 -> "DLL_Fungo" (0x87D01634),
     +668..+680 = (-9, -35, 9, 1), +688 = 0, +553 = 1, stand-in +293 = 1; +17600 dir +/-1 flipping at each turn,
     +17620 / +17624 turn and pause counts rising, +172 = +/-40.0 walking, 0 pausing.
192. (triage 2026-12-05: NEEDS THE USER (Xenia, as 180)) (tested 2026-11-16: NOT RUN, see results part 17) Optional (as 180): the package in Xenia, if the user has it: the module loads, no unimplemented-instruction
     lines, the same walking.

## From-scratch enemies: milestone M3, an AI compiled to PowerPC, "Snort" (added 2026-11-16; nothing run in game yet)

Code: tools/hodlib/scratch/ (aicomp: the Enemy Maker's AI bytecode compiled to PowerPC, no interpreter; ailib: the
AI's engine side; aidiff: the differential test against enemyai.Vm; m3world; m3; selftest_m3), docs
FROM_SCRATCH_ENEMY_DESIGN.md "M3 results" (M3.6 has these steps in full). Built offline: XEX
projects/enemymods/DLL_Snort/own/DLL_Snort.xex (guest slot 0x87C00000, 369 functions), host libraries
projects/enemymods/DLL_Snort/{dojutsu,wrexxial}/harmonyrecomp_DLL_Snort.dll, level projects/zz_test_scratch_m3.json
(package 19; three boars: P x 328 penned in by 2-cell blocks at cols 16 and 24 next to the player start x 160, A x 900
on the open floor, B x 2000 on a platform 4 cells up, cols 110-139). Rebuild: `python -m hodlib.scratch.m3` from
tools/ (about 40 s); offline checks: `python -m hodlib.scratch.selftest` (27 of 27). Its AI (a HoD Script) paces,
notices a player on its floor within 160 px, squeals ("!" frame, `say`), runs at 96 px/s, bites within 30 px (attack
animation 4: its hitbox reaches forward), rests 1 s when the player is more than 260 px away / off its floor / behind
a wall or a drop, and trots home. Keys as M2: attack L on Dojutsu, R on Wrexxial. Fungo (M2) was rebuilt after the S1
fixes and the slope-foot pause fix (the installed copy from the M2 test is the old build; reinstall the M2 level to
test the new one: item 203).

193. (tested 2026-11-16: PASS both, see results part 18) Module loads: modules.txt lists dll/enemy/dll_snort.dll; hodproxy.log shows it registered; the runtime log shows
     it at 0x87C00000 with 369 functions; no trap at the stage start (the AI's code runs from the first frame).
194. (tested 2026-11-16: PASS, see results part 18) The three stand on their floors in their own colours (brown boar, pink snout, pale tusk) and P and A pace slowly
     (walk animation) within about 96 px of where they stand; B paces its platform and turns at both edges.
195. (tested 2026-11-16: PASS both, see results part 18) Notice and chase (A, walk toward it from the left): within about 160 px on its floor it stops, faces the player
     with the "!" frame for 0.5 s, then runs at the player in the run animation (about 1.6 px a frame).
196. (tested 2026-11-16: PASS both (-12 HP), see results part 18) Bite: up close (under 30 px) it stops and plays the bite frame (its head forward) for 0.6 s; touching it or its
     head then hurts. Then it rests 1 s in the idle animation and either runs again (player still near on its floor)
     or trots home.
197. (tested 2026-11-16: PASS leash case; >260 px / ledge branches not driven; B stays, see results part 18) (part 19: walk-away >260 not reachable by walking (Soma ~100 px/s vs Snort 96); jump-height give-up PASS; ledge give-up PASS both, no jitter) Give up and go home: walk away (more than 260 px), or jump onto a ledge (more than 64 px up): it rests 1 s, then
     trots back (walk animation) to where it started and paces again. It never walks off B's platform.
198. (tested 2026-11-16: PASS both (5 hits, Potion, no box); 200 points probable from a memory diff, see results part 18) The pen (P): stand at the left block (col 16) and attack it (L / R) over the block: it runs to the block and
     stays there (rest, run, rest), so the hits land; it dies after its 40 HP (Soma did 9 a hit: about 5 hits),
     vanishes, drops a Potion, gives 200 points; no leftover box (swing at the spot: no hit); no crash.
199. (tested 2026-11-16: PASS bite/run contact, see results part 18) (part 19: pacing/trotting contact still not run) Touch hurts (as 186) in every state, and the bite's forward box hurts too.
200. (triage 2026-12-05: still owed as part of item 207) (tested 2026-11-16: NOT RUN (kill-count array unchanged in memory), see results part 18) (part 21: kill counts in memory at death (kills[136] for the Play slot, package 9); Exit Game reloads the save and drops it; compendium screen still not seen) (part 19: SKIPPED (not in the pause or main menu; behind the lobby)) Compendium: "Snort" with its portrait and text; the kill count rises (record index 236 for package 19).
201. (tested 2026-11-16: PASS for 193-198, see results part 18) (part 20: second stage and back PASS on Wrexxial) Wrexxial: 193-199 there too, at least the chase, the pen kill and no crash (attack R).
202. (tested 2026-11-16: PASS, see results part 18) Optional memory reads: DLL object (stand-in +62424): +0 = 0x87C012B0 (vtable), +56 -> "DLL_Snort" (0x87C01784);
     the AI's fields (doubles unless said): +17632 time (s, rising 1/60 a frame), +17640 entered, +17648 wait_until,
     +17656 / +17664 home x / y, +17740 state (u32: 0 patrol, 1 pace, 2 notice, 3 chase, 4 run, 5 bite, 6 rest,
     7 decide, 8 home, 9 trot), +17744 pc (u32), +17748 move (s32: 5 patrol, 1 toward, 0 stop, 4 home), +17780 say
     count (u32, +1 per notice), +17600 side (s32 -1 left / +1 right, not a float); +172 = +/-36 pacing, +/-96
     running, 0 resting; +17480 (the body descriptor byte) stays 0. The stand-in's +188 keeps the placement's facing
     (exe -> DLL only, as for every DLC enemy).
203. (tested 2026-11-16: PASS (no perched pause), see results part 18) Fungo again after the slope-foot fix (results part 17, item 182's minor): reinstall zz_test_scratch_m2.json; D
     never pauses perched on its rear foot at the foot of the 45 degree slope (it walks on until its centre foot is on
     the floor, then may pause). Resting y may still be up to ~1.5 px into the floor's top row after a slope or a fall
     (1007.5, 960.5): that is the game's own collision (the offline model gives 1007.7 / 1008.6 after jumps too).
204. (triage 2026-12-05: NEEDS THE USER (Xenia, as 180)) (tested 2026-11-16: NOT RUN, see results part 18) Optional (as 180): the package in Xenia, if the user has it: our AI's PowerPC runs there unrecompiled.

## Added 2026-11-16 (after part 22)
205. (tested 2026-11-16: GENERAL: one sprite set per class per stage, from the first-placed instance; stock first -> copy looks stock, copy first -> stock takes the copy's colours, see results part 23) (prepared 2026-11-16 09:29, NOT RUN: stopped because the user may be at the PC. Levels projects/zz_test_col_z_stockfirst.json, zz_test_col_z_copyfirst.json, zz_test_col_z_alone.json: copy 'tzc' of zombi with rows 0-9 all #ff00ff; run with scratchpad gt15/run_col.py TAG spec_z_*.json) **Base-game copy with own colours beside a stock enemy of the same class: general or fu_he only?** In part 22 the
     Ectoplasm copy drew with the stock sprites when a stock Ectoplasm was in the stage (its own folder never opened).
     Repeat with a classic class (zombi or ya_skl): a copy with loud colours beside a stock one, then the copy alone.
     If it's general, the Enemy Maker needs a warning for every base-game copy with own colours (or a proxy fix).
206. (tested 2026-11-16: blob uses rows 7 and 8 only (alternating ~0.3-0.6 s holds); rows 2-6, 9, 10 never seen in 11 s, see results part 23) (prepared 2026-11-16 09:29, NOT RUN: user may be at the PC. Level projects/zz_test_col_fh_rainbow.json: fu_he copy 'tfh' alone, rows 2 red, 3 green, 4 blue, 5 yellow, 6 magenta, 7 cyan, 8 white, 9 orange, 10 grey; gt15/run_col.py TAG spec_fh_rainbow.json grabs every 0.03 s for 11 s) **Ectoplasm palette cycling:** which rows the blob cycles through (2-8?) and in what order, so the recolour can
     cover the cycle (memory reads of the draw row, or colour each row 2..8 a different loud colour and capture).
207. (triage 2026-12-05: STILL OWED, single PC (the 238 run only opened the list; kills are lost on Exit Game without a save, part 21)) **The compendium screen after a real save** (stage clear) shows a from-scratch enemy's entry.

## From-scratch enemies: M4 step 4, the Enemy Maker end to end, "M4 Spikelet" (added 2026-11-16; nothing run in game yet)

Made only through the Enemy Maker's ops (new, own_import of 6 PIL-drawn PNG frames, save, the AI check, Build modules),
by scratchpad m4s4/make_spikelet.py (it makes a NEW enemy each run: don't run it again; to rebuild this one, press
Build modules on it in the Enemy Maker). Library enemy id apd3z, "M4 Spikelet", DLL_APD3Z, guest slot 0x87400000 (new);
store projects/enemymods/DLL_APD3Z/own (XEX 200 704 bytes, 369 functions), host libraries for both recomps (built
2026-11-16 in 36 s). Art: 6 frames of 32 x 32 on one page, one palette row (purple body, yellow back spikes, white
eye, dark feet), drawn facing left. Animations: 0 idle (1 key, loops), 1 walk (2 keys of 10/60 s, loops), 2 bite
(wind-up 12, lunge 18 with the mouth open, recover 12 = 42/60 s = 0.7 s, plays ONCE). Box 0 on every frame; the lunge
frame's box 0 reaches 6 px further forward (left). Collision box from box 0, half 8: (-8, -22, 8, 1). Record: HP 30,
attack 12, points 150, no drops. Its AI ("Only my AI", HoD Script; states 0 start, 1 walk, 2 bite, 3 biting, 4 rest):
walk animation and `move patrol 0.5`; a player within 56 px and 40 px up or down -> stop, face them, `attack 2`, then
wait for `anim_done`, `say "done"`, idle 1 s, walk again. Level projects/zz_test_m4_ui.json: the M3 level's room
(package 19, Chapter 1's tiles), P x 328 penned in by the 2-cell blocks at cols 16 and 24 next to the player start
x 160, A x 900 on the open floor (M3's B left out). Offline: selftest 36 of 36 (new m4flow); a package build of the
level carries own/ and both host libraries. Keys as M2: attack L on Dojutsu, R on Wrexxial.

208. (tested 2026-11-16: PASS both (export path, not the editor UI), see results part 23) Install through the editor: open zz_test_m4_ui in the level editor (the custom-enemies dialog lists "M4 Spikelet",
     made from scratch; the level check has no error for it) and Play. modules.txt lists dll/enemy/dll_apd3z.dll;
     hodproxy.log shows it registered; the runtime log shows it at 0x87400000 with 369 functions; no trap at the start.
209. (tested 2026-11-16: PASS, see results part 23) Look and patrol: P and A stand on the floor in their own colours and walk (2-frame walk, about 30 px/s), turning at
     walls and blocks (P paces between its blocks); the sprite is mirrored when it walks right (art faces left).
210. (tested 2026-11-16: PASS both (biting 0.68-0.70 s, say +1 at the switch, rest 1.04 s), see results part 23) **anim_done on the non-looping bite** (A, walk up from the left): within about 56 px it stops, faces you and plays
     the bite ONCE (wind-up, lunge with the mouth open, recover: 0.7 s), holds the last frame, and only then says
     "done" (the speech bubble), idles 1 s and walks again. FAIL if the bite loops with no "done", if "done" comes at
     once (before the lunge), or if it never leaves the bite. Use fast captures (frames every ~0.03 s through the
     bite) or memory reads: the part's +40 (animation-ended flag) turning 1 at the end, the AI state going 3 -> 4
     (likely item 202's field offsets; check the +56 name "DLL_APD3Z" first).
211. (tested 2026-11-16: PASS both (rest + lunge contact hurt -10; pure walking contact not isolated), see results part 23) **Touch damage via box 0:** walk into a Spikelet while it walks (not biting): touching hurts (attack 12). During the
     lunge its box 0 reaches 6 px further forward: a player standing just in front is hurt by that frame too. Its box 0
     is also what the player's weapon hits (no hit just outside the drawn body).
212. (tested 2026-11-16: PASS both (4 hits, vanishes, no drop; points not confirmed), see results part 23) The pen (P): stand at the left block (col 16) and attack over it: P walks to the block and bites at it (the bite
     and "done" repeat with 1 s rests), the hits land; it dies after its 30 HP (Soma about 4 hits), vanishes, gives 150
     points, drops nothing, leaves no box (swing at the spot: no hit); no crash.
213. (tested 2026-11-16: PASS for 208/210/211/212, see results part 23) Wrexxial: 208-212 there too (at least 210, 211 and the pen kill; attack R).
214. (tested 2026-11-16: NOT RUN (editor UI), see results part 23) (part 28: 0.3.0 package: Wrexxial PASS; Dojutsu release FAIL (Setup-Harmony Player Name prompt blocks the launch)) (part 26: buttons enabled, no refusal; the game never started from the editor in the dev checkout (no --launch -> run-game.ps1 -> 'game window not found')) Enemy Maker -> M4 Spikelet -> **Test in game** (the new button for from-scratch enemies): the test room (chapter
     32) with two Spikelets a few steps right of the players; they walk and bite as above; the status ends with
     "In the game: M4 Spikelet's test room".
215. (tested 2026-11-16: NOT RUN (editor UI), see results part 23) (part 28: 0.3.0 package: Wrexxial PASS (Maria, Same level); Dojutsu not run) (part 26: not tried: same launch path as 214) Enemy Maker -> M4 Spikelet -> Behaviour tab -> **Preview in game** (layout "flat", 240 px, toward): the room starts
     with one Spikelet facing the chosen character; it walks, bites when close and says "done" after each bite.

## Per-copy sprite names, "fix 1" (added 2026-11-16 afternoon; nothing run in game yet)

Built from docs/research/ENEMY_DLLS.md "Per-copy sprite sets" fix 1. Install (finalize) now renames a base-game
copy's sprite folder: main .opd, its _idx.dds / _uv.uvb, palette and pages get the first two characters replaced by
a code from (package, slot) (customenemies.sprite_code: base 36 of pkg x 10 + k; package 20 slot 0 = "5k", slot 1 =
"5l"; package 19 slot 0 = "5a"), lower-case, same length; the names inside the .opd are patched in place. baseclones.txt
gets "opd <game name> <file>" after the clone line; the rebuilt proxy (tools/bin/hodproxy/dxgi.dll, 2026-11-16 14:31,
407 040 bytes; the one before kept as scratchpad dxgi_before.dll) loads that file. Offline: unit tests
(tools/hodlib/test_copy_sprites.py, 9), selftest 40/40, suites customenemies 48/48, enemymaker 45/45, gravity 26/26.
Specs in scratchpad gt15/, run with `gt15/run_col.py TAG SPEC.json` (it rebuilds the level through Play's export, so the
new finalize and proxy are used). Colours: copy rows all #ff00ff (green #00ff00 for tzg).

216. (tested 2026-11-16: PASS both, see results part 24) **Boot check of the new proxy, Dojutsu:** `gt15/boot.py 25 dojutsu` (no Play): alive after 25 s; hodproxy.log
     has its usual boot lines and no crash. Then the same on **Wrexxial v0.6.0** (`boot.py 25 wrexxial` with the game
     switched to Wrexxial as in earlier parts). FAIL: the game exits during boot (code in the output) on either.
217. (tested 2026-11-16: PASS both, see results part 24) Zombie, **stock placed first**: `run_col.py sn_z_stockfirst spec_z_stockfirst.json` (stock zombi x 520, copy
     'tzc' x 720). PASS: frames show a normal zombie AND a magenta one at the same time; hodproxy.log has
     "bcx: zombi.2X0: sprite file 5kzombi.opd" (the name follows the Play package's number; any 2-char code, not
     "p_zombi.opd ... shared") and "draws from DLC..:data/opd/enemy/zombi_XX0/5kzombi.opd"-style path; the runtime log
     opens both D:\data\opd\enemy\zombi\ (p_zombi.opd, c_zombi.col, f_zombi.csr) and the copy's folder with its
     renamed files. (Before the fix, item 205: the copy looked stock.)
218. (tested 2026-11-16: PASS both, see results part 24) Zombie, **copy placed first**: `run_col.py sn_z_copyfirst spec_z_copyfirst.json`. PASS: the stock zombie stays
     stock (not magenta) while the copy is magenta. (Before: the stock one took the magenta.)
219. (tested 2026-11-16: PASS, see results part 24) Zombie, **copy alone**: `run_col.py sn_z_alone spec_z_alone.json`. PASS: magenta, animates (walks, turns,
     attacks) like a stock zombie: no missing frames, no invisible copy. A copy that is invisible or stock-coloured
     here means the renamed folder was not found: check hodproxy.log "bcx: line N refused" for the opd line.
220. (tested 2026-11-16: PASS (2izombi / 2jzombi), see results part 24) **Two copies + stock** (per-slot names): `run_col.py sn_z_two spec_sn_z_twocopies.json` (magenta tzc x 420,
     stock x 600, green tzg x 780). PASS: magenta, stock and green all at once; two different "sprite file" names in
     hodproxy.log (slot 0 and slot 1 codes).
221. (tested 2026-11-16: PASS both orders, alone too; axe throw not seen, see results part 24) (part 27: copy alone with ALL 256 rows magenta: body magenta, thrown axe still stock silver/red -> the axe uses another sprite set) (part 26: axe throw seen: both thrown axes drawn in the stock silver/red (copy only had row 0 recoloured)) **Axe Knight pair** (a class with HD _idx.dds / _uv.uvb files, which load as <opd stem>_idx.dds and are renamed
     with it): `run_col.py sn_ax_stockfirst spec_sn_ax_stockfirst.json`, then `sn_ax_copyfirst
     spec_sn_ax_copyfirst.json`, then `sn_ax_alone spec_sn_ax_alone.json` (copy 'tac', row 0 magenta). PASS: in both
     orders a stock (blue, red plume) and a magenta Axe Knight together; its axe throw and extra parts (they load
     the same path, obj+0x34) are drawn for both; alone: magenta, all its animations. FAIL notes: parts missing or
     black (the _idx.dds / _uv.uvb rename), or the copy stock.
222. (tested 2026-11-16: PASS 216/217/218/221, see results part 24) **Wrexxial:** 216 done there; repeat 217, 218 and 221 (stockfirst) on Wrexxial v0.6.0.
223. (tested 2026-11-16: NOT RUN (optional), see results part 24) (part 25: PASS with a hand-made pre-rename package: the note appears, no opd line, shared stock look, no crash; old-proxy fallback: stock look beside a stock one, INVISIBLE when the copy is alone) Optional, **a package installed before this** (old names): install any older copy level with the Mod Loader
     WITHOUT installing it again: the Mod Loader note says "...install its level again so it keeps its own look beside
     stock enemies"; baseclones.txt has its clone line with no opd line; in game it behaves as item 205 (shared look),
     no crash. Then install it again: the note goes, the opd line appears.

## Extended collision, the HoD proxy part (half and quarter blocks, codes 0x11-0x16; added 2026-11-22)

Code: tools/hodproxy/collshapes.h, hodproxy.cpp ("extended collision"), tools/hodlib/enemyproxy.py
(collision-shapes.keep). Spec: docs/research/COLLISION_SHAPES.md (section 5 and "Proxy part (built)"). Wrexxial
v0.6.0 only (Dojutsu dropped). Offline: tools/hodproxy/test_collshapes.py passes (1.6M comparisons, objects, the spec's
model, the jump). Every run: close the game and any server right after (own PIDs only); fast captures or memory reads
for movement. The proxy at tools/bin/hodproxy/dxgi.dll (2026-11-22 17:18) reaches the game with the next sync.

224. (tested 2026-11-22 on Wrexxial v0.6.0, proxy 39234e43: PASS on Play / Mod Loader / plain start, no collshapes line, see results part 30) **Boot check WITHOUT HOD_COLLSHAPES** (proxy-no-thread-local rule): start the game as usual (Mod Loader with
     Extended collision off, or Play of a level without the blocks). PASS: alive after ~25 s, hodproxy.log reaches
     "baseclones: stage hook in place" and has NO "collshapes" line; Chapter 1 plays as before.
225. **Boot check WITH HOD_COLLSHAPES=1**: Mod Loader with the game mod on (or Play of a level with the blocks). PASS:
     alive after ~25 s; hodproxy.log has "collshapes: on (self-check: 1596036 comparisons equal in N ms; ...)"
     (N about 200-400), before "baseclones: stage hook in place". FAIL notes: "collshapes: off (...)" with its reason;
     a crash at boot (then test 224 decides whether it is ours).
226. (triage 2026-12-05: still owed, low priority (no run of stock Chapter 1 with Extended collision on)) **The base game's Chapter 1 with the mod on** (as 225): walk, jump, slopes, one-way ledges, ladders/water if
     any, an enemy or two walking and turning at walls. PASS: nothing differs from 224 (the ports equal the game's
     functions; only the six codes behave differently, and no stock stage uses them).
227. (triage 2026-12-05: tested 2026-11-22, part 31: PASS) **Each block from each side** (a test level with 0x11-0x16 on a flat floor, Extended collision on, Play):
     walk into each from the left and from the right (stops at its solid part's edge; a quarter also blocks a body
     point up to 4 rows past its own rows, see "Proxy part (built)"), land on each from above (stands on
     its part's top: row 0 for halves and top quarters, row 8 for bottom quarters, only over its x half), jump into
     each from below (head stops just under its part: under the cell for halves and bottom quarters, at row 8 for
     top quarters), stand on each and walk off both sides (falls where the part ends, x 8 for the halves' open side).
     Fast captures per approach.
228. (triage 2026-12-05: tested 2026-11-22, part 31: PASS (slope joints as before)) **A block next to a slope** (a slope cell then a half block, both directions): walking up the slope onto the
     block and back; no snag or fall-through at the joint.
229. (triage 2026-12-05: tested 2026-11-22, part 31: PASS (stepping up onto a quarter not covered, minor)) **An enemy with a box walking onto a half block** (a zombie or skeleton copy patrolling across a right half block
     on the floor and under a top quarter): it climbs or turns as with a full block of its part (enemy wall points
     are 16 px apart; the extra rows at y +- 4 are what makes it see the quarters); its edge checks (cell reads) see
     the blocks as solid cells (0x03).
230. (tested 2026-12-05: PASS online, runner 5 GT-2b3, see results) (triage 2026-12-05: ONLINE, goes to the online test kit) **Two players online** with the mod on for both (same set): both see the same collision on the blocks. Note
     what happens when only one of them has it on (expected: the Mod Loader's set code differs).
231. (triage 2026-12-05: still owed, low priority (part 33 booted game_v060_tag without collision shapes only)) **Another build** (optional): the setup-style copy game_v060_tag (same code bytes: should be "on"), and any
     non-v0.6.0 Wrexxial if one is around (should log "collshapes: off (sub_... is not the one of Wrexxial v0.6.0
     ...)" and play with the blocks as plain codes, which the Mod Loader refuses to start anyway).
232. (triage 2026-12-05: tested 2026-11-22, part 33: PASS (the other install stayed alive)) **Play leaves another install's game running** (fix 2026-11-22: procs.kill_exe by full path; offline tests in
     tools/hodlib/test_procs_paths.py). Start two installs' games (e.g. recomps\wrexxial\game and game_v060_tag),
     point the editor at one, press Play: only that install's game closes and restarts into the level; the other
     stays open and untouched (no keys, no memory writes). Then press Stop in the editor: the other still runs.
     Also: Mod Loader start with the other install's game running (its "game is running" check should not block),
     and Enemy Maker "Preview in game" (no "the game is running" prompt for the other install's game).

## Enemies made from scratch: the boss setting, own sounds and M5 leftovers (added 2026-12-02; nothing run in game yet)

Offline only (FROM_SCRATCH_ENEMY_DESIGN.md "Boss setting (2026-12-02)", "Own sounds (2026-12-01)", "M5"). Make the
enemies in the Enemy Maker (kind "from scratch", "my AI"), build them, place them in a test level with a boss chest
(treasureBox style 4) and Play on Wrexxial v0.6.0.

233. **Boss setting:** an own enemy with "Counts as the stage's boss" placed alone: the stage-start intro pans to it,
     the enemy manager's boss slot (`[0x8291D8F4]+652`) holds it, its HP is the boss-scaled value, the boss music
     starts when a player enters its room (+62 = 1), and beating it sets +63 / +65 and the exe's +467: the boss chest
     appears and opening it clears the stage. Note whether the HUD shows a boss HP bar for it.
234. **Two bosses placed:** two copies (or two boss own enemies): only the first in the level's list takes the slot;
     beating the second alone does not clear the stage.
235. **Normal own enemy unchanged:** the same enemy with the box off: no intro, no slot, no music; beating it clears
     nothing (regression check of the getters s13/s14/s35).
236. **Own sounds** (FROM_SCRATCH_ENEMY_DESIGN.md "Own sounds" owed 1-4): the bank loads once with 3 copies; `sound
     "NAME"`, `sound N`, hurt, death and a shot's sound are heard at the enemy (audio meter); Japanese voices load the
     `VXJ_` twin; a second stage start loads the bank again.
237. **M5 leftover** (attack-box check 5): a player's hit on the attack box (box 1) does nothing while the body still
     takes hits.

**Runner 22 (2026-12-03, game-test-results.md top section):** 233 PASS except the chest opening / stage clear and
the HUD boss bar (none seen); 234 PARTIAL (first copy holds the slot, both raise +62; second-alone kill not done);
235 PASS; 236 PARTIAL (bank loads once with 1 copy; 3 copies, JP twin, second start owed); 237 not run.
Harness: side-session-notes local_a372b2e4-...\runner22\em_boss.py (boss1|boss2|normal, kill, KILLIDX env).

238. **Package above 20** (r17, 2026-12-03): install a level with one custom enemy (a DLL_ variant, e.g. of R. Zombie
     with changed HP and a drop) into package 21 or higher (Mod Loader: pick the number). It spawns, fights with its
     own HP (memory read), and drops its item. After killing it the Monster Compendium lists it ("No." 153 and up)
     as never defeated: no name, stats or kill count, and no crash. Optional: the same level in package 20 still
     counts the kill (regression).

## One-way stairs (added 2026-12-03; nothing run in game yet)

Level editor, Slope line (S) with **Stairs (one-way)** (docs/research/ONE_WAY_COLLISION.md §1). Test level: a 45°
stair going up to the right and one going up to the left, free-standing between two floors, one crossing over a
walkway; Play on Wrexxial v0.6.0 with the ViGEm pad.

239. (tested 2026-12-03: FAIL, the player falls off free-standing stairs; see results) **Walk the stairs:** walk up and down both stairs; at the top and bottom you step on and off without a bump.
240. (triage 2026-12-05: tested 2026-12-04 (round 2, run 2): PASS (walked under every flight both ways, full jumps up through landed on it)) **Through from below:** jump up through a stair from under it (head never stops) and land on it on the way
     down; walk along the walkway under the crossing stair without touching it.
241. (triage 2026-12-05: tested 2026-12-04 (round 2, 260): PASS (Down + jump dropped through)) **Drop through:** Down + jump on a stair drops through it like a 0x21 platform.
242. (triage 2026-12-05: tested 2026-12-04 (round 2, run 2): not blocked, a 10 px step onto the lowest piece, the same for player-only and stock-code: accepted) **Stair foot from behind:** walk on the floor into the back of a stair's lowest cell: expected blocked (a
     16 px step; note it if the player instead steps up or passes).

## One-way walls and ceilings (added 2026-12-03; nothing run in game yet)

Enhanced Level Editor Features v9 + a HoD proxy with `hodkinds 4` (docs/research/ONE_WAY_COLLISION.md §4). Rebuild
the proxy into tools\bin\hodproxy first. Test level: a corridor with a column of 3 "One-way wall, stops going right",
one of "... stops going left", a row of "One-way ceiling" 3 cells above a floor; Play on Wrexxial v0.6.0, ViGEm pad.

243. (tested 2026-12-03: PASS, see results) **Boot:** the log's kinds line names `hodkinds 4`; the collshapes self-check line says equal; no kinds error.
244. (tested 2026-12-03: FAIL, the player walks through both walls; see results) **Walls, player:** walk and dash into each wall from its blocking side: stopped flush, no jitter; from the other
     side: walk straight through (note any snap or push while inside). Stop while inside, then turn back: note where
     the player is pushed.
245. (re-run 2026-12-03: from above PASS too) (tested 2026-12-03: from below PASS, from above not run; see results) **Ceiling, player:** jump into it from below: the head stops. It is no floor:
     drop onto it from above: you fall through. Jump while standing inside it: note the push.
246. (triage 2026-12-05: STILL OWED, single PC (never run)) **Enemy:** an Axe Armor (or a zombie) patrolling into a one-way wall from each side: blocked one way, through the
     other (memory read of x).
247. (tested 2026-12-05: Knife not stopped by one-way walls either way nor by a stock wall in the same room; whip reaches over; enemy shots not run; see results) (triage 2026-12-05: STILL OWED, single PC (never run)) **Shots:** a whip / sub-weapon and an enemy shot through each wall both ways: note which stop.

## Player-only stairs (added 2026-12-03; nothing run in game yet)

Enhanced Level Editor Features v9 + a HoD proxy with `hodkinds 4` (docs/research/ONE_WAY_COLLISION.md §5). The same
test level as 239-247: next to the enemies-use stairs, one player-only flight at each angle (45°, over 2 cells, over 4
cells), rising and falling, plus one in water if there is room; penned enemies at the foot and on top of each kind.

248. (tested 2026-12-03: alias equals stock, but the stairs drop the player as 239; see results) **Player:** walk up and down each player-only flight at each angle; jump up through it; down + jump drops through;
     it must behave exactly like the enemies-use flight beside it (memory read of the player's y along the way).
249. (tested 2026-12-03: inconclusive, every enemy dropped incl. enemies-use; see results) **Enemies, player-only:** a zombie / axe armor walking into the foot of a player-only flight passes under it (no
     climbing); one placed on top falls through it (memory read of the enemy's y).
250. (tested 2026-12-03: FAIL, the axe armor on the enemies-use peak dropped; see results) **Enemies, enemies-use:** the same enemies on the enemies-use flight climb / stand on it as in the base game.
251. (tested 2026-12-05: PASS, a Potion falls through the player-only peak; see results) (triage 2026-12-05: still owed, low priority ("Not run: 251" in round 2)) **Others:** an item drop (heart) landing on a player-only flight: note whether it rests or falls (falls is
     expected, §5).
252. (triage 2026-12-05: done in effect: the round-2 master level held stock flights, player-only flights, walls, a ceiling and a one-way floor in one room and started with no kinds error) **Room codes:** a room with both kinds and other shapes: the level starts (no kinds error), each cell behaves as
     drawn.

## One-way collision re-run (added 2026-12-03 after the fixes; nothing run in game yet)

The fixes of ONE_WAY_COLLISION.md §6 (proxy stair support, `oneway-walls` walk hook). Kit and level:
docs/start_here/level_editor_scripts/oneway_check/README.md. ONE launch when the user says so; then re-mark 239-252.

253. (tested 2026-12-03: PASS) **Boot:** the features line lists `oneway-walls: 1 hooks`; the collshapes self-check equal; trace lines present.
254. (tested 2026-12-03: FAIL, still drops at joints and mid-flight; see results) **Stairs, player:** every flight (stock-code 45°, player-only 45° / 2-cell / 4-cell) is walked up to its peak
     (y 672) and down both ways without falling; the stock and player-only 45° y profiles match (cmp.py).
255. (tested 2026-12-03: not judged; see results) **Stairs, drop:** down + jump on a stair drops through to the floor (not caught by the piece above). (Walking
     under a flight is checked offline only: this level's flights stand on the floor, nothing walks under them.)
256. (tested 2026-12-03: FAIL, enemies stuck / can't climb; see results) **Stairs, enemies:** the axe armor on the enemies-use peak stays on the stairs; the one on the player-only peak
     falls (frames / memory).
257. (tested 2026-12-03: FAIL, both walls pass both ways; see results) **Walls:** each 3-cell wall stops the player flush from its blocking side and lets it through from the other;
     turning back inside a wall pushes the player out the way it came.
258. (tested 2026-12-03: PASS) **Ceiling from above:** walking off the stock stairs' top onto the one-way ceiling falls through it.

## One-way collision 2nd re-run (added 2026-12-04 after the second fixes; nothing run in game yet)

The fixes of ONE_WAY_COLLISION.md §7 (stair support on every row + the ground class read, the wall walk check's
direction) and the new one-way floor. Same kit (README "2nd re-run"); ONE launch when the user says so. 253-258 stay
owed with it (they failed on the first re-run).

259. **Boot:** a fresh proxy build boots (self-check equal, `hodkinds 4`, `oneway-walls: 1 hooks`).
260. **Stairs:** each flight (stock-code 45°, player-only 45° / 2-cell / 4-cell) walks up and down both ways with no
     drop and no stutter, like the filled stock stairs (`stairs_up`); Down + jump still drops through.
261. **Walls:** blocked at the face from the blocking side, walked through from the other (steps wall_*).
262. **One-way floor:** jumping from below passes up through it and lands on top (feet y 687); Down + jump there does
     nothing; walking off its end falls to the floor.
263. **Enemies, control pen:** the axe armor beside the stock filled flight (cols 103-118): does it climb? If not,
     the axe AI never climbs stairs, and 256 / 250 are not the one-way kinds' fault.
264. **Enemies, one-way pens:** the enemies-use peak armor stays on its stairs and climbs as the control one does;
     the player-only peak armor falls through (stuck in the pen is fine).

## Enemy-switch groups and switched mirrors (added 2026-12-04; docs/research/ENEMY_GATES.md §5)

265. **Boot:** the log says `kinds: boss_rules on (... gate rows; hodgates 1)` and gimmick_tags on with 4 tags; no fingerprint warning for 8238F070 / 8238F0A8 / 823AF7D0.
266. **Group door:** two penned enemies in group 1, a group-1 enemySwitch (send on) with a bossDoor under it: the door stays shut after the first kill and opens after the second (log `enemy switch group 1 fires`).
267. **Switched mirror:** a SWON warpMirror under a group switch: not drawn and no prompt before the group is beaten; drawn and warps (RT) after.
268. **Stock switch:** a plain enemySwitch (no group) on a penned enemy still opens its door when that enemy dies.
269. **Retry:** retry the stage after the door opened: the door is shut again and the group waits again.
270. (tested 2026-12-05: PASS online, runner 5 GT-2b3, see results) **Online (needs two players):** the group door opens for both.

## Enemy patrol paths (added 2026-12-04; docs/research/ENEMY_PATROL_PATHS.md §4)

271. (tested 2026-12-04: PASS, see results) **Boot:** with a custom chapter whose enemies have paths, the log says `kinds: enemy_paths on (N placements on M paths)` and no fingerprint warning for 8224C478 / 82241F10; with no paths (or only default chapters) it says `enemy_paths off (no enemy_paths.txt)` and the two hooks are not installed.
272. (tested 2026-12-04: PASS, see results) **Walkers:** a Skeleton (ya_skl) and an Axe Knight (axe_am) on ping-pong paths walk between the points at the path's speed while the player is away, turn at each end, play their walk animation, and stay on the floor.
273. (tested 2026-12-04: PASS, see results) **Flyer:** a Peeping Eye (eye) on a looping box path flies the box.
274. (tested 2026-12-04: PASS, see results) **Player seen:** walking up to each pathed enemy, it leaves the path and fights exactly as a stock one (log `left its idle state`); with resume on it goes back to its path once it is idle again.
275. (tested 2026-12-04: PASS, see results) **Control:** an enemy of the same class with no path in the same level stands and acts as in a stock stage.
276. (tested 2026-12-04: PASS, see results) **Default chapters stay vanilla:** with the patrol level's kind file still in place, start a default chapter: no `recorded on path` line in the log and its enemies act as usual.
277. **Online (needs two players):** (expectation corrected 2026-12-05, ENEMY_PATROL_PATHS.md §6.1: each machine walks its own copy, and only the host's type-15 commands of succ / imp / sakyu and deaths are shared) both players see each pathed enemy walk its path at about the same place: note the largest gap between the two screens for a Skeleton and an Axe Knight after 1 and 5 minutes, and whether they wake at the same moment when one player walks up. A guest with Enhanced Level Editor Features off sees them stand.

## Catacombs ("The Moonlight Within") online, tester report (added 2026-12-04; docs/research/ONLINE_COOP_REPORT_2026-12-04.md)

278. **Single player, scripted CotM (0.6.1's `cotm-enemies` v4) in the real chapter:** the boss chest is NOT there before Cerberus dies; Cerberus is visible from the start, wakes in its room, read its HP and max HP (stand-in +152 / +156) right after spawn, before any hit (expected 300 if Legion's 25 % core share applies, 240 with placement flags 0, 1200 if not) and the placement's flags word; the chest comes after its death. Log: think thunks for pworm/sbomb/cerbs, no `first death` for cerbs before the fight.
279. (tested 2026-12-05: PASS, Catacombs v2, see results) **Two players, same package and chapter file, host = player A (needs the user + the tester):** both start the Catacombs through the Mod Loader's Online. Before the boss room, B writes down whether Cerberus is in the boss room on B's screen (go in, look, leave). Expected with 0.6.1: it may stand in different places on A and B (the scripts run on each PC). Collect both `hodproxy.log` files.
280. (tested 2026-12-05: PASS, Catacombs v2, see results) **Same, B fights alone:** A waits away from the boss room; B fights Cerberus. Does it die on A's screen at the same moment (type-9 death), and does the chest appear for A?
281. (tested 2026-12-05: PASS, Catacombs v2, see results) **Same, A fights alone:** swap roles of 280.
282. (tested 2026-12-05: PASS, Catacombs v2, see results) **Early chest:** at the stage start both players report whether the boss chest is already shown on their map/boss room; if yes, note who saw it first and whether `first dying` for cerbs is in that player's log.
283. **Lag:** the same two players play stock Chapter 1 and then the Catacombs through the Mod Loader's Online with "Steadier connection" on; note where spikes happen (both maps, or only the Catacombs).

## Scripted enemies online: the host's position record (added 2026-12-04; spec "Scripted enemies online", enemysync.h; dev DLL workehaviour_dev\out\enemysync_proxy\dxgi.dll)

284. **Single player, no regression (lock, --no-mnk):** boot check (alive ~25 s), then a level with a scripted `instead` enemy (the CotM proof's pworm/sbomb or `cotm-enemies`) and a default chapter. Expected: the enemies act exactly as before; offline the log has no `online role` line and no `first enemy following` line (the role stays offline, and the default chapter never asks it).
285. **Two players, same package and chapter (user + tester), host = A:** both start the Catacombs through the Mod Loader's Online. A's `hodproxy.log` must show `behaviour: online role host (scripted enemies: this machine sends their positions)`, B's `online role guest (... following the host's positions)` and, once a scripted enemy is near, `first enemy following the host's record (net id N)`.
286. (tested 2026-12-05: PASS, Catacombs v2, see results) **Same place on both screens:** both stand in the Poison Worm / Skeleton Bomber rooms and in Cerberus's room, side by side on a voice call; each says where the enemy is (left/right wall, mid-air, which platform) for about 30 s. Expected: the same spot on both, at most a short lag (under ~0.3 s) and no lasting gap; a gap that keeps growing or an enemy teleporting back and forth every second is a FAIL (note which enemy).
287. (tested 2026-12-05: PASS, Catacombs v2, see results) **Cerberus once, chest at the end:** at the stage start the boss chest is NOT shown on either PC. B fights Cerberus while A watches from inside the room: it is in the same place on both, its HP bar falls on both, it dies once on both at the same moment, and the chest appears only then on both. Then swap roles in a second run (A fights, B watches).
288. (dropped 2026-12-05 by the user: the old 0.6.1 proxy is irrelevant) **Guest without records (older build check):** B uses the 0.6.1 package's dxgi.dll while A uses the new one (or the other way round). Expected: no crash on either; the old side behaves as before (its enemies are its own), the new side logs its role. This only checks that the record is harmless to an old proxy.

## Enemy patrol paths, more classes, copies and stairs (added 2026-12-04, patrol paths session)

Tested 2026-12-04 (PASS, see results): the Minotaur, Imp, Witch, the DLC bat and Gaibon, a data-only Skeleton copy, an
Axe Knight copy with a gravity setting, and stock walkers over filled, enemies-use and player-only stairs.
2026-12-04 03:25: 289-294 tested (PASS; see results "phase 2"): the R. Medusa Head failed and is refused now, and copies with a `replace` AI follow paths through `move path`. Left owed: 302 and 303 (end of the file).

289. **Peeping Eye after the rest_vy fix:** on a looping box path its y stays on the box (no slow drift down between
    corners) and, after it sees the player, it flies as a stock one.
290. **The other flyers:** Ghost (fu_he), Harpy, Ectoplasm (sf_bor) and the DLC Giant Bat, Crow, Medusa Head and
    Ketsugan, each on its own path: each flies the path, faces the way it goes, and leaves it on seeing the player.
    The Giant Bat waits while its gate is shut, as in its stock stage.
291. **Yorick (succ):** walks a ping-pong path on the floor and leaves it on seeing the player.
292. **Gaibon wakes:** with the player level with Gaibon's path (closer than 200 px in y), it leaves the path and fights.
293. **Own-AI copy (extend):** an Enemy Maker copy with an `extend` AI whose first rule moves gives control back to its
    AI at that first move (log `its AI has it now, the path lets go`), and walks the path until then.
294. **Copies refused:** an Enemy Maker copy with a `replace` AI, and a scripted (Lua/WASM) enemy, linked to a path in
    the editor: the level check warns and the game ignores the path (they act as their own AI says).

## Untested-features sweep 2026-12-04 (local_de363c0a child; results in game-test-results.md)

295. **Fuma host sword wave (GF12):** with the host built from fuma.json, X fires Getsu's sword wave as the real Getsu does. 2026-12-04: no wave (the own_weapon compares are patched and ctrl+0x34C goes to 1, but the shot request passes ctrl+312 = the package's weapon index, not 144). Next check: write `li r4,0x90` at module rva 0x114E4 / 0x11704 / 0x118AC (states 23-25's `lwz r4,0x138(r11)`) and see whether the wave appears.
296. **Music zones (MUSIC_SWITCH owed 1, 2, 4), after the proxy fix:** the music manager plays stage music in state 2 (+76 = 0), and behaviour_game_music only acts in state 5, so no zone switches. Re-run zz_test_sw_music_zones once the HoD proxy accepts state 2.
     2026-12-04 re-run with the fix (e3b52e7): checks 1, 2 and 6 PASS; check 4 FAIL by design of p.y (20.5 px above the feet: a thin floor-height zone is never entered); checks 3 and 5 still owed.
     2026-12-04 04:10: check 4 PASS with the feet fields (Soma, Alucard, Jonathan); check 3 PASS for the boss's own music with zones (the 0.03-0.1 s in-switch race not hit; a known limit); only check 5 (online) still owed.
297. **Character modifiers on Alucard / Axe Armor hosts, cast_fire, late art, chest remove / max_index:** not reached in the sweep.

## Untested-features sweep 2026-12-04, second slot (results in game-test-results.md)

298. **Fuma host sword hits (replaces the wave idea):** the host's sword (package weapon row 0x9E) swings but does no damage to a penned Axe Armor (5000 kept; stock Getsu 4978), and `li r4,0x90` at the three request sites gives no wave either. Find where the hit / wave path keys on the weapon row, fix the template, then GF12 again.
299. **Modifiers on the Axe Armor host:** air_jumps / can_kick / air_backdash +1 change nothing on the seat-13 copy (stock Alucard: all three work). After a proxy fix: third jump, kick, air backdash log line.
300. **cast_fire (R9-2) with a handled cast:** Simon's Bible (5) / Cross (3) answered "handled" (cast handler or claim_skill) still make the native object and send no cast_fire. After a proxy fix: no native object, one cast_fire per throw at the hand, dir = facing; then R9-3..R9-6.
301. **Chest remove in the game:** with sw-chest-test (Ch1 normal gold chests = [7, 2, 1000] only), Alucard opens the chest at (3950, 2144) or (2998, 382): he gets dark magic 2. Needs a way to reach the chest (a test level start point or a working position write).

## Enemy patrol paths phase 2, still owed (added 2026-12-04 03:30, patrol paths session)

302. **Scripted enemy on a path:** a game mod's own enemy (e.g. a test mod's pworm) placed with a patrol path, its think calling `hod.enemy_path(e)` and passing vx, vy to `hod.enemy_move`: it walks the path, pauses at the points, and the WASM `enemy_path` does the same.
    **Tested 2026-12-05 00:09-00:11: PASS** (Lua and WASM, test mod zz-path-enemy; see results "Owed 302"). 303 is still owed.
303. **Own AI hands back:** an Enemy Maker copy whose AI chases when the player is near and says `move path` when they are far again: it walks back onto its path and on along it.
    **Tested 2026-12-05 00:27-00:33: PASS on position** (penned copy; see results "owed 303"): it walks back onto its path and on along it, but in its standing picture (animation 2), not its walk.
    **Re-run 2026-12-05 02:22-02:24 after the fix: PASS** (it walks back with its walk picture, animation 0, and stands at the points; pauses 0.48-0.53 s for 0.5 s; see results "Slide check").

## Untested-features sweep 2026-12-04, chest slot

304. (tested 2026-12-04: PASS, see results) **Item 301, chest remove in the game:** Alucard opened the Ch1 gold chest with sw-chest-test on and got dark magic 2 (global 0x73D), the added entry.

## Triage 2026-12-05 (owed-tests triage session for coordinator 14)

Every item that had no result was checked against game-test-results.md, CHANGELOG and git log; each one got a
"(triage 2026-12-05: ...)" mark. Short list:
- Done later (marked above or already marked): 3 and 4 (in part), 12, 100-102, 172-223, 225, 227-229, 232-245,
  248-250, 252-264; character-host checks G2, C2-C9 and S6 (results runners 3-9, 12-04 sweep).
- Obsolete: 5 (Play syncs the proxy), 179 / 191 (optional reads, covered by later ones).
- No game needed: 21, 93, 104, 115.
- Needs the user: 6 (Microsoft license), 180 / 192 / 204 (Xenia).
- Online (online test kit): 230, character-host C1 (Simon's remote copy).
- Still owed, single PC: 1, 16, 19, 20, 207 (with 176 / 188 / 200), 246, 247; low priority: 2, 17, 66-72 / 85
  (DLC clone engine memory reads), 226, 231, 251. Results of the run that follows go to game-test-results.md.

## Results 2026-12-05 01:04-01:35 (same triage session)

246 PASS; 19 PASS (killed copies never revive); 16 / 20 PASS (second start re-reads `baseclones.txt`, scripts start afresh); 207 PASS (compendium entry No. 93 with name, picture, kills, description). 247 NOT JUDGED (needs a knife or axe equipped). Item 1's base-game bat part acts as documented (no collision on base flyers); item 1 proper (DLC clones) stays owed with 66-72 / 85. Details: game-test-results.md, the 2026-12-05 01:04-01:35 section.
