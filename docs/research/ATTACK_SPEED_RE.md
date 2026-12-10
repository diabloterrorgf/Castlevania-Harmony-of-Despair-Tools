# Attack speed: how player animations and attack timing advance (RE), 2026-11-30

**Status:** read from the recompiled code only (Wrexxial v0.6.0 `generated/Default` = exe, `generated/dllsimon`, plus
spot checks in `dllsoma`, `dllalucard`, `dllcharlotte`). No game run. Constants read from
`work/re/default_image.bin` (exe, base 0x82000000) and `tools/hodproxy/tests/harness/out/simon_image.bin` (Simon, base
0x835A0000). Tags as in `charhost/SIMON_TEMPLATE_RE.md` (in git history since H8; deleted in the working tree):
**[code]**, **[data]**, **[inferred]**, **[not traced]**.

Terms: **entity** = the exe's player object; **ctrl** = the module's player object (entity+2340); **body sprite** =
the sprite object at entity+44; **weapon object** = the exe object of an equipped weapon (class around `82469xxx`),
**weapon sprite** = its sprite (from `82469C48(obj)`).

## 1. Answers in short

| Question | Answer |
|---|---|
| How the body animation advances | In the player's **draw** (`824476B8`): `82449C30` sets the body sprite's **rate float sprite+32** every frame, then `823D31C8` → `823D3330` adds `dt × sprite+32` to the sprite's time (sprite+104, seconds) and sets sprite+20 = time × 59.94 (ticks). `823D4098` turns ticks into the current frame by summing each frame's u16 duration (ticks). §2 |
| Where the rate comes from | `82449C30` writes sprite+32 = **ctrl vtable entry 226 (vt+0x388)**, which returns **ctrl+12**; every state enter writes ctrl+12 = 1.0 with its motion. Overrides: 1.0 for some cases, 0.0 (freeze) while ctrl+36 > 0, while entity+2932 ≠ 0, and for motions 64-69 when entry 270 says so. §2.2 |
| What follows the rate by itself | The **body hurtbox and body attack box** (built from the body sprite's current frame, `8244A450`), the **end of a motion** (entity+112 → ctrl+4 via entry 97, and entry 98 → the state's vt[2] at the end), so states that wait for the animation end finish sooner. §3.1 |
| What does **not** follow it | (a) The **whip / weapon swing**: the weapon object's own sprite (rate 1.0, never written), its hit clips, and the "attack busy" hold, which lasts until the weapon animation ends (`8244D340`). (b) Module timers in **seconds**: time in state ctrl+568 (e.g. Simon's state 53 queues its shot at 0.1 s), the lock timer ctrl+484, the six cooldowns ctrl+504..524. (c) The exe's **attack timer entity+2500** and its 0.1 s weapon-switch cancel window (`82450860`). §3.2 |
| One field or several | **Not one.** sprite+32 of the body scales the body; the weapon sprite+32 must be set too; module second-timers need their own scaling. Three hooks cover the known cases (§5). |
| Base vs host characters | Same exe path for every character (all calls are by vtable offset on the entity's ctrl). Host characters are Simon/Soma clones, so identical. Each DLC module carries its own copy of the base code; the hook points below are in the exe, so they cover all of them. §4 |
| Online | Not synced. Each machine animates its own copy: PAMA sends state id/arg/facing/position only; state enters run on every copy and write ctrl+12 there, and the exe reads entry 226 for every entity. A modifier must give the same value on every machine or the remote copy plays at 1.0 (visual only; its state changes still come from PAMA). §4 |

## 2. The animation path

### 2.1 Per frame, in order [code]

1. **Entity pre-update `82446AD8(entity, dt)`**: … `8244A250` maps the playing motion (entity+56) to an animation;
   ctrl entry 97 (vt+0x184) gets entity+112 ("motion ended", stored into ctrl+4); entry 99 (vt+0x18C) gets the current
   cell `823D4098(body sprite, anim)` (ctrl+28); entry 100 (vt+0x190) gets sprite+88 (cell change counter, ctrl+32);
   then **ctrl entry 7 (vt+0x1C) = SetDt** (`stfs f1,564(r3)`, Simon rva 0x12270) unless entity+2932 ≠ 0. At its end
   it builds the boxes (`8244A450`, from the current body frame) and runs `8244B5C8`.
2. **Entity update `824470B8(entity, dt)`**: weapon-busy check `8244D340` and the attack inputs (`82450860` weapons,
   `82450C88` subweapon), then `82447D40` → ctrl entry 3 (the module's base update, Simon rva 0x11FC8), then
   `8244EAB0`, `82448C70` etc. with the same dt.
3. **Module base update** (Simon rva 0x11FC8): ctrl+568 (time in state) += ctrl+564 (dt); ctrl+484 and the six
   cooldowns ctrl+504..524 −= dt (floored at 0); state change; state enter/update; physics `body.vt[3](dt)`.
4. **Player draw `824476B8`**: `82449C30` (motion apply + rate, §2.2) → `823D31C8(body sprite, anim, …, mode 1)`,
   which draws the frame and calls **`823D3330(sprite, anim, mode, dt = 825C01B8(0))`**. The return value ("still
   playing") becomes entity+112 (`cntlzw` at 0x82447C1C: 1 = ended); if ctrl+40 (entry 229) ≥ 0 the sprite time is
   clamped to it (a per-motion stop time; −1.0 = none).

### 2.2 The rate field [code, data]

- **`823D3330`** (sprite advance): mode 1: `time += sprite+32 × dt`; at the end it wraps (loop byte sprite+28) or
  clamps to the last tick and returns 0. Mode 2 runs backwards. Then sprite+20 = (int)(time × 59.94)
  (const 0x821DF7F4). Frame records are 21 bytes (`+0` u16 cell, `+2` u16 duration in ticks); `823D4098` also adds
  an optional s16 per-frame adjustment vector at sprite+176..180 [code; its writer not traced].
- **sprite+32 default 1.0**: sprite constructor `823D2280` (const 0x82102FDC = 1.0) [code, data].
- **`82449C30`** (called from the draw) writes the **body** sprite+32 every frame:
  - ctrl entry 42 (vt+0xA8, Simon: body+312 byte) true → 1.0;
  - else motion 64-69 → 1.0 if ctrl entry 270 (vt+0x438, ctrl+748) else 0.0;
  - else if entity+84 (a copy of ctrl+36, entry 228, taken when the motion changes) > 0 → 0.0 (hold);
  - else **ctrl entry 226 (vt+0x388) → ctrl+12**;
  - then entity+2932 ≠ 0 → 0.0.
  On a motion change it also stores entry 226 into entity+80 and entry 228 into entity+84 and resets the sprite
  (`823D71F8`). Entry 218 (vt+0x368) = ctrl+584, the module's motion request.
- **The module side:** every state enter writes the motion record: ctrl+584 motion, +7 restart flag, +8, **+12 rate
  (1.0, Simon rva 0x1DCC)**, +16 start time (0.0, entry 227 → sprite time at start), +24, +36 hold (0.0), +40 stop
  time (−1.0), +496/+500. Example: stand enter rva 0x16618; Simon's attack reset rva 0x1BFA0. Nothing in Simon
  writes a rate other than 1.0 [code, from the 46 stores of ctrl+12 sampled; not every one checked]. So the native
  hook for a per-motion speed already exists: **write ctrl+12 after the enter** and the exe uses it from the next draw.
- **Global clocks:** `825C01B8(0)` = the frame dt × a global time scale (0x8291CC50 × 0x8291CC38, runtime data; the
  image holds 1.0 for the scale). It is for every object, not per player [code].

## 3. What is tied to the animation and what is not

### 3.1 Follows the body sprite (scales with sprite+32) [code]

- **Body boxes:** `8244A450` builds box 0 (hurt) and box 1 (attack; a body attack while ctrl+608 ≥ 2) from the body
  sprite's current frame (`SIMON_TEMPLATE_RE.md` §8). Faster time → the active frames come sooner and last less.
- **Motion end:** entity+112 → ctrl+4 (entry 97), and when it is set the draw calls entry 98 (vt+0x188, Simon rva
  0x12DE0), which calls the **current state object's vt[2]** (the "exit" of `SIMON_TEMPLATE_RE.md` §4.2, so that slot
  is in fact also the motion-end handler). States that leave on the animation end leave sooner; the subweapon throw
  (state 23 with kinds 2-5, motion 239) recovers sooner [code; which states' vt[2] change state was not listed].
- **Cell counters** ctrl+28 / ctrl+32 / entity+2484..2492 (passed to each equipped item's `8246C098`): counted in
  cells, so they follow [inferred: their readers were not all traced].

### 3.2 Does not follow it

| Timer | Where | Clock | Used for |
|---|---|---|---|
| **Weapon sprite** (whip, swords, …) | weapon object per frame `824699B8` → `823D31C8` → `823D3330` on `82469C48(obj)` | its own sprite+32 = 1.0; nothing writes it (no `stfs …,32` in `82468000-82470000`) [code] | the swing's picture and **hit clips** (`82469D18`, Dana's WeaponClip); its end sets obj+65 |
| **Attack busy** | `8244D340`: for weapon slots 0/1 asks the weapon object's vt+0x54 (entry 21) whether it is done; `824470B8` then calls ctrl entry 113 (vt+0x1C4, ctrl+597) with 1 or 0 | weapon animation | state 23-25 stay until busy clears (ctrl entry 250); when ctrl entry 262 returns 2 it re-requests (a held charge [inferred]) |
| **Attack timer** entity+2500 | `824470B8`: += dt while busy, reset when idle | dt | `82450860` (r4 = 1, buffered press): a different weapon kind may cut in only when entity+2500 ≥ **0.1 s** (const 0x821037D8) and entity+2496 == 0 |
| **Time in state** ctrl+568 | base update | dt | Simon readers: states 6, 10, 11, 12, 22 (jump kick), 26, 27, 33, 37 (Nathan's Tackle), **53** (queues shot 23 when ≥ 0.1 s, rva 0x1CF0). Soma 15 readers, Alucard 12, Charlotte 10 (not classified) |
| **Lock timer** ctrl+484, **cooldowns** ctrl+504+4·k | base update | dt | entry 112 refuses while a cooldown > 0; entry 250 "busy" while +484 > 0. Writers: entry 125 (vt+0x1F4) and Simon rva 0x1B550 for +484; the cooldown writer not traced |
| **Shot spawns** | module queues a 44-byte record (ctrl+420 vector, `835BCCA0`, owner copy only) → exe pops it each frame (`8244CE88` → ctrl entry 260 → `8244CA98`) | the frame the module queues it | spawn time = whatever triggered the queue: Simon's subweapon at state 23's **enter**; state 53 at 0.1 s |
| Shots' own animation/flight | shot modules | own | not part of attack speed |
| Voices / SE | ctrl entries 277/278 (vt+0x454/0x458) popped each frame (`82453960`) | queued by the module | follow whatever queues them; per-frame sound triggers inside the .opd frames were **not traced** |

## 4. Base characters, hosts, online

- **All characters, one path [code]:** the exe reaches the module only through the ctrl vtable by offset
  (entries 3, 7, 97-100, 113, 218-229, 250, 260…). Simon's ctrl vtable (rva 0x28E8) keeps the base entries 218-232
  (rva 0x13DC0-0x13E50). Soma, Alucard, Charlotte, … each carry a base copy; whether any overrides entry 226 was not
  checked [not traced], which is why §5 hooks the exe, not the module.
- **Host characters:** Simon/Soma clones per seat; same entries, same exe path. Named motions' `speed` (spec H5-14:
  "accepted, not applied") can now be applied by writing ctrl+12 in the state-enter thunk.
- **Online [code, partly inferred]:** each machine runs the module update for every player (`82447D40` has no local
  test) and its own draw. PAMA carries state id, arg, facing and position (`824626F0`), not the rate or the sprite
  time. Remote copies enter states on PAMA's setState, so their enters write ctrl+12 = 1.0 locally. Input-gated work
  (attack requests, the shot queue `835BCCA0`) runs only on the owner (ctrl+556 == 1). Who decides a remote copy's
  weapon hits is **not traced** (C5 below).

## 5. Design proposal

### 5.1 `hod.modifier{stat = "attack_speed"}` (per player, scale k, clamp 0.5 … 2.0)

The engine keeps one effective k per entity (the modifier chain, `scale` only; `add` is refused for this stat). k
applies while the player is **attacking**: ctrl+608 ≠ 6 or ctrl+597 set (entry 244 / 250) or the state is one of
the template's attack states (23-25, 22, 53, script attack states flagged `attack = true`). Never in hurt/death
states (26-32) or menus. (As built: ctrl+608 0-5, ctrl+597, or the template's action state 53 (`charhost::action_state`,
B-proxy-attack-speed-state53, 2026-12-08); 22-25 are not listed, 24 being a crouch state.) Native pieces, all in the proxy (exe hooks, so base characters, DLC characters and hosts are
covered by the same three):

1. **Body (A1):** override **`82449C30`**: call the original, then if k ≠ 1 and the player is attacking and the
   sprite+32 the original wrote is > 0: `body sprite+32 *= k`. The original rewrites it every frame, so nothing
   accumulates and a frozen sprite (0.0) stays frozen. Hit boxes and motion ends follow.
2. **Weapon (A2):** override **`824699B8`** (Nathan already overrides it as WeaponScope; chain through the hub):
   before the original, `spr = 82469C48(obj)`; owner = obj+4; if spr: `spr+32 = k(owner)` (1.0 when no modifier, so
   a dropped modifier restores the default). The swing picture, its hit clips and the busy hold (`8244D340`) then
   follow k.
3. **Module seconds (A3):** in the base-update hub hook (ctrl entry 3; the proxy already wraps it for behaviour
   mods): **before** the original runs, while attacking, `ctrl+568 += (k − 1) × ctrl+564`, so time-in-state
   thresholds (state 53's 0.1 s, script states that use `time_in_state`) come k× sooner without touching the dt
   physics sees. Optional flags in the modifier: `cooldowns = true` also subtracts `(k − 1) × dt` from ctrl+484 and
   the six cooldowns (default off: an attack-speed buff in most games does not shorten cooldowns).
4. **Exe cancel window (A4, optional):** in `824470B8`'s busy branch entity+2500 grows by dt; to keep the 0.1 s
   weapon-switch window in step, add `(k − 1) × dt` there (a post-call fix-up of entity+2500 in the entity update
   override). Low priority: it only matters for switching weapons mid-swing.

Reads for scripts: `p.attack_speed` (effective k). Writes only through the modifier. One modifier change takes effect
on the next draw (A1/A2) and the next update (A3).

### 5.2 Per-motion speed (host characters)

`motions` data `speed` (already accepted) is applied by the state-enter thunk writing **ctrl+12 = speed** right after
the motion id; `hod.play_motion` does the same. A1 then multiplies by k on top. A `speed` on a weapon-driven attack
needs A2's weapon rate too, so the template data names which motions are weapon swings (Simon 187-192).

### 5.3 What must stay native

The sprite advance, the frame-to-box build and the weapon end check stay the game's; the proxy only changes rate
floats and timers the game already reads. No new animation code, no box code (`copy-the-engine` rule).

## 6. Risks

- **Skipped active frames (major at high k):** a frame shorter than k × one game frame can be passed over between
  two draws, and the boxes are built from whatever frame is current (`8244A450`), so a 1-tick hit frame can be
  missed at k ≥ 2. Hence the 2.0 clamp; a later fix could cap the advance at the end of any frame that has box 1
  (needs the frame's box list; not designed here).
- **Draw-time advance:** the body and weapon sprites advance inside the draw. If a player's draw is skipped (off
  screen, a cutscene, a paused frame), its sprite does not advance at all — native behaviour, unchanged by k, but the
  in-game checks must keep the player on screen.
- **Unclassified second-timers:** Soma (15), Alucard (12), Charlotte (10) and others read ctrl+568 in states not
  classified here; A3 scales them only while "attacking", which may miss a cast whose state does not set ctrl+608.
  Each template's attack-state list must be checked per character (C6).
- **Online:** without the same modifier on both machines the remote copy plays at 1.0 and gets cut by PAMA's next
  state; harmless for damage if hits are owner-decided (C5 owes that).
- **Hub order:** `824699B8` and the base update already carry Nathan's / behaviour hooks; the rate write must run
  before the original in both, and Nathan's WeaponClip must not reset sprite+32.

## 7. In-game checks (owed; none run)

- **C1 body:** Simon, k = 2 on the subweapon throw (motion 239): log entity+56, sprite+32, sprite+104 and ctrl+4
  each frame (fast capture or memory read). Expect sprite+32 = 2.0 during the throw, motion end in half the frames,
  state 23 left sooner, the axe spawning on the same frame as at k = 1.
- **C2 whip:** k = 2 on the whip: weapon sprite+32 = 2.0, the swing picture and its hit (an enemy hit log with frame
  numbers) at half the frames; ctrl+597 clears in half the time; k = 0.5 doubles it.
- **C3 state-time:** Simon's state 53: shot 23 queued at ~0.05 s of state time at k = 2 (ctrl+568 log).
- **C4 no leak:** after the modifier ends, both sprite+32 values back to 1.0; walk, jump, hurt and death animations
  unchanged with k = 2 active but not attacking.
- **C5 online:** two machines, k on the owner only, then on both: the remote copy's sprite+32, and whether a remote
  copy's whip box can hit an enemy on the watcher's machine.
- **C6 per character:** for Soma (a bullet soul and a weapon), Alucard and Charlotte, log ctrl+572, +568, +608 during
  each attack to list which states time their spawns by ctrl+568 (A3's attack-state list).
- **C7 frame skip:** k = 2.0 with a weapon whose active frame is 1 tick: count hits over 20 swings against k = 1.

## 8. Addresses (summary)

Exe: entity pre-update `82446AD8`, entity update `824470B8`, module-update call `82447D40`, player draw `824476B8`,
motion apply + rate `82449C30`, motion → animation `8244A250`, boxes `8244A450`, weapon busy `8244D340`, weapon input
`82450860`, subweapon input `82450C88`, shot queue pop `8244CE88`, spawn `8244CA98`, weapon object per frame
`824699B8`, its sprite `82469C48`, weapon collision `82469D18`, draw + advance `823D31C8` / `823D3038`, sprite set
animation `823D1F10`, **sprite advance `823D3330`**, frame for time `823D4098`, sprite ctor `823D2280`, clock dt
`825C01B8`. Sprite: +20 ticks, +28 loop, +32 rate, +86 last cell, +88 cell changes, +100 anim, +104 time (s), +108
start time, +172..180 per-frame adjust. Entity: +44 body sprite, +56 motion, +80/+84 rate/hold at motion start, +112
motion ended, +2340 ctrl, +2476 last attack kind, +2496/+2500 attack lock / attack time, +2504 equipment, +2932
freeze. Ctrl (Simon rvas): +4 ended (entry 97, 0x12DD8), +12 rate (entry 226, 0x13E20), +16 start (227), +28 cell
(99), +32 cell changes (100), +36 hold (228), +40 stop time (229), +484 lock, +504..524 cooldowns, +564 dt (entry 7,
0x12270), +568 time in state, +584 motion (218), +597 busy (entry 113, 0x13040), +608 attack kind.
