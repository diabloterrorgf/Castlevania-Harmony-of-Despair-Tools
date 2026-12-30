# Script values: writing `api 2` scripts (OpenHoD)

**Status:** runs on OpenHoD builds whose stamp (`openhod.json` `features`) lists `script-values`; game-tested with Lua scripts, format 2
mods and level scripts. What isn't tested yet: section 11. The code is the truth: `tools/hodproxy/behaviour/bh_values_api.h`, `bh_values_events.h`, `bh_store_api.h`.
Working examples: `tools/hodproxy/tests/harness/test_bh_values*.inc` and `wasm_test/values.c`. The call index in
`BEHAVIOUR_API_SPEC.md` is for `api 1`; this file says what `api 2` changes.

## 1. When a script is `api 2`

| Script | Runs as |
|---|---|
| A format 2 mod's script, on an OpenHoD build whose stamp lists `script-values` | `api 2`. The Mod Loader writes `api 2` and a `mod_uuid` line into `behaviour.txt` |
| The same script on a build without the stamp | `api 1`, and only if it means the same in both (`tools/hodlib/apiboth.py`); else the mod is listed as not compatible |
| A format 1 mod's script | `api 1`. Only a mod whose `enemies` / `shots` have no `slot` may say `"api": 2`, and must when it has `shots` of its own (`HODMOD_REFERENCE_FOR_AI.md` 9.0b); then it needs `script-values` |
| A level script (Level Editor) with the line `--@api 2` | `api 2` (section 9) |
| A level script without that line | `api 1`, as before |

`hod.api` gives the script's own number. An `api 1` script and an `api 2` script can run side by side. A call of `api 1` is never
changed by this.

**The rule:** in `api 2` an item or a character is a value or a name, never a number of this start. A bare number raises
(Lua) or traps (WebAssembly), and the mod is turned off for the start, as for every script error:

    hod.equip: an item is a value or a name, not a number (got 66). Use hod.item("<name>")

Amounts, player numbers, equipment slot numbers (names work too), the game's states, motions, buttons, rooms, cells and frames of
the mod's own art are still numbers.

## 2. Names and values

`hod.item(x)` and `hod.character(x)` take a name and give a value, or `nil` when nothing installed has that name. `hod.item(v)` of a
value gives it back. `hod.character(p)` of a player gives its character.

| Name | Is |
|---|---|
| `"whip"` | a local name: the `id` of the mod's own item or character |
| `"aaaaaaaa-0000-0000-0000-0000000005ab"` | a UUID: an official one, the mod's own, or one of an installed package |
| `"game:weapon/confodere"` | a game item or character: `game:<kind>/<name>`, from `kinds\game_names.txt` (the Mod Loader writes it) |

A call that is handed a name directly (`hod.equip(p, "head", "nope")`) raises `no item named "nope"`. `hod.item("nope")` gives `nil`.

| Field | Gives |
|---|---|
| `v.name` | its name in the game's language; `nil` when the game can't give it now |
| `v.uuid` | its UUID |
| `v.kind` | an item's kind, a name in `hod.item_kinds` (`"other"` for item type 15); `nil` for a character |
| `v.official` | `true` for an item or character of the game |
| `v.id` | the mod's own local name, or `nil` |

- `==` and use as a table key work (`v1 == hod.item("far")`). Arithmetic raises. A value is not a number: `type(v)` is `userdata`.
- `hod.text("<key>")` gives a text of the mod's own `text_keys`, or `nil` (it logs the missing key). It has no fields. The mod needs its
  `mod_uuid` line (the Mod Loader writes it).
- `hod.stage_uuid()` gives the running chapter's UUID (36 characters), or `nil` when there is no stage or the chapter has none.
- `hod.data("items")` and `hod.data("characters")` raise in `api 2`: use `hod.item` and `hod.character`.
- A character value is a place in the character list, not a run number. A character with no run id now (a mod's character that is
  not in the game this start) is a dormant one: the call answers as for a character that isn't there (`nil`, `false` or 0).
- A value of a player that has left the stage: `hod.character(p)` gives `nil`.

## 3. The changed calls

`item` is a value or a name, `who` a player, a character value or a name. Arguments not listed stay as in `api 1`.

