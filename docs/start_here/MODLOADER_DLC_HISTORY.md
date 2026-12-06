# Mod Loader: DLC: history

## Moved from START_HERE 2026-12-05

**2026-12-05: Character from a ROM** (`romchar_api`, button `btn-romchar`, dialog `dlg-romchar`): a DS ROM's
character made into a host character mod in one click (`tools/charhost/romchar.py`, `docs/research/ROM_CHARACTER.md`).
Game check RC-G1 PASS 2026-12-05 (after the body-name fix).

**2026-12-04: Dawn of Sorrow (ACVE) and Portrait of Ruin (ACBE)** as `rom-sprite` (`ds-sprite`) and `rom-sound` (SDAT)
sources, capabilities `dos-convert`/`por-convert`, `ftc/` code files in `dumps.NdsRom`, author helper
`tools/ds_sprite_info.py` (ROM_ART_RECIPES.md 12, test `hodlib/test_ds_sprite.py`). Checked on OoE only: no DoS/PoR
ROM on this PC; DSVEdit's table addresses for them unchecked.
**2026-12-03: `opd-append` may target an official DLC's sprite (`dlc:NN/data/opd/...`)** for the new built-in
`yoko-dive-kick` (`docs/research/YOKO_DIVE_KICK.md`; test `tools/hodlib/test_yoko_kick_mod.py`); carried files on `dlc:`
targets stay refused. Owed game checks YK1-YK6.
**2026-12-01: no in-place game file writes (user rule).** `hodmods.restore_files` replaced sync_files/plain_of/disk_stack:
the loader never writes a game file; every mod with a plan needs the start (redirect table whenever `stack.data`); a mod
with overlays is incompatible without REDIRECT_MARK. Migration: records go back (files.json is the journal), leftovers
known from every installed mod or `hodlib/known_outputs.py` (`tools/make_known_outputs.py`, rerun when a built-in mod
changes) are named in the page's `gf-banner`. loader_data stays next to the tools (user). Game check: runner note
`runner_check_no_inplace_writes.md`; proxy side (B1) with r17.
**2026-12-01: generic loader work (audit A1-A9).** Done: A3 (cc337ef), A2 module-clone (71ce5a1), Shield Rod on item
slots with the item key `"package"` (23305ce), A5 enemy field lines behind the proxy mark `hodfields 1` (35dd43c), A8
describe text (a26c7d3). Next: C3 (behaviour `data`/`bins` from recipe outputs), A1 enemy kit from the manifest, the CotM
switch, A6 `"slot": "auto"`, A9. Hand-over: side-session-notes `modloader_generic_handover_2026-12-01_b.md`.
**2026-11-30: inventory items kept.** The chest -> inventory -> item button (LT + RT) path for mod consumables stays for future
items: item rows (`item_step`, behaviour.txt `item <type> <index>`), `item_use` answers, tested in `modloader/test_item_rows.py`,
example script `modloader/builtin/inventory-example/inventory_item.lua` (not shipped). The Jump Boots and Speed Boots do not use it
(user 2026-11-30: eaten on touch like sweets; their script answers `pickup` "handled").
**2026-11-30: engine kinds K1a/K1/K5** (`hodlib/kinds.py`, spec v0.28): collision_shapes / gimmick_tags / menu_icons
parsed, merged, per-room stage tables, kind files in HOD_FEATURE_DATA\kinds\, `hodkinds 1` check, legacy translation;
ELEF v7 behind `make_hodmods.KINDS_IN_MOD` (off). Tests `modloader/test_kinds.py`. Open: menu_icons frames by overlay
name (K4), the proxy's K2-K4, game checks G1-G7.
**2026-11-30: Clear Save Data Options** (section 10) replaced "Clear chapter save data"; offline tests pass, game check owed (written, sent to the game-test runner).
**Status 2026-11-29:** item slots: `scan` numbers the mods' `item_slots` items before the checks
(`item_slots`, registry `loader_data/item_slots.json`) and builds their tables and text after them (`item_step`);
`modloader/test_itemslots.py` (docs/research/ITEM_SLOTS_SPEC.md). Behaviour mods start build (groundwork, dev proxy only) and the budget meter are done and
tested offline (section 9); not tried in game. 2026-11-30: the WASM validator (`wasmcheck.py`), derived rows, the
block's `assets`/`characters`/`shots`/`preload_shots` (section 9). Open: a game test with the behaviour dev proxy. Triple jump mod v4
(no online-needs text). DLC names/codes and the Steam Online button: sections 2 and 8. Mod list imports ask for the
player's own game files, per-player missing/not-configured list in rooms, Open in Explorer: section 8.1 (two-PC
test owed). A Start waiting for a build when HoD Tools closes is now told at the next open (loader_data/
start_wait.json, `wait_left_over`, not resumed; test_start_wait.py 12).

