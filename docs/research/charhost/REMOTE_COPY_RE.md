# Remote player copies: what runs, what the sync owns, where strikes land (R8), 2026-12-06

**Status:** R8 answered from the exe's code (reserve 59, coordinator 15, `T-api-remote-mirror-re`; Opus; static only,
no game run). The one live measurement left is `C-online-remote-mirror-rate` (TEST_STATUS_INDEX). Sources: the
generated exe code `recomps/wrexxial/HarmonyRecomp/generated/default/harmonyrecomp_recomp.N.cpp`. Labels: **[code]**
read in the listing, **[inferred]** follows from code but was not traced to the end.

A remote copy is the player object a machine keeps for another machine's player: `player+2352` (0x930) = 2. The
local player has 1 (`LOCAL_COOP.md`). The ctrl copies it to ctrl+556 (`SIMON_TEMPLATE_RE.md` §2.2 entry 6).

## (a) Does a remote copy's module update run, and with what input?

**Yes, in most frames, with no buttons. The network records are applied first, in the same update.** [code] The
exceptions are ride/hold mode (+2380 ≥ 2) and +2932 == 1 (step 3).

The per-frame player update `824470B8` (recomp.20:27932; called through the player vtable, no direct `bl` caller) runs for every player, local and remote. In order:

1. Early exits that apply to both kinds: no character object (+2340), `+2321 == 0`, `82448100`, and a global pause
   test (`[0x8291D9C8]+8` bit 0, `[0x8291D9D0]+72`).
2. **`82463A68(player)`, the packet drain** (recomp.21:27851). It returns at once when `+2352 == 1` (or no queue, +2776 == 0), so it only
   acts on remote copies. Under the queue lock (+2776, `82872DFC`/`82872DEC`) it replays **every queued packet, in
   arrival order**, through `824626F0(player, packet, 1)`, frees each (`825FC588`) and empties the queue
   (+2764..+2768). Then, when `+2384` is set, it calls `82463EF8`.
3. Two skips that apply to remote copies too (recomp.20:28024-28066): when **+2380 ≥ 2** (ride/hold; PAMA's 0x4
   bit sets it to 3 on a remote copy) it calls the +2452 callback and leaves the function, so nothing below runs;
   when **+2932 == 1** it jumps past the `82447D40` call. PAMA is still applied in those frames (step 2 ran).
   Then some bookkeeping (`8244DB98`, `8244B018`, `82448A58`). Only for `+2352 == 1`: a timer at +2500 driven through
   the character's vt+452 (local only).
4. **`82447D40(player)`, the entity update, for every player** outside those two cases (no `+2352` test skips it;
   the local and remote branches join at `loc_82447354`). `82447D40` calls the module's update, ctrl entry 3
   (`SIMON_TEMPLATE_RE.md` R1/R8, §5.1). So the current state's update runs on the remote copy each frame.
5. After it, `+2352 == 1` alone sets +2948 bit 4 and posts event 7 (`82227480`).

**Input.** The input builder `824495E8` (called from the other per-frame update, `82446AD8` at recomp.20:27001)
only builds buttons when `+2352 == 1` and `+2380 == 1` (`LOCAL_COOP.md`). A remote copy's buttons are never
filled. The module's states read buttons only behind `ctrl+556 == 1` (Simon: every native button use, §5;
Charlotte's dive kick, `CHARLOTTE_DIVE_KICK.md`). So a remote copy's state update runs its timers, motion and
non-input transitions, and takes nothing from the pad.

**Packets in.** The net thread parses a player record in `82440108` and queues it with `824638F8`, which also
skips local players (`+2352 == 1` → return) and drops a whole packet when 10 are already waiting
(`ONLINE_SYNC_AND_DESYNC.md` R6). The order of `82446AD8` and `824470B8` within one frame (both vtable calls) was
not traced; nothing below depends on it.

**What this means for script handlers on a remote copy [inferred from the above]:**
- a state's `update` runs every frame except while +2380 ≥ 2 (ride/hold) or +2932 == 1;
- `enter` / `exit` run when PAMA's setState (below) changes the state, and also on any non-input transition the
  copy's own update makes (end of an animation, landing), which the owner's next PAMA then confirms or overrides;
