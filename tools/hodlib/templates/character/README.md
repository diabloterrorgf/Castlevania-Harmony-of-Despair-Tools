# {{title}}

A character mod (made with `hodtools new character {{id}}`): a new playable character made on **Soma**, with its own
Lua script. It needs no DLC. It runs on OpenHoD, next to any number of other character mods.
`docs/HODMOD_REFERENCE_FOR_AI.md` 2A.5 is a full example and 2A.6 lists every key.

| File | What it is |
| --- | --- |
| `hodmod.json` | The manifest (format 2): the character, who it is made on, its stats, start weapon and pictures. Keys starting with `_` are notes. |
| `files/behaviour/main.lua` | The character's script: it finds the character with `hod.character("hero")` and acts on its players. |
| `files/art/menu/portrait.png` | The portrait for Character Select and the menus. A placeholder: replace it, then set `hud_icon` to where the head is. |
| `luals/hod_api.lua`, `.luarc.json` | Editor autocomplete for `hod.*` (below). |

## What this skeleton is not yet

It looks, moves and sounds like Soma. A finished character also has its own body sprite (`body`), voice (`voice`), skills
(`skill_list` or `growth`), items it may use (`equips`), and moves in its script. To make it on another of the game's
characters, change `host`, such as `"shanoa"`, and give it a start weapon that character can hold.

The head in the HUD (`hud_icon`) is required: nothing looks for it by itself. Give the part of the portrait that is the
head, `[left, top, right, bottom]` from 0 to 1, or a `.png` of its own.

## Make it a mod

```
hodtools pack {{id}}
hodtools check {{id}}/{{id}}.hodmod
```

`hodtools` is `HoD Editor Files\tools\hodtools.exe` in the unzipped HoD Tools package.

In the Mod Loader's **Mods** list click **Add…** and pick the `.hodmod`, then **◀** and **Install**.

## Autocomplete (VS Code)

Install the **Lua** extension by sumneko (LuaLS), then open this folder. `.luarc.json` points LuaLS at
`luals/hod_api.lua`: every `hod.*` call, its arguments and the event names for `hod.on` show up as you type, with doc
text on hover. Other LuaLS editors read the same `.luarc.json`. `luals/` is for your editor only and is not packed.
