# The stage time limit, and the Custom time limit mod

_License: CC BY-SA 4.0 (`LICENSE-docs`)._

Research for the "Custom time limit" game mod (2026-11-29). Guest code from `work/re/default_image.bin` (TU2) with
`tools/ppc.py`; host addresses from Wrexxial v0.6.0 (`recomps/wrexxial/game`, `harmonyrecomp.map`). Tags:
**[static]** read from the code, **[game]** seen in the running game (2026-11-29, a copy of `recomps/wrexxial/game`,
Chapter 1, Soma, single player).

## 1. Summary

- Every stage runs a **30:00 countdown** (the HUD's top right, minutes:seconds.hundredths). The game keeps the
  **elapsed** time and the **limit** as floats in seconds in the **stage manager** (guest global `0x8291D9C8`, the
  object `dev_unlock_lib.STAGE_MANAGER` already names). The HUD shows `limit - (elapsed + penalty)`. **[static]** **[game]**
- The limit is **one value for the whole game**: 1800.0 (`0x821DC920`) for every chapter, solo or co-op, Normal or
  Hard. The only other value is 180.0 (`0x821DB888`) in **Survival** (game state `+0xFB8 == 2`, the mode that loads
  `stage/survival_set.dat`). No stage file or stage definition holds a time. **[static]**
- The stage-start code writes the limit into the stage manager **once, when a stage starts**. The per-frame code
  reads it from there each frame. A new value written there after the start is used at once: the HUD jumped from
  28:xx to 6:24 when 600.0 was written, and time ran out at the new limit. **[game]**
- **A boot code patch can't give each chapter its own limit.** The constant is read-only data shared with other code
  (`sub_822A7700` reads the same 1800.0), and code writes in a `.hodmod` only change host instructions, which run the
  same for every chapter. What works cleanly is a **write into the stage manager right after each stage starts**,
  keyed by the stage that is running: the Mod Loader already keeps a thread on the running game for its game mods
  (`hodmod.Session`), so the mod is a small loader-run watcher (section 4). No exe, runtime or proxy change.

## 2. Guest code

### 2.1 Stage start (`sub_82592B18`, state 0 of the stage manager) **[static]**

`sub_82592B18` is the stage manager's state machine (`r30 = [0x8291D9C8]`, state at `+4`). Its state-0 branch, taken
when a stage is about to begin (`+0x94 == 1`):

```
82592F48  lfs   f31, 0x30c4(r10)        ; 0.0
82592F50  stfs  f31, 0x50(r30)          ; elapsed = 0
82592F58  bl    0x82223348              ; the game state (0x82933588)
82592F5C  lwz   r11, 0xfb8(r3)          ; game mode
82592F60  cmpwi cr6, r11, 2             ; Survival?
82592F6C  addi  r11, r11, -0x36e0
82592F70  lfs   f0, -0x1098(r11)        ;   yes: 180.0  (0x821DB888)
82592F78  lfs   f0, -0x36e0(r11)        ;   no:  1800.0 (0x821DC920)
82592F7C  stfs  f0, 0x64(r30)           ; limit
82592F84  stfs  f31, 0x5c(r30)          ; penalty = 0
82592F8C  stfs  f31, 0x60(r30)          ; penalty shown = 0
82592F90  stw   r31, 0x54(r30)          ; penalties waiting = 0
82592F94  stw   r31, 0x58(r30)          ; penalties so far = 0
82592FAC  lwz   r11, 0xc(r30)           ; the stage being started: index into the stage list
82592FB0  lwz   r10, 0xcc(r30)          ;   (list +0xCC; entry +0 chapter, +0x10 -> stage name)
```

Nothing here reads the chapter, difficulty or player count. The constructor `sub_82592340` zeroes the same fields.

### 2.2 Each frame (`sub_825950B0`, called from state 3) **[static]** **[game]**

```
825950CC..825950F8  penalty shown (+0x60) moves toward penalty (+0x5C)    (the HUD's catch-up when time is taken)
8259530C..82595344  penalties waiting (+0x54) are added to +0x58; penalty (+0x5C) = +0x58 * 180 s
82595348  lfs   f0, 0x50(r26)
8259534C  fadds f13, f0, f31            ; elapsed += frame time (seconds)
82595364  stfs  f13, 0x50(r26)
82595368  fadds f0, f13, f12            ; elapsed + penalty
8259536C  fcmpu cr6, f0, f11            ;   >= limit (+0x64)?
82595370  blt   ...                     ;   no: carry on
...                                     ;   yes: Survival picks a winner; otherwise result +0x4C = -1, flag 0x400
```

The game's own frame time is in seconds, so the clock follows real time at any frame rate. The host code for this
function is `sub_825950B0` in `harmonyrecomp.map`. A hardware write breakpoint on the elapsed field caught it (host
rva 0x18898D8, inside the function).

### 2.3 Stage manager fields used by the mod

| Field | Type | Meaning |
|---|---|---|
| `[0x8291D9C8]` | pointer | the stage manager (heap object, 0x110 bytes) |
| `+0x04` | u32 | state: 0 about to start (the branch above runs), 1 just started, 3 running, others between stages |
| `+0x0C` | u32 | index of the current stage in the list |
| `+0xCC` / `+0xD0` | pointers | stage list begin / end (entries: `+0` chapter, `+0x10` -> stage name) |
| `+0x50` | float | elapsed seconds (0 at the start, + frame time each frame) |
| `+0x54` / `+0x58` | u32 | penalties waiting / so far |
| `+0x5C` / `+0x60` | float | penalty seconds (180 each) / the penalty the HUD shows |
| `+0x64` | float | **the limit** (1800.0, Survival 180.0) |
| game state `0x82933588 + 0xFB8` | u32 | game mode, 2 = Survival |

## 3. In the game (2026-11-29) **[game]**

- Memory snapshots 4-5 s apart, timed with captures of the HUD (28:13.43 -> 28:08.38): the float at manager `+0x50`
  went 106.67 -> 111.28 (1800 minus the HUD time), and `+0x64` held 1800.0. No remaining-time value is stored.
- Writing 600.0 to `+0x64` mid-stage: the HUD showed 6:24.79 (600 - 215.2) right away.
- Writing `elapsed + 6`: the HUD reached 0:00.00 in red 6 s later, the manager's flags gained 0x400 and its result
  (`+0x4C`) became -1, the game's own time-up path.
- **The HUD shows at most 99:59.99.** Limits of 5999, 7200 and 36000 s all showed 99:58-99:59 at the start, so a
  limit over 99 minutes would look frozen until it fell under 100 minutes. The mod's highest limit is 99 minutes.
- The clock starts at 0 when the stage starts (0.4 s about 10 s after the fast start began), so a write within the
  first second has the whole stage ahead of it.

## 4. The mod (`time-limit.hodmod`) and how a chapter asks for a limit

- A chapter's limit lives in its **`.hodchapter` manifest**, `"time_limit": <seconds>` (whole minutes, 3 to 99
  minutes: 180-5940; exactly 1800, the game's own, counts as none), with `"time-limit"` in its `needs_hodmods`. The Level Editor writes both when the level's
  "Custom time limit" is on; the Mod Loader copies the field into the installed package's `mod.json`.
- The built-in mod **Custom time limit** (`tools/modloader/mods/time-limit.hodmod`, made by `tools/make_hodmods.py`)
  holds no bytes. It names the built-in capability `stage-time` and a `stage_time` block (format: section 10.1 of
  `docs/HODMOD_REFERENCE_FOR_AI.md`). While the game runs, the Mod Loader's game-mod thread (`hodmod.Session`)
  reads the stage manager about 10 times a second. When a stage starts whose installed chapter asks for a limit, it
  writes the limit to `+0x64`, but only while that field still holds the game's own 1800.0 (written by the stage start
  just before), never in Survival, and only after checking the game's constant at `0x821DC920` is 1800.0 (the guest
  code is the same in every Wrexxial build).
