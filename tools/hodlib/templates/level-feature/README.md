# {{title}}

A level feature mod (made with `hodtools new level-feature {{id}}`): new collision shapes the Level Editor offers,
drawn as bodies inside a 16x16 cell, with no script needed. `docs/HODMOD_REFERENCE_FOR_AI.md` 10.4 and 10.5 are the
reference (Enhanced Level Editor Features is the worked example).

| File | What it is |
| --- | --- |
| `hodmod.json` | The manifest; `behaviour.collision_shapes` lists three shapes (a half block, a one-way ledge, a pool edge). Keys starting with `_` are notes. |
| `files/behaviour/main.lua` | A script that only logs; replace it when you want behaviour. |
| `luals/hod_api.lua`, `.luarc.json` | Editor autocomplete for `hod.*` (below). |

## Make it a mod and use it

```
hodtools pack {{id}}
hodtools check {{id}}/{{id}}.hodmod
```

Add the `.hodmod` in the Mod Loader and turn it on. The Level Editor's collision list then shows a "Shapes: {{title}}"
group. A level that paints one of the shapes needs this mod (by `uuid`) to start: keep the `uuid` and the shape ids
once levels use them. Change `rects` (or use a `mask` of 16 strings) to draw other bodies; the Mod Loader's rules
(a body within 4 rows of a half, 64 shapes, ids unique) are in 10.5. Needs a HoD proxy with `hodkinds`.

## Autocomplete (VS Code)

Install the **Lua** extension by sumneko (LuaLS), then open this folder. `.luarc.json` points LuaLS at
`luals/hod_api.lua` with every `hod.*` call and the event names for `hod.on`, and doc text on hover. Other LuaLS
editors read the same `.luarc.json`. `luals/` is for your editor only and is not packed.
