# Any enemy as the stage's boss (research and build plan, 2026-12-06)

**Status 2026-12-06 (evening): built offline, not game-checked.** R1 done (§1: no reader stops P2 except Bone Pillar,
which P2 skips). P1 (boss music), P2 (boss byte), P3 (left-without-dying guard, Survival off), the editor's "Stage boss"
box and its level checks are in (§5, `bossrules.h`, `bossrules.py`, `editor.js`); game checks AB-1..AB-6 owed (§6,
after Game-sense). Earlier verdict (research, morning): Verdict: **mostly doable today by data**
(Enemy Maker "Counts as the stage's boss" on a copy, clone or own enemy, plus the Level Editor's existing boss-rules
checkboxes). What data can't give: **boss music for an exe-class copy** (a Zombie, Skeleton or Dullahan copy) and
**a plain stock placement as the boss without making a copy**. Both need small generic proxy work in the existing
`boss_rules` engine kind (§5). No exe change, no compiled mod code, no hook on base-game AI.

Tags: **[code]** read in the recompiled exe (`external/Harmony-of-Despair/generated/default`, flat image
`work/re/default_image.bin` for strings), **[data]** read in game files, **[game]** seen in a game test (with its
`game-test-results.md` heading), **[guess]** my reading, not checked. Builds on `BOSS_STAGE_DEPENDENCIES.md` (§1, §5),
`MULTI_BOSS.md` (the `boss_rules` engine kind), `MUSIC_SWITCH.md`, `ONLINE_SYNC_AND_DESYNC.md`, `SURVIVAL_STAGES.md` and the
group notes `boss-re-intro.md` / `boss-re-others.md` (side-session-notes `local_5e034adc...`).

## 1. What makes an enemy "the boss" to the game

| Part | How the game decides | Tag |
|---|---|---|
| **Boss byte** | The exe enemy object's `+236` (`+0xEC`). A DLC stand-in copies it from the module's s12 getter (vt+48, `lbz r3,61(r3)`: module `+61`). Exe boss classes set it in their constructors. | [code] |
| **The boss slot** | The spawn `0x8224C478` calls the class factory (bctrl ~`0x8224C6A0`), then the HP setter `sub_82240538` (call returns at `0x8224C74C`), then at `0x8224C870` stores the handle in enemy manager `[0x8291D8F4]+652` when `+652` is 0 and `+236` is set. `sub_8224BA98` clears it at the stage start. So the first boss-flagged enemy spawned (file order) is "the boss". | [code]; [game] MB-0, Legion tests |
| **Boss HP and attack scaling** | `sub_82240538` reads `+236` twice: bosses get their own player-count curve (`f29`) and the stage def's boss multipliers `sub_825928D0(3/4/5)` instead of the normal ones (0/1/2) for max HP `+156`, attack `+168/+172` and the rest. HP is a float from the record's u32 `rec+4`. | [code] |
| **Art folder** | `sub_82242170` (called from `sub_82240B88`, a loader many class constructors call) builds `data/opd/` + `boss/` when `+236` is set, else `enemy/`. It runs inside the constructor, i.e. before anything we could write after the factory returns, so a later `+236` write does not move the art. | [code] (strings at `0x821E1314` "boss/", `0x821E131C` "enemy/") |
| **Target tag and intro pan** | HUD flow `0x82479998` state 8 binds its one tag to `+652`; the pan `sub_82478CD8` reads `+652` once. No boss: the pan goes to the player. | [code]; [game] MB-0, MB-1 |
| **Boss music start** | Generic only for DLC stand-ins: the stand-in update `sub_82252A68`, gated on its own `+236` (0x82252AF0), asks the module's vt+52 (module `+62`); when set once, `sub_82599F08(0)` (the boss slot of the music manager `0x8291D9D0`) and `sub_82224210(5,0)`. Exe boss classes call `sub_82599F08` from their own code. **An exe normal class never calls it**, `+236` or not. | [code] |
| **Boss music fade** | The same stand-in update: module vt+56 (`+63`) once set writes music manager `+36 = 1` (fade out). Exe bosses do it in their own defeat code. | [code] |
| **HP gauge** | HoD has **no boss HP gauge**: stock Death in a custom level shows none either (`CATACOMBS_PORT.md` S2 note). Nothing to give an enemy. | [game] (observation, not a search of the HUD code) |
| **Boss room / door** | Nothing. `bossDoor` is a switch-driven gimmick (on/off, w1 "stays open" delay; `GIMMICK_PARAMS.md`); no boss looks up a door or a room object. Exe bosses wake on "a player in my map area" (`823C3150`), DLC ones on `+545 == +544`. | [code] (`boss-re-others.md`) |
| **Stage clear** | Stage update `0x825950B0` at 0x82595248: the `+652` holder's object `+467` set -> stage flags `|= 0x80`, `sub_823773D0` (message 533 to the boss chest at gimmick manager `+168`). | [code]; [game] MB-2..MB-8 |
| **Who sets +467** | Exe bosses' defeat code; the DLC stand-in from module `+65`; the HoD proxy's think for base-game copies made a boss (`hodproxy.cpp` ~3463, once `+466` is set); `boss_rules` lends it for one call when every `need` row is beaten. | [code]; [game] Dullahan copy, MB-4 |
| **Boss chest** | A `treasureBox` of style 4 in the level (the level check flags a missing one). How it registers at gimmick manager `+168` is still not traced. | [code] + [game] MB-4 chest PASS |
| **Records** | No boss-rush mode or boss record in HoD. The stage clear runs the game's own clear (clear time, chapter-clear save bits, the chest); kill counts and the bestiary go by the enemy's record index, boss or not. | [guess] for the save side (not traced) |
| **Online** | Each machine runs its own spawn, slot, intro and clear check (no slot message). Boss AI decisions are host-only type 10 messages, but only the 9 exe boss classes and DLC/clone bosses (stand-in) send them; type-10 goes to every boss handler with no id check (R2). An exe normal class sends nothing (35 classes) or type 15 (12 classes). Deaths go out as type 9. | [code] `ONLINE_SYNC_AND_DESYNC.md` §1.2, R2 |

