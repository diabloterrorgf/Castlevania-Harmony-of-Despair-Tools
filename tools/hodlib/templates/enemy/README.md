# {{title}}

An enemy mod (made with `hodtools new enemy {{id}}`): one new enemy, `{{dll}}`, a clone of the Bat made on the
player's PC from their own DLC 04. The Level Editor lists it under "From game mods" and levels can place it. Based on
`examples/mod_enemies` (`docs/HODMOD_REFERENCE_FOR_AI.md` 9.0 and 9.0a).

| File | What it is |
| --- | --- |
| `hodmod.json` | The manifest: the package, the `enemy_kit` (module-clone recipe, name, stats, Compendium text) and the `behaviour` block. Keys starting with `_` are notes. |
| `files/kit/portrait.png` | The Compendium picture. Replace it (any size). |
| `files/behaviour/main.lua` | The script that runs beside the Bat's code. |
| `files/packages/kit/data/{{id}}.txt` | A placeholder the package needs (at least one data file). |
| `luals/hod_api.lua`, `.luarc.json` | Editor autocomplete for `hod.*` (below). |

## Make it a mod

```
hodtools pack {{id}}
hodtools check {{id}}/{{id}}.hodmod
```

Add the `.hodmod` in the Mod Loader and turn it on: it makes the enemy's kit and host library on your PC. Then open
the Level Editor and place the enemy from the palette. A clash on the module name `{{dll}}` or the slot `{{slot}}`
with another mod is refused by the Mod Loader: change both in `hodmod.json` (the recipe, `enemies`, `behaviour`).
Change `stats`, `title` and `desc` freely. Levels name the enemy by the mod's `uuid` and the module name: keep both once
levels use it.

## Autocomplete (VS Code)

Install the **Lua** extension by sumneko (LuaLS), then open this folder. `.luarc.json` points LuaLS at
`luals/hod_api.lua`: every `hod.*` call, its arguments and the event names for `hod.on` show up as you type, with doc
text on hover. Other LuaLS editors read the same `.luarc.json`. `luals/` is for your editor only and is not packed.
