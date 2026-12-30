# {{title}}

A script mod (made with `hodtools new script {{id}}`): Lua scripts run by OpenHoD, using the `hod.*` API
(`docs/research/behaviour_api/BEHAVIOUR_API_SPEC.md`, explained in `docs/HODMOD_REFERENCE_FOR_AI.md` 10.3; 2A.8 says
what is different in format 2: items and characters are names and values, never numbers).

| File | What it is |
| --- | --- |
| `hodmod.json` | The manifest. The keys starting with `_` are notes and are ignored. |
| `files/behaviour/main.lua` | The script. It logs, heals each player at every stage start and logs once a second after load. |
| `files/behaviour/settings.json` | Numbers the script reads with `hod.data("settings")`. |
| `luals/hod_api.lua`, `.luarc.json` | Editor autocomplete for `hod.*` (see below). |

## Make it a mod

```
hodtools pack {{id}}             # writes {{id}}/{{id}}.hodmod (the Mod Loader's own checks run first)
hodtools check {{id}}/{{id}}.hodmod
hodtools test {{id}}             # runs the scripts offline against tests/*.json, if you add tests
```

`hodtools` is `HoD Editor Files\tools\hodtools.exe` in the unzipped HoD Tools package.

In the Mod Loader's **Mods** list click **Add…** and pick the `.hodmod`, then **◀** and **Install**.
The mod runs on OpenHoD. Before you
share it, set `author`, write the `summary`, and play it.

## Autocomplete (VS Code)

Install the **Lua** extension by sumneko (LuaLS), then open this folder (`File > Open Folder`). `.luarc.json` points
LuaLS at `luals/hod_api.lua`: every `hod.*` call, its arguments, the event names for `hod.on`, and the option
tables show up as you type, with the doc text on hover. Wrong argument counts and unknown names are underlined.
Other LuaLS editors (Neovim, Zed, Sublime LSP) read the same `.luarc.json`. `luals/` is for your editor only: it is
not packed into the `.hodmod`.
