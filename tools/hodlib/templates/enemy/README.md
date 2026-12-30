# {{title}}

An enemy mod (made with `hodtools new enemy {{id}}`): one new enemy, `enemy1`, a copy of the Bat made on the
player's PC from their own DLC 4. It runs in OpenHoD only. The Level Editor lists it under "From game mods" and levels can place it. Based on
`examples/mod_enemies` (`docs/HODMOD_REFERENCE_FOR_AI.md` 2A.6).

| File | What it is |
| --- | --- |
| `hodmod.json` | The manifest (format 2): the enemy, what it is a copy of, its name, stats and Compendium text. Keys starting with `_` are notes. |
| `files/kit/portrait.png` | The Compendium picture. Replace it (any size). |
| `files/behaviour/main.lua` | The script that runs beside the Bat's code. |
| `luals/hod_api.lua`, `.luarc.json` | Editor autocomplete for `hod.*` (below). |

## Make it a mod

```
hodtools pack {{id}}
hodtools check {{id}}/{{id}}.hodmod
```

`hodtools` is `HoD Editor Files\tools\hodtools.exe` in the unzipped HoD Tools package.

In the Mod Loader's **Mods** list click **Add…** and pick the `.hodmod`, then **◀** and **Install**. It makes the enemy on your PC. Then open the Level Editor and
place the enemy from the palette. The id `enemy1` is the mod's own: change it in `hodmod.json` and in the script's filter
as you like, another mod may have the same one. Change `stats`, `name` and `description` freely. Levels know the enemy by
its `uuid`: keep it once levels use it.

## Autocomplete (VS Code)

Install the **Lua** extension by sumneko (LuaLS), then open this folder. `.luarc.json` points LuaLS at
`luals/hod_api.lua`: every `hod.*` call, its arguments and the event names for `hod.on` show up as you type, with doc
text on hover. Other LuaLS editors read the same `.luarc.json`. `luals/` is for your editor only and is not packed.
