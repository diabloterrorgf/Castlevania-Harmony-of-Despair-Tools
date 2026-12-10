# R. The Count (`DLL_FcDracula`): "own state N" design read (2026-12-08)

**Status 2026-12-08:** design read written (Opus medium agent for session "AI own-state (215)", code read of the
recomp only, nothing live); built offline 2026-12-08 (T-em-ai-own-state; what the engine does: §8 of the shared
rules), live check owed (C-em-ai-own-state). The shared rule is
`AI_ENGINE_SHARED_RULES.md` §8. R-own-1 (gravity) answered 2026-12-08 in §5: 6, 7 **and 9** need the game's gravity
(+553 = 1) while they run. Built 2026-12-08 (T-em-ai-own-state-hops, offline): the engine turns it on for them, and
his preset uses 6, 7 and 9; live check owed (C-em-ai-own-state).

Other bases' reads (2026-12-09): `DLL_FuRyukibi_OWN_STATE.md` (built, kind 2), `DLL_FCmedusa_OWN_STATE.md` (built,
kind 3), `DLL_Ryukotsu_OWN_STATE.md` (read, not built).

Sources: recomp `external/Harmony-of-Despair/generated/dll_fcdracula` (.0 = recomp.0.cpp, .1 = recomp.1.cpp), [code] unless marked.

**Correction to the premise:** for him +17600 is *not* the state. It is the decider's own sub-state (0 idle, 1 = 0.5 s pause, 2 = pick).
- The state is **+17604**, the step within a state is +17608, and the step timer is +17612 (float).
- **+17617 = "a state is running".** The state machine runs only while it is 1.
- There is no "previous state" field. Once +17617 drops, +17604 keeps the last state, and the decider reads that to pick the next attack.
- The set-state function **0x8BF14EF0(r4 = N, r5 = send)** writes +17604 = N, +17608 = 0 and +17617 = 1. When r5 = 1 and he is the online host, it also sends a message (.1 6340).

## 1. His think, frame by frame (0x8BF12800, .0 3153-3423)
1. **0x8BF129A8, the state machine (.0 3425).** It first checks vtable+132 (dead?): when that is true and +17604 != 11, it sets state 11. Then, only if +17617 != 0, it jumps on +17604 through the table at 0x8BF01DB8: 0 = 0x8BF12B08, then 1..10 as in the doc, 11 = 0x8BF147C8. Nothing runs when +17617 == 0.
2. **0x8BF12380, presentation**, every frame whatever the state:
   - part 2's fader +17752;
   - the head flight (when +17700 is set);
   - part 2's offset (+64/+68) = +17684/+17688;
   - part 2 +41 = +17764;
   - form 1: the body-box part +17456 = +17765 ? 2 : 3.
3. **Part 0's fader +17784:** part 0 +41 = +17796. In form 2, +17456 = +17797 ? 0 : 3.
4. **Part 1's fader +17768:** part 1 +41 (obj+696 +173) = +17780.
5. **0x8BF125B8, the flame-wave emitter**, while +17804 is set.
6. **Online queue +17900:**
   - When the count +17908 != 0, it pops one message. Message types 1..11 write +17640/+17636/+17648/+17676/+17630/+17632, then call 0x8BF14EF0(type, r5 = 0). This is how clients follow the host.
   - When the queue is empty and he is the host or offline (+17418 == 0 or +17416 != 0), it calls the **decider 0x8BF148E8 every frame.**
7. **The decider 0x8BF148E8 (.1 5804):**
   - It does nothing until +17616 is set. 0x8BF12268 sets it, a separate vtable method that runs natively, when +545 == +544; 0x8BF15068 sets it too.
   - +17600 == 0 and +17617 == 0: it sets +17600 = 1 and the timer +17620 = 0.5 s. **So a finished state never chains to the next one in the same think.**
   - +17600 == 1: it counts the timer down, then sets +17600 = 2. **This sub-state does not test +17617.**
   - +17600 == 2: form 0 picks state 1, form 1 calls 0x8BF149B8, form 2 calls 0x8BF14C58. All of them go through 0x8BF14EF0(r5 = 1), then +17600 = 0.