## 2. Current state (all local, nothing pushed)

- `74426f7` new files (dlcdiag, tests, DLC_ERROR_CODES.md); `a0f102a` (main session's combined commit) the shared-file
  parts; `a5dfc3f` DLC-7 only from the game's log, info/warn levels, page layout. All are in **0.4.0-ALPHA**
  (released `268ccfd`, rebuilt with `a5dfc3f`, installed in `recomps\wrexxial\game_fresh_v060`).
- Reviews: long names 6 rounds (last two clean), codes 3 rounds (2+3 clean), DLC-7/layout 2 rounds (round 2 clean,
  counted done by the user). Tests: test_longdlcnames 61/61, test_dlcdiag 27/27.
- In game (2026-11-22, slot 8, a COPY of the game folder, stock runtime, no proxy): a 44-char Legion file reinstalled
  at every start (log: "...CDA96 was not part of this build; removed its installed copy" then "installed ...CDA9658"),
  a marker in the installed copy vanished; after Fix names it stayed installed over two starts, marker kept, Chapter 8
  (stage00_03) in the chapter list at the main menu.

## 8. Steam tunnel: the Online button (2026-11-29)

Status: built, unit-tested with a fake Steam (86 checks); real Steam smoke test passed 2026-11-29 (App 480: init,
invisible lobby, lobby data, code round trip, leave). **Not run with the game yet**: the two-PC test needs the user
and a friend. Steamworks SDK 1.65 (`steamworks_sdk_165.zip` in the repo root, gitignored). Spec:
`docs/research/STEAM_TUNNEL_SPEC.md`.

- Files (wholly): `tools/modloader/steamtunnel.py` (codes, packet format, toml backup/restore, Bridge, FakeTransport,
  slot table, the `Online` controller), `tools/modloader/steamapi.py` (ctypes on the flat API, manual dispatch, ICE
  off before any session), `tools/modloader/test_steamtunnel.py`.
- Shared files: `modloader.py` (import line, the "online co-op over Steam" block after `game_running`, the
  `/api/online/` branch at the top of `do_POST`, `ONLINE.restore_when_closed()` in `main()`, `ONLINE.shutdown()` in
  its `finally`);
  `static/index.html` (`#btn-online`, `#dlg-online`); `static/loader.js` and `loader.css` (the Online blocks at the end).
- The DLL is looked for in `loader_data/steam/` (gitignored), then `tools/modloader/steam/`; never committed.
- Test: `.venv/Scripts/python.exe -I tools/modloader/test_steamtunnel.py`.
- `steamapi.py` was checked against the SDK 1.65 headers (`steam_api.json`): exports, constants, callback IDs,
  struct offsets. Still open: shipping the DLL in a release (SDK licence), and the game-level test (spec section 6.3).

### 8.1 Imports that need the player's own files; the per-player room list (2026-11-29)

Status: built, tested offline (`tools/modloader/test_readiness.py`, 42 checks: readiness, files_from, check_list on
stand-in mods, the room on the fake Steam, Open in Explorer targets) and in the page (flow dialog, Online lines);
**not tried between two PCs** (owed: the user and a friend, a mod that needs a CotM ROM on the host, none on the
player: the player's dialog says why; both PCs' player lists show "not fully configured for play: <mod>"; play
still works).

- `modloader.check_list`: a game mod with status needs-files and a resources block is `"needs-files"` (`local`,
  `sources`, `declined`), stays off in the plan but keeps the list's options; `optional` lists optional sources the
  list's maker had (`files_from`, a new per-mod list key, kept by `modlist.validate`, not in the set code; older
  loaders drop it). The report's `cant` (readiness.cant_from_report) says why, for the player only. `_DECLINED` +
  `/api/list/declined` ("I don't have it", until the files are there). `_online_check` counts needs-files/unusable as
  not missing and adds `rows` (readiness.rows_from_report: names and kinds only).
