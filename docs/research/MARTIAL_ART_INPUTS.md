# Martial art commands, and the inputs into Julius 41 / Shanoa 38

Read from the recompiled code 2026-12-07. **[code]** = read, not yet seen in a live game.

## Reading rules [code]
- The input builder `824495E8` keeps a history of held buttons (player +0x96C): only non-zero values that differ from the
  last one, at most 20, wiped after 0.5 s without a new one. So each step must follow the one before within 0.5 s.
- Directions must match exactly (diagonals are skipped; the opposite direction fails the command). Left/right swap with
  facing. The matcher is ctrl entry 267 (`82449A40` calls it).
- An art runs only if it is owned (save byte `0x3E8 + 0x8AD + art`, high nibble = copies) and MP covers its cost.

## Commands [code] (F / B = forward / back; Y last)
| Character | Art (index) | Input | State |
|---|---|---|---|
| Jonathan | Uppercut (0), 5 MP | D, U, Y | 40 |
| Jonathan | Danger Knee (4) | B, D, F, Y | 37 |
| Jonathan | Sonic Strike (5) | U, B, D, F, Y | 38 |
| Jonathan | Forward Roll (8) | F, D, B, F, Y | 39 |
| Julius | Omnia Vanitas (7) | F, B, D, F, Y | 37 |
| Julius | Uppercut (0) | D, U, Y | 38 |
| Richter | Tackle (1) | U, B, D, F, Y | 37 |
| Richter | Uppercut (0) | D, U, Y | 41 |
| Maria | Guardian Knuckle (3) | U, B, D, F, Y | 37 |

Game-sense pad step for Jonathan's Uppercut: `D:80,U:80,Y:100` (live 2026-12-07: state 40 ran).

What a read can see after a command or `cast_skill`: ctrl+376 (f32) = the art's cost, which stays; state. The flag byte
ctrl+352 is cleared the same frame, so no sample sees it. MP regenerates about 1 a second.

## Magnes states [code]
Both need a magnet point (a `magnetHook` gimmick).
- **Shanoa 37 -> 38:** hold RB within 64 px of the point (state 37), release RB (38). `TryMagnes`, module rva `0x114D0`.
- **Julius 40 -> 41:** the whip must be started with RB (not X) and its hitbox must reach the point (state 40); release
  RB, or press A while holding it (41). Weapon: the Vampire Killer row (class 17). Reach in pixels not traced.
