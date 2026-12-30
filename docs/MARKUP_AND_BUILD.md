# Making a .hodmod: markup and build guide

_License: CC BY-SA 4.0 (`LICENSE-docs`). The code examples in this guide are free to copy into your own mods without any conditions._

> **For a new mod, read `HODMOD_REFERENCE_FOR_AI.md` instead: write format 2 for OpenHoD (its section 2A; `hodtools new` makes a working
> start).** This guide is the background of **format 1**, the way mods were made for the older PC build of the game and its HoD proxy
> (`dxgi.dll`). It is kept for mods that already exist. Three things in it don't hold for a new mod: OpenHoD refuses memory and code writes
> (`groups`), it needs no proxy, and **any mod may bring Lua or WebAssembly scripts** (`behaviour`, in format 2 `scripts`), which is how a mod changes
> what happens in the game. Where the two texts differ, the reference is right.

This guide is for someone (or their AI) who wants to make a game mod for Castlevania: Harmony of Despair that the HoD
Mod Loader can run. It assumes no access to the people who wrote the tools. Everything here was checked against the
code on 2026-11-24. **The code is the source of truth.** When this guide and the code disagree, the code wins, and the
file:line references show where to look.

Main files (all under `tools/`):

| File | What it holds |
| --- | --- |
| `hodlib/hodmod.py` | the manifest parser (`parse_manifest`), the zip reader (`Patch`), the fit check (`check`), the memory writer (`Session`) |
| `hodlib/recipes.py` | table-edit recipes (files made from the player's own game files) |
| `hodlib/opd.py` | the `opd-append` sprite recipe |
| `hodlib/resrecipes.py` | resource recipes (files made from the player's own disc or ROM of another game) |
| `hodlib/resources.py` | the `resources` block (which files to take from that disc or ROM) |
| `hodlib/modpackage.py` | the `packages` block (whole content packages, installed like chapters) |
| `hodlib/playerhost.py`, `hodlib/cotmkit.py` | the two built-in-only package exceptions (Nathan, the Catacombs enemies) |
| `modloader/hodmods.py` | the Mod Loader's rules: what a mod may use, order, status, proxy gates |
| `modloader/modloader.py`, `modloader/modlist.py` | starting the game (environment variables), mod lists and the set code |
| `make_hodmods.py` | how the tools' own mods are built (good worked examples) |
| `hodproxy/*.h`, `hodproxy/hodproxy.cpp` | the HoD proxy (`dxgi.dll` next to the game) |

Line numbers are as of this writing. They will drift, so search for the named function or constant if a line is off.

---

## 1. What a .hodmod is

A `.hodmod` is a zip file:

```
hodmod.json          the manifest (UTF-8 JSON), required
files/...            files the mod carries (optional): its own art, a whole replacement file, package files
```

Limits (`hodmod.py:134-137`, checked in `Patch.__init__`, `hodmod.py:1168-1195`):

- the zip: at most 64 MB (`MAX_ZIP`);
- unpacked: at most 128 MB in all (`MAX_UNPACKED`);
- at most 256 zip entries, `hodmod.json` and any folder entries included (`MAX_ENTRIES`);
- every entry except `hodmod.json` must be under `files/`, with no `..` part and no leading `/`;
- a carried overlay file must match its `sha256` exactly.

A .hodmod is **data only**. It never carries code that runs. It names the Mod Loader's own functions it needs
(`needs`) and gives their inputs. The loader decides which functions a mod may use (section 3).

### 1.1 What a mod can change

There are four ways a mod changes the game. A mod uses only the ones it names in `needs`.

1. **Memory writes** (`groups`): small, guarded byte changes in the running game's memory. The Mod Loader writes them
   with `WriteProcessMemory` after it starts the game. Nothing on disk changes.
2. **Game files** (`overlays`): the mod's version of a game data file. It is either carried whole (`file`) or made on
   the player's machine by a recipe from the player's own copy (`build`).
   The file is served at run time (by OpenHoD itself, on the older PC build by a HoD proxy with file redirects, section 13). No game file
   is ever changed on disk; where nothing can serve it, the mod is incompatible.
3. **Packages** (`packages`): whole new DLC content packages, installed the way chapters are, under package numbers
   the loader picks.
4. **Proxy features** (`features`): things the HoD proxy does inside the game for the mod. This is **built-in mods
   only** (section 3).

---

## 2. The manifest: top-level fields

The parser is `parse_manifest` (`hodmod.py:836-1162`). Unknown top-level keys are ignored, but don't rely on that.

| Field | Required | Type and limits | Meaning |
| --- | --- | --- | --- |
| `format` | yes | `"hodmod"` | |
| `format_version` | yes | `1` | This guide's format. `2` is the format for new mods (the reference, 2A). A higher number says "made for a newer Mod Loader". |
| `uuid` | yes | a random UUIDv4, lower case | **The mod's identity.** A mod without one is refused. Make it once with `tools/hodlib/identity.py --mint` and keep it in every version. |
| `id` | yes | `^[a-z0-9][a-z0-9-]{0,39}$` (`ID_RE`, `hodmod.py:466`) | The mod's file and folder name. An added mod with the id of a built-in one is refused (`hodmods.py` `add`). |
| `version` | no (1) | whole number, 1 to 1,000,000 | Your mod's own version. Raise it with every change. |
| `needs` | yes | non-empty list of capability names (section 3) | Every Mod Loader function the mod uses. Unknown names: "update the tools". |
| `title` | no (id) | text, at most 80 characters, no control characters | |
| `summary` | no | text, at most 600 characters | Shown in the loader. |
| `author` | no | text, at most 80 characters | |
| `made_with` | no | `{"tool": ..., "version": ...}` | Tool stamp (cut to 40 and 24 characters: `version.py:56`). |
| `online` | no (`"same-set"`) | `"same-set"`, `"local-only"` or `"safe"` | Read, but decides nothing any more: the mod's parts do (section 3.4). |
| `backup` | no | list, only `"saves"` (`BACKUPS`, `hodmod.py:465`) | The loader backs up every save profile each time the mod is turned on. |
| `warning` | no | text, at most 600 characters | Shown before the mod is turned on. |
| `touches` | no | list of up to 32 strings (80 characters each) | Free-form names of what you change. Two enabled mods with the same string are reported as a conflict (`conflicts`, `hodmod.py:2097`). |
| `requires` | no | list of up to 32 mod ids | "needs the patch X on too". |
| `conflicts` | no | list of up to 32 mod ids | "can't be on together with X". |
| `loader` | no | `{"max_stages": 32-99, "max_packages": 31-99, "shared_chapters": bool}` | Parsed and checked, but unused: the Mod Loader applies none of these limits, and it never gives two chapters one number, whatever `shared_chapters` says. Leave it out. |
| `options` | no | up to 24 (below) | Choices the player makes with the gear button. |
| `builds` | no | up to 16 (section 5) | Game builds the mod was made and tested for. |
| `overlays` | no | up to 64 (`MAX_OVERLAYS`; section 7) | Game files the mod changes or adds. Needs `file-overlay`. |
| `resources` | when `needs` has `resources` | object (section 9) | Files to take from the player's own disc or ROM. |
| `packages` | when `needs` has `packages` | list of 1 to 4 (section 11) | The mod's own content packages. |
| `features` | no | list of up to 7, one per feature id (section 12) | HoD proxy features. Built-in mods only. |
| `groups` | see below | list (section 6) | Memory and code writes. |

**`groups` count rule** (`hodmod.py:1070-1073`): 1 to 64 groups, except that a mod with overlays, features, resources
or packages may have none. A mod with none of those must have at least one group. `"groups": []` is fine for an
overlay-only mod.

**`needs` must match what is used.** Each part checks it:
- overlays need `file-overlay`;
- each recipe kind needs its own capability (`RECIPES`, `hodmod.py:428-436`);
- `resources` and `packages` need their names, in both directions (a block without the name is refused, and so is the
  name without the block);
- each feature needs its own id;
- groups need `memory-patch` (guest-module writes) or `code-patch` (host writes).

### 2.1 Options and conditions

```json
"options": [{"id": "frames", "label": "Kick frames", "default": "new",
             "choices": [{"value": "new", "label": "..."}, {"value": "slide", "label": "..."}]}]
```

- `id`: `^[a-z0-9_-]{1,20}$` (`OPT_RE`).
- 1 to 8 `choices`, each `{value, label}`. A value is 1 to 40 characters from `A-Za-z0-9_-.` and space. Labels are at
  most 80 characters.
- `default` must be one of the values.

**`enabled_if`** (on overlays and groups) is a string of conditions joined by commas. All of them must hold.
Three forms exist (`hodmod.py:492-494`, `_conds` at 557):

| Form | Where allowed |
| --- | --- |
| `option=value` | overlays, groups, write value maps |
| `res.<source>=ready` or `res.<source>=absent` | overlays only. `<source>` must be one of the mod's **optional** resource sources (`hodmod.py:1024-1028`). |
| `dlc.<NN>=installed` or `dlc.<NN>=absent` | overlays only. `NN` must be an official DLC package number (`gamepaths.OFFICIAL_NAMES`: 01-04, 07, 11-16, 28, 29). |

Groups and write values that name `res.` or `dlc.` are refused (`_group_conds`, `_write_conds`, `hodmod.py:573-620`).

---

## 3. The Mod Loader's rules

### 3.1 Capabilities

`CAPABILITIES` (`hodmod.py`) lists every function a mod may name in `needs`. The full table is the reference's 2.1; these are the ones this
guide uses:

| Capability | What it allows | Third-party mods |
| --- | --- | --- |
| `memory-patch` | data writes inside a game module (`guest-module` targets) | **yes** |
| `file-overlay` | overlays (game files changed or added) | **yes** |
| `sprite-edit` | the `opd-append` recipe (and `card-icon-art`) | **yes** |
| `table-edit` | the table-edit recipes (section 8) | **yes** |
| `resources` | the `resources` block | **yes** |
| `sotn-convert`, `ooe-convert`, `dos-convert`, `por-convert`, `cotm-convert` | resource recipes reading a SotN disc, an OoE, Dawn of Sorrow or Portrait of Ruin ROM or a CotM ROM | yes, but every kind's outputs are fixed (section 10) |
| `packages` | the `packages` block | **yes**, standalone content only (section 11) |
| `behaviour` | scripts (Lua, WebAssembly) and level kinds: the reference, 10.3 to 10.5 | **yes** |
| `item-slots`, `text-keys`, `character-layout` | items, text and skill sets by name: the reference, 2.4, 10.6, 2.6 | **yes** |
| `code-patch` | writes to program code (`host-*` targets) | **no**: built-in only |
| `collision-shapes`, `nathan-dss`, `card-icon` | HoD proxy features (the Glyphs, Shield Rod and Familiars features are retired: those mods run as behaviour scripts) | **no**: built-in only |

**Built-in only** means the mods that come with the tools (`tools/modloader/mods/`). The rule is in
`hodmods.Mods.allowed` (`hodmods.py:41-47`): `CODE = {"code-patch"} | set(hodmod.FEATURES)`, and an added mod gets every
capability except `CODE`. `scan` marks such a mod "incompatible" before checking anything else (`hodmods.py:191-197`).

Two more built-in-only cases are checked in `scan` (`hodmods.py:198-206`):
- a package with a `player_module`: the Nathan exception (section 11.3);
- a package that makes shot modules (`dll/shot/...`): the Catacombs exception (section 11.3).

Added mods live in `<loader data>/hodmods/` (the loader's `loader_data` folder next to `modloader.py`). Drop a .hodmod
on the Mod Loader's page, or POST its bytes to `/api/hodmods/upload`.

### 3.2 Order and stacking

Mods that are on change game files **in the list's order, top first**. Each mod's overlay starts from the file as the
mods above it left it (`Stack`, `hodmod.py:1662`).
- A **carried whole file** (`file`) throws away earlier changes, so it must come first: if a mod above already changed
  the file, the overlay is refused ("put it above X in the list", `hodmod.py:1917-1920`).
- **Only one mod may add a given new file** (`hodmod.py:1841-1843`, `1885-1887`).
- Recipes of `COMPOSING_KINDS` are designed to stack in any order and still count as tested on top of each other:
  `chest-items`, `card-icon-art`, `item-icon-art`, `rom-icon`, `sotn-card-icon`, `text-add`, `enemy-drops`, `table-bits`, `font-glyphs`
  (`hodmod.py`, `COMPOSING_KINDS`).

### 3.3 Status

`check` (`hodmod.py:1971-2094`) gives each mod one status:

- **compatible**:
  - for a mod that only changes game files, every file came out of the game's own copy as tested (`expect_sha256` in,
    `sha256` out);
  - for a mod with groups or features, the game's build is one named in `builds` and nothing else differs. If that
    build is marked `"tested": false`, the loader adds "not yet tested in the game".
- **potential** ("may not work"): an unknown build of a known family, or a file made from another version, or on top
  of another mod's version. Every pattern and guard is still checked.
- **needs-files**: the mod's resource files are not taken from the player's disc or ROM yet.
- **needs-clone-building**: Nathan and the Catacombs enemies only.
- **incompatible**: the reason says why.

`scan` adds the proxy gates (`hodmods.py:215-241`). A mod is incompatible when it needs something the tools' HoD proxy
(`tools/bin/hodproxy/dxgi.dll`) doesn't have:
- `dlc:` targets, `new` files or resource-recipe overlays need file redirects (the bytes `hodredirects 1` in the
  proxy);
- a new file in a folder the game lacks needs `hodredirects new-folders`;
- a hub feature needs the feature hub with that feature's id.

### 3.4 Online play

**Characters are free, every other mod that changes what others experience must be the same on all PCs** (since 2026-12-23; it
replaces "no mod restricts online play" of 2026-11-23). OpenHoD refuses a joining player whose mods differ and says which.

What the mod's parts do decides (`tools/hodlib/modmatch.py`), not `online`: that key is still read and changes nothing. Free are a
mod's own characters with what only they use, changes to the game's characters themselves, and pictures, sounds, music and texts. A player without a mod's new character sees one of the
game's own in its place. The full list, and how a character mod stays
free, is in `HODMOD_REFERENCE_FOR_AI.md` 2.2. The mods every player needs are also what a mod list's **set code** is made of, with
their options. Files taken from a player's own disc or ROM are never part of the
set code (`resources.py` docstring, `modloader.py:1757-1759`).

---

## 4. Targets and paths

- **A game-data path** is `data/...`: 1 to 200 characters from `A-Za-z0-9_-./`, with no empty, `.` or `..` part
  (`TARGET_RE`, `_data_path`, `hodmod.py:471, 687-695`). The loader keeps it **lower case** (the game finds files in
  any case).
- **A file of an installed official DLC package** is `dlc:NN/data/...`, NN being its package number (`DLC_TARGET_RE`,
  `hodmod.py:474`).
  - Only table-edit or resource recipes may make such a target (`hodmod.py:925-929`).
  - It is served only through the proxy's redirects, from the loader's folder (a `content:` row). The DLC's own copy is
    never changed.

---

## 5. builds and families

```json
"builds": [{"name": "harmonyrecomp-v0.6.0-2d977c2", "family": "harmonyrecomp", "sha256": "", "tested": true}]
```

- `family`: `"dojutsu"` or `"harmonyrecomp"` (mods from before December 2026 have another word for it, which is still read), recognised by marker strings in the exe (`gamepaths.FAMILY_MARKERS`).
  `builds` is about the older PC build only; OpenHoD doesn't ask for it. Dojutsu support was dropped.
- `name`: at most 60 characters. Builds the loader knows by sha256 are in `KNOWN_BUILDS` (`hodmod.py:143-148`).
  - The older PC build's setup compiles the exe on each player's PC, so its hash differs on every PC. The loader names such a
    build by its release tag, `harmonyrecomp-v0.6.0` (`Exe._load`, `hodmod.py:1264-1274`).
  - Without title update 2 (no `default.xexp` in the game data), the name gets `-no-title-update` appended.
  - **List both `harmonyrecomp-v0.6.0-2d977c2` (source build) and `harmonyrecomp-v0.6.0` (setup build).** The built-in mods do.
- `sha256` (optional, 64 hex digits): a build the loader doesn't know, recognised by its hash.
- `tested`: whether you tried it in the game.

What the list does:
- A mod with **groups** is "compatible" only on a listed build. On another build of the same family it is "potential",
  and all its patterns and guards are still checked.
- A mod with **features** and no groups must run on a listed build, or it is refused (`hodmod.py:2015-2020`).
- A mod that **only changes game files** doesn't depend on the exe at all.

---

## 6. groups: memory and code writes

```json
"groups": [{"id": "kick", "when": "module:dllCharlotte.dll", "families": ["harmonyrecomp"], "enabled_if": "frames=new",
            "all_or_nothing": true,
            "writes": [{"id": "can-kick", "target": {...}, "value_kind": "u32be",
                        "expect": "0x831C5560", "write": "0x831C5118", "what": "..."}]}]
```

Group fields (`hodmod.py:1076-1161`):

| Field | Rules |
| --- | --- |
| `id` | text, at most 40 characters, unique in the mod |
| `when` | `"early"` or `"module:<module>"` (one of `MODULES`, any case) |
| `families` | non-empty subset of the families (default: all) |
| `enabled_if` | option conditions only |
| `all_or_nothing` | default true (module groups): write only when every write shows its guard or is already in. With false, each write that shows its guard is written (`Session._run`, `hodmod.py:2435`). |
| `writes` | 1 to 256 |
| `late_if_set` | early groups that change the exe's code only (below) |

Write fields:

| Field | Rules |
| --- | --- |
| `id` | text, at most 40 characters (the full id is `<group>/<write>`) |
| `expect` | the bytes that must be there before writing (the guard) |
| `write` | the new bytes, the same length; or a map `{"<conditions>": value, ...}` of 1 to 8 entries, one picked by the chosen options (none matching: that write is skipped) |
| `value_kind` | optional `"u32be"`: `expect` and `write` are numbers (0 to 0xFFFFFFFF, or `"0x..."` strings) written as 4 big-endian bytes, as the game's data is |
| `target` | where (below) |
| `what` | text, at most 200 characters: say what the bytes mean |

- Plain values are hex strings (spaces allowed), 1 to 64 bytes (`MAX_WRITE`).
- With `value_kind: "u32be"`, a value may instead be `{"overlay": "<an opd-append overlay of this mod>", "new_anim": n}`:
  the number that recipe's n-th new animation gets in the file as finally made (it works on any version of the
  sprite file).

### 6.1 Target kinds

`_target`, `hodmod.py:648-684`; modules in `MODULES`, `hodmod.py:158-172` (every playable character's module, with its
guest image base, size, code start and code size).

| Kind | Fields | Capability |
| --- | --- | --- |
| `guest-module` | `{"module": "dllCharlotte.dll", "rva": "0x30F8"}`: data inside a game module, rva from the module's image base | `memory-patch` |
| `host-rva` | `{"rva": {"<build name>": "0x..."}}`: the exe's code at a known offset, for listed builds only | `code-patch` |
| `host-aob` | `{"aob": "b8 98 03 ?? ??", "occurrence": 1, "of": 1, "offset": 0, "rva": {...}}`: a byte pattern anywhere in the exe's code | `code-patch` |
| `host-func` | `{"guest_func": "0x82414180", "aob": ..., "occurrence", "of", "offset", "rva"}`: a pattern inside the host function that implements that guest function (found through the exe's function map) | `code-patch` |
| `host-module-func` | `{"module": "dllCharlotte.dll", "guest_func": "0x831CB278", "aob": ..., ...}`: a module's code, which runs as x86 in its own library `harmonyrecomp_<module>.dll` next to the exe | `code-patch` |

Limits:
- `rva` maps hold up to 16 builds, each offset 0x1000 to 0x7FFFFFFF;
- `aob` is 4 to 64 bytes, with `??` for any byte;
- `of` is 1 to 64, and `occurrence` 1 to `of`;
- `offset` is 0 to 63;
- `guest_func`: 0x82000000 to 0x8FFFFFFF (host-func), or inside the module's code range (host-module-func).

Safety rules:
- **A guest-module write must stay in the module's data:** not in its code range, not past its image
  (`hodmod.py:678-682`).
- **Host writes change at most 4 consecutive bytes** (one immediate or displacement: `HOST_SPAN`). The exception is a
  write found through its function (`host-func`, `host-module-func`), which may rewrite up to 64 bytes (`FUNC_SPAN`) but
  must stay inside that function (`_inside_func`, `hodmod.py:1449-1459`). Such a long write is not atomic, so use it
  only for code that can't be running while it goes in (`hodmod.py:1123-1127`).
- **Host writes are early only.** They can't take recipe values.
- A known `rva` counts only where the whole pattern is found there too, and only for patterns with `of: 1`. Otherwise
  the loader searches (`resolve_host`, `hodmod.py:1401-1446`). The pattern must be found exactly `of` times.
- Every write is checked against `expect` right before it is written, and read back after.

### 6.2 Timing

- **`early`**: written as soon as the game process exists and its exe is mapped, long before the menus. The Mod Loader
  must start the game itself for this.
  - `host-module-func` writes go in when the game loads that module's library (the first stage with that character).
  - If one write of a patch fails, the ones already in are put back, last first. So list writes in an order where each
    step on its own is harmless.
- **`module:<name>`**: written each time that module loads (stage start), once its data shows the guards, and again
  after it is unloaded and loaded again.
  - If the data shows neither the guard nor your value for over 5 s, the mod fails: "data is not what this patch was
    made for" (`hodmod.py:2447-2453`).
  - **Keep the Mod Loader open while playing:** it puts these in as stages load (`modloader.py:545-550`).
- **`late_if_set`** (early groups that change the exe's code): `{"guest": "0x8291E35C", "size": 1-8, "what": "...",
  "equals": "<write id of this group>", "then_nonzero": "0x...", "fail": "..."}` (`hodmod.py:1138-1157`).
  - `guest` is an address the game sets (from zero) once it has run the patched boot code. If it is already set when
    the loader is ready to write, the mod reports "too late" instead of writing.
  - `equals`: after the game sets the address, it must hold that write's value.
  - `then_nonzero`: an address that must become non-zero within 30 s, or `fail` is shown.

---

## 7. overlays: game files

```json
{"id": "chest", "target": "data/stage/stage00_00_set_hard.dat",
 "build": {"kind": "chest-items", "params": {...}},          (or "file": "files/<path>", one of the two)
 "expect_sha256": "<the game's own file>", "sha256": "<the result you tested>",
 "new": false, "enabled_if": "..."}
```

Rules (`hodmod.py:914-963`):

- `id`: text, at most 40 characters. `target`: a game-data path or `dlc:NN/data/...` (section 4).
- **Exactly one** of `file` (a file under `files/` in the zip, which replaces the whole target) or `build` (a recipe).
- **`sha256`** (always) is the file as you tested it.
- **`expect_sha256`** is the file the recipe or file replaces: the game's own, or the previous overlay's result when
  several of your overlays build one file in turn.
- **`new: true`** marks a file the game doesn't have:
  - It has **no** `expect_sha256`.
  - Table-edit recipes can make one only by `table-row` (not append mode) or `def-clone`, and only inside an
    official DLC package (`dlc:NN/...`). Their recipe must pin its source with `from_sha256`
    (`hodmod.py:948-956`).
  - For a resource recipe, the kind decides whether its output is new, and `new` must agree (`hodmod.py:942-947`).
- **A resource recipe can't read a file the same mod also changes** (`hodmod.py:1964-1967`). Table-edit and
  opd-append recipes are different: several overlays may build on one file in turn (section 3.2).
- **Installed content packages are checked.** If one carries the same path, the overlay is refused, because the game
  might read the package's copy instead (`shadowing_packages`, `hodmod.py:1741`).

How a result is judged (`_overlays`, `hodmod.py:1802-1968`):
- made from the game's own file, with a matching result: as tested, "compatible";
- a mismatch, or a file made on another mod's version: "potential", with a note;
- a new file: its pinned sources (`from_sha256`) must match for "compatible".

### 7.1 opd-append (capability sprite-edit)

This recipe adds frames and animations to a sprite file (`.opd`). It is checked in `hodmod.py:798-833` and run by
`opd.build` (`opd.py:66`).

```json
{"kind": "opd-append",
 "frames": [{"copy": 139, "boxes": [[-10, -42, 16, 20], [-7, -18, 14, 26]]}],
 "anims": [{"like": 25, "keys": [["new:0", 12]]},
           {"like": 25, "frames": ["new:1", "new:2"],
            "timing_from": {"file": "data/opd/player/soma/p_soma.opd", "anim": 40}}]}
```

- The target must be a `.opd`. You can give up to 32 frames and up to 32 anims (at least one of either).
- A frame copies frame `copy` of the file, with up to 8 hitboxes `[x, y, w, h]` (each -32768 to 32767).
- An animation copies animation `like`'s record. It has either:
  - `keys`: 1 to 64 `[frame, ticks]`; or
  - `frames` (1 to 16) plus `timing_from` `{file, anim}`: the frames cycled over another sprite's key timings.
- A frame reference is a number of the file, or `"new:k"` (the recipe's k-th new frame), so the recipe works however
  many frames the file has.
- Use `{"overlay": id, "new_anim": n}` in a u32be write to point game data at the new animation (section 6).

---

## 8. Table-edit recipes (capability table-edit)

These live in `recipes.py`: kinds are in `KINDS` at line 99, parsing in `parse` at 203, the full docstring at
lines 1-93. They make the mod's version of a game table or stage file from the player's own copy, so the mod carries
none of the game's files. Overlay form: `{"kind": ..., "params": {...}}` and nothing else.

Which targets each kind may make (`RECIPE_TARGETS`, `hodmod.py:439-458`):

| Kind | Target |
| --- | --- |
| `chest-items` | `data/stage/stageNN_NN_set[_hard].dat`, or `dlc:NN/data/stage/...` |
| `def-field` | `data/player/<name>.def` |
| `table-row` | `dlc:NN/data/item/<set>_dlcNN.dat` (a new file; NN is the same number both times) |
| `table-row`, `"mode": "append"` | `data/player/<set>.dat`, or `dlc:NN/data/item/<set>_dlcNN.dat` |
| `text-add` | `data/text/textres_<lang>.txrc`, or `dlc:NN/data/text/textresNN_<lang>.txrc` |
| `enemy-drops` | `data/enemy/enemyparam.dat`, or `dlc:NN/data/enemy/enemyparamNN.dat` |
| `table-bits` | `data/player/<set>.dat`, or `dlc:NN/data/item/<set>_dlcNN.dat` |
| `def-clone` | `dlc:NN/data/player/<name>.def` (a new file) |
| `font-glyphs` | `data/arc/font.arc` |

`text-bank` is a recipes kind too, but **only for package files** (section 11), never an overlay.

In all of these, numbers may be JSON integers or `"0x..."` strings. The field types are `u8`, `u16` and `u32`, all
big-endian.

### chest-items

Adds items to treasure chests.

```json
{"style": 4, "pools": [5, 6], "expect_chests": 1, "add": [[3, 65, 50]]}
```

- The chests matched are `treasureBox` gimmicks whose first word is `style` (4 is the boss chest) and, when given,
  whose words 2 and 3 equal `pools`.
- `add`: 1 to 16 entries of `[category, index, chance]`. Categories are the item types: 3 weapon, 4 armour,
  5 sub-weapon, 6 soul, 7 dark magic, 9 glyph, 12 martial art, 13 use item. The index is the global item index.
- The chance counts in thousandths: the game multiplies it by 10 (`sub_823AA600`) and rolls out of
  max(total of the chest's weights, 10000), before luck (`docs/research/CHEST_POOLS.md`). So 30 is 3% a chest, and
  1000 always wins when it is the only entry.
- `expect_chests` (1 to 64) must equal the number of chests matched.
- The result is canonical:
  - official entries never move;
  - added entries sort after them by `chest_order` (souls, then glyphs, then other categories);
  - running the recipe again changes nothing.
- When a chest's roll misses and no pool item can drop, the game gives the chest's **first** item.
  See `docs/research/CHEST_POOLS.md`.

### table-row

Makes a new table of records cloned from a game table.

```json
{"from": "data/player/weaponset.dat", "from_sha256": "...", "magic": "WEPN", "version": 3, "size": 150,
 "first": 160, "rows": [{"row": 65, "check": [[10, "u16", 11]], "set": [[32, "u16", 16]], "fill": [[84, 44, 255]],
                         "text_ids": [60]}]}
```

- `magic`: 4 ASCII characters. `version`: a u32. `size`: the record size, 4 to 4096. `first`: the global index of the
  first new row.
- Give either one row's keys at the top level (`row`, `check`, `set`, `fill`, `text_ids`), or `rows`, a list of 1 to 32
  of them.
- A row spec:
  - `row`: the source row number. `check`: up to 64 `[offset, u16|u32, value]` that must hold in the source row.
    `set`: up to 64 `[offset, u8|u16|u32, value]`. `fill`: up to 64 `[offset, length, byte]`.
  - Or `{"blank": true, "set", "fill"}`: a row built from zeros. If every row is blank, `from` may be left out.
  - `text_ids`: 1 to 16 offsets of u32 text ids. The loader fills their top byte with the host package's number × 4
    (a base file gets 0), after `set` has given the low 24 bits.
- The source table must have this `magic` and `version` in its header, and its body must divide by `size`. The result
  is the 16-byte header (magic, version, count, first index), the rows, then 4 zero bytes.
- **Append mode**, `"mode": "append"`, adds the rows to the target table itself (an existing file):
  - no `from` or `from_sha256`; `row` numbers name rows of that table;
  - `first` must be the table's next free global index;
  - the table must be exactly 16 + count × size + 4 bytes;
  - its last word must be 0, or the last row's number (when rows are numbered at +0). Anything else is refused.
  - If the very rows are already there, the table is left as it is.
- A new table (not append mode) must go inside an official DLC package that doesn't already have that table. The new
  numbers must also be above the official range.
  - Official ranges: weaponset base 0-134, DLC 135-144; guardset 0-230, 231-249; soulset 0-52, 53-89; glyphset 0-4,
    5-7.
  - The game loads every installed package's `<set>_dlcNN.dat` at boot, and its first index decides the numbers.
  - The game must also be able to show the rows' text: a DLC row's text index counts within that package's text bank
    (`textresNN`).

### text-add

Appends the mod's own strings to a text bank.

```json
{"lang": "en", "strings": [[0, 12, "My Sword"], [1, 12, {"game": [1, 68]}]]}
```

- `strings`: 1 to 64 entries of `[group, index, text or {"game": [group, index]}]`. Groups are 0-255 and indexes
  0-65535.
- Text: under 1024 UTF-8 bytes, with no control characters except `\n`.
- Each index must be the group's **next free one**, because the records that name it are fixed. A group that already
  holds that very string there is left as it is.
- `{"game": ...}` takes the game's own string from `data/text/textres_<lang>.txrc`, so the mod need not carry the game's
  text.
- `lang` (de, en, es, fr, it, ja) is required with game strings, and must be the target bank's own language
  (`hodmod.py:794-796`).

### text-bank

Package files only: a whole text bank for a package.

```json
{"lang": "en", "groups": 17, "strings": [[0, {"game": [0, 68]}], [1, {"text": "..."}]]}
```

- `groups`: 1 to 64. `strings`: up to 256 entries of `[group, {"game": [g, i]} | {"text": "..."}]`.

### def-field

Changes one field of one record in `data/player/*.def`.

```json
{"record": <n>, "size": <record size>, "header": <header bytes>, "offset": <o>, "type": "u16", "expect": <old>,
 "value": <new>}
```

- `record`: 0-255. `size`: 4-4096. `header`: 0-4096 header bytes. `type`: `u16` or `u32`.
- `expect` must hold before the change.

### def-clone

Makes a new `.def` from another one.

```json
{"from": "dlc:15/data/player/player_simon.def", "from_sha256": "...", "size": <the source's length>,
 "check": [[o, type, v]], "set": [[o, type, v]], "bits": [[o, "u8|u16|u32", or, clear]],
 "text_ids": [o], "cut": o, "append": [["u32", v]]}
```

- `from` must be a `.def`. `size`: 8-4096, and must equal the source's length.
- Field types are `u8`, `u16`, `u32`, or `ascii:N` (N from 1 to 64: printable ASCII, padded with zeros).
- A `bits` field becomes `(field | or) & ~clear`. `or` and `clear` must name different bits, at least one between
  them.
- `cut` (4 to size) truncates the file; `append` values follow it. `append` is only allowed with `cut`.
- Written fields may not overlap and must lie before `cut`. The one exception: a text id may sit on a u32 that `set`
  writes.

### font-glyphs

Adds glyphs to the three Latin fonts of `data/arc/font.arc` (garricob, arrab, mlscv), which text in German, English,
Spanish, French and Italian draws from (the Japanese fonts have their own arrows).

```json
{"id": "arrows", "target": "data/arc/font.arc", "build": {"kind": "font-glyphs", "params": {"set": "arrows"}}, ...}
```

- `set`: `"arrows"`, the only set: ← ↑ → ↓ ↖ ↗ ↘ ↙ (U+2190-2193, U+2196-2199), drawn bold at each font's cap height
  (`hodlib/font_glyphs.py`, from Dana's `font_arrows.py`).
- A font that already has them is left as it is: several mods asking for the set make the same file, and running the
  recipe again changes nothing.

### enemy-drops

Adds items to enemies' drop slots.

```json
{"drops": [["<enemy resource name>", 393217, 20]]}
```

(393217 is `6 << 16 | 1`: soul index 1.)

- `drops`: 1 to 16 entries of `[enemy resource name, item, rate]`.
  - The name: 1-15 letters, digits or `_`.
  - The item: a u32 drop code, `category << 16 | index`, from 1 to 0xFFFFFFFE.
  - The rate: 1 to 1000 (out of 1000, before luck).
  - Each enemy and item pair once.
- Every row whose name at +0x50 matches gets the item in its first free slot:
  - slot A is +0x1C (rate at +0x46), slot B is +0x20 (rate at +0x48);
  - a slot is free when it holds 0 or 0xFFFFFFFF;
  - a slot that already holds the item only gets the new rate.
- An enemy not in the table, or one with both slots taken, is refused.

### table-bits

Sets a bit in every row whose mask field matches.

```json
{"magic": "GURD", "version": 1, "size": 78, "offset": 20, "type": "u8", "test": 540, "set": 2048, "expect_rows": 5}
```

- Every row whose field has `(field & test) != 0` gets `field | set`.
- No matching row is refused, and so is a count other than `expect_rows`.
- The table must be exactly 16 + count × size + 4 bytes.

---

## 9. The resources block (capability resources)

This lets a mod use files from the player's own disc or ROM of **another** game. The mod carries none of them: the
loader takes them out on the player's machine. The parser is `resources.parse` (`resources.py:95-200`), with the
format in the module docstring.

```json
"resources": {
  "sources": [{"id": "sotn", "label": "Castlevania: Symphony of the Night (USA) disc", "kind": "ps1-disc",
               "required": true, "hint": "Your own USA disc image (.cue + .bin, .iso or .chd).",
               "accept": [{"id": "usa", "label": "USA (SLUS-00067)", "volume_id": "SLUS_00067",
                           "files": {"SLUS_000.67": "<sha256>"}}]}],
  "files": [{"name": "raw/sotn/DRA.BIN", "from": "sotn", "get": {"path": "DRA.BIN"}, "size": 1153136,
             "sha256": "<sha256>"}]
}
```

Limits (`resources.py:52-61`):
- up to 4 sources, 8 accept entries per source, 4096 files, 8 check files per accept entry;
- 256 MB in all (counted from the `size` fields).

Sources:
- `id`: `^[a-z0-9][a-z0-9-]{0,19}$`. Labels are at most 80 characters and the hint at most 300.
- `kind`: `ps1-disc` (.iso, .bin, .cue, .chd), `nds-rom` (.nds), `gba-rom` (.gba) and more since (NES ROMs, PC-98 disk images, installed
  PC games, a phone game: the reference, section 8). A `.zip` holding one is also
  read.
- `required`: default true. **An optional source** (`"required": false`) can be named in overlay conditions
  (`res.<id>=ready|absent`).
- `accept`: the variants of the dump you accept. A variant matches when all its checks hold:
  - a disc: `volume_id`, then the sha256 of its listed `files` (a disc can't be checked by a whole-file sha256);
  - an NDS ROM: `game_code`, then `files` or a whole-ROM `sha256`;
  - a GBA ROM: `game_code` and a whole-ROM `sha256` only.
  - Every variant must have at least one file taken from it.

Files:
- `name`: `raw/<folder>/<path>`, at most 6 more path parts (no part starting or ending with a dot, no Windows device
  names).
- `get`: `{"path": ...}` for a file inside the dump, or `{"offset", "size"}` for a ROM range (GBA: ranges only).
- `sha256`: one value, or `{variant id: sha256}` when the variants differ.
- `size`: optional.

`make` must be absent or `[]`. Converters are resource recipes on overlays, feature data and package makes (section
10), not part of this block.

Where the files go: `<loader data>/hodmods/<mod id>-RESOURCES-<12 hex of the block's hash>/` (`raw/`, `out/`,
`resources.json`). They are deleted only when the mod is deleted, not when it is turned off.

---

## 10. Resource recipes (capabilities sotn-convert, ooe-convert, dos-convert, por-convert, cotm-convert, sprite-edit, packages)

These are in `resrecipes.py`: kinds in `KINDS` at line 136, params in `parse` at 277, outputs in `output` at 309. A
resource recipe is `{"kind", "params", "output"}`, with all three keys (`params: {}` for a kind that takes none). It
makes files from the mod's resources and the player's own game files.

How they work:
- One run of a kind makes **all** its outputs. Each overlay, feature data file or package make entry takes one by
  name.
- **Every output of a run must be claimed.** An output nothing takes is an error (`hodmod.py:1783-1797`).
- **The kind decides where each output goes**, and whether it is a new file. The overlay's `target` must equal the
  kind's path for that output (`hodmod.py:773-783`).
- A kind's disc or ROM files must all be in the `resources` block, from one source:
  - a required `ps1-disc` source, or
  - a ROM source with the right game code (USA OoE, or CotM `AAME`).
  - A kind that can run without its source (`fallback`) may use an optional one.
- An overlay made from an optional source must name that source in `enabled_if` (`hodmod.py:1060-1068`). Feature data
  and package files must come from a required source.

The kinds (all fixed to the built-in ports' outputs):

| Kind | Capability | Params | Outputs |
| --- | --- | --- | --- |
| `sotn-rod-sprite` | sotn-convert | `{"sprite_id": 1-255, "package": NN}` | new `dlc:NN/data/opd/weapon/ar/P_ARSW<id>.OPD`, `T_ARSW<id>.CSR` (and `...B.CSR`) |
| `sotn-shield-spells` | sotn-convert | `{}` | changed `data/opd/weapon/ar/P_ARSHnn.OPD`, `C_ARSHnn.COL`; new `T_SF*.CSR`, `T_SFNOTICE.CSR`; feature data `shield-rod.dat` |
| `sotn-shield-rod-bank` | sotn-convert | `{}` | new `data/sound/SE_SHIELDROD.xsb`, `.xwb` |
| `sotn-familiar-art` | sotn-convert | `{}` | changed `data/opd/player/aru/P_ARU_00.OPD`; new `C_ARFM.COL`, `T_ARFM01-06.CSR`; feature data `familiars.dat` |
| `sotn-familiar-bank` | sotn-convert | `{}` | new `data/sound/SE_FAMILIAR.xsb`, `.xwb` |
| `sotn-card-icon` | sotn-convert | `{}` | changed `data/gimmick/icon/icon00_sub.dds` (SotN's familiar-card icon in cell 81; the game draws from the base sheets while no package ships its own) |
| `ooe-refectio-art` | ooe-convert (optional ROM) | the frame layout (`ooe_glyphs.REFECTIO_LAYOUT`) | new `data/opd/skill/rfx/p_rfx00.opd`, `f_rfx00[_k].csr`, `c_rfx00.col` |
| `ooe-arma-custos-art` | ooe-convert (optional ROM) | the frame layout (`ooe_glyphs.ARMA_LAYOUT`) | new `data/opd/skill/acx/...` (nothing without the ROM) |
| `cotm-nathan-art`, `cotm-nathan-bank`, `nathan-module`, `nathan-menu-art` | cotm-convert, packages | see the docstring | files of the mod's own package (Nathan), plus feature data `nathan-dss.dat` |
| `card-icon-art` | sprite-edit | `{"files": {"card_slot_icon_source.png": "files/..."}}` | changed `data/opd/menu/p_ui_equip0.opd`, `f_ui_equip1a.csr`; computed settings of feature `card-icon` |
| `cotm-worm-art`, `cotm-cerberus-art`, `cotm-bomber-art`, `cotm-voice-banks`, `cotm-enemy-modules`, `cotm-kit-modules` | cotm-convert, packages | `{}` | the Catacombs enemies' kit and kit package |

A third-party mod may name these kinds, but they only make the built-in ports' files. For **your own** mod, the
generic converters make another game's files from the player's own copy: `rom-sprite` (art from an OoE or CotM ROM or
the SotN disc), `rom-sound` (sound banks), `rom-icon` (SotN item icons) and `rom-weapon` (a SotN weapon's sprite); their
rules and walkthroughs are in `HODMOD_REFERENCE_FOR_AI.md` §7.4-§7.7. You can still make the files yourself and carry
them (`files/`) or add them to a package from your resources (`add`, section 11).

---

## 11. packages (capability packages)

The parser is `modpackage.parse` (`modpackage.py:87-215`), with the docstring at lines 1-41. A package is installed as
`<content>/HoDGameMod_<NN>/` with its header, under a number the loader picks. Everything is removed when the mod
goes off.

```json
"packages": [{"id": "my-items", "title": "My items", "built_package": 19, "max_package": 63,
              "add": {"data/opd/weapon/ar/T_ARSW1B.CSR": "res:raw/sotn/T_ARSW1B.CSR"},
              "make": {"data/item/weaponset_dlc19.dat": {"kind": "table-row", "params": {...}}}}]
```

Fields (only these keys: `id`, `title`, `built_package`, `max_package`, `add`, `make`, `player_module`):

| Field | Rules |
| --- | --- |
| `id` | `^[a-z0-9][a-z0-9-]{0,39}$`, unique in the mod. There are 1 to 4 packages (`MAX_PACKAGES`). |
| `title` | 1 to 60 characters (no control characters, surrogates or bidi overrides) |
| `built_package` | required: 1-63, the number your files are named for (`textres19_en.txrc`, `weaponset_dlc19.dat`) |
| `max_package` | 1-63 (default 63): the highest number it may get (above 63 a package's text shows another's) |
| (own files) | `files/packages/<id>/data/...` in the zip. The loader writes `000info/` itself; a mod can't carry it. |
| `add` | up to 256 entries of `{"path in package": "res:<a resources file name>"}`: files taken from the player's dump. Needs a resources block, and the name must be declared there. |
| `make` | up to 64 entries of `{"path": {"kind", "params"}}`. A `table-row` (new only, no append mode), `text-bank` or `def-clone` makes one file. A package kind (`resrecipes.PACKAGE_KINDS`) makes several, named by file or by folder (`"data/opd/player/nathan/"`). |
| `player_module` | built-in only (11.3) |

Rules:

- **Names carrying a package number must carry `built_package`.** The loader renames them for the number it picks
  (`NUMBERED`, `modpackage.py:63-66`: `package`, `textres`, `*_dlc`, `icon`, `EnemyParam`, `bgm`, `enemy`, `enemy_`
  names).
- **Contents never carry the number.** A DLC table's text indexes count within its own package. Items, souls and
  glyphs use global indexes.
- **No chapter files** (`data/stage/`, `data/arc/stage`, `data/map/`): chapters are `.hodchapter` files. Also no
  `data/enemy/custom_enemies.json`.
- At least one `data/` (or `dll/shot/`) file. Two packages of one mod may not carry the same path.
- A make recipe reading an official DLC file (`dlc:NN/...`) must be `table-row` or `def-clone` with `from_sha256`. The
  mod then needs that DLC installed ("needs the X DLC", `hodmod.py:1989-1993`).

### 11.1 Packages are standalone content only

A mod with packages **can't** have overlays, groups or features. It can't need `memory-patch`, `code-patch`,
`file-overlay`, `sprite-edit`, `table-edit` or any feature (`hodmod.py:991-995`).

Packages are for things that work on a normal game without any patch: chapters (as `.hodchapter`), music packs and
some characters. A mod whose new rows or text need patches or file edits gets no package. Its rows go into a new
`<set>_dlcNN.dat` served inside an official DLC package it already needs (`dlc:NN/...`, `new: true`), and its text is
appended with `text-add`. The Shield Rod and Familiars mods do this.

### 11.2 Packages vs overlays

| | Package | Overlay |
| --- | --- | --- |
| Installs | a new folder `HoDGameMod_NN` and its header (like a chapter) | nothing installed: served at run time |
| Numbers | the loader picks the package number | the files' own (or an official package's) |
| Works on the older PC build without the proxy | yes | no |
| Patches allowed in the same mod | no (except Nathan) | yes |

### 11.3 The Nathan and Catacombs exceptions (built-in only)

- **Nathan, a player character** (`CHARACTER_PACKAGES = "player_module"`, `hodmod.py:67-72, 985-990`; `playerhost.py`).
  - A package may carry `"player_module": {"dll": "data/player/dllTest12.dll", "guest": "data/player/dlltest12.dll",
    "code": "nathan"}`.
  - `guest` must be exactly `data/player/dlltest12.dll`, the one module line the proxy's hub builds register (every
    release from 0.5.0). `code` may only be `"nathan"`.
  - Such a mod may also have overlays and features, but never groups.
  - Its host library is native code compiled on the player's PC, so only built-in mods may do this
    (`hodmods.py:198-201, 248-262`).
- **The Catacombs enemies** (`cotm-enemies`, `cotmkit.py`).
  - A package make entry may name shot modules `dll/shot/<name>.dll`, or the folder `dll/shot/`. Only the seven names
    the CotM kit builds work (`moduleclone.KIT`: `dllshotPWorm`, `dllshotSoulPWorm`, `dllshotCerbs`, `dllshotSoulCerbs`,
    `dllshotLearnCerbs`, `dllshotSBomb`, `dllshotSoulSBomb`). The HoD proxy registers dll/shot modules from a fixed list
    of exactly those (section 13) and refuses any other line at boot ("modules: refused line"), so `modpackage` and
    `enemyproxy.is_shot_name` refuse an eighth name up front.
  - They are made by a package kind and built on the player's PC, so this is built-in only (`hodmods.py:202-206`).
  - The loader also builds this mod's enemy kit (`p.id == cotmkit.MOD_ID`, `hodmods.py:264-276`).

---

## 12. features (built-in mods only)

```json
"features": [{"id": "nathan-dss", "families": ["harmonyrecomp"], "settings": {"character_id": 12},
              "data": [{"file": "nathan-dss.dat", "build": {"kind": "cotm-nathan-art", "params": {}, "output":
                        "nathan-dss.dat"}, "sha256": "..."}]}]
```

Features are HoD proxy code switched on for one start. A third-party mod that names one is refused (section 3.1).
This section is here so you can read the built-in mods.

- `FEATURES` (`hodmod.py:213-215`) maps each id to its environment variable:
  - `collision-shapes` uses `HOD_COLLSHAPES` (release proxy);
  - `nathan-dss` and `card-icon` use `HOD_FEATURES` (the feature hub, in the release proxy from 0.5.0). The compiled
    `refectio`, `arma-custos`, `shield-rod` and `familiars` features were retired in K7: the built-in Glyphs, Shield Rod
    and Familiars mods run as behaviour scripts (section 13).
- `families`: a non-empty list. Each id may appear once, and must be in `needs`.
- **`settings`** (`HUB_SETTINGS`, `hodmod.py:222-301`; checked by `hub_settings`, 332-364): `{key: number}`.
  - Each key has a range, a whole-number flag and a required flag.
  - Required keys: card-icon `character` (2-31). nathan-dss has none required.
  - Every other key is optional, and the proxy uses Dana's values for any left out. `collision-shapes` takes no
    settings.
  - Pairs (`PAIRED_SETTINGS`, `PAIRED_DEFAULTS`): no feature has paired settings now (the machinery stays for one that
    does).
- **Computed settings**: the loader works these out itself (`COMPUTED_SETTINGS`, `hodmod.py:295`). nathan-dss gets
  `pair_text_first` from its package's number; card-icon gets `card_frame` and `card_dim_frame` from `card-icon-art`'s
  output.
- **Shared feature**: `card-icon`. Several mods may name it, and their `character` values are merged into
  `character_1` and `character_2` (at most two: `merge_settings`, 315-329). Any other feature named by two mods with
  different settings stops the start.
- **`data`** (`FEATURE_DATA`): nathan-dss reads `nathan-dss.dat`.
  - Each entry is exactly `{file, build, sha256}`, where `build` is a resource recipe whose output is that feature's
    file.
  - A feature that reads data must list every file it reads.
- **The settings file** the proxy reads is `HOD_FEATURE_DATA\<id>\<id>.txt`: UTF-8, one `key value` per line, plain
  decimals (`hub_settings_text`, 409-426). The loader writes it in `<loader data>/features/<id>/` for each start
  (`hodmods.py:748-786`).
- **Glyph art**: the ooe art recipes' params must equal the glyph feature's layout settings (`_glyph_layouts`,
  611-628).

---

## 13. The HoD proxy (for mod authors)

> Reviewed by the HoD Proxy session (2026-11-24) against `tools/hodproxy/hodproxy.cpp`, `redirects.h`, `hub.h`,
> `features.h` and `modloader/hodmods.py`. The proxy owns these facts: if they change, update this section.

**What it is.** `dxgi.dll` next to `harmonyrecomp.exe` (HarmonyRecomp v0.6.0). It is the only native code
the HoD tools ship. It forwards all 20 dxgi exports (ordinal-preserving jump stubs, `dxgi.def`) to `dxgi.chain.dll`
when present (for example ReShade, renamed; a chain file that is itself a HoD proxy is ignored), else to the system's.
- The tools recognise it by the string `dxgi.dll proxy for HarmonyRecomp enemy modules` (`kMark`).
- Its log, `<exe folder>\hodmods\hodproxy.log`, is rewritten each start. The first line is
  `hodproxy 2 (... base clones with AI engine N)`.
- **Every feature fails closed.** On an unknown build or a failed check it logs `<feature>: off (why)` and the game
  runs stock.

**Version and builds.**

| Build | How | What it has |
| --- | --- | --- |
| Release | `tools/hodproxy/build.cmd` (what `build_exe` uses), with `-DHOD_FEATURE_REDIRECTS=1 -DHOD_FEATURE_HUB=1` → `tools/bin/hodproxy/dxgi.dll` | extra modules (`modules.txt`), base clones, Fast Play, Extended collision (`HOD_COLLSHAPES`), file redirects (M1, `redirects.h`), the feature hub (M4, `hub.h`, `features.h`) and the extra `modules.txt` lines (Nathan's player module, the CotM shot modules) |
| Dev | the same compile written to a folder of your own (never `tools/bin/hodproxy/`, which `build_exe` ships), for trying proxy changes before they ship | the same |

From 0.5.0 the redirects and the hub are **in release builds**. The redirects and
the hub's features run only when the Mod Loader's Start sets their variables for that game (below), so a game started
another way (Steam, a shortcut, the level editor's Play) runs without them. Whether or not a variable is set: the extra
`modules.txt` lines register on every start whose file lists them, and then the hub boots its collision guard on its own
(`collision-guard`: the collision lock and request guard Nathan's and the CotM modules' colliders need; off, logged, on
another game build); and in hub builds the base clones' stack check probes pages under SEH (no VirtualQuery) and clears
the 0xFC bytes above the guest stack pointer before each call. Before 0.5.0 a release install refused `dlc:` targets, new files,
resource-recipe overlays and hub features.

The Mod Loader finds out what its proxy has by searching `tools/bin/hodproxy/dxgi.dll` for marks (`hodmods.py:506-541,
655-671`):
- `hodredirects 1`: redirects;
- `hodredirects new-folders`: new folders;
- `HOD_FEATURES` plus `<feature id>\0`: hub features (`hub_ready`).

To test a build of your own with the Mod Loader, start the loader with `hodlib.enemyproxy.PROXY` set to that build (there is
no setting or variable for it; never copy a dev build into `tools/bin/hodproxy/`). From the repository folder:

```
py -3 -I -c "import sys; sys.path.insert(0, 'tools'); from hodlib import enemyproxy; enemyproxy.PROXY = r'C:\my\dev\dxgi.dll'; from modloader import modloader; sys.argv = ['modloader']; modloader.main()"
```

The loader then reads that build's marks and puts it next to the game at Start, in place of the release one.

**Switches** (environment variables, set by the Mod Loader for one start only: `modloader.py:533-541`):

| Variable | Effect |
| --- | --- |
| `HOD_COLLSHAPES=1` | Extended collision. At boot it fingerprints 8 game functions (size and FNV-1a 64, raw or with their address fields masked: `tools/hodproxy/hubmasks.h`; a differing build only logs `collshapes: warning: sub_X differs ...`; for the object lookup and the circle/quad depths, which the self-check can't validate (it runs with no objects), `... not covered by the self-check, used anyway`), runs a self-check of its ports against the game's own functions on scratch memory (this decides), then puts 14-byte entry jumps on 5 of them. `HOD_COLLSHAPES_TRACE=1` logs the first 20,000 meetings with codes 0x11-0x16. |
| `HOD_REDIRECTS=<absolute path of a table>` | file redirects (below) |
| `HOD_FEATURES=<id>[,<id>...]` | the hub runs these features. A hook whose function is missing or whose first instructions can't be moved turns its feature off; a fingerprint that differs (raw and AOB-style both: `hubmasks.h`, made by `tools/hodproxy/gen_hubmasks.py`) only logs `features: warning: <id>: sub_X differs from HarmonyRecomp v0.6.0's (game update?): hooked anyway`, once per feature and function (from 0.5.1; the feature can still be turned off afterwards for another reason, logged) |
| `HOD_FEATURE_DATA=<absolute folder>` | each feature's files in `<folder>\<id>\` (the Mod Loader writes `<id>.txt` settings and `<id>.dat` tables there: `HODMODS.write_feature_data`) |
| `HOD_FASTPLAY=<nonce>` | the level editor's Play (needs `hodmods\fastplay.json` with the same nonce) |

**The redirect table** (`redirects.h` top comment), UTF-8:

```
hodredirects 1
root game <absolute game data root>
root update <absolute update root>        (optional)
root content <absolute user content root>  (optional)
<path>\t<absolute replacement>             (path relative to root game; "update:" or "content:" for the others)
```

- Paths are lower case, with `/` or `\`, no `.` or `..` part, no drive, no part ending in `.` or a space.
- Every replacement must lie in the table's own folder, also after links and junctions are followed, and must not name
  a stream. `# comment` and empty lines are skipped; other lines are logged and skipped.
- The table is read on the game's first file call, not at load. A refused line or a missing replacement leaves that
  path stock (logged).
- A path the game has is replaced, read-only: writes, deletes and renames are refused.
- A path it doesn't have is a new file, shown in its folder's listings. With `new-folders`, missing folders are added
  too.
- The Mod Loader writes the table to `<loader data>/built/<hash>/redirects.txt` (`hodmods.write_redirects`,
  `hodmods.py:542-595`). Official DLC files get `content:<DLC folder>/<path>` rows.

**The feature hub** (`hub.h` top comment).
- Each feature lists hooks: guest address, host function size and FNV-1a 64 for HarmonyRecomp v0.6.0, chain order, handler.
- A hooked function gets a 14-byte jump to a chain of handlers, lowest order first. The game's own function is reached
  through a trampoline.
- A self-check on a synthetic function runs first. If it fails, every feature is off.
- Log: `features: on (...)` or `features: off (why)`. Without `HOD_FEATURES` nothing of the hub runs or logs.
- A handler calls `next` to run the rest of the chain (before, after or around it), or doesn't, to consume the call.
- The feature list and orders are in `features.h` `kSpecs`. A hook may have a `when` predicate, asked once at boot
  (for example the art hooks of `nathan-dss`, installed only when its data has the art).
- Features today: `nathan-dss`, `card-icon` (the ids in
  `hodmod.FEATURES`). Settings and tables come from the feature's data folder, never from hard-coded indices.

**modules.txt** (`<exe folder>\hodmods\modules.txt`, written by the tools, not by mods):

```
# comments
runtime <file name> <TimeDateStamp hex> <SizeOfImage hex>
module <guest path>|<pe name>|modules\harmonyrecomp_<name>.dll
```

- The proxy registers these modules inside the exe's own first registration (its import slot for
  `RegisterRecompiledModule` is patched), so they are in the runtime's table before any guest code runs, also before
  the game's boot scan of every package's `dllshot*` files. Nothing is added unless the `runtime` line names the
  running `rexruntime.dll`'s time stamp and size (a module built for another SDK would crash).
- The host library is always `hodmods\modules\harmonyrecomp_<name>.dll`: the third field must be exactly
  `modules\harmonyrecomp_<name>.dll` (any case), and the file must exist. No absolute paths.
- Accepted lines; anything else is logged as `modules: refused line`:
  - every build: an enemy clone, `module dll/enemy/dll_xxxxx.dll|dll_xxxxx.dll|modules\harmonyrecomp_<Name>.dll`
    (five lower-case letters or digits; never one of the official `dll_fcaxe`, `dll_fcbat`, `dll_fcskl`);
  - builds with the hub (every release from 0.5.0), a fixed list: Nathan's player module
    `module data/player/dlltest12.dll|dlltest12.dll|modules\harmonyrecomp_dlltest12.dll` (`playermodule.MODULES_LINE`),
    and the CotM enemies' seven shot, soul and spell modules
    `module dll/shot/<name>.dll|<name>.dll|modules\harmonyrecomp_<Name>.dll` for `dllshotPWorm`, `dllshotSoulPWorm`,
    `dllshotCerbs`, `dllshotSoulCerbs`, `dllshotLearnCerbs`, `dllshotSBomb` and `dllshotSoulSBomb` (guest and PE names
    lower case; the library name is compared in any case). Each is refused when the exe's own data sections hold that guest
    path: an exe that registers it itself keeps its own (the runtime keeps the first registration).
- A mod never writes this file: the editor and the Mod Loader do, from the installed packages and the built-in mods'
  kits.

**What this means for a third-party mod.** You can't add proxy code, hooks or `modules.txt` lines. You get:
- **scripts** (`behaviour`: Lua or WebAssembly), the way to change what happens in the game;
- memory writes in module data (not on OpenHoD);
- file overlays and recipes (served by redirects where the proxy has them);
- standalone packages.

No mod changes the game's program code. Write a script; if `hod.*` lacks something your idea needs, ask the tools' authors for a call.

---

## 14. Finding patch sites

1. **Prefer data.** In order:
   1. a recipe on the game's own tables (section 8);
   2. a guest-module data write (a vtable slot, an action table entry);
   3. code.

   Third-party mods can only do the first two. The tools' own ports follow the same order.
2. **The code.** HarmonyRecomp runs the game's PowerPC code recompiled to x86-64:
   - the main image's code is inside `harmonyrecomp.exe`;
   - each character module's code is in `harmonyrecomp_<module>.dll` next to it;
   - the guest modules' data sits in guest memory at the module's image base (`MODULES`).

   Read the game's instructions in the recompiled sources' per-instruction comments (HarmonyRecomp's `generated/` folders)
   or in decrypted base images (capstone). Pair base and title-update addresses by aligning instruction streams.
3. **A guest-module write's `rva`** is the guest address minus the module's image base. It must lie outside
   `[code start, code start + code size)` (`MODULES`).
   - Example: `dllCharlotte.dll`'s image base is 0x831B0000 and its code is at 0x831C0000-0x831DCFD3, so rva 0x30F8 is
     data.
   - `expect` must be the value the module holds once loaded, with the title update applied. If unsure, read it from a
     running game copy:
     - `hodlib.hodmod.Proc(pid).guest(address, n)` reads n bytes of guest memory, or None;
     - `hodlib.procs.find_pid(<exe path>)` finds the game's process.
4. **Host code (built-in only).** These tools help find the right place:
   - `hodmod.Exe(path).host_func(guest_func)` and `.func_range(rva)` find the host function of a guest function
     through the exe's `.pdata` function map;
   - `.find(aob, begin, end)` searches it;
   - `make_hodmods.unique_pattern` grows a pattern until it is unique.

   Anchor patterns on guest addresses the recompiler writes into the code: they stay the same across builds of one
   game.
5. **Table layouts.**
   - `docs/research/CHEST_POOLS.md`: item sets, record sizes, pools, chest words.
   - `hodlib/items.py`, `hodlib/txrc.py` (text banks) and `hodlib/stage.py` (stage set files) read them.
   - `make_hodmods.py` shows real row specs (for example `shield_rod_files`, `make_hodmods.py:727-819`).

---

## 15. Building and testing a mod safely

**Rules that protect the player's install:**
- **Never test on the user's own install.** (OpenHoD keeps its DLC and saves in the folder `user` beside its program, so a copy of the
  whole folder has its own; Game settings says where a copy reads them.) Copying the game folder and pointing Settings at the copy's exe is not
  enough: the game keeps its DLC packages and saves in a second folder ("DLC and saves"), and a stock install of the older PC build
  uses `Documents\harmonyrecomp` for it unless a launch script passes `--user_data_root` (`gamepaths.py` docstring and
  `launch_command`). Settings detects that folder again when you choose an exe, so packages and saves can still land
  in the user's real folder. So:
  - copy the game folder (exe, runtime, `assets`) **and** the DLC and saves folder. The copy must hold its own
    `assets` folder (the game data): the loader and the editor look for game data in the folder a launch script or
    `harmonyrecomp.toml` names (`--game_data_root`), then next to the exe (`game-data`, the exe's own folder,
    `<copy>\assets`), and last in `%LOCALAPPDATA%\HarmonyRecomp\game-data` (`gamepaths.game_data_candidates`,
    `modloader.game_data_dir`). So a copy without `assets`, or with a copied script that names the original data, falls
    back to the real files;
  - on an install that was never started there is no DLC and saves folder yet, and the loader's hint "start the game
    once" makes the real `Documents\harmonyrecomp` if you follow it as is (any start without `--user_data_root`
    does, the copy's too). Start the copy with a launch script that passes `--user_data_root` to a folder of the copy;
  - in Settings, choose the copy's exe, then set "DLC and saves" to the copy of that folder by hand;
  - before Start, check both paths in Settings once more (the exe and "DLC and saves" must both be the copies);
  - look inside the copied folder for launch scripts and `harmonyrecomp.toml`: a copied script or toml that names the
    original folders (`--user_data_root`, `--game_data_root`, absolute paths) sends the game back to them. Fix or remove
    them in the copy.
- **Hash the user's own folders before and after a test.** Hash the original game folder and the original DLC and
  saves folder (not the copies you test in): they must be identical afterwards, since nothing should have touched them.
  Inside the copies, files change on every start (the logs, `dlc_packages.txt`, `dxgi.dll` and `modules.txt` next to the
  exe, the saves), so don't expect those to match; compare only the files your mod should leave alone (the game's own
  data files and the official DLC packages), and with redirects or with the mod off, those are unchanged.
- **Never run downloaded binaries.** Don't carry another game's files in the mod: use a resources block, so each
  player supplies their own.

A hashing script you can use as is (run it before and after, then compare the two files). Write the two lists
**outside** both the original folders and the copies (for example `hash_list.py <folder> %TEMP%\before.txt`): a list
written inside the folder you hash changes that folder, and one written inside a copy gets mixed into the copy's files.

```python
import hashlib, os, sys
root, out = sys.argv[1], sys.argv[2]
with open(out, "w", encoding="utf-8") as f:
    for d, _dirs, names in os.walk(root):
        for n in sorted(names):
            p = os.path.join(d, n)
            h = hashlib.sha256()
            with open(p, "rb") as g:
                for chunk in iter(lambda: g.read(1 << 20), b""):
                    h.update(chunk)
            f.write("%s  %s\n" % (h.hexdigest(), os.path.relpath(p, root)))
```

**Build the manifest with code, not by hand.** The hashes must be real:

1. Read the game's own target with Python, as the loader would (lower-case `data/...` path under the game data folder).
2. Run your recipe with the loader's own function: `recipes.run(kind, recipes.parse(kind, params), read, data, base)`,
   or `opd.build(src, recipe, read)`. Record `expect_sha256` (the input) and `sha256` (the result).
3. Zip and check it with `data = hodmod.build_patch(manifest, {"files/...": bytes})`. It returns the zip's bytes, made
   in memory and read back with the same `Patch` parser the loader uses, so it raises `PatchError` with the reason if
   anything is wrong.
4. Check it against the game with `hodmod.check(hodmod.Patch(data), exe, game_data, None, allowed)` (`check` takes a
   `Patch`, not the zip's bytes). For a third-party mod, use
   `allowed = set(hodmod.CAPABILITIES) - {"code-patch"} - set(hodmod.FEATURES)`. You want `status` `compatible`.

`make_hodmods.py` does exactly this for the built-in mods (`charlotte_jump_kick`, `make_hodmods.py:170-223`). It is run
as `python tools/make_hodmods.py --only <id>`.

**In the game:**
- Add the mod on the Mod Loader's page, turn it on and start the game **from the Mod Loader**. Early writes and
  redirects need the loader's start, and module writes need the loader open while you play.
- Starts outside the loader (Steam, the exe) get none of the memory writes or redirects.
- Check the mod's status line ("applied", "too late", "failed: ...") and `hodmods\hodproxy.log`.
- Close the game afterwards, by its own process id only.

**Tests in the repo.** `tools/hodlib/test_recipes.py`, `test_modpackage.py`, `test_resources.py`,
`test_hubfeatures.py`, `test_playerhost.py`, `test_shieldrod_mod.py`, `test_familiars_mod.py` and others. Run them
with Python 3.11 or newer, for example `python -I tools/hodlib/test_recipes.py`. They show valid and refused manifests
for each rule.

---

## 16. Worked examples (the built-in mods)

**These describe the mods as they first were, as examples of format 1's memory and code writes.** Today both of Charlotte's mods are Lua scripts
(`behaviour`) without any `groups`, `collision-shapes` is a format 2 mod whose shapes stand in `levels`, and Shield Rod isn't shipped. The files
in `tools/modloader/mods/` show today's form.

Read each one with `python -c "import zipfile;print(zipfile.ZipFile('tools/modloader/mods/<id>.hodmod').read('hodmod.json').decode())"`.

### 16.1 Charlotte's dive kick (`charlotte-jump-kick`): memory writes plus a sprite recipe

This one is third-party legal: it needs only `memory-patch`, `file-overlay` and `sprite-edit`. Built by `make_hodmods.py:170-223`.

- **Option** `frames`: `new` (her own kick frames) or `slide` (a test with no file changed).
- **Overlay** `frames` (`enabled_if: frames=new`): an `opd-append` on `data/opd/player/tpf/p_tpf.opd`. It adds 3
  frames, copies of frames 139-141 with kick hitboxes, and 2 animations: one held frame, and two frames timed from
  Soma's `p_soma.opd` animation 40.
- **Group** `kick`, `when: module:dllCharlotte.dll`, three `guest-module` u32be writes:
  - `can-kick` at rva 0x30F8 (ctrl vtable slot +0x258): `0x831C5560` → `0x831C5118`. Her shared "return 0" becomes
    her shared "return 1", switching on the kick left in her code from Jonathan's.
  - `act45` at 0x24F8 and `act46` at 0x2500: Jonathan's animation numbers 30 and 29 become
    `{"overlay": "frames", "new_anim": 0}` and `new_anim: 1`. That is 53 and 54 on the game's own file, whatever
    another mod did to the file first. With `frames=slide` they become 16.

### 16.2 Charlotte's triple jump (`charlotte-triple-jump`): code writes (built-in only)

`needs: ["code-patch"]`, one early group, three
`host-module-func` writes in `harmonyrecomp_dllCharlotte.dll`:

- `count`: a 57-byte rewrite inside `sub_831CCE90` (double jump enter). Out of water it adds 1 to ctrl+598, and in
  water it still stores 0, as the game does. Allowed because it is found through its function (up to 64 bytes, inside
  the function).
- `check` (`84c0` → `3c02`, `test al,al` → `cmp al,2`) and `allow` (`74` → `72`, `je` → `jb`), both in `TryDoubleJump`
  `sub_831CB278`. Each pattern is unique in its function, with known `rva` hints per build.
- Version 1 changed the store to a plain add and lost the game's in-water reset. Test water,
  landings and bounces for any jump-count mod.

### 16.3 Bigger sound and object memory (`sound-heap`): code writes with option values and late_if_set (built-in only)

(Not on OpenHoD: its memory grows by itself, and this mod is not in its list. `hodlib/builtinmods.py`.)

- Two `host-func` writes in the boot function `sub_82221030`. Each changes one 4-byte immediate: the
  `XPhysicalAlloc` size and the heap size stored to 0x8291E35C. They pick their value from option `size`
  (`"size=64": "00000004"`, and so on).
- The write order is a safety rule: alloc first, so a mixed state is only ever "allocated big, described small".
- `late_if_set` on 0x8291E35C detects a start that came too late. `equals: "size"` and `then_nonzero: 0x8291E358`
  (the heap base) detect a failed allocation.
- `online: safe`.

### 16.3a The same mod's object memory (option `objects`): a second group with values for some choices only

- Group `object-heap`: one `host-func` write in the boot heap setup `sub_82220BD8`, the 4-byte immediate of
  `mov qword [ctx.r4], 0x1800000`. Its value map has `objects=32/48/64` (`"objects=48": "00000003"`,
  little-endian) and nothing for `objects=24`, the game's own size: then nothing is written.
- `late_if_set` on 0x8291A0BC (the heap's size field) and `then_nonzero: 0x8291A0D4` (its base). No `equals`: the
  write is a little-endian immediate and the guest stores the size big-endian, while the loader compares raw bytes.

### 16.3b The same mod's file table (option `files`): one group, two functions, both writes or none

Built by `tools/make_hodmods.py` `file_table_parts`.

- Group `file-table`: two `host-func` writes, each a 4-byte immediate: heap A's size in `sub_82220BD8` (`lis r4,
  0x40` at 0x82220E04, 4 -> 8 MiB) first, then the table's record count in `sub_82221030` (`li r4, 0x800` at
  0x822210EC, 2048 -> 8192). Values only for `files=8192` (the default); `files=2048`, the game's, writes nothing.
  The group is all or nothing: a bigger count without the bigger heap could fail its allocation.
- `late_if_set` on 0x8291A154 (heap A's size field; the boot setup makes the heaps before the table) and
  `then_nonzero: 0x8291A16C` (its base). No `equals`, as 16.3a.
- OpenHoD: never written there (no memory patching); the Mod Loader hides the choice and names fork row
  `T-recomp-fork-limit-file-table` until a build lists `file-table-grow` in its stamp.

### 16.4 Extended collision (`collision-shapes`) as it first was: a proxy feature (built-in only)

- The manifest is only `needs: ["collision-shapes"]`, `features: [{"id": "collision-shapes", "families":
  ["harmonyrecomp"]}]`, `groups: []` and builds `harmonyrecomp-v0.6.0-2d977c2` and `harmonyrecomp-v0.6.0`.
- All the work is in the proxy (`collshapes.h`), switched on by `HOD_COLLSHAPES=1` for the start. The levels that use
  half and quarter blocks are made in the level editor.

### 16.5 One of Dana's mods: Shield Rod (`shield-rod`, by DanaCrysalis, ported with permission)

Built by `make_hodmods.py` `shield_rod` and `shield_rod_files` (lines 676-862).

- **`needs`** (version 6, behaviour form): `file-overlay`, `table-edit`, `resources`, `sotn-convert`, `item-slots`,
  `behaviour`. **`backup`**: `["saves"]`, with
  a `warning` that saves holding the rod may not load right without the mod.
- **`resources`**: one required `ps1-disc` source `sotn` (USA only: `volume_id` `SLUS_00067` plus the sha256 of
  `SLUS_000.67`), taking four pinned files: `SLUS_000.67`, `DRA.BIN`, `BIN/WEAPON0.BIN`, `BIN/F_GAME.BIN`.
- **No package.** The rod's row is a new table, `dlc:02/data/item/weaponset_dlc02.dat` (`table-row`, `new: true`).
  - It is made from the base `weaponset.dat` (`from_sha256` pinned), cloning the Mace row 65 (`check` that it is the
    Mace).
  - `first: 160` (0xA0) puts it above every official weapon. Official package 02 (One Who is Many) has no weapon table
    of its own.
- **Text**: six `text-add` overlays on `dlc:02/data/text/textres02_<lang>.txrc`. They add the game's own "Shield Rod"
  name and description (base weapon text 68) as `{"game": [0, 68]}` and `{"game": [1, 68]}`, at the bank's next free
  index.
- **Chest**: `chest-items` on `dlc:02/data/stage/stage00_03_set_hard.dat`, the boss chest (`style 4`,
  `pools [0, 208]`, `expect_chests 1`), adding `[3, 160, 50]`.
- **From the disc**:
  - `sotn-rod-sprite` (`sprite_id 27`, `package 2`): new sprite files inside package 02;
  - `sotn-shield-spells`: changed `P_ARSHnn.OPD`/`C_ARSHnn.COL`, new `T_SF*.CSR`, and the feature data
    `shield-rod.dat`;
  - `sotn-shield-rod-bank`: new `SE_SHIELDROD.xsb`/`.xwb`.
  - Every output is claimed by an overlay or the feature's data.
- **Behaviour block** (since version 6; before, a compiled `shield-rod` feature): the Lua script
  `proof-shield-rod/main.lua`, Dana's values as the data file `settings.json`, the spell data `shield-rod.dat` as the
  bin `spells` (the same recipe output, made at each start) and the rod's cast row left native.
- Builds: both v0.6.0 names, `tested: false` (not yet tried in the game). Needs the dev proxy (redirects and the hub).

---

## 17. Checklist

1. Mint a `uuid` (`tools/hodlib/identity.py --mint`), pick an `id` (lower case, digits, `-`, at most 40) and set `format: "hodmod"`,
   `format_version: 1`, `version`.
2. List in `needs` exactly what you use. A third-party mod may not use `code-patch` or any feature.
3. For each overlay: the `target` is in the lower-case `data/...` spelling and the recipe is allowed to make it. Give
   `expect_sha256` (none for `new`) and `sha256`, both computed by running the loader's own recipe on the game's own
   file.
4. For each group:
   - `when` is right for its targets (host: early; guest-module: `module:<that module>`);
   - `expect` and `write` are the same length;
   - guest writes stay in module data;
   - writes are ordered so each step alone is harmless.
5. `builds` lists the builds you tested, both `harmonyrecomp-v0.6.0-2d977c2` and `harmonyrecomp-v0.6.0`, with `tested` set
   honestly.
6. Packages are standalone content only: no overlays or groups in the same mod, numbered names carry `built_package`,
   no chapter files.
7. Carry none of the game's or another game's files. Use recipes and a `resources` block.
8. Keep a character's scripts and items its own, so that others don't need the mod online (3.4). Add `backup: ["saves"]` and a `warning` if saves may hold
   your items.
9. Run `hodmod.build_patch` (it parses with the loader's parser) and `hodmod.check` against a game copy. Fix every
   `PatchError`.
10. Test in the game on a copy, started from the Mod Loader. Hash the install before and after.

---

## 18. A minimal complete example (verified)

This mod adds a Mace (weapon 65) to the boss chest of stage 00_00 on Hard, made from the player's own file. It only
uses third-party capabilities (`file-overlay`, `table-edit`). The hashes are those of HarmonyRecomp v0.6.0's game data on
the test machine. Compute your own the same way (section 15), because a player with other game files gets "potential"
instead of "compatible".

```json
{
 "format": "hodmod",
 "format_version": 1,
 "uuid": "5b0c7e9a-3f1d-4c62-9a8e-1d2f3b4c5d6e",
 "id": "mace-chest",
 "version": 1,
 "title": "A Mace in the first boss chest (Hard)",
 "summary": "Adds a Mace to the boss chest of stage 00_00 on Hard. Made from your own game file.",
 "author": "Example Author",
 "online": "same-set",
 "needs": ["file-overlay", "table-edit"],
 "overlays": [
  {
   "id": "chest",
   "target": "data/stage/stage00_00_set_hard.dat",
   "build": {"kind": "chest-items",
             "params": {"style": 4, "pools": [5, 6], "expect_chests": 1, "add": [[3, 65, 50]]}},
   "expect_sha256": "9b88fd7f68dd96edf226808b02cd7c389696ebee313e31df0d64ba0045578104",
   "sha256": "2d7a125729359e8fb46d7779eef6ca67063efe4017ffed71228201fb6ce8f69f"
  }
 ]
}
```

(The `uuid` is this example's: mint your own.) Save it as `hodmod.json` and zip it alone (no `files/` needed) as `mace-chest.hodmod`.

**How it was verified (2026-11-24).** A scratch script:
1. read the game's own `data/stage/stage00_00_set_hard.dat` (its one style-4 chest has pools 5 and 6) and checked
   that base weapon text 69 is "Mace";
2. ran `recipes.run("chest-items", ...)`, and ran it again on its own result (no change);
3. built the zip with `hodmod.build_patch` (which parses it with `parse_manifest` through `hodmod.Patch`);
4. ran `hodmod.check` against HarmonyRecomp v0.6.0 (`harmonyrecomp-v0.6.0-2d977c2`), with only the capabilities a third-party
   mod gets.

Result: `compatible`, "made for the game's own files", and the made file's sha256 equals `sha256`.

Nothing was written into the game. The Mod Loader never writes a game file (from the release after 0.5.5): with this
mod on, the HoD proxy serves its version of `stage00_00_set_hard.dat` at run time (HOD_REDIRECTS), and without a
redirects proxy the mod can't be on. (Up to 0.5.5 a release proxy without redirects made the loader back the file up
and write its version.)
