# The Thunder Demon (`thdm`): what "Only my AI" (mode 2) needs (read 2026-12-08)

Offline read for T-em-ai-exe-replace-more (TU2 image, `tools/ppc.py`). [seen] unless marked [inferred] or [not read].
Its own AI: thdm.md. Mode 2 replaces its think (vt+0x70); the activation (vt+0x68), vt+0x6C and the touch box vt+0x9C
still run, and its own think runs while it dies. The Sea Demon (sedm_MODE2.md) and the Fire Demon (frdm) share this
layout and most of these functions.

## Vtable 0x821E5238

vt+0x8 0x8235ED88 setup (its tail 0x8235EFB0 sets the hover time +0xF3D0 = 3.0, 1.5 on Hard: thdm.md's "activation
0x8235EFB0" is that tail), **vt+0x68 0x8235EFF8 activation** (the base update calls it at 0x82240E10; kTurn's
0x8235F2B0 lies in it), vt+0x4C 0x82360488 placement (shared: byte +0xF3A4 = (r4 != 0)), vt+0x6C 0x8235F470, vt+0x70
0x8235F9F0 think, vt+0x9C 0x8235FE98 touch box, vt+0x58 0x8235FE38 death.

## The body is a jointed part object

Part at +0xF3A8 (a jointed model; the setup makes it): visible byte part+0x14, position part+0x18/+0x1C (ints) and
+0x3C/+0x40 (floats), its animation as a request (part+0x6C anim, +0x70..+0x78, +0x10 |= 4) applied only by
`sub_823CEEA0(part, dt)`. Beside it the sprite +260[0] (anims 0 / 1) and +244[0], [1] (hidden effects). The proxy's
turn writes both (EXTRA_DM_PART).

## Draw path (read 2026-12-09)

vt+0x24 0x8231D0E8 (frdm's, shared; sedm's 0x8234E5B8 is the same code with its flag at +0xF468) replaces the base
draw 0x82241BA0 (which would draw every +244 and +260 sprite). Nothing when the part is null, part+8 != 3 (not loaded)
or `sub_82242798` answers true (a sprite still loading [inferred]). Flag byte +0xF464 clear: +260[0] through its vt+0xC
(drawn only while its visible byte +0xC is set), then **the part through `sub_823D01A0` only while part+0x14 != 0**
(0x8231D2A8). Flag set: only +244[0] as a white quad faded by +0xF3BC; it is set only in the second death stage
0x82362420 (0x82362530): the death fade. No test of +0xF3A4 or of the joint alpha. **Both +260[0] and the part are
on screen**; part+0x14 is the part's only visibility switch (its own code never reads it; only the constructor writes
1, 0x823CED1C). The setup loads +260[0] from `p_thdm00.opd` (base init 0x82240B88 -> `sub_82242170`) and the part from
`thdm00/j_thdm.jnt2`, on the same atlas. What +260[0]'s anims 0 / 1 look like beside the 15-joint body: [not read;
the live check's shots show it].

## After the activation alone

- +260[0] anim 0 looped (start time +0xF3DC, which nothing writes [inferred: 0]), +244[0], [1] hidden, the part and
  +260[0] placed once at its position, its turn `sub_8234EEB8` with +120.
- With placement byte +0xF3A4 set: +260[0] hidden and part+0x14 = 0 (0x8235F140..0x8235F178).
- No alpha, collision (kNoCollision), gravity or handler store; the handler +0xF430 is the start 0x82360638 (setup).
- So: **shown** (placement flag clear) or **hidden** (set), but its part never animates and never follows it.

## Its think 0x8235F9F0, in order [seen]

1. part null -> return (0x8235FA10); +0x1D2 set -> vt+0x58 (0x8235FA1C..0x8235FA34).
2. Unless the handler is one of the start / wait / appear handlers (0x82360638, 0x823608F0, 0x82360A50, 0x82360B58)
   or +0x1D2: a target check on +0xF3E0 (`sub_8245CD58`) that may write a new handler and +0x80 (0x8235FA68..FB20).
