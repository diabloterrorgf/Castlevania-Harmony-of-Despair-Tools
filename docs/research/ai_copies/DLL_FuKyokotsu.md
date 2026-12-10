# Oxocutioner (`DLL_FuKyokotsu`), its own AI decoded (2026-11-29)

Read in the module's recompiled code (`external/Harmony-of-Despair/generated/dll_fukyokotsu/`, the asm comments) on top of
the earlier decode in the file's `sources`. [seen] unless marked [inferred]. Used by
`tools/hodlib/ai_originals/dlc_DLL_FuKyokotsu.json`. Offsets are the DLL mirror object's (decimal). Units: px, px/s, s;
dt is the think's f1. Common: its room +545, its target's room +544, its home room +543, Hard = s16 (vt+64) / +560.

## Summary of the decode (addresses in the file's sources)

- Think 0x89211E18, state +17600; heads/absorb 0x892136C0 and soul regrowth 0x89213D48 run every frame.
- Setup 0x89211F78 measures its room with probes (8 px steps), 16 floor spots 32 px apart, turn points +17692 /
  +17696 (about 190 px in), finds DLL_FuDokugan and DLL_FuRyukibi by name.
- Wait: +545 == +544 -> pause 1.5 s (1.0 on Hard). Walk 20 px/s (40 on Hard). Attack pick every 1.5 s: souls when
  all slots are back (3.8 s each, 2.8 on Hard; slots 4-5 only after a head), else two hops (vy -250, 0.2 s apart).
- Throw 0x892128C8: one soul every 0.5 s, 6 beats, then 1.0 s. Pillars (both heads): every 3 s, 1.5 s wind-up, 5 s
  over 16 spots in 4 patterns.
- Online: the host picks and sends the attacks.

## Copy (rough)

Now with `room(player) == room` for its wait and `hard_mode` for its speed, pause and regrowth. Its souls, pillars,
partner heads and room measurement are not in the language.

**Full behaviour (2026-12-03):** a clone with "Its base's own AI" (or "plus mine") runs all of its own code. The clone
engine links its partners anywhere in the level, or lets it fight alone: `FUMA_TRIO_LINK.md`. The AI copy (the script) is
only for "Only my AI".

## New shots

- Type 0, id 88 (its souls and pillars, through PushEffect 0x89216518), from the Fuma DLC's shot DLLs (not yet
  matched to a file by name). In the script as `# shoot "oxocutioner soul"` / `# shoot "oxocutioner pillar"`.
- Type 0, id 89: the absorb sparkles (shared with Chimyriad's shots).
- **Their argument (request +32, 2026-12-09) [code]:** the pillar 0x89212B88 sends 0/88 with **2** (the blade Ryukotsuki
  also drops, DLL_Ryukotsu.md "Form 3 shots") at a spot of its list +17676 (16 spots 32 px apart, y from its room probe
  +17700 plus 32); its regrowth 0x89213D48 sends each soul with **1** and its slot in +28 (side +24 by +17612), and the soul
  then follows the boss's slot table (+17636, set by the throw 0x892128C8). 0 (the copy's until now) is a player's soul:
  in Ryukotsuki's form-3 run it sat at the map's top-left corner. Now `"oxocutioner pillar"` sends 2 (`hodai_vm.h`
  shot_arg) and the preset drops one over itself (`from 0, -160`, Ryukotsuki's height [inferred]); the souls stay
  switched off in the preset (only its own code throws them).

## Shot start point (2026-12-07, Reserve 156)

Read in the retail module (`hodxex.exe` flat image, capstone); "X ahead, Y down" as the Enemy Maker's `shoot ... from X, Y` (side = its facing, +1 right). The copy preset uses it.

- Souls: they hover at six spots (x, y) + table 0x89201D20 (not mirrored): (36, -16), (-36, -16), (36, -48),
  (-36, -48), (22, -80), (-22, -80) (regrowth 0x89213D48); slots 4-5 only after a head. The throw 0x892128C8
  sends one every 0.5 s in one of four orders (+17653, table 0x89201FB4: 0 1 2 3 4 5 / 1 0 3 2 5 4 /
  5 4 3 2 1 0 / 4 5 2 3 0 1). The preset uses the first order per beat.
- Pillars 0x89212B88: at a floor spot of its room (r4, the spot list +17676), not relative to it: no `from`.
