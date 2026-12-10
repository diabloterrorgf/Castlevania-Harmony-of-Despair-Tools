# AI engine: shared rules fixed once (design, 2026-12-08)

**Status 2026-12-08:** design written (Opus, session "AI engine shared fixes (Dracula review)"); built offline: §1, §2's
value, §3 (DLC), §4's flag (R. The Count), §5, §6 (146102d9); §2's waits in 6 base-game presets (007109f9); §7 `hitbox` (DLC) and
5 DLC presets; §8 `own state N` for R. The Count; §9 `voice "VX_..."` (both engines, Persephone's preset). Owed: the
live checks (kits em_oa_numbers OA_DRAC, em_multipart_body, em_frame_presets), the other presets' frame waits (§2: K
needs a code read), the base-game anim-sprite table (§3), other START_HIDDEN bases (§4), "own state N" live (§8: C-em-ai-own-state), `voice` live (§9: C-em-ai-voice) and other DLC bases.
Rows: T-em-ai-seed, T-em-ai-anim-frame, T-em-ai-body-parts, T-em-ai-start-hidden, T-em-ai-room-edges,
T-em-oa-dracula-fix (docs/start_here/TASKS.md). Source: the Dracula Opus max review, DRACULA_AI_REVIEW_1208.md
(side-session notes of reserve 189's group), section "Generalization".

Both engines: `tools/enemyai/hodai_engine.cpp` (DLC copies and clones, built into each module) and
`tools/enemyai/hodai_exe.h` (base-game copies, run by the HoD proxy). The preview VM (`tools/hodlib/enemyai.py`)
follows each change where it can. New script values and actions are new EXT ids: an engine built before them answers
0 and does nothing (the `default:` case), so no bytecode format or `kEngine` bump is needed for them.

## 1. Random seed (66 of 85 copies)

**Was:** `e.rng = handle * 2654435761u + 1` in both engines, so a copy replays the same draws every play.

**Rule (offline):** at its AI's start each enemy's seed is mixed from
- its handle (two copies in one room still differ);
- the game's own random number for that enemy: DLC, `rand(key)` through its object's +17392 with key +17404, called
  only when the pointer is the exe's 0x825C0818 and the guest stack has room (as the DLC's own code calls it:
  `lwz r3,17404(r30); mtctr; bctrl`, r3 back); base-game copies use the nonce only (the proxy has no checked rand
  service);
- a per-process nonce (the CPU's time-stamp counter, `__rdtsc()`, at the first seed), so a play differs even if the
  game's streams start alike.

**Rule (online):** every machine runs every copy's think, and only HP, deaths and respawns are shared
(`ONLINE_SYNC_AND_DESYNC.md` §1.6), so the seed must be the same on every machine. The host decides it: the seed is
mixed from the handle and **the host's stage seed**, the u32 of the type-4 stage-start message (§1.2 there). Every
machine keeps that seed at the lobby's +240: the game state `0x82933588` (82223348's function-static, a plain read)
+19228 holds the lobby; the host's lobby Start (824077B8) or stage task (82479998) and a guest's type-4 receiver
(8247CA48) all store it through 82401E90 and then set lobby +235 = 1. The lobby set-ups (824057E0, 824077B8) and
8247C4E0 clear +235 again (static read, 2026-12-10).
- **When +235 is 1** (the host's seed is here, the normal case: it arrives at the lobby's Start, before the stage
  loads): `mix32(handle * 2654435761 + mix32(stage_seed ^ 0x9E3779B9))`. Each stage still differs.
- **While +235 is 0, or the lobby can't be read:** the handle alone, `handle * 2654435761 + 1` (0.8.1's seed). It is
  still the same on every machine.