- `loader.js`: `imFiles` (in `imApply`, after the add step) runs `hmFilesStep` per mod = `openHmOptions(id, flow)`
  (note, options shown as listed and locked, Done / I don't have it / Skip), waits for a running extraction, then
  checks the list again; the final status says what was left off. Online: the player's match box shows `cant`
  (with why); every player row shows `players[].lacks` (null = unknown, [] = has all).
- Room protocol (user rule: names only, never why): lobby member data `ready` =
  `{"v":1,"set":<host set code checked>,"rows":[[title,kind]],"more":N}`, kinds missing / setup ("not fully
  configured for play") / version; under 2400 bytes. Written by each non-host player after each check of the host's
  list (`Online._publish_ready`), cleared on a host change; everyone shows rows whose `set` equals the host's `set`
  member data (`_lacks`); `_setups` skips players whose row names something. `Online.recheck()` (after any change route, a finished
  file job, a decline) re-reads the setup at once. Older loaders neither write nor read it. No block, no kick.
- Settings: Open in Explorer (`/api/reveal`, `reveal_target`): save played last (selected), `<content>\cache`, the
  game exe (selected), `<game>\logs`, `<tools root>\work` (HoD Tools logs: play_chapter.log ...).

## 9. Behaviour mods: the start build and the budget meter (2026-11-29)

Status: built, reviewed (Sonnet high, rounds clean), tested offline; **not tried in game**. Dev-only: the release
proxy (build.cmd) has no HOD_FEATURE_BEHAVIOUR, so the loader shows a behaviour mod as "can't run" there. Player
docs and changelog say "groundwork" only (For developers). Contract: `docs/research/behaviour_api/
LOADER_CONTRACT_2026-11-29.md`; proxy side (read, never edit): `tools/hodproxy/behaviour/bh_loader.h`.

- Files (wholly): `tools/hodlib/behaviourmod.py` (block parse, file checks, behaviour.txt text with `row` lines,
  row clashes, the Debug option, `write_mods`), `tools/hodlib/test_behaviourmod.py` (98),
  `tools/modloader/test_budgetmeter.py` (21).
- Shared files: `hodmod.py` (CAPABILITIES/FEATURES "behaviour" -> `HOD_BEHAVIOUR`, `BEHAVIOUR_VAR`,
  `proxy_checked`, the block in `parse_manifest` adds an implied `{"id": "behaviour"}` feature and the option
  `behaviour-debug`, `check_files` in `Patch.__init__`); `modloader/hodmods.py` (CODE without behaviour: any mod may
  have scripts; `hub_ready` probes the tools' proxy for `HOD_BEHAVIOUR\0`; `feature_root`, `behaviour_mods`,
  `write_behaviour`; budget: `BUDGET_RE`, `parse_budget`, `budget_meter`, `_proxy_log`; "budget" in scan);
  `modloader.py` `start_setup` (writes `<loader data>/features/behaviour/<id>/`, sets HOD_BEHAVIOUR and
  HOD_FEATURE_DATA); `static/loader.js` `budgetMeter`; `loader.css` (the budget block at the end).
- Rows: taken from the block's `"rows": [{kind, index, default}]` as written; two mods with one row stop the start.
- Checks done: the written folder loaded by the real loader (an offline build of `bh_engine.h` from
  `work/behaviour_dev/demo_load.cpp`'s pattern plus `#include <initializer_list>`): 2 mods, debug, data, 3 rows
  claimed. `hodmod.check` + Mods.scan against the dev Wrexxial exe: "can't run" on the release proxy, compatible
  with the probe on, behaviour.txt written.
- **Built 2026-11-30 (offline; decisions in BEHAVIOUR_API_SPEC.md "Mod Loader side, 2026-11-30", contract §3):**
  `tools/hodlib/wasmcheck.py` (wholly; test `test_wasmcheck.py`): the proxy's pre-validator rule for rule, WebAssembly
  1.0 validation and the API's import table (synced with bh_api.h by the test), called by `check_files`
  (cached by sha256). `behaviourmod.derive_rows` / `merge_rows` / `fits`: rows from the mod's item_slots items and its
  overlays' and packages' item tables, merged with the listed ones (`hodmod.behaviour_rows`; `check()` always sets
  `plan["behaviour"]` = rows, items, characters). `parse_assets` / `assets_data` (data file `assets`),
  `parse_characters` (references probed by hodmod; data file `characters` per start, `hodmods.behaviour_mods` passes
  `characters_data`), `shots` and `preload_shots` lines. Data names `items`, `assets`, `characters` are the loader's.
- **Open items:** (1) a game test with the behaviour dev proxy (the user's OK first); (2) the meter's limits are
  first figures, to be measured in game; (3) claim scoping by the mod's character seat needs a proxy line (contract
  §3); (4) the spec's other enemy keys (stats, drops, soul, sprites, voice_bank, script, touch) stay refused.

## 10. Clear Save Data Options (2026-11-30)

The user asked for the Clear savedata button to become "Clear Save Data Options..." with tick lists (custom chapters,
music remembering, character ids 12-16, ...). Code: `tools/hodlib/saveclear.py` (groups + clear), `modloader.py`
`_clear_context` / `clear_options` / `clear_selected`, routes `/api/saves/clear_options` (read) and
`/api/saves/clear_selected`; `/api/saves/clear` (`clear_chapters`) kept, no caller left in the page. Test
`tools/modloader/test_saveclear.py` (synthetic save: every group, backups, refusals).

- Groups: custom chapters 12-32 (records + music; cleared marks only with the group's option), music per custom
  chapter (1-11's music: in the base-game group), new characters (290-byte rows at ids 12-15, `charsave.FIELDS`; rows kept in `character_rows.bin` while a character
  has no seat), mod items (`saveremap.apply` with a clear plan: inventory, equipped words, mastery for the kind's
  users; Nathan's fixed cards always counted), custom enemies' kill counts (records 56+ in the save's record), mod
  stores (whole profile folder, which also holds its characters' rows), base-game chapters 1-11 (folded, flagged).
- Decisions made while the user was away: the label says "ids 12-15" (16 is Axe Armor, never cleared); everything
  starts unticked; the save is read in **its own** numbering (numbers.json, pending resolved by sha), this install's
  only when it has no record (a note says so); a cleared seat keeps the selected-character byte; empty rows file ->
  file and empty profile folder removed; one backup `loader_data/save_backups/savedata_<date>_<hex>_clear.dat` + one
  zip `hodmods/_backups/clear-options-<date>.zip`, all under `store.lock`, refused while any game runs.
- **Game check owed** (no launch from here): on a game copy, for each group tick one line, clear, start the game and
  confirm: custom chapter shows no records / still unlocked; music plays the stage's own; the cleared seat's
  character starts with default equipment (others and Axe Armor unchanged); the mod item is gone from the inventory
  and its equip slot; the enemy list's count for a custom enemy is 0; the mod's store starts fresh. Steps:
  side-session-notes `clear_save_options_game_check_2026-11-30.md`.

## Status block replaced 2026-12-06 (kept word for word)

**Status (HEAD 2026-12-05):** DLC names/codes (DLC-0..10), the launch check and page layout are done and in game-tested
releases (0.4.0-ALPHA on). Later loader work (no in-place file writes, kinds, Clear Save Data Options, Steam Online,
behaviour mods, ROM-art sources incl. Dawn of Sorrow / Portrait of Ruin, the Art & Sounds page `/artbrowser`:
`hodlib/artbrowse.py`, ROM_ART_RECIPES.md 20) is logged in CHANGELOG.md; per-feature detail
and its owed game checks are in the history file (sections 8-10 there); a game-test row lists each check's result.
Steam Online: the game test on one PC (Windows Sandbox with a second Steam account, `work/steam_sandbox/README.md`)
PASS 2026-12-05; the two-PC test is still owed (findings in that game-test-results.md section).
