# Build plan: script values, and more than 64 script mods

**Status (2026-12-16):** steps 1-5 and 7 landed 2026-12-16 in fork sdk-newest 319e52d (batch D, install game_batchd), not tried in the game then; step 6 landed 2026-12-20 in fork sdk-newest 7aca844 (install game_svals6), passed in the game (C-fork-net-by-uuid): see "Built differently from this plan" below. (2026-12-15: plan, reviewed once, nothing built.) Rows: `T-recomp-fork-mod-script-values` (part A) and
`T-recomp-fork-behaviour-mod-caps` (part B) in `docs/start_here/TASKS.md`. The accepted design is
[OPENHOD_100_CHAR_MODS.md](OPENHOD_100_CHAR_MODS.md), sections 4 and 6. This file decides how it is built.
**Start at section 8** (the steps). Building starts when the enemy grab work has released `tools/hodproxy/behaviour/bh_*.h`.

**The rule (user):** an OpenHoD mod names everything by UUID or name, never by a bare number, and old mods get no remap layer.

**Line numbers** are HoD main `b6047d57`; `tools/hodproxy` there has the engine half of mix-mechanics already. The fork's `sdk-newest`
was `cd5c69b`. Appendices A-C give the function beside each line: three branches will move the lines, so search for the name. `bh/` is `tools/hodproxy/behaviour/`, `fork/` is
`src/hod/` in the OpenHoD tree. Marks: **[run]** tried here, **[code]** read in source, **[new]** decided in this plan, **[open]** not known yet.

## Built differently from this plan (2026-12-16)

Steps 1-5 and 7 are built (below). They landed 2026-12-16 in fork sdk-newest 319e52d (batch D, install game_batchd); **nothing was tried in the game.** Author documentation:
[behaviour_api/SCRIPT_VALUES.md](behaviour_api/SCRIPT_VALUES.md). Where the code and this plan disagree, the code is right.

| Step | Status as built |
|---|---|
| 1 | Built: the engine suites run in OpenHoD form; the `api 1` transcripts are unchanged |
| 2 | Built: `Mod.api`, `kApiVersion` 2 on OpenHoD, values, `hod.item`, `hod.character`, `kinds\game_names.txt` |
| 3 | Built: every call and field of appendix A (gaps below) |
| 4 | Built: events, filters, whose a handler is (`bh_values_events.h`), WebAssembly. Its review found one MAJOR (see "own items") |
| 5 | Built: `hod.store`, `hod.shared`, `hod.stage_uuid`, `{shot = ...}`, `item_text_str` |
| 6 | Landed 2026-12-20 (7aca844): `hod.net` by UUID, for every script mod (see "Step 6 as built") |
| 7 | Built in the tools: `mod2check` writes `api 2` and the mod's UUID, `behaviourmod` refuses `api 2` without the stamp, level scripts, the name checks and the autocomplete. The stamp `script-values` itself is in the fork's `host.h` |

**Differs from the plan**

- **Level scripts** use the script line `--@api 2` in the Lua text (`tools/hodlib/levelscript.py`), not a manifest key `"api": 2`. A script
  without the line stays `api 1`. So no package or project format changes. A build without the stamp leaves an `api 2` level script out.
