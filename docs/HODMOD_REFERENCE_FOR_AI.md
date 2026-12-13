# .hodmod reference (for an AI writing or fixing a mod)

_License: CC BY-SA 4.0 (`LICENSE-docs`). The code examples in this guide are free to copy into your own mods without any conditions._

This is the complete syntax of a `.hodmod`, the mod format of the Harmony of Despair tools' Mod Loader, written so an
AI can make a valid mod, or fix one the loader refuses, without reading the loader's code. Every rule here is the
loader's own (`tools/hodlib/hodmod.py` `parse_manifest`, `Patch`, `check`; `recipes.py`, `resources.py`,
`modpackage.py`, `resrecipes.py`; `tools/modloader/hodmods.py`), checked against the code on 2026-11-25 for
0.5.0-SUPERALPHA. Both examples in section 13 parse with the loader's own parser.

The longer guide with background, how to find patch sites and how to test safely is `docs/MARKUP_AND_BUILD.md`. Where
the two differ, the code wins: the error message the loader gives is always the exact rule that failed. What we
fixed or changed in DanaCrysalis's CVHDmods while porting them (with commits) is `docs/research/DANA_HANDBACK.md`.

Contents: 1 the file · 2 top level · 3 options and conditions · 4 builds · 5 groups (memory and code writes) ·
6 overlays (game files) · 7 recipes · 8 resources · 9 packages · 10 features and the HoD proxy · 11 how the loader
checks, hashes and stacks a mod · 12 what a mod made outside the tools can and can't do · 13 examples ·
14 quirks · 15 errors and what they mean.

---

## 1. The file

A `.hodmod` is a **zip** holding:

| Entry | Rule |
| --- | --- |
| `hodmod.json` | required, UTF-8 JSON: the manifest (sections 2-10) |
| `files/...` | optional: files the mod carries. Nothing may sit outside `files/`; no `..`, no leading `/`. No `.aot`, `.o`, `.dll` or `.exe` entry anywhere ("patch holds native code") |

Limits: the zip at most 64 MB, 128 MB unpacked, 256 entries (counting `hodmod.json` and folder entries). `files/` entries are read into memory; a carried
overlay file must match its `sha256` (section 6) or the mod is refused.

`hodmod.build_patch(manifest, {"files/...": bytes})` makes the zip and parses it the way the loader will (it raises
`PatchError` with the loader's message if anything is off). That is the quickest way to check a mod.

## 2. Top level

| Key | Type | Required | Default | Rule |
| --- | --- | --- | --- | --- |
| `format` | string | yes | | exactly `"hodmod"` |
| `format_version` | int | yes | | exactly `1` (higher: "made for a newer Mod Loader") |
| `uuid` | string | yes (2.3): a mod without one is refused | | the mod's identity: what the tools key it by. A random UUIDv4, lower case `xxxxxxxx-xxxx-4xxx-xxxx-xxxxxxxxxxxx`; never changes between versions |
| `id` | string | yes | | `^[a-z0-9][a-z0-9-]{0,39}$`: the mod's file and folder name, not its identity. A mod added with the id of a mod already there that has another `uuid` is refused (2.3) |
| `version` | int or `"0x.."` | no | 1 | 1 to 1,000,000 |
| `needs` | list of strings | yes | | 1 or more capabilities (2.1), each one the mod uses; duplicates dropped |
| `title` | string | no | the id | at most 80 characters, no control characters (an empty title shows the id) |
| `summary` | string | no | `""` | at most 600 characters |
| `author` | string | no | `""` | at most 80 |
| `made_with` | object | no | | `{tool, version, level_format}`, written by the tools that made it; informational (anything else is ignored) |
| `published` | object | no | | tools after 0.9.0: where new versions are released, for the Mod Loader's **Check for updates**. `{"github": "owner/repo", "asset": "my-mod.hodmod"}`: a **public** GitHub repository (`owner` 1-39 letters, digits and `-`; `repo` letters, digits, `.`, `_`, `-`); `asset` (optional) the release file's name, ending `.hodmod`, needed only when a release carries more than one `.hodmod`. Tag each release with the mod's `version`: `v3` or `3` (a tag that isn't a number can't be compared, and the player gets only the release page). The loader asks GitHub's API for the latest release only when the player clicks Check for updates; Update downloads that release's file, which must be the same mod (`uuid` and `id`) with a higher `version`, backs up the copy in use and adds it with the same checks as Add. Anything else in the block is refused; a mod without it shows nothing. An older Mod Loader ignores it |
| `online` | string | no | `"same-set"` | `same-set`, `local-only` or `safe` (2.2) |
| `backup` | list | no | `[]` | only `"saves"`: the loader backs up the saves each time the mod is turned on |
| `warning` | string | no | `""` | at most 600; shown before the mod is turned on |
| `touches` | list of strings | no | `[]` | up to 32 tags of at most 80 each. **Enforced**: two mods that are on sharing a tag can't be on together ("changes X, as Y does"). The built-in mods use tags like `weapon-index-N` and `soul-index-N` for table rows they add: use your own tags, never copy theirs |
| `depends` | list | no | | up to 32 `{"uuid", "name", "min_version"}`: mods that must be on too (2.3) |
| `conflicts_with` | list | no | | up to 32 `{"uuid", "name"}`: mods that must not be on together with it (2.3) |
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
| `survival_arena` | object | when `needs` has `survival-arena` | | section 10.2 (built-in mods only) |
| `item_slots` | list | when `needs` has `item-slots` | | section 2.4: 1 to 64 items the loader numbers at each start |
| `enemy_kit` | object | no | | section 9.0 (needs `packages`) |
| `behaviour` | object | when `needs` has `behaviour` | | section 10.3: scripts and engine kinds (any mod) |

**Text fields** (title, summary, author, warning, labels, a write's `what`, the strings of `touches`, `requires`,
`conflicts`) may hold no control characters at all: **no newlines** anywhere, not even in `summary` or `warning`.

Any other key is ignored. Numbers in the manifest may be JSON integers or `"0x..."` strings (1-8 hex digits); the
table-edit recipes take `"0x..."` of any length too. Plain JSON integers only: a package's
`built_package`/`max_package`, resource recipe params, feature settings.

### 2.1 Capabilities (`needs`)

A mod must name every capability it uses, and must not name one it doesn't have a block for (`resources`,
`packages`).

| Capability | Lets the mod | A mod added by a player |
| --- | --- | --- |
| `memory-patch` | groups with `guest-module` writes (data in a character module) | yes |
| `file-overlay` | `overlays` | yes |
| `sprite-edit` | the `opd-append` recipe (and `card-icon-art`, which also needs the built-in-only `card-icon` feature) | yes (`opd-append`) |
| `table-edit` | the table-edit recipes (7.2) | yes |
| `resources` | the `resources` block (files from the player's own copy of another game) | yes |
| `sotn-convert`, `ooe-convert`, `dos-convert`, `por-convert`, `cotm-convert`, `hodis-convert`, `aos-convert`, `cv1-convert`, `cv2-convert`, `cv3-convert` | resource recipes reading a SotN disc, an OoE, Dawn of Sorrow or Portrait of Ruin ROM, a CotM, Harmony of Dissonance or Aria of Sorrow ROM, a Castlevania I, II or III (NES, USA) ROM | yes: `rom-sprite` makes your own art and `rom-sound` your own sound banks from an OoE, DoS, PoR, CotM, HoD (GBA) or AoS ROM or the SotN disc, `rom-icon` item icons (7.4-7.6); the named kinds make only the built-in ports' files (7.3) |
| `rks-convert` | resource recipes reading the player's installed Rosenkreuzstilette or Freudenstachel (Steam) | yes: `rom-sprite` (`dxlib-cells`), `rom-icon` and `rom-sound` (`dxlib-wav`) from the game's folder, which is only read (`ROM_ART_RECIPES.md` 15) |
| `pcgame-convert` | resource recipes reading the player's installed Touhou Luna Nights, Gestalt: Steam & Cinder or La-Mulana 2 (Steam) | yes: `rom-sprite` (`pc-frames`), `rom-icon` and `rom-sound` (`pc-wav`) from the game's folder, which is only read (`ROM_ART_RECIPES.md` 16) |
| `csplus-convert`, `lamulana-convert` | resource recipes reading the player's installed Cave Story+ or La-Mulana (Steam) | yes: `rom-sprite` (`png-sheet`), `rom-icon` and `rom-sound` (`png-game-wav`, `png-game-ogg`) from the game's folder, which is only read (`ROM_ART_RECIPES.md` 18) |
| `inti-convert` | resource recipes reading the player's installed Bloodstained: Curse of the Moon or Curse of the Moon 2, Grim Guardians: Demon Purge or Gal Guardians: Servants of the Dark (Steam) | yes: `rom-sprite` (`inti-osb`), `rom-icon` and `rom-sound` (`inti-sound`) from the game's folder, which is only read (`ROM_ART_RECIPES.md` 17) |
| `oos-convert` | resource recipes reading the player's own Castlevania: Order of Shadows (J2ME phone game: either v1.0.8 `.jar`, or a `.zip` holding them) | yes: `rom-sprite` (`j2me-frames`), `rom-icon` and `rom-sound` (`j2me-midi`, MIDI rendered by the tools' synth) from the `.jar`, which is only read (`ROM_ART_RECIPES.md` 22) |
| `pc98-convert` | resource recipes reading the player's own Rusty (PC-98) hard-disk image (`.hdi` / `.nhd`) | yes: `rom-sprite` (`pc98-tbl`), `rom-icon` and `rom-sound` from the disk, which is only read (7.4-7.6) |
| `item-slots` | the `item_slots` block (2.4): items numbered by the loader at each start | yes |
| `behaviour` | the `behaviour` block (10.3): Lua / WebAssembly scripts and engine kinds, run by the HoD proxy | yes (scripts use only the engine's API) |
| `packages` | the `packages` block | yes, standalone content only (9) |
| `code-patch` | groups with `host-*` writes (the game's program code) | **no** (built-in only) |
| `stage-time` | the `stage_time` block (10.1): the loader sets chapters' stage time limits while the game runs | **no** (built-in only) |
| `survival-arena` | the `survival_arena` block (10.2): the loader makes Survival play an installed arena chapter while the game runs | **no** (built-in only) |
| `collision-shapes`, `hidden-warp`, `nathan-dss`, `card-icon`, `pad-message-box` | HoD proxy features (the Glyphs, Shield Rod and Familiars features are retired: those mods run as behaviour scripts; `collision-shapes` and `hidden-warp` are legacy names that now run as engine kinds, 10) | **no** (built-in only) |

"Built-in" means a mod shipped in the tools' `tools/modloader/mods/` folder. A mod a player adds that names a
built-in-only capability is listed as **incompatible** (after it parses, before the game is checked).

### 2.2 `online`

HoD's netcode doesn't need players to run the same mods, so **no value blocks online play**. `online` only decides
whether the mod (with its options) goes into a mod list's short *set code* that players compare: only `same-set` mods
do. `safe` and `local-only` differ only in the loader's wording.

### 2.3 Identity: `uuid`, `depends`, `conflicts_with`, item references

The tools key a mod, its items and its packages by **UUID**, never by name: the `id`, `title`, item ids and names are
display text and file names, so renaming any of them breaks nothing (`docs/research/UUID_IDENTITY_DESIGN.md`;
the rules are `tools/hodlib/identity.py`).

- **A new mod** has a top-level `uuid`, and so does each `item_slots` entry (`docs/research/ITEM_SLOTS_SPEC.md`) and each
  `packages` entry (9): make each with `.venv/Scripts/python.exe -I tools/hodlib/identity.py --mint`. Upper case and
  braces are read; the canonical lower-case form is what the loader uses. The mod, its items and its packages may not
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
  `depends` / `conflicts_with`, `requires` / `conflicts` are read by id in the next release only.
- **Item references** (recipe params, a package's def-clone params, feature settings, behaviour `rows` and `items`): in a mod with a `uuid`, name
  items by UUID only. Its own item: `{"item": "<item uuid>"}` (plus `"as"`). Another mod's item:
  `{"item": "<item uuid>", "name": "Refectio", "kind": "glyph", "tested": 8}` (`kind` required, `tested` required in
  recipes, `name` for messages): the loader finds the item among the items of the mods that are on at each start (its
  mod off: "the item <name> is not on this start"). Item ids are display text: name items by UUID only (the item
  slots registry, `item_slots.json` v2, is keyed by item UUID: ITEM_SLOTS_SPEC.md §6).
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
- **Selling an item in the lobby shop** (`docs/research/SHOP_RE.md` §6.1): an `item_slots` entry of kind `weapon`,
  `armor`, `subweapon` or `consumable` may have `"shop": {"price": 1200, "unlock": "always"}`. `price` is the buy price
  in gold, 1 to 99,999,999 (the game buys it back for a quarter); `unlock` is `"always"` (default: listed from the start)
  or `"unlock"` (listed only once the game unlocks its extra shop stock). The shop lists the item on the tab of its kind
  for every character its row's character mask allows (weapon +0x38, armor +0x14, subweapon +0x22; consumables have
  no known mask): a sold weapon, armour or subweapon whose mask is 0 is refused. **Without `shop` the item is not sold**, even when its
  row was copied from a sold item. The loader writes the shop class and price itself: a `set` on the class (weapon
  +150, armor +78, subweapon +70, consumable +58, u16) is refused, and with `shop` also one on the price (+52, +70,
  +30, +48, u32). Souls, skills (glyph, spell, darkmagic, spirit, beast), martial arts and special items can't be sold.
- **An item's package** (`ITEM_SLOTS_SPEC.md` §5): an `item_slots` entry may have `"package": N` (1-99) when files
  of its own must sit next to its row: the game looks a DLC weapon's sprite up in the package that holds the weapon's
  row, so the Shield Rod's weapon names `"package": 2`, where its sprite overlays go. The loader then makes that
  kind's table in package N only (it must be installed, hold no table of the kind and have a `data/item` folder and
  the text banks); without `package` the loader picks the lowest package that can. Not for martial arts.
- **An item's highest index** (`ITEM_SLOTS_SPEC.md` §6; tools after 0.6.1): `"max_index": N` (at least its
  `tested_index`) when game code only accepts the item up to N, such as Shanoa's weapon gate (dllShanoa takes
  weapons 139-163 with glyphs v9's writes, `docs/research/WEAPON_INDEX_CAPS.md`): Arcus, Ascia and Scutum at
  161-163 name `"max_index": 163`. The loader numbers such items first, never above N (an index registered above
  it moves, with a note); with nothing free up to N the mod can't be on and says why. There is no lowest index:
  the official ones are always taken.