3. **Placement** (0x8235FB24..0x8235FC58; `sub_824D3CB8` is a 2-D add): P = +0x58 + (0, -40) (0x82921310) +
   +0xF3D4; part+0x18/+0x1C = int(P + 0.5) (0.5 at 0x821F88C0, fctiwz), part+0x3C/+0x40 = those ints as floats. Then
   +260[0]'s vt+0x38 with +0xF3D4 + (0, -5) (0x82921300) + (0, -40): a local offset (0, -45) plus the bob. frdm
   (0x829209B4 / 0x829209A4) and sedm (0x829210F8 / 0x829210E8) hold the same values. The bob +0xF3D4 / +0xF3D8 is
   written by each state's tail (frdm `sub_8231FA70`), which mode 2 does not run: it keeps its start value.
4. `sub_82360348(obj)` (0x8235FC60): the touch latch +0xF3E9 (below). Its only callers are the three thinks (frdm
   0x8231CF50, sedm 0x8234E420, here).
5. The handler +0xF430(obj, dt) (0x8235FC68..0x8235FC74).
6. `sub_823CEEA0(part, dt)` (0x8235FC80): the part's animation step, **only here** (vt+0x10 calls it only while the
   part is still loading).
7. v += +0xF3C4 * dt, |v| clamped to +0xF3CC (0x8235FC84..0x8235FDE8).

## Animations

Sprite +260[0] (loop 1, force 0): anim 0 at 0x8235F068 (activation) and 0x82360EA8 (hover), anim 1 at 0x82361800
(dive) and 0x82362344 (death). Part animations (its real poses): 0 hover, 1 climb, 2 strike, 3 wind-up, 4 dive, 6
death, 7-10 the strike's steps (frdm's numbering). `anim N` on +260[0] alone would not move the part.

### Part requests (read 2026-12-09)

Every handler writes its request inline once, on entry (guarded by the entered byte +0xF434, which it clears): part+0x6C
= anim, +0x70 = 0 (start key), +0x74 = 2 (loop) or 0 (hold the last key), byte +0x78 = 0 (no snap), then part+0x10
|= 4 (pending) and part+0x48 &= ~0xE (clear its key / wrap / end flags). No helper, never every frame. Example: dive
0x82361770 at 0x823617D0..0x823617F4 (4, 0, 0, 0). The constructor's request (0, 0, 2, 1) at 0x8235EF0C snaps to
key 0. Handler table (thdm; sedm in sedm_MODE2.md):

| handler | role | anim, +0x74 | handler | role | anim, +0x74 |
|---|---|---|---|---|---|
| 0x82360638 | start (part+0x38 = 5) | none | 0x82361770 | dive (+260[0] anim 1) | 4, 0 |
| 0x823607E8 | decide | none | 0x82361A60 | close in | 2, 2 |
| 0x823608F0 | wait A | 0, 2 | 0x82361D00 | strike step | 7, 0 |
| 0x82360A50 | wait B | none | 0x82361E60 | strike step | 8, 2 |
| 0x82360B58 | appear | 0, 2 (+0x78 unwritten) | 0x82361FC0 | strike step | 9, 0 |
| 0x82360DF8 | hover (+260[0] anim 0) | 0, 2 | 0x82362148 | strike step | 10, 0 |
| 0x82361098 | climb | 1, 2 | 0x823622A0 | death (+260[0] anim 1) | 6, 2 |
| 0x823613D8 | brake | none | 0x82362420 | second death stage (fade) | 6, 2 |
| 0x82361510 | wind-up | 3, 0 | | | |

`sub_823CEEA0(part, dt)` (after `sub_823CFA28`, only with part+8 == 3): bit 4 of +0x10 set -> `sub_823D13F8(part,
+0x6C, +0x74, +0x70, +0x78)` applies it (anim id checked against the part's count; +0x54 = anim, +0x58 = key, +0x64 =
0.0) and clears bits 4 and 2; then the step `sub_823D0E48`: time += dt * part+0x60 (speed), key length a byte in the
key record; +0x48 bit 8 key advanced, 4 wrapped, 2 ended (no loop). No handler reads these back (they end on timers
and positions). part+0x38 is the part's draw layer (3 from its constructor, 5 from the start handler).