8. **Start-up:**
   - Init 0x8BF11550 sets +17604 = -1, +17617 = 0, +17600 = 0, and zeroes the faders, room fields, form, +17628, +17636 and +17648.
   - Activation 0x8BF11CB8 calls 0x8BF14EF0(0, 0) (.1 2450). **In replace mode, state 0 is therefore already pending (+17604 = 0, +17617 = 1) but never runs. His room fields stay 0.**

## 2. States: what they need, how they end, side effects
Common to all: **every state 0-10 ends with +17617 = 0 and writes no state.** None of them calls 0x8BF14EF0; only the deciders and the queue do.
- **0 measure, 0x8BF12B08** (7 steps, using the exe probe at +600/+620/+624/+628/+629):
  - It waits for +600 (standing), then probes and stores: floor row +17736, ceiling +17732, left +17740 (0x454C), right +17744 (0x4550), N +17748 = (R - L + 15) / 16 + 1.
  - On entry, part 2's fader is set to 3 (hidden). **At the end, +17752 = 1: part 2 is shown, not hittable.**
  - He stands still while it runs. **It is not a parking state.**
  - L / R are the nearest walls, not his room's cells: in a level with no wall between two rooms they lie in the next
    room (GTC 4 batch 9: 16..2800). The engine cuts them to his room's cells after it (own_room_cut, 2026-12-09).
- **1 rise, 0x8BF12EA0:**
  - It sets part 2's fader to mode 1, then moves +17688 from its current value to -44 at 14.67 px/s.
  - Part 2 +24 = 3. Part 1 blinks for 1.5 s, then goes to mode 1.
  - **It ends with form +17624 = 1.**
  - It needs +17688 == 0 for the full 3 s; if +17688 is already -44, it finishes in a frame.
- **2 teleport, 0x8BF12F50:**
  - It needs **+17636 (column) and +17640 (landing turn)** set before it starts. 0x8BF149B8 sets them; so does message type 1/2.
  - It needs **L/R/N and the floor row from state 0.** With them at 0, x(c) clamps outside the room, so he flies to x ~ 0.
  - It reads the Hard flag itself (vt+0x40). It writes the glide speed +17644 itself, uses the walls (0x8BF15020) and the turn (0x8BF14FA8).
  - It sets both faders to 3, then to 4, then to 2.
- **3 dash, 0x8BF131B0:** it needs +17636 (0 or N - 1), +17740/+17744 and +17644 (it writes that itself), and checks the walls. It does not turn him.
- **4 hellfire, 0x8BF13348:**
  - It needs **+17648 = 1, or 17 when vt+64 (Hard)**: 0x8BF149B8 sets this from vt+64. With 0 there is probably no volley [inferred, R4].
  - Shots go through 0x8BF15328.
  - **When +17628 (the transform request) is set, the cast is cut short.**
- **5 transform, 0x8BF135B8:**
  - It needs form 1, the six second-list parts (+712) and the room fields: the head flight bounces inside +17740/+17744/+17732/+17736.
  - It sets +17700 = 1 (the head flight) and **form = 2.**
  - **Unlike the other states, the head flight goes on in 0x8BF12380 after +17617 = 0.** It ends by blinking part 2 out (+17752 = 4, then +17756).
- **The 60% check:** 0x8BF15068 (vtable 0x8BF14EE8, the damage hook) runs natively in replace mode too. When he is host, in form 1, with HP <= 60%, it sets +17628 = 1, puts HP back to 60%, **clears +64 (dying)** and sends a message. It does **not** start state 5; the decider does that.
- **6 hops, 0x8BF13888:** it needs +17676 (pattern 0..4, which 0x8BF14C58 draws as RNG % 5) and +17640. It uses +17677 (its own counter), +17704/+17708, the floor row +17736, the walls and the turn.
- **7 leap, 0x8BF13B78:** it needs +17640 and +17736.
- **8 flame waves, 0x8BF13F30:** it needs +17640 (facing). The emitter (0x8BF15558, +17800..) runs in the think's step 5. **The state ends only once the emitter is done (+17804 == 0).**
- **9 charge, 0x8BF14100:** it needs +17640, +17740/+17744 and +17672.
- **10 far spell, 0x8BF145F0:** it needs the target point +17630/+17632. 0x8BF12268 writes it natively (host, player outside his room +17629).
- **Gravity (R-own-1, answered in §5):** 6, 7 and 9 need it on. Replace mode turns it off for him (hodai_engine.cpp replace start: `gravity(base_box() ? 1 : 0)`, and his feet point 686 is not a base box).

