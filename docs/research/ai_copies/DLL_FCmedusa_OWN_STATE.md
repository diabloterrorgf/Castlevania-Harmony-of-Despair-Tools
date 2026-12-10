# R. Queen Medusa (`DLL_FCmedusa`): "own state N" design read (2026-12-09)

**Status 2026-12-09:** design read (Opus medium agent, code read of the recomp, nothing live). **Built offline
2026-12-09 as kind 3** (T-em-ai-own-state-rest; live check owed: C-em-ai-own-state-rest). The
shared rule is `AI_ENGINE_SHARED_RULES.md` §8; the model read is `DLL_FcDracula_OWN_STATE.md`. Verdict: build it
(§6). States 1, 2 and 4 are worth it; they fix two of her preset's `not_expressible` limits (the snakes and the
waiting picture that stays drawn). No gravity is needed.

Sources: recomp `external/Harmony-of-Despair/generated/dll_fcmedusa` (.0 = recomp.0.cpp, .1 = recomp.1.cpp), image
base 0x88B00000. [code] unless marked. Data word values (speeds, times) come from `DLL_FCmedusa.md` (flat image read),
not from the recomp. Offsets are decimal on her DLL mirror object.

**Her fields, compared with R. The Count:**
- **The state is +17600** (u32), not +17604 as for him.
- **+17620 "entered"** (u8). 0 means the next think runs the state's entry code, which then sets it to 1.
- **+17604 is the previous state.** It is written at every change and never read (no load of +17604 in the module).
- The sub-state **+17608** is used by state 2 only. The timer **+17612** (float, seconds) is used by states 2 and 4.
- **There is no run flag** (nothing like his +17617) and **no set-state function.** Every change is the same three
  inline stores: +17604 = old state, +17600 = N, +17620 = 0. They sit at the death switch (.1 2278-2280), the
  decision's 4 (.0 3659-3667), 4 -> 2 (.1 2647-2669) and 2 -> 1 (.0 2491-2497). **So writing +17600 = N and
  +17620 = 0 is her set-state.** Writing +17604 too is optional, because nothing reads it.

## 1. Her think, frame by frame (0x88B11A08, .1 2235-2513)
1. **Dead (+17621 != 0, .1 2249):** it returns at once. No state runs and no bob runs.
2. **Died (+17623, set by s32 0x88B12AC8, .1 3512):** it clears +17623 and switches to state 3 (.1 2264-2284).
3. **Otherwise, the target refresh (.1 2285-2306):** when the target handle +17660 != -1 and 0x88B14FD0 says the handle
   is stale, +17660 = the game's target +17596. Then it clears the "damaged" flag +17622 (s31 sets it; nothing reads it).
4. **The dispatch on +17600 (.1 2311-2340):**
   - 0: the entry at .1 2450-2494, then the decision;
   - 1: the entry at .1 2416-2449, then the decision;
   - 2: 0x88B11BE0;
   - 3: the dying code (.1 2342-2415);
   - 4: 0x88B11DA0;
   - **5 or more: nothing.**
5. **The bob 0x88B12A10 (.1 3396-3500), every frame that is not dead:** part 0 +64/+68 = (0, 16 sin(2 pi phase /
   period)). The phase +17636 moves only in state 2's flight.

**The decision 0x88B12088 (.0 2787-3671) is called only from states 0 and 1** (.1 2495-2500). States 2 and 4 never
call it, so there is no gate to blank:
- Online guest (+17418 != 0, +17416 == 0, .0 2804): it pops a host command from its queue, then sets state 4. With an
  empty queue it does nothing.
- Offline or host (.0 3206): in state 0 it runs the wake test 0x88B127C8 first (.0 3424). In state 1 it **decides at
  once** (.0 3206-3423). In states 2 and up it does nothing (.0 3216-3218).
