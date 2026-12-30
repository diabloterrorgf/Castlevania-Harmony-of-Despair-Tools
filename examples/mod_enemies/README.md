# Example: a mod's own enemy (the Mist Bat)

A `.hodmod` that brings one new enemy, the Mist Bat: a clone of the Bat, made on the player's PC from their own DLC 04,
with its own name, stats, Compendium picture and a small Lua script that runs beside the Bat's own code. The Level
Editor lists it under "From game mods" and levels can place it. Guide: `docs/HODMOD_REFERENCE_FOR_AI.md` 2A.6 (format 2
`enemies`), 9.0 and 9.0a.

It is a **format 2** mod (since its version 3): no address slot, package or index number. The enemy's id (`mistbat`) is the
mod's own, so another mod may use the same id; the module's file name on each PC is picked there and kept. Its `uuid` is the
one levels placed with the format 1 example (versions 1-2, module `DLL_ExBat`) know it by, `levelrefs.enemy_uuid(<mod uuid>,
"DLL_ExBat")`, so those levels find it (installed again). It runs in OpenHoD builds only (`"needs_features":
["enemy-by-module"]`). The bat and its script have run in the game on OpenHoD.

| File | What it is |
|---|---|
| `hodmod.json` | the manifest (format 2): `enemies` (a copy of `game:enemy/r-vampire-bat`, the enemy's name, text, stats, picture and script line) and `scripts` |
| `files/behaviour/main.lua` | the script: it logs when each Mist Bat first thinks |
| `files/kit/portrait.png` | the Compendium picture |
| `example-mod-enemies.hodmod` | the packed mod |
| `make_example.py` | how the tools' source packs it (needs that source); `hodtools pack examples/mod_enemies -o my.hodmod` does it anywhere |

Pack it again after any change; `tools/hodlib/test_example_mod_enemies.py` fails when the `.hodmod` is out of date.
To start your own, use `hodtools new enemy <id>`.

Format 1 (an `enemy_kit` block in a package of the mod's own; 9.0a shows the example's version 2) still works, with or
without a `slot`: a mod is all one form or all the other.
