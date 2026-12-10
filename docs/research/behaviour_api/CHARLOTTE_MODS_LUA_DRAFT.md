# Charlotte's mods on the behaviour API (drafts, plan session, 2026-11-25)

> **HISTORY (retired 2026-12-07, T-charmods-lua-draft-retire).** This is the 2026-11-25 plan draft (spec v0.18). Superseded by the shipped
> Charlotte scripts (commit 41a2727f) and the v0.21 script-free form; sections 1 and 3 no longer match them. Read the shipped scripts and
> CVHDMODS_START_HERE.md instead. Sections 5.x stay as the record of the jump-kick investigation.

Spec: BEHAVIOUR_API_SPEC.md v0.18. These replace tools/modloader/mods/charlotte-triple-jump.hodmod (x86 code rewrites)
and charlotte-jump-kick.hodmod (guest table writes) once the engine exists; until then the current mods ship as they
are. Facts: docs/research/CHARLOTTE_TRIPLE_JUMP_WATER.md, CHARLOTTE_DIVE_KICK.md (repo).

## 1. Triple jump (Lua + JSON)

What the game does: TryDoubleJump (`sub_831CB278`) allows an air jump when the air-jump byte (ctrl+0x256) is 0 or
she's in water (ctrl+0x2D4); the double jump's enter (state 12) stores `inWater ? 0 : 1`; landing, a new jump and the
kick's bounce store 0. Today's mod rewrites three spots of her x86 so the byte is a count and the check is "below 2".

Manifest parts:
```json
"needs": ["behaviour"],
"behaviour": {"scripts": [{"id": "triple-jump", "lua": "files/behaviour/triple_jump.lua"}]}
```

`files/behaviour/triple_jump.lua` (v0.19: the check answers the **condition** inside TryDoubleJump, so the game
stores state 12 itself with its own timing):
```lua
local BASE = "dllCharlotte.dll"
local MAX_AIR = 2          -- air jumps per time in the air

-- 1. The test inside TryDoubleJump: the game says yes with none used (or in water); we also say yes below MAX_AIR.
hod.check{base = BASE, name = "double_jump_allowed", miss = "native", answer = function(p, native)
  if native then return true end
  return (not p.in_water) and p.air_jumps < MAX_AIR
end}

-- 2. The count, around the game's own enter of state 12 (which stores 0 in water, else 1).
hod.on("state_enter", function(p) hod.vars(p).before = p.air_jumps end,
       {base = BASE, state = 12, after_native = false, miss = "native"})
hod.on("state_enter", function(p)
  if p.air_jumps ~= 0 then p.air_jumps = math.min((hod.vars(p).before or 0) + 1, MAX_AIR) end
end, {base = BASE, state = 12, after_native = true, miss = "native"})
```
Same behaviour as v3, including the water fix (in water the game stores 0 and the script keeps it, so both jumps
return after leaving water). Landing/kick bounce resets stay native. One difference: v3's count can reach 3 if the
water flag flips between the test and the enter (harmless: "below 2" still refuses); the script caps it at 2.

## 2. Jump kick (JSON only, no script)

