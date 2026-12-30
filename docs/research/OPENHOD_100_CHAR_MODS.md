# A mod format with no numbers, for 100 character mods on OpenHoD

**Status (2026-12-15):** design for `T-recomp-fork-char-mods-100`. Nothing is built. The user sees the format before
any building; the open questions are in section 11. Work is tracked in `docs/start_here/TASKS.md`.

**What the user decided (2026-12-15):**
- A mod never has to choose or know a number. OpenHoD doesn't translate numbers for mods that hard-code them.
- A mod refused because another has its weapon index is a problem to remove, not an accepted outcome.
- The test case is 50 mods like Rusty plus 50 like Nathan, all on at once.
- Mods with hard-coded indexes stop being supported once the new form works. Their authors get pull requests.
- Only OpenHoD counts. The older PC build's version is out of scope, but its code and `tools/hodproxy` are not deleted.

Evidence marks: **[code]** read in source, **[measured]** run offline, **[proposed]** new here, **[not proven]** needs a
test first. Nothing in this note has been checked in a game.

## 1. The rules of the new form

1. **Inside a mod, things are named by a local name** (`"whip"`). Another mod's things are named by UUID. The game's own
   things are named `game:<kind>/<name>` (`game:weapon/confodere`).
2. **UUIDs are the identity.** Local names can be changed at any time. Saves hold UUIDs, as they do today.
3. **The manifest has no field for a slot number.** No index, icon cell, seat, package number, text id or shot id. A
   manifest that has one is refused with the line and the name to use instead.
4. **Scripts get items and characters as values, not as numbers.** There is nothing to do arithmetic on.
5. The game still uses numbers inside. The Mod Loader and OpenHoD pick them at each start, and no mod sees them.

**What may stay a number:** amounts (damage, price, chance, time, pixels, colours) and places inside a mod's own files
(frame 12 of its own art). The game's own fixed states, motions and buttons get names, with the number still allowed,
because they can't clash.

**`game:` names** come from a list the tools ship, made once from the official tables and then frozen: English name in
lower case with dashes. Two things with one name get `-2`. Each name maps to the official UUID that
`identity.official()` already gives. `hodtools names <text>` searches the list. **[proposed]**

## 2. What it looks like

A whole character mod, shaped like Tomba. Today this takes about 20 hand-picked numbers.

```json
{
  "format": "hodmod", "format_version": 2,
  "uuid": "11111111-...", "id": "my-hero", "version": 1, "title": "My Hero",

  "items": [
    {"id": "boomerang", "uuid": "...", "kind": "weapon", "copy_of": "game:weapon/vampire-killer",
     "name": "Boomerang", "description": "Comes back.",
     "icon": "files/icons/boomerang.png", "art": "files/art/boomerang/",
     "set": {"attack": 40}, "shop": {"price": 500}},
    {"id": "red-bag", "uuid": "...", "kind": "subweapon", "copy_of": "game:subweapon/knife",
     "name": "Red Bag", "description": "...", "icon": "files/icons/red_bag.png"},
    {"id": "grapple", "uuid": "...", "kind": "soul", "slot": "special", "copy_of": "game:soul/bat-company",
     "name": "Grapple", "description": "...", "icon": {"art": "grapple-icon"}}
  ],

  "characters": [
    {"id": "hero", "uuid": "...", "name": "My Hero", "title": "...", "bio": "...", "host": "simon",
     "stats": {"hp": 400},
     "start": {"main_hand": "boomerang", "skill": "red-bag", "special": "grapple"},
     "skill_list": ["red-bag"],
     "equips": {"like": "game:character/simon", "items": ["boomerang", "red-bag", "grapple"]},
     "body": "files/art/hero/", "voice": "files/sound/hero/", "menu_art": "files/art/menu/",
     "hud_icon": {"portrait": [0.3, 0.05, 0.7, 0.3167]}, "scripts": ["hero"], "motions": "files/hero_motions.json"}
  ],

  "loot": {
    "chests": [{"stage": "game:stage/00-03", "difficulty": "hard", "chest": "boss", "item": "grapple", "chance": 3.0}],
    "drops":  [{"enemy": "game:enemy/skeleton", "item": "red-bag", "chance": 2.5}]
  },

  "scripts": [{"id": "hero", "lua": "files/hero.lua"}]
}
```

