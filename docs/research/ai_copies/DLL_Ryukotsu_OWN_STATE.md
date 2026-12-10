# Ryukotsuki (`DLL_Ryukotsu`): "own state N" design read (2026-12-09)

**Status 2026-12-09:** design read (Opus agent, code read of the recomp, nothing live), then built offline (below). Model:
`DLL_FcDracula_OWN_STATE.md`; shared rule: `AI_ENGINE_SHARED_RULES.md` §8. Verdict: buildable, and his structure is
different from the Count's (no run flag; moves are sub-states). One side finding (§3, F-hp) may be a bug in today's
"Only my AI" copies of him, separate from this feature (B-em-ai-ryukotsu-hp-gate, check C-em-ai-ryukotsu-hp-gate).
**Built offline 2026-12-09** (T-em-ai-own-state-ryukotsu) as **kind 4** with states 21-24, 61-63, 3 and 7. Decision
(coordinator 27): a move starts with his sub 0's setup copied in the engine (§4 step 2's fallback), not by marking
him an online client. The gates are -3e38 from the replace start (F-hp fix built; -3e38, not -1.0, so an
overkill hit below -1 is not clamped back). Live check owed:
C-em-ai-own-state-ryukotsu (kit em_ai_own_state_ryukotsu).

Sources: recomp `external/Harmony-of-Despair/generated/dll_ryukotsu` (.0 = recomp.0.cpp, .1 = recomp.1.cpp). [code]
unless marked. Data words are named by address (0x8BF01xxx); their values were not read except where the decode
(`DLL_Ryukotsu.md`) gives them.

## 1. Fields and his think, frame by frame (0x8BF11FF8, .0 2646-3200)
**Fields.** +17600 = the state (0..12). +17604 = the sub-state (step). +17608 = the last move, +17616 = the repeat
count (hops in form 1). +17612 = the current move (a client reads its next move from here). +17644 / +17648 = timers
(floats), +17652 = the pause length. +17640 = facing as a **float** (+1.0 right / -1.0 left; not a byte as the Count's).
+17632 = the vanish spot n (byte). +17700 = flicker on, +17701 / +17702 = "done once" latches. +17704 / +17708 =
his start point. +17688 / +17692 = the HP gates (80 % / 60 % of max HP, Init .1 2480 / 2502).

**There is no run flag and no separate decider.** Each state function returns true when done. The think then calls
the set-state itself and the next state runs from the **next** think (the set-state call at .0 3128-3135 falls
through to the presentation, not back to the switch).

1. **Authority test** (.0 2665-2702): offline, or online host with an empty queue (+17728..+17732, 12-byte records).
   The same test appears in every choice.
2. **Header** (.0 2705-2815): when dead (vt+132) and state < 11: state 11. As authority only: HP <= +17692 and
   state < 7: **state 7**; else HP <= +17688 and state < 3: **state 3**. This set-state runs **before** the switch, so
   the new state's first step runs in the same call.
3. **Switch on +17600** (table 0x8BF01D28, .0 2817-2868). Chains (state -> next when it returns true):
   0 -> 2, 2 -> 2, 3 -> 4, 4 -> 6, 6 -> 6, 7 -> 8, 8 -> 10, 10 -> 10, 11 -> 12. 1 / 5 / 9 are online waits (-> 2 / 6
   / 10 once authority). 12 is outside the table: nothing runs.
4. **Presentation** (.0 3136-3184): +17696 = 0; while +17700, part 0 flickers (vt+748, frame counter +17620 & 3);
   then 0x8BF12EA8 places an effect box by the animation. Harmless every frame.

**Set-state 0x8BF12360(r4 = N, r5 = guard)** (.1 2792-3072). No online send.
- r5 = 1 refuses a step back across a phase (state >= 3 to N < 3, >= 7 to < 7, >= 11 to < 11).
- r5 = 0, not authority, N < 11: N is remapped to the wait 1 / 5 / 9 (.1 2847-2910).
- N = 3, 7, 11, 12: +17608 = +17616 = 0 and bytes +17636..+17639 = 0 (.1 2911-2942).
- Always: +17600 = N, +17604 = 0, +17612 = 0, +17632..+17635 = 0, +17644 = +17648 = word 0x8BF01D44 (0.0
  [inferred]: the same word is his "speed 0"), +17700 = +17701 = +17702 = 0; part 0 shown, parts 1-4 hidden
  (vt+748); vt+156(1) (hurtable [inferred]; N = 12: vt+156(0) and part 0 hidden).
- The online send is 0x8BF119F0 (.0 2170-2356), called by the choices and burst starts: host only; offline nothing.

**Each form state is a loop of moves** (form 1 = 2, form 2 = 6, form 3 = 10). Sub 0 picks a move, the move runs as
sub 1..4, then a pause sub, then "true" sets the same state again (sub 0, and +17608 / +17616 kept). In sub 0:
- **authority:** faces the player, picks the move from his RNG (+17392) with the repeat rules;
- **not authority:** `+17604 = +17612` (form 1 .1 4795, form 2 .0 5040, form 3 .0 5933), the host's move.
Both then run the same setup (probe block +584..+619, turn 0x8BF12550, +17608 = +17612 = move, animation, speed).

**"Ended" and park.** The engine calls his think only while an own state runs, so no park value is needed: what the
fields hold between calls never runs. Detect the end by fields: a move ends when +17604 leaves the move's sub (it goes
to the pause sub); a burst ends when +17600 reaches the next form's state (6 / 10, sub 0, nothing of it run yet).
Left as is, the next call would pause, then re-pick a random move (sub 0, authority): the engine never makes it.