The other readers of `+236` (R1, 2026-12-06; each a shared exe path, so it applies to any enemy given the byte):

| Reader | What a boss gets there | Effect on a normal class given `+236` | Tag |
|---|---|---|---|
| `sub_82241300` | A normal enemy's update helper: applies the pending damage `+576` to HP `+152` (vt+92 on death) and runs the status effects (`+580` bits, timers `+524/+536`). A boss skips all of it and runs vt+116 / +108 / +144 / +172 only. | **Corrected 2026-12-06 (live AB-1/AB-2):** it is vt+20 of 54 of the 56 exe classes (every class but Bone Pillar and `x1dr00`: `ya_skl`, `zombi`, Dullahan `dula00` and 8 of the 9 exe boss classes included), called through the vtable, so the static caller search missed it. With +236 set a Skeleton or Zombie never lost HP (`hp 12 -> 12`, `8 -> 8` through ~180 swings). **The boss byte now goes only to the classes of an explicit allow-list, `tools/hodproxy/bossbyte.h`** (decision 2026-12-06), for both P2 Stage boss placements and the copy path (`poke ... EC 01`, `hodlib/bossbyte.py`): Dullahan, on its game test (2026-11-29: a Dullahan copy took the slot and cleared the stage, `BOSS_STAGE_DEPENDENCIES.md` §5), and the 9 exe boss classes, which apply their pending damage in their own code (vt+28: fafni `8228FD28`, puppet `822AE278`, last `8229E898`, brau `82269C48`, death `822BA5E0`, asyu `82260D70`, x1dr01 `8227B1B8`, DRA3 `82284350`; x1dr00 in its own vt+20 `8225DAE8`) but are **untested as Stage boss placements** (`TEST_STATUS_INDEX` `C-proxy-boss-allow-<name>`). Every other class (stand-in and honeb as before) keeps its own byte: normal HP scaling and no boss slot; tag, clear and music still apply. An entry is added only after a game test. The stand-in applies a boss's pending damage in `82253B50` instead. | [code] |
| `sub_82247990` | The kill handler every enemy's death calls: bestiary kill count (+1 at `GameData+4120 + 4*(3520+idx)`, capped 999,999) for all; then for a boss whose `+0xF3A0` is still 1, achievement 8 (`82227480(8)`, a 6-player condition). | The kill count is the same. A made boss can unlock achievement 8, as clones and copies made bosses already can. | [code]; the achievement's meaning [guess] |
| `sub_82248CA0`, `sub_8224DBE0` | On a boss's defeat with `+0xF3A0` set: achievements 2 / 3 / 4 by the killer's flags (`82227480`). | Same as above: achievements only. | [code]; meaning [guess] |
| `+0xF3A0` | A byte of the base enemy object (every class's object is over 62,000 bytes; the base constructor `8223FBB0` sets it to 1, some bosses' code clears it). | Inside the object for every class: no stray read. | [code] |
| `sub_8224C2B0` | Run by the enemy manager's update `8224BB40` when manager `+696` is set (Dracula's form change `82288018`, "VX_DRA_OUT", sets it; the stage start `8224BA98` clears it): every non-boss enemy gets `+23` (removed); bosses are kept. | A made boss survives Dracula's minion sweep. | [code] |
| `sub_82253B50` | The stand-in's path: a boss's pending damage while `[0x8291D95C]` is set. | Stand-in only. | [code] |