```lua
local bag  = hod.item("red-bag")          -- an item value, never a number
local hero = hod.character("hero")

hod.claim_skill{item = bag, result = "handled"}
hod.on("cast", function(p, e)
  if e.item == bag then hod.add_mastery(p, bag, 1) end
end, {character = "hero"})
```

`copy_of: game:soul/bat-company` and the like are examples of the naming, not checked names.

## 3. The form, part by part [proposed]

| Part | Today | New form |
|---|---|---|
| **Own item** | `item_slots` with `tested_index`, `max_index`, `from` + `from_sha256` + `row`, `package` | `items`: `copy_of` a game item, or `"blank": true`. The tools know the file, row and checksum |
| **Row values** | `set` by byte offset | Named values (`attack`, `element`, `price`). An offset still works for a value that has no name yet, but not for text, icon, art, mask or shop, which have their own keys (`art` may also be a `game:` weapon's) |
| **Starting weapon** | A `table-row` with `first`; the def names 0x33 + `first` | An item like any other, named in `start` |
| **Start items, skill list** | Item ids in the def, or references | Local or `game:` names in `start` and `skill_list` |
| **Who may use an item** | Seat bits; `table-bits` overlays on the game's tables | `equips` on the character. OpenHoD already reads this (`src/hod/chars/equip.cpp` **[code]**), so the table edits go |
| **Martial art** | Own row 11 and text 166 in the game's shared files | An item of kind `martial` with its name and text |
| **Text** | Text groups and ids; the package number in the top byte | Written where it is used: a string, or one per language. No ids |
| **Icon** | A sheet, a cell, an icon id | The item's `icon`: a 16x16 picture, or the output of an art recipe (`{"art": "<id>"}`) |
| **Equipment page's slot icon** | Frame numbers in two shared menu files | `slot_icons: {"enchanted": "files/icons/card.png"}` on the character. The loader adds every mod's frames in one step |
| **Package** | `built_package`, `max_package`, numbered file names | Nothing. Files have plain names |
| **Character** | `seat`, `player_test13.def`, `VX_C14_SELECT` | No seat; cues are `select`, `hurt` and so on |
| **Motions** | Motion numbers on the host's table | Named, with the loader taking the free ones (works today for named motions) |
| **Art and sound files** | New files in the game's shared folders (`skill/rsw/`, `se_rusty`) | Files belong to the mod. The loader gives them their own installed names and changes the names inside the `.opd`, as it does for body art today. Two mods can both have `rsw` |
| **Enemies, shots** | Module addresses, shot ids (`0x4050`), drop codes | Named in the mod; the loader gives the rest |
| **Game file replaced on purpose** | An overlay | Unchanged. Two mods replacing one game file is a real conflict and stays one |

**Chests.** A chest is named by stage, difficulty and `boss` or its place in the stage (`hodtools list-chests` prints
them). Today each entry's chance is part of a total that is never below 100% (`823AA6D8` **[code]**). With 50 mods at 3%
the mods alone come to 150%, so every entry shrinks to two thirds or less, and the game's own pool items never come up.
New: mod items together get at most a set share of the chest (question 3). This has to happen in OpenHoD when the chest
opens, not in the loader, because the game first drops every item the opening character can't use. Both functions
(`823A8CD0`, `823AA6D8`) are already source in the fork. Today's format can hold about 2,000 entries in one chest; whether
the game has a smaller buffer is **[not proven]**.

**Enemy drops.** An enemy row has two drop slots, so a third mod is refused today. OpenHoD already runs the drop roll from
source (`82242F18` in `items_walks.cpp` **[code]**). New: a drop list per enemy of any length.
- The game's own two rolls run first and unchanged. If they drop nothing (also when the item is one the character can't
  use), one more roll picks from the mods' list. A kill still gives at most one item, and the game's own rates don't change.
- Today each PC rolls for its own player: that player's luck, rings and character decide (`LUCK.md` §3.2). The new roll
  does the same. Items this character can't use leave the list before the roll.