## 2. States worth exposing
**Form 1 moves (state 2, 0x8BF13138, .1 4024-5049).** Setup per move (.1 4857-5026):
- **1 walk:** anim 0, vx = +17664 x facing, vy = 0. Sub 1 (.1 4527-4618): turns at walls (+608 / +612, the exe's
  probe answers), 1 s (word 0x8BF01E88), then sub 5.
- **2 hop:** anim 1, vx = 3 (word 0x8BF01D20) x +17664 x facing, vy = +17668 (upward). Sub 2 (.1 4412-4525): walls
  flip vx; lands when airborne +67 == 0 **and vy >= 0**, then vx = vy = 0, **y = +17708**, anim 0, sub 5.
  **Needs the game's gravity** (+553 = 1) and collision: without them vy never turns and he rises until the cap.
  The landing snaps him to his start point's height: on a ledge of another height he is moved into or above it.
- **3 vanish:** anim 0, speed 0, vt+156(0) (can't be hurt), +17700 = 1 (flicker). The spot n = RNG & 7 is drawn in
  the authority branch only (.1 4761-4790). Sub 3 (.1 4308-4410): at 0.75 s (0x8BF01DA4), once: **x = 3724
  (0x8BF01CEC) + n x 62.2857 (0x8BF01DA8)**, y unchanged. At 1.5 s (0x8BF01E7C): vt+156(1), +17700 = 0, part 0
  shown, sub 5.
- **4 breath:** anim 1, speed 0. Sub 4 (.1 4096-4306): at 0.5 s (0x8BF01D4C), once: shot type 11 id 4 (vt+976 /
  vt+608) from (x + facing x 8, y - 16), effect 0x8BF17128; at 1 s anim 0, sub 5.
- Sub 5 = the pause (+17644 to +17652), speed 0, then true -> state 2 again.

**Stage x in the vanish.** 3724 is a stock-stage word. **RoomXScope already moves it** for the whole think call
(hodai_engine.cpp 2590, every mode, so an own-state call too): the spots become (his room's centre - 3976) + 3724 +
n x 62.29, i.e. the centre -252 .. +184 px. A copy in a room narrower than about 540 px gets spots inside or past
its walls; a room with an uneven floor puts him in the air (he falls) or in the floor. y is never changed.
The engine can avoid that: in the client path it writes +17632 itself, so it can pick only n whose x lies inside
the room (roomx_row) with half a body to spare, and refuse the vanish when none does.

**Burst 1 (states 3 -> 4, .0 4096-4463; helpers 0x8BF12938 .1 3194-3296, 0x8BF129E8 .1 3300-4020).**
- 3 sub 0: speed 0, **gravity off** (vt+652 = s163, r4 0), 0x8BF12938(1): +17624 = 1 piece, +17628 = 0, part 0
  hidden, vt+156(0). Sub 1: 0x8BF129E8 flies the piece parts (1..4: shown, anim 5, explosions with sound 53) until
  vt+944 says done, then shows part 0 and hides parts 1-4. Then **y = +17708**, **gravity on**, anim 2, sound 40.
  Sub 2: 1.5 s, anim 3, vt+156(1), true -> 4.
- 4: anim 3, speed 0, 1 s, true -> 6 (form 2).
- Needs parts 1-4 (his own body pieces), and him at his start height (the y snap). Leaves gravity **on**.
  Piece flight: its timer +17656 runs to word 0x8BF01E7C (1.5 s per the decode), then until the piece animation is
  done (vt+944) [length unread]. About 1.5 + 1.5 + 1 s in all, per the decode.

**Burst 2 + reform (states 7 -> 8, .1 5050-5409).**
- 7 sub 0: speed 0, 0x8BF12938(2) (2 pieces from part 1; part 0 hidden; can't be hurt). No gravity change. Sub 1:
  the piece flight, then **x, y = +17704, +17708** (his start point), anim 4, faces left, sound 40. Sub 2: 1.5 s,
  anim 5, vt+156(1), true -> 8. 8: anim 5, faces left, 1 s, true -> 10 (form 3).
- **The start point is not a stage word:** 0x8BF11E20 (.0 2360-2405, his placement method) stores his placed x / y
  there and asks for his box (+687 = 1). A copy anywhere reforms where it was placed, in its own room. The engine may
  write +17704 / +17708 = his current position before the call to make him reform in place (give them back after).

**Form 2 moves (state 6, 0x8BF13A38, .0 4467-5205).** 1 walk (anim 3, vx = +17672 x facing, 1 s, walls), 2 high
breath (anim 12), 3 low breath (anim 13): the shot at 0.25 s from (16, -34) / (16, -17), end at 1 s, anim 3; pause
sub 4. No position jumps, no gravity need beyond standing.

**Form 3 (state 10, .0 5210-6091)**: steps (0x8BF14800, 16 px jumps between the 3880 / 4170 words), slam (on Hard a
rock above the player), fan, rain (the 3710 / 4180 words). Same client path (+17612). Read only in outline here:
**not exposed** in the first build [unchecked details]. The form-3 entry itself is burst 2 (7).

**HP gates.** Besides the header, two vtable methods clamp his HP to the next gate while the state is low:
0x8BF12FE0 (.0 3886-3968; sets +17696 = 1, so it is the damage hook [inferred]) and, on clients only, 0x8BF11ED0
(.0 2533-2574). State <= 3: HP < +17688 -> HP = +17688 and **+64 (dying) = 0**; state 4..7: the same with +17692.

**F-inv: animations 5..8 can't be hurt (2026-12-09, B-em-ai-ryukotsu-form3-anim).** [code] His vt+20 method 0x8BF11ED0
(runs every frame, also in "Only my AI": only the think vt+28 is replaced) calls 0x8BF12610 (.0 3202-3280): part 0's
animation (vt+912(0)) in 5..8 -> **+66 = 1**, else 0. The exe pulls +66 into the stand-in's +545 (vt+144, pull
0x822555B8 at 0x82255E70); the hit function 0x82246DF0, with +545 set, only records the hit point and spawns a spark
(0x82228D38): no damage. No HP floor and no gate is involved (0x8BF12FE0 skips state 10). The game's form 3 (0x8BF14140
and helpers, .0 5210-6091, .1 5780-6560): stance and pause 5, step 6 (16 px steps), slam 7 -> 9 -> 10 -> 5 (a slam
right after a slam starts at 9), fan 7 -> 4 -> 8 (fires) -> 5 (4 without the 7 after a rain), rain 4 -> 8 (falls) -> 5.
So the original can be hurt in form 3 only in its slam (9, 10) and while it holds a fan or rain (4) [inferred: the
design; the anim rule is code]. The copy's form 3 (the preset's script) never changed animation and stayed on 5 (state
8's pose): unhurtable for good (GTC 4 batch 29: HP 1 -> 1 over 50+ swings on his form-3 hurt record). Fix: the preset's
form-3 states play those animations (`anim N` on part 0) for the script's own times [guessed lengths].

## 3. Replace mode at activation today
- His Init ran (it is not the think): the gates, speeds, then set-state(0, 0) (.1 2704): +17600 = 0, +17604 = 0,
  part 0 shown, 1-4 hidden, hurtable. Placement 0x8BF11E20 set +17704 / +17708 [inferred: a vtable method, runs].
- The think never runs: state 0 (the room wait, .0 3969-4094) is pending but harmless; +17698 stays 0. Nothing like
  the Count's room measure is needed.
- The replace start turns gravity on for him (`gravity(base_box() ? 1 : 0)`, base box 687) when collision is on.
- **F-hp [inferred, unchecked in game]:** with +17600 = 0 (<= 3), 0x8BF12FE0 keeps his HP at 80 % and clears +64.
  If it runs as his damage hook in "Only my AI", today's copies can't be brought below 80 % and can't die; the preset
  copy (burst2 at <= 80, burst3 at <= 60) would stop in form 2. Owed: a live check; if confirmed, a B- row. Fix:
  write +17688 = +17692 = -1.0 at the replace start (only the header and these two clamps read them: grep).
- **Sync before the first think call** (all writes, no set-state call: his set-state is image-relative and remaps
  N for clients): the gates blanked (above, or saved / -1.0 / given back around each call), the fields of §4.

## 4. Safety and the engine data spec (HODAI_OWN_STATE kind 4)
Numbering for `own state N`: **10 x state + move** for a move, the state itself for a burst. COLUMN = vanish spot.

| N | What | Allowed when | Gravity | Cap | Verdict |
|---|---|---|---|---|---|
| 21 | walk | phase 1, collision on | as is | 120 | safe |
| 22 | hop | phase 1, collision on, +67 == 0, abs(y - +17708) <= 8 | on, given back | 300 | safe with conditions |
| 23 | vanish | phase 1, a valid spot in the room | as is | 120 | safe once the engine picks n |
| 24 | breath | phase 1 | as is | 120 | safe |
| 3 | burst 1 -> form 2 | phase 1, parts 1-4, abs(y - +17708) <= 8 | saved, given back | 600 | safe with conditions |
| 61-63 | form 2 walk / breaths | phase 2 | as is | 120 | safe |
| 7 | burst 2 + reform -> form 3 | phase 1 or 2, parts 1-2 | as is | 600 | safe |
| 0, 1, 5, 9, 11, 12, 4, 8 | wait, online waits, death, tails | never | | | not exposed |
| 101-104 | form 3 moves | | | | held back (outline read only) |

Phase = +17600 as left by the last own state (0 / 2: form 1, 6: form 2, 10: form 3).

**Start (one think):**
1. Refuse: dying, one running, not allowed (table).
2. Moves (21-24, 61-63): +17600 = 2 or 6, +17604 = 0, **+17612 = move**, +17644 = +17648 = 0.0, +17700 = +17701 =
   +17702 = 0, +17640 = +1.0 / -1.0 toward the player, for 23 **+17632 = n** (COLUMN, else a random valid n).
   **For the first call only** set +17418 = 1 and +17416 = 0 (a client), so sub 0 takes the move from +17612 and runs
   his own setup (animation, speed, turn, probes, hurtable, flicker) and sends nothing; give both back right after.
   Fallback if that is refused in review: do sub 0's setup in the engine (the stores of §2 plus s199 anim, his turn
   0x8BF12550 via the TURN entry, vt+156) and write +17604 = move.