- No game `rand` draw and no nonce online.
- "Online": DLC copies read their object's +17418 (the exe's online test 8243F6D0, given to the module at init and
  again through s86; the byte the modules' own host/guest split reads). Base-game copies run by the proxy call
  8243F6D0 itself (`hodexe::Services::online`; the proxy's `kFnNetOnline`). If that call can't be made or fails, the
  copy is treated as online, so a machine never uses its own numbers when it can't tell.
- `HOD_AI_SEED` still wins online (every machine that sets it draws alike).
- Up to 0.8.1 the handle-only seed kept the machines alike. 146102d9 (0.9.0 work) mixed the nonce in online too, which
  split them. Fixed 2026-12-10 (0.9.0 Opus max review M1). Owed check: `C-em-ai-seed-online` in TEST_STATUS_INDEX.md.

Modules link with `-nostdlib`: no CRT `getenv` or `<chrono>`. The environment is read with kernel32's
`GetEnvironmentVariableA`, declared `dllimport` as the engine already declares `VirtualQuery`; `__rdtsc()` is a
compiler intrinsic.

**Fixed-seed switch for tests:** the environment variable `HOD_AI_SEED=<n>` (n a whole number) seeds every copy from
(handle, n) alone: the same draws every play. Game-sense kits set it with `"setup": {"env": {"HOD_AI_SEED": "1"}}`
(hs_setup.py passes `setup.env` to the game through play_chapter's `--start-env`). Kits that judge random behaviour
without it judge over several decisions.

## 2. Animation-frame sensor (44 copies say frame timing is missing)

**Rule:** a new value `anim_frame`: the frame number (0 first) the enemy's animation part shows now.
- DLC: the anim part's +8 (R. The Count's own hellfire compares part 1 +8 with 4, 0x8BF13348).
- Base-game: the first sprite's frame as the classes' own checks ask it, `sub_823D4098(inner, animation)` (the proxy's
  `box_frame` service); 0 when that service is not there.
- Preview: counts frames of the animation's own frame times when the preview has them, else 0.

Presets then replace their "cast until frame K" `wait` stand-ins with `when anim_frame >= K` (per preset, from each
`docs/research/ai_copies/<base>.md`; Sonnet pattern work, one preset per change, each K from the copy's doc or code).

## 3. Picture and animation actions reach the body (about 17 bases)

**Was:** `offset`, `opacity`, `rotate`, `scale`, `show`/`hide`, `anim`, `anim_done` act on part 0 (DLC) or the first
sprite (base-game) only.

**Rule (DLC), data per base built into the module:**
- *Body parts* = the parts the base's own turn function flips (enemyclone.TURN: `HODAI_TURN_PARTS` of the first list;
  R. The Count by his form, `dracula_parts()`); part 0 for a base without a TURN entry (unchanged).
- `opacity`, `rotate`, `scale`, `offset` act on every body part.
- `hide` hides every body part and remembers which were shown; `show` shows those again (all body parts when no
  hide came before, or the hide found none shown, as for a body hidden from its start). So a body part its own code
  keeps hidden (an effect) is not shown by a hide/show pair.
- *Anim part* (`anim`, `attack`'s animation, `anim_done`, `anim_frame`): part 0, except R. The Count: part 1 in forms
  0 and 1, part 0 in form 2 (the parts his own code animates: SetAnim stores in 0x8BF12F50 / 0x8BF13348 / 0x8BF135B8).
  Other bases join the table only after a read of their own code.
- Base-game (built 2026-12-08, T-em-ai-body-parts-exe): *body sprites* = a mask over +260 and one over +244, *anim
  sprite* = one sprite of +260 (hodai_exe.h `ClassInfo::body_a / body_b / anim_idx`, the proxy's `kBody`); every other
  class keeps +260's first for both, as before. The second set of the three classes is not animated: each +244 sprite
  is the base sprite class (`sub_82242C88` -> `sub_8223F810`) holding one frame of the same opd (+8, set by its vt+4
  0x8225BA78), a pose its own code shows instead of the animated sprite (its "second-list animation N" = frame N).
  - Cave Troll: body +260[0] (animated, hidden at its start) and +244[0] (its pose, shown at its start); anim +260[0].
    +260[1] / [2] (its flail's part, an effect) are not body.
  - Dead Warrior: body +260[0] (it walks on it) and +244[0] (its leap's frames 14-16); anim +260[0]. +244[1..13] are
    its death pieces.
  - Aliorumnas: body +260[1] (animated) and +244[0..3] (its poses, frames 0 / 2 / 3 / 4); anim +260[1]. +260[0] only
    keeps its facing (hidden), +260[2] is its glow, +244[4..7] its poses' death copies.
  - The picture actions and hide / show memory act on the body sprites as for DLC. A `show` with no hide before (or a
    hide that found none shown) shows the anim sprite only, not every body sprite: these bodies are one sprite at a
    time.
  - `anim` / `attack N` play on the anim sprite; on these three classes they then hide the poses and show the anim
    sprite, as their own code does before each of its animations. After a script's `hide` they stay hidden, and the
    next `show` shows the anim sprite. Beside its own AI, its own code swaps back at its next pose. `anim_done` /
    `anim_frame` read the anim sprite.

## 4. Starting hidden (about 12 bases)

**Was:** the replace start shows part 0 (R. The Count: his form's parts) and turns the touch box on at the stage's
start, before any player is near.

**Rule:** a per-base flag `START_HIDDEN` (enemyclone; R. The Count first, others after a read: R. Ghost, Amalaric
Sniper, Sea Demon, Thunder Demon...). For such a base in "Only my AI":
- the replace start leaves its body hidden and its touch box off;
- the engine shows it (as the replace start does today) on the first frame a player is in its room (+544 == +545),
  unless the script has already used `show`, `hide` or `opacity` (then the script owns its look: an intro).

So a user's AI with no intro still appears, when the fight starts instead of at the stage start, and a preset can
play its intro: `hide` first, wait for `room(player) == room`, then its rise or fade-in.

Built: `enemyclone.START_HIDDEN` -> `-DHODAI_START_HIDDEN=1`; `Enemy::hidden_start` / `look_owned`; the replace start
runs `show_start` (scale, +16, touch box) and hides the parts; the room-entry show only makes `start_parts` visible
again, so a `harmless on` or `scale` the AI gave meanwhile stays; an `opacity` while still held back shows the body
first (a fade means it is to be seen). The touch box is assumed to need a shown part (not read for DLC parts); it is on while hidden only until a player
enters its room, when the engine shows it, and a preset's intro turns `harmless on` in the same think as its `hide`.

**The bases (read 2026-12-08, every DLC module's Init / activation / think; T-em-ai-start-hidden):** the part
constructor 0x884129B8 sets +41 = 1, so a part is shown unless the base hides it.

| Base | Hidden at the start | Touch off | Its own show (stricter than "a player in its room") |
|---|---|---|---|
| R. The Count `DLL_FcDracula` | his form parts (Init 0x8BF11A00) | - | a player in his room, then his rise 0x8BF12EA0 |
| R. Ghost `DLL_FCghost` | parts 0 and 1 (activation 0x88191650) | yes | 0x88191CB8: same room, \|dx\| < 128, \|dy\| < 128 |
| R. Zombie `DLL_FCzombi` | part 0 (activation 0x88411678) | yes (Init 0x88411570) | 0x88411B68: same room, \|dx\| < 128, \|dy\| < 64; rise 0x88411C80 |
| R. Grim Reaper `DLL_FCdeath` | part 0 (activation 0x88391920) | no (+17480 = 0) | after measuring its room: 0x88392AE8, target in its room and x < room middle + 64; appear 0x88391D90 |
| R. Merman `DLL_FCfishman` | part 0, by its think's state 0 (0x889119B0), not Init | yes | same room, 128 < \|dx\| < 144, \|dy\| < 160; leap 0x88911B58 |
| R. Medusa Head `DLL_FCmeduhead` | parts 0 and 1 (activation 0x88811650) | yes | a timer only (distance to its patrol edge / 45 px/s, state 0 0x88811928): no player test |

All six are in `START_HIDDEN`. Their copies without an intro appear when a player enters the room, sooner than the
originals (no distance box; the Medusa Head on room entry instead of its timer); their presets play their own wake tests.
Not flagged: the Fire Pillar (`DLL_FuHbsr`, hidden at the start but shown by its burn cycle: the room rule would keep it
shown; its preset hides itself), R. Medusa (her waiting picture, second list part 0, is shown: B-em-oa-medusa-double-body),
R. Red Skeleton (a shown bone pile; its touch is on in the pile: Init 0x88591568 never stores +17480), R. Skele-Dragon,
Ryukotsuki, Beelzebub, Slogra, Legion, `DLL_FCnomi` and the 24 others (hidden only while dying or hurt). Unsure: Chimyriad
(only second-list part 0 hidden; it may start off-screen): T-em-ai-start-hidden-rest.

**Base-game classes (read 2026-12-08, offline: hodproxy.cpp, hodai_exe.h, ai_copies notes).** They don't use
`START_HIDDEN`; their engine is `hodexe::think` (hodai_exe.h) with the proxy's per-class `ClassInfo`.
- "Only my AI" exists for 5 classes only: `kReplace` (hodproxy.cpp) = zombi, ya_skl, axe_am, armc02, imp. The proxy
  refuses a mode-2 copy of any other class (the `bcx` line check). So Amalaric Sniper, Sea Demon, Thunder Demon, Frozen
  Shade and Moldy Corpse, which start hidden or fade in, have no "Only my AI" copy yet: T-em-ai-exe-replace-more.
- Zombie: its activation hides every sprite of both lists (state 4, zombi.md); `show_at_start` shows sprite 0 once on
  the first mode-2 think (hodai_exe.h, `e.shown = h.show0()`), so its copy was seen from the stage start. Built
  (T-em-ai-exe-start-hidden): `ClassInfo::hidden_start` (the proxy's kHiddenStart: zombi) holds that show back until a
  player is in its room or the script uses `show` / `hide` / `opacity` (`opacity` shows the body first), and holds its
  attack value +168 at 0 meanwhile (no touch damage; `Enemy::held` / `held_harm`, sharing `attack_kept` with
  `harmless`). "In its room" is the engine's own room(player) == room (the stage's room layer at its point and its
  target's, `room_at`; outside any room never), not +544 / +545, which were not read for exe objects. Live check
  C-em-exe-start-hidden.
- Imp: with "Idle" 1 (+0xF440) its activation starts its body at opacity 0, and its own think's fade raises it
  (imp.md; the sprite show/hide there is inferred). Mode 2 runs no fade, so such a copy may stay unseen. Not confirmed
  offline: T-em-ai-exe-imp-fade.
- Skeleton, axe knight, bat: `show_at_start` off in kReplace (their mode-2 reads found no hidden start); not flagged.

"Own state N" (calling a DLC base's own state function from a replace copy, as `attack own N` does for base-game
classes) stays a later step: each base's state fields differ and need an Opus read (row T-em-ai-own-state).

## 5. Room edges (10 copies)

**Rule:** two new values, `room_left` and `room_right`: the x of its room's left and right edge minus its own x
(negative to the left), along the cell row at its position (the stage cell word's room byte, scanned left and right
from its cell: `roomx_row()`, today inside `#ifdef HODAI_ROOM_X` for Ryukotsuki clones: it moves out of that guard, with nothing
else it needs inside it). Its feet may sit on
the floor's row: the rows 8, 32 and 0 px above its feet are tried in that order. 0 / 0 when there is no stage or no
room there. Base-game: the same scan over the layer `room_at()` reads.

## 6. R. The Count (data in the engine, not the preset)

- **Body box part (F3):** in "Only my AI" the engine sets +17456 every frame: form 0/1 -> 2 (his head part), form 2 ->
  0. While the script has him `harmless` the box is off (+17480), and while the part is hidden its box does not count
  (boxes come from each shown sprite's frame hitboxes, ENEMY_AI.md §4.5, read for base-game classes; for DLC parts and
  the +17480 touch box this is not read yet, but the preset's `harmless on` covers the hidden time): the script's `hide` / `harmless` play his faders' "shown" / "hittable".
- **Head pose (F4):** part 2's drawn offset is (0, -44) in forms 0 / 1 (the module word 0x8BF01D38, which his rise
  moves +17688 to), set at the replace start and kept under any `offset` the script gives.
- **Form switch (F5):** a new action `form N` (EXT 45, R. The Count only; the AI check refuses it elsewhere, the
  engine does it only in "Only my AI"): writes +17624, shows that form's parts and hides the others (hide/show memory
  cleared), then his body parts and anim part follow by §3 and the box part by the line above.
- **Faders (F1/F4):** with §3 and §4 his `hide` / `show` / `opacity` reach parts 1 and 2; the blink-in is the
  script's (`hide`/`show` every few frames for 1 s) until the own-state route exists.
- **F7 (`walls on` holding his speed), read in the engine 2026-12-08:** in "Only my AI" his `walls on` starts the
  engine's box check (his base has no box of its own: `base_box()` is false for his feet point 686, and kOwnProbe
  only applies beside his own AI). `hold()` zeroes his speed only while a check question is out or in the frame the
  box is asked for (`(lift && lift_q >= 0) || boxed_now`), not between retries; once the box comes (`box_on`) nothing
  is held. So speeds are held for a few frames after `walls on`, not for good. The OA_DRAC kit writes down +172 during
  the play to confirm; his first form moves by position steps anyway.

## 7. Attack boxes from the AI (`hitbox`, DLC bases, 2026-12-08)

T-em-ai-frame-dlc. A scan of all 41 generated DLC modules for compares on the anim part's frame (+8) found them only in
R. The Count (§6), Hellmont, Decapiclops, Peepilliary and R. Skele-Dragon; the other DLC attack boxes come from code
that pushes into the object's attack-shape vector +396 (std::vector of 36-byte records: begin +400, end +404, capacity
+408). The exe pops it after slot 5 (s104 PopRectShape, cursor +412), registers each record as an attack box, then
empties the vector (s107). So a box lasts one frame and must be pushed every frame it should hurt.

- **Record:** +0..+12 left, top, right, bottom (stage px, floats), +16 / +20 a point (-1 / -1: none; the exe calls
  sub_823c3150 with it when >= its const), +24 flags (0: the stand-in's +62460 from +476), +28 / +32 the attack stats
  +496 / +480 (vt+608 / vt+596).
- **Actions (EXT 46 / 47, `hodai_engine.cpp` push_rect / vec_push, at most 8 per think, 32 in the vector):**
  `hitbox L, T, R, B`: L..R px ahead (mirrored by its facing), T..B px down of its position. `hitbox frame N`: box N of
  the anim part's frame boxes (part +108 vector, first +112, last +116, 16-byte l/t/r/b already flipped; the exe fills
  it before each think while part +102 is set, so the action sets +102 and a frame with no box yet gives one from the
  next frame), turned by part +80 (x' = x cos + y sin, y' = y cos - x sin: the Fire Pillar's own mapping), then bounds.
- **Per base (`enemyclone.HIT_RECORD` -> HODAI_HIT_FLAGS / HODAI_HIT_PT, in engine_version's hash):**

  | Base | Own push | Flags +24 | Point |
  |---|---|---|---|
  | Hellmont `DLL_FuSimon` | swing 0x88F11CD8, frame 4: (x + side*48, y - 22, x + side*8, y - 16) | 0x400000C1 | -1 |
  | Peepilliary `DLL_FuKetsugan` | attack 0x89091FE8 (anims 1 and 3): frame box 1 + position | 0x40000081 | -1 |
  | Fire Pillar `DLL_FuHbsr` | burning 0x893119A0: frame box 0 turned by its direction | its +476 (vt+592) | 0 |
  | others | - | +476 | -1 |

- **Base-game bases** have no such vector (their classes hurt through their sprites' frame boxes): `hodai_exe.h` treats
  EXT 46 / 47 as `default:` (nothing) and the AI check refuses `hitbox` there (enemyai.HITBOX_DLC).
- **Frame-timed shots without `hitbox`:** R. Skele-Dragon (0x88611DA8: mouth frame 0 re-arms, frame 1 fires every
  second opening, every one on Hard) and Decapiclops (0x89192378: anim 3 on fly entry; frame 4 re-arms (0x89192C68 ->
  0x89193558), the eye shot 0.7 s into frame 5) are now in their presets through `anim_frame` (§2).
- **Warg and Slogra bites stay the base's (owed):** Warg 0x88E119E0 and Slogra 0x88D11D60 push box 0 when the
  frame has >= 2 boxes (record flags 0x40000001). They are vtable slot 5 ("UpdatePhase4", e.g. 0x88E01DAC), which the
  exe calls every frame beside think; the engine replaces only think, so they still run in copies. Owed: check live
  that their bite hurts in "Only my AI" (part +102 is set by 0x88E15178 / 0x88D15D00, not read whether inside think).
- **Not in scope:** R. Skele-Dragon's six neck-segment rects (0x88612558, end of think, every frame: its neck's body
  boxes, lost in copies; its neck is drawn by its own code, already not expressible).
- Live check: C-em-ai-hitbox-dlc (kit em_ai_hitbox_dlc).

## 8. Own state N (DLC; R. The Count built offline 2026-12-08, Chimyriad, R. Queen Medusa and Ryukotsuki 2026-12-09; live checks owed: C-em-ai-own-state, C-em-ai-own-state-rest, C-em-ai-own-state-ryukotsu)

**Built 2026-12-08 (offline; T-em-ai-own-state):** `own state N [, COLUMN]` (enemyai.py: EXT 48, then a wait while
the value `own_running` (EXT 13) is 1; a refused start returns at once). The AI check refuses it on other bases, in
any mode but "only my AI" and states he has not got. The engine (hodai_engine.cpp
`#if HODAI_OWN_STATE`, enemyclone.OWN_STATE) refuses it while he is dying, while one runs, and when the state's form
or room measure is missing; the replace start runs state 0 once by itself (the VM held, given up after 60 frames).
Per state it writes the inputs his deciders would: state 2 the column (his RandInt(-2, N + 2) pick, or COLUMN) and
the landing turn, 3 the end column, 4 the shot count (17 when his vt+64 says Hard, else 1), 6 the hop pattern +17676
(RandInt % 5, or COLUMN as the pattern 0..4), 6-10 facing the player. **His jumping states 6 / 7 / 9 (built
2026-12-08, T-em-ai-own-state-hops; read R-own-1 below):** allowed only in form 2 after state 0, with the game's
collision on (has_collision, not `walls off`, +689 0) and him standing on his measured floor (+600 set, y within 8 px
of +17736); the engine saves +553 and turns the game's gravity on before his think's first call, gives +553 back at
the stop, and caps them at 600 frames, a forced stop leaving speed (0, 0).
While it runs: his decider gate +17616 blanked for each call of his think, lift_step paused, no `dracula_frame` /
probes / hidden-start show; it stops when +17617 drops or +17604 leaves N (state 5: also when the head flight is
over), at most 1800 frames (600 for 6 / 7 / 9; then forced: run flag and head flight cleared, his form's body shown,
speed (0, 0)). Afterwards speed (0, vy), the AI's side, the hidden parts (a later `show` shows them) and the touch box (`harmless`) are the AI's
again. The set-state 0x8BF14EF0 itself is not called (with send 0 it is the three stores). Unverified: the word at
0x8BF01EA8 taken as 0.0. His preset runs states 1-10, each falling back to its script copy when refused.
Tests: `work/ai_own_state_1208/test_own_state.py`, `tools/enemyai/vm_test.py` (ownstate), `build_test.py`; kit
`work/hodsense_1206/kits/em_ai_own_state.json`.

T-em-ai-own-state: an "Only my AI" copy runs one of its base's own states (intros, vanishes, transforms), the DLC
counterpart of the base-game `attack own N` (ENEMY_AI.md §4.8). Full read: `ai_copies/DLL_FcDracula_OWN_STATE.md`.

- **Mechanism:** the action starts state N the way the base's own set-state code does (state field, step, run flag),
  writes that state's inputs, then on each think while it runs the engine calls the base's **whole own think**
  (HODAI_THINK_IMP, as extend mode does) with the base's decider gate blanked for the call, instead of the script's
  movement, `dracula_frame`, the engine probes and the hidden-start show; the VM waits in the action (as `attack own`).
  It stops when the run flag drops or the state field leaves N, then puts back speed (0, vy), the AI's side, its look
  (parts +41) and the touch box +17480.
- **R. The Count:** the state is **+17604** (not +17600, which is his decider's own step), step +17608, run flag
  **+17617**; set-state 0x8BF14EF0(N, send 0); decider 0x8BF148E8 gated by +17616 (blank it during the call, so a
  finished state never chains into a picked one). Before the first call: fader modes "leave" with shown / hittable from
  the parts, +17688 = -44 in forms >= 1. Every state ends with +17617 = 0 and writes no next state; state 5's head
  flight goes on after it (stop also waits for +17700 == 0). State 0 (room measure) is already pending from his
  activation and should run at the replace start: it gives his room columns, which states 2 / 3 / 5 need.
  Safe: 0, 1, 4; 2 / 3 after state 0; 5 from form 1 after state 0; 8 / 10 in form 2. **R-own-1 (2026-12-08, read §5):
  6 (hops), 7 (leap) and 9 (charge, built) all take off with an upward vy and wait for vy >= 0, then for the floor
  answer +600, so they need the game's gravity (+553 = 1), which "Only my AI" turns off for him.** They are safe only
  with gravity on for the call (saved and given back), collision on, state 0 done (the landing snaps y to +17736),
  standing on that floor at the start, form 2, and a forced stop that writes speed (0, 0): built that way
  2026-12-08 (above; live check owed, B-em-ai-own-state-gravity stays open until it passes).
- **Other DLC bases (T-em-ai-own-state-rest, built offline 2026-12-09, live check owed: C-em-ai-own-state-rest).**
  The engine has one block per kind (hodai_engine.cpp `#if HODAI_OWN_STATE == k`, enemyclone.OWN_STATE base -> kind).
  Each block gives own_allowed / own_start / own_end and the think loop's own_stopped / own_limit / own_gate_begin /
  own_gate_end / own_replace_start, so no kind shares another's offsets.
  - **Kind 2, Chimyriad (`DLL_FuRyukibi`; read: `ai_copies/DLL_FuRyukibi_OWN_STATE.md`).** The state is +17600
    itself, its step +17604, and **+17616 the "entered" flag** (written 0 at the start, never blanked). +17617 is his
    death's freeze, not a run flag. There is no set-state function and no decider gate: his choose (3) and delay (9)
    run only on later calls. His states 2 / 4 / 5 / 6 / 7 end by writing +17600 = 3 themselves, so the stop is
    "+17600 != N". No park state is needed, since "only my AI" never calls his think otherwise.
    - At the replace start the engine runs his room measure (0) and stops it at step 2, before his partner search,
      which waits forever without partners. The cap is 240 frames, and the measure writes his home room +543.
    - States: 2 rise; 4 glide (COLUMN: spot 0..15, default his own pick, never the same spot); 5 flip (needs his
      second list); 6 charge and 7 stream (COLUMN: 1 = left wall first, default the nearer wall; 7 resets its shot
      count +17668).
    - Allowed: after the measure, in the room it measured; 4-7 also within 8 px of his hover height +17636.
    - **No gravity:** every state writes y or vx itself, so the game's gravity is saved, turned off for the call and
      given back.
    - Caps: 120 frames for 2, 240 for 5, 900 for 4 / 6 / 7. The stop writes speed (0, 0), takes his side from +17612
      and gives him his choose's look (animation 5, without the drops). A forced flip shows part 0 and hides the
      second-list part.
  - **Kind 3, R. Queen Medusa (`DLL_FCmedusa`; read: `ai_copies/DLL_FCmedusa_OWN_STATE.md`).** The state is +17600
    and **+17620 is "entered"**. There is no run flag, no set-state function and no gate: her decision runs only from
    states 0 / 1.
    - The stop is "+17600 != N". For 1 (one round of her loop, 1 -> 4 -> 2 -> 1) it is "back at 1 after 2". Death (3),
      dead (+17621) and the caps (360 / 240 / 120 frames for 1 / 2 / 4) also stop it.
    - **She is parked at 5 at every stop and at the replace start.** Her think only bobs there, and her death still
      switches, since it is tested before the states. The engine calls her think while she dies.
    - The start writes her state 0's entry: +543 = her home room, and her start point +17628 / +17632.
      - 4 (her pause with her wake look: body shown, waiting picture hidden) gets +17704..+17716 = where she is, so it
        doesn't end at (0, 0). It also gets the bob ends, ease 0, and the next flight's home flag +17729 (COLUMN, or
        her rule).
      - 2 (wind-up, her own snakes, flight) gets the direction in whole degrees (COLUMN, or her rule), the flight time
        (RandInt(100, 150) x 0.01 s, on Hard 30..100) and the home flag: +17729 with COLUMN, else her rule.
      - 1 is refused on an online guest.
    - Gravity is off for the call when the AI had it on. The stop writes speed (0, 0) and reads the body's shown flag
      back.
  - **Kind 4, Ryukotsuki (`DLL_Ryukotsu`; read: `ai_copies/DLL_Ryukotsu_OWN_STATE.md`; built offline 2026-12-09,
    T-em-ai-own-state-ryukotsu).** +17600 is his form state (2 / 6 / 10, each a loop of moves), +17604 its step,
    +17612 the move. No run flag, no set-state call, no gate. N = 10 x state + move: 21 walk, 22 hop, 23 vanish, 24
    breath (form 1), 61 walk, 62 / 63 high / low breath (form 2); bursts 3 (-> form 2) and 7 (-> form 3).
    - **A move starts with his sub 0's setup copied** (not the online client path): facing the player (+17640 +-1.0),
      probe requests +618 / +619 and offsets +584..+596 (-16 / 16), his turn 0x8BF12550, +17604 / +17608 / +17612 =
      the move, his repeat count +17616, s199 on part 0 (start 0.0) and the speed; the vanish also +484 = 0 (vt+156 is
      `stb r4,484`: hurtable) and the flicker +17700 = 1. A burst gets his set-state's stores (parts 1-4 hidden,
      +484 = 1). It stops when +17604 leaves the move (his pause next) or +17600 leaves {N, N + 1} for a burst.
    - **Vanish spots:** 3724 + n x 62.29 moved by RoomXScope to his room's centre; the engine writes n (+17632): only
      spots 16 px or more inside the room row at his position (COLUMN must be one), refused when none fits.
    - Allowed: moves in their form (+17600 <= 2 / 3..6); 22 also collision on, standing (+67 0), within 8 px of his
      placed height +17708 (the landing snaps there); 3 form 1, parts 1-4, collision on, at that height; 7 forms 1-2,
      parts 1-2. Gravity: on for 22, saved and given back for 22 and 3 (burst 1 turns it off and on itself).
    - Caps 120 frames (300 for 22, 600 for a burst); forced: hurtable, unflickered, part 0 shown, pieces hidden, a burst
      left in the next form (6 / 10). Speed (0, vy) after, (0, 0) after 22 or forced; the side from +17640.
    - **HP gates +17688 / +17692 = -3e38 at the replace start** (B-em-ai-ryukotsu-hp-gate fix built): his damage hook
      holds HP at a gate ("HP < gate") and clears +64 while +17600 <= 3 / <= 7; only Init, the header and the two clamps
      read them. His bursts come only from the AI then (his header never starts one by HP).
    - Not built: form 3's moves (outline read only); the online send 0x8BF119F0 (host only) is not made.
  - **Every other DLC base: not built, and why** (the gaps are from the presets' `not_expressible`, scan 2026-12-09):

    | Base | Why no own state |
    |---|---|
    | FCdeath (Grim Reaper) | Intro already in the script (appear, state 2); the main gap is his sickles, a shot. Candidate for his hop (4) later |
    | FCbat (Vampire Bat) | Small; its one gap is the permanent vanish (state 3). Low gain; candidate |
    | FCwhitedra (Skele-Dragon) | Neck stretch and head sway are continuous code, not a state |
    | FCbigbat, FCfranc | Gaps are target locking, animation speed, the online link |
    | FCnomi (Hunchback) | Modes 1 / 16 are partner rides (eagle, Creature), not states |
    | FuKyokotsu (Oxocutioner), FuDokugan (Decapiclops) | Gaps are shots (souls, pillars) and a rise pause; both have "its base's own AI" with the partner link (FUMA_TRIO_LINK.md) |
    | PsBeel (Beelzebub), Region (Legion) | No per-move state machine: a fly-order director, a pieces bitmask |
    | FCghost, FCzombi, FCmeduhead, FCfishman | Start hidden, intros in the script already (§4) |
    | FCaltair, FCaxe, FCbonep, FCcrow, FClance, FCpanther, FCredskl, FCskl, FCmummy | Small; gaps are shots, animation speed, targeting |
    | FuSimon, FuFugubara, FuHannya, FuHbsr, FuHiguruma, FuHisyouka, FuKetsugan | Small; gaps are shots, animation speed, targeting |
    | PSanfauglir, PSberrigan, PSfishh, PSgaibon, PSkillerf, PSukobach | Gaps are missing projectiles and targeting, not states |

## 9. Voice cues by name (`voice "VX_..."`, all copies; built 2026-12-08)

T-em-ai-voice, ai_copies/VOICE_CUES.md. EXT 49, one argument: the cue's id in the game's sound table (0x821091C0, 0x80
bytes a name, 0x1683 names; tools/hodlib/game_sound_ids.txt), found by the compiler from the name (only `VX_` names:
`VXJ_` and other names are refused, the latter go through `sound N`). Both engines call `sub_82239218(table + id *
0x80, floor x, floor y, 0)` (hodsnd::kPlay -> 825993B0), which swaps VX_ / VXJ_ to the voice language (825919B0, into
its own buffer) and plays only while the stage runs. The table entry is passed as it is: no copy, no text in the
program.

- **Fail closed:** `hodsnd::code_ok` (82239218 and 825993B0's gate) and `hodsnd::table_ok` (82591790's lis / addi of
  the table address) as read, and the entry starts `VX_` and ends within 0x80 bytes (`voice_entry_ok`); else nothing
  plays. The exe engine has it through `Services::voice` (the proxy's `voice_ok`), the DLC engine checks once on its
  own (`voice_code`: clones with no Sounds list never check `g_snd.code`). It shares the `sound` rate cap.
- **Why not `sound N`:** `82599310` -> `82591790` copies the table name straight to `82591818`, skipping the swap.
- **Where the cues are:** 45 enemy voices in both languages are cues of `SE_Presets.xsb`, the preset bank (Persephone,
  the Succubus, the Frankenstein, Aliorumnas ...: VOICE_CUES.md section 2), so they likely play anywhere. Others are in
  their bosses' own banks and play only where that bank is loaded; a cue whose bank is not loaded plays nothing.