Today: three guest writes (ctrl vt+0x258 -> her shared `return 1`; actions 45/46 -> the recipe's new animations) and
the `opd-append` recipe for p_tpf.opd (unchanged: it is already data).

```json
"needs": ["behaviour", "file-overlay", "sprite-edit"], "online": "same-set",
"options": [ ...the same "frames" option as v3: new / slide... ],
"overlays": [ ...the same "frames" recipe overlay as v3... ],
"behaviour": {
  "checks":  [{"base": "dllCharlotte.dll", "name": "can_jump_kick", "answer": true, "miss": "native"}],
  "motions": [{"base": "dllCharlotte.dll", "action": 45, "expect": 30,
               "anim": {"frames=new": {"overlay": "frames", "new_anim": 0}, "frames=slide": 16}},
              {"base": "dllCharlotte.dll", "action": 46, "expect": 29,
               "anim": {"frames=new": {"overlay": "frames", "new_anim": 1}, "frames=slide": 16}}]
}
```
`can_jump_kick` is a `slot` entry: the constant answer is the same checked write v3 makes (her own vtable word
0x831B30F8: expect 0x831C5560, her shared `return 0`, write 0x831C5118, her shared `return 1`; the shared functions
are never edited). The motions go to each player's own copy of the table (player+116), for base-game Charlotte only.

## 3. Catalogue entries to add (data, HoD Tools)

| Base module | Entry | Kind | Where (Wrexxial v0.6.0) |
| --- | --- | --- | --- |
| dllCharlotte.dll | `double_jump_allowed` | condition (inside `sub_831CB278`) | host x86 rva 0x4CA8F / 0x4CAAC (AOB per build) |
| dllCharlotte.dll | `can_jump_kick` | slot | word 0x831B30F8 (vtable 0x831B2EA0 + 0x258): 0x831C5560 -> 0x831C5118 |
| dllCharlotte.dll | state 12 enter | state hook | `sub_831CCE90` |
| dllCharlotte.dll | `air_jumps` | field u8, writable 0-3 | ctrl+0x256 |
| dllCharlotte.dll | `in_water` | field u8, read-only | ctrl+0x2D4 |
| dllCharlotte.dll | actions table | table | rva 0x2390 (inferred), 8-byte entries (45/46 at 0x24F8/0x2500); per-player copy at player+116 |

## 4. Tests (when the engine exists; game runs only with the user's OK)
- Side by side with the v3 mods on zz_test_triple_water.json: two air jumps on land; in water as the base game; both
  jumps again after leaving water (the v2 bug must not return).
- Jump kick: Down+Jump after a double jump, both directions, the bounce gives the double jump back; with the triple
  jump on too (played by the user with the current mods; see section 5).

## 5. Known issue (user, 2026-11-25)
"Charlotte's dive kick had some funny input buffering issues, especially when used with triple jump mod." No further
information. To check in the side-by-side tests: Down+Jump timing after each air jump, a Jump pressed during the kick
or its bounce, and whether a buffered press starts a second air jump instead of the kick (or the reverse).

### 5.1 Reviewer's reading of her code (v0.18 round 1, high; causes are guesses)
- [code] Each air-state update tries an air action only when no state change is pending (ctrl+580 = 0), she's local
  (ctrl+556 = 1), not attacking (ctrl+608 = 6) and Jump is pressed this frame (input+4 bit 0x10); it tries TryJumpKick
  (`sub_831CB1C0`: vt+0x258 yes, ctrl+598 != 0, Down = input+0 bit 0x08, not in water, vt+0xA8 no) **before**
  TryDoubleJump. Her module keeps no press buffer; state 11 (the jump the bounce enters) tries neither.
- Likeliest cause with the triple jump (guess): at count 1 a Jump with any Down bit becomes a dive instead of the second
  air jump (the kick wins; a stick slightly down-forward may set Down). In the base game they never compete. v3 and the
  drafts both keep this order.
- Other candidates: presses dropped while a state change is pending, during an attack, or in state 11 after a bounce
  (base-game behaviour that reads as eaten inputs); unverified: one press seen on two updates (double jump, then kick or
  third jump).
- Draft risks: a late count update (an extra air jump) or a missed check falling back to native (a lost second jump);
  an `override_during(air_jumps=0)` wider than the TryDoubleJump call would block every kick.
- Tests (ViGEm pad, frame-exact presses, 2 ms reads of +576/+580/+598/+608/+724 and input+0/+4), each with v3, the
  drafts and both off: one press = at most one air action; Down+Jump at counts 0/1/2 and Jump alone at 1; stick angles
  near down-forward; presses during a pending change, an attack, and state 11 after a bounce; both mods on together.

### 5.2 User's correction (2026-11-25)
"Usually the opposite, she tends to triple jump more than she wants to dive kick, not sure if there is a race on the
input or not." So the symptom is: Down+Jump meant as a kick gives the extra air jump.
- Likeliest reading (guess): TryJumpKick refuses on that frame (most likely Down not seen yet: the held word input+0
  lagging the press word input+4 when Down and Jump go down on the same or adjacent frames; or vt+0xA8 / water), and
  TryDoubleJump runs next. In the base game a refused kick at count 1 does nothing (the double jump is used up, so the
  miss is silent and the player presses again); with the triple jump the same miss becomes a visible third jump.
  The triple jump turns an old, silent miss into a wrong action.
- Possible mod-side fix (the mod's choice, data or script, not engine): the triple jump refuses its extra air jump
  while Down is held or was held within the last few frames (e.g. 3), so the kick gets the press; needs the input
  history read (`hod.input` held words for recent ticks). To decide with the user after the tests confirm the cause.
- Test to add: Down and Jump pressed on the same frame, Down 1-3 frames before Jump, and Down 1 frame after; log
  input+0/+4 each update to see whether Down lags.

### 5.3 When (user, 2026-11-25)
"This doesnt need to be solved now, we can do it when we can test LUA/WASM mods. Only reason think about this now is
to make sure we have the calls needed to fix or find the issue." The calls are in spec v0.19: `hod.input.history`,
`hod.trace`, and the `jump_kick_allowed` condition entry (catalogue row: inside TryJumpKick `sub_831CB1C0`, spot to
find per build).

### 5.4 Likely cause found in the runtime (v0.18 round 1, max reviewer; read in code, NOT tested in game)
`recomps/wrexxial/rexglue-sdk/src/input/sdl/sdl_input_driver.cpp`: each SDL pad event is applied on its own and the
whole pad state is pushed into a history of up to 8 entries (lines 444-479); `GetState` hands the game the **oldest**
entry per read (203-221; its comment: so "a quick motion keeps every direction it passed through"; entries older
than 100 ms dropped). So when Jump and Down change between two reads (or arrive as two events), the game sees Jump
pressed without Down on one read and Down on the next: the kick is refused, the air-jump test runs, and with the triple
jump at count 1 she jumps; the next read has Down but the press is gone (her module keeps none). Without the triple
jump the same split does nothing, which is why it shows mainly with both mods. Guess: SDL sends A before D-pad Down
for a simultaneous press. The base game should split the same way (Soma's kick, her slide).
The runtime is not ours to change; a fix, when we test, is `hod.input.combo{first="jump", with="down", window=1}`
(spec v0.20 I) in the triple jump or kick mod, at the cost of a lone air jump up to one frame late (the user's call).
Confirming test (game runs with the user's OK): ViGEm pad, Down+Jump in one report / Down 1 frame before / Jump 1 frame
before; log input+0/+4, +598, +576, +580 per read; v3 first, then the base game (Soma's kick, her slide), then the drafts.