## Touch damage (corrected 2026-12-09)

vt+0x9C 0x8235FE98 returns while the part is not loaded (+8 != 3), `sub_82242798` answers true, it is dying, or the
handler is wait B 0x82360A50. Else each frame: the joint-handle list +0xF3AC cleared (`sub_824F6238`), +0x1C4 and
+0xF3EC = -1; **the body box** (type 0x40000000, at part+0x3C, `sub_823C4C40`) -> +0xF3EC. **Latch +0xF3E9 clear:** a
type 0x40000008 box with damage 0 -> +0x1C4. **Latch set:** every second joint (start index +0xF3E4, flipped each
frame; count part->+0x8C->+0x29; point `sub_823CF090(part, i, &p)`) gets a box type 0x40000009 (0x40000008 during
appear) with damage int(+0xA8) and f1 = +0x208, its handle pushed onto the list (`sub_82268290`). So the latch is what
arms its touch damage. **In mode 2 (latch never set): a hurt box and a 0-damage box, no touch damage** [inferred: a
0-damage box does not hurt].

### The latch `sub_82360348(obj)` (read 2026-12-09)

Returns while dying (+0x1D2). Latch set and the list's count +0xF3B4 != 0: for each list handle (head +0xF3B0, node+8,
-1 skipped) `sub_823C4E00(&out, h, 1)`; any hit -> return, the latch stays. Else, +0xF3EC == -1 -> return (unchanged);
else latch = (`sub_823C4E00(&out, +0xF3EC, 0x40000003)` != 0). It writes only +0xF3E9. `sub_823C4E00` resolves the
handle in the stage (*0x8291D918) and runs the overlap query `sub_823C5098(stage, out, shape, mask, 0)` over the
registered shape lists (persistent, per layer). The mask is matched against the other shape's type (low bits 1 / 2 ->
type family 0x80000000, 4 / 8 / 0x40 / 0x80 -> 0x40000000, 0x10 / 0x20 -> 0); it answers 1 on the first hit. **Mask
bit 0x40000000 skips the hit callbacks**; without it (the list query, mask 1) a hit calls the owners' vt+0x28 (r4 1,
then 2; 0x823C5430..0x823C54EC; what they do: [not read]). Meaning [inferred]: armed when its body box touches a
family-0x80000000 shape (the players'), held while a joint box still does. Calling it from a mode-2 think does exactly
what its think does at that point, callbacks included.

## vt+0x6C 0x8235F470

Effects only on +0xF45C / +0xF45D (set by its strike handlers); every frame it writes +0xF37C and turns a hit record
into a handler change (+0xF430 etc.). Harmless in mode 2; a hit writes handler fields nobody runs.

## Its own appear (start-hidden)

The start handler 0x82360638: part+0x38 = 5, vt+0xB0(5), +0xF3B8 = the room at its position, then wait B 0x82360A50
(+0xF3A4 set: hidden) or wait A 0x823608F0 (shows part and body). Wake: target within 150 px in x and y and the same
room or a stage line test. Decide 0x823607E8 -> appear 0x82360B58 (only with +0xF3A4 and +0xF3E8 == 0): sound 213,
part and body shown, alpha = timer * 0.5 * 255 over 2 s on the part's 15 joint colours and the body's colour, sparks
every 0.04 s, then hover.

## Blockers (in order of size)

1. The part: positions (step 3), its animation step (6) and its touch latch (4) run only in its think.
2. `anim N`: its poses are part animation requests, not +260[0] animations.
3. Placement flag +0xF3A4: hidden until its appear handler, which mode 2 never runs.

## Build (needs engine code: hodai_exe.h, the engine lock) - plan 2026-12-09

One flag for the three classes (ClassInfo `dm_sync`, set from a kReplace / tool flag as axe_sync and maze_sync are),
one `ExeHost::dm_sync(dt)`. Nothing at all unless the proxy's word check passed (as Services::sync_ok): the think slot
vt+0x70 (frdm 0x8231CCE0, thdm 0x8235F9F0, sedm 0x8234E1B0), the two `bl` words in it (frdm 0x8231CF50 / 0x8231CF70,
sedm 0x8234E420 / 0x8234E440, thdm 0x8235FC60 / 0x8235FC80: `bl sub_82360348`, `bl sub_823CEEA0`) and the four
placement constants (the six addresses in step 3 hold (0, -40) and (0, -5)).

1. **dm_sync**, after every mode-2 think (where axe_sync runs), in its think's order:
   a. **placement** (step 3) copied: part = obj+0xF3A8 (non-null, part+8 == 3, bytes to +0x44 readable: kDmPartRead
      0x2C grows to 0x44); P = position + (0, -40) + +0xF3D4; part+0x18/+0x1C = int(P + 0.5), +0x3C/+0x40 = float of
      those ints; +260[0] offset (0, -45) + +0xF3D4 through its vt+0x38 only when offset_sprite() checks it as
      kFnSprOffBox (else skipped). The bob stays at its start value (its tails are not run) [accepted].
   b. **latch**: `sub_82360348(obj)` (r3 only), only while the part is shown (part+0x14 != 0): it arms its own joint
      touch boxes as its think does; hidden or held, no damage.
   c. **part step**: `sub_823CEEA0(part, dt)` (r3 part, f1 the think's dt): applies a pending request and animates.
   Velocity and facing stay the engine's (its acceleration +0xF3C4 / cap +0xF3CC unused). Not "park the handler and run
   its think": step 2 can rewrite the handler and step 7 caps the AI's speed.
2. **`anim N`** on a dm class = a part request, as its handlers write it: N below the part's anim count (the count
   `sub_823D13F8` tests: [read the exact field when built], else refused), part+0x6C = N, +0x70 = 0, +0x74 = 2 when the
   AI asks a loop (default: the class's own choice: 2 for 0, 1, 2, 6, 8; 0 for 3, 4, 7, 9, 10), byte +0x78 = 0,
   +0x10 |= 4, +0x48 &= ~0xE; applied by dm_sync's part step the same frame. Beside it +260[0] as its handlers do: anim
   1 for N 4 (dive) and 6 (death), anim 0 for N 0 (hover), unchanged otherwise (loop 1, force 0). `anim` numbers in the
   AI = the part's numbers (0 hover, 1 climb, 2 close in, 3 wind-up, 4 dive, 6 death, 7-10 strike steps).
3. **Hidden start** (placement flag +0xF3A4 set: +260[0] hidden and part+0x14 = 0 by the activation): `show_at_start` +
   kHiddenStart with show0 plus, for a dm class, part+0x14 = 1 (its appear's stores 0x82360C10; the 2 s alpha fade and
   sound 213 are left out). Flag clear: already shown (its wait A's state). Note: in mode 2 the handler stays the start
   0x82360638, so vt+0x9C registers its hurt box even while hidden or held (its guard parks only on wait B) [inferred
   harmless: dm_sync's latch is off until shown].
4. kReplace rows `{"thdm", ...}`, `{"sedm", ...}`, `{"frdm", ...}`: show_at_start, the dm_sync flag, +260[0] loops
   {1, 1}. frdm (vtable 0x821E4188, think 0x8231CCE0, touch box 0x8231D330, part request numbers in frdm.md) shares
   steps 1-3; its touch box and handler table were not read [check when built: same layout expected].
5. Live check (folded into a Game-sense autoplay run): each class shown at start, part follows the body while the AI
   moves it, `anim 4` / `anim 0` pose the part, touch damage only after contact, its own death runs. Unknown offline:
   what +260[0] shows beside the part; whether `sub_82242798` blocks the draw for long after spawn.
