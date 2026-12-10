# Several bosses in one level: decoy Target tags and several real final bosses (2026-12-03)

**Status 2026-12-06: built as §5 says and game-tested 2026-12-03** (runners 25-26: MB-0 to MB-8 and MB-CH, in
`docs/start_here/enemy_maker_scripts/game-test-results.md`). Owed: `C-online-multi-boss`;
secret-boss hold (fixed limit `B-proxy-puppet-master-not-secret`) owed as `C-proxy-secret-boss-wake`. Code: `tools/hodproxy/bossrules.h`
(+3 rows in `features.h`), `tools/hodlib/bossrules.py`, `build_package.py` (rows, the need, `more_boss_rooms`),
`chapterpack.py` (manifest `boss_rules`), `modloader.py` `_kinds_tables` (writes `boss_rules.txt`, names `boss-rules`),
editor `index.html` / `editor.js` (the two checkboxes, More boss rooms, the level check). Tests:
`tools/hodlib/test_bossrules.py`, `tools/modloader/test_kinds.py`.

The user (2026-12-03): "I want to have false boss tags and real multiple final bosses that must be defeated", and
decode how the Legend of Fuma stage does it. Phase 1 is static reverse engineering of the recompiled exe
(`external/Harmony-of-Despair/generated/default`), the Fuma DLC modules (`generated/dll_fu*`, `dll_ryukotsu`) and the
Fuma package's data (package 7, `stage00_11`). No game was run. **[seen]** = read in code or data, **[inferred]** = my
reading, not checked in game. Builds on `BOSS_STAGE_DEPENDENCIES.md` §1/§5 and the group note `boss-re-intro.md`.

## 1. How Legend of Fuma does it: one real boss and three mini-bosses