## 3. Does the candidate mechanism work?
Yes, with these changes: use **+17604 / +17617**, not +17600, and keep the decider out of it.

**Start, one think:**
1. Refuse if dying, or if +17617 == 1 and another own state is running.
2. Write +17604 = N, +17608 = 0, +17617 = 1; this is 0x8BF14EF0 with r5 = 0. Write **+17600 = 0**.
3. Write the arguments for N:
   - 2: +17636 = column, +17640 = turn;
   - 3: +17636;
   - 4: +17648 = vt+64 ? 17 : 1;
   - 6: +17676, +17640;
   - 7/8/9: +17640.
4. **Sync before the first call:**
   - each fader's +12 shown = that part's +41, +13 hittable = !harmless, mode +0 = 0 ("leave");
   - +17688 = -44 when form >= 1 and +17688 == 0 (the engine's show_start sets part 2 +68 = -44 directly; 0x8BF12380 would copy 0 back);
   - save +17480, then write 0.

**Each frame while running:**
1. Save +17616, write 0, call HODAI_THINK_IMP, put +17616 back. The decider then never runs, so there is no chained or picked attack and the transform is never chosen by him.
2. Skip h.apply's movement, dracula_frame (his think sets +17456 itself), the engine probes (state 0 owns +620..+629) and the hidden_start reveal.
3. The VM waits in the action, as `attack own` does. A sensor (`own_running`) reads the run flag.

**Stop:**
- Stop when +17617 == 0, or +17604 != N (death 11, or an online message). **For N = 5, keep calling until the head flight is done too:** +17700 == 0 or part 2 hidden (+17764 == 0).
- After the stop:
  - velocity (0, vy) and e.move = -1;
  - e.side read from +17704 (±1);
  - the look state read back from parts +41;
  - +17480 back to the script's value.
- Next frame: dracula_frame sets the box part by form again (form may have changed: 1 after state 1, 2 after state 5).
- **There is no parking state, and none is needed:** +17617 = 0 skips the whole state machine.
- A forced abort (`own stop`) writes +17617 = 0 and must show any part a hidden glide left hidden.

**Safety:**

| States | Verdict |
|---|---|
| 0, 1, 4 | Safe |
| 2, 3 | Safe once state 0 has run (+17748 > 0); **unsafe without it** (he flies off) |
| 5 | Safe from form 1 with state 0 done and the head-flight stop rule |
| 6-10 | Need form 2. The fader sync keeps him visible. 6, 7 and 9 also need gravity on, collision on and state 0 done (§5) |

None of them chains into another attack when +17616 is zeroed during the call.

**Online:** use r5 = 0. A message queued on a client (the transform message from 0x8BF15068) drains only in own-state frames; the +17604 != N stop catches it. The engine's online model owns the rest.

## 4. Recommendation: build it for him
- **Auto-run state 0** at the replace start: it is pending already, and it gives the original's room columns. **This supersedes the F6 room-edge workaround for him.**
- **Script states:** 1 (intro), 2 / 3 (teleport and dash; the column argument is optional, and by default the engine draws the original's c = RandInt(-2, N + 2) clamped), 4, 5, 8, 9, 10; 6 / 7 too since R-own-1 (§5: 6, 7 and 9 run with the game's gravity turned on for them).
- **This fixes F1, F2, F4 and F5 and most of F6/F8 without porting the faders.** The script keeps the decisions and the order.
- **It generalizes as per-base data**, a table next to enemyclone's TURN:
  - think entry;
  - the state field (+17600 for most DLC bases: Medusa, Fishman, the skeletons; +17604 for him);
  - its step and run flag (if any: the others have no +17617; for them the stop is "state field left N", or a value the engine writes as the parking state, normally its idle state);
  - the set-state function (if any);
  - the decider gate to blank during the call (he has +17616; a base without one needs its idle state as the park);
  - the per-state arguments and the allowed set per form.
- Each further base needs its own Opus read, as this one did. **Don't reuse his offsets.**

## 5. R-own-1: hops (6), leap (7) and the game's gravity (2026-12-08)
Reserve 226 (Opus), recomp code read only, nothing live. Data words are named by address (0x8BF01xxx = 0x8BF00000 +
the offset in the code); **their values were not read** (they are in the DLC DLL's data, not in the recomp).

**Answer: yes, they need the game's gravity. So does state 9.** All three take off by writing an upward vy, then
wait for vy >= 0. Their code never changes vy between the takeoff and the top. Only the exe's gravity step does that,
and it runs only while +553 = 1 (and collision is on). Then they wait for the exe's floor answer +600. In "Only my AI"
the replace start sets +553 = 0 for him (feet point 686, so `base_box()` is false), and an own state skips the
engine's `apply()`. So nothing turns him around: he keeps rising at the takeoff speed until something stops him: a
ceiling, if the exe's collision stops him there [unchecked], or the 1800-frame cap. Then he is stopped in the air.
Only two places store +553: the constructor's 0 (0x8BF16308, .1 8648) and the library setter 0x8BF10728 (s163).
No direct `bl` reaches that setter, but his code calls it through vtable +652: 6 calls in .0, 2 in .1. State 9 is one
of them (below). States 6 and 7 have none. His Init turning it on (hodai_engine.cpp's note) is probably one of those
calls too [the Init call itself not traced here].

**State 6, hops (0x8BF13888, .0 4553-5007).** Step +17608:
- **0:** +17677 = the byte table 0x8BF01D2C[+17676] (pattern 0..4). It turns him to +17640 (0x8BF14FA8(obj, +17640, 2)), then goes on to step 1 in the same frame.
- **1:** the hop is the low 2 bits of +17677. 1 = forward, 2 = back: crouch animation 6 (part 0 +0 = 6, +16 = word 0x8BF01EEC), then step 2. 0 or 3 = done: step 6.
- **2:** it waits for the animation's end (part +40). Then +17708 = +17704 (forward) or -+17704 (back). vx = +17708 * word 0x8BF01ED0 (forward) / 0x8BF01EB0 (back), vy = word 0x8BF01EAC (the takeoff, upward). It writes **+616 = 1, +568 = 0.0, +572 = word 0x8BF01D64**, then step 3.
- **3:** walls (0x8BF15020): +17708 and vx are flipped. **It waits for vy >= 0 (the gravity).** Then step 4.
- **4:** walls as in 3. **It waits for +600 (the floor).** Then it snaps: x = (int)x, **y = +17736 (his measured floor row)**, vx = vy = 0. Landing animation 8, timer +17612 = 0, then step 5.
- **5:** the timer runs to word 0x8BF01D8C. Animation 5, +17677 >>= 2. If more hops are left, step 1; else step 6 and **+17617 = 0 in the same frame**.
- **6:** +17617 = 0.

That makes at most 4 hops (4 bit pairs). How many each pattern has: the table's bytes [unread].

**State 7, leap (0x8BF13B78, .1 4778-5354).** Step:
- **0:** it turns him to +17640.
- **1:** crouch animation 6.
- **2:** at the animation's end: +17708 = +17704, vx = +17708 * word 0x8BF01EC4, vy = word 0x8BF01EB4 (takeoff). +616 / +568 / +572 as in state 6, then step 3.
- **3:** walls, then **it waits for vy >= 0.** Animation 7, part 0 +72/+76 = (word 0x8BF01EEC, word 0x8BF01D28), then step 4.
- **4:** walls. A timer runs to word 0x8BF01D34 (the hang), then animation 10, part +72/+76 = 0, then step 5. This step does not touch vy, so he goes on falling.
- **5:** walls. **It waits for +600**, then snaps as in state 6 (y = +17736). Animation 8. It pushes a 12-byte record (0x8BF01CC0, x, y) onto the vector at obj+252 (a landing effect; the exe or his presentation drains it [unchecked]), then step 6.
- **6:** a timer runs to word 0x8BF01EFC, then animation 5 and **+17617 = 0**.

**State 9, charge (0x8BF14100, .0 5296-6091; it was held back once, then let through):** it opens the same way. vx =
-+17704 * word 0x8BF01EC4 (a back jump), vy = word 0x8BF01EC8, +616 / +568 / +572 as above. It waits for vy >= 0,
then for +600 with the same y = +17736 snap. A wall hit there writes vx = 0; it does not flip vx as 6 / 7 do. Then
the charge:
- It turns gravity **off itself** (vtable +652 with r4 = 0) and writes vy directly (vy = -+17660, a rising arc).
- It turns gravity **on again** (+652 with r4 = 1).
- It waits for a **second +600 landing**, with a second y = +17736 snap.
- **So 9 needs gravity on to come down from its back jump, and it leaves gravity on when it ends.** Today 9 is allowed and used in his preset: offline it would hang in the air until the 1800-frame cap.

The fix belongs to T-em-ai-own-state-hops. Giving the AI's gravity back at the stop matters most for 9.

**+616 / +568 / +572:** a probe or landing block in the exe's +568..+619 range (the constructor zeroes +576..+616; the
activation 0x8BF11CB8, the teleport (2), the dash (3) and the charge (9) write it too). Its exact meaning is
[unconfirmed]. It goes through his own think unchanged, so no engine work is needed for it.

**Each frame they read:** +17608 / +17612 / +17677 / +17704 / +17708, vx / vy, +600, +164, +17736, part 0 +40, and
the walls through 0x8BF15020 (+17740 / +17744 and the probes). **They write:** vx / vy, x / y (the landing snap only),
part 0's animation fields, +616 / +568 / +572, the step, the timer and +17617. 6 / 7 write nothing to +553; 9 turns
it off and on through vtable +652 (above). None of them picks a next state.

**Can `own state 6 / 7` (and 9) run them safely?** Yes, with these conditions:
1. **Gravity on for the call.** When the state starts, save +553 and turn it on (s163, `lib.gravity(1)`). At the stop,
   put back what the AI had: `e.gravity` if the AI set one, else the replace start's 0. Turn it on before the first
   think call: the takeoff happens inside his think, and the exe's next physics step then pulls him down.
2. **Collision on.** No gravity and no +600 come without it. Refuse when the AI said "walls off" or "collision off"
   (+689), and when `has_collision()` is false.
3. **State 0 done** (+17748 > 0). Without it +17736 is 0 and the landing snaps him to y = 0, the room's top.
4. **He stands on the measured floor when it starts:** +600 set and |y - +17736| within a few px [tolerance a guess].
   Otherwise the landing snaps him onto the room floor from wherever he lands (a platform, a pit edge).
5. **Form 2** (they belong to 0x8BF14C58's picks).
6. **How they end:** by themselves with +17617 = 0 once he has landed. A shorter cap than 1800 fits: for example 600
   frames (10 s) for 6, 7 and 9. Four hops with their pauses come well under that [timings unread]. A forced stop
   must also write speed (0, 0), not (0, vy): once gravity goes back off, an airborne vy would carry him on. It must
   also put the gravity back. If he never lands (a pit, collision lost), the cap ends it in the air: (0, 0) leaves him
   floating. A "walls on" afterwards brings him down.
7. **Inputs:** 6 needs +17676 (0..4, his RandInt % 5 draw, or the AI's argument) as well as +17640. own_start writes
   only +17640 today. 7 and 9 need only +17640.

The teleport (2, .0 3780-4173) and the dash (3, .1 4078-4332) never load vy or +600, though both write +616 / +568.
They don't depend on gravity and stay as built. Only states 0 (measure), 6, 7 and 9 read +600.