- The Mod Loader must stay open while the game runs, as for mods with module writes. The Level Editor's Play runs
  the same session when the mod is on (Play's copy `HoDEditor_31` is read from its `editor_project.json`); with the
  mod off, Play warns and keeps 30:00. **[game]** 2026-11-29: Play of a 5-minute level set 300.0 on `stage31_99`
  (HUD 4:49 counting down); with the mod off it warned and the stage kept 1800.0. A game started some other way keeps 30:00.
- **[game]** 2026-11-29, our v0.6.0 source build (a copy of `recomps/wrexxial/game`): the loader's own
  `Session` with a `stage_time` plan and `{"stage00_00": 300}` set 300.0 as Chapter 1 started (stage manager state
  1, before the clock ran); the HUD showed 5:00.00, then counted down (4:37.37 about 23 s in, drawn in red).
- Online: each player's game keeps its own clock (section 2.2 runs on every machine). A player without the mod, or
  without the chapter's limit, still sees 30:00. Who ends the stage when the clocks differ is **not tested**.

## 5. Not done / open

- Online play with the mod on one machine only (section 4).
- Survival keeps its 180 s (the mod never writes there). From the code **[seen]**: 180.0 is the only Survival value
  (stage start, 82592F70); all three writers of `+0x54` below skip game mode 2, so deaths in Survival cost no time,
  and at time-up the mode-2 branch of `sub_825950B0` (after 82595370) asks "is host" (`82441B00`) to pick a winner.
- **What adds a penalty** **[seen]**, settled 2026-12-07: a **player death**, 180 s each, outside Survival. The only
  writers of `+0x54` besides the resets (82592B18 state 0, constructor) are three `+0x54 += 1` sites, each behind
  "manager exists and game mode != 2", each followed by `82454070(player, 5)`:
  - `8244BF10` (the local player's hurt), just before 8244C5FC: after the damage is applied through `8244E268`
    (amount negated), when the player's ctrl (`player+2340`) virtual +168 was true before the hit and virtual +156
    is true after it.
  - `824626F0` (a remote player's `PAMA` record): the same test after its `8244E268` call (just before 82462AE0), and a
    second site (82462CD0..82462D0C) when the record's flags word (+24) has both bits 0x80000000 and 0x40000000 set.
  So each machine counts deaths of its own player and of the remote players it hears about; the frame code moves
  `+0x54` into `+0x58` and sets `+0x5C = +0x58 * 180`. Reading virtual +156 as "dead" and +168 as "alive" is
  **[inferred]** (they live in the character module; not traced), as is the meaning of the two PAMA flag bits.
  Whether a death online is counted once per machine (both the hurt and the PAMA path) was not tested.
- Also in `sub_825950B0` **[seen]**: outside Survival, when the manager's `+0xD8 == 3` and game state byte `+0xFC6` is
  set and `+0xFC8` clear, it sets the penalty and the shown penalty to the limit (an immediate time-up). What those
  bytes mean was not traced.