3. Bursts (3, 7): +17600 = N, +17604 = 0, +17612 = 0, the timers and latches as in 2, +17608 = +17616 = 0.
4. Both: part 0 shown, parts 1-4 hidden, vt+156(1) (what his set-state does); 22 and 3: save +553; 22: gravity on.

**Each frame:** gates blanked for the call (if not blanked for good), HODAI_THINK_IMP inside RoomXScope (already
so), the AI waiting (`own_running`), no h.apply / probes / start-hidden show (as for the Count).

**Stop:** moves: +17604 != the move's sub (form 1: walk 1, hop 2, vanish 3, breath 4; form 2: walk 1, breaths 2 /
3) or +17600 changed. Bursts: +17600 not in {3, 4} (resp. {7, 8}); the normal end is 6 (resp. 10). Or the cap.

**own_end:** speed (0, vy) (walk), (0, 0) if forced or 22; e.side from the sign of +17640; gravity back (22, 3);
forced: vt+156(1), +17700 = 0, part 0 shown, parts 1-4 hidden. Leave +17600 as the new phase.

## 5. Recommendation
**Build it** as kind 4 with states 21, 22, 23, 24, 3, 61, 62, 63 and 7. It fixes most of `not_expressible`: his real
fire breaths (shot 11/4), the real vanish with its spots and invulnerability, the real bursts with pieces, sounds and
invulnerability, and the reform. Settle F-hp first (live check), since it decides whether the gates are blanked at
the start or only around calls. Preset: keep the script's choices (it already copies his weights and repeat rules)
and replace each move's body with its own state, falling back to the script copy when refused: choose1 -> 21-24,
burst2 -> 3, choose2 -> 61-63, burst3 -> 7, form 3 stays the script's.
**Live checks owed:** F-hp; the client-path first call (offline and as online host); vanish spots in a narrow room;
the hop landing on his start height; bursts with a clone's parts 1-4.
