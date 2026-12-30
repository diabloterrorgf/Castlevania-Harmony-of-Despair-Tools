# Enemies and their shots in mod format 2

**Changed 2026-12-23 (script enemies step 11, branch script-enemy-modshots):** a shot is no copied library any more. It is data in
the mods' shared package (`openhod_shots.json`) and OpenHoD's own code (build feature `mod-shots`, `src/hod/scriptenemy/modshots.cpp`).
Where this page speaks of a shot's module, its file on this PC, its rebuild, its DLC or `modules` in mod.json, read
[SCRIPT_ENEMIES_PLAN.md](SCRIPT_ENEMIES_PLAN.md) section 5.6. The manifest and the scripts are as written here. Enemies with `copy_of` are
copied libraries still.

**Status (2026-12-21):** design for `T-recomp-fork-mod2-enemies`, part of
[OPENHOD_100_CHAR_MODS.md](OPENHOD_100_CHAR_MODS.md). Reviewed once; its five major
findings are in section 6a and worked in below. **Built** (reader and install) and checked offline with the CotM enemies
moved to format 2 (`work/mod2_enemies/make_cotm2.py`, `tools/modloader/test_mods2_enemies.py`). Not seen in a game yet:
C-fork-mod2-enemies. Souls that fly to the player: T-recomp-fork-mod2-enemy-souls. `hodtools modernize` moves enemies
(section 7, `tools/hodlib/modernize_enemies.py`).

Evidence marks: **[code]** read in source, **[new]** to be built, **[not proven]** needs a test.

## 1. What it stands on

OpenHoD already runs a mod's enemies and shots with no address and no shot id **[code]** (format 1 without `slot`,
HODMOD_REFERENCE_FOR_AI.md 9.0b; build features `enemy-by-module` and `shots-by-name`). Each module is a clone of one of
four official DLC modules, made and built on the player's PC. The game gives it memory when it loads, and finds it by its
file.

Format 2 gives this a form with names only. The tools turn it into the same `enemy_kit` and script block the Mod Loader
handles today, so there is no second way to install an enemy. **No fork change is planned.**

## 2. What the manifest says [new]

```json
"enemies": [
  {"id": "poison-worm", "uuid": "...", "copy_of": "game:enemy/r-vampire-bat",
   "name": "Poison Worm", "description": "A writhing mass of worms.",
   "stats": {"hp": 22, "attack": 4, "defense": 0, "points": 100, "resist_poison": 100},
   "art": {"art": "worm-art", "file": "p_PWorm.opd"}, "portrait": {"art": "worm-art"},
   "shots": ["small-worm"],
   "script": {"think": "instead", "touch": ["poison"], "fields": ["death_start collision_on set 0"]}}
],
"shots": [
  {"id": "small-worm", "base": "legion-body", "art": {"art": "worm-art", "file": "p_PWormw.opd"}, "attributes": 16458,
   "script": {"think": "beside"}},
  {"id": "worm-soul", "base": "zombie-soul", "art": {"art": "worm-art", "file": "p_PWorms.opd"}, "script": {"think": "beside"}}
],
"items": [{"id": "worm-soul-item", "kind": "soul", "shot": "worm-soul", "...": "..."}],
"loot": {"drops": [{"enemy": "poison-worm", "item": "worm-soul-item", "chance": 4}]}
```