- `chance` means what the same number means in the enemy's own row: the game's dice aren't even (`LUCK.md` §3.2; a 2.5%
  entry drops about 3.2% of the time), and the new roll has the same shares (OpenHoD, train 19 and up; before, it was
  even: B-fork-mod-drops-even-dice). Luck and Thief Rings raise it as they raise a common drop.
- The new roll takes its random number from the session seed and the enemy's handle, not from the enemy's own generator.
  An extra draw there would change the soul roll that follows.

**A soul can't be sold:** the game has no price or shop class for souls **[code]**. `shop` stays refused there.

## 4. Scripts and the game API [proposed]

`format_version` 2 scripts run with `api` 2. The full list of calls is in the notes folder
(`side-session-notes/local_04d31c1a-43d9-478f-9eb5-3304a5a66f49/MODS_100_API_NUMBERS.md`).

**New values**
- `hod.item(x)`: x is a local name, a `game:` name or a UUID. The result has `.name`, `.uuid`, `.kind` and `.official`,
  compares with `==`, and works as a table key. An item that isn't there gives `nil`.
- `hod.character(x)`: the same for characters. Today's `hod.character(p)` keeps working.

| Calls | Today | `api` 2 |
|---|---|---|
| `equip`, `owned`, `modify_item`, `item_text`, `item_name`, `menu_footer`, `modifier{item=}`, `weapon_clip` | An item id. `modify_item` and the menu calls refuse ids above 8330 | An item value or name. All work for every item |
| `claim_skill`, `cast_skill`, `mastery`, `add_mastery`, `skill_power`, the `index` filter | A kind and an index (`id - 0x60F`) | `item = ...` |
| `hod.get(p, "equip.0")`; events `cast`, `cast_preload`, `cast_fire`, `equip`, `item_use`, `pickup`, `subweapon_cost`, `mastery` | Numbers | Item values |
| `saved_equip(seat, slot)`, `mastery`, `menu_value`, `p.character`, the `menu` event | A character number, checked as 1-16 | A character value or name |
| Equipment slots | 0-14 | Names (`main_hand`, `skill`, `special`, `enchanted`); the number still works |
| `enemy_shot`, `spawn_shot`, `preload_shot` | Shot id and category | `shot = "<name>"`, or `item =` for an item's own shot |
| Text (`item_text`, `menu_text`) | Text ids | A string, or `hod.text("<key>")` for `text_keys` |
| `sprite`, `sound_bank`, cue names | Paths in shared folders, stock-numbered cues | Names of the mod's own files and cues; `game:` names for the game's |
| `hod.stage()` | The stage's file name | Also `.uuid`. The name stays |
| `hod.net` | Mods found by a 15-bit hash of the id, so about 14% odds that 2 of 100 share one **[code]** | Found by mod UUID. An item in a message arrives as the same item on the other PC |
| `hod.store` | Numbers the mod must not store | An item value is stored as its UUID |

- With `api` 2, a bare number where an item or character belongs raises an error that names the call and the line.
- WASM scripts get opaque handles from `item("name")`, valid for one start.
- **Game API:** every command that takes an item, character or chapter also takes a UUID. Every answer that names one also
  gives its `uuid`. The numbers stay in the answers, because the tools and Game-sense use them.

**Shanoa's weapon gate.** Her code only casts arm glyphs from weapons up to a fixed index, so Dana's Glyphs mod patches it to
163 and needs `max_index`. The limit is 138 in her own updated module, and 134 in the older plain module that the shared
template copy is made from **[code]**. On OpenHoD both are to be answered in source, and the official weapons
keep the stock answer. A mod weapon counts as a glyph weapon by its table row or its `glyph` key, and every other one as a
plain weapon, because a weapon that passes the gate has no melee hit (corrected 2026-12-15,
[OPENHOD_SCRIPT_VALUES_PLAN.md](OPENHOD_SCRIPT_VALUES_PLAN.md) section 5). `max_index` and the patch then have no use. Of the five functions
(`WEAPON_INDEX_CAPS.md`), the fork has ported only the three attack states, and only for the template copy. So the two small
functions (`83251310`, `832513A8`) and all five in her own module still have to be ported.

## 5. How it works inside

