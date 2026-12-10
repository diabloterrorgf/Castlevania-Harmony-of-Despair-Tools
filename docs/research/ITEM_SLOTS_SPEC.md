# Item slots: added items of every kind without fixed indexes (spec)

Status: spec v2.2 (2026-11-29), written before the code; built as written, with the changes the build found
(the block is `item_slots`; a foreign reference names its kind; a row's offsets are 4 .. size + 3: §5). v2.2: items,
references and the registry are keyed by item UUID (`UUID_IDENTITY_DESIGN.md` §9.1, piece C1: §5, §6); item ids are
display text and game-file names only.
**Game-tested 2026-11-29** (Wrexxial v0.6.0, `bh_proof.py setup 12`): with Refectio and Arma Custos given glyphs 12
and 13 by the registry, the compiled features, the Lua proofs and the WASM Refectio all cast from slot 8 (item
0x819 / 0x81A) and heal 64.1 HP over 20 ticks (71.0 with the test mod's +10 INT) or buff STR +10.0 for 60 s. v1 covered glyphs and spells and had one Sonnet review (4
MAJOR, all taken in here); v2 widens it to every item kind (user, same evening: "this should be for everything: Soma
souls, weapons, armor, etc." and "modders shouldn't care about finding the right hardcoded slot").

## 1. Today

- Every added item has an index its mod fixes by hand: the glyphs mod's Refectio 8 / Arma Custos 9 (a NEW
  `dlc:01/data/item/glyphset_dlc01.dat`, `first: 8`), Shield Rod's weapon 0xA0 (`weaponset_dlc02.dat`), Nathan's whip
  0x91-0x92 and cards = souls 90-110 (Simon's package folder), his Tackle = Martial Art 11 (base append).
  (Before this spec. Since S8, 2026-11-30, Nathan's cards are `item_slots` items at fixed indexes: §6, §10c.)
- The numbers feed chests (`[type, index, weight]`), the features' settings (`glyph_index`, `rod_item`, ...), behaviour
  rows and the mod's own text indexes. Two mods that pick the same number, or that both make the same new table
  file, collide; a modder has to know which numbers are free.

## 2. How Nathan's DSS cards are indexed (finding)

- Fixed: 21 soul rows at global souls 90-110 (`soulset_dlc15.dat` made in Simon's folder, `first 90`), weapon rows
  0x91/0x92, Martial Art 11; their text ids are full ids `(bank x 4) << 24 | group << 16 | index` with the bank filled
  by the loader (`text_ids`). Every number is Dana's (`NATHAN_PORT.md` D2-D4, D13).
- Worked out per start: only `nathan-dss`'s `pair_text_first`, from the NUMBER of the package Nathan was installed as
  (`hodmod.nathan_dss_computed`, `Mods.hub_computed`, `COMPUTED_SETTINGS`). So "a setting the loader computes from
  where the content landed" exists; handing out indexes does not. This spec adds it; Nathan's and Shield Rod's
  numbers move onto it later (§10), until then the framework steps around them.

## 3. The game's item tables (checked in the game files, 2026-11-29)

Every item table is `magic, version, count, first` (16 bytes), the rows, then one u32 (the loader's rows are
written in this same layout, as the table-row recipe does). A DLC package's `<set>_dlcNN.dat` holds the rows from
global index `first` on (explicit: Refectio at 8 in package 01, Shield Rod at 0xA0 in 02 with a gap below it, both
worked in the game). Offsets below are from a row's start in that layout.

| Kind | Type | Set | Size | Item id | Indexes | Official | Text (name, desc) | Groups | Mask |
|---|---|---|---|---|---|---|---|---|---|
| weapon | 3 | weaponset WEPN v3 | 150 | 0x33+i | 0-499 | 0-144 | +0x3C, +0x40 | 0, 1 | +0x38 u32 |
| armor | 4 | guardset GURD | 78 | 0x227+i | 0-999 | 0-249 | +0x04, +0x08 | 2, 3 | +0x14 u32 |
| subweapon | 5 | subweaponset SWPN v3 | 70 | 0x60F+i | 0-99 | 0-19 | +0x26, +0x2A | 13, 14 | +0x22 u32 |
| soul | 6 | soulset SOUL | 60 | 0x673+i | 0-199 | 0-89 | +0x04, +0x08 | 13, 14 | +0x0C u32 |
| darkmagic | 7 | darkmagicset DKMG | 62 | 0x73B+i | 0-9 | 0-4 | +0x04, +0x08 | 13, 14 | +0x2E u32 |
| spell | 8 | learningset LERN | 58 | 0x745+i | 0-199 | 0-25 | +0x04, +0x08 | 13, 14 | +0x2E u32 |
| glyph | 9 | glyphset GLYP | 62 | 0x80D+i | 0-99 | 0-7 | +0x04, +0x08 | 13, 14 | +0x2E u32 |
| spirit | 10 | spiritset SPRT | 62 | 0x871+i | 0-49 | 0-2 | +0x04, +0x08 | 13, 14 | +0x2E u32 |
| beast | 11 | beast4set BST4 | 62 | 0x8A3+i | 0-9 | 0-4 | +0x04, +0x08 | 13, 14 | +0x2E u32 |
| consumable | 13 | useset USEI | 58 | 0x911+i | 0-4999 | 0-63 | +0x04, +0x08 | 4, 5 | none |
| special | 14 | specialset SPCL | 54 | 0x1C99+i | 0-1009 | 0-11 | +0x04, +0x08 | 13, 14 | ? |
| martial | 12 | martialartsset MART (base only, §10d) | 60 | 0x8AD+i | 0-99 | 0-10 | +0x04, +0x08 (base text) | 13, 14 | +0x2C u32 |

- The text fields were matched against each package's banks (every official DLC row's index names its item in its own
  package's group); a DLC row's text index is relative to its own package (the bank and the group come from the row's
  package and its kind). The loader writes the text into the table's host package's banks and the relative index.
- Masks: glyph 0x20 (Shanoa), spell 0x40 (Charlotte), weapon/soul/martial from the Shield Rod and Nathan ports; the
  others from the files only. "?": not known; a placeholder of such a kind keeps its source's mask.
- Subweapon +0x22 (2026-12-04): the game's character check `sub_823C98B0` reads the SWPN record's u32 at +30
  (`lwz`, row +0x22; not 4-aligned, read as one word) and tests `1 << (character - 1)`, as for the weapon (+52),
  armour (+16) and soul (+8) records; it is the only reader of that field. The game's rows hold 0x21C, 0x1C and
  0x4, DLC 16's 0x400; Nathan's mod already sets it with `table-bits` (offset 34).
- No official DLC has a darkmagic, spirit or beast table: the game reading one is unproven ("untested" kinds; the
  loader handles them the same way and the mod list says "not yet tried in the game" for a mod that adds one).
- Martial arts (type 12): the game reads them from the base table only (Nathan's Tackle is a base append): the kind
  `martial` is appended there by the loader's step (§10d). Weapon skills: not in this spec (§10).
- Chest entries use the type as their category (`[9, index, weight]` for a glyph).

## 4. The idea

A mod no longer writes a table, an index or an item id. It **names** its items in an `item_slots` block (the manifest's
`items` key is another one's: the editor's pickers for a package's items). At each start
the Mod Loader:
1. gives every named item of the mods that are on an index, stable from start to start (§6);
2. makes the tables and their text itself, after the last mod's files (§7);
3. puts the numbers wherever the mod refers to an item by name: recipe params (chests, drops, def fields), feature
   settings, behaviour rows, and a data file for behaviour scripts (§8).

The HoD proxy needs no change: it reads numbers from settings and data files as today.

## 5. The manifest

New capability `item-slots` (in `needs`). Block (at most 64 items a mod):

```json
"item_slots": [
  {"id": "refectio", "kind": "glyph", "tested_index": 8,
   "from": "dlc:07/data/item/glyphset_dlc07.dat", "from_sha256": "...", "row": 0,
   "check": [[46, "u32", 32], [56, "u16", 111]],
   "set": [[32, "u16", 65476], [34, "u16", 65386], [40, "u16", 40], [60, "u16", 4]],
   "text": {"en": ["Refectio", "Slowly restores HP over\n20 seconds."], "de": ["...", "..."]}}
]
```

- `uuid`: the item's identity, what every key and reference uses (`UUID_IDENTITY_DESIGN.md` §2-§3); required in a
  mod that has a top-level `uuid`. A mod without one (made before UUIDs) is migrated: its items get
  v5(mod uuid, `item/<kind>/<id>`), frozen in the Mod Loader's catalog (legacy, the next release only: D5).
- `id`: the item's name in the mod (.hodmod id rule; display and messages only, never a key); `kind`: a §3 kind.
- The row: row `row` of the game table `from` (a base `data/player/<set>.dat` or a `dlc:NN/...` table of that kind,
  pinned by `from_sha256`; its rows below `count`), `check`ed, `fill`ed and `set` as a table-row recipe row. Or
  `"blank": true` (a row of zeros, then `set`). Offsets run 4 .. size + 3: the table-row layout's +0..+3 is the record
  before's last word, and size .. size + 3 is this record's own last word (most kinds' rarity / chest weight: the CotM
  and Familiars ports found it). The loader writes the game's record (the row from +4 and that word). The loader owns
  the kind's text fields: a `set` on them is refused (a `fill` over them is fine: the text is written after).
- `text`: `{lang: [name, description]}` for de, en, es, fr, it, ja; `en` required, a language left out takes `en`. Or
  `{"game": [group, index]}` in place of a string: the game's own base string (as text-add's).
- `tested_index`: the index the mod was made and tested with: its overlays' sha256 are of files made with it (§9),
  and it is the index the item gets when free (§6).
- `package` (optional, 1-99, not for a base-only kind): the official DLC package its table must go in, for an item
  with files of its own the game looks up in the package of its row (a weapon's sprite: Shield Rod, `"package": 2`,
  in-game test 2026-11-23). Its segment goes there or nowhere: that package must qualify as a host (§7), else the mod
  can't be on; items of one segment naming two packages keep their mods off. Items without it share the segment's.

**References.** Wherever a mod writes a number in a recipe's `params`, a feature's `settings` or a behaviour row, it
may write `{"item": "<item uuid>"}` (its own item) or `{"item": "<item uuid>", "name": ..., "kind": ..., "tested": n}`
(another mod's, which must be on: the Mod Loader's catalog, not the reference, says which mod owns it; `name`: what the
author saw, for messages only; `tested`: the index it was tested with, required in recipe params), with `"as"`:
`"index"` (default), `"id"` (the global item id, base + index) or `"ref"` (the stage/chest form `type << 16 | index`).
Behaviour rows take `{"item": ..., "default": "refuse" | "native"}` in place of `kind`/`index` (the row's cast kind:
weapon 1, subweapon 2, soul 3, darkmagic 4, spell 5, glyph 6, spirit 7, beast 8; consumable/special/armor have none).
A reference to an item that doesn't exist, or to a mod that is off, makes the mod incompatible with that reason.
**Legacy (D5, the next release only):** a mod without `uuid` may still write `{"item": "<id>"}` (its own) or
`{"item": "<mod id>/<id>", "kind", "tested"}` (another mod's); they are turned into the items' UUIDs when the mod is
read (the own item's UUID; another mod's: the item of this start with that mod id and item id). A mod with a `uuid`
names items by UUID only.

## 6. Indexes per start (the registry)

- `<loader data>/item_slots.json` v2: `{"version": 2, "<kind>": {"<item uuid>": index}}`. A v1 file
  (`{"version": 1, "<kind>": {"<mod id>/<item id>": index}}`, before UUIDs) is migrated when read: each key becomes the
  stored UUID of that item when a mod in the loader with that id has it (the same value for the built-ins, by
  construction), else the catalog's item with that old name (`legacy_id`), else v5(v5(NS_HOD, `hodmod/<mod id>/`),
  `item/<kind>/<item id>`) (the author unknown); it keeps its
  index, and the file is written as v2 at the next start (legacy, D5). A v2 entry whose UUID is not one is dropped.
- **Taken** (never given): every official index of the kind (§3, installed or not, so installing an official package
  later never moves a mod's item), every index of another table of the kind the game has (official DLC tables, any
  installed package's `<set>_dlcNN.dat`), and every table an enabled mod still makes itself (a table-row recipe in
  its overlays; Shield Rod's 0xA0 until its version 5).
- **Assignment,** in the loader's mod order, then each mod's item order: a registered item keeps its index unless
  that index is now taken (a package installed later): then it moves, with a note on the mod. A new item takes its
  `tested_index` when free (not taken, not registered, within the kind's range), else the lowest free index above
  every taken one. The registry starts seeded with Refectio (`b13f8b09-daa8-535d-96e0-7649388a674e`) at glyph 8 and
  Arma Custos (`c58f9173-ee07-5a2e-a167-3384b99ca4fb`) at 9 (the glyphs mod's earlier fixed indexes; their stored
  UUIDs), so saves made with it keep their glyphs whatever the mod order. A seed never displaces an entry: a registry
  that already numbers them elsewhere (a test setup at 12/13) keeps that.
- **max_index** (2026-12-02, Dana's request 5): an item may name `"max_index": N` (its `tested_index` .. the
  kind's last index) when game code takes it only up to N (Shanoa's weapon gate, `WEAPON_INDEX_CAPS.md`). Such items
  are numbered first, every mod's, before any item without one; an entry above N moves (with a note); a new one
  takes its `tested_index` when free (even under a taken index: a table of its own), else the lowest free index
  from above every taken one up to N, else any free one up to N, else a dead entry up to N; none: the mod's error.
- **Legacy pins:** the numbers the tools' own mods still fix by hand in their own tables (Nathan's whip rows,
  weapons 0x91-0x92, and his Tackle, martial art 11; the CotM enemies' souls 116-118 and Lightning Orb, spell 26)
  are pinned registry entries, one UUID each: v5(the mod's uuid, `pin/<kind>/<index>`),
  listed in the file's `"pins"` (written for the record from `itemslots.PINS`, never read back). They are always taken
  (on or off) and never move; a mod moved onto item slots drops its pins.
- **Fixed items** (S8, 2026-11-30): built-in `item_slots` items whose index never moves, `itemslots.FIXED` by item
  UUID: Nathan's 20 cards at souls 90-110 but 101. They are ordinary items of their mod (references by UUID, table
  and text by the step), but always at that index: registered there (an entry of another item there gives way and
  that item moves), never refused for a table already there (his own old package's, until the new one replaces it at
  the start), and taken for every other item whether the mod is on or not. Only their mod may use those UUIDs, at
  their own kind and index (else the mod can't be on). Why fixed, not per start: his compiled module and the proxy's
  nathan-dss compare these item ids (`tools/nathanmodule/src/nathan_dss_state.h:11`, `nathan_dss_guest.h:131`), and
  the settings name only the first of each run (Mercury, Salamander + 9, Venus + 8), so the save remap (C2) can't move
  them. **Reserved** (`itemslots.RESERVED`): soul 101, Dana's retired Card Swap row inside that run, is never given
  to any item; the step writes a placeholder there, so his cards stay one table.
- Entries are never dropped (a save may hold the item); only a full kind reuses the entries of items whose mod is
  no longer in the loader, lowest index first. Which mod owns an item is the catalog's `owner`
  (`loader_data/identity.json`, `UUID_IDENTITY_DESIGN.md` §4), never a part of the key; an item the catalog doesn't
  know counts as one of a mod no longer in the loader.
- Scans (the page's list, previews) compute the same assignment without writing; the start (`before_start`) and
  `apply` write the registry (atomic replace). Numbers are per PC: in an online room the same item id may be another
  item on another PC (the netcode doesn't need the same mods; accepted).

## 7. The tables and text the loader makes

- **Segments:** the indexes of a kind in use this start, from the lowest to the highest, minus nothing: an index in
  between that no item of this start holds (the slot of a mod that is off or incompatible) is a **placeholder** row
  (a copy of the segment's first real row, mask 0 where the kind's mask is known, text "Unused slot" / "A mod that
  added this is off."). A run that would cross a taken index is split there: each segment is its own table.
- **Hosts:** each segment goes in an installed official package that has no table of that kind (in the game or made
  by a mod), has all six text banks with the kind's groups, and a `data/item` folder unless the proxy adds new
  folders (`NEW_FOLDERS_MARK`); the lowest number first, the same host for the same kind's next start while it
  qualifies. No host: the mods with items in that segment are incompatible ("no official DLC package can hold the
  added soul: install ...").
- **Text:** the host's banks, at the next free indexes of the kind's two groups (a shorter group of the pair is padded
  with empty strings first, so a name and its description share one index as every official row's do). Strings of
  several kinds in one host's groups go in one run (in §3's order).
- The table is built by the loader (not the table-row recipe, whose 32-row cap a segment may pass).
- These files are the loader's own step "Item slots", committed to the Stack AFTER the last mod: a mod's own text-add
  on a host bank keeps its fixed indexes, and items of mods that ended up off or incompatible are placeholders.
  A mod that makes a file of the step (an old-style table in a host) stops the start with both names.
- **Before the checks** the scan gives each mod with items the step's conditions (a host for each of its segments,
  the proxy's redirects): a mod with only an `item_slots` block has no overlays that would trip those checks.

## 8. Where the numbers go

- **Loading a mod:** `Patch` checks params, settings and rows with each reference replaced by its probe (the own
  item's `tested_index`, or a foreign reference's `tested`), and keeps the raw form.
- **Recipe params:** `check(slots=)` resolves the raw params and parses them again (any JSON position).
- **Feature settings:** resolved into `plan["settings"]` (`{feature id: settings}`), which `Mods.hub_settings` uses;
  `HUB_SETTINGS` ranges are checked on the resolved numbers (an old-style mod with a plain 8 still works).
- **Behaviour mods:** rows resolve to `(cast kind, index, native)` (then `row_clashes`); a block with
  `"items": {"<local name>": ref}` gets a data file `items` (`{"<name>": {"kind": "glyph", "type": 9, "index": 8,
  "id": 2069, "cast": 6, "uuid": "b13f8b09-..."}}`: `uuid` the item's) and its `data items` line; a mod may not carry
  its own data file named `items`. The local names are the script's own variable names, not identities. An `items` entry may also be one of the game's
  own items, `{"official": <index>, "kind": "<kind>"}` (BEHAVIOUR_API_SPEC.md v0.41 addendum: `uuid` null).

## 9. Pins (compatible / potential)

An overlay whose params hold references is made with the tested indexes first when this start's differ (its sha256
must match: the chain is the one tested), then with this start's (the file served); the same indexes: made once. Its
status stays "compatible" when the first run matches.

## 10. Not in this spec, next

- Shield Rod: done (version 5, 2026-12-01): an item_slots weapon item, tested 0xA0, `"package": 2`; its former
  pin is taken over (`_take_over_pin`), `rod_item` / `rod_weapon` by reference. Nathan:
  his cards are done (S8, fixed items, §10c); his whip rows and Tackle are pinned (§10c).
- Martial arts: done as the base-only kind `martial` (§10d). Weapon skills (`weaponskillset`, DLC 15 has one): not
  looked at.
- The editor's item pickers (`hodlib/items.catalog`) number DLC rows in package order, not by `first`: it should read
  `first`, and list the items of the loader's last start.
- The game reading a darkmagic, spirit or beast DLC table, a special-item mask, and a spell in a host package:
  open facts for the first mod of those kinds.

## 10a. Saves (facts, for the mod save data work)

- The game's save (`savedata.dat`, 0x3B00 bytes) holds item ids only: one inventory byte per item id at +0x3E8 (ids
  below 0x208B, copies in the high nibble), equipped slots as u32 ids. Every kind's range in §3 lies inside that
  (special ends at 0x208A), so every number the loader gives has its save byte: they fit.
- A save knows no mod or item name: an item's identity in it is the number this PC's registry gave. The registry
  keeps numbers stable on one PC; another PC or a reinstall may number the same item otherwise. The mod save data
  design (`behaviour_api/MOD_SAVE_DATA_DESIGN.md`) can keep a per-save copy of the registry's map, so the loader can
  find a save made with other numbers and remap its inventory bytes and equipped ids (not done here).

## 10b. The Level Editor (built 2026-11-30 as UUID piece C5: `tools/hodlib/levelrefs.py`)

**Done:** pickers list the on mods' slot items (`levelrefs.picker_items`, marked with their UUID and mod), keyed by
UUID not `<mod id>/<item id>` (names are display only); projects carry the map `item_slots: {"<item uuid>": {"kind",
"index", "name", "mod"}}`, made again at each save by the editor's server; open, Play, Install and Export rewrite moved
words (`levelrefs.prepare`); `.hodchapter` manifests carry the map and the items' mods join the needs; `items.catalog`
numbers a DLC table from its `first`. **Not done** (Mod Loader, `modloader.py`): rewriting an installed chapter's set
files when this PC's numbers differ, and refusing a chapter whose item's mod is off by the map (today: by
`needs_hodmods`, which the build fills from the map).

Levels place items by number today: chest entries, setItem pickups, the item word of a few gimmicks and custom
enemies' drops (`items.gimmick_items`, `enemy_items`) are `type << 16 | index` in the project's hex params. The
editor's pickers list the game's items (`items.catalog`) and game mods' declared ones (`items.mod_items` from a
manifest's `items` key); a level that gives a mod's item needs that mod (`build_package.needed_game_mods`).
- **Pickers:** `items.mod_items` also lists each `item_slots` item of the mods that are on, named and marked with its
  key (`<mod id>/<item id>`), at the number the loader's registry gives it now (a new item: the number a scan would
  give, without writing the registry).
- **Projects:** the params keep numbers (no format change for the rest), plus a map `item_slots: {key: {"kind",
  "index"}}` of the slot items the level uses, as numbered when it was saved. On open, Play and export the editor
  compares the map with the registry and rewrites the words of an item whose number moved (old `type << 16 | index`
  -> new), then the map.
- **Packages (.hodchapter):** carry the same map; the Mod Loader rewrites the package's set files on this PC when its
  numbers differ (at install, and again at a start after a number moved), and the level needs the items' mods (their
  keys' mod ids join `needed_game_mods`). An item whose mod is off is refused the way a missing needed mod is.
- **Catalog numbering:** `items.catalog` numbers DLC rows in package order; it should use each table's `first`.

## 10c. Nathan and a second new-character mod (review, 2026-11-29)

**Built (character slots S8, 2026-11-30):**
- **His cards are `item_slots` items** (`nathan.hodmod` v5): 20 blank soul rows named by UUID
  (`make_hodmods.BUILTIN_UUIDS`, `item/soul/<card>`), at fixed indexes 90-110 but 101 (§6 Fixed items), their table and
  text made by the loader's step (in an installed official package with no soul table: Simon's DLC 15, which Nathan
  needs, has none). Each record is checked at build time against the one his package's `soulset_dlc17.dat` had (the
  text fields aside). His drops and Hard chests name them by reference, and so do nathan-dss's `mercury_item`,
  `salamander_item` and `venus_item` (`"as": "id"`). His package keeps its text bank as it was, so the pair texts
  (`pair_text_first`, group 14 from index 20) don't move; the card strings there are no longer read.
- **His whip rows stay in his package** (weapons 0x91-0x92, pinned). Decision (S8, Opus, user away): the step would
  need an installed official package with no weapon table, and Simon's DLC, the one Nathan needs, has one
  (`weaponset_dlc15.dat`): moving them would make Nathan need a second official DLC. They move when a mod's own
  package can host its own items (a follow-up for this spec). `whip_item`/`whip_weapon` stay plain numbers.
- **The def-clone in his package** (starting whip, Card Swap, his ten card slots) still writes the card ids as numbers:
  package recipes take no item references, and the ids are fixed (checked at build time).
- **His Tackle stays his own base append** at martial art 11 / base text 166, now a pin of the `martial` kind (§10d),
  so no `martial` item ever gets 11.
- **Before his numbers can move per start:** his module must get the card and whip ids from settings or from its build
  (it is compiled on the player's PC, so the nathan-module recipe could pass them), and the 10 Attribute and 9 Action
  cards must stay runs (or the settings become lists: the proxy session's).

Before S8 (2026-11-29; nothing changed then):

Asked: could another new-character mod collide with Nathan's? Today it can't even be on beside him, and several of
his numbers are fixed:

| Claim | Nathan's | Fixed or computed | A second character mod |
|---|---|---|---|
| Character id | 12: def +0x04, the module's patched id function (`li r3,12`), nathan-dss `character_id`, card-icon `character` | fixed | must pick another id by hand (the save holds ids 1-16; the official ones seen go up to 11) |
| Permission bit | 0x800 (from the id) in guardset/subweaponset rows | fixed | follows its id |
| Player module | `dlltest12.dll`, image base 0x836C0000, one player module per start (`enemyproxy.py` refuses a second) | fixed tool constants | **can't be on with Nathan at all** |
| Package | 17 when built, renamed at install | computed | fine |
| Souls 90-110, weapons 0x91-0x92, Tackle = Martial Art 11, base text 166 | Dana's | fixed | souls and weapons: item slots step around them (`LEGACY`); a martial art or base text at 11 / 166 collides (text-add refuses it loudly) |
| Card item ids (nathan-dss settings) | 0x6CD.. | fixed | follows the souls |
| Files | `opd/player/nathan/`, `VX_NATHN`, menu `*11.dds` (character index), `nathan-dss.dat` | fixed names | collide only on the same names; the menu files follow the id |
| Proxy hooks | keyed on the player vtable 0x836C28E8 (from the module base) and character 12 | fixed | another module base gives other keys |
| card-icon | at most two characters (Alucard 2, Nathan 12) | fixed | a third card character is refused with a reason |

What would have to change (a later piece, not built here; the player module and the proxy are other sessions' areas):
1. **Character slots** in the same registry: kind `character`, ids **12-15** (id 16 is taken by the base game's Axe
   Armor: hidden from the select list, refused by the equipment readers; `CHARACTER_SLOTS_DESIGN.md` §2), handed out
   per start by character UUID, not stable per PC (§3 there, decision CS-1; built as `hodlib/charseats.py`); a
   computed setting puts the id in the def-clone (+0x04, the permission bit, the menu file names), the module's id
   function patch, nathan-dss's `character_id` and card-icon's `character`.
2. **More than one player module:** per-character module name, image base and library (`playermodule.py`
   constants, `enemyproxy.py`'s one-module rule, the proxy's module list); the vtable key follows the base.
3. **Nathan's souls and whip onto `item_slots`** (`{"item": ..., "as": "id"}` in nathan-dss's item settings, the
   soul text ids written by the loader's step) and leave `LEGACY`.
4. **Martial arts as a kind:** a base-table append whose order the loader fixes (Nathan's Tackle and the next
   character's art), with its base text by the loader too.

## 10d. Martial arts: the base-only kind (S8, 2026-11-30)

**RE (the game's code, 2026-11-30; notes in the coordinator's notes folder, `martial_art_re_2026-11-30.md`):**
- `sub_8246E8E8(i)` returns row `i` of the base `martialartsset.dat` when `i` is below the file header's count, else 0
  (every caller handles 0); the loops that size themselves use 0x8AD + that count. The base file is loaded by
  `sub_823C76A0`. **[code]**
- `martialartsset_dlcNN.dat` is loaded into the DLC list, but the getter never reads it (so a DLC table is never
  seen, as Dana found); `martialartsset_dlcNN_base.dat` would replace the whole base table (the highest package
  wins): not used, untested. **[code]**
- Item ids 0x8AD-0x910 are type 12 (the id decoder's table at 0x821D4878), so indexes 0-99; 0x911 is the first
  consumable. **[code]**
- `sub_823E42B0` and `sub_823ED898` walk ids 2221-2320 and stop after 5 arts the save marks and the current
  character's mask (+0x2C) allows: a character's Martial Arts list shows at most 5 (a 6th is skipped, no overflow).
  Nothing else caps the count (no 11, 16 or 64 limit, no bitmask). **[code]** (what the list is: **[inferred]**)
- Saves: one inventory byte per item id at +0x3E8, as every item. Text: `(pkg << 22) | (13 << 16) | u16 index`, so a
  16-bit index in the base skill group 13 (14 for the description: **[inferred]**); no group-size check. **[code]**

**The kind** (`itemslots.KINDS["martial"]`, `base_only`): official 0-10, indexes 11-99, mask +0x2C, text +0x04/+0x08 in
the base banks' groups 13/14, no behaviour cast kind. An item is written like any other (`from` the base table, or
blank), but its segment's host is the base game (`itemslots.BASE`): the step appends to `data/player/martialartsset.dat`
as the mods left it (its rows kept, placeholders for indexes up to the run that no item of this start holds, the count
raised) and puts the text at the end of the base banks' groups 13/14 (the shorter one padded). One run only: a second
run (split by another mod's fixed row) can't be appended, so its mod can't be on; a mod that appends rows of its own
past the run stops the step. Nathan's Tackle (11, text 166) is a pin, so a `martial` item gets 12 and up.
`itemslots.composes(target)` names the step's files that are built on the mods' versions (this table and every text
bank): the step's overlay records mark them not new.
- **Done (S8, after review): `tools/modloader/hodmods.py`** item_step's check that
  no mod made one of the step's files itself skips every `itemslots.composes` target (the text banks and this table),
  so a `martial` item with Nathan on (his Tackle overlay changes the same table) is not refused as a clash.
- **Owed game checks:** a character with more than 5 usable arts (what the list shows); an art the step appends after
  the Tackle (12), with its text, in the menu and in use.

## 11. Changes

- `tools/hodlib/itemslots.py` (new): kinds, block parse, references, registry, assignment, segments, hosts, tables,
  text. v2.2 (C1): keys, references and the registry by item UUID; v1 migration; seed and pins by UUID.
- `tools/hodlib/hodmod.py`: `item_slots` block and `item-slots` capability; `check(..., slots=)` resolves references in
  overlays (§9), features (`plan["settings"]`) and behaviour rows/data.
- `tools/hodlib/behaviourmod.py`: rows by item, the `items` map, the generated data file.
- `tools/modloader/hodmods.py`: assignment before the checks in `scan`, the "Item slots" Stack step after them, the
  registry written at start, `hub_settings` from `plan["settings"]`, behaviour rows/data from the plan.
- `tools/make_hodmods.py`: the glyphs mod's next version (item_slots block, chests and settings by reference; no table,
  text or `first`).
- `tools/hodproxy/behaviour/proof/*`: read `hod.data("items")`; `tools/hodproxy/tests/harness/bh_proof.py` writes their
  `items.json` from the glyphs mod's start.
- Tests: `tools/modloader/test_itemslots.py`; the existing suites kept passing.
- S8 (2026-11-30): `itemslots.FIXED`/`FIXED_IDS`/`RESERVED` (Nathan's cards), the `martial` kind (`base_only`,
  `BASE`, `composes`), Nathan's whip rows and Tackle in `PINS`; `make_hodmods.py` `nathan_items` (nathan.hodmod v5);
  tests `test_fixed`, `test_martial`.
- 2026-12-02 (Dana's request 5): `max_index` (`itemslots.parse_block`, `assign`), test `test_max_index`.
