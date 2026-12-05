# The move library (Build a character, step L3)

Ready-made moves written as Lua script states, for characters built on a host frame (`charbuild.py`). Plan and
background: `docs/research/charhost/CHARACTER_PARTS_LATER_STEPS.md` §3.

## Files

- `runner.lua`: the shared script. It declares each chosen move's states, runs one input dispatcher for all triggers,
  and chains the moves' `hurt`, `character_spawn` and `after_update` hooks. `movelib.lua()` puts the chosen moves'
  bodies where the `--@@MOVES@@` line is.
- `<id>/move.json`: the header the builder and the Moves panel read. It holds `id`, `name`, `summary`,
  `kind` (`state` or `modifier`), `states` (how many script slots it takes), the default `trigger` and the allowed
  `triggers`, `motions` (name: `{fallback: [native motion ids], label}`) and `params` (name: `{default, min, max, label}`;
  `"whole": true` for whole numbers, `"kind": "bool"` for true/false).
- `<id>/move.lua`: `return function(M) ... return {states = {...}, hurt, spawn, input, after_update, start} end`.
  `M` holds the move's `params`, the pad bits `M.B`, `M.IDLE` / `M.FALL`, and helpers: `motion(name)`, `facing`,
  `vx` / `vy` / `get_vx` / `get_vy`, `walk`, `power(p, scale)`, `feet_y`, `hit(p, dir, o)`, `landed(p, vy)`.
- `../movelib.py`: `check(moves, frame)`, `make(slug, moves, frame, body_motions)`, `catalog()`, and the page's
  `/api/charbuild/moves`.
- `../../editor/static/charbuild_moves.js`: the Moves panel (`CharMoves.mount / value / set / refresh`).

## The parts file

```json
"moves": [{"id": "slide", "params": {"speed": 3.5}, "trigger": "rb", "anims": {"slide": 34}}]
```

Only `id` is needed. A param left out takes its default. A motion left out of `anims` takes the body's animation for
the first of its fallback motion ids that the body has. The builder refuses these: an unknown move, one move picked
twice, a param out of range, two moves on one trigger, and more script states than the frame's free slots.

## Triggers

| name | fires on | buttons taken |
|---|---|---|
| `tap2-forward` | forward twice within 0.25 s, on the ground | none |
| `down-jump` | Down + Jump on the ground | Jump |
| `up-x` | Up + X on the ground | X |
| `down-x-air` | Down + X in the air | X |
| `rb` | RB on the ground | RB |
| `x-after-hurt` | X within the counter window after a hit | X |
| `backdash` | the game's own backdash (modifier moves) | none |

"On the ground" is the native states 1-9 (stand, walk, turn, backdash, crouch), 17-18 (landing) and 33 (the held-Up
pose). The counter also fires during the hurt reactions (26-30) and the landings 19-20. The game's input puts the D-pad
a read behind buttons pressed at the same moment, so the three direction + button triggers also fire when the button
came one or two reads (at most 0.05 s) before the direction; the game's own jump or whip from that read is replaced.
(Game check, 2026-12-05.)

## Adding a move

1. Make `moves/<id>/` with a `move.json` and a `move.lua` like the others. Ids use `a-z0-9_`. Fallback motion ids
   should be ones all 12 bodies have (the list is in `test_movelib.py`).
2. A new trigger goes in both `runner.lua` TRIGGERS and `movelib.TRIGGERS`.
3. Run `python -I tools/charhost/test_movelib.py` and `tools/charhost/moves/offline/engine.cmd` (the real Lua engine
   with mocked game calls; add cases for the new move to `engine_test.cpp`).
