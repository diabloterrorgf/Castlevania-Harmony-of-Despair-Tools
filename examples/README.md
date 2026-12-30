# Examples for mod makers

| Folder | What is in it |
| --- | --- |
| [`script_features/`](script_features/README.md) | short mods (format 2 but for three), each showing one thing a script or a manifest can do |
| [`silly_soma_item/`](silly_soma_item/README.md) | a whole mod: an item with a Lua script |
| [`mod_enemies/`](mod_enemies/README.md) | a whole mod: a new enemy |
| [`wasm/`](wasm/README.md) | scripts in C, compiled to WebAssembly |
| [`lua/thrown_subweapon/`](lua/thrown_subweapon/README.md) | a new sub-weapon whose throw is a script |
| [`draw_helpers/`](draw_helpers/README.md) | a library for drawing in 2D and 3D |
| [`rom_art/`](rom_art/README.md) | art, icons and sounds from your own copy of another game |

`hodtools new <kind> <name>` makes a mod of your own to start from. The rules are in `docs/HODMOD_REFERENCE_FOR_AI.md`.

**To try one:** `hodtools pack <its folder> -o try.hodmod`, then `hodtools check try.hodmod`, then add the file in the Mod Loader. In the release package
`hodtools` is `HoD Editor Files\tools\hodtools.exe`; in the tools' source it is `python tools/hodtools.py`. Python scripts named here (those under `tools/`,
`make_example.py`, `pack_hodmod.py`, tests) need that source, so the commands of `rom_art/` do too.
