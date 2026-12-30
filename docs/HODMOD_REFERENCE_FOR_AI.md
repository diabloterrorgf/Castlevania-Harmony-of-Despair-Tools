# .hodmod reference (for an AI writing or fixing a mod)

_License: CC BY-SA 4.0 (`LICENSE-docs`). The code examples in this guide are free to copy into your own mods without any conditions._

This is the complete syntax of a `.hodmod`, the mod format of the Harmony of Despair tools' Mod Loader, written so an
AI can make a valid mod, or fix one the loader refuses, without reading the loader's code. There are two manifest formats:
**format 1** (`"format_version": 1`, sections 2-10: slot numbers, memory and code writes, any build) and **format 2**
(`"format_version": 2`, section 2A: no slot numbers, OpenHoD only; a new mod that adds items, characters, loot or scripts starts
there; `hodtools modernize` moves a format 1 mod over). Every rule here is the
loader's own (`tools/hodlib/hodmod.py` `parse_manifest`, `Patch`, `check`; `itemslots.py`, `recipes.py`, `resources.py`,
`modpackage.py`, `resrecipes.py`, `hodmod2.py`; `tools/modloader/hodmods.py`), and this text describes the tools it comes
with (their version: `tools/hodlib/version.py`). Both examples in section 13 parse with the loader's own parser.

**Making a new mod? Write format 2 for OpenHoD:** read 2A, then 10.3 for scripts, 10.8 if it should run on phones, and start with
`hodtools new`. OpenHoD is the game all new work goes into. "The older PC build" is HarmonyRecomp v0.6.0, the game OpenHoD grew from, and "the HoD proxy" the DLL that
adds the script engine to it: what this text says about them is for mods that already exist. A note such as "proxy after 0.8.1" says since
when that proxy has something; **OpenHoD has it all built in and needs no proxy**, unless the text says otherwise. A count that is
given for a build "without" some feature (`char-data-grow`, `mod-lists-grow`, ...) doesn't hold on a current OpenHoD build.

The longer guide with background, how to find patch sites and how to test safely is `docs/MARKUP_AND_BUILD.md`. Where
the two differ, the code wins: the error message the loader gives is always the exact rule that failed.

**What this text points at:** the files it names under `docs/` and `examples/` are in the release package beside it. Paths under `tools/` are
the tools' own code, which is in the source only: they say where a rule comes from, and you don't need them.

Contents: 1 the file · 2 top level · 2A format 2 (no slot numbers) · 3 options and conditions · 4 builds · 5 groups (memory and code writes) ·
6 overlays (game files) · 7 recipes · 8 resources · 9 packages · 10 features, scripts, level kinds, text, phones · 11 how the loader
checks, hashes and stacks a mod · 12 what a mod made outside the tools can and can't do · 13 examples ·
14 quirks · 15 errors and what they mean.

---

## 1. The file

A `.hodmod` is a **zip** holding:

| Entry | Rule |
| --- | --- |
| `hodmod.json` | required, UTF-8 JSON: the manifest (sections 2-10) |
| `files/...` | optional: files the mod carries. Nothing may sit outside `files/`; no `..`, no leading `/`. No native code anywhere (`.aot`, `.o`, `.dll`, `.exe`, `.xex`, `.so`, `.dylib`, or a file that starts as an Xbox program whatever its name: "patch holds native code") |

Limits: the zip at most 64 MB, 128 MB unpacked, 256 entries (counting `hodmod.json` and folder entries), each stored or deflated (no BZip2 or LZMA). `files/` entries are read into memory; a carried
overlay file must match its `sha256` (section 6) or the mod is refused.

`hodmod.build_patch(manifest, {"files/...": bytes})` makes the zip and parses it the way the loader will (it raises
`PatchError` with the loader's message if anything is off). From a mod folder, `hodtools pack` does the same and more (11.0a).

## 2. Top level

| Key | Type | Required | Default | Rule |
| --- | --- | --- | --- | --- |
| `format` | string | yes | | exactly `"hodmod"` |
| `format_version` | int | yes | | `1` (this section and 3-10) or `2` (the format with no slot numbers, OpenHoD only: section 2A, which has its own key tables; the rest of this section is format 1). Higher: "made for a newer Mod Loader" |
| `uuid` | string | yes (2.3): a mod without one is refused | | the mod's identity: what the tools key it by. A random UUIDv4, lower case `xxxxxxxx-xxxx-4xxx-xxxx-xxxxxxxxxxxx`; never changes between versions |
| `id` | string | yes | | `^[a-z0-9][a-z0-9-]{0,39}$`: the mod's file and folder name, not its identity. Not a name Windows keeps (`con`, `nul`, `com1`, ...) and not `openhod-shared`. A mod added with the id of a mod already there that has another `uuid` is refused (2.3) |
| `version` | int or `"0x.."` | no | 1 | 1 to 1,000,000 |
| `needs` | list of strings | yes | | 1 or more capabilities (2.1), each one the mod uses; duplicates dropped |
| `title` | string | no | the id | at most 80 characters, no control characters (an empty title shows the id) |
| `summary` | string | no | `""` | at most 600 characters |
| `author` | string | no | `""` | at most 80 |
| `made_with` | object | no | | `{tool, version, level_format}`, written by the tools that made it; informational (anything else is ignored) |
| `published` | object | no | | tools after 0.9.0: where new versions are released, for the Mod Loader's **Check for updates**. `{"github": "owner/repo", "asset": "my-mod.hodmod"}`: a **public** GitHub repository (`owner` 1-39 letters, digits and `-`; `repo` letters, digits, `.`, `_`, `-`); `asset` (optional) the release file's name, ending `.hodmod`, needed only when a release carries more than one `.hodmod`. Tag each release with the mod's `version`: `v3` or `3` (a tag that isn't a number can't be compared, and the player gets only the release page). The loader asks GitHub's API for the latest release only when the player clicks Check for updates; Update downloads that release's file, which must be the same mod (`uuid` and `id`) with a higher `version`, backs up the copy in use and adds it with the same checks as Add. Anything else in the block is refused; a mod without it shows nothing. An older Mod Loader ignores it |
| `online` | string | no | `"same-set"` | `same-set`, `local-only` or `safe`; decides nothing any more (2.2) |
| `backup` | list | no | `[]` | only `"saves"`: the loader backs up the saves each time the mod is turned on |
| `warning` | string | no | `""` | at most 600; shown before the mod is turned on |
| `touches` | list of strings | no | `[]` | up to 32 tags of at most 80 each. **Enforced**: two mods that are on sharing a tag can't be on together ("changes X, as Y does"). The built-in mods use tags like `weapon-index-N` and `soul-index-N` for table rows they add: use your own tags, never copy theirs |
| `depends` | list | no | | up to 32 `{"uuid", "name", "min_version", "max_version", "optional"}`: mods that must be on too, within that version range; `optional: true` = needn't be on, the range is checked when it is (2.3, 2.3a) |
| `conflicts_with` | list | no | | up to 32 `{"uuid", "name"}`: mods that must not be on together with it (2.3) |
| `load_after`, `load_before` | list | no | `[]` | up to 32 `{"uuid", "name"}` each: where the mod stands in the Mod Loader's order (2.3a) |
| `needs_features` | list of strings | no | `[]` | up to 32 OpenHoD build feature names (2.3a) |
| `requires` | list of strings | no | `[]` | **legacy** (2.3): up to 32 mod ids that must be on too ("needs the patch X on too"); read only when `depends` is absent |
| `conflicts` | list of strings | no | `[]` | **legacy** (2.3): up to 32 mod ids that must not be on together with it ("can't be on together with X"); read only when `conflicts_with` is absent |
| `loader` | object | no | `{}` | `max_stages` 32-99, `max_packages` 31-99, `shared_chapters` true/false: parsed and checked, but nothing uses it yet |
| `options` | list | no | `[]` | section 3 |
| `builds` | list | no | `[]` | section 4 |
| `groups` | list | see 5 | `[]` | section 5 |
| `overlays` | list | no | `[]` | section 6 |
| `resources` | object | when `needs` has `resources` | | section 8 |
| `packages` | list | when `needs` has `packages` | | section 9 |
| `characters` | list | no | | section 9.1: the new player characters of the mod's packages (needs `packages`) |
| `features` | list | no | `[]` | section 10 (built-in mods only) |
| `stage_time` | object | when `needs` has `stage-time` | | section 10.1 (built-in mods only) |
| `survival_arena` | object | when `needs` has `survival-arena` | | section 10.2 (an old block, not for new mods) |
| `item_slots` | list | when `needs` has `item-slots` | | section 2.4: 1 to 64 items the loader numbers at each start |
| `character_layout` | list | when `needs` has `character-layout` | | section 2.6: skill sets, slot groups and weapon category pages of characters (OpenHoD only; other games ignore it) |
| `enemy_kit` | object | no | | section 9.0 (needs `packages`) |
| `behaviour` | object | when `needs` has `behaviour` | | section 10.3: scripts and engine kinds (any mod) |
| `text_keys` | object | when `needs` has `text-keys` | | section 10.6: the mod's text by name (OpenHoD builds with `text-keys` only) |
| `charparts` | object | no | | written by the Character Builder (which of the host's moves are off); don't write it by hand |

**Text fields** (title, summary, author, warning, labels, a write's `what`, the strings of `touches`, `requires`,
`conflicts`) may hold no control characters at all: **no newlines** anywhere, not even in `summary` or `warning`.

Any other key is ignored by the reader, but online an unknown one counts as "anything the tools don't know", and then everyone needs the
mod (2.2). A key that starts with `_` is a note of yours and counts as nothing. Numbers in the manifest may be JSON integers or `"0x..."` strings (1-8 hex digits); the
table-edit recipes take `"0x..."` of any length too. Plain JSON integers only: a package's
`built_package`/`max_package`, resource recipe params, feature settings, the numbers of `item_slots` (`tested_index`, `max_index`,
`package`, a shop `price`, a shot's `type`, `motion`) and `sets` / `slots` of `character_layout`.

### 2.1 Capabilities (`needs`)

A mod must name every capability it uses, and must not name one it doesn't have a block for (`resources`,
`packages`, `item-slots`, `character-layout`, `behaviour`, `text-keys`, `stage-time`, `survival-arena`).

| Capability | Lets the mod | A mod added by a player |
| --- | --- | --- |
| `memory-patch` | groups with `guest-module` writes (data in a character module) | yes, but never on OpenHoD (5) |
| `file-overlay` | `overlays` | yes |
| `sprite-edit` | the `opd-append` and `item-icon-art` recipes (and `card-icon-art`, which also needs the built-in-only `card-icon` feature) | yes (`opd-append`, `item-icon-art`) |
| `table-edit` | the table-edit recipes (7.2) | yes |
| `resources` | the `resources` block (files from the player's own copy of another game) | yes |
| `sotn-convert`, `ooe-convert`, `dos-convert`, `por-convert`, `cotm-convert`, `hodis-convert`, `aos-convert`, `cv1-convert`, `cv2-convert`, `cv3-convert` | resource recipes reading a SotN disc, an OoE, Dawn of Sorrow or Portrait of Ruin ROM, a CotM, Harmony of Dissonance or Aria of Sorrow ROM, a Castlevania I, II or III (NES, USA) ROM | yes: from any of these ROMs `rom-sprite` makes your own art, `rom-sound` your own sound banks and `rom-icon` item icons (7.4-7.6); from the SotN disc `rom-sound`, `rom-icon` and `rom-weapon` (7.5-7.7); the named kinds make only the built-in ports' files (7.3) |
| `rks-convert` | resource recipes reading the player's installed Rosenkreuzstilette or Freudenstachel (Steam) | yes: `rom-sprite` (`dxlib-cells`), `rom-icon` and `rom-sound` (`dxlib-wav`) from the game's folder, which is only read (`ROM_ART_RECIPES.md` 15) |
| `pcgame-convert` | resource recipes reading the player's installed Touhou Luna Nights, Gestalt: Steam & Cinder or La-Mulana 2 (Steam) | yes: `rom-sprite` (`pc-frames`), `rom-icon` and `rom-sound` (`pc-wav`) from the game's folder, which is only read (`ROM_ART_RECIPES.md` 16) |
| `csplus-convert`, `lamulana-convert` | resource recipes reading the player's installed Cave Story+ or La-Mulana (Steam) | yes: `rom-sprite` (`png-sheet`), `rom-icon` and `rom-sound` (`png-game-wav`, `png-game-ogg`) from the game's folder, which is only read (`ROM_ART_RECIPES.md` 18) |
| `inti-convert` | resource recipes reading the player's installed Bloodstained: Curse of the Moon or Curse of the Moon 2, Grim Guardians: Demon Purge or Gal Guardians: Servants of the Dark (Steam) | yes: `rom-sprite` (`inti-osb`), `rom-icon` and `rom-sound` (`inti-sound`) from the game's folder, which is only read (`ROM_ART_RECIPES.md` 17) |
| `oos-convert` | resource recipes reading the player's own Castlevania: Order of Shadows (J2ME phone game: either v1.0.8 `.jar`, or a `.zip` holding them) | yes: `rom-sprite` (`j2me-frames`), `rom-icon` and `rom-sound` (`j2me-midi`, MIDI rendered by the tools' synth) from the `.jar`, which is only read (`ROM_ART_RECIPES.md` 22) |
| `pc98-convert` | resource recipes reading the player's own Rusty (PC-98) hard-disk image (`.hdi` / `.nhd`) | yes: `rom-sprite` (`pc98-tbl`), `rom-icon` and `rom-sound` from the disk, which is only read (7.4-7.6) |
| `item-slots` | the `item_slots` block (2.4): items numbered by the loader at each start | yes |
| `character-layout` | the `character_layout` block (2.6): more skill sets, slot groups or weapon category pages for characters | yes (read by OpenHoD only) |
| `behaviour` | the `behaviour` block (10.3): Lua / WebAssembly scripts and engine kinds, run by OpenHoD's own engine or the HoD proxy | yes (scripts use only the engine's API) |
| `packages` | the `packages` block | yes, standalone content only (9) |
| `text-keys` | the `text_keys` block (10.6): the mod's text by name, shown by OpenHoD's text lookup | yes (the mod needs a `uuid`; incompatible on a build without `text-keys`) |
| `code-patch` | groups with `host-*` writes (the game's program code) | **no** (built-in only) |
| `stage-time` | the `stage_time` block (10.1): the loader sets chapters' stage time limits while the game runs | **no** (built-in only) |
| `survival-arena` | the `survival_arena` block (10.2), which does nothing any more on OpenHoD 1.0.0: Survival's chapter is chosen in the game | only on OpenHoD 1.0.0, where it does nothing; **no** on older builds |
| `collision-shapes`, `hidden-warp`, `nathan-dss`, `card-icon`, `pad-message-box` | HoD proxy features (the Glyphs, Shield Rod and Familiars features are retired: those mods run as behaviour scripts; `collision-shapes` and `hidden-warp` are legacy names that now run as engine kinds, 10). OpenHoD has these parts itself, and no mod asks for them | **no** (built-in only) |

"Built-in" means a mod shipped in the tools' `tools/modloader/mods/` folder. A mod a player adds that names a
built-in-only capability is listed as **incompatible** (after it parses, before the game is checked).

### 2.2 `online`

**What the mod's parts do decides whether every player of an online room must have it, never this key** (since 2026-12-23; OpenHoD
only). It is still read, and changes nothing. The Mod Loader looks at each part (`hodlib/modmatch.py`):

- **Free** (nobody else needs it): a character of the mod with what only that character uses (its items and their shots, its
  looks, the scripts listed in its `scripts`), whatever damage they do; what changes one of the game's own characters itself (its
  entry with `scripts`, `motions` and `equips` of game items, its slots and values); what enemies drop, what chests hold (`loot`, `chest-items`, `enemy-drops`) and what the shop sells (`shop`),
  because each PC rolls and sells for its own player only; pictures, sounds, music, texts, icons and fonts; a sprite file (`.opd`) whose hit
  boxes, pivots and timing are the game's own, or a new one a recipe makes (`"new": true`, a name the game doesn't have). An `opd-append` overlay is free by
  itself: what uses its new animations is looked at.
- **Everyone must have it, with the same settings:** every other part. New items or weapons no mod character owns, or that are
  also given to a game character; consumables; changes to the game's own items, enemies
  and levels; new enemies, and with them all scripts of that mod; new shots, except one that only free items name as their `shot` (one that only a
  script fires counts); scripts that no character lists (format 1: see below); memory `groups`; sprites with
  other hit boxes or timing; anything the tools don't know.

A mod made of free parts only is never compared. In a mixed one the restricting parts count and its characters don't. When a
player joins, OpenHoD compares the lists. If they differ, the join is refused and both players read which mods to turn on, turn
off or set otherwise; the Online window of the Mod Loader can set them like the host's. The mod's page there says "Online: free" or
"Online: everyone in the room needs this mod", with the parts that cause it. Levels aren't in it, also when they bring items of their own: the level
itself is compared when it is
played. An installed pack that changes the game's own item tables is in it, and so is one without a level that adds items the game's own
characters may use.

**What a player without your new character sees** (OpenHoD): Axe Armor in its place, whatever your template (`host`) is, as the original game
shows a DLC character a PC hasn't got. A note says once whose mod to get. He has your player's position, facing, HP and death, and all
hits and damage are decided on your player's PC. He attacks with his own axe, whatever weapon yours holds. States your scripts add show
as standing or falling, and your own shots, sounds and drawings are left out.

**A character's script that changes the stage itself** (`hod.spawn_enemy`, `hod.clear_stage`, `hod.end_survival`, `hod.skeletons_go_on`,
`hod.next_chapter`, `hod.copy_blocks`, `hod.clear_blocks`, `hod.restore_blocks`, `hod.solid_box`) must match
too, and so must one that reaches `hod` by another way than `hod.<name>` (`hod[name]`, `local h = hod`, `_G`, a `rawget` of its own; `rawget(hod, "<name>")` and `if hod and hod.<name>` are fine). Only code counts, not comments or
texts. A WASM script counts by what it imports.

**So that your character mod stays free:** list its scripts in the character's `scripts`, give its items to that character only (format 1: `characters` and a mask of 0), and
put changes for everybody into a second mod. In format 2 name each shot its scripts fire as the `shot` of one of those items. In format 1
the scripts are free only when `behaviour.characters` names your mod's own characters and no others, and the block has no `enemies`,
`shots` or `motions`.

### 2.3 Identity: `uuid`, `depends`, `conflicts_with`

The tools key a mod, its items and its packages by **UUID**, never by name: the `id`, `title`, item ids and names are
display text and file names, so renaming any of them breaks nothing (the rules are `tools/hodlib/identity.py`).

- **A new mod** has a top-level `uuid`. In format 2 so does every item, character and enemy (2A.3); in format 1 each `item_slots`
  entry and each `packages` entry (9): make each at random (a UUIDv4: `hodtools new` does it for a new mod, `tools/hodlib/identity.py --mint` in the source). Upper case and
  braces are read; the canonical lower-case form is what the loader uses. The mod, its items, packages and characters may not
  share a UUID. In a mod with a `uuid`, an item or package without one is refused.
- **A new version** of a mod keeps every UUID (raise `version` instead; what players keep and lose: 2.5). **A copy made to start another mod gets new
  UUIDs** for everything, and a new `id`: two mods with one UUID are versions of one mod, and only one is used.
- **A mod made before UUIDs** (no top-level `uuid`) no longer loads (since 2026-12-06; it was read up to 0.8.1):
  the loader refuses it with "mod <id> has no uuid". To bring such a mod back **with its old identity** (saves, item
  numbers and other mods' `depends` stay valid), write the UUIDs `identity.py --migrate <file.hodmod>` prints (the
  same on every PC) into the manifest as `uuid` and into each item and package entry; `identity.py --mint` makes new
  ones for a mod that starts over.
- **Adding a mod** (the Mod Loader's Add): one with the `uuid` and `id` of an added mod replaces it (a new version).
  Refused, naming both mods (title and author): one with the `id` of a mod already there (added, or one that comes
  with the tools) that has another `uuid`, since the mod file, its resources folder and its `touches` tags go by id; and
  one with the `uuid` of a mod there under another `id` (remove that one first).
- **`depends`**: `[{"uuid": "<mod uuid>", "name": "Shield Rod", "min_version": 2}]`: each must be on too, at that
  `version` or later (`min_version` optional, 1 to 1,000,000). **`conflicts_with`**: `[{"uuid", "name"}]`: none may
  be on together with it. Only `uuid` is matched; `name` (at most 80 characters) is what messages show when the mod isn't there; any other key in an entry is refused. Copy the UUID
  from the other mod's manifest (or `identity.py --migrate` for one made before UUIDs). Neither may name the mod's own
  UUID, one mod twice, or one mod in both. A mod meant for older loaders as well may keep `requires` / `conflicts`
  (ids) next to them: a loader that knows the new keys ignores the old ones when the new ones are there. Without
  `depends` / `conflicts_with`, `requires` / `conflicts` are still read by id, for old mods only: a new mod never relies on them.

### 2.3a Load order, version ranges, optional dependencies, build features

- **`load_after` / `load_before`**: `[{"uuid", "name"}]` (same rules as `conflicts_with`). The Mod Loader's list is the
  stacking order (top first: a mod's files start from what the mods above it made, e.g. a `chest-items` `remove` of
  another mod's entry needs that mod above). Among the mods that are **on**, the loader places each mod after every
  mod in its `load_after` and before every mod in its `load_before`; everything else keeps the player's order (a mod
  moves only as far as it must; a mod that is off or not added is ignored; the list shows the result). A circle
  (A after B after A, also through a chain) is refused at Install, turning on and Start with the mods named: "load_after /
  load_before go in a circle: A -> B -> A (remove one of them)". A uuid can't be in both lists, nor in `conflicts_with`.
- **`depends` entries** also take `"max_version"` (the newest version of that mod it works with, 1 to 1,000,000, not below
  `min_version`; refusal "works with X only up to version N (version M is here)") and `"optional": true` (the mod
  needn't be on; if it is, `min_version` / `max_version` are still checked; the page doesn't list it as required).
- **`needs_features`**: lower-case names from the OpenHoD build's stamp (`openhod.json` "features", the fork's
  `src/hod/host.h` kFeatures, e.g. `"water-hazard"`, `"behaviour"`). The mod shows "incompatible" (it can't be turned on or
  started) with "it needs X, which this OpenHoD build doesn't have", or "only an OpenHoD build has (this game isn't
  one)" on the other games.

### 2.3b Item references, and notes on items

- **Item references** (table-edit recipe params, a package's def-clone params, feature settings, behaviour `rows` and `items`): name
  items by UUID only. Its own item: `{"item": "<item uuid>"}` (never with `kind` or `tested`). `"as"` says which number the reference
  becomes: `"index"` (the default: the item's index within its kind), `"id"` (its global item id) or `"ref"` (type << 16 | index,
  the form chests use). Another mod's item:
  `{"item": "<item uuid>", "name": "Refectio", "kind": "glyph", "tested": 8}` (`kind` required, `tested` required in
  recipes, `name` for messages): the loader finds the item among the items of the mods that are on at each start (its
  mod off: "the item <name> is not on this start"). A format 1 mod can't name a format 2 mod's item ("which only format 2 mods can name"). Item ids are display text: name items by UUID only (the item
  slots registry, `item_slots.json` v2, is keyed by item UUID).
- **A character's starting items** (tools after 0.7.3): a package's `def-clone` params (9.1) may hold item references
  too, so a def's `item_0`-`item_3` and `collection_N` follow the items to whatever numbers they get:
  `"item_0": {"item": "<sub-weapon uuid>", "as": "id"}` (`id`: the item's game id, the kind's base + its index; a
  sub-weapon at index 20 is 1571). The parse checks them with the numbers the mod was made with (`tested_index`, or
  `tested` for another mod's); each start the loader puts that start's numbers in and makes the package again when
  they change (its content hash), so a record is never left with another start's numbers. In a package only
  `def-clone` and `table-row` params take them (a table-row only in `rows`, `set` and `sprites`: its `first`,
  `utility` and the rest stay numbers; other make kinds' are refused). A UUID that is neither one of the mod's items nor another mod's with `kind` and `tested` is
  refused ("the item ... is not one of this mod's items"); another mod's item that is off at a start keeps the mod off
  ("the item <name> is not on this start"). **An older Mod Loader refuses such a mod** ("a number from
  0 to 4294967295"), and the HoD proxy only ever sees the record as made, so nothing older can misread it; a mod that
  must also load on 0.7.3 or older keeps plain numbers.
- **Selling an item in the lobby shop**: an `item_slots` entry of kind `weapon`,
  `armor`, `subweapon` or `consumable` may have `"shop": {"price": 1200, "unlock": "always"}`. `price` is the buy price
  in gold, 1 to 99,999,999 (the game buys it back for a quarter); `unlock` is `"always"` (default: listed from the start)
  or `"unlock"` (listed only once the game unlocks its extra shop stock). The shop lists the item on the tab of its kind
  for every character its row's character mask allows (weapon +0x38, armor +0x14, subweapon +0x22; consumables have
  no known mask): a sold weapon, armour or subweapon whose mask is 0 is refused. **Without `shop` the item is not sold**, even when its
  row was copied from a sold item. The loader writes the shop class and price itself: a `set` on the class (weapon
  +150, armor +78, subweapon +70, consumable +58, u16) is refused, and with `shop` also one on the price (+52, +70,
  +30, +48, u32). Souls, skills (glyph, spell, darkmagic, spirit, beast), martial arts and special items can't be sold.
- **An item's package**: an `item_slots` entry may have `"package": N` (1-99) when files
  of its own must sit next to its row: the game looks a DLC weapon's sprite up in the package that holds the weapon's
  row, so the Shield Rod's weapon names `"package": 2`, where its sprite overlays go. The loader then makes that
  kind's table in package N only (it must be installed, hold no table of the kind and have
  the text banks); without `package` the loader picks the lowest package that can. Not for martial arts.
- **An item's highest index** (tools after 0.6.1): `"max_index": N` (at least its
  `tested_index`) when game code only accepts the item up to N, such as Shanoa's weapon gate (dllShanoa takes
  weapons 139-163 with glyphs v9's writes): Arcus, Ascia and Scutum at
  161-163 name `"max_index": 163`. The loader numbers such items first, never above N (an index registered above
  it moves, with a note); with nothing free up to N the mod can't be on and says why. There is no lowest index:
  the official ones are always taken.
- **Who may use an item**: an `item_slots` entry of a kind whose
  character mask is known (weapon, armor, subweapon, soul, darkmagic, spell, glyph, spirit, beast, martial) may have
  `"characters": [{"character": "<uuid>"}, ...]`, 1 to 256 references: the mod's own characters, or another mod's with
  `"tested"` (the seat it was made with) and `"name"` (no `"as"`: it is always the seat's bit). At each start the loader
  ORs each one's bit (`1 << (seat - 1)`) into the row's mask, after the entry's `set`, so the item follows its
  characters to whatever seats they get (set the mask to 0 to leave it to them; a sold item may then have mask 0). A
  listed character without a seat that start keeps the mod off ("the character X has no seat on this start").
  On an OpenHoD build with `char-modules` characters have no seats: the mask stays as the row gives it, and the item goes on each
  named character's own list of what it may use.
  Refused for consumable and special (mask unknown). A character's equipment screen also needs the def's
  equipment-row mask (+0x2C) to show the item's row, e.g. a host def-clone's `"bits": [[0x2C, "u16", 0x3000, 0]]`
  for the RB and Enchanted rows of cards.

### 2.4 `item_slots` (the block's keys)

(A new mod for OpenHoD writes `items` of format 2 instead, with no index, table or row to pick: 2A.6.)

`"item_slots"`: a list of 1 to 64 items (needs `item-slots`, and the capability needs the block). Any other key in an
entry is refused ("unknown key").

| Key | Rule |
| --- | --- |
| `id` | `^[a-z0-9][a-z0-9-]{0,39}$`, unique in the mod |
| `uuid` | 2.3 |
| `kind` | `weapon`, `armor`, `subweapon`, `soul`, `darkmagic`, `spell`, `glyph`, `spirit`, `beast`, `martial`, `consumable` or `special` |
| `tested_index` | the index the item was made with, at or above the kind's first free one: weapon 145, armor 250, subweapon 20, soul 90, darkmagic 5, spell 26, glyph 8, spirit 3, beast 5, martial 11, consumable 64, special 12. It is only a wish: an index already taken gives the item another one. The game has room below 500, 1000, 100, 200, 10, 200, 100, 50, 10, 100, 5000 and 1000 (same order); a higher number is accepted, but only an OpenHoD build with `item-ext-ids` gives indexes from there on (it never runs out). Elsewhere a full kind keeps the mod off ("no free ... index is left") |
| `max_index` | optional: the highest index it may get, at least `tested_index` (2.3b) |
| `from`, `from_sha256` | the kind's table the row is copied from (`data/player/<set>.dat` or `dlc:NN/data/item/<set>_dlcNN.dat`) and its sha256; both left out when `blank` |
| `row`, `blank`, `check`, `set`, `fill` | as a table-row recipe's row (7.2) but with offsets 4 .. size + 3 (14); the text offsets are the loader's own and can't be `set` |
| `text` | `{lang: [name, description]}` for `de`, `en`, `es`, `fr`, `it`, `ja`; `en` required, a language left out takes `en`'s; each string under 1024 bytes (`\n` starts a new line; the help box breaks none by itself: at most about 35 Latin or 17 Japanese letters a line, 2 lines), or `{"game": [group 0-63, index 0-65535]}` (one of the game's own texts) |
| `shop`, `characters`, `package` | the notes above in 2.3b (`shop` only for weapon, armor, subweapon, consumable; `characters` not for consumable or special; `package` not for kinds that live in the base table) |
| `menu_category` | weapons only, OpenHoD only (others ignore it): the equipment menu's category page the weapon is listed under. A stock category that has a page (1, 2, 4-12, 14-20), or a new category's name (1-60 bytes UTF-8, no control characters): each name becomes a page after the stock ones, titled with the game's category prefix and the name, on the hand rows of characters 1-2 (and of a character whose layout has `"pages": "weapon_categories"`) while the list holds such a weapon. Any number of names; after the first 224 of all mods together a page opens like any other but isn't remembered for the next time. A character whose hand slot is in `fixed_slots` can't open that list, so `"pages"` shows nothing there (the stock frames of Yoko, Jonathan, Charlotte, Julius, Richter, Simon, Maria and Fuma fix their hands). The weapon's own row (its moves, the category player code reads) is unchanged |
| `glyph` | weapons only, OpenHoD only (builds with `glyph-weapons`; others ignore it): how Shanoa, or a character on her moves, uses the weapon. `true`: as her weapon glyphs (the cast pose, no hit box, a `cast` event that carries the weapon). `false`: as her rapier (the thrust, with a hit box; it needs art for her, or it hits nothing; she has no slash). Left out: a weapon whose row has class 19 and no art for her (a copy of Lapiste, Pneuma, Dextro Custos or Sinestro Custos without its own art) is a glyph, every other one thrusts. In format 2, a weapon with `copy_of` one of those four also fires its original's shot, with the power of its own row; any other glyph weapon needs a script that makes the shot on `cast` |
| `slot` | OpenHoD only (others ignore it); subweapon, soul, darkmagic, spell, glyph, spirit, beast, martial: which slots hold it, `"skill"`, `"special"` or `"enchant"`. Left out: the kind's own rule |
| `shot` | OpenHoD only; the same kinds but martial: the shot it fires. `{"type", "module", "line"}`: `type` must be the kind's (soul 0, subweapon 1, darkmagic 2, glyph 3, spirit 6, beast 7, spell 8); `module` the UUID of the behaviour mod that makes the shot, or a shot module's name (`dllshot...`); `line` (optional, only with a UUID) the id of one of that mod's behaviour `shots`, needed when it has more than one. When the shot can't be found the mod is on and its line in the list says "its shot won't fire on OpenHoD" |
| `motion` | OpenHoD only; the same kinds as `slot`: the cast motion, `"cast"`, `"throw"` or a motion id 0-65535 |

### 2.5 Keeping items, equipment and characters across versions and saves

The game save (`savedata.dat`) holds things by game number; the tools hand numbers out per start by UUID, and the
Mod Loader moves the save's bytes when a number changes. Everything a player keeps between versions of your mod hangs
on your UUIDs staying the same.

**Identity rules** (`tools/hodlib/identity.py`, `tools/hodlib/itemslots.py`):
- Keep every `uuid` in the manifest (the mod's, its items', characters', enemies' and packages') and every custom enemy's local
  `id` the same in every release. Never mint new ones for an update.
- Raise the top-level `version` (1 to 1,000,000) in every release. Renaming `id`, `title` or an item's `id` or name is
  safe: they are display text.
- If a UUID changes, the thing is new to the loader. A new item starts with 0 copies. In a save of the original format, if it takes the old item's
  number, the remap clears that number's bytes: copies, equipped slots and mastery. If it gets another number, the old
  copies stay, unseen, at the old number. A character with a new UUID loses its stored rows and gets its default
  equipment. A level with a new UUID loses its chapter records. When the remap rewrites the save, it first copies the
  old one to `<loader data>/save_backups/<xuid>-<date>-remap.dat`. That copy is the only way back.

**On OpenHoD the save itself is keyed by UUID.** A save OpenHoD has written holds mods' item copies, equipped mod items, mastery,
kill counts, chapter records and character rows by UUID, and the game puts each where this start's numbers say; the
Mod Loader rewrites nothing. What belongs to a mod that is off (or whose UUID changed) stays in the save, unused, and comes back,
equipped too, when that UUID is on again. Mastery has no index limit there. The list below is about a save in the original
format (15,104 bytes: the older PC build's, or one OpenHoD has not written yet).

**What the Mod Loader carries for you at each start** (the game closed; `tools/hodlib/saveremap.py`,
`tools/hodlib/charsave.py`):
- The save's numbering lives in `<content root>/hodmods/_profiles/<XUID>/numbers.json`, next to the save. When this
  start's numbers differ from it, the save is rewritten in one pass:
  - items, by item UUID: inventory copies, and equipped slots for all 16 characters;
  - mastery, by an item's index within its kind (sub-weapon, glyph, spirit and beast only; indexes above 49 are lost);
  - chapters, by level UUID: high scores, best times, music rows, cleared flags and the last-chapter byte;
  - kill counts, by enemy record (a custom enemy's record UUID is made from its level's UUID and its local `id`).
- Mods that are off keep their bytes at their old numbers. Pinned and official numbers are never moved or cleared.
- A new character (seats 12-15, given out per start by character UUID): when a seat changes holder, the old holder's
  290 bytes of rows go to `<content root>/hodmods/<mod uuid32>-SAVES/<XUID>/character_rows.bin`, stored with the
  item numbers they used. The new holder's stored rows come back with their equipped and mastery item numbers mapped
  to this start's numbers. An item that is gone becomes an empty slot or mastery 0. A character with no stored rows
  starts from zeros, so the game gives it its default equipment.
- None of this involves your scripts. It only works if the UUIDs stay the same.

**Mod save data, `hod.store`** (`tools/hodproxy/behaviour/bh_store.h` header; `BEHAVIOUR_API_SPEC.md` "Mod save
data" A-I and v0.24):
- There is one key-value store per behaviour mod per game profile. It is keyed by the mod's UUID, never its `id`:
  `<content root>/hodmods/<uuid32>-SAVES/<XUID>/store.json`. Install, update, reinstall and turning a mod off never
  touch it. A new game save sets the old stores aside as `<XUID>.old-<date>`.
- Changes are committed with the game's own save: written after the game's save file, so both are kept or both are
  lost. `hod.store.flush()` writes at once, but only in `stage_end` and `menu` handlers, at most once per 10 s.
- The store is ready only from the `store("loaded")` event. Before that, writes are refused.
- **Keys and values:** a store holds at most 16,384 keys. A key is 1-64 of `a-z 0-9 _ . -`; with any other (a capital, a space) `set`
  returns false and nothing is kept. A
  string holds at most 4 KB; a table is flat, with string keys only or 1..n. All calls: `ready()`, `get`, `set`, `clear`, `keys()`,
  `size()` (used, most), `status()`, `writable()`, `flush()`, `version()`, `set_version(n)`. `status()` is `ok`, `new`, `backup`, `lost`,
  `newer`, `newer_mod`, `debug`, `off` or `in_use`.
- Version guard (OpenHoD, or a proxy with `hodstores 2`): every write stamps the store with your `version`. A store stamped by a
  newer version than the one installed is read-only for the whole start: `status()` is `"newer_mod"`, `set`, `clear`
  and `set_version` return false, and reads still work. The Mod Loader's Clear is the way back for a downgrade on
  purpose. Check `hod.store.writable()` before writing.
- A stored table holds up to 256 entries; on OpenHoD builds from train-9 on any number, within the store's 1 MB. An older build can't read a
  store that holds a bigger table: it sets the file aside as `store.json.bad-<time>` (it is kept) and starts empty (`status()` is `"lost"`).
- Your own layout version: `hod.store.version()` / `hod.store.set_version(n)` (the header's `data_version`). Migrate
  in the `store` handler, and set the new number last.
- Tools and Game-sense kits read a store live on OpenHoD with the game API's `store.get {mod, key?}` (read only,
  uncommitted changes included), no need to wait for a save.
- To take over another mod's store (a mod you replaced, with another UUID), use `"behaviour": {"store_from":
  ["<uuid>", ...]}` (at most 4). When your mod has no store of its own, the engine reads the first listed store that
  exists and copies it into your folder at your first write. The source store stays.

**What to put in the store, and what not to** (the code here is `api 1`; a format 2 mod's scripts name items with
`hod.item("<name>")`, which has `.uuid`, and have no `hod.data("items")`: 2A.8):
- Store names or UUIDs (`IT.name.uuid` from `hod.data("items")`), never raw item, chapter or seat numbers. Numbers
  differ between installs and starts.
- Counts the game must agree with stay in the game's save. Read them with `hod.owned(p or nil, id)` and
  `hod.saved_equip(character, slot)`, and never keep a second copy that you treat as the truth.
- "Give once" keys (`given.<uuid>`) are set in the same handler as the give. They then land in the same commit as the
  item. Never `flush()` them.
- Don't write a layout your code doesn't know: when `version()` is higher than your code's, only read.

```lua
local DATA_VERSION = 2
hod.on("store", function(reason)
  if not hod.store.writable() or hod.store.version() > DATA_VERSION then return end
  if hod.store.version() < 2 then                        -- v1 kept "rod" as a number; v2 keeps a table
    local old = hod.store.get("rod")
    if type(old) == "number" then hod.store.set("rod", {level = old}) end
  end
  hod.store.set_version(DATA_VERSION)                    -- last, after every migration step
end)
```

**Repair in a script when an item's UUID was lost** (a fallback only: keeping the UUID is the fix). Every release
mirrors owned counts into the store, keyed by a stable local name, with the item's UUID. A later version whose item
has another UUID reads the mirror and gives the copies back once:

```lua
local IT = hod.data("items")                  -- behaviour.items: {name = {id, uuid, ...}} with this start's numbers
local MIRROR = {"shield_rod"}                 -- local names you never rename
hod.on("stage_end", function()
  if not hod.store.writable() then return end
  for _, name in ipairs(MIRROR) do
    local it = IT[name]
    local n = it and hod.owned(nil, it.id)    -- this machine's save
    if n then hod.store.set("own." .. name, {uuid = it.uuid, n = n}) end
  end
end)

local owed = {}
hod.on("store", function()
  if not hod.store.writable() then return end
  for _, name in ipairs(MIRROR) do
    local m, it = hod.store.get("own." .. name), IT[name]
    if m and it and m.uuid ~= it.uuid and not hod.store.get("migrated." .. it.uuid) then owed[name] = m.n end
  end
end)
hod.on("after_update", function(p, dt)
  if not hod.get(p, "is_local") then return end
  for name, n in pairs(owed) do
    local it = IT[name]
    local have = hod.owned(p, it.id) or 0
    if n <= have then owed[name] = nil
    elseif hod.modify_item(p, it.id, math.min(9, n - have)) then
      hod.store.set("migrated." .. it.uuid, true)   -- same commit as the copies: never flush it
      owed[name] = nil
    end
  end
end)
```

Limits of `hod.modify_item` (spec v0.41, 10.3): only items listed in the mod's `behaviour.items`, and not money or
hearts. It needs this machine's live player in a stage: there is no give on the menus. The change is -9 to 9, clamped
to the item's maximum. It is queued until the player's next drain, adds stage score as a chest does, and is saved at
the game's next save. It can't put equipment back on other characters, and it can't restore mastery. It also takes
official items: list them in `behaviour.items` as `{"official": <index>, "kind": "<kind>"}` (spec v0.41 addendum).

**Release checklist (no lost items, equipment or characters):**
1. Diff the new manifest against the last release: the top-level `uuid`, every `item_slots` / `packages` `uuid` and
   every custom enemy `id` are unchanged; no entry was copied in from another mod with its UUID.
2. `version` is higher than the last release's.
3. If the store's layout changed: raise `DATA_VERSION`, migrate in the `store` handler, and set the version last.
   Never write when `version()` is higher than your code knows.
4. Store keys hold names or UUIDs, not numbers; game counts are read from the save, not copied.
5. A removed item's copies stay in the save: on OpenHoD under its UUID, in an original-format save at its old number until
   another item gets that number, which clears them. A character's stored rows lose it (empty slot, mastery 0). Say so in the release notes.
6. Test the update on a copy of a save made with the old version. Check that copies, equipped slots, mastery and the
   character's rows come through (`hod.owned`, `hod.saved_equip`). The Mod Loader's notes list only what moved.

### 2.6 `character_layout` (skill sets, slot groups, weapon pages; OpenHoD only)

A list of one entry per character (each character once); `needs` names `character-layout`. Rules: `tools/hodlib/charlayout.py`.
In format 2 the same keys go in a character's `layout` (2A.6).

```json
"character_layout": [{"character": "<character uuid>", "sets": 2,
                      "groups": [{"name": "familiar", "slots": 1, "accepts": ["soul:enchant"], "title": {"en": "Familiar"}}]}]
```

| Key | Rule |
| --- | --- |
| `character` | the character's UUID (required): one of the mod's own, another mod's or an official one |
| `sets` | 1 to 65535 (default 1): how many sets of skill slots the player switches between. With two mods on one character the higher number counts |
| `groups` | only for a character this mod adds: extra slots after the game's 15. Each has all of `name` (`^[a-z0-9][a-z0-9-]{0,23}$`, once per character, not `hands`, `head`, `body`, `legs`, `feet`, `acc`, `skills`, `special`, `enchant` or `item`), `slots` (1 to 65535), `accepts` (one or more item kinds of 2.4, none twice, each `"<kind>"` or `"<kind>:<slot>"` with a `slot` value of 2.4, which only the skill, spirit, beast and martial kinds have; **the first is `weapon`, `armor`, `<kind>:special` or `<kind>:enchant`**, else the mod is refused) and `title` (`{lang: text}`, 1 to 40 characters, `en` required). A second mod that gives the same character groups can't be on |
| `pages` | `"weapon_categories"` (the only value): the character's hand rows get the weapon category pages (`menu_category`, 2.4) |

An entry that changes nothing (`sets` 1, no `groups`, no `pages`) is refused. An OpenHoD build without `char-layouts-any` takes at
most 16 sets, 8 groups and 16 slots a group; the mod can't be on there with more.

## 2A. Format 2: a mod with no slot numbers (OpenHoD)

`"format_version": 2` is a second manifest format, read by `tools/hodlib/hodmod2.py` (the reader), `mod2check.py` (what the Mod
Loader does with the result) and `sharedchars.py` / `sharedloot.py` (what a character's folders and chests must hold). The
file is still a `.hodmod` zip (section 1). Sections 3-10 describe **format 1**: format 2 has no `needs`, `groups`, `builds`, `item_slots`
or `behaviour`, and takes from those sections only what this section names (`options`, `overlays`, `resources`, `text_keys`, recipes).
The rule of the format: **a manifest holds no number that picks a place** (no index, icon cell, seat, package, text id, shot id).
The Mod Loader and OpenHoD pick the numbers at each start; a mod, its scripts and its saves go by names and UUIDs.

### 2A.1 Which format to write

| Write | When |
| --- | --- |
| **Format 2** | Every new mod for OpenHoD: items, characters, colors and sprites (`looks`), enemies, shots, chests, drops, scripts, options, replaced game files, things for levels. No `tested_index`, `from`/`row`, seat or package to choose, so two mods can never clash over a number, and 100 character mods can be on together |
| **Format 1** | Only to keep a mod for the older PC build going. What format 2 leaves out doesn't help on OpenHoD either: OpenHoD refuses a mod with `groups` (memory and code writes), so write a script. What only format 1 can say on OpenHoD so far: more skill sets for one of the game's own characters (`character_layout`, 2.6); PNG textures for scripts (`assets.textures`, `hod.texture`); a script's `spawn`, `pure`, `rows`, `store_from` and `reload`; a character's `menu_palettes`, `menu_column` and `voice_bank` (10.3) |

Format 2 reads these format 1 blocks, with the rules of sections 2, 2.3, 2.3a, 3, 6, 8 and 10.6: `made_with`, `published`, `depends`,
`conflicts_with`, `load_after`, `load_before`, `needs_features`, `options`, `overlays` (fewer recipes, 2A.6), `resources`, `text_keys`. A format 1 mod and a format 2 mod can be on together.
To check one: `hodtools check <file.hodmod>`, `hodmod.build_patch` (it hands a `"format_version": 2` manifest to the format 2 reader), or
`hodlib.hodmod2.parse(manifest, file_names)` (it gives a `Mod`, or raises `Mod2Error` whose message starts with the JSON path).

### 2A.2 What it runs on, and what it can't hold yet

**Only OpenHoD runs a format 2 mod.** Any other build lists it as "a mod of format 2, which only OpenHoD runs". The Mod Loader reads
the build's feature stamp (`openhod.json` `features`) and says in the mod list what is missing (`mod2check.readiness`):

| Feature of the build | Needed when | Without it |
| --- | --- | --- |
| `shared-package` and `item-table` | always | refused: "not supported by this build yet: it needs ..." |
| `char-modules` | the mod has `characters` of its own | refused |
| `text-keys` | the mod has `text_keys` | refused |
| `script-values` | the mod has `scripts` (they run as `api 2`, 2A.8) | refused, unless every script means the same in `api 1` and `api 2` (`apiboth.py`); then it runs as `api 1` |
| `mod-loot` | `loot` | the mod is on, a note says its chests and drops stay the game's |
| `skill-shots` | a skill with `copy_of` a game skill, no script | the copy shoots nothing (a note) |
| `glyph-weapons` | an item with `glyph` | `glyph` is not used (a note) |
| `select-voice` | a character with a `select` voice | older builds: only a character with a script has it, at most 15, fewer with sound banks of other mods (a note) |
| `char-mechanics` | `mechanics`, or more than 4 `borrow` entries | the reader adds it to `needs_features` by itself; the mod list says the build lacks it |
| `char-casts` | a `mechanics` group that casts (souls, glyphs, spells, dark magic, Maria's skills, spirits, subweapons) | as `char-mechanics` |
| `char-arts` | a `mechanics` group that is typed (weapon skills, martial arts) | as `char-mechanics` |
| `char-looks` | `looks` | the mod is on without them (a note) |
| `enemy-by-module` | `enemies` or `shots` | refused: "it has enemies, and this OpenHoD build doesn't have ..." |
| `script-enemies` | an enemy with `"body": "own"` (which needs no `enemy-by-module`) | refused |
| `enemy-shot-fall` | an enemy with `"body": "own"` whose shot falls (`gravity`), slows down (`slower`), is `harmless` at first, chases or has its own `power`, or whose script calls `me:shoot_later` | refused |
| `enemy-shot-brakes`, `enemy-shot-struck` | an enemy with `"body": "own"` with a shot that has `keeps_ahead`, or a `struck` that isn't as its `hit` | refused |
| `enemy-shot-ends-with-enemy` | an enemy with `"body": "own"` with a shot that has `"ends_with_enemy": true` | refused |
| `enemy-attack-element` | an enemy with `"body": "own"` that has a `touch_element` or `attack_element`, or a shot with an `element` other than `["slash"]` | refused |
| `maker-objects` | an enemy with `"body": "own"` whose file is an "Object to throw or break" of the Enemy Maker (`own.object`) | refused |
| `enemy-parts` | an enemy with `"body": "own"` that has `parts` | refused |
| `enemy-lets-go` | an enemy with `"body": "own"` that has a `lets_go` | refused |
| `enemy-ends-with-parent` | ... with `"ends_with_parent": true` in a row of it | refused |
| `enemy-death-anim` | an enemy with `"body": "own"` that has a `death_anim` and is no boss | refused |
| `dlc-copies` | a copy of any DLC enemy but the Bat and Legion | refused |
| `mod-shots` | any `shots`; and `script-values` when the mod has scripts too | refused |
| `shots-by-name` | `shots` | refused, as above |
| `enemy-by-module` | many sound banks | older builds hold 16 banks for all mods together |
| `stage-time` | `levels.time_limit` | refused: "it gives levels their own time limit, and this OpenHoD build doesn't have stage-time" |
| `kinds` | `levels.collision_shapes` or `levels.gimmick_tags` | refused. The single kinds an older build lacks (`kinds2`, `kinds4`, `water-hazard`, `gates`, `gimmick-tags`) refuse the start when a chapter uses them, as in format 1 |
| `music-zones` | `levels.music_zones` | the zones don't switch the music (format 2 has no Lua route for them) |

The reader adds what `levels` uses to `needs_features` itself (`stage-time`, `music-zones`, `kinds`, `kinds2`, `kinds4`,
`water-hazard`, `gimmick-tags`, `gates`, and `text-keys` for a tag's own prompt text).

Also refused: an item, start item, host, enemy or shot that comes from an official DLC package that isn't installed (a copied bat needs
DLC 04, a copied Legion DLC 02; shots need none); the same for a skill in `skill_list` or `growth`, a martial art named in `commands`, the character
`borrow` or `mechanics` takes moves from, and one of the game's characters whose body, voice or weapon art a recipe copies; art made from another
game's files (`art` kind not in the game-only list) without a `resources` block that takes them; an art id named but no `art` list; the
mod id `openhod-shared` (the shared package's own).

**What format 2 can't hold yet** (`hodmod2.OLD_BLOCKS`; each is refused with the reason): `needs`, `groups` (no memory or code
changes), `builds`, `behaviour` (write `scripts`; its `spawn`, `pure`, `rows`, `store_from` and `reload` have no form here, so `hod.spawn_enemy` makes only kinds the stage places; nor have `assets.textures`: draw from a `sprites` entry), `character_layout` (write `layout` in the character: only for your own ones, a game character's layout can't be changed), `item_slots` (write
`items`), `enemy_kit` (write `enemies` and `shots`),
`features`, `loader`, `requires` (write `depends`), `conflicts` (write `conflicts_with`). Also not read, so refused as "a format 2
mod has no such key": `online`, `backup` and `touches`. A top-level key starting with `_` is a note of yours and is ignored: write text
(an object in it with keys such as `index` is refused as a slot number, and `_todo` always, 2A.9). Its parts decide who needs it online (2.2).

### 2A.3 The rules

1. **A name is one of three things.** `"red-bag"` is this mod's own item or character (its `id`). `"game:<kind>/<name>"` is the game's
   own (`game:weapon/confodere`, `game:character/simon`, `game:stage/00-03`, `game:enemy/skeleton`, `game:difficulty/hard`). A **UUID**
   (or `{"uuid": "...", "name": "label"}`, the name only for messages) is another mod's item or character: it must be on, else the
   character that uses it is refused ("an item of a mod that is not on"). Kinds of `game:` names: weapon, armor, subweapon, soul,
   darkmagic, spell, glyph, spirit, beast, martial, consumable, special, character, enemy, stage, difficulty; in `levels` also cell and text.
2. **Find a game name with `hodtools names <text> [--kind K] [--uuid] [--json]`** (a misspelt one is refused with "did you mean ...").
   `hodtools list-chests [--stage 00-03] [--hard | --normal]` prints the chests of the stages (their place numbers).
3. **A number where a name belongs is refused**, with the JSON path and what to write: `format 2 has no slot numbers (5 here); write
   an item by its name: this mod's id, game:<kind>/<name>, or another mod's uuid`.
4. **UUIDs are the identity.** Saves, item numbers (which the Mod Loader gives at each start), other mods' `depends` and `{"uuid"}`
   names all go by UUID. The mod, every item and every character needs its own canonical lower-case UUID (`identity.py --mint`); a
   UUID may not repeat, and may not be a game item's. Ids (local names) can change between versions; **UUIDs must never change**.
5. **What may stay a number:** amounts (attack, price, chance, hp, mp), a motion id, a menu category, and places inside the mod's own
   files. Keys that mean a place are refused wherever they stand outside `set`, `stats`, `move`, `borrow`, `mechanics`, `held`, `hurt`, `layout`, `data`,
   `bins`, `options`, `overlays`, `charparts`, `resources`, `text_keys`, `made_with`, `published`, `depends`, `conflicts_with`, `load_after`,
   `load_before`, the `script` of an enemy or shot and an art recipe's `params` (`number_fields()` lists them): `default_code`, `code`,
   `codes`, `index`, `tested_index`, `max_index`, `first`, `last`, `item_id`, `weapon_index`, `weapon`,
   `table-row`, `row`, `from`, `from_sha256`, `check`, `fill`, `expect_rows`, `cell`, `cells`, `sheet`, `icon_cell`, `icon_id`,
   `icon_index`, `seat`, `seats`, `pin`, `character_id`, `def`, `seat_bits`, `bits`, `mask`, `characters_mask`, `table-bits`, `package`,
   `packages`, `built_package`, `max_package`, `text`, `text_id`, `text_ids`, `text_index`, `text_group`, `text_groups`, `name_text`,
   `title_text`, `bio_text`, `shot` (an item's `"shot": "<id>"` is fine), `shot_id`, `shot_type`, `art_id`, `sprite_id`, `menu_slot`,
   `portrait_slot`; a number as an `icon`, `art`, `name`, `title`, `bio`, `description`, `alias` or `prompt_text`; and an `{"item": ..., "as": ...}` reference.
6. **Files:** every path is `files/<name>`, no `..`, no backslash, no Windows device names (`con`, `nul`, `com1`), no names that differ
   only in case. A picture is a `.png` (an item's icon 16x16; portraits, slot pictures and palettes have their own sizes); a folder is `files/<folder>/` and must hold files.

### 2A.4 A small mod that passes the reader

Two items, who may use them, a chest, a drop and a script. (The files named here must be in the zip; the reader is given their names.)

```json
{
  "format": "hodmod", "format_version": 2,
  "uuid": "02f7ebcb-1eb8-483b-ad46-5357150d4ebb", "id": "red-bag-pack", "version": 1,
  "title": "Red Bag Pack", "author": "Example",

  "items": [
    {"id": "boomerang", "uuid": "1d945ae7-865f-4310-a2d5-4196b3797fc8", "kind": "weapon",
     "copy_of": "game:weapon/vampire-killer", "name": "Boomerang", "description": "Comes back.",
     "icon": "files/icons/boomerang.png", "art": "files/art/boomerang/",
     "set": {"attack": 40, "element": ["strike", "fire"]}, "shop": {"price": 500}},
    {"id": "red-bag", "uuid": "aa564ae9-d409-418c-84a3-dc2b9dc1a9fd", "kind": "subweapon",
     "copy_of": "game:subweapon/knife", "name": {"en": "Red Bag", "ja": "Red Bag"},
     "icon": "files/icons/red_bag.png", "set": {"power": 30, "mp": 5}}
  ],

  "characters": [
    {"id": "game:character/richter", "equips": {"items": ["boomerang", "red-bag"]}},
    {"id": "game:character/jonathan", "equips": {"items": ["boomerang", "red-bag"]}}
  ],

  "loot": {
    "chests": [{"stage": "game:stage/00-03", "difficulty": "hard", "chest": "boss", "item": "red-bag", "chance": 3.0}],
    "drops": [{"enemy": "game:enemy/skeleton", "item": "boomerang", "chance": 2.5}]
  },

  "scripts": [{"id": "bag", "lua": "files/bag.lua"}]
}
```

```lua
local bag = hod.item("red-bag")                -- an item value, never a number
hod.on("cast", function(p, e)
  if e.item == bag then hod.add_mastery(p, bag, 1) end
end)
```

The red bag is a copy of the knife, so it still throws the knife's shot; the mod list says so. A script that makes the hit itself calls
`hod.claim_skill{item = "red-bag", result = "handled"}`.

### 2A.5 A character mod that passes the reader

An own weapon, sub-weapon and card; a character on Simon who starts with them and learns by owning; and an entry that lets the
game's Julius use the sub-weapon. The pictures, `files/art/hero/` (an `.opd` with its `.csr` pages and `.col` palette), `files/sound/hero/`
(`.wav` files) and `files/art/menu/` (one `.png`) must be in the zip.

```json
{
  "format": "hodmod", "format_version": 2,
  "uuid": "a1a94de4-cf49-43ac-9315-be45912ff92b", "id": "my-hero-mod", "version": 1,
  "title": "My Hero", "author": "Example",

  "items": [
    {"id": "hero-whip", "uuid": "7b2c2134-b943-422a-be54-989d96f10fe1", "kind": "weapon",
     "copy_of": "game:weapon/vampire-killer", "name": "Hero Whip", "icon": "files/icons/whip.png",
     "art": "files/art/whip/", "set": {"attack": 60}},
    {"id": "bomb", "uuid": "1e80e436-6eda-4ced-822e-827e756f6e07", "kind": "subweapon",
     "copy_of": "game:subweapon/knife", "name": "Bomb", "icon": "files/icons/bomb.png", "set": {"power": 25}},
    {"id": "card", "uuid": "7b108d27-c93c-41f9-bcdd-2814706f4795", "kind": "soul", "slot": "enchant",
     "blank": true, "name": "Card", "icon": "files/icons/card.png", "set": {"mp": 10, "rarity": 2}}
  ],

  "characters": [
    {"id": "hero", "uuid": "8b2fe86a-5b1c-4e87-82ee-88badf67559a", "name": "My Hero", "title": "The Tester",
     "bio": "A character made for this guide.", "host": "simon", "stats": {"hp": 400, "str": 12},
     "start": {"main_hand": "hero-whip", "skill": "bomb", "enchanted": "card", "head": "game:armor/leather-plate"},
     "growth": {"by": "owned", "items": ["bomb"]},
     "equips": {"like": "game:character/simon", "items": ["hero-whip", "bomb", "card"]},
     "body": "files/art/hero/", "voice": "files/sound/hero/", "menu_art": "files/art/menu/",
     "hud_icon": {"portrait": [0.3, 0.05, 0.7, 0.3167]},
     "scripts": ["hero"]},
    {"id": "game:character/julius", "equips": {"items": ["bomb"]}}
  ],

  "scripts": [{"id": "hero", "lua": "files/hero.lua"}]
}
```

### 2A.6 Every key

Every table lists what the reader takes. A key not in the table is refused: `<path>: <thing> has no such key: did you mean X? (it
takes ...)`. "Text" is a string, or `{"en": "...", "de"|"es"|"fr"|"it"|"ja": "..."}` with `en` required; 1 to 1023 bytes per language
(an empty one only where the table says), no control characters except a newline. A language left out shows `en`.

**Top level** (`TOP_KEYS`)

| Key | Type | Required | Default | Rule |
| --- | --- | --- | --- | --- |
| `format` | string | yes | | `"hodmod"` |
| `format_version` | int | yes | | exactly `2` (a real integer; `true` and `"2"` don't count) |
| `uuid` | string | yes | | the mod's identity: a canonical UUID, never changes |
| `id` | string | yes | | `^[a-z0-9][a-z0-9-]{0,39}$`, not only digits, not a UUID; not `openhod-shared` |
| `version` | int | no | 1 | a whole number 1 to 1,000,000 (no `"0x.."` text) |
| `title` | string | no | the id | one line, at most 80 |
| `summary` | string | no | `""` | one line, at most 600 |
| `author` | string | no | `""` | one line, at most 80 |
| `warning` | string | no | `""` | one line, at most 600 |
| `made_with`, `published`, `depends`, `conflicts_with`, `load_after`, `load_before` | | no | | as format 1 (sections 2, 2.3, 2.3a). A UUID may not be in `depends` and `conflicts_with`, nor in `load_after` and `load_before`, nor in either of those and `conflicts_with` |
| `needs_features` | list of strings | no | `[]` | up to 32 feature names `^[a-z0-9][a-z0-9-]{0,47}$` the mod needs; the reader adds `char-mechanics`, `char-casts`, `char-arts` and what `levels` uses itself |
| `items` | list | no | `[]` | at most 1024 items, at most 89 of kind `martial` (all mods together share the game's 100 places, 11 are its own) |
| `characters` | list | no | `[]` | at most 256 entries: the mod's own characters, and at most one entry for each game character. Any number of them may have `scripts` on an OpenHoD build with the feature `mod-lists-grow`; an older build takes 4 in one mod, and the Mod Loader keeps a mod with more off there |
| `enemies` | list | no | `[]` | at most 256: the mod's own enemies (below) |
| `shots` | list | no | `[]` | at most 256: the shots its enemies and skills fire (below) |
| `loot` | object | no | `{}` | `{"chests": [...], "drops": [...]}`, up to 4096 each |
| `scripts` | list | no | `[]` | any number on an OpenHoD build with `mod-counts-grow`; an older one runs 16 for each mod, and with more the mod can't be on there |
| `data` | object | no | `{}` | 4 MB in all; only with `scripts`. An OpenHoD build without `mod-lists-grow` takes 32 files, with the ones the Mod Loader adds |
| `bins` | object | no | `{}` | 32 MB in all; only with `scripts`. An OpenHoD build without `mod-counts-grow` takes 8 files |
| `sounds` | list | no | `[]` | only with `scripts` |
| `sprites` | list | no | `[]` | only with `scripts`: sprites that belong to no item (below) |
| `looks` | list | no | `[]` | any number: more colors and alternate sprites of any playable character (below) |
| `art` | list | no | | at most 1024 art recipes (leave the key out when the mod makes none) |
| `resources`, `text_keys` | | no | | as format 1 (sections 8 and 10.6) |
| `options` | list | no | `[]` | as format 1 (section 3): at most 24, each with 1 to 8 choices and a `default` among them |
| `overlays` | list | no | `[]` | replaced game files, as format 1 (section 6), for what no other key does: see "Replaced game files" below |
| `charparts` | object | no | | what the Character Builder made the mod from; only the Builder reads it |
| `levels` | object | no | `{}` | what the mod gives levels: a time limit, music zones, collision shapes, mirror tags (below) |

**An item** (`ITEM_KEYS`; an entry of `items`)

| Key | Type | Required | Default | Rule |
| --- | --- | --- | --- | --- |
| `id` | name | yes | | `^[a-z0-9][a-z0-9-]{0,39}$`, not only digits, not a UUID; unique among the mod's items and characters |
| `uuid` | string | yes | | its identity: unique in the mod, never a game item's; never changes |
| `kind` | string | yes | | `weapon`, `armor`, `subweapon`, `soul`, `darkmagic`, `spell`, `glyph`, `spirit`, `beast`, `martial`, `consumable`, `special` |
| `copy_of` | `game:<kind>/<name>` | one of the two | | a game item **of the same kind** whose row the item starts from (row, art, icon, and its shot for a skill). A weapon without `art` of its own draws, and hits, only for a host the game has its art for: `game:weapon/vampire-killer` is Jonathan's, Julius's and Richter's whip, `game:weapon/vampire-killer-2` is Simon's |
| `blank` | bool | one of the two | `false` | `true`: an empty row. Exactly one of `copy_of` and `blank: true` |
| `name` | text | yes | | the item's name; or a text the game has itself, `"game:text/<name>"` (`hodtools names <text> --kind text`: a short list), which each player sees in their own language |
| `description` | text | no | `""` | may be empty; `"game:text/<name>"` as in `name`. **Write the line breaks yourself (`\n`):** the help box doesn't break lines, a longer line runs out of it onto the next page. The game's own item texts have at most 2 lines, each at most about 35 Latin letters (39 when they are narrow) or 17 Japanese ones; one Japanese letter takes the room of two Latin ones |
| `icon` | string or object | no | the row's | `"files/x.png"` (16x16), or a game item `"game:<kind>/<name>"` whose icon it takes. `{"art": "<art id>"}`: a recipe that gives one `.png`. That is how an icon comes from the player's ROM or another game's files: `rom-icon` without `sheet` and `cell`, `{"id": "boots", "kind": "rom-icon", "params": {"rom": "SLUS_00067", "icons": [{"relic": 18}]}}` (the other icon keys: section 7.6). With several icons in one recipe each picture is named by its `id` (`<id>.png`, without one `icon<place from 0>.png`) and `"output"` picks one. `"game:icon/<name>"`: a picture of the game's icon sheets that none of its items shows (`hodtools names <text> --kind icon`), for a kind with that sheet. `item-icon-art` and `card-icon-art` make a whole sheet and can't be used: name the `.png` itself |
| `art` | string or object | no | the row's | a folder `"files/x/"`, `{"art": "<id>"}`, or (weapon only) `"game:weapon/<name>"`: its art. One `.opd` with its pages and palette; a weapon may have 1 to 4 |
| `hit_boxes` | file | no | the art's | weapon with `art` of its own only: a `files/<x>.json` with other hit boxes for its frames, `{"<frame, from 0>": [[x, y, width, height], ...]}` in whole numbers from the sprite's origin (`[]`: none). The same ones go in each `.opd` of the art; frames not named keep theirs, and a frame a sprite hasn't is refused. So art made by a recipe can have boxes fitted by hand |
| `shot` | string | no | the shot of `copy_of` | subweapon, soul, darkmagic, spell, glyph, spirit, beast only: the `id` of one of the mod's `shots` (below) |
| `set` | object | no | `{}` | row values by name (2A.7); a value with no name goes by offset |
| `shop` | object | no | not sold | weapon, armor, subweapon, consumable only: `{"price": 1 to 99999999, "unlock": "always"\|"unlock"\|"never"}`. `unlock` default `"always"`; `"unlock"` lists it once the game unlocks its extra stock; `"never"`: no shop has it, and the price (0 too) only says what a player gets when selling it, a quarter |
| `chests_like` | `game:<kind>/<name>` | no | in none | weapon, armor, subweapon, soul, darkmagic, martial, consumable only: the item turns up by chance in the game's own chests wherever that item of the game does (its chest group), for a character that can use it. An item of the game that is in no chest by chance is refused at the install. To say which chests and how often: `loot.chests` |
| `slot` | string | no | the kind's rule | subweapon, soul, darkmagic, spell, glyph, spirit, beast, martial only: `"skill"` (the four skill slots), `"special"`, `"enchant"` (the enchanted slot). Decides where `start` may put it |
| `motion` | string or int | no | | the skill kinds above: `"cast"`, `"throw"` or a motion id 0-65535 |
| `menu_category` | int or string | no | | weapon only: a stock category with a page (1, 2, 4-12, 14-20), or a new category's name (1-60 bytes) |
| `glyph` | bool | no | by its row | weapon only: how Shanoa uses it (the `glyph` row of 2.4's table; with `copy_of` Lapiste, Pneuma, Dextro Custos or Sinestro Custos the weapon also fires its original's shot) |

**Row values by name** (`set`; `VALUES`). An element is one name or a list; `rarity` is 1 to 5; `mp`, `ability` are 0 to 65535; all
others are whole numbers -32768 to 32767. `attack` or `power` alone also sets `attack_max` / `power_max` (the value at full mastery).

| Kind | Names |
| --- | --- |
| `weapon` | `attack`, `attack_max`, `defense`, `element`, `mp`, `rarity`, `str`, `int`, `con`, `mnd`, `lck` |
| `armor` | `defense`, `ability`, `ability_value`, `rarity`, `str`, `int`, `con`, `mnd`, `lck`, `resist_slash`, `resist_strike`, `resist_pierce`, `resist_fire`, `resist_ice`, `resist_lightning`, `resist_holy`, `resist_dark`, `resist_curse`, `resist_poison`, `resist_stone` |
| `subweapon`, `soul`, `darkmagic`, `spell`, `glyph`, `spirit`, `beast` | `element`, `power`, `power_max`, `mp`, `rarity` |
| `martial` | `element`, `power`, `mp`, `rarity` (no `power_max`) |
| `consumable` | `rarity`, `str`, `int`, `con`, `mnd`, `lck` |
| `special` | `rarity` |

Elements (`ELEMENTS`): `slash`, `strike`, `pierce`, `fire`, `ice`, `lightning`, `holy`, `dark`, `curse`, `poison`, `stone`. Not in
`set` (each has its own key): `price`, `icon`, `art`, `name`, `description`, `mask`, `characters`.

**A character of the mod** (`CHARACTER_KEYS`; an entry of `characters` whose `id` is not a `game:` name)

| Key | Type | Required | Default | Rule |
| --- | --- | --- | --- | --- |
| `id` | name | yes | | as an item's; unique among items and characters |
| `uuid` | string | yes | | its identity; saves hold it |
| `name` | text | yes | | |
| `title`, `bio` | text | no | | may be empty |
| `host` | string | yes | | the game character whose moves and module it runs on: `"simon"` or `"game:character/simon"`. Installable hosts: alucard, axe-armor, charlotte, jonathan, shanoa, soma (in the base game), and those whose official DLC the player must have, else the mod is refused: julius (11), maria (12), richter (13), yoko (14), simon (15), fuma (16) |
| `stats` | object | no | the host's | `hp` 1-9999, `mp` 0-9999, `str`, `int`, `con`, `mnd`, `lck` 0-255; a stat left out is the host's |
| `start` | object | no | the host's | `{slot: item or null}`, 2A.6 start; `null` leaves the slot empty |
| `fixed_slots` | list of slot names | no | the host's | slots the player can't change; at most 64; not a slot that is in `equips.rows`; the host's def record must have the setting |
| `skill_list` | list of items | no | `[]` | items the character learns: subweapon, darkmagic, spell, spirit, soul, glyph or beast. The host sets how many: Soma 50, Charlotte 22, Jonathan 12, Julius and Richter 6, Alucard and Simon 5, Maria and Shanoa 4, Fuma and Yoko 3, Axe Armor none ("has room for N"). Not with `growth` |
| `growth` | object | no | | the same list with a rule and the same room, 2A.6 growth. Not with `skill_list` |
| `equips` | object | no | the host's rule | who may use what, 2A.6 equips |
| `layout` | object | no | stock | skill sets and slot groups: the keys of one `character_layout` entry (section 2.6) without `character`: `{"sets": 2, "groups": [{"name", "slots", "accepts", "title"}], "pages"}`. A group's first `accepts` entry is `weapon`, `armor`, `<kind>:special` or `<kind>:enchant`: the game leaves out a group that starts with anything else. `sets` and `slots` 1-65535, any number of groups; a layout that changes nothing (1 set, no groups, no `pages`) is refused: leave `layout` out; OpenHoD builds without the stamp feature `char-layouts-any` read up to 16 sets, 8 groups and 16 slots a group, and the Mod Loader keeps a mod with more off there |
| `body` | folder or art | no | the host's | one `.opd` with every `.csr` page and `.col` palette it names. Extra files are left out (a note) |
| `voice` | folder, art or `false` | no | the host's | `.wav` files named by line: `hurt` and `attack` (all the host's damage / attack lines), a line of its own (`atk2`, `recover`), `select` (Character Select); or ready `.xsb` + `.xwb` banks (one pair for both languages, or two pairs, Japanese named `VXJ_...` or `..._ja`); not both. `false`: silent. On `fuma` and `axe-armor`, which have no voices, only `select.wav` is taken: anything else is refused when the mod is installed |
| `select_voice` | `{"art": "<id>"}` | no | | a bank made by an art recipe, with a cue `VX_<bank>_SELECT` (a `host-voice-lines` cue `SELECT`): in place of the voice's `select.wav`. `"cue": "<name>"` beside `art` plays any other cue of the bank, `"cue_ja"` one of its Japanese twin; a bank the mod's `sounds` has too can be named |
| `menu_art` | folder or art | no | none (a note) | one `.png` portrait, or exactly the four `.dds` pictures `chara_SEL`, `ui_chara`, `ui_face`, `g_face` |
| `menu_like` | `game:character/<name>` | no | Simon | only with a `.png` in `menu_art`: whose menu pictures the portrait is laid out like (size, place, frame). It never needs a DLC: a game without that character's DLC gets Simon's sizes and places, with the frame of the base game. Axe Armor has none |
| `hud_icon` | file or object | **yes** | none: the Mod Loader never looks for a head | the character's head in the HUD's round face, beside the life bar. `"files/<name>.png"`: a square picture of the head. `{"portrait": [left, top, right, bottom]}`: the part of the `menu_art` `.png` with the head, as parts of its width and height from 0 to 1. Nothing else is taken (no `{"art"}`, no `game:` name). Leave it out only when `menu_art` has the four finished `.dds` (`g_face.dds` is the head), or names an art recipe that makes all four (`character-menu-art`, whose `crops.face` or `hud.png` is the head; `nathan-menu-art`, right for Nathan's own portrait only). With either, `{"portrait"}` is refused, a `.png` here takes the place of their head, and `menu_boxes` and `menu_like` aren't used (a note). How to find the numbers: below |
| `menu_boxes` | object | no | made from `hud_icon` | two other parts of the `.png` portrait: `"panel"` (the menus' face panel; best 4:3; left out: a 4:3 box twice as wide as the `hud_icon` box around the same middle, or the whole portrait when `hud_icon` is a file) and `"select"` (Character Select; left out: the whole portrait), each `[left, top, right, bottom]` from 0 to 1. The HUD's head is not here: it is `hud_icon` |
| `slot_icons` | object | no | `{}` | only `"enchanted"`: a `.png` or `{"art"}` (the equipment page's picture for that slot): at most 64x48, a smaller one stands in the middle; more than 15 colours are brought down to 15. The Mod Loader draws it at each start, for this character only, with its dimmed look in the tones of the game's own icons. Any number of mods can have one; two mods with a picture for the same character of the game: the lower in the list is shown |
| `slot_names` | object | no | the game's | `{"<slot>": text}`: the header of the equipment list while this character changes that slot, such as `{"special": "Action Card", "enchanted": "Attribute Card"}` (the game's own: "Personal Skill", "Enchantment Soul"). One line, at most 80 characters. Every build with list headers shows one text of up to 24 plain letters for `special` and `enchanted`; other slots, languages and longer ones need the build feature `slot-headers` (else the English one is shown where it can be, and a note names what is lost). Two mods with one game character's slot: the lower in the list is shown |
| `scripts` | list of script ids | no | `[]` | each must be in the mod's `scripts`; the character's player hears these scripts |
| `commands` | object | no | the host's | needs `scripts`: what the host's typed commands ask for. `{"<command>": "<martial art>"}`: a command is named by what the host's own asks for, `"weapon-skill"` (Simon, Soma, Alucard) or its martial art (`game:martial/...`: Jonathan, Julius, Richter, Maria); the value is a martial art (the mod's, the game's or another mod's UUID), `"weapon-skill"` or `null` (nothing). A host without typed commands is refused; a wrong name is told with the right ones |
| `motions` | file | no | | a `files/*.json` of the character's own moves for its scripts (only useful with `scripts`) |
| `move`, `native_off`, `borrow`, `mechanics` | | no | | the script engine's keys, as the Character Builder writes them (section 9.1, "What the Character Builder writes"); each needs `scripts`; `borrow` and `mechanics` take `"from": "<game character>"`; as many moves as the frame has free slots and any number of groups on an OpenHoD build with `char-data-grow`, at most 8 entries each before |
| `states`, `held`, `hurt` | list | no | `[]` | the script engine's keys too, each needs `scripts`: the ids of the states its scripts make with `hod.state` (as many as the host has free places: 9 to 16), the moves that go on while a button is held, and the states it goes to when hurt. Their form: 10.3, `characters`. Example: `examples/script_features/held_spin` |
| `hidden` | bool | no | `false` | not listed on Character Select |

A folder is `"files/<folder>/"` or `{"art": "<art id>"}` (the files an art recipe makes).

**`hud_icon`: every character says which picture is its head.** The key is required, also without `menu_art` and for a `hidden`
character. Nothing guesses it: not the reader, not the Mod Loader, not `modernize`. The Character Builder asks its user to drag a square
over the head of their own portrait and writes that box (without a portrait it draws a plain figure, whose head it knows). OpenHoD only
shows the finished picture. So look at the portrait and write where the head is:

1. Find a square around the head in pixels: left, top, right, bottom. Hair and chin inside, a little room around them. The corners
   are cut off by the round frame.
2. Divide left and right by the picture's **width**, and top and bottom by its **height**.

Example: the portrait is 400 x 600, and the head is in the square from (120, 30) to (280, 190). 120 / 400 = 0.3, 30 / 600 = 0.05,
280 / 400 = 0.7, 190 / 600 = 0.3167:

```json
"menu_art": "files/art/menu/", "hud_icon": {"portrait": [0.3, 0.05, 0.7, 0.3167]}
```

A square in pixels is not a square in these numbers unless the picture is square. A head drawn as a picture of its own needs no
numbers; it is fitted whole into the round frame:

```json
"menu_art": "files/art/menu/", "hud_icon": "files/art/head.png"
```

Can't see the portrait? Ask the author for the box or for a head picture. Don't copy the numbers of this example: they cut
another picture in the wrong place, and no message tells you.

**start and slots** (`SLOTS`, `SLOT_KINDS`): the slot names, in the game's order, and what each takes. An item with its own `slot`
goes only where that says (`skill` = `skill`..`skill_4`, `special`, `enchant` = `enchanted`).

| Slot | Takes (item kinds) |
| --- | --- |
| `main_hand`, `off_hand` | weapon |
| `head`, `body`, `arms`, `feet`, `accessory_1`, `accessory_2` | armor |
| `skill`, `skill_2`, `skill_3`, `skill_4` | subweapon, darkmagic, spell, spirit, soul, glyph, beast |
| `special` | soul, glyph, beast, martial |
| `enchanted` | soul |
| `item` | consumable |

**equips** (`{"like", "items", "kinds", "rows"}`): `like` a game character (`game:character/simon`): everything it may use; `items` a list of
items (up to 4096, none twice); `kinds` a list of item kinds the character may use every item of; `rows` slot names whose equipment row is
shown although the host's rule hides it. A character always may use its `start` items and its `skill_list`. Without `equips` it may
use what its host may. **`equips` replaces the host's rule:** without `like` the character may use only what is listed, and none of the host's
items; add `"like": "game:character/<host>"` to keep them. A **weapon, armor or skill is only usable by a character that lists it** (there is no `characters` key on an item;
consumables and special items are for everyone): give the
game's characters entries too, such as `{"id": "game:character/soma", "equips": {"items": ["boots"]}}`. `hodtools check` names an item
nobody can use.

**growth** (`{"by", "items"}`): `by` is `"none"` (the list gives nothing), `"owned"` (a bonus for each listed item the character owns)
or `"mastery"` (a bonus for each one it has mastered; only subweapon, glyph, spirit, beast items). `items` is the list (up to 4096).
`skill_list` alone picks `mastery` when all its items have mastery, else `owned`.

**An entry for a game character** (`CHANGE_KEYS`; an entry of `characters` whose `id` is `game:character/<name>`; once for each)

| Key | Rule |
| --- | --- |
| `id` | `game:character/<name>` (required) |
| `equips` | as above: lets that character use the mod's items |
| `slot_icons`, `slot_names` | as above |
| `scripts` | script ids: the script hears that game character's player (the game's own, not a copy) |
| `motions` | a list of `{"action", "anim"}`: the animation a move of this game character shows; needs a script in the mod. `action` is the move's number in the game, `anim` an animation of its sprite, `{"overlay": "<an opd-append overlay>", "new_anim": n}` (its n-th added one, from 0), or `{"<option>=<value>": either, ...}`. Any number (16 in a mod on a build without `mod-lists-grow`) |

**An enemy** (an entry of `enemies`). It is a copy of an official DLC enemy, with stats, art and scripts of its own. On a build with
`dlc-copies` nothing is built: the copy runs on the official DLC's own code. An older build copies only the bat and Legion, and the Mod
Loader builds their modules on the player's PC (a few minutes each, once). Players place it in a level with the Level Editor.

| Key | Type | Required | Rule |
| --- | --- | --- | --- |
| `id` | name | yes | unique among the mod's enemies and shots. Scripts use it: `{enemy = "poison-worm"}` |
| `uuid` | string | yes | levels name the enemy by the mod's UUID and this one: it never changes |
| `copy_of` | name | yes | `game:enemy/<name>` of any of the 40 official DLC enemies (`hodtools names` finds them). `r-vampire-bat` (DLC 04) and `legion` (DLC 02) work on every build with mod enemies, the others need `dlc-copies`: an older build refuses the mod. A base-game enemy can't be copied. The player needs that DLC: without it the mod can't be on (2A.2). The Count, Beelzebub, Legion and Ryukotsuki, copies counted: two different ones in one level need a build with `big-bosses-together`; an older one refuses them at install |
| `name`, `description` | text | `name` | the Compendium's; at most 40 and 120 characters in English |
| `boss` | bool | no | `false` |
| `stats` | object | yes | `hp` (required, 1-999999), `attack` (0-9999), `defense` (0-999), `points` (0-999999); `resist_slash`, `resist_strike`, `resist_pierce`, `resist_fire`, `resist_ice`, `resist_lightning`, `resist_holy`, `resist_dark`, `resist_curse`, `resist_stone`, `resist_poison` (-100 to 100) |
| `art` | source, `.opd` | for a Legion copy | without it a copy looks like the enemy it is made from |
| `portrait` | source, `.png` | yes | the Compendium's picture |
| `voice` | source, `.xsb` | no | a bank `VX_ENEMY_<NAME>.xsb` (`<NAME>` 1-24 of `A-Z 0-9 _`, no lower case) with its `.xwb` beside it. From a recipe, `file` must name it |
| `shots` | list of ids | no | the mod's shots it fires: they are loaded with it |
| `script` | object | no | only with `scripts`: `think` (required: `"instead"` of the copied enemy's own code, or `"beside"` it), `touch` (`poison`, `curse`, `stone`; default `["poison"]`), `fields`, `options` (section 10.3, `enemies`). The options `floor_walker` (Bat), `hide_layers` and `no_corpses` (Legion) and `own_shots_only` (both) are refused for a copy of any other enemy. `bank` isn't written: it follows from `voice` |

**An enemy made from scratch** (OpenHoD only, builds with `script-enemies`; the others refuse the mod) is made in the Enemy Maker and
exported there as a `.hodenemy`. It has these keys and no others:

| Key | Type | Required | Rule |
| --- | --- | --- | --- |
| `id`, `uuid` | | yes | as above |
| `body` | string | yes | `"own"` (then no `copy_of`) |
| `file` | file, `.hodenemy` | yes | its pictures, frames, animations, shots, sounds, boss setting, death animation and script. Not `art`, `portrait`, `voice`, `shots` or `boss`: they are in the file |
| `name`, `description` | text | `name` | as above |
| `stats` | object | no | as above; left out: the file's |
| `script` | file, `.lua` or `.wasm` | no | the enemy's script in place of the file's: states and `me:` calls, not a script of `scripts`. How to write one: 9.0c |
| `limits` | object | no | what one enemy may do at most: `shots_a_frame`, `shots_a_second`, and the same for `sounds`, `effects`, `attack_boxes` |

Nothing is built and no DLC is needed. Its drops are in `loot`, as for every enemy.

**What a `.hodenemy` holds.** It is a zip, at most 64 MB unpacked: `enemy.json`, its pictures as `assets/<name>`, its sounds as `sounds/<name>.wav`. Export
one from the Enemy Maker and change that; it never holds a program. In `enemy.json`:

- `"format": 1`, `"kind": "own"`, `"base": "own"`, `uuid`, `name`, the stats, `portrait` (a picture; left out: its first frame), `sounds`
  (`[{"name": "roar", "file": "roar.wav"}]`, 16-bit mono WAVs of 22,050 Hz) and `id`: a small letter, then 4 small letters or digits.
- `own`: `"v": 1`; `name` (`DLL_` and the id in capitals) and `stem` (the id); `images` (at most 256 picture names) or one `sheet`; `frames`
  (`{"src": picture number, "pivot": [x, y], "boxes": [[left, top, right, bottom]]}`, at most 4 boxes; box 0 is the body); `anims`
  (`{"name", "keys": [[frame, 60ths of a second], ...], "loop"}`, at most 64; it starts with the first); `move` (`think`: `"idle"`, `"patrol"`
  or `"ai"`; `gravity`; `box`: `"auto"` or `[left, top, right, bottom]`; patrol and ai need `gravity` true and a box); `attack_box` (true: box 1 of
  each frame is its attack box); `touch` (false: its body doesn't hurt); `boss`; and `shots`, `death_anim`, `lets_go`, `parts` and the elements, below.
- Its own script: `"move": {"think": "ai", ...}` in `own`, and beside `own` `"ai": {"mode": "replace", "level": "lua", "lua": "..."}`. The mod's
  `script` takes its place.

**An enemy of another game:** one made with the Enemy Maker's "From another game..." may be that file too. It names the pictures and sounds in the
player's own ROM and never holds them. So each player needs that game linked in the Mod Loader's Settings, Your games; without it a level with the enemy
isn't installed, and the message names the game. The mod needs no `resources` for it, and can be on without the game: only levels with the enemy need it.
On a phone the mod and each such level have the button "Choose your copy of ..." (10.8; tested on the PC only, not seen on Android yet).

The Enemy Maker has a control for each of the keys below: the death animation in its tab Animations, shots and `limits` in Shots, elements in Frames, `lets_go` and `parts` in Others and parts.

**Its shots:** in the `.hodenemy`, `own.shots`, at most 64 kinds. `keeps_ahead` (0 to 1) makes one brake ahead: the part of its speed ahead
that is left after each second, 0.3 for a flame that soon stands; up and down only its `gravity` moves it (below 0: it rises). Once it chases the player, it counts no more. `struck`
(`"end"` or `"pass"`) says whether a player's weapon strikes it away; left out it is as `hit`, so a shot that ends at a player is struck
away too. Online each PC decides that for itself, as with the bones of the game's skeletons. They need `enemy-shot-brakes` and
`enemy-shot-struck`. `"ends_with_enemy": true` makes a shot disappear as soon as its enemy is beaten or gone, also one that still waits; left out
it flies on. For orbs that hunt for long. It needs `enemy-shot-ends-with-enemy`.

The keys of a shot (`{"name": "orb", "anim": 3, "at": [12, -30], "life": 6, "walls": "pass", "chase": {"after": 1, "speed": 120, "turn": 90}}`):

| Key | Left out | Rule |
| --- | --- | --- |
| `name` | required | 1-15 small letters, digits or spaces: the name in `me:shoot` |
| `anim` | 0 | the number of one of its `own.anims`; the shot loops it. Every box of its pictures hurts; box 0 of the first also finds walls |
| `at` | `[0, 0]` | where it starts: pixels ahead of the enemy and below its feet, -256 to 256 |
| `life` | 3 | seconds until it ends, 0.1 to 30. The time it hangs after `me:shoot_later` doesn't count |
| `walls`, `hit` | `"end"` | `"end"` or `"pass"`: at a wall, at a player |
| `sound` | none | as it is fired: the name of one of its own sounds, or a game sound's number |
| `gravity` | 0 | how much faster it falls each second, pixels a second (-36000 to 36000; below 0 it rises). Not together with `chase` |
| `power` | 1 | its attack, times the enemy's (0 to 1000) |
| `slower` | 0 | how much speed it loses each second, down to standing (0 to 36000) |
| `harmless` | 0 | the first seconds, from when it appears, in which it hurts nobody (0 to 3600) |
| `chase` | none | it comes after the player: `speed` (required, 1 to 600), `after` seconds, `faster` (from standing, so much more speed each second; 0: at once), `turn` degrees a second (0: straight on), `turn_for` seconds (0: always), `aside` (-180 to 180 degrees beside the way at the start) |

`gravity`, `power`, `slower`, `harmless` and `chase` need `enemy-shot-fall`. A shot without `gravity` flies at most 600 pixels a second.
`keeps_ahead`, `struck`, `element` and `ends_with_enemy` are explained above; each needs its own feature.

**Elements:** of what kinds it hurts, in the `.hodenemy`: `element` in a shot of `own.shots`, `own.touch_element` for its body and those of its `parts` that hurt,
`own.attack_element` for all its attack boxes, those of its pictures and those of `me:attack_box`. Each is a list, also for one:
`["fire"]`, `["slash", "poison"]`. The names: `slash`, `strike`, `pierce`, `fire`, `ice`, `lightning`, `holy`, `dark`, `curse`, `poison`,
`stone`. Left out, a shot is `["slash"]` and the rest of no kind; `[]` makes a shot of no kind. What the player wears against a kind makes
its blows weaker, and a high MND weakens fire, ice, lightning, holy and dark. **Poison, curse and stone take hold with every hit** that his things don't ward off: poison takes
3 HP a second for 30 seconds, curse lasts 10 seconds, stone until he breaks free. Give them to few attacks. An enemy can't change its
kinds during a fight. They need `enemy-attack-element`. The game's own shots that `me:shoot` can name always slash.

**Enemies it lets go:** `own.lets_go` lists others that its script may let go with a life of their own:
`[{"name": "owl", "enemy": "<UUID>", "at": [12, -40], "at_once": 1}]`. `enemy` is the UUID that another enemy has in the
library or in its mod (not the one a level gives it), or one of the game's as `"game:enemy/fleaman"`; not a boss, not a thing. A Medusa Head or R. Medusa flies up to 480 px the way her parent looks, fades out and comes in again at either end of that way (near the stage's edge: the other way, when there is no room). `at`: pixels ahead of its parent and below its feet.
`at_once` has to be there: so many of them live at a time (the game has no highest number, but each takes memory, and online every one ever
made counts towards what the stage can hold). The script calls `me:let_go("owl")`, which is false while `at_once` of them live, and asks
`me:let_go_alive("owl")`. One that is there from the start is let go in the first state. It is
there a few frames later, and the first of its kind in a stage is not seen for about 0.2 seconds, until its pictures are loaded (one of the
official DLC's can cost a frame then): let the parent's movement cover that. The other one counts as a kill, drops what it has, lives on
when its parent is beaten, never holds a door or the end of the stage, and lets nobody go itself. (One exception: a switch without a
group waits for the enemy nearest to it when the stage starts, and that can be one that was let go: give such a switch a group.) A level takes the listed ones along when it is
built. Not in the game's own chapters. It needs `enemy-lets-go`.
With `"ends_with_parent": true` in its row (a bat that circles its mistress) it does not live on: when its parent is beaten, or is
gone in any other way, it dies in the next frame with its own death, and then drops nothing and isn't counted. One that a player beats
before that counts and drops as always, but a blow that would have beaten it in the very frame before its end gives nothing. A child whose
pictures are still loading (the first of its kind) is just taken away. A level script's `death` event comes for one that ended
with its parent too, as for a kill. This needs `enemy-ends-with-parent`.

**Parts:** `own.parts` gives an enemy more bodies of its own that its script moves, each with a box and HP of its own (swords that circle it, a shield it holds between itself and
the player): `[{"name": "sword", "count": 16, "anim": 1, "turned": 16, "hp": 1}, {"name": "shield", "count": 4, "anim": 17, "hp": 30, "hurts": false}]`. `anim`: the number of one of its
`own.anims`; box 0 of its pictures is the part's box. The game turns a picture, never a box: with `"turned": n` that animation and the n - 1 behind it are the same picture with the box for each turn, the first for 0 degrees and then clockwise all
around, and the game takes the nearest. `hurts` (on touch, with the enemy's attack) and `hittable` (by players' weapons) are true when left out. There is no highest number, but each part is a picture of the game's while the enemy lives.
A part is not there until `me:part_show(name, number, true)`; the script then says where it is with `me:part_move` in every frame. A blow on a part takes nothing from the enemy, no drop, no kill. With no HP left
it is broken: gone until `me:part_mend`. All of them go with the enemy. Online every PC works out the places from the same script, so decide them from the state's time and the enemy's values; only blows are sent. A place added up frame by frame lags on the other PCs by as much as it moves while the news
of the state is on its way: work it out from `me:time_in_state()` instead, or let it run after a point that is.
Mend all that shall be whole, also those that are not broken yet on this PC. Decide what the enemy does by `me:parts_left` and `me:part_hp`: `me:part_was_hit` and `me:part_was_broken` are true for one frame only
and are lost while the script waits (`me:wait`, or online for the news of the next state), so use them for sounds and falling pieces. The enemy's own HP grow on Hard and with each further player, its parts' don't.
Online keep all parts of one enemy below about 1,000: with many more its states no longer fit into a message, and each PC then decides alone. It needs `enemy-parts`.

**How many:** `own.limits`, as `limits` in the table above, which goes over it: `{"shots_a_frame": 12, "shots_a_second": 60}`. Without it 3
and 8. Each shot is an object in the game's memory while it lives: let many end soon.

**Death animation:** in the `.hodenemy`, `own.death_anim` is the number of one of its `own.anims`, counted from 0. The game shows it
once when the enemy dies, then the enemy is gone; without the key it is gone at once. It needs an animation of its own: not the
first, none that a shot uses, and none its script plays, for it never loops. A boss doesn't show it. While it is shown the enemy can't be
hit, hurts nobody, its script doesn't run and it stays where it died, in the air too. It is shown at full opacity
and never turned (`me:rotate`), but with the size and the offset its script gave it last (`me:scale`, `me:offset`). It needs a build with
`enemy-death-anim`: the tools refuse the enemy on an older one.

```json
{"id": "snort", "uuid": "<uuid>", "body": "own", "file": "files/snort.hodenemy", "name": "Snort", "stats": {"hp": 60}}
```

A **source** is a folder of the mod (`"files/worm/"`), one file in it (`"files/worm/p_worm.opd"`), or what an art recipe makes
(`{"art": "<id>"}`, with `"file": "p_PWorm.opd"` when it makes several).

**A shot** (an entry of `shots`)

| Key | Type | Required | Rule |
| --- | --- | --- | --- |
| `id` | name | yes | scripts use it: `{shot = "small-worm"}`. It has no `uuid` |
| `base` | string | yes | whose behaviour it has: `legion-body` (a shot of an enemy) or `zombie-soul` (the shot of a skill). It is OpenHoD's own code (build feature `mod-shots`): no DLC is needed and nothing is built |
| `art` | source, `.opd` | yes | |
| `attributes` | int | no | the attack's flags, as `hod.enemy_shot` takes them: 0 to 65535 (`zombie-soul`: to 32767); left out: the official shot's |
| `script` | object | no | only with `scripts`: `think` (required). `path` can't be used: it names a pure function, and format 2 has none (the mod is refused: "its scripts can't run"). Move the shot in the script |

An **item** fires a shot of the mod with `"shot": "<shot id>"` (kind `soul`, `spell`, `darkmagic`, `subweapon`, `glyph`, `spirit` or `beast`; the shot's `base` is `zombie-soul`;
one shot serves items of one kind). An enemy's items are written in `loot.drops`, not in the enemy. They drop only in levels the
enemy is placed in. A soul is rolled as the game rolls its own: it flies to the player, and Luck and the Soul Eater Ring raise its chance.

**loot** (`chests` and `drops`; a later mod's chance wins when two mods give one item the same chest or enemy)

| Key | Type | Required | Rule |
| --- | --- | --- | --- |
| `chests[].stage` | `game:stage/<name>` | yes | `00-03` is a stage's file number; `hodtools list-chests` |
| `chests[].difficulty` | string | no | `"normal"`, `"hard"` or `game:difficulty/<name>`; left out: both |
| `chests[].chest` | `"boss"` or int | yes | `"boss"` is the stage's one boss chest (style 4; refused if the stage has not exactly one); a number 1-999 is the n-th chest in the stage, mimics not counted |
| `chests[].item` | name | yes | any item name |
| `chests[].chance` | number | yes, unless `remove` | a percentage above 0, up to 100 (stored in hundredths of a percent, at least 0.01) |
| `chests[].remove` | bool | no | `true`: take that item out of the chest (no `chance`) |
| `drops[].enemy` | `game:enemy/<name>`, an enemy's id, or a UUID | yes | a game enemy with a record name, an enemy of this mod, or another mod's by its UUID |
| `drops[].item`, `drops[].chance` | | yes | as above; a chance means what the same number means in an enemy's own row (OpenHoD, train 19 and up): Luck adds 0.1 per point, and the game's dice favor small chances, so 0.5 falls about 1.3% of the time and 5 about 5.7%. All items that mods add to one enemy share one roll on the sum of their chances, with Luck added once: two of 0.5 fall about 0.9% of the time each. A chest's chance is an even one |

In one chest the items of all mods together take at most half of the openings: a `chance` above 50, or many that add up to more, share
that half by weight. An enemy drops at most one item, and the mods' drops are rolled only when the game's own roll gave nothing.
The Monster Compendium lists them on the enemy's page by themselves (OpenHoD, train 16 and up): "???" until the player has had the
item, the first soul of an enemy without one of its own in the soul's row, two rows at a time when there are more.

A chest or an enemy gives a mod's item only when the player's character can use the item (`equips`; consumables and
special items: everyone). In a chest the player's Luck and rings change the chance a little too, as for the game's own items.

An entry the stage files can't answer (no such chest, a stage not installed) loses only itself; a note names it.

**looks** (more colors and alternate sprites in Character Select's color picker; `LOOK_KEYS`). The Mod Loader makes them on the
player's PC from the player's own files, so a look holds only a recipe or your own pictures, never the game's art. A look changes
pictures only: the character's hit boxes, timing and moves stay. Looks of several mods for one character add up, in load order.

| Key | Type | Required | Rule |
| --- | --- | --- | --- |
| `uuid` | string | yes | the look's identity (saves and online play use it): never changes |
| `character` | name | yes | `game:character/<name>`, the id of a character of this mod, or the UUID of another mod's character (when that mod is off, the look waits, with a note) |
| `name` | Text | yes | shown under the picker |
| `base` | int | no | 0 to 7, default 0: the game's color that stands in for the look when the mod is off, and that weapon effects follow |
| `recolor` | object | * | `color` (0 to 7: the color to start from, default `base`), `hue` (degrees to turn, -360 to 360), `saturation` and `brightness` (factors 0 to 4), `keep` (a list of color numbers to leave alone), `all` (`true`: change every color). Without `all`, only the colors that differ between the character's 8 game colors change, so skin mostly stays (a character whose 8 are all alike: every color changes). Turning the hue of grey, black or white does nothing: use `colors` |
| `colors` | object | * | `{"1" to "15": "rrggbb"}`: these color numbers, set after `recolor`. Number 0 is transparent |
| `palette` | string | * | `files/<x>.png`, 16 pixels wide: the first row is the 16 colors. Not with `recolor` |
| `frames` | string | * | a folder `files/<x>/` of PNGs named by frame number (`0012.png`), each as big as that frame's own picture box; `0012_-2_3.png` moves it by x and y pixels, and may then have another size (a frame that has no picture needs this form). At most 1024 x 1024 pixels each, and at most 15 colors together, or only colors of `palette` when there is one. Frames not given stay the character's own |
| `filter` | object | * | `{"mosaic": 2 to 8}`: the character's own pictures in bigger pixels |

(*) at least one of these. A look that can't be made is left out with a note; the rest of the mod works.

```json
"looks": [
  {"uuid": "6d0c1f52-7f0b-4b7e-9f0e-3f8a0f5a1c01", "character": "game:character/richter", "name": "Forest", "recolor": {"hue": 240, "saturation": 0.7}},
  {"uuid": "6d0c1f52-7f0b-4b7e-9f0e-3f8a0f5a1c02", "character": "game:character/simon", "name": {"en": "Ivory", "de": "Elfenbein"},
   "base": 5, "colors": {"1": "5a4e3a", "2": "d0c5ad"}},
  {"uuid": "6d0c1f52-7f0b-4b7e-9f0e-3f8a0f5a1c03", "character": "game:character/soma", "name": "Retro", "filter": {"mosaic": 2}}
]
```

**scripts, data, sounds, art**

| Key | Rule |
| --- | --- |
| `scripts[]` | `{"id", "lua"` or `"wasm"}`: `id` a name (unique); exactly one of `lua` (`files/<x>.lua`) and `wasm` (`files/<x>.wasm`; a `files/<x>.wasm.map` beside it is taken along as its source map). A character lists the ids it uses; a script no character lists hears everyone |
| `data` | `{"<name>": "files/<x>.json"}`: what `hod.data("<name>")` reads. A name like an id; not `items`, `assets`, `characters` or `options` (the Mod Loader writes those). Instead of a file: `{"build": {"kind", "params", "output"}, "sha256"}`, what a resource recipe works out for the scripts (section 7.3; write 64 zeros as `sha256` first, then `hodtools build-hashes` writes the hash). A character's `motions` file is added as `motions-<n>` |
| `bins` | `{"<name>": "files/<x>.bin"}`: bytes a script reads with `hod.bytes("<name>")`; or a `build`, as in `data` |
| `sounds[]` | `{"id", "art"}`: a sound bank made by the art recipe `art`; a script finds it as `hod.data("assets").sounds[id]` |
| `sprites[]` | `{"id", "art"}`: a sprite only the scripts draw; `art` a folder or `{"art": "<id>"}` with one `.opd` and its pages and palette. A script finds it as `hod.sprite(hod.data("assets").sprites["<id>"].path)`, in the same list as the items' (so not an item's id). Each entry there has `name` too, what `palette_of` finds the loaded sprite by; a weapon with art of its own is in the list with its first sprite, which the game loads itself while the weapon is held |
| `art[]` | `{"id", "kind", "params", "output"}`: a recipe that makes art or sound. `id` a name; `kind` one of the resource recipes (section 7.3: `host-body-art`, `host-voice-bank`, `host-voice-lines`, `host-weapon-art`, `character-menu-art`, `rom-sprite`, `rom-sound`, `rom-weapon`, ...; `rom-icon` without a sheet, see `icon`); `params` an object with no slot numbers (`cell`, `sheet`, `seat`, `package`, `slot`, `sprite_id`... are refused); `output` optional: the name of a file the recipe makes, or a list of names; only those are taken. An `.opd` brings the pages and palette it names with it, so a recipe that makes several sprites is written once for each use: `"output": "p_nathan.opd"` for a body, `["p_wpf0.opd", "p_wpf1.opd"]` for a weapon (it runs once). `rom-weapon` takes no `sprite_id` or `package`, `character-menu-art` no `reference`, and `item-icon-art` can't be used here (name the PNG in the item's `icon`). `rom-sprite` and `rom-sound` still need their `to`: write `package:data/<folder>/` and `package:data/sound/`, though the mod has no package of its own; nothing is "claimed". Used as `{"art": "<id>"}` |

**levels** (what the mod gives levels; `kinds.LEVEL_KEYS`). No script is needed for any
of it. The Level Editor's chapters that need the mod (`needs_hodmods`) use it; the start writes the same kind files as format 1.

| Key | Type | Default | Rule |
| --- | --- | --- | --- |
| `time_limit` | bool | `false` | `true`: chapters that need the mod start their stages with their own time limit (the seconds are in the chapter). Needs `stage-time` |
| `music_zones` | bool | `false` | `true`: the mod serves the music zones of chapters that need it (OpenHoD checks them itself; scripts get no zones) |
| `collision_shapes` | list | `[]` | cell shapes, below. No count limit (the start refuses past the game's 4096 in its file) |
| `gimmick_tags` | list | `[]` | tags of the game's stage objects, below |

A shape: `id` (`^[a-z0-9][a-z0-9-]{0,39}$`, unique; levels name it as `<mod uuid>/<id>`: **never change it**), `name` (one line, at
most 80: the Level Editor's label), `kind` (`solid`, `platform`, `hazard`, `hazard-platform`, `oneway-wall-right`,
`oneway-wall-left`, `oneway-ceiling`, `oneway-floor`, `player-only`), one of `rects` (1 to 256 `[x0, y0, x1, y1]`, ends exclusive) and
`mask` (16 strings of 16 `#` / `.`), or for `player-only` only `alias`: `"game:cell/<name>"`, the game's one-way floor or stairs piece
the player reads there (`hodtools names --kind cell`: `ledge`, `stairs-45-rising-right`, `stairs-2-falling-right-1`, ... `-water`);
`water` (bool, with `solid`, `platform`, `hazard`). Body rules are 10.5's. Refused: `default_code` (a level's cells get their codes
when it is built; the six legacy blocks of Enhanced Level Editor Features, which are part of OpenHoD, keep 0x11-0x16 by themselves), a number as `alias`, and
`height` (no pure functions in format 2 yet: draw the body with `mask`).

A tag: `gimmick` (`warpMirror`), `tag` (4 printable ASCII characters: what the Level Editor writes into the object), `draw` (bool,
default `true`), `activation` (`prompt`, `touch`, `switched`), `prompt_text`: `"game:text/<name>"` (`hodtools names --kind text`:
`enter`, `enter-mirror`) or the text itself (a string or `{"en": ..., "de": ...}`; it becomes the mod's text key
`gimmick-tag.<tag as 8 hex digits>` and needs `text-keys`). A number is refused. Two mods that give one tag other rows refuse the start.

```json
"levels": {
  "time_limit": true,
  "music_zones": true,
  "collision_shapes": [
    {"id": "half-left", "name": "Half block, left", "kind": "solid", "rects": [[0, 0, 8, 16]]},
    {"id": "player-only-45", "kind": "player-only", "alias": "game:cell/stairs-45-rising-right"}
  ],
  "gimmick_tags": [
    {"gimmick": "warpMirror", "tag": "DOOR", "draw": false, "prompt_text": "game:text/enter"},
    {"gimmick": "warpMirror", "tag": "GATE", "prompt_text": {"en": "Open the gate"}}
  ]
}
```

**Replaced game files** (`overlays`, read by `hodlib/mod2files.py`). An entry is format 1's: `id`, `target`, one of `file` and `build`,
`expect_sha256`, `sha256`, `new`, `enabled_if` (section 6; `hodtools build-hashes` writes the hashes). There is no `needs`. The game's
files on disk never change. Two mods may change one file when both do it with a recipe; of two that carry the whole file only one can be on.

| Way | For |
| --- | --- |
| `file` | a file of the mod in place of one the game has. An item table must keep the game's number of rows: new items go in `items` |
| `opd-append` | frames and animations added to a sprite of the game (section 7.1) |
| `font-glyphs` | arrows in the game's fonts (section 7.2) |
| `sotn-shield-spells`, `sotn-familiar-art`, `debug-font-art` | the resource recipes that change the game's own files, or add files next to them |

Every other recipe is refused with the key that does its work (`mod2files.NAMED`): chests and drops `loot`, rows `items`, table bits `equips`,
text where it is used, icons `icon`, other sprites and sounds `art` and `sounds`.

**Options** are on the mod's page as in format 1. Scripts read them with `hod.data("options")` (`{option id: value}`, always there when the
mod has options); `enabled_if` and `motions` name them as `<option>=<value>`.

### 2A.7 Row values by offset

A value that has no name yet is written by its byte offset in the table-row layout (4 bytes before a row belong to the row before it,
so offsets start at 4, as in format 1): `"+0x10": ["u16", 200]` in `set`. The type is `u8`, `u16` or `u32`; the number must fit. The
offset must be inside the row (`+0x4` to `+0x(size+3)`; sizes: weapon 150, armor 78, subweapon 70, soul 60, darkmagic 62, spell 58,
glyph 62, spirit 62, beast 62, martial 60, consumable 58, special 54). It is refused when it touches a value that has a name (it says
which name to write), another offset above, or a field the Mod Loader writes: the item's text, icon word, character mask, a weapon's
art block, shop class and price, and the chest pool words.

### 2A.8 What a script must do differently (`api 2`)

A format 2 mod's scripts run as `api 2` (the Mod Loader writes it and a `mod_uuid` line; you write no `api` key) on a build with
`script-values`. **In `api 2` an item or a character is a value or a name, never a number**; a bare number raises
(`hod.equip: an item is a value or a name, not a number (got 66). Use hod.item("<name>")`) and the mod is off for that start. Full
list and reasons: `docs/research/behaviour_api/SCRIPT_VALUES.md`.

| Do | Instead of (`api 1`) |
| --- | --- |
| `hod.item("red-bag")`, `hod.item("game:weapon/confodere")`, `hod.item(uuid)`: a value with `.name`, `.uuid`, `.kind`, `.official`, `.id`; `==` and table keys work; `nil` when nothing installed has the name | `hod.data("items")` and `hod.data("characters")` (both raise in `api 2`) and their numbers |
| `hod.character("hero")` or `hod.character(p)`; `p.character` is a character value | `p.seat`, `"seat"` (raise), `hod.character(p).id` |
| `hod.on("cast", function(p, e) ... e.item, e.kind, e.level end)`. Item events give one table `e`: `cast`, `cast_preload` (`item kind`), `cast_fire` (`item kind level x y dir`), `mastery` (`item kind points`), `item_use` (`item kind how`), `pickup` (`item kind x y src`), `equip` (`slot item`), `subweapon_cost` (`item cost`); `menu` is `function(e)` with `screen`, `character` | `function(p, kind, index, ...)` |
| filter `{item = "red-bag"}` (the **name**, so a typo raises; `hod.item("typo")` is `nil`, an empty filter raises, but `{item = nil, character = "hero"}` hears everything of that character: Lua drops the key), `{kind = "glyph"}`, `{kind = "union", index = 2}` (or `"weapon_skill"`) for the game's fixed moves, which have no names (the only `index` left), `{character = "hero"}` (a character that the mod lists with `scripts`; any other raises. A script listed at a `game:` character hears only that character's player and needs no filter for it) or `"any"` | `{kind = n, index = n}` |
| `hod.equip(p, "main_hand", item)` (`nil` empties); write the slot by its name | `hod.equip(p, 0, id)` |
| `hod.owned(p, item)`, `hod.saved_equip(who, slot)` (gives an item or `nil`), `hod.modify_item(p, item, change)` (the mod's own items, change -9 to 9) | ids, `(p, kind, index)` |
| `hod.claim_skill{item = x, result = "handled"}`, `hod.cast_skill{player = p, item = x, level = n}`, `hod.mastery(who, item)`, `hod.add_mastery(p, item, n)`, `hod.skill_power(p, item, lv)` | `{kind, index}` |
| `hod.modifier{stat = "atk", item = x}`, `{stat = "subweapon_cost", item = x}`; `hod.weapon_clip(p, clip, item)` | `weapon = n`, `item = id` |
| `hod.preload_shot(item)`, `hod.spawn_shot(s, {item = x})`, `hod.enemy_shot(e, {item = x})`. (`{shot = "<name>"}` names one of the mod's own `shots`) | shot ids and categories |
| `hod.item_text(item, text)`, `hod.item_name(item, text)`, `hod.menu_footer(item, lv, mp)`; `text` a string or `hod.text("<key>")` (the mod's `text_keys`). `hod.menu_text(martial, text)`: a martial art only, `text` a string of at most 16 characters 0x20-0x7E or `nil`, no `hod.text` | text ids, `"martial.<n>"` |
| `p.equip.main_hand`, `hod.get(p, "equip.main_hand")`: an item value or `nil`, the slot by its name; `hod.menu_value(name, value, who)` and `hod.menu_palette(..., who)`: `who` a character value or name | `equip.0`, character numbers |
| `hod.stage_uuid()` (`hod.stage()` is unchanged); `hod.net` finds mods by UUID; `hod.store` keeps an item as its UUID (a stored string may not start `hoditem:` or `hodchar:`) | |

Equipment slot names are the ones in 2A.6; amounts, player numbers, rooms, cells, motions, buttons and frames of the mod's own art stay
numbers. A handler belongs to the script file that holds the `hod.on` call; an item the mod adds is heard whoever plays it unless a
`character` filter is written. WebAssembly gets handles from `item("name")`. Level scripts are `api 2` with the line `--@api 2`
(section 10.7). In a mod with scripts, a skill of the mod that no script claims does nothing, unless it has a `shot` or is a `copy_of` a game
skill (claim it: `hod.claim_skill{item = x, result = "handled"}`, or `"native"` to let the game run it); a weapon that is no glyph always strikes by itself. A skill with `copy_of` a game skill and no script fires the original's shot by itself on a build with `skill-shots`; a script
that makes the hit itself must `claim_skill` (section 10.3, "A format 2 skill").

### 2A.9 Moving a mod from format 1

`hodtools modernize <mod.hodmod | mod folder> [-o <new folder>] [--game <exe> | --no-game]` (an author's tool; run it where the game is
installed: without the game's files some chests and rows are left to you; the Mod Loader never converts a player's mod)
reads the source and **changes nothing in it**. It writes a new folder with `hodmod.json`, `files/` and `MODERNIZE.txt` (what it did),
lists the script lines that still use numbers, and puts everything the author must decide in a top-level `"_todo"` list. **The reader
refuses a manifest that still has `_todo`**, so delete each entry as you deal with it, then
the key. Exit code `0` all converted, `1` something is left for the author, `2` the source is not usable.

| Format 1 | Format 2 |
| --- | --- |
| `"format_version": 1` | `2` |
| `needs`, `loader`, `builds` | leave out |
| `enemy_kit`, `behaviour.enemies`, `behaviour.shots` | `enemies` and `shots` (2A.6), which `hodtools modernize` writes: an enemy's `uuid` is the one levels know it by (`levelrefs.enemy_uuid(<mod uuid>, <its old module name>)`), its id and a shot's are the script lines' ids, art and voice come from the package's recipes, the stats' drops go to `loot.drops` (tenths of a percent become percent), a soul clone's `soul_id` or an item's `shot` declaration becomes the item's `shot`. A preloaded game shot, a copy of another template and the scripts' old shot numbers (`0x4050`) stay open points |
| `survival_arena` | leave it out: Survival's chapter is chosen in the game (10.2) |
| `groups`, `features` | no format 2 form. What they do is lost if you only delete them. `groups`: staying on format 1 doesn't help on OpenHoD, which refuses them there too (2A.1); much of it is built into OpenHoD, the rest a script has to do. `features`: OpenHoD has them built in, or a script does the work |
| `stage_time` | `"levels": {"time_limit": true}` |
| `behaviour.collision_shapes`, `behaviour.gimmick_tags` | `levels.collision_shapes`, `levels.gimmick_tags`: drop `default_code`, an `alias` by its `game:cell/` name, a `prompt_text` number by its `game:text/` name (or the text itself) |
| `behaviour.data` `{"computed": "music-zones"}` | `"levels": {"music_zones": true}`; OpenHoD runs the zones itself, so delete a script that only switched the music |
| `overlays` | by what each one does: an item's row and text -> `items`; chests and drops -> `loot`; table bits -> `equips`; sprites and sounds -> `art`, `sounds`. A game file replaced on purpose -> `overlays`, the same entry |
| `options` | `options`, the same block. `behaviour.data` `{"computed": "options"}` goes: scripts read `hod.data("options")` |
| `behaviour.bins`, `behaviour.data` with a `build` | top-level `bins`, `data`, the same entries |
| `behaviour.menu_labels` | `slot_names` of the character: `rb` is `special` |
| a host character's `commands` file | `commands` of the character, by names |
| `behaviour.data` `{"computed": "package-text"}` | the texts as `text_keys`; the script writes `hod.text("<key>")` where it worked a number out |
| `sotn-rod-sprite` | `rom-weapon` with its params, without `sprite_id` and `package` |
| a sprite put in the game's folders for scripts | `sprites` |
| a row's chest pool words | `chests_like` |
| `behaviour.motions` | `motions` of the `game:` character: the same entries without `base` |
| `online`, `backup`, `touches` | not read; leave out |
| `requires`, `conflicts` | `depends`, `conflicts_with` (by uuid) |
| `item_slots[]` with `tested_index`, `max_index` | `items[]`; drop both |
| `from` + `from_sha256` + `row` (or a host `table-row`) | `"copy_of": "game:<kind>/<name>"` (`hodtools names`) or `"blank": true`; drop `check`, `fill`, `expect_rows` |
| `set` by offset | `set` by name, or `"+0x10": ["u16", n]` (2A.7) |
| `text` `{lang: [name, description]}` | `name`, `description` (a string or `{lang: text}`). `{"game": [group, index]}` texts: `"game:text/<name>"`, or the text itself |
| `icon` cell, sheet, icon id | `"icon": "files/x.png"` (16x16) or `"game:<kind>/<name>"` |
| `art` a sprite id | `"art": "files/<folder>/"` |
| `shop`, `menu_category`, `glyph`, `slot`, `motion` | the same keys; a `shot` number is refused: use `copy_of` a game skill, the id of one of the mod's `shots`, or a script |
| `characters` of an item (seat bits), `table-bits` | the character's `equips.items` |
| `package` of an item or character | leave out |
| `characters[]` with `seat`, `package`, `def`, `pin` | `characters[]` with `host` and no seat; text ids become `name`, `title`, `bio` |
| `behaviour` (scripts, `characters`, `assets`, `api`) | top-level `scripts`, `data`, `sounds`; the character's `scripts`, `move`, `native_off`, `borrow`, `mechanics`, `states`, `held`, `hurt`. No `api` key |
| `character_layout` | the character's `layout` |
| menu pictures (`character-menu-art`, `nathan-menu-art`, ready `.dds`) | `menu_art` (with `menu_like` for another character's layout than Simon's), and `hud_icon` for the head in the HUD: from `crops.face` or `hud.png`. `nathan-menu-art` knows the head in Nathan's own portrait only; with any other, and for a mod with no menu pictures, `modernize` leaves an open point: look at the portrait and write the box |
| the start weapon's `table-row` with `first`, `weapon_index` | an item, named in `start.main_hand` |
| `{"item": ..., "as": ...}` references and index numbers | the item's id, a `game:` name or a UUID |
| script lines with numbers, `hod.data("items")`, `p.seat`, `kind`/`index` | 2A.8: `hod.item("<id>")`, `e.item`, `filter = {item = ...}` |

**Keep these UUIDs** (saves hold items, equipment and mastery by UUID, so a moved mod must not change one):

| Thing | UUID to keep |
| --- | --- |
| The mod, each of its characters, each `item_slots` item | the ones in the format 1 manifest |
| A character's start weapon and the rows next to it (a host `table-row`) | no UUID in the manifest: `identity.host_item(character uuid, k)`, k = 0 for the weapon, 1 and up for the rest. Write it as the new item's `uuid` |
| A row the mod pins itself (Nathan's Tackle, martial 11) | `itemslots.pin_uuid(mod uuid, kind, index)`. Write it as the new item's `uuid` |

Test a moved mod on a copy of a save made with the old one: the same weapons, items and mastery must show.

### 2A.10 The refusals you will see most

`hodtools check` and the Mod Loader give the reader's message, starting with the JSON path.

| Message | Meaning and fix |
| --- | --- |
| `not a format 2 .hodmod manifest` | `format` must be `"hodmod"` and `format_version` the integer `2` |
| `<path>: format 2 has no slot numbers (5 here); <what to write>` | a key from the 2A.3 list, or a number where a name belongs: write the name it says |
| `levels.collision_shapes[0].default_code: format 2 has no slot numbers (17 here); leave it out ...` / `...alias: ... (69 here); write "alias": "game:cell/<name>"` / `levels.gimmick_tags[0].prompt_text: ... (786460 here); write "game:text/<name>" ... or the text itself` | 2A.6 `levels`: names, not codes |
| `<key>: not in format 2: <what to write>` | a format 1 block (2A.2); `needs: leave it out` |
| `<path>: a format 2 mod has no such key (it takes ...)` | a misspelt key, or `online`, `backup`, `touches` |
| `characters[0].hud_icon: missing: every character defines its head in the HUD. Write ...` | add `hud_icon` (2A.6): `"files/<name>.png"` or `{"portrait": [left, top, right, bottom]}` |
| `<character>: hud_icon is missing. Write ...` | the same, found when the pictures are made |
| `characters[0].hud_icon: a part of the portrait needs a portrait: "menu_art"` | the box is a part of the `menu_art` picture: add that, or give a head picture |
| `characters[0].hud_icon.portrait: [left, top, right, bottom] as parts of the portrait from 0 to 1 ...` | four numbers from 0 to 1, left < right and top < bottom; pixels are refused: divide them by the width or height |
| `<character>: hud_icon is a part of the portrait, and menu_art has the four finished pictures ...` | leave `hud_icon` out, or give a `.png` |
| `characters[0].menu_boxes.face: "menu_boxes" has no such key (it takes select, panel)` | the HUD's head is `hud_icon`; `menu_boxes` has `panel` and `select` |
| `_todo: this mod isn't finished: N open points are left for its author ...` | `hodtools modernize` left points to decide or script lines to change: deal with each, then delete `_todo` |
| `its art <id>: <kind>: ...` | the art recipe's `params` are wrong (section 7.3) |
| `items[0]: needs one of "copy_of" ... and "blank": true` | exactly one of the two; `copy_of` must be `game:<same kind>/<name>` |
| `the game has no <kind> named 'x': did you mean ...` / `this mod has no item 'x': did you mean ...` | a typo in a name; `hodtools names <text>` |
| `<path>: <ref> is a <kind>, and this slot takes <kinds>` / `<ref> goes in <slots> (its "slot" is ...)` | the wrong kind in a `start` slot (the table in 2A.6) |
| `items[0].set.<x>: a <kind> has no value of this name: did you mean ...` / `this value has a name: write "attack"` / `not a row value: write "shop": ...` | `set` names (2A.6), offsets (2A.7) |
| `commands.<x>: game:character/... has no typed command of this name (it has ...)` | name the command by what the host's own asks for (2A.6 `commands`) |
| `art <id>: <kind> makes no file named <x>` | `output` names a file the recipe doesn't make |
| `<item>: art needs one .opd file (3 here): name the one it is with the recipe's "output"` | the recipe makes several sprites |
| `shop is for weapon, armor, subweapon and consumable items` | souls, specials and martial arts have no price |
| `<id> is used twice` / `<thing> has this uuid already: each thing has its own` / `this is the uuid of game:...: make a new one` | ids and UUIDs are unique, and not the game's |
| `needs "uuid"` | every item and character has a `uuid` |
| `the mod has no file files/x.png: did you mean ...` / `the mod has no files in files/x/` | a path is wrong or the file is not in the zip |
| `growth: one of "growth" and "skill_list"` | they write the same list |
| `<key>: only a character with "scripts" has it` | `move`, `native_off`, `borrow`, `mechanics`, `states`, `held`, `hurt` need a script; `data: only scripts use it` likewise |
| `a whole number from 1 to 9999` (hp), `a percentage above 0, up to 100`, `"boss", or the chest's place in the stage, from 1` | out of range |
| `its character x: growth has N items, and a character made on Simon has room for M` | too long a list for the host's def record |
| `it has 5 characters with scripts (4): this OpenHoD build takes at most the number in brackets ...` (or `20 scripts (16)`) | more than 4 own characters with `scripts` on a build without `mod-lists-grow`, or more than 16 scripts, 8 binary files or 8 pure functions on one without `mod-counts-grow` |
| `<character>: skill_list[0]: <item> is a weapon, and a skill list takes ...` | the item is another mod's, so its kind is known only when the mods are installed; for the mod's own and the game's items the reader says it (`characters[0].skill_list[0]: ...`). Only skills go in `skill_list` |
| (mod list) `it is a mod of format 2, which only OpenHoD runs` / `... needs script-values ...` / `an item of a mod that is not on` / `... needs the X DLC ... not installed` | 2A.2: not a manifest error; the game or the mod set can't take it |

### 2A.11 Checking a format 2 mod

```
python -c "import json,sys; sys.path.insert(0,'tools'); from hodlib import hodmod2; hodmod2.parse(json.load(open('hodmod.json', encoding='utf-8')), ['files/a.png'])"
hodtools pack <mod folder> -o out.hodmod
hodtools check out.hodmod
```

`hodmod2.parse(manifest, names)` takes the names of the files the mod carries (`None`: files are not checked) and does not read a
file's bytes. `hodtools check` needs an OpenHoD build as the game (`--game <its OpenHoD.exe>`; without it the Mod Loader's). `--with
<other.hodmod>` adds a mod yours names that isn't in the Mod Loader, `--option id=value` sets an option. It makes no
pictures, sounds or tables: what comes out of art recipes (their `params` are checked), the files in the folders and chest places are
checked when the Mod Loader installs the mod, so turn the mod on there before you share it.
`hodlib/testmods2.py` has made-up working mods of both shapes (`rusty(n)`, `nathan(n)`).

## 3. Options and conditions

`options`: up to 24 of

```json
{"id": "speed", "label": "Speed", "choices": [{"value": "fast", "label": "Fast"}, {"value": "slow"}], "default": "fast"}
```

| Key | Rule |
| --- | --- |
| `id` | `^[a-z0-9_-]{1,20}$`; each option its own (a second one is refused: "two options have this id") |
| `label` | at most 80 (default: the id) |
| `choices` | 1 to 8 `{value, label}`; `value` is a string (never a bare number) of `[A-Za-z0-9_\-. ]{1,40}`; `label` at most 80 (default: the value) |
| `default` | one of the values (required) |
| keys | a keyboard key your script listens to belongs in an option: its choices are the names `hod.key` takes and `"off"`. Only then can a phone's player press it (10.8). Example: `{"id": "key_show", "label": "Key: show the map", "default": "F8", "choices": [{"value": "F8"}, {"value": "HOME", "label": "Home"}, {"value": "off", "label": "No key"}]}` |
| reserved | `behaviour-debug`: a mod whose `behaviour` block has scripts gets the Mod Loader's own Debug switch under that id, so it can't declare one ("option behaviour-debug: the Mod Loader's own") |

**Conditions** (`enabled_if` on groups and overlays, and the keys of a write's value map) are a string of one or more
`key=value` joined by commas, all of which must hold:

| Form | Where | Holds when |
| --- | --- | --- |
| `<option>=<value>` | groups, writes, overlays, the value map of a behaviour `motions` entry | the player chose that value |
| `res.<source>=ready` / `res.<source>=absent` | overlays only | that optional resource source's files are taken (or not) |
| `dlc.<NN>=installed` / `dlc.<NN>=absent` | overlays only | that official DLC package is installed (NN: 01-04, 07, 11-16, 28, 29) |

At most 200 characters. A `res.` key must name an optional source of the mod's own `resources` block. Option
conditions are **not** checked against the declared options and values: a misspelt `power=High` (for the value
`high`) is accepted and silently never holds. In a write's value map the first key that holds wins; when none holds
the write is skipped (there is no default key).

## 4. builds

Which game builds the mod's groups and features were made for. **OpenHoD doesn't look at this list**: a behaviour mod
runs there whatever it names. On the older PC build a mod with a `behaviour` block (or features) needs it. Up to 16 of
`{"name": "...", "family": "harmonyrecomp", "sha256": "<64 hex>", "tested": true}`.

| Key | Rule |
| --- | --- |
| `name` | required, at most 60; the name `host-*` targets key their `rva` by |
| `family` | `harmonyrecomp`, or `dojutsu` (unsupported). A mod from before December 2026 has another word for the first, here, in `families` and at the start of build names: it is still read, a new mod writes `harmonyrecomp` |
| `sha256` | optional, 64 hex: the exe's hash |
| `tested` | true/false; false adds "not yet tested in the game" to a compatible status |

**Which names to list.** The older PC build's setup compiles the game on each player's PC, so no two players' exes have the
same hash. A player's release build is named from its release tag: **`harmonyrecomp-v0.6.0`**, or
**`harmonyrecomp-v0.6.0-no-title-update`** when the game data has no title update (`default.xexp`). The loader also knows
a few exact exes by hash (`harmonyrecomp-v0.3.1-9255d5a`, `harmonyrecomp-v0.5.1-f966936`, `harmonyrecomp-v0.6.0-2d977c2`, and
Dojutsu's). List `harmonyrecomp-v0.6.0` (and the `-no-title-update` name if you tested there), and key `host-rva` offsets by those names.

| The mod | On an older PC build that is not in `builds` |
| --- | --- |
| has scripts, engine kinds or features, no groups | **incompatible**: "made for ... only (the HoD proxy runs it on that build)". For such a mod `harmonyrecomp-v0.6.0` and `harmonyrecomp-v0.6.0-2d977c2` count as one build |
| has `groups` | potential: every pattern and `expect` is still checked. The build's exact name is needed for "compatible" |
| only overlays, items or packages | no `builds` needed |

## 5. groups (memory and code writes)

**Not on OpenHoD.** An OpenHoD build takes no memory or code writes: any mod with `groups` is **incompatible** there ("changes the
game's code by address; this game is the OpenHoD build, which doesn't take code patches ..."), `guest-module` writes too. For
OpenHoD write a script, an overlay, a behaviour `motions` entry (10.3) or a format 2 mod. The rest of this section is for the older PC build.

`groups` is a list of 1 to 64 groups, or empty for a mod that only has overlays, features, resources, packages, `stage_time`, `survival_arena`, `item_slots`, `text_keys` or `character_layout` (a `behaviour` block with scripts or engine kinds counts as a feature).

| Key | Type | Default | Rule |
| --- | --- | --- | --- |
| `id` | string | | at most 40, unique |
| `when` | string | | `early` (as soon as the game process exists; code writes) or `module:<module>` (each time that character module loads, stage start) |
| `families` | list | both | from `harmonyrecomp`, `dojutsu` |
| `enabled_if` | string | | options only (no `res.`, no `dlc.`) |
| `all_or_nothing` | bool | true | false lets the group's other writes go in when one fails its check |
| `writes` | list | | 1 to 256 writes |
| `late_if_set` | object | | early code groups only (5.3) |

Modules (`module:` and `guest-module`/`host-module-func` targets): `dllalucard.dll`, `dllaxearmor.dll`,
`dllcharlotte.dll`, `dllfuma.dll`, `dlljonathan.dll`, `dlljulius.dll`, `dllmaria.dll`, `dllrichter.dll`,
`dllshanoa.dll`, `dllsimon.dll`, `dllsoma.dll`, `dllyoko.dll` (any case).

### 5.1 A write

| Key | Rule |
| --- | --- |
| `id` | at most 40 (shown as `<group>/<write>`) |
| `target` | 5.2 |
| `expect` | hex bytes the target must hold before writing (1 to 64 bytes; spaces allowed), or a number with `value_kind: "u32be"` |
| `write` | the same length as `expect`: hex bytes, or a number (u32be), or a map `{"<conditions>": value}` of 1 to 8 entries (options only) choosing the value by option, or `{"overlay": "<opd-append overlay id>", "new_anim": n}` (u32be only: the animation number that recipe gave its n-th new animation) |
| `value_kind` | absent or `"u32be"` (4-byte big-endian numbers in `expect`/`write`) |
| `what` | at most 200: what it does (shown to players) |

Each target is checked against `expect` right before it is written, and read back after. With a value map, a write
whose conditions none hold for the chosen options is skipped. With `value_kind: "u32be"`, `expect` and `write` are
numbers (or `"0x.."` strings), never hex byte strings.

### 5.2 Targets

| `kind` | Capability | Fields | Rules |
| --- | --- | --- | --- |
| `guest-module` | memory-patch | `module`, `rva` | data only: `rva` inside the module's image and outside its code; the group's `when` must be `module:<that module>` |
| `host-rva` | code-patch | `rva: {build name: offset}` (0x1000-0x7FFFFFFF, 1-16 builds) | `when: early`; changes 1 to 4 consecutive bytes (one number in an instruction) |
| `host-aob` | code-patch | `aob`, `of`, `occurrence`, `offset`, optional `rva` | as host-rva; found by byte pattern |
| `host-func` | code-patch | `guest_func` (0x82000000-0x8FFFFFFF), `aob`, `of`, `occurrence`, `offset`, optional `rva` | the pattern searched inside the recompiled function of that guest address; the write must stay inside that function; up to 64 consecutive bytes |
| `host-module-func` | code-patch | `module`, `guest_func` (inside that module's code), `aob`, ... | goes in when the game loads that module's library; up to 64 bytes |

`aob`: 4 to 64 bytes of hex with `??` for any byte. `of`: how many matches there must be (1-64, default 1);
`occurrence`: which one (1-`of`, default 1); `offset`: bytes from the match to the write (0-63, default 0). Code writes
take plain values (no recipe values).

Module ranges (guest image base, image size, code start, code size), for `guest-module` rva limits:
`dllalucard.dll` 0x83000000 0x90000 0x83010000 0x20244; every other character's image is 0x80000 with its code from
image+0x10000 (sizes: axearmor 0x1BDD4, charlotte 0x1CFD4, fuma 0x1BEC4, jonathan 0x1E0C4, julius 0x1E144, maria
0x1CFC4, richter 0x1E594, shanoa 0x1E0C4, simon 0x1BED4, soma 0x1E044, yoko 0x1BFF4).

### 5.3 `late_if_set` (built-in, early code groups)

`{"guest": "0x8291E35C", "size": 4, "what": "...", "equals": "<write id>", "then_nonzero": "0x...", "fail": "..."}`:
a guest address the game sets from zero once it has run that code. If it is already set at start, the writes would
do nothing, so the mod is not written and says it came too late. `guest` 0x82000000-0x8FFFFFF8, `size` 1-8 (default
4), `what` at most 120 characters, `equals` one of the group's writes of that size (optional), `then_nonzero` an address 0x82000000-0x8FFFFFFC set right after (optional; still zero 30 s later:
the code failed, `fail` (at most 200 characters) is the message). Needs at least one `host-rva`/`host-func`/`host-aob` write.

## 6. overlays (game files)

Up to 64 overlays. Format 1: `needs` must have `file-overlay`. Format 2 writes no `needs` and takes fewer recipes (2A.6).

| Key | Type | Rule |
| --- | --- | --- |
| `id` | string | at most 40; each overlay its own (two alike are refused); `hodtools build-hashes` finds overlays by it |
| `target` | string | a path under the game's `data/` (`data/[A-Za-z0-9_\-./]{1,200}`, stored lower case; no `.`/`..`/empty parts), or `dlc:NN/data/...` (a file of official DLC NN) |
| `file` | string | `files/...` in the zip: the whole new file (one of `file` or `build`) |
| `build` | object | a recipe (section 7) that makes the file from the player's own copy (one of `file` or `build`) |
| `expect_sha256` | 64 hex | the sha256 of the game's own file it was made from (required unless `new`) |
| `sha256` | 64 hex | the sha256 of the result (a carried `file` must match it) |
| `new` | bool | default false; true for a file the game doesn't have (no `expect_sha256` then) |
| `enabled_if` | string | conditions (section 3) |

Rules:
- **A carried `file` replaces a file the game already has** (its `expect_sha256` is that file's hash). It can't add a
  new file: `new: true` is accepted only for a recipe that makes one (below), and a carried file whose target the game
  lacks makes the mod incompatible ("the game's <target> is missing"). A user mod adds brand-new files only through a
  new-file recipe or, in format 1, a package (section 9).
- A `dlc:NN/...` target is made only by a table-edit, `opd-append` or resource recipe, never a carried file.
- A target ending in `.dll`, `.exe`, `.o`, `.aot`, `.xex`, `.so` or `.dylib` is refused, carried or built: a mod never hands the game native
  code (game modules are made on the player's PC).
- `new: true` must match the recipe: a resource recipe's output says whether it is new; otherwise only `table-row`
  (not in append mode) and `def-clone` make new files, and a new file goes inside an official DLC package
  (`dlc:NN/...`) with its recipe naming the `from_sha256` of what it is made from.
- Two overlays of one mod on the same file apply in order: the second one's `expect_sha256` is the first one's
  result, not the game's file. Resource recipes can't do this ("... is made twice by this mod"), except the icon kinds
  `item-icon-art`, `rom-icon` and `sotn-card-icon` one after another on one sheet.
- `expect_sha256`/`sha256` are what *you* got on your game files. A player whose game file differs gets
  "potential" (the recipe still runs on their file), not "compatible".

## 7. Recipes (`build`)

**Where each kind goes in a new (format 2) mod:** the resource recipes (7.3 to 7.7) are entries of `art` (2A.6), with no package, seat,
cell or sheet number. An overlay takes only `opd-append`, `font-glyphs`, `debug-font-art`, `sotn-shield-spells` and `sotn-familiar-art`.
The other table-edit kinds (7.2) are format 1 only: items, chests, drops, texts and characters have keys of their own. So is
`item-icon-art`: an item names its 16x16 PNG in `icon`. The walkthroughs below end in format 1 (`needs`, a package's `make`, an overlay for each
output); in format 2 the recipe is one `art` entry, `{"id": "roar", "kind": "rom-sound", "params": {...}}`, used as `{"art": "roar"}`.
A whole one: `examples/script_features/cotm_art`.

### 7.1 `opd-append` (sprite-edit): new frames, hitboxes and animations in an `.opd`

```json
{"kind": "opd-append",
 "frames": [{"copy": 12, "boxes": [[-8, -40, 16, 40]]}],
 "anims": [{"like": 3, "keys": [["new:0", 4], [13, 6]]},
           {"like": 3, "frames": ["new:0", 14], "timing_from": {"file": "data/opd/player/sm/p_sm00.opd", "anim": 7}}]}
```

The target is a game `.opd`: a base-game one, or (proxy redirects, from 2026-12-03) an official DLC's, `dlc:NN/data/opd/...` (the `yoko-dive-kick` built-in: Yoko's sprite in package 14); a carried file is still refused on a `dlc:` target. `frames`: up to 32 `{copy: frame number 0-65535, boxes: up to 8 [x, y, w, h]
(-32768..32767)}` (a copy of an existing frame with new boxes). `anims`: up to 32, each `like` (an existing animation
it copies the settings of) plus either `keys` (1 to 64 `[frame, ticks 0-65535]`) or `frames` (1 to 16) with
`timing_from {file, anim}` (`file`: a base-game `.opd`, never a `dlc:` one). A frame reference is a number or `"new:<k>"` (the k-th of this recipe's `frames`).
At least one frame or animation. A write may use the number a new animation got (5.1).

### 7.2 Table-edit recipes (table-edit): `{"kind": ..., "params": {...}}` and nothing else

| Kind | Target | Params (short) |
| --- | --- | --- |
| `chest-items` | `data/stage/stageNN_NN_set[_hard].dat` (or `dlc:NN/...`) | `style` (4 = boss chest), `pools` [w2, w3] (optional), `expect_chests` 1-64 (optional; when given it must equal the chests matched), `add` up to 16 `[category, index, chance]`; the chance counts in **thousandths** (the game multiplies it by 10 and rolls out of max(total, 10000), before luck: 30 = 3%); `remove` (optional; tools after 0.6.1) 1-16 `[category, index]` taken out of every matched chest: the game's own entries (Dana's Lapiste `[3, 133]` and Pneuma `[3, 134]`) or another mod's already in the file; `add` or `remove` is required, and one item can't be in both. Remove changes only the chest's own entries, never its pools (an item a pool gives stays possible) |
| `table-row` | `dlc:NN/data/item/<set>_dlcNN.dat` (new) | `from`, `from_sha256` (`from` may be left out when every row is blank), `magic` (4 ASCII), `version`, `size` 4-4096, `first` (required), `last` (optional: the table's last word), and one row's keys or `rows` (1-32): `row`, `check` (≤64 `[offset, u16/u32, value]`), `set` (≤64 `[offset, u8/u16/u32, value]`), `fill` (≤64 `[offset, length, byte]`), `text_ids` (1-16 offsets of u32 text ids), or `{blank: true, set, fill, text_ids}`. A host character's weapon table (9.1): `{"from": {"host": "simon"}, "seat": 12-15, "first": weapon index}`, optional `utility` 0-31 (that many rows after it that only fill a slot: no attack, stats or sprites) and `sprites` (u32: the weapon's sprite ids, in place of the template character's), and no other key |
| `table-row` + `"mode": "append"` | `data/player/<set>.dat` or `dlc:NN/data/item/<set>_dlcNN.dat` | rows added to the target itself: no `from`, no `last`; `first` = the table's next free global index |
| `text-add` | `data/text/textres_<lang>.txrc` (or `dlc:NN/data/text/textresNN_<lang>.txrc`) | `lang` (de, en, es, fr, it, ja; the bank's own; required only with game strings), `strings` 1-64 `[group 0-255, index 0-65535, text or {"game": [group, index]}]`; each index the group's next free one; `lang` must be the target bank's own language (`textres_<lang>.txrc`) |
| `def-field` | `data/player/<name>.def` | `record` 0-255, `size` 4-4096, `header` 0-4096 (optional, default 0), `offset`, `type` u16/u32, `expect`, `value` |
| `def-clone` | `dlc:NN/data/player/<name>.def` (new) | `from` (a .def), `from_sha256`, `size` (= its length, 8-4096), `check` (≤64 `[offset, type, value]`), `set` (≤128, the same), `bits` (≤64 `[offset, type, or, clear]`), `text_ids` (1-16 offsets), `cut`, `append` (with `cut`; ≤64 `[type, value]`); `check`/`set` types u8/u16/u32/`ascii:N` (N 1-64), `bits`/`append` u8/u16/u32 only; optional `seat` 12-15 (+0x04 gets the seat's id and +0x6C its module name `Test<id>`; the record must be at least 0x7C bytes) and `record` (8 to size - 4: a later record of a file of several, moved up behind the count word); no two written fields may overlap and none may lie past `cut`; it must change something. A host character's record (9.1): `{"from": {"host": "simon"}, "seat": n, "fields": {"hp": 400, "weapon": 196, ...}, "set", "bits", "text_ids"}`, where the template gives `from`, `from_sha256`, `size` and the stock checks (no `cut`/`append`), `fields` names the template's fields a mod sets (`tools/charhost/templates/<host>.json` `def`, clone `mod`) and the seat's module and model names are set from `seat` |
| `enemy-drops` | `data/enemy/enemyparam.dat` (or `dlc:NN/data/enemy/enemyparamNN.dat`) | `drops` 1-16 `[enemy resource name (1-15 of A-Za-z0-9_), category<<16|index, rate 1-1000]`, each enemy+item pair once |
| `table-bits` | `data/player/<set>.dat` (or `dlc:NN/data/item/<set>_dlcNN.dat`) | `magic`, `version`, `size`, `offset`, `type` u8/u16/u32, `test` (≥1), `set` (≥1); optional `expect_rows` (≥1), `skip` (1-64 row numbers left alone though their field matches, each once; not counted in `expect_rows`; a row that doesn't match is refused) and `copy` `{from, base, index}`: in each matching row the u32 at `from` also goes to `base + 4 × index` (not onto the mask field or `from`; a target holding another nonzero value is refused) |
| `font-glyphs` | `data/arc/font.arc` | `set`: `"arrows"` (← ↑ → ↓ ↖ ↗ ↘ ↙ added to the three Latin fonts, which text in de/en/es/fr/it draws from; a font that has them is left as it is) |
| `text-bank` | package files only (section 9) | `lang`, `groups` 1-64, `strings` ≤256 `[group, {"game": [g, i]} or {"text": "..."}]` |

Text (text-add, text-bank) is under 1024 UTF-8 bytes per string, with no control characters except a newline.
Item categories (chest-items, drop codes): 3 weapon, 4 armour, 5 sub-weapon, 6 soul, 7 dark magic, 8 spell, 9 glyph,
10 spirit, 11 beast, 12 martial art, 13 use item, 14 special; the index is the global item index. Field types are big-endian. Official index ranges
(base, DLC): weaponset 0-134, 135-144; guardset 0-230, 231-249; soulset 0-52, 53-89; glyphset 0-4, 5-7; new rows go
above them. A DLC table's text indexes count within that package's own text bank. Running `chest-items`,
`text-add`, `enemy-drops`, `table-bits`, `font-glyphs` or a `table-row` append on its own result changes nothing.
The hashes of a recipe's result (a `chest-items` overlay's `expect_sha256` and `sha256` too) need no working out: write
64 zeros, then `hodtools check my-mod.hodmod` prints what each overlay "comes out" as on this PC's game, and
`hodtools build-hashes` writes them into the mod (§11.0).
Across mods: `chest-items`, `table-bits` and `font-glyphs` stack in any order (a `chest-items` `remove` of another mod's entry only takes it out when that mod is above it in the list, and one mod adding an item another removes depends on their order); `text-add` stacks only when the mods add to **different groups**
(two mods adding strings to one group conflict: each needs that group's next free index; the built-in Glyphs and
Familiars mods add to package 01's groups 13/14 and Nathan to the base banks, so pick other groups); `enemy-drops`
stacks until an enemy's two drop slots are full; two mods appending table rows at the same `first` conflict; `def-field` refuses its own result (the field no longer holds `expect`).

### 7.3 Resource recipes: `{"kind", "params", "output"}` (all three keys)

(In a package's `make` the entry is `{"kind", "params"}` only: its key is the file or, ending in `/`, the folder the run writes into.)
They make files from the mod's `resources` and the player's own game files. One run makes every output of its kind,
and **every output must be claimed** by an overlay (target = the kind's path for that output), a feature's `data`, a
`behaviour` block's `data` or `bins`, or a package's `make`. The kind decides each output's path and whether it is new. Kinds: `sotn-rod-sprite`
(`{"sprite_id": 1-255, "package": NN}`), `sotn-shield-spells`, `sotn-shield-rod-bank`, `sotn-familiar-art`,
`sotn-familiar-bank`, `sotn-card-icon` (SotN's familiar-card icon into cell 81 of the base item sub sheet
`data/gimmick/icon/icon00_sub.dds`), `ooe-refectio-art`, `ooe-arma-custos-art` (params: the glyph's frame layout, which must equal
the feature's settings), `card-icon-art` (`{"files": {"card_slot_icon_source.png": "files/..."}}`), `debug-font-art` (`{}`, any mod, capability `sprite-edit`: a white 8x8 block as frame 0 and a 5x7 font as frames 32-126, the ASCII code, for flat colour quads and text tinted with `hod.draw_quads` colours or `hod.draw`'s `tint`; new files `data/opd/skill/dbg/p_dbg00.opd`, `f_dbg00.csr`, `c_dbg00.col`, and a bold outlined font in frames 32-126 of `p_dbg01.opd`, `f_dbg01.csr`, `c_dbg01.col`), `item-icon-art` (your own 16x16 icons, 7.6; format 1 only), `cotm-nathan-art`,
`cotm-nathan-bank`, `nathan-module`, `nathan-menu-art`, `cotm-worm-art`, `cotm-cerberus-art`, `cotm-bomber-art`,
`cotm-voice-banks`, `cotm-enemy-modules`, `cotm-kit-modules`. **Except `item-icon-art`, `card-icon-art` and `debug-font-art`, these named kinds only make the built-in ports' files.**
For your own sprite art from a game the player has, use the generic kind
`rom-sprite` (7.4, with the games it reads); for sound banks, `rom-sound` (7.5); for item icons, `rom-icon` (7.6); for a SotN weapon's sprite, `rom-weapon` (7.7). `sotn-familiar-art` with `{"behaviour": true}` makes `art.json` (a behaviour data file, by recipe) in place of
familiars.dat. For anything else (other games), make the art yourself and carry it in `files/`, or add it
to a package from the player's dump (`add`, section 9). Several kinds are built-in only in practice: `card-icon-art`
gives the `card-icon` feature's settings, the `ooe-*` kinds need their glyph feature, and `sotn-shield-spells` /
`sotn-familiar-art` make feature data that must be claimed, and features are built-in only. A kind's disc/ROM inputs must all be in the `resources`
block, from one source (a required ps1-disc source, or a ROM source with the right game code; an optional source
only for a kind that runs without it, and such an overlay must name `res.<source>` in `enabled_if`).

`host-body-art`, `host-weapon-art`, `host-voice-bank` and `host-voice-lines` (a host character's body, weapon art and voices; capability `packages`; read only the player's game
and the mod's own recordings; `hodlib/hostparts.py`). Characters and frames are named `simon`, `soma`, `maria`, `charlotte`,
`shanoa`, `julius`, `jonathan`, `alucard`, `yoko`, `richter`, `fuma`, `axearmor` (the last two have no voices). In format 2 leave `seat` out:
- `host-body-art` `{"from": character, "host": frame, "sha256": of that character's body .opd}`: another base character's
  body for a host character, copied from the player's game into the package's `data/opd/player/hostbody/`. Optional
  `costumes` (`{"0"-"7": {"1"-"15": "rrggbb"}}`: own colours per costume) and `files` (own animations: `move_art.json` and
  one `<animation name>.png` each, at most 16; the Character Builder writes them; `"down": 1-128` in `move_art.json` draws them that many
  pixels below the character's position, for a frame whose position is not at the feet), and `"mist": true` (Alucard's fog added to another
  body, for his mist move).
- `host-weapon-art` `{"host": frame}`: that frame's starting weapon sprite, copied into the package's `data/opd/weapon/wp/`. For every
  frame but `yoko` and `axearmor`.
- `host-voice-bank` `{"from": voiced character, "host": frame, "seat": 12-15}`: that character's whole voice, its cues
  renamed for the frame. Optional `"lines": {"ATK1": source or null}`: single lines from elsewhere (`null`: silent); the
  line must be one the frame asks for (Simon's frame: only `DAM`), at most 128. Outputs `VX_CH.xsb/.xwb`, `VXJ_CH.xsb/.xwb`.
- `host-voice-lines` `{"name": "K" + 8 hex digits (0-9 A-F), "cues": {"ROAR": source}}`: a bank of its own for
  `hod.sound("VX_<name>_ROAR", x, y)` and `select_voice`. Outputs `VX_<name>.xsb/.xwb` and the `VXJ_` twins.
- A source is `{"from": "soma", "line": "ATK3"}` (line `SELECT`: the Character Select voice; not Simon's) or `{"own":
  "shout"}`, a WAV the mod carries: `"files": {"shout.wav": "files/..."}`, exactly the recordings used; 8- or 16-bit PCM,
  up to 8 s each, 32 recordings, 60 s in all; it becomes mono 32 kHz and plays in both languages. A source may add `"heard":
  "near"` (it fades with the distance) or `"everywhere"`; without it a voice's chat, names, call-outs and `SELECT` are heard everywhere and every
  other line, and every line of a `host-voice-lines` bank but `SELECT`, is near.

`character-menu-art` (any mod with a character; capability `packages`; reads only the player's game): a character's
four menu textures from your portrait, laid out like a reference character's. Params `{"files": {"portrait.png":
"files/..."}, "reference": "dlc:NN" (an official DLC) | "base", "slot": the reference character's menu number (Simon
in dlc:15: 9; Jonathan in base: 2), "seat": 12-15, "crops": {"select", "panel", "face"}: each [left, top, right, bottom] as
fractions of the portrait}`; no default seat. All three boxes are required: `face` is the head in the HUD, and nothing guesses it.
Or the head is a picture of its own: `files` also names `"hud.png": "files/..."`, and `crops` has only `select` and `panel`. Outputs `chara_SEL<NN>.dds`, `ui_chara<NN>.dds`, `ui_face<NN>.dds`,
`g_face<NN>.dds` (NN = seat - 1) in the package's `data/menu/` (a package's `make`: `"data/menu/": {"kind":
"character-menu-art", ...}`; when the loader seats the character elsewhere it runs the kind for that seat, as for
`def-clone`). The face panel's frame
is the one shared by the reference's panel and the base game's five; your portrait never touches the frame.
A player without the reference's DLC gets the same pictures with Simon's sizes and places and the base game's frame, so no portrait needs a DLC.
`nathan-menu-art` is this kind with Simon's reference, seat 12 and the crops of Nathan's portrait, for every picture: use it for his
only, and `character-menu-art` for any other.
In a format 2 mod's `art`, leave `reference`, `slot` and `seat` out of both: the portrait is laid out like Simon's, as a
`menu_art` folder's portrait is, and the character's `menu_art` names the recipe (`{"art": "<id>"}`).

`module-clone` (any mod; reads only the player's official DLC): one official DLC module cloned into a clone slot.
Params `{"template": "DLL_FCbat" | "DLL_Region" | "dllshotRegionHuman" | "dllshotSoulFCzombi", "name", "slot":
"0x86000000"-"0x87F00000" or "0x89F00000"-"0x8BE00000" (1 MB steps; 64 slots), "strings": {name: text}, "set": {name: number}}`; `name` is `DLL_` + 5
letters or digits for an enemy template, `dllshot` + 1-24 letters or digits for a shot template (1-13 when it goes in a package). **Without `slot`** (OpenHoD only, 9.0b) the
clone is built to run at any address, `name` is the mod's own (1-40 letters, digits, `-`, `_`), `{name}` in `strings` is the file's name on the
player's PC, `set.shot_id` and `set.soul_id` are refused (the shot is found by name), and `set.category` is a kind's name (`soul`, `subweapon`,
`darkmagic`, `glyph`, `spirit`, `beast`, `spell`), never a number (a spell's shot: `"set": {"category": "spell"}`, 9.0b). `strings` renames
the template's own text in place (never longer than the original; `{name}` is the clone's name): DLL_FCbat
`common_sprite`, `sprite`, `module_name`; DLL_Region `pdb_path` (Cerberus's clone uses it as a voice bank name),
`sprite`, `module_name` (`module_name` only with `sprite`: the sprite path holds it; without `slot`, `module_name` is exactly `{name}` and `sprite` begins with `data/enemy/{name}/`); dllshotRegionHuman `sprite`; dllshotSoulFCzombi `common_sprite`, `sprite`. `set` changes
the template's one-number code words: dllshotRegionHuman `shot_id`, `attack`; dllshotSoulFCzombi `category`,
`soul_id`, `attack` (only the encoding is checked: an id the game's tables have no row for misbehaves in the
game). No addresses and no code of your own; the CotM enemies' module names and slots (0x87600000 and up) are
theirs. `"art": "template"` (DLL_FCbat only; Mod Loader after 0.6.1): an enemy clone with no art of its own
also gets the template's sheets (`p_FCbat.opd`, `c_FCbat.col`, `f_FCbat.csr`, byte copies from the player's DLC 04) as
kit sprites of the clone (`<name>/sprites/<name>/`); `strings.sprite` must then be `data/enemy/{name}/p_FCbat.opd`
(the game looks a module's sheets up in the level's package: a clone left on the template's path is invisible and
can't be hit). Point `common_sprite` at a missing path of the clone's (as the CotM clones do): the real one asked
from a level package takes Charlotte's R. Fireball's sprite (the clone may then lack effects the Bat draws from that shared sheet). Output `<name>.dll`: an enemy template's goes in the mod's
enemy kit (`enemy_kit`, 9.0), a shot template's in the package's `dll/shot/`; a mod you add may carry one only as a shot of its
enemy kit (9.0a). Optional `what`: a name for messages, at most 200 characters.

### 7.4 Pull art from a ROM: `rom-sprite` (a walkthrough)

`rom-sprite` makes HoD sprites from frames of the player's own ROM, as your params say. No Python is needed and the
mod carries no game art: the player's Mod Loader reads their ROM and their game files at Start. The full spec is
`docs/research/ROM_ART_RECIPES.md`, and three worked recipes are in `tools/hodlib/rom_art/` (`refectio.json`,
`arma_custos.json` and `cotm_worm.json`, the built-in mods' art written this way).

| `rom` | ROM | source formats | capability (`needs`) |
| --- | --- | --- | --- |
| `YR9E`, `YR9J`, `YR9K` | Order of Ecclesia (USA, Japan, Korea), `nds-rom` | `ooe-sprite`: `sprite` (`so/*.dat`), `texture` (`sc2/*.dat`), `palettes` `{at, size, skip}`; or `ds-sprite` (below) | `ooe-convert` |
| `ACVE`, `ACVJ` | Dawn of Sorrow (USA, Japan), `nds-rom` | `ds-sprite`: `sprite` (an `so/` file, or `{"ram"}` / `{"ptr"}` in the game's code), `pages` (the `sc/` files, in the sprite's page order), `palettes` (`{"ram"}` / `{"ptr"}` palette list, or `{at, size, skip}`), `code` (`"arm9"` and overlay numbers a RAM address is in) | `dos-convert` |
| `ACBE`, `ACBJ` | Portrait of Ruin (USA, Japan), `nds-rom` | `ds-sprite`, as above | `por-convert` |
| `AAME` | Circle of the Moon (USA), `gba-rom`; the European ROM (`AAMP`) runs these recipes too | `cotm-enemy` (`enemy` index), `cotm-sheet` (offsets `parts`, `script`, `tiles`, `palette`, and `tiles_size`; optional `tile_base` 0-1023, `lz77`) | `cotm-convert` |
| `ACHE`, `ACHJ` | Harmony of Dissonance (USA; the European `ACHP` runs `ACHE`'s), Byakuya no Concerto (Japan), `gba-rom` | `gba-sprite`: `sprite`, `gfx_list` (or `pages`), `palettes` (a palette list), `anims` `{at, count}` (HoD sprites have no list of their own); `gba-cells`: `gfx_list` or `pages`, `palettes`, `cell` `[w, h]`, `origin`, `anims` | `hodis-convert` |
| `A2CE`, `A2CP`, `A2CJ` | Aria of Sorrow (USA, Europe), Akatsuki no Minuet (Japan), `gba-rom` | `gba-sprite` (its own animation list), `gba-cells` (Soma: his poses are 64x64 cells, `cell` `[64, 64]`, `origin` `[-32, -47]`) | `aos-convert` |
| `BXKE-ACH`, `BXKE-A2C`, `BXKP-ACH`, `BXKP-A2C` | the Castlevania Double Pack (USA `BXKE`, Europe `BXKP`): its Harmony of Dissonance (`-ACH`) or its Aria of Sorrow (`-A2C`), `gba-rom` accepting the cart's code; the whole 16 MB ROM `{offset 0, size 16777216}` | as `ACHE` / `A2CE` | `hodis-convert` / `aos-convert` |
| `NES-CV1-USA`, `NES-CV2-USA`, `NES-CV3-USA` | Castlevania, Simon's Quest, Dracula's Curse (NES, USA), `nes-rom` (told by the body's SHA-1: no game code in an iNES file) | `nes-sprite`: `chr` (loads into the 8 KB of patterns), `palettes`, `table` + `cpu` + `layout` (the game's metasprites), or inline `frames`; optional `sprites` (`8x16` or `8x8`), `base`, `master`. `tools/nes_sprite_info.py` has Simon (CV1, CV2), Trevor, Grant, Sypha, Alucard and the pickups as presets (`ROM_ART_RECIPES.md` section 14) | `cv1-convert` / `cv2-convert` / `cv3-convert` |
| `PC98-RUSTY` | Rusty (PC-98), `pc98-hdi` (either release) | `pc98-tbl`: `tbl` (a `.TBL`), `dat` (default: the `.TBL`'s name as `.DAT`), `rgb` (a stage's `.RGB`), `black`, `origin`, `scale`, `exe` | `pc98-convert` |
| `RKS-STEAM`, `RKSF-STEAM` | Rosenkreuzstilette, Rosenkreuzstilette Freudenstachel (Steam), `dxlib-game` | `dxlib-cells`: `file` (a `.bmp` path, into the game's archives), `cell` `[w, h]`, `origin`, `key`, `palette` (`sheet` or `cell`), `colours` | `rks-convert` |
| `LUNANIGHTS-STEAM`, `GESTALT-STEAM`, `LAMULANA2-STEAM` | Touhou Luna Nights, Gestalt: Steam & Cinder, La-Mulana 2 (Steam), `pc-game` | `pc-frames`: `file` (a frames path: `data.win/sprites/<name>`, `<file>.assets/sprites/<prefix>`, `<file>.assets/sprites/<prefix>/<set>`, `<file>.assets/textures/<name>`; spaces in Unity names written `_`), `origin` (`game`, `bottom-center`, `center`, `top-left`, `[x, y]`), `palette` (`sheet` or `cell`), `colours` | `pcgame-convert` |
| `CSPLUS-STEAM`, `LAMULANA-STEAM` | Cave Story+, La-Mulana (Steam), `png-game` | `png-sheet`: `file` (a `.png` path in the game's folder) and one of `cell` `[w, h]`, `rects` `[[x, y, w, h], ...]` or `mdd` (a La-Mulana `.mdd`'s path: its rects); `origin`, `key`, `palette` (`sheet` or `cell`), `colours`; alpha below 128 is transparent | `csplus-convert` / `lamulana-convert` |
| `COTM-STEAM`, `COTM2-STEAM` | Bloodstained: Curse of the Moon, Curse of the Moon 2 (Steam), `inti-game` | `inti-osb`: `file` (a sprite bank, the game's name for it: `PlZangetsu.osb`, `Win/PlDominique.osb`), `palette` (`sheet`, one for the bank, or `frame`, palette n from frame n), `colours`, `palette_from` (`sheet` only: the frames whose colours make the palette); frame n is the bank's frame n, its origin the game's | `inti-convert` |
| `GGDP-STEAM`, `GGSD-STEAM` | Grim Guardians: Demon Purge, Gal Guardians: Servants of the Dark (Steam), `inti-game` | `inti-osb` as above; `file` is the game's logical name with its asset root: `CgAssets/OBJ/Pl/Pl1_01/Pl1_01.osb` (Demon Purge), `CGAssets/OBJ/PL/Pl1_01/Pl1_01.osb` (Servants); banks with a compressed texture (`CGAssets/UI/ItemBox/ItemBox.osb`) are refused (`ROM_ART_RECIPES.md` 17.6) | `inti-convert` |
| `OOS-J2ME` | Castlevania: Order of Shadows (J2ME), `j2me-jar` (either v1.0.8 build) | `j2me-frames`: `file` (a picture's resource number: `"36"` Desmond's upper body, `"35"` his legs, `"5"`-`"17"` enemies), frame n as the game cuts it (take `metainfo.bin` too) or `rects` `[[x, y, w, h], ...]`; `origin`, `palette` (`sheet` or `cell`), `colours` | `oos-convert` |

1. **Take the ROM's files in `resources` (section 8).** For OoE, take each `sprite`/`texture` file by `path` and the
   palette range by `{offset, size}`. For a GBA ROM (CotM, HoD, AoS), take the whole ROM as one range `{"offset": 0,
   "size": 8388608}`; the European CotM and HoD ROMs (`AAMP`, `ACHP`) run the USA code's recipes: accept them too, each
   variant with its own sha256 (`ROM_ART_RECIPES.md` 13.1). The Double Pack is 16 MB: take `{"offset": 0, "size":
   16777216}` and accept its game code `BXKE` / `BXKP`. Ready recipes for Juste, Soma and two icons on every release:
   `tools/hodlib/rom_art/gba_examples.json`. Every
   file has a sha256 (the recipe's frame numbers are for that exact release). For `ds-sprite` (DoS, PoR, OoE) run
   `python tools/ds_sprite_info.py <your ROM> --player soma` (or `--sprite`/`--gfx-list`/`--palette` RAM addresses as
   DSVEdit shows them): it prints the source, the files to take (code by DSVEdit's names: `ftc/arm9.bin`,
   `ftc/arm9_overlay_table.bin`, `ftc/overlay9_<n>`, and the header range `{offset 0, size 512}`) with their sha256,
   draws an animation's frames (`--anim N --png x.png`) and writes a ready fragment (`--recipe`;
   `examples/rom_art/README.md`). For the NES games take the ROM's body as one range (`{"offset": 0, "size": <body>}`,
   accepted by the body's `sha256`): `python tools/nes_sprite_info.py <your .nes> --preset simon --frames 1-15 --name
   simon --recipe simon.json` writes it all. The made sprite's name must fit the template's palette slot: `c_<name>.col` at most
   11 characters.
2. **Name the sources and a container.** `sources` gives each reader a name. `template` names a game sprite whose
   headers the output reuses: an `.opd`, its `.csr` (4-bit) and its `.col` (5-bit). Use a path under `data/`
   (`opd/skill/rbc/p_rbc08.opd`) or an official DLC's (`dlc:04/data/enemy/DLL_FCbat/p_FCbat.opd`).
3. **List the output frames.** Each entry is either `{"src", "frame": n}` or, for `ooe-sprite`, `ds-sprite`,
   `gba-sprite` and `gba-cells`, `{"src", "anim", "step"}`. With
   `"pack": "rows"` (the default), each frame becomes one image and the images are packed onto 128x128 pages. A frame
   can add up to 16 `ops` (`["move", dx, dy]`, `["flip", "x" | "y"]`, `["tilt", degrees, squash]`, `["rotate", degrees]`,
   `["scale", factor]`, `["crop", x, y, w, h]`), a `palette` number, and `box`: `[x, y, w, h]` or `false`, or `boxes`: up to 16 of
   them (the game reads box 0 as the hurt box, 1 as the attack box). `trim: true` cuts the empty edges, `flips: false` ignores the
   source's part flips, and `part_palettes` (`ds-sprite` only) gives single parts other palettes. With
   `"pack": {"pages": [...]}`, the source texture becomes the page itself (OoE). Those frames keep their parts and can
   use `only`, `dx`, `dy`, `band_of` and `raw`. Pages keep x flips only: a frame with a y-flipped part needs `"pack":
   "rows"`, and x-flipped parts need their page listed again as `{"src", "mirror": true}` (a second page file,
   `f_<name>_1.csr`). `{"empty": true}` gives a blank frame.
4. **Name the files and where they go.** Each sprite has `opd`, `pages` (a stem `f_x`, or a list), `col`, `palettes`
   (1-256 of `{src, index, clear0}`, or `{"template": row}`: a row of the template's own palette file; `"set": {"1"-"15": "rrggbb"}` in
   either changes single colours) and `to`. `to` is either `file:data/opd/<folder>/` or `file:data/enemy/<folder>/` (new game
   files), or `package:data/<folder>/` (files of your package). `anims` and `boxes` are optional. So are `rest`
   (what the other palette rows hold: a palette number, or `"template"`), a sprite's own `template`, `"origin": "template"`,
   `up` (draws every frame and its boxes that many pixels higher, -128 to 128, not 0), `share: true`
   (equal images drawn once), `pages_max` (1-64, 16 by default),
   `frame_count` (refuses another number of frames) and `own` (your own animations, merged in after the ROM's). `pictures`
   makes a scaled PNG or DDS from frames, such as a Compendium picture. Limits: 16 sources, 16 sprites, 8 pictures, 4096 frames and
   256 animations a sprite, 512 steps an animation, 512 pixels an image side. Every key: `ROM_ART_RECIPES.md` section 2.
5. **Claim every output (format 1; format 2 claims nothing, see the top of section 7).** For a `file:` output, add an overlay `{"target": "<to folder><name>", "new": true, "build":
   {"kind": "rom-sprite", "params": {...}, "output": "<name>"}}`. For `package:` outputs, use one package `make` entry
   with the `to` folder as its key (`"data/enemy/Mine/"`): naming only the `.opd` is refused, as every file of the run must be taken.
   Overlays that share params share one run.
6. **Optional: run without the ROM.** Make the ROM source `"required": false` and add a `fallback`. With `{}` the
   recipe makes nothing. With `{"sources": {"x": {"format": "png-pages", "pages": ["files/..."]}}, "sprites": [...]}`
   it uses your own carried indexed 128x128 PNG pages with `raw` frames. Each overlay names `res.<source>` `ready` or
   `absent` in `enabled_if`. A recipe with a fallback writes `file:` outputs only. An optional `"note"` in the fallback
   (1-120 characters of plain text, e.g. "Dana's generated art for the Refectio glyph") is what the Mod Loader tells the
   player they get without the ROM.

A minimal CotM example, format 1 (in format 2 the inner `{"kind", "params"}` with an `id` is an `art` entry): two frames of enemy 7 (the Skeleton Bomber) in the 8-bit Bat's container, in your package:

```json
{"make": {"data/enemy/Mine/": {"kind": "rom-sprite", "params": {
  "rom": "AAME",
  "sources": {"bomber": {"format": "cotm-enemy", "enemy": 7}},
  "template": {"opd": "dlc:04/data/enemy/DLL_FCbat/p_FCbat.opd", "csr": "dlc:04/data/enemy/DLL_FCbat/f_FCbat.csr",
               "col": "dlc:04/data/enemy/DLL_FCbat/c_FCbat.col"},
  "sprites": [{"opd": "p_Mine.opd", "pages": "f_Mine", "col": "c_Mine.col", "to": "package:data/enemy/Mine/",
               "frames": [{"src": "bomber", "frame": 0}, {"src": "bomber", "frame": 1, "ops": [["flip", "x"]]}],
               "palettes": [{"src": "bomber"}], "rest": 0, "boxes": {"inset": [2, 1], "min": 2},
               "anims": {"count": 1, "tail": 1, "default": [[0, 8], [1, 8]]}}]}}}}
```

**Rusty (PC-98):** take the sheet's `.TBL` and `.DAT` and a stage palette `.RGB` by path (section 8: a `pc98-hdi`
source; `examples/script_features/pc98_rusty_art/hodmod.json` has a ready block). Only `"pack": "rows"`; `frame` is the `.TBL`'s
frame number (PAGE0 is Rusty: 0-33 face left, 39-72 are the same frames mirrored). The PC-98 has one palette for the
screen, so the `.RGB` you name (`BG1.RGB`, the first stage's, ...) is the look you get; palette `index` is 0. The
sheet's opaque black (colour 0, her outlines) moves to `black` (default: the lowest colour the sheet never draws: 1 for
PAGE0), as HoD draws colour 0 transparent. The `.TBL` holds no draw offsets: each frame's origin is its bottom centre
(`origin`: `center` or `top-left` instead); adjust a frame with `["move", dx, dy]`. `"origin": "game"` places frames where Rusty's game draws them:
PAGE0 (her) and PAGE1 (her whip, lined up with her) with `"exe": "JO.EXE"` (take it too: read from its program), any
other sheet (enemies, items, bosses) at the game's own draw point. `python tools/pc98_anim.py JO.EXE` (or
`ENEMY1.COM`, or `DISK.hdi ENEMY1.COM`) prints the game's tables: her frames' places, the whip, hurt and special-move
tables, each stage's enemy scripts (frames, parts, ticks); her other motions' frames (chosen by code) stand in no file: look them up on the Mod Loader's **Art & Sounds** page. PC-98 pixels are 1.2 times taller than
wide, so
`scale` (default `"aspect"`) narrows frames to square pixels; `"none"` keeps the raw pixels, `"shanoa"` (or
`alucard`, `richter`, `yoko`) stands frame 0 as tall as her, and `{"mode": "match" | "factor", ...}` sets a height or
free factors.

```json
"sources": {"rusty": {"format": "pc98-tbl", "tbl": "PAGE0.TBL", "rgb": "BG1.RGB"}},
"sprites": [{"opd": "p_rusty.opd", "pages": "f_rusty", "col": "c_rusty.col", "to": "package:data/rusty/",
             "frames": [{"src": "rusty", "frame": 0}, {"src": "rusty", "frame": 1}],
             "palettes": [{"src": "rusty"}]}]
```

**Rosenkreuzstilette and Freudenstachel (Steam):** a `dxlib-game` source (section 8: the player picks `rks.exe` or
`rksf.exe`) takes the sheet by its path into the game's archives, e.g. `data/graphic/player.dat/player00.bmp`
(Spiritia; Grolla is `grolla.bmp`). The sheets are 96x96 cells on black: `{"format": "dxlib-cells", "file": ...,
"cell": [96, 96]}`, frame n is cell n; with `"palette": "cell"` give each frame its own palette (`"palettes":
[{"src": "s", "index": n}]`), as `examples/script_features/rks_art` does (`ROM_ART_RECIPES.md` 15).

**Touhou Luna Nights and Gestalt (Steam):** a `pc-game` source (section 8: the player picks `touhou_luna_nights.exe` or
`Gestalt.exe`) takes a frames path, which the Mod Loader turns into one file of frames: `data.win/sprites/player_stop`
(Sakuya standing) or `Gestalt_Data/sharedassets2.assets/sprites/aletheia_revamp_idle_` (Aletheia's Sprites `..._0` to
`..._7`). `{"format": "pc-frames", "file": ...}`: frame n is the path's frame n, at the game's origin (or `"origin":
"bottom-center"`), as `examples/script_features/luna_art` and `gestalt_art` do (`ROM_ART_RECIPES.md` 16).
**La-Mulana 2 (Steam)** is read the same way (a Unity 2017.2 game: the player picks `LaMulana2.exe`; accept
`"game_code": "LAMULANA2-STEAM"` with `"files": {"LaMulana2_Data/Managed/Assembly-CSharp.dll": <its sha256>}`).
Sprites packed in its Sprite Atlases are read too. Where sprites of the same names were cut from several pictures
(Lumisa's 7 costumes, all named `p1` to `p41`), add the set, the 8 hex digits the Mod Loader's message lists:
`LaMulana2_Data/resources.assets/sprites/p/a2495e0f`. Examples `examples/script_features/lamulana2_art` (Lumisa and
a voice bank) and `lamulana2_icons` (`ROM_ART_RECIPES.md` 16.3, 18.6).

**Cave Story+ and La-Mulana (Steam):** a `png-game` source (section 8: the player picks `CaveStory+.exe` or
`LaMulanaWin.exe`) takes the page by its path in the game's folder. Quote: `{"format": "png-sheet", "file":
"data/MyChar/MyChar01.1.png", "cell": [32, 32]}` (the 2x art; `.0.png` pages are the 1x art in 16x16 cells). Lemeza:
`{"format": "png-sheet", "file": "data/graphics/00/00prof.png", "mdd": "data/anime/player_body.mdd"}`, frame n is the
`.mdd`'s rect n (take the `.mdd` too). Examples `examples/script_features/csplus_art`, `lamulana_art`
(`ROM_ART_RECIPES.md` 18). La-Mulana 2 is a Unity game: a `pc-game` source reads it (above), not `png-game`.

**Bloodstained: Curse of the Moon 1 and 2 (Steam):** an `inti-game` source (section 8: the player picks `COTM.exe` in
Curse of the Moon's `exe` folder or Curse of the Moon 2's `game.exe`) takes a sprite bank by the name the game asks for:
the files are encrypted and named by that name's MD5, the reader does both, with keys the Mod Loader finds
in the player's own program (unpacked once with Steamless, an optional download the player confirms;
`ROM_ART_RECIPES.md` 17.2). Zangetsu: `{"format": "inti-osb",
"file": "PlZangetsu.osb", "palette_from": [1, 2, 3, 4]}`; Curse of the Moon 2 names its banks `Win/<name>.osb`
(Dominique: `Win/PlDominique.osb`). Examples `examples/script_features/cotm_art`, `cotm2_art` (`ROM_ART_RECIPES.md`
17). Grim Guardians: Demon Purge and Gal Guardians: Servants of the Dark (`GGDP-STEAM`, `GGSD-STEAM`): the same
source and flow (their `game.exe`; the file index is inside the program, each file has its own key, all found by the
same Steamless step); `file` is the game's logical name, `CgAssets/OBJ/Pl/Pl1_01/Pl1_01.osb` (Demon Purge) or
`CGAssets/OBJ/PL/Pl1_01/Pl1_01.osb` (Servants) (`ROM_ART_RECIPES.md` 17.6); their sounds: `inti-sound` (7.5).

What it can't do: run ROM code (traces), read other releases or games than the table lists, replace a game file that
already exists (`file:` outputs are new), or make sounds. Errors name the sprite, the frame and the reason.

### 7.5 Pull sounds from a ROM: `rom-sound` (a walkthrough)

Spec: `docs/research/ROM_ART_RECIPES.md` section 7. One run makes XACT banks (`<NAME>.xsb` + `.xwb`, and an optional
VXJ_ twin for Japanese voices) with your cue names, from the player's own Circle of the Moon (`AAME`), Order of
Ecclesia (`YR9E`, `YR9J`, `YR9K`), Dawn of Sorrow (`ACVE`, `ACVJ`) or Portrait of Ruin (`ACBE`, `ACBJ`) ROM, their Symphony of the Night (USA) disc
(`"rom": "SLUS_00067"`, its volume id), or their Rusty (PC-98) hard-disk image (`"rom": "PC98-RUSTY"`); also the
other GBA releases (`ACHE`, `ACHJ`, `A2CE`, `A2CP`, `A2CJ`) and the Double Packs' two games (`BXKE-ACH`, `BXKE-A2C`, `BXKP-ACH`,
`BXKP-A2C`; all `m4a-song`, `ROM_ART_RECIPES.md` 13.6) and the three USA NES
games (`nes-sound`). Capability: the ROM's (`cotm-convert` / `ooe-convert` / `dos-convert` / `por-convert` /
`sotn-convert` / `pc98-convert`; `hodis-convert` / `aos-convert`; `cv1-convert` / `cv2-convert` / `cv3-convert`). DoS and
PoR take `sdat-strm`, `sdat-wave` and `sdat-seq` as OoE does, from their own `.sdat`: DoS `sound_data.sdat`, PoR `snddat/sound_data.sdat`.

1. **Resources block:** a `gba-rom` source accepting `AAME` that takes the whole ROM (`{"offset": 0, "size": 8388608}`),
   or an `nds-rom` source accepting `YR9E` that takes `data/sound_data.sdat` (each with its sha256), as for `rom-sprite`;
   for SotN a required `ps1-disc` source accepting volume id `SLUS_00067` that takes `SLUS_000.67`, `DRA.BIN` and, for
   each servant bank a sound names, `SERVANT/<bank>.VH` and `.VB`; for Rusty a `pc98-hdi` source that takes the files
   the sounds name (`VOICES.PPL` + `VOICES.PPT`, or a `.PPS`).
2. **Sounds:** name each one. CotM: `{"format": "m4a-song", "song": N}` (an m4a song number; CotM's effects and voices
   are songs too). OoE: `{"format": "sdat-strm", "sdat": "data/sound_data.sdat", "strm": "STRM_SHA_A01"}` (a stream by
   its symbol name: Shanoa's voices `STRM_SHA_*`, enemy voices `STRM_EN_*`) or `{"format": "sdat-wave", "sdat": ...,
   "swar": "WAVE_SE_00", "wave": 3}` or `{"format": "sdat-seq", "sdat": ..., "ssar": "SAR_SE_00", "index": 12}` (an effect the game plays as notes
   on its instruments: the sequence archive's symbol name and the number in it, 0-4095; mono; one that never ends is cut after 2 seconds; the
   Art & Sounds page doesn't list these). SotN: `{"format": "sotn-sound", "id": "0x62F", "bank": "common" | "SD_FAIRY"
   ...}` (a sound id of DRA.BIN's sound table, 0x600 to 0xFFF, played as the game plays it, scripts and pitch included; rendered at
   44.1 kHz stereo; `bank` common = DRA.BIN's own, else a `SERVANT/` VAB). Rusty: `{"format": "pc98-voice", "ppl":
   "VOICES.PPL", "ppt": "VOICES.PPT", "index": N}` (one of her 72 voices) or `{"format": "pc98-pps", "pps":
   "GAMES.PPS", "index": 0-13}` (a PPS effect); both are 4-bit linear PCM at 16 kHz, resampled to the bank's `rate`.
   Optional `"seconds"` (default 10, 0.05 to 20) and `"gain_db"` (-48 to 24: louder or softer than the game has it), on every sound of every ROM.
   Several of the ROM's sounds as one: `{"format": "mix", "of": [{"at": [0], <a source as above>}, {"at": [20, 26], ...}]}`.
   `at`: when it begins, in whole 60ths of a second (0 to 600), once for each number; up to 8 sounds, begun 100 times in all (200 for all mixes of
   a recipe). Each sound has its own `seconds` and `gain_db`; the mix may have a `gain_db`, but no `seconds`, and no mix goes in a mix. It lasts until its
   last sound ends, at most 20 s. Its sounds and the mix itself all count toward the recipe's 600 s, so give short `seconds`. A DS game plays only so
   many streams or sequences at once: one too many ends the oldest, as in that game. A sum that is too loud is turned down as a whole.
   Rosenkreuzstilette and Freudenstachel (`RKS-STEAM`, `RKSF-STEAM`, `rks-convert`): `{"format": "dxlib-wav",
   "file": "data/sound.dat/1up.wav"}` (a `.wav` in the game's archives, taken by path from a `dxlib-game`
   source; 8- or 16-bit PCM).
   Touhou Luna Nights, Gestalt and La-Mulana 2 (`LUNANIGHTS-STEAM`, `GESTALT-STEAM`, `LAMULANA2-STEAM`,
   `pcgame-convert`): `{"format": "pc-wav",
   "file": "data.win/sounds/s02_shot"}` or `"Gestalt_Data/sharedassets2.assets/sounds/Aletheia_Jump"` (a sound's
   path from a `pc-game` source; La-Mulana 2's `"LaMulana2_Data/sharedassets1.assets/sounds/se05_lumissa"`; Gestalt's
   and La-Mulana 2's Vorbis clips, such as `sfx_aletheia_double_jump`, are rebuilt as Ogg and
   decoded by the player's ffmpeg), or Luna's music
   `"data/bgm00.ogg"` (ffmpeg decodes it; `ROM_ART_RECIPES.md` 16.6).
   Cave Story+ and La-Mulana (`CSPLUS-STEAM`, `LAMULANA-STEAM`, `csplus-convert` / `lamulana-convert`): `{"format":
   "png-game-wav", "file": "data/Sound/1.wav"}` (a `.wav` effect in the game's folder, from a `png-game` source;
   La-Mulana's are `data/sound/se00.wav` ...); `{"format": "png-game-ogg", "file": "data/music/00/00.ogg", "seconds":
   20}` takes the start of a song (Ogg Vorbis, decoded by the player's ffmpeg: the Music tab can get it; without it the
   recipe stops with that message). Cave Story+'s Organya `.org` songs are not read.
   Castlevania: Order of Shadows (`OOS-J2ME`, `oos-convert`): `{"format": "j2me-midi", "file": "186", "seconds": 6}`
   (a MIDI resource of the `.jar`, `"186"`-`"227"`, from a `j2me-jar` source; rendered by the tools' built-in synth,
   the same on every PC, not the phone's own sound; `ROM_ART_RECIPES.md` 22.3).
   Bloodstained: Curse of the Moon 1 and 2 (`COTM-STEAM`, `COTM2-STEAM`, `inti-convert`): `{"format":
   "inti-sound", "file": "8a7537d72f7d7bb4daf959ee3ea154c4.snd", "entry": N}` (a sound bank by its data file's name,
   from an `inti-game` source; the sound's number in it; 48 kHz mono, resampled). Their music (MIDI) is not read
   (`ROM_ART_RECIPES.md` 17.5a).
   Grim Guardians: Demon Purge and Gal Guardians: Servants of the Dark (`GGDP-STEAM`, `GGSD-STEAM`, `inti-convert`):
   `{"format": "inti-sound", "file": "SoundAssets/GGAC_VOICE_JP/stream/GGAC_VJ_DM_1ST_OP_000.bigrp"}` (a `.bigrp`
   by the game's name, or by its index record's hash: `"28ef518e.bigrp"`; effects, voices and music, mono or stereo,
   `seconds` as above; the game's codec decoded in Python with tables found with the keys in the player's program). Demon
   Purge's English voices are silent in its data: use `GGAC_VOICE_JP` (`ROM_ART_RECIPES.md` 17.6a).
   The NES games (`NES-CV1-USA`, `NES-CV2-USA`, `NES-CV3-USA`): `{"format": "nes-sound", "sound": N}`: the game's
   own sound number (1-$54, 1-$5B, 1-$6C; effects and songs share them, a song loops until `seconds`), played by the
   game's own sound driver (`ROM_ART_RECIPES.md` section 14). `tools/nes_sound_info.py <rom> --list` says which
   numbers are short effects and which are songs; `--wav N --out x.wav` saves one to listen to. The resources block
   is `nes-sprite`'s (the body by its sha256).
3. **Conversion** (whole recipe): `rate` (22050 default, 8000 to 48000; an m4a or NES recipe 44100, 22050 or 11025), `channels` (1 default, or 2),
   `trim` and `fade` (true: silence trimmed, 5 ms fade-out). Per cue: `cut` (seconds), `gain_db` (-48 to 24), `category`, `loop`
   (`true`: the whole wave loops until stopped; `{"start": n, "end": n}`: that region in sample frames at `rate`,
   after `cut`, loops after one play of the part before it; stop it with `hod.stop_sound(h)`; not in a `cvhd` bank). Per
   bank: `peak` (normalise the bank so its loudest sample is this, e.g. 29000), `volume` (XACT byte, 110 default: how
   loud it is close by), `category` (7 default: enemies' sounds; 23: a playable character's voice, with cue names `VX_...`: only these follow the player's setting
   Character voices "Everywhere").
   **Who hears it:** `"heard": "near"` (a bank or a cue): it gets quieter with the distance and is silent far away, as the game's own
   attack and hurt sounds, and follows the player's camera zoom and "Play All SFX" setting. `"heard": "everywhere"`: as loud all over
   the map, for a theme, a jingle or a line said to everybody. Without the key: near, but for the music and menu categories (2-5, 17, 18).
   Tools from before 2026-12-27 refuse the key and made every `simple` bank heard everywhere.
4. **Banks:** `{"name": "VX_ENEMY_X", "to": "package:data/sound/" | "file:data/sound/", "twin": {"name":
   "VXJ_ENEMY_X", "cues": "vxj" | "same"}, "cues": [{"name": "VX_X_ROAR", "sound": "roar"}, {"name": "VX_X_GONG", "sound": "gong", "heard": "everywhere"}]}`. Cue names must
   be unique among all loaded banks (the game plays the first match), so prefix them with your mod's tag. `"layout":
   "cvhd"` writes a bank as CVHDmods' SotN ports do (one complex cue a wave, the game's distance attenuation on each
   sound; a cue may then set its own `volume`); the default `simple` is one plain cue a wave.
5. **Claim each output (format 1)**: a package's `make` with the key `"data/sound/"` (package:; the folder, as the `.xsb` and `.xwb` both must be taken) or an overlay per file (file:), output = the file name.
6. **Play them**: an enemy module names its bank; a behaviour script loads it, only in its main chunk (in a handler the call raises), with
   `hod.sound_bank("data/sound/VX_ENEMY_X.xsb", "data/sound/VX_ENEMY_X.xwb")` and plays `hod.sound("VX_X_ROAR", x, y)`.
   A script's `hod.sound_bank` loads a bank from the game's files or a `file:` overlay (`D:\data\sound\`), else, from
   the proxy after 0.7.3, from the one HoD package that holds both files (a `package:` bank, opened on the package's
   `DLCnn:` mount as an enemy module's bank is; game-checked 2026-12-05). A bank found in no package or in two is logged
   and not loaded. `hod.sound` answers true only when a loaded bank has the cue; a cue no loaded bank has is not
   played and answers false, and so is every start past 4 ms of a mod's sound calls in one frame. A bank's file name is 1-40 letters, digits and `_`. (Proxy 0.7.3 and older: a `package:` bank fails to open, `NtCreateFile FAILED:
   path='D:\data\sound\...'`, and `hod.sound` still answers true; so use `file:` for a script's bank there.)
   **Stopping a cue (proxy after 0.8.1, spec v0.45):** `ok, h = hod.sound(cue, x, y)`: `h` is a sound handle whenever
   the game played the cue (nil otherwise). `hod.stop_sound(h)` stops it at once (true: sent; false: stale, already
   ended, another mod's, of another stage, or no game call possible here; `attack` and `hurt` handlers can make all three sound calls
   with OpenHoD from 70d7d31 on and a proxy after 0.8.1; before that they did nothing there); `hod.sound_playing(h)` -> true / false, nil
   when no game call is possible (use it to restart a loop or wait for a cue's end). Any number of live handles on
   OpenHoD; in the older proxy 32 per mod (ended cues are reclaimed first; past 32 the cue plays without one). Handles go stale at stage start and end; a mod that
   fails closed has its playing cues stopped. Only this machine's cues: nothing is sent. WASM `sound_play(cue*, n, f64
   x, f64 y) -> i32` handle (0 none), `stop_sound(h) -> i32`, `sound_playing(h) -> i32` (-1 no call now).
   On OpenHoD, tools and Game-sense kits play and stop any loaded bank's cue without a mod through the game API's
   `sound.play {cue, x, y}` / `sound.stop {handle}`.

Limits: 64 sounds and 600 s in all a recipe, 8 banks, 256 cues a bank, 4 MiB per .xwb. All game sound shares one
16 MiB heap (on OpenHoD it grows by itself; elsewhere "Bigger sound and object memory" makes it larger); keep banks short (22050 Hz mono is about 43 KB a second). The
600 s also hold for all cues together (a sound used by two cues counts twice). Our Nathan, CotM enemy, Shield Rod
and Familiars banks are this kind's data (`tools/hodlib/rom_art/nathan_bank.json`, `cotm_voices.json`,
`shield_rod_bank.json`, `familiar_bank.json`): copy their shape.

### 7.6 Pull item icons from a disc, ROM or disk image: `rom-icon`

Spec: `docs/research/ROM_ART_RECIPES.md` section 9. `{"kind": "rom-icon", "output": "icon00_sub.dds", "params":
{"rom": "SLUS_00067", "sheet": "sub", "icons": [{"cell": 81, "relic": 18}, {"cell": 90, "icon": 120, "palette": 5}]}}`:
each icon goes into a free cell of one base icon sheet (`item`, `sub`: 0-127; `weapon`: 0-255; `armor`: 0-383). The output is the
game's own `data/gimmick/icon/icon00_<sheet>.dds`, changed; claim it with an overlay (no `new`, `expect_sha256` of
the game's sheet). It stacks like `item-icon-art`: a cell that already holds that exact icon is left alone, a taken
cell is refused. Up to 8 icons. In a format 2 mod leave `sheet` and `cell` out: each icon becomes a 16x16 `.png` that an item's `icon`
names (2A.6). An item draws the cell its row's icon word names (souls: the sub sheet). What an icon
names goes by `rom`:

| `rom` | icon keys besides `cell` | capability; resources |
| --- | --- | --- |
| `SLUS_00067` (SotN USA disc) | `relic` (0-29: the icon and palette SotN draws that relic with), or `icon` (0-618) and `palette` (0-511): any of its 16x16 item icons | `sotn-convert`; a required `ps1-disc` source accepting volume id `SLUS_00067` that takes `DRA.BIN` |
| `AAME` (Circle of the Moon USA ROM) | `parts`, `tiles`, `tiles_size`, `palette`, optional `tile_base` (0-1023), `lz77`: one OAM frame (the part records from `parts` to the first that ends a frame, at most 16) drawn from 4-bit tiles in the 16-colour palette; ROM offsets as numbers or `"0x..."`. At most 16x16, centred | `cotm-convert`; a `gba-rom` source accepting game code `AAME` that takes the whole ROM (`{"offset": 0, "size": 8388608}`), as `rom-sprite` |
| `ACHE`, `ACHJ`, `A2CE`, `A2CP`, `A2CJ`, `BXKE-ACH`, `BXKE-A2C`, `BXKP-ACH`, `BXKP-A2C` (Harmony of Dissonance, Aria of Sorrow, the Double Pack's two; `ACHE` also runs on `ACHP`) | `pages` (1-8 icon page offsets), `palettes` (the item palette list), `icon` (an item's icon byte less 1), `palette` (its palette byte; Aria's less 4) | `hodis-convert` / `aos-convert`; a `gba-rom` source taking the whole ROM, as for `AAME`. Offsets per release: `ROM_ART_RECIPES.md` 13.5 |
| `NES-CV1-USA`, `NES-CV2-USA`, `NES-CV3-USA` (the NES games) | `frame` and the `nes-sprite` source keys (`chr`, `palettes`, `table`, `cpu`, `layout`, or inline `frames`): one metasprite, at most 16x16, centred. CV1's dagger: frame 80 of the `items` preset (`tools/nes_sprite_info.py --preset items --icons 80:100 --recipe x.json`) | `cv1-convert` / `cv2-convert` / `cv3-convert`; an `nes-rom` source accepting the game code by the body's `sha256`, taking the whole body |
| `PC98-RUSTY` (Rusty's PC-98 disk) | `tbl` (a `.TBL`), `rgb` (a `.RGB`), `frame`, optional `dat` (default: the `.TBL`'s name as `.DAT`), `crop` `[x0, x1]` (the columns kept), `size` `[w, h]` (nearest-neighbour, as Pillow's, at most 16x16). Centred | `pc98-convert`; a `pc98-hdi` source accepting game code `PC98-RUSTY` that takes the files named |
| `RKS-STEAM`, `RKSF-STEAM` (an installed Rosenkreuzstilette or Freudenstachel, Steam) | `file` (a `.bmp` path into the game's archives), `rect` `[x, y, w, h]`, optional `size` `[w, h]` (nearest-neighbour, at most 16x16; needed when the rect is bigger). Black is transparent; centred | `rks-convert`; a `dxlib-game` source taking the file. Example: `examples/script_features/rks_icons` |
| `LUNANIGHTS-STEAM`, `GESTALT-STEAM`, `LAMULANA2-STEAM` (an installed Touhou Luna Nights, Gestalt: Steam & Cinder or La-Mulana 2, Steam) | `file` (a frames path, as `pc-frames`), optional `frame` (0), `rect` `[x, y, w, h]` in the frame, `size` `[w, h]` (nearest-neighbour, at most 16x16; needed when the picture is bigger). Alpha under 128 is transparent; centred | `pcgame-convert`; a `pc-game` source taking the frames path. Examples: `examples/script_features/pc_icons`, `lamulana2_icons` (La-Mulana 2's Leather Whip: `LaMulana2_Data/resources.assets/textures/icons_itemmenu`, `rect` `[1, 1, 32, 32]`, `size` `[16, 16]`) |
| `CSPLUS-STEAM`, `LAMULANA-STEAM` (an installed Cave Story+ or La-Mulana, Steam) | `file` (a `.png` path in the game's folder), `rect` `[x, y, w, h]`, optional `size` `[w, h]` (nearest-neighbour, at most 16x16; needed when the rect is bigger). Alpha below 128 is transparent; centred | `csplus-convert` / `lamulana-convert`; a `png-game` source taking the file. Example: `examples/script_features/csplus_lamulana_icons` (the Polar Star, `data/Graphic/Classic/data/ArmsImage.0.png` `[32, 0, 16, 16]`; the Leather Whip, `data/graphics/00/00item.png` `[362, 86, 28, 28]` size `[16, 16]`) |
| `COTM-STEAM`, `COTM2-STEAM` (an installed Bloodstained: Curse of the Moon or Curse of the Moon 2, Steam) | `file` (a sprite bank, the game's name for it), `frame`, optional `crop` `[x, y, w, h]` (of the drawn frame) and `size` `[w, h]` (nearest-neighbour, at most 16x16; needed when the frame or crop is bigger); centred | `inti-convert`; an `inti-game` source taking the bank. Example: `examples/script_features/cotm_icons` (the heart, `IconWeapon00.osb` frame 30; a portrait's top, `Win/IconFace00.osb` frame 4 crop `[0, 2, 16, 16]`) |
| `GGDP-STEAM`, `GGSD-STEAM` (an installed Grim Guardians: Demon Purge or Gal Guardians: Servants of the Dark, Steam) | as `COTM-STEAM`; `file` the game's logical name (`CgAssets/OBJ/Eff/ItemCmm/ItemCmm.osb`: hearts, coins, money bags) | `inti-convert`; an `inti-game` source taking the bank |
| `ACVE`, `ACVJ` (Dawn of Sorrow), `ACBE`, `ACBJ` (Portrait of Ruin), `YR9E`, `YR9J`, `YR9K` (Order of Ecclesia; USA, Japan, Korea) | `pages` (the item pages, ROM files in order: DoS `sc/f_item0.dat`-`2`, PoR and OoE `sc/f_item00.dat`-`05`), `palettes` (the item palette list's RAM address), `code` (`"arm9"` or the overlay holding it), `icon` (64 a page), `palette`: an item row's icon word is icon \| palette << 8 (DoS) or << 11 (PoR, OoE). 16x16, the whole cell. Each release's pages, list and code: `ROM_ART_RECIPES.md` 9.4 (OoE USA: list `0x020D177C` in the arm9; the Potion is icon 16, palette 6) | `dos-convert` / `por-convert` / `ooe-convert`; an `nds-rom` source taking the pages and the code: `{offset 0, size 512}` and `ftc/arm9.bin`, or `ftc/arm9_overlay_table.bin` and `ftc/overlay9_<n>` (as `ds-sprite`) |
| `OOS-J2ME` (Castlevania: Order of Shadows, J2ME `.jar`) | `file` (a picture's resource number: `"40"` the 8x8 item icons) and one of `frame` (as the game cuts it; take `metainfo.bin` too) or `rect` `[x, y, w, h]`; optional `size` (nearest-neighbour, at most 16x16); centred | `oos-convert`; a `j2me-jar` source taking the files. Example: `examples/script_features/oos_icons` (format 2: item icon frame 3, no cell) |

Nathan's card (all 20 DSS cards share it): `{"cell": 80, "parts": "0x454140", "tiles": "0x4548A4", "tiles_size":
7104, "tile_base": 768, "palette": "0x453EC0"}`. Rusty's sub-weapon pickups: `PAGE2.TBL` frames 9 (Chappy), 8
(Hourglass), 6 (Mind Slasher), 7 (Shadow Dance) with `"rgb": "BG1.RGB", "crop": [6, 26], "size": [16, 15]`. The
Familiars' card icon is this kind's data (`tools/hodlib/rom_art/sotn_card_icon.json`). Each accept entry still pins the release by sha256 as section 8 says (a `pc98-hdi` one by its `files`, as
`examples/script_features/pc98_rusty_art`); `tiles_size` is needed even with `lz77`.

`item-icon-art` (format 1: a mod's own 16x16 PNGs) takes up to 8 drawings too: `files` `item_icon.png`, `item_icon2.png` ...
`item_icon8.png` in order, with cells `cell`, `cell2` ... `cell8`, every cell different. One mod may have several
overlays of `item-icon-art`, `rom-icon` or `sotn-card-icon` on the same sheet: each runs on the sheet as the one
before it left it, so give each the `expect_sha256` of that sheet (`hodtools build-hashes` fills them). Any other
resource recipe still makes a file only once per mod.

**Icons that move (the icon merge):** give an icon an id (`rom-icon`: `"id"` in the icon's object; `item-icon-art`:
`"id"`, `"id2"` ... `"id8"` next to `cell` ... `cell8`; 1-40 of `a-z 0-9 - _`, one id per icon of the mod, at most 64)
and its cell becomes a preference: when another mod (or the game) already has a different drawing there, the loader
puts the icon in the next free cell after it on that sheet (skipping the cells the recipe names for its other icons).
The mod's rows then name it as `{"icon": "<id>"}` instead of a number: in an `item_slots` item's `set` value
(`[52, "u16", {"icon": "boots"}]`, the icon word) and in table-edit recipes' params (`table-row`, `def-field`, ...).
Each start puts the cell the icon got there; the mod is checked and tested with the cell it names. The icon overlay
goes above the overlays that name its icons. An icon without an id keeps the old rule (a taken cell is refused).

```json
{"id": "boots-icon", "target": "data/gimmick/icon/icon00_item.dds", "expect_sha256": "...", "sha256": "...",
 "build": {"kind": "item-icon-art", "output": "icon00_item.dds",
           "params": {"files": {"item_icon.png": "files/boots.png"}, "sheet": "item", "cell": 120, "id": "boots"}}}
```

### 7.6b A picture of the PC-98 disk as a portrait: `rom-picture`

`{"kind": "rom-picture", "params": {"rom": "PC98-RUSTY", "file": "VS6_01.MAG", "crop": [0, 0, 176, 165], "clear": [[0, 0]],
"size": [704, 792]}}` makes `portrait.png` from a `.MAG` picture on the player's own Rusty disk (capability `pc98-convert`; the
`resources` block takes the file by `path`). Name the recipe in a character's `menu_art`: `{"art": "<id>"}`, with `hud_icon`,
`menu_like` and `menu_boxes` as for a portrait the mod carries. `crop`: `[left, top, right, bottom]` in the picture's pixels
(left out: the whole). `clear`: up to 16 points in the uncropped picture; the area of one colour around each becomes transparent.
`size`: the finished size, nearest neighbour (left out: as it is; the PC-98's pixels are 1.2 times taller than wide).
Example: `tools/modloader/dana/rusty/hodmod.json`.

### 7.7 Port a SotN weapon's sprite: `rom-weapon`

Spec: `docs/research/ROM_ART_RECIPES.md` section 11. `{"kind": "rom-weapon", "output": "P_ARSW1B.OPD", "params":
{"rom": "SLUS_00067", "slot": 7, "animations": "0x8017AC28", "count": 1, "template": "opd/weapon/ar/P_ARSW04.OPD",
"palette": "C_ARSW03.COL", "page_header": "opd/weapon/ar/T_ARSW03.CSR", "sprite_id": 27, "package": 2}}` makes
`P_ARSW<id>.OPD` and its page(s) `T_ARSW<id>.CSR` / `T_ARSW<id>B.CSR` (new files: one overlay with `new` each) from
a BIN/WEAPON0.BIN slot (`slot` 0-63: its frames, hitboxes and animation records at `animations`, `count` of them, 1-8), shaped like
the game sprite `template`, drawn with the template's palette (`palette`, optional: the name the template must have for it).
`page_header` is the game `.csr` whose header the pages take, `sprite_id` 1-255 (the `<id>` in the names, in hex). They go into `dlc:NN/data/opd/weapon/ar/` of the official
package `package` whose weapon table holds your weapon's row, or into the base folder without it. Capability
`sotn-convert`; resources: a required `ps1-disc` source accepting `SLUS_00067` that takes `BIN/WEAPON0.BIN`. The
Shield Rod's sprite is this kind's data (`tools/hodlib/rom_art/shield_rod_sprite.json`).
In a format 2 mod it is an `art` entry: `slot` stays (it is the disc's own), and `sprite_id`, `package` and `output` are left out; the
weapon names it with `"art": {"art": "<id>"}`.

### 7.8 Find art and sounds to use: the Mod Loader's Art & Sounds page

The Mod Loader's **Art & Sounds** page (`/artbrowser`) lists what the `rom-sprite`, `rom-sound` and `rom-icon` readers
can take from the player's own copies: add a ROM, disc, disk image, installed game or collection, pick its game, browse
sprites (frames, palettes, animations), sounds (played) and icons, edit the reader spec, then **Make snippet**. The
snippet is a ready **format 1** fragment: `needs`, a `resources` block for that copy (files pinned by sha256) and either a package
`make` entry (sprites, sound banks) or an overlay (icons, with its hashes when the game's files are set up). Copy it
into a format 1 `hodmod.json`, or **Add to draft** to merge it into a mod open on the HoD Mods page (an existing source for the
same game is reused; a format 2 draft gets `art` entries). Pasted into a format 2 mod by hand it is refused: take only its `resources` and the
recipe's `kind` and `params`, without `sheet` and `cell`. Previews are made in memory; nothing is saved. Spec: `docs/research/ROM_ART_RECIPES.md` section 20.

## 8. resources (the player's own copy of another game)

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

| Item | Rules |
| --- | --- |
| limits | 1 to 4 sources, up to 8 accept entries per source, 1 to 4096 files, 8 check files per accept entry, 64 MB a file, 256 MB in all |
| source `id` | `^[a-z0-9][a-z0-9-]{0,19}$`; `label` ≤80, `hint` ≤300 |
| source `kind` | `ps1-disc` (.iso, .bin, .cue, .chd), `nds-rom` (.nds), `gba-rom` (.gba), `nes-rom` (.nes); `pc98-hdi` (.hdi, .nhd: a PC-98 hard-disk image's first FAT12/16 partition); a `.zip` holding one is read too; `dxlib-game` (.exe: a DxLib game's program in its install folder, never a zip; paths go on into its `.dat` archives: Rosenkreuzstilette, Freudenstachel); `png-game` (.exe: the program of a game whose art is plain files, in its install folder, never a zip: Cave Story+, La-Mulana); `pc-game` (.exe: a GameMaker or Unity 2021.3 or 2017.2 game's program in its install folder, never a zip; paths go on into `data.win` or a `.assets` file and give frames or sounds: Touhou Luna Nights, Gestalt, La-Mulana 2); `inti-game` (.exe: Bloodstained: Curse of the Moon's `COTM.exe` or the `game.exe` of Curse of the Moon 2, Grim Guardians: Demon Purge or Gal Guardians: Servants of the Dark, in its install folder, never a zip; paths are the names the game asks for); `j2me-jar` (.jar: a Java phone game, Castlevania: Order of Shadows, or a .zip holding its .jar files; paths are resource numbers `"36"` and `metainfo.bin`) |
| `required` | default true; an optional source may be named in overlay conditions |
| `accept` | the dumps you accept: a disc by `volume_id` + its `files` hashes; an NDS ROM by `game_code` + `files` or whole `sha256`; a GBA ROM by `game_code` + whole `sha256`; an NES ROM by `game_code` (`NES-CV1-USA`, `NES-CV2-USA`, `NES-CV3-USA`) + the `sha256` of its body (without the iNES header); a PC-98 disk by its `files` hashes alone (no game code on the disk: its `game_code` is the name recipes use, `PC98-RUSTY`), with an optional `folder`, the release's game folder that every path of that variant is under (Rusty: `RUSTY` on the Japanese disk, the root on the English one), or `"*"`: each file is found by its name anywhere on the disk (the copy with the right sha256); unknown keys are refused in a PC-98 disk's or game folder's entries; a DxLib game's folder (`dxlib-game`) by its `files` hashes alone too (the program's, `rks.exe`; `game_code` `RKS-STEAM` or `RKSF-STEAM`), with no `folder`; a `png-game` folder the same way (`game_code` `CSPLUS-STEAM` or `LAMULANA-STEAM`; the examples check the page they take, as paths have no `+`); an `inti-game` folder the same way (`game_code` `COTM-STEAM`, `COTM2-STEAM`, `GGDP-STEAM` or `GGSD-STEAM`); a GameMaker or Unity game's folder (`pc-game`) the same (`touhou_luna_nights.exe`, Gestalt's `GameAssembly.dll`, La-Mulana 2's `LaMulana2_Data/Managed/Assembly-CSharp.dll`; `LUNANIGHTS-STEAM`, `GESTALT-STEAM`, `LAMULANA2-STEAM`); a J2ME `.jar` (`j2me-jar`) by `game_code` `OOS-J2ME` + `files` (`metainfo.bin`'s sha256: the same in both v1.0.8 builds). Every variant has at least one file taken from it |
| file `name` | `raw/<folder>/<path>` (`<folder>` lower case: `[a-z0-9][a-z0-9_.-]{0,40}`), at most 6 more parts (no part starting/ending with a dot, no Windows device names) |
| file `get` | `{"path": ...}` inside the dump, or `{"offset", "size"}` (a ROM range; GBA and NES: ranges only; a disc, PC-98 disk or game folder: paths only) |
| file `sha256` | one value, or `{variant id: sha256}` |
| file `size` | optional; counts toward the 256 MB limit |
| accept `id` | distinct, `^[a-z0-9][a-z0-9-]{0,19}$` (default `v<k>`) |
| variants | every `accept` entry needs at least one file taken from it (a `sha256` map that names its id, or a single `sha256`): "no file is taken from its variant" |
| other keys | unknown top-level keys of the block are refused (unknown keys inside sources, files and a disc's, ROM's or `.jar`'s accept entries are ignored) |
| `make` | absent or `[]` (converters are resource recipes, 7.3) |

The player picks their dump in the mod's settings (the gear); files go to
`<loader data>/hodmods/<mod id>-RESOURCES-<12 hex of the block's hash>/` and are deleted only with the mod. Until then
the mod's status is **needs-files**. Taken files are never part of a mod list's set code, and the mod never carries
them.

**On a phone** only a copy that is one file can be picked (`gba-rom`, `nds-rom`, `nes-rom`, `ps1-disc`, `pc98-hdi`, `j2me-jar`): no installed PC game
and no Steam collection (10.8). Chapters with imported enemies, tiles or a far background of another game, and soundtrack packs made from a ROM, ask for
such a file there too, and one kept copy serves all of them.

**Steam collections:** for a `gba-rom`, `nes-rom` or `nds-rom` source the player may pick the `game.exe` of Konami's
Castlevania Advance, Anniversary or Dominus Collection; the loader reads the games it holds (never writing there) and
takes the first one an accept entry takes. A collection's GBA or NES copy is a patched ROM: accept it by its own whole
`sha256` in an entry beside the cartridge's (the cartridge's recipes run on it where it keeps their offsets); a
Dominus game is the USA cartridge's NitroFS files (accept it by `files` checks the two share) and a palette range is
found by its `sha256`; its code (`ftc/`) is not there. `rom-sound` reads the Advance copies' songs and the Dominus Collection's own `sound_data.sdat` at the cartridge's path (accept it by its `sha256`). Values and limits: `ROM_ART_RECIPES.md` section 19.

## 9. packages (standalone content, installed like chapters)

**This section is format 1.** A new mod for OpenHoD has no packages, slots or seats: write its enemies, shots and characters in
format 2 (2A.6 `enemies`, `shots`, `characters`; 2A.5 is a whole character mod).

```json
"packages": [{"id": "my-items", "uuid": "<identity.py --mint>", "title": "My items", "built_package": 19, "max_package": 63,
              "add": {"data/opd/weapon/ar/T_ARSW1B.CSR": "res:raw/sotn/T_ARSW1B.CSR"},
              "make": {"data/item/weaponset_dlc19.dat": {"kind": "table-row", "params": {"...": "..."}}}}]
```

| Key | Rule |
| --- | --- |
| (count) | 1 to 4 packages; only the keys `id`, `uuid` (2.3), `title`, `built_package`, `max_package`, `add`, `make`, `player_module`, `seat_names` |
| `id` | `^[a-z0-9][a-z0-9-]{0,39}$`, unique in the mod |
| `title` | 1 to 60 characters (default: the id) |
| `built_package` | required, 1-63: the number your files are named for (`textres19_en.txrc`, `weaponset_dlc19.dat`) |
| `max_package` | 1-63 (default 63): the highest number the loader may give it. 63 means no limit of its own: an OpenHoD build with `wide-text-banks` then goes up to 99, with `chapters-any` up to 255 |
| own files | `files/packages/<id>/data/...` in the zip (not `000info/`: the loader writes it) |
| `add` | up to 256 `{"path in package": "res:<a resources file name>"}` (needs the resources block, name declared there) |
| `make` | up to 64 (shot modules without a slot, 9.0b, are not counted) `{"path": {"kind", "params"}}`: `table-row` (new, not append), `text-bank`, `def-clone`, or a package resource kind |
| `make` with `take` | `{"path": {"kind", "params", "take": "<output file name>"}}` (a package resource kind, a file path): one output of that run at this path, e.g. a host character's `data/opd/player/chost/p_body.opd` taking `p_nathan.opd`; with `seat_names` it goes to the seat's name. The same kind and params as another package's entry is one run; a run this package only takes from leaves its other files to that package. An entry whose path is a folder takes a folder of the run: `"data/opd/player/chost/": {..., "take": "data/opd/player/nathan/"}` |
| `player_module` | built-in only (Nathan) |
| `seat_names` | `true`: a host character's package (9.1) carries its body art and voice banks at the host's placeholder names, `data/opd/player/chost/p_body.opd`, `data/sound/VX_CH.xsb`/`.xwb`, `data/sound/VXJ_CH.xsb`/`.xwb` (on Soma's and Yoko's host the folder is `ch`, not `chost`; Axe Armor's and Fuma's have no voice banks), and they are installed at the seat's names (`chost13/p_ch13.opd`, `VX_CH13.xsb`), the names the host build patches into the seat's clone. Every other file in the placeholder's folder (the body's pages and palette) moves to the seat's folder under its own name. An OpenHoD build with `char-modules` uses names made from the character's UUID instead of the seat. Needs one `def-clone` from a host in the package; at least one placeholder file. Take the voices from `host-voice-bank`, which names the cues: Simon's frame plays `VX_CH<seat>_DAM`, the others `VX_C<seat>_...` with the player's number put in (`VX_C131_ATK1`), so a bank named for Simon is silent on them |

Rules: a numbered file name must carry `built_package`'s number (any other number is refused); the loader picks the
package number and renames numbered files (`package`, `textres`, `*_dlc`, `icon`,
`EnemyParam`, `bgm`, `enemy` names) to it; **contents never carry the number**. No chapter files (`data/stage/`,
`data/arc/stage`, `data/map/`: chapters are `.hodchapter` files) and no `data/enemy/custom_enemies.json`. At least one
`data/` file; two packages of one mod can't carry the same path. A make recipe reading an official DLC file must be
`table-row` or `def-clone` with `from_sha256`, and the mod then needs that DLC installed.

**A mod with packages can't have overlays, groups or features, and can't need memory-patch, code-patch,
file-overlay, sprite-edit, table-edit or any feature.** Packages are for content that works on an unpatched game
(music, items with their text). Allowed beside them: `behaviour` scripts and engine kinds (section 10), and `item_slots` in a mod with an
`enemy_kit`. The one exception is a mod whose package brings a player character, on a character host (9.1, any mod) or with a
`player_module` (built-in, Nathan): it may also have overlays and features, never groups.

### 9.0 `enemy_kit` (enemies a level can place, made on the player's PC)
A top-level block (needs `packages`; `hodlib/cotmkit.py` reads it): `{"package": "<id of one of the mod's packages>",
"recipes": [{"kind", "params"}], "enemies": {"DLL_xxxxx": {"title", "desc", "boss", "template", "slot", "stats",
"voice", "kit_shots"}}, "shots": {"dllshotXxx": "0x87..."}, "items": [{"type", "index", "name": {lang: text}}],
"templates": [2, 4]}`. `recipes` are resource recipe kinds with files for the kit (`module-clone` for an enemy template
puts `<name>.dll` there; art and sound kinds put sprites, `portrait.png` and voice banks); `slot` and the `shots`
slots are clone slots (1 MB steps, 0x86000000-0x87F00000 or 0x89F00000-0x8BE00000, none twice); `template` is a `DLL_` template
(`DLL_FCbat`, `DLL_Region`); `kit_shots` name entries of `shots`; `templates` are the official DLC numbers the clones are
made from (the mod needs them installed). The Mod Loader writes the kit to `work/mod_enemies/<mod id>/` (the editor's
mod enemies, `items` for its chest pickers) and builds every module's host library on the PC. A mod you add may
have an `enemy_kit` too: its recipes are `module-clone` only, its art and sounds are files the mod carries, named in
`"files": {"<enemy>/portrait.png" | "<enemy>/sprites/<DLL_folder>/<file>" | "<enemy>/sound/VX[J]_ENEMY_<NAME>.xsb|xwb":
"files/..."}` (the `.opd`, `.png` and sound files), and its enemies' names and clone slots must not be any other
kit's or the CotM modules' (the later mod is refused). Levels name its enemies by the mod's and the enemy's UUID, a
chapter that places them says so in `needs_mods` (`"added": true`, format 11) and Start refuses it while that mod is
off or not added. `shots` (shot, soul or spell modules) may be an added mod's too, through the HoD proxy's shot pool
(`hodshotmodules 3` and `hodshotpool N` in the proxy; without them the mod says to update the tools): each is a
`module-clone` make entry of a shot template (`dllshotRegionHuman`, `dllshotSoulFCzombi`) in the package `enemy_kit.package`
names (`"dll/shot/<name>.dll": {"kind": "module-clone", ...}`), listed in `enemy_kit.shots` at the slot it clones at, named
`dllshot` + 1-13 letters or digits (not 5 letters: those are made-from-scratch enemies' shots; not an official module's), and
the pool holds as many shot modules of all mods as the proxy's mark says (`hodshotpool 64`; 32 before). A package that brings a shot module any other way is refused.

**On OpenHoD an `enemy_kit` needs no slot at all** (9.0b): leave out `slot`, list `shots` as names, and the mod's enemies and shots have
no address, no count and no clash with another mod's names. Everything above about slots, the pool and the 16-per-kit limit is the older
form, which keeps working unchanged (installs of the older PC build, Dana's `cotm-enemies`). One mod is all one form or all the other.

### 9.0a How to: new enemies from a mod you add, placed in the Level Editor

Any `.hodmod` a player adds in the Mod Loader can bring enemies that the Level Editor lists and levels can place. Each
enemy is a **clone of a game enemy module** (the Bat `DLL_FCbat` or Legion `DLL_Region`, from the player's own DLC),
made on the player's PC, with the mod's own name, stats, Compendium text and picture, and art either copied from
the template (Bat clones only) or carried by the mod. Optional Lua or WASM behaviour (10.3 `behaviour`, `enemies` with
no `slot`) can run beside or instead of the template's own code; it needs a game with the behaviour
engine (OpenHoD has it built in, the older PC build through the HoD proxy), so a mod whose enemies only run the template's code leaves `behaviour` out of `needs` and the manifest. The mod carries no compiled code, nothing is
written into the game install, the HoD proxy has nothing mod-specific for it, and base-game enemies are never changed.
Worked example: `examples/mod_enemies/` (the "Mist Bat", OpenHoD only; `make_example.py` packs and checks it, and
`tools/hodlib/test_example_mod_enemies.py` follows it from the Mod Loader to a chapter offline). Since its version 3 the example is
**format 2** (an `enemies` entry, 2A.6; no package or slot): start a new OpenHoD mod from it. The format 1 manifest below is its version 2,
kept here to show format 1. **No shared file carries an enemy's host DLL**, whatever the game: a `.hodmod`, `.hodchapter`, share pack or
`.hodenemy` holds what the enemy is, and a game that needs a DLL has it built on each player's PC. DLLs in level and enemy files of
older tools are ignored, and a file with a Windows or Linux program anywhere else in it is refused. The same goes for Xbox code (an
XEX, whatever its file name): a `.hodmod` that holds one is refused. An enemy made from scratch in the Enemy Maker travels as pictures,
data and its Lua script, in levels and in format 2 mods (`"body": "own"`, 2A.6), and needs a build with `script-enemies`. A copy of a DLC enemy needs nothing built on a build with
`dlc-copies`, only the official DLC; on an older one it doesn't run: update OpenHoD. "New form" below is format 1 without slots (9.0b), "older form" is format 1 with a `slot`; both have been checked in the game.

**File layout of the .hodmod (zip):**

```
hodmod.json
files/kit/portrait.png                     the Compendium picture (needed; any size, fitted to 384x272)
files/kit/<sheet>.opd/.csr/.col ...        only if the enemy has art of its own (else "art": "template", Bat only)
files/kit/VX_ENEMY_<NAME>.xsb/.xwb         only if it has a voice bank of its own
files/behaviour/main.lua (or .wasm)        optional behaviour script
files/packages/<package id>/data/...       at least one data/ file in the kit's package
```

**Manifest (format 1, trimmed from the example's version 2):**

```json
{
 "format": "hodmod", "format_version": 1, "id": "example-mod-enemies", "uuid": "<identity.py --mint>",
 "version": 2, "title": "Example: a mod's own enemy (Mist Bat)", "author": "...", "online": "safe",
 "needs": ["packages", "behaviour"], "needs_features": ["enemy-by-module"], "touches": [], "groups": [],
 "builds": [{"name": "harmonyrecomp-v0.6.0", "family": "harmonyrecomp", "tested": false}],
 "packages": [{"id": "kit", "title": "Example mod enemies", "built_package": 10, "max_package": 63,
               "uuid": "<a uuid>", "make": {}}],
 "enemy_kit": {
  "package": "kit",
  "recipes": [{"kind": "module-clone", "params": {
    "template": "DLL_FCbat", "name": "DLL_ExBat", "what": "Mist Bat", "art": "template",
    "strings": {"sprite": "data/enemy/{name}/p_FCbat.opd", "common_sprite": "data/enemy/{name}/p_none.opd",
                "module_name": "{name}"}}}],
  "enemies": {"DLL_ExBat": {"title": "Mist Bat", "desc": "A bat that lives in the castle's\nlower mists.",
                            "boss": false, "template": "DLL_FCbat", "voice": null,
                            "stats": {"hp": 24, "attack": 6, "defense": 0, "points": 12}, "kit_shots": []}},
  "shots": [], "items": [], "templates": [4],
  "files": {"DLL_ExBat/portrait.png": "files/kit/portrait.png"}},
 "behaviour": {"api": 1, "families": ["harmonyrecomp"],
               "scripts": [{"id": "main", "lua": "files/behaviour/main.lua"}],
               "enemies": [{"id": "mistbat", "module": "DLL_ExBat", "think": "beside", "base": "bat"}]}
}
```

**The fields (each enemy needs one `enemies` entry and one `module-clone` recipe with the same name and
template; the rows marked "older form" are for a mod that gives `slot`s):**

| Field | Rule |
|---|---|
| `enemies` key | the enemy's name. New form: the mod's own, 1-40 letters, digits, `-` or `_` (`DLL_ExBat` is fine), unique in the mod only; another mod may use the same. Levels name the enemy by the mod's UUID and this name, so keep both. Older form: the module name, `DLL_` + exactly 5 letters or digits, unique across every mod's kit and the CotM modules, in any letter case |
| `template` | `DLL_FCbat` (DLC 04) or `DLL_Region` (DLC 02). `templates` lists DLC numbers the player needs; for a mod you add the Mod Loader also adds each recipe template's DLC itself |
| `slot` | new form: none (any `slot`, also `"auto"`, is refused). Older form: the clone's guest address: `0x86000000`-`0x87500000` or `0x89F00000`-`0x8BE00000` in 1 MB steps (`0x87600000`-`0x87F00000` are the CotM enemies' own, `moduleclone.RESERVED_SLOTS`; slots 32-63 from `0x89F00000` need a proxy from 2026-12-08 on), none twice in the mod, and not one another mod's kit uses (the later mod is refused). The Enemy Maker never gives a new clone a kit's slot |
| `stats` | `hp` (needed, 1-999999), `attack` (0-9999), `defense` (0-999), `points` (0-999999), `common`, `rare`, `soul` (game item numbers), `common_chance`, `rare_chance`, `soul_chance` (0-1000), `resist` (11 numbers -100..100). A value out of range passes Add but leaves the enemy "not ready" in the editor |
| `title`, `desc`, `boss` | name (the editor and game use the first 40 characters), Compendium text (the first 120; `\n` breaks lines), whether it is a boss (one boss per stage). A `title` over 60 characters or with a line break, or a `desc` over 200, is refused |
| `voice`, `kit_shots` | null, or a full bank name `ENEMY_<NAME>` (`<NAME>` at most 24 capitals, digits and `_`; its `sound/VX_ENEMY_<NAME>.xsb` and `.xwb` in `files`; `VXJ_` optional); names from `shots` |
| recipe `art` | `"template"` (Bat clones only): the Bat's sheets are copied from the player's DLC into the kit, and `strings.sprite` must then be exactly `data/enemy/{name}/p_FCbat.opd`. Without it (always for Legion clones) carry the sheets in `files` as `"<enemy>/sprites/<enemy>/<file>"` (a folder named like the enemy is needed) |
| recipe `strings` | the paths inside the clone: `sprite` names the enemy's sheet in `data/enemy/{name}/`, `common_sprite` (Bat clones only) a name of your own (new form: `data/enemy/{name}/p_none.opd`); a new string may not be longer than the template's own. New form: `{name}` is the module's file name on each PC, which the Mod Loader picks (the mod's own name when it is `DLL_` + 5 letters and free, else one made from the UUID) and keeps, so write `{name}` and never the literal name in `strings` and in the `files` paths (`"<enemy>/sprites/{name}/<file>"`) |
| `files` | `{"<enemy>/portrait.png" (needed) \| "<enemy>/sprites/<DLL_folder>/<file>" \| "<enemy>/sound/VX[J]_ENEMY_<NAME>.xsb\|xwb": "files/..."}`, ≤400 (new form: no limit, and the sprite folder is `{name}`) |

**What happens:** when the mod is turned on, the Mod Loader makes the kit in `work/mod_enemies/<mod id>/<enemy>/`
(module clone, sprites, portrait) and builds the clone's host library on that PC. The Level Editor's enemy palette
then lists the enemy under "From game mods", tagged "added game mod"; picking it adds a custom enemy to the level, which
may override the stats. A saved level names it by the mod's UUID and the enemy's UUID (`levelrefs.enemy_uuid`, made
from the mod's UUID and the module name), so renaming the mod's id later does not break levels, but changing the mod's
`uuid` or an enemy's module name does. A built `.hodchapter` (format 11) carries only that reference and
says it needs the mod (`needs_mods`, `"added": true`); the clone, its art and host library are made on each player's
PC from the kit, never shipped in the chapter.

**When the mod is off or missing:** the level still opens in the editor (its custom enemy is kept). While the mod is
turned off the palette shows its enemy as not ready, and the level check warns. Without the mod, the enemy leaves the
palette, and building or exporting a level that places it is refused ("... comes from the game mod <title>, which
this PC's Mod Loader does not have: add its .hodmod in Game mods and turn it on ..."). The Mod Loader's Start
refuses a chapter that needs a mod which is off or not added, and names it. An enemy that is only in the level's list
and not placed does not block a build.

**What a mod must carry so the Level Editor lists its enemies:** an `enemy_kit` block in `hodmod.json` whose
`enemies` names each enemy (module name as key, with `title`, `boss` and, in the older form, `slot`). Nothing else is read for the list:
enemies that only exist after a build step of the author's own, or only in `behaviour.enemies`, or in another file or
layout (a native mod's `mod.json`, say) are not listed and can't be placed. From the moment the mod is added, each
enemy it names is in the palette by its `title` (tagged "game mod" or "added game mod"); until the Mod Loader has made its kit on that
PC (the mod turned on, its files read from the player's games, its build done) it is greyed out and says so ("... needs
the game mod <title> made on this PC: turn it on in the Mod Loader's Game mods ..."). If the mod can't be turned on, the
Mod Loader's Game mods says why. Keep each enemy's module name and the mod's `uuid` across versions: levels name an
enemy by them, and an update that renames or drops one leaves levels placing it refused at build.

**Updates of mods the tools used to ship, in format 1 (Dana's old `cotm-enemies` and the other CVHDmods ports; for tools without
the five of 11.2):** an added `.hodmod` with
the shipped mod's `id` and `uuid` and a higher `version` keeps the tools' own mods' rules for that mod (the CotM art
recipes, the reserved CotM slots and module names), as long as it uses no power the last version the tools shipped
lacked (`shippedmods.FORMER`); its enemies are listed and placed as above, and a level needs it by id. A copy with a
new power is an ordinary added mod: the Mod Loader then refuses what only the tools' own mods may do, and its enemies
are named by UUID. Example check: `tools/hodlib/test_thirdparty_enemy_mods.py`.

**Limits (older form):** 16 enemies and 16 shot modules per kit, except on an OpenHoD build with growing tables (9.0b, "No counts"); added mods use `module-clone` recipes only (no other
resource recipe kinds); templates are the Bat and Legion only (no base-game enemy can be a kit template); a level may
have at most 10 custom enemies, 5 of them made from one kit enemy (on OpenHoD 99, and with `enemy-runs` any number of one); shot modules go through
the HoD proxy's shot pool (above).

### 9.0b Enemies and shots without a slot (OpenHoD only)

On an OpenHoD build a mod's enemies and shots need no address slot. The module is built once to run at any address, the game gives it
free memory when it loads, and the behaviour engine finds the mod's enemy by the module's file. This is checked in the game
(`C-fork-enemy-by-module`): two mods with the same enemy and shot names, shots by name, an older mod with a slot beside them, and two game
copies online. Not checked: two PCs on which the Mod Loader picked different file names for the same enemy.

A mod is all in one form: **no `slot` anywhere** (`enemy_kit.recipes[].params`, `enemy_kit.enemies.*`, `behaviour.enemies[]`,
`behaviour.shots[]`; `enemy_kit.shots` is a list of names), or slots everywhere as before. A mix is refused with a message that names both
places. For a new mod format 2 is simpler (2A.6 `enemies` and `shots`; `hodtools new enemy <id>` makes one, worked example
`examples/mod_enemies`): it has the same enemies and shots without a package, recipes or feature names to write.

- **`needs_features`:** `["enemy-by-module"]`, and `"shots-by-name"` too when `behaviour.shots` names the mod's own shots. The Mod Loader
  asks the game first: another game, or an OpenHoD build without them, refuses the mod and says so.
- **Names** are the mod's own: a kit name (enemy, shot, `module-clone` `name`) is 1-40 ASCII letters, digits, `-` or `_`, not a Windows device
  name (`con`, `nul`, ...) or a template's name, each once in the mod (also ignoring letter case; an enemy and a shot can't share one). A
  behaviour `id`, which `{shot = "ball"}` and `preload_shots` use, is stricter: lower-case letters, digits and `-`, 1-40. Two mods may use the same enemy and shot names; each gets its own module file on every PC, picked there and kept. Levels
  name an enemy by the mod's UUID and the name (a placed enemy has its own UUID in the level), so a mod that only drops `slot` and keeps
  its names keeps its levels and saves. A level that was installed before with an old fixed copy of such an enemy says to install the
  level again; installing a level with such an enemy into a game without `enemy-by-module` is refused.
- **Shots.** A shot module is a `module-clone` make entry of the kit's package as before (`"dll/shot/<name>.dll"`), listed by name in
  `enemy_kit.shots`; its shot number is inside the module as -1 and the game finds it by its file. `behaviour.shots` entries and
  `behaviour.enemies[].preload_shots` name them: `{"shot": "<id>"}`. A block with own shots is **`"api": 2`** (a format 1 block may say that
  only for this), and then needs `script-values`, which the tools add. In Lua: `{shot = "ball"}` (a behaviour shot id) in `hod.enemy_shot`, `hod.spawn_shot` and `hod.preload_shot`; it raises when
  the mod has no such shot, and when the game doesn't have the shot now (its module isn't loaded). A shot without a number
  (this form) can be spawned by `hod.spawn_shot` only as a category 11 shot; name a spell's or soul's shot by its item, `{item = ...}`
  (a shot by name in the older slot form has no such rule). There is no `hod.shot` in Lua. In WebAssembly the import `shot(ptr, len) -> i32`
  gives the shot's value for a name, 0 when the name is unknown or the game doesn't have the shot now (never nil); the value goes in
  `enemy_shot`'s `id`, `spawn_shot`'s `kind` or `preload_shot`'s `category` (the other argument is ignored), and those calls then answer
  0 (`preload_shot`: -1) instead of raising when the game doesn't have the shot. The game's own shots keep their numbers (0-0xFFFF).
- **A learnable spell, soul or glyph with such a shot:** the shot's recipe says `"set": {"category": "spell"}` (without a slot the
  category is a kind's name: `soul`, `subweapon`, `darkmagic`, `glyph`, `spirit`, `beast` or `spell`; a number is refused), the behaviour
  block has a shot line for it, and the mod's item names it: `"shot": {"type": 8, "module": "<mod uuid>", "line": "<shot line id>"}`
  (`type` is the kind's number, 8 for a spell; `line` may be left out when the mod has one shot line).
- **No counts:** the 16 enemies and shots a mod, 48 in all, 4 preloads an enemy, 16 recipes, 400 kit files and the 4,096-byte
  `behaviour.txt` do not apply. They are older engines' numbers, and so are 4 sound banks a mod and 16 of all mods (`assets.sounds`, a format 2
  mod's `sounds`): an OpenHoD build whose stamp lists `enemy-by-module` has none of them, for mods with slots too. Any mod past one reads and
  packs; on an older build or another game the Mod Loader keeps it off and says which number it passes. What is left: 32 field lines an enemy (any number with `script-tables-any`), 16 preloaded shots a stage (`hod.preload_shot`; none with `mod-lists-grow`), and the
  level's own rules (99 custom enemies on OpenHoD, any number of one kind with `enemy-runs`; 10 and 5 without).
- **Online:** nothing to do. Module names and paths are in no chapter, save or set code.
- The older form keeps working until `T-recomp-fork-drop-hardcoded-mods` (a mod with a `slot` is refused after that). Dana's
  `cotm-enemies` stays on its ten slots.

### 9.0c The script of an enemy made from scratch (OpenHoD, builds with `script-enemies`)

An enemy made from scratch thinks with one script of its own. It stands in its `.hodenemy`, or beside it in the mod (`script`, 2A.6). It is not a mod script: it
has states and `me:` calls, and none of the `hod.on(...)` events of section 10.3.

- **All calls, names and limits:** `docs/research/ENEMY_LUA_CALLS.md`. It is made from the engine's own table: take no call from memory that is not in it.
- **A guide in small steps, with finished scripts:** the Enemy Maker's AI page, **Guide** (`tools/editor/static/enemy_guide.html`).
- **Calls that need something in the enemy's data** (`own` in the `.hodenemy`, 2A.6), and a newer build than `script-enemies`; the tools refuse the
  enemy on an older one:
  `me:shoot_later` one of its own shots, 0 to 60 seconds (`enemy-shot-fall`); `me:let_go`, `me:let_go_alive` a row of `lets_go` (`enemy-lets-go`);
  `me:part_move` and the other
  `me:part_...` calls and `me:parts_left` a row of `parts` (`enemy-parts`).

**A whole script:**

```lua
local enemy = hod.enemy("snort")          -- first of all; any name; once in the file
enemy.first = "walk"                      -- the state it begins with; needed with two states or more
enemy.values = {angry = false}            -- its own values and what they start as: numbers, true / false, texts

enemy.states.walk = {
  on_enter = function(me)                 -- once, when the state begins
    me:play("walk")
  end,
  each_frame = function(me)               -- then in every frame, 60 a second
    me:patrol(40)
    if me:distance("player") < 80 then
      return "bite"                       -- goes to that state; it begins in the next frame
    end
  end,
}

enemy.states.bite = function(me)          -- a state that is one function: from its top in every frame, unless a me:wait holds it
  me:stop()
  me:face("player")
  me:attack("bite")
  me:wait(0.6)                            -- goes on here 0.6 s later
  me.angry = true                         -- a dot: a value of its own. A colon: a call
  return "walk"
end
```

An enemy that a level hangs in the air stays there when its first state says `me:gravity(false)` at once: at the top of its `on_enter` (or of its one function), before any
`if`, loop, `return` or `me:wait`. Otherwise it starts on the floor: the game puts it on one up to 256 px under it, or about 100 px lower when there is none.
The tools read this from the Lua text when the level is installed, and it needs a build with `enemy-hangs`; an older one takes the enemy, but starts
it on the floor. (Its own check in the game is still owed.) With a
`.wasm` script the Lua in the `.hodenemy` decides.

**Rules that are easy to get wrong**

| Rule | Why |
| --- | --- |
| Speeds are pixels a second, not pixels a frame | the old AI language had pixels a frame |
| `me:play` and `me:attack` once, in `on_enter` or before a `me:wait` | started in every frame, an animation shows only its first picture |
| `me:shoot`, `me:sound` and `me:effect` behind `me:every(seconds)`, a `me:wait` or in `on_enter` | one enemy may make only so many; the rest is left out |
| One `me:every` in a line | its timer belongs to the line |
| `me:velocity(x, y)` with a downward `y` in every frame, to press down on a floor | one that stands on a floor loses a downward speed said in an earlier frame |
| Keep values in `me.<name>`, never in a `local` at the top of the file | such a local is shared by all enemies of the kind |
| Give `me:shoot` and `me:shoot_later` a `speed` | left out it is 0: the shot stays where it starts, unless its `gravity` or `chase` moves it |
| `x` and `y` of `me:shoot` replace the shot's own `at`, both of them | with only one given the other is 0. In `me:let_go` one left out stays as in `at` |
| A shot starts at most 512 px from its enemy, ahead and below | farther away `me:shoot` makes none and answers false |
| No `me` kept outside its state | a call on another enemy than the one that thinks is such a mistake: it stops the script |
| Each frame of the `.hodenemy` has a box 0 | it is the body: hit there, hurting there |
| Only the animations, shots and sounds the `.hodenemy` has, or shots and sounds of the game | the check refuses other names. Animation names are in small letters, every other sign is `_` |
| `me:own_attack`, `me:own_state`, `me:form`, `me:follow_path` do nothing here, and `me:setting` is a mistake that stops the script | they are for copies of the game's enemies |

**Checking:** `hodtools enemy-script check FILE.lua` lists the mistakes it can see in the script alone, each with its line. It doesn't know the
enemy's own names: a wrong
name of an animation, a shot, a sound, a part or an enemy to let go is found by `hodtools check` on the mod, or in the Enemy Maker.
`hodtools enemy-script run FILE.lua --seconds 10`
runs it in the preview's room and prints where the enemy is and what it does, but only a script without such names: it stops at the first one
(`me:play("walk")`). For
the others use the preview in the Enemy Maker. In the game a mistake that shows only while the script runs switches the script
off until the game is started again: all enemies of that kind die as if beaten, also those that come later. The log names the state and the line.
A state that works too long in one frame (200,000 Lua instructions or 20 ms: a loop without a `me:wait`) is stopped, and starts over in the next
frame; when that happens in 10 frames
within 10 seconds, the script is switched off in the same way. A script's text has at most 200,000 characters.

**Edges:** `me:ledge_ahead()` is true, and `me:patrol` turns, where the floor ends or goes down by one block (16 px) or more; half a block and
slopes are no ledge. For an enemy that should walk down such steps use `me:walk_forward`, or leave `me:ledge_ahead()` out of the question.

**`limits`** raises what one enemy may make (`2A.6`). Without it: 3 shots a frame and 8 a second; 2 sounds and voices a frame and 8 a second, the same
for effects; 8 attack boxes a frame and 480 in 60 frames.

**WebAssembly:** `script` may be a `.wasm` instead (at most 4 MB). It imports the same calls from the module `hod` as `me_<call>`; the tools check it
when the mod is packed. Lua is
easier to get right. It has to export `think(me i32, dt f64)`, which the game calls in every frame; `start(me i32)` and `gone(me i32)` are optional.
`me` is a small number for each
enemy, and a later enemy gets it again; the calls don't take it, they mean the enemy that thinks. Numbers are f64 (one left out: NaN), yes / no is
i32, a name or text is two i32, where it
stands and its length (left out: length 0); the options of `me:shoot` follow as numbers in their order (speed, angle, x, y). There is no `me_wait`:
keep a state number with
`me_set_state(n i32)` and `me_state() -> i32`, and a timer with `me_every(timer i32, seconds f64) -> i32`. A module that is stopped for working too
long is switched off at once.

**Online:** one player's PC decides which state an enemy goes into, and the others follow. Its values (`me.angry = true`: numbers, true and
false, texts) go with it at each new state. A table in `me.<name>`, a script's own local variables and a WebAssembly module's memory stay on
each PC: decide from the enemy's values, not from those.

**Not yet:**
- **Copies of the game's enemies** (`copy_of`) don't take such a script. They have the `script` object of 2A.6.

### 9.1 `characters` (new player characters, seated at ids 12-15)

**Write a new character in format 2** (2A.5, 2A.6 `characters`): no seat, package or weapon index, and the Mod Loader makes its record,
weapon and pictures. The entry, `packages`, equipment and reference parts below are format 1; the templates, borrowed moves, mechanics,
remote mirror and hurt reactions are the same in both.

**The head in the HUD is the mod's to say, in both formats; nothing looks for it in the portrait.** Format 2: the required key `hud_icon` (2A.6).
Format 1: the package's `character-menu-art` recipe (7.3), whose `crops` must have `face`, the box of the head in the portrait, or
whose `files` has a `hud.png`, a square picture of the head (then `crops` has no `face`). Don't leave the recipe out: adding a format 1 mod without it is not refused.

**On an OpenHoD build with `char-modules` there are no seats:** any number of new characters are on together, `seat` is ignored, and
nothing below about seats, the roster or the bench applies. Only two characters whose UUIDs start with the same 8 digits can't be on
together. Say what a character may equip with `equips`; `table-bits` overlays that open rows by its seat bit are left out there.
What a player without the character sees online (Axe Armor in its place) is in 2.2.

```json
"characters": [{"uuid": "<identity.py --mint>", "name": "Nathan Graves", "seat": 13, "package": "nathan",
                "def": "data/player/player_test12.def"}]
```

A new player character takes one of the game ids **12, 13, 14, 15** (16 is the base game's hidden Axe Armor). The Mod
Loader hands them out at every start by character UUID, the same way on every PC with the same character mods on
(`tools/hodlib/charseats.py`): in UUID order each takes its preferred
`seat` when it is free, else the lowest free one (no character is pinned after 0.7.1: the compiled Nathan's pin to 12
was dropped, so four new characters fit). A mod is seated whole or not at all; one that doesn't fit is incompatible
this start ("all character seats (12-15) are in use by ...: turn one off"), never dropped silently.

**The roster (more than four):** with a HoD proxy that has the roster (mark `hodroster 1`),
a mod that gets no seat is **benched** instead, when each of its characters is on a character host (9.1 host
characters) whose template a seated character has, up to 15 bench characters. They get parking ids 17-31 in UUID
order; on the character-select screen the proxy swaps a bench character onto a seat holding its template. Its package
is built for the first such seat (its record at the parking id, module name `Test<seat>`; menu art NN = parking id
- 1; its `seat_names` files at bench names, `chostb17/...`, which the proxy serves under the seat's names while it holds
any seat of its template; its body pages and palette get names of their own, `b17` + name, renamed inside the
.opd too; the files a seat swaps are zero-padded to one size). A reference to a benched character gives `"id"` the
parking id, `"index"` id - 1, `"base"` the first seat's
base and `"bit"` the bits of every seat of its template. Its behaviour scripts load at the parking id (`character <name>
<17-31> <template>` in behaviour.txt) with no player until it is swapped onto a seat. Its save rows live in its mod's `character_rows.bin` and
reach the game through `roster.txt`; the proxy's `characters.json` brings them back. A character with its own module
can't be benched.
**Online (proxy after 0.7.3):** a swap (RB on the character-select screen) is sent to the room: each PC that has that
character on its bench shows it on that seat too, unless its own player is on that seat; a PC without the character
shows a room member on that seat as **Axe Armor** (the game's own stand-in for a DLC character a PC lacks). A seat
another room member is on can't be swapped; late joiners get the current swaps; two swaps of one seat at once settle on
one character everywhere. Each PC keeps its own save progress per character; at most four new characters in a room
(one per seat). A mod can't assume every room member has its character: never send script net messages that only a PC
with the character can answer.

| Key | Rule |
| --- | --- |
| (count) | at most 4 host characters a mod, any number on OpenHoD with `mod-lists-grow` (an added mod's characters are all on hosts); only the keys below. The mod has a top-level `uuid` and needs `packages` |
| `uuid` | required: the character's identity (its own UUID, unique in the mod, not the mod's or a package's) |
| `name` | display text, at most 80 characters |
| `seat` | optional: the preferred id, 12-15 |
| `pin` | built-in mods only, and only the pin `charseats.PINS` gives that UUID (none after 0.7.1) |
| `package` | required: the id of one of the mod's packages |
| `def` | required: a `make` path of that package whose recipe is `def-clone` (the character's record); one character each |
| `hidden` | OpenHoD only: `true` keeps it off Character Select |
| `equips` | OpenHoD only: what it may equip, `{"like": "<official character uuid>", "items": ["<item uuid>"], "kinds": ["weapon", ...]}`, each key optional: an item is allowed when the `like` character may equip it, or it is in `items` (at most 4096), or its kind is in `kinds`. `{}` allows nothing but its own host weapon |
| `weapon_sprites` | OpenHoD only: `{"like": "<official character uuid>"}`: weapons draw as in that character's hands |

On an added mod, a `pin` or the UUID of a built-in character (`charseats.BUILTIN`: the retired compiled Nathan's)
makes the mod incompatible. Two mods with one
character UUID: neither is on until one is off.

**Host characters (spec v0.23).** A new character a
mod makes runs on a built-in **character host**: a clone of an official player module (one of the 12 templates below; a DLC character's
needs that DLC on the player's PC, else the mod can't be on: "needs Simon's DLC (package 15) for its character host")
built per seat on the player's PC, with all of the character's own logic in the mod's behaviour scripts (10.3). The mod
carries data and scripts only: its `characters` entry, a package with the character's record (a `def-clone` with
`"from": {"host": "simon"}`, section 7), its art and voice (`seat_names`), menu art and text, and a `behaviour` block
whose `characters` names the character with `"host"`:

```json
"characters": [{"uuid": "<character uuid>", "name": "Ninja", "seat": 13, "package": "ninja",
                "def": "data/player/player_test13.def"}],
"packages": [{"id": "ninja", "uuid": "...", "built_package": 17, "seat_names": true,
              "make": {"data/player/player_test13.def": {"kind": "def-clone",
                       "params": {"from": {"host": "simon"}, "seat": 13, "fields": {"hp": 400}}}}}],
"behaviour": {"api": 1, "scripts": [{"id": "ninja", "lua": "files/behaviour/ninja.lua"}],
              "data": {"motions": "files/behaviour/ninja_motions.json"},
              "assets": {"sounds": [{"id": "voice", "bank": "data/sound/VX_CH13.xsb"}]}, "families": ["harmonyrecomp"],
              "characters": {"ninja": {"character": "<character uuid>", "host": "simon", "scripts": ["ninja"],
                                       "motions": "motions", "voice_bank": "voice", "native_off": ["subweapon"],
                                       "move": {"walk_speed": 1.1, "air_jumps_max": 1}}}}
```

The zip also holds the files the placeholders name (`files/packages/ninja/data/opd/player/chost/p_body.opd`, `VX_CH.xsb` / `.xwb`), or `make` makes
them: with none of them leave `seat_names` out, else the mod is refused.

Rules: the host entry names one of the mod's **own** characters (no `tested`); that character's `def` is a def-clone
from the same template, and a def-clone from a host belongs to a host entry. A host character is placed in a seat like
any other (above); the package's `seat` is the one it was made with, and the Mod Loader makes the package again for the seat the
start gives it. **A mod that doesn't come with the tools may have
characters only on a host**: an added mod whose character has no host entry is incompatible ("its character X has no
character host").

**A host character's equipment.** The game drops every item whose row mask lacks the
character's bit, and no game row has the seat bits, so without these a host character has no weapon and can't attack.
Its package makes its own weapon table, a `table-row` from the host `{"from": {"host": "simon"}, "seat": n, "first":
<weapon index>}` (one row: the template's starting weapon with the seat's bit as its mask and the template
character's sprite ids in the seat's slot, text at index 0 of the package's own bank; `first` is no official
(0-144) or pinned (145, 146) index: 147-499), plus a `text-bank` per language with the weapon's name and description at
index 0 of groups 0 and 1; the def-clone's `fields` name it (`weapon`, Soma also `equip_1`: item 0x33 + `first`).
The mod's overlays add the character's bit (`"set": {"character": "<uuid>", "as": "bit"}`) with `table-bits` to every
table the template character's bit opens (Simon: armour and sub-weapons; Soma: armour and souls; a DLC's table with
`enabled_if` `dlc.NN=installed`). The template's `equipment` block lists all of it; `tools/charhost/equipment.py`
writes the entries (`package_make`, `def_fields`, `bits_overlays`). Both follow the start's seat. A host character's
mod may carry these overlays (the packages exception, as a player module's), never groups; an added mod may too.
On Soma's weapon tables (base + DLC 3/4/7, the template's bits entries with `"sprites": true`) the `table-bits`
overlay also has `"copy": {"from": 84, "base": 84, "index": {"character": "<uuid>", "as": "index"}}`: each opened row's
Soma sprite ids (+0x54) go into the seat's slot too, so every Soma weapon works for the seat. **Two mods that
are on may not make the same weapon index** (a host package's `first`, or any old-style `table-row` table of the
same kind): the lower one in the loader's order is incompatible, naming the other ("its weapon index N ... is also
X's"); choose another `first`. Named motions: a host's free motion ids are its template's motions table `"free"`
(Simon 43, Soma 45), so `{"<name>": {"anim": n}}` entries take the next of them.

**The templates** (`tools/charhost/templates/<name>.json`; `"host"` and `{"from": {"host": ...}}` take the name):
`simon` (DLC 15), `soma`, `charlotte`, `shanoa` (base game), `maria` (DLC 12) and **`julius` (DLC 11, 2026-12-02)**.
Each needs its character's files on the player's PC. What each gives:

| Template | Script slots | Free motion ids | `native_off` groups |
| --- | --- | --- | --- |
| `simon` | 37-52 (16) | 43 | `subweapon`, `weapon_y`, `whip`, `action_53` |
| `soma` | 40-52 (13) | 45 | `guardian` (guardian souls, RB; list it when RB is yours, a mechanic of another character on RB does so by itself; outside OpenHoD always off), `bullet`, `weapon_y`, `weapon_x`, `action_53` |
| `charlotte` | 40-52 (13) | 64 | `spell`, `spell_charge`, `weapon_y`, `weapon_x`, `action_53` |
| `shanoa` | 39-52 (14) | 50 | `glyphs`, `magnes`, `weapon_y`, `weapon_x`, `action_53` |
| `maria` | 37, 40-52 (14) | 38 | `subweapon`, `beast`, `weapon_y`, `weapon_x`, `action_53` |

The others are below. `move` is the same on every template: `walk_speed`, `jump_velocity`, `gravity_scale` (each 0.25 to 3.0, 1 is the
template's own) and `air_jumps_max` (0 to 3).

`julius` keeps Julius's own whip code native: the up and
diagonal whips (by the stick, for a weapon of class 17: his copied Vampire Killer row), the whip hold (state 39), the
Magnes swing (40/41) and his two command specials (37/38); script states take slots 42-52 (11); free motion ids 45;
`native_off` groups `subweapon`, `weapon_y`, `whip`, `whip_alt` (the 0x100 button, which also whips for him) and
`action_53`.
**`jonathan`** (base game, 2026-12-02) keeps Jonathan's own code native: the whip (motion 187, no stick direction) and
the whip hold (state 43, by the stick), his sub-weapons (0x80), four command specials (37-40) and an MP skill on the
0x100 button (41 ground, 42 air); script states take slots 44-52 (9); free motion ids 29; `native_off` groups
`subweapon`, `weapon_y`, `whip`, `mp_skill` (0x100) and `action_53`. His whip art is `wp/p_wp75.opd` under its own
name.
**`richter`** (DLC 13, 2026-12-02) keeps Richter's own code native: the whip (motion 187, no stick direction) and the
whip hold (state 42), his sub-weapons (0x80), two command specials (37, 41), the item crash (38, the 0x100 button with
MP), an air move on the backdash button (39) and a move from state 10 on jump (40); script states take slots 43-52 (10);
free motion ids 32; `native_off` groups `subweapon`, `weapon_y`, `whip`, `item_crash` (0x100), `backdash` (0x200: the
ground backdash and the air move) and `action_53`. His whip art is `wp/p_wp74.opd`; his body's .opd names its pages in
capitals.
**`yoko`** (DLC 14, 2026-12-02) keeps Yoko's own code native: the staff (X: motion 73/74/75, drawn in her body art,
so her weapon row has no sprite ids and the package no weapon art) and her spells (0x80 plus a direction, the
sub-weapon path: states 23/25, motion 239/222/223 by the spell); her equipment bits open the guard rows and her three
spells in `spiritset`. Script states take slots 37-52 (16, the most), on a copy of state 10; free motion ids 25;
`native_off` groups `spell` (0x80), `weapon_y`, `weapon_x` and `action_53`. No commands (ctrl+528 bit 1 is off, as
Shanoa's). Her body name's room is 32 bytes, so her per-seat names are Soma's `ch<seat>/p_ch<seat>`.
**`alucard`** (base game, 2026-12-02) keeps Alucard's own code native: weapon swings from X and Y (either hand), the
shield guard (a shield held on X/Y, ctrl+528 bit 0x100), dark magic (0x80 plus a direction, the soul path), the mist
(state 37/38, the 0x100 button with MP; no bat or wolf exists in his module) and the command moves (state 39); script
states take slots 40-52 (13); free motion ids 43; `native_off` groups `spells` (0x80), `weapon_y`, `weapon_x`, `mist`
(0x100), `shield_guard` (clears ctrl+528 0x100 after init), `command_moves` (39 -> 1) and `action_53`. A script must
never `set_state` out of 37/38 (the mist's hurt lock stays on): turn `mist` off when scripts take states over. His
equipment bits open the guard rows and `darkmagicset`, not his weapon rows. His sword art is `ar/P_ARSW00.OPD`,
published in the package as `wp/p_wp00.opd` with `T_ARSW01.CSR` / `C_ARSW01.COL` (the art schema takes `ar/`).
**`axearmor`** (base game, 2026-12-02: Axe Armor, the hidden id 16) keeps his own code native: X/Y swings (motion 73)
and his axe throw on the sub-weapon path (0x80 plus a direction: states 23/25, motion 239/240). He has no voice (no
voice patches; the voice cue's stock answer already is silent) and no equipment (no `equipment` block: his def starts
him with nothing and no table row has his bit), so a mod brings its own rows. Script states take slots 37-52 (16): his
init fills them with stock filler objects (vtable 0x2B88), whose vtable the engine points at the seat's copy (Simon's
slot-37 path for all 16). Free motion ids 56; `native_off` groups `subweapon` (0x80), `weapon_y`, `weapon_x` and
`action_53`; no commands.
**`fuma`** (Getsu Fuma, DLC 16, 2026-12-02; the name follows his module `dllFuma`) keeps Getsu's own code native: the
sword (X: motion 73/74/75) and the wave it fires once per swing, and his three sub-weapons (0x80, DLC 16 rows 17-19);
his module is built on Simon's code. The wave is keyed to his sword's weapon index 144: three `imm16` patches
(`own_weapon_*`, `package_weapon_index`, as Shanoa's) put the host character's own weapon index there, so the
package's copy of the sword keeps it, and a `word` patch (`wave_request`) makes the swing's shot request name 144
itself, the id DLC 16's wave shot is found by; a second (`wave_level`) starts ctrl+752, the wave's level, at 0 (the
game sets it only for Getsu himself). The wave's size (0-2) is picked from the character's three sub-weapon levels,
which the game reads only for Getsu's id; a proxy after 0.7.3 gives those two checks Getsu's id for a `fuma` host, so
the host's wave grows from its own levels as Getsu's does (older proxies: always the first size). Script states take slots 37-52 (16), on a copy of state 20; 54 free motion ids;
`native_off` groups `subweapon`, `weapon_y`, `weapon_x` and `action_53`. No commands (no command table: a `host:fuma`
entry's `commands` is refused) and no voice (his module names no bank). His sword art is DLC 16's `wp/p_wpad.opd`.

**Remote mirror (`mirror = true`, `hod.mirror`, `hod.mirrored`; Behaviour API v0.59, proxy after 0.8.1; checked in the
game with two copies online).** By default a script state on another machine's copy of your character runs only `display(p, a, b)`,
once. With `hod.state{..., mirror = true}` (WASM: `"mirror": true` in `hod_state`'s options) the copy also runs the
state's `update(p, dt)` every frame and its `exit(p, next)` once, as replays (`hod.is_replay()` true, display's rules:
draw, sound and read; the owner-only calls on p answer false, store writes and `hod.mirror` are refused; guard your own
side effects such as `hod.net.send` with `hod.is_replay()`). The game still syncs the state, position, facing and HP;
hits only count on the attacker's machine. To send numbers PAMA doesn't carry, the owner calls `hod.mirror(p, a [, b])`
(0-255 each; true kept) in a mirror state: they go out on the state record (8 a second per character, latest value
wins). `hod.mirrored(p)` -> a, b | nil reads them on any machine (the owner's own, or the last record on a copy); they
start empty at each enter (enter's return values fill them). WASM `mirror(p, a, b) -> i32`, `mirrored(p, out*) -> i32`
(1 and two i32). With `net-values-any` (OpenHoD) both are values of any kind, as `hod.net.send` takes them (section "hod.net.send"), and
so are enter's two return values and what `display` gets; they go out as often as they change while the game's packets have room. WASM
`mirror_num(p, f64, f64)`, `mirrored_num(p, f64 out[2])`, and `arg_type(1)`, `arg_type(2)` (`arg_num`, `arg_str`) in `display`.
**Per-frame stream (v0.68; checked in the game with two copies online: `"stream"` on OpenHoD, `"buttons"` on the HoD proxy only):**
`mirror = "stream"` or `mirror = "buttons"` (WASM the same
strings) is a mirror state that also sends one record every frame. In a `"stream"` state the owner calls
`hod.stream(p, v)` (0-65535; true kept; nothing goes before the first call, then the latest value every frame); in a
`"buttons"` state the word is the owner's held buttons. The copy takes one record per update, in order (late or
duplicate records dropped, a lost one keeps the last word, a burst catches up), and `hod.streamed(p)` reads it on any
machine: v | nil for `"stream"`, held, pressed, released | nil for `"buttons"`. In a `"buttons"` state the copy also runs
your mod's `input` handlers as replays (`hod.is_replay()` true, their answers dropped) before its update, so input-
driven logic can follow the owner. WASM `stream(p, v) -> i32`, `streamed(p, out*) -> i32` (0 none, 1 + out[0], 2 +
out[0..2]). With `net-values-any` (OpenHoD) `hod.stream` takes any value but nil; one that stays the same goes over once. Keep a value that
changes every frame small. WASM `stream_num(p, f64)`, `streamed_num(p, f64* out)`.

**Borrowed moves (`borrow`, Behaviour API v0.31, proxy after 0.7.3; `BEHAVIOUR_API_SPEC.md` v0.31).** A host entry may run another player module's own native state (Simon's whip,
Charlotte's book, Axe Armor's axe, Yoko's staff) in one of its script slots:
`"borrow": [{"name": "whip", "from": "simon", "state": 23, "fields": {"0x260": 0}, "attack": 0}]`.
`name` is a script-state id (not also in `states`); `hod.set_state(p, "whip")` enters it. `from` a template name or its
character id; `state` 1-53, one the donor's own module has (the refusal lists them). `fields` (more than 8 needs `script-tables-any`): ctrl words
written at each enter, the host's put back on leaving (offset a
multiple of 4 from 8 up, not the state slots 0x5C-0x133 nor words 556-595). `remap` (more than 8 needs `script-tables-any`): a state id the donor's code asks for
becomes a host native state (1-53, not a script slot, one the host has: Soma, Alucard, Jonathan, Julius and Richter have no 29) or a script-state /
borrowed name. **`attack`** (0 the main hand, 1 the sub; leave
it out for a move that is no weapon attack) for the game's weapon attacks (state 23 with ctrl+0x260 = the kind): the
enter starts the game's attack record for that kind, as pressing attack does; without it the swing is cut after a few
frames and does no damage. The swing uses the host's equipped weapon. At most
8 borrows (as many as the template has script slots on a build with `char-data-grow`); borrows and script states together ≤ the
template's slot count (borrows take the last slots). Refused per
borrow, with a `behaviour: borrow: ... refused: <why>` log line (the slot goes idle, the rest of the mod runs): the
donor's DLC missing, a donor state using the ctrl tail (≥0x348: Jonathan, Julius and Richter's 23-25, Richter's 1 and
37-39) on another template, an allocator unlike the host's. The donor's module must be installed on every PC that
plays the character (Simon, Yoko: their DLC). Donor attacks read a held Down or sideways direction and turn into its
crouch or walk: bind them to Up+X or RB, not Down+Jump or forward tapped twice. The builder writes these entries
(`tools/charhost/nativemoves.py`); its motions come from the host's motion table, so map them in `motions`.

**Mechanics of other characters (`mechanics`, OpenHoD builds whose stamp lists `char-mechanics`; tested in the game,
C-charmods-mix-mechanics).** A host entry takes a whole mechanic group of another template: the states it runs, the
button that starts it, and the game's own checks for it. Any number of `{"from", "group"}`, each once (more than 8 needs `char-data-grow`); the states they borrow are at most 8:

```json
"needs_features": ["char-mechanics"],
...
"native_off": ["mp_skill"],
"borrow": [{"name": "magnes-pull", "from": "shanoa", "state": 37, "remap": {"38": "magnes-fly"}},
           {"name": "magnes-fly", "from": "shanoa", "state": 38, "remap": {"37": "magnes-pull"}}],
"mechanics": [{"from": "shanoa", "group": "magnes"}]
```

| `from`: `group` | States for `borrow` (`remap`) | Motions | What it does |
|---|---|---|---|
| `shanoa`: `magnes` | 37 (38), 38 (37) | 250, 32 | hold RB within 64 px of a magnet; it also cuts an attack (states 23-25) |
| `charlotte`: `charge` | 37, 38, 39 (37) | 258, 259, 260 | hold RB: the charge, MP while held |
| `alucard`: `mist` | 37 (38), 38 | 258, 34 | RB: mist, costs MP; RB again ends it, not where the host's own RB action is off by its button |
| `alucard`: `shield` | none | none | hold the button of the hand with a shield (weapon class 14) |
| `soma`: `guardian` | 38, 39 | 34, 233, 234 | RB: the guardian soul in equipment slot 12 |
| `maria`: `beasts` | 38 (39), 39 (38) | 234, 235 | RB: only a pose of about 0.1 s, no beast comes |
| `jonathan`: `mp_skill` | 41 (42), 42 (41) | 234, 235 | RB: only a pose of about 0.1 s, without its effect |
| `julius`: `whip_alt` | none | none | RB attacks with the weapon in slot 0 |

- Every state of the group must be in `borrow`, and the first borrow of it needs the `remap` in the table, to the names you
  gave. Borrows, the groups' included, are at most 8 on a build without `char-data-grow` and share the template's script slots with `states`. More than 4
  need `"needs_features": ["char-mechanics"]` too, groups or not: older OpenHoD builds take 4.
- Refused: a group of the host's own template, two groups on RB (all but `shield`). The groups that cast: below.
- A host with an RB action of its own must turn it off in `native_off`: `beast`, `spell_charge`, `magnes`, `whip_alt`,
  `mp_skill`, `mist`, `item_crash`. The Mod Loader doesn't check this; the Character Builder does. `guardian` and
  `whip_alt` don't work on those hosts except Shanoa: the game reads the same press that `native_off` takes away.
- `guardian` needs slot 12 free (def `permission_bits` bit 12) and the souls in the character's `equips`; `shield` the same
  for a hand. A game shield has no picture on another character.
- Format 1: `needs_features` must list `char-mechanics`, or the mod is refused (format 2: the reader adds it). An OpenHoD build without it ignores
  `mechanics` (the states are there, nothing starts them).

The Character Builder's Mechanics section writes all of this (`tools/charhost/mechanics.py`; the parts file's
`"mechanics": [{"from", "group", "anims": {"<motion id>": animation}}]`).

**Groups that cast (`mechanics`, OpenHoD builds whose stamp lists `char-casts`; tested in the game, also
online, but the sounds not by ear).** Seven groups let the character equip another
character's castable items in its skill slots (equipment words 8-11) and cast them with the skill button, the donor's
own cast code doing the pose and the shot. They take **no `borrow` entry and no script slot** and sit on no button:

```json
"needs_features": ["char-casts", "char-mechanics"],
...
"mechanics": [{"from": "soma", "group": "souls"}, {"from": "alucard", "group": "dark_magic"}],
"equips": {"like": "game:character/simon", "items": ["game:soul/gergoth", "game:darkmagic/hellfire", "..."]},
"growth": {"by": "owned", "items": ["game:darkmagic/dark-metamorphosis", "..."]}
```

| `from`: `group` | Items it casts (kind, indexes) | Motions (what for; shortest animation) | Not on |
|---|---|---|---|
| `soma`: `souls` | soul: the 60 of row types 1 and 2 | 239, 240 (all but Cave Troll, Merman; 0.25 s), 223 (those two) | |
| `shanoa`: `glyphs` | glyph 0-3, 5-7 (not Magnes) | 73, 75 | |
| `charlotte`: `spells` | spell 0-25 | 239, 240 | |
| `alucard`: `dark_magic` | darkmagic 0-4 | 8 (all but Hellfire), 239 (Hellfire; 0.4 s) | |
| `maria`: `skills` | beast 0, 1, 2, 4 (not Xuan Wu) | 239, 240 (all but Hymn), 222 (Hymn) | |
| `yoko`: `spirits` | spirit 0-2 | 239, 222 (Blue Splash), 223 (Holy Lightning) | |
| `simon`: `subweapons` | subweapon 0-19 but 10 (Wrecking Ball) | 239, 240 | `jonathan`, `julius`, `richter`, `fuma` (they throw their own) |

- `needs_features` must list `char-casts` (format 1: refused without it; format 2: the reader adds it): a build
  without the cast router casts nothing for these groups. Also refused: a group of the host's own template and the
  "Not on" hosts.
- The donor's own rules stay: in the air Charlotte refuses spells 1, 3, 17, Alucard allows only dark magic 1 and 3,
  Maria refuses Hymn. MP cost and cooldown are the item's.
- What the mod must give (the Mod Loader doesn't check it; the Character Builder does): the items in `equips`
  (castable ones only: not the Wrecking Ball, not the souls, glyph and beast of the Special and Enchanted slots, never
  martial arts); the skill slots not in `fixed_slots` (Axe Armor fixes all 15); every motion above an animation of the
  body's own in `motions` (a missing one keeps the old animation playing, which ends the cast with no shot), and for 239
  / 240 of souls and 239 of Hellfire one at least as long as the table says (else the MP is paid and nothing comes out).
- Souls, dark magic and spells grow in power with the copies owned of the `growth` list's items (any mode; one ratio for
  all of them); an empty list is full growth. The same list grows the weapon's attack, and an empty one (or `by`
  `"none"`) holds the weapon at its minimum. So don't empty it: the Builder keeps a frame's list of souls, dark magic or
  spells as it is (Soma, Alucard, Charlotte), and on the other frames lists the ones the character casts, cut at the
  record's room, by `"owned"` (a soul, dark magic or spell counts its copies 0-9 for the weapon either way).
- The casts play no voice line of the character's; Hymn and the held Hellfire play a wrong one, or none. The donor's
  module must be installed on every PC (Maria: DLC 12, Yoko: DLC 14, Simon: his DLC); an item from a DLC shoots only
  where that DLC is.
- Weapon skills and martial arts are not casts: see the next part.

The Character Builder's Mechanics section lists these under "Casts", with an animation pick per motion.

**Weapon skills and martial arts (`mechanics`, OpenHoD builds whose stamp lists `char-arts`; tested in the game, also
online, with Jonathan's Uppercut, Alucard's weapon skills and Guardian Knuckle; the other groups only offline).** The player types the move as its own
character does, and
the game's own command code starts it, takes the MP and does the damage. Each group is **one `borrow` entry and one script slot**:

```json
"needs_features": ["char-arts", "char-mechanics"],
...
"borrow": [{"name": "art-uppercut", "from": "jonathan", "state": 40}, {"name": "skills", "from": "alucard", "state": 39}],
"mechanics": [{"from": "jonathan", "group": "jonathan_uppercut"}, {"from": "alucard", "group": "alucard_skills"}]
```

| `from`: `group` | State | Typed (F / B = forward / back) | Motions |
|---|---|---|---|
| `soma`: `soma_skills` (weapon skills 0-5, 18) | 37 | D, DF, F, X or Y | 28, 133, 139, 145, 147, 157 |
| `alucard`: `alucard_skills` (6-24) | 39 | D, DF, F, X or Y | 2, 8, 13, 121, 163, 223 |
| `simon`: `simon_skills` (25) | 37 | D, DF, F, X or Y | 187 (at least 0.25 s) |
| `jonathan`: `jonathan_uppercut` (art 0) | 40 | D, U, Y | 33 |
| `jonathan`: `danger_knee` (4) | 37 | B, D, F, Y | 2, 218 |
| `jonathan`: `sonic_strike` (5) | 38 | U, B, D, F, Y | 224, 226 |
| `jonathan`: `forward_roll` (8) | 39 | F, D, B, F, Y | 217 |
| `julius`: `julius_uppercut` (0) | 38 | D, U, Y | 33 |
| `julius`: `omnia_vanitas` (7) | 37 | F, B, D, F, Y | 40 |
| `richter`: `richter_uppercut` (0) | 41 | D, U, Y | 33 |
| `maria`: `guardian_knuckle` (3) | 37 | U, B, D, F, Y | 217 |

- A weapon skill comes from the weapon in the hand pressed (its row's skill): let the character equip weapons that have one of
  the group's skills. A martial art works once the save owns it (one save for all characters) and the MP is there; put it in
  `equips` (`game:martial/...`) so the Martial Arts page lists it.
- **A martial art hits with the attack box of the body's own animation** (box 1 of the frame shown), and with nothing else but
  `sonic_strike`'s own box: with an animation that has none (the usual motion 33 of every host that can take an Uppercut is a
  plain jump) it costs its MP and hits nothing. Give its motion an animation with an attack box in `motions`; the Character
  Builder notes it. Weapon skills shoot, so they hit whatever the pose is (but Soma's skill 4, a swing).
- On the ground only. The longest input wins; of equal ones the host's own command, then an art, then a
  weapon skill.
- Refused: two arts typed the same (the three Uppercuts; `sonic_strike` and `guardian_knuckle`), an art typed like one the host keeps
  (Uppercuts on `jonathan`, `julius`, `richter`; `guardian_knuckle` on `jonathan`, `richter`; `sonic_strike` on `richter`), every martial art on `axearmor` (they hit nothing there), and format 1
  without `char-arts` in `needs_features`. A motion the body has no animation for shows another one: give each its own in `motions`.

**What the Character Builder writes (format 2, since 2026-12-16).** `charbuild.build` writes mod format 2 only: one `characters` entry
(`host`, `stats`, `start`, `growth`, `fixed_slots`, `equips`, and `move`, `native_off`, `borrow`, `mechanics` as above) with no seat,
weapon index or package number; body, voice and ROM body as `art` recipes (`host-body-art`, `host-voice-bank`, `host-voice-lines`,
`rom-sprite`); its scripts as `scripts` entries (the character's id, and `<id>-moves`). The `behaviour.characters`, `packages` and
`item_slots` keys in this section are the format 1 form. A mod saved earlier stays format 1 until the player builds its project again;
that keeps the mod's id and UUIDs. The mod id is `charparts-` plus the plain name; the character's id is the same with `character-`
in front of a name of digits only, `any` or a Windows device name. The
Builder writes `hud_icon` from the square the author drags over the head in their portrait, and doesn't build a portrait without it;
its own placeholder drawing has a known head. A character may start with or grow by an item of a format 1 or
format 2 mod, by UUID. Without `script-values` in the stamp the Mod Loader takes the mod only when its scripts mean the same in `api` 1
and 2 (`apiboth.py`); the Builder's scripts do, since each handler has the character filter.

**Your own moves as a graph and tracks (Character Builder, tools after 0.9.0).** The
Character Builder's "Make your own move" panel edits a move as a graph of nodes (each one script state, at most 12)
joined by input arrows, and each node as tracks on a seconds ruler (0.05 s grid, a node at most 10 s): `anim`, `hit`
(hit boxes, each its own strike key 1-127), `move` (velocity), `invuln`, cancel windows of the arrows leaving it, and
events (`sound`, `voice`, `reset_attack`). An arrow from the start fires on its input (a button, direction + button, or
a button held for a time) from the game's own ground or air states; an arrow from a node is a cancel, only inside its
window. A node may cost MP and have a cooldown, and ends in idle / fall or the node its end names. Nothing new reaches
the mod format: the builder compiles the model (`tools/hodlib/bhmodel.py`, `tools/hodlib/charmoves.py`) into an
ordinary move-library Lua part with script states `cm-<move>-<n>-<node>`, using only calls the behaviour API already
has (`hod.state`, `hod.play_motion`, `hod.strike`, `hod.set` velocity, `hod.get` / `hod.spend_mp`, `hod.sound`,
`hod.reset_attack`, `hod.set_state`, the hurt event's `{cancel = true}`). The saved parts keep the model as a move
entry `{"custom": {"id", "model", "layout"}, "anims": {node: animation}}`; `POST /api/charbuild/custom_check` checks
one and returns the Lua. The Enemy Maker's Timeline tab has the same graph view of its lanes (A.11b of the AI annex).

**Hurt reactions (`hurt`, `hod.hurt_rule`, `hurt_react`; proxy after 0.8.1, `BEHAVIOUR_API_SPEC.md` v0.44).** A host
character can send a hit to one of its own states in place of the native flinch or knockback (26-30), on this machine's
player; death (31) is never changed, and the native reaction's pose never shows. Declared (Lua and WASM):
`"hurt": [{"kind": [5, 6, 7], "state": "stagger"}, {"kind": "any", "from": "dash", "state": 28}, {"native": 30,
"state": "big-fall"}]` in the host entry (≤8 on a build without `char-data-grow`; `kind` the hit's hurt kind 1-13, a list, or `"any"` (1-12: 13 is no hit but a floor that some tiles set every frame, so name it yourself), or `native` the
reaction the game picked: kinds 1-2 → 26, 3-4 → 27, 5-10 → 28, 13 → 29, 11-12 → 30; optional `from` the state being
left; `state` a script state's or borrowed move's id, or a native state the character has, not death (the refusal lists them); first match wins). Lua's main
chunk may add `hod.hurt_rule{character = "<id>", kind = ..., native = ..., from = ..., state = ...}` (after load it
raises). Lua only: `hod.on("hurt_react", function(p, kind, native, from) return {state = "stagger"} end, {filter =
{character = "<id>"}})` answers before the rules (nil: the rules decide; `hod.set_state` inside it raises; a busy mod:
the rules). The old state's exit has already run; redirecting to it re-enters it (not super-armour: use `damage_rule`).
Remote copies follow the owner's state.

**Character references.** Wherever an item reference may go (recipe params, feature settings), a number may be
`{"character": "<character uuid>", "as": "id" | "bit" | "index" | "base"}`: `id` the seat (12-15), `bit`
`1 << (id - 1)` (equipment permission masks), `index` `id - 1` (save rows, menu art), `base` the seat's player-module
image base, with `"plus": n` (0 to 0x1FFFFF, `base` only) for an offset inside the module (an OpenHoD build with the
mark `hodplayermodule any` refuses `base`: it places the module itself at each load). `name` is for messages. A
reference to another mod's character gives `"tested"`: the seat it was made with. The mod's own
characters' references are checked with the seats a start with only this mod gives them; each start's check uses that
start's seats, and a reference to a character that has no seat this start (its mod off) makes the mod incompatible. On an OpenHoD build with `char-modules`
a character has no seat: `id` and `index` are refused, and `bit` gives 0 (an item that names the character that way goes into its `equips`).

## 10. Scripts, level kinds, text, phones; features and the HoD proxy

**For a new mod:** scripts are 10.3, tables for levels and menus 10.4 and 10.5, text by name 10.6, phones 10.8. OpenHoD runs all of them itself.
The rest of this opening part, 10.1 and 10.2 are about the tools' own mods and the HoD proxy of the older PC build.

`features`: a list of `{"id": <capability>, "families": ["harmonyrecomp"], "settings": {...}, "data": [...]}`; `id` is one of
`pad-message-box`, `collision-shapes`, `hidden-warp`, `nathan-dss`, `card-icon`, also in `needs`, named once; `families` required and
not empty. **Only `pad-message-box` is a feature the released proxies run.** `collision-shapes` and `hidden-warp` are old names that run
as engine kinds (10.4); `nathan-dss` and `card-icon` are in dev proxies only: for an icon in the Enchanted slot use `menu_icons` (10.4).
`settings` are numbers checked against the feature's table (key → lowest, highest,
whole only, required; for example `card-icon` needs `character`, 2-31, or a list of 1 to 5 such numbers; a feature with no settings table, such as `collision-shapes` or `pad-message-box`, refuses any `settings`; `nathan-dss` needs the `settings` object, every key in it optional). `data` is
`[{"file", "build": {kind, params, output}, "sha256"}]` for the features that read a data file (`nathan-dss`, which needs its
`nathan-dss.dat`), made by a resource recipe. Some settings are worked out by the loader, never
given: `nathan-dss` `pair_text_first`, `card-icon` `card_frame`/`card_dim_frame`.

**The HoD proxy** is `dxgi.dll` next to `harmonyrecomp.exe` (HarmonyRecomp v0.6.0; OpenHoD has none), the only native code
the tools put into a game. It runs features and serves overlay files while the game runs:

| Part | What it does | Builds that have it |
| --- | --- | --- |
| extra modules, base clones, Fast Play, Extended collision | enemies made in the Enemy Maker, collision shapes | every build |
| file redirects (`hodredirects 1`, `new-folders`) | serves overlays' files at run time (needed by `dlc:` targets, `new` files and resource-recipe overlays) | release builds from 0.5.0, and dev builds |
| feature hub | runs `pad-message-box` and the engine kinds (10.4) | release builds from 0.5.0, and dev builds |
| behaviour engine | runs mods' Lua and WebAssembly scripts (10.3) | release builds from 0.6.0, dev builds, and OpenHoD (its own copy) |

Each part runs only when the Mod Loader's Start sets its variable for that start (`HOD_FEATURES`, `HOD_FEATURE_DATA`,
`HOD_BEHAVIOUR`, `HOD_REDIRECTS`), so a game started without the loader runs stock.
OpenHoD started without HoD Tools (its exe, a shortcut, Steam, Discord's Join) sets them itself, as the last Start did, when
nothing has changed since (`hodmods\last_start.json`); a mod needs nothing for that, but after a change to a mod, a script Reload
too, the player has to press Start in the Mod Loader once. Every feature fails closed: on an
unknown build or a failed check it logs `<feature>: off (why)` in `<exe folder>\hodmods\hodproxy.log` and the game runs
unchanged. A mod that needs a part the proxy next to the game lacks is listed **incompatible**, with the reason.

**The proxy holds no mod's data** (proxy after 0.7.3). Everything a mod changes comes from its own manifest: data,
engine kinds (10.4) and scripts. The old switch `HOD_COLLSHAPES=1`, the feature `hidden-warp` and the tool mark
`hodshotmodules cotm` are gone (Enhanced Level Editor Features' half/quarter blocks and warp-mirror tags are its own
`collision_shapes` / `gimmick_tags` kinds; the level editor's Play turns that mod on for a run whose level needs it;
the loader reads `hodshotmodules 3`). Don't write a mod that relies on a switch or a mod-named feature in the proxy:
`proxyrelease.py` refuses a release proxy that holds any.

**Part of OpenHoD, never needed by a mod** (`tools/hodlib/builtinmods.py`). On an OpenHoD
build these three of the tools' mods are in no list and nobody turns them on: `pad-message-box` (the game answers the pad),
`sound-heap` (its sound and object memory and its file table grow by themselves, so no mod or level asks for a size) and
`collision-shapes` (Enhanced Level Editor Features). A fourth, `survival-arena`, is in no list from OpenHoD 1.0.0 on (10.2).
Enhanced Level Editor Features' shapes, mirror tags, time limits, music zones and the Jump and
Speed Boots go into a start by themselves when an installed level, a save or another mod that is on names them. A mod or level
may name their uuids as before (a shape `0269e513-dc78-5ec0-896b-21ec5404af07/<id>`, an item `baba0f77-e5ec-4b96-bbc5-0a0252485b81` or
`dc63a87a-cf30-4920-bee4-ded3f0825280`); old `needs_hodmods` entries are met, and so is an old mod's
`depends` on any of the three. Don't tell players to turn one on, don't depend on
`sound-heap` or `pad-message-box`, and don't copy a shape or boot into your own mod. A uuid that stands only inside a WebAssembly file isn't
seen: such a mod names it in its manifest too (a `depends` on it does).

**Several copies on one PC (Start Instance 2-6, proxy after 0.7.3).** Each instance is its own game with its own
saves, mod saves (`hod.store`, 0.8.1), settings and logs (`loader_data\instances\<n>`) and gets the same game mods as
Play, kept in its own game while it runs; Settings > Instances can copy Play's saves and mod saves to one (0.8.1). Per-copy options in `hodmods\copy.txt` (also for copies started by hand): `game_port 0`, `pad <1-4>` or `pad
4f`, `audio_device <id>`, `instance <n>`; `HOD_PAD=<n>` in the environment does the same as `pad`. A mod sees nothing of
this: `hod.key`'s pad buttons read this copy's pad (all pads without the option), so write input code for one player
per copy, never "the window in front".

**No game file is ever changed on disk** (from the release after 0.5.5). Every mod's files, a mod that only replaces
existing `data/` files too, are served by the redirects, so every mod needs a start from the Mod Loader or the level
editor's Play (on OpenHoD one such start: later ones by its exe or Steam take the same set); the Mod Loader page says so next to it. On the older PC build a mod with overlays is **incompatible** while the proxy next to
the game has no redirects. (Up to 0.5.5 "plain" mods were written into the game, with backups, and worked from Steam or
a shortcut. The loader now puts the game's own files back from those backups by itself; a file still a mod's version
with no backup is named in a banner, and mods that change it can't be on.)

**`pad-message-box`** (not on OpenHoD, which does it itself; no settings; the built-in **Gamepad on message boxes**, 2026-12-05): the game's message
boxes, which the runtime draws as its own popup (the pause menu's Exit Game "Are you sure?"), answer the pad: A the
first button (Yes), B the last (No). Buttons held when the box opens count only after they are let go. The proxy
points the runtime's `MessageBoxDialog` draw at its own (`tools/hodproxy/padbox.h`) after checking that runtime's
code; on another runtime build it logs `pad-message-box: off (why)` and the mouse still works. XInput pads only.

### 10.1 `stage_time` (built-in mods only; on OpenHoD the game does it itself)

(Format 2 says it with `"levels": {"time_limit": true}`, any mod, OpenHoD only: 2A.6 `levels`. Enhanced Level Editor Features is
format 2 since version 13.)

`"stage_time": {"families": ["harmonyrecomp"]}` (no other keys; needs the `stage-time` capability, and is refused in a mod
with `packages`). A mod with it needs no groups. It holds no bytes: while the game runs, the Mod Loader's game-mod
thread sets the stage time limit of every installed chapter that asks for one, as each of its stages starts
(`tools/hodlib/stagetime.py`). A chapter asks with `"time_limit": <seconds>` in its
`.hodchapter` manifest (whole minutes, 180 to 5940) and the mod's id in `needs_hodmods`; the loader adds the need when
the limit is there. The loader writes the limit only over the game's own 1800.0 in the stage manager, never in
Survival, and first checks the game's 1800.0 constant (`0x821DC920`). It is guest data every older PC build has, so
the check is **compatible** on any of them ("not yet tested in the game" unless `builds` marks that build
`tested`). The built-in **Enhanced Level Editor Features** mod (`collision-shapes`) is the only one; the Mod Loader
must stay open while the game runs. (Until 2026-12-06 this was its own built-in mod, **Custom time limit**, `time-limit`,
uuid `c1aecf54-...`; the built-in **Music zones**, `music-zones`, uuid `1970ea17-...`, went into the same mod as its
`music-zones` script. A chapter, pack, level or mod list that names either old id or uuid means Enhanced Level Editor
Features, with no re-save; a copy of either old `.hodmod` is left out of the list, and Add says where it went.)

### 10.2 `survival_arena` (an old block: it does nothing on OpenHoD 1.0.0; no format 2 form)

Don't write it. On OpenHoD 1.0.0 (stamp feature `survival-chapters`) the players choose Survival's chapter in the game's own menus: at
**Chapter** in Host Lobby, or under **Select a Chapter** in Preparations. The host chooses, and everybody plays that level. A mod that
still has the block loads there, a mod players add too; the Mod Loader's row says that the block does nothing any more, and the block
doesn't count when players' mods are compared online. The built-in mod **Survival arena** (`survival-arena`) is in no list there; a level
picked in it is the game's first choice once.

**How a level can be chosen in Survival:** its installed package has both `data/stage/survival_set.dat` and
`data/stage/survival_set_hard.dat`, each with at least one player start (place 6: a Survival lobby holds 6 players). The Level Editor
writes both from a level's Survival layer (Level settings). No mod and no `needs` is asked for. A guest needs the same level, as in co-op.

**Older builds:** there only the tools' own mod may have the block, which makes Survival play one installed level with a Survival layout in
place of its own stage, picked on the mod's row in the Mod Loader when there are several.

The form, still checked: `"survival_arena": {"families": ["harmonyrecomp"]}` (no other keys; needs the `survival-arena` capability, and is
refused in a mod with `packages`). It needs no groups and holds no bytes.

### 10.3 `behaviour` (scripts for the behaviour engine: OpenHoD, and the HoD proxy from 0.6.0)

Needs `behaviour`; any mod may have it. This block is format 1's: a new mod for OpenHoD writes format 2 (2A), which has `scripts`, `data`,
`bins`, `characters`, `enemies`, `shots` and `levels` at the top level and names things instead of numbering them. Spec: `docs/research/behaviour_api/BEHAVIOUR_API_SPEC.md` (§1, v0.9-v0.21 and
"Mod Loader side, 2026-11-30"); the loader's code: `tools/hodlib/behaviourmod.py`.

**The spec is the full source for the `hod.*` API.** The function table further down lists the calls a mod-maker most often
gets wrong or that are newer; for any other call, or a rule not given here, read the spec (§5, WASM names in §8.3) and the
engine headers in `tools/hodproxy/behaviour/` (`bh_api.h` registers every Lua and WASM name). **Every `hod.*` name, option table and event with its
arguments stands in one file, `hod_api.lua`** (`tools/hodlib/luals/`, in the package `docs\luals\`): a name that isn't there doesn't exist
for a mod's or a level's script (an enemy's own script has others: `ENEMY_LUA_GUIDE.md`).

**Rules every script needs:**
- `hod.on(event, fn)` only while the script loads (its top level) or in a `stage_start` handler (`draw_body` only while it loads); anywhere else it raises, and so does an event
  name that doesn't exist. Messages between PCs use `hod.net.on`.
- The events: `after_update`, `anim`, `attack`, `before_update`, `boss_defeated`, `boss_room`, `cast`, `cast_fire`, `cast_preload`, `character_off`,
  `character_spawn`, `death`, `display`, `draw_body`, `dying`, `equip`, `frame`, `gimmick`, `grab_end`, `grabbed`, `hit`, `hurt`, `hurt_react`,
  `hurtbox_touch`, `input`, `item_use`, `land`, `mastery`, `menu`, `mp_gain`, `pickup`, `remove`, `revive`, `room_changed`, `shot_think`, `spawn`,
  `stage_cleared`, `stage_end`, `stage_start`, `state_enter`, `state_exit`, `store`, `subweapon_cost`, `switched`, `think`, `throw_hit`, `throw_land`,
  `thrown`, `tick`. What each hands over is in `hod_api.lua`.
- Timers: `hod.after(seconds, fn)`, `hod.every(seconds, fn)`, `hod.cancel(id)`.
- **Also there, with their rules in `hod_api.lua`:** `hod.api` (1 or 2: the script's own version); on enemies `hod.enemy_move`, `hod.enemy_kill`, `hod.enemy_fill`,
  `hod.enemy_sprite`, `hod.enemy_boss_start`; on the mod's own shots `hod.shot_move`, `hod.shot_place`, `hod.shot_mode`, `hod.shot_keep`, `hod.shot_end`,
  `hod.shot_sprite`; on the mod's host characters `hod.grounded`, `hod.facing`, `hod.native_off`, `hod.motion_map`, `hod.mute_native_voice`,
  `hod.ceiling_push`; `hod.mod_characters()` (OpenHoD and Lua only); one mod's values for its other scripts `hod.shared.get`, `hod.shared.set`; text
  and quads over
  the game's picture `hod.overlay.ready`, `hod.overlay.quads`, `hod.overlay.text`, `hod.overlay.text_width`; for debugging `hod.debug.on`,
  `hod.debug.dump`, `hod.debug.assert`; the store `hod.store.ready`, `hod.store.keys`, `hod.store.clear`, `hod.store.size`, `hod.store.status`.
  Tables of names: `hod.elements`, `hod.item_kinds`, `hod.cast_kinds`, `hod.mp_sources`, `hod.menu_screens`.
- In `hit`, `spawn` and `net` handlers many reads of the game answer nil: remember the thing and ask in `after_update`.
- A hit waits for the answer of `hurt`, `attack`, `mastery` and `mp_gain` handlers, but not longer than 4 ms in all a frame. After that it goes on
  without the answer, and the log names the mod: keep these handlers short.
- **Work limits; past one of them the mod is turned off at once** (a time stop, below, is milder). One Lua handler or timer: 200,000 instructions;
  the load and `stage_start`: 2,000,000 each and 200 ms. All of a mod's Lua handlers in one frame: 1,000,000 for each player's own updates and
  1,000,000 for everything else (2,000,000 for a player who is the mod's own host character). Calls and draws count with their cost, and so does new
  memory. WASM: about 2,000,000 operations a handler, 4,000,000 a frame. Memory: 16 MB a mod. A Lua error turns the mod off too.
  All mods together have 2,000,000 Lua instructions a frame: past it the remaining handlers of that frame are left out, and no mod is turned off.
  So spread a big loop over several frames; `hod.debug.stats()` and `hod.debug.measure` show what a handler costs.

**A format 2 mod's scripts are `api 2` on an OpenHoD build whose stamp lists `script-values`** (the Mod Loader writes `api 2` and a
`mod_uuid` line; you write no `api` key). There an item or character is a value or a name (`hod.item("<name>")`,
`hod.character("<name>")`), never a number of this start, and item events give `function(p, e)` with `e.item`. Without the stamp the
scripts run as `api 1` only when they mean the same in both (`tools/hodlib/apiboth.py`). Format 1 mods stay `api 1`. The calls, events,
filters, whose a handler is, `hod.store` and WebAssembly: `docs/research/behaviour_api/SCRIPT_VALUES.md`.

**A format 2 skill with `copy_of` one of the game's fires that skill's shot** (subweapon, soul, darkmagic, spell, glyph, spirit, beast), with
the power, element and MP of its own row and no script, on an OpenHoD build whose stamp lists `skill-shots`. Without it, and for a
`blank` skill or a martial art on any build, nothing happens without a script; the Mod Loader says so. A script that makes the skill's
hit itself must claim the cast (`hod.claim_skill{item = "<id>", result = "handled"}`): one that only listens to `cast` gets the game's shot as
well, so the cast hits twice.

The counts in this table (scripts 16, data files 32, bins 8, rows 64, host characters 4, field lines 32, preloaded shots 4, spawn 32, motions 16,
enemies and shots 16) are those of older engines; a current OpenHoD build has none of them. The sizes in MB, 4 `store_from`, 64 `items`, 256 `characters` and 999
sprites always hold.

| Key | Rule |
| --- | --- |
| `api` | 1. (2 only in a block whose `enemies` / `shots` have no `slot`, and needed there with own `shots`: 9.0b) |
| names | script ids and the names in `data`, `bins`, `items` and `characters`: `^[a-z0-9][a-z0-9-]{0,39}$` (lower-case letters, digits and `-`; no `_`) |
| `scripts` | 1-16 `{"id", "lua" \| "wasm": "files/behaviour/..."}`, and for a wasm script an optional `"compile": "auto"` (default) or `"never"`: where the tools have `wamrc`, the Mod Loader compiles each WASM script on the player's PC at Start (the compiled tier); `"never"` keeps that script on wasm3, the interpreter (for a script that mostly calls `hod.*`, which runs a little slower compiled); Lua text ≤1 MB; WebAssembly ≤4 MB, MVP only, imports only from `"hod"` with the API's names and signatures, memory max ≤256 pages, `hod_init` `() -> ()` (`tools/hodlib/wasmcheck.py` says why one is refused) |
| `pure` | optional (≤8 on a build without `mod-counts-grow`) `{"id", "script", "export", "kind", "default"}`: pure functions: `export` (letters, digits, `_`; ≤64) of one of the block's wasm scripts, of an engine kind with its own signature: `damage_formula`, `(f64 amount, i32 element bits, i32 status bits) -> f64` (0 to 1e9), run on every hit a player takes, after the damage rules and before the `hurt` chain; and `stat_curve`, `(i32 stat, i32 total) -> f64` (±1e9), called once at load for every stat 0-15 and whole total 0-1023 (the game has no levels: the input is the game's own total) and kept as a table that a player's STR (2), INT (3), DEF (4), LCK (5) and ATK (6) totals go through, interpolated between whole totals, before the modifiers (a failure while it is baked refuses the mod); `cell_height`, `(i32 x 0-15) -> i32 top row 0-16`, baked for the 16 columns and named by a `collision_shapes` entry's `"height"` (the shape's body is rows top..15 of each column; needs `hodkinds 3`); `hit_filter`, `(i32 attacker, i32 target, i32 how) -> i32` 1 keep / 0 no hit, baked over 8 × 8 × 4: attacker and target are the class of each side's source object (0 none: stage hurt boxes and hazards; 1 stage object; 2 player; 3 enemy; 4 player sub-weapon; 5 enemy shot; 6 player main weapon (Simon's whip; other characters not checked); 7 other), `how` 0 when the attacker's record is an attack (a sub-weapon), 1 contact (enemy bodies, the main weapon, some shots), 2-3 reserved; read after the game finds a hit, it only removes hits (body pushing is never filtered); and `shot_path`, named by a declared shot's `"path"`. The export must reach no import, set no global but the stack pointer, never grow memory, have no start function and at most 64 params + locals per function; its stores may only touch its 4 KB shadow stack (`-z stack-size=4096`, initial memory ≤8 pages): numbers in, numbers out, the same answer everywhere. `default`: `"native"` (the default: the game's value) or a number in the kind's range, the answer when a call fails (a trap, its gas or depth cap, NaN); a failure also turns the mod off for the start (`tools/hodlib/wasmpure.py` says why one is refused) |
| `data` | `{name: "files/behaviour/<x>.json"}`, ≤32, ≤4 MB together; not `items`, `assets`, `characters` (the loader's). A value may instead be `{"build": {"kind", "params", "output"}, "sha256"}`: a resource recipe's output made at each start (its kind named in `needs`; the output must be one the kind makes as behaviour data, e.g. `sotn-familiar-art`'s `art.json`), checked as JSON then. Or `{"computed": "<feature id>"}`: that feature's settings the loader works out at each start (`nathan-dss`: `{"pair_text_first": n}` from the number the mod's package was installed under; `card-icon`: its frames); the mod must name the feature in `features`. Four computed ids need no feature: `package-text`, `music-zones`, `mod-voices` (`{"tags": [...]}`: the `hod.voice_language` tags of the sound banks of this start's mods with characters) and `options` (the mod's own options as the player chose them, `{option id: value}`, the Debug switch left out; and `_system`: where the game runs, "windows", "android", "linux" or "macos", for how much a debug view reads a frame. Never let what happens in the game depend on it: the PCs of a room differ) |
| `bins` | `{name: "files/behaviour/<x>.bin"}` or `{name: {"build", "sha256"}}` (a recipe output the kind makes as data, bin or a feature's data file, e.g. `sotn-shield-spells`' `shield-rod.dat`), ≤8, ≤32 MB together; behaviour.txt gets `bin <name>`, read with `hod.bytes(name)` |
| `rows` | optional: skill rows that work natively (`{"kind", "index", "default": "native"}` or `{"item": ..., "default"}`) or that the loader can't see. The loader finds the rest itself: the mod's `item_slots` items of a cast kind and the rows past the official ones of every item table its overlays and packages make; each is claimed `refuse` until a script claims it. ≤64 in all |
| `items` | `{local name: item reference}`, 1-64: an item of the mod's own or another mod's (`{"item": ...}`, 2.3) or one of the game's (`{"official": <index>, "kind": ...}`): data file `items` with this start's numbers |
| `assets` | `{"sprites": [{"id", "path": "data/....opd", "names" (optional, 1-4)}] (≤999), "sounds": [{"id", "bank": "data/sound/<n>.xsb", "wave"}] (any number on an OpenHoD build with `enemy-by-module`; ≤4 a mod, 16 in all before it), "textures": [{"id", "png": "files/....png"}] (any number on an OpenHoD build with `char-data-grow`; ≤16 before; proxy after 0.8.1)}`: data file `assets` (id -> paths). Textures are the mod's own pictures: PNG, 2-128 pixels each way, even sizes, alpha below 128 transparent, at most 15 colours (more are reduced, with a note). The Mod Loader makes them one sprite at each check (`data/opd/skill/p_tx<6 hex>.opd`, one frame per texture; it counts as one of the mod's sprites) and the data file gets `"textures": {id: {"path", "frame", "w", "h"}}` |
| `characters` | `{local name: character reference}`, 1-256 (2.3 / 9.1, without `as`): data file `characters` with this start's `id`, `bit`, `index`, `base` and `uuid`. With `"host": "<template>"` (≤4, any number on OpenHoD with `mod-lists-grow`; the mod's own character, 9.1) it is a host character and takes `scripts` (1-16 of the block's script ids), `motions` (a data name), `commands` (a data name: `{"martial_query": [{"command": 0-63, "art": -1 (none) to 4095, "type": 9 or 10}]}`, each command once), `states` (script-state ids, ≤ the template's script slots: 9-16, less its `borrow` moves), `native_off` (the template's groups, e.g. Simon's `subweapon`, `weapon_y`, `whip`, `action_53`; an unknown one is refused with the list), `held` (hold-to-continue rules, `{"state", "release", "swing", "motion", "button", "phase"?}`, spec v0.29: any number on an OpenHoD build with `held-rules-any`, also several for one `state` as long as no two of them share a motion (`swing` or `motion`); without it ≤16, one a state; **a held attack needs `"phase": {"field": "attack_phase", "held": 2, "release": 3}`**: without it the game ends the attack with the first swing. That alone does not make every turn hit: the game's own whip still swings once (21 ticks) and hits once. To hit every turn, the weapon also needs `art` of its own whose animations 0 (standing) and 1 (crouching) hold the swing, then the spin's frames many times over), `hurt` (hurt-reaction rules, 9.1), `mechanics` (`{"from": template, "group"}`, OpenHoD, 9.1; an OpenHoD build without `char-data-grow` takes 4 `held`, 8 `hurt`, 8 `mechanics`, 8 `borrow`, 32 commands and 128 motions), `move` (`walk_speed`, `jump_velocity`, `gravity_scale` scales 0.25-3.0; `air_jumps_max` 0-3) `voice_bank` (a sound id) and `select_voice` (`{"bank": a sound id, "cue": its cue, "cue_ja"?}`: played when the character is confirmed on Character Select, like the game's own select voices) and `borrow` (another character's native moves, 9.1 "Borrowed moves"; proxy after 0.7.3) and `menu_palettes` (`{"<costume 0-7>": row 0-255}`: the palette row its body uses in the menus, as `hod.menu_palette`; proxy after 0.8.1) and `menu_column` (`{"as_character": base 1-11}`: the equipment screens' icon columns draw as that base character's; only 1, Soma, changes them: the Enchanted slot and its name show, with a `menu_icons` row's icon if the character has one; proxy after 0.8.1); these go in its data file entry too, and behaviour.txt gets `character <name> <seat> <template>` |
| `enemies` | ≤16 (no count without `slot`, nor on an OpenHoD build with `enemy-by-module`: 9.0b) `{"id", "slot" (or `"auto"` with `"module"`: a module of the mod's own `enemy_kit`, whose slot it takes; an explicit slot beside a `module` must equal the kit's; or no `slot`, only `"module"`: OpenHoD, 9.0b), "think": "instead" \| "beside", "base": "bat" \| "legion", "options", "fields", "preload_shots": [{"category" 0-11, "id" 0-0xFFFF}] (≤4), "touch": {"status": ["poison" \| "curse" \| "stone", ...]}}`. An enemy's data (stats, drops, soul, Compendium text, art, voice) is its `enemy_kit` entry's, not this block's: `stats`, `drops`, `soul`, `compendium`, `sprites`, `voice_bank` and `script` are refused with a message saying where each lives (spec v0.36). `touch` (Mod Loader sugar, spec v0.36) is one field line `setup attributes or <mask>` (poison 0x4000, curse 0x2000, stone 0x8000), first among the enemy's lines and counted in the 32; enemies only; curse and stone are not game-checked yet; stone on a player has no timer. `base` is a template of the enemy catalogue `tools/enemyhost/catalogue.json` (kind `enemy`). `fields` (spec v0.30 B): ≤32 field lines `"<moment>[:before\|:after] <name> <op> [<value>]"`, names from the catalogue's base `enemy` fields or the `base` template's (`layer[1..30].shown`, `floor_probe[2]`), ops `set` / `or` / `clear` / `copy <name> [k]`; checked as the proxy checks them. `options` keeps `own_shots_only` (needs a base) and `bank` (the sound bank its cues play from); its old `poison_touch`, `floor_walker`, `no_collision_dying`, `no_corpses`, `hide_layers` become field lines (spec v0.30 F, before the enemy's own; this release only). A HoD proxy with `hodfields 1` gets `field` lines; an older one gets the old option lines, and a mod with its own `fields` stays off |
| `shots` | `{"id", "slot", "think", "base": "legion_body" \| "zombie_soul" (or none), "path"?}`; `path` `{"pure": <a `shot_path` function's id>, "args": [p0, p1, p2]}` moves the shot by that function; with `enemies` ≤16 per mod, 48 in all (neither on an OpenHoD build with `enemy-by-module`), slots and ids unique. Without `slot`, `{"id", "module", "think", "base"}`: no count, `api` 2, `shots-by-name` (9.0b) |
| `store_from`, `families` | other mods' stores to take over (≤4 UUIDs); the builds it runs on (`families` is required) |
| `spawn` | optional, ≤32 enemy record names or enemy UUIDs `hod.spawn_enemy` may make besides the kinds a stage places (OpenHoD; `"spawn-enemy"` in `needs_features`) |
| `motions` | optional, up to 16 `{"base": a character host template's name (the base game's own character of that module, e.g. `"charlotte"`), "action": a motion id of its table (0-1023, below its size; each base + action once), "anim": the `.opd` animation number 0-65535}`; `anim` may be `{"overlay": "<opd-append overlay id>", "new_anim": n}` (the number that recipe's n-th new animation gets) or a map `{"<option>=<value>": either}` of 1 to 8 entries (the base module's motions, 9.1) |
| `reload` | optional: `"stage"` (default) or `"now"`: when the Mod Loader's Reload (Debug on, "Debug and modder tools" below) takes effect: at the next stage start, or at once for a mod with no stage-scoped state (`"now"` with base-module `motions` still waits for the next stage start) |
| `collision_shapes`, `gimmick_tags`, `menu_icons`, `menu_labels` | engine kinds (10.4). A block with any of them may have 0 scripts, and then only `api`, `families` and the kinds |

The loader adds the option `behaviour-debug` (Debug mode) and writes the files for the start into
`HOD_FEATURE_DATA\behaviour\<mod id>\`. Two mods adding one skill row or one clone slot stop the start.

Store version guard: on OpenHoD, and where the placed proxy carries `hodstores 2`, the loader writes
`mod_version <the mod's version>` into each behaviour mod's `behaviour.txt`; the engine then keeps a store written by a
newer version of the mod read-only. The Mod save data table shows each store's version and flags a newer one; Start's
summary names each enabled mod whose store (the test store with `debug_store`) is newer; Import's confirm says so too.
Clear is the way back for a deliberate downgrade. `hod.store` is also read-only in `display` handlers
(`hod.is_replay()` true: `set` / `clear` / `set_version` false, `writable()` false; reads work).

**Fields, draw options and event answers at a glance** (the engine headers are the full rules: `bh_game_api.h`,
`bh_draw_api.h`, `bh_character_api.h`, `bh_events.h`; an unknown field or option raises). **The forms here and in the tables below are `api 1`.** In a format 2 mod items and
characters are values or names, `hod.data("items")` and a bare number raise, `hod.modify_item` takes the mod's own items only, and item events give
`(p, e)`: 2A.8 has the forms.

| What | Names |
| --- | --- |
| `hod.get(p, f)` / `p.f`, a player | `hp`, `hp_max`, `mp`, `is_local`, `alive`, `index`, `x`, `y`, `facing`, `scale_x`, `scale_y`, `guard`, `held`, `int`, `atk`, `weapon_atk`, `str`, `def`, `lck` (proxy after 0.8.1, spec v0.55: the game's totals with every modifier, as `int`), `con`, `mnd` (proxy after 0.8.1, spec v0.60: totals with equipment and timed effects; `hod.modifier` can't change them), `mp_max` (proxy after 0.8.1, spec v0.58: max MP, stats +20 + +32, as `hp_max`), `character`, `body.frame`, `body.anim`, `playtime`, `feet_x`, `feet_y`, `box_left`, `box_top`, `box_right`, `box_bottom`, `equip.0`..`equip.14` (hod.get only). `x`, `y` are the point the game computes from the body box (player +0x8EC/+0x8F0: the body's centre, where the glyph art is drawn), not the feet; `feet_x`, `feet_y` are the middle of the body box's bottom edge, the point it stands on, the Level Editor's frame (`feet_x` = `x`; `feet_y` = the position +0x8D8 + the box's bottom +0x98C: on a floor at 736, 735 for Soma, Alucard and Jonathan; `y` is ~21 px higher); `box_left`, `box_top`, `box_right`, `box_bottom` are that body box in world pixels, the same frame (the position +0x8D4 / +0x8D8 plus the box +2432 / +2436 / +2440 / +2444; `box_bottom` = `feet_y`, `x` / `y` its middle; music zones test it) |
| an enemy | `x`, `y`, `vx`, `vy`, `facing`, `hp`, `hp_max`, `alive`, `target_x`, `target_y`, `death_ticks`, `on_floor`, `wall_left`, `wall_right` |
| a shot | `x`, `y`, `vx`, `vy`, `marker`, `owner`, `level`, `struck`, `ends` (a shot of a mod's declared `shots` modules only; the game's own shots, e.g. a native soul's, read nil) |
| a host character (the mod's own, 9.1) | the template's fields, plus `velocity.x`, `velocity.y`, `grounded`, `crouching`, `seat`, `move.walk_speed`, `move.jump_velocity`, `move.gravity_scale`, `move.air_jumps_max` |
| `hod.set(p, f, v)` | only a host character of this mod, on its owner's machine: the template's owner-write fields (in range), `velocity.x` / `velocity.y` (-3000..3000 px/s), the `move.*` scales. Not for ordinary players |
| `hod.draw(sprite, frame, x, y, {...})` | `relative` (`after_body`, the default, also written `world`; or `before_body`), `blend` (`alpha` / `add`), `scale_x`, `scale_y` (1/64..64), `angle` (radians), `opacity` (0..1), `flip`, `tint` (0xRRGGBB), `pivot_x`, `pivot_y` (whole pixels, ±4096), `depth`, `list` (0-6), `palette` (0-255), `palette_of`, `layer` (proxy after 0.8.1: `"far"`, `"bg"`, `"characters"`, `"front"`, `"front_pers"`: exactly that list, lower than the body's too; not with `list`; WASM `draw_layer` / `draw_quads_layer`). `hod.draw_quads{source, verts, blend, relative, depth, list, layer, palette, palette_of}`. WASM `pivot_x` / `pivot_y`: `draw_pivot(draw_palette's arguments, pivot_x, pivot_y)`. `space` on both (proxy after 0.8.1, spec v0.66): `"world"` (default, stage pixels) or `"screen"` (pixels of this machine's view as a 1280x720 screen, 0, 0 top-left; on a picture that isn't 16:9 its largest 16:9 part, in the middle, as the game's HUD, the same in `hod.overlay`; `hod.draw`'s scales are then texels per such pixel; placed with the camera the frame is drawn with, on whole back buffer pixels, without the camera shake, so it stays put like the HUD; any other value raises; WASM `draw*` / `draw_quads*` flags bit 3). `snap = true` on `hod.draw` only (spec v0.67; world space; true / false, anything else raises): the point lands on a whole back buffer pixel and the scale on a whole number of back buffer pixels a texel, so small text doesn't shimmer while the view scrolls (a row of glyphs: draw each at the row's start with `pivot_x = -(texels along)`); WASM flags bit 4 |
| `hod.body_override(p, {...})` | `frame_map` (`{[from] = to}`), `palette` (0-255), `palette_of`, `hide`, `tint`: `0xRRGGBB`, or `{c1, ..., c8, period = seconds}` (OpenHoD from 2026-12-23: any number of colours, and of `frame_map` entries; before, 32) (0.1-60, default 1): the body drawn multiplied by that colour, blending from each colour to the next over `period` (a pulse, a rainbow; white = as the game draws it; proxy after 0.6.1; WASM `body_override_tint`). No options: cleared. The after-image, the warp mirror and painting, the mist and the other copies of the body show it too (OpenHoD from 2026-12-25). One per player per mod, the first mod in load order wins; a stage rule (dropped at the stage clear). What equipment scripts can do, in one table: the spec's "Equipment effects"; a worked item: `examples/silly_soma_item` |
| `attack` answer | `{add_elements = mask or names, scale = 0..1000, cancel = true}`: `cancel` drops the hit (a whip: its damage only; it still breaks candles) (proxy after 0.6.1; older proxies ignore it) and ends the chain; `scale = 0` still leaves 1 damage |
| `cast` answer | `"native"`, `"handled"`, `"refuse"` |
| `cast_fire` event | `(player, kind, index, level, x, y, dir)` (proxy after 0.6.1): a cast a script answered `"handled"` (a claim or a `cast` handler) reached the frame where the game would have made its object: `x`, `y` the game's point for it (stage pixels), `dir` 1 / -1. On every machine that ran the cast; none when the cast was cut short or for a native cast. Filter `kind`, `index` as `cast`. A notification (no answer). WASM `v(iiiiFFi)`. Example: `examples/lua/thrown_subweapon/` (a thrown sub-weapon as a Lua actor) |
| `hod.claim_skill{kind, index, result, mp_cost, player, order, character}` | `mp_cost` comes on top of the MP the item itself costs: leave it out when the item has its price. `kind` 1-11 or a name of `hod.cast_kinds` (names: proxy after 0.6.1). `character = "<local name>"` (proxy after 0.8.1): only that one of the mod's host characters (not with `player`, not on an added row); WASM `claim_skill_character(h, name, len)` |
| `hod.damage_rule{target, ...}` / `hod.attack_rule{player, ...}` keys | Both: `seconds`, `order`. damage: one of `cancel = true`, `scale`, `set`, `absorb`, and / or `strip_status`; `when = {elements, status}` (names or a mask; `{}` or 0: no condition; an unknown name, or a status under `elements`, raises). attack: `add_elements`, `scale`, `hits` (ends after n swings). Proxy after 0.8.1: damage: `after_hit_seconds = s` (1/60-60): only within s seconds after the target's last hit that took HP. damage: `absorb = true` (players: the hit heals instead, green number; one of cancel/scale/set/absorb; an amount of 0 reached through an earlier set/scale rule refuses the hit, as cancel); `heals = true \| "only"` (also/only the heals that reach the damage hook: ally strikes, heal colliders, an absorb; not potions, blood or `hod.heal`); `target` may be one of the mod's own live enemies (cancel/scale/set only; a gone enemy gives nil, WASM 0; another mod's live enemy raises); `flag` dropped (make and withdraw rules from handlers); WASM `damage_rule_ex`. attack: `scale = 0..1000` (the covered swings' damage x n, as the `attack` answer's; `add_elements` or `scale` required; WASM `attack_rule_ex`); `weapon` dropped (make the rule in `equip`, withdraw it on unequip), `swing_motions` dropped |
| `hurt` answer | `{amount, cancel = true, strip_status, absorb, ...}` (spec §5.1). Arguments `(target, source, amount, elements, status, by)`: `by` (proxy after 0.6.1) is the player behind the source (a native sub-weapon's or a whip's hit too), else nil |
| `hod.modifier{stat = ...}` stats | `mp_gain` (`source` = `"hit"`, `"curse"`, `"item"`, `"hearts"` or `"other"`: only that MP), `str`, `int`, `def`, `lck`, `atk`, `mp_regen` (WASM stats 1-6 and 10; 7 speed, 8 jump, 9 attack_speed); movement in percent of stock: `speed` (walk, air drift; held at 0-1000 %), `jump` (take-off speed of the jump and air jump; 0-400 %), `attack_speed` (50-200 %); `backdash` (the ground backdash's speed), `kick` (the dive kick's speed, angle kept, 10-400 %); `air_jumps` (a count from the native 1, held at 0-3; base-game characters); `can_kick` (may dive kick: from the character's own 1, or 0 for Charlotte and Yoko; 0.5 or more allows; base-game characters); `air_backdash` (backdashes in the air before landing, from 0, held at 0-3; base-game characters); `subweapon_cost` (v0.35; WASM stat 18; Lua `item = <item id 1-65535>` limits it to that item, WASM the same with `source` = the item id (proxy after 0.8.1; -1 every item); the B-slot item's MP cost for a throw, floor(x + 0.5) within 0-65535, 0 = free; local players; menus keep the native cost; `source`/`weapon`/`part` refused; the `subweapon_cost` event `(p, item, cost) -> number` runs after the modifiers: the same cost, covers sub-weapons, bullet souls and B-slot glyphs, not Charlotte's spells, Maria's beasts, held items or Nathan's DSS port); `gravity` (percent of stock, 0.25-3x, held 145-1740 in the player's ctrl+708; base-game and host characters; WASM stat 17; jumps higher and falls slower with less, fall cap unchanged; no `source`/`weapon`/`part`). The air_backdash group: proxy after 0.6.1, WASM stats 11 air_jumps, 12 backdash, 13 kick, 14 can_kick, 15 air_backdash. `atk` with `weapon = n` (the global weapon index 0-65535: that weapon only; WASM stat 6, source = the weapon index). `ability.<name or 1-43>` (proxy after 0.7.0; WASM stat 16, source = the id): one of the game's own armour abilities granted, stacking with what is worn (`ability.thief_ring`, `ability.master_ring`, `ability.spiked_boots`, ...; the names and ids: spec "Equipment abilities"); a count ability (the rings, Heart Brooch) takes `floor(add)`; no bound on a total (OpenHoD with online protocol 27; before: 6 for a count, 127 for a value); local players; example `examples/script_features/fused_ring`. Remove with `hod.withdraw(h)`; a modifier made after the load is dropped at the stage clear (spec "Equipment moves"). `round = "floor"`/`"ceil"`/`"nearest"`/`"none"` (proxy after 0.8.1): after this modifier's scale and add, before its `at_least`/`at_most`; `hod.set_modifier(h, {round = ...})`; WASM `modifier_round(h, mode)` |
| `hod.camera()` | `x0, y0, x1, y1`: this machine's view in stage pixels, or nil (proxy after 0.6.1; WASM `camera(f64* dst)`) |
| `hod.sound(cue, x, y)` -> played, handle | plays a cue of a loaded bank **at a place**: quieter with the distance, silent far away, left or right of the picture, by the player's camera zoom and the game's "Play All SFX" setting. Nothing to set: the tools see to it in every bank a mod makes or brings. The place is taken once, when the sound starts |
| `hod.sound_everywhere(cue)` -> played, handle | the same cue for everybody: as loud all over the map, for a jingle, a warning, an announcement (OpenHoD with the `sound-everywhere` feature; test `type(hod.sound_everywhere)`; WASM `sound_everywhere(cue_ptr, n)` -> handle, 0 none) |
| `hod.music(cue)` | switch this machine's music to that cue's track (any in the game: stage, boss, music pack, a level's own): `true` switching or already playing (nothing restarts), `false` no such track, `nil` not now (intro, jingle, a switch under way): ask again later. 4 calls per frame. `hod.music_now()` the cue playing; `hod.stage()` the stage's name, e.g. `"stage31_99"` (proxy after 0.6.1; WASM `music`, `music_now`, `stage`). Used by the built-in Music zones mod |
| `hod.voice_language(tag, lang)` | while the mod loads only (an error later): voices whose name carries `tag` play in `"en"`, `"ja"` or `"game"` (the game's one setting) -> `true`. Banks `VX_<tag>` (`SOMA`), cues `VX_<tag>_...` (`SOM`; `SOM4` is tried as `SOM` when not set), `"*"` every tag not set; any number of tags (older builds: 64), a later call replaces. The proxy queues the bank and plays the cue of that language; a language whose `VX_` / `VXJ_` twin isn't there is silent, as with the game's own setting. The `voice-language` built-in uses it (proxy after 0.7.3). WASM `voice_language(tag, n, lang 0 en / 1 ja / -1 game)` |

**Sounds online.** Neither call sends anything: each PC plays what its own scripts play. So play a sound in handlers that run on every PC,
for **every** player `p`, at the place of what sounds (that `p`, the shot, the enemy, the effect), never at the own player's place for
somebody else's sound. `after_update` runs everywhere. `input`, and a script state's `enter`, run only on the PC whose player it is: the others get
the state's `display`, so make the sound there too:

```lua
local function roar(p) hod.sound("VX_MYMOD_ROAR", p.x, p.y) end          -- heard near p
hod.state{id = "roar", enter = roar_enter, display = roar}               -- (roar_enter, on p's own PC, calls roar(p) as well)
local function gong()                                                    -- heard by everybody, on each PC that runs it
  if hod.sound_everywhere then hod.sound_everywhere("VX_MYMOD_GONG") end -- (an older OpenHoD has no such call)
end
```

**Script calls for familiar-style mods (Familiars G1, G2, G9, G3, G5, G11; proxy ec06885 and ce0c377).** Spec: the
"Familiars G1, G2, G9" and "Familiars G3, G5, G11" sections at the end of `BEHAVIOUR_API_SPEC.md`; the engine headers'
own comments (`bh_draw_api.h`, `bh_game_api.h`, `bh_strike.h`) are the full rules. Worked example: the Lua Familiars
proof `tools/hodproxy/behaviour/proof/proof-familiars/main.lua`. All are generic (nothing names a familiar or a card):

| Call | Rule |
| --- | --- |
| `hod.texture(id)` -> sprite, frame (proxy after 0.8.1) | One of the mod's `assets.textures`: its sprite and frame, for `hod.draw`, `hod.frame_rect`, `hod.sprite_ready` and `hod.draw_quads{source = {sprite, frame}}`. Any time; an unknown id raises. `hod.draw_quads{source = {texture = id}, ...}` is the same: u/v 0..1 span the whole picture. Limits: 2-128 px each way, even sizes, 15 colours (5 bits a channel), 1-bit alpha (below 128 transparent, no soft edges), no wrapping or tiling past 0..1 (draw more quads to tile), no filtering choice. WASM `texture(id*, len, frame*) -> i32` sprite (writes the frame; an unknown id traps) |
| `hod.body_sprite(p)` -> sprite or nil | A sprite value meaning "p's own body sprite as it is when drawn" (p's player number + 1000, the same for every mod). `hod.draw`, `hod.draw_quads`, `hod.frame_rect` and `hod.sprite_ready` take it like a `hod.sprite` value; the draw copies p's body sprite with its own resource, so frames a recipe appended to the body file (e.g. `opd-append`) draw with no sprite file. Frame 0-65535 (one past the file's count draws nothing). Ready while p's last update saw a body. Naming it in the source is enough for the owner-draw hook. nil for a stale p; a non-player raises. WASM `body_sprite(p) -> i32` (0 stale) |
| `p.body.frame`, `hod.get(p, "body.frame")` | The frame the game last drew p's body with (the `anim` event's number); nil right after an animation restart. `p.body` is a new `{frame = n, anim = n}` table per read, and itself nil while the frame is: `p.body.frame` raises then, so read with `hod.get`, or test `p.body` first |
| `p.body.anim`, `hod.get(p, "body.anim")` (proxy after 2026-12-13, API v0.75) | The animation p's body plays now (the `anim` event's `clip`; a Character Builder move's own art is numbered after the body's own, e.g. 28 on Simon); nil when unreadable (`p.body` itself is nil right after an animation restart: `hod.get(p, "body.anim")` still answers then). A read on every update, so `hod.trace` can log it |
| `depth`, `list` on `hod.draw` / `hod.draw_quads` | `depth` -1e6..1e6: the draw's depth is the larger of it and the body's own (never below the player's layer base). `list` 0-6: the render list, used only where the body's own is lower (raised, never lowered). Left out: the body's own. 7-10 refused (the game's draw mirrors them); `layer` (proxy after 0.8.1) sets an exact list instead. WASM `draw_placed(...draw's arguments, f64 depth, i32 list)` and `draw_quads_placed(...)` (NaN / -1 = the body's own) |
| `p.character`, `hod.get(p, "character")` | The character id the game runs p as (the select screen's number; a host seat's own id; on OpenHoD a mod character's number is 0x120 or more and can change from one start to the next: never store it or write it into a mod). nil when it can't be read. Compare with a number from your settings or the `characters` data file, not a guess |
| `hod.on("tick", fn)` with `p == nil` | The global tick runs once per 1/60 s of frame time (1 a frame at 60 fps, 2 at 30, at most 4), from the first player update of a frame; the global `frame` once a frame. Neither runs with no player updating (menus). A mod clock that counts these is frame-rate independent |
| `hod.hurtbox{owner = p, box = {l, t, r, b} [, crouch = {l, t, r, b}] [, mode = "replace" \| "grow"]}` -> handle or nil (proxy after 0.8.1, spec v0.48; WASM `hurtbox(p, i32 mode 0/1, f64 l, t, r, b, cl, ct, cr, cb)`, `cl` NaN: no crouch box) | p's real hurt box (box 0: what enemy bodies, shots and hazards hit) changed where the game registers it. `replace` (default): the sides in px from p's feet point, y down (Soma's stock `{-4, -40, 4, -1}`); `grow`: deltas added to the game's own box (art or default), so animated shapes keep working. Mirrored in x while p faces left; `crouch` while p's posture is crouched (else `box`). Sides within +-512, `replace` needs l < r and t < b (else it raises). Any player, a remote copy too (only p's own machine decides p's damage; set it from a handler that runs everywhere to match the other screens). One box a player: the newest live one of any mod wins; `hod.withdraw(h)` brings back the one before (the older proxy: 8 a player, 64 in all, nil past them). Ends at withdraw, the mod off or the stage's end. Spiked Mail's touch area follows the box. No extra box beside box 0 and nothing for enemies. The hitbox overlay shows the modded box |
| `hod.hurtbox{owner = p, box = {l, t, r, b}, mode = "touch" [, team = "enemy" \| "player"] [, ["repeat"] = s]}` -> handle or nil, and the `hurtbox_touch` event `(h, attacker, kind)` (proxy after 0.8.1, spec v0.48 phase 2; WASM `hurtbox_touch(p, f64 l, t, r, b, i32 team 0/1, f64 repeat)`, event `v(iii)` kind 0-7) | A box that only reports touches; nothing in the game changes. Placed from p's `feet_x` / `feet_y`, mirrored while p faces left. Team `enemy` (default): the players' attacks touch it; team `player`: enemy bodies, attacks, shots and hazards. `hod.on("hurtbox_touch", fn)` runs the owning mod's handlers at the owner's update end: `h` the box (compare with the handle), `attacker` the player or enemy (nil: hazard or unknown), `kind` `"weapon"`, `"subweapon"`, `"strike"`, `"shot"`, `"enemy"`, `"player"`, `"hazard"` or `"other"`. Never the owner's own attacks. `repeat` 0-5 s (default 0.5): one source once in that time. Any number (the older proxy: 16 a mod, 64 in all). Local: each machine sees its own touches. It runs the collision capture (as `hod.collision_boxes`) while a touch box lives |
| Level events `room_changed (p, room, from)`, `boss_defeated (enemy)`, `stage_cleared (how)`, `gimmick (g, message, sender)` (OpenHoD with the `level-events` feature only; the proxy refuses them in `hod.on`; WASM `v(iii)`, `v(i)`, `v(i)`, `v(iii)`) | Run for every mod that asked, after the stage task's update. `room_changed`: a player's room (the map cell's room byte under its feet) changed; `from` -1 on the first reading of a stage run. `boss_defeated`: the stage boss reads defeated (the game's own or the one a level's boss rows made), once per stage run. `stage_cleared`: the frame the stage clear starts, once per run; `how` `"boss"`, `"rules"` (the level's must-be-beaten rows) or `"script"` (WASM 0, 1, 2). `gimmick`: a gimmick (not a player or enemy) got the switch message: `message` `"trigger"`, `"on"` or `"off"` (WASM 0, 1, 2); `sender` nil (WASM 0) when none. Tools see the same events over the game API and send a gimmick its switch message with `gimmick.trigger` |
| `hod.clear_stage()` -> bool (OpenHoD only, Lua; the proxy has no `hod.clear_stage`: test `type(hod.clear_stage)`) | Clears the running stage through the game's own clear at the stage's next frame; `stage_cleared` then says `"script"`. **This only makes the boss chest appear; the stage ends (clear time, save bits, result screen) when a player opens it.** So the level needs a boss chest (a `treasureBox` of style 4), but no boss; without one the stage runs on until its time is up. false: already asked, this run's clear already started, or Survival (no clear there). Each machine clears its own stage: online, call it from logic every machine runs (a `boss_defeated` or `death` handler) so every machine clears. Tools: the game API's `stage.clear` |
| `hod.next_chapter(uuid)` -> bool (OpenHoD with the `next-chapter` feature only, Lua only; test `type(hod.next_chapter)`) | The chapter that starts when the running stage is cleared, by its UUID (a string; never a chapter number, each player has their own). `nil`: none, the menus open. It counts over the level's own setting (Level settings, "Next chapter"; `"next_chapter": {"uuid": "...", "name": "..."}` in the level file); the last call counts, so a level can choose by its ending. Only a clear leads on: not a failed stage, Quit Stage or a replay. The game is saved and the results are shown first, then the chapter starts with the same character, colour, equipment and difficulty, full HP and MP and its own clock. A chapter that isn't installed gives the player a notice, and the menus open. An error for a text that is no UUID; false: Survival, or no stage. Online the host's choice counts: everybody comes back to the preparation page with that chapter chosen and set to Ready, and it starts by itself; if a player lacks the chapter or has another version, a notice says who and the room stays. Call it from code every machine runs |
| `hod.pick_up_hint(p)` -> `"shown"`, `"busy"` or nil; `hod.break_thing(e)` -> boolean (OpenHoD with the `maker-objects` feature only, Lua only; test `type(hod.break_thing)`) | For a level's own things (the Enemy Maker's "Object to throw or break"; `hod.enemy_info(e).object` is true for one). `pick_up_hint`: the game's own button hint with "Pick up" at this PC's player; ask in every `after_update` while it should stay. `"busy"`: a chest's, a mirror's or a switch's hint stands there, so leave the button to them. The button is bit `0x400` of the `input` event. `break_thing`: the thing breaks at its next frame, without a blow; online ask on the PC `hod.owns` names. A level with things needs neither: HoD Tools writes the script that lifts, throws and explodes them. |
| `hod.skeletons_go_on(on)` -> bool (OpenHoD with the `skeletons-go-on` feature only, Lua only; test `type(hod.skeletons_go_on)`) | Whether the running stage goes on when every player is a skeleton; `on` left out means true. It counts over the level's own setting (Level settings, "Skeletons fight on"; `"skeletons_go_on": true` in the level file) until the stage ends. With it on, the stage does not fail when everybody is dead or a skeleton, a beaten skeleton costs no time (normally 3:00), a lone player comes back as a skeleton too, and at the stage's clear each skeleton becomes itself again, so that it can open the boss chest. The stage still ends by its clear, its time and Quit Stage. Turned off while everybody is a skeleton, the stage fails at once. false: Survival, or no stage. Online each machine decides for itself: call it from code every machine runs, best once in `stage_start` or at the script's top level |
| `hod.end_survival([player \| {[p.index] = points}])` -> true, or nil and why (OpenHoD with the `survival-end` feature only, Lua only; test `type(hod.end_survival)`) | Ends the running **Survival** round for every player at the stage's next update, through the game's own end: result screen, page and rewards are those of a round whose time is up. Without an argument the players' scores decide. A player: this one wins (1 point, the others 0). A table: points of your own, whole numbers 0-99999 by `p.index`; they take the scores' place in the comparison and on the results page; a player left out has 0; whoever has the most wins (all of them when equal); all 0, or an empty table: a draw. **With only one player in the round (alone, offline, too) the game compares no points**: what you pass changes nothing, so test winners and draws online. Online only the host's call counts (`"online: only the host does this"` elsewhere), so decide on the host (`hod.is_host()`); its player may be dead. Other answers: `"not in a stage"`, `"not a Survival round"`, `"the round is ending already"`. The game ends a Survival round itself after 180 s, by its own scores: a level that counts something else calls it before that, for example `hod.after(175, ...)` from `stage_start`. `p.index` is **not** 1 to 6: online it is 32 or more and changes when a player joins again, so take it from the player, never write the number yourself; when no key is in the round the answer is nil, `"none of these players is in the round ..."`. Example: count in a table by it (`coins[p.index] = (coins[p.index] or 0) + 1`) and end with `hod.end_survival(coins)`. Count as things happen, not from `hod.players()` at the end: a dead player is in that list, but who has left is not. |
| `hod.spawn_enemy(kind, x, y [, {facing = 1 \| -1, param = 0}])` -> ticket, or nil and why (`facing` 1 right, the default, or -1 left; a Medusa Head or R. Medusa flies up to 480 px the way she looks, fades out and comes in again at either end of that way (near the stage's edge: the other way, when there is no room)); `hod.spawned(ticket)` -> enemy handle, `nil` (pending), or `false` and why (OpenHoD with the `spawn-enemy` feature only; test `type(hod.spawn_enemy)`; WASM `spawn_enemy(kind_ptr, kind_len, f64 x, f64 y, i32 facing, i32 param)` -> ticket or -reason, `spawned(ticket)` -> handle, 0 pending, or -reason) | Makes an enemy at stage pixel (x, y) through the game's own spawn, as a placed one (active, counted in the Compendium, kept in the stage's enemy list). `kind` an enemy record name (`"zombi"`, a clone `"zombi.011"`, a DLC `"DLL_FCzombi"`) or the enemy's UUID. Only in mod chapters (not chapters 0-11), never a boss or a copy of one, and only a kind the stage places itself or a `spawn <kind>` line declares: a mod's behaviour block `"spawn": ["kind", ...]` (the .hodmod must list `"spawn-enemy"` in `needs_features`), or a level script's `--@spawn <kind>` comment line. The request is queued and made at the stage's next playing frame; `hod.spawned` answers then. Online only the host spawns (a guest gets nil, "online: only the host spawns"); every PC makes the same enemy with the same net id. Every spawn counts toward the stage's enemy list cap (the game refuses past it: "the stage's enemy list is full"). Tools: the game API's `entity.spawn` / `entity.spawned` |
| `hod.switch(name [, on])` -> true, or nil and why; `hod.switched(name)` -> true, false or nil; event `switched (name, on)` (OpenHoD with the `stage-orders` feature only, Lua only, a level's own script only; test `type(hod.switch)`) | Works the doors, levers and lifts that the level gives a name (Level Editor: the object's settings, "Name for the script"; in the script a line `--@object <x> <y> <gimmick> <name>`, x and y the placement's words, which the editor's build adds by itself). `true` opens a `bossDoor`, moves a `shutterV` / `shutterH`, runs a `moveFloor` / `moveFloor2`, lights a `light`, sets a lever (`switch`), sets a `firePillar` by its own mode, lets a ceiling (`ceilingEgypt`, `ceilingGuillotine`, `ceilingPocky`) fall once, takes an `eraseWall` away for good; `false` is the way back (nil and why for the last two: they have none); without `on` the other way round than it is or was last asked. All objects of one name are worked together. **Online** only the host may ask (a guest gets nil, "online: only the host does this"), and every PC works towards the same: an object that is moving takes the order when it can, a lever only once the doors and lights it works have come to rest (a shutter needs a second), so of several orders to one object in that time only the last counts; orders to a lever and to what it works are done in the order the script gave them; a player's later pull of a lever stands, and a lift told to stop goes on to the next point of its path and stands there on every PC (while lifts run they may differ by the delay between the PCs, as in the stock game). When the host leaves, the new host's state counts. `switched` comes on every PC, in the same order, for a named lever, `footSwitch`, `searchSwitch` or `enemySwitch` that changed, whoever did it, not for how the level begins; `hod.switched` gives their state, and what was last asked for of anything else. An unknown name raises and lists the names there are |
| `hod.copy_blocks(x0, y0, x1, y1, x, y)`, `hod.clear_blocks(x0, y0, x1, y1)`, `hod.restore_blocks(x0, y0, x1, y1)` -> true, or nil and why (OpenHoD with the `stage-blocks` feature only, Lua only; test `type(hod.copy_blocks)`) | Change blocks while the stage runs, picture (both layers) and collision. `copy_blocks`: the area as the level **was made** (never as it is now), its left top corner at (x, y): build the other look somewhere in the level and copy it over. `clear_blocks`: air. `restore_blocks`: as made. Stage pixels; every 16 px cell the area touches. The collision changes at once, the picture a few frames later. Rooms, the minimap, music zones and enemies' paths stay. A shut `bossDoor` or an unbroken breakable wall keeps its own collision, a shutter or lift isn't made of blocks. Nobody is moved: who stands in a new wall is pushed out by the game. **Online** only the host may ask; every PC gets the same. Only in a level whose picture is built in blocks: one whose own script names one of the three, or a big one; else nil, "this level's picture is one piece" |
| Boss room event `boss_room (room, state)` (OpenHoD with the `boss-rooms` feature only; the proxy refuses it in `hod.on`; WASM `v(ii)`, state 0 / 1) | A boss room of the level's `boss_rooms.txt` (set in the Level Editor) changed state, once each per stage run: `"fight"` (a player came in while a bound enemy lives; its doors shut) or `"done"` (every bound enemy beaten; the doors open, then the room's end: clear the stage, the boss chest, or nothing). `room` is the map cell's room byte. Every machine runs its rooms itself. Tools: the game API's `boss_room` event |
| `hod.enemy_boxes{x, y, hw, hh [, enemy = e]}` -> array | Up to 64 (OpenHoD from 2026-12-23: all) `{enemy, x0, y0, x1, y1, kind, guard, part}`, nearest (x, y) first: the enemy hurt shapes the game registered in the last 100 ms whose bounds meet the area (with `enemy`: that enemy's, wherever they are). `kind` "rect" / "circle" / "quad" (bounds of the shape); `guard` true where a hit does no damage; `part` a whole number from 1 (up to 65535), stable per body part this session. Dead enemies are left out. No guard or immunity policy: the mod decides. hw, hh 0-4096; unknown fields raise. Cost 32 + 16 a box. WASM `enemy_boxes(f64 x, y, hw, hh, i32 enemy, f64* dst, i32 max) -> count` (8 f64 a box) |
| `hod.enemy_info(e)` -> table, or nil when the enemy is gone (OpenHoD with the `enemy-info` feature only: list it in `needs_features`, or test `type(hod.enemy_info)`; spec v0.76) | What any enemy is and how big, e.g. the one from a `hit` event or `hod.nearest_enemy`: `{uuid, record, base, boss, object, number, flying, w, h, box = {l, t, r, b}, grabbable, why}`. Compare `uuid`, never the names. `object` (feature `maker-objects`; nil on an older build): true for a level's own thing (a barrel, a table), no enemy: leave these out when you count deaths. `number` (same feature): its number in the stage, the same on every PC. `base`: the record name a tool-made copy came from, else `record`. `flying`: the game's gravity does not pull it now (nil until it has started). `w`, `h`: its usual size in px (the middle of its last 60 frames with a hurt shape; nil before the first). `box`: its body now, px from its position (nil when nothing of it can be hit). Sizes are of the hurt shapes without shields, not of the picture. `grabbable`: whether a grab would take it now; else `why` is `"boss"` (a boss that can't be grabbed; most can), `"parts"`, `"fixed"`, `"not allowed"` (its author set "Can be grabbed" to No), `"dying"`, `"stoned"`, `"hidden"`, `"not active"`, `"busy"`, `"held"`, `"not all players can"` or `"no stage"`. A non-enemy raises. Cost 64. WASM `enemy_info(i32 e, ptr dst, i32 len) -> i32` (0, or 136: the block of spec v0.76 EI-2) |
| `hod.grab(p, e [, {mode, x, y, time, freeze, keep_on_hurt, grab_damage}])` -> true, or false and why; `hod.throw(p [, {vx, vy, gravity, time, bounce, through, elements, throw_damage, land_damage, hit_damage, target_damage}])`, `hod.release(p)`, `hod.grab_offset(p, x, y)` -> boolean; `hod.held(p)` -> enemy, `"held"` or `"thrown"`, or nil (OpenHoD with the `enemy-grab` feature only: list it in `needs_features`, or test `type(hod.grab)`; spec v0.77) | This PC's player picks up an enemy the grab rules allow: the game's, official DLC's and mods' enemies, and most bosses too once their intro is over (a boss without a rule answers `"boss"`; some refuse during some of their attacks; `hod.enemy_info(e).grabbable` and `.why` tell). The author of a level or an enemy may set "Can be grabbed" to No, or to Yes for one that is refused as standing fixed. The player carries it at (x, y) from the feet (`"carry"`, the default) or rides it (`"ride"`), and throws it at (vx, vy) px/s, at most 1200. Each damage is a strike's power, 0 when left out: `grab_damage`; `throw_damage` at the start; `land_damage` once, a number or `{floor =, wall =, ceiling =}`; for each other enemy it hits `hit_damage` to itself and `target_damage` to that enemy. Done at the next stage update: go by the events. WASM `grab(p, e, mode, f64 x, y, time, grab_damage, i32 flags)` -> 1 or -reason, `throw_held(p, ptr, 96)`, `release_held(p)`, `grab_offset(p, f64 x, y)` -> 1 / 0, `held(p, i32* state)` -> enemy or 0. Example: `examples/script_features/enemy_grab/` |
| `hod.things{x, y, hw, hh}` -> array (OpenHoD with the `grab-things` feature only: list it in `needs_features`, or test `type(hod.things)`; spec v0.80; WASM `things(f64 x, y, hw, hh, ptr dst, i32 max) -> i32`, 48 bytes each) | The game's own breakable things (everything a stage places as a candle: lamps, torches, urns, clocks ...; `kind` is `"candle"` for all) whose box meets the area, nearest first: `{thing, kind, x, y, w, h, grabbable, why}`; x, y the middle of its bottom edge. **Empty, without an error, until the opening countdown ends** (about 2.3 s of `after_update`): ask when you need a thing, never just once at the stage's start. `hod.grab(p, t.thing, {y = -56})` lifts one, `hod.throw`, `hod.release` and `hod.held` go on as with an enemy. It can only be carried, can't be hit meanwhile, and **breaks once when the grab ends, whatever ended it** (only online `"taken"` puts it back), with its own sound and drop; the first enemy it hits takes `target_damage`; the other damages do nothing. In every mod the grab events and `hod.held` can name such a thing: `hod.enemy_info` answers nil for it. The game has no breakable tables or chairs |
| Grab events `grabbed (p, e)`, `thrown (p, e)`, `throw_land (p, e, surface)`, `throw_hit (p, e, target)`, `grab_end (p, e, reason)` (OpenHoD with the `enemy-grab` feature only; the proxy refuses them in `hod.on`; WASM `v(ii)`, the last three `v(iii)`) | On every PC, once per moment (`throw_hit` on the thrower's PC only). `surface` `"floor"`, `"wall"`, `"ceiling"`. `reason` `"released"`, `"landed"`, `"wall"`, `"hit"`, `"time"`, `"hurt"`, `"player_died"`, `"enemy_died"`, `"taken"`, `"stage_end"`, `"mod_off"`, `"left"`: `grab_end` is the last event of every grab, so undo your own pose there; none comes for a player who left the game (`"left"`), and a mod that was switched off hears nothing more. With amounts for some surfaces only, a throw that ends on another one gives no `throw_land` |
| `hod.owned(p, item)` / `hod.owned(p, kind, index)` -> count or nil | Copies in this machine's save inventory (the byte >> 4). p must be this machine's player, or nil (proxy after 0.7.3): this machine's save with no player, e.g. in a `menu` handler before a stage (the inventory is one for every character). nil for a remote player, an item that doesn't exist, or before the save is there. Use the `items` data file's `id`. OpenHoD only: also a mod item's extension id (the id the Mod Loader gives an item past its kind's stock range), or a (kind, index) past that range; 0 for an extension id no loaded mod has. WASM `owned(p, kind, index) -> i32` (p 0: this machine's save; kind -1: index is the item id; -1 nil) |
| `hod.modify_item(p, item, change)` / `hod.modify_item(p, kind, index, change)` -> bool (proxy after 0.8.1, spec v0.41) | Gives (change 1-9) or takes (-1 to -9; -9 every copy) copies of an item this mod lists in its `behaviour.items`: its own or another mod's (`{"item": ...}`), or one of the game's own, base game or official DLC (`{"official": <index>, "kind": "consumable"}`, index below the kind's official count; a DLC item needs that DLC installed or the mod is incompatible) (use the `items` data file's `id`, or its `type` and `index`), through the game's own chest give and consumable take: clamped to 0..the item's maximum (9; 1 for kind 15), a give adds the stage score as a chest does, an item taken to 0 copies is unequipped from p. Runs at p's next drain: true queued (this machine's live player), false for a remote copy, dead player, stale handle or a change of 0; read `hod.owned` on the next update. Raises for an undeclared item, money / hearts (kinds 1-2), or out-of-range arguments. Permanent in the save (the Mod Loader says so and backs the saves up before the mod goes on). WASM `modify_item(p, kind, index, change) -> i32` (kind -1: index is the item id) |
| `hod.saved_equip(character, slot)` -> item or nil (proxy after 0.7.3) | The item in character 1-16's (OpenHoD: or an installed mod character's, by its `p.character` number; another number is an error) equipment slot 0-14 as this machine's save holds it (0: an empty slot): the loadout the equipment screens edit and the stage start loads, so a change on the menus before a stage reads back at once. No player needed: for the menus, where the `menu` event names none (a host character's number is its `characters` data file's `id`). nil before the save is there; a bad character or slot raises. A live player's own slots stay `hod.get(p, "equip.N")`. WASM `saved_equip(character, slot) -> i32` (-1 nil) |
| `hod.mastery(who, kind, index)` -> points or nil (proxy after 0.9.0; game-tested 2026-12-12, C-api-mastery-read) | The mastery points this machine's save holds for skill `index` (0-49, its index within the item kind) of `kind` (`subweapon`, `glyph`, `spirit`, `beast`; another kind raises). `who`: this machine's player (its character) or a character number 1-16 (no player needed). nil for a remote player (its points are on its own PC), index 50 or more, or before the save is there. OpenHoD only: an index of 50 or more, or a mod skill with a UUID, reads the points the game keeps for it (OpenHoD's own store) instead of nil. Turn points into levels yourself (the game's thresholds: 16, 64, 256, 1024, 4096, 16384, 32768, 99999). An `add_mastery` award shows after the player's update. WASM `mastery(p, character, kind, index) -> i32` (p 0: use character; -1 nil) |
| `hod.item_name(item, name)` -> bool (proxy after 0.8.1, spec v0.33; WASM `item_name(item, text_id)`, `item_name_text(item, name*, len)`) | Item 0-8330's name wherever the game shows one on this machine (menus, shops, the pickup popup): `name` a game text id as `hod.item_text`'s (follows the language), or a string of 1-63 characters 0x20-0x7E (the same in every language: other characters raise, the Japanese fonts lack them), nil the game's own. Retained, the latest mod in load order wins, false when the menu table is full (the older proxy: 256 rows with `item_text` and `menu_footer`; OpenHoD's grows). Nothing is sent or saved: other players see their own names. Rename by tier: `hod.on("mastery", function(p, kind, index, points) ... hod.item_name(ITEM, "Chain Whip") end)` |
| `hod.menu_value(name, value [, character])` -> bool (proxy after 0.8.1, spec v0.38; WASM `menu_value(name*, len, mode, value, character)`, mode 0 set / 1 add / -1 withdraw, character 0 every one) | A number on the status pages of this machine's menus: `name` `hp`, `mp`, `hp_max`, `mp_max`, `atk` (both hands), `atk1`, `atk2`, `def`, `str`, `int`, `con`, `mnd`, `lck`, `resist.slash` / `strike` / `pierce` / `fire` / `ice` / `lightning` / `holy` / `dark` / `poison` / `curse` / `stone`; `value` a whole number or `{set = n}`, `{add = n}` (the game's number + n), nil withdraws; n -99999..99999; `character` 1-16 or nil (every character). Only the shown number changes (stats, damage and the save don't: use `hod.modifier` for real changes); the game's clamps still apply (stats 999). Rows stack in load order (a later `set` wins, adds add up). Retained, nothing sent, false when the shared menu table is full (the older proxy: 256 rows). Use `add` for bonuses: `hod.menu_value("str", {add = 5})` |
| `hod.menu_draw(sprite, frame, x, y, {screen, name, ...})` -> bool; `hod.menu_draw(nil, {screen, name})`; `hod.menu_draw_clear([screen])` -> count (proxy after 0.8.1, spec v0.42 and menu_draw part 2; WASM `menu_draw(screen, name*, len, sprite, frame, f64 x, f64 y, flags, tint, f64 sx, f64 sy, f64 angle, f64 opacity, palette, f64 depth)`, `menu_draw_clear(screen)`) | The mod's own `hod.sprite` frame drawn on a menu screen every frame until withdrawn (retained, keyed by screen and `name`, default "1"; the same key replaces). `screen`: any `hod.menu_screens` screen: `"select"` (Character Select), `"equip"` and the other footer screens, `"martial"` (the Martial Arts page); `"select-confirm"` raises. A row shows while its page is on screen. x, y: the menu's pixels (1920 x 1080, top left). Options as `hod.draw` (scale, angle, opacity, flip, tint, blend, palette, pivot); `depth` is relative to the menu's own sprites; `list`, `relative`, `palette_of` raise; body sprites raise. Any number of rows (the older proxy: 64 over all mods, false when full). Any mod; this machine only. Animate: `hod.on("menu", function(s) hod.menu_draw(S, f, 960, 540, {screen = "select"}) end)` |
| `hod.menu_palette(costume, row [, character])` -> true (proxy after 0.8.1, spec "v0.43: hod.menu_palette"; WASM `menu_palette(costume, row, character*, len)`, row -1 withdraws, len 0 the only host character) | Which row (0-255) of a host character's own palette bank (its package's `c_*.col`) its body sprite uses in this machine's menus (Character Select's preview, the lobby's player list) in costume 0-7; nil: the game's row. Per costume, not per player. Never in a stage (`hod.body_override{palette}` there). `character`: a name from the mod's `character` lines, left out for its only one. Retained; the host entry's `"menu_palettes": {"0": 40}` sets the same without a script. Nothing is sent or saved; picture portraits (DDS) don't change. `hod.menu_palette(0, 40)` |
| `key` on `hod.strike` (proxy after 0.7.3) | 0-127 (was 0-3; an older proxy stops the mod with "key must be a number from 0 to 3"). Strikes with one key share a target's repeat-hit window; keys 0-3 behave as before. Give a whole-screen or multi-hit move its own key so it doesn't eat another strike's window. A mod using keys above 3 needs this proxy on every machine of the room |
| `target = e`, `min_y = n` on `hod.strike` | The strike is not submitted at once: each prepare re-centres it on the target's nearest fresh box that meets (x, y) grown by hw, hh (the box's top clipped at `min_y`; a guarding box only when the enemy has no other) and submits it; none found or the target dead: it waits up to its `life`. `target` must be an enemy (raises otherwise), a stale one makes no strike (nil); `min_y` needs a target; not with `regions`. WASM `strike_target(...strike's arguments without regions, i32 enemy, f64 min_y)` |

**Statuses, skill objects, soul orbs, liveness (Familiars G6, G7, G7b, G8; proxy 58dcd25).** Spec: the "Familiars G6,
G7, G7b (A4), G8" section at the end of `BEHAVIOUR_API_SPEC.md`; the full rules in `bh_skill_api.h`. Generic, like the
calls above; the Lua Familiars proof uses all five (the Faerie's cure and Heal, the Ghost's soul steal):

| Call | Rule |
| --- | --- |
| `hod.has_status(p, status)` -> bool or nil | p has the status now: the player component's own query, any player. `status` `"poison"`, `"curse"`, `"stone"` or 0-2. nil outside a hook that runs game code here (treat as no). A bad status raises. WASM `has_status(p, status) -> i32` (1, 0, -1 no call now) |
| `hod.cure_status(p, status)` -> bool | Queued like `hod.heal`: at p's drain the status is asked again and, only if p still has it, cured by the Remedy item's own call. This machine's live player only (false for a remote one). WASM `cure_status(p, status) -> i32` (1 queued) |
| `hod.add_status(p, status [, seconds or {seconds = n}])` -> bool | Queued like `hod.cure_status`: at p's drain the game's own add path (the one a poisoning hit runs) gives p the status, with the game's checks (an immune player, `ability.38`/`39`/`40` for poison/curse/stone, stays clean; stone only where it can stand), effect and voice. `seconds` (1/60-3600) sets the timer if the status took; nil keeps the game's 30 s poison / 10 s curse and stone's none (the player mashes out); an unknown option raises; stone with seconds is cured by the engine when its time runs out (the game's clock and cure; withdrawn if it ends first, dropped at the stage's end). This machine's live player only (false for a remote one). Enemies: no call; give hits the status bit (`hod.attack_rule{add_elements = {"poison"}}`, `hod.strike` `elements`), and each enemy's own table decides. WASM `add_status(p, status, f64 seconds) -> i32` (1 queued; seconds 0 the game's; bad arguments trap; in Lua they raise) |
| `hod.hurt_self(p, amount [, opts])` -> bool (proxy after 0.8.1, spec v0.46) | Hurts this machine's own live player through the game's own damage path, the one stage hazards (reaction) and the poison tick (no reaction) use, queued for p's drain like `hod.heal`. `amount` 1-1e6 (whole HP: the game truncates). `opts`: `reaction` (default true: the number, flinch, knock-back, hurt voice, i-frames; DEF and armour abilities apply; refused during i-frames, as a hazard is), `lethal` (default false: the hit leaves at least 1 HP; true: it may kill, through the game's own death; needs `reaction`), `elements` (names or a mask of slash ... dark, so `damage_rule`s and resistances apply; statuses raise: `hod.add_status`), `from = "front"` or `"back"` (the side the hit comes from: the knock-back pushes away from it). `reaction = false` shows the number only (no flinch, no DEF, never below 1 HP). The earlier form `(p, amount, reaction, lethal)` works too. The `hurt` and `hit` events fire with **source == target** (and `by` = p): that is how a handler tells a self-hurt. Inside the hurt / hit handlers of a self-hurt the call answers false (a loop guard, logged); at most 4 per player per frame are queued. False for a remote copy, a dead player, a replay. Online: other machines see the HP change and the motion; the number may show only on the owner's machine (game check owed). For a silent cost (no number, no event, never below 1) use `hod.drain_hp`. WASM `hurt_self(p, f64 amount, opts, elements) -> i32` (opts bit 0 reaction, 1 lethal, 2 from back; bad arguments trap; 1 queued) |
| `hod.cast_skill{player = p, kind, index, level = 0, x = p.x, y = p.y, dir = p.facing}` -> handle or nil | The skill object the game's factory makes for p (e.g. Charlotte's Heal: `kind = "spell", index = 2`): no cast pose, no MP, no `cast` event, no claim sees it. `kind` a cast kind (1-11 or a name of `hod.cast_kinds`), index 0-0xFFFF, level 0-98 (0-based), dir 1 (right) or -1 (left), given to the factory as the game's facing word (0 right, 1 left; before the proxy after 0.7.3 it was passed as it was, so every object faced left); unknown fields raise. Only from p's own update on this machine; nil for a remote p, elsewhere, or when the factory makes nothing (an index the kind has no object for, the skill's resources not loaded on this stage: keep a fallback, e.g. `hod.skill_power` + `hod.heal`). The handle is a shot's (`hod.exists`, the object events). **`kind = "martial_art"` (10) -> true or nil, no handle:** p's character performs its own martial art `index` (the base `martialartsset` row) the way a pressed command does, through the game's command path: the game's MP cost, checks and payment (never spend the MP yourself). Only characters whose commands are martial arts (Jonathan, Julius, Maria, Richter, and host characters on them) and only an art one of its own commands answers; nil for any other art or character, an art it may not use, MP under the cost, a request already waiting, or a remote p. true means "placed": a state that may not be cancelled (mid-attack, hurt) still refuses it then, with nothing spent. level, x, y, dir are not used. Any handler on this machine's live player. Online: the game syncs it as a pressed art. WASM `cast_skill(p, 10, art, ...)` -> 1 / 0 (the last four unused) |
| `hod.skill_power(p, kind, index, level)` (G7b) | Now takes every cast kind (was glyph only); a heal answers a negative number |
| `hod.soul_orb(from, to, x, y)` -> handle or nil | The game's soul-steal orb from enemy `from` to player `to`, starting at (x, y). A look, not a heal: heal with `hod.heal` when `hod.exists(orb)` turns false (it arrived), with a time limit (the compiled Ghost: 180 ticks). Only from `to`'s own update on this machine. WASM `soul_orb(enemy, p, f64 x, f64 y) -> i32` (0 none) |
| `hod.exists(h)` -> bool | h is live in the engine and, for a game object (player, enemy, actor, shot), the game still has it (an orb that arrived, a shot that ended: false). nil is false; a non-handle raises. A read, any time. Handles of objects `hod.cast_skill`, `hod.soul_orb` and `hod.spawn_shot` make stay valid (their spawn events see the same handle). WASM `exists(h) -> i32` |
| `hod.preload_shot(category, id)` -> true / false / nil (proxy after 0.8.1, spec v0.45; `api` 2 on OpenHoD: `hod.preload_shot{shot = "<own shot id>"}`, spec v0.78) | Asks the game to load a skill's or shot's resources for this stage, so `hod.cast_skill` can make a skill nobody has equipped: category 0-11 (the game's skill kinds) or a cast kind name (`"soul"` is 0, `"spell"` 8: as `cast_skill` turns them), id 0-0xFFFF. Takes a few frames: keep asking `cast_skill` until it answers a handle. true: asked (once per stage per mod: asking again is free); false: 16 asks this stage already (not on OpenHoD with `mod-lists-grow`); nil: no stage or no game call possible here (`stage_start` has none: call it from the first `after_update`). Each machine loads its own: call it on every machine that casts. WASM `preload_shot(category, id) -> i32` (1 / 0 / -1) |
| `hod.actors{kind = "enemy" \| "shot" \| "actor" \| "player", max = 96}` -> `{h, ...}` or nil (proxy after 0.8.1, spec v0.45) | The live objects of that kind now, from the game's own object table: also the enemies and gimmicks placed in the level, which may never get a `spawn` event. `actor` = gimmicks. max 1-96 (OpenHoD with `mod-lists-grow`: 1-65,536, and every object without `max`). nil without a stage. A shot whose `spawn` is still queued gets the handle that event will carry. The order and count differ between machines: never use them to keep machines in step. Costs one unit per 256 table entries on top of a game call. WASM `actors(kind 1-4, i32* dst, cap 0-96) -> i32` (-1 no stage) |

`hod.cast_kinds` (cast kind -> the game's skill kind; `hod.cast_skill`, `hod.skill_power`, `hod.add_mastery`, the
`cast` event and claims): 1 `weapon` (10), 2 `subweapon` (1), 3 `soul` (0), 4 `dark_magic` (2), 5 `spell` (8), 6
`glyph` (3), 7 `spirit` (6), 8 `beast` (7), 9 `weapon_skill` (4), 10 `martial_art` (5: no object; `cast_skill` performs the character's own art), 11
`union` (9). The names `soul`, `dark_magic`, `spirit`, `beast`, `weapon_skill`, `martial_art`, `union` are new.
`hod.add_mastery` takes only `subweapon`, `glyph`, `spirit`, `beast` (another kind raises).

**Solid cells: terrain a script makes (Dana's request 1, for OoE's Cubus).** Spec: the "Solid cells" section at the
end of `BEHAVIOUR_API_SPEC.md`; the full rules in `bh_solid.h`. A filled cell is solid (0x03) for every walker
(players, enemies, items), through the game's own terrain overlay layer. Worked example: the proof
`tools/hodproxy/behaviour/proof/proof-solid-cells/main.lua` (Y forms a block that falls, stacks, stands and crumbles):

| Call | Rule |
| --- | --- |
| `hod.solid_box(owner, x0, y0, x1, y1, ticks [, shape])` -> n | Every 16x16 stage cell the box `[x0, x1) x [y0, y1)` covers (world pixels; x1 > x0, y1 > y0; at most 64 cells, 6,249 on OpenHoD with `mod-lists-grow`) is solid for `ticks` stage frames (whole, 1-3600). `shape`: `"full"` (default, the whole cell: 0x03) or `"bottom"` (the stock bottom half block 0x33: rows 8-15 solid, its top 8 px into the cell), so a block that rests on a half ledge (0x21 / 0x31, also 8 px in; `hod.cell` tells them) stands flush on it: for a block centred at (x, y) with its bottom 8 px into a cell, `hod.solid_box(s, x - 8, y - 16, x + 8, y, ticks, "bottom")` fills the cell its top half is in. Bodies can stand on a bottom cell and walk along it and off it (the game's walk check would stop on a stock 0x33 under the feet; the proxy after 0.7.3 answers its top 8 rows as air to that check while a body stands on it, so an older proxy traps a player standing on one; tried in the game). Asking again in the other shape changes the cell. An older proxy ignores `shape` and makes full cells, so read the cell back (`hod.cell` answers 0x33) before you rely on it. Only empty cells are filled (stage terrain, ledges, water and native objects' cells are never touched); a cell this owner already holds gets the new time, so call it again to refresh (ask for the rest of your time plus a margin, not 1-2 frames). `owner`: a player, enemy, actor or shot handle, or nil (the mod itself). n: the cells of the box the owner now holds (0: a stale owner, no stage, taken, or the cap). One block whose centre is snapped to the grid on both axes (on landing `y = math.floor((y + 9) / 16) * 16 - 8`, or its box spans two cells): `hod.solid_box(s, x - 8, y - 8, x + 8, y + 8, ticks)`. WASM `solid_box(owner, f64 x0, y0, x1, y1, i32 ticks) -> i32` and `solid_box_shape(..., i32 ticks, i32 shape) -> i32` (shape 0 full, 1 bottom) (owner 0: the mod) |
| `hod.solid_clear(owner [, x0, y0, x1, y1])` -> n | Empties this mod's cells of that owner (nil: the mod's own), all or those in the box. WASM `solid_clear(owner, f64 x0, y0, x1, y1) -> i32` (x0 NaN: all) |
| `hod.cell(x, y)` -> code, script or nil | The cell's attribute byte as the game's terrain queries see it (0x03 solid, 0x01 ledge, 0 empty; 0x03 off the map) and whether a script's cell is there; nil without a stage. A plain read, any handler. WASM `cell(f64 x, y) -> i32` (code, `\| 0x100` for a script cell, -1 no stage) |
| `hod.key(name)` -> bool | The key or pad button is held now (a key: or tapped since the last read; false otherwise). **On a PC with Windows** a key counts only while the game's window is in front. **On a phone** a key comes only from the KEYS button on the screen, which holds the keys that stand in a mod's options (10.8): a key written into the script alone can't be pressed there. **On Linux** a key counts only while the game's window is in front and is known by its place on a US keyboard (offline-tested only, not yet pressed on a real Linux screen). So make each key an option (section 3), and offer a pad button too. Pad buttons work on all three; on Android and Linux any pad the game reads, the touch controls included. A pad button needs no focus (proxy after 0.7.3; older: in front only) and reads this copy's pad: with the pad option `HOD_PAD=<n>` only pad n, without it any pad. `F1`-`F24`, `A`-`Z`, `0`-`9`, `NUM0`-`NUM9`, `SHIFT`, `CTRL`, `ALT`, `SPACE`, `TAB`, `ENTER`, `ESC`, `BACKSPACE`, `INSERT`, `DELETE`, `HOME`, `END`, `PAGEUP`, `PAGEDOWN`, `UP`, `DOWN`, `LEFT`, `RIGHT`; pads: `PAD_A`, `PAD_B`, `PAD_X`, `PAD_Y`, `PAD_LB`, `PAD_RB`, `PAD_LS`, `PAD_RS` (stick clicks), `PAD_BACK`, `PAD_START`, `PAD_UP`/`DOWN`/`LEFT`/`RIGHT`. Unknown names raise; keep last frame's value for presses. The recomp uses F2, F3, F4, F6, F7, F11 and the console key. WASM: `key(name, len) -> i32` 1/0 (debug view, proxy after 0.6.1) |
| `hod.collision_boxes()` -> array | The collision shapes the game registered (823C4C40) or queried with (823C5098) in the last complete frame (the older proxy: at most 1024): `{kind = "rect" \| "circle" \| "quad", x0, y0, x1, y1, cx, cy, r (circle), quad = {8 numbers} (quad), flags (raw request word: 0x2 attack, 0x8 hittable, 0x10 guard, bits 30-31 side), list, query (true: an attacker's query), owner = "player" \| "enemy" \| "other"}`. Each call keeps the capture on for 0.5 s (the first call after a pause is empty). WASM: `collision_boxes(dst, max) -> n`, 20 f64 per box: kind 1-3, x0, y0, x1, y1, cx, cy, r, flags, list, query 0/1, owner 0 other / 1 player / 2 enemy, quad's 8 or zeros |
| `hod.cells(x0, y0, x1, y1)` -> codes, cx, cy, w, h or nil | The 16 px cells covering the area (clamped to the map, ≤16384), `codes` one byte per cell, row-major, as `hod.cell` reads them. WASM: `cells(x0, y0, x1, y1, dst, max, rect) -> n` (≤ max cells, rect i32[4] = cx, cy, w, h; -1 nil) |
| `hod.ray_cell(x0, y0, x1, y1 [, classes])` -> cx, cy, code, hx, hy, or false, or nil (proxy after 0.8.1, spec v0.56) | The first 16 px cell along the segment, in order from the start's cell, that stops it: by default a non-slope code with the wall / ceiling bit 0x02 (solid and half solid blocks; 0x03 off the map), so ledges, platforms, water and slopes let it on; `classes` (256 bytes, as `cell_runs`') non-zero stops it. `hx, hy` where the segment enters that cell. false: nothing stops it (at most 4096 cells a call); nil: no stage. At an exact corner the x neighbour is taken first. WASM `ray_cell(x0, y0, x1, y1, classes, use_classes 0/1, f64 out[5]) -> i32` (1 hit, out = cx, cy, code, hx, hy; 0 none; -1 no stage) |
| `hod.cell_runs(x0, y0, x1, y1, classes)` -> runs or nil | The same cells merged into row runs by your 256-byte class string (a class per code: 0 left out, 1-127 equal neighbours merge, 128-255 one run per cell): flat `{cx, cy, n, code, ...}`, ≤4096 runs. WASM: `cell_runs(x0, y0, x1, y1, classes, dst, max) -> n` (i32[4] per run; -1 nil) |
| `hod.cell_mask(x, y)` -> kind, water, rows or nil | A `collision_shapes` cell's kind (`solid`, `platform`, `hazard`, `hazard-platform`), water and 16 row masks (rows[1] the top; bit x = column x); nil for a stock cell. WASM: `cell_mask(x, y, rows) -> i32` (0 nil, else kind 1-4 \| 0x100 water; rows i32[16]) |
| `hod.rooms(x0, y0, x1, y1)` -> runs or nil (proxy after 0.8.1) | The stage cells' room bytes over the area (the grid word's high byte: the game's room of a point, which enemy AI compares with its targets' rooms) as row runs, a flat array `{cx, cy, n, room, ...}`: equal rooms merged along a row, room 0 left out, <=4096 runs, the cells read capped as `hod.cells`'. nil: no stage map. Lua only |
| `hod.room_at(x, y)` -> room, x0, y0, x1, y1 or nil (proxy after 0.8.1) | The room byte at that point and its extent along that cell row and column (stage pixels). nil: no stage map, off the map, or no room there. Lua only |
| `hod.ai_view()` -> array (proxy after 0.8.1) | What the proxy's own enemy code decided about the room in the last complete frame, one record per enemy (<=64): `{x, y, who, handle, room = {x0, y0, x1, y1}, stock = {...}, shapes = {{label, kind = "rect" \| "point" \| "line", x0, y0, x1, y1}, ...}}`. `src` = "room": boss copies (Menace, Gergoth, Brauner, Dracula), their mapped room and labelled shapes; `src` = "engine": base clones with an AI, what their senses read this think (TARGET, SIGHT / NO SIGHT, WALL / NO WALL, LEDGE / NO LEDGE, PATROL; spec v0.64). Each call keeps the capture on for 0.5 s; the first is empty. Lua only (spec v0.63) |
| `hod.debug_feed(name [, stamp [, max]])` -> shapes, stamp (proxy after 0.8.1; `max` 1-4096: at most that many shapes) | Shapes an outside tool wrote to `<exe folder>\hodmods\debug\<name>.txt` (name 1-32 of `A-Z a-z 0-9 _ -`): `{{kind = "rect" \| "point" \| "line", x0, y0, x1, y1, color = 0xRRGGBB (absent for "-"), label}, ...}` (<=4096) and the feed's stamp; with the stamp you hold and no change: `false, stamp`; nil: no file. File lines: `rect x0 y0 x1 y1 RRGGBB label`, `point x y RRGGBB label`, `line x0 y0 x1 y1 RRGGBB label`. Looked at once a second at most. Game-sense writes `gamesense` with `play --overlay-feed`. Lua only (spec v0.65) |
| `hod.spend_mp(p, mp)` -> bool (spec §5.2; a deferred call answers `nil, handle` since v0.8) | Takes `mp` (a number above 0, at most 1e6) from this machine's own live player p at once: true when p had that much and it was taken, false when not (a remote copy, a dead player, too little MP). Raises when p is not a player. WASM `spend_mp(p, f64 mp) -> i32` |
| `hod.restore_mp(p, mp)` -> bool (spec §5.2) | Gives p `mp` (above 0, at most 1e6) through the game's own recovery (the number pops up, the other machines are told), queued for p's drain like `hod.heal`. Raises when p is not a player. WASM `restore_mp(p, f64 mp) -> i32` |
| `hod.nearest_enemy(x, y, r)` -> enemy handle, ex, ey or nil (spec §5) | The live enemy nearest to the stage point (x, y) within `r` pixels (above 0, at most 2000): its handle (made if the engine has none yet) and its position. nil: none, or no game call possible. WASM `nearest_enemy(f64 x, f64 y, f64 r, i32* out) -> i32` |
| `hod.strike_touched(h)` -> bool (spec §5.3; fixed 2026-12-04) | Whether one of the hits of the strike `h` (from `hod.strike`) took HP from an enemy (true from the next update; never for an ally strike). False for any other or stale handle. WASM `strike_touched(h) -> i32` |
| `hod.guard_box(p)` -> l, t, r, b or nil (spec §4, selectors) | The native held-guard rectangle of player p (stage pixels); nil when the game has none now. Raises when p is not a player. WASM `guard_box(p, f64* out) -> i32` |
| `hod.wall(x, y)` -> bool or nil (spec §5; there is no `dir` argument) | Whether the game's own wall probes (left, then right) find a wall at that point. nil: no game call possible here. x and y: numbers at most 2e9 away. WASM `wall(f64 x, f64 y) -> i32` (1, 0, or -1 for nil) |
| `hod.stage_size()` -> w, h or nil | The stage's size in pixels; nil without a stage. WASM `stage_size(f64* out) -> i32` |
| `hod.anchor(p, x, y, seconds)` -> bool (spec §5.3; DSS step 5, built 2026-12-01) | Holds this machine's player p with its body's middle (p.x, p.y) at (x, y) (nil or NaN: where it is now) for `seconds` (above 0, at most 600; Lua raises otherwise): after each native update the middle is set to (x, y) and the position moved with it, so movement, gravity and knock-back do not move p (`hod.anchor(p, p.x, p.y, s)` holds it where it is; for the feet on a floor use y = p.y + (floor - p.feet_y)). `hod.anchor(p)` or `hod.anchor(p, nil)` releases at once (WASM: `seconds` 0 or less releases). The latest call wins (any mod). false: a remote copy, or no memory left. WASM `anchor(p, f64 x, f64 y, f64 seconds) -> i32` |
| `hod.weapon_clip(p, clip [, weapon])` -> bool (spec §5.2; DSS step 3, built 2026-12-01) | While p swings a hand weapon, in any pose, it plays animation `clip` (0-65535) of its own sprite instead (picture and hit boxes; Alucard's held shield too). On OpenHoD before the build of 2026-12-22's fix it changed only that shield. `clip` nil or -1: native. `weapon`: only that WEPN row (-1 or left out: any). p must be a player of this mod's host character (any copy; each machine sets its own); false for another player; raises for a mod with no host character. WASM `weapon_clip(p, clip, weapon) -> i32` |
| `hod.clear_enemy_shots(p, radius [, dx, dy])` -> bool (spec §5.2; DSS step 4, built 2026-12-01) | At p's drain, marks every enemy shot within `radius` (1-256 px) of p's position plus (dx, dy) (-256 to 256) for removal, as the compiled holy barrier does. This machine's live player only. Shots of base-game enemies are only marked, their AI is not touched. WASM `clear_enemy_shots(p, radius, dx, dy) -> i32` |
| `hod.reset_attack(p)` -> bool (spec v0.61, proxy after 0.8.1; host characters) | Clears the attack bookkeeping of this machine's player p as the game's own attack reset does (attack_kind = 6, attack_phase = 3, attack_request = 6: ctrl vtable entry 122 in every template): no state change, no sound. Call it with `hod.set_state` when a script ends a native attack early, e.g. an air whip the game turned into the standing whip on landing: a plain `set_state(p, 1)` leaves attack_kind at the whip's 0 and the air states then skip the double jump; landing state 17 resets it too but plays the landing thud a second time. false for a remote copy or a fallen character; raises for a mod with no host character. Older proxies have none: test `rawget(hod, "reset_attack")`. WASM `reset_attack(p) -> i32` |
| `hod.play_motion(p, name)` -> bool (spec v0.21; host characters) | Plays the motion `name` from the mod's own character's `motions` file (at its own speed) on any copy of p. Raises for a mod with no host character, and when the name is not one of the character's motions; false when the character has fallen or the write could not be made. WASM `play_motion(p, name*, len) -> i32` |
| `hod.menu_text(slot, text)` -> bool (spec §5.9, v0.9; DSS G7, built 2026-12-01) | A retained text row, callable at any time; `text` nil withdraws it. Slots in this build: `"martial.<art>"` (art 0-63, no leading zeros): the input row of that Martial Arts page entry (Tackle is 11). Text: at most 16 bytes, each 0x20-0x7E; `{attack}` counts as one byte (the glyph of the button the save maps to attack), any other `{` raises; the page font draws 3 / 4 / 5 as down / down-forward / forward (`"345{attack}"`). false: the table is full (the older proxy: 256 rows over all mods that are on). In `api 2`: `hod.menu_text(<a martial art>, text)`. Several mods on one slot: the latest in load order wins. WASM `menu_text(slot*, slot_len, text*, text_len) -> i32` (text_len below 0 withdraws) |
| `hod.rule_uses(rule)` -> number or nil (spec §5.1) | How many hits a damage rule changed, or swings an attack rule covered, since it was made. nil: not a damage or attack rule, or withdrawn. WASM `rule_uses(rule) -> i32` (-1 for nil) |
| `hod.deferred([h])` -> bool (spec v0.6-v0.8) | Whether an action called now for object h (none: for no object) would be deferred to the owner's drain: false only inside a player's own update, for that player or no object. True in global handlers, for other players' objects, menus, object events and timers. WASM `deferred(h) -> i32` |
| `hod.rand()` -> number, `hod.rand_int(a, b)` -> integer, `hod.lerp(a, b, t)`, `hod.clamp(x, lo, hi)`, `hod.dist(x1, y1, x2, y2)` (spec §5, language helpers) | `rand`: 0 up to (not including) 1, from the mod's own seeded generator (Lua's `math.random` is removed); `rand_int`: a whole number from a to b including both (raises when a > b or the range is over 2^53). The numbers are not synchronised between machines: an owner rolls and sends the result with `hod.net`. `lerp`: a + (b - a) * t. `clamp`: x held between lo and hi (raises when lo > hi). `dist`: the distance between two points. WASM `rand() -> f64`, `rand_int(f64 a, f64 b) -> f64` |
| `hod.is_host()` -> bool (proxy after 0.7.0; WASM `is_host() -> i32`) | False only on an online guest (true offline and on the session host), right from `stage_start` on. Online, an enemy whose `think` is `instead` still runs its script on every machine, but each guest moves its copy to the position the host sends (spec "Scripted enemies online"). For identical attacks too, decide on the host and send the choice with `hod.net` (at most 4 a second; no fixed count on OpenHoD with `net-values-any`). |
| `hod.owns(e)` -> bool or nil (spec v0.74; WASM `owns(e) -> i32` 1 / 0, -1 gone) | True when this machine decides for enemy `e`: offline always; on the HoD proxy on the session host; on OpenHoD on the PC that owns `e` (R1: the nearest player's PC, which can change in a fight, so ask each time). nil when `e` is gone. Make an enemy's choices where it is true and send them with `hod.net`; an `instead` enemy's position record also comes from its owner. Where it is false the engine moves the body, not your script's variables: read `e.x`, `e.y` each think, and if the script keeps a position of its own, start every think with `if hod.owns(e) == false then c.x, c.y = e.x, e.y end`. Else its shots start away from the body on the other players' screens. The script's state isn't shared either: when `hod.owns(e)` turns true in a fight, check for floor under the enemy and let it fall if there is none. |
| WASM host-character calls (proxy after 0.6.1) | As the Lua ones: `set(p, name, len, f64 v) -> i32` (a field or value never allowed traps), `character(p, dst, cap) -> len` (0 nil), `grounded(p) -> i32` (1/0, -1 nil), `native_off(p, group, len, off 0/1)`, `motion_map(p, i32 pairs {id, anim}, n 0-512)` (n 0: all back; the older proxy: 16), `mute_native_voice(p, on)`; `get_num` reads host fields (`velocity.x`, `move.*`, the template's). Results 1 done / 0 not |
| WASM enemy and shot calls (proxy after 0.6.1) | As the Lua ones, tables as arguments (NaN or -1 = not given): `enemy_move(e, vx, vy)`, `enemy_path(e, speed, flying, dst) -> 1 walk / 0 wait / 2 end / -1 none` (vx, vy: two f64 at dst; Lua `hod.enemy_path(e [, speed [, flying]])` -> vx, vy, "walk"/"wait"/"end" or nil: one frame of the patrol path the level links to the mod's own live enemy, call it once a think; speed px/s, 0 the path's own), `enemy_kill(e)`, `enemy_boss_start(e)`, `enemy_shot(e, id, category, x, y, power, attributes, marker)` (x, y NaN: the enemy's), `enemy_sprite(e, has, anim, flip, shown, palette)` (has bits 1 anim, 2 flip, 4 shown, 8 palette), `shot_move`, `shot_place`, `shot_end(s, die)`, `shot_mode(s, 0/1 beside/2 instead)`, `shot_keep(s, on)`, `shot_sprite(s, has, anim, flip, shown, rotation, scale_x, scale_y)` (has adds 16 rotation, 32 scale_x, 64 scale_y, 128 hide_layers), `spawn_shot(s, kind, id, x, y, dir 0 = s's, level -1 = s's) -> shot` (`api` 2 on OpenHoD: `kind` may be a `shot` value of the mod's own shot, `id` 0; `spawn_shot` only for a category 11 shot, spec v0.78), `shot_owner(s) -> handle`, `decl_id(h, dst, cap) -> len`. `on` takes `think` `v(iF)`, `dying` `i(i)` (-1 no answer, else ticks \| 0x10000 beside \| 0x20000 instead) and `shot_think` `v(iF)`: a WASM handler gets every declaration of its mod (no filter: `decl_id` names it) |
| WASM object and character events (proxy after 0.6.1) | `on` takes `spawn`, `remove`, `death`, `revive` `v(i)`, `hit` `v(iiFi)` (attacker or 0, target, hp_lost, elements) or `v(iiFii)` (also the strike that made it, or 0), `character_spawn` `v(i)`, `state_enter` / `state_exit` `v(ii)` (state: native number, script state -(index + 1)), `land` `v(i)`, `display` `v(iiii)` (p, state, a, b; -1 nil). No filters: `kind(h) -> i32` gives 1 player, 2 enemy, 3 actor, 4 shot, 0 nil/gone; character events come only for the mod's own character. |
| WASM answered events, input, draw_body, net (proxy after 0.6.1) | `on` takes `hurt` `v(iiFiii)` (target, source, amount, elements, status, by; 0 nil), `attack` `v(ii)`, `mp_gain` `v(iFi)`, `mastery` `v(iiii)`, `input` `v(iiii)` (p, held, pressed, released), `draw_body` `v(iii)` (hod_init only; a notice). Answer inside the handler with `answer(key, len, f64 v) -> i32`, Lua's table fields one call each: hurt `amount` / `cancel` / `strip_status` / `absorb`; attack `add_elements` / `scale` / `cancel`; mp_gain `amount`; mastery `points`; input `buttons` / `pressed` / `released` / `consume` (masks as numbers, booleans 0/1; 1 taken, 0 ignored; taken only if the handler ends cleanly; outside such a handler or an unknown key traps). `net_on(name, len, fn v(ii) sender value, order)` = `hod.net.on`. `subweapon_cost` `v(iiF)` (v0.35; player, item, cost; answer key `cost`, see the modifier stat). `on_miss(name, len, fn, order, miss)` = `on` for `cast` / `item_use` / `pickup` with Lua's `miss=` (0 native, 1 handled, 2 refuse; hod_init only). Never emitted (no WASM either): `character_off` |

Cells go by themselves when their time is used, their owner goes (a shot ends, an enemy is removed), their mod is
turned off, the stage starts or ends, or the mod is unloaded: none can be left behind. Caps on the older proxy (OpenHoD has none): 64 cells per mod, 256 in
all; each stage's use is logged (`<mod>: solid cells this stage: ...`). Each machine runs its own scripts and fills its
own cells (nothing is synced; a glyph cast runs the script on every machine). For a falling block's floor probe use
`hod.floor_push(x, y + 9)` (it also sees every solid cell, so it finds a landed block below), or keep your own list of
landed blocks for an exact "block directly below" test, as the proof does.

**The floor below a point (no `hod.floor_below`, dropped in spec v0.45):** one `hod.cells(x, y, x, y + range)` call
reads a 16 px column (`codes`, one byte per cell, top down); the first cell whose code is a floor (the collision-bit
table) is the floor's cell, then `hod.floor_push(x, cell_top + 15)` gives the exact surface on a slope or half block:

```lua
local function floor_below(x, y, range)
  local codes, cx, cy = hod.cells(x, y, x, y + range)
  if not codes then return nil end
  for i = 1, #codes do
    if codes:byte(i) ~= 0 then   -- a collision cell: test its floor bits here if water or hazards matter
      local top = (cy + i - 1) * 16
      return top + 15 + (hod.floor_push(x, top + 15) or 0)
    end
  end
end
```

**Debug and modder tools (Behaviour API follow-up B; HoD proxy and tools after 0.7.3).** Spec: the "Modder tools, as
built" section at the end of `BEHAVIOUR_API_SPEC.md`; the full rules in `bh_debugdraw.h`, `bh_inputsup.h`,
`bh_trace.h`, `bh_record.h`, `bh_debugx.h`, `bh_reload.h`, `bh_wasmtrace.h`. Turn the mod's **Debug** option on in the
Mod Loader for the calls marked *debug*: with it off they do nothing and return false / nil / 0, so a mod can ship with them
left in (the draws and `watch` even before any argument check; `record`, `mark` and `measure` still raise or trap on
bad arguments). The others work in any mode. Watch the output in the Mod Loader's
**Mod log...** (live, filtered by mod, level and text; the last 5 starts' logs: `hodproxy.log`, `hodproxy.1.log` ..
`hodproxy.4.log`; OpenHoD writes no such file: the lines stand in the game's own log, `logs\OpenHoD*.log`, after `openhod: `). Log lines carry the tick and the owner (`t=1234 p1`, `-` for none). Examples:
`examples/script_features/debug_tools`, `input_tools`, `offline_test`, `debug_inspect`.

**Script debug panel (spec v0.71; proxy builds after 2026-12-12).** The engine's own text panel for **Debug** mods
only: **CTRL + INSERT** (the game's window in front) or **both stick clicks held 1 s** on the pad steps closed → the
first Debug mod → the next → ... → closed. It shows, for the selected mod, at the right of the screen (x 972-1272,
from y 64, 5x7 capitals on a dark backing, screen space: still while the view scrolls): a header (id, `lua` / `wasm`,
the mods' order, the handlers' CPU in the last complete frame, on / OFF), the newest 6 engine lines about the mod
(errors red, stops and turn-offs yellow, reload results cyan; kept from the start even with the panel closed, so an
error before you open it still shows), the newest 4 handler entries (`t=<frame> <event> x<n>`, recorded only while the
panel shows that mod), the 5 costliest handlers of the last frame (`<event>[#n] <ms> ms max <ms> x<calls>`) and up to 8
watch rows (`hod.watch` / `hod.debug.watch`; dimmed when not set in the last 60 frames). It works while the mod is off
(after an error). No globals browser: name the values you want with `hod.watch`. Nothing is sent online. With no Debug
mod in the start it costs one atomic read a frame; the pad hold also presses the right stick click (the camera zoom,
once) and toggles a hitbox overlay set to its pad hold.

| Call | Rule |
| --- | --- |
| `hod.debug.box(box [, color [, opts]])` or `hod.debug.box(x, y, w, h [, color [, opts]])` -> bool *debug* | A rectangle's outline this frame; `box` `{x0, y0, x1, y1}` (`hod.collision_boxes`' boxes), `{x = , y = , w = , h = }` or a list `{x, y, w, h}`. `opts.fill` 0-255 (a see-through fill of that alpha), `opts.width` 1-16 px. WASM `debug_box(f64 x, y, w, h, i32 color, i32 flags, f64 width) -> i32` |
| `hod.debug.line(x1, y1, x2, y2 [, color [, opts]])` -> bool *debug* | `opts.width` as box's. WASM `debug_line(f64 x1, y1, x2, y2, i32 color, i32 flags, f64 width) -> i32` |
| `hod.debug.point(x, y [, color [, opts]])` -> bool *debug* | A 3x3 square; `opts.size` 1-32 px. WASM `debug_point(f64 x, y, i32 color, i32 flags, f64 size) -> i32` |
| `hod.debug.text(x, y, str [, opts])` -> bool *debug* | Printable ASCII, at most 128 characters (lower case drawn as upper case), top-left at x, y; `opts.color`, `opts.scale` 0.25-8 (1: 5x7 letters, 6 px apart). WASM `debug_text(f64 x, y, ptr, len, i32 color, i32 flags, f64 scale) -> i32` |
| `hod.debug.watch(name, value)` -> bool *debug* | "name: value" in the mod's column of an on-screen table (top-left; up to 32 names, first watched first; a value prints as `hod.log` prints it, at most 48 characters). Lasts one frame: call it each frame. WASM `debug_watch(name, len, text, len) -> i32` |
| `hod.watch(name, value)` -> bool *debug* | Keep `value` as the script debug panel's row `name` (no draw; spec v0.71): any handler may call it. `name` 1-23 bytes (else an error); rows shared with `hod.debug.watch` (32 a mod); `value` formatted as `hod.log` does, cut to 48 characters. true when kept; false (no work past the name check) unless the mod is in debug mode and the panel shows it now, so call it every frame. Cost 8 instructions + 4 a character when kept. WASM `watch(name, len, text, len) -> i32` (1 kept; a name outside 1-23 bytes or a text over 4 KB traps) |
| Draws' common rules | `color` 0xRRGGBB (opaque) or 0xAARRGGBB, default white (WASM 0: white). `opts.space` "world" (default: stage pixels, as `p.x` / `p.y`) or "screen" (1280x720 of this machine's camera, 0, 0 top-left; off 16:9 the largest 16:9 part, in the middle). WASM `flags` bit 0 screen space, bits 8-15 box's fill alpha; width / size / scale 0 = default; bad lengths trap. Only from a player's own update (elsewhere false), drawn over the game, this frame only; at most 256 a frame per player (each text one), on the older proxy within the draw list's 512 draws and 2048 quad corners (past them false and one limit line). Needs the debug font art, which the Mod Loader serves when a script mod with Debug on is enabled; false until the stage has it loaded |
| `hod.debug.fields(h)` -> `{{name, value, writable}, ...}` | Every catalogue field of h's kind that `hod.get` reads, in catalogue order, its value now (nil: not readable now) and whether `hod.set` may write it for this mod now. A player: the player fields and `equip.0`-`14`, plus for the mod's own host character its template's fields, `velocity.x/y`, `grounded`, `crouching`, `seat`, `move.*`. An enemy or shot: the engine's names, then its base's and declaration template's catalogued fields. An actor: `{}`. At most 128. A non-handle raises. WASM `debug_fields(h, dst, cap) -> i32` (JSON `[{"name":"hp","value":100,"writable":false},...]`, at most 4 KB, a cut list ends "..."; written only when it fits; returns its full size; a non-handle traps) |
| `hod.debug.hooks(base)` -> `{base, module, entries = {{name, status}, ...}}` or nil | A character module's fingerprinted functions (`constructor`, `try_hurt`, `no_floor`, `martial_query`, `voice_silent`, `start_motion`, `slot_accept`; one the template lacks is left out): "ok" / "missing" / "unchecked". Checked in a host seat's clone first (`module` "seat 13"), else a base-game player's module met this start ("player module"): met by an `air_jumps` / `can_kick` / `air_backdash` modifier, a template field read (`hod.trace` of `state`, `grounded`...; `hod.input.hold_for`'s `when`) or base-module `motions` on a player of it (other modifiers, `jump` included, don't); "unchecked" with "not in memory". On a title-update base module (Soma, Charlotte, Shanoa, Jonathan, Alucard, Axe Armor) only `constructor` and `try_hurt` have fingerprints: the others read "unchecked". `base`: "host:<template>", "<template>" or "dll<Name>.dll" (any case). nil: no such base. `hod.debug.hooks()` -> the list of bases. WASM `debug_hooks(base, len, dst, cap) -> i32` (JSON; len 0: the bases `["host:simon",...]`; -1: no such base) |
| `hod.debug.stats()` -> table | `{handlers = {{name, runtime, calls, last, max, total, cpu_last, cpu_max}, ...}, memory = {used, cap}, limits = {handlers = {used, max}, timers, watches, measures} (no `max` for handlers and timers on OpenHoD with `mod-counts-grow`: any number), queue = {queued, evicted, refused, dropped}, overruns, limits_hit = {...}}`, counted for the start. `name`: the event ("#2" for a second handler of an event), "timer", "hod_init"...; 80 rows, the last "other". Instructions in budget units (Lua instructions, WASM gas / 50), CPU in ms. WASM `debug_stats(dst, cap) -> i32` (JSON, at most 16 KB, `"cut": true` when cut; returns its full size). In debug mode each stage end also logs one `stats:` line (the three costliest handlers, memory) |
| `hod.debug.mark(name)` -> bool, `hod.debug.measure(name)` -> instructions, cpu_ms or nil *debug* | The span since `name`'s mark in the same handler entry (the mark is then closed). 16 names a mod, 1-23 characters (a 17th: false / nil and one limit line). Each stage end logs `<mod>: measure <name>: n=.. instructions min/avg/max .., cpu ms ..`, then resets. WASM `debug_mark(name, len) -> i32`, `debug_measure(name, len) -> f64` (instructions only; NaN: no mark or Debug off) |
| `hod.debug.net([on])` -> bool *debug* | `on` (default true): every net message this mod sends (sent or not, and why) or receives on this machine goes into the log; what is sent does not change. Returns the new state (false with Debug off). WASM `debug_net(on) -> i32` |
| `hod.debug.record{player = p, events = {...}, ticks = n}` -> bool *debug* | Records what the mod's handlers get for p over p's next n updates (1-600, default 60; 0 ends it): each event in `events` (all when left out) whose arguments hold p or no player, its arguments, the fields of p the handlers read (at most 32 a step) and, for `input` and `hurt`, the game's answer. `player` defaults to the event's player. Lines `record <n>: {...}` in the mod's log (begin, steps, end); ends at 600 updates, 256 KB, a new call (one per mod), a stage start or end, p made anew, or the mod going off. false: Debug off or 8 recordings already. Unknown keys and event names raise. WASM `debug_record(p, events, len, ticks) -> i32` (events comma-separated, "" every event). `hodtools test --from-log` turns it into a test |
| `hod.input.history(p [, n])` -> `{{held, pressed}, ...}` or nil | The last n (1-16, default 16) reads of this machine's player p, newest first, as the native update saw them (after the `input` handlers, suppress, holds and inject). `{}` before p's first read; nil for a remote player. WASM `input_history(p, out, n) -> i32` (n 1-16; out: n pairs of u32 held, pressed; the count written, -1 not this machine's player) |
| `hod.input.inject(p, buttons, reads)` -> bool | For p's next `reads` reads (0-3600) the `buttons` bits are added to held, to pressed on the first read where the previous one didn't hold them, and to released on the read after the last. The latest call wins (any mod); 0 buttons or 0 reads ends it. Ends like `hod.input.suppress`. false: not this machine's player, or no room. WASM `input_inject(p, buttons, reads) -> i32` |
| `hod.input.hold_for{player = p, first = "jump" \| mask, with = "down" \| mask, window = n, when = {airborne = true} \| {states = {...}}}` -> handle or nil | While `when` holds for this machine's p (airborne, or its state one of 1-8 states; OpenHoD from 2026-12-23: 1-54), a press of `first` without `with` held is held back up to `window` (1-3) reads: the game gets both on the read `with` arrives, else `first` alone after the window (never lost, never doubled). "jump" is 0x10, "down" 0x8; `first` and `with` share no bit. `when` is required (a ground press is never delayed). nil: not this machine's player, or 16 holds (OpenHoD: no count). Lasts until released, p is made anew, the stage starts or ends, or the mod goes off. The jump kick's input-order fix (`input_tools` example). WASM `input_hold_for(p, first, with, window, airborne, states, nstates) -> i32` (airborne 1 with nstates 0, or airborne 0 with 1-8 i32 states; 0 refused) |
| `hod.input.release(handle)` -> bool | Ends a hold (true when it was live); a held-back press reaches the game at the next read. WASM `input_release(handle) -> i32` |
| `hod.trace{player = p, fields = {...}, state = true, next_state = true, ticks = n}` -> bool | One log line after each of p's next n updates (1-600, default 60; 0 ends it): `trace -: hp=88 state=11 ...`. At most 16 fields (`state`, `next_state` count): `hod.get`'s player reads (not the stat totals `int`, `atk`, `weapon_atk`, `str`, `def`, `lck`, `con`, `mnd`: they raise), the mod's host character's fields, and the character module's template fields (`state`, `next_state`, `motion`, `air_mode`, `air_jumps_used`, `in_water`, `grounded`...), native players too. A field it can't read shows `nil`. Any player, remote copies too; one trace per mod and player; false: 16 traces already. Not debug-only (the log cap applies). WASM `trace(p, names, len, ticks) -> i32` (names comma-separated, at most 384 bytes) |

**Which handler a time stop cut: `hod.last_stop()` / `hod.clear_stop()` (Lua only).** A Lua handler past 20 ms of
CPU is stopped and its event answers as declared; the 3rd stop within 10 s turns the mod off. `hod.last_stop()` -> nil
or `{why = "time", handler, nth, ago, cpu_ms, count, recent}`: the mod's latest such stop, kept until
`hod.clear_stop()` (-> true when there was one). `handler`: the event (`"after_update"`), `"timer"`, or the engine-run
global, as `hod.debug.stats` names it; `nth`: which `hod.on` handler of that event (1 = the first; absent when not a `hod.on` handler, e.g. a timer);
`ago` seconds since; `cpu_ms` the cut entry's CPU; `count` stops since the last clear; `recent` stops in the 10 s up to
it (1 or 2). A stop inside a nested entry is recorded under the outer entry. Field writes and `hod.vars` values made
before the stop stay, so repair them. Local to this machine (it measures this machine's CPU): repair local state and
log; don't change synced state because of it. No WASM twin: a WASM time stop turns the mod off at once.

**Reading the stage is dear on Android and Linux.** `hod.cells`, `hod.cell_runs` and `hod.rooms` cost about 100 times
more a cell there than on Windows. One call for a whole view (some 4,600 cells on a phone) can take more than the 20 ms by
itself, so three frames of it get the mod turned off; `hod.room_at` and `hod.actors` are dear too. Don't read a whole view in
one call or every frame there: read 8 x 8 cells at a time, a few such pieces a frame, keep the answers, draw or decide
from what you kept, and read the kept pieces over again in turn (cells change with doors). Forget them at `stage_start`. The Hitbox overlay
does this (`tools/modloader/builtin/hitbox-overlay/hitbox_overlay.lua`, "pieces"). `hod.data("options")._system` names the
system, for a mod with options.

**What counts toward the 20 ms (proxy after 0.8.1, spec v0.53).** The script's own CPU: Lua or WASM work and the
engine calls it makes. Not counted: lock waits and the game's sound calls (`hod.sound`, `hod.stop_sound`,
`hod.sound_playing`, `hod.music`), which do the game's work on the handler's thread (a cue start looks the cue up in
every loaded bank; about 10 ms was measured for a mod's own bank). Instead they have 4 ms of the game's sound work a
frame per mod: past it `hod.sound` answers false (and `hod.music` nil) without playing, so queue the rest for the next
`frame`; each stage end logs what the calls cost (`sound calls this stage: n, average .. ms, longest .. ms`). With an
older proxy (0.8.1) they count toward the 20 ms: start at most one cue per handler call and queue the rest. Each stop logs
`<mod>: handler stopped by the CPU time guard (n of 3 within 10 s): <handler> #<n>, script CPU <ms> ms, game sound
calls <k> (<ms> ms, not counted)`, and the Mod Loader shows the last start's stops under the mod. `hod.debug.stats()`
gives each handler's CPU; there is no clock a script can read inside a handler. There is no `hod.time()` either (it is
not in the engine, so the autocomplete file `tools/hodlib/luals/hod_api.lua` has no entry for it): for game time, count
`tick` events (60 a second) or add up the handlers' `dt`.

**Log caps.** What the mod logs (`hod.log`, `print`, traces, records) has 64 KB a start (1 MB in debug mode); the
engine's lines about the mod (refusals, limits, stops) have their own 16 KB, so a chatty script never hides them.
Lines that say why a mod stopped (time stops, errors, traps, "turned off") always get through (proxy after 0.8.1), and
at each stage end a line `<mod>: N log lines dropped this start (script log cap: a, engine log cap: b)` counts what
the caps dropped.

```lua
hod.on("frame", function()
  local s = hod.last_stop()
  if s then
    hod.log("warn", "cut: " .. s.handler .. " #" .. tostring(s.nth) .. " (" .. s.count .. ")")
    -- repair here
    hod.clear_stop()
  end
end)
```

**A handler's own clock: `hod.cpu_ms()` (debug mode only; proxy after 0.8.1, spec v0.57).** The script CPU this
handler entry has used so far, in ms: the clock the 20 ms guard reads (lock waits and the game's sound calls left out).
Time a loop with two reads and log the difference. nil outside debug mode (WASM `cpu_ms() -> f64`: NaN), so a shipped
mod can't branch on its own speed (a slower PC, or online, would play differently).

**WASM tracebacks.** A trap logs up to 16 frames, innermost first: `at <name> [func n] @0x<file offset>
<file>:<line>`. Names come from the module's name section (else `func[<index>]`); `file:line` needs a source map
beside the script, `files/behaviour/<id>.wasm.map` (at most 1 MB, the single-line form wasm tools write, e.g.
emscripten's `-gsource-map`; a bad map is logged and ignored). A mod with Debug on runs on wasm3, so it always gets a
traceback; the compiled tier records none and says to turn Debug on.

**Reload without restarting.** With Debug on, the Mod log dialog's **Reload** takes the mod's `.hodmod` as it is now
in the Mod Loader (rebuild it or Add it again first) and the running game loads its new scripts and data: at the next
stage start, or at once (the next global frame) when the block says `"reload": "now"`. The store and everything the
start declared stay. The game answers in the log (`<mod>: reload <n>: done / refused / failed ...`), shown in the
dialog. Refused, old scripts running on: online, Debug off, a changed manifest (new scripts or data files, rows, items,
enemies, characters, motions, pure functions, the Debug switch: the message names it), host characters, pure
functions. `"now"` with base-module `motions` waits for the next stage start.

**Hot reload (spec v0.70; proxy after 0.9.0).** The same Reload, made safe to use in a loop while the game runs:
- **From the command line:** `hodtools reload <mod id>` asks the running Mod Loader for the Reload and prints the
  game's answer; `hodtools reload <mod id> --watch <the mod's .hodmod or folder>` does it 0.5 s after each save (at most
  once a second) and prints every answer until Ctrl+C. For changes to show during a stage, give the block
  `"reload": "now"`; a `"stage"` mod changes at the next stage start.
- **A broken version never stops the running one.** Before anything is swapped, the new Lua scripts are compiled, the
  JSON data parsed and the WASM modules checked: a syntax error, bad JSON or a broken module is *refused* and the old
  version keeps running, globals and all. An error while the new version starts (its top level, `hod_init`,
  `on_reload`), or a new script that needs a game hook the start didn't install (a first use of `hod.strike`, a new
  `hod.sprite` path), is undone, store writes included, and the **last good version starts again** (log: `reload <n>:
  failed: ...: the last good version runs again`). The result also shows for 5 s on the yellow line at the bottom left
  of the game screen (Debug on).
- **Keeping state across a reload (Lua):** globals start again from the new top level unless the mod carries them:
  ```lua
  function on_unload()            -- old version, just before it goes
    return {kills = kills, phase = phase}
  end
  function on_reload(old_state)   -- new version, after its top level (old_state nil if nothing carried)
    if old_state then kills, phase = old_state.kills, old_state.phase end
  end
  ```
  Only plain data carries: nil, booleans, numbers, strings and tables of those (nested ≤32 deep, ≤65,536 entries,
  ≤1 MB, no metatables). A function, handle or cycle in it, or an error in `on_unload`, gives `old_state = nil` and a
  log line; the reload still happens. `on_reload` never runs at a normal start. WASM modules reload by the same rules
  but carry nothing: keep what must survive in the store.
- **What a reload clears:** every handler, timer, draw, modifier, claim, held rule, handle, menu row, `hod.shared`
  value and live sound of the mod. Players, enemies, the store, rows, items, sprites and textures stay. A `"stage"`
  reload is followed by `stage_start`, so set-up done there runs again; after a `"now"` reload nothing is re-sent, so
  re-apply what the mod needs (modifiers on players: `hod.players()`) from the top level or `on_reload`.
- **Never online:** a reload is refused on any machine playing online (host or client); the running scripts stay.

**`hodtools test`: run a mod offline.** `hodtools test <mod folder | file.hodmod> [--tests DIR] [--test NAME] [-v]`
runs every `tests/*.json` (in the mod's folder; for a `.hodmod` the `tests` folder beside it, or `--tests`) in the real
behaviour engine with a mock game and one local player (player 1), each test a fresh load in debug mode. It prints
PASS / FAIL per test with why, the calls the mod made, its log and budget lines (`-v`: every step and each handler's
stats), and exits 1 when a test fails. Net messages loop back as received. An `input` step works as in the game: the handlers, then
`hod.input.suppress`, `hold_for` and `inject`, and the read is kept for `hod.input.history`. A mod with `needs_features` runs in
OpenHoD's engine (`hodmod_test2.exe`), and so does a format 2 mod (behaviour API 2): `hod.item` and `hod.character` find the game's things by `game:` name or UUID
and the mod's own items by name; `hod.clear_stage`, `hod.spawn_enemy`,
`hod.grab`, `hod.grab_offset`, `hod.throw` and `hod.release` are logged as calls with plain answers (no enemy is made:
`hod.spawned` stays pending, `hod.enemy_info`, `hod.things` and `hod.held` find nothing). A test file:

```json
{"name": "hits under a third of max HP are halved",
 "fields": {"hp": 150, "hp_max": 200},
 "data": {"<data name>": {}},
 "stage_start": true,
 "steps": [
  {"event": "hurt", "amount": 40, "expect": {"amount": 40, "cancel": false, "no_log": ["halved"]}},
  {"event": "update", "repeat": 5},
  {"event": "input", "held": 16, "pressed": 16, "fields": {"hp": 50},
   "expect": {"held": 24, "pressed": 24, "log": ["Down + Jump"], "calls": ["strike power=75"]}}]}
```

- Top level: `name`; `fields` (player 1 at the start: catalogue player fields such as `hp`, `hp_max`, `mp`, `x`, `y`,
  `facing`, `character`, `is_local`; template or host fields such as `state`, `next_state`, `grounded`; the mock's
  own `floor_push`, `wall_left`, `wall_right`, `ceiling_push`, `atk`, `int`, `skill_power`, `status.0`-`2`,
  `stage_w`, `stage_h`, `mastery.N` (`hod.mastery`'s points of skill index N, default 0), `owned.T.I` (`hod.owned` of
  item kind T index I); values a number, true / false, null, or an item's name: `"equip.3": "boots"`); `data` (a data file replaced for this test);
  `stage_start` (a stage_start before the first step, default true); `steps` (1-10000). `skipped`, `recorded` and `format` are notes. Other keys are refused (`"store"`
  too: no store offline).
- A step: `"event"` one of `update` (`dt` seconds, default 1/60; `repeat`, default 1), `input` (`held`; `pressed`,
  default held; `released`, default 0), `cast` (`item`: the name of the skill the player uses, such as `"blade"` or
  `"game:subweapon/knife"`; `level`, default 0; `x`, `y`, `dir`: where it leaves the hand; answered "handled", the scripts get
  `cast_fire` at the next update), `hurt` (`amount`, `elements`, `status`; `of` 1-99: that enemy is hurt instead of
  the player, `by` 1: by the player), `hit` (`of`, default 1; `hp_lost`; `direct` 1: by the player itself, not a weapon;
  its handlers run at the next update), `stage_start`, `stage_end`, `spawn` (a host character's), `state` (`phase`
  "enter" / "update" / "exit", `base`, `other`, `dt`); `fields` set before it; `expect`.
- `expect`: for cast `result` ("handled", "refuse", or "native": the game makes its own), for input `held` / `pressed` / `released` / `consume`, for hurt `amount` / `cancel` (the answer after the
  chain); `fields` after the step; `calls` / `no_calls` (text found in one of the step's calls, e.g. "strike
  power=75", "set next_state=38", "sound <cue>"); `log` / `no_log` (text in one of the step's log lines); `"off":
  true` when the mod must go off at this step (else going off fails the test).

**Recording -> test.** In the game with Debug on, call `hod.debug.record{...}` (above), then
`hodtools test <mod> --from-log <log> [--record N] [--out tests/NAME.json] [--no-log]`: each update of the
recorded player becomes an `update` step, each `input` or `hurt` its own step with the fields the mod read set
before it and the game's answer as `expect`, and the mod's log lines as expected `log` (`--no-log`: none). Events
the runner can't drive (hit, attack, cast, an enemy's...) go under `"skipped"`. `--record N` picks a recording
(default the mod's last in that log); the default output is `tests/recording_<n>.json`. The log is the game's own (`logs\OpenHoD*.log` on OpenHoD)
or `hodproxy.log`, as it is.

**Drawing helpers (2D and 3D).** `examples/draw_helpers/` is a library on `hod.draw_quads` / `hod.draw` (no proxy
change). Full reference and costs: its `README.md`.

- **Files:** `hoddraw.lua` for Lua (copy it in as a script, then `local D = require("hoddraw")`); `hoddraw.h` for C
  compiled to WASM (header only, no C library; start with 1 MB of memory).
- **Batches:** `D.batch(sprite, frame, opts)` collects quads of one frame and draws them with one `draw_quads` call
  (`b:flush()`).
- **One budget:** `D.frame{limit = 2000}` at the start of each drawing handler call. Everything counts against it.
  Quads past the limit are cut and counted, and the next frame lowers the detail.
- **2D:** rect and gradient, line, beam, circle, glow, ring/arc/pie, convex polygon, n-gon, star, strip/polyline
  along a path (tiled and scrolling textures), trails and afterimages from `hod.body_history`, particles (at most
  512, budgeted), debug-font text in world or screen space, easing and tweens, and a seeded random source.
- **3D:** cube, crystal/octahedron, sphere, torus, plane, cylinder and custom meshes (y up, faces counter-clockwise
  from outside); a perspective camera (`focal / (distance - z)`) or an orthographic one; light-direction shading,
  flat or smooth; an additive rim glow. `D.render` culls back faces (or draws only them: `faces = "back"`), sorts far
  first, and splits each face n x n.
- **Limits it works inside:**
  - no depth buffer: one depth for each `draw_quads` call, so meshes are drawn in painter's order;
  - affine textures, hidden by splitting faces;
  - u/v 0..1 (the helpers clamp, and split tiled strips where the texture wraps);
  - corners clockwise on screen;
  - draws only from a player's own update.
- **Example:** `crystal_spell/`, which uses its own textures through `assets.textures` and `hod.texture`.

### 10.4 Engine kinds: `collision_shapes`, `gimmick_tags`, `menu_icons`, `menu_labels` (any mod)

**A format 2 mod writes** `levels.collision_shapes` and `levels.gimmick_tags`, and a character's `slot_icons` and `slot_names` (2A.6). The names here are format
1's, in `behaviour`. "Needs `hodkinds 1`" and the like are marks of the HoD proxy; OpenHoD has them all.

Tables the markup fills and the game's engine applies natively (no script). Spec v0.28 "level and menu kinds"; the loader's code: `tools/hodlib/kinds.py`.
Enhanced Level Editor Features (`collision-shapes`) is the worked example: its six half and quarter blocks, one-way pieces, water hazards and
player-only ledges and stairs, and the HIDE / AUTO / DOOR / SWON mirror tags, are `kinds.ELEF_SHAPES` / `ELEF_TAGS` (the mod itself is
format 2, with these in its `levels` block, 2A). It is part of OpenHoD: nobody turns it on there.

| Key | Rule |
| --- | --- |
| `collision_shapes` | any number of `{"id", "name"?, "kind", "rects" \| "mask" \| "height", "water"?, "default_code"?}`. `id` `^[a-z0-9][a-z0-9-]{0,39}$`, unique in the mod. `kind`: `solid`, `platform`, `hazard`, `hazard-platform`; one-way (need `hodkinds 4`): `oneway-wall-right` (stops bodies going right), `oneway-wall-left`, `oneway-ceiling` (stops them going up), `oneway-floor` (jump up through it, no dropping down); `player-only` (needs `hodkinds 4`): no body but `"alias"`, a stock one-way floor or floor slope code (1, 9, ...: `kinds.ALIAS_CODES`) the player stands on and enemies don't see. `walls` is refused (not built). `rects`: 1-16 `[x0, y0, x1, y1]` in the 16×16 cell, ends exclusive; or `mask`: 16 strings of 16 `#`/`.`; or `height`: the id of one of the block's `pure` entries of kind `cell_height`, which makes the body at the start (the same body rules; a refused body or a failed function makes the shape act like its stock code, with a log line; needs `hodkinds 3`; the Level Editor shows a hatched placeholder); exactly one of the three (`player-only`: none; one-way kinds: not `height`). Bodies: each column is seen by halves (a half counts when 4+ of its 8 rows are body); v1 bodies are exactly empty, full, rows 0-7 or rows 8-15; v2 bodies (free heights) are any body whose every column lies within 4 rows of its halves view and back, and need a HoD proxy with `hodkinds 2`; columns 0-7 alike by halves and 8-15 alike; not empty, not the whole cell (one-way kinds and a `hazard` with `water` may be). `water` (bool) only with `solid` / `platform` / `hazard` (water + hazard: OpenHoD builds with `water-hazard` only; a start whose levels use it is refused elsewhere); `hazard-platform` has no rows-8-15 column. `default_code` 0x11-0x1F only for levels made before shapes had ids (two enabled mods with one code stop the start). `slopes` is reserved (v3) |
| `gimmick_tags` | any number (at most 255 in a start of all mods together, except on an OpenHoD build with `level-tables`; the rest stay plain mirrors) of `{"gimmick": "warpMirror", "tag": 4 printable ASCII, "draw"?: bool (true), "activation"?: "prompt" \| "touch" \| "switched" (off until the gimmick it is linked under switches it on; needs `hodgates 1`), "prompt_text"?: group << 16 \| line}`. The tag is word 3 of the mirror's params (big-endian); `prompt_text` must be in the game's text table |
| `menu_icons` | ≤5 `{"slot": "enchanted", "characters": [2, 12-15] (1-5, not 1 Soma; or a character reference `{"character": UUID, "as": "id"}` of the mod's own: use it for every added character, OpenHoD refuses a bare 12-15 here and in `menu_labels`), "frame", "dim_frame"}` (frame numbers, or a frame named `"<values id>/<key>"`, e.g. `"card-icon/card_frame"`: the number a resource recipe of the mod computes (card-icon-art), worked out at each Start; the mod needs no card-icon feature for it) |
| `menu_labels` | ≤10 `{"slot": "rb" \| "enchanted", "characters": [2, 12-15] (1-5, not 1 Soma; or a character reference `{"character": UUID, "as": "id"}` of the mod's own), "text"}`: the equipment list's header for that slot while that character is equipping (the game's own: RB "Personal Skill", Enchanted "Enchantment Soul"). `text`: 1-24 printable ASCII characters, no space at either end. Needs a proxy with `hodlabels 1`; an older one shows the game's headers (a Start summary line says so, the start goes on). E.g. `[{"slot": "rb", "characters": [12], "text": "Action Card"}, {"slot": "enchanted", "characters": [12], "text": "Attribute Card"}]` |

Shapes are identified as `<mod UUID>/<shape id>`. A level gives each shape a room uses a code 0x11-0x1F, then 0x10
(16 per room; no library or official DLC stage uses 0x10-0x1F; on an OpenHoD build with `collision-cell-shapes` a room may hold
more, the rest listed cell by cell in `collision_cells`), and carries the table `collision_shapes: [{room, code,
mod (UUID), shape}]` per stage (`.hodchapter` manifest, installed `mod.json`). At Start the loader merges every enabled
mod's kinds, resolves the installed chapters' tables (a chapter with no table that needs a mod with `default_code`s gets
those codes in every room), and writes `HOD_FEATURE_DATA\kinds\collision_shapes.txt`, `gimmick_tags.txt`,
`menu_icons.txt`, `menu_labels.txt` (formats in `kinds.py`'s docstring; stale ones go). It names the hub rows
`gimmick-tags` / `menu-icons` in `HOD_FEATURES` when their table has rows (menu_labels too names `menu-icons`). Refused: a proxy without `hodkinds 1` ("update the HoD
proxy"), one tag, one character's icon or one character's list header with other options from two mods (identical rows are fine), a chapter's shape
that no enabled mod defines, two chapters with one stage name. A manifest that still names the old features
`collision-shapes` / `hidden-warp` runs as Enhanced Level Editor Features' kinds on a kinds proxy, with a note (one
release). `needs_hodmods: ["hidden-warp"]` counts as `collision-shapes`. The proxy's `kinds:` log lines show as the
mod's notes.

### 10.5 Your own collision shapes: a mod-maker guide (Enhanced Level Editor Features is the example)

Any mod can add cell shapes; no script and no native code. **A format 2 mod writes them in
`levels.collision_shapes`** (2A.6 `levels`: the same entries without `default_code` and `height`, an `alias` by its `game:cell/` name, up to 256
`rects`); Enhanced
Level Editor Features does since version 13. The format 1 form below is the same otherwise.

**1. Define the shapes**, one entry per cell-sized shape. A format 2 mod:

```json
"levels": {
  "collision_shapes": [
    {"id": "low-ledge",  "name": "Ledge, lower half",    "kind": "platform", "rects": [[0, 8, 16, 16]]},
    {"id": "left-half",  "name": "Pillar, left half",    "kind": "solid",    "rects": [[0, 0, 8, 16]]},
    {"id": "low-corner", "name": "Corner, bottom right", "kind": "solid",    "rects": [[8, 8, 16, 16]]}
  ]
}
```

`rects` are `[x0, y0, x1, y1]` in the cell's pixels, (0, 0) top left, ends exclusive. Format 1 has the same list under
`"behaviour": {"api": 1, "collision_shapes": [...], "families": ["harmonyrecomp"]}`, with `behaviour` in `needs`. **Never write `default_code`:** it is for
levels made before shapes had ids, and Enhanced Level Editor Features' blocks have 17 to 22. Two mods with one code stop the start.

**2. Or draw the body** as `"mask"`: 16 strings of 16 characters, `#` body, `.` open. An L shape (solid except the
top-right quarter):

```json
{"id": "corner-l", "name": "Corner block", "kind": "solid", "mask": [
  "########........", "########........", "########........", "########........",
  "########........", "########........", "########........", "########........",
  "################", "################", "################", "################",
  "################", "################", "################", "################"]}
```

More: a one-way ledge in the bottom-left quarter `{"id": "ledge-low-left", "kind": "platform", "rects": [[0, 8, 8,
16]]}`; a pool edge `{"id": "pool-half", "kind": "solid", "water": true, "rects": [[0, 8, 16, 16]]}` (solid lower
half, water above); a spike strip `{"id": "spikes-top", "kind": "hazard-platform", "rects": [[0, 0, 16, 8]]}`.

**3. The loader's checks** (v1 and v2: 10.4): every body column within 4 rows of the halves it is seen as (a half counts at 4+ body rows; v1 columns are exactly empty, full, top half or bottom half), in 8-px column groups; a start that uses a v2 body needs a HoD proxy with `hodkinds 2`;
not `rects` and `mask` both; not empty and not the whole plain cell (the game's own codes are those; one-way kinds and a water hazard may fill it); `water` only
with `solid` / `platform` / `hazard`; `hazard-platform` only with bodies that start at row 0; any number of shapes, ids unique in
the mod. A failure names the shape and the rule, and the Level Editor leaves that mod's shapes out.

**4. Use them.** Install the mod in the Mod Loader. The Level Editor's Collision list shows a "Shapes: <mod title>"
group, each shape drawn from its body (water in the open part, platform tops as a line, hazards hatched). Paint them
like any collision; painting one turns the level's Extended collision setting on. The editor gives each shape the code
it already has in that cell's room, or the room's next free code (its `default_code` first when free, then 0x11-0x1F,
then 0x10), so a room holds up to 16 different shapes; the 17th is refused with a message naming the room (with the tools set to an OpenHoD build that has `collision-cell-shapes`, it is placed and saved cell by cell instead). Room
changes (Room brush, erasing rooms, Auto rooms, pasted rooms) and copy/paste or saved areas move a shape into the new
room's codes; a room that would go over 16 refuses the change (Auto rooms then changes nothing). The level's file
(format 9) and its `.hodchapter` (format 10) carry the table `collision_shapes: [{room, code, mod, shape}]`; a level
whose shapes are only Enhanced Level Editor Features' six half and quarter blocks at their own codes carries none and stays format 8 / 8 (other
things in a level can give it a higher format). The level needs your
mod: a tools' built-in mod by id in `needs_hodmods`, any other mod by UUID in `needs_mods`, and the Mod Loader won't
start the level without it. A shape whose mod isn't installed shows as a red cell with a cross; the level check names
it, and Install, Play and Export chapter are refused until the mod is installed or the cells are repainted.

**5. Test:** Play the level from the editor (Play switches your mod on for that run if it is off in the Mod Loader,
and says so). The proxy's log shows `kinds:
collision_shapes on (stage <name>: N shapes from <mods>)`; `hod.debug`'s cell view shows the shape under the player.

**Players without your mod** can't start the level from the Mod Loader. A game started without the proxy reads code
0x1N like the stock 0x0N (0x10 like 0x00).

### 10.6 `text_keys` (text by name; OpenHoD builds with `text-keys`)

`"text_keys": {"menu.help_1": "Open the gate.", "sign.cave": {"en": "A cave.", "ja": "..."}}`: 1-4096 keys
(`[A-Za-z0-9_.-]`, 1-64), each a text (English) or `{lang: text}` with lang from en ja de fr es it; each text 1-1023
UTF-8 bytes, no control characters except a newline. Format 2 writes only this key; format 1 also names `text-keys` in `needs`. The mod needs a `uuid` (keys are the mod's own:
two mods may use the same key). At each start the Mod Loader gives each key a text id `0xFFFE0000 | row` (kept across
starts) and writes `HOD_FEATURE_DATA\kinds\text_keys.txt`; OpenHoD's text lookup shows the key's text wherever the game
is handed that id, in the game's language, else English, else the first one given. An `api 2` script gets the text with
`hod.text("<key>")` (WASM `text(ptr, len)`), for `hod.item_text` and `hod.item_name`; tools get the id from the game API's
`text.key(mod, key)`. On any other build the mod is incompatible.

### 10.7 Level scripts (a level's own Lua script; OpenHoD builds with `level-scripts`)

Not a .hodmod block: a level made in the Level Editor carries its script (Level settings, "Level script": the project's
`level_script` text, at most 1 MB; the `.hodchapter` holds it as `script.lua`, manifest `"script": {"lua": "script.lua"}`).
On an OpenHoD start the Mod Loader makes it a behaviour mod `level-<16 hex of the level UUID>` whose behaviour.txt has
`chapter <n>` (the chapter's number this start) and the level UUID as its `hod.store` key. The engine runs it only in
that chapter's stages: it loads fresh at each stage start (top level, then its stage_start handlers) and is unloaded at
the stage end, so a Lua global never carries over between stages; keep lasting values in `hod.store`. Everything in
`hod.*` works as in a mod's script (§10.3); it may not declare rows, items, enemies, characters, pure functions or
motions (put those in a .hodmod). An enemy kind `hod.spawn_enemy` may make that the level doesn't place itself needs a line
`--@spawn <record name or UUID>` (any number, 32 on older builds; builds with `spawn-enemy`). The Level Editor's list "Enemies it calls in" writes these lines;
finished scripts to start from: `tools/hodlib/level_examples/*.lua`. Doors, switches and lifts: `hod.switch`, by the names their placements have (`script_name` in the level file); blocks: `hod.copy_blocks` (both in the table of 10.3). The Mod Loader's Reload does not apply: the next start of the chapter loads the edited
script. The script is part of the level: online, a player whose copy of the level has another script has another version of it and can't play it with
the rest. Starts with the HoD proxy (the older PC build) don't run level scripts.
A level script is `api 1` unless it has the line `--@api 2` (a Lua comment on its own line; a new script should have it); then it is `api 2` (items and characters as values, by
UUID or `game:<kind>/<name>`: it has no local names), and a build without `script-values` leaves it out. See
`docs/research/behaviour_api/SCRIPT_VALUES.md` section 9.

### 10.8 Phones and tablets (OpenHoD for Android)

The app has the Mod Loader's own code inside, so the same `.hodmod` works there; nothing is made for Android alone. (Most of this was
tested in the game on an Android 16 emulator: items, scripts, script enemies, new characters, mods made from the player's own games, online with a PC. On a
real phone only a part of it was, and the options page and the KEYS button were tested offline only.)

| Runs on a phone | Doesn't |
| --- | --- |
| scripts (Lua, and WebAssembly in the slower interpreter), items, looks, replaced files, `levels`, chapters, music packs | `groups` (as on every OpenHoD) |
| enemies that are a copy of a DLC enemy or have a script of their own (`"body": "own"`), format 2 | enemies that need compiled code: every enemy of a format 1 `enemy_kit` |
| a new character: its program part is built on the device, once for each host character and version of the game, which takes minutes | a new character in an app that brings the game's program ready-made |
| art and sounds the mod carries, and what `resources` make from the player's own game when that is **one file**: `gba-rom`, `nds-rom`, `nes-rom`, `ps1-disc` (.chd, .iso or .bin, not a .cue alone, and no .chd packed with zstd), `pc98-hdi`, a phone game's `.jar`, or a `.zip` with one inside. The player presses "Choose your copy of ..." at the mod | a mod with a required source that is an **installed PC game or a collection** (a whole folder: `pc-game`, `png-game`, `dxlib-game` and the like): it stays off, and its row says so |

- **Items, music packs and chapters need no DLC** on the device (what is a copy of a DLC's enemy, item or file still needs that DLC). Only while DLC files
  that were added are not unpacked yet, the app asks the player to press "Look for new DLC" first.
- **Options:** every option of a mod is on its Options page in the app, with the same labels. They count from the next start.
- **Keys:** a phone has no keyboard for scripts. The button **KEYS** on the screen, in a stage, opens the keys of the mods in that start, and `hod.key` sees a
  press as it sees a real key's. It knows only keys that stand in an **option**: each choice is `"off"` or a key name of `hod.key`, and at least one is
  `F1`-`F24`, `NUM0`-`NUM9`, `SHIFT`, `CTRL`, `ALT`, `SPACE`, `TAB`, `ENTER`, `ESC`, `BACKSPACE`, `INSERT`, `DELETE`, `HOME`, `END`, `PAGEUP` or `PAGEDOWN` (letters,
  digits or directions alone could mean something else). A `PAD_` name among the choices takes the option out. The button shows the option's label without
  a `Key:` in front and without brackets at the end: `"Key: hitboxes"` becomes "F5 hitboxes", so keep it short.
- **Pad buttons:** `hod.key("PAD_A")` and the others work with a controller and with the buttons on the screen. Those have no left stick click: what
  only `PAD_LS` does can't be reached by touch.
- **Lua mistakes show only in the game there** (the app doesn't check scripts when a mod is added): run `hodtools check` on a PC before you share a mod.
- **Speed:** a phone is slower than a PC. Keep `frame` and update handlers short, and draw little.

## 11. How the loader checks, hashes and stacks a mod

1. **Reading** (`Patch`): the zip limits, `hodmod.json`, `parse_manifest` (every rule in sections 2-10), carried files
   against their `sha256`. Any failure is a `PatchError` and the mod is listed as broken with that message.
2. **Identity**: the mod's `uuid` (2.3). The `id` names its file, its resources folder and the player's settings for it (on or
   off, place in the list, options). Adding a mod with the `uuid` and `id` of an added one replaces it; the same `id` with another
   `uuid` is refused, and so is a built-in's `id` unless the mod is an update of that built-in (11.1). The resources folder is also
   keyed by the hash of the `resources` block, so a changed block takes the files again.
3. **Check** (`check`, each time the list is looked at): the allowed capabilities (2.1), the game build (section 4),
   each overlay made from the player's own file (recipes run and their results hashed), the proxy parts or OpenHoD features it needs.
   Status:

   | Status | Means |
   | --- | --- |
   | compatible | every file came out as tested (`expect_sha256` in, `sha256` out); for groups/features the build is one named in `builds` (4), or an OpenHoD build that runs what the mod uses |
   | potential | "may not work": groups on an unknown build of a known family, or a file made from another version or on top of another mod's |
   | needs-files | the resource files aren't taken from the player's dump yet |
   | needs-clone-building | the mod asks for game modules that can't be built on the player's PC (a character on a host, an `enemy_kit`) |
   | incompatible | the reason says why (a built-in-only capability, a missing proxy part, a missing DLC, ...) |

4. **Stacking**: mods that are on change files in the list's order, top first; each overlay starts from the file as
   the mods above left it. A carried whole file throws earlier changes away, so it must be above any mod that changes
   the same file ("put it above X"). Only one mod may add a given new file. `chest-items`, `card-icon-art`,
   `item-icon-art`, `rom-icon`, `sotn-card-icon`, `text-add`, `enemy-drops`, `table-bits` and `font-glyphs` are designed to stack (with the limits in 7.2: `text-add` only across
   different groups, `enemy-drops` while drop slots are free).
5. **Turning on**: options chosen; at the next start from the Mod Loader the game is handed the mods' files (the install's
   own files are never changed) and groups are written at their time (5). Turning off leaves nothing behind.
6. **Adding** (tools after 0.6.1): besides the checks above, each Lua script of the `behaviour` block is loaded (not
   run) by the behaviour engine's own Lua 5.4.9 (`tools/bin/luacheck/hodluac.exe`, `hodlib/luacheck.py`: `luac -p`
   with the engine's patches). A script that won't load in the game is refused at Add with Lua's message
   (`<script id>:<line>: ...`): a syntax error, **more than 200 locals active in one function** (the main chunk counts
   every top-level `local`), 255 upvalues, nesting past the engine's 64, the `<close>` attribute, a string literal past
   64 KB.

7. **Overlaps view** (tools after 0.9.0, `tools/modloader/conflicts.py`): the Mod Loader's **Overlaps…** lists every
   pair of mods that are on which touch the same thing, from what the checks above already read: files in
   `Stack.by` (the lowest mod's version is what the game reads), the guest-module writes of the mods' plans to
   overlapping bytes (the upper goes in first; the lower's guard then fails), shared `touches` /
   `conflicts_with` (refused), item indexes from `declared_tables`, behaviour rows / enemy slots / motions, enemy kit
   modules, feature settings, engine kinds, preferred character seats, host templates, and music packs with a track of the same name. It informs only and never
   blocks a start: to avoid a pair, give your mod its own rows, slots and indexes, and declare real exclusions with
   `conflicts_with`.

### 11.0 Checking a mod and making its hashes: `hodtools check` / `hodtools build-hashes` (tools after 0.6.1)

A modder doesn't have to work out the result hashes: the tools make them on your own game. In the tools folder
(`HoD Editor Files\tools\hodtools.exe` from a terminal in a release; `python tools/hodtools.py` in a checkout):

```
hodtools check my-mod.hodmod [--option id=value ...] [--with other.hodmod ...] [--game <OpenHoD.exe>] [--loader-data <folder>]
hodtools build-hashes my-mod.hodmod [--out new.hodmod | --in-place] [same options]
```

- `check` reads the mod as the Mod Loader does, runs the Lua check above, checks it on the game the Mod Loader is set
  to (or `--game`) as the first mod in the list, then asks the Mod Loader's own scan about it, turned on, as a mod you add: what the
  Mod Loader refuses, `check` refuses with the same words. A mod that names another mod's things needs that mod: `check` looks for it
  among the mods in the Mod Loader, or give its file with `--with`. It also lists every overlay or made data file whose `expect_sha256` /
  `sha256` differs from what comes out. Exit code 0: compatible and every hash that was made matches; 1: anything else ("potential"
  too). `hod.*` names the engine lacks are listed as warnings, and so is each entry of a character's `motions` file (format 2) whose `anim`
  its body doesn't have (`motions: slide of character hero …`): the game refuses nothing there, it goes on with the animation before. It also
  names the DLC every player of the mod needs, and the sounds of a carried `.xsb` that have no distance (the tools add it; `hod.sound_everywhere` is
  for everybody):
  neither changes the exit code. For an OpenHoD mod give OpenHoD's exe with `--game`.
- Write 64 zeros for a hash you don't know yet. Only a carried file's own `sha256` must be right from the start: without it the mod
  doesn't read, so neither command can help.
- `build-hashes` does the same, then writes the mod again with the real hashes: each overlay's `expect_sha256` (the
  file it starts from: the game's own, or the file this mod's overlay before it on the same target made) and
  `sha256`, and the `sha256` of features' and the behaviour block's made data files. Every other key and file is kept;
  the output (default `my-mod-hashed.hodmod`) is read back and checked again.
- Hashes are made with the numbers the mod was tested with (`tested_index`, `tested`), and only for the overlays the
  chosen options turn on: run it once per option value that switches overlays (`--option`). Run it on a game without
  other mods' changes (the Mod Loader never writes into the install).
- Resource recipes (art and sounds from your own ROM or disc) need the mod's files taken: add the mod in the Mod
  Loader, take its files in its settings (the gear), then run `build-hashes` (the files are found by the mod's `id`
  and `resources` block). Until then those overlays are listed as "not made" and keep their old hashes.
- A table recipe's own `from_sha256` (the source file it reads) is part of its params: `check` names a mismatch in its
  status reason, `build-hashes` never changes params.

### 11.0a Starting a mod and editor autocomplete: `hodtools new`, `hodtools pack`, `luals/hod_api.lua`

```
hodtools new <script|item|enemy|character|level-feature> <name> [--out FOLDER] [--title TEXT]
hodtools pack <mod folder> [-o out.hodmod]
hodtools check <mod folder>/<name>.hodmod
```

`new` makes **format 2** mods (section 2A): names instead of numbers, for OpenHoD.

- `new` makes a folder that is a working mod: `hodmod.json` with notes (top-level keys starting with `_` are ignored by
  the Mod Loader), `files/` (a commented Lua script, settings, and for an enemy or a character a placeholder portrait), `README.md`,
  `.luarc.json` and `luals/hod_api.lua` (the autocomplete). `<name>` is the mod's `id`; the mod's, item's, enemy's and
  character's UUIDs are new. The folder is `./<name>` unless `--out` names another; it must not exist yet. The kinds: `script` (a plain script mod), `item` (one
  armour item and its script; another kind means another `kind` and `copy_of`), `enemy` (a copy of the Bat,
  as in `examples/mod_enemies`), `character` (made on Soma, with a start weapon, a portrait and its `hud_icon`; no body sprite or voice of its
  own yet) and `level-feature` (`levels.collision_shapes`, no script). The enemy's id (`enemy1`) is the mod's own, so another mod may
  use the same one.
- **`hodtools modernize <mod.hodmod | mod folder> [-o <new folder>]`** moves a format 1 mod to format 2 (2A.9): it only reads the
  source, writes a new folder (`hodmod.json`, `files/`, `MODERNIZE.txt`), lists what the author must decide in a top-level
  `"_todo"` that the reader refuses until it is dealt with, and exits 0 (all converted), 1 (something left) or 2 (not usable).
- `pack` makes the `.hodmod` (`<mod folder>/<id>.hodmod` without `-o`): `hodmod.json` and every file under `files/` (the manifest names each by its `files/...`
  path), the same bytes on every run. It reads the result as the Mod Loader reads a mod you add, checks every Lua script
  loads, refuses native code and command scripts (`.dll`, `.exe`, `.bat`, `.ps1`, ...), runs the enemy-kit checks, and prints the `hod.*` names the engine lacks. A manifest
  with a `behaviour` block and no `builds` gets both `harmonyrecomp-v0.6.0` builds, untested. Files outside `files/` (the
  README, `luals/`) are not packed.
- **Other commands for authors:** `hodtools enemy-script check | convert | run <file>` (an enemy's own script: its mistakes, an AI in the old language
  turned
  into Lua, a run without the game), `hodtools hodsense` (Windows: reads the running game and presses a pad, to check a mod,
  `HODSENSE_FOR_MOD_CREATORS.md`), `hodtools items [--type T] [--find TEXT]` (the game's items: type, row, id, name), `hodtools names`
  and `hodtools list-chests` (the names format 2 uses, 2A.3), `hodtools test` and `hodtools reload` (scripts without the game, and
  while it runs, 10.3).
- **Autocomplete:** `luals/hod_api.lua` holds LuaLS / EmmyLua annotations for every `hod.*` call, the option tables, each
  `hod.on` event with its handler arguments and answer, the player / enemy / shot fields and the constants. It is made
  from the ```hodapi blocks of the spec's "API index" (end of `BEHAVIOUR_API_SPEC.md`) by `tools/hodlib/luals_gen.py`; the
  index is the only place the definitions are written, and `luals_gen.py --check` fails when it and the engine's
  `hod_names.json` disagree. A new call = one line in the index, then run the generator. How to use it in VS Code
  (sumneko Lua) and other LuaLS editors: `docs/HOD_AUTOCOMPLETE.md` (the package has `docs\luals\` too).

### 11.1 Shipping an update to a built-in mod (0.6.1)

A newer version of a mod that comes with the tools reaches players without a tools release: the player adds it with
**Add** (or drops it on the page) like any mod. The Mod Loader takes it as an **update** when all of these hold
(`hodlib/shippedmods.py`, against the tools' record `tools/modloader/mods/shipped.json`):

- the same mod `uuid` and the same `id` as the shipped version;
- a higher `version` than the one in use (the shipped one, or an update added before);
- nothing built-in-only the shipped version doesn't already do: no new `code-patch`/`stage-time`/`survival-arena`
  need or proxy feature, no new `player_module`, pin, built-in character UUID, character without a host, enemy kit
  (only a built-in that ships one may have one), non-`module-clone` enemy kit recipe, shot module outside the 9.x rules or package file made as native code
  (`nathan-module`, `cotm-enemy-modules`); with `code-patch`, only the very writes the shipped version makes. No compiled mod code comes through an update, and the native-file rules
  (no `.dll`/`.exe`/`.o`/`.aot` carried or as an overlay target) hold as for every mod.

Keep every other UUID of the shipped manifest too (items, packages, characters): saves, item numbers, other mods'
`depends` and the player's settings for the mod (kept by `id`) stay valid. The update keeps the built-in's rules, its
place in the list and its on/off state. It is stored in the Mod Loader's own added-mods folder (`loader_data/hodmods`),
so a tools update never overwrites it; it is used while it is newer than the tools' own file, and a tools update that
ships the same or a newer version takes over again (the old update is then shown as not used). The mod's line reads
"built-in v7, update v8 added"; its right-click menu has **Remove the update**, which goes back to the shipped version.

Refused: the shipped `uuid` under another `id`, another `uuid` under a shipped `id`, an equal or lower `version`, and
any new built-in-only power (the message names it), and on OpenHoD a mod that is part of the game itself (Enhanced Level Editor Features, Gamepad on
message
boxes, Bigger sound and object memory, Survival arena): "... is part of OpenHoD now: nothing to turn on". A file copied over the shipped one in
`tools/modloader/mods/` by
hand gets the same rules (a higher version is an update; anything else is listed as can't be on); Add is the supported
way. Tools developers: `tools/make_hodmods.py` writes the record with every built-in it builds; commit `shipped.json`
with the `.hodmod` (`modloader/test_builtin_update.py` checks they match).

Limit: the level editor reads the items a built-in adds from the shipped file, so items only an update adds are not in its
chest lists.

### 11.2 Dana's mods (with HoD Tools 1.0.0)

HoD Tools 1.0.0 comes with five of Dana's CVHDmods (<https://github.com/DanaCrysalis/CVHDmods>, MIT License) in format 2:
`nathan`, `rusty`, `glyphs`, `familiars` and `cotm-enemies`. They are off until the player turns them on, and each
needs the player's own ROM, disc or disk image first. They keep the `id` and every UUID of Dana's releases, so saves stay valid.
The separate mod `shield-rod` isn't one of them; `familiars` has the rod, too, and names it as a conflict (`conflicts_with`).

**An older copy a player added** is not used any more: the mod's line reads "comes with the tools now (v15); your older copy
(v13) isn't used", and its right-click menu deletes the copy. Whether the mod was on stays. A copy with a higher `version` is an
update by the rules of 11.1.

They are good examples of format 2. Tools developers: their sources are the folders in `tools/modloader/dana/`;
`tools/pack_dana_mods.py` packs them into `tools/modloader/mods/` and writes `shipped.json`. `hodlib/danamods.py` says what may
ship: exactly these five, text files only besides the pictures it lists. `make_package.py` and `make_github_release.py` refuse the rest.
(`tools/make_hodmods.py --only <id>` still builds old format 1 versions, `shield-rod` too, into `tools/dana_mods/`, never packaged.
`shippedmods.FORMER` holds the powers of those old versions, for tools that don't ship the mods.)

## 12. What a mod made outside the tools can and can't do

**A new mod is format 2 on OpenHoD (2A)**: items, characters, enemies, shots, loot, looks, scripts, things for levels, text, options, replaced files, all by name.
It holds no memory or code writes and no native code. The rest of this section is about format 1.

A mod a player (or an AI) makes and adds is a *user mod*. In format 1 it **can**: change data in character modules
(`memory-patch`, not on OpenHoD), change game files (`file-overlay` with carried files, `opd-append`, the table-edit recipes; new
files only through `table-row`/`def-clone` inside an official DLC package `dlc:NN/...`, a resource recipe that makes one, or a package),
take files from the player's own dumps (`resources`, through the recipes of 7.3-7.7), add items (2.4), skill sets and slot groups (`character_layout`, 2.6) and text by name
(10.6), run scripts and engine kinds (10.3, 10.4), bring enemies and shots cloned from the game's own with `module-clone` (9.0), bring
standalone packages, and seat a new player character on a built-in character host (9.1: its record, art and voice in a
package, its logic in behaviour scripts). It **can't**: change program code (`code-patch`), use any HoD proxy feature,
bring a player character's module or an `xex-clone`, have a character without a host, carry any `dll/shot/` module that
isn't a `module-clone` listed in its `enemy_kit.shots`, use another enemy kit recipe than `module-clone`, or carry native code. Those
are for the mods that ship with the tools (an update of one keeps the shipped version's powers, never more: 11.1).

## 13. Examples

Both manifests below are **format 1**. For a new mod use format 2 (section 2A: names instead of numbers; it runs on OpenHoD
only). Whole format 2 mods: `examples/silly_soma_item` (an item with a Lua script), `examples/wasm/refectio` (a glyph with a
WebAssembly script) and `examples/mod_enemies` (an enemy); `hodtools new <kind> <name>` writes a skeleton.

### 13.1 Minimal (a third-party mod: one chest item, made from the player's own file)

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

Zip it alone as `mace-chest.hodmod`. The hashes are HarmonyRecomp v0.6.0's game data on the test machine; on that game the
loader lists it **compatible** (checked with `hodmod.check`).

### 13.2 Format 1 in full, for the older PC build only (options, a memory write chosen by option, a carried file, three recipes)

OpenHoD refuses this one for its `groups`. `resources` (8) may stand beside overlays; `packages` (9) can't be combined with groups or overlays in one user mod.

```json
{
 "format": "hodmod",
 "format_version": 1,
 "uuid": "8e2f4a6c-1b3d-4e5f-a7b9-c0d1e2f3a4b5",
 "id": "example-full",
 "version": 3,
 "title": "Example: everything a user mod can do",
 "summary": "A memory write chosen by an option, a carried file, a sprite recipe and two table recipes.",
 "author": "Example Author",
 "online": "same-set",
 "warning": "An example: the bytes below are placeholders.",
 "needs": ["memory-patch", "file-overlay", "sprite-edit", "table-edit"],
 "options": [
  {"id": "power", "label": "Power", "default": "normal",
   "choices": [{"value": "normal", "label": "Normal"}, {"value": "high", "label": "High"}]}
 ],
 "builds": [{"name": "harmonyrecomp-v0.6.0", "family": "harmonyrecomp", "tested": false},
            {"name": "harmonyrecomp-v0.6.0-no-title-update", "family": "harmonyrecomp", "tested": false}],
 "groups": [
  {"id": "alucard-data", "when": "module:dllalucard.dll", "families": ["harmonyrecomp"],
   "writes": [
    {"id": "power", "what": "a value in Alucard's data, chosen by the Power option",
     "target": {"kind": "guest-module", "module": "dllalucard.dll", "rva": "0x40000"},
     "value_kind": "u32be", "expect": 10, "write": {"power=normal": 10, "power=high": 20}},
    {"id": "anim", "what": "points a state at the sprite recipe's first new animation",
     "target": {"kind": "guest-module", "module": "dllalucard.dll", "rva": "0x40004"},
     "value_kind": "u32be", "expect": 7, "write": {"overlay": "sprite", "new_anim": 0}}
   ]}
 ],
 "overlays": [
  {"id": "note", "target": "data/opd/player/aru/c_aru_00.col", "file": "files/readme.txt",
   "expect_sha256": "0000000000000000000000000000000000000000000000000000000000000000",
   "sha256": "33caaee82178130af8f68b7e12b6a977da969d5068115ac64e529e0d6eaa8619"},
  {"id": "sprite", "target": "data/opd/player/aru/p_aru_00.opd",
   "build": {"kind": "opd-append",
             "frames": [{"copy": 12, "boxes": [[-8, -40, 16, 40]]}],
             "anims": [{"like": 3, "keys": [["new:0", 4], [13, 6]]}]},
   "expect_sha256": "1111111111111111111111111111111111111111111111111111111111111111",
   "sha256": "2222222222222222222222222222222222222222222222222222222222222222"},
  {"id": "drops", "target": "data/enemy/enemyparam.dat", "enabled_if": "power=high",
   "build": {"kind": "enemy-drops", "params": {"drops": [["Bat", 393217, 20]]}},
   "expect_sha256": "3333333333333333333333333333333333333333333333333333333333333333",
   "sha256": "4444444444444444444444444444444444444444444444444444444444444444"},
  {"id": "text", "target": "data/text/textres_en.txrc",
   "build": {"kind": "text-add", "params": {"lang": "en", "strings": [[0, 900, "My new line"]]}},
   "expect_sha256": "5555555555555555555555555555555555555555555555555555555555555555",
   "sha256": "6666666666666666666666666666666666666666666666666666666666666666"}
 ]
}
```

The zip also holds `files/readme.txt` containing the one line `hello from a carried file` (with its newline), which is
what its `sha256` is; it stands in for a real replacement of the game's file named in `target` (a carried file always
replaces an existing game file, and its `expect_sha256` must be that file's hash on your game). The other hashes, the rva, the bytes, the enemy name and the text index are placeholders: the
manifest parses, but on a real game the loader would say what does not hold (an rva's `expect` bytes, an
`enemyparam` row, the text group's next free index, each file's real `expect_sha256`). Replace them with what you
find on your own game (section 14 and `docs/MARKUP_AND_BUILD.md` §14-§15).

## 14. Quirks and limitations

- **Hashes are per game copy.** `expect_sha256` is the sha256 of the player's file before the change; a player whose
  copy differs (another version, another mod above yours) gets "potential". Make each hash from a clean copy.
- **Paths are lower case.** Targets are stored lower case (Windows finds files in any case).
- **The stacking recipes are idempotent** (7.2); a carried whole file doesn't stack.
- **Text indexes must be the next free one** in their group, because the records that name them are fixed.
- **New tables go inside an official DLC package** you need (`dlc:NN/...`, `new: true`), above the official ranges,
  and need the proxy's redirects or an OpenHoD build with `content-rows`.
- **Package numbers above 63** show another package's text on the older PC build, so a mod's packages stay at 63 or below there. On an
  OpenHoD build with `wide-text-banks` they have text of their own, up to 99, and up to 255 with `chapters-any`: write `max_package` 63, or leave
  it out, and the Mod Loader may use those numbers. (On the older build chapters in packages 64-99 get their titles through the Mod Loader's
  text package `HoDTitles_NN`.)
- **Chapters above 32.** OpenHoD takes any number of chapters on a build with that feature, offline and online. On the older PC build (proxy after
  0.8.1): with the tools' HoD proxy
  (features `chapters` and `stage-list-99`) the Mod Loader installs a `.hodchapter` as chapter 33-99 and Select a Chapter
  holds up to 99 stages (`hodmods\stagelist.keep` next to the game grows it for a start from Steam or the exe too).
  The game's save has room for 32 chapters, so the proxy keeps the records of 33-99 in
  `hodmods\_chapters\<profile>\chapters.json` and their music picks in `hodmods\_chapters\music.json` (both beside the
  save, never in it); the game's own music menu stays at 1-32. **OpenHoD keeps them in its own save and takes them online
  too: numbers above 99 with `chapters-any`; a build without it 33-99 only (`chapters-99`, `online-chapters-99`).** With the proxy they are **single
  player only:** the online lobby and Create
  Team list 1-32, and Start (with `netplay_enabled` in `harmonyrecomp.toml`) refuses
  while a chapter above 32 is installed. Never pick a chapter number in a mod: the loader assigns it.
- **Puppet Master in a level** (read from the game's code, the distance measured in the game 2026-12-10): his
  iron-maiden attack uses only iron maidens with "Boss uses it" on, and only while he is the stage's boss (the
  first in the boss list; a mini-boss copy gets none). A maiden must be within about 125 px of him (125 worked, 134
  and more did not; his dolls' points must be within 110 px of the maiden). With none in reach he stops attacking
  after his first iron-maiden try. The Level Editor's Check level warns about each case.
- **Module addresses are fixed**: a `guest-module` rva is valid on every older PC build (OpenHoD takes no groups, 5); code writes
  are per build (`rva` by build name) or found by pattern.
- **Every resource recipe output must be claimed**; leaving one out is an error even if you don't need that file.
- **Settings of a glyph feature and its art recipe must agree** (the frame layout).
- **A group's `expect` is checked live**: if the game's bytes there differ (another mod, another build), the group is
  not written (`all_or_nothing` defaults to true).
- **Test on OpenHoD.** (Old `groups` mods run on the older PC build only; the Dojutsu build is unsupported.)
- **No mod works in a game started another way** (section 10): the game's files are never changed, and everything
  a mod brings needs a start from the Mod Loader or the level editor's Play.
- **Online**, every part of a mod that isn't free must be on, with the same settings, on every PC, else OpenHoD refuses the join (2.2).
- **Stacked on another mod ("may not work")**: an overlay whose file another mod also changed is made on that mod's
  version and checked for structure only; the Mod Loader says so and marks it "may not work". Such stacks usually work
  (the recipes in `COMPOSING_KINDS`, e.g. `chest-items` and the icon recipes, compose by design and stay
  "compatible"). If one misbehaves, try it without the other mod.
- **Item icons**: `item-icon-art` and `rom-icon` take each sheet's own cells: item and sub 0-127, weapon 0-255, armor
  0-383 (the base armor sheet uses 0-251 and the weapon sheet 0-139, so new armour icons go in 252-383; proxy-free,
  Mod Loader after 0.8.1).
- **Notes from a large character mod (2026-12-06)**:
  - `hod.sound` in `stage_start` answers false: the stage's banks (yours too) load with the stage, so cues can't be
    warmed up there; play them from `frame` or an update.
  - `hod.set_state` during a hurt state (Simon 26-30) or death answers false with a proxy after 0.8.1 (0.8.1 took it
    and the game bounced it back in the same frame, leaving the player floating in the knock-back). Ask again after
    `state_exit`, or use `hurt_react` to replace the reaction.
  - `hod.net.send(p, name, value)`: p is this PC's player, alive (OpenHoD with `survival-end`: dead too). name is 1-40 of `a-z 0-9 _ -`, value is an integer 0-65535 (it rides an 8-byte game message), at most 4 a second per
    player and mod. Pack small fields into it. **On an OpenHoD build with `net-values-any`** (list it in `needs_features`) the value is
    anything: nil, a boolean, a number (whole ones to 64 bits, or with a fraction), a text, a table with tables in it (keys: texts or whole
    numbers; at most 32 deep), in an `api` 2 mod also an item or a character (nil on a PC without it). There is no fixed count a second:
    `false` means an earlier message of your mod still waits for the link, so send it again later (other mods' messages don't hold yours up).
    A player who gets almost nothing for 6 seconds misses messages, so that the others go on: the second result is how many players
    miss this one (`local ok, missed = hod.net.send(p, "hp", v)`; WASM `net_missed()` right after the send; 0 as a rule). Send what must reach
    everyone again later when it isn't 0. `hod.mirror` and `hod.stream` do that by themselves. A value too large for one handler on the other PC (about 4,000 table entries, 700 items or characters, or 470 KB of
    texts, each 64 KB at most) raises: send it in parts. WASM: `net_send_num(p, name, n, f64)`,
    `net_send_str(p, name, n, ptr, len)`; in a `net_on` handler `arg_type(1)` (0 nil, 1 whole, 2 number, 3 boolean, 4 text, 5 table),
    `arg_num(1) -> f64`, `arg_str(1, buf, cap) -> i32`. What arrives comes from another PC: check it. It reaches the same mod on the other PCs (OpenHoD from online protocol 11 on: found by the
    mod's UUID, so keep `uuid` the same in every version of a mod). A player without the mod on hears nothing.
  - Remote copies (another machine's player on this one) get no `input` handler and `hod.strike` answers nil there:
    input and strikes belong to the owner's machine (online authority). Show their states with `display` (the state
    record) or `hod.net.send`.
  - `hod.strike{target = e}` looks for the target's nearest box that meets (x, y) grown by the strike's size; on a
    boss made of several boxes far from that point it finds none. Aim at a box from
    `hod.enemy_boxes{x = x, y = y, hw = 0, hh = 0, enemy = e}` (its centre) instead; boxes with `guard = true` take no damage.
  - Draws at the same depth have no fixed order between them (the game sorts by depth only): give layered HUD parts
    different depths, or tiles that don't overlap.
  - `hod.data` views (the `items` data file too) are read-only; `pairs(v)` walks them (arrays in order, objects in key
    order); a write raises.
  - `pairs(t)` on a table of your own may walk the same keys in another order on each PC, and after a restart (texts; from the train after
    2026-12-23 also whole numbers below 0 or from 4096 on, and fractions). Lists walked with `ipairs` or `for i = 1, #t` always keep
    their order. So never let the order of `pairs` decide something that the other players must see the same: which enemy or drop is
    picked, who is first, which of two equal ones wins, what a limit cuts off. Sort the keys first (`table.sort`), or let one PC decide and
    send the answer with `hod.net.send`. Sending each entry of a table in a `pairs` loop is fine when the receiver doesn't care which comes first.
  - A def-clone's start items (`item_0`-`item_3`) and `collection_N` feed the character's collection-scaled weapon ATK:
    clearing them lowers ATK even with full gear.
  - Which equipment row an item shows in comes from its soul type through the def's equipment-row mask (+0x2C, bit w
    for equipment word w; on Simon words 12 (RB) and 13 (Enchanted) are off): soul types 5, 9, 10, 13 and 14 go to word 12 (RB),
    types 3 (Enchanted), 4, 6, 7, 8, 11 and 12 to word 13, types 1 and 2 to word 8 (the type is the u16 at +0x0C of the soul's row). A row's header can be renamed with `menu_labels` meanwhile.
  - Player reads: `hod.get(p, ...)` has `atk`, `int`, `str`, `def` and `lck` (spec v0.55, proxy after 0.8.1),
    `mp_max` (v0.58), and `con` and `mnd` (v0.60: no `hod.modifier` stat for them); the status pages don't show `hod.modifier` changes by themselves: write the numbers you want shown with
    `hod.menu_value` (proxy after 0.8.1, spec v0.38).
- **`item_slots` row offsets start at 4.** A row's `check` / `fill` / `set` offsets run 4 .. size + 3 (a WEPN row: 4 to
  153): the table-row layout's +0..+3 is the row before's last word ("+0x00-0x03 belongs to the row before"), and
  size .. size + 3 is this row's own last word.
- **Names in a mod are lower-case letters, digits and `-` only** (`^[a-z0-9][a-z0-9-]{0,39}$`, the mod id rule, no
  `_`): behaviour script ids and the names in `data`, `bins`, `items` and `characters` ("bad name 'ooe_glyphs'").
- **`rom-sprite` pack pages keep x flips only.** With `"pack": {"pages": [...]}` a source frame with a y-flipped part is
  refused: use `"pack": "rows"` for it. A frame with x-flipped parts also needs its page listed as `{"src": ...,
  "mirror": true}` (a second page file, `f_<name>_1.csr`, beside the unflipped one).
- **`host-module-func` finds leaf functions too** (since 2026-12-02). About a third of a module's functions have no
  stack frame and no `.pdata` entry; the loader ends them at the next mapped function or `.pdata` entry. Before, they
  were "not found in its library" (dllShanoa 83251310 and 832513A8).
- **A script's sprite may live in the mod's own package** (proxy after 0.7.3). `hod.sprite` finds its `.opd` among the
  game's files, the files the loader serves, or else the one installed HoD package that holds it (loaded from that
  package's mount, as a package sound bank is); the log names the package, and a file in two packages is not
  drawn. Proxy 0.7.3 and older: only game files and served files ("no art (... is not there)").
- **Script art loads again at every stage start** (0.8.1, spec v0.32). `hod.sprite_ready` is false until the art is
  found in this stage; before 0.8.1 a second run of a stage (or a later stage) could draw nothing.
- **`hod.menu_footer` shows on the Martial Arts page** (0.8.1, spec v0.32; the lobby menu before a mission only, a
  stage's pause menu has no such page). The page has no footer, so the row of the art under the cursor replaces its
  cost line ("LV. n  MP n" in the game's labels; a nil side left out). The `menu` event for screen `"martial"` fires
  every frame while the page is open, so a row set there shows at once.
- **Claim a recipe run's whole folder.** A `rom-sprite` run also writes the `.csr` pages and the `.col`, a `rom-sound`
  run the `.xsb` beside the `.xwb`: a package that names only the `.opd` (or `.xwb`) is refused ("rom-sprite also
  made ..., which the package does not take"). Name the folder the run writes into (`"data/oos/"`,
  `"data/sound/"`). `tools/hodlib/test_example_packages.py` packs every shipped example this way.
- **Testing a mod online on one PC (OpenHoD).** A room holds up to six players, and every copy of the game runs every mod's
  scripts for its own player. In the Mod Loader: **Online…**, "Open a room", "Direct", start; then start instance 2 with the arrow beside
  Start: it joins that room by itself. The Mod Loader's Online window works with OpenHoD only. A mod must not depend on which copy's window is in front, on packet timing, or on the host staying: when the
  host leaves, a player left alone leaves the room too.

## 15. Errors and what they mean

Messages come from `parse_manifest` unless noted. `<x>` stands for the item named.

| Message | Fix |
| --- | --- |
| `not a .hodmod (it is a zip holding hodmod.json)` / `no hodmod.json inside` | zip the manifest as `hodmod.json` at the zip's root |
| `patch holds a file outside files/: <name>` | move carried files under `files/` |
| `patch file too large` / `patch holds too much` | 64 MB zip, 128 MB unpacked, 256 entries at most |
| `hodmod.json is damaged (...)` | invalid JSON or not UTF-8 |
| `not a .hodmod manifest` | `format` must be `"hodmod"` and the manifest an object |
| `made for a newer Mod Loader (format N...)` / `not a supported .hodmod (format N)` | `format_version` must be 1 or 2 (2: section 2A; its own refusals are 2A.10) |
| `id: lower-case letters, digits and -` | `^[a-z0-9][a-z0-9-]{0,39}$` |
| `needs: the list of Mod Loader functions...` | `needs` is a non-empty list of capability names |
| `needs <x>, which this Mod Loader does not have: update the tools` | a misspelt or newer capability |
| `<x>: uses <cap> without naming it in needs` | add that capability to `needs` |
| `needs resources, but has no resources block` (or packages) | remove it from `needs`, or add the block |
| `<field>: text of at most N characters` | too long, or a control character (no newlines in any text field) |
| `<field>: not a number from A to B` | out of range, or not an int / `"0x.."` (a lower-case `0x` prefix) |
| `online is same-set, local-only or safe` | the three values |
| `option <id>: two options have this id` / `overlay <id>: two overlays have this id` | give each its own id |
| `option <id>: choices {value, label} and a default among them` | a choice value with odd characters, or `default` not among them |
| `group <id>: when is early or module:<...>` | a module name from 5 (any case), or `early` |
| `<w>: write and expect must be the same length` | equal byte counts (a recipe value counts 4) |
| `<w>: a code write changes 1 to 4 consecutive bytes` | host-rva/host-aob change one number only |
| `<w>: code writes go in early (when: early)` | host-* writes belong in an `early` group |
| `<w>: a dllX write belongs in a group with when: module:dllX` | the group's module must be the target's |
| `<w>: writes must stay in <module>'s data (not its code, not past its image)` | pick an rva outside the code range (5.2) |
| `groups: a list of 1 to 64 (none for a mod that only changes game files...)` | a mod with nothing else needs at least one group |
| `overlay <id>: either a file it carries or a build recipe, one of the two` | exactly one of `file`/`build` |
| `overlay <id>: its file must be in the patch under files/` | the `file` path must exist in the zip |
| `overlay <id>: its file does not match its sha256` (`Patch`) | recompute `sha256` of the carried bytes |
| `overlay <id>: expect_sha256 and sha256 are 64 hex digits` | 64 hex characters |
| `overlay <id>: ... a new file has no expect_sha256` | drop `expect_sha256` on `new: true` |
| `overlay <id>: an official DLC file is only made by a table-edit, opd-append or resource recipe ...` | no carried files for `dlc:` targets |
| `patch holds native code: <name>` | remove the `.aot`, `.o`, `.dll`, `.exe`, `.xex`, `.so` or `.dylib` entry (the loader never installs native code from a mod) |
| `overlay <id>: a new file goes inside an official DLC package (dlc:NN/...)...` | new files: `dlc:NN/` target and `from_sha256` |
| `<o> build: a <kind> recipe is {kind, params} and makes <target>` | the kind can't make that target (7.2 table) |
| `<o> build: frames and anims are lists of up to 32` | opd-append limits |
| `<o> build: a new frame is new:0 to new:N` | `new:k` beyond the recipe's frames |
| `<o>: <kind>'s output <x> is made for <path> only` | the overlay target must be the kind's path for that output |
| `<o>: <kind> reads ... which the resources block doesn't take` | add those files (from one source) to `resources` |
| `overlay <id>: <kind> reads the optional source <s>: its enabled_if names res.<s>=ready or res.<s>=absent` | add the condition |
| `packages are only for content that works on its own in the game...` | split: a packages mod can't also patch |
| `package <id> add <path>: res:<name> is not one of the mod's resources` | declare the file in `resources` |
| `features: {id: one of ...}` / `feature <id>: name it in needs` | built-in only; a user mod is incompatible anyway |
| status **incompatible**: "changes the game's program code" / a feature (`hodmods`) | user mods can't use code-patch or features (12) |
| status **incompatible**: `changes the game's code by address; this game is the OpenHoD build, which doesn't take code patches ...` | the mod has `groups`: OpenHoD takes none (5) |
| status **incompatible**: `made for <builds> only (the HoD proxy runs it on that build)` | an older PC build missing from `builds` (4) |
| status **incompatible**: `it names no build in "builds", and the HoD proxy runs a feature only on the builds a mod names` | the mod has no `builds` (4) |
| `character_layout: a mod with one names character-layout in needs, and only such a mod` | the block and the capability go together (2.6) |
| `item <x>: tested_index is the index it was made with, A-B (above the official ...)` / `no free <kind> index is left ...` (mod list) | `tested_index` in 2.4 |
| `changes <tag>, as <mod> does` / `needs the patch <id> on too` / `can't be on together with <id>` (Install, Start) | `touches`, `requires`, `conflicts` (2) |
| `needs the mod <name> on too` / `needs version N or later of <mod> (version M is here)` / `can't be on together with <mod>` (Install, Start) | `depends`, `conflicts_with` (2.3) |
| `works with <mod> only up to version N (version M is here)` / `load_after / load_before go in a circle: A -> B -> A` (Install, Start) / `it needs <feature>, which this OpenHoD build doesn't have` (mod list) | `depends.max_version`, `load_after` / `load_before`, `needs_features` (2.3a) |
| `uuid is not a UUID (...)` / `item <x> uuid is not a UUID` / `depends[N] uuid is not a UUID` | a canonical UUID, `identity.py --mint` (2.3) |
| `item <x>: no uuid (a mod with a uuid gives each of its items and packages one...)` / `package <x>: no uuid` | add a `uuid` to that entry (2.3) |
| `the mod: <a> and <b> have one uuid` | the mod, its items and packages each need their own UUID |
| `mod <id> has no uuid: a .hodmod without a "uuid" no longer loads ...` | add `"uuid"`: `identity.py --migrate <file>` prints the one the old rules gave the mod (keeps its identity, and the ones for its items and packages), `identity.py --mint` makes a new one (2.3) |
| `<where>: a mod with a uuid names items by uuid ({"item": "<item uuid>"}), not by id` | replace item ids with UUIDs (2.3b) |
| `<where>: a reference to another mod's item names its kind (...)` | add `kind` (and `tested` in a recipe) (2.3b) |
| `depends[N]: the mod's own uuid` / `... is named twice` / `depends and conflicts_with both name <x>` | fix the list (2.3) |
| `<mod> can't be added: its id <id> is the id of <other mod>, a different mod ...` (Add) | another mod uses that id: give the new one another `id` (2.3) |
| `<mod> is another version of <mod>, which is added under the id <id> ...` (Add) | one UUID, two ids: remove the added one first, or keep the id |
| `it is another version of <mod> (one uuid, another id ...)` (listed as broken) | two mod files with one UUID: remove one |
| status **incompatible**: the HoD proxy, or "this OpenHoD build", lacks something the mod needs (`hodmods`) | update the tools (the proxy ships with them), or OpenHoD |
| (phone) `it needs a part that is built on a PC, so it can't run on this device` | a new character in an app that can't build its program part (10.8) |
| (phone) `its enemy <x> needs compiled code, which can't run on this device (...)` | make the enemy a format 2 copy of a DLC enemy, or one with its own script (10.8) |
| (phone) `mods with items have to wait until your DLC is added: on the app's first screen press Look for new DLC, then try again` (music packs: the same words) | DLC files are there but not unpacked yet: the player presses that button (10.8) |
| (phone) `it needs your own copy of <game>: choose that file at the mod` | the player presses "Choose your copy of ..." at the mod (10.8) |
| (phone) `its files are still to be made from your copy of <game>: press Make its files at the mod` | the copy is there already (another mod or a level asked for it): the player presses "Make its files" |
| (phone) `it needs the installed folder of your own <game>, and this app can only take a game that is one file: play it on a PC` | a required source is a whole folder: such a mod runs on a PC only (10.8) |
| status **potential** (`check`) | your hashes don't match the player's files: expected for other game versions |
| `put it above <mod> in the list` (`check`) | a carried whole file must be applied before mods that edit the same file |