- The decision itself:
  - target +17660 = 0x88B12658;
  - home-flight flag +17729 = (target's room == +543) and (+545 == +543);
  - direction +17640/+17644 = 0x88B128A0, rounded down to a whole degree;
  - flight time +17648 = game RandInt(100, 150) x 0.01, or RandInt(30, 100) on Hard;
  - then (.0 3632-3658) +17704/+17712 = x, +17708/+17716 = y, +17720 = +17724 = +17636, +17728 = 0;
  - a host sends 0x88B11FD8;
  - **state 4 (.0 3659-3667).**
- **The chain is 4 -> 2 -> 1 -> (decision, in the same think as state 1's entry) -> 4 -> ...**

**How the engine sees "ended":** one think runs exactly one state function. A state's end writes the next state, but
that state first runs on the *next* call. So "+17600 != N after the call" means N has ended and the next one has not
run. In "Only my AI" her think is not called otherwise, so nothing chains once the engine stops calling it.

**A park state is still wise: 5.** The engine calls her own think while she is dying (+64; hodai_engine.cpp's dying
branch). Suppose +17623 is not yet set on that frame [unchecked: the order of s32 and +64]. Then a parked 1 runs its
entry and the decision, and a parked 0 runs the wake test. **With +17600 = 5 her think only bobs.** The died switch
(step 2) is tested before the dispatch, so her death still plays from state 5. Writing 5 at the replace start too
would also cover today's copies (+17600 = 0 from the constructor) [suggestion].

## 2. States: what they need, how they end, side effects
**Common to all states:**
- They never touch gravity (+553 / vt+652), except state 3.
- None reads +600, the probes or collision.
- None writes the touch box +17480 (only activation .1 2217 and a library store .0 5054 do).
- None turns her (she is NO_FLIP).
- She has no collision (enemyclone.COLLISION has no entry for her), so she flies through walls by design.

**0 wait** (the entry is .1 2450-2494):
- Entry: v = 0. The home room +543 = +545, through vt+164. That is s41 0x88B10100, a plain `stb r4,543(r3)` at
  .1 116-121. The start point +17628/+17632 = x, y.
- Then every frame: the wake test (same room as the target, |dx| < 80, |dy| < 40, .1 3016-3150), then the decision,
  then state 4.
- **Not worth exposing.** It holds the AI for an unbounded time, and the AI's own `wait` does the same. Its entry is
  the init the engine must copy (§3).

**1 decide again** (the entry is .1 2416-2449):
- Entry: the part swap (second list +712 part 0 +41 = 0, body +696 part 0 +41 = 1), timer 0, v = 0.
- Then the decision in the same think: **state 4 at the end of the first call.**
- As "one full cycle" (1 -> 4 -> 2 -> 1) **it is the original's attack loop with no inputs** beyond §3's sync. It
  stops when +17600 is back at 1 after state 2 has been seen.
- The decision reads:
  - +543 (the home flag; the target pick with several players, .1 2925);
  - the start y +17632 (home-flight direction, in 0x88B128A0 .1 3151-3395);
  - the target point (handle, or +156/+160);
  - +17636;
  - the game RNG (+17396 / +17404).
- **Online:** a host sends a command (0x88B11FD8). A guest takes the queue path and, with an empty queue, waits in 1
  forever. Refuse 1 on a guest.

**4 pause** (0x88B11DA0, .1 2515-2681):
- Entry (.1 2519-2554): the part swap, timer 0, v = 0. **This is her wake look: body shown, waiting picture hidden.**
- Each frame:
  - timer += dt, and t = timer / +17700, clamped to 0..1;
  - bob phase +17636 = lerp(+17720, +17724, t);
  - when +17728 is set (the online guest's ease), x, y = lerp(+17704/+17708, +17712/+17716, t).
- End at timer >= +17700 (.1 2647-2680): state 2, **+17624 = +17729**, **x, y = +17712/+17716**, +17636 = +17724.
- **Inputs:**
  - **+17712/+17716 = her x, y now.** Without this she jumps to stale values (0, 0 from the constructor
    [inferred: the f31 word there is 0.0]).
  - +17720 = +17724 = +17636 (else the bob jumps).
  - +17728 = 0.
  - +17729 = the home flag the next flight should use.
  - +17700 = the pause length. Init sets it from Hard (.0 2274: 1.5 s, or 1 s on Hard) and it is valid in replace
    mode, since Init runs natively.

**2 attack and fly** (0x88B11BE0, .0 2320-2585):
- Entry (.0 2399-2451): the part swap, part 0 animation 1 (+0 = 1, +84 = 0, +43 = 1, +40 = 0, +28 = 1), timer 0,
  sub 0, v = 0.
- Sub 0 (.0 2521-2569): after 1 s it sets animation 0 and v = (+17640, +17644) x 80 (120 on Hard). Then it **releases
  her snakes itself** (0x88B12AD8, shot (0, 75)) and goes to sub 1.
- Sub 1 (.0 2452-2520): timer += dt. It ends when timer >= +17648, **or when +17624 is set and +545 != +543.** The end
  writes state 1 (.0 2491-2497) and **leaves the flight speed in +172/+176.** Only state 1's entry would clear it.
  The bob phase advances, wrapping at 1.5 s (1 s on Hard).
- **Inputs:**
  - the unit direction +17640/+17644;
  - the flight time +17648;
  - the home flag **+17624**;
  - **+543 = her home room** whenever +17624 = 1. Without it the flight ends on its first sub-1 frame, because +543
    was never set (B-em-oa-room-home-unset).
- **The stop must write speed (0, 0).** She has no gravity and no walls, so (0, vy) would leave her drifting.

**3 dying (.1 2342-2415): never expose it.**
- It hides the body, shows part 1 (the death part), turns gravity off (vt+652, r4 = 0) and clears +17540.
- When part 1's animation ends it sets **+17621 = 1 (dead)**: from then on her think does nothing.
- Run on a live Medusa it would mark her dead without the game killing her [inferred]. Her death already plays from
  her own think (dying branch).

## 3. Today's replace start, and the sync own_start needs
**What runs today:** the constructor 0x88B114A0 (.1 1858-2035) and the library base 0x88B136B8 (+553 = 0, .0 5234),
then Init (.0 2108-2319) and activation 0x88B11920 (.1 2101-2218) run natively.
- Constructor: +17600 = 0, +17620 = 0, +17624 = 1, +17729 = 1, +17660 = -1, +17628/+17632/+17636/+17640..+17648 = 0,
  +17704..+17724 = 0, +17728 = 0.
- Init: +17700 by Hard.
- Activation:
  - second list part 0 +41 = 1 (the waiting picture is shown);
  - body part 0 +41 = 0, part 1 +41 = 0;
  - +17480 = 0 (her touch is on while she waits).

**The replace start (hodai_engine.cpp ~2750-2790):**
- `show_start` shows first-list part 0 (scale 1, +16 = 1.0, +17480 = 0). She is not in START_HIDDEN.
- It does not touch gravity: `has_collision()` is false for her (BASE_BOX 0), so +553 stays 0.
- Her think never runs, so +543, +17628/+17632 and the waiting picture stay as the constructor and activation left
  them. **The waiting picture stays drawn until one of her states 1, 2 or 4 hides it.**

**What own_start must write before the first think call:**
- **+543 = e.home_room** (a direct store, as s41 does). Needed by the decision and by state 2's home check.
- **+17628/+17632 = e.home_x / e.home_y** (state 0's start point; used by the home-flight direction).
- **State 4:**
  - +17712/+17716 = x, y now (also +17704/+17708);
  - +17720 = +17724 = +17636;
  - +17728 = 0;
  - +17729 = the home flag (default: e.home_room == room(player) == room, as the decision's rule).
- **State 2:**
  - +17640/+17644 = (cos a, sin a), with a in whole degrees: the AI's argument, or the decision's rule computed by the
    engine. That rule is: home flight, x = +1 when the player is to the right (dx >= 0), else -1, and y = clamp((home y
    - y) / 64, -1, 1); otherwise toward the player. Then normalise, take atan2, round down to a whole degree. Zero when
    |v|^2 < 1e-5;
  - +17648 = engine RandInt(100, 150) x 0.01 (30..100 on Hard);
  - +17624 = the home flag. **As built:** with the AI's angle, +17624 = +17729 (the flag her last `own state 4, H`
    kept, her constructor's 1); without one, her rule, also kept in +17729.
- **State 1:** only the two common lines. Her own decision writes the rest.
- **Then:** +17600 = N, +17620 = 0, +17608 = 0, +17612 = 0, and v = (0, 0).
- **Gravity:** if the AI turned gravity on (+553 = 1), save it and write 0 for the call [suggestion]. Her pause sets
  v = 0 only on entry, so gravity would make her sink, and it would bend the flight.
- **The touch box needs nothing:** her states never write +17480.

## 4. Safety table and engine data spec
| State | Verdict | Allowed when | Cap |
|---|---|---|---|
| 0 wait | Don't expose | (unbounded; the AI's `wait` is the same) | - |
| 1 cycle | Safe offline and as host | not dying, not dead (+17621 = 0), not an online guest | 360 frames |
| 2 attack + fly | Safe | not dying or dead; the inputs written | 240 frames (1 s + at most 1.49 s) |
| 3 dying | **Never** | - | - |
| 4 pause | Safe | not dying or dead | 120 frames (+17700 at most 1.5 s) |

**The engine's per-base data (built as kind 3, R. Queen Medusa):**
- Think 0x88B11A08.
- **State +17600 (u32), entered +17620 (u8), previous +17604 (optional), sub +17608, timer +17612.**
- No run flag and no set-state function: the start is the inline stores above. No decider gate.
- **Park: +17600 = 5** at every stop (and at the replace start [suggestion]).
- **Stop rules:**
  - 2 and 4: +17600 != N after a call;
  - 1: +17600 == 1 after state 2 has been seen;
  - every state: +17600 == 3, +17621 != 0, or +64 (the dying branch already clears own_n);
  - the cap.
- **At every stop (forced or not):**
  - +17600 = 5;
  - speed (0, 0) and e.move = -1;
  - e.side unchanged (she never turns);
  - e.hid / hid_mask read from first-list part 0 +41. Her states leave the body shown and the waiting picture
    hidden. The engine's `show` / `hide` act on the first list only, so the waiting picture stays hidden: the
    intended look;
  - +553 given back if it was saved;
  - **the bob offset (part 0 +64/+68) left as her think last wrote it.** The original holds it the same way between
    flights.
- **Each call:**
  - skip h.apply, the probes and lift_step;
  - set e.look_owned = true and e.hidden_start = false (she is not START_HIDDEN anyway);
  - with nothing to blank, just call HODAI_THINK_IMP.
- **Arguments:** for 2, the angle in whole degrees (optional; the default is the rule above). For 4, the home flag of
  the next flight (optional; 0 or 1). For 1, none.
- **Gravity and collision:** none needed. "Walls on" (the engine's FLY_BOX) may stop a flight at a wall, unlike the
  original, which flies through. The flight still ends on time, so it is allowed.
- **Online:**
  - 2 and 4 send nothing; their state functions have no sends.
  - 1 sends as a host. A guest's replace copy drains its queue only during own-state calls, so a stale command could
    be applied in a later state 1. That is why 1 is refused on a guest (+17418 != 0, +17416 == 0).
- **The snakes:** her code pushes them through 0x88B14818 (enemyclone has that entry: 38, ...). Whether shot (0, 75)
  is loaded in a custom chapter with the clone is [unchecked]: a live check.

## 5. Gravity
None of 1, 2 or 4 needs the game's gravity:
- They never read vy or +600.
- State 2 writes the speed once (end of sub 0), and the exe moves her by it with no collision.
- State 4 sets v = 0 once.

So, unlike R. The Count's 6 / 7 / 9, no gravity is turned on. The opposite care applies: keep +553 = 0 during the call
if the AI set gravity on (§3).

## 6. Recommendation: build it for her
- **Build states 1, 2 and 4.**
  - 4 gives the wake look (body shown, waiting picture hidden), which the AI language cannot do (fixes the second
    `not_expressible` line, B-em-oa-medusa-double-body).
  - 2 gives the wind-up, her own snakes (fixes the first line, pending the shot-load check) and the exact flight.
  - 1 runs the whole original loop with her own decision and RNG.
- Don't expose 0 or 3.
- **Preset suggestion:**
  - `state start`: `hide`; the waiting picture shows, as today.
  - `wait`: the script's own wake test.
  - On waking: `own state 4, 1`, then `own state 2`.
  - Afterwards loop `own state 1`.
  - Fall back to the script copy when a start is refused: online guest, or an older engine.
- **Owed:** an offline build test with SimHost, then a live check through a Game-sense kit. Look at the swap, the
  snakes, the home flight ending at the room edge and the stop leaving her still.
