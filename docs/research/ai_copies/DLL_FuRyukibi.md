# Chimyriad (`DLL_FuRyukibi`), its own AI decoded (2026-11-29)

Read in the module's recompiled code (`external/Harmony-of-Despair/generated/dll_furyukibi/`, the asm comments) on top of
the earlier decode in the file's `sources`. [seen] unless marked [inferred]. Used by
`tools/hodlib/ai_originals/dlc_DLL_FuRyukibi.json`. Offsets are the DLL mirror object's (decimal). Units: px, px/s, s;
dt is the think's f1. Common: its room +545, its target's room +544, its home room +543, Hard = s16 (vt+64) / +560.

## Summary of the decode (addresses in the file's sources)

- Think 0x89291AD0, jump table 0x89281DE8 over +17600: 0 measure, 1 wait / 3 choose, 2 rise, 4 glide, 5 flip,
  6 charge, 7 stream, 8 dying, 9 delay.
- Wait: +545 == +544. Delay +17832 = 1.5 s (1.0 on Hard; less the online lag). Glide 100 px/s (150 on Hard).
- Choice by dead partners +17676 with RandInt(0, 1000000) thresholds 400000 / 650000 / 700000 / 900000.
- Rise to +17636 (measured floor - 100) in 1 s; dips 56 (glide), 24 (stream), 48 (charge) px; flip 0x892923F8.
- Stream: 13 shots every 0.35 s (0x89294348); charge: 300 px/s, drops every 2 s (+17648).

## Copy (rough)

Now waits for a player in its room (`room(player) == room`) and uses Hard's speed and delay. Its measured heights,
spots, partners and shots are not in the language.

**Full behaviour (2026-12-03):** a clone with "Its base's own AI" (or "plus mine") runs all of its own code. The clone
engine links its partners anywhere in the level, or lets it fight alone: `FUMA_TRIO_LINK.md`. The AI copy (the script) is
only for "Only my AI".

## New shots

- Type 0, id 89 (its stream, its charge drops, the partner bursts), from the Fuma DLC's shot DLLs (file not yet
  matched). In the script as `# shoot "chimyriad shot"`.

## Shot start point (2026-12-07, Reserve 156)

Read in the retail module (`hodxex.exe` flat image, capstone); "X ahead, Y down" as the Enemy Maker's `shoot ... from X, Y` (side = its facing, +1 right). The copy preset uses it.

- Stream 0x89294348: each beat is a pair, (x, y + 36 * f) and (x, y - 32 * f) (0x89281D50 = 36,
  0x89281D84 = 32), f = +17620 (1 at setup 0x892914F0, flipped by its flip): `from 0, 36` and `from 0, -32`.