- **Own items' events reach other characters' scripts.** A cast, use or pickup of an item the mod itself adds is heard whoever plays,
  unless a `character` filter is written. Without it a script that one character lists made the game refuse the item to every other
  character (the step 4 review's MAJOR finding).
- **No game API number was needed.** The game API (section 4) did not change for this work; nothing takes number 26.
- **An item value's index is always 1,** not its item type, so making a value never needs the game's type table. An item id takes 25 bits in
  WebAssembly (extension ids end below `0x1100000`).
- **No second WebAssembly import table.** The compiled tier registers one table for all modules, so imports keep their names and signatures:
  `(kind, index)` becomes `(item value, 0)`, and the fixed moves stay `(9 or 11, index)`. `character` keeps its `api 1` meaning. New
  imports: `item`, `character_value`, `value_str` (both kinds; the plan's `item_str`), `text`, `item_text_str`, `stage_uuid`, `shot`,
  `shared_value`, `shared_set_value`. WebAssembly has no new store import: `store_set` takes the whole value text.
- **`hod.character(uuid)`** gives `nil` for a UUID no installed package or the mod's own characters declare.
- **`Grant.id` stays 16 bits.** `modify_item` in `api 2` never uses the `Grant` table: it asks the mod's `items` file, so neither the 8330
  bound nor the 256-item cap applies. `api 1` keeps both. `behaviour_modify_item` takes extension ids.
- **Whose a handler is** (the plan's step 10 only mentioned it): a handler belongs to the script file that contains the `hod.on` call,
  whoever calls the function. A script no character lists hears everyone, as in `api 1`. `{character = "any"}` asks for every player.
- **Step 4 choices:** a fixed move keeps `e.index`, and its filter is `{kind = "union", index = n}`. An empty filter raises. `character` in a
  filter works for `cast`, `item_use`, `pickup`, `spawn`, `remove`, `death`, `revive`, `hit`, `mp_gain`, `room_changed` and the grab events.
  Item type 15 is named `"other"`. A listed WebAssembly module hears only its characters' players.
- **`hod.shared` keeps the value itself** (it lives only as long as the run), not the text `hoditem:<uuid>`, so any string is allowed there.
  `hod.store` uses the text as planned.
- **`mod_uuid <32 hex>`** in `behaviour.txt` (`api 2`): the mod's UUID, so `hod.text` works with mod saves off.
- **Gaps of step 3 left:** an extension martial art's text is stored but not shown (arts 2221-2320 only); old limits that
  `api 2` still meets (an index above 65535 in four option tables, `weapon_clip` and `modifier`; 256 rows of menu items; 16 preloaded shots
  a stage); `{shot = ...}` is untried because format 2 reads no shots yet.

## 1. Decisions

1. **A mod's `api` line picks the form.** The fork's engine takes `api 1` and `api 2`; the proxy keeps 1. Each call asks its own mod
   (`Mod.api`), so both kinds run side by side. `api 1` code paths are not edited, only bypassed.
2. **Item and character values are handles.** Scripts already hold players and enemies as light userdata with a kind in the low byte
   (`bh/bh_handles.h`, `handle_pack`). Two new kinds join them. `==` and use as a table key then work with no extra code, nothing is
   allocated, and Lua refuses arithmetic on them.
3. **Item events give one table in `api 2`:** `function(p, e)`, with `e.item`, as in the design's example. Other events keep their arguments.
4. **WebAssembly keeps every event signature.** Where `api 1` passes (kind, index), `api 2` passes (item, kind).
5. **Limits grow only on OpenHoD** (`HOD_FORK_HOST`). 256 script mods is the new ceiling. Mod masks are widened first, because raising
   the count alone sends events to the wrong mod.
6. **Engine edits go into `tools/hodproxy` first** and reach the fork with `sync_behaviour.py`. Functions only OpenHoD has go into
   fork headers, as `bh_spawn.h` does.

## 2. The values (part A core)

New fork header `fork/behaviour/bh_values.h`, included where `bh_itemext.h` is, plain C++ with resolvers set by `bh_host.cpp`.

**Packing** [new]. `lm_to_handle` (`bh/bh_lua.h:457`) wants a non-zero index and generation, and both forms give that.

| Value | Kind byte | Index (24 bits) | Generation (32 bits) | WebAssembly i32 |
|---|---|---|---|---|
| Item | `K_ITEM` | its item type, 1-15 | its item id this start (stock or extension) | `0x40000000 \| id` |
| Character | `K_CHARACTER` | its place in the character list below | 1 | `0x60000000 \| place` |

- An item id is always below `0x1100000` (`fork/items/items.h`: `0x10000 + (type << 20) + 20 bits`), so it fits. No WebAssembly
  number a mod could write by habit (0-8330, 12-15, 0x60F) carries the tag, so a bare number always traps.
- Both kinds go after `K_DATA` in `enum Kind` (`bh/bh_handles.h`). They have no slot in the handle table: `handle_get` must never be
  asked about them, and `hod.exists(v)` answers true. The WebAssembly `exists` and `kind` go through `handle_of_wasm`, so they get a test for the two tags first. A player or enemy handle
  can't look like an item there before its slot was used 16,384 times. `kKindNames` and `fmt_handle` (`bh_api.h:1337`) need the two names.
- **A character is not packed as its run id.** A mod character can have no run id yet, or get one later (`bh_charuuid.h`). The
  character list is append-only: places 1-16 are the official characters, and 17 up are UUIDs, added when first named. Its run id is asked
  at each use (`g_run_of_uuid`). No run id now: the call answers as for a character that isn't there.

**Finding one by name.** `hod.item(x)` and `hod.character(x)` take:

| x | Looked up in |
|---|---|
| a local name (`"whip"`) | the mod's own `items` / `characters` data file, which the Mod Loader already writes each start (`bh_game_api.h:1350` reads it) |
| a UUID | OpenHoD's identity registry, `ids::IndexOf` (`fork/ids/registry.h`) |
| `"game:weapon/confodere"` | the new file `kinds\game_names.txt`, then the registry |
| a player (characters only) | today's `hod.character(p)`. In `api 2` it gives a character value; `.id` is the local name that `api 1` returns |

- `game_names.txt` [new]: the Mod Loader writes it from `tools/hodlib/game_names.json` at a start with an `api 2` mod on. One line per name,
  `<kind>/<name> <uuid>`, sorted, with first line `gamenames 1`. The engine keeps it in one sorted block and uses a binary search. It is a data
  file so the frozen list has one home.
- Nothing found: `hod.item` gives `nil`. A call that is handed a name directly raises `no item named "..."`, since a typo should not be silent.
- `hod.item` gives `nil` for an item that isn't there, and a table key set to `nil` is no key: `filter = {item = hod.item("typo")}` would hear every cast. So the docs and examples hand
  the **name** to filters and claims (`filter = {item = "whip"}`), which raises.
- Fields, through `handle_field_get`: `.name` (in the game's language), `.uuid`, `.kind` (a name in `hod.item_kinds`), `.official`, `.id` (local name or nil).
- `hod.data("items")` and `hod.data("characters")` raise in `api 2`, naming `hod.item` / `hod.character`, and the WebAssembly `data*` imports trap for them. The
  engine still reads both files.

**One parser for all calls** [new], in `bh_values.h`:

```cpp
struct ItemArg { uint32_t id; int type; int64_t index; };
// api 2 only. idx: an item value, or a name. Raises (the caller's script line is added by luaL_error).
ItemArg lua_item(lua_State* L, int idx, const char* fn);
int     lua_character(lua_State* L, int idx, const char* fn);   // a run id or 1-16; 0: not there now
const char* wasm_item(int32_t v, ItemArg* out);                 // nullptr: good, else the trap text
```

### What a bare number gets in `api 2`

| Where | Result |
|---|---|
| Lua, an item | error `main.lua:12: hod.equip: an item is a value or a name, not a number (got 1571). Use hod.item("<name>")` |
| Lua, a character | the same with `hod.character("<name>")` |
| Lua, `(kind, index)` where an item belongs | the same error; the kind word alone stays allowed in filters |
| Lua, filter key `index`, or a number as filter key `kind` | error naming `filter = {item = ...}` or `{kind = "<name>"}` |
| WebAssembly | a trap with the same words and the import's name |

An error in a handler turns the mod off for the start, as every script error does today, and the line is in its log. `luaL_error` adds the script's
file and line by itself (`luaL_where(L, 1)`, `bh/lua/lauxlib.c:238`), because the raising function is C and its caller is the script **[code]**.
**Still numbers in `api 2`:** amounts, player numbers, equipment slot numbers (names work too), the game's own states, motions and buttons,
rooms and cells, and frames of the mod's own art.

### Proof that `api 1` is unchanged

1. **By construction:** every edit has the shape `if (mod.api >= 2) { new } else { today's lines, not touched }`. The review checks that no
   removed line in the diff belongs to an `api 1` path.
2. **The engine's own suites, in both forms.** They also compile as OpenHoD **[run]**: with `-DHOD_FORK_HOST=1`, `bh_itemext.h` and seven
   stand-in functions, the loader suite gave 82 ok / 0 failed, events 351 / 0, and game 1094 / 17. The 17 have not been looked into one
   by one. Step 1 makes this a lasting suite and records its result before any other edit; afterwards the same checks must pass.
3. **A transcript test** [new]: one `api 1` mod makes every call of appendix A with good, edge and bad arguments and logs each answer, each event's
   arguments and each error text. Its log on the commit before step 2 is kept as `golden/api1_calls.txt` and compared byte for byte from then on.
4. `hod.api` gives the mod's own number, so an `api 1` script still reads 1. Today `api_open_lua` pushes a constant (`bh_api.h:1681`).

## 3. The calls in their new form

Appendix A has every call with its line. `item` below is an item value or a name, `who` a player, a character value or a name.

| Today | `api 2` |
|---|---|
| `hod.equip(p, slot, id)` | `hod.equip(p, slot, item)`, `nil` to empty; `slot` a name or 0-14 |
| `hod.owned(p, id)`, `(p, kind, index)` | `hod.owned(p, item)` |
| `hod.saved_equip(character, slot)` -> id | `hod.saved_equip(who, slot)` -> item or nil |
| `hod.modify_item(p, id, n)`, `(p, kind, index, n)` | `hod.modify_item(p, item, n)`, still only the mod's own items. `Grant.id` becomes `uint32_t` (`bh_mod.h`), the check at `bh_game_api.h:1365` goes through `item_id_ok` |
| `hod.item_text(id, text_id)`, `hod.item_name(id, x)`, `hod.menu_footer(id, ..)` | `item`, and a string or `hod.text("<key>")`. Extension ids work |
| `hod.menu_text("martial.<n>", ..)` | `hod.menu_text(item, text)`, a martial art. The row key becomes the item id, so arts past 63 work too (`menu_slot_of`, and the range test in `behaviour_martial_rows`, `features.h:5952`) |
| `hod.claim_skill{kind, index}`, `hod.cast_skill{kind, index}` | `{item = ...}` |
| `hod.mastery(who, kind, index)`, `hod.add_mastery(p, kind, index, n)`, `hod.skill_power(p, kind, index, lv)` | `(who, item)`, `(p, item, n)`, `(p, item, lv)` |
| `hod.modifier{stat = "atk", weapon = n}`, `{stat = "subweapon_cost", item = id}` | `{..., item = item}` for both |
| `hod.cast_skill{kind = 9 or 11, index}`, `claim_skill` the same | `{kind = "weapon_skill" or "union", index = n}`: no items, see below |
| `hod.weapon_clip(p, clip, weapon)` | `(p, clip, item)`, a weapon |
| `hod.preload_shot(cat, id)`, `hod.spawn_shot(s, {kind, id})` | `hod.preload_shot(item)`, `{item = ...}`; a shot of the mod's own by its name, `{shot = "<name>"}` |
| `hod.enemy_shot(e, {id, category})` | `{shot = "<name>"}`, or `{item = ...}` |
| `hod.menu_value(name, v, character)` | the third argument is `who` |
| `hod.get(p, "equip.N")`, `p.equip` | an item value or nil; `"equip.main_hand"` works too |
| `p.character`, `hod.get(p, "character")`, `"seat"` | a character value; `seat` raises and names `p.character` |
| `character` in `hod.on` filters, `claim_skill`, `hurt_rule`, `state`, `menu_palette` | a local name as today, or a character value. One that isn't this mod's own raises, as an unknown name does today |
| `hod.menu_draw{screen}`, `menu_draw_clear` | unchanged: they take the screen's name, which is what `e.screen` gives |
| `get_num` (WebAssembly) of `equip.N`, `character` | the value's i32 as a number; `seat` traps |
| filters `kind`, `index` on `cast`, `cast_preload`, `cast_fire`, `item_use`, `pickup` | `filter = {item = ...}`, or `{kind = "<name>"}` |
| `hod.stage()` | unchanged, plus `hod.stage_uuid()` |
| `hod.text(key)` | new: the mod's `text_keys` entry, over the existing `kinds\text_keys.txt` |

**Slot names** are the design's (section 12): `main_hand`, `off_hand`, `head`, `body`, `arms`, `feet`, `accessory_1`, `accessory_2`, `skill` to
`skill_4`, `special`, `enchanted`, `item`. Their numbers come from `hodmod2.py`, so a test compares the two lists.

**Pickups with no item.** Money, hearts and type 15 have `e.item = nil` and `e.kind` (`"money"`, `"hearts"`; type 15 gets a name in step 4), so a filter for them uses the kind.

**Casts with no item.** Cast kinds 9 (`weapon_skill`) and 11 (`union`) are no items. Their events have `e.item = nil` and `e.kind` as a name. Claiming
one takes `{kind = "union", index = n}`, as these are the game's own fixed moves. This is the only `index` left in `api 2`.

**Three lists of kinds.** A cast kind (1-11), an item kind (1-15) and the game's shot category (0-11) are different numbers for the same thing. `cast`, `cast_preload`,
`cast_fire` and `mastery` carry the first, `item_use` and `pickup` the second; `preload_shot`, `spawn_shot` and `enemy_shot` take the third. One table in `bh_values.h` turns an item's type
into the other two (`cast_kind_of`, `game_skill_kind` and `item_kind_of` are today's sources), and its test covers every kind. `subweapon_cost` and `equip` carry the item id itself.

**Mod items past a kind's stock range** have large ids but small indexes (the index within the kind goes on counting). So calls that pass an index on (`cast_skill`, `claim_skill`, `skill_power`,
`preload_shot`, `add_mastery`) need only the parser, and `GF_ADD_MASTERY` already reaches the fork's own mastery store (`openhod_items_sub_8245D008`). Calls that pass the **id** on have bounds
to lift for `api 2`: `modify_item` (`grants_config`, `Grant.id`), `item_text`, `item_name`, `menu_footer` (`menu_item_arg` returns 16 bits), and `modifier`'s `item`.

**Events** [new]. `e` is made in `lm_tramp_handler` (`bh_api.h:371`), which is already inside the protected call, so making a table there is allowed
and queued events get it as well. Return values don't change.

| Event | `api 1` arguments | `api 2` |
|---|---|---|
| `cast` | p, kind, index, level | p, `{item, kind, level}` |
| `cast_preload` | p, kind, index | p, `{item, kind}` |
| `cast_fire` | p, kind, index, level, x, y, dir | p, `{item, kind, level, x, y, dir}` |
| `equip` | p, slot, id | p, `{slot, item}`, slot as a name |
| `item_use` | p, kind, index, how | p, `{item, kind, how}` |
| `pickup` | p, kind, index, x, y, src | p, `{item, kind, x, y, src}` |
| `subweapon_cost` | p, id, cost | p, `{item, cost}` |
| `mastery` | p, kind, index, points | p, `{item, kind, points}` |
| `menu` | screen, character | `{screen, character}`, screen as a name; `character` can be nil |

A filter's `item` is turned into today's kind and index when `hod.on` runs (`api_on`, `bh_api.h:281-292`), in a copy of the filter table. The error for a written
`index` looks at the script's own table, before that. `cast_match`,
`item_match` and the busy-mod answers (`fkind`, `findex`) then work unchanged.

**WebAssembly.** An `api 2` module is linked against a second table of replaced imports (same names, new signatures); the rest of `kImps` is shared. New
imports: `item(ptr, len) -> i32`, `character(ptr, len) -> i32`, `item_str(v, field, buf, n) -> i32`. `tools/hodlib/wasmcheck.py` (the import
list near line 114) takes the api number, and `manifest_text` passes it on.

**`hod.store` and `hod.shared`.** An item is kept as the text `hoditem:<uuid>`, a character as `hodchar:<uuid>`. That fits the store's flat tables
(`sl_scalar`, `bh_store_api.h`). Reading gives the value back. If it isn't installed this start, `get` gives `nil, "not installed"` and the stored
text stays. In `api 2` a mod's own string starting with either word is refused. Old stores that hold numbers are the author's to convert, with
`hod.store.version`.

**Step 6 as built (2026-12-20).** For every script mod, `api 1` too, level scripts included. The text below is the plan.
- **Numbers.** Each PC gives its mods their own 15-bit number at load: the id's hash, or the next free one when another mod has it (the log says so).
  `bh_loader.h` `net_tag_give`. The HoD proxy's own form is unchanged: there two ids with one hash still get each other's messages.
- **Table.** Each PC sends the others {number, UUID, id} of its script mods on the side channel (kind 10, `src/online/game/modsync.*`) before the
  chapter table. The receiver turns the sender's number into its own before the engine sees the record (`records_ids.h` `MapMod`). This covers
  messages and the state, held and stream records of script characters.
- **Which mod is the same:** UUID and id; else a UUID that only one mod on each side has; else the id, unless both have a UUID (a `mod_uuid` line).
- **Left out:** a record of a mod that isn't here, or whose sender's table isn't whole yet when one of our mods has that number. The first
  message of a missing mod gives one notice on each of the two PCs.
- **Online protocol 11:** a build with another protocol is refused at the join.
- **The old HoD proxy can't meet OpenHoD online** (Opus max review 2026-12-20). OpenHoD only takes peers of its own protocol and version, so
  a game on the older PC build, with or without the proxy, never shares a room with it. An OpenHoD game that still has the proxy's
  `dxgi.dll` beside it can join, but runs no script mods: it sends an empty table and the others are told which mods it lacks. (Its own mod host stays off, `host.cpp`
  `kOffProxy`, and the proxy hooks only a game that imports `rexruntime*`, `hodproxy.cpp` `patch_exe`: OpenHoD's exe imports none since its
  runtime was split into rex*.dll files. The proxy did load on the fork build of 2026-12-12, C-proxy-hubmasks-fork-boot.)
- **Not built:** an item as a message's value (it needs 25 bits, a value has 16): send an index into the script's own list.

**`hod.net` (the plan).** Today the mod is a 15-bit hash of its id (`bh_net.h:67`), carried in the game's own spawn event. New for `api 2` mods: the sender sends its own
number for the mod, and a table of mod UUIDs tells the other PC which mod that is. `src/online/game/idsync.h` does this for items and
characters already, so mods become a third `Content`. An item in a message goes in the sender's numbering and is mapped the same way; it needs 25 bits, and a message's value is 16 bits
today (`api_net_send` takes 0-65535).
**[open]** Whether the spawn event carries 32 bits to the other PC. If not, use the side channel `idsync` uses. This step changes the online
protocol, so it needs the next protocol number. `api 1` mods keep the hash, and the engine logs a clash of two hashes at load.

**Level scripts** are written with `behaviourmod.API` (`levelscript.write`, called from `start_level_scripts` in `modloader.py`), so that constant must not simply become 2.
A level saved from now on gets `"script": {"lua": ..., "api": 2}`; one without the key keeps 1.

**Mod Loader.** `mod2check._behaviour` (`tools/hodlib/mod2check.py:153`) writes `"api": 2`. No released build runs format 2 mods, so nobody is
affected. `behaviourmod.parse_block` refuses 2 for a build without the stamp `script-values` (`fork/host.h` `kFeatures`).

## 4. Game API

Appendix C has every command and answer. All of it is in `fork/api/`.
- Commands that still take only numbers get the `id` argument type (number or UUID, `ResolveIdArg`, `api_ext.cpp:77`): `player.equip`, `player.cast`,
  `save.give`, `save.mastery`, `save.set_equipment`, `save.cleared`, `save.set_cleared`.
- `ItemArg` (`api_commands.cpp:153`) and `ReadItem` (`api_reads.cpp:666`) are two copies of one check: make them one.
- Answers get a `uuid` beside each number. Numbers stay. No reader in the main repo compares whole answers, so added fields are safe.
- Newest version + 1 at merge time (`api.toml:35`), then `gen_api.py`.

## 5. Shanoa's weapon gate

**Answer to "can a glyph weapon be told from a plain one?" Yes, from its table row.** The test is `class` 19 (record +0x04) and no art for Shanoa (sprite word at record +0x64 is
`FFFFFFFF`, and no art files of its own). Over all 145 official weapons that gives exactly Lapiste 133, Pneuma 134, Dextro Custos 137 and Sinestro Custos 138 **[run]**, read from the
weapon tables. Class 19 alone also takes her rapier, Confodere 15, so both halves are needed. No sword, knife, axe, spear or whip has class 19. The game's menus read the class and its
weapon code reads the sprite word, but her module reads neither, so the rule is OpenHoD's, not the game's. Evidence: `SHANOA_GLYPH_WEAPON_FACTS.md`, in the coordinator's notes folder.

**What the code does** (appendix C, "The gate"). The design's rule, "every mod weapon passes", would break plain swords: a weapon that passes gets no melee hitbox.

| Weapon on Shanoa | Motion (X / Y, standing) | Melee hitbox | After the motion |
|---|---|---|---|
| Confodere 15 | 109 / 115, the rapier thrust | yes | nothing |
| Bare Knuckles 121 | 109 / 115 | no | a sound, no shot |
| 133, 137, 138 | 73 / 79, the cast pose | no | a cast of the weapon's index, voice 30 |
| Pneuma 134 | 85 / 91 | no | the same, voice 31 |
| any other, so every mod weapon today | 73 / 79, the cast pose | yes, if it has art for her | nothing |

- So the gate decides **whether** a cast goes out. **Which** shot comes is the exe's choice by index: `sub_8248A0E0` knows 133 and 134, and the DLC shot modules know 137 and 138. A mod
  index fires nothing by itself. The `cast` event does go out, so a script can make the shot, as the glyphs mod does.
- The second small function (`832513A8`) picks the **voice** (30 or 31), not a motion. The comment in `tools/make_hodmods.py` (`SHANOA_GATE_WRITES`) has that wrong.

**The rule [new].** One function in source, `ShanoaWeapon(index)`, used by all five functions, in her own module and in the template copy:

| Weapon | Answer |
|---|---|
| official | what the module itself says, unchanged |
| a mod's, `"glyph": true` on the item, or no key and the row test says glyph | **glyph:** as 138. No swing; the cast goes out; voice 30. A copy of Pneuma is the same: its motions come only with index 134 |
| any other mod weapon | **plain:** as Confodere. Motions 109 / 115 (110 / 116 crouching, 111 / 117 in the air), melee hitbox, swing sound, no cast |

- Today a plain mod weapon plays the **cast pose** (73 / 79). Treating it as Confodere is the change that makes it attack like a weapon. The thrust is the only melee attack in her module, so a
  mod sword thrusts and doesn't slash. A character mod hosted on her can bring its own animation for these motions.
- In the template copy, the states compare with the host's `weapon_index` in the place of 15 (`p.value` in `charmod_ports.inc`). That weapon keeps its answer, and mod weapons join it.

**What it means for a mod author**

| The mod writes | It gets |
|---|---|
| `copy_of` Lapiste, Pneuma or a Custos | a glyph weapon, nothing else to write |
| `copy_of` Confodere, with or without its own art | a plain weapon |
| `copy_of` any sword, or `blank` | a plain weapon. It needs its own `art`: stock swords have no picture or hit box for Shanoa, so without it the thrust hits nothing. The Mod Loader says so |
| a blank or drawn weapon that should shoot | `"glyph": true`. `"glyph": false` is the opposite |

**The shot.** First commit: the gate only; the shot comes from a script on `cast`, and the Mod Loader notes a glyph weapon of a mod without scripts ("shoots nothing without a script").
Second commit: a copy of one of the four (`copy_of` in format 2) fires its original's shot unless a script claims the cast. items.json carries
`"shot_of"`, the original's UUID. The exe's own shot switch `8248A0E0` and its sprite preload `8248B3F0` run on the original's index, and the DLC shot registry's lookup maps the copy
to the original (`items/items_shots.h`). Since the fork's `skill-shots` branch (2026-12-19) copies of the game's skills do the same, by one mechanism for both:
OPENHOD_MOVE_SLOTS.md section 5.4.
**The shot's power [code]:** the shot looks up its power, element and cost by the index its base constructor `82534A18` gets. Lapiste and Pneuma pass a literal 133 / 134, so for a copy
that function gets the copy's index; the Custos modules get the cast's own index already. Another player's game builds the shot from the same cast, with its own number for the weapon.

**Where `"glyph"` goes** (the road `menu_category` takes): `ITEM_KEYS` and the item reader in `hodmod2.py`, `itemslots._decls`, `mod2check.py` (`slots.items`), `itemslots.items_decls`,
`start_item_decls` in `hodmods.py`, `<exe>\hodmods\items.json`, then in the fork `host.cpp` and a small parser beside `items/wcat.cpp`. The check for "own art files" is `HasFiles` in
`items/weapon_files.h` of the `mods-100` branch, so that lands first.

**The ports**
- The template copy's three states exist, with 134 written out in nine places and 15 as `p.value`. They come from `gen_charmod_ports.py`, so the generator changes, not the file; the two small
  functions are added there.
- The official module's five are new ports, as strong definitions in its own CMake target, like `cankick/dllshanoa.cpp`.
- Tests: `test_charmod_ports.cpp` and one like `test_cankick.cpp`. Every official index must match the original in all five functions. Then a mod copy of each of the six weapons, a sword with
  and without art, a blank row, and the key both ways.

## 6. Limits (part B)

**Built differently (2026-12-16, T-recomp-fork-behaviour-mod-caps):** mods, mod masks, save data, chains, added rows, item names and rule
hits have no raised constants but no count at all, stamp feature `script-mods-grow` (instead of `script-mods-256`). `mods.txt` is written
only when the ids pass 32,000 characters. The other rows of this table are T-recomp-fork-nolimit-script-tables.

Appendix B has every limit with its lines. The ones to change, in the order they bite:

| Limit today | Past it | New, on OpenHoD |
|---|---|---|
| `HOD_BEHAVIOUR`, 2,047 characters (`load_mods`, `boot`, `write_mods`, `levelscript.MAX_VALUE`) | no mod loads; the Mod Loader refuses the start | a list file, `behaviour\mods.txt`, one id a line. `HOD_BEHAVIOUR` is `@mods.txt` then. Needs the stamp |
| `kMaxMods` 64 | left out, one log line | 256 |
| 64-bit mod masks (seven functions, appendix B1) | events go to the wrong mod | `ModMask`, four 64-bit words, made from `kMaxMods` |
| `g_store_mods[64]` | no save data, nothing logged | `[kMaxMods]`, and a log line |
| `kSolidStatMods` 64 | not counted | `kMaxMods` |
| `kChainMax` = mods x 64 handlers | handlers skipped, nothing logged; can't happen while a mod has at most 64 | stays mods x 64, about 459 KB for each buffer; the buffers come from the heap at boot |
| 512 added skill rows, 512 item rows | the mod is refused | 8,192 each, found through a table by (kind, index) |
| 16 sound banks | `sound_bank` raises; the mod is refused | 1,024, **after** step 10 |
| 15 voices on Character Select (`mod2check.py`, from the 16 banks) | the character is silent there | one bank loaded for the character under the cursor; no count |
| 64 base motions | the mod is refused | 1,024 |
| 256 item menu rows, 256 menu texts, 64 menu draws | the call gives false | 4,096, 1,024, 256. `menu_value_apply` gathers rows in a stack array of that size (48 KB at 4,096): it gets a buffer of its thread |
| 256 characters with own menu colours (`g_menupal_body`) | the game's colours in its menu rows, nothing logged | 1,024 |
| 32 rules on one hit (claims, damage rules, modifiers) | the rest are skipped in load order, nothing logged | 128, and a log line once |
| 48 enemy declarations | the mod is refused | not here: each copies a game table. Own row if ever needed |

**Why fixed sizes and not lists that grow:** most of these are read without a lock from several threads while mods load or reload. A bigger fixed table keeps that
safe. The largest, the chain buffers, is under 1 MB. `kHostSeats` follows `kMaxMods` and reaches 1,028, below `kSeatCap` (16,388) **[code]**.

**Shared, but big enough:** 65,536 sprites and 65,536 handles. The game's own file table (about 2,030 sprites) and sound lists are the real ceiling behind sprites and banks, and step 10
handles them by loading only what is in use. The engine's frame budget stays: idle mods must not use it, which is step 10 too.

**A test reads these numbers from the source:** `engine_caps` in `tools/modloader/test_char_mods_100.py` finds `kMaxMods`, `kMaxRows`, `g_rows[kMaxRows * n]`, `kMaxBanks` and the 2,047 text by
pattern, and is written to turn red when they grow. Steps 9 and 11 change it with them.

**Not shared, no change:** fills (256), solids, strikes, hurt boxes and traces fill up from live players and enemies. Idle mods make none. The row in TASKS.md
names fills as a shared limit; that holds only for mods that are playing.

**Idle mods must cost next to nothing:**
- `ev_chain` takes every mod's lock before it looks whether the mod wants the event (`bh_events.h:218`). New: each mod publishes an atomic
  event mask and the lock is taken only on a match. The mask is set before the handler count changes and cleared after, so an event is never missed. Lua's `hod.on` sets it after today (`bh_api.h:322`) and the masks are plain words, so both change.
- The timer loop in `ev_global_frame` (`bh_events.h:2552`) does the same at every tick. New: an atomic count of the mod's timers in use, dead ones included, because `timers_run` also
  releases those. The mod's tick count stands still while it has no timer, which nothing can see: a new timer counts from the current value.
- Waiting for locks is capped at 50 ms for each player update over **all** mods (`kWaitUpdateTotalMs`, `bh_modlock.h`). Past it events are queued or skipped, so fewer locks is also what keeps that cap out of reach.
- `ev_vars_purge_all` takes every mod's lock for each object that goes. New: only mods that have used `hod.vars`.
- In `api 2`, a script listed in a character's `scripts` gets player events only while that character plays. The handler asks for more with
  `{character = "any"}`. `api 1` scripts are called as today.
- Sprites and sound banks of a mod with characters load only while one of them is in the party (`behaviour_art_keep`, `features.h`). This comes before the bank
  limit grows: the game's own lists hold 64 banks and 64 load jobs, two jobs a bank, and each bank is queued in every stage today (`docs/research/ENEMY_SOUNDS_RUNTIME.md`).
- The table `behaviour_art_pass` (`features.h:3230`) clears for every draw pass is as long as all sprites together; it gets the length of the sprites in use.

## 7. The Mod Loader's warning

Built 2026-12-15 (step 0): `behaviourmod.script_mods_max` and `over_limit`, `modloader.script_limit`; test `tools/modloader/test_script_limit.py`.

- **The limit is read from the build**, not written down twice: the stamp `script-mods-256` gives 256, no such stamp means 64. The level scripts' cut and
  the new check both ask one function, `behaviourmod.script_mods_max(features)`.
- **Before step 0** nothing counted game mods: the 65th is only named in the engine's log. `levelscript.write` counts, but only to leave level scripts out, with a line on stderr.
- **What counts:** every mod with scripts that is on, in load order, then the level scripts. This is the order the engine loads them in.
- **On the page,** as soon as too many are on: "70 script mods are on, but this OpenHoD build runs 64. These will not run: A, B, C, and 3 more." The full list
  is in the details. Each of those mods gets the note "its scripts won't run: too many script mods are on".
- **At Start:** `Mods.write_behaviour` (`hodmods.py:2243`) trims its list before `behaviourmod.write_mods`, and the same text goes with the start's notes (`save_notes` in `start_setup`,
  `modloader.py:1687`), which the page shows after a start. So the start goes on, and the list handed to the engine holds only the mods that fit, so the engine and the page name the
  same ones. A left-out mod with characters says that its character plays without its own moves.
- It lands first and helps with today's builds too.

## 8. Steps

Each step lands alone, is reviewed, and leaves `api 1` mods as they are. Steps 1-3 and 5 don't wait for each other's landing except where said. "H" is the HoD
repository, "F" the fork.

| # | Step | Needs | Files | Offline test |
|---|---|---|---|---|
| 0 | Mod Loader warning (section 7) | nothing; `modloader.py`, `hodmods.py` free | H `hodlib/behaviourmod.py`, `levelscript.py`, `modloader/hodmods.py`, `modloader.py` | `test_behaviourmod.py`; 70 script mods on, the page names the last 6 and the start lists 64 |
| 1 | OpenHoD form of the engine suites, and the `api 1` transcript | grab work landed | H `tests/harness/build_fork.cmd`, `fork_stubs.inc`, `test_bh_api1.cpp`, `golden/api1_calls.txt` | itself; the 17 differences explained and listed |
| 2 | `Mod.api`, `kApiVersion` 2 on OpenHoD, values, `hod.item`, `hod.character`, `game_names.txt` | 1 | H `bh_handles.h`, `bh_mod.h`, `bh_loader.h`, `bh_api.h`, `bh_lua.h`; F `behaviour/bh_values.h`, `bh_host.cpp`; H `gamenames.py`, `modloader.py` | F `test_values.cpp`: every lookup, `==`, table keys, arithmetic raises, a dormant character |
| 3 | Calls and fields | 2 | H `bh_game_api.h`, `bh_rules_api.h`, `bh_strike.h`, `bh_skill_api.h`, `bh_menuitems.h`, `bh_menutext.h`, `bh_weaponclip.h`, `bh_character_api.h`, `bh_menupal.h`, `features.h` | each row of appendix A: a value, a name, a bare number, an extension id |
| 4 | Events and filters, Lua and WebAssembly; the second import table | 3 | H `bh_api.h`, `bh_events.h`, `bh_record.h`, `wasmcheck.py`, `luanames.py`, `luals/hod_api.lua` | each event in section 3, direct, queued and by claim; a WebAssembly twin |
| 5 | Store and shared values | 2 | H `bh_store_api.h`, `bh_store.h`, `bh_shared.h` | write, restart with other numbers, read; a mod off and on again |
| 6 | `hod.net` by UUID | 2, and the [open] point | F `online/game/idsync.*`, `hod/net/*`; H `bh_net.h` | two engines with different mod orders; `test_idsync.cpp` |
| 7 | Turn it on: stamp `script-values`, `mod2check` writes api 2, level scripts, spec and author docs | 3-5 | H `mod2check.py`, `behaviourmod.py`, `levelscript.py`, `testmods2.py`, docs; F `host.h` | `test_char_mods_100.py` with scripts that use items |
| 8 | Game API | nothing | F `api/*` | `test_api_commands.cpp`, `test_api_core.cpp`, `test_gen_api.py` |
| 9 | Masks, then 256 mods, the list file, stores, solids, rows, menu tables, rule hits; stamp `script-mods-256` | 1 | H `bh_events.h`, `bh_loader.h`, `bh_engine.h`, `bh_store.h`, `bh_solid.h`, `bh_rules.h`, `bh_basemotions.h`, `bh_menu*.h`; H `behaviourmod.py`, `levelscript.py`, `modloader.py`, `test_char_mods_100.py` | 256 small mods: each gets its own events, store, rows and timers; mod 65 and mod 1 never mix. First commit: masks only, with the limit still 64 |
| 10 | Idle mods: event check before the lock, characters' scripts, sprites and banks in use only | 9 | H `bh_events.h`, `bh_timers.h`, `bh_api.h`, `bh_art.h`, `bh_sound.h`, `features.h` | 100 idle mods against 1: time per frame written down; no idle bank or sprite is queued |
| 11 | Sound banks and select voices | 10 | H `bh_sound.h`, `bh_character_api.h`, `features.h`, `mod2check.py`, `test_char_mods_100.py` | 100 characters with a voice each |
| 12 | Shanoa's gate (section 5): the rule and the `glyph` key; then the copies' shots | `mods-100` landed | F `chars/gen_charmod_ports.py` and its output, a new port file, `CMakeLists.txt`, `modules_game.cpp`, `host.cpp`, `items/`, `run_tests.cmd`; H `hodmod2.py`, `itemslots.py`, `mod2check.py`, `hodmods.py`, docs | section 5; `testmods2.py` for the key |
| 13 | The kit | 7, 11, 12 | H `work/fork_script_values/` | `run --check` |

**Order:** 0 and 8 can start now, if their files are free; 12 when `mods-100` has landed. Then 1, 2, 3, 4, 5, 7, 9, 10, 11, 6, 13. One session does 1-5 and 7, since they share the `bh_*.h` files. A second
one may do 8 and 12 beside it. Step 9 edits the same files, so it follows.
**Models:** Opus medium for 2, 4, 6, 9, 10 and 12. Sonnet can apply step 3's pattern call by call once the first three calls are done, and do 0, 5, 7, 8 and 13.

**First hour of step 1:** copy `test_bh_loader.cpp`, `test_bh_events.cpp` and `test_bh_game.cpp` unchanged into one build that adds
`-DHOD_FORK_HOST=1 -DNOMINMAX -include <fork>/src/hod/behaviour/bh_itemext.h`, the fork's `items/items.cpp`, and the harness's Lua and wasm3 objects. The engine
headers must be the fork's vendored copy, since they reach fork headers by relative path. The stand-ins are `level_boot` (loader suite only), `spawn_lines_publish`,
`api_clear_stage`, `api_spawn_enemy`, `api_spawned`, `wapi_spawn_enemy` and `wapi_spawned`, plus what the grab branch adds (`enemy_info`).

## 9. Branches that aren't merged yet

| Branch | What it changes here |
|---|---|
| `mods-100` (`d2d4fee`) | No engine file. Adds `OwnerOf` and game characters to `ids/registry.h`, weapon art, icons and loot. Steps 2 and 7 use its registry and step 12 its art check, so it should land first |
| `mix-mechanics` (`7cba077`) | `bh_character.h`, `bh_character_api.h`, `bh_mod.h`, already in HoD main. In the fork `bh_charuuid.h`, `bh_host.cpp`, `modules.h`, `modules_game.cpp`, `CMakeLists.txt`: the same files as steps 2 and 12 |
| `enemy-grab-calls` (`3422cc1`) | `hod.enemy_info` in `bh_api.h`, `bh_boxes.h`, `bh_loader.h`, `bh_reload.h`, `bh_strike.h`. It gives an enemy's `uuid` and `record`, so part A needs nothing for enemies. Step 3 of the grab adds up to 5 events; the event mask has 64 bits and 45 are used (`EV_COUNT`, `bh_lua.h:285`) |

## 10. The kit

`work/fork_script_values`, a custom flat level with one penned enemy, started with `--play`. Reads, not looks, except the last.

| Case | Passes when |
|---|---|
| S1 | an `api 2` mod's own weapon past index 138 is equipped by name, and `p.equip` gives the same value back |
| S2 | its subweapon is cast: `e.item` equals `hod.item("...")`, mastery goes up for that item only |
| S3 | on Shanoa and on a character hosted on her, a mod copy of Lapiste raises `cast` with that item and its script's shot hits; a mod sword with its own art hits with the thrust and raises no `cast` |
| S4 | `hod.store` keeps the item; after a start with another mod order it is the same item |
| S5 | a bare number turns the mod off, with the call and the line in its log |
| S6 | an `api 1` mod beside it behaves as before |
| S7 | 100 script mods on: all load, the played character's script runs, frame time with 100 and with 1 is written down |

Game testing is stopped, so the kit goes to `run --check` only and stays owed in `TEST_STATUS_INDEX.md`.

## 11. Not known yet

- Whether the game's spawn event carries 32 bits online (step 6).
- Whose attack value a copied glyph weapon's shot uses (step 12, second commit).
- What the 17 differing checks of the game suite come from (step 1).
- Frame time and memory with 100 real script mods: nothing has been measured.

**For the user, not blocking:** a mod's plain sword on Shanoa thrusts like her rapier, because her module has no slash (section 5). The other open points are facts to look up.

## Appendix A. Every call, event and field that carries an item or character number

Engine lines are HoD `b6047d57`; each has its function's name, so search for the name when a line has moved. `G` `bh_game_api.h`, `S` `bh_strike.h`, `M` `bh_menuitems.h`,
`R` `bh_rules_api.h`, `K` `bh_skill_api.h`, `A` `bh_api.h`, `E` `bh_events.h`, `C` `bh_character_api.h`, all in `bh/`. WebAssembly arguments follow the Lua ones; the
import table is `kImps` in `api_link_wasm` (`A:2196`), the Lua table `kFns` in `api_open_lua` (`A:1557`). 176 Lua names, 191 imports and 44 events were
gone through one by one; what is not here carries no item or character. The new forms are in section 3.

### A1. Calls

| Call | Lua | WebAssembly | Takes today |
|---|---|---|---|
| `hod.equip` | `api_equip` G:1332 | `wapi_equip` G:1899 | slot 0-14; item 0-8330 or an extension id (`item_arg` G:1325, `item_id_ok` G:1312) |
| `hod.owned` | `api_owned` S:444 | `wapi_owned` S:694 | item as above, or kind 1-15 and index 0-65535 |
| `hod.saved_equip` | `api_saved_equip` S:469 | `wapi_saved_equip` S:707 | character 1-16 or a run id (`char_num_ok`, `bh_mod.h:49`); slot. Gives an item id |
| `hod.modify_item` | `api_modify_item` G:1397 | `wapi_modify_item` G:1920 | item 1-8330 only, or kind and index; the mod's own items (`grants_config` G:1350, `Grant` `bh_mod.h:72`) |
| `hod.item_text`, `item_name`, `menu_footer` | `api_item_text` M:144, `api_item_name` M:155, `api_menu_footer` M:179 | `wapi_item_text` M:195, `wapi_item_name` M:216, `wapi_item_name_text` M:225, `wapi_menu_footer` M:204 | item 0-8330 only (`menu_item_arg` M:137, returns 16 bits); a text id |
| `hod.menu_value` | `api_menu_value` M:329 | `wapi_menu_value` M:363 | character 0-16 or a run id |
| `hod.menu_text` | `api_menu_text`, `menu_slot_of` (`bh_menutext.h:101`, `:30`) | `wapi_menu_text` `:119` | `"martial.<0-63>"` |
| `hod.modifier` | `api_modifier` R:614 | `wapi_modifier` R:979 | `weapon` 0-65535 (R:671), `item` 1-65535 (R:676), ability 1-43 or a name |
| `hod.weapon_clip` | `api_weapon_clip` (`bh_weaponclip.h:68`) | `wapi_weapon_clip` `:90` | clip; weapon row 0-65535 |
| `hod.mastery` | `api_mastery` S:506 | `wapi_mastery` S:720 | player or character number; kind; index 0-65535 |
| `hod.add_mastery` | `api_add_mastery` G:1294 | `wapi_add_mastery` G:1878 | kind; index 0-65535 |
| `hod.skill_power` | `api_skill_power` G:1423 | `wapi_skill_power` G:1945 | kind; index; level |
| `hod.cast_skill` | `api_cast_skill` K:180 | `wapi_cast_skill` K:345 | kind 1-11; index 0-65535 (kind 10: the martial art) |
| `hod.claim_skill` | `api_claim_skill` R:431 | `wapi_claim_skill` R:823, `wapi_claim_skill_character` R:1059 | kind 1-11; index; `character` a local name |
| `hod.preload_shot` | `api_preload_shot` G:1579 | `wapi_preload_shot` G:1600 | category 0-11 (the **game's** kinds, not the cast kinds); id 0-65535 |
| `hod.spawn_shot` | `api_spawn_shot` G:558 | `wapi_spawn_shot` G:826 | kind 0-11 (the game's); id |
| `hod.enemy_shot` | `api_enemy_shot` G:360 | `wapi_enemy_shot` G:705 | id; category 0-11 (the game's) |
| `hod.on` filters | `api_on` A:206, `filter_key_ok` A:83 | none: `wapi_on` A:2038 takes no filter | `kind`, `index`; `character` a local name |
| miss answers | in `api_on` | `wapi_on_miss` A:2104 | kind and index of the filter |
| `hod.character` | `api_character` C:1119 | `wapi_character` | gives a local name |
| `hod.state`, `hod.hurt_rule`, `hod.menu_palette` | `api_state` C:912, `api_hurt_rule` C:1052, `api_menu_palette` (`bh_menupal.h:230`) | `wapi_menu_palette` `:256`, `hod_state` | a local name of the mod's own character (`char_arg` C:861) |
| `hod.data` | `api_data` A:885 | `data`, `data_num`, `data_len`, `data_str`, `data_key` | `items` and `characters` hold kinds, indexes, ids |
| `hod.mod_characters` | `api_mod_characters` (`bh_sound.h:559`) | none | gives UUIDs already: unchanged |
| `hod.spawn_enemy`, `hod.enemy_info` (grab branch) | fork `bh_spawn.h`, `bh_enemyinfo.h` | the same | names and UUIDs already: unchanged |
| `hod.net.send` | `bh_net.h` | `net_send` | a value 0-65535; the mod as a 15-bit hash (`net_mod_tag` `:67`) |

### A2. Fields

| Field | Where | Today |
|---|---|---|
| `p.character`, `hod.get(p, "character")` | `kPlayerFields` G:62, `handle_field_get` G:949, `api_get` G:913 | 1-16 or a run id |
| `hod.get(p, "equip.N")` | `player_field_of` G:79 | an item id. `p.equip.N` does not exist today, so `p.equip` is new |
| `p.seat` | `char_extra_of` C:1755 | a seat number or a run id |
| the same through `get_num` | `wapi_get_num` G:1745 | a number (f64). `api 2`: the value's i32 as a number, exact in f64 |

Enemies and shots have no such field; a shot's own category and id can't be read.

### A3. Events

`emit_push` (A:336) hands the arguments to Lua, `ev_wasm_run` (E:273) to WebAssembly.

| Event | Arguments made in | Carries |
|---|---|---|
| `cast`, `cast_preload` | `cast_args` E:1612, `ev_cast_notify` E:1641, `ev_cast` E:1667 | cast kind 1-11, index, level |
| `cast_fire` | `ev_cast_fire` E:1711 | kind, index, level, x, y, dir |
| `equip` | `ev_player_changes` E:2217 | slot 0-14, item id |
| `item_use` | `item_args` E:1793 | item kind (always 13), index, how |
| `pickup` | `item_args` E:1793 | item kind 1-15, index, x, y, source |
| `mastery` | `mastery_args` E:1557, `ev_mastery_cast_kind` E:1583 | **cast** kind 2, 6, 7 or 8, index, points |
| `subweapon_cost` | `subcost_args` E:1435 | item id, cost |
| `menu` | `ev_menu` E:1953 | screen code 0-7, character or nil |

Filter tests: `cast_match` A:581, `item_match` A:602, `menu_match` A:626. The cast kinds and the item kinds are two different lists (`cast_kind_of` A:130,
`item_kind_of` A:150), so a handler's item value has to be made with the right one for its event.

### A4. Lines in `behaviour.txt`

`row`, `item` and `character` (all read by `manifest_parse`, `bh_loader.h:357`) hold numbers. The Mod Loader writes them new at each start, so no author sees them: unchanged. In the
`characters` data, `commands` (martial art numbers) and `menu_column` can't be written in a format 2 mod's scripts block today (`mod2check._behaviour` passes
only name, host, scripts and motions).

## Appendix B. Every limit that all mods share

`L` `bh_loader.h`, `E` `bh_events.h`. The values are the same on OpenHoD today: the fork's copy of these files is the same text.

### B1. The number of installed mods counts

| Limit | Where | Past it today | Plan |
|---|---|---|---|
| 2,047 characters of mod ids | `load_mods` L:1370 (buffer `:1389`), `boot` `bh_engine.h:81`; `write_mods` `behaviourmod.py:2062`; `MAX_VALUE` `levelscript.py:29` | no mod loads; the tools refuse the start before that | list file |
| 64 mods, `kMaxMods` L:59 | check in `load_mods` L:1428 | the mod is left out, one log line. Nothing in the tools counts game mods | 256 |
| `kHostSeats` L:62 = 4 + mods x 4 | `seat_take` (fork `bh_charuuid.h`), `g_seat` `charhost.h:146` | the character gets no seat, no log | follows `kMaxMods`: 1,028 |
| mod masks, 64 bits | `ev_queue_left` E:175, `ev_chain` E:218, `ev_run` E:345, `ev_store_deliver` E:509 (`left` and `pending`), `ev_player_events` E:542, `ev_menu` E:1953, `ev_player_emit` E:1996 | mod 65 counts as mod 1 | `ModMask` |
| `g_store_mods[64]` | `bh_store.h:1455`; check in `load_mods` L:1453 | the mod's saved data is never read or written, no log | `kMaxMods`, log line |
| `kSolidStatMods` 64 | `bh_solid.h:38`; `solid_fill` `:95`, `solid_report` `:198` | not counted | `kMaxMods` |
| `kChainMax` E:38 | `ev_chain`, `ev_decl_chain` E:2033, `ev_chain_buf` E:486, `s_chain` in `ev_run` E:347 | cut off without a log; not reachable while a mod has at most 64 handlers | follows `kMaxMods` |
| 512 skill rows, 512 item rows | `g_rows` `bh_rules.h:442`, `g_item_rows` `:458`; `rules_add_row` `:475`, `item_row_add` `:468`; refusal in `load_one_in` L:962 | the mod is refused | 8,192 each |
| 16 sound banks, `kMaxBanks` `bh_sound.h:57` | `sound_bank_add` `:84`, `char_select_voice` C:496, `behaviour_banks_keep` `features.h:1194` | `hod.sound_bank` raises, or the mod is refused | 1,024, after step 10 |
| 15 select voices | `SELECT_VOICES` `mod2check.py:35`, `Start._voices` | the character is silent on Character Select, with a note | no count |
| 48 enemies and shots | `kMaxEnemyDecls` `bh_enemies.h:23`; `load_one_in` L:1123 | the mod is refused | unchanged (section 6) |
| 64 base motions | `bh_basemotions.h:25`, `base_motion_add` `:50` | the mod is refused | 1,024 |
| 256 item menu rows | `bh_menuitems.h:28`, `menu_item_set` `:51`, stack copy in `menu_value_apply` `:288`, `behaviour_text_lookup` `features.h:5559` | the call gives false | 4,096 |
| 256 menu texts | `bh_menutext.h:17`, `menu_text_set` `:53` | the call gives false | 1,024 |
| 64 menu draws | `bh_menudraw.h:30`, `menu_draw_set` `:56`, copy in `behaviour_menu_draw` `features.h:5602` | the call gives false | 256 |
| 256 characters with own menu colours | `g_menupal_body` `bh_menupal.h:44`, `menupal_uuid_body` `:45` | the character keeps the game's colours in its menu rows, no log | 1,024 |
| 32 rules on one hit, `kMaxRuleHits` E:757 | `ev_claims` E:789, `ev_damage_rules` E:849, `ev_modifiers` E:925 | later mods' rules are skipped, even with a lower `order`; no log | 128, log line |
| `hod.net`: 15-bit hash of the mod id | `net_mod_tag` `bh_net.h:67`, `net_match` `:187` | two mods with one hash get each other's messages; about 14% chance with 100 mods, 63% with 256 | done (step 6): each mod has its own number, found by UUID on the other PCs |
| 65,536 sprites, all mods | `kMaxSprites` `bh_draw_api.h:71` | `hod.sprite` raises | enough |
| the game's file table, 16,384 records | `art_request` `bh_art.h:167` | sprites stay unloaded, one log line. About 2,030 sprites fit (estimate) | step 10: only sprites in use |
| the game's sound lists: 32 requests, 64 jobs, 64 banks | `docs/research/ENEMY_SOUNDS_RUNTIME.md`; every bank is queued in every stage | loading fails without a word, from about 32 banks on (estimate) | step 10: only banks in use |
| 65,536 handles | `boot` `bh_engine.h:81`, `handle_make` `bh_handles.h:76` | the call gives nil | enough: live things only |
| 50 ms of waiting for mod locks in one player update; 4 ticks a frame | `kWaitUpdateTotalMs` `bh_modlock.h`, `kMaxTicksPerFrame` E:37 | events are queued or skipped; extra ticks are dropped | unchanged: step 10 takes fewer locks |
| 2,000,000 instructions a frame, all mods | `kEngineFrameCost` `bh_budget.h:29`, `budget_engine_ok` `:106` | handlers are skipped, one log line at stage end | unchanged: step 10 stops idle mods from using it |

**No limit:** voice tags and `hod.mod_characters` (lists that grow). Mod indexes are 16-bit everywhere, so 256 fits.
**Masks that must stay as they are**, because they don't count mods: event masks (`1ull << ev`, 45 events today), rule slots (`rules_slots_of`, `rules_slot` in `bh_rules.h`),
ability ids (`ev_ability_grants` E:957), `queued` in `behaviour_banks_keep`.

### B2. Filled by live players and enemies only (no change)

Strike areas 2,048; fills 256; solid cells 256; hurt boxes 64; object events a frame 1,024; held inputs 16; traces 16; queued sound stops 128; live host players 16; fork port
words 256 and routes 1,024 (`charhost.h:175`, fork `bh_charports.h`); waiting spawns 64. Each is per stage or per live thing.

### B3. Each mod has its own (no change)

64 handlers, 64 rows, 64 claims, 64 damage rules, 64 modifiers, 16 scripts, 256 timers, 256 grants, 999 sprites, 4 sound banks, 4 characters, 16 enemies, 16 MB Lua memory,
1 MB store. At an estimated 120-150 KB for each mod's record, 256 mods take about 40 MB before their Lua states.

### B4. Work done for every installed mod

| Where | Today |
|---|---|
| `ev_chain` E:218 | takes the mod's lock, then looks for handlers |
| `ev_global_frame` E:2530 | one pass for `frame`, one for each tick, one lock for each mod's timers at each tick |
| `ev_player_events` E:542, `ev_input` E:661 | `frame`, `tick` and `input` passes again for each player |
| `ev_obj_drain` E:2296, `ev_vars_purge_all` E:2287 | one or two passes for **each** object that appears, goes or is hit |
| `ev_has` E:717, `ev_claims`, `ev_modifiers`, `ev_drain` E:2494 | no lock: they look first. The pattern to copy |
| `behaviour_art_keep` `features.h:2988`, `behaviour_art_pass` `:3230` | every sprite of every mod, loaded in each stage |
| `behaviour_banks_keep` `features.h:1194` | every bank of every mod, queued in each stage |

With two players that is about 9 passes a frame, so about 2,300 locks with 256 mods (arithmetic, not measured).

## Appendix C. Game API and Shanoa's gate

### C1. Arguments (handlers in `fork/api/`)

| Command | Handler | Today | Change |
|---|---|---|---|
| `player.equip`, `player.cast` | `Api_player_equip`, `Api_player_cast` (`api_commands.cpp`), through `ItemArg` | item number | item `id` |
| `save.give` | `Api_save_give`, `ItemArg` | item number | item `id` |
| `save.set_equipment` | `Api_save_set_equipment`, `ItemArg`, `CanEquip` | character and item numbers | both `id` |
| `save.mastery` | `Api_save_mastery` (`api_reads.cpp`), `ReadItem` | character and item numbers | both `id` |
| `save.cleared`, `save.set_cleared` | `api_reads.cpp`, `api_commands.cpp` | chapter 1-32 | chapter `id` |
| `save.equipment`, `save.owned`, `save.kills`, `stage.play`, `entity.spawn`, `ids.*` | | take UUIDs already | none |

### C2. Answers that need a UUID beside the number

`player.loadout` (items), `player.get` and `entity.get` of a player (**no character at all today**), `player.equip`, `save.equipment`, `save.characters`, `save.cleared`,
`online.members`, `online.lobby` (character), `stage.current`, `stage.manager`, `stage.list` (chapter), `replay.state`, `menu.replays` (chapter, character, equipment).
Already there: `enemies`, `entity.get` of an enemy, `menu.char_select`, `ids.list`, `save.bestiary`, `save.dormant`, `mods.loaded`.

### C3. Versions and tests

`api.toml` `newest`, then `gen_api.py` (the build refuses stale output). No test compares a whole answer or the version number itself. Tests: `test_api_commands.cpp`, `test_api_core.cpp`,
`test_gen_api.py`. Readers in the HoD repository (`openhodapi.py`, `hs_api.py`, `directplay.py`, `play_chapter.py`, the Mod Loader) read answers by key.

### C4. The gate

| Function | Official module | Plain image (the template copy's source) |
|---|---|---|
| has a melee swing: 1 yes, 0 no | `83251310` | rva `0x11310` |
| voice choice | `832513A8` | rva `0x11398` |
| attack states 23 (standing), 24 (crouching), 25 (in the air) | `83251680`, `832518D8`, `83251BA0` | `0x11668`, `0x118B0`, `0x11B68` |

- 121 and 133-134 are "no swing" in both. 137-138 are only in the official one: the plain image stops at 134, so both Custos are plain there. For a template copy, official indexes keep
  the plain image's own answers.
- The exe asks the first function when it makes the weapon object (`8246F328`: no swing, no collider) and for the swing sound (`82450FA8`).
- Ported today: the three states, for the template copy only (`CHARMOD_PORT(shanoa, st23 / st24 / st25)` in `chars/charmod_ports.inc`, registered by `InstallPorts` in `modules_game.cpp`). The
  nine places with 134: lines 511, 559, 611, 844, 891, 939, 1112, 1158, 1208.
- `mix-mechanics` changes `modules.h`, `modules_game.cpp`, `run_tests.cmd` and `CMakeLists.txt` too, but not `charmod_ports*` or `cankick/`.
