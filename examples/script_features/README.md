# Script and loader features: short examples

Short, copyable examples of what a mod can do. They are **not finished mods**: each is the smallest script or manifest that
shows one thing, with comments on where it goes and what to watch for. Most have not been tried in the game themselves.

**They are format 2 mods and run on OpenHoD**: items, characters and enemies have names, never numbers. `hodmod.json` is a
working manifest, `main.lua` its script (`files/behaviour/main.lua` in the `.hodmod`), `tests/` what `hodtools test` plays. Three
examples at the end stay format 1, because they are about something format 2 doesn't have.

To start your own mod: `hodtools new <kind> <name>`, then copy what you need from here. Every key:
`docs/HODMOD_REFERENCE_FOR_AI.md` 2A. Every script call: `docs/research/behaviour_api/BEHAVIOUR_API_SPEC.md`. An older mod with
numbers: `hodtools modernize <file or folder>` writes it again as format 2 and lists what is left to change.

| Example | What it shows |
| --- | --- |
| [`chest_remove/`](chest_remove/hodmod.json) | `loot.chests`: put an item in one of the game's chests, and `remove`: take one out |
| [`attack_cancel/`](attack_cancel/main.lua) | `attack` answer `cancel`, `hurt`'s `by` for native sub-weapons |
| [`camera_view/`](camera_view/main.lua) | `hod.camera()`: this machine's view in stage pixels |
| [`solid_cells/`](solid_cells/main.lua) | `hod.solid_box`, `hod.solid_clear`, `hod.cell`: script-made terrain |
| [`equip_moves/`](equip_moves/main.lua) | an item that changes how its wearer moves: `hod.modifier` stats `jump`, `air_jumps`, `backdash`, `kick`, kept across stages with an `after_update` check |
| [`fused_ring/`](fused_ring/main.lua) | `hod.modifier` stat `ability.<name>`: one ring with the game's Thief Ring and Master Ring abilities, stacking with worn rings |
| [`venom_ring/`](venom_ring/main.lua) | `hod.attack_rule` `add_elements = {"poison"}` (enemies poisoned by the game's own rules) and `hod.add_status` (the wearer cursed now and then) |
| [`../lua/thrown_subweapon/`](../lua/thrown_subweapon/README.md) | a new sub-weapon whose throw is a script: `hod.claim_skill`, the `cast_fire` event, `hod.strike` and `hod.draw` |
| [`enemy_grab/`](enemy_grab/main.lua) | OpenHoD only: `hod.enemy_info`, `hod.grab`, `hod.throw`, `hod.release`, `hod.held` and the events `throw_hit` and `grab_end`: land on an enemy, ride it, throw it (spec v0.77); `hod.things`: lift a candle and throw it (v0.80) |
| [`held_spin/`](held_spin/hodmod.json) | a new character on Simon: `held` rules and looping `motions` make a hold-to-spin whip, kept on remote copies; its portrait and HUD head |
| [`input_tools/`](input_tools/main.lua) | `hod.input.hold_for` (the jump-kick input-order fix: Down a read after Jump in the air), `hod.input.history`, `hod.input.inject` and `hod.trace` into the mod log |
| [`late_art/`](late_art/main.lua) | draw a sprite only when `hod.sprite_ready`: art that loads late |
| [`debug_tools/`](debug_tools/main.lua) | Debug mode's draws `hod.debug.box` / `text` / `line` / `point` / `watch`, log levels and the tick / player columns (Mod Loader: Debug on, then Mod log…) |
| [`debug_inspect/`](debug_inspect/main.lua) | `hod.debug.fields`, `hod.debug.hooks`, `hod.debug.stats`, `hod.debug.mark` / `hod.debug.measure` and `hod.debug.net` (Debug option on for the last three), with an offline test |
| [`offline_test/`](offline_test/main.lua) | `hodtools test`: a mod's scripts run offline against its `tests/*.json` (no game), and `hod.debug.record` in debug mode for a recording that `hodtools test --from-log` turns into a test |
| [`hodtools_check/`](hodtools_check/README.md) | `hodtools check` / `build-hashes` and a script that checks every example here |

**Art from other games.** The player takes the files from their own copy; nothing of the other game is in the mod.

| Example | What it shows |
| --- | --- |
| [`csplus_art/`](csplus_art/hodmod.json), [`lamulana_art/`](lamulana_art/hodmod.json) | Cave Story+ and La-Mulana (Steam): the `png-game` source and a `rom-sprite` recipe that reads a picture sheet, by cells (Quote) or by a `.mdd` file's rects (Lemeza) |
| [`rks_art/`](rks_art/hodmod.json), [`rksf_art/`](rksf_art/hodmod.json) | Rosenkreuzstilette and Freudenstachel (Steam): the `dxlib-game` source and `dxlib-cells` (Spiritia, Grolla) |
| [`luna_art/`](luna_art/hodmod.json), [`gestalt_art/`](gestalt_art/hodmod.json) | Touhou Luna Nights and Gestalt: Steam & Cinder (Steam): the `pc-game` source and `pc-frames` (Sakuya, Aletheia) |
| [`lamulana2_art/`](lamulana2_art/hodmod.json) | La-Mulana 2 (Steam): `pc-frames` (Lumisa) and a `rom-sound` bank (`pc-wav`, her voice; needs ffmpeg) that a script plays |
| [`cotm_art/`](cotm_art/hodmod.json), [`cotm2_art/`](cotm2_art/hodmod.json) | Bloodstained: Curse of the Moon 1 and 2 (Steam): the `inti-game` source and `inti-osb` (Zangetsu, Dominique) |
| [`oos_art/`](oos_art/hodmod.json) | Castlevania: Order of Shadows (J2ME `.jar`): `j2me-frames` (Desmond) and a `rom-sound` bank of its music (`j2me-midi`) |
| [`pc98_rusty_art/`](pc98_rusty_art/hodmod.json) | Rusty (a PC-98 disk image): the `pc98-hdi` source and `pc98-tbl` (her thrown bird) |
| [`csplus_lamulana_icons/`](csplus_lamulana_icons/hodmod.json), [`rks_icons/`](rks_icons/hodmod.json), [`pc_icons/`](pc_icons/hodmod.json), [`lamulana2_icons/`](lamulana2_icons/hodmod.json), [`cotm_icons/`](cotm_icons/hodmod.json), [`oos_icons/`](oos_icons/hodmod.json) | item icons from the same games: `rom-icon` recipes that items name with `"icon": {"art": "<id>"}` |

The `*_art` ones share one pattern: a ring carries the sprite (`"art": {"art": "<id>"}`), and `main.lua` finds it with
`hod.data("assets").sprites["ring"].path` and draws it beside whoever wears the ring. The formats of the other games:
`docs/research/ROM_ART_RECIPES.md`.

**Format 1 only.**

| Example | What it shows |
| --- | --- |
| [`item_max_index/`](item_max_index/hodmod.json) | `item_slots` `max_index`: an item numbered below a limit of the game's code. OpenHoD has no such limit, so format 2 needs nothing for it |
| [`code_patch_module_func/`](code_patch_module_func/hodmod.json) | a `host-module-func` write that finds a function in a module. Only the tools' own mods may change code, and OpenHoD takes no code changes |
| [`builtin_update/`](builtin_update/hodmod.json) | Add takes a higher version of a mod that comes with the tools (only with that mod's own `uuid` and `id`) |

## What was checked, and what was not

Checked offline: every example is packed with `hodtools pack` (the Mod Loader's own read of the manifest, and
the engine's Lua check: "every script loads") and run through `hodtools check`. On OpenHoD they come out
"compatible"; the ones with art from another game "needs-files" until you choose your own copy. `tools/hodlib/test_example_packages.py`
puts the examples in the package as the Mod Loader does, with the games it finds on the PC.

Every example with a script has a `tests` folder and runs offline with `hodtools test <folder>`. Offline there is no camera, no enemy
and no picture is ever loaded, so `camera_view`, `enemy_grab`, `late_art` and the `*_art` ones only show that the script runs without an
error. Modifiers and solid cells are accepted but not seen working; holds, button reads and casts work.