| Call | `api 2` |
|---|---|
| `hod.equip(p, slot, item)` | `item` or `nil` to empty; `slot` a name or 0-14 |
| `hod.owned(p, item)` | `p` may be `nil` |
| `hod.saved_equip(who, slot)` | gives an item value, or `nil` (empty slot, or a word that is no item) |
| `hod.modify_item(p, item, change)` | only the mod's own items (not money or hearts); the change is -9 to 9; no cap on the number of items |
| `hod.mastery(who, item)`, `hod.add_mastery(p, item, n)`, `hod.skill_power(p, item, level)` | an item that earns mastery or has power |
| `hod.item_text(item, text)`, `hod.item_name(item, text)`, `hod.menu_footer(item, lv, mp)` | `text`: a string or `hod.text("<key>")`; `nil` withdraws it. Extension items work |
| `hod.menu_text(item, text)` | `item` is a martial art; at most 16 bytes; arts past 63 work (this replaces `"martial.<n>"`) |
| `hod.claim_skill{item = ..., ...}`, `hod.cast_skill{player = p, item = ..., level = ...}` | `item` instead of `kind` and `index`. `character` is a local name or a character value of the mod's own |
| `hod.claim_skill{kind = "union", index = 2}` | the game's fixed moves (`"weapon_skill"`, `"union"`) are no items: the only `kind` and `index` left |
| `hod.modifier{stat = "atk", item = ...}` and `stat = "subweapon_cost"` | `item` instead of `weapon`; for `atk` it is a weapon |
| `hod.weapon_clip(p, clip, item)` | a weapon |
| `hod.preload_shot(item)`, `hod.spawn_shot(s, {item = ...})`, `hod.enemy_shot(e, {item = ...})` | `{shot = "<name>"}` for the mod's own shots (section 7). `enemy_shot{id = n}` stays for the game's own enemy shots |
| `hod.menu_value(name, v, who)` | the third argument is `who` |
| `hod.state`, `hod.hurt_rule`, `hod.menu_palette` | the mod's own character as a local name or value; another's raises |
| `p.character`, `hod.get(p, "character")` | a character value (`p.seat` and `"seat"` raise: use `character`) |
| `p.equip.main_hand`, `hod.get(p, "equip.0")`, `"equip.main_hand"` | an item value or `nil`; `p.equip` is a table by slot name |

Slot names: `main_hand off_hand head body arms feet accessory_1 accessory_2 skill skill_2 skill_3 skill_4 special enchanted item`.
Extra rules: `item` and `kind`/`index` beside each other raise (`item alone names the skill`); an item that casts nothing raises
(`no skill, shot or weapon belongs to an item of that kind`). A script's own option table is never changed.

```lua
hod.claim_skill{item = "far", result = "refuse"}
hod.equip(p, "enchanted", "far")
local conf = hod.saved_equip(p, "main_hand")            -- a value, or nil
if conf == hod.item("game:weapon/confodere") then hod.add_mastery(p, "far", 2) end
hod.modify_item(p, "ring", 3)
```

## 4. Events

An item or character event gives its data in one table `e` after the player. Return values do not change. `e.item` is `nil` for
what is no item: money, hearts, type 15 (`kind = "other"`) and the game's fixed moves (`e.kind` is `"weapon_skill"` or `"union"`,
and `e.index` is kept).

| Event | `api 2` handler | Fields of `e` |
|---|---|---|
| `cast` | `function(p, e)` | `item kind level` (`kind`: a name in `hod.cast_kinds`) |
| `cast_preload` | `function(p, e)` | `item kind` |
| `cast_fire` | `function(p, e)` | `item kind level x y dir` |
| `mastery` | `function(p, e)` | `item kind points` |
| `item_use` | `function(p, e)` | `item kind how` (`kind`: a name in `hod.item_kinds`) |
| `pickup` | `function(p, e)` | `item kind x y src` |
| `equip` | `function(p, e)` | `slot` (a name) `item` |
| `subweapon_cost` | `function(p, e)` | `item cost` |
| `menu` | `function(e)` | `screen` (a name) `character` (may be `nil`) |

Other events keep their arguments. A handler of `mastery` and `subweapon_cost` answers a number as before.

```lua
hod.on("cast", function(p, e)
  if e.item == hod.item("far") then hod.log("info", "cast at level " .. e.level) end
end)
```

## 5. Filters

`hod.on(event, fn, {filter = {...}})`. `item`, `kind` and `index` work for `cast`, `cast_preload`, `cast_fire`, `item_use` and `pickup`:

| Filter | Hears |
|---|---|
| `{item = "far"}` or `{item = hod.item("far")}` | that item. Alone: no `kind` or `index` beside it. Only `cast`, `cast_preload`, `cast_fire`, `item_use`, `pickup` |
| `{kind = "glyph"}` | a kind: a name in `hod.cast_kinds` (`cast`, `cast_preload`, `cast_fire`) or `hod.item_kinds` (`item_use`, `pickup`; also `"other"`). `mastery` takes no `kind`: test `e.kind` in the handler |
| `{kind = "union", index = 2}` | a game fixed move; the only `index` left |
| `{character = "hero"}`, `{character = "any"}` | whose events (section 6) |

- A number as `item`, `kind` or `index` raises with the form to write. A name nothing has raises (`no item named "typo"`).
- **A nil value in a filter:** `hod.item("typo")` is `nil`, and `{item = nil}` is no key. A filter that is empty raises
  (`the filter is empty. hod.item and hod.character give nil for a name nothing has`), so a typo can't hear everything. Hand
  the name to the filter (`{item = "far"}`) and a typo raises.
- `character` also works for `cast`, `item_use`, `pickup`, `spawn`, `remove`, `death`, `revive`, `hit`, `mp_gain`, `room_changed`
  and the grab events. Only the mod's own characters can be written; `"any"` is every player (a mod's character with the local
  id `any` raises).

## 6. Whose a handler is

A character lists scripts in its `scripts` (a format 2 character, or a game character the mod gives scripts to). The rule:

1. The handler belongs to **the script file the `hod.on` call is written in**, whoever calls the function.
2. A script that characters list hears a player's events only while the player plays one of those characters.
   If none of them is in the game at this start, it hears no other character's events.
3. A script no character lists hears everyone, as in `api 1`. So does a call without a Lua caller (`pcall(hod.on, ...)`).
4. A written `{character = "<own id>"}` wins over 2 and 3. `{character = "any"}` asks for every player.
5. A cast, use or pickup of an item **the mod itself adds** (an `item` or `row` line of the mod) is heard whoever plays, unless a
   character filter is written. Otherwise the game would refuse the item to every other character.
6. Events with no player (the global `frame`, `stage_start`, `menu`) and net messages reach a listed script as before. `hurt`
   goes by its target, `hit` by attacker or target. A WebAssembly module is one script; if a character lists it, it hears only that
   character's players. A busy mod's declared `miss` answers for the same players.

## 7. `hod.store`, `hod.shared`, shots by name

- **`hod.store`:** an item or character can be set (alone, in a list or in a flat table). It is kept as the text `hoditem:<uuid>` or
  `hodchar:<uuid>`, and read back as the value of this start. If it isn't installed, `get` gives `nil, "not installed"` (in a
  table only that entry is missing, and the second result says so). The stored text stays, and works again when the thing is back.
  In `api 2`, a string of your own that begins with `hoditem:` or `hodchar:` is refused (`set` gives `false` and the reason).
  Old stores with numbers are the author's to convert (`hod.store.version`).
- **`hod.shared`:** keeps the value itself (it lives only as long as the run), so any string is allowed there. An item, a character
  or a text (`hod.text`) can be kept; a value can't be a table key.
