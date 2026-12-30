# Autocomplete for `hod.*` scripts (VS Code and other LuaLS editors)

The tools ship Lua annotations for the whole behaviour API: every `hod.*` call with its arguments and return values,
the option tables (`hod.strike{...}`, `hod.modifier{...}`, ...), the event names for `hod.on(event, fn)` with the
arguments each handler gets, and the constants (`hod.elements`, `hod.item_kinds`, ...). The editor shows them as you
type, shows the doc text on hover and underlines a wrong argument count or an unknown name.

An enemy's own script (`hod.enemy`, `me:...`, `docs/ENEMY_LUA_GUIDE.md`) is not covered: the editor underlines its names although they are right.

They show the `api 1` form of each call. In a format 2 mod's script (`api 2`) some calls take an item or character by name, and events such as
`cast` give one table: the hover text says so for the calls, and `docs/research/behaviour_api/SCRIPT_VALUES.md` has the list. The editor may
underline such a call although it is right. Calls and events marked OpenHoD don't exist on the HoD proxy.

The annotations are made from the API spec (`docs/research/behaviour_api/BEHAVIOUR_API_SPEC.md`, its "API index"
section) by `tools/hodlib/luals_gen.py`; the file is `luals/hod_api.lua` (in the package: `docs\luals\hod_api.lua`).

## The easy way: `hodtools new`

```
hodtools new script my-mod
```

makes a mod folder with `luals/hod_api.lua` and `.luarc.json` already in it (kinds: `script`, `item`, `enemy`,
`character`, `level-feature`). Open that folder in the editor and it works.

## VS Code

1. Install the extension **Lua** by *sumneko* (`sumneko.lua`; it is LuaLS).
2. Open your mod's folder (`File > Open Folder`). For a mod that was not made by `hodtools new`, copy the `luals`
   folder (from a new skeleton, or `docs\luals\` in the package) into it and add this `.luarc.json`:

   ```json
   {"runtime.version": "Lua 5.4", "workspace.library": ["luals"], "diagnostics.disable": ["lowercase-global"]}
   ```
3. Type `hod.` in a `.lua` file.

To get it in every folder without copying: in VS Code's user settings set `Lua.workspace.library` to a list holding
the full path of the package's `docs\luals` folder, and `Lua.runtime.version` to `Lua 5.4`.

## Other editors

Any editor with LuaLS (Neovim's `lua_ls`, Zed, Sublime LSP, Helix, Emacs lsp-mode) reads the same `.luarc.json` in the
folder you open. Without a `.luarc.json`, add the `luals` folder to the server's `workspace.library` setting.

## Why there is no extension of our own

LuaLS reads plain annotation files, so a VS Code extension would only repeat `.luarc.json` and add something to build,
sign, publish and keep in step. The annotation files and `.luarc.json` do the same job in every editor.

## After the API changes

The annotations follow the spec's API index. A new `hod.*` call (or event, or option key) gets one line there; a new call or constant also needs `gen_hod_names.py` run first. Then:

```
python -I tools/hodlib/luals_gen.py           # rewrites tools/hodlib/luals/hod_api.lua
python -I tools/hodlib/luals_gen.py --check   # exits 1 when it is out of date or the index and the engine disagree
```

`--check` also compares the index with `hod_names.json` (the engine's own list of names), so a call added to the engine
and not to the index is reported.