- **Who may use an item** (`docs/research/charhost/HOST_CARDS_RE.md` P1): an `item_slots` entry of a kind whose
  character mask is known (weapon, armor, subweapon, soul, darkmagic, spell, glyph, spirit, beast, martial) may have
  `"characters": [{"character": "<uuid>"}, ...]`, 1 to 4 references: the mod's own characters, or another mod's with
  `"tested"` (the seat it was made with) and `"name"` (no `"as"`: it is always the seat's bit). At each start the loader
  ORs each one's bit (`1 << (seat - 1)`) into the row's mask, after the entry's `set`, so the item follows its
  characters to whatever seats they get (set the mask to 0 to leave it to them; a sold item may then have mask 0). A
  listed character without a seat that start keeps the mod off ("the character X has no seat on this start").
  Refused for consumable and special (mask unknown). A character's equipment screen also needs the def's
  equipment-row mask (+0x2C) to show the item's row, e.g. a host def-clone's `"bits": [[0x2C, "u16", 0x3000, 0]]`
  for the RB and Enchanted rows of cards.

### 2.4 `item_slots` (the block's keys)

`"item_slots"`: a list of 1 to 64 items (needs `item-slots`, and the capability needs the block). Any other key in an
entry is refused ("unknown key"). Behaviour: `docs/research/ITEM_SLOTS_SPEC.md`.

| Key | Rule |
| --- | --- |
| `id` | `^[a-z0-9][a-z0-9-]{0,39}$`, unique in the mod |
| `uuid` | 2.3 |
| `kind` | `weapon`, `armor`, `subweapon`, `soul`, `darkmagic`, `spell`, `glyph`, `spirit`, `beast`, `martial`, `consumable` or `special` |
| `tested_index` | the index the item was made with: above the kind's official ones and below its count (the error names the range) |
| `max_index` | optional: the highest index it may get, at least `tested_index` and below the kind's count (above) |
| `from`, `from_sha256` | the kind's table the row is copied from (`data/player/<set>.dat` or `dlc:NN/data/item/<set>_dlcNN.dat`) and its sha256; both left out when `blank` |
| `row`, `blank`, `check`, `set`, `fill` | as a table-row recipe's row (7.2) but with offsets 4 .. size + 3 (14); the text offsets are the loader's own and can't be `set` |
| `text` | `{lang: [name, description]}` for `de`, `en`, `es`, `fr`, `it`, `ja`; `en` required, a language left out takes `en`'s; each string under 1024 bytes, or `{"game": [group 0-63, index 0-65535]}` |
| `shop`, `characters`, `package` | the notes above in 2.3 (`shop` only for weapon, armor, subweapon, consumable; `characters` not for consumable or special; `package` not for kinds that live in the base table) |

### 2.5 Keeping items, equipment and characters across versions and saves

The game save (`savedata.dat`) holds things by game number; the tools hand numbers out per start by UUID, and the
Mod Loader moves the save's bytes when a number changes. Everything a player keeps between versions of your mod hangs
on your UUIDs staying the same.

**Identity rules** (`docs/research/UUID_IDENTITY_DESIGN.md`, `tools/hodlib/identity.py`, `tools/hodlib/itemslots.py`):
- Keep the top-level `uuid`, every `item_slots` entry's `uuid`, every `packages` entry's `uuid` (a level, a
  character) and every custom enemy's local `id` the same in every release. Never mint new ones for an update.
- Raise the top-level `version` (1 to 1,000,000) in every release. Renaming `id`, `title` or an item's `id` or name is
  safe: they are display text.
- If a UUID changes, the thing is new to the loader. A new item starts with 0 copies. If it takes the old item's
  number, the remap clears that number's bytes: copies, equipped slots and mastery. If it gets another number, the old
  copies stay, unseen, at the old number. A character with a new UUID loses its stored rows and gets its default
  equipment. A level with a new UUID loses its chapter records. When the remap rewrites the save, it first copies the
  old one to `<loader data>/save_backups/<xuid>-<date>-remap.dat`. That copy is the only way back.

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
- Version guard (proxy with `hodstores 2`): every write stamps the store with your `version`. A store stamped by a
  newer version than the one installed is read-only for the whole start: `status()` is `"newer_mod"`, `set`, `clear`
  and `set_version` return false, and reads still work. The Mod Loader's Clear is the way back for a downgrade on
  purpose. Check `hod.store.writable()` before writing.
- Your own layout version: `hod.store.version()` / `hod.store.set_version(n)` (the header's `data_version`). Migrate
  in the `store` handler, and set the new number last.
- To take over another mod's store (a mod you replaced, with another UUID), use `"behaviour": {"store_from":
  ["<uuid>", ...]}` (at most 4). When your mod has no store of its own, the proxy reads the first listed store that
  exists and copies it into your folder at your first write. The source store stays.

**What to put in the store, and what not to:**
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
5. A removed item's copies stay in the save at its old number until another item gets that number, which clears
   them. A character's stored rows lose it (empty slot, mastery 0). Say so in the release notes.
6. Test the update on a copy of a save made with the old version. Check that copies, equipped slots, mastery and the
   character's rows come through (`hod.owned`, `hod.saved_equip`). The Mod Loader's notes list only what moved.

## 3. Options and conditions

`options`: up to 24 of

```json
{"id": "speed", "label": "Speed", "choices": [{"value": "fast", "label": "Fast"}, {"value": "slow"}], "default": "fast"}
```

| Key | Rule |
| --- | --- |
| `id` | `^[a-z0-9_-]{1,20}$` |
| `label` | at most 80 (default: the id) |
| `choices` | 1 to 8 `{value, label}`; `value` matches `[A-Za-z0-9_\-. ]{1,40}`; `label` at most 80 (default: the value) |
| `default` | one of the values (required) |
| reserved | `behaviour-debug`: a mod whose `behaviour` block has scripts gets the Mod Loader's own Debug switch under that id, so it can't declare one ("option behaviour-debug: the Mod Loader's own") |

**Conditions** (`enabled_if` on groups and overlays, and the keys of a write's value map) are a string of one or more
`key=value` joined by commas, all of which must hold:

| Form | Where | Holds when |
| --- | --- | --- |
| `<option>=<value>` | groups, writes, overlays | the player chose that value |
| `res.<source>=ready` / `res.<source>=absent` | overlays only | that optional resource source's files are taken (or not) |
| `dlc.<NN>=installed` / `dlc.<NN>=absent` | overlays only | that official DLC package is installed (NN: 01-04, 07, 11-16, 28, 29) |

At most 200 characters. A `res.` key must name an optional source of the mod's own `resources` block. Option
conditions are **not** checked against the declared options and values: a misspelt `power=High` (for the value
`high`) is accepted and silently never holds. In a write's value map the first key that holds wins; when none holds
the write is skipped (there is no default key).

## 4. builds

Which game builds the mod's groups and features were made for. Up to 16 of
`{"name": "...", "family": "wrexxial", "sha256": "<64 hex>", "tested": true}`.

| Key | Rule |
| --- | --- |
| `name` | required, at most 60; the name `host-*` targets key their `rva` by |
| `family` | `wrexxial` or `dojutsu` (Dojutsu is unsupported since 2026-11-22: target Wrexxial) |
| `sha256` | optional, 64 hex: the exe's hash |
| `tested` | true/false; false adds "not yet tested in the game" to a compatible status |

**Which names to list.** Wrexxial's setup compiles the game on each player's PC, so no two players' exes have the
same hash. A player's release build is named from its release tag: **`wrexxial-v0.6.0`**, or
**`wrexxial-v0.6.0-no-title-update`** when the game data has no title update (`default.xexp`). The loader also knows
a few exact exes by hash (`wrexxial-v0.3.1-9255d5a`, `wrexxial-v0.5.1-f966936`, `wrexxial-v0.6.0-2d977c2`, and
Dojutsu's). "compatible" needs the player's build name in `builds`, so list `wrexxial-v0.6.0` (and the
`-no-title-update` name if you tested there), and key `host-rva` offsets by those names; anything else shows
"potential". A mod with only overlays needs no `builds`.

## 5. groups (memory and code writes)

`groups` is a list of 1 to 64 groups, or empty for a mod that only has overlays, features, resources, packages, `stage_time`, `survival_arena` or `item_slots` (a `behaviour` block with scripts counts as a feature).

| Key | Type | Default | Rule |
| --- | --- | --- | --- |
| `id` | string | | at most 40, unique |
| `when` | string | | `early` (as soon as the game process exists; code writes) or `module:<module>` (each time that character module loads, stage start) |
| `families` | list | both | from `wrexxial`, `dojutsu` |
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
| `host-func` | code-patch | `guest_func` (0x82000000-0x8FFFFFFF), `aob`, `of`, `occurrence`, `offset` | the pattern searched inside the recompiled function of that guest address; the write must stay inside that function; up to 64 consecutive bytes |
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

Up to 64 overlays; `needs` must have `file-overlay`.

| Key | Type | Rule |
| --- | --- | --- |
| `id` | string | at most 40 |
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
  package (section 9) or a new-file recipe.
- A `dlc:NN/...` target is made only by a table-edit, `opd-append` or resource recipe, never a carried file.
- A target ending in `.dll`, `.exe`, `.o` or `.aot` is refused, carried or built: a mod never hands the game native
  code (game modules are made on the player's PC).
- `new: true` must match the recipe: a resource recipe's output says whether it is new; otherwise only `table-row`
  (not in append mode) and `def-clone` make new files, and a new file goes inside an official DLC package
  (`dlc:NN/...`) with its recipe naming the `from_sha256` of what it is made from.
- Two overlays of one mod on the same file apply in order: the second one's `expect_sha256` is the first one's
  result, not the game's file.
- `expect_sha256`/`sha256` are what *you* got on your game files. A player whose game file differs gets
  "potential" (the recipe still runs on their file), not "compatible".

## 7. Recipes (`build`)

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
`timing_from {file: .opd, anim}`. A frame reference is a number or `"new:<k>"` (the k-th of this recipe's `frames`).
At least one frame or animation. A write may use the number a new animation got (5.1).

### 7.2 Table-edit recipes (table-edit): `{"kind": ..., "params": {...}}` and nothing else

| Kind | Target | Params (short) |
| --- | --- | --- |
| `chest-items` | `data/stage/stageNN_NN_set[_hard].dat` (or `dlc:NN/...`) | `style` (4 = boss chest), `pools` [w2, w3] (optional), `expect_chests` 1-64 (optional; when given it must equal the chests matched), `add` up to 16 `[category, index, chance]`; the chance counts in **thousandths** (the game multiplies it by 10 and rolls out of max(total, 10000), before luck: 30 = 3%); `remove` (optional; tools after 0.6.1) 1-16 `[category, index]` taken out of every matched chest: the game's own entries (Dana's Lapiste `[3, 133]` and Pneuma `[3, 134]`) or another mod's already in the file; `add` or `remove` is required, and one item can't be in both. Remove changes only the chest's own entries, never its pools (an item a pool gives stays possible) |
| `table-row` | `dlc:NN/data/item/<set>_dlcNN.dat` (new) | `from`, `from_sha256` (`from` may be left out when every row is blank), `magic` (4 ASCII), `version`, `size` 4-4096, `first` (required), `last` (optional: the table's last word), and one row's keys or `rows` (1-32): `row`, `check` (≤64 `[offset, u16/u32, value]`), `set` (≤64 `[offset, u8/u16/u32, value]`), `fill` (≤64 `[offset, length, byte]`), `text_ids` (1-16 offsets of u32 text ids), or `{blank: true, set, fill, text_ids}` |
| `table-row` + `"mode": "append"` | `data/player/<set>.dat` or `dlc:NN/data/item/<set>_dlcNN.dat` | rows added to the target itself: no `from`, no `last`; `first` = the table's next free global index |
| `text-add` | `data/text/textres_<lang>.txrc` (or `dlc:NN/data/text/textresNN_<lang>.txrc`) | `lang` (de, en, es, fr, it, ja; the bank's own; required only with game strings), `strings` 1-64 `[group 0-255, index 0-65535, text or {"game": [group, index]}]`; each index the group's next free one; `lang` must be the target bank's own language (`textres_<lang>.txrc`) |
| `def-field` | `data/player/<name>.def` | `record` 0-255, `size` 4-4096, `header` 0-4096 (optional, default 0), `offset`, `type` u16/u32, `expect`, `value` |
| `def-clone` | `dlc:NN/data/player/<name>.def` (new) | `from` (a .def), `from_sha256`, `size` (= its length, 8-4096), `check`, `set`, `bits` `[o, type, or, clear]`, `text_ids`, `cut`, `append` (with `cut`); `check`/`set` types u8/u16/u32/`ascii:N`, `bits`/`append` u8/u16/u32 only; optional `seat` 12-15 (+0x04 gets the seat's id and +0x6C its module name `Test<id>`; the record must be at least 0x7C bytes) and `record` (8 to size - 4: a later record of a file of several, moved up behind the count word); no two written fields may overlap and none may lie past `cut`; it must change something. A host character's record (9.1): `{"from": {"host": "simon"}, "seat": n, "fields": {"hp": 400, "weapon": 196, ...}, "set", "bits", "text_ids"}`, where the template gives `from`, `from_sha256`, `size` and the stock checks (no `cut`/`append`), `fields` names the template's fields a mod sets (`tools/charhost/templates/<host>.json` `def`, clone `mod`) and the seat's module and model names are set from `seat` |
| `enemy-drops` | `data/enemy/enemyparam.dat` (or `dlc:NN/data/enemy/enemyparamNN.dat`) | `drops` 1-16 `[enemy resource name (1-15 of A-Za-z0-9_), category<<16|index, rate 1-1000]`, each enemy+item pair once |
| `table-bits` | `data/player/<set>.dat` (or `dlc:NN/data/item/<set>_dlcNN.dat`) | `magic`, `version`, `size`, `offset`, `type`, `test` (≥1), `set` (≥1), `expect_rows`; optional `copy` `{from, base, index}`: in each matching row the u32 at `from` also goes to `base + 4 × index` (not onto the mask field or `from`; a target holding another nonzero value is refused) |
| `font-glyphs` | `data/arc/font.arc` | `set`: `"arrows"` (← ↑ → ↓ ↖ ↗ ↘ ↙ added to the three Latin fonts, which text in de/en/es/fr/it draws from; a font that has them is left as it is) |
| `text-bank` | package files only (section 9) | `lang`, `groups` 1-64, `strings` ≤256 `[group, {"game": [g, i]} or {"text": "..."}]` |

Text (text-add, text-bank) is under 1024 UTF-8 bytes per string, with no control characters except a newline.
Item categories (chest-items, drop codes): 3 weapon, 4 armour, 5 sub-weapon, 6 soul, 7 dark magic, 9 glyph,
12 martial art, 13 use item; the index is the global item index. Field types are big-endian. Official index ranges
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

They make files from the mod's `resources` and the player's own game files. One run makes every output of its kind,
and **every output must be claimed** by an overlay (target = the kind's path for that output), a feature's `data`, or
a package's `make`. The kind decides each output's path and whether it is new. Kinds: `sotn-rod-sprite`
(`{"sprite_id": 1-255, "package": NN}`), `sotn-shield-spells`, `sotn-shield-rod-bank`, `sotn-familiar-art`,
`sotn-familiar-bank`, `sotn-card-icon` (SotN's familiar-card icon into cell 81 of the base item sub sheet
`data/gimmick/icon/icon00_sub.dds`), `ooe-refectio-art`, `ooe-arma-custos-art` (params: the glyph's frame layout, which must equal
the feature's settings), `card-icon-art` (`{"files": {"card_slot_icon_source.png": "files/..."}}`), `debug-font-art` (`{}`, any mod, capability `sprite-edit`: a white 8x8 block as frame 0 and a 5x7 font as frames 32-126, the ASCII code, for flat colour quads and text tinted with `hod.draw_quads` colours or `hod.draw`'s `tint`; new files `data/opd/skill/dbg/p_dbg00.opd`, `f_dbg00.csr`, `c_dbg00.col`), `cotm-nathan-art`,
`cotm-nathan-bank`, `nathan-module`, `nathan-menu-art`, `cotm-worm-art`, `cotm-cerberus-art`, `cotm-bomber-art`,
`cotm-voice-banks`, `cotm-enemy-modules`, `cotm-kit-modules`. **These named kinds only make the built-in ports' files.**
For your own sprite art from the player's Order of Ecclesia or Circle of the Moon ROM, use the generic kind
`rom-sprite` (7.4); for sound banks from those ROMs or the SotN disc, `rom-sound` (7.5); for item icons from the SotN disc, the CotM ROM or
Rusty's disk, `rom-icon` (7.6); for a SotN weapon's sprite, `rom-weapon` (7.7). `sotn-familiar-art` with `{"behaviour": true}` makes `art.json` (a behaviour data file, by recipe) in place of
familiars.dat. For anything else (other games), make the art yourself and carry it in `files/`, or add it
to a package from the player's dump (`add`, section 9). Several kinds are built-in only in practice: `card-icon-art`
gives the `card-icon` feature's settings, the `ooe-*` kinds need their glyph feature, and `sotn-shield-spells` /
`sotn-familiar-art` make feature data that must be claimed, and features are built-in only. A kind's disc/ROM inputs must all be in the `resources`
block, from one source (a required ps1-disc source, or a ROM source with the right game code; an optional source
only for a kind that runs without it, and such an overlay must name `res.<source>` in `enabled_if`).

`character-menu-art` (any mod with a character; capability `packages`; reads only the player's game): a character's
four menu textures from your portrait, laid out like a reference character's. Params `{"files": {"portrait.png":
"files/..."}, "reference": "dlc:NN" (an official DLC) | "base", "slot": the reference character's menu number (Simon
in dlc:15: 9; Jonathan in base: 0), "seat": 12-15, "crops" (optional: {"select", "panel", "face"}: [left, top, right,
bottom] fractions of the portrait)}`; no default seat. Outputs `chara_SEL<NN>.dds`, `ui_chara<NN>.dds`, `ui_face<NN>.dds`,
`g_face<NN>.dds` (NN = seat - 1) in the package's `data/menu/` (a package's `make`: `"data/menu/": {"kind":
"character-menu-art", ...}`; when the loader seats the character elsewhere it runs the kind for that seat, as for
`def-clone`). The face panel's frame
is the one shared by the reference's panel and the base game's five; your portrait never touches the frame.
`nathan-menu-art` is this kind with Simon's reference and seat 12.

`module-clone` (any mod; reads only the player's official DLC): one official DLC module cloned into a clone slot.
Params `{"template": "DLL_FCbat" | "DLL_Region" | "dllshotRegionHuman" | "dllshotSoulFCzombi", "name", "slot":
"0x86000000"-"0x87F00000" or "0x89F00000"-"0x8BE00000" (1 MB steps; 64 slots), "strings": {name: text}, "set": {name: number}}`; `name` is `DLL_` + 5
letters or digits for an enemy template, `dllshot` + 1-24 letters or digits for a shot template. `strings` renames
the template's own text in place (never longer than the original; `{name}` is the clone's name): DLL_FCbat
`common_sprite`, `sprite`, `module_name`; DLL_Region `pdb_path` (Cerberus's clone uses it as a voice bank name),
`sprite`, `module_name` (`module_name` only with `sprite`: the sprite path holds it); dllshotRegionHuman `sprite`; dllshotSoulFCzombi `common_sprite`, `sprite`. `set` changes
the template's one-number code words: dllshotRegionHuman `shot_id`, `attack`; dllshotSoulFCzombi `category`,
`soul_id`, `attack` (only the encoding is checked: an id the game's tables have no row for misbehaves in the
game). No addresses and no code of your own; the CotM enemies' module names and slots (0x87600000 and up) are
theirs. `"art": "template"` (DLL_FCbat only; Mod Loader after 0.6.1): an enemy clone with no art of its own
also gets the template's sheets (`p_FCbat.opd`, `c_FCbat.col`, `f_FCbat.csr`, byte copies from the player's DLC 04) as
kit sprites of the clone (`<name>/sprites/<name>/`); `strings.sprite` must then be `data/enemy/{name}/p_FCbat.opd`
(the game looks a module's sheets up in the level's package: a clone left on the template's path is invisible and
can't be hit). Point `common_sprite` at a missing path of the clone's (as the CotM clones do): the real one asked
from a level package takes Charlotte's R. Fireball's sprite (the clone may then lack effects the Bat draws from that shared sheet). Output `<name>.dll`: an enemy template's goes in the mod's
enemy kit (today only the CotM enemies' kit places it; a kit any mod can declare is the next step), a shot template's
in a package's `dll/shot/` (shot modules stay the tools' own mods' while the HoD proxy registers only the CotM
enemies' seven names).

### 7.4 Pull art from a ROM: `rom-sprite` (a walkthrough)

`rom-sprite` makes HoD sprites from frames of the player's own ROM, as your params say. No Python is needed and the
mod carries no game art: the player's Mod Loader reads their ROM and their game files at Start. The full spec is
`docs/research/ROM_ART_RECIPES.md`, and three worked recipes are in `tools/hodlib/rom_art/` (`refectio.json`,
`arma_custos.json` and `cotm_worm.json`, the built-in mods' art written this way).

| `rom` | ROM | source formats | capability (`needs`) |
| --- | --- | --- | --- |
| `YR9E` | Order of Ecclesia (USA), `nds-rom` | `ooe-sprite`: `sprite` (`so/*.dat`), `texture` (`sc2/*.dat`), `palettes` `{at, size, skip}`; or `ds-sprite` (below) | `ooe-convert` |
| `ACVE` | Dawn of Sorrow (USA), `nds-rom` | `ds-sprite`: `sprite` (an `so/` file, or `{"ram"}` / `{"ptr"}` in the game's code), `pages` (the `sc/` files, in the sprite's page order), `palettes` (`{"ram"}` / `{"ptr"}` palette list, or `{at, size, skip}`), `code` (`"arm9"` and overlay numbers a RAM address is in) | `dos-convert` |
| `ACBE` | Portrait of Ruin (USA), `nds-rom` | `ds-sprite`, as above | `por-convert` |
| `AAME` | Circle of the Moon (USA), `gba-rom`; the European ROM (`AAMP`) runs these recipes too | `cotm-enemy` (`enemy` index), `cotm-sheet` (part block, tiles, palette offsets) | `cotm-convert` |
| `ACHE`, `ACHJ` | Harmony of Dissonance (USA; the European `ACHP` runs `ACHE`'s), Byakuya no Concerto (Japan), `gba-rom` | `gba-sprite`: `sprite`, `gfx_list` (or `pages`), `palettes` (a palette list), `anims` `{at, count}` (HoD sprites have no list of their own); `gba-cells`: `gfx_list` or `pages`, `palettes`, `cell` `[w, h]`, `origin`, `anims` | `hodis-convert` |
| `A2CE`, `A2CP`, `A2CJ` | Aria of Sorrow (USA, Europe), Akatsuki no Minuet (Japan), `gba-rom` | `gba-sprite` (its own animation list), `gba-cells` (Soma: his poses are 64x64 cells, `cell` `[64, 64]`, `origin` `[-32, -47]`) | `aos-convert` |
| `BXKE-ACH`, `BXKE-A2C`, `BXKP-ACH`, `BXKP-A2C` | the Castlevania Double Pack (USA `BXKE`, Europe `BXKP`): its Harmony of Dissonance (`-ACH`) or its Aria of Sorrow (`-A2C`), `gba-rom` accepting the cart's code; the whole 16 MB ROM `{offset 0, size 16777216}` | as `ACHE` / `A2CE` | `hodis-convert` / `aos-convert` |
| `NES-CV1-USA`, `NES-CV2-USA`, `NES-CV3-USA` | Castlevania, Simon's Quest, Dracula's Curse (NES, USA), `nes-rom` (told by the body's SHA-1: no game code in an iNES file) | `nes-sprite`: `chr` (loads into the 8 KB of patterns), `palettes`, `table` + `cpu` + `layout` (the game's metasprites), or inline `frames`. `tools/nes_sprite_info.py` has Simon (CV1, CV2), Trevor, Grant, Sypha, Alucard and the pickups as presets (`ROM_ART_RECIPES.md` section 14) | `cv1-convert` / `cv2-convert` / `cv3-convert` |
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
3. **List the output frames.** Each entry is either `{"src", "frame": n}` or, for OoE, `{"src", "anim", "step"}`. With
   `"pack": "rows"` (the default), each frame becomes one image and the images are packed onto 128x128 pages. A frame
   can add `ops` (`move`, `flip`, `tilt`, `rotate`, `scale`, `crop`), a `palette` number, and a `box` or `false`. With
   `"pack": {"pages": [...]}`, the source texture becomes the page itself (OoE). Those frames keep their parts and can
   use `only`, `dx`, `dy`, `band_of` and `raw`. Pages keep x flips only: a frame with a y-flipped part needs `"pack":
   "rows"`, and x-flipped parts need their page listed again as `{"src", "mirror": true}` (a second page file,
   `f_<name>_1.csr`). `{"empty": true}` gives a blank frame.
4. **Name the files and where they go.** Each sprite has `opd`, `pages` (a stem `f_x`, or a list), `col`, `palettes`
   (`{src, index, clear0}`) and `to`. `to` is either `file:data/opd/<folder>/` or `file:data/enemy/<folder>/` (new game
   files), or `package:data/<folder>/` (files of your package). `anims` and `boxes` are optional. `pictures` makes a
   scaled PNG or DDS from frames, such as a Compendium picture.
5. **Claim every output.** For a `file:` output, add an overlay `{"target": "<to folder><name>", "new": true, "build":
   {"kind": "rom-sprite", "params": {...}, "output": "<name>"}}`. For a `package:` output, use a package `make`.
   Overlays that share params share one run.
6. **Optional: run without the ROM.** Make the ROM source `"required": false` and add a `fallback`. With `{}` the
   recipe makes nothing. With `{"sources": {"x": {"format": "png-pages", "pages": ["files/..."]}}, "sprites": [...]}`
   it uses your own carried indexed 128x128 PNG pages with `raw` frames. Each overlay names `res.<source>` `ready` or
   `absent` in `enabled_if`. A recipe with a fallback writes `file:` outputs only. An optional `"note"` in the fallback
   (1-120 characters of plain text, e.g. "Dana's generated art for the Refectio glyph") is what the Mod Loader tells the
   player they get without the ROM.

A minimal CotM example: two frames of enemy 7 (the Skeleton Bomber) in the 8-bit Bat's container, in your package:

```json
{"kind": "rom-sprite", "output": "p_Mine.opd", "params": {
  "rom": "AAME",
  "sources": {"bomber": {"format": "cotm-enemy", "enemy": 7}},
  "template": {"opd": "dlc:04/data/enemy/DLL_FCbat/p_FCbat.opd", "csr": "dlc:04/data/enemy/DLL_FCbat/f_FCbat.csr",
               "col": "dlc:04/data/enemy/DLL_FCbat/c_FCbat.col"},
  "sprites": [{"opd": "p_Mine.opd", "pages": "f_Mine", "col": "c_Mine.col", "to": "package:data/enemy/Mine/",
               "frames": [{"src": "bomber", "frame": 0}, {"src": "bomber", "frame": 1, "ops": [["flip", "x"]]}],
               "palettes": [{"src": "bomber"}], "rest": 0, "boxes": {"inset": [2, 1], "min": 2},
               "anims": {"count": 1, "tail": 1, "default": [[0, 8], [1, 8]]}}]}}
```

**Rusty (PC-98):** take the sheet's `.TBL` and `.DAT` and a stage palette `.RGB` by path (section 8: a `pc98-hdi`
source; `docs/research/PC98_RUSTY_FORMATS.md` 7 has a ready block). Only `"pack": "rows"`; `frame` is the `.TBL`'s
frame number (PAGE0 is Rusty: 0-33 face left, 39-72 are the same frames mirrored). The PC-98 has one palette for the
screen, so the `.RGB` you name (`BG1.RGB`, the first stage's, ...) is the look you get; palette `index` is 0. The
sheet's opaque black (colour 0, her outlines) moves to `black` (default: the lowest colour the sheet never draws: 1 for
PAGE0), as HoD draws colour 0 transparent. The `.TBL` holds no draw offsets: each frame's origin is its bottom centre
(`origin`: `center` or `top-left` instead); adjust a frame with `["move", dx, dy]`. `"origin": "game"` places frames where Rusty's game draws them:
PAGE0 (her) and PAGE1 (her whip, lined up with her) with `"exe": "JO.EXE"` (take it too: read from its program), any
other sheet (enemies, items, bosses) at the game's own draw point. `python tools/pc98_anim.py JO.EXE` (or
`ENEMY1.COM`, or `DISK.hdi ENEMY1.COM`) prints the game's tables: her frames' places, the whip, hurt and special-move
tables, each stage's enemy scripts (frames, parts, ticks); her other motions' frames (chosen by code) are a table in
`PC98_RUSTY_FORMATS.md` 4. PC-98 pixels are 1.2 times taller than
wide, so
`scale` (default `"aspect"`) narrows frames to square pixels; `"none"` keeps the raw pixels, `"shanoa"` (or
`alucard`, `richter`, `yoko`) stands frame 0 as tall as her, and `{"mode": "match" | "factor", ...}` sets a height or
free factors (`PC98_RUSTY_FORMATS.md` 4).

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
`CGAssets/OBJ/PL/Pl1_01/Pl1_01.osb` (Servants) (`ROM_ART_RECIPES.md` 17.6); their sounds are not read.

What it can't do: run ROM code (traces), read other releases or games than the table lists, replace a game file that
already exists (`file:` outputs are new), or make sounds. Errors name the sprite, the frame and the reason.

### 7.5 Pull sounds from a ROM: `rom-sound` (a walkthrough)

Spec: `docs/research/ROM_ART_RECIPES.md` section 7. One run makes XACT banks (`<NAME>.xsb` + `.xwb`, and an optional
VXJ_ twin for Japanese voices) with your cue names, from the player's own Circle of the Moon (`AAME`), Order of
Ecclesia (`YR9E`), Dawn of Sorrow (`ACVE`) or Portrait of Ruin (`ACBE`) ROM, their Symphony of the Night (USA) disc
(`"rom": "SLUS_00067"`, its volume id), or their Rusty (PC-98) hard-disk image (`"rom": "PC98-RUSTY"`); also the
other GBA releases and the Double Packs' two games (`m4a-song`, `ROM_ART_RECIPES.md` 13.6) and the three USA NES
games (`nes-sound`). Capability: the ROM's (`cotm-convert` / `ooe-convert` / `dos-convert` / `por-convert` /
`sotn-convert` / `pc98-convert`; `hodis-convert` / `aos-convert`; `cv1-convert` / `cv2-convert` / `cv3-convert`). DoS and
PoR take `sdat-strm` and `sdat-wave` as OoE does, from their own `.sdat` (take it by the path your ROM's file list
shows; not yet checked on a real DoS or PoR ROM).

1. **Resources block:** a `gba-rom` source accepting `AAME` that takes the whole ROM (`{"offset": 0, "size": 8388608}`),
   or an `nds-rom` source accepting `YR9E` that takes `data/sound_data.sdat` (each with its sha256), as for `rom-sprite`;
   for SotN a required `ps1-disc` source accepting volume id `SLUS_00067` that takes `SLUS_000.67`, `DRA.BIN` and, for
   each servant bank a sound names, `SERVANT/<bank>.VH` and `.VB`; for Rusty a `pc98-hdi` source that takes the files
   the sounds name (`VOICES.PPL` + `VOICES.PPT`, or a `.PPS`).
2. **Sounds:** name each one. CotM: `{"format": "m4a-song", "song": N}` (an m4a song number; CotM's effects and voices
   are songs too). OoE: `{"format": "sdat-strm", "sdat": "data/sound_data.sdat", "strm": "STRM_SHA_A01"}` (a stream by
   its symbol name: Shanoa's voices `STRM_SHA_*`, enemy voices `STRM_EN_*`) or `{"format": "sdat-wave", "sdat": ...,
   "swar": "WAVE_SE_00", "wave": 3}`. SotN: `{"format": "sotn-sound", "id": "0x62F", "bank": "common" | "SD_FAIRY"
   ...}` (a sound id of DRA.BIN's sound table, played as the game plays it, scripts and pitch included; rendered at
   44.1 kHz stereo; `bank` common = DRA.BIN's own, else a `SERVANT/` VAB). Rusty: `{"format": "pc98-voice", "ppl":
   "VOICES.PPL", "ppt": "VOICES.PPT", "index": N}` (one of her 72 voices) or `{"format": "pc98-pps", "pps":
   "GAMES.PPS", "index": 0-13}` (a PPS effect); both are 4-bit linear PCM at 16 kHz, resampled to the bank's `rate`.
   Optional `"seconds"` (default 10, at most 20).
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
3. **Conversion** (whole recipe): `rate` (22050 default; an m4a or NES recipe 44100, 22050 or 11025), `channels` (1 default),
   `trim` and `fade` (true: silence trimmed, 5 ms fade-out). Per cue: `cut` (seconds), `gain_db`, `category`. Per
   bank: `peak` (normalise the bank so its loudest sample is this, e.g. 29000), `volume` (XACT byte, 110 default),
   `category` (7 default: voices).
4. **Banks:** `{"name": "VX_ENEMY_X", "to": "package:data/sound/" | "file:data/sound/", "twin": {"name":
   "VXJ_ENEMY_X", "cues": "vxj" | "same"}, "cues": [{"name": "VX_X_ROAR", "sound": "roar"}, ...]}`. Cue names must
   be unique among all loaded banks (the game plays the first match), so prefix them with your mod's tag. `"layout":
   "cvhd"` writes a bank as CVHDmods' SotN ports do (one complex cue a wave, the game's distance attenuation on each
   sound; a cue may then set its own `volume`); the default `simple` is one plain cue a wave.
5. **Claim each output**: a package's `make` (package:) or an overlay per file (file:), output = the file name.
6. **Play them**: an enemy module names its bank; a behaviour script loads it with
   `hod.sound_bank("data/sound/VX_ENEMY_X.xsb", "data/sound/VX_ENEMY_X.xwb")` and plays `hod.sound("VX_X_ROAR", x, y)`.
   A script's `hod.sound_bank` loads a bank from the game's files or a `file:` overlay (`D:\data\sound\`), else, from
   the proxy after 0.7.3, from the one HoD package that holds both files (a `package:` bank, opened on the package's
   `DLCnn:` mount as an enemy module's bank is; game-checked 2026-12-05). A bank found in no package or in two is logged
   and not loaded. `hod.sound` answers true only when a loaded bank has the cue; a cue no loaded bank has is not
   played and answers false. (Proxy 0.7.3 and older: a `package:` bank fails to open, `NtCreateFile FAILED:
   path='D:\data\sound\...'`, and `hod.sound` still answers true; so use `file:` for a script's bank there.)
   **Stopping a cue (proxy after 0.8.1, spec v0.45):** `ok, h = hod.sound(cue, x, y)`: `h` is a sound handle whenever
   the game played the cue (nil otherwise). `hod.stop_sound(h)` stops it at once (true: sent; false: stale, already
   ended, another mod's, of another stage, or no game call possible here); `hod.sound_playing(h)` -> true / false, nil
   when no game call is possible (use it to restart a loop or wait for a cue's end). 32 live handles per mod (ended
   cues are reclaimed first; past 32 the cue plays without one). Handles go stale at stage start and end; a mod that
   fails closed has its playing cues stopped. Only this machine's cues: nothing is sent. WASM `sound_play(cue*, n, f64
   x, f64 y) -> i32` handle (0 none), `stop_sound(h) -> i32`, `sound_playing(h) -> i32` (-1 no call now).

Limits: 64 sounds and 600 s in all a recipe, 8 banks, 256 cues a bank, 4 MiB per .xwb. All game sound shares one
16 MiB heap (more with "Bigger sound memory"); keep banks short (22050 Hz mono is about 43 KB a second). No loop
points yet (cut a looping sound) and no OoE SSEQ sequences (use streams and waves). Our Nathan, CotM enemy, Shield Rod
and Familiars banks are this kind's data (`tools/hodlib/rom_art/nathan_bank.json`, `cotm_voices.json`,
`shield_rod_bank.json`, `familiar_bank.json`): copy their shape.

### 7.6 Pull item icons from a disc, ROM or disk image: `rom-icon`

Spec: `docs/research/ROM_ART_RECIPES.md` section 9. `{"kind": "rom-icon", "output": "icon00_sub.dds", "params":
{"rom": "SLUS_00067", "sheet": "sub", "icons": [{"cell": 81, "relic": 18}, {"cell": 90, "icon": 120, "palette": 5}]}}`:
each icon goes into a free cell of one base icon sheet (`item`, `sub`: 0-127; `weapon`: 0-255; `armor`: 0-383). The output is the
game's own `data/gimmick/icon/icon00_<sheet>.dds`, changed; claim it with an overlay (no `new`, `expect_sha256` of
the game's sheet). It stacks like `item-icon-art`: a cell that already holds that exact icon is left alone, a taken
cell is refused. Up to 8 icons. An item draws the cell its row's icon word names (souls: the sub sheet). What an icon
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
| `OOS-J2ME` (Castlevania: Order of Shadows, J2ME `.jar`) | `file` (a picture's resource number: `"40"` the 8x8 item icons) and one of `frame` (as the game cuts it; take `metainfo.bin` too) or `rect` `[x, y, w, h]`; optional `size` (nearest-neighbour, at most 16x16); centred | `oos-convert`; a `j2me-jar` source taking the files. Example: `examples/script_features/oos_icons` (item icon frame 3 in cell 94) |

Nathan's card (all 20 DSS cards share it): `{"cell": 80, "parts": "0x454140", "tiles": "0x4548A4", "tiles_size":
7104, "tile_base": 768, "palette": "0x453EC0"}`. Rusty's sub-weapon pickups: `PAGE2.TBL` frames 9 (Chappy), 8
(Hourglass), 6 (Mind Slasher), 7 (Shadow Dance) with `"rgb": "BG1.RGB", "crop": [6, 26], "size": [16, 15]`. The
Familiars' card icon is this kind's data (`tools/hodlib/rom_art/sotn_card_icon.json`). Each accept entry still pins the release by sha256 as section 8 says (a `pc98-hdi` one by its `files`, as
`examples/script_features/pc98_rusty_art`); `tiles_size` is needed even with `lz77`.

`item-icon-art` (a mod's own 16x16 PNGs) takes up to 8 drawings too: `files` `item_icon.png`, `item_icon2.png` ...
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

### 7.7 Port a SotN weapon's sprite: `rom-weapon`

Spec: `docs/research/ROM_ART_RECIPES.md` section 11. `{"kind": "rom-weapon", "output": "P_ARSW1B.OPD", "params":
{"rom": "SLUS_00067", "slot": 7, "animations": "0x8017AC28", "count": 1, "template": "opd/weapon/ar/P_ARSW04.OPD",
"palette": "C_ARSW03.COL", "page_header": "opd/weapon/ar/T_ARSW03.CSR", "sprite_id": 27, "package": 2}}` makes
`P_ARSW<id>.OPD` and its page(s) `T_ARSW<id>.CSR` / `T_ARSW<id>B.CSR` (new files: one overlay with `new` each) from
a BIN/WEAPON0.BIN slot (its frames, hitboxes and animation records at `animations`, `count` of them), shaped like the
game sprite `template`, drawn with the template's palette. They go into `dlc:NN/data/opd/weapon/ar/` of the official
package `package` whose weapon table holds your weapon's row, or into the base folder without it. Capability
`sotn-convert`; resources: a required `ps1-disc` source accepting `SLUS_00067` that takes `BIN/WEAPON0.BIN`. The
Shield Rod's sprite is this kind's data (`tools/hodlib/rom_art/shield_rod_sprite.json`).

### 7.8 Find art and sounds to use: the Mod Loader's Art & Sounds page

The Mod Loader's **Art & Sounds** page (`/artbrowser`) lists what the `rom-sprite`, `rom-sound` and `rom-icon` readers
can take from the player's own copies: add a ROM, disc, disk image, installed game or collection, pick its game, browse
sprites (frames, palettes, animations), sounds (played) and icons, edit the reader spec, then **Make snippet**. The
snippet is a ready fragment: `needs`, a `resources` block for that copy (files pinned by sha256) and either a package
`make` entry (sprites, sound banks) or an overlay (icons, with its hashes when the game's files are set up). Copy it
into `hodmod.json`, or **Add to draft** to merge it into a mod open on the HoD Mods page (an existing source for the
same game is reused). Previews are made in memory; nothing is saved. Spec: `docs/research/ROM_ART_RECIPES.md` section 20.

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
| limits | 1 to 4 sources, up to 8 accept entries per source, 1 to 256 files, 8 check files per accept entry, 256 MB in all |
| source `id` | `^[a-z0-9][a-z0-9-]{0,19}$`; `label` ≤80, `hint` ≤300 |
| source `kind` | `ps1-disc` (.iso, .bin, .cue, .chd), `nds-rom` (.nds), `gba-rom` (.gba), `nes-rom` (.nes); `pc98-hdi` (.hdi, .nhd: a PC-98 hard-disk image's first FAT12/16 partition); a `.zip` holding one is read too; `dxlib-game` (.exe: a DxLib game's program in its install folder, never a zip; paths go on into its `.dat` archives: Rosenkreuzstilette, Freudenstachel); `png-game` (.exe: the program of a game whose art is plain files, in its install folder, never a zip: Cave Story+, La-Mulana); `pc-game` (.exe: a GameMaker or Unity 2021.3 or 2017.2 game's program in its install folder, never a zip; paths go on into `data.win` or a `.assets` file and give frames or sounds: Touhou Luna Nights, Gestalt, La-Mulana 2); `inti-game` (.exe: Bloodstained: Curse of the Moon's `COTM.exe` or the `game.exe` of Curse of the Moon 2, Grim Guardians: Demon Purge or Gal Guardians: Servants of the Dark, in its install folder, never a zip; paths are the names the game asks for); `j2me-jar` (.jar: a Java phone game, Castlevania: Order of Shadows, or a .zip holding its .jar files; paths are resource numbers `"36"` and `metainfo.bin`) |
| `required` | default true; an optional source may be named in overlay conditions |
| `accept` | the dumps you accept: a disc by `volume_id` + its `files` hashes; an NDS ROM by `game_code` + `files` or whole `sha256`; a GBA ROM by `game_code` + whole `sha256`; a PC-98 disk by its `files` hashes alone (no game code on the disk: its `game_code` is the name recipes use, `PC98-RUSTY`), with an optional `folder`, the release's game folder that every path of that variant is under (Rusty: `RUSTY` on the Japanese disk, the root on the English one), or `"*"`: each file is found by its name anywhere on the disk (the copy with the right sha256); unknown keys are refused here; a DxLib game's folder (`dxlib-game`) by its `files` hashes alone too (the program's, `rks.exe`; `game_code` `RKS-STEAM` or `RKSF-STEAM`), with no `folder`; a `png-game` folder the same way (`game_code` `CSPLUS-STEAM` or `LAMULANA-STEAM`; the examples check the page they take, as paths have no `+`); an `inti-game` folder the same way (`game_code` `COTM-STEAM`, `COTM2-STEAM`, `GGDP-STEAM` or `GGSD-STEAM`); a GameMaker or Unity game's folder (`pc-game`) the same (`touhou_luna_nights.exe`, Gestalt's `GameAssembly.dll`, La-Mulana 2's `LaMulana2_Data/Managed/Assembly-CSharp.dll`; `LUNANIGHTS-STEAM`, `GESTALT-STEAM`, `LAMULANA2-STEAM`); a J2ME `.jar` (`j2me-jar`) by `game_code` `OOS-J2ME` + `files` (`metainfo.bin`'s sha256: the same in both v1.0.8 builds). Every variant has at least one file taken from it |
| file `name` | `raw/<folder>/<path>` (`<folder>` lower case: `[a-z0-9][a-z0-9_.-]{0,40}`), at most 6 more parts (no part starting/ending with a dot, no Windows device names) |
| file `get` | `{"path": ...}` inside the dump, or `{"offset", "size"}` (a ROM range; GBA: ranges only; a disc, PC-98 disk or game folder: paths only) |
| file `sha256` | one value, or `{variant id: sha256}` |
| file `size` | optional; counts toward the 256 MB limit |
| accept `id` | distinct, `^[a-z0-9][a-z0-9-]{0,19}$` (default `v<k>`) |
| variants | every `accept` entry needs at least one file taken from it (a `sha256` map that names its id, or a single `sha256`): "no file is taken from its variant" |
| other keys | unknown top-level keys of the block are refused (unknown keys inside sources, accept entries and files are ignored) |
| `make` | absent or `[]` (converters are resource recipes, 7.3) |

The player picks their dump in the mod's settings (the gear); files go to
`<loader data>/hodmods/<mod id>-RESOURCES-<12 hex of the block's hash>/` and are deleted only with the mod. Until then
the mod's status is **needs-files**. Taken files are never part of a mod list's set code, and the mod never carries
them.

**Steam collections:** for a `gba-rom`, `nes-rom` or `nds-rom` source the player may pick the `game.exe` of Konami's
Castlevania Advance, Anniversary or Dominus Collection; the loader reads the games it holds (never writing there) and
takes the first one an accept entry takes. A collection's GBA or NES copy is a patched ROM: accept it by its own whole
`sha256` in an entry beside the cartridge's (the cartridge's recipes run on it where it keeps their offsets); a
Dominus game is the USA cartridge's NitroFS files (accept it by `files` checks the two share) and a palette range is
found by its `sha256`; its code (`ftc/`) is not there. `rom-sound` reads the Advance copies' songs and the Dominus Collection's own `sound_data.sdat` at the cartridge's path (accept it by its `sha256`). Values and limits: `ROM_ART_RECIPES.md` section 19.

## 9. packages (standalone content, installed like chapters)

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
| `max_package` | 1-63 (default 63): the highest number the loader may give it |
| own files | `files/packages/<id>/data/...` in the zip (not `000info/`: the loader writes it) |
| `add` | up to 256 `{"path in package": "res:<a resources file name>"}` (needs the resources block, name declared there) |
| `make` | up to 64 `{"path": {"kind", "params"}}`: `table-row` (new, not append), `text-bank`, `def-clone`, or a package resource kind |
| `make` with `take` | `{"path": {"kind", "params", "take": "<output file name>"}}` (a package resource kind, a file path): one output of that run at this path, e.g. a host character's `data/opd/player/chost/p_body.opd` taking `p_nathan.opd`; with `seat_names` it goes to the seat's name. The same kind and params as another package's entry is one run; a run this package only takes from leaves its other files to that package |
| `player_module` | built-in only (Nathan) |
| `seat_names` | `true`: a host character's package (9.1) carries its body art and voice banks at the host's placeholder names, `data/opd/player/chost/p_body.opd`, `data/sound/VX_CH.xsb`/`.xwb`, `data/sound/VXJ_CH.xsb`/`.xwb` (Simon's host), and they are installed at the seat's names (`chost13/p_body.opd`, `VX_CH13.xsb`), the names the host build patches into the seat's clone. Needs one `def-clone` from a host in the package; at least one placeholder file. The voice bank names its damage cue `VX_CH<seat>_DAM` |

Rules: a numbered file name must carry `built_package`'s number (any other number is refused); the loader picks the
package number and renames numbered files (`package`, `textres`, `*_dlc`, `icon`,
`EnemyParam`, `bgm`, `enemy` names) to it; **contents never carry the number**. No chapter files (`data/stage/`,
`data/arc/stage`, `data/map/`: chapters are `.hodchapter` files) and no `data/enemy/custom_enemies.json`. At least one
`data/` file; two packages of one mod can't carry the same path. A make recipe reading an official DLC file must be
`table-row` or `def-clone` with `from_sha256`, and the mod then needs that DLC installed.

**A mod with packages can't have overlays, groups or features, and can't need memory-patch, code-patch,
file-overlay, sprite-edit, table-edit or any feature.** Packages are for content that works on an unpatched game
(music, items with their text). The one exception is a built-in mod whose package brings a player character
(`player_module`, Nathan): it may also have overlays and features, never groups.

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
(`hodshotmodules 3` and `hodshotpool 32` in the proxy; without them the mod says to update the tools): each is a
`module-clone` make entry of a shot template (`dllshotRegionHuman`, `dllshotSoulFCzombi`) in the package `enemy_kit.package`
names (`"dll/shot/<name>.dll": {"kind": "module-clone", ...}`), listed in `enemy_kit.shots` at the slot it clones at, named
`dllshot` + 1-13 letters or digits (not 5 letters: those are made-from-scratch enemies' shots; not an official module's), and
at most 32 shot modules share the pool. A package that brings a shot module any other way is refused.

### 9.0a How to: new enemies from a mod you add, placed in the Level Editor

Any `.hodmod` a player adds in the Mod Loader can bring enemies that the Level Editor lists and levels can place. Each
enemy is a **clone of a game enemy module** (the Bat `DLL_FCbat` or Legion `DLL_Region`, from the player's own DLC),
made on the player's PC, with the mod's own name, stats, Compendium text and picture, and art either copied from
the template (Bat clones only) or carried by the mod. Optional Lua or WASM behaviour (10.3 `behaviour`, `enemies` with
`"slot": "auto"`) can run beside or instead of the template's own code; it needs a HoD proxy with the behaviour
engine, so a mod whose enemies only run the template's code leaves `behaviour` out of `needs` and the manifest. The mod carries no compiled code, nothing is
written into the game install, the HoD proxy has nothing mod-specific for it, and base-game enemies are never changed.
Worked example: `examples/mod_enemies/` (the "Mist Bat"; `make_example.py` packs and checks it, and
`tools/hodlib/test_example_mod_enemies.py` follows it from the Mod Loader to a chapter offline).

**File layout of the .hodmod (zip):**

```
hodmod.json
files/kit/portrait.png                     the Compendium picture (needed; any size, fitted to 384x272)
files/kit/<sheet>.opd/.csr/.col ...        only if the enemy has art of its own (else "art": "template", Bat only)
files/kit/VX_ENEMY_<NAME>.xsb/.xwb         only if it has a voice bank of its own
files/behaviour/main.lua (or .wasm)        optional behaviour script
files/packages/<package id>/data/...       at least one data/ file in the kit's package
```

**Manifest (trimmed from the example):**

```json
{
 "format": "hodmod", "format_version": 1, "id": "example-mod-enemies", "uuid": "<identity.py --mint>",
 "version": 1, "title": "Example: a mod's own enemy (Mist Bat)", "author": "...", "online": "safe",
 "needs": ["packages", "behaviour"], "touches": [], "groups": [],
 "builds": [{"name": "wrexxial-v0.6.0", "family": "wrexxial", "tested": false}],
 "packages": [{"id": "kit", "title": "Example mod enemies", "built_package": 10, "max_package": 63,
               "uuid": "<a uuid>", "make": {}}],
 "enemy_kit": {
  "package": "kit",
  "recipes": [{"kind": "module-clone", "params": {
    "template": "DLL_FCbat", "name": "DLL_ExBat", "slot": "0x87400000", "what": "Mist Bat", "art": "template",
    "strings": {"sprite": "data/enemy/{name}/p_FCbat.opd", "common_sprite": "data/enemy/{name}/p_ExBatc.opd",
                "module_name": "{name}"}}}],
  "enemies": {"DLL_ExBat": {"title": "Mist Bat", "desc": "A bat that lives in the castle's\nlower mists.",
                            "boss": false, "template": "DLL_FCbat", "slot": "0x87400000", "voice": null,
                            "stats": {"hp": 24, "attack": 6, "defense": 0, "points": 12}, "kit_shots": []}},
  "shots": {}, "items": [], "templates": [4],
  "files": {"DLL_ExBat/portrait.png": "files/kit/portrait.png"}},
 "behaviour": {"api": 1, "families": ["wrexxial"],
               "scripts": [{"id": "main", "lua": "files/behaviour/main.lua"}],
               "enemies": [{"id": "mistbat", "slot": "auto", "module": "DLL_ExBat", "think": "beside", "base": "bat"}]}
}
```

**The fields (each enemy needs one `enemies` entry and one `module-clone` recipe with the same name, slot and
template):**

| Field | Rule |
|---|---|
| `enemies` key | the enemy's module name: `DLL_` + exactly 5 letters or digits (`DLL_ExBat`). Unique across every mod's kit and the CotM modules, in any letter case |
| `template` | `DLL_FCbat` (DLC 04) or `DLL_Region` (DLC 02). `templates` lists DLC numbers the player needs; for a mod you add the Mod Loader also adds each recipe template's DLC itself |
| `slot` | the clone's guest address: `0x86000000`-`0x87500000` or `0x89F00000`-`0x8BE00000` in 1 MB steps (`0x87600000`-`0x87F00000` are the CotM enemies' own, `moduleclone.RESERVED_SLOTS`; slots 32-63 from `0x89F00000` need a proxy from 2026-12-08 on), none twice in the mod, and not one another mod's kit uses (the later mod is refused). The Enemy Maker never gives a new clone a kit's slot |
| `stats` | `hp` (needed, 1-999999), `attack` (0-9999), `defense` (0-999), `points` (0-999999), `common`, `rare`, `soul` (game item numbers), `common_chance`, `rare_chance`, `soul_chance` (0-1000), `resist` (11 numbers -100..100). A value out of range passes Add but leaves the enemy "not ready" in the editor |
| `title`, `desc`, `boss` | name (the editor and game use the first 40 characters), Compendium text (the first 120; `\n` breaks lines), whether it is a boss (one boss per stage) |
| `voice`, `kit_shots` | null, or a full bank name `ENEMY_<NAME>` (its `sound/VX_ENEMY_<NAME>.xsb` and `.xwb` in `files`; `VXJ_` optional); names from `shots` |
| recipe `art` | `"template"` (Bat clones only): the Bat's sheets are copied from the player's DLC into the kit, and `strings.sprite` must then be exactly `data/enemy/{name}/p_FCbat.opd`. Without it (always for Legion clones) carry the sheets in `files` as `"<enemy>/sprites/<enemy>/<file>"` (a folder named like the enemy is needed) |
| recipe `strings` | the paths inside the clone: `sprite` names the enemy's sheet in `data/enemy/{name}/`, `common_sprite` a name of your own; a new string may not be longer than the template's own |
| `files` | `{"<enemy>/portrait.png" (needed) \| "<enemy>/sprites/<DLL_folder>/<file>" \| "<enemy>/sound/VX[J]_ENEMY_<NAME>.xsb\|xwb": "files/..."}`, ≤400 |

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
`enemies` names each enemy (module name as key, with `title`, `boss` and `slot`). Nothing else is read for the list:
enemies that only exist after a build step of the author's own, or only in `behaviour.enemies`, or in another file or
layout (a native mod's `mod.json`, say) are not listed and can't be placed. From the moment the mod is added, each
enemy it names is in the palette by its `title` (tagged "game mod" or "added game mod"); until the Mod Loader has made its kit on that
PC (the mod turned on, its files read from the player's games, its build done) it is greyed out and says so ("... needs
the game mod <title> made on this PC: turn it on in the Mod Loader's Game mods ..."). If the mod can't be turned on, the
Mod Loader's Game mods says why. Keep each enemy's module name and the mod's `uuid` across versions: levels name an
enemy by them, and an update that renames or drops one leaves levels placing it refused at build.

**Updates of mods the tools used to ship (Dana's `cotm-enemies` and the other CVHDmods ports):** an added `.hodmod` with
the shipped mod's `id` and `uuid` and a higher `version` keeps the tools' own mods' rules for that mod (the CotM art
recipes, the reserved CotM slots and module names), as long as it uses no power the last version the tools shipped
lacked (`shippedmods.FORMER`); its enemies are listed and placed as above, and a level needs it by id. A copy with a
new power is an ordinary added mod: the Mod Loader then refuses what only the tools' own mods may do, and its enemies
are named by UUID. Example check: `tools/hodlib/test_thirdparty_enemy_mods.py`.

**Limits:** at most 16 enemies and 16 shot modules per kit; added mods use `module-clone` recipes only (no other
resource recipe kinds); templates are the Bat and Legion only (no base-game enemy can be a kit template); a level may
have at most 10 custom enemies, 5 of them made from one kit enemy; shot modules go through the HoD proxy's shot pool (above).

### 9.1 `characters` (new player characters, seated at ids 12-15)

```json
"characters": [{"uuid": "<identity.py --mint>", "name": "Nathan Graves", "seat": 13, "package": "nathan",
                "def": "data/player/player_test12.def"}]
```

A new player character takes one of the game ids **12, 13, 14, 15** (16 is the base game's hidden Axe Armor). The Mod
Loader hands them out at every start by character UUID, the same way on every PC with the same character mods on
(`tools/hodlib/charseats.py`, `docs/research/CHARACTER_SLOTS_DESIGN.md` §3): in UUID order each takes its preferred
`seat` when it is free, else the lowest free one (no character is pinned after 0.7.1: the compiled Nathan's pin to 12
was dropped, so four new characters fit). A mod is seated whole or not at all; one that doesn't fit is incompatible
this start ("all character seats (12-15) are in use by ...: turn one off"), never dropped silently.

**The roster (more than four, CHARACTER_ROSTER_DESIGN.md):** with a HoD proxy that has the roster (mark `hodroster 1`),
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
| (count) | 1 to 4 entries; only the keys below. The mod has a top-level `uuid` and needs `packages` |
| `uuid` | required: the character's identity (its own UUID, unique in the mod, not the mod's or a package's) |
| `name` | display text, at most 80 characters |
| `seat` | optional: the preferred id, 12-15 |
| `pin` | built-in mods only, and only the pin `charseats.PINS` gives that UUID (none after 0.7.1) |
| `package` | required: the id of one of the mod's packages |
| `def` | required: a `make` path of that package whose recipe is `def-clone` (the character's record); one character each |

On an added mod, a `pin` or the UUID of a built-in character (`charseats.BUILTIN`: the retired compiled Nathan's)
makes the mod incompatible. Two mods with one
character UUID: neither is on until one is off.

**Host characters (markup characters, spec v0.23; `docs/research/CHARACTER_HOST_DESIGN.md` §6).** A new character a
mod makes runs on a built-in **character host**: a clone of an official player module (template `simon` now; it needs
Simon's DLC 15 on the player's PC, else the mod can't be on: "needs Simon's DLC (package 15) for its character host")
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
              "assets": {"sounds": [{"id": "voice", "bank": "data/sound/VX_CH13.xsb"}]}, "families": ["wrexxial"],
              "characters": {"ninja": {"character": "<character uuid>", "host": "simon", "scripts": ["ninja"],
                                       "motions": "motions", "voice_bank": "voice", "native_off": ["subweapon"],
                                       "move": {"walk_speed": 1.1, "air_jumps_max": 1}}}}
```

Rules: the host entry names one of the mod's **own** characters (no `tested`); that character's `def` is a def-clone
from the same template, and a def-clone from a host belongs to a host entry. A host character is placed in a seat like
any other (above); the package's `seat` is the one it was made with (writing each start's seat into the package is
still to be built: CHARACTER_SLOTS_DESIGN.md S1's hooks). **A mod that doesn't come with the tools may have
characters only on a host**: an added mod whose character has no host entry is incompatible ("its character X has no
character host").

**A host character's equipment (CHARACTER_HOST_DESIGN.md §12g).** The game drops every item whose row mask lacks the
character's bit, and no game row has the seat bits, so without these a host character has no weapon and can't attack.
Its package makes its own weapon table, a `table-row` from the host `{"from": {"host": "simon"}, "seat": n, "first":
<weapon index>}` (one row: the template's starting weapon with the seat's bit as its mask and the template
character's sprite ids in the seat's slot, text at index 0 of the package's own bank; `first` is no official
(0-144) or pinned (145, 146, 160) index), plus a `text-bank` per language with the weapon's name and description at
index 0 of groups 0 and 1; the def-clone's `fields` name it (`weapon`, Soma also `equip_1`: item 0x33 + `first`).
The mod's overlays add the character's bit (`"set": {"character": "<uuid>", "as": "bit"}`) with `table-bits` to every
table the template character's bit opens (Simon: armour and sub-weapons; Soma: armour and souls; a DLC's table with
`enabled_if` `dlc.NN=installed`). The template's `equipment` block lists all of it; `tools/charhost/equipment.py`
writes the entries (`package_make`, `def_fields`, `bits_overlays`). Both follow the start's seat. A host character's
mod may carry these overlays (the packages exception, as a player module's), never groups; an added mod may too.
On Soma's weapon tables (base + DLC 3/4/7, the template's bits entries with `"sprites": true`) the `table-bits`
overlay also has `"copy": {"from": 84, "base": 84, "index": {"character": "<uuid>", "as": "index"}}`: each opened row's
Soma sprite ids (+0x54) go into the seat's slot too, so every Soma weapon works for the seat (§12h). **Two mods that
are on may not make the same weapon index** (a host package's `first`, or any old-style `table-row` table of the
same kind): the lower one in the loader's order is incompatible, naming the other ("its weapon index N ... is also
X's"); choose another `first`. Named motions: a host's free motion ids are its template's motions table `"free"`
(Simon 43, Soma 45), so `{"<name>": {"anim": n}}` entries take the next of them.

**The templates** (`tools/charhost/templates/<name>.json`; `"host"` and `{"from": {"host": ...}}` take the name):
`simon` (DLC 15), `soma`, `charlotte`, `shanoa` (base game), `maria` (DLC 12) and **`julius` (DLC 11, 2026-12-02)**.
Each needs its character's files on the player's PC. `julius` keeps Julius's own whip code native: the up and
diagonal whips (by the stick, for a weapon of class 17: his copied Vampire Killer row), the whip hold (state 39), the
Magnes swing (40/41) and his two command specials (37/38); script states take slots 42-52 (11); free motion ids 45;
`native_off` groups `subweapon`, `weapon_y`, `whip`, `whip_alt` (the 0x100 button, which also whips for him) and
`action_53`. Research: `docs/research/charhost/JULIUS_TEMPLATE_RE.md`.
**`jonathan`** (base game, 2026-12-02) keeps Jonathan's own code native: the whip (motion 187, no stick direction) and
the whip hold (state 43, by the stick), his sub-weapons (0x80), four command specials (37-40) and an MP skill on the
0x100 button (41 ground, 42 air); script states take slots 44-52 (9); free motion ids 29; `native_off` groups
`subweapon`, `weapon_y`, `whip`, `mp_skill` (0x100) and `action_53`. His whip art is `wp/p_wp75.opd` under its own
name. Research: `docs/research/charhost/JONATHAN_TEMPLATE_RE.md`.
**`richter`** (DLC 13, 2026-12-02) keeps Richter's own code native: the whip (motion 187, no stick direction) and the
whip hold (state 42), his sub-weapons (0x80), two command specials (37, 41), the item crash (38, the 0x100 button with
MP), an air move on the backdash button (39) and a move from state 10 on jump (40); script states take slots 43-52 (10);
free motion ids 32; `native_off` groups `subweapon`, `weapon_y`, `whip`, `item_crash` (0x100), `backdash` (0x200: the
ground backdash and the air move) and `action_53`. His whip art is `wp/p_wp74.opd`; his body's .opd names its pages in
capitals. Research: `docs/research/charhost/RICHTER_TEMPLATE_RE.md`.
**`yoko`** (DLC 14, 2026-12-02) keeps Yoko's own code native: the staff (X: motion 73/74/75, drawn in her body art,
so her weapon row has no sprite ids and the package no weapon art) and her spells (0x80 plus a direction, the
sub-weapon path: states 23/25, motion 239/222/223 by the spell); her equipment bits open the guard rows and her three
spells in `spiritset`. Script states take slots 37-52 (16, the most), on a copy of state 10; free motion ids 25;
`native_off` groups `spell` (0x80), `weapon_y`, `weapon_x` and `action_53`. No commands (ctrl+528 bit 1 is off, as
Shanoa's). Her body name's room is 32 bytes, so her per-seat names are Soma's `ch<seat>/p_ch<seat>`. Research:
`docs/research/charhost/YOKO_TEMPLATE_RE.md`.
**`alucard`** (base game, 2026-12-02) keeps Alucard's own code native: weapon swings from X and Y (either hand), the
shield guard (a shield held on X/Y, ctrl+528 bit 0x100), dark magic (0x80 plus a direction, the soul path), the mist
(state 37/38, the 0x100 button with MP; no bat or wolf exists in his module) and the command moves (state 39); script
states take slots 40-52 (13); free motion ids 43; `native_off` groups `spells` (0x80), `weapon_y`, `weapon_x`, `mist`
(0x100), `shield_guard` (clears ctrl+528 0x100 after init), `command_moves` (39 -> 1) and `action_53`. A script must
never `set_state` out of 37/38 (the mist's hurt lock stays on): turn `mist` off when scripts take states over. His
equipment bits open the guard rows and `darkmagicset`, not his weapon rows. His sword art is `ar/P_ARSW00.OPD`,
published in the package as `wp/p_wp00.opd` with `T_ARSW01.CSR` / `C_ARSW01.COL` (the art schema takes `ar/`).
Research: `docs/research/charhost/ALUCARD_TEMPLATE_RE.md`.
**`axearmor`** (base game, 2026-12-02: Axe Armor, the hidden id 16) keeps his own code native: X/Y swings (motion 73)
and his axe throw on the sub-weapon path (0x80 plus a direction: states 23/25, motion 239/240). He has no voice (no
voice patches; the voice cue's stock answer already is silent) and no equipment (no `equipment` block: his def starts
him with nothing and no table row has his bit), so a mod brings its own rows. Script states take slots 37-52 (16): his
init fills them with stock filler objects (vtable 0x2B88), whose vtable the engine points at the seat's copy (Simon's
slot-37 path for all 16). Free motion ids 56; `native_off` groups `subweapon` (0x80), `weapon_y`, `weapon_x` and
`action_53`; no commands. Research: `docs/research/charhost/AXEARMOR_TEMPLATE_RE.md`.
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
Research: `docs/research/charhost/FUMA_TEMPLATE_RE.md`.

**Remote mirror (`mirror = true`, `hod.mirror`, `hod.mirrored`; Behaviour API v0.59, proxy after 0.8.1; not yet
checked in game).** By default a script state on another machine's copy of your character runs only `display(p, a, b)`,
once. With `hod.state{..., mirror = true}` (WASM: `"mirror": true` in `hod_state`'s options) the copy also runs the
state's `update(p, dt)` every frame and its `exit(p, next)` once, as replays (`hod.is_replay()` true, display's rules:
draw, sound and read; the owner-only calls on p answer false, store writes and `hod.mirror` are refused; guard your own
side effects such as `hod.net.send` with `hod.is_replay()`). The game still syncs the state, position, facing and HP;
hits only count on the attacker's machine. To send numbers PAMA doesn't carry, the owner calls `hod.mirror(p, a [, b])`
(0-255 each; true kept) in a mirror state: they go out on the state record (8 a second per character, latest value
wins). `hod.mirrored(p)` -> a, b | nil reads them on any machine (the owner's own, or the last record on a copy); they
start empty at each enter (enter's return values fill them). WASM `mirror(p, a, b) -> i32`, `mirrored(p, out*) -> i32`
(1 and two i32).
**Per-frame stream (v0.68, M3; not yet checked in game):** `mirror = "stream"` or `mirror = "buttons"` (WASM the same
strings) is a mirror state that also sends one record every frame. In a `"stream"` state the owner calls
`hod.stream(p, v)` (0-65535; true kept; nothing goes before the first call, then the latest value every frame); in a
`"buttons"` state the word is the owner's held buttons. The copy takes one record per update, in order (late or
duplicate records dropped, a lost one keeps the last word, a burst catches up), and `hod.streamed(p)` reads it on any
machine: v | nil for `"stream"`, held, pressed, released | nil for `"buttons"`. In a `"buttons"` state the copy also runs
your mod's `input` handlers as replays (`hod.is_replay()` true, their answers dropped) before its update, so input-
driven logic can follow the owner. WASM `stream(p, v) -> i32`, `streamed(p, out*) -> i32` (0 none, 1 + out[0], 2 +
out[0..2]).

**Borrowed moves (`borrow`, Behaviour API v0.31, proxy after 0.7.3; `BEHAVIOUR_API_SPEC.md` v0.31,
`CHARACTER_PARTS_DESIGN.md` §9).** A host entry may run another player module's own native state (Simon's whip,
Charlotte's book, Axe Armor's axe, Yoko's staff) in one of its script slots:
`"borrow": [{"name": "whip", "from": "simon", "state": 23, "fields": {"0x260": 0}, "attack": 0}]`.
`name` is a script-state id (not also in `states`); `hod.set_state(p, "whip")` enters it. `from` a template name or its
character id; `state` 1-53. `fields` (≤8): ctrl words written at each enter, the host's put back on leaving (offset a
multiple of 4, not the state slots 0x5C-0x133 nor words 556-595). `remap` (≤8): a state id the donor's code asks for
becomes a host native state (1-53) or a script-state / borrowed name. **`attack`** (0 the main hand, 1 the sub; leave
it out for a move that is no weapon attack) for the game's weapon attacks (state 23 with ctrl+0x260 = the kind): the
enter starts the game's attack record for that kind, as pressing attack does; without it the swing is cut after a few
frames and does no damage. The swing uses the host's equipped weapon. At most
4 borrows; borrows and script states together ≤ the template's slot count (borrows take the last slots). Refused per
borrow, with a `behaviour: borrow: ... refused: <why>` log line (the slot goes idle, the rest of the mod runs): the
donor's DLC missing, a donor state using the ctrl tail (≥0x348: Jonathan, Julius and Richter's 23-25, Richter's 1 and
37-39) on another template, an allocator unlike the host's. The donor's module must be installed on every PC that
plays the character (Simon, Yoko: their DLC). Donor attacks read a held Down or sideways direction and turn into its
crouch or walk: bind them to Up+X or RB, not Down+Jump or forward tapped twice. The builder writes these entries
(`tools/charhost/nativemoves.py`); its motions come from the host's motion table, so map them in `motions`.

**Your own moves as a graph and tracks (Character Builder, tools after 0.9.0; `EM_TIMELINE_EDITOR_PLAN.md` §12).** The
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
"state": "big-fall"}]` in the host entry (≤8; `kind` the hit's hurt kind 1-13, a list or `"any"`, or `native` the
reaction the game picked: kinds 1-2 → 26, 3-4 → 27, 5-10 → 28, 13 → 29, 11-12 → 30; optional `from` the state being
left; `state` a script state's or borrowed move's id, or a native state 1-53, not death; first match wins). Lua's main
chunk may add `hod.hurt_rule{character = "<id>", kind = ..., native = ..., from = ..., state = ...}` (after load it
raises). Lua only: `hod.on("hurt_react", function(p, kind, native, from) return {state = "stagger"} end, {filter =
{character = "<id>"}})` answers before the rules (nil: the rules decide; `hod.set_state` inside it raises; a busy mod:
the rules). The old state's exit has already run; redirecting to it re-enters it (not super-armour: use `damage_rule`).
Remote copies follow the owner's state.

**Character references.** Wherever an item reference may go (recipe params, feature settings), a number may be
`{"character": "<character uuid>", "as": "id" | "bit" | "index" | "base"}`: `id` the seat (12-15), `bit`
`1 << (id - 1)` (equipment permission masks), `index` `id - 1` (save rows, menu art), `base` the seat's player-module
image base, with `"plus": n` (0 to 0x1FFFFF, `base` only) for an offset inside the module. `name` is for messages. A
reference to another mod's character gives `"tested"`: the seat it was made with. The mod's own
characters' references are checked with the seats a start with only this mod gives them; each start's check uses that
start's seats, and a reference to a character that has no seat this start (its mod off) makes the mod incompatible.

## 10. features and the HoD proxy (built-in mods only)

`features`: up to 11 of `{"id": <capability>, "families": ["wrexxial"], "settings": {...}, "data": [...]}`; each id
also in `needs`, named once; `families` required and not empty. `settings` are numbers checked against the feature's table (key → lowest, highest,
whole only, required; for example `card-icon` needs `character`, 2-31, or a list of 1 to 5 such numbers; a feature with no settings table, such as `collision-shapes` or `pad-message-box`, refuses any `settings`). `data` is
`[{"file", "build": {kind, params, output}, "sha256"}]` for the features that read a data file (`nathan-dss.dat`),
made by a resource recipe. Some settings are worked out by the loader, never
given: `nathan-dss` `pair_text_first`, `card-icon` `card_frame`/`card_dim_frame`.

**The HoD proxy** is `dxgi.dll` next to `harmonyrecomp.exe` (Wrexxial's HarmonyRecomp v0.6.0), the only native code
the tools ship. It runs features and serves overlay files while the game runs:

| Part | What it does | Builds that have it |
| --- | --- | --- |
| extra modules, base clones, Fast Play, Extended collision | enemies made in the Enemy Maker, collision shapes | every build |
| file redirects (`hodredirects 1`, `new-folders`) | serves overlays' files at run time (needed by `dlc:` targets, `new` files and resource-recipe overlays) | release builds from 0.5.0-SUPERALPHA, and dev builds |
| feature hub | runs `nathan-dss`, `card-icon`, `pad-message-box` (and the engine kinds) | release builds from 0.5.0-SUPERALPHA, and dev builds |

Each part runs only when the Mod Loader's Start sets its variable for that start (`HOD_FEATURES`, `HOD_FEATURE_DATA`,
`HOD_REDIRECTS`), so a game started without the loader runs stock. Every feature fails closed: on an
unknown build or a failed check it logs `<feature>: off (why)` in `<exe folder>\hodmods\hodproxy.log` and the game runs
unchanged. A mod that needs a part the proxy next to the game lacks is listed **incompatible**, with the reason.

**The proxy holds no mod's data** (proxy after 0.7.3). Everything a mod changes comes from its own manifest: data,
engine kinds (10.4) and scripts. The old switch `HOD_COLLSHAPES=1`, the feature `hidden-warp` and the tool mark
`hodshotmodules cotm` are gone (Enhanced Level Editor Features' half/quarter blocks and warp-mirror tags are its own
`collision_shapes` / `gimmick_tags` kinds; the level editor's Play turns that mod on for a run whose level needs it;
the loader reads `hodshotmodules 3`). Don't write a mod that relies on a switch or a mod-named feature in the proxy:
`proxyrelease.py` refuses a release proxy that holds any.

**Several copies on one PC (Start Instance 2-6, proxy after 0.7.3).** Each instance is its own game with its own
saves, mod saves (`hod.store`, 0.8.1), settings and logs (`loader_data\instances\<n>`) and gets the same game mods as
Play, kept in its own game while it runs; Settings > Instances can copy Play's saves and mod saves to one (0.8.1). Per-copy options in `hodmods\copy.txt` (also for copies started by hand): `game_port 0`, `pad <1-4>` or `pad
4f`, `audio_device <id>`, `instance <n>`; `HOD_PAD=<n>` in the environment does the same as `pad`. A mod sees nothing of
this: `hod.key`'s pad buttons read this copy's pad (all pads without the option), so write input code for one player
per copy, never "the window in front".

**No game file is ever changed on disk** (from the release after 0.5.5). Every mod's files, a mod that only replaces
existing `data/` files too, are served by the redirects, so every mod needs a start from the Mod Loader or the level
editor's Play; the Mod Loader page says so next to it. A mod with overlays is **incompatible** while the proxy next to
the game has no redirects. (Up to 0.5.5 "plain" mods were written into the game, with backups, and worked from Steam or
a shortcut. The loader now puts the game's own files back from those backups by itself; a file still a mod's version
with no backup is named in a banner, and mods that change it can't be on.)

**`pad-message-box`** (no settings; the built-in **Gamepad on message boxes**, 2026-12-05): the game's message
boxes, which the runtime draws as its own popup (the pause menu's Exit Game "Are you sure?"), answer the pad: A the
first button (Yes), B the last (No). Buttons held when the box opens count only after they are let go. The proxy
points the runtime's `MessageBoxDialog` draw at its own (`tools/hodproxy/padbox.h`) after checking that runtime's
code; on another runtime build it logs `pad-message-box: off (why)` and the mouse still works. XInput pads only.

### 10.1 `stage_time` (built-in mods only)

`"stage_time": {"families": ["wrexxial"]}` (no other keys; needs the `stage-time` capability, and is refused in a mod
with `packages`). A mod with it needs no groups. It holds no bytes: while the game runs, the Mod Loader's game-mod
thread sets the stage time limit of every installed chapter that asks for one, as each of its stages starts
(`hodlib/stagetime.py`; research `docs/research/TIME_LIMIT.md`). A chapter asks with `"time_limit": <seconds>` in its
`.hodchapter` manifest (whole minutes, 180 to 5940) and the mod's id in `needs_hodmods`; the loader adds the need when
the limit is there. The loader writes the limit only over the game's own 1800.0 in the stage manager, never in
Survival, and first checks the game's 1800.0 constant (`0x821DC920`). It is guest data every Wrexxial build has, so
the check is **compatible** on any Wrexxial build ("not yet tested in the game" unless `builds` marks that build
`tested`). The built-in **Enhanced Level Editor Features** mod (`collision-shapes`) is the only one; the Mod Loader
must stay open while the game runs. (Until 2026-12-06 this was its own built-in mod, **Custom time limit**, `time-limit`,
uuid `c1aecf54-...`; the built-in **Music zones**, `music-zones`, uuid `1970ea17-...`, went into the same mod as its
`music-zones` script. A chapter, pack, level or mod list that names either old id or uuid means Enhanced Level Editor
Features, with no re-save; a copy of either old `.hodmod` is left out of the list, and Add says where it went.)

### 10.2 `survival_arena` (built-in mods only)

`"survival_arena": {"families": ["wrexxial"]}` (no other keys; needs the `survival-arena` capability, and is refused
in a mod with `packages`). Like `stage_time`, it needs no groups and holds no bytes. Survival always starts stage list
entry 0 (Chapter 1) and reads `data/stage/survival_set.dat` (and `_hard`) from that stage's package. While the game
is in Survival (`0x82933588 + 0xFB8 == 2`) and no stage is running (stage manager `+0x0C == -1`), the Mod Loader's
game-mod thread swaps entry 0 of the list at `[0x8291D9C8] + 0xCC` with the arena chapter's entry. It swaps them
back when the mode leaves Survival, or when the loader lets go of a game still running between stages
(`hodlib/survivalarena.py`; research `docs/research/SURVIVAL_STAGES.md`). An arena is an installed `HoDMod_NN` or
`HoDEditor_NN` package with both Survival set files. With several installed, `loader_data/survival_arena.json`
(`{"stage": "<stage name>"}`, written by the picker on the mod's row in the Mod Loader) picks one; until it does, Survival keeps its own stage. The Level Editor makes arenas from a level's Survival layer. The watcher first checks the
game's own `stage/survival_set.dat` text at `0x821F3CAC`, so the check is **compatible** on any Wrexxial build ("not
yet tested in the game" unless `builds` marks it `tested`). The built-in **Survival arena** mod (`survival-arena`,
`online: same-set`) is the only one; the Mod Loader must stay open while the game runs.

### 10.3 `behaviour` (scripts for the HoD proxy's behaviour engine; dev proxy builds only)

Needs `behaviour`; any mod may have it. Spec: `docs/research/behaviour_api/BEHAVIOUR_API_SPEC.md` (§1, v0.9-v0.21 and
"Mod Loader side, 2026-11-30"); the loader's code: `tools/hodlib/behaviourmod.py`.

**The spec is the full source for the `hod.*` API.** The function table further down lists the calls a mod-maker most often
gets wrong or that are newer; for any other call, or a rule not given here, read the spec (§5, WASM names in §8.3) and the
engine headers in `tools/hodproxy/behaviour/` (`bh_api.h` registers every Lua and WASM name).

| Key | Rule |
| --- | --- |
| `api` | 1 |
| names | script ids and the names in `data`, `bins`, `items` and `characters`: `^[a-z0-9][a-z0-9-]{0,39}$` (lower-case letters, digits and `-`; no `_`) |
| `scripts` | 1-16 `{"id", "lua" \| "wasm": "files/behaviour/..."}`, and for a wasm script an optional `"compile": "auto"` (default) or `"never"`: where the tools have `wamrc`, the Mod Loader compiles each WASM script on the player's PC at Start (the compiled tier); `"never"` keeps that script on wasm3, the interpreter (for a script that mostly calls `hod.*`, which runs a little slower compiled; `WASM_LOADTIME_COMPILE.md` §13); Lua text ≤1 MB; WebAssembly ≤4 MB, MVP only, imports only from `"hod"` with the API's names and signatures, memory max ≤256 pages, `hod_init` `() -> ()` (`tools/hodlib/wasmcheck.py` says why one is refused) |
| `pure` | optional, ≤8 `{"id", "script", "export", "kind", "default"}`: pure functions (`WASM_LOADTIME_COMPILE.md` §14): `export` (letters, digits, `_`; ≤64) of one of the block's wasm scripts, of an engine kind with its own signature: `damage_formula`, `(f64 amount, i32 element bits, i32 status bits) -> f64` (0 to 1e9), run on every hit a player takes, after the damage rules and before the `hurt` chain; and `stat_curve` (§15), `(i32 stat, i32 total) -> f64` (±1e9), called once at load for every stat 0-15 and whole total 0-1023 (the game has no levels: the input is the game's own total) and kept as a table that a player's STR (2), INT (3), DEF (4), LCK (5) and ATK (6) totals go through, interpolated between whole totals, before the modifiers (a failure while it is baked refuses the mod); `cell_height` (§17), `(i32 x 0-15) -> i32 top row 0-16`, baked for the 16 columns and named by a `collision_shapes` entry's `"height"` (the shape's body is rows top..15 of each column; needs `hodkinds 3`); `hit_filter` (§18), `(i32 attacker, i32 target, i32 how) -> i32` 1 keep / 0 no hit, baked over 8 × 8 × 4: attacker and target are the class of each side's source object (0 none: stage hurt boxes and hazards; 1 stage object; 2 player; 3 enemy; 4 player sub-weapon; 5 enemy shot; 6 player main weapon (Simon's whip; other characters not checked); 7 other), `how` 0 when the attacker's record is an attack (a sub-weapon), 1 contact (enemy bodies, the main weapon, some shots), 2-3 reserved; read after the game finds a hit, it only removes hits (body pushing is never filtered); and `shot_path` (§16), named by a declared shot's `"path"`. The export must reach no import, set no global but the stack pointer, never grow memory, have no start function and at most 64 params + locals per function; its stores may only touch its 4 KB shadow stack (`-z stack-size=4096`, initial memory ≤8 pages): numbers in, numbers out, the same answer everywhere. `default`: `"native"` (the default: the game's value) or a number in the kind's range, the answer when a call fails (a trap, its gas or depth cap, NaN); a failure also turns the mod off for the start (`tools/hodlib/wasmpure.py` says why one is refused) |
| `data` | `{name: "files/behaviour/<x>.json"}`, ≤32, ≤4 MB together; not `items`, `assets`, `characters` (the loader's). A value may instead be `{"build": {"kind", "params", "output"}, "sha256"}`: a resource recipe's output made at each start (its kind named in `needs`; the output must be one the kind makes as behaviour data, e.g. `sotn-familiar-art`'s `art.json`), checked as JSON then. Or `{"computed": "<feature id>"}`: that feature's settings the loader works out at each start (`nathan-dss`: `{"pair_text_first": n}` from the number the mod's package was installed under; `card-icon`: its frames); the mod must name the feature in `features`. Three computed ids need no feature: `package-text`, `music-zones` and `options` (the mod's own options as the player chose them, `{option id: value}`, the Debug switch left out) |
| `bins` | `{name: "files/behaviour/<x>.bin"}` or `{name: {"build", "sha256"}}` (a recipe output the kind makes as data, bin or a feature's data file, e.g. `sotn-shield-spells`' `shield-rod.dat`), ≤8, ≤32 MB together; behaviour.txt gets `bin <name>`, read with `hod.bytes(name)` |
| `rows` | optional: skill rows that work natively (`{"kind", "index", "default": "native"}` or `{"item": ..., "default"}`) or that the loader can't see. The loader finds the rest itself: the mod's `item_slots` items of a cast kind and the rows past the official ones of every item table its overlays and packages make; each is claimed `refuse` until a script claims it. ≤64 in all |
| `items` | `{local name: item reference}`: data file `items` with this start's numbers |
| `assets` | `{"sprites": [{"id", "path": "data/....opd", "names"}] (≤16), "sounds": [{"id", "bank": "data/sound/<n>.xsb", "wave"}] (≤4), "textures": [{"id", "png": "files/....png"}] (≤16; proxy after 0.8.1)}`: data file `assets` (id -> paths). Textures are the mod's own pictures: PNG, 2-128 pixels each way, even sizes, alpha below 128 transparent, at most 15 colours (more are reduced, with a note). The Mod Loader makes them one sprite at each check (`data/opd/skill/p_tx<6 hex>.opd`, one frame per texture; it counts as one of the 16 sprites) and the data file gets `"textures": {id: {"path", "frame", "w", "h"}}` |
| `characters` | `{local name: character reference}` (2.3 / 9.1, without `as`): data file `characters` with this start's `id`, `bit`, `index`, `base` and `uuid`. With `"host": "<template>"` (≤4; the mod's own character, 9.1) it is a host character and takes `scripts` (1-16 of the block's script ids), `motions` (a data name), `states` (script-state ids, ≤ the template's 16 slots), `native_off` (the template's groups: `subweapon`, `weapon_y`, `whip`, `action_53`), `move` (`walk_speed`, `jump_velocity`, `gravity_scale` scales 0.25-3.0; `air_jumps_max` 0-3) `voice_bank` (a sound id) and `select_voice` (`{"bank": a sound id, "cue": its cue, "cue_ja"?}`: played when the character is confirmed on Character Select, like the game's own select voices) and `borrow` (another character's native moves, 9.1 "Borrowed moves"; proxy after 0.7.3) and `menu_palettes` (`{"<costume 0-7>": row 0-255}`: the palette row its body uses in the menus, as `hod.menu_palette`; proxy after 0.8.1) and `menu_column` (`{"as_character": base 1-11}`: the equipment screens' icon columns draw as that base character's; only 1, Soma, changes them: the Enchanted slot and its name show, with a `menu_icons` row's icon if the character has one; proxy after 0.8.1); these go in its data file entry too, and behaviour.txt gets `character <name> <seat> <template>` |
| `enemies` | ≤16 `{"id", "slot" (or `"auto"` with `"module"`: a module of the mod's own `enemy_kit`, whose slot it takes; an explicit slot beside a `module` must equal the kit's), "think": "instead" \| "beside", "base": "bat" \| "legion", "options", "fields", "preload_shots": [{"category", "id"}], "touch": {"status": ["poison" \| "curse" \| "stone", ...]}}`. An enemy's data (stats, drops, soul, Compendium text, art, voice) is its `enemy_kit` entry's, not this block's: `stats`, `drops`, `soul`, `compendium`, `sprites`, `voice_bank` and `script` are refused with a message saying where each lives (spec v0.36). `touch` (Mod Loader sugar, spec v0.36) is one field line `setup attributes or <mask>` (poison 0x4000, curse 0x2000, stone 0x8000), first among the enemy's lines and counted in the 32; enemies only; curse and stone are not game-checked yet; stone on a player has no timer. `base` is a template of the enemy catalogue `tools/enemyhost/catalogue.json` (kind `enemy`). `fields` (spec v0.30 B): ≤32 field lines `"<moment>[:before\|:after] <name> <op> [<value>]"`, names from the catalogue's base `enemy` fields or the `base` template's (`layer[1..30].shown`, `floor_probe[2]`), ops `set` / `or` / `clear` / `copy <name> [k]`; checked as the proxy checks them. `options` keeps `own_shots_only` (needs a base) and `bank`; its old `poison_touch`, `floor_walker`, `no_collision_dying`, `no_corpses`, `hide_layers` become field lines (spec v0.30 F, before the enemy's own; this release only). A HoD proxy with `hodfields 1` gets `field` lines; an older one gets the old option lines, and a mod with its own `fields` stays off |
| `shots` | `{"id", "slot", "think", "base": "legion_body"}`; with `enemies` ≤16 per mod, 48 in all, slots and ids unique |
| `store_from`, `families` | other mods' stores to take over (≤4 UUIDs); the builds it runs on |
| `motions` | optional, up to 16 `{"base": a character host template's name (the base game's own character of that module, e.g. `"charlotte"`), "action": a motion id of its table (0-1023, below its size; each base + action once), "anim": the `.opd` animation number 0-65535}`; `anim` may be `{"overlay": "<opd-append overlay id>", "new_anim": n}` (the number that recipe's n-th new animation gets) or a map `{"<option>=<value>": either}` of 1 to 8 entries (the base module's motions, 9.1) |
| `reload` | optional: `"stage"` (default) or `"now"`: when the Mod Loader's Reload (Debug on, "Debug and modder tools" below) takes effect: at the next stage start, or at once for a mod with no stage-scoped state (`"now"` with base-module `motions` still waits for the next stage start) |
| `collision_shapes`, `gimmick_tags`, `menu_icons`, `menu_labels` | engine kinds (10.4). A block with any of them may have 0 scripts, and then only `api`, `families` and the kinds |

The loader adds the option `behaviour-debug` (Debug mode) and writes the files for the start into
`HOD_FEATURE_DATA\behaviour\<mod id>\`. Two mods adding one skill row or one clone slot stop the start.

Store version guard (MOD_SAVE_DATA_DESIGN 3.4): only when the placed proxy carries `hodstores 2`, the loader writes
`mod_version <the mod's version>` into each behaviour mod's `behaviour.txt`; the engine then keeps a store written by a
newer version of the mod read-only. The Mod save data table shows each store's version and flags a newer one; Start's
summary names each enabled mod whose store (the test store with `debug_store`) is newer; Import's confirm says so too.
Clear is the way back for a deliberate downgrade. `hod.store` is also read-only in `display` handlers
(`hod.is_replay()` true: `set` / `clear` / `set_version` false, `writable()` false; reads work).

**Fields, draw options and event answers at a glance** (the engine headers are the full rules: `bh_game_api.h`,
`bh_draw_api.h`, `bh_character_api.h`, `bh_events.h`; an unknown field or option raises):

| What | Names |
| --- | --- |
| `hod.get(p, f)` / `p.f`, a player | `hp`, `hp_max`, `mp`, `is_local`, `alive`, `index`, `x`, `y`, `facing`, `scale_x`, `scale_y`, `guard`, `held`, `int`, `atk`, `weapon_atk`, `str`, `def`, `lck` (proxy after 0.8.1, spec v0.55: the game's totals with every modifier, as `int`), `con`, `mnd` (proxy after 0.8.1, spec v0.60: totals with equipment and timed effects; `hod.modifier` can't change them; not yet game-checked), `mp_max` (proxy after 0.8.1, spec v0.58: max MP, stats +20 + +32, as `hp_max`), `character`, `body.frame`, `playtime`, `feet_x`, `feet_y`, `box_left`, `box_top`, `box_right`, `box_bottom`, `equip.0`..`equip.14` (hod.get only). `x`, `y` are the point the game computes from the body box (player +0x8EC/+0x8F0: the body's centre, where the glyph art is drawn), not the feet; `feet_x`, `feet_y` are the middle of the body box's bottom edge, the point it stands on, the Level Editor's frame (`feet_x` = `x`; `feet_y` = the position +0x8D8 + the box's bottom +0x98C: on a floor at 736, 735 for Soma, Alucard and Jonathan; `y` is ~21 px higher); `box_left`, `box_top`, `box_right`, `box_bottom` are that body box in world pixels, the same frame (the position +0x8D4 / +0x8D8 plus the box +2432 / +2436 / +2440 / +2444; `box_bottom` = `feet_y`, `x` / `y` its middle; music zones test it) |
| an enemy | `x`, `y`, `vx`, `vy`, `facing`, `hp`, `hp_max`, `alive`, `target_x`, `target_y`, `death_ticks`, `on_floor`, `wall_left`, `wall_right` |
| a shot | `x`, `y`, `vx`, `vy`, `marker`, `owner`, `level`, `struck`, `ends` (a shot of a mod's declared `shots` modules only; the game's own shots, e.g. a native soul's, read nil) |
| a host character (the mod's own, 9.1) | the template's fields, plus `velocity.x`, `velocity.y`, `grounded`, `crouching`, `seat`, `move.walk_speed`, `move.jump_velocity`, `move.gravity_scale`, `move.air_jumps_max` |
| `hod.set(p, f, v)` | only a host character of this mod, on its owner's machine: the template's owner-write fields (in range), `velocity.x` / `velocity.y` (-3000..3000 px/s), the `move.*` scales. Not for ordinary players |
| `hod.draw(sprite, frame, x, y, {...})` | `relative` (`after_body` / `before_body`), `blend` (`alpha` / `add`), `scale_x`, `scale_y` (1/64..64), `angle` (radians), `opacity` (0..1), `flip`, `tint` (0xRRGGBB), `pivot_x`, `pivot_y`, `depth`, `list` (0-6), `palette` (0-255), `palette_of`, `layer` (proxy after 0.8.1: `"far"`, `"bg"`, `"characters"`, `"front"`, `"front_pers"`: exactly that list, lower than the body's too; not with `list`; WASM `draw_layer` / `draw_quads_layer`). `hod.draw_quads{source, verts, blend, relative, depth, list, layer, palette, palette_of}`. WASM `pivot_x` / `pivot_y`: `draw_pivot(draw_palette's arguments, pivot_x, pivot_y)`. `space` on both (proxy after 0.8.1, spec v0.66): `"world"` (default, stage pixels) or `"screen"` (pixels of this machine's view as a 1280x720 screen, 0, 0 top-left; `hod.draw`'s scales are then texels per such pixel; placed with the camera the frame is drawn with, on whole back buffer pixels, without the camera shake, so it stays put like the HUD; any other value raises; WASM `draw*` / `draw_quads*` flags bit 3). `snap = true` on `hod.draw` only (spec v0.67; world space; true / false, anything else raises): the point lands on a whole back buffer pixel and the scale on a whole number of back buffer pixels a texel, so small text doesn't shimmer while the view scrolls (a row of glyphs: draw each at the row's start with `pivot_x = -(texels along)`); WASM flags bit 4. Not yet checked in game |
| `hod.body_override(p, {...})` | `frame_map` (`{[from] = to}`), `palette` (0-255), `palette_of`, `hide`, `tint`: `0xRRGGBB`, or `{c1, ..., c8, period = seconds}` (0.1-60, default 1): the body drawn multiplied by that colour, blending from each colour to the next over `period` (a pulse, a rainbow; white = as the game draws it; proxy after 0.6.1; WASM `body_override_tint`). No options: cleared. One per player per mod, the first mod in load order wins; a stage rule (dropped at the stage clear). What equipment scripts can do, in one table: the spec's "Equipment effects"; a worked item: `examples/silly_soma_item` |
| `attack` answer | `{add_elements = mask or names, scale = 0..1000, cancel = true}`: `cancel` drops the hit (a whip: its damage only; it still breaks candles) (proxy after 0.6.1; older proxies ignore it) and ends the chain; `scale = 0` still leaves 1 damage |
| `cast` answer | `"native"`, `"handled"`, `"refuse"` |
| `cast_fire` event | `(player, kind, index, level, x, y, dir)` (proxy after 0.6.1): a cast a script answered `"handled"` (a claim or a `cast` handler) reached the frame where the game would have made its object: `x`, `y` the game's point for it (stage pixels), `dir` 1 / -1. On every machine that ran the cast; none when the cast was cut short or for a native cast. Filter `kind`, `index` as `cast`. A notification (no answer). WASM `v(iiiiFFi)`. Example: `examples/lua/thrown_subweapon/` (a thrown sub-weapon as a Lua actor) |
| `hod.claim_skill{kind, index, result, mp_cost, player, order, character}` | `kind` 1-11 or a name of `hod.cast_kinds` (names: proxy after 0.6.1). `character = "<local name>"` (proxy after 0.8.1): only that one of the mod's host characters (not with `player`, not on an added row); WASM `claim_skill_character(h, name, len)` |
| `hod.damage_rule{target, ...}` / `hod.attack_rule{player, ...}` keys (proxy after 0.8.1) | damage: `after_hit_seconds = s` (1/60-60): only within s seconds after the target's last hit that took HP. damage: `absorb = true` (players: the hit heals instead, green number; one of cancel/scale/set/absorb; an amount of 0 reached through an earlier set/scale rule refuses the hit, as cancel); `heals = true | "only"` (also/only the heals that reach the damage hook: ally strikes, heal colliders, an absorb; not potions, blood or `hod.heal`); `target` may be one of the mod's own live enemies (cancel/scale/set only; a gone enemy gives nil, WASM 0; another mod's live enemy raises); `flag` dropped (make and withdraw rules from handlers); WASM `damage_rule_ex`. attack: `scale = 0..1000` (the covered swings' damage x n, as the `attack` answer's; `add_elements` or `scale` required; WASM `attack_rule_ex`); `weapon` dropped (make the rule in `equip`, withdraw it on unequip), `swing_motions` dropped |
| `hurt` answer | `{amount, cancel = true, strip_status, absorb, ...}` (spec §5.1). Arguments `(target, source, amount, elements, status, by)`: `by` (proxy after 0.6.1) is the player behind the source (a native sub-weapon's or a whip's hit too), else nil |
| `hod.modifier{stat = ...}` stats | `mp_gain`, `str`, `int`, `def`, `lck`, `atk`, `mp_regen`; movement in percent of stock: `speed` (walk, air drift), `jump` (take-off speed of the jump and air jump), `attack_speed`; `backdash` (the ground backdash's speed), `kick` (the dive kick's speed, angle kept, 10-400 %); `air_jumps` (a count from the native 1, held at 0-3; base-game characters); `can_kick` (may dive kick: from the character's own 1, or 0 for Charlotte and Yoko; 0.5 or more allows; base-game characters); `air_backdash` (backdashes in the air before landing, from 0, held at 0-3; base-game characters); `subweapon_cost` (v0.35; WASM stat 18; Lua `item = <item id 1-65535>` limits it to that item, WASM the same with `source` = the item id (proxy after 0.8.1; -1 every item); the B-slot item's MP cost for a throw, floor(x + 0.5) within 0-65535, 0 = free; local players; menus keep the native cost; `source`/`weapon`/`part` refused; the `subweapon_cost` event `(p, item, cost) -> number` runs after the modifiers: the same cost, covers sub-weapons, bullet souls and B-slot glyphs, not Charlotte's spells, Maria's beasts, held items or Nathan's DSS port); `gravity` (percent of stock, 0.25-3x, held 145-1740 in the player's ctrl+708; base-game and host characters; WASM stat 17; jumps higher and falls slower with less, fall cap unchanged; no `source`/`weapon`/`part`). The air_backdash group: proxy after 0.6.1, WASM stats 11 air_jumps, 12 backdash, 13 kick, 14 can_kick, 15 air_backdash. `atk` with `weapon = n` (the global weapon index 0-65535: that weapon only; WASM stat 6, source = the weapon index). `ability.<name or 1-43>` (proxy after 0.7.0; WASM stat 16, source = the id): one of the game's own armour abilities granted, stacking with what is worn (`ability.thief_ring`, `ability.master_ring`, `ability.spiked_boots`, ...; the names and ids: spec "Equipment abilities"); a count ability (the rings, Heart Brooch) takes `floor(add)`, total at most 6; local players; example `examples/script_features/fused_ring`. Remove with `hod.withdraw(h)`; a modifier made after the load is dropped at the stage clear (spec "Equipment moves"). `round = "floor"`/`"ceil"`/`"nearest"`/`"none"` (proxy after 0.8.1): after this modifier's scale and add, before its `at_least`/`at_most`; `hod.set_modifier(h, {round = ...})`; WASM `modifier_round(h, mode)` |
| `hod.camera()` | `x0, y0, x1, y1`: this machine's view in stage pixels, or nil (proxy after 0.6.1; WASM `camera(f64* dst)`) |
| `hod.music(cue)` | switch this machine's music to that cue's track (any in the game: stage, boss, music pack, a level's own): `true` switching or already playing (nothing restarts), `false` no such track, `nil` not now (intro, jingle, a switch under way): ask again later. 4 calls per frame. `hod.music_now()` the cue playing; `hod.stage()` the stage's name, e.g. `"stage31_99"` (proxy after 0.6.1; WASM `music`, `music_now`, `stage`). Used by the built-in Music zones mod |
| `hod.voice_language(tag, lang)` | while the mod loads only (an error later): voices whose name carries `tag` play in `"en"`, `"ja"` or `"game"` (the game's one setting) -> `true`. Banks `VX_<tag>` (`SOMA`), cues `VX_<tag>_...` (`SOM`; `SOM4` is tried as `SOM` when not set), `"*"` every tag not set; 64 tags, a later call replaces. The proxy queues the bank and plays the cue of that language; a language whose `VX_` / `VXJ_` twin isn't there is silent, as with the game's own setting. The `voice-language` built-in uses it (proxy after 0.7.3). WASM `voice_language(tag, n, lang 0 en / 1 ja / -1 game)` |

**Script calls for familiar-style mods (Familiars G1, G2, G9, G3, G5, G11; proxy ec06885 and ce0c377).** Spec: the
"Familiars G1, G2, G9" and "Familiars G3, G5, G11" sections at the end of `BEHAVIOUR_API_SPEC.md`; the engine headers'
own comments (`bh_draw_api.h`, `bh_game_api.h`, `bh_strike.h`) are the full rules. Worked example: the Lua Familiars
proof `tools/hodproxy/behaviour/proof/proof-familiars/main.lua`. All are generic (nothing names a familiar or a card):

| Call | Rule |
| --- | --- |
| `hod.texture(id)` -> sprite, frame (proxy after 0.8.1) | One of the mod's `assets.textures`: its sprite and frame, for `hod.draw`, `hod.frame_rect`, `hod.sprite_ready` and `hod.draw_quads{source = {sprite, frame}}`. Any time; an unknown id raises. `hod.draw_quads{source = {texture = id}, ...}` is the same: u/v 0..1 span the whole picture. Limits: 2-128 px each way, even sizes, 15 colours (5 bits a channel), 1-bit alpha (below 128 transparent, no soft edges), no wrapping or tiling past 0..1 (draw more quads to tile), no filtering choice. WASM `texture(id*, len, frame*) -> i32` sprite (writes the frame; an unknown id traps) |
| `hod.body_sprite(p)` -> sprite or nil | A sprite value meaning "p's own body sprite as it is when drawn" (p's player number + 1000, the same for every mod). `hod.draw`, `hod.draw_quads`, `hod.frame_rect` and `hod.sprite_ready` take it like a `hod.sprite` value; the draw copies p's body sprite with its own resource, so frames a recipe appended to the body file (e.g. `opd-append`) draw with no sprite file. Frame 0-65535 (one past the file's count draws nothing). Ready while p's last update saw a body. Naming it in the source is enough for the owner-draw hook. nil for a stale p; a non-player raises. WASM `body_sprite(p) -> i32` (0 stale) |
| `p.body.frame`, `hod.get(p, "body.frame")` | The frame the game last drew p's body with (the `anim` event's number); nil right after an animation restart. `p.body` is a new `{frame = n, anim = n}` table per read |
| `p.body.anim`, `hod.get(p, "body.anim")` (proxy after 2026-12-13, API v0.75) | The animation p's body plays now (the `anim` event's `clip`; a Character Builder move's own art is numbered after the body's own, e.g. 28 on Simon); nil when unreadable. A read on every update, so `hod.trace` can log it |
| `depth`, `list` on `hod.draw` / `hod.draw_quads` | `depth` -1e6..1e6: the draw's depth is the larger of it and the body's own (never below the player's layer base). `list` 0-6: the render list, used only where the body's own is lower (raised, never lowered). Left out: the body's own. 7-10 refused (the game's draw mirrors them); `layer` (proxy after 0.8.1) sets an exact list instead. WASM `draw_placed(...draw's arguments, f64 depth, i32 list)` and `draw_quads_placed(...)` (NaN / -1 = the body's own) |
| `p.character`, `hod.get(p, "character")` | The character id the game runs p as (the select screen's number; a host seat's own id). nil when it can't be read. Compare with a number from your settings or the `characters` data file, not a guess |
| `hod.on("tick", fn)` with `p == nil` | The global tick runs once per 1/60 s of frame time (1 a frame at 60 fps, 2 at 30, at most 4), from the first player update of a frame; the global `frame` once a frame. Neither runs with no player updating (menus). A mod clock that counts these is frame-rate independent |
| `hod.hurtbox{owner = p, box = {l, t, r, b} [, crouch = {l, t, r, b}] [, mode = "replace" \| "grow"]}` -> handle or nil (proxy after 0.8.1, spec v0.48; WASM `hurtbox(p, i32 mode 0/1, f64 l, t, r, b, cl, ct, cr, cb)`, `cl` NaN: no crouch box) | p's real hurt box (box 0: what enemy bodies, shots and hazards hit) changed where the game registers it. `replace` (default): the sides in px from p's feet point, y down (Soma's stock `{-4, -40, 4, -1}`); `grow`: deltas added to the game's own box (art or default), so animated shapes keep working. Mirrored in x while p faces left; `crouch` while p's posture is crouched (else `box`). Sides within +-512, `replace` needs l < r and t < b (else it raises). Any player, a remote copy too (only p's own machine decides p's damage; set it from a handler that runs everywhere to match the other screens). One box a player: the newest live one of any mod wins; `hod.withdraw(h)` brings back the one before (8 a player, 64 in all, nil past them). Ends at withdraw, the mod off or the stage's end. Spiked Mail's touch area follows the box. No extra box beside box 0 and nothing for enemies. The hitbox overlay shows the modded box |
| `hod.hurtbox{owner = p, box = {l, t, r, b}, mode = "touch" [, team = "enemy" \| "player"] [, ["repeat"] = s]}` -> handle or nil, and the `hurtbox_touch` event `(h, attacker, kind)` (proxy after 0.8.1, spec v0.48 phase 2; WASM `hurtbox_touch(p, f64 l, t, r, b, i32 team 0/1, f64 repeat)`, event `v(iii)` kind 0-7) | A box that only reports touches; nothing in the game changes. Placed from p's `feet_x` / `feet_y`, mirrored while p faces left. Team `enemy` (default): the players' attacks touch it; team `player`: enemy bodies, attacks, shots and hazards. `hod.on("hurtbox_touch", fn)` runs the owning mod's handlers at the owner's update end: `h` the box (compare with the handle), `attacker` the player or enemy (nil: hazard or unknown), `kind` `"weapon"`, `"subweapon"`, `"strike"`, `"shot"`, `"enemy"`, `"player"`, `"hazard"` or `"other"`. Never the owner's own attacks. `repeat` 0-5 s (default 0.5): one source once in that time. 16 a mod, 64 in all. Local: each machine sees its own touches. It runs the collision capture (as `hod.debug.collision_boxes`) while a touch box lives |
| `hod.enemy_boxes{x, y, hw, hh [, enemy = e]}` -> array | Up to 64 `{enemy, x0, y0, x1, y1, kind, guard, part}`, nearest (x, y) first: the enemy hurt shapes the game registered in the last 100 ms whose bounds meet the area (with `enemy`: that enemy's, wherever they are). `kind` "rect" / "circle" / "quad" (bounds of the shape); `guard` true where a hit does no damage; `part` 1-255, stable per body part this session. Dead enemies are left out. No guard or immunity policy: the mod decides. hw, hh 0-4096; unknown fields raise. Cost 32 + 16 a box. WASM `enemy_boxes(f64 x, y, hw, hh, i32 enemy, f64* dst, i32 max) -> count` (8 f64 a box) |
| `hod.owned(p, item)` / `hod.owned(p, kind, index)` -> count or nil | Copies in this machine's save inventory (the byte >> 4). p must be this machine's player, or nil (proxy after 0.7.3): this machine's save with no player, e.g. in a `menu` handler before a stage (the inventory is one for every character). nil for a remote player, an item that doesn't exist, or before the save is there. Use the `items` data file's `id`. WASM `owned(p, kind, index) -> i32` (p 0: this machine's save; kind -1: index is the item id; -1 nil) |
| `hod.modify_item(p, item, change)` / `hod.modify_item(p, kind, index, change)` -> bool (proxy after 0.8.1, spec v0.41) | Gives (change 1-9) or takes (-1 to -9; -9 every copy) copies of an item this mod lists in its `behaviour.items`: its own or another mod's (`{"item": ...}`), or one of the game's own, base game or official DLC (`{"official": <index>, "kind": "consumable"}`, index below the kind's official count; a DLC item needs that DLC installed or the mod is incompatible) (use the `items` data file's `id`, or its `type` and `index`), through the game's own chest give and consumable take: clamped to 0..the item's maximum (9; 1 for kind 15), a give adds the stage score as a chest does, an item taken to 0 copies is unequipped from p. Runs at p's next drain: true queued (this machine's live player), false for a remote copy, dead player, stale handle or a change of 0; read `hod.owned` on the next update. Raises for an undeclared item, money / hearts (kinds 1-2), or out-of-range arguments. Permanent in the save (the Mod Loader says so and backs the saves up before the mod goes on). WASM `modify_item(p, kind, index, change) -> i32` (kind -1: index is the item id) |
| `hod.saved_equip(character, slot)` -> item or nil (proxy after 0.7.3) | The item in character 1-16's equipment slot 0-14 as this machine's save holds it (0: an empty slot): the loadout the equipment screens edit and the stage start loads, so a change on the menus before a stage reads back at once. No player needed: for the menus, where the `menu` event names none (a host character's number is its `characters` data file's `id`). nil before the save is there; a bad character or slot raises. A live player's own slots stay `hod.get(p, "equip.N")`. WASM `saved_equip(character, slot) -> i32` (-1 nil) |
| `hod.mastery(who, kind, index)` -> points or nil (proxy after 0.9.0; game-tested 2026-12-12, C-api-mastery-read) | The mastery points this machine's save holds for skill `index` (0-49, its index within the item kind) of `kind` (`subweapon`, `glyph`, `spirit`, `beast`; another kind raises). `who`: this machine's player (its character) or a character number 1-16 (no player needed). nil for a remote player (its points are on its own PC), index 50 or more, or before the save is there. Turn points into levels yourself (the game's thresholds: 16, 64, 256, 1024, 4096, 16384, 32768, 99999). An `add_mastery` award shows after the player's update. WASM `mastery(p, character, kind, index) -> i32` (p 0: use character; -1 nil) |
| `hod.item_name(item, name)` -> bool (proxy after 0.8.1, spec v0.33; WASM `item_name(item, text_id)`, `item_name_text(item, name*, len)`) | Item 0-8330's name wherever the game shows one on this machine (menus, shops, the pickup popup): `name` a game text id as `hod.item_text`'s (follows the language), or a string of 1-63 characters 0x20-0x7E (the same in every language: other characters raise, the Japanese fonts lack them), nil the game's own. Retained, the latest mod in load order wins, false when the 256-row menu table (`item_text`, `menu_footer`, `item_name`) is full. Nothing is sent or saved: other players see their own names. Rename by tier: `hod.on("mastery", function(p, kind, index, points) ... hod.item_name(ITEM, "Chain Whip") end)` |
| `hod.menu_value(name, value [, character])` -> bool (proxy after 0.8.1, spec v0.38; WASM `menu_value(name*, len, mode, value, character)`, mode 0 set / 1 add / -1 withdraw, character 0 every one) | A number on the status pages of this machine's menus: `name` `hp`, `mp`, `hp_max`, `mp_max`, `atk` (both hands), `atk1`, `atk2`, `def`, `str`, `int`, `con`, `mnd`, `lck`, `resist.slash` / `strike` / `pierce` / `fire` / `ice` / `lightning` / `holy` / `dark` / `poison` / `curse` / `stone`; `value` a whole number or `{set = n}`, `{add = n}` (the game's number + n), nil withdraws; n -99999..99999; `character` 1-16 or nil (every character). Only the shown number changes (stats, damage and the save don't: use `hod.modifier` for real changes); the game's clamps still apply (stats 999). Rows stack in load order (a later `set` wins, adds add up). Retained, nothing sent, false when the shared 256-row menu table is full. Use `add` for bonuses: `hod.menu_value("str", {add = 5})` |
| `hod.menu_draw(sprite, frame, x, y, {screen, name, ...})` -> bool; `hod.menu_draw(nil, {screen, name})`; `hod.menu_draw_clear([screen])` -> count (proxy after 0.8.1, spec v0.42 and menu_draw part 2; WASM `menu_draw(screen, name*, len, sprite, frame, f64 x, f64 y, flags, tint, f64 sx, f64 sy, f64 angle, f64 opacity, palette, f64 depth)`, `menu_draw_clear(screen)`) | The mod's own `hod.sprite` frame drawn on a menu screen every frame until withdrawn (retained, keyed by screen and `name`, default "1"; the same key replaces). `screen`: any `hod.menu_screens` screen: `"select"` (Character Select), `"equip"` and the other footer screens, `"martial"` (the Martial Arts page); `"select-confirm"` raises. A row shows while its page is on screen. x, y: the menu's pixels (1920 x 1080, top left, not game-checked yet). Options as `hod.draw` (scale, angle, opacity, flip, tint, blend, palette, pivot); `depth` is relative to the menu's own sprites; `list`, `relative`, `palette_of` raise; body sprites raise. 64 rows over all mods (false when full). Any mod; this machine only. Animate: `hod.on("menu", function(s) hod.menu_draw(S, f, 960, 540, {screen = "select"}) end)` |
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
| `hod.add_status(p, status [, seconds or {seconds = n}])` -> bool | Queued like `hod.cure_status`: at p's drain the game's own add path (the one a poisoning hit runs) gives p the status, with the game's checks (an immune player, `ability.38`/`39`/`40` for poison/curse/stone, stays clean; stone only where it can stand), effect and voice. `seconds` (1/60-3600) sets the timer if the status took; nil keeps the game's 30 s poison / 10 s curse and stone's none (the player mashes out); stone with seconds is cured by the engine when its time runs out (the game's clock and cure; withdrawn if it ends first, dropped at the stage's end). This machine's live player only (false for a remote one). Enemies: no call; give hits the status bit (`hod.attack_rule{add_elements = {"poison"}}`, `hod.strike` `elements`), and each enemy's own table decides. WASM `add_status(p, status, f64 seconds) -> i32` (1 queued; seconds 0 the game's; bad arguments trap; in Lua they raise) |
| `hod.hurt_self(p, amount [, opts])` -> bool (proxy after 0.8.1, spec v0.46) | Hurts this machine's own live player through the game's own damage path, the one stage hazards (reaction) and the poison tick (no reaction) use, queued for p's drain like `hod.heal`. `amount` 1-1e6 (whole HP: the game truncates). `opts`: `reaction` (default true: the number, flinch, knock-back, hurt voice, i-frames; DEF and armour abilities apply; refused during i-frames, as a hazard is), `lethal` (default false: the hit leaves at least 1 HP; true: it may kill, through the game's own death; needs `reaction`), `elements` (names or a mask of slash ... dark, so `damage_rule`s and resistances apply; statuses raise: `hod.add_status`), `from = "front"` or `"back"` (the side the hit comes from: the knock-back pushes away from it). `reaction = false` shows the number only (no flinch, no DEF, never below 1 HP). The earlier form `(p, amount, reaction, lethal)` works too. The `hurt` and `hit` events fire with **source == target** (and `by` = p): that is how a handler tells a self-hurt. Inside the hurt / hit handlers of a self-hurt the call answers false (a loop guard, logged); at most 4 per player per frame are queued. False for a remote copy, a dead player, a replay. Online: other machines see the HP change and the motion; the number may show only on the owner's machine (game check owed). For a silent cost (no number, no event, never below 1) use `hod.drain_hp`. WASM `hurt_self(p, f64 amount, opts, elements) -> i32` (opts bit 0 reaction, 1 lethal, 2 from back; bad arguments trap; 1 queued) |
| `hod.cast_skill{player = p, kind, index, level = 0, x = p.x, y = p.y, dir = p.facing}` -> handle or nil | The skill object the game's factory makes for p (e.g. Charlotte's Heal: `kind = "spell", index = 2`): no cast pose, no MP, no `cast` event, no claim sees it. `kind` a cast kind (1-11 or a name of `hod.cast_kinds`), index 0-0xFFFF, level 0-98 (0-based), dir 1 (right) or -1 (left), given to the factory as the game's facing word (0 right, 1 left; before the proxy after 0.7.3 it was passed as it was, so every object faced left); unknown fields raise. Only from p's own update on this machine; nil for a remote p, elsewhere, or when the factory makes nothing (an index the kind has no object for, the skill's resources not loaded on this stage: keep a fallback, e.g. `hod.skill_power` + `hod.heal`). The handle is a shot's (`hod.exists`, the object events). **`kind = "martial_art"` (10) -> true or nil, no handle:** p's character performs its own martial art `index` (the base `martialartsset` row) the way a pressed command does, through the game's command path: the game's MP cost, checks and payment (never spend the MP yourself). Only characters whose commands are martial arts (Jonathan, Julius, Maria, Richter, and host characters on them) and only an art one of its own commands answers; nil for any other art or character, an art it may not use, MP under the cost, a request already waiting, or a remote p. true means "placed": a state that may not be cancelled (mid-attack, hurt) still refuses it then, with nothing spent. level, x, y, dir are not used. Any handler on this machine's live player. Online: the game syncs it as a pressed art. WASM `cast_skill(p, 10, art, ...)` -> 1 / 0 (the last four unused) |
| `hod.skill_power(p, kind, index, level)` (G7b) | Now takes every cast kind (was glyph only); a heal answers a negative number |
| `hod.soul_orb(from, to, x, y)` -> handle or nil | The game's soul-steal orb from enemy `from` to player `to`, starting at (x, y). A look, not a heal: heal with `hod.heal` when `hod.exists(orb)` turns false (it arrived), with a time limit (the compiled Ghost: 180 ticks). Only from `to`'s own update on this machine. WASM `soul_orb(enemy, p, f64 x, f64 y) -> i32` (0 none) |
| `hod.exists(h)` -> bool | h is live in the engine and, for a game object (player, enemy, actor, shot), the game still has it (an orb that arrived, a shot that ended: false). nil is false; a non-handle raises. A read, any time. Handles of objects `hod.cast_skill`, `hod.soul_orb` and `hod.spawn_shot` make stay valid (their spawn events see the same handle). WASM `exists(h) -> i32` |
| `hod.preload_shot(category, id)` -> true / false / nil (proxy after 0.8.1, spec v0.45) | Asks the game to load a skill's or shot's resources for this stage, so `hod.cast_skill` can make a skill nobody has equipped: category 0-11 (the game's skill kinds) or a cast kind name (`"soul"` is 0, `"spell"` 8: as `cast_skill` turns them), id 0-0xFFFF. Takes a few frames: keep asking `cast_skill` until it answers a handle. true: asked (once per stage per mod: asking again is free); false: 16 asks this stage already; nil: no stage or no game call possible here (`stage_start` has none: call it from the first `after_update`). Each machine loads its own: call it on every machine that casts. WASM `preload_shot(category, id) -> i32` (1 / 0 / -1) |
| `hod.actors{kind = "enemy" \| "shot" \| "actor" \| "player", max = 96}` -> `{h, ...}` or nil (proxy after 0.8.1, spec v0.45) | The live objects of that kind now, from the game's own object table: also the enemies and gimmicks placed in the level, which may never get a `spawn` event. `actor` = gimmicks. max 1-96. nil without a stage. A shot whose `spawn` is still queued gets the handle that event will carry. The order and count differ between machines: never use them to keep machines in step. Costs one unit per 256 table entries on top of a game call. WASM `actors(kind 1-4, i32* dst, cap 0-96) -> i32` (-1 no stage) |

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
| `hod.solid_box(owner, x0, y0, x1, y1, ticks [, shape])` -> n | Every 16x16 stage cell the box `[x0, x1) x [y0, y1)` covers (world pixels; x1 > x0, y1 > y0; at most 64 cells) is solid for `ticks` stage frames (whole, 1-3600). `shape`: `"full"` (default, the whole cell: 0x03) or `"bottom"` (the stock bottom half block 0x33: rows 8-15 solid, its top 8 px into the cell), so a block that rests on a half ledge (0x21 / 0x31, also 8 px in; `hod.cell` tells them) stands flush on it: for a block centred at (x, y) with its bottom 8 px into a cell, `hod.solid_box(s, x - 8, y - 16, x + 8, y, ticks, "bottom")` fills the cell its top half is in. Bodies can stand on a bottom cell and walk along it and off it (the game's walk check would stop on a stock 0x33 under the feet; the proxy after 0.7.3 answers its top 8 rows as air to that check while a body stands on it, so an older proxy traps a player standing on one; tried in the game). Asking again in the other shape changes the cell. An older proxy ignores `shape` and makes full cells, so read the cell back (`hod.cell` answers 0x33) before you rely on it. Only empty cells are filled (stage terrain, ledges, water and native objects' cells are never touched); a cell this owner already holds gets the new time, so call it again to refresh (ask for the rest of your time plus a margin, not 1-2 frames). `owner`: a player, enemy, actor or shot handle, or nil (the mod itself). n: the cells of the box the owner now holds (0: a stale owner, no stage, taken, or the cap). One block whose centre is snapped to the grid on both axes (on landing `y = math.floor((y + 9) / 16) * 16 - 8`, or its box spans two cells): `hod.solid_box(s, x - 8, y - 8, x + 8, y + 8, ticks)`. WASM `solid_box(owner, f64 x0, y0, x1, y1, i32 ticks) -> i32` and `solid_box_shape(..., i32 ticks, i32 shape) -> i32` (shape 0 full, 1 bottom) (owner 0: the mod) |
| `hod.solid_clear(owner [, x0, y0, x1, y1])` -> n | Empties this mod's cells of that owner (nil: the mod's own), all or those in the box. WASM `solid_clear(owner, f64 x0, y0, x1, y1) -> i32` (x0 NaN: all) |
| `hod.cell(x, y)` -> code, script or nil | The cell's attribute byte as the game's terrain queries see it (0x03 solid, 0x01 ledge, 0 empty; 0x03 off the map) and whether a script's cell is there; nil without a stage. A plain read, any handler. WASM `cell(f64 x, y) -> i32` (code, `\| 0x100` for a script cell, -1 no stage) |
| `hod.key(name)` -> bool | The key or pad button is held now (a key: or tapped since the last read; false otherwise). A key counts only while the game's window is in front; a pad button needs no focus (proxy after 0.7.3; older: in front only) and reads this copy's pad: with the pad option `HOD_PAD=<n>` only pad n, without it any pad. `F1`-`F24`, `A`-`Z`, `0`-`9`, `NUM0`-`NUM9`, `SHIFT`, `CTRL`, `ALT`, `SPACE`, `TAB`, `ENTER`, `ESC`, `BACKSPACE`, `INSERT`, `DELETE`, `HOME`, `END`, `PAGEUP`, `PAGEDOWN`, `UP`, `DOWN`, `LEFT`, `RIGHT`; XInput pads: `PAD_A`, `PAD_B`, `PAD_X`, `PAD_Y`, `PAD_LB`, `PAD_RB`, `PAD_LS`, `PAD_RS` (stick clicks), `PAD_BACK`, `PAD_START`, `PAD_UP`/`DOWN`/`LEFT`/`RIGHT`. Unknown names raise; keep last frame's value for presses. The recomp uses F2, F3, F4, F6, F7, F11 and the console key. WASM: `key(name, len) -> i32` 1/0 (debug view, proxy after 0.6.1) |
| `hod.collision_boxes()` -> array | The collision shapes the game registered (823C4C40) or queried with (823C5098) in the last complete frame, ≤1024: `{kind = "rect" \| "circle" \| "quad", x0, y0, x1, y1, cx, cy, r (circle), quad = {8 numbers} (quad), flags (raw request word: 0x2 attack, 0x8 hittable, 0x10 guard, bits 30-31 side), list, query (true: an attacker's query), owner = "player" \| "enemy" \| "other"}`. Each call keeps the capture on for 0.5 s (the first call after a pause is empty). WASM: `collision_boxes(dst, max) -> n`, 20 f64 per box: kind 1-3, x0, y0, x1, y1, cx, cy, r, flags, list, query 0/1, owner 0 other / 1 player / 2 enemy, quad's 8 or zeros |
| `hod.cells(x0, y0, x1, y1)` -> codes, cx, cy, w, h or nil | The 16 px cells covering the area (clamped to the map, ≤16384), `codes` one byte per cell, row-major, as `hod.cell` reads them. WASM: `cells(x0, y0, x1, y1, dst, max, rect) -> n` (≤ max cells, rect i32[4] = cx, cy, w, h; -1 nil) |
| `hod.ray_cell(x0, y0, x1, y1 [, classes])` -> cx, cy, code, hx, hy, or false, or nil (proxy after 0.8.1, spec v0.56) | The first 16 px cell along the segment, in order from the start's cell, that stops it: by default a non-slope code with the wall / ceiling bit 0x02 (solid and half solid blocks; 0x03 off the map), so ledges, platforms, water and slopes let it on; `classes` (256 bytes, as `cell_runs`') non-zero stops it. `hx, hy` where the segment enters that cell. false: nothing stops it (at most 4096 cells a call); nil: no stage. At an exact corner the x neighbour is taken first. WASM `ray_cell(x0, y0, x1, y1, classes, use_classes 0/1, f64 out[5]) -> i32` (1 hit, out = cx, cy, code, hx, hy; 0 none; -1 no stage) |
| `hod.cell_runs(x0, y0, x1, y1, classes)` -> runs or nil | The same cells merged into row runs by your 256-byte class string (a class per code: 0 left out, 1-127 equal neighbours merge, 128-255 one run per cell): flat `{cx, cy, n, code, ...}`, ≤4096 runs. WASM: `cell_runs(x0, y0, x1, y1, classes, dst, max) -> n` (i32[4] per run; -1 nil) |
| `hod.cell_mask(x, y)` -> kind, water, rows or nil | A `collision_shapes` cell's kind (`solid`, `platform`, `hazard`, `hazard-platform`), water and 16 row masks (rows[1] the top; bit x = column x); nil for a stock cell. WASM: `cell_mask(x, y, rows) -> i32` (0 nil, else kind 1-4 \| 0x100 water; rows i32[16]) |
| `hod.rooms(x0, y0, x1, y1)` -> runs or nil (proxy after 0.8.1) | The stage cells' room bytes over the area (the grid word's high byte: the game's room of a point, which enemy AI compares with its targets' rooms) as row runs, a flat array `{cx, cy, n, room, ...}`: equal rooms merged along a row, room 0 left out, <=4096 runs, the cells read capped as `hod.cells`'. nil: no stage map. Lua only |
| `hod.room_at(x, y)` -> room, x0, y0, x1, y1 or nil (proxy after 0.8.1) | The room byte at that point and its extent along that cell row and column (stage pixels). nil: no stage map, off the map, or no room there. Lua only |
| `hod.ai_view()` -> array (proxy after 0.8.1) | What the proxy's own enemy code decided about the room in the last complete frame, one record per enemy (<=64): `{x, y, who, handle, room = {x0, y0, x1, y1}, stock = {...}, shapes = {{label, kind = "rect" \| "point" \| "line", x0, y0, x1, y1}, ...}}`. `src` = "room": boss copies (Menace, Gergoth, Brauner, Dracula), their mapped room and labelled shapes; `src` = "engine": base clones with an AI, what their senses read this think (TARGET, SIGHT / NO SIGHT, WALL / NO WALL, LEDGE / NO LEDGE, PATROL; spec v0.64). Each call keeps the capture on for 0.5 s; the first is empty. Lua only (spec v0.63) |
| `hod.debug_feed(name [, stamp])` -> shapes, stamp (proxy after 0.8.1) | Shapes an outside tool wrote to `<exe folder>\hodmods\debug\<name>.txt` (name 1-32 of `A-Z a-z 0-9 _ -`): `{{kind = "rect" \| "point" \| "line", x0, y0, x1, y1, color = 0xRRGGBB (absent for "-"), label}, ...}` (<=4096) and the feed's stamp; with the stamp you hold and no change: `false, stamp`; nil: no file. File lines: `rect x0 y0 x1 y1 RRGGBB label`, `point x y RRGGBB label`, `line x0 y0 x1 y1 RRGGBB label`. Looked at once a second at most. Game-sense writes `gamesense` with `play --overlay-feed`. Lua only (spec v0.65) |
| `hod.spend_mp(p, mp)` -> bool (spec §5.2; a deferred call answers `nil, handle` since v0.8) | Takes `mp` (a number above 0, at most 1e6) from this machine's own live player p at once: true when p had that much and it was taken, false when not (a remote copy, a dead player, too little MP). Raises when p is not a player. WASM `spend_mp(p, f64 mp) -> i32` |
| `hod.restore_mp(p, mp)` -> bool (spec §5.2) | Gives p `mp` (above 0, at most 1e6) through the game's own recovery (the number pops up, the other machines are told), queued for p's drain like `hod.heal`. Raises when p is not a player. WASM `restore_mp(p, f64 mp) -> i32` |
| `hod.nearest_enemy(x, y, r)` -> enemy handle, ex, ey or nil (spec §5) | The live enemy nearest to the stage point (x, y) within `r` pixels (above 0, at most 2000): its handle (made if the engine has none yet) and its position. nil: none, or no game call possible. WASM `nearest_enemy(f64 x, f64 y, f64 r, i32* out) -> i32` |
| `hod.strike_touched(h)` -> bool (spec §5.3; fixed 2026-12-04) | Whether the strike `h` (from `hod.strike`) has touched something. False for any other or stale handle. WASM `strike_touched(h) -> i32` |
| `hod.guard_box(p)` -> l, t, r, b or nil (spec §4, selectors) | The native held-guard rectangle of player p (stage pixels); nil when the game has none now. Raises when p is not a player. WASM `guard_box(p, f64* out) -> i32` |
| `hod.wall(x, y)` -> bool or nil (spec §5; there is no `dir` argument) | Whether the game's own wall probes (left, then right) find a wall at that point. nil: no game call possible here. x and y: numbers at most 2e9 away. WASM `wall(f64 x, f64 y) -> i32` (1, 0, or -1 for nil) |
| `hod.stage_size()` -> w, h or nil | The stage's size in pixels; nil without a stage. WASM `stage_size(f64* out) -> i32` |
| `hod.anchor(p, x, y, seconds)` -> bool (spec §5.3; DSS step 5, built 2026-12-01) | Holds this machine's player p at (x, y) (nil or NaN: where it is now) for `seconds` (above 0, at most 600; Lua raises otherwise): after each native update the position is written back, so movement, gravity and knock-back do not move p. `hod.anchor(p)` or `hod.anchor(p, nil)` releases at once (WASM: `seconds` 0 or less releases). The latest call wins (any mod); at most 16 anchors. false: a remote copy or the table is full. WASM `anchor(p, f64 x, f64 y, f64 seconds) -> i32` |
| `hod.weapon_clip(p, clip [, weapon])` -> bool (spec §5.2; DSS step 3, built 2026-12-01) | While p's whip-kind weapon object plays its attack animation (0 or 1), it plays animation `clip` (0-65535) of its own sprite instead (picture and hit clips). `clip` nil or -1: native. `weapon`: only that WEPN row (-1 or left out: any). p must be a player of this mod's host character (any copy; each machine sets its own); false for another player; raises for a mod with no host character. WASM `weapon_clip(p, clip, weapon) -> i32` |
| `hod.clear_enemy_shots(p, radius [, dx, dy])` -> bool (spec §5.2; DSS step 4, built 2026-12-01) | At p's drain, marks every enemy shot within `radius` (1-256 px) of p's position plus (dx, dy) (-256 to 256) for removal, as the compiled holy barrier does. This machine's live player only. Shots of base-game enemies are only marked, their AI is not touched. WASM `clear_enemy_shots(p, radius, dx, dy) -> i32` |
| `hod.reset_attack(p)` -> bool (spec v0.61, proxy after 0.8.1; host characters) | Clears the attack bookkeeping of this machine's player p as the game's own attack reset does (attack_kind = 6, attack_phase = 3, attack_request = 6: ctrl vtable entry 122 in every template): no state change, no sound. Call it with `hod.set_state` when a script ends a native attack early, e.g. an air whip the game turned into the standing whip on landing: a plain `set_state(p, 1)` leaves attack_kind at the whip's 0 and the air states then skip the double jump; landing state 17 resets it too but plays the landing thud a second time. false for a remote copy or a fallen character; raises for a mod with no host character. Older proxies have none: test `rawget(hod, "reset_attack")`. WASM `reset_attack(p) -> i32` |
| `hod.play_motion(p, name)` -> bool (spec v0.21; host characters) | Plays the motion `name` from the mod's own character's `motions` file (at its own speed) on any copy of p. Raises for a mod with no host character, and when the name is not one of the character's motions; false when the character has fallen or the write could not be made. WASM `play_motion(p, name*, len) -> i32` |
| `hod.menu_text(slot, text)` -> bool (spec §5.9, v0.9; DSS G7, built 2026-12-01) | A retained text row, callable at any time; `text` nil withdraws it. Slots in this build: `"martial.<art>"` (art 0-63, no leading zeros): the input row of that Martial Arts page entry (Tackle is 11). Text: at most 16 bytes, each 0x20-0x7E; `{attack}` counts as one byte (the glyph of the button the save maps to attack), any other `{` raises; the page font draws 3 / 4 / 5 as down / down-forward / forward (`"345{attack}"`). false: the table is full (256 rows over all mods that are on). Several mods on one slot: the latest in load order wins. WASM `menu_text(slot*, slot_len, text*, text_len) -> i32` (text_len below 0 withdraws) |
| `hod.rule_uses(rule)` -> number or nil (spec §5.1) | How many hits a damage rule changed, or swings an attack rule covered, since it was made. nil: not a damage or attack rule, or withdrawn. WASM `rule_uses(rule) -> i32` (-1 for nil) |
| `hod.deferred([h])` -> bool (spec v0.6-v0.8) | Whether an action called now for object h (none: for no object) would be deferred to the owner's drain: false only inside a player's own update, for that player or no object. True in global handlers, for other players' objects, menus, object events and timers. WASM `deferred(h) -> i32` |
| `hod.rand()` -> number, `hod.rand_int(a, b)` -> integer, `hod.lerp(a, b, t)`, `hod.clamp(x, lo, hi)`, `hod.dist(x1, y1, x2, y2)` (spec §5, language helpers) | `rand`: 0 up to (not including) 1, from the mod's own seeded generator (Lua's `math.random` is removed); `rand_int`: a whole number from a to b including both (raises when a > b or the range is over 2^53). The numbers are not synchronised between machines: an owner rolls and sends the result with `hod.net`. `lerp`: a + (b - a) * t. `clamp`: x held between lo and hi (raises when lo > hi). `dist`: the distance between two points. WASM `rand() -> f64`, `rand_int(f64 a, f64 b) -> f64` |
| `hod.is_host()` -> bool (proxy after 0.7.0; WASM `is_host() -> i32`) | False only on an online guest (true offline and on the session host). Online, an enemy whose `think` is `instead` still runs its script on every machine, but each guest moves its copy to the position the host sends (spec "Scripted enemies online"). For identical attacks too, decide on the host and send the choice with `hod.net` (4 a second). |
| `hod.owns(e)` -> bool or nil (spec v0.74; WASM `owns(e) -> i32` 1 / 0, -1 gone) | True when this machine decides for enemy `e`: offline always; on the HoD proxy on the session host. nil when `e` is gone. Make an enemy's choices where it is true and send them with `hod.net`; an `instead` enemy's position record also comes from its owner. |
| WASM host-character calls (proxy after 0.6.1) | As the Lua ones: `set(p, name, len, f64 v) -> i32` (a field or value never allowed traps), `character(p, dst, cap) -> len` (0 nil), `grounded(p) -> i32` (1/0, -1 nil), `native_off(p, group, len, off 0/1)`, `motion_map(p, i32 pairs {id, anim}, n 0-16)` (n 0: all back), `mute_native_voice(p, on)`; `get_num` reads host fields (`velocity.x`, `move.*`, the template's). Results 1 done / 0 not |
| WASM enemy and shot calls (proxy after 0.6.1) | As the Lua ones, tables as arguments (NaN or -1 = not given): `enemy_move(e, vx, vy)`, `enemy_path(e, speed, flying, dst) -> 1 walk / 0 wait / 2 end / -1 none` (vx, vy: two f64 at dst; Lua `hod.enemy_path(e [, speed [, flying]])` -> vx, vy, "walk"/"wait"/"end" or nil: one frame of the patrol path the level links to the mod's own live enemy, call it once a think; speed px/s, 0 the path's own), `enemy_kill(e)`, `enemy_boss_start(e)`, `enemy_shot(e, id, category, x, y, power, attributes, marker)` (x, y NaN: the enemy's), `enemy_sprite(e, has, anim, flip, shown, palette)` (has bits 1 anim, 2 flip, 4 shown, 8 palette), `shot_move`, `shot_place`, `shot_end(s, die)`, `shot_mode(s, 0/1 beside/2 instead)`, `shot_keep(s, on)`, `shot_sprite(s, has, anim, flip, shown, rotation, scale_x, scale_y)` (has adds 16 rotation, 32 scale_x, 64 scale_y, 128 hide_layers), `spawn_shot(s, kind, id, x, y, dir 0 = s's, level -1 = s's) -> shot`, `shot_owner(s) -> handle`, `decl_id(h, dst, cap) -> len`. `on` takes `think` `v(iF)`, `dying` `i(i)` (-1 no answer, else ticks \| 0x10000 beside \| 0x20000 instead) and `shot_think` `v(iF)`: a WASM handler gets every declaration of its mod (no filter: `decl_id` names it) |
| WASM object and character events (proxy after 0.6.1) | `on` takes `spawn`, `remove`, `death`, `revive` `v(i)`, `hit` `v(iiFi)` (attacker or 0, target, hp_lost, elements) or `v(iiFii)` (also the strike that made it, or 0), `character_spawn` `v(i)`, `state_enter` / `state_exit` `v(ii)` (state: native number, script state -(index + 1)), `land` `v(i)`, `display` `v(iiii)` (p, state, a, b; -1 nil). No filters: `kind(h) -> i32` gives 1 player, 2 enemy, 3 actor, 4 shot, 0 nil/gone; character events come only for the mod's own character. |
| WASM answered events, input, draw_body, net (proxy after 0.6.1) | `on` takes `hurt` `v(iiFiii)` (target, source, amount, elements, status, by; 0 nil), `attack` `v(ii)`, `mp_gain` `v(iFi)`, `mastery` `v(iiii)`, `input` `v(iiii)` (p, held, pressed, released), `draw_body` `v(iii)` (hod_init only; a notice). Answer inside the handler with `answer(key, len, f64 v) -> i32`, Lua's table fields one call each: hurt `amount` / `cancel` / `strip_status` / `absorb`; attack `add_elements` / `scale` / `cancel`; mp_gain `amount`; mastery `points`; input `buttons` / `pressed` / `released` / `consume` (masks as numbers, booleans 0/1; 1 taken, 0 ignored; taken only if the handler ends cleanly; outside such a handler or an unknown key traps). `net_on(name, len, fn v(ii) sender value, order)` = `hod.net.on`. `subweapon_cost` `v(iiF)` (v0.35; player, item, cost; answer key `cost`, see the modifier stat). `on_miss(name, len, fn, order, miss)` = `on` for `cast` / `item_use` / `pickup` with Lua's `miss=` (0 native, 1 handled, 2 refuse; hod_init only). Never emitted (no WASM either): `character_off` |

Cells go by themselves when their time is used, their owner goes (a shot ends, an enemy is removed), their mod is
turned off, the stage starts or ends, or the mod is unloaded: none can be left behind. Caps: 64 cells per mod, 256 in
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
`hodproxy.4.log`). Log lines carry the tick and the owner (`t=1234 p1`, `-` for none). Examples:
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
| Draws' common rules | `color` 0xRRGGBB (opaque) or 0xAARRGGBB, default white (WASM 0: white). `opts.space` "world" (default: stage pixels, as `p.x` / `p.y`) or "screen" (1280x720 of this machine's camera, 0, 0 top-left). WASM `flags` bit 0 screen space, bits 8-15 box's fill alpha; width / size / scale 0 = default; bad lengths trap. Only from a player's own update (elsewhere false), drawn over the game, this frame only; at most 256 a frame per player (each text one), within the draw list's 512 draws and 2048 quad corners (past them false and one limit line). Needs the debug font art, which the Mod Loader serves when a script mod with Debug on is enabled; false until the stage has it loaded |
| `hod.debug.fields(h)` -> `{{name, value, writable}, ...}` | Every catalogue field of h's kind that `hod.get` reads, in catalogue order, its value now (nil: not readable now) and whether `hod.set` may write it for this mod now. A player: the player fields and `equip.0`-`14`, plus for the mod's own host character its template's fields, `velocity.x/y`, `grounded`, `crouching`, `seat`, `move.*`. An enemy or shot: the engine's names, then its base's and declaration template's catalogued fields. An actor: `{}`. At most 128. A non-handle raises. WASM `debug_fields(h, dst, cap) -> i32` (JSON `[{"name":"hp","value":100,"writable":false},...]`, at most 4 KB, a cut list ends "..."; written only when it fits; returns its full size; a non-handle traps) |
| `hod.debug.hooks(base)` -> `{base, module, entries = {{name, status}, ...}}` or nil | A character module's fingerprinted functions (`constructor`, `try_hurt`, `no_floor`, `martial_query`, `voice_silent`, `start_motion`, `slot_accept`; one the template lacks is left out): "ok" / "missing" / "unchecked". Checked in a host seat's clone first (`module` "seat 13"), else a base-game player's module met this start ("player module"): met by an `air_jumps` / `can_kick` / `air_backdash` modifier, a template field read (`hod.trace` of `state`, `grounded`...; `hod.input.hold_for`'s `when`) or base-module `motions` on a player of it (other modifiers, `jump` included, don't); "unchecked" with "not in memory". On a title-update base module (Soma, Charlotte, Shanoa, Jonathan, Alucard, Axe Armor) only `constructor` and `try_hurt` have fingerprints: the others read "unchecked". `base`: "host:<template>", "<template>" or "dll<Name>.dll" (any case). nil: no such base. `hod.debug.hooks()` -> the list of bases. WASM `debug_hooks(base, len, dst, cap) -> i32` (JSON; len 0: the bases `["host:simon",...]`; -1: no such base) |
| `hod.debug.stats()` -> table | `{handlers = {{name, runtime, calls, last, max, total, cpu_last, cpu_max}, ...}, memory = {used, cap}, limits = {handlers = {used, max}, timers, watches, measures}, queue = {queued, evicted, refused, dropped}, overruns, limits_hit = {...}}`, counted for the start. `name`: the event ("#2" for a second handler of an event), "timer", "hod_init"...; 80 rows, the last "other". Instructions in budget units (Lua instructions, WASM gas / 50), CPU in ms. WASM `debug_stats(dst, cap) -> i32` (JSON, at most 16 KB, `"cut": true` when cut; returns its full size). In debug mode each stage end also logs one `stats:` line (the three costliest handlers, memory) |
| `hod.debug.mark(name)` -> bool, `hod.debug.measure(name)` -> instructions, cpu_ms or nil *debug* | The span since `name`'s mark in the same handler entry (the mark is then closed). 16 names a mod, 1-23 characters (a 17th: false / nil and one limit line). Each stage end logs `<mod>: measure <name>: n=.. instructions min/avg/max .., cpu ms ..`, then resets. WASM `debug_mark(name, len) -> i32`, `debug_measure(name, len) -> f64` (instructions only; NaN: no mark or Debug off) |
| `hod.debug.net([on])` -> bool *debug* | `on` (default true): every net message this mod sends (sent or not, and why) or receives on this machine goes into the log; what is sent does not change. Returns the new state (false with Debug off). WASM `debug_net(on) -> i32` |
| `hod.debug.record{player = p, events = {...}, ticks = n}` -> bool *debug* | Records what the mod's handlers get for p over p's next n updates (1-600, default 60; 0 ends it): each event in `events` (all when left out) whose arguments hold p or no player, its arguments, the fields of p the handlers read (at most 32 a step) and, for `input` and `hurt`, the game's answer. `player` defaults to the event's player. Lines `record <n>: {...}` in the mod's log (begin, steps, end); ends at 600 updates, 256 KB, a new call (one per mod), a stage start or end, p made anew, or the mod going off. false: Debug off or 8 recordings already. Unknown keys and event names raise. WASM `debug_record(p, events, len, ticks) -> i32` (events comma-separated, "" every event). `hodtools test --from-log` turns it into a test |
| `hod.input.history(p [, n])` -> `{{held, pressed}, ...}` or nil | The last n (1-16, default 16) reads of this machine's player p, newest first, as the native update saw them (after the `input` handlers, suppress, holds and inject). `{}` before p's first read; nil for a remote player. WASM `input_history(p, out, n) -> i32` (n 1-16; out: n pairs of u32 held, pressed; the count written, -1 not this machine's player) |
| `hod.input.inject(p, buttons, reads)` -> bool | For p's next `reads` reads (0-3600) the `buttons` bits are added to held, to pressed on the first read where the previous one didn't hold them, and to released on the read after the last. The latest call wins (any mod); 0 buttons or 0 reads ends it. Ends like `hod.input.suppress`. false: not this machine's player, or no room. WASM `input_inject(p, buttons, reads) -> i32` |
| `hod.input.hold_for{player = p, first = "jump" \| mask, with = "down" \| mask, window = n, when = {airborne = true} \| {states = {...}}}` -> handle or nil | While `when` holds for this machine's p (airborne, or its state one of 1-8 states), a press of `first` without `with` held is held back up to `window` (1-3) reads: the game gets both on the read `with` arrives, else `first` alone after the window (never lost, never doubled). "jump" is 0x10, "down" 0x8; `first` and `with` share no bit. `when` is required (a ground press is never delayed). nil: not this machine's player, or 16 holds. Lasts until released, p is made anew, the stage starts or ends, or the mod goes off. The jump kick's input-order fix (`input_tools` example). WASM `input_hold_for(p, first, with, window, airborne, states, nstates) -> i32` (airborne 1 with nstates 0, or airborne 0 with 1-8 i32 states; 0 refused) |
| `hod.input.release(handle)` -> bool | Ends a hold (true when it was live); a held-back press reaches the game at the next read. WASM `input_release(handle) -> i32` |
| `hod.trace{player = p, fields = {...}, state = true, next_state = true, ticks = n}` -> bool | One log line after each of p's next n updates (1-600, default 60; 0 ends it): `trace -: hp=88 state=11 ...`. At most 16 fields (`state`, `next_state` count): `hod.get`'s player reads (not `int`, `atk`, `weapon_atk`), the mod's host character's fields, and the character module's template fields (`state`, `next_state`, `motion`, `air_mode`, `air_jumps_used`, `in_water`, `grounded`...), native players too. A field it can't read shows `nil`. Any player, remote copies too; one trace per mod and player; false: 16 traces already. Not debug-only (the log cap applies). WASM `trace(p, names, len, ticks) -> i32` (names comma-separated, at most 384 bytes) |

**Which handler a time stop cut: `hod.last_stop()` / `hod.clear_stop()` (Lua only).** A Lua handler past 20 ms of
CPU is stopped and its event answers as declared; the 3rd stop within 10 s turns the mod off. `hod.last_stop()` -> nil
or `{why = "time", handler, nth, ago, cpu_ms, count, recent}`: the mod's latest such stop, kept until
`hod.clear_stop()` (-> true when there was one). `handler`: the event (`"after_update"`), `"timer"`, or the engine-run
global, as `hod.debug.stats` names it; `nth`: which `hod.on` handler of that event (1 = the first; absent when not a `hod.on` handler, e.g. a timer);
`ago` seconds since; `cpu_ms` the cut entry's CPU; `count` stops since the last clear; `recent` stops in the 10 s up to
it (1 or 2). A stop inside a nested entry is recorded under the outer entry. Field writes and `hod.vars` values made
before the stop stay, so repair them. Local to this machine (it measures this machine's CPU): repair local state and
log; don't change synced state because of it. No WASM twin: a WASM time stop turns the mod off at once.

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
    hod.log("cut: " .. s.handler .. " #" .. tostring(s.nth) .. " (" .. s.count .. ")")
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
stats), and exits 1 when a test fails. Net messages loop back as received. A test file:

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
  item kind T index I); values a number, true / false or null); `data` (a data file replaced for this test);
  `stage_start` (a stage_start before the first step, default true); `steps`. Other keys are refused (`"store"`
  too: no store offline).
- A step: `"event"` one of `update` (`dt` seconds, default 1/60; `repeat`, default 1), `input` (`held`; `pressed`,
  default held; `released`, default 0), `hurt` (`amount`, `elements`, `status`), `stage_start`, `stage_end`, `spawn`
  (a host character's), `state` (`phase` "enter" / "update" / "exit", `base`, `other`); `fields` set before it;
  `expect`.
- `expect`: for input `held` / `pressed` / `released` / `consume`, for hurt `amount` / `cancel` (the answer after the
  chain); `fields` after the step; `calls` / `no_calls` (text found in one of the step's calls, e.g. "strike
  power=75", "set next_state=38", "sound <cue>"); `log` / `no_log` (text in one of the step's log lines); `"off":
  true` when the mod must go off at this step (else going off fails the test).

**Recording -> test.** In the game with Debug on, call `hod.debug.record{...}` (above), then
`hodtools test <mod> --from-log <hodproxy.log> [--record N] [--out tests/NAME.json] [--no-log]`: each update of the
recorded player becomes an `update` step, each `input` or `hurt` its own step with the fields the mod read set
before it and the game's answer as `expect`, and the mod's log lines as expected `log` (`--no-log`: none). Events
the runner can't drive (hit, attack, cast, an enemy's...) go under `"skipped"`. `--record N` picks a recording
(default the mod's last in that log); the default output is `tests/recording_<n>.json`.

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
- **Offline tests:** `py -3 examples/draw_helpers/test_draw_helpers.py`.
- **Example:** `crystal_spell/`, which uses its own textures through `assets.textures` and `hod.texture`.

### 10.4 Engine kinds: `collision_shapes`, `gimmick_tags`, `menu_icons`, `menu_labels` (in `behaviour`; need a proxy with `hodkinds 1`)

Tables the markup fills and the HoD proxy applies natively (no script). Spec v0.28 "level and menu kinds"; plan
`COMPILED_MODS_TO_LUA_PLAN.md` §3, §8, §9 (the mod-maker guide); the loader's code: `tools/hodlib/kinds.py`.
Enhanced Level Editor Features (`collision-shapes`) is the worked example: its six blocks and the HIDE / AUTO / DOOR
mirror tags are `kinds.ELEF_SHAPES` / `ELEF_TAGS` (version 7 of the mod, built with `make_hodmods.py --kinds`).

| Key | Rule |
| --- | --- |
| `collision_shapes` | ≤64 `{"id", "name"?, "kind", "rects" \| "mask" \| "height", "water"?, "default_code"?}`. `id` `^[a-z0-9][a-z0-9-]{0,39}$`, unique in the mod. `kind`: `solid`, `platform`, `hazard`, `hazard-platform` (`walls` comes with v1b). `rects`: 1-16 `[x0, y0, x1, y1]` in the 16×16 cell, ends exclusive; or `mask`: 16 strings of 16 `#`/`.`; or `height`: the id of one of the block's `pure` entries of kind `cell_height`, which makes the body at the start (the same body rules; a refused body or a failed function makes the shape act like its stock code, with a log line; needs `hodkinds 3`; the Level Editor shows a hatched placeholder); exactly one of the three. Bodies: each column is seen by halves (a half counts when 4+ of its 8 rows are body); v1 bodies are exactly empty, full, rows 0-7 or rows 8-15; v2 bodies (free heights) are any body whose every column lies within 4 rows of its halves view and back, and need a HoD proxy with `hodkinds 2`; columns 0-7 alike by halves and 8-15 alike; not empty, not the whole cell. `water` (bool) only with `solid` / `platform`; `hazard-platform` has no rows-8-15 column. `default_code` 0x11-0x1F only for levels made before shapes had ids (two enabled mods with one code stop the start). `slopes` is reserved (v3) |
| `gimmick_tags` | ≤32 `{"gimmick": "warpMirror", "tag": 4 printable ASCII, "draw"?: bool (true), "activation"?: "prompt" \| "touch", "prompt_text"?: group << 16 \| line}`. The tag is word 3 of the mirror's params (big-endian); `prompt_text` must be in the game's text table |
| `menu_icons` | ≤5 `{"slot": "enchanted", "characters": [2, 12-15] (1-5, not 1 Soma), "frame", "dim_frame"}` (frame numbers, or a frame named `"<values id>/<key>"`, e.g. `"card-icon/card_frame"`: the number a resource recipe of the mod computes (card-icon-art), worked out at each Start; the mod needs no card-icon feature for it) |
| `menu_labels` | ≤10 `{"slot": "rb" \| "enchanted", "characters": [2, 12-15] (1-5, not 1 Soma; or a character reference `{"character": UUID, "as": "id"}` of the mod's own), "text"}`: the equipment list's header for that slot while that character is equipping (the game's own: RB "Personal Skill", Enchanted "Enchantment Soul"). `text`: 1-24 printable ASCII characters, no space at either end. Needs a proxy with `hodlabels 1`; an older one shows the game's headers (a Start summary line says so, the start goes on). E.g. `[{"slot": "rb", "characters": [12], "text": "Action Card"}, {"slot": "enchanted", "characters": [12], "text": "Attribute Card"}]` |

Shapes are identified as `<mod UUID>/<shape id>`. A level gives each shape a room uses a code 0x11-0x1F, then 0x10
(16 per room; no library or official DLC stage uses 0x10-0x1F), and carries the table `collision_shapes: [{room, code,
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

Plan `COMPILED_MODS_TO_LUA_PLAN.md` §9. Any mod can add cell shapes; no script and no native code.

**1. Define the shapes** under `behaviour.collision_shapes`, one entry per cell-sized shape. These are Enhanced Level
Editor Features' own six:

```json
"behaviour": {
  "api": 1,
  "collision_shapes": [
    {"id": "half-left",            "name": "Half block, left",            "kind": "solid", "rects": [[0, 0, 8, 16]],  "default_code": 17},
    {"id": "half-right",           "name": "Half block, right",           "kind": "solid", "rects": [[8, 0, 16, 16]], "default_code": 18},
    {"id": "quarter-top-left",     "name": "Quarter block, top left",     "kind": "solid", "rects": [[0, 0, 8, 8]],   "default_code": 19},
    {"id": "quarter-top-right",    "name": "Quarter block, top right",    "kind": "solid", "rects": [[8, 0, 16, 8]],  "default_code": 20},
    {"id": "quarter-bottom-left",  "name": "Quarter block, bottom left",  "kind": "solid", "rects": [[0, 8, 8, 16]],  "default_code": 21},
    {"id": "quarter-bottom-right", "name": "Quarter block, bottom right", "kind": "solid", "rects": [[8, 8, 16, 16]], "default_code": 22}
  ],
  "families": ["wrexxial"]
}
```

`rects` are `[x0, y0, x1, y1]` in the cell's pixels, (0, 0) top left, ends exclusive. `default_code` is only for
levels made before shapes had ids; a new mod leaves it out. `needs` names `behaviour`.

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

**3. The loader's checks** (v1, 10.4; v2, COLLISION_SHAPES.md §7): every body column within 4 rows of the halves it is seen as (a half counts at 4+ body rows; v1 columns are exactly empty, full, top half or bottom half), in 8-px column groups; a start that uses a v2 body needs a HoD proxy with `hodkinds 2`;
not `rects` and `mask` both; not empty and not the whole plain cell (the game's own codes are those); `water` only
with `solid` / `platform`; `hazard-platform` only with bodies that start at row 0; at most 64 shapes, ids unique in
the mod. A failure names the shape and the rule, and the Level Editor leaves that mod's shapes out.

**4. Use them.** Install the mod in the Mod Loader. The Level Editor's Collision list shows a "Shapes: <mod title>"
group, each shape drawn from its body (water in the open part, platform tops as a line, hazards hatched). Paint them
like any collision; painting one turns the level's Extended collision setting on. The editor gives each shape the code
it already has in that cell's room, or the room's next free code (its `default_code` first when free, then 0x11-0x1F,
then 0x10), so a room holds up to 16 different shapes; the 17th is refused with a message naming the room. Room
changes (Room brush, erasing rooms, Auto rooms, pasted rooms) and copy/paste or saved areas move a shape into the new
room's codes; a room that would go over 16 refuses the change (Auto rooms then changes nothing). The level's file
(format 9) and its `.hodchapter` (format 10) carry the table `collision_shapes: [{room, code, mod, shape}]`; a level
whose shapes are only the six above at their default codes carries none and stays format 8 / 8. The level needs your
mod: a tools' built-in mod by id in `needs_hodmods`, any other mod by UUID in `needs_mods`, and the Mod Loader won't
start the level without it. A shape whose mod isn't installed shows as a red cell with a cross; the level check names
it, and Install, Play and Export chapter are refused until the mod is installed or the cells are repainted.

**5. Test:** Play the level from the editor (Play switches your mod on for that run if it is off in the Mod Loader,
and says so). The proxy's log shows `kinds:
collision_shapes on (stage <name>: N shapes from <mods>)`; `hod.debug`'s cell view shows the shape under the player.

**Players without your mod** can't start the level from the Mod Loader. A game started without the proxy reads code
0x1N like the stock 0x0N (0x10 like 0x00).

## 11. How the loader checks, hashes and stacks a mod

1. **Reading** (`Patch`): the zip limits, `hodmod.json`, `parse_manifest` (every rule in sections 2-10), carried files
   against their `sha256`. Any failure is a `PatchError` and the mod is listed as broken with that message.
2. **Hash**: the mod's identity in records is its `id`; the whole zip's sha256 (`Patch.sha256`) tells versions apart.
   Adding a mod with an existing user mod's id replaces it; a built-in id is refused unless the mod is an update of
   that built-in (11.1). The resources folder is keyed
   by the hash of the `resources` block, so a changed block takes the files again.
3. **Check** (`check`, each time the list is looked at): the allowed capabilities (2.1), the game build (section 4),
   each overlay made from the player's own file (recipes run and their results hashed), the proxy parts it needs.
   Status:

   | Status | Means |
   | --- | --- |
   | compatible | every file came out as tested (`expect_sha256` in, `sha256` out); for groups/features the build is one named in `builds` |
   | potential | "may not work": an unknown build of a known family, or a file made from another version or on top of another mod's |
   | needs-files | the resource files aren't taken from the player's dump yet |
   | needs-clone-building | the player's PC can't build its native modules yet (Nathan, the Catacombs enemies) |
   | incompatible | the reason says why (a built-in-only capability, a missing proxy part, a missing DLC, ...) |

4. **Stacking**: mods that are on change files in the list's order, top first; each overlay starts from the file as
   the mods above left it. A carried whole file throws earlier changes away, so it must be above any mod that changes
   the same file ("put it above X"). Only one mod may add a given new file. `chest-items`, `card-icon-art`,
   `sotn-card-icon`, `text-add`, `enemy-drops`, `table-bits` and `font-glyphs` are designed to stack (with the limits in 7.2: `text-add` only across
   different groups, `enemy-drops` while drop slots are free).
5. **Turning on**: options chosen, the files written or served, groups written at their time (5); turning off puts
   everything back.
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
   modules, feature settings, engine kinds, preferred character seats and host templates. It informs only and never
   blocks a start: to avoid a pair, give your mod its own rows, slots and indexes, and declare real exclusions with
   `conflicts_with`.

### 11.0 Checking a mod and making its hashes: `hodtools check` / `hodtools build-hashes` (tools after 0.6.1)

A modder doesn't have to work out the result hashes: the tools make them on your own game. In the tools folder
(`HoD Editor Files\tools\hodtools.exe` from a terminal in a release; `python tools/hodtools.py` in a checkout):

```
hodtools check my-mod.hodmod [--option id=value ...] [--game <harmonyrecomp.exe>]
hodtools build-hashes my-mod.hodmod [--out new.hodmod | --in-place] [same options]
```

- `check` reads the mod as the Mod Loader does, runs the Lua check above, checks it on the game the Mod Loader is set
  to (or `--game`) as the first mod in the list, and lists every overlay or made data file whose `expect_sha256` /
  `sha256` differs from what comes out. Exit code 0: compatible and every hash matches.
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

- `new` makes a folder that is a working mod: `hodmod.json` with notes (top-level keys starting with `_` are ignored by
  the Mod Loader, 2), `files/` (a commented Lua script, settings, and for an enemy a placeholder portrait), `README.md`,
  `.luarc.json` and `luals/hod_api.lua` (the autocomplete). `<name>` is the mod's `id`; the mod's, item's, package's and
  character's UUIDs are new. The kinds are based on the shipped examples: `script` (a plain behaviour mod), `item` (one
  armour item, `examples/silly_soma_item`: another kind means another `from`/`row`, 2.4), `enemy` (a Bat clone,
  `examples/mod_enemies`, 9.0a), `character` (a Simon-host character, 9.1: no art, weapon table or voice yet) and
  `level-feature` (`collision_shapes`, 10.5). The enemy's module name and slot are made from the new UUID; change them
  if the Mod Loader reports a clash.
- `pack` makes the `.hodmod`: `hodmod.json` and every file under `files/` (the manifest names each by its `files/...`
  path), the same bytes on every run. It reads the result as the Mod Loader reads a mod you add, checks every Lua script
  loads, refuses native code, runs the enemy-kit checks, and prints the `hod.*` names the engine lacks. A manifest
  with a `behaviour` block and no `builds` gets both wrexxial-v0.6.0 builds, untested. Files outside `files/` (the
  README, `luals/`) are not packed.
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
  (`nathan-module`, `cotm-enemy-modules`). No compiled mod code comes through an update, and the native-file rules
  (no `.dll`/`.exe`/`.o`/`.aot` carried or as an overlay target) hold as for every mod.

Keep every other UUID of the shipped manifest too (items, packages, characters): saves, item numbers, other mods'
`depends` and the player's settings for the mod (kept by `id`) stay valid. The update keeps the built-in's rules, its
place in the list and its on/off state. It is stored in the Mod Loader's own added-mods folder (`loader_data/hodmods`),
so a tools update never overwrites it; it is used while it is newer than the tools' own file, and a tools update that
ships the same or a newer version takes over again (the old update is then shown as not used). The mod's line reads
"built-in v7, update v8 added"; its right-click menu has **Remove the update**, which goes back to the shipped version.

Refused: the shipped `uuid` under another `id`, another `uuid` under a shipped `id`, an equal or lower `version`, and
any new built-in-only power (the message names it). A file copied over the shipped one in `tools/modloader/mods/` by
hand gets the same rules (a higher version is an update; anything else is listed as can't be on); Add is the supported
way. Tools developers: `tools/make_hodmods.py` writes the record with every built-in it builds; commit `shipped.json`
with the `.hodmod` (`modloader/test_builtin_update.py` checks they match).

Limit (0.6.1): the level editor and Enemy Maker still read a built-in's enemy kit, items and music from the shipped
file, so an update of `cotm-enemies` that changes its kit is seen only by the Mod Loader.

### 11.2 Dana's mods (no longer shipped, tools after 0.6.1)

The tools no longer ship the five mods ported from Dana's CVHDmods (`nathan`, `cotm-enemies`, `glyphs`, `shield-rod`,
`familiars`). Dana releases them herself (<https://github.com/DanaCrysalis/CVHDmods>); a player adds her file with
**Add**. The tools keep a fixed record of them (`hodlib/shippedmods.py` `FORMER`: each one's `id`, `uuid` and the
built-in-only powers of the last version the tools shipped). A file with one of those ids **and** its `uuid` keeps the
rules of the tools' own mods, any `version`, but never more powers than that record lists (the 11.1 list; the message
names the extra one). Another `uuid` under one of those ids is an ordinary added mod; Dana's `uuid` under another `id`
is refused. Keep every UUID (mod, items, packages, characters): saves, item numbers and settings stay valid.

A copy an older tools version left in `tools/modloader/mods/` is used the same way; the newest copy wins (the added
one on a tie). The mod's line reads "Dana's mod v10, added"; an added copy has **Delete**, a left-over one doesn't
(delete its file by hand). A version of Dana's that needs a new power needs a tools change (`FORMER`).

Tools developers: `tools/make_hodmods.py --only <id>` still builds them, into `tools/dana_mods/` (never packaged,
never in `shipped.json`), for pull requests to Dana's repository; it warns when the result exceeds `FORMER`.
`tools/make_package.py` refuses a package that holds one of them.

## 12. What a mod made outside the tools can and can't do

A mod a player (or an AI) makes and adds is a *user mod*. It **can**: change data in character modules
(`memory-patch`), change game files (`file-overlay` with carried files, `opd-append`, the table-edit recipes; new
files only through `table-row`/`def-clone` inside an official DLC package `dlc:NN/...`, or a package),
take files from the player's own dumps (`resources`, with the built-in converters' outputs only), bring
standalone packages, and seat a new player character on a built-in character host (9.1: its record, art and voice in a
package, its logic in behaviour scripts). It **can't**: change program code (`code-patch`), use any HoD proxy feature,
bring a player character's module or an `xex-clone`, have a character without a host, carry `dll/shot/` modules in a
package, or build native code. Those need to ship in the tools as a built-in mod, which is how the
CVHDmods ports run: Shield Rod, Familiars, the Glyphs, Nathan and the Catacombs enemies, by Dana
(Discord: danacrysalis), ported with permission (their manifests open with that credit, in `author` and the first
sentence of `summary`): their native parts are in the
HoD proxy and in modules the player's PC builds.

## 13. Examples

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

Zip it alone as `mace-chest.hodmod`. The hashes are Wrexxial v0.6.0's game data on the test machine; on that game the
loader lists it **compatible** (checked with `hodmod.check`).

### 13.2 Full (options, a memory write chosen by option, a carried file, three recipes; `resources` and `packages` are sections 8-9 and can't be combined with groups or overlays in one user mod)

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
 "builds": [{"name": "wrexxial-v0.6.0", "family": "wrexxial", "tested": false},
            {"name": "wrexxial-v0.6.0-no-title-update", "family": "wrexxial", "tested": false}],
 "groups": [
  {"id": "alucard-data", "when": "module:dllalucard.dll", "families": ["wrexxial"],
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
find on your own game (section 14 and `MARKUP_AND_BUILD.md` §14-§15).

## 14. Quirks and limitations

- **Hashes are per game copy.** `expect_sha256` is the sha256 of the player's file before the change; a player whose
  copy differs (another version, another mod above yours) gets "potential". Make each hash from a clean copy.
- **Paths are lower case.** Targets are stored lower case (Windows finds files in any case).
- **The stacking recipes are idempotent** (7.2); a carried whole file doesn't stack.
- **Text indexes must be the next free one** in their group, because the records that name them are fixed.
- **New tables go inside an official DLC package** you need (`dlc:NN/...`, `new: true`), above the official ranges,
  and need the proxy's redirects.
- **Package numbers above 63** would show another package's text, so `max_package` stops at 63. (Chapters the Mod
  Loader installs in packages 64-99 get their titles through its own text package `HoDTitles_NN`, a free number
  below 64; a mod's own package text gets no such help.)
- **Chapters 33-99 (proxy after 0.8.1; offline-tested, not tried in the game yet).** With the tools' HoD proxy
  (features `chapters` and `stage-list-99`) the Mod Loader installs a `.hodchapter` as chapter 33-99 and Select a Chapter
  holds up to 99 stages (`hodmods\stagelist.keep` next to the game grows it for a start from Steam or the exe too).
  The game's save has room for 32 chapters, so the proxy keeps the records of 33-99 in
  `hodmods\_chapters\<profile>\chapters.json` and their music picks in `hodmods\_chapters\music.json` (both beside the
  save, never in it); the game's own music menu stays at 1-32. **Single player only:** the online lobby and Create
  Team list 1-32, and the Mod Loader's Online panel and Start (with `netplay_enabled` in `harmonyrecomp.toml`) refuse
  while a chapter above 32 is installed. Never pick a chapter number in a mod: the loader assigns it.
- **Puppet Master in a level** (read from the game's code, the distance measured in the game 2026-12-10): his
  iron-maiden attack uses only iron maidens with "Boss uses it" on, and only while he is the stage's boss (the
  first in the boss list; a mini-boss copy gets none). A maiden must be within about 125 px of him (125 worked, 134
  and more did not; his dolls' points must be within 110 px of the maiden). With none in reach he stops attacking
  after his first iron-maiden try. The Level Editor's Check level warns about each case.
- **Online start "anyway" (tools after 0.8.1).** The Mod Loader's `POST /api/online/launch` (header `X-HoD-Loader: 1`)
  refuses by default when an installed chapter needs a game mod that is off on this PC; `{"anyway": true}` starts
  regardless, with a note naming what is missing. It is for tests of a mixed room; the page has no button for it.
- **The two builds' module addresses are fixed**: a `guest-module` rva is valid on every Wrexxial build; code writes
  are per build (`rva` by build name) or found by pattern.
- **Every resource recipe output must be claimed**; leaving one out is an error even if you don't need that file.
- **Settings of a glyph feature and its art recipe must agree** (the frame layout).
- **A group's `expect` is checked live**: if the game's bytes there differ (another mod, another build), the group is
  not written (`all_or_nothing` defaults to true).
- **Dojutsu is unsupported**: test on Wrexxial.
- **No mod works in a game started another way** (section 10): the game's files are never changed, and everything
  the proxy runs or serves needs a start from the Mod Loader or the level editor's Play.
- **No mod restricts online play.**
- **Stacked on another mod ("may not work")**: an overlay whose file another mod also changed is made on that mod's
  version and checked for structure only; the Mod Loader says so and marks it "may not work". Such stacks usually work
  (the recipes in `COMPOSING_KINDS`, e.g. `chest-items` and the icon recipes, compose by design and stay
  "compatible"). If one misbehaves, try it without the other mod.
- **Item icons**: `item-icon-art` and `rom-icon` take each sheet's own cells: item and sub 0-127, weapon 0-255, armor
  0-383 (the base armor sheet uses 0-251 and the weapon sheet 0-139, so new armour icons go in 252-383; proxy-free,
  Mod Loader after 0.8.1).
- **Notes from a large character mod (2026-12-06, `docs/research/GUNNER_FEEDBACK_1206.md`)**:
  - `hod.sound` in `stage_start` answers false: the stage's banks (yours too) load with the stage, so cues can't be
    warmed up there; play them from `frame` or an update.
  - `hod.set_state` during a hurt state (Simon 26-30) or death answers false with a proxy after 0.8.1 (0.8.1 took it
    and the game bounced it back in the same frame, leaving the player floating in the knock-back). Ask again after
    `state_exit`, or use `hurt_react` to replace the reaction.
  - `hod.net.send(p, value)`: value is an integer 0-65535 (it rides an 8-byte game message), at most 4 a second per
    player and mod. Pack small fields into it.
  - Remote copies (another machine's player on this one) get no `input` handler and `hod.strike` answers nil there:
    input and strikes belong to the owner's machine (online authority). Show their states with `display` (the state
    record) or `hod.net.send`.
  - `hod.strike{target = e}` looks for the target's nearest box that meets (x, y) grown by the strike's size; on a
    boss made of several boxes far from that point it finds none. Aim at a box from `hod.enemy_boxes(e)` (its centre)
    instead; boxes with `guard = true` take no damage.
  - Draws at the same depth have no fixed order between them (the game sorts by depth only): give layered HUD parts
    different depths, or tiles that don't overlap.
  - `hod.data` views (the `items` data file too) are read-only; `pairs(v)` walks them (arrays in order, objects in key
    order); a write raises.
  - A def-clone's start items (`item_0`-`item_3`) and `collection_N` feed the character's collection-scaled weapon ATK:
    clearing them lowers ATK even with full gear.
  - Which equipment row an item shows in comes from its soul type through the def's equipment-row mask (+0x2C, bit w
    for equipment word w; on Simon words 12 (RB) and 13 (Enchanted) are off): soul types 5, 9, 10, 13 and 14 go to word 12 (RB),
    types 3 (Enchanted), 4, 6, 7, 8, 11 and 12 to word 13, types 1 and 2 to word 8 (`docs/research/charhost/HOST_CARDS_RE.md` G-b;
    the type is the u16 at +0x0C of the soul's row). A row's header can be renamed with `menu_labels` meanwhile.
  - Player reads: `hod.get(p, ...)` has `atk`, `int`, `str`, `def` and `lck` (spec v0.55, proxy after 0.8.1),
    `mp_max` (v0.58), and `con` and `mnd` (v0.60: no `hod.modifier` stat for them); the status pages don't show `hod.modifier` changes by themselves: write the numbers you want shown with
    `hod.menu_value` (proxy after 0.8.1, spec v0.38).
- **`item_slots` row offsets start at 4.** A row's `check` / `fill` / `set` offsets run 4 .. size + 3 (a WEPN row: 4 to
  153): the table-row layout's +0..+3 is the row before's last word ("+0x00-0x03 belongs to the row before"), and
  size .. size + 3 is this row's own last word (`ITEM_SLOTS_SPEC.md` §5).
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
  package's mount, as a package sound bank is); `hodproxy.log` names the package, and a file in two packages is not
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
- **Online over Steam and several copies.** Rooms hold up to six players, local guests (another copy on the same PC)
  included, and every copy runs every mod's scripts for its own player: test a mod online with Start Instance 2-6
  and one room (`docs/research/LOCAL_COOP.md` section 5). Testers can add fake lag, jitter, loss and outages per link
  with `HOD_TUNNEL_NETEM` (and a Steam-free test room with `HOD_FAKE_STEAM`); both are off unless set, never for
  players. A mod must not depend on which copy's window is in front, on packet timing, or on the host staying: when the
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
| `made for a newer Mod Loader (format N...)` / `not a supported .hodmod (format N)` | `format_version` must be 1 |
| `id: lower-case letters, digits and -` | `^[a-z0-9][a-z0-9-]{0,39}$` |
| `needs: the list of Mod Loader functions...` | `needs` is a non-empty list of capability names |
| `needs <x>, which this Mod Loader does not have: update the tools` | a misspelt or newer capability |
| `<x>: uses <cap> without naming it in needs` | add that capability to `needs` |
| `needs resources, but has no resources block` (or packages) | remove it from `needs`, or add the block |
| `<field>: text of at most N characters` | too long, or a control character (no newlines in any text field) |
| `<field>: not a number from A to B` | out of range, or not an int / `"0x.."` (a lower-case `0x` prefix) |
| `online is same-set, local-only or safe` | the three values |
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
| `patch holds native code: <name>` | remove the `.aot`, `.o`, `.dll` or `.exe` entry (the loader never installs native code from a mod) |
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
| `changes <tag>, as <mod> does` / `needs the patch <id> on too` / `can't be on together with <id>` (Install, Start) | `touches`, `requires`, `conflicts` (2) |
| `needs the mod <name> on too` / `needs version N or later of <mod> (version M is here)` / `can't be on together with <mod>` (Install, Start) | `depends`, `conflicts_with` (2.3) |
| `uuid is not a UUID (...)` / `item <x> uuid is not a UUID` / `depends[N] uuid is not a UUID` | a canonical UUID, `identity.py --mint` (2.3) |
| `item <x>: no uuid (a mod with a uuid gives each of its items and packages one...)` / `package <x>: no uuid` | add a `uuid` to that entry (2.3) |
| `the mod: <a> and <b> have one uuid` | the mod, its items and packages each need their own UUID |
| `mod <id> has no uuid: a .hodmod without a "uuid" no longer loads ...` | add `"uuid"`: `identity.py --migrate <file>` prints the one the old rules gave the mod (keeps its identity, and the ones for its items and packages), `identity.py --mint` makes a new one (2.3) |
| `<where>: a mod with a uuid names items by uuid ({"item": "<item uuid>"}), not by id` | replace item ids with UUIDs (2.3) |
| `<where>: a reference to another mod's item names its kind (...)` | add `kind` (and `tested` in a recipe) |
| `depends[N]: the mod's own uuid` / `... is named twice` / `depends and conflicts_with both name <x>` | fix the list (2.3) |
| `<mod> can't be added: its id <id> is the id of <other mod>, a different mod ...` (Add) | another mod uses that id: give the new one another `id` (2.3) |
| `<mod> is another version of <mod>, which is added under the id <id> ...` (Add) | one UUID, two ids: remove the added one first, or keep the id |
| `it is another version of <mod> (one uuid, another id ...)` (listed as broken) | two mod files with one UUID: remove one |
| status **incompatible**: the HoD proxy lacks redirects/the hub (`hodmods`) | update the tools (the proxy ships with them from 0.5.0) |
| status **potential** (`check`) | your hashes don't match the player's files: expected for other game versions |
| `put it above <mod> in the list` (`check`) | a carried whole file must be applied before mods that edit the same file |