| Key | Rule |
|---|---|
| `enemies[].id` | The mod's own name, as an item's. Scripts use it: `{enemy = "poison-worm"}`. An enemy and a shot can't share an id, because the script engine keeps both in one list **[code]** |
| `uuid` | Required. Levels name the enemy by the mod's UUID and this one |
| `copy_of` | Any of the 40 official DLC enemies, `game:enemy/<name>`. `r-vampire-bat` (DLL_FCbat, official DLC 04; `game:enemy/bat` is the base game's and can't be copied) and `legion` (DLC 02) also work as a module built on the player's PC; the others need an OpenHoD with `dlc-copies` (script enemies step 10, `hodlib/dlccopies.py`), which runs every copy on the official module |
| `name`, `description`, `portrait` | The Compendium's name (40 characters), text (120) and picture. `portrait` is required |
| `boss` | true or false (default) |
| `stats` | `hp` (required), `attack`, `defense`, `points`, `resist_<element>` (names as for armor). No items here: see `loot` |
| `art` | A folder, one `.opd` in a folder (`files/worm/p_worm.opd`), or an art recipe's result (`file` names one of several sprites it makes). Left out: the copied enemy's own art. Required on a copy of Legion |
| `voice` | The enemy's voice bank `VX_ENEMY_<NAME>.xsb`: a folder that holds one, the file, or `{"art": ..., "file": "VX_ENEMY_<NAME>.xsb"}` (`file` is needed there: the script block names the bank before the recipe runs) |
| `shots` | The mod's shots it fires: they are loaded with it |
| `script` | Only with `scripts`: `think` (`instead` or `beside` the copied enemy's own code), `touch`, `fields`, `options` as in format 1. `bank` isn't written: it follows from `voice` |
| `shots[].art` | Required, as an enemy's `art` |
| `shots[].base` | `legion-body` (DLC 02; an enemy's shot) or `zombie-soul` (DLC 04; the shot of a skill) |
| `shots[].attributes` | The attack's flags, as the script call `hod.enemy_shot` takes them. An amount, not a slot |
| `items[].shot` | The id of a shot of this mod with base `zombie-soul`. Only for kinds whose cast fires one. A number stays refused. One shot serves items of one kind, because the kind is written in its module **[code]** |
| `loot.drops[].enemy` | Now also an enemy of this mod by id, or another mod's by UUID |

**Refused as before:** `slot`, `shot_id`, `enemy_kit`, an enemy's `drop` codes, and any number where a name belongs.

## 3. Who hands out the numbers

| Thing | Who | When |
|---|---|---|
| Module file name (`DLL_xxxxx`, `dllshot...`) | Mod Loader (`cotmkit.pick_all`): made from the mod's UUID, kept from start to start | at the scan |
| Address, shot id | OpenHoD, when the module loads | in the stage |
| The shot's kind (soul, spell ...) | The tools, from the item that names the shot | when the module is made |
| Record name of the enemy in a level | the level's install | install |
| Item numbers | the Mod Loader, as for every format 2 item | each start |

A script only sees `{shot = "small-worm"}` and item values. Nothing in the manifest, the scripts, a save or a level holds
one of these numbers.

## 4. Drops go by name, not into the level

Today a kit enemy's `soul` is an item number that the level's install copies into the enemy's row. Item numbers change
between starts, so in format 2 that row would go stale. So the tools write zeros for
`common`, `rare`, `soul` and their chances (left out, the row would keep the copied enemy's own drops **[code]**), and the drop goes in the list OpenHoD
already rolls from (`openhod_items.json` `drops`, feature `mod-loot`):

- OpenHoD finds an entry by the enemy's **record name** **[code]** (`loot_game.cpp` `OnEnemyRolled`). The same mod enemy has another
  record name in each level. The Mod Loader reads the installed levels (`data/enemy/custom_enemies.json`, which holds the
  enemy's UUID) and writes one entry for each record it finds.
- Installing, updating or removing a level changes that list, so the shared package is made again at the next start. The
  records are part of the package's signature (`sharedpack.signature`), else the Mod Loader's quick look would miss it.
- A level that gives the enemy items of its own keeps them: the game rolls those first, and the mod's list only when no
  item dropped. A soul the level gives is a separate roll, so a kill can then give both **[code]**.
- **A soul from the list is rolled in the game's own soul roll** since 2026-12-21 (T-recomp-fork-mod2-enemy-souls, seen in the game): it flies to
  the player. Before, it dropped as an item on the floor, not as a soul that flies to the player, and Thief Rings raised its chance, not
  Soul Eater Rings **[code]** (`loot_game.cpp`). To keep the original soul drop the fork would have to roll listed souls in the
  soul roll. That is its own step: T-recomp-fork-mod2-enemy-souls.
- Entries are keyed by (enemy UUID, record), because one enemy has several records.
- The chance is a percentage. Format 1's `soul_chance` is in tenths of a percent (40 becomes 4).
- A game enemy works as today. An enemy of a mod that is off or in no installed level gets no entry and no message. A UUID
  no installed mod has is named in a note.

## 5. Online

Nothing new crosses the network. Both players need the same mods and level (checked by UUID and version today).
Module names, addresses and shot ids are each PC's own and are in no message **[code]** (9.0b). Each PC rolls drops for its own player.
The list's record names come from the level, so both PCs have the same ones.

## 6. How it is built [new]

| Part | Change |
|---|---|
| `hodlib/mod2enemies.py` (own module) | The dataclasses `Enemy` and `Shot`, the reading and checking of the blocks, `enemy_kit(mod)` (the dict `hodmod._enemy_kit` gives, `any_address`), `behaviour(mod)` (the block's `enemies` and `shots`), `kit_art(...)`, the shots' files for the shared package, the DLC and features needed |
| `hodmod2.py` | The two keys and `items[].shot`, the calls to the module, `loot.drops` with a mod's enemy. `enemies` and `shots` leave `OLD_BLOCKS` |
| `mod2check.py` | `shim` fills `enemy_kit` and `behaviour`; `readiness` asks for the features and DLC; a block with shots runs as `api` 2; identities and double UUIDs also cover enemies |
| `cotmkit.py` | A spec for a format 2 mod: its package is the shared one, its shot clones come from the kit and not from `packages`, its art from the mod's files or recipes. Claims and `added_shots_problem` take it |
| `levelrefs.py`, `customenemies.py`, `editor/server.py` | An enemy's UUID is the one its manifest says, through one helper; without one it is made from the name as today. `_manifest_kit` reads a format 2 manifest |
| `sharedpack.py` | A mod's shot modules and their art are part of its files. The module names on this PC are in the part's key. A mod with only enemies needs the package too |
| `sharedloot.py` | Drops of a mod's enemy, with the records of the installed levels |
| `itemslots.shot_files` | An item's shot by its id, also when the shot has no script |
| `modloader.py` | `_mod_enemy_kits` also takes the format 2 mods, with the shared package as the place of their shots |

### 6a. From the review: what would break without it

1. **The game wouldn't get the shots.** `enemyproxy._kit_package_shots` looks a package's shot modules up by its mod, and the
   shared package has no one mod. `sharedpack.install` writes a `modules` map in mod.json (module file: mod UUID, its own name), and
   `_kit_package_shots` reads it.
2. **Shot module names would change at every sync**, and each change means a new build. `customenemies.installed_module_names` and
   `cotmkit.pick_all` count the names in that map as the named mod's own.
3. **Copied drops:** see section 4.
4. **A soul or spell with its own shot wouldn't cast** in a mod with scripts unless a script claims it. `mod2check._behaviour_plan` adds
   items with `shot` to `fires`.
5. **Installed levels of a moved mod would go stale silently.** `customenemies.refresh_mod_hosts` finds the kit by the old name in the
   level's entry. It has to go by the entry's `enemy` UUID, and list an entry it can't resolve as stale ("install the level again").

Also: `mod2check._behaviour` parses a block with shots as `api` 2; a shot without `script` gets a default line in the block, because a preload must name a line;
the installed records go in `sharedpack.Want` at `hodmods.shared_wants`, which every quick look uses.

**Art names.** A shot's sprite goes in the shared package as `data/enemy/oh<7 letters>/`, from the mod's and the shot's
identity, so two mods can't clash. The sprite's own file name
(an enemy's too), its pages and palettes are 7 characters made from the UUID (`mod2enemies.tag`): the game keeps each by its bare
name, whatever the folder. The names inside the `.opd` are changed with it, as for item art. The path may not be
longer than the one in the copied module (32 characters in the bat's, 34 and 36 in the others' **[code]**).

**A module is rebuilt when:** its recipe, its art path or the kind of its item changes. Nothing else is in its bytes: no
item number may get in, or every start would compile again.

## 7. Moving a mod

- `uuid` of a moved enemy is `levelrefs.enemy_uuid(<mod uuid>, <old module name>)`. Levels then find it as before. Compendium
  entries in a save go by the level's own enemy UUID and don't change.
- `hodtools modernize` does this (`modernize_enemies.py`): the CotM port comes out key for key as `make_cotm2.py` writes it (art ids
  aside), with one open point: the scripts' shot numbers (`test_modernize.py` test_enemies). Scripts are never changed by it.
- The CotM enemies: ten slots, three shot ids and three drop codes go away. Their scripts name shots
  (`{shot = "small-worm"}`) in place of `0x4050`, `0x4007`, `0x4068` and spell 26. Ours is a test copy made by a script from the
  port; Dana's file is not changed (any PR to her is parked).
- `example-mod-enemies` moves in `T-recomp-fork-mod2-own-mods`.
- Levels that hold the old CotM enemies name them by the mod's and the enemy's UUID and stay valid, but must be installed again
  (the modules have no fixed address any more).

## 8. What has to pass

**Offline:**
1. The reader: every key, every refusal, with its JSON path. Two mods with the same enemy and shot ids are both on.
2. The CotM copy in format 2: the manifest and scripts hold no slot number. Kit, shared package, script block and
   `openhod_items.json` are made from it, in two mod orders, and the modules have the same bytes in both.
3. A level with the three enemies installs. Its records get the right drop entries. After a change of the item numbers the
   entries still name the same items, and the level wasn't touched.
4. A level placed with the old mod's enemies finds the moved ones.

**In a game** (one need to the Pre-game test coordinator; new check row): the three CotM enemies spawn, think and shoot, a
poison worm drops its soul, the soul and the Lightning Orb fire their own shots. Online: a second player sees the same.