- **Shots by name:** `hod.spawn_shot(s, {shot = "<name>"})` and `hod.enemy_shot(e, {shot = "<name>"})` take a shot of the mod's own
  (its `shot` line's id). Nothing beside `shot`: no `item`, `kind` or `id`. `the game doesn't have the shot "<name>" now`: its module
  isn't loaded.

```lua
local conf = hod.item("game:weapon/confodere")
hod.store.set("best", conf)
local v, why = hod.store.get("best")   -- a value, or nil, "not installed"
hod.shared.set("last", hod.character(p))
```

## 8. WebAssembly

Imports keep their names. Where `api 1` gives `(kind, index)`, an `api 2` module gives `(item, 0)`; a character number is a character
value. A module in `api 2` that passes a bare number traps: `hod.equip: an item is a value of the import item, not a number`.

| Import | Signature |
|---|---|
| `item(ptr, len) -> i32` | an item value by name; 0: nothing has it |
| `character_value(ptr, len) -> i32` | a character value by name (`character` keeps its `api 1` meaning); 0: nothing |
| `value_str(v, field ptr, len, buf, cap) -> i32` | field `"name"`, `"uuid"`, `"kind"` or `"id"`: its length (bytes written when they fit), -1 for `nil` |
| `text(ptr, len) -> i32` | a `text_keys` text for `item_text` and `item_name`; -1 (their "the game's own"): no such key |
| `item_text_str(item, ptr, len) -> i32` | an item's help text as a string; `len` -1 withdraws |
| `stage_uuid(buf, cap) -> i32` | 36 (written when `cap >= 36`), 0 for `nil` |
| `shot(ptr, len) -> i32` | one of the mod's own shots, for `enemy_shot` and `spawn_shot` in place of an item; 0: none |
| `shared_value(key, len) -> i32`, `shared_set_value(key, len, v) -> i32` | an item, character or text in `hod.shared`; 0: none |

- Cast-like imports take `(item, 0)`: `owned(p, item, 0)`, `mastery(p, character, item, 0)`, `claim_skill(item, 0, ...)`,
  `cast_skill(p, item, 0, ...)`, `modifier(p, stat, item, ...)`, `preload_shot(item, 0)`. The fixed moves stay `(9 or 11, index)`.
- `get_num(p, "character")` gives the value's i32; `"seat"` traps. `menu_text` takes the item as its UUID string (`value_str(v, "uuid")`).
- Events keep their signatures: `cast(p, item, kind, level)`, `equip(p, slot, item)`, `menu(screen, character)`. For a fixed move the
  pair is `(9 or 11, index)`; for no item it is `(0, kind)`. `kind` is the number of its list.
- `store_set` takes the whole text (`"hoditem:<uuid>"`, lower case) in its JSON and refuses half of one; `store_get` gives it back. There
  is no new store import.
- `tools/hodlib/wasmcheck.py` knows the new imports.

## 9. Level scripts

A script in the Level Editor is `api 2` when it has the line `--@api 2` (a Lua comment on its own line, anywhere; a note may follow the number). A script without it stays `api 1`, so
an older level means what it did. A build without `script-values` leaves an `api 2` level script out and logs it; so does a line with
a word other than 1 or 2. The level script's mod has no `items` or `characters` file, so write items and characters by UUID or
`game:<kind>/<name>`. A level script is no character's, so it hears everyone. Everything else is as in this file.

```lua
--@api 2
hod.on("pickup", function(p, e)
  if e.item == hod.item("game:weapon/confodere") then hod.log("info", "picked up in " .. hod.stage_uuid()) end
end)
```

## 10. From `api 1` to `api 2`

1. Replace each number of an item or character with a name or `hod.item("<name>")` / `hod.character("<name>")`. Drop `hod.data("items")`.
2. Item calls: `(kind, index)` becomes `item`; option tables `{kind, index}` become `{item = ...}`; `weapon =` becomes `item =`.
3. Events: `function(p, kind, index, level)` becomes `function(p, e)`; read `e.item`, `e.kind`, `e.level`. `menu` is `function(e)`.
4. Filters: `{kind = 6, index = 101}` becomes `{item = "far"}` or `{kind = "glyph"}`.
5. Equipment: `p.equip.main_hand` and `hod.get(p, "equip.0")` give a value; compare with `==`. Replace `p.seat` by `p.character`.
6. Stores: keep the item as a value, not as its number. Convert old numbers once (`hod.store.version`).
7. WebAssembly: get values with `item` and `character_value`; keep them as i32 and pass them where numbers went.
8. List the script in the character's `scripts` if it is that character's, and mind section 6.

## 11. Known limits

- `hod.net` takes the same arguments as in `api 1`. A message finds the same mod on the other PCs by its
  UUID, in `api 1` too, whatever the load order. A message's value is still 0-65535, so it can't be an item: send an index into your own list.
- `{shot = "<name>"}` works in the game in `hod.enemy_shot` and `hod.preload_shot`. `hod.spawn_shot` with a shot by name is tested only up to
  its table; a shot without a number can be spawned only when it is a category 11 shot (`HODMOD_REFERENCE_FOR_AI.md` 9.0b).
- Not tested: a queued (deferred) cast or a busy mod through the whole chain; `hit`, `death` and grab events with an owner; a tail call
  `return hod.on(...)` directly in a listed script; a game character's script.
- `{item = hod.item("typo"), character = "x"}` is not an empty filter: it hears everything of that character. Lua drops a key
  whose value is nil, so the engine gets `{character = "x"}` and can't tell. `{item = "typo", character = "x"}` raises.
- Old limits `api 2` still meets: an index above 65535 in the four option tables, `weapon_clip` and `modifier`; 256 rows of added
  menu items; 16 preloaded shots a stage. An extension martial art's text is stored but not shown (arts 2221-2320 only).
- `hod.text` needs the `mod_uuid` line (the Mod Loader writes it; it counts also with mod saves off). `hod.store` needs the mod's save `uuid` line.
- WebAssembly modules in `api 2` were built and tested offline, not run in the game.