- anything driven by buttons (`input`, input-gated transitions, attack requests) does not run there.

## (c) Which states the game's sync owns

The replay `824626F0` (recomp.21:24944) applies each PA* record into the remote copy. PAMA's state part
(`loc_82463648` to the end, from 0x82463648) [code]:

| Record field | What the replay does with it |
| --- | --- |
| +4, +8 (f32) | position: player +2260/+2264 (with the body offset +2848 − +2800 for riders), copied to +2268/+2272, then char vt+52 (set position) |
| +12, +16 (f32) | char vt+56, applied only when the state is applied (below) [inferred: speed] |
| +24 (f32) | char vt+76; vt+72 gets the frame time |
| +28 bit 31 | char vt+60 (facing) |
| +28 bits 23-30 | **state id** (8 bits) |
| +28 bits 15-22 | **state arg** (8 bits) |
| +28 bit 2 (0x4) | ride/hold mode: sets +2380 = 3 and calls `82464870` |
| +88, +92 (f32) | char vt+1028 |

The state is applied as: when the character's current state (char vt+960) differs from the record's id, call
**setState, char vt+344(id, arg)**. Then, unless the id is 26-28, char vt+532(0); unless it is 30, and when a
flag of the replay is set (r22, not traced), char vt+320(2, 0). When +2384 is set the state is taken only if the id is 31.

Other fields the same replay writes (record types other than the state part; layout not mapped here): the
equipment/attack word +2476 (BEHAVIOUR_API_SPEC, noted at 4421), +2312/+2316, +2364/+2365, +2368/+2372,
+2400..+2408, +2644..+2652, +2656/+2660, +2664, +2672, +2684, +2728/+2736, +2748..+2756, +2800, +2948; recovery
through `8244E268` (HP/MP, PARC); souls through `824504F0` (`ITEM_EVENTS_RE.md`); PASH spawn events through
`8244CA98` (`RESEARCH_BEHAVIOUR_FACTS.md` Q3).

**So the sync owns:** the state id and its 8-bit arg, facing, position, the +2476 word, HP/MP changes, and spawn
events. It does **not** carry the time in state (ctrl+568), the animation rate (ctrl+12) or the sprite frame
(`ATTACK_SPEED_RE.md` §4): each copy animates from its own enter. A script state that multiplexes onto a template
state is seen remotely only as that template state id (`CHARACTER_HOST_DESIGN.md`, CH-3: the engine's state record
carries the rest).

## (d) How strikes stay on the owner's machine

A remote copy runs its state update, so its attack boxes exist on every machine. What makes them harmless there is
the attacker-local gate **`8224E700(handle)`** (recomp.1:44141) that the enemy hit path `82246DF0` calls before
taking HP [code]:

- It resolves the handle through the entity table (`[0x8291D9F0]+172`, 16-byte entries).
- If the entity's flags (+8) have 0x2 (a player), it answers `player+2352 == 1`.
- Else, if they have 0x20 or 0x8 (a shot or child object [inferred]), it resolves the owner handle at +164 and answers
  `owner+2352 == 1`.
- Anything else answers 0.

So a hit takes enemy HP only on the machine whose own player (or that player's shot) made it. On every other
machine the remote copy's hit only marks the enemy (`RESEARCH_BEHAVIOUR_FACTS.md` Q2). The owner sends the damage
as a type-3 message, and the receivers take it off HP (`ONLINE_SYNC_AND_DESYNC.md` §1.3). Damage to players is
decided on the hurt player's own machine (PADM records, same table). Attack requests themselves are input-gated
(ctrl+556 == 1), so a remote copy never starts an attack on its own; it enters attack states only through PAMA.

## What this settles for the mirror design

- A built-in mirror does not need to run the owner's input on remote copies: the game already runs their state
  updates and enters the owner's states. A mirror only has to carry what PAMA does not (a script state's id and
  data, the time in state, a speed modifier) and has to be paced against the 10-packet queue.
- Strikes on remote copies need nothing new: the `8224E700` gate keeps HP changes on the owner for exe hit paths.
  A script strike that does its own damage must keep the same rule (owner-only), which `hod.strike` already does
  (nil on remote copies).
- Open, live only: whether a 60/s stream of state data survives two real machines (`C-online-remote-mirror-rate`).
