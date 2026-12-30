# Chest drop pools

_The files this text names that aren't in the release package are the tools' own notes and code: you don't need them to make a mod._

How a treasure chest's two "pools" (the `treasureBox` gimmick's words 2 and 3) work, and why the level editor's
"level pools" are an editor feature rather than a game file. Read from the TU2 main image's recompiled code and the
game's data files (2026-11-11). Tags: **[code]** seen in the game code, **[data]** seen in the files,
**[inferred]** concluded from both.

## 1. There is no pool file

A pool is a number in each item's own record. Seven item sets carry one, an s16 pool number followed by an s16 flag
at these offsets **[code, `sub_823A9CD0`]**:

| Set (`data/player/<set>.dat`) | Record size | Pool / flag | Item type in the editor |
|---|---|---|---|
| weaponset | 150 | +0x00 / +0x02 | 3 |
| guardset | 78 | +0x08 / +0x0A | 4 |
| subweaponset | 70 | +0x3C / +0x3E | 5 |
| soulset | 60 | +0x36 / +0x38 | 6 |
| darkmagicset | 62 | +0x34 / +0x36 | 7 |
| martialartsset | 60 | +0x32 / +0x34 | 12 |
| useset | 58 | +0x08 / +0x0A | 13 |

An item is in pool N when its pool number is N and its flag is not 0 (the shipped flags are 0 or 1) **[data]**.
Spells, glyphs, spirits, beasts, special items and money are never in a pool **[code]**.

Pools in the base game and the official DLC **[data]**:
- 0-10: equipment tiers of about 20-29 weapons and armour each.
- 30-34: food. 39: Water of Life. 40: potions, Mind Ups, Mana Prism.
- 101-110, 201-211, 301-311, 401-411: small sets of rare equipment, sub-weapons, martial arts, souls and dark magic per
  chapter. The numbers 108-110, 208-211, 308-311 and 408-411 are filled only by DLC records.
- 99: records but none flagged, so it is empty.

`tools/hodlib/items.pools()` lists them from the player's own files (base game and installed DLC); the editor shows
them in a chest's Pool 1 and Pool 2.

## 2. How a chest uses them

- Set-up (`sub_823A87A0`) stores word 2 at chest +0xFC and word 3 at +0x100 **[code]**.
- Opening (`sub_823A8CD0`) **[code]**:
  - Each own (item, chance) pair is kept only when the opening character can use the item (`sub_823C98B0`) and the
    chance is not 0. Its weight is chance x 10.
  - `sub_823A9CD0` then adds every flagged record of pool word 2 and of pool word 3 (each skipped when below 0) that
    the character can use. Both go into one list, so an item in both pools counts twice.
  - With nothing at all, global id 7 (money index 6, "Treasure") is added. Style 3 when playing together gives Water
    of Life (useset 22) instead.
- The pick (`sub_823AA6D8`) **[code]**: luck and the rings change only the chest's own weights (docs/research/LUCK.md
  section 5). Roll = rand(max(sum of weights, 10000)); the first own item whose running total passes the roll wins. On
  a miss one pool item is chosen evenly (pools have no weights, and luck does not touch them). With no pool items the
  first own item drops; with no own items, an even pick from the pools, or Treasure.
- No other code reads the pool fields (enemy drops use EnemyParam's fixed items) **[code, every caller of the record
  readers checked]**.

## 3. Global, not per stage

The item sets are loaded at boot (`sub_823C76A0`) and rebuilt by the package scan (`sub_823C8AD0`, from
`sub_8247FCF8`), which appends `<drive>:\data\item\<set>_dlcNN.dat` of **every** installed package **[code]**.
Nothing loads them when a stage starts. So a package's records are seen by every stage's chests.

A package could add records with new pool numbers (`<set>_dlcNN.dat`, as the official DLC do), but each record is a
**new item** with a new global id that ends up in players' saves; uninstalling or renumbering the package would leave
broken ids in inventories **[inferred risk]**. `<set>_dlcNN_base.dat` replaces a whole base set for every stage
(the highest package number wins) **[code]**. Neither is suitable for a level.

## 4. What the editor does

- **Pool 1 / Pool 2** are pickers listing the game's pools with their items (read only: a level can't change them).
- **Level pools** (Level pools… in the chest panel): named item lists kept in the level (`chest_pools`, up to 100
  pools of up to 100 items). A chest linked to one (its `pool`) gets the pool's items as its own (item, chance) pairs,
  each with an equal share adding up to 1000, so the roll always lands on one of them and they come up about evenly
  (luck nudges equipment and spells up, money and consumables down). Items the opening character can't use are left
  out first; the share they leave falls to the chest's game pools, or to its first item. Changing a pool rewrites
  every linked chest at once. Only the chests' params reach the game; the pools and links are editor data, so a level
  that uses them needs nothing new from the game or from older tools (an older editor shows the chests' items).