**One shared package.** At each start the Mod Loader builds one package that holds every new-form mod's characters, item
tables, art and voices. Nothing in it carries a mod's own number. This removes three limits at once **[code]**:
- package numbers (63 for mods, shared with DLC, levels and music);
- the text mix-up above package 63;
- the need for an official DLC to hold a mod's items, so a player with no DLC can use them.

Each kind has one item table in this package. Items past a kind's stock range get OpenHoD's extension ids, which the item
code already handles **[code]**. The one exception is martial arts: the game reads them only from its own base table, with
100 places, so about 89 for mods. The test case needs 50. Going past 89 needs a separate port.

**What the fork needs for that:**
- the owner mod of each character and item in `openhod_ids.json` (today one owner per package);
- weapon art found by item, not by the one-byte art number in its row (256 names for all mods). The code is already ported
  (`src/hod/ports/weapon_art.cpp`);
- proof that the game lists several characters from one package **[not proven]**. The loop is there in code. Two
  characters in one package is the first thing to test, because the rest of this section depends on it. The fallback is
  several shared packages, with the mods spread over them.

**Icons.** Two functions answer every question about an icon: which cell (`823C9448`) and which sheet (`82595A68`, with
three inlined copies). All five are already source in the fork **[code]**. At each start the loader packs the mods'
pictures into pages of its own. OpenHoD loads these next to the game's four sheets and answers page and cell by item.
No draw code changes. An item without a picture uses its row's icon as today. Pages taller than the game's own (384
pixels) are **[not proven]**. The fallback is more and shorter pages.

**Scripts before `api` 2.** OpenHoD builds from fork sdk-newest 319e52d (2026-12-16) on list `script-values`: there a format 2 mod's scripts run as `api` 2. On an older
build they run as `api` 1. Without that stamp it takes a mod only when its scripts mean the same in `api` 1 and 2 (decided 2026-12-16). `tools/hodlib/apiboth.py` reads each Lua script with a parser that
follows the engine's own Lua (`luaast.py`) and checks it against an allowlist of calls, events, options and fields. It refuses everything else by name and line: item and
character numbers, computed names the check can't follow, and WebAssembly. A script that a character lists must give every player event the character filter, because `api` 1
sends the event for every player and `api` 2 only for that character. Events without such a filter (`death` of a player, `revive`, `hit`) are refused there. A filter's name must be
a text written there, or a local that gets it in its own `local` line. `hod.on` inside a function of a script no character lists needs the filter of a character that lists
all of the characters' scripts, because a character's script can call that function and whose handler it then is in `api` 2: that belongs to the script that holds the `hod.on` call, never to the caller. A script that no
character lists hears every player in `api` 2, as in `api` 1, so the refusal for it can go once script values step 4 has landed (not before; not
reviewed yet). `{character = "any"}` means every player in `api` 2, so a character whose id is `any` is refused: the Builder gives a character named
"Any" the id `character-any`. The rule is the same for a script from the Character Builder and one written by hand. With the stamp the check isn't asked.

**Order of numbering.** Official numbers never move. New-form items get this start's numbers after old-form mods have
taken theirs, so the two forms can be on together until the cut-off. A character of a format 2 mod that starts with or grows by an item of a
format 1 mod keeps that item's number in the shared package (`mod.json` `"others"`, `sharedpack.others`); the start asks for a sync when it changes.

## 6. Limits shared by all mods

From the engine analysis (notes folder, `CHAR_MODS_100_ENGINE_CAPS.md`). All **[code]**, with sizes and times estimated.

| At 100 mods | What to do |
|---|---|
| The list of mod names is cut at 2,047 characters, and then the whole start is refused | Read it from a list file |
| 64 mods at most; raising that alone sends events to the wrong mod | Mod masks of any width first, then 256 mods |
| 512 added skill rows, full at about mod 52 | A list that grows |
| 16 sound banks; the game's own list holds 64 | Load banks and sprites only for characters in play. **First**, then raise the cap |
| Every mod's sprites load in every stage | The same change |
| 64 voice tags, 256 menu rows, 32 damage rules per hit | Raise them; log when a rule is skipped |
| Every event takes every mod's lock; unfiltered handlers cost about 1 ms per player and frame | Check the event list before the lock. With `api` 2, a character's script only runs for that character, unless it asks for more |
| Guardian soul online was one byte, so it broke past soul 254; whole since online protocol 14 (2026-12-21) | `T-recomp-fork-records-soul-wide`. Needed: the test case reaches 1,000 souls |
| Items in a mod 64, characters in a mod 4, characters per item 4 | 4 was the number of seats and goes. 64 items becomes 1,024 |