- **The stage** (`stage00_11`, chapter 11, package 7): 82 placed enemies. Record 0 is **Ryukotsuki** (`DLL_Ryukotsu`
  at editor x 8256, y 768, the map's upper-right room). Records 1-3 are Decapiclops, Oxocutioner and Chimyriad, each in
  its own room closed by `+bossDoor` gimmicks (door groups at x 768, 976 and 3504). The Normal and Hard files are the
  same here. [seen]
- **Only Ryukotsuki is a boss to the game.** The boss bytes +61/+62/+63/+65 of a DLC module's object are written by
  the base constructor (all four set to 0) and by the boss's own code. Searching every `stb` to those offsets in all 42
  modules: the trio and every other Fuma enemy have only the constructor's four zero stores. `DLL_Ryukotsu`,
  `DLL_PsBeel`, `DLL_Region` and `DLL_FcDracula` have their own stores as well (8 each). So the trio's +61 is 0, their
  stand-ins' boss byte +0xEC (236, copied from vt+48 by the stand-in constructor) is 0, and they never take the boss
  slot. [seen]
- **Who gets the boss slot:** the spawn `0x8224C478` (at 0x8224C870) writes the new enemy's handle into the enemy
  manager's `+652` when `+652` is 0 and the enemy's `+236` is set. Ryukotsuki is record 0, so he holds it. [seen]
- **The trio's own rule:** each finds the other two by name at fixed Fuma points (`FUMA_TRIO_LINK.md`). When a partner
  dies the others take its head (absorb), which adds attacks. Nothing in the trio writes a boss byte, and Ryukotsuki's
  module never names them. So beating the trio is optional for the stage clear. [seen]
- **The pause map** (`map00_11.dds`): one red room (Ryukotsuki's) and one orange room. The stage def's marker
  (u28 457, u2c 139) is a single point. [seen]

So the stock game has no "several tags" or "all must die" rule to copy: Legend of Fuma is one boss (Ryukotsuki:
intro, Target tag, stage clear) plus three mini-bosses behind boss doors. If the user remembers three tags or three
boss pictures, a game look at the stock chapter 11 is owed (§5, MB-0).

## 2. The prepare screen (before a stage starts)

- The Fuma package has **no `data/menu` files** (packages 2DFB.../4409... carry only character art there). Its
  `stage07_def.dat` holds only the stage and map names, chapter 11, stage id 0x1C0C0000, the map marker (457, 139),
  area 3 and the two BGM cues. There is no boss list, boss portrait or enemy id in it. [seen]
- The exe loads bestiary pictures (`data/opd/enemy/dictionary/enemy_%03d.dds`, `%s:data/enemy/dictionary/...`) only
  in the enemy manager's setup (`0x8224D090`), not in a menu. [seen]
- So the only boss information a prepare or pause screen can show is the stage's map picture and its one marker
  [inferred: the prepare screen's draw code was not traced]. The editor paints the map itself
  (`build_package.minimap_image`: the Boss room in red), so a level can already paint **any number of rooms red** and
  the marker can sit on any room. That is the data-only "false boss" for the map.

## 3. The stage-start intro and its Target tag

- `data/menu/target.dds` is one texture with six language rows, each the word "Target" ("Cible", "Ziel", ...) and an
  arrow. There is no "Boss" picture. [seen]
- The HUD flow object (state at +0x20, `sub_82479998`) makes **one** tag sprite at construction (`sub_824797F0`: the
  holder handle at HUD +188, sub-object vtable 0x821E9E2C). State 8 (0x8247A640) starts the stage BGM entry, ORs
  0x1020 into the stage flags, makes the camera-pan object (52 bytes, vtable 0x821E5798) at HUD +160, binds the tag
  (sub-object +20 = `[0x8291D8F4]+652`) and shows it (+40 = 1). State 9 runs the pan; when the pan returns 1 it hides
  the tag, deletes the pan and goes to state 10. [seen]
- The pan (`sub_82478CD8`, state +4, timer +8) reads `+652` once in its state 0 (after its wait), validates the handle
  and asks the boss's position (vt+124); no boss: it zooms on the first player. [seen]
- So the intro shows exactly one Target, on whatever `+652` holds when state 8 and pan state 0 run. Nothing loops over
  several enemies, and the trio never touch the HUD. [seen]

## 4. How a stage clears

- `sub_825950B0` (stage update), at 0x82595248: take `+652`, validate it in the handle table (`[0x8291D9F0]+172`,
  16-byte entries: +0 handle, +4 object), read the object's **+467**; when set: stage flags |= 0x80 and call
  `sub_823773D0` (message 533 to the boss chest). A stale or zero `+652` never clears. [seen]
- +467 is written by exe bosses' own defeat code, by the DLC stand-in from the module's +65, and by the proxy's think
  for base-game copies made a boss (+467 once +466). The trio never set +65: their defeat clears nothing. [seen]
- A second boss-flagged enemy still runs its own boss music start and fade (gated by its own +236), but never clears
  the stage. [seen; `boss-re-intro.md` §3]

## 5. Design (phase 2): one generic rule, data from the Level Editor

Both features need runtime code, because the game has one slot and one tag. Nothing here may patch the exe or base
AI, so they go in the HoD proxy as one **generic engine kind `boss_rules`**, like `gimmick_tags` (`hiddenwarp.h`): a
table the Mod Loader writes from the installed chapters, read by a hub feature that only Enhanced Level Editor Features
(`collision-shapes`) turns on. Nothing in it knows any enemy, class or mod.

**The table** (`HOD_FEATURE_DATA\kinds\boss_rules.txt`, "kinds 1"): per stage name, rows naming placed enemies by
their placement (name, x px, y px), as the stage placer passes them to the spawn (`r3` name, `r4` x >> 1, `r5` y):
- `tag <stage> <x> <y> <name>`: this placement gets a Target tag in the intro, in row order;
- `need <stage> <x> <y> <name>`: this placement must be beaten before the stage clears.
- `tag:n` / `need:n`, `tag:h` / `need:h`: the same on one difficulty only. Normal and Hard have their own placements, so
  a placement flagged in one layer only, or placed differently in the other, gets a one-difficulty row. The proxy reads
  the difficulty byte at GameData `0x82933588` +4036 (0 Normal, 1 Hard; `ONLINE_SYNC_AND_DESYNC.md`).
- name `*`: any name at that position. Used for an enemy made from scratch, whose record name is only given at install.
- `boss <stage> <x> <y> <name>` (`boss:n` / `boss:h`; a file with one starts "kinds 3", which needs a proxy with the
  mark `hodboss 1`; the Mod Loader writes a `tag` and a `need` row instead for an older proxy): the editor's "Stage
  boss" box (2026-12-06, `ANY_ENEMY_BOSS.md` §5). A tag row and a need row at once, plus: the boss byte `+236` before
  the spawn's HP setter (boss scaling, the slot if first; not the stand-in or Bone Pillar), the boss music
  `sub_82599F08(0)` once when a player enters its map area (not for a class with its own music), the fade (music
  manager `+36 = 1`) when every boss row is beaten, and a boss row that goes stale without dying is not beaten.
  boss_rules does nothing in Survival (`0x82933588 +0xFB8 == 2`). [code; game checks AB-2..AB-6 owed]

**The hooks** (hub feature `boss-rules`, all wrappers around the game's own functions; data writes only):
1. **Spawn `0x8224C478`:** after the game's spawn returns the handle, a placement matching a row of the running stage
   (`hod.stage()`'s source) is recorded as that row's handle (each row once per stage).
2. **Stage update `0x825950B0` (the clear):** with `need` rows: "all beaten" = every need row recorded and each one's
   handle stale, or its object's +466 (dying) or +467 (defeated) set.
   - Not all beaten: if the `+652` holder's +467 is set, it reads 0 for the game's call (restored after).
   - All beaten: the game's call sees a valid `+652` whose +467 is 1: the holder itself, or for that call only a
     recorded handle that is still valid (restored after). The game's own code then sets 0x80 and sends message 533.
   So the boss chest comes when the last required one dies, in any order, whoever holds the slot.
3. **HUD state machine `0x82479998` (the intro):** with `tag` rows recorded: when the HUD enters state 8, `+652` is
   set to the first tag's handle for the intro; each time state 9 ends (the pan returned and the tag hid), the next
   tag's handle goes in `+652` and the HUD state goes back to 8, which makes a new pan and binds the tag again; after
   the last one `+652` gets its own value back. Each tagged enemy gets a full pan in, hold and pan back.
   A stage with rows but no tag recorded runs the intro with `+652` = 0, the game's own path for a stage with no boss
   (state 8 binds the tag to handle 0, and the pan goes to the player). So a required boss with no tag stays secret,
   even a stock boss that would hold the slot (user, 2026-12-03: "secret bosses").
   Game checks MB-8b/MB-8c: the Puppet Master's face close-up still plays at the stage start wherever it stands,
   even with `+652` kept 0 all run (a6d15db, reverted). It is the Puppet Master's own stage-start entrance, base-game AI
   the proxy must not touch: a stock Puppet Master can't be a fully secret boss. Bosses without such an entrance stay
   secret (no Target, no pan to them). The clear, the fight on entering the room and the slot rules passed in game.
   **Fixed in code 2026-12-08 (Reserve 185; live check owed `C-proxy-secret-boss-wake`):** he wakes himself in his
   vt+28 `822AE278` once the camera zoom is 1.0 (no player or room test) and his state 4 `822AFF70` moves him into
   the camera's view. `bossrules.h` "secret" now holds the shared base frozen byte `+544` on a need-without-tag row's
   object that has the boss byte (not the stand-in) from its spawn until a player first stands in its map area; the
   base think `822417E0` and update `82241300` skip it meanwhile, so his entrance plays when a player reaches him.

**Level Editor:** each enemy placement gets two checkboxes, "Target tag at the start" and "Must be beaten to clear the
stage" (any placement: a stock boss, a copy, a clone, an enemy made from scratch, even a normal enemy). Level settings
"Extra boss rooms on the map" paints more rooms red. The level check: need rows want a boss chest (style 4); a level
with these flags needs Enhanced Level Editor Features. A decoy is any tagged placement without "must be beaten"; a
boss-flagged decoy still plays its boss music.

**The Fuma trio (r16):** the trio's Fixed Clones in boss form get both flags when "Make and add" places them, so the
last one beaten clears the stage through this rule; the clone engine's own `fuma_hold` is then not needed (agreed
with r16, §6).

## 6. Open, owed in game (runner)

- MB-0: the stock chapter 11: one Target on Ryukotsuki at the start, the prepare screen's picture.
- The spawn's x/y as recorded (r4 = record x >> 1, r5 = y's low 14 bits; bit 0x2000 sign-extends).
- That +466 is set on a dying DLC stand-in: **PASS** (MB-4, runner 26, 0b75d24). A Ryukotsuki stand-in set +466 on the
  killing hit, and the clear followed ~18 ms later. +467 blinked to 1 only once, 1.5 s after.
- State 8 run again: whether it restarts the stage music. **No** [game, 2026-12-08: the captured audio matches BGM_1_1 at
  one constant position through all three pans; the cue handle changes, nothing is heard].
- Online: each machine runs its own intro and clear check.
