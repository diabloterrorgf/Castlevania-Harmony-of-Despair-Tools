# Chimyriad (`DLL_FuRyukibi`): "own state N" design read (2026-12-09)

**Status 2026-12-09:** design read written (code read of the recomp only, nothing live). **Built offline 2026-12-09 as
kind 2** (T-em-ai-own-state-rest, AI_ENGINE_SHARED_RULES.md §8; live check owed: C-em-ai-own-state-rest). Verdict: build
it, as a second kind next to R. The Count, with **its own offsets and its own stop rule**. The Count's gate and run
flag must not be reused: here +17616 is the "entered" flag and +17617 freezes the whole state machine (§1, §4).
No gravity is needed: every state moves him by writing y or vx itself, and the game's gravity must stay **off** (§2).

Sources: recomp `external/Harmony-of-Despair/generated/dll_furyukibi` (.0 = harmonyrecomp_recomp.0.cpp, .1 =
harmonyrecomp_recomp.1.cpp), [code] unless marked. Data words are named by address; **their values were not read**
(they are in the DLL's data, not in the recomp). Durations and distances in brackets come from `DLL_FuRyukibi.md`.

**Premise check:** the prompt's map is right. **+17600 is the state itself** (not a decider sub-state as for the
Count). +17604 is the step within a state, +17608 the step timer (float), **+17616 the "entered" flag** (0: the
state's entry block runs on the next call, then sets it to 1). There is **no set-state function**: the decider and
the states write +17600 = N and +17616 = 0 directly. No state sends an online message.

## 1. Its think, frame by frame (0x89291AD0, .0 2262-2625)
1. **Freeze check (.0 2281-2318):** if **+17617 != 0, the whole state machine is skipped** [code]. Only Init (0,
   .0 1930) and the end of dying (state 8, 1 at .0 4345) write it. So +17617 = 1 means "dead and done", not "running".
2. **Death request:** when +17617 == 0 and +17619 != 0: +17619 = 0, +17616 = 0, **+17600 = 8** (dying). +17619 is
   set only by the vtable method 0x89293A00 (.0 4747), called by the exe [inferred: on death]. +17618 is cleared
   here each frame; 0x892939F0 sets it; nothing in the DLL reads it.
3. **The switch on +17600** (table 0x89281DE8, .0 2329-2375), once per call:
   - 0 measure 0x89291CF8; 1 wait (entry: +17677 = 1) then 0x89293200; 2 rise 0x892920E0;
   - 3 choose: entry block (when +17616 == 0) stops him (vx = vy = word 0x89281D4C, 0.0 [inferred]), sets part 0's
     animation to 5 (+0 = 5, +84, +43 = 1, +40 = 0, +28 = 1), **+17652 = 1 and +17653 = 1** (drops on), +17616 = 1;
     then 0x89293200 (.0 2416-2460);
   - 4 glide 0x892921A0; 5 flip 0x892923F8; 6 charge 0x89292960; 7 stream 0x89292C18; 8 dying 0x89292F00;
   - 9 delay (inline, .0 2517-2554): entry +17608 = 0; +17608 += dt; at +17832 it writes +17616 = 0 and
     **+17600 = +17836** (the state the decider queued).
4. **Drop timer (.0 2556-2598):** while +17652: +17648 += dt; past a word (2 s [doc]) it wraps, and if +17653 it fires
   0x89294080 and 0x89294190 (shots, id 89). Only state 3's entry turns +17653 on; flip, charge and stream turn it
   off at their entry (.1 3029, .0 3545, .1 3675). **So the "drops" fire during 9 delay, 2 rise and 4 glide after a
   choose, not during the charge** (the json's "charge's drops" is wrong). Own states never run 3: drops stay off.
5. **Partner tracking 0x89293A10 (.0 4757-5636), every call.** It reads only the snapshot bytes +17780 / +17792 and
   positions +17784 / +17796, never a partner object. The snapshot is copied by 0x89291A80 (.0 2219), a vtable method
   the exe calls, which reads the partner pointers +17772 / +17776 **only when non-zero**. The soul logic runs only
   while +17677 != 0 (1 wait and 2 rise set it). On a dead partner: 20 bursts at its spot, then +17676 += 1.
6. **The decider 0x89293200 (.1 4051-4852):**
   - Online client (+17418 set, +17416 clear): pops the host's message from +17840 and queues its state through 9.
   - Host or offline, state 1: **if +545 == +544**, queue 2 (rise) through 9 and send (0x89293770, r4 = 0). Else
     nothing: it stays in 1.
   - State 3, by dead partners +17676 and RandInt(0, 1000000) through +17396 / +17404:
     - 0 dead: < 700000 glide, else stream.
     - 1 dead: the range is 800000 for the first 3 picks (+17672 < 3), then 1000000. < 400000 glide, < 650000
       stream, < 900000 charge (each +17672 += 1), else flip (+17672 = 0).
     - 2 dead: flip while +17620 > 0 (right side up); upside down: < 400000 glide, < 700000 stream, else charge.
     - Glide's spot: +17640 = RandInt(0, 150000) / 10000, plus 1 when >= the current spot (never the same spot;
       0..15). Stream / charge: +17664 = 1 when |+17656 - x| < |+17660 - x| (the left wall spot is nearer).
     - Every pick writes +17616 = 0, +17836 = the state, **+17600 = 9**, the delay +17832 = (Hard ? word -64 : word
       -72 from 0x89281D4C) [1.0 / 1.5 s], then sends (0x89293770: its only callers are .1 4735, 4761, 4843).
7. **Init 0x892914B8 (.0 1875-2201):** everything 0, **+17620 = 1.0** (right side up), +17600 = 0. No activation
   method writes a state: in replace mode **state 0 is pending but never runs**, so all room fields stay 0.

**How states chain:** every state 2, 4, 5, 6, 7 ends by writing **+17600 = 3, +17616 = 0** itself (.0 2678, 2900,
3599; .1 3089, 3729). The switch runs once per call, so 3 never runs in the same call. **The stop rule is simply
"+17600 != N after the call".** Nothing to blank: 3 (choose) and 9 (delay) are only reached by the next call.

**Parking:** none is needed. In replace mode the engine is the only caller of the think, so a stopped copy left at
+17600 = 3 is never run. State 1 is no park (it leaves as soon as +545 == +544). If one is ever wanted, 9 with
+17836 = 9 loops on itself harmlessly [code: 9 only counts and copies +17836].

## 2. States: inputs, end, side effects
All move him by **writing y (+168) directly** and by vx (+172) for the flights; none loads vy or +600 after entry
except measure's probes. **None needs the game's gravity; gravity on would sink him** wherever a step writes only x
or nothing (glide 0-1, charge 0 / 3, stream 0). None reads a partner object.
- **0 measure (.1 2407-2989).** Entry: +17608 = 0, +17604 = 0, vt+164(+545) (home room +543 = this room, as in the
  FC bases), +17616 = 1. Step 0: the four exe probes at +568..+596 reset, +616..+619 = 1. Step 1: each probe that has
  no answer grows 8 px a frame (+572 down / +600, +580 up / +604, +584 left / +608, +592 right / +612). When all four
  answered: floor +17756, ceiling +17752, **rise height +17636 = floor - word 0x89281D40** [100], **wall spots
  +17656 = left + 32, +17660 = right - 32** (0x89281D84 = 32), **glide range +17744 / +17748** (left / right +-
  word 0x89281CE4), probes off, **+17604 = 2** (.1 2876). Steps 2-5: the partner link (findNamedAt at the Fuma stage's
  points, s293 / s294, slots +17772 / +17776); **step 2 waits forever when no partner is found** (FUMA_TRIO_LINK.md).
  Step 6: +17600 = 1. **The engine should auto-run it and stop at +17604 >= 2** (yes, like the Count's room measure).
  It needs the exe's probe answers; his stock body has no collision box and the measure still works in the stock
  game [inferred], so a box is not needed. With +689 (all collision off) the answers may never come [unchecked].
- **2 rise (.0 2627-2746).** Entry: +17628 / +17632 = x / y now, +17604 = 0, **+17677 = 1**. Step 0: y eases from
  +17632 to **+17636** in word 0x89281D0C [1 s]. Step 1: +17600 = 3. It **never writes vx / vy**: a speed left by the
  AI carries him sideways. **Needs measure** (else +17636 = 0 and he rises to y = 0, the level's top).
- **4 glide (.0 2750-3137).** Entry: speed = Hard (vt+64) ? word -8 : word -12 [150 / 100 px/s]; target x
  **+17644 = +17744 + (+17748 - +17744) * word 0x89281E0C * +17640** [1/15: 16 spots]; turn 0x89293940; vx =
  +17612 * speed, vy = 0. Step 0: flies until it passes the target, snaps x, vx = 0. Steps 1-4: wait [1 s], dip
  y = +17636 + up to word 36 [56 px, 0.3 s], wait [0.5 s], back up. Step 5: +17600 = 3. Step 0 keeps his y; **step 2
  snaps y to +17636 + dip**: from any other height he jumps. Inputs: **+17640** (0..15), measure. A tile in the way
  stops x short of the target: it never ends (frame cap).
- **5 flip (.1 2990-3563).** Entry: +17653 = 0, part 0 animation 3, part 0 +12 = 0, **second-list part (+712) +41 =
  1 (shown)**, vx = vy = 0. Step 0: dips from +17636, saves +17628 / +17632, list-2 part +31 = 1. Step 1: shakes
  (part 0 +60) and moves, then **part 0 +41 = 0 (hidden)**. Step 2: after a wait, **+17620 = -+17620** (1 <-> -1),
  turn 0x89293940 again (it puts the vertical bit on part 0 and copies part 0's flip into list 2), part 0 shown.
  Steps 3-4: back to +17632, then to +17636, list-2 +31 = 0. Step 5: part 0 +12 = -1, **list-2 part hidden**,
  +17600 = 3. [0.35 + 0.4 + 0.5 + 0.4 + 0.35 s]. Needs measure. While part 0 is hidden he is presumably not
  hittable [unchecked: whether the exe's hit test reads part +41]. After it, **upside down**: the stream's shot
  offsets (0x89294348) and the turn's vertical bit (the engine's kRyukibiVSrc = +17620) follow it.
  **Crash risk:** it writes into list 2's first part without checking the list (`lwz r9,712(r3); stb 41(r9)`).
- **6 charge (.0 3437-3891).** Entry: speed from Hard; turn toward the first wall spot (**+17664 ? +17656 :
  +17660**), vx = +17612 * speed, vy = 0, +17653 = 0, part 0 animation 3. Steps: fly there, sink [48 px] from
  +17636, wait, fly to the other spot [300 px/s], wait, rise back to +17636, then +17600 = 3. Writes x at each
  arrival, y in the sink and rise. Inputs: **+17664**, measure. It fires nothing itself.
- **7 stream (.1 3567-4046).** As 6 to the first wall spot, sink [24 px], then **13 shots** through 0x89294348, one
  per word [0.35 s], counted in **+17668** (reset to 0 only when the 13 are done, .1 3869 / 3903), then back up and
  +17600 = 3. Inputs: +17664, measure, **+17668 = 0** (a stream stopped early leaves it part-counted).
- **Not exposed:** 1 wait, 3 choose (they are the decider and send online), 9 delay (only a timer into +17836),
  8 dying (the engine's death owns it; it ends with +17617 = 1, freezing him for good).

## 3. Replace mode today, and what to sync before the first call
- Today: Init ran natively (all fields 0, +17620 = 1.0, +17600 = 0, +17617 = 0). His think never runs, so no measure,
  no link, slots +17772 / +17776 = 0. `fuma_link` runs only in the modes that call his think, not in replace mode.
  He is not in enemyclone.COLLISION, so `has_collision()` is false and the replace start leaves +553 at the ctor's 0
  (.1 7230); his code never calls the gravity setter (no vt+652 call in either file). show_start shows his parts.
- **Before the first call of an own state:**
  1. Refuse if dying, if +17617 != 0 or +17619 != 0, or another own state runs.
  2. Write **+17600 = N, +17616 = 0** (the entry block then sets step, timer and speed). Do **not** write +17604.
  3. Inputs: 4: +17640 (the decider's rule, or the AI's spot clamped 0..15); 6 / 7: +17664 (nearer wall spot, or
     the AI's 0 / 1); 7: +17668 = 0.
  4. **Velocity (0, 0)** (for 2, which never writes it). Save +553 and write 0 (the AI may have said "gravity on").
  5. Leave +17652 / +17653 as they are (0 in replace mode: no drops). Nothing else to sync: he has no faders.
- **Each call:** call his whole think, **without blanking +17616** (it is the entered flag: blanking it every frame
  would rerun each entry block, so no state would ever end). Skip h.apply's movement, probes and the turn as for the
  Count. **After the call: stop when +17600 != N** (for 0: when +17604 >= 2 or +17600 != 0).

## 4. Safety table and engine data (kind 2)

| State | Verdict | Needs before it starts |
|---|---|---|
| 0 measure | Safe; auto-run at the replace start, stop at step 2 | collision not all off (+689 0) [unchecked] |
| 2 rise | Safe | measured, in the measured room |
| 4 glide | Safe | measured, measured room, y within 8 px of +17636 (else the dip snaps him) |
| 5 flip | Safe with the list-2 check | measured, measured room, y near +17636, list2_count >= 1 |
| 6 charge, 7 stream | Safe | measured, measured room, y near +17636 |
| 1, 3, 9 | **Do not expose** | decider / delay: they pick their own next state and send online |
| 8 | **Do not expose** | death; ends frozen (+17617 = 1) |

**Engine data for this kind:**
- Think 0x89291AD0. State **+17600** (u32). Step +17604 (u32, read only). Entered flag **+17616** (u8; write 0 at
  the start, never blank). **No run flag** (+17617 is the freeze: must be 0). No decider gate. No set-state call.
- Measured: +17748 > +17744 and +17636 != 0. Measured room: +545 == +543 (the measure's vt+164 wrote +543).
  Re-run the measure when the copy is in another room [suggestion].
- Inputs: +17640 (u32, glide spot), +17664 (u8, first wall spot), +17668 (u32, 0 for 7), +17620 read only.
- Gravity: **off during every state** (save +553, write 0, give it back). No collision, no +600 except state 0.
- Frame caps: measure 240 (8 px a frame; 60 is too short for a tall room) [inferred]; 2: 120; 5: 240; 4 / 6 / 7: 900
  (a wide room at 100 px/s plus the waits) [inferred]. Over the cap: forced stop. **Changed 2026-12-09
  (B-em-ai-chimyriad-forced-stop, GTC 4: a stream in a 2655-px room ran past 900):** measure 480; 4 / 6 / 7 from his
  measured width (1.5 x width at 100 px/s + 10 s, 900..5400). A forced stop of 2 / 4-7 also writes +17600 = 3 and puts
  y back at +17636 (else every later 4-7 is refused: his dips leave him 24-56 px under it); +553 is given back as 1
  only when the AI gave him a box.
- Stop: +17600 != N (2 / 4-7 end at 3; death's 8 also stops it). Measure: +17604 >= 2.
- **own_end must:** write speed (0, 0); give back +553; take e.side from +17612 (+-1.0, written by the turn
  0x89293940); copy state 3's entry look without the drops (part 0 animation 5: +0 = 5, +84 = 0.0, +43 = 1,
  +40 = 0, +28 = 1) [suggestion, from .0 2423-2446]. Forced stop: clear +616..+619 (measure's probes), and for 5
  show part 0, hide the list-2 part (+41 = 0, +31 = 0), part 0 +60 = 0.0; for 7 write +17668 = 0.
- The partner link stays out: never let the measure reach step 2, never write +17772 / +17776. With both slots 0 the
  native snapshot 0x89291A80 reads nothing and 0x89293A10 fires no bursts. **No crash risk without partners.**

## 5. Recommendation
**Build it.** Kind 2 in OWN_STATE, own offsets as above. Expose **2, 4, 5, 6, 7**; auto-run **0** at the replace start.
It fixes the json's `not_expressible` items 2-4 (heights, dips, flip and vanish, room spots) and most of the shots
(stream; drops are a decider side effect and stay out). Online stays as for the Count: the states send nothing.

**Preset (the original's flow, partners_dead from the script, 0 in "only my AI"):**
1. Wait until a player is in its room; wait the delay (1.5 s, Hard 1.0); `own state 2`.
2. Loop: wait the delay, then pick as §1.6: 0 dead: 70 % `own state 4` (random spot, not the current), 30 %
   `own state 7` (nearer wall). 1 dead: glide / stream / charge / flip as the 400000 / 650000 / 900000 thresholds
   (no flip in the first 3 picks). 2 dead: `own state 5` while right side up, then glide / stream / charge 40 / 30 / 30.
3. Each falls back to its script copy when refused (not measured, wrong room, not at the hover height).

Open: the words' values (durations, 1/15, 100 px) [unread]; whether part 0 hidden means unhittable; probes with +689.
