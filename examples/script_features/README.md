# Script and loader features: short examples

Short, copyable examples of the engine and loader features added 2026-12-01 to 2026-12-03. They
are **not finished mods**: each is the smallest script or manifest that shows the call, with comments on where it goes
and what to watch for. Everything marked "after 0.6.1" needs a HoD proxy and tools newer than 0.6.1-SUPERALPHA.
**None of it has been tried in the game yet** (the engine checks listed in the spec are still owed).

Scripts are Lua (`main.lua`, as `files/behaviour/main.lua` in a `.hodmod`); the matching `hodmod.json` beside each is a
working manifest. Rules for every key: `docs/HODMOD_REFERENCE_FOR_AI.md`; every call:
`docs/research/behaviour_api/BEHAVIOUR_API_SPEC.md`.

| Example | What it shows | Added in |
| --- | --- | --- |
| [`chest_remove/`](chest_remove/hodmod.json) | `chest-items` recipe `remove`: take game items out of a chest | 5ffe649 |
| [`item_max_index/`](item_max_index/hodmod.json) | `item_slots` `max_index`: pin an item below an index the game code gates on | 5ffe649 |
| [`attack_cancel/`](attack_cancel/main.lua) | `attack` answer `cancel`, `hurt`'s `by` for native sub-weapons | 75082ee |
| [`camera_view/`](camera_view/main.lua) | `hod.camera()`: this machine's view in stage pixels | 75082ee |
| [`debug_tools/`](debug_tools/main.lua) | Debug mode's draws `hod.debug.box` / `text` / `line` / `point` / `watch`, log levels and the tick / player columns (Mod Loader: Debug on, then Mod log…) | follow-up B |
| [`input_tools/`](input_tools/main.lua) | `hod.input.hold_for` (the jump-kick input-order fix: Down a read after Jump in the air), `hod.input.history`, `hod.input.inject` and `hod.trace` into the mod log | follow-up B |
| [`offline_test/`](offline_test/main.lua) | `hodtools test`: a mod's scripts run offline against its `tests/*.json` (no game), and `hod.debug.record` in debug mode for a recording that `hodtools test --from-log` turns into a test | follow-up B |
| [`debug_inspect/`](debug_inspect/main.lua) | `hod.debug.fields`, `hod.debug.hooks`, `hod.debug.stats`, `hod.debug.mark` / `hod.debug.measure` and `hod.debug.net` (Debug option on for the last three), with an offline test | follow-up B |
| [`solid_cells/`](solid_cells/main.lua) | `hod.solid_box`, `hod.solid_clear`, `hod.cell`: script-made terrain | 6714b5a |
| [`equip_moves/`](equip_moves/main.lua) | `hod.modifier` stats `jump`, `air_jumps`, `backdash`, `kick`, kept across stages with an `after_update` sync | dce38b8 |
| [`fused_ring/`](fused_ring/main.lua) | `hod.modifier` stat `ability.<name>`: one ring with the game's Thief Ring and Master Ring abilities, stacking with worn rings (spec "Equipment abilities"; proxy after 0.7.0) | 2026-12-04 |
| [`venom_ring/`](venom_ring/main.lua) | `hod.attack_rule` `add_elements = {"poison"}` (enemies poisoned by the game's own rules) and `hod.add_status` (the wearer cursed now and then; spec "Statuses inflicted"; proxy after 0.7.0) | 2026-12-04 |
| [`../lua/thrown_subweapon/`](../lua/thrown_subweapon/README.md) | `cast_fire` event and `hod.claim_skill{kind = "subweapon"}`: a thrown sub-weapon as a Lua actor, the worked example from before | 30b0664 |
| [`hodtools_check/`](hodtools_check/README.md) | `hodtools check` / `build-hashes` and a script that checks every example here (request 6) | 5ffe649 |
| [`held_spin/`](held_spin/hodmod.json) | `held` rules and looping `motions` on a host character: hold-to-spin whip, kept on remote copies (request 7c) | 3f80a47 |
| [`late_art/`](late_art/main.lua) | draw a script sprite only when `hod.sprite_ready`: art that loads late (request 8) | ca031e2 |
| [`code_patch_module_func/`](code_patch_module_func/hodmod.json) | a `host-module-func` write that finds a leaf function, and Glyphs v9's Shanoa weapon gate (items A and C) | 5ec8b1b, eb31ef3 |
| [`builtin_update/`](builtin_update/hodmod.json) | Add takes a higher version of a built-in mod (item B) | cc9f4da |
| [`pc98_rusty_art/`](pc98_rusty_art/hodmod.json) | the `pc98-hdi` resources block and a `pc98-tbl` `rom-sprite` recipe (item F) | c7f9860 |
| [`rks_art/`](rks_art/hodmod.json), [`rksf_art/`](rksf_art/hodmod.json), [`rks_icons/`](rks_icons/hodmod.json) | the `dxlib-game` resources block (an installed Rosenkreuzstilette or Freudenstachel), a `dxlib-cells` `rom-sprite` recipe (Spiritia, Grolla) and `rom-icon` from both games (`ROM_ART_RECIPES.md` 15) | 2026-12-05 |
| [`luna_art/`](luna_art/hodmod.json), [`gestalt_art/`](gestalt_art/hodmod.json), [`pc_icons/`](pc_icons/hodmod.json) | the `pc-game` resources block (an installed Touhou Luna Nights or Gestalt: Steam & Cinder), a `pc-frames` `rom-sprite` recipe (Sakuya, Aletheia) and `rom-icon` from both games (`ROM_ART_RECIPES.md` 16) | 2026-12-05 |
| [`lamulana2_art/`](lamulana2_art/hodmod.json), [`lamulana2_icons/`](lamulana2_icons/hodmod.json) | the `pc-game` resources block for an installed La-Mulana 2 (Unity 2017.2), a `pc-frames` `rom-sprite` recipe (Lumisa: a set of Sprite Atlas sprites, `.../sprites/p/a2495e0f`), a `pc-wav` `rom-sound` bank (her voice) and `rom-icon` (the Leather Whip) (`ROM_ART_RECIPES.md` 16.3, 18.6) | 2026-12-06 |
| [`csplus_art/`](csplus_art/hodmod.json), [`lamulana_art/`](lamulana_art/hodmod.json), [`csplus_lamulana_icons/`](csplus_lamulana_icons/hodmod.json) | the `png-game` resources block (an installed Cave Story+ or La-Mulana), a `png-sheet` `rom-sprite` recipe (Quote by cells, Lemeza by a `.mdd`'s rects) and `rom-icon` from both games (`ROM_ART_RECIPES.md` 18) | 2026-12-05 |
| [`oos_art/`](oos_art/hodmod.json), [`oos_icons/`](oos_icons/hodmod.json) | the `j2me-jar` resources block (the player's own Castlevania: Order of Shadows `.jar`, either build, or the `.zip` of both), a `j2me-frames` `rom-sprite` recipe (Desmond), a `j2me-midi` `rom-sound` bank and `rom-icon` (`ROM_ART_RECIPES.md` 22) | 2026-12-05 |
| [`cotm_art/`](cotm_art/hodmod.json), [`cotm2_art/`](cotm2_art/hodmod.json), [`cotm_icons/`](cotm_icons/hodmod.json) | the `inti-game` resources block (an installed Bloodstained: Curse of the Moon or Curse of the Moon 2), an `inti-osb` `rom-sprite` recipe (Zangetsu, Dominique) and `rom-icon` from both games (`ROM_ART_RECIPES.md` 17) | 2026-12-05 |

Two of these are read-only: code patches are built-in only (`code_patch_module_func`), and `builtin_update` only works
real character also needs its art, portrait and text (`tools/charhost/make_test_character.py` makes a whole one).

## What was checked, and what was not

Checked offline, 2026-12-03: every example was packed with `examples/wasm/pack_hodmod.py` (the Mod Loader's own read of
the manifest, `item_slots` and behaviour block, and the engine's Lua 5.4 syntax check: "every script loads") and run
through `python tools/hodtools.py check`. `chest_remove` and `item_max_index` came out compatible. The examples with a script report "incompatible: made for  only" for the game build of this checkout, as the shipped
`examples/wasm/refectio` does: that is about the build's family, not the example.

Not checked: the scripts were never run in a game or in the proxy's test harness. Names and arguments are taken from
the spec and the reference; the engine headers have the final rules.
