# Charlotte mods: history

## Moved from START_HERE 2026-12-05

Handover from the session that fixed the Charlotte triple jump mod's water bug (2026-11-22). Read this first, then the
research notes it points to.

## 2. Current state (2026-11-22)

- Triple jump mod: **version 2**, tested in the game on Wrexxial v0.6.0, and shipped in the rebuilt 0.4.0-ALPHA.
- Commits, all local and not pushed:
  - `7bf4bc9`: version 1, and the host-module-func target kind.
  - `9a33457`: the water fix, version 2.
  - `a6531e0` + `a4d1144`: the credit moved to the start. `a6531e0` also holds the map editor session's
    collision-shapes change, taken in by mistake through the shared index.
- Tested-on flags: the v0.6.0 builds are marked tested; the v0.5.1 builds are untested.

## How it works (section 3 body, moved)


- Her controller ("ctrl", vtable `0x831B2EA0`):
  - **ctrl+598 (0x256)** is the air-jump byte, which the mod turns into a count.
  - **ctrl+724 (0x2D4)** is "in water". The main game sets it every frame from `IsWaterAt` through ctrl vt+0x1B4
    (setter `sub_831C3D70`).
  - ctrl+576 is her state. 12 is the double jump, 11/14 the jump rise, 13/15 falling.
- The game's logic:
  - `TryDoubleJump` (`sub_831CB278`) allows a jump when the byte is 0 or she is in water.
  - The double jump's enter (`sub_831CCE90`) stores `inWater ? 0 : 1`.
  - Landing, a new jump and the kick's bounce store 0.
- The mod has three writes in `harmonyrecomp_dllCharlotte.dll`, applied in this order:
  1. **count** (rva 0x5859F, 57 bytes): the enter becomes `inc` then `and` with the game's own dry/wet mask, so
     count+1 out of water and 0 in water.
  2. **check** (0x4CA8F): `test al,al` → `cmp al,2`.
  3. **allow** (0x4CAAC): `je` → `jb`.

  Each step on its own is harmless.
- **Version 1's bug:** the store became a plain `add`, which adds 0 in water. She kept the count she had when she
  went in.
- **Format rule:** a code write found through its function (host-func, host-module-func) may change up to 64 bytes
  and must stay inside that function. Other code writes keep the 4-byte limit. Code writes are for built-in mods
  only. The rule is in the `tools/hodlib/hodmod.py` docstring, `FUNC_SPAN` and `_inside_func`.
- **Online play:** a mod's hash, which goes into the set code, covers its whole manifest except the `made_with` stamp
  (`tools/modloader/modlist.py` `_hodmod_manifest`). So even a change to the description text changes set codes for
  "same-set" mods.
- **Sources:** her PPC code is in `recomps/wrexxial/HarmonyRecomp/generated/dllcharlotte/harmonyrecomp_recomp.0.cpp`,
  with each instruction as a comment. Her x86 code is in the library.


## In-game steps (section 4, moved)

- **In-game steps.** Only with the user's go-ahead, and through the test lock (section 6):
  1. Start your own editor server: `tools/editor/server.py --port <free port>`.
  2. POST `/api/export` with the project and `"id"`/`"name"` set to `__playtest__` (Content-Type `application/json`).
  3. Start `wait_apply.py` in the background.
  4. POST `/api/play?stage=stage31_99&character=6&difficulty=normal`.
  5. When it says "applied", run `tj_drive.py`. The water phase walks into the pool, steps left 0.7 s, then jumps
     with both air jumps.
  6. Mod off: Play again without `wait_apply.py`.
  7. Afterwards:
     - Close the game by its PID.
     - Take out Play's copy: the `HoDEditor_31` folder under `recomps/wrexxial/game/user/.../00000002/`, and its line
       at the end of `recomps/wrexxial/game/dlc_packages.txt`, which is CRLF.
     - Stop your server.

  Use the editor's Play: never `run-game.ps1`, and never `play_chapter.py` without `--launch`. Those start the game

## Status block replaced 2026-12-06 (kept word for word)

**Status (2026-12-05, Behaviour API follow-up A):**
- Both mods are behaviour scripts now, no code or memory patches: `charlotte-triple-jump` v7 (`air_jumps add 1`), `charlotte-jump-kick` v6 (`can_kick add 1` plus the generic `"motions"` block for actions 45/46). Scripts in `tools/modloader/builtin/charlotte-*`.
- Game-checked 2026-12-05 side by side with the patched v5 / v4: CM1-CM5 PASS (versions 7 / 6 mark v0.6.0 tested); CM6, a
  remote Charlotte on a second machine, owed. Design, differences, results: BEHAVIOUR_API_SPEC.md "Base-module motions". Offline test: `tools/modloader/test_charlotte_mods.py`.
- Sections 3-4 below describe the old patches (kept for the side-by-side runs from git); the helpers in `charlotte_mods/`
  (`check_triple.py`, `neg_triple.py`, `apply_triple.py`, `wait_apply.py`) work only on a checkout from before this change.
- History (2026-11-22 handover note and state): `CHARLOTTE_MODS_HISTORY.md`.