These wait until "Fork characters unlimited -table" has landed. It has uncommitted edits in 15 `tools/hodproxy` files that
this work needs (`bh_loader.h`, `bh_mod.h`, `charhost.h`, `features.h` and others). The script changes in section 4 wait too.

## 7. Saves, and moving a mod to the new form

**Why saves stay valid:** an OpenHoD save holds mod items, equipment and mastery by UUID. The loader can give an item
another number at every start and the save doesn't notice. An item whose mod is off is kept and comes back later.

**A moved mod keeps these UUIDs:**

| Thing | UUID to keep |
|---|---|
| The mod, its characters, its `item_slots` items | The ones in its manifest |
| The starting weapon and the rows next to it (a host `table-row`) | They have no UUID in the manifest. Saves use `identity.host_item(character uuid, k)`, with k = 0 for the weapon and 1 and up for the rest. This value is written into the new item's `uuid` |
| A row on the pin list that the mod adds itself (Nathan's Tackle, martial 11) | Saves use `itemslots.pin_uuid(mod uuid, kind, index)`. This value is written into the new item's `uuid` |

**`hodtools modernize <mod.hodmod>`** is a tool for authors. It writes the new manifest with these UUIDs filled in, takes
each icon out of its cell, and lists the script lines that still use numbers. The author fixes those by hand. The Mod
Loader never runs it on a player's mods: that would be the translation layer the user doesn't want.

**The reservation lists** (`itemslots.py` `PINS`, `FIXED`, `RESERVED`, `SEED`, and `max_index`):
- They exist because saves and scripts held numbers. New-form saves and scripts hold none, so OpenHoD stops using the lists.
- Until the cut-off they still protect the old versions of Nathan and the CotM enemies, whose scripts name these numbers.
- The old route's code uses them too (`saveremap.current_numbers`, `fixed_numbers`, `charsave.remap_rows`). That code is not
  being deleted, so **the lists stay in the file for it**, and an OpenHoD start skips them. OpenHoD's `identity.txt` is also
  written through `current_numbers` and has to stop listing the pins. The lists themselves are deleted with the old route.
- `item_slots.json` (the memory of past numbers) is then not needed for an OpenHoD start either.
- The converter for a save from the older PC build doesn't use the lists. It reads that save's own `numbers.json`, which has the pinned
  numbers by UUID. A save with no `numbers.json` can't be matched, as today.

**One case that may lose items [not proven]:** weapons 145 and 146 are pinned for the first, compiled Nathan. A save from
that version holds them under the pin UUIDs, while today's Nathan (rows 149 and 150) uses the `host_item` ones. That gap
exists already. The new form keeps the `host_item` UUIDs, since those are in today's OpenHoD saves.

**To check before any mod is moved:** an offline test with the save code and both manifests. A save made on OpenHoD with the
old Nathan, Rusty or Tomba must show the same weapons, items and mastery after the move. A Nathan save converted from
The older PC build's version is tested too, including the compiled Nathan's two weapons.

## 8 to 11. The order of the switch, the checklist, the test case, questions

Plans of the time; in our own notes.

## 12. As built: the reader

The tools' side is built: the Mod Loader reads, checks, installs and starts format 2 mods. A build whose stamp has `shared-package` and
`item-table` (`game_counts`) takes them; on an older build every such mod is listed as "not supported by this build yet". Scripts still wait for
`script-values` (section 5).

**One start, one set of numbers.** The sync numbers the items and writes `openhod_ids.json` in the shared package. The start reads them from
there for `items.json`, the base martial arts table and text, and the scripts' data. If the package isn't the one of the mods that are on
(another set, order or version, a mod left out, or a number a format 1 mod has now), the start stops and asks for Start in the Mod Loader.

**Voice on Character Select:** a build that lists `select-voice` plays it for every character (OPENHOD_UUID_CONTENT.md 4c.8). On an older build
the script engine plays it: only characters with a script have one, at most 15, fewer when format 1 mods bring sound banks.

| Module (`tools/hodlib/`) | What it does |
|---|---|
| `hodmod2.py` | `parse(manifest, files)` gives a `Mod` of plain dataclasses, with no numbers assigned. `number_fields(manifest)` lists every slot-number field |
| `gamenames.py`, `game_names.json` | The frozen `game:` names, and `hodtools names <text>`. `gen_game_names.py` only adds missing names |
| `testmods2.py` | The 50 Rusty-shaped and 50 Nathan-shaped mods for tests |
| `mod2check.py` | The Mod Loader's side: `shim(mod)` gives the dict `hodmod.parse_manifest` returns (every key of a format 1 mod, empty, plus `"mod2"`), `Start` finds which mods fit and numbers their items, `check` gives the result the list shows |
| `shareditems.py`, `sharedchars.py`, `sharedicons.py`, `sharedloot.py` | What goes in the shared package: item rows, numbers and text; a character's art, voice and `.def`; icon pages and `openhod_items.json`; its chest and drop lists (`hodtools list-chests` shows the places an author can name) |
| `sharedpack.py` | The shared package itself. Files with no number in them are made once per mod and kept in `loader_data/shared_parts/`; the rest is made at every sync. `install` moves the files that stay the same over from the old package |

**Decided while building:**
- **Art recipes** stand in a top-level list: `"art": [{"id", "kind", "params", "output"}]`. Section 2's example names one
  without showing that list. A mod with no `art` list is still read, and `Mod.missing_art` lists the names. An install must refuse those.
- **Names in `set`** are in `hodmod2.VALUES`. `attack` or `power` alone also sets the value at full mastery (`attack_max`,
  `power_max`). `element` is a name or a list. The price is written in `shop`, not in `set`.
- **A value with no name** is written `"+0x10": ["u16", 200]`, with the same offsets as format 1. It can't touch a named value
  or the row's chest pool either, since `loot` names the chests.
- **Equipment slots:** `main_hand`, `off_hand`, `head`, `body`, `arms`, `feet`, `accessory_1`, `accessory_2`, `skill`,
  `skill_2` to `skill_4`, `special`, `enchanted`, `item`.
- **Something added to a game character** is a `characters` entry whose `id` is its game name. It takes only `equips`,
  `slot_icons` and `scripts`.
- **`host`** is a game character's short name (`simon`) or its full `game:` name.
- **Loot:** leaving out `difficulty` means both. A chest is `"boss"` or its place in the stage, counted from 1. `"remove": true`
  takes an item out and has no `chance`.
- **A whip on Julius's template:** his chain and swing draw the first `.opd` of the start weapon's own `art` folder by
  fixed animation numbers. It needs at least 9 animations and 2 frames, else the game keeps Julius's own chain, and the Mod
  Loader says so. With a game weapon, or a weapon with a game weapon's art, the chain is always Julius's (no message).
- **Stages** are named by their file (`game:stage/00-03`) and have the UUID of their official chapter.
- **`text_keys`, `resources`, `published`, `depends` and the other links** are written as in format 1.
- **Options and replaced game files** are written as in format 1 (`mod2files.py`, 2026-12-21). `overlays` takes only what has no named form:
  a carried file, frames added to a game sprite, the fonts' arrows and the recipes that change the game's own files. A carried item table must keep
  the game's number of rows, so no mod picks a slot number that way. Files a recipe makes for the scripts stand in `data` and `bins`.
- **Enemies and shots** are read since 2026-12-21: [OPENHOD_FORMAT2_ENEMIES.md](OPENHOD_FORMAT2_ENEMIES.md).
- **Martial arts:** at most 89 in one mod. The limit for all mods together has to be checked at the start.

**To settle in later steps:**
- A `.hodmod` holds at most 256 files, so 1,024 items can't each have their own picture file.
- `copy_of` also copies the game item's chest pool. The step that builds the rows has to clear it, or the new item turns up in
  the game's own chests.
