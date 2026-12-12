# {{title}}

An item mod (made with `hodtools new item {{id}}`): one new armour item, a copy of the Sandals, sold in the lobby
shop, with a script that raises ATK while it is worn. Based on `examples/silly_soma_item`.

| File | What it is |
| --- | --- |
| `hodmod.json` | The manifest: the `item_slots` row, the shop price, the name and description, and the `behaviour` block. Keys starting with `_` are notes. |
| `files/behaviour/main.lua` | The script: ATK up while the item is worn (checked in `after_update`). |
| `files/behaviour/settings.json` | The number (`atk_bonus`). |
| `luals/hod_api.lua`, `.luarc.json` | Editor autocomplete for `hod.*` (below). |

## Make it a mod

```
hodtools pack {{id}}
hodtools check {{id}}/{{id}}.hodmod
```

Add the `.hodmod` in the Mod Loader. Items are made on the player's PC from their own game files, so the mod carries
no game data.

## Other kinds (a weapon, a consumable, ...)

Change `kind` and copy a row of that kind's table (`from` + `row` + `check`; section 2.4 of
`docs/HODMOD_REFERENCE_FOR_AI.md` and `docs/research/ITEM_SLOTS_SPEC.md` list each kind's table, its offsets and
its index range; `hodtools items --type weapon` lists the game's rows). `tested_index` must be above the kind's official
indexes. A weapon's row sets its attack and sprites; a consumable's row is in the use-item table. For a row of your own
with no copy, use `"blank": true` with `set` / `fill` instead of `from` and `row`. Run `hodtools pack` after each change:
it says which key or number is wrong.

## Autocomplete (VS Code)

Install the **Lua** extension by sumneko (LuaLS), then open this folder. `.luarc.json` points LuaLS at
`luals/hod_api.lua`: every `hod.*` call, its arguments and the event names for `hod.on` show up as you type, with doc
text on hover, and a wrong argument count is underlined. Other LuaLS editors read the same `.luarc.json`. `luals/` is
for your editor only and is not packed.
