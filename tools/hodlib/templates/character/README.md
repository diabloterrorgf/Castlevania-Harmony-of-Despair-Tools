# {{title}}

A character mod (made with `hodtools new character {{id}}`): a new playable character on the **Simon character host**
(a clone of Simon's player module built on the player's PC; needs Simon's DLC, package 15), with its own Lua script.
`docs/HODMOD_REFERENCE_FOR_AI.md` 9.1 ("Host characters") is the reference; `docs/research/CHARACTER_HOST_DESIGN.md`
the design.

| File | What it is |
| --- | --- |
| `hodmod.json` | The manifest: the `characters` entry, the package that makes the character's record (`def-clone` from the host, `fields`), and `behaviour.characters`. Keys starting with `_` are notes. |
| `files/behaviour/main.lua` | The character's script: it finds its own id in `hod.data("characters")` and acts on its players. |
| `files/packages/char/data/{{id}}.txt` | A placeholder the package needs (at least one data file). |
| `luals/hod_api.lua`, `.luarc.json` | Editor autocomplete for `hod.*` (below). |

## What this skeleton is not yet

It is the smallest character the Mod Loader accepts. A finished character also needs what 9.1 describes: its art and
voice (`seat_names`), menu pictures and text, a weapon table and the overlays that open the item tables to it (without a
weapon table it has no weapon), and its motions and states in the scripts. The other host templates are `soma`,
`charlotte`, `shanoa`, `maria` and `julius`: change `host` in the `def-clone` params and in `behaviour.characters`.

## Make it a mod

```
hodtools pack {{id}}
hodtools check {{id}}/{{id}}.hodmod
```

Add the `.hodmod` in the Mod Loader. Character seats 12-15 are shared by all character mods: yours takes `seat` 13 if
it is free, else the lowest free one (more than four need the roster, 9.1).

## Autocomplete (VS Code)

Install the **Lua** extension by sumneko (LuaLS), then open this folder. `.luarc.json` points LuaLS at
`luals/hod_api.lua`: every `hod.*` call, its arguments and the event names for `hod.on` show up as you type, with doc
text on hover. Other LuaLS editors read the same `.luarc.json`. `luals/` is for your editor only and is not packed.