`sub_8247C840` / `sub_8247C8C8` read `+236` of a different object (`[GameData+19228]`), not an enemy. Self-removal
without dying (R1's second question): the one generic path found is the sweep above (`+23`, non-bosses only); an enemy
falling out of the map or despawning by its own code was not traced [guess] -> P3 guards it either way.

## 2. What each kind of enemy gets today

| Placement | Slot, intro, clear, chest | Boss HP scaling | Boss music (start / fade) | How |
|---|---|---|---|---|
| Stock boss (Gergoth, Legion, ...) | yes | yes | yes / yes | its own code [game] |
| **DLC clone** with "Counts as the stage's boss" | yes | yes | yes / yes | `clone_fixes` s12 -> 1; `HODAI_MADE_BOSS` sends +62/+63/+65 [game: Axe Armor clone, 2026-11-29] |
| **Enemy made from scratch**, boss setting | yes | yes | yes / yes | +61 = 1 in its constructor, events from its module [game: `TEST_STATUS_INDEX` row 0.7.0 PASS] |
| **Base-game copy** (exe class) with "Counts as the stage's boss", class on the allow-list `bossbyte.h` (Dullahan) | yes | yes (poke at the factory, before the HP setter) | **no / no** | proxy `poke ... EC 01` + think sets +467 [game: Dullahan copy cleared; music not checked: by the code, none]. Any other class: the setting is kept, no poke is written (normal enemy; R1) |
| **Plain stock normal enemy** with the editor's "Target tag" + "Must be beaten" (`boss_rules`), and any class not on the allow-list `bossbyte.h` with "Stage boss" (P2 gives it no boss byte, see R1; `B-stage-boss-normal-class`) | tag + clear + chest yes; slot no (not needed) | **no** (normal scaling) | **no / no** | `boss_rules` rows [game: MB-2 a stock Zombie required] |

So "any enemy as the boss" already works for every kind **except the music** on exe-class enemies, and except boss HP
scaling for a plain stock placement (the author can make a copy for that today).

## 3. Data or runtime code

- **By data (no new code):** a copy/clone/own enemy with the boss box, placed first among the level's bosses; or any
  placement with `boss_tag` + `boss_need`. A music zone (`hod.music`, Music zones in Enhanced Level Editor Features)
  in the boss room can start the stage's boss cue, but it starts on entering the zone, not when the fight starts, it
  never fades on the death, and `MUSIC_SWITCH.md` warns against zones in boss rooms. [code + game: zones]
- **Needs the proxy (generic, scoped to custom chapters):** boss music for rows whose enemy has no boss code of its own,
  and the boss byte on a plain stock placement. Both fit the existing hub feature `boss-rules` (Enhanced Level Editor
  Features turns it on; nothing names an enemy, class or mod).
- **Behaviour API (`hod.*`):** `hod.enemy_boss_start(e)` exists (stand-in +62 = 1) but only for a mod's own enemies;
  `hod.music(cue)` switches any cue on this machine. A per-level Lua script could combine them, but a level is data,
  and the editor should not have to ship a script per level. Not the recommended path.
- **Rules check:** writing `+236` on a stock enemy's object is a field change on a base-game enemy. The user's scope
  rule (2026-12-04) allows it when it is active only in our own custom chapters that opt in, and inert in stock
  chapters. `boss_rules` rows exist only for installed custom chapters, so this holds. Calling `sub_82599F08` and
  writing music manager `+36` are the game's own music paths, not enemy code.

## 4. What breaks

- **Two bosses in one stage.** Only the first boss-flagged spawn holds the slot [code]. With `boss_rules` `need` rows
  the clear waits for all of them in any order [game MB-2/MB-3]. Music: each DLC/clone boss still starts the boss
  track and, on its death, **fades it out even while another boss lives** [code: the fade is per stand-in; effect
  in game: guess]. Online, two clone/DLC bosses can react to each other's type-10 commands (R2) [code]. Two
  placements of one stock boss class share one code address (the level check refuses that; clones don't) [game].
- **A boss that flies or leaves the room.** The clear does not care where it dies; the pan reads its position once.
  Exe bosses wake by map area, so a room-less flyer may never wake [code]. A normal class made a boss keeps its own
  wake logic. Risk: `boss_rules` counts a **stale handle as beaten**, so an enemy that is removed without dying
  (falls out of the map, a despawn) clears the stage early [code: bossrules.h; whether any placed class despawns: guess].
  `bossDoor`s don't open on a boss's death unless a switch (an enemy-switch group, `ENEMY_GATES.md`) opens them.
- **Huge HP.** HP is a float set from the record's u32 times the boss scales: above 16,777,216 it loses whole points,
  and very large values may overflow other code that converts it to an int (damage display, the online HP repair).
  There is no gauge to break. [code: the setter; the converts: guess]. Owed: a 1,000,000 HP check.
- **Survival.** Survival plays the list-index-0 stage's map with `survival_set.dat` [code]. It ends on the timer or the
  last player, never on a boss. A boss placed in an arena's set would hold the slot and could get the intro [guess];
  its death would send message 533 and set clear flag 0x80, whose effect in Survival is unknown [guess]. `boss_rules`
  rows are keyed by the stage name, and in Survival that name is the index-0 stage's, so rows of a custom chapter at
  index 0 could match. Plan: `boss_rules` stays off in Survival (game state `0x82933588 +0xFB8 == 2`).
- **Solo/co-op gated placements** marked "must be beaten" never clear in the other mode: the build already refuses
  them (`bossrules.gated_needs`).

## 5. Build plan (built 2026-12-06, offline; game checks §6)

As built: P1-P3 in `tools/hodproxy/bossrules.h` (the boss byte through a new hub row on the HP setter `0x82240538`,
gated on the spawn's return `0x8224C74C` and a pending boss row of the same thread); the 9 exe boss classes and their
copies are matched by the vtable's first slot +0 (copies change only +8 and +112; +0 is the only slot unique to
each of them on v0.6.0's image: +20 is the shared update `82241300` in 54 classes); a boss object in map area 0 starts
the music with a player within 400 x 240 px [guess]. The rich-presence call the stand-in makes with the music
(`82224210(5,0)`) is left out. E1/E2 in `editor.js` / `index.html` (Survival: a warning on any boss box) and
`bossrules.py` (`downgrade()` for a proxy without `hodboss 1`). Tests: `test_bossrules.py` (75 incl. the C++ harness
`tools/hodproxy/test_bossrules.cpp`, 25), the editor suite `stageboss` (13).

Order: R1 (read-only) first; then P1-P3 in the proxy, E1-E2 in the editor, one change set, one Sonnet reviewer on the
diff (two clean rounds, at most 3). Model: R1, P1 and P2 are engine logic (Opus medium); E1/E2 can go to Sonnet.

- **R1 (RE, offline):** decode the six `+236` readers listed under §1 (what a boss skips or adds there), and trace
  whether any placed exe class removes itself without dying (the stale-handle risk). Write the results into §1 here.
  If one of them changes behaviour badly for a normal class (for example a boss-only state or net path), P2 is dropped
  and stock placements keep normal scaling.
- **P1 boss music for rows (proxy, `bossrules.h`):** a new row flag `music` (kind `boss`: `boss <stage> <x> <y> <name>`
  = tag + need + music; "kinds 3"). For a recorded `boss` row whose object is not a stand-in (vtable `0x821E1960`) and
  not one of the 9 exe boss classes: when a player's map area (`823C3150`) equals the enemy's for the first time, call
  `sub_82599F08(0)` (same retry as `hod.music` when the manager is not in state 2/5); when the **last** `boss` row is
  beaten, write music manager `+36 = 1`. One fight start per stage run. Gated by the hub feature, off in Survival.
- **P2 boss byte on a plain stock placement (proxy):** for a `boss` row, at the factory return inside the spawn (the
  hook point the base-game copies' pokes already use, `0x8224C6A0`), write `+236 = 1` before the HP setter, so the
  enemy gets boss scaling and the slot if it is the first. Only after R1 passes. Default chapters: no rows, so inert.
- **P3 guards (proxy):** `boss_rules` off when `+0xFB8 == 2` (Survival); a `need`/`boss` row's handle that goes stale
  without `+466` ever being seen is logged ("left without dying") and, when the row has `boss`, not counted as beaten.
  **Known limit (B-boss-selfvanish-handle-alive, live AB-4 2026-12-07):** an enemy whose own AI hides and freezes itself
  while keeping its object and HP (DLL_FCbat and its clones, once it leaves its home room) never goes stale, so the
  guard cannot see it and the stage clear stalls. No proxy fix (the done byte is per module, hidden / speed 0 also occur
  on live enemies); the editor warns on a DLL_FCbat Stage boss unless the level is one room, and the AB-4 test level is one room.
- **E1 editor:** one "Stage boss" checkbox on every placement = `boss_tag` + `boss_need` + `boss_music` (the two
  existing boxes stay for decoys and secret bosses). Saved as `"boss": true` on the placement; `bossrules._layer_rows`
  writes `boss` rows; `clean_rows` accepts the kind. A copy/clone/own enemy with its own boss setting gets tag + need
  only (its music is its own).
- **E2 level check:** warn when two placements have "Stage boss" and both play their own music (fade while another
  lives); warn on HP over 16,777,216; warn when a "Stage boss" level has no boss track (an empty `bgm_boss` keeps the
  stage music, so P1's switch changes nothing); existing checks stay (boss chest, gated needs, one stock boss class per stage).
- **Tests (offline):** `tools/hodlib/test_bossrules.py` (the new kind, rows, kinds 3), `tools/modloader/test_kinds.py`,
  the proxy harness (`tools/hodproxy/tests/harness`: a `bossrules` case for the music trigger once, the fade on the
  last, Survival off, the stale guard), the editor suite for the checkbox.

## 6. Game checks owed (rows in `TEST_STATUS_INDEX.md`, all in a custom test level, after Game-sense is done)

- AB-1 a Zombie **copy** with the boss box. **Decision 2026-12-07 (coordinator 18):** a copy of an unlisted class gets no
  boss byte and no boss row by design (no engine on base-game AI), so the setting does nothing for the game: the check
  is that the copy takes damage and dies, with no clear and no boss music (the Dullahan copy, on the list, does slot,
  intro, clear and chest). A copy is made a stage boss by ticking Stage boss on its placement.
- AB-2 a plain stock Skeleton with "Stage boss" (after P1/P2). **2026-12-07:** its class is not on the boss-byte list,
  so it gets no boss byte and autoplay sees no boss; the kit checks only that it is a normal enemy: no boss byte, the
  "not on the boss-byte list" log, the same normal HP as a second Skeleton, it takes damage and dies (bounded play).
  Its max HP (+156) against a normal Skeleton's in 2-player co-op stays owed (AB2b). Boss music, fade, clear and the
  chest are checked on AB-4's boss-byte boss instead: the clear sets flag 0x80 and makes the boss chest appear; the
  stage ends only when a player opens it (RT), so the kit walks there after the play (`act open nearest`). Boss music:
  the proxy's `player_near` read the wrong position offset (fixed 2026-12-07).
- AB-3 two "Stage boss" placements (a DLC clone and a stock Zombie): clear only after both; whether the clone's death
  fades the music while the Zombie lives.
- AB-4 a flying boss (a Medusa-head-type or bat copy; the kit's is the library clone `abbat`, DLL_ABBAT at the CotM-reserved slot 0x87600000, built with "Counts as the stage's boss" so its module's s12 getter answers 1) outside a closed room: boss music once, fade, clear, chest; a boss pushed out of the map (stale guard).
- AB-5 a copy with 1,000,000 HP: hits, damage numbers, death, clear; online, both players agree on its HP (AB5c, two
  instances; the proxy has no HP repair: `ONLINE_SYNC_AND_DESYNC.md` §4).
- AB-6 Survival with the arena mod and a boss placement: no intro, no clear, timer ends it.
