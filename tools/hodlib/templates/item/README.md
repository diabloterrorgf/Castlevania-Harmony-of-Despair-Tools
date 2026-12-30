# {{title}}

An item mod (made with `hodtools new item {{id}}`): one new armour item, a copy of the Sandals, sold in the lobby
shop, with a script that raises ATK while it is worn. Based on `examples/silly_soma_item`.

| File | What it is |
| --- | --- |
| `hodmod.json` | The manifest (format 2): the item, what it is a copy of, its name, description and shop price. Keys starting with `_` are notes. |
| `files/behaviour/main.lua` | The script: ATK up while the item is worn (checked in `after_update`). |
| `files/behaviour/settings.json` | The number (`atk_bonus`). |
| `luals/hod_api.lua`, `.luarc.json` | Editor autocomplete for `hod.*` (below). |

## Make it a mod

```
hodtools pack {{id}}
hodtools check {{id}}/{{id}}.hodmod
```

`hodtools` is `HoD Editor Files\tools\hodtools.exe` in the unzipped HoD Tools package.

In the Mod Loader's **Mods** list click **Add…** and pick the `.hodmod`, then **◀** and **Install**.
The mod runs on OpenHoD. Items are made on the player's PC from their own game files,
so the mod carries no game data.

## Other kinds (a weapon, a consumable, ...)

Change `kind` and `copy_of` to an item of that kind: `hodtools items --type weapon` lists the game's items. `set` changes
values by name, such as `{"attack": 40}` for a weapon or `{"power": 30, "mp": 5}` for a sub-weapon
(`docs/HODMOD_REFERENCE_FOR_AI.md` 2A.6 lists every name for each kind). Give it a picture with `icon` (a 16x16 `.png`) and a
weapon its own sprite with `art`. Run `hodtools pack` after each change: it says which key or value is wrong.

**Who may use it:** the characters under `characters`, each with the item in its `equips`. Nobody else can.

## Autocomplete (VS Code)

Install the **Lua** extension by sumneko (LuaLS), then open this folder. `.luarc.json` points LuaLS at
`luals/hod_api.lua`: every `hod.*` call, its arguments and the event names for `hod.on` show up as you type, with doc
text on hover, and a wrong argument count is underlined. Other LuaLS editors read the same `.luarc.json`. `luals/` is
for your editor only and is not packed.